"""Metodos estadisticos clasicos de series de tiempo como referencia frente a los modelos ML.

Cada metodo se aplica POR MUNICIPIO sobre su propia serie semanal de casos y pronostica t + h
usando solo datos <= t (sin fuga). Todo esta vectorizado sobre una matriz periodo x municipio,
asi que recorrer ~1.100 municipios x ~1.000 semanas toma segundos y no requiere statsmodels.

Metodos:
- media_movil_{k}sem          : promedio simple de las ultimas k semanas.
- media_ponderada_{k}sem      : promedio con pesos lineales 1..k (la semana mas reciente pesa k).
- suavizamiento_exponencial   : SES; nivel = a*y + (1-a)*nivel.
- holt_amortiguado            : Holt con tendencia amortiguada (phi); evita extrapolar sin freno.
- holt_winters_log            : Holt-Winters aditivo sobre log1p(casos) con estacion anual
                                indexada por semana epidemiologica (la S53 comparte estado con
                                la S52). En log1p equivale a una estacionalidad multiplicativa y
                                admite semanas con 0 casos.

Los hiperparametros (a, b, g, phi) son GLOBALES (los mismos para todos los municipios) y se eligen
por MAE en validacion; el test no participa en la eleccion. Los metodos se actualizan en linea
semana a semana, asi que no hace falta reentrenar para el test.
"""
from __future__ import annotations

import warnings
from dataclasses import dataclass, field
from itertools import product
from typing import Any, Callable

import numpy as np
import pandas as pd

N_SLOTS_ESTACION = 52

GRILLA_SES = {"alpha": (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)}
GRILLA_HOLT = {"alpha": (0.2, 0.4, 0.6, 0.8), "beta": (0.02, 0.1, 0.3), "phi": (0.8, 0.9, 0.98)}
GRILLA_HW = {
    "alpha": (0.1, 0.3, 0.5, 0.7),
    "beta": (0.01, 0.05, 0.15),
    "gamma": (0.05, 0.15, 0.3),
    "phi": (0.8, 0.95),
}


@dataclass
class SerieMatriz:
    """Casos en matriz (periodo x municipio) y semana epidemiologica de cada periodo."""

    y: np.ndarray  # (T, M) float, NaN donde no hay dato
    periodos: np.ndarray  # (T,) periodo_idx consecutivos
    municipios: np.ndarray  # (M,)
    semana: np.ndarray  # (T + horizonte,) semana epi por periodo (extrapolada al final)

    def a_filas(self, pron: np.ndarray, df: pd.DataFrame) -> np.ndarray:
        """Devuelve, para cada fila de df, el pronostico hecho en su periodo t para su municipio."""
        fila = df["periodo_idx"].to_numpy(dtype=int) - int(self.periodos[0])
        col = pd.Index(self.municipios).get_indexer(df["cod_dane_municipio"])
        return pron[fila, col]


def construir_matriz(df: pd.DataFrame, horizonte: int) -> SerieMatriz:
    tabla = df.pivot_table(
        index="periodo_idx", columns="cod_dane_municipio", values="casos_dengue", aggfunc="first"
    )
    p0, p1 = int(tabla.index.min()), int(tabla.index.max())
    tabla = tabla.reindex(range(p0, p1 + 1))

    sem = (
        df.drop_duplicates("periodo_idx").set_index("periodo_idx")["semana_epi"].reindex(range(p0, p1 + 1))
    )
    semana = sem.to_numpy(dtype=float)
    # Rellena huecos y extiende h semanas al final avanzando una semana cada vez
    extendida = np.empty(len(semana) + horizonte)
    extendida[: len(semana)] = semana
    for i in range(len(extendida)):
        if i >= len(semana) or not np.isfinite(extendida[i]):
            prev = extendida[i - 1] if i > 0 else 1.0
            extendida[i] = 1.0 if prev >= 52 else prev + 1.0
    return SerieMatriz(
        y=tabla.to_numpy(dtype=float),
        periodos=np.arange(p0, p1 + 1),
        municipios=tabla.columns.to_numpy(),
        semana=extendida.astype(int),
    )


# ---------------------------------------------------------------------------
# Pronosticadores: reciben y (T, M) y devuelven pron (T, M) = pronostico de t + h hecho en t
# ---------------------------------------------------------------------------


def media_ponderada(y: np.ndarray, k: int, lineal: bool) -> np.ndarray:
    """Promedio (simple o con pesos 1..k) de las ultimas k semanas observadas, ignorando NaN."""
    num = np.zeros_like(y)
    den = np.zeros_like(y)
    for i in range(k):
        w = float(k - i) if lineal else 1.0
        desplazada = np.full_like(y, np.nan)
        desplazada[i:] = y[: len(y) - i] if i else y
        ok = np.isfinite(desplazada)
        num += np.where(ok, desplazada * w, 0.0)
        den += np.where(ok, w, 0.0)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(den > 0, num / den, np.nan)


def suavizamiento_exponencial(y: np.ndarray, alpha: float) -> np.ndarray:
    pron = np.full_like(y, np.nan)
    nivel = np.full(y.shape[1], np.nan)
    for t in range(len(y)):
        obs = y[t]
        ok = np.isfinite(obs)
        nuevo = np.where(np.isfinite(nivel), alpha * obs + (1 - alpha) * nivel, obs)
        nivel = np.where(ok, nuevo, nivel)
        pron[t] = nivel
    return pron


def holt_amortiguado(y: np.ndarray, alpha: float, beta: float, phi: float, horizonte: int) -> np.ndarray:
    pron = np.full_like(y, np.nan)
    m = y.shape[1]
    nivel = np.full(m, np.nan)
    tend = np.zeros(m)
    factor_h = sum(phi**i for i in range(1, horizonte + 1))
    for t in range(len(y)):
        obs = y[t]
        ok = np.isfinite(obs)
        ini = ok & ~np.isfinite(nivel)
        previsto = nivel + phi * tend
        n_nuevo = alpha * obs + (1 - alpha) * previsto
        t_nuevo = beta * (n_nuevo - nivel) + (1 - beta) * phi * tend
        actualiza = ok & ~ini
        nivel = np.where(actualiza, n_nuevo, np.where(ini, obs, np.where(np.isfinite(nivel), previsto, nivel)))
        tend = np.where(actualiza, t_nuevo, np.where(ini, 0.0, phi * tend))
        pron[t] = np.clip(nivel + factor_h * tend, 0.0, None)
    return pron


def holt_winters_log(
    y: np.ndarray,
    semana: np.ndarray,
    alpha: float,
    beta: float,
    gamma: float,
    phi: float,
    horizonte: int,
) -> np.ndarray:
    """Holt-Winters aditivo amortiguado sobre log1p(y); estacion = semana epidemiologica."""
    z = np.log1p(np.clip(y, 0.0, None))
    T, m = z.shape
    slot = np.minimum(semana, N_SLOTS_ESTACION) - 1

    # Inicializacion con los dos primeros anios (o lo que haya): nivel medio y desvio por semana
    n_ini = min(T, 2 * N_SLOTS_ESTACION)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        nivel = np.nanmean(z[:n_ini], axis=0)
        estacion = np.zeros((N_SLOTS_ESTACION, m))
        for s in range(N_SLOTS_ESTACION):
            filas = np.where(slot[:n_ini] == s)[0]
            if len(filas):
                estacion[s] = np.nanmean(z[filas] - nivel, axis=0)
    estacion = np.nan_to_num(estacion)
    estacion -= estacion.mean(axis=0)  # que la estacion sume 0 y no absorba el nivel
    nivel = np.where(np.isfinite(nivel), nivel, np.nan)
    tend = np.zeros(m)
    factor_h = sum(phi**i for i in range(1, horizonte + 1))

    pron = np.full_like(z, np.nan)
    for t in range(T):
        obs = z[t]
        s_t = slot[t]
        ok = np.isfinite(obs) & np.isfinite(nivel)
        ini = np.isfinite(obs) & ~np.isfinite(nivel)
        e_old = estacion[s_t]
        previsto = nivel + phi * tend
        n_nuevo = alpha * (obs - e_old) + (1 - alpha) * previsto
        t_nuevo = beta * (n_nuevo - nivel) + (1 - beta) * phi * tend
        e_nuevo = gamma * (obs - n_nuevo) + (1 - gamma) * e_old

        nivel = np.where(ok, n_nuevo, np.where(ini, obs - e_old, previsto))
        tend = np.where(ok, t_nuevo, np.where(ini, 0.0, phi * tend))
        estacion[s_t] = np.where(ok, e_nuevo, e_old)
        pron[t] = nivel + factor_h * tend + estacion[slot[t + horizonte]]
    return np.clip(np.expm1(pron), 0.0, None)


# ---------------------------------------------------------------------------
# Seleccion en validacion y prediccion para el test
# ---------------------------------------------------------------------------


@dataclass
class ResultadoSeries:
    pred_val: dict[str, np.ndarray] = field(default_factory=dict)
    pred_test: dict[str, np.ndarray] = field(default_factory=dict)
    seleccion: dict[str, Any] = field(default_factory=dict)


def _mae(y_true: np.ndarray, pred: np.ndarray, respaldo: np.ndarray) -> float:
    p = np.where(np.isfinite(pred), pred, respaldo)
    return float(np.mean(np.abs(y_true - p)))


def evaluar_series_tiempo(
    df_valid: pd.DataFrame,
    df_val: pd.DataFrame,
    df_test: pd.DataFrame,
    horizonte: int,
) -> ResultadoSeries:
    """Elige hiperparametros en validacion y devuelve pronosticos para val y test.

    Donde un metodo no tiene aun historia suficiente (NaN) se usa el naive (ultima semana),
    igual que hacen las referencias ya existentes.
    """
    mat = construir_matriz(df_valid, horizonte)
    y_val = df_val["target_casos"].to_numpy(dtype=float)
    naive_val = df_val["casos_dengue"].to_numpy(dtype=float)
    naive_test = df_test["casos_dengue"].to_numpy(dtype=float)
    res = ResultadoSeries()

    def _registrar(nombre: str, pron: np.ndarray, params: dict[str, Any] | None, mae_val: float) -> None:
        pv = mat.a_filas(pron, df_val)
        pt = mat.a_filas(pron, df_test)
        res.pred_val[nombre] = np.where(np.isfinite(pv), pv, naive_val)
        res.pred_test[nombre] = np.where(np.isfinite(pt), pt, naive_test)
        res.seleccion[nombre] = {"parametros": params or {}, "mae_validacion": round(mae_val, 4)}

    for k in (8, 12):
        pron = media_ponderada(mat.y, k, lineal=False)
        _registrar(f"media_movil_{k}sem", pron, {"ventana": k}, _mae(y_val, mat.a_filas(pron, df_val), naive_val))
    for k in (4, 8):
        pron = media_ponderada(mat.y, k, lineal=True)
        _registrar(
            f"media_ponderada_{k}sem",
            pron,
            {"ventana": k, "pesos": f"lineales 1..{k}"},
            _mae(y_val, mat.a_filas(pron, df_val), naive_val),
        )

    def _buscar(nombre: str, grilla: dict[str, tuple], fn: Callable[..., np.ndarray]) -> None:
        mejor: tuple[float, dict[str, Any], np.ndarray] | None = None
        claves = list(grilla)
        for valores in product(*(grilla[c] for c in claves)):
            params = dict(zip(claves, valores))
            pron = fn(**params)
            mae = _mae(y_val, mat.a_filas(pron, df_val), naive_val)
            if mejor is None or mae < mejor[0]:
                mejor = (mae, params, pron)
        assert mejor is not None
        _registrar(nombre, mejor[2], mejor[1], mejor[0])

    _buscar("suavizamiento_exponencial", GRILLA_SES, lambda alpha: suavizamiento_exponencial(mat.y, alpha))
    _buscar(
        "holt_amortiguado",
        GRILLA_HOLT,
        lambda alpha, beta, phi: holt_amortiguado(mat.y, alpha, beta, phi, horizonte),
    )
    _buscar(
        "holt_winters_log",
        GRILLA_HW,
        lambda alpha, beta, gamma, phi: holt_winters_log(mat.y, mat.semana, alpha, beta, gamma, phi, horizonte),
    )
    return res


def prob_desde_conteo(casos_esp: np.ndarray, umbral: np.ndarray) -> np.ndarray:
    """Convierte un pronostico de casos en un puntaje [0, 1] de brote: c / (c + umbral).

    Vale 0.5 justo cuando el pronostico iguala el umbral del canal endemico, asi que el corte
    estandar de 0.5 equivale a 'pronostico > umbral'. Sirve para PR-AUC/F1, pero NO es una
    probabilidad calibrada (su Brier no es comparable con el de los clasificadores).
    """
    c = np.clip(np.asarray(casos_esp, dtype=float), 0.0, None)
    u = np.clip(np.asarray(umbral, dtype=float), 1e-9, None)
    return c / (c + u)
