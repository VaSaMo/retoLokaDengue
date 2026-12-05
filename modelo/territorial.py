"""Entrenamiento, prediccion territorial y generacion del contrato JSON (P5 -> P4)."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from modelo.config import (
    HORIZONTE_SEMANAS,
    MIN_SEMANAS_HISTORICAS,
    UMBRAL_MIN_CASOS_BROTE,
    UMBRAL_PROB_ALTO,
    UMBRAL_PROB_MEDIO,
    VERSION_MODELO,
)
from modelo.divipola import nombre_municipio
from modelo.evaluacion import (
    aplicar_intervalo_mondrian,
    construir_clasificador,
    construir_regresor,
    evaluar_modelos_territoriales,
)
from modelo.features import preparar_dataset
from scripts.semana_epi import semanas_en_anio

_RAIZ = Path(__file__).resolve().parent.parent


def sumar_semanas_epi(anio: int, semana_epi: int, delta: int) -> tuple[int, int]:
    """Suma semanas epidemiologicas usando el calendario MMWR oficial de scripts/semana_epi.py."""
    a, s = int(anio), int(semana_epi) + int(delta)
    while s > semanas_en_anio(a):
        s -= semanas_en_anio(a)
        a += 1
    return a, s
_JSON_PRECALCULADO = _RAIZ / "data/predicciones/territoriales.json"
_METRICAS_PRECALCULADAS = _RAIZ / "modelo/metricas_evaluacion.json"
_CACHE_MEMORIA: dict[tuple[str, str], dict[str, Any]] = {}


def _huella_archivo(ruta: Path) -> str:
    """Huella rapida y determinista (tamano + SHA-256 de cabecera y cola) en <1 ms."""
    st = ruta.stat()
    h = hashlib.sha256()
    h.update(str(st.st_size).encode("ascii"))
    with ruta.open("rb") as f:
        h.update(f.read(65536))
        if st.st_size > 65536:
            f.seek(max(0, st.st_size - 65536))
            h.update(f.read(65536))
    return h.hexdigest()[:16]


def _formatear_fuente_datos(oro_path: Path, anio: int, semana_epi: int) -> str:
    """Cadena reproducible de trazabilidad (independiente de mtime del clon de git)."""
    posix = oro_path.as_posix()
    if "lakehouse/" in posix:
        rel = posix.split("lakehouse/")[-1]
    elif "entrega_modelo/" in posix:
        rel = "entrega_modelo/" + posix.split("entrega_modelo/")[-1]
    else:
        rel = oro_path.name
    return f"{rel}@{anio}-S{semana_epi:02d}"


def _clasificar_nivel(
    prob_brote: float,
    casos_esperados: int,
    umbral_brote: float,
    media_geom_7a: float,
) -> str:
    """Fuente unica de verdad para el semaforo territorial (P5 decide cortes)."""
    if prob_brote >= UMBRAL_PROB_ALTO or (
        casos_esperados > umbral_brote and casos_esperados >= UMBRAL_MIN_CASOS_BROTE
    ):
        return "alto"
    if prob_brote >= UMBRAL_PROB_MEDIO or (
        casos_esperados > media_geom_7a and casos_esperados >= 3
    ):
        return "medio"
    return "bajo"


def _calcular_confianza(
    semanas_historia: int,
    cobertura_clima_4s: float,
    casos_esperados: int,
    intervalo_casos: list[int],
    cv_reciente: float,
) -> str:
    """Evalua confianza operativa informativa usando incertidumbre Mondrian, estabilidad y clima."""
    ancho = intervalo_casos[1] - intervalo_casos[0]
    ancho_rel = ancho / max(casos_esperados, 5)

    puntaje = 0
    # 1. Profundidad historica
    if semanas_historia >= 104:
        puntaje += 2
    elif semanas_historia >= 26:
        puntaje += 1

    # 2. Precision del intervalo Mondrian
    if ancho_rel <= 0.65:
        puntaje += 2
    elif ancho_rel <= 1.25:
        puntaje += 1
    else:
        puntaje -= 1

    # 3. Estabilidad reciente (baja volatilidad -> mayor confianza)
    if np.isfinite(cv_reciente):
        if cv_reciente <= 0.45:
            puntaje += 1
        elif cv_reciente >= 1.0:
            puntaje -= 1

    # 4. Cobertura de estaciones climaticas IDEAM
    if cobertura_clima_4s >= 0.75:
        puntaje += 1

    if puntaje >= 4:
        return "alta"
    if puntaje >= 2:
        return "media"
    return "baja"


def _cobertura_clima_reciente(df: pd.DataFrame, periodo_max: int) -> dict[str, float]:
    reciente = df[df["periodo_idx"] >= periodo_max - 3]
    if "n_estaciones" not in reciente.columns:
        return {}
    cov = (
        reciente.assign(
            _ok=(pd.to_numeric(reciente["n_estaciones"], errors="coerce").fillna(0) > 0).astype(float)
        )
        .groupby("cod_dane_municipio")["_ok"]
        .mean()
    )
    return {str(k): float(v) for k, v in cov.items()}


def entrenar_y_predecir(
    oro_path: str | Path,
    horizonte: int = HORIZONTE_SEMANAS,
    guardar_metricas_en: str | Path | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Entrena, evalua en 3 vias (train/val/test) y genera el dict territorial segun contrato P4."""
    ruta = Path(oro_path)
    if not ruta.exists():
        raise FileNotFoundError(f"No se encontro la tabla oro en: {ruta}")

    huella = _huella_archivo(ruta)
    df_oro = pd.read_parquet(ruta)
    df, feature_cols = preparar_dataset(df_oro, horizonte=horizonte)

    df_valid = df[df["target_casos"].notna()].copy()
    if df_valid.empty:
        raise ValueError("No hay suficientes semanas para construir objetivos con el horizonte pedido.")

    # 1. Evaluacion temporal estricta en 3 vias + calibracion Mondrian en validacion
    eval_res = evaluar_modelos_territoriales(df_valid, feature_cols, horizonte=horizonte)

    # 2. Reentrenamiento final con todas las filas etiquetadas para el pronostico mas reciente
    cols_activas = [c for c in feature_cols if df_valid[c].notna().any()]
    X_all = df_valid[cols_activas]
    y_reg_all = df_valid["target_casos"].to_numpy(dtype=float)
    y_clf_all = df_valid["target_brote"].to_numpy(dtype=int)

    reg_final = construir_regresor(eval_res.mejor_regresor, n_train=len(df_valid))
    reg_final.fit(X_all, y_reg_all)

    clases_all = np.unique(y_clf_all)
    if len(clases_all) < 2:
        clf_final = None
        prob_constante = float(clases_all[0])
    else:
        clf_final = construir_clasificador(eval_res.mejor_clasificador, n_train=len(df_valid))
        clf_final.fit(X_all, y_clf_all)
        prob_constante = None

    # 3. Predicciones para la ultima semana observada (horizonte: +horizonte semanas)
    periodo_max = int(df["periodo_idx"].max())
    ultimo_meta = df[df["periodo_idx"] == periodo_max][["anio", "semana_epi"]].iloc[0]
    anio_actual = int(ultimo_meta["anio"])
    semana_actual = int(ultimo_meta["semana_epi"])

    cov_clima = _cobertura_clima_reciente(df, periodo_max)
    ultimas_por_mpio = (
        df.sort_values(["cod_dane_municipio", "periodo_idx"])
        .groupby("cod_dane_municipio", as_index=False)
        .tail(1)
        .reset_index(drop=True)
    )

    suficientes_mask = (
        (ultimas_por_mpio["periodo_idx"] == periodo_max)
        & (ultimas_por_mpio["semanas_historia"] >= MIN_SEMANAS_HISTORICAS)
        & (ultimas_por_mpio["casos_dengue"].notna())
    )

    preds_reg = np.full(len(ultimas_por_mpio), np.nan)
    preds_prob = np.full(len(ultimas_por_mpio), np.nan)
    ic_inf_arr = np.full(len(ultimas_por_mpio), np.nan)
    ic_sup_arr = np.full(len(ultimas_por_mpio), np.nan)

    if suficientes_mask.any():
        X_inf = ultimas_por_mpio.loc[suficientes_mask, cols_activas]
        y_hat = np.clip(reg_final.predict(X_inf), 0.0, None)
        lo_arr, hi_arr = aplicar_intervalo_mondrian(y_hat, eval_res.calibracion_mondrian)

        preds_reg[suficientes_mask] = y_hat
        ic_inf_arr[suficientes_mask] = lo_arr
        ic_sup_arr[suficientes_mask] = hi_arr

        if clf_final is not None:
            preds_prob[suficientes_mask] = np.clip(clf_final.predict_proba(X_inf)[:, 1], 0.0, 1.0)
        else:
            preds_prob[suficientes_mask] = prob_constante

    municipios_out: list[dict[str, Any]] = []
    for idx, row in ultimas_por_mpio.iterrows():
        cod = str(row["cod_dane_municipio"])
        nom = nombre_municipio(cod)
        suf = bool(suficientes_mask.iloc[idx])
        en_ultimo = int(row["periodo_idx"]) == periodo_max
        casos_ult = (
            int(round(float(row["casos_dengue"])))
            if en_ultimo and pd.notna(row["casos_dengue"])
            else None
        )

        if not suf:
            municipios_out.append(
                {
                    "cod_dane_municipio": cod,
                    "nombre": nom,
                    "prob_brote": None,
                    "nivel": "sin_datos",
                    "casos_esperados": None,
                    "intervalo_casos": None,
                    "casos_ultima_semana": casos_ult,
                    "datos_suficientes": False,
                    "confianza": "baja",
                }
            )
            continue

        casos_esp = int(round(float(preds_reg[idx])))
        ic_inf = int(ic_inf_arr[idx])
        ic_sup = int(ic_sup_arr[idx])
        prob = round(float(preds_prob[idx]), 2)

        nivel = _clasificar_nivel(
            prob_brote=prob,
            casos_esperados=casos_esp,
            umbral_brote=float(row["umbral_brote"]),
            media_geom_7a=float(row["media_geom_7a"]),
        )

        ma4 = float(row["casos_ma4"]) if pd.notna(row["casos_ma4"]) else 0.0
        std4 = float(row["casos_std4"]) if pd.notna(row["casos_std4"]) else 0.0
        cv_rec = std4 / max(ma4, 1.0)

        confianza = _calcular_confianza(
            semanas_historia=int(row["semanas_historia"]),
            cobertura_clima_4s=cov_clima.get(cod, 0.0),
            casos_esperados=casos_esp,
            intervalo_casos=[ic_inf, ic_sup],
            cv_reciente=cv_rec,
        )

        municipios_out.append(
            {
                "cod_dane_municipio": cod,
                "nombre": nom,
                "prob_brote": prob,
                "nivel": nivel,
                "casos_esperados": casos_esp,
                "intervalo_casos": [ic_inf, ic_sup],
                "casos_ultima_semana": casos_ult,
                "datos_suficientes": True,
                "confianza": confianza,
            }
        )

    orden_nivel = {"alto": 0, "medio": 1, "bajo": 2, "sin_datos": 3, None: 3}
    municipios_out.sort(
        key=lambda m: (
            0 if m["datos_suficientes"] else 1,
            orden_nivel.get(m["nivel"], 3),
            -(m["prob_brote"] if m["prob_brote"] is not None else -1.0),
            -(m["casos_esperados"] if m["casos_esperados"] is not None else -1),
            m["cod_dane_municipio"],
        )
    )

    anio_objetivo, semana_objetivo = sumar_semanas_epi(anio_actual, semana_actual, horizonte)
    generado_en = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    fuente_datos = _formatear_fuente_datos(ruta, anio_actual, semana_actual)

    resultado_json: dict[str, Any] = {
        "generado_en": generado_en,
        "version_modelo": VERSION_MODELO,
        "fuente_datos": fuente_datos,
        "anio": anio_actual,
        "semana_epi": semana_actual,
        "anio_objetivo": anio_objetivo,
        "semana_epi_objetivo": semana_objetivo,
        "horizonte_semanas": int(horizonte),
        "municipios": municipios_out,
    }

    reporte_metricas: dict[str, Any] = {
        "generado_en": generado_en,
        "version_modelo": VERSION_MODELO,
        "fuente_datos": fuente_datos,
        "huella_fuente": huella,
        "es_datos_prueba": "_prueba" in ruta.as_posix(),
        "anio": anio_actual,
        "semana_epi": semana_actual,
        "anio_objetivo": anio_objetivo,
        "semana_epi_objetivo": semana_objetivo,
        "n_municipios_total": len(municipios_out),
        "n_municipios_datos_suficientes": sum(1 for m in municipios_out if m["datos_suficientes"]),
        "horizonte_semanas": int(horizonte),
        **eval_res.reporte,
    }

    if guardar_metricas_en is not None:
        destino_m = Path(guardar_metricas_en)
        destino_m.parent.mkdir(parents=True, exist_ok=True)
        with destino_m.open("w", encoding="utf-8") as f:
            json.dump(reporte_metricas, f, ensure_ascii=False, indent=2)

    _CACHE_MEMORIA[(huella, VERSION_MODELO)] = resultado_json
    return resultado_json, reporte_metricas


def _cargar_cache_disco(huella: str) -> dict[str, Any] | None:
    """Devuelve data/predicciones/territoriales.json si coincide huella y version (evita reentrenar)."""
    if not _JSON_PRECALCULADO.exists() or not _METRICAS_PRECALCULADAS.exists():
        return None
    try:
        with _METRICAS_PRECALCULADAS.open("r", encoding="utf-8") as fm:
            meta = json.load(fm)
        if meta.get("huella_fuente") != huella or meta.get("version_modelo") != VERSION_MODELO:
            return None
        with _JSON_PRECALCULADO.open("r", encoding="utf-8") as fj:
            data = json.load(fj)
        if data.get("version_modelo") != VERSION_MODELO:
            return None
        return data
    except (OSError, json.JSONDecodeError):
        return None


def predecir_territorio(oro_path: str, *, forzar_reentreno: bool = False) -> dict[str, Any]:
    """Interfaz publica in-process solicitada por P4 (rapida con cache; reentrena solo si cambia la fuente)."""
    ruta = Path(oro_path)
    if not ruta.exists():
        raise FileNotFoundError(f"No se encontro la tabla oro en: {ruta}")

    huella = _huella_archivo(ruta)
    clave = (huella, VERSION_MODELO)

    if not forzar_reentreno:
        if clave in _CACHE_MEMORIA:
            return _CACHE_MEMORIA[clave]
        en_disco = _cargar_cache_disco(huella)
        if en_disco is not None:
            _CACHE_MEMORIA[clave] = en_disco
            return en_disco

    predicciones, _ = entrenar_y_predecir(oro_path=ruta)
    return predicciones
