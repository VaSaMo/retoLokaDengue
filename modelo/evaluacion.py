"""Evaluacion temporal estricta en 3 vias, intervalos Mondrian y metricas de alerta temprana (C1/C3).

Diseno metodologico:
1. Particion temporal en 3 tramos con brecha de purga = horizonte entre cada tramo:
   - Train (<=2022 en datos reales): entrena los modelos candidatos.
   - Validacion (2023): selecciona el mejor regresor/clasificador y calibra intervalos
     conformales Mondrian por tramo de casos (sin tocar el test).
   - Test intacto (2024-2025): se evalua UNA vez fuera de muestra (global, por anio 2024 vs
     2025, cobertura condicional por tramo, calibracion por probabilidad e inicios nuevos de brote).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sklearn.compose import TransformedTargetRegressor
from sklearn.ensemble import (
    HistGradientBoostingClassifier,
    HistGradientBoostingRegressor,
    RandomForestClassifier,
    RandomForestRegressor,
)
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    f1_score,
    mean_absolute_error,
    precision_score,
    recall_score,
    root_mean_squared_error,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from modelo.config import (
    DONDE_FALLA_CLASIFICACION,
    DONDE_FALLA_REGRESION,
    DONDE_FALLA_SERIE_COMO_ALERTA,
    HORIZONTE_SEMANAS,
    LIMITACIONES_CLAVE,
    NIVEL_INTERVALO,
    PREFIJOS_FEATURES_CLIMA,
    TRAMOS_MONDRIAN,
    UMBRAL_MIN_CASOS_BROTE,
    UMBRAL_PROB_ALTO,
    UMBRAL_PROB_MEDIO,
)
from modelo.series_tiempo import evaluar_series_tiempo, prob_desde_conteo


@dataclass
class CalibracionMondrian:
    """Cuantiles conformales calibrados por tramo de casos predichos (maneja sobredispersión)."""

    por_tramo: dict[str, dict[str, float]]
    global_rel: dict[str, float]


@dataclass
class ResultadoEvaluacion:
    mejor_regresor: str
    mejor_clasificador: str
    calibracion_mondrian: CalibracionMondrian
    reporte: dict[str, Any]


def _tramo_de_valor(v: float) -> str:
    for nombre, lo, hi in TRAMOS_MONDRIAN:
        if lo < v <= hi:
            return nombre
    return TRAMOS_MONDRIAN[-1][0]


def _etiquetas_tramo(valores: np.ndarray) -> np.ndarray:
    out = np.empty(len(valores), dtype=object)
    for nombre, lo, hi in TRAMOS_MONDRIAN:
        mask = (valores > lo) & (valores <= hi)
        out[mask] = nombre
    return out


def calibrar_mondrian(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    nivel: float = NIVEL_INTERVALO,
    min_muestras_tramo: int = 20,
) -> CalibracionMondrian:
    """Calibra cuantiles conformales en validacion por tramo de casos predichos.

    - En el tramo '0' (y_hat <= 0.5) usa residuos aditivos (y - y_hat).
    - En tramos con volumen (> 0.5) usa residuos relativos (y - y_hat) / max(y_hat, 1.0)
      para capturar la sobredispersión real del dengue en municipios medianos y capitales.
    """
    y_pred = np.clip(np.asarray(y_pred, dtype=float), 0.0, None)
    y_true = np.asarray(y_true, dtype=float)
    alpha = 1.0 - nivel

    escala_global = np.maximum(y_pred, 1.0)
    res_global = (y_true - y_pred) / escala_global
    global_rel = {
        "q_inf": round(float(min(np.quantile(res_global, alpha / 2.0), -0.15)), 4),
        "q_sup": round(float(max(np.quantile(res_global, 1.0 - alpha / 2.0), 0.15)), 4),
        "modo": "relativo",
    }

    tramos = _etiquetas_tramo(y_pred)
    por_tramo: dict[str, dict[str, float]] = {}

    for nombre, _, _ in TRAMOS_MONDRIAN:
        mask = tramos == nombre
        n_b = int(mask.sum())
        if n_b < min_muestras_tramo:
            por_tramo[nombre] = {**global_rel, "n_cal": n_b, "fallback_global": 1.0}
            continue

        # Ajuste conformal finito de nivel
        q_lo_p = max(0.0, (alpha / 2.0) * (1.0 - 1.0 / (n_b + 1.0)))
        q_hi_p = min(1.0, (1.0 - alpha / 2.0) * (1.0 + 1.0 / (n_b + 1.0)))

        if nombre == "0":
            res = y_true[mask] - y_pred[mask]
            q_inf = float(min(np.quantile(res, q_lo_p), 0.0))
            q_sup = float(max(np.quantile(res, q_hi_p), 1.0))
            por_tramo[nombre] = {
                "q_inf": round(q_inf, 4),
                "q_sup": round(q_sup, 4),
                "modo": "aditivo",
                "n_cal": n_b,
            }
        else:
            res = (y_true[mask] - y_pred[mask]) / np.maximum(y_pred[mask], 1.0)
            q_inf = float(min(np.quantile(res, q_lo_p), -0.10))
            q_sup = float(max(np.quantile(res, q_hi_p), 0.10))
            por_tramo[nombre] = {
                "q_inf": round(q_inf, 4),
                "q_sup": round(q_sup, 4),
                "modo": "relativo",
                "n_cal": n_b,
            }

    return CalibracionMondrian(por_tramo=por_tramo, global_rel=global_rel)


def aplicar_intervalo_mondrian(
    y_pred: np.ndarray,
    cal: CalibracionMondrian,
) -> tuple[np.ndarray, np.ndarray]:
    """Aplica la calibracion Mondrian devolviendo (ic_inf, ic_sup) vectorizados."""
    y_pred = np.clip(np.asarray(y_pred, dtype=float), 0.0, None)
    tramos = _etiquetas_tramo(y_pred)
    ic_inf = np.zeros_like(y_pred)
    ic_sup = np.zeros_like(y_pred)

    for nombre, _, _ in TRAMOS_MONDRIAN:
        mask = tramos == nombre
        if not mask.any():
            continue
        cfg = cal.por_tramo.get(nombre, cal.global_rel)
        yp = y_pred[mask]
        if cfg["modo"] == "aditivo":
            lo = np.floor(yp + cfg["q_inf"])
            hi = np.ceil(yp + cfg["q_sup"])
        else:
            escala = np.maximum(yp, 1.0)
            lo = np.floor(yp + cfg["q_inf"] * escala)
            hi = np.ceil(yp + cfg["q_sup"] * escala)
        lo = np.clip(lo, 0.0, np.round(yp))
        hi = np.maximum(hi, np.round(yp))
        ic_inf[mask] = lo
        ic_sup[mask] = hi

    return ic_inf, ic_sup


def evaluar_cobertura_condicional(
    y_true: np.ndarray,
    ic_inf: np.ndarray,
    ic_sup: np.ndarray,
) -> dict[str, Any]:
    """Mide cobertura empirica global y condicional por tramo de casos reales (y_true)."""
    cubierto = (y_true >= ic_inf) & (y_true <= ic_sup)
    tramos_reales = _etiquetas_tramo(y_true)
    por_tramo: dict[str, dict[str, Any]] = {}
    for nombre, _, _ in TRAMOS_MONDRIAN:
        mask = tramos_reales == nombre
        n = int(mask.sum())
        por_tramo[nombre] = {
            "n_filas": n,
            "cobertura": round(float(np.mean(cubierto[mask])), 4) if n > 0 else None,
            "ancho_medio": round(float(np.mean(ic_sup[mask] - ic_inf[mask])), 2) if n > 0 else None,
        }
    return {
        "cobertura_global_test": round(float(np.mean(cubierto)), 4),
        "por_tramo_casos_reales": por_tramo,
    }


def dividir_temporalmente_3_vias(
    df_valid: pd.DataFrame,
    horizonte: int = HORIZONTE_SEMANAS,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Particion temporal en 3 tramos (train / validacion / test) con brecha de purga = horizonte.

    - >= 5 anios (ej. 2007-2025): train <= 2022, val = 2023, test = 2024-2025 intacto.
    - 3-4 anios: train = anios iniciales, val = penultimo anio, test = ultimo anio.
    - <= 2 anios (_prueba): ~50% train, ~22% val, ~28% test.
    """
    periodos = sorted(df_valid["periodo_idx"].unique().tolist())
    if len(periodos) < 2 * horizonte + 8:
        raise ValueError(
            f"Muy pocos periodos ({len(periodos)}) para particion 3 vias con horizonte={horizonte}."
        )

    anios = sorted(df_valid["anio"].unique().tolist())
    if len(anios) >= 5:
        anios_test = anios[-2:]
        anio_val = anios[-3]
        min_test_idx = int(df_valid.loc[df_valid["anio"].isin(anios_test), "periodo_idx"].min())
        min_val_idx = int(df_valid.loc[df_valid["anio"] == anio_val, "periodo_idx"].min())
        criterio = f"train<={anios[-4]} | val={anio_val} | test={anios_test[0]}-{anios_test[1]}"
    elif len(anios) >= 3:
        anio_test = anios[-1]
        anio_val = anios[-2]
        min_test_idx = int(df_valid.loc[df_valid["anio"] == anio_test, "periodo_idx"].min())
        min_val_idx = int(df_valid.loc[df_valid["anio"] == anio_val, "periodo_idx"].min())
        criterio = f"train<={anios[-3]} | val={anio_val} | test={anio_test}"
    else:
        n_tot = len(periodos)
        n_test = max(6, int(round(n_tot * 0.28)))
        n_val = max(5, int(round(n_tot * 0.22)))
        min_test_idx = int(periodos[-n_test])
        min_val_idx = int(periodos[-(n_test + horizonte + n_val)])
        criterio = f"3_vias_semanal (val={n_val}s, test={n_test}s)"

    max_val_idx = min_test_idx - horizonte
    max_train_idx = min_val_idx - horizonte

    df_train = df_valid[df_valid["periodo_idx"] <= max_train_idx].copy()
    df_val = df_valid[
        (df_valid["periodo_idx"] >= min_val_idx) & (df_valid["periodo_idx"] <= max_val_idx)
    ].copy()
    df_test = df_valid[df_valid["periodo_idx"] >= min_test_idx].copy()

    if df_train.empty or df_val.empty or df_test.empty:
        raise ValueError("La particion temporal 3 vias dejo algun tramo vacio.")

    def _rango(sub: pd.DataFrame) -> dict[str, Any]:
        a_min, a_max = int(sub["anio"].min()), int(sub["anio"].max())
        s_min = int(sub.loc[sub["anio"] == a_min, "semana_epi"].min())
        s_max = int(sub.loc[sub["anio"] == a_max, "semana_epi"].max())
        return {"filas": int(len(sub)), "inicio": [a_min, s_min], "fin": [a_max, s_max]}

    meta = {
        "criterio_particion": criterio,
        "brecha_purga_semanas": horizonte,
        "train": _rango(df_train),
        "validacion": _rango(df_val),
        "test": _rango(df_test),
        "anios_test": [int(a) for a in sorted(df_test["anio"].unique().tolist())],
    }
    return df_train, df_val, df_test, meta


def _expm1_seguro(z: np.ndarray) -> np.ndarray:
    return np.expm1(np.clip(z, -20.0, 10.0))


def construir_regresor(nombre: str, n_train: int = 1000) -> Any:
    if nombre == "ridge_lineal":
        return Pipeline(
            [
                ("imputer", SimpleImputer(strategy="median", keep_empty_features=True)),
                ("scaler", StandardScaler()),
                ("model", Ridge(alpha=10.0)),
            ]
        )
    if nombre == "random_forest":
        max_samples = 80_000 if n_train > 100_000 else None
        return Pipeline(
            [
                ("imputer", SimpleImputer(strategy="median", keep_empty_features=True)),
                (
                    "model",
                    RandomForestRegressor(
                        n_estimators=60,
                        max_depth=12,
                        min_samples_leaf=5,
                        max_samples=max_samples,
                        random_state=42,
                        n_jobs=-1,
                    ),
                ),
            ]
        )
    if nombre == "hist_gradient_boosting":
        base = HistGradientBoostingRegressor(
            loss="squared_error",
            learning_rate=0.05,
            max_iter=200,
            max_depth=6,
            min_samples_leaf=20,
            l2_regularization=1.0,
            random_state=42,
        )
        return TransformedTargetRegressor(
            regressor=base,
            func=np.log1p,
            inverse_func=_expm1_seguro,
            check_inverse=False,
        )
    raise ValueError(f"Regresor desconocido: {nombre}")


def construir_clasificador(nombre: str, n_train: int = 1000) -> Any:
    if nombre == "regresion_logistica":
        return Pipeline(
            [
                ("imputer", SimpleImputer(strategy="median", keep_empty_features=True)),
                ("scaler", StandardScaler()),
                (
                    "model",
                    LogisticRegression(
                        C=1.0,
                        max_iter=500,
                        class_weight="balanced",
                        random_state=42,
                    ),
                ),
            ]
        )
    if nombre == "random_forest_clf":
        max_samples = 80_000 if n_train > 100_000 else None
        return Pipeline(
            [
                ("imputer", SimpleImputer(strategy="median", keep_empty_features=True)),
                (
                    "model",
                    RandomForestClassifier(
                        n_estimators=60,
                        max_depth=10,
                        min_samples_leaf=5,
                        max_samples=max_samples,
                        class_weight="balanced_subsample",
                        random_state=42,
                        n_jobs=-1,
                    ),
                ),
            ]
        )
    if nombre == "hist_gradient_boosting_clf":
        return HistGradientBoostingClassifier(
            learning_rate=0.05,
            max_iter=200,
            max_depth=6,
            min_samples_leaf=20,
            l2_regularization=1.0,
            random_state=42,
        )
    raise ValueError(f"Clasificador desconocido: {nombre}")


def _metricas_regresion_simple(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    mae_naive: float,
) -> dict[str, Any]:
    y_pred = np.clip(np.asarray(y_pred, dtype=float), 0.0, None)
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(root_mean_squared_error(y_true, y_pred))
    mae_rel = round(mae / mae_naive, 4) if mae_naive > 0 else None
    sesgo = float(np.mean(y_pred - y_true))
    return {
        "mae": round(mae, 4),
        "rmse": round(rmse, 4),
        "mae_rel_vs_naive": mae_rel,
        "sesgo_medio": round(sesgo, 4),
        "supera_baseline_naive": bool(mae < mae_naive) if mae_naive > 0 else None,
    }


def _metricas_clasificacion_simple(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    umbral: float = 0.50,
) -> dict[str, Any]:
    y_true = np.asarray(y_true, dtype=int)
    y_prob = np.clip(np.asarray(y_prob, dtype=float), 0.0, 1.0)
    y_hat = (y_prob >= umbral).astype(int)

    clases_unicas = len(np.unique(y_true))
    pr_auc = float(average_precision_score(y_true, y_prob)) if clases_unicas > 1 else None
    brier = float(brier_score_loss(y_true, y_prob))

    return {
        "precision": round(float(precision_score(y_true, y_hat, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_hat, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true, y_hat, zero_division=0)), 4),
        "pr_auc": round(pr_auc, 4) if pr_auc is not None else None,
        "brier_score": round(brier, 4),
    }


def _evaluar_alerta_temprana_inicios(
    df_test: pd.DataFrame,
    prob_brote: np.ndarray,
    casos_esp: np.ndarray,
    alertas_extra: dict[str, np.ndarray] | None = None,
) -> dict[str, Any]:
    """Evalua la alerta temprana real: brotes NUEVOS en t+2 cuando en t NO habia brote (C1).

    alertas_extra: alertas binarias adicionales (p. ej. metodos de series de tiempo) que se
    comparan en las mismas filas.
    """
    y_true = df_test["target_brote"].to_numpy(dtype=int)
    en_brote_actual = (df_test["casos_dengue"] > df_test["umbral_brote"]).to_numpy(dtype=bool)
    no_brote_mask = ~en_brote_actual

    inicios_mask = no_brote_mask & (y_true == 1)
    n_inicios = int(inicios_mask.sum())

    def _stats_alerta(alerta_mask: np.ndarray) -> dict[str, Any]:
        # Sobre filas que NO estaban en brote en t (transiciones nuevas)
        sub_y = y_true[no_brote_mask]
        sub_a = alerta_mask[no_brote_mask].astype(int)
        return {
            "recall_inicios_nuevos": round(float(recall_score(sub_y, sub_a, zero_division=0)), 4),
            "precision_en_no_brote": round(float(precision_score(sub_y, sub_a, zero_division=0)), 4),
            "alertas_emitidas_no_brote": int(sub_a.sum()),
        }

    # Niveles exactos del semaforo territorial (media geometrica = zona alerta, IC95 sup = brote)
    umbral_t = df_test["umbral_brote"].to_numpy(dtype=float)
    gm_t = df_test["media_geom_7a"].to_numpy(dtype=float)
    casos_int = np.round(np.clip(casos_esp, 0.0, None))

    es_alto = (prob_brote >= UMBRAL_PROB_ALTO) | ((casos_int > umbral_t) & (casos_int >= UMBRAL_MIN_CASOS_BROTE))
    es_medio = (~es_alto) & (
        (prob_brote >= UMBRAL_PROB_MEDIO) | ((casos_int > gm_t) & (casos_int >= 3))
    )
    es_bajo = (~es_alto) & (~es_medio)

    # Tasa real de brote por nivel (separacion del semaforo)
    tasa_por_nivel = {}
    for nombre, mask in (("alto", es_alto), ("medio", es_medio), ("bajo", es_bajo)):
        n = int(mask.sum())
        tasa_por_nivel[nombre] = {
            "n_filas": n,
            "tasa_brote_real": round(float(np.mean(y_true[mask])), 4) if n > 0 else None,
        }

    # Calibracion por tramos de probabilidad
    calibracion_bins = {}
    bins = [("<0.30", 0.0, 0.30), ("0.30-0.60", 0.30, 0.60), ("0.60-0.90", 0.60, 0.90), (">=0.90", 0.90, 1.01)]
    for nombre, lo, hi in bins:
        mask = (prob_brote >= lo) & (prob_brote < hi)
        n = int(mask.sum())
        calibracion_bins[nombre] = {
            "n_filas": n,
            "prob_media": round(float(np.mean(prob_brote[mask])), 4) if n > 0 else None,
            "frecuencia_brote_real": round(float(np.mean(y_true[mask])), 4) if n > 0 else None,
        }

    return {
        "n_brotes_totales_test": int(y_true.sum()),
        "n_inicios_nuevos_test": n_inicios,
        "comparacion_inicios_nuevos": {
            "naive_persistencia": _stats_alerta(en_brote_actual),
            "modelo_prob_ge_0_30": _stats_alerta(prob_brote >= UMBRAL_PROB_MEDIO),
            "modelo_prob_ge_0_60": _stats_alerta(prob_brote >= UMBRAL_PROB_ALTO),
            "semaforo_medio_o_alto": _stats_alerta(es_alto | es_medio),
            "semaforo_alto": _stats_alerta(es_alto),
            **{k: _stats_alerta(np.asarray(v, dtype=bool)) for k, v in (alertas_extra or {}).items()},
        },
        "tasa_brote_real_por_nivel": tasa_por_nivel,
        "calibracion_probabilidad": calibracion_bins,
    }


def _es_feature_clima(col: str) -> bool:
    return any(col.startswith(p) for p in PREFIJOS_FEATURES_CLIMA)


def _ablacion_clima(
    df_tv: pd.DataFrame,
    df_test: pd.DataFrame,
    cols_activas: list[str],
    mejor_clf: str,
    prob_con_clima_full: np.ndarray,
) -> dict[str, Any] | None:
    """Compara el clasificador ganador SIN clima vs CON clima en test intacto 2024-2025."""
    cols_clima = [c for c in cols_activas if _es_feature_clima(c) and c != "tiene_clima"]
    if not cols_clima:
        return None
    if "tiene_clima" not in df_test.columns or (df_test["tiene_clima"] > 0).sum() == 0:
        return None

    cols_sin_clima = [c for c in cols_activas if not _es_feature_clima(c)]
    y_tv = df_tv["target_brote"].to_numpy(dtype=int)
    y_test = df_test["target_brote"].to_numpy(dtype=int)
    if len(np.unique(y_tv)) < 2 or len(np.unique(y_test)) < 2:
        return None

    clf_sin = construir_clasificador(mejor_clf, n_train=len(df_tv))
    clf_sin.fit(df_tv[cols_sin_clima], y_tv)
    prob_sin = clf_sin.predict_proba(df_test[cols_sin_clima])[:, 1]

    mask_clima = (df_test["tiene_clima"] > 0).to_numpy(dtype=bool)
    res: dict[str, Any] = {
        "n_features_clima": len(cols_clima),
        "cobertura_clima_test": round(float(mask_clima.mean()), 4),
        "todo_test_2024_2025": {
            "sin_clima": _metricas_clasificacion_simple(y_test, prob_sin),
            "con_clima": _metricas_clasificacion_simple(y_test, prob_con_clima_full),
        },
        "solo_filas_con_estacion_test": {
            "n_filas": int(mask_clima.sum()),
            "sin_clima": _metricas_clasificacion_simple(y_test[mask_clima], prob_sin[mask_clima]),
            "con_clima": _metricas_clasificacion_simple(
                y_test[mask_clima], prob_con_clima_full[mask_clima]
            ),
        },
    }

    # Experimento justo en ventana 2020-2025 (donde realmente existe cobertura IDEAM)
    df_tv_2020 = df_tv[df_tv["anio"] >= 2020]
    if len(df_tv_2020) >= 1000 and len(np.unique(df_tv_2020["target_brote"].to_numpy(dtype=int))) >= 2:
        y_tv_20 = df_tv_2020["target_brote"].to_numpy(dtype=int)
        clf_20_sin = construir_clasificador(mejor_clf, n_train=len(df_tv_2020))
        clf_20_sin.fit(df_tv_2020[cols_sin_clima], y_tv_20)
        p20_sin = clf_20_sin.predict_proba(df_test[cols_sin_clima])[:, 1]

        clf_20_con = construir_clasificador(mejor_clf, n_train=len(df_tv_2020))
        clf_20_con.fit(df_tv_2020[cols_activas], y_tv_20)
        p20_con = clf_20_con.predict_proba(df_test[cols_activas])[:, 1]

        res["ventana_2020_2025_train_2020_2023"] = {
            "train_filas": int(len(df_tv_2020)),
            "todo_test": {
                "sin_clima": _metricas_clasificacion_simple(y_test, p20_sin),
                "con_clima": _metricas_clasificacion_simple(y_test, p20_con),
            },
            "solo_con_estacion": {
                "sin_clima": _metricas_clasificacion_simple(y_test[mask_clima], p20_sin[mask_clima]),
                "con_clima": _metricas_clasificacion_simple(y_test[mask_clima], p20_con[mask_clima]),
            },
        }
    return res


def evaluar_modelos_territoriales(
    df_valid: pd.DataFrame,
    feature_cols: list[str],
    horizonte: int = HORIZONTE_SEMANAS,
) -> ResultadoEvaluacion:
    """Evalua en 3 vias (train / validacion / test intacto) sin fuga ni seleccion sobre test."""
    df_train, df_val, df_test, meta_split = dividir_temporalmente_3_vias(df_valid, horizonte=horizonte)

    # Excluir columnas 100% NaN en train (ej. casos_lag52 en datasets de solo 2 anios como _prueba)
    # para evitar fallo de binning en HistGradientBoosting manteniendo NaN parciales nativamente.
    cols_activas = [c for c in feature_cols if df_train[c].notna().any()]
    if not cols_activas:
        raise ValueError("No hay features con datos no nulos en entrenamiento.")

    X_train = df_train[cols_activas]
    X_val = df_val[cols_activas]
    y_reg_train = df_train["target_casos"].to_numpy(dtype=float)
    y_reg_val = df_val["target_casos"].to_numpy(dtype=float)
    y_clf_train = df_train["target_brote"].to_numpy(dtype=int)
    y_clf_val = df_val["target_brote"].to_numpy(dtype=int)

    # =========================================================================
    # FASE 1: Seleccion de modelos y calibracion Mondrian estrictamente en VAL
    # =========================================================================
    pred_naive_val = df_val["casos_dengue"].to_numpy(dtype=float)
    mae_naive_val = float(mean_absolute_error(y_reg_val, pred_naive_val))
    rmse_naive_val = float(root_mean_squared_error(y_reg_val, pred_naive_val))

    val_reg_scores: dict[str, dict[str, float]] = {}
    val_reg_preds: dict[str, np.ndarray] = {}
    for nombre in ("ridge_lineal", "random_forest", "hist_gradient_boosting"):
        m_reg = construir_regresor(nombre, n_train=len(df_train))
        m_reg.fit(X_train, y_reg_train)
        pred_v = np.clip(m_reg.predict(X_val), 0.0, None)
        val_reg_preds[nombre] = pred_v
        mae_v = float(mean_absolute_error(y_reg_val, pred_v))
        rmse_v = float(root_mean_squared_error(y_reg_val, pred_v))
        val_reg_scores[nombre] = {
            "mae": round(mae_v, 4),
            "rmse": round(rmse_v, 4),
            "score_combinado": round(
                (mae_v / mae_naive_val if mae_naive_val > 0 else mae_v)
                + (rmse_v / rmse_naive_val if rmse_naive_val > 0 else rmse_v),
                4,
            ),
        }

    mejor_reg = min(val_reg_scores.keys(), key=lambda k: val_reg_scores[k]["score_combinado"])
    cal_mondrian = calibrar_mondrian(y_reg_val, val_reg_preds[mejor_reg], nivel=NIVEL_INTERVALO)

    val_clf_scores: dict[str, dict[str, Any]] = {}
    clases_train = np.unique(y_clf_train)
    for nombre in ("regresion_logistica", "random_forest_clf", "hist_gradient_boosting_clf"):
        if len(clases_train) < 2:
            prob_v = np.full(len(y_clf_val), float(clases_train[0]))
        else:
            m_clf = construir_clasificador(nombre, n_train=len(df_train))
            m_clf.fit(X_train, y_clf_train)
            prob_v = m_clf.predict_proba(X_val)[:, 1]
        val_clf_scores[nombre] = _metricas_clasificacion_simple(y_clf_val, prob_v)

    mejor_clf = min(
        val_clf_scores.keys(),
        key=lambda k: (
            -(val_clf_scores[k]["pr_auc"] if val_clf_scores[k]["pr_auc"] is not None else -1.0),
            val_clf_scores[k]["brier_score"],
        ),
    )

    # =========================================================================
    # FASE 2: Evaluacion final sobre TEST INTACTO (reentrenando en train + val)
    # =========================================================================
    max_tv_idx = int(df_test["periodo_idx"].min()) - horizonte
    df_tv = df_valid[df_valid["periodo_idx"] <= max_tv_idx].copy()
    X_tv = df_tv[cols_activas]
    y_reg_tv = df_tv["target_casos"].to_numpy(dtype=float)
    y_clf_tv = df_tv["target_brote"].to_numpy(dtype=int)

    X_test = df_test[cols_activas]
    y_reg_test = df_test["target_casos"].to_numpy(dtype=float)
    y_clf_test = df_test["target_brote"].to_numpy(dtype=int)
    anios_test_arr = df_test["anio"].to_numpy(dtype=int)
    anios_unicos_test = sorted(df_test["anio"].unique().tolist())

    preds_reg_test: dict[str, np.ndarray] = {
        "naive_ultima_semana": df_test["casos_dengue"].to_numpy(dtype=float),
        "media_movil_4sem": df_test["casos_ma4"].fillna(df_test["casos_dengue"]).to_numpy(dtype=float),
        "misma_semana_anio_anterior": df_test["casos_lag52"]
        .fillna(df_test["casos_dengue"])
        .to_numpy(dtype=float),
    }

    # Metodos clasicos de series de tiempo por municipio (hiperparametros elegidos en VAL)
    series = evaluar_series_tiempo(df_valid, df_val, df_test, horizonte=horizonte)
    preds_reg_test.update(series.pred_test)

    for nombre in ("ridge_lineal", "random_forest", "hist_gradient_boosting"):
        m_reg = construir_regresor(nombre, n_train=len(df_tv))
        m_reg.fit(X_tv, y_reg_tv)
        preds_reg_test[nombre] = np.clip(m_reg.predict(X_test), 0.0, None)

    mae_naive_test = float(mean_absolute_error(y_reg_test, preds_reg_test["naive_ultima_semana"]))
    mae_naive_por_anio = {
        int(a): float(
            mean_absolute_error(
                y_reg_test[anios_test_arr == a],
                preds_reg_test["naive_ultima_semana"][anios_test_arr == a],
            )
        )
        for a in anios_unicos_test
    }

    resultados_reg: dict[str, dict[str, Any]] = {}
    for nombre, pred in preds_reg_test.items():
        m = _metricas_regresion_simple(y_reg_test, pred, mae_naive_test)
        if len(anios_unicos_test) > 1:
            m["por_anio"] = {
                str(int(a)): _metricas_regresion_simple(
                    y_reg_test[anios_test_arr == a],
                    pred[anios_test_arr == a],
                    mae_naive_por_anio[int(a)],
                )
                for a in anios_unicos_test
            }
        m["donde_falla"] = DONDE_FALLA_REGRESION.get(nombre, "")
        resultados_reg[nombre] = m

    # Cobertura condicional HONESTA en test intacto (calibrada en val, medida en test)
    ic_inf_test, ic_sup_test = aplicar_intervalo_mondrian(preds_reg_test[mejor_reg], cal_mondrian)
    cobertura_test = evaluar_cobertura_condicional(y_reg_test, ic_inf_test, ic_sup_test)

    # Clasificacion en test intacto
    preds_clf_test: dict[str, np.ndarray] = {
        "naive_persistencia": (df_test["casos_dengue"] > df_test["umbral_brote"])
        .astype(float)
        .to_numpy(),
    }

    umbral_obj_test = df_test["target_umbral_brote"].to_numpy(dtype=float)
    for nombre, pred in series.pred_test.items():
        preds_clf_test[f"{nombre}_supera_umbral"] = prob_desde_conteo(pred, umbral_obj_test)

    clases_tv = np.unique(y_clf_tv)
    for nombre in ("regresion_logistica", "random_forest_clf", "hist_gradient_boosting_clf"):
        if len(clases_tv) < 2:
            preds_clf_test[nombre] = np.full(len(y_clf_test), float(clases_tv[0]))
        else:
            m_clf = construir_clasificador(nombre, n_train=len(df_tv))
            m_clf.fit(X_tv, y_clf_tv)
            preds_clf_test[nombre] = m_clf.predict_proba(X_test)[:, 1]

    resultados_clf: dict[str, dict[str, Any]] = {}
    for nombre, prob in preds_clf_test.items():
        m = _metricas_clasificacion_simple(y_clf_test, prob)
        if len(anios_unicos_test) > 1:
            m["por_anio"] = {
                str(int(a)): _metricas_clasificacion_simple(
                    y_clf_test[anios_test_arr == a],
                    prob[anios_test_arr == a],
                )
                for a in anios_unicos_test
            }
        m["donde_falla"] = DONDE_FALLA_CLASIFICACION.get(
            nombre,
            DONDE_FALLA_SERIE_COMO_ALERTA if nombre.endswith("_supera_umbral") else "",
        )
        resultados_clf[nombre] = m

    alerta_temprana = _evaluar_alerta_temprana_inicios(
        df_test=df_test,
        prob_brote=preds_clf_test[mejor_clf],
        casos_esp=preds_reg_test[mejor_reg],
        alertas_extra={
            nombre: series.pred_test[nombre] > umbral_obj_test
            for nombre in ("media_ponderada_4sem", "suavizamiento_exponencial", "holt_amortiguado", "holt_winters_log")
        },
    )
    ablacion = _ablacion_clima(
        df_tv=df_tv,
        df_test=df_test,
        cols_activas=cols_activas,
        mejor_clf=mejor_clf,
        prob_con_clima_full=preds_clf_test[mejor_clf],
    )

    reporte = {
        "particion_temporal": meta_split,
        "n_features": len(cols_activas),
        "tasa_brote_train": round(float(np.mean(y_clf_train)), 4),
        "tasa_brote_val": round(float(np.mean(y_clf_val)), 4),
        "tasa_brote_test": round(float(np.mean(y_clf_test)), 4),
        "regresion_casos": {
            "modelo_seleccionado_en_validacion": mejor_reg,
            "seleccion_validacion": val_reg_scores,
            "supera_naive_ultima_semana_test": resultados_reg[mejor_reg]["supera_baseline_naive"],
            "intervalo_mondrian_80": {
                "calibrado_en": "validacion",
                "evaluado_en": "test_intacto",
                "cuantiles_por_tramo": cal_mondrian.por_tramo,
                **cobertura_test,
            },
            "modelos_test": resultados_reg,
            "series_tiempo_seleccion_validacion": series.seleccion,
        },
        "clasificacion_brote": {
            "modelo_seleccionado_en_validacion": mejor_clf,
            "seleccion_validacion": val_clf_scores,
            "definicion_brote": (
                "Canal endemico Bortman / INS (Persona 3): casos en t+h > max(limite superior IC 95% "
                "alrededor de la media geometrica de los ultimos 7 anios previos en esa semana, 5)."
            ),
            "alerta_temprana_test": alerta_temprana,
            "modelos_test": resultados_clf,
        },
        "ablacion_clima_test": ablacion,
        "limitaciones_clave": LIMITACIONES_CLAVE,
    }

    return ResultadoEvaluacion(
        mejor_regresor=mejor_reg,
        mejor_clasificador=mejor_clf,
        calibracion_mondrian=cal_mondrian,
        reporte=reporte,
    )
