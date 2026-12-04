"""Ingenieria de variables y objetivos sin fuga temporal (zero data leakage).

Principio clave:
- Definicion de brote acordada con Persona 3 (metodo Bortman / INS):
  Para cada (cod_dane_municipio, semana_epi) en el anio Y, se toman los ultimos 7 anios previos
  [Y-7, Y-1] sobre z = ln(casos + 1), se calcula la media geometrica expm1(mean_z) y el limite
  superior del IC 95% (t de Student con n-1 grados de libertad):
      ic95_sup = expm1(mean_z + t_{0.975, n-1} * std_z / sqrt(n))
  Un brote ocurre cuando casos > max(ic95_sup, UMBRAL_MIN_CASOS_BROTE).
- Excluye `casos_dengue_grave`, `casos_mortalidad` (nulos en 2025) y `semanas_historia`.
- Todas las features usan estrictamente informacion <= t para predecir t + h (h = 2).
"""
from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd
from scipy.stats import t as student_t

from modelo.config import (
    COLUMNAS_EXCLUIDAS_FEATURES,
    COLUMNAS_MINIMAS_ORO,
    HORIZONTE_SEMANAS,
    NIVEL_IC_BROTE,
    UMBRAL_MIN_CASOS_BROTE,
    VENTANA_CANAL_ANIOS,
)


def validar_entrada_oro(df: pd.DataFrame) -> None:
    faltan = [c for c in COLUMNAS_MINIMAS_ORO if c not in df.columns]
    if faltan:
        raise ValueError(f"La tabla de entrada no cumple el contrato; faltan columnas: {faltan}")
    if df.empty:
        raise ValueError("La tabla de entrada esta vacia.")


def _calcular_canal_bortman_sin_fuga(df: pd.DataFrame) -> pd.DataFrame:
    """Calcula media geometrica e IC 95% superior por (municipio, semana_epi) usando 7 anios previos.

    - Semana 53 (solo ocurre cada ~5-6 anios) usa la referencia historica de semana 52 para contar
      con 7 observaciones previas consistentes.
    - Para el primer anio de un municipio (cuando n < 2 anios previos en esa semana), usa ventana
      creciente estrictamente <= t sobre z = ln(casos + 1) para garantizar cero fuga del futuro.
    """
    base = df[["cod_dane_municipio", "anio", "semana_epi", "casos_dengue"]].copy()
    base["sem_ref"] = np.minimum(base["semana_epi"], 52)

    con = duckdb.connect()
    con.register("t_casos", base[["cod_dane_municipio", "anio", "sem_ref", "casos_dengue"]])

    por_sem = con.execute(
        f"""
        WITH llaves AS (
            SELECT DISTINCT cod_dane_municipio, anio, sem_ref FROM t_casos
        )
        SELECT
            l.cod_dane_municipio,
            l.anio,
            l.sem_ref,
            COUNT(h.casos_dengue) AS n_prev,
            AVG(LN(h.casos_dengue + 1.0)) AS mean_z,
            STDDEV_SAMP(LN(h.casos_dengue + 1.0)) AS std_z
        FROM llaves l
        LEFT JOIN t_casos h
          ON h.cod_dane_municipio = l.cod_dane_municipio
         AND h.sem_ref = l.sem_ref
         AND h.anio < l.anio
         AND h.anio >= l.anio - {VENTANA_CANAL_ANIOS}
        GROUP BY l.cod_dane_municipio, l.anio, l.sem_ref
        """
    ).df()
    con.close()

    q_alpha = 0.5 + NIVEL_IC_BROTE / 2.0  # 0.975 para IC 95%
    n_arr = por_sem["n_prev"].to_numpy(dtype=float)
    mean_arr = por_sem["mean_z"].to_numpy(dtype=float)
    std_arr = por_sem["std_z"].fillna(0.0).to_numpy(dtype=float)

    valido_t = n_arr >= 2
    df_t = np.where(valido_t, np.maximum(n_arr - 1.0, 1.0), 1.0)
    t_crit = np.where(valido_t, student_t.ppf(q_alpha, df_t), np.nan)
    se = np.where(valido_t, std_arr / np.sqrt(np.maximum(n_arr, 1.0)), np.nan)

    por_sem["gm_prev"] = np.where(n_arr >= 1, np.expm1(np.clip(mean_arr, 0.0, 15.0)), np.nan)
    por_sem["ic95_prev"] = np.where(
        valido_t,
        np.expm1(np.clip(mean_arr + t_crit * se, 0.0, 15.0)),
        np.nan,
    )

    merged = df.assign(_sem_ref=np.minimum(df["semana_epi"], 52)).merge(
        por_sem[["cod_dane_municipio", "anio", "sem_ref", "gm_prev", "ic95_prev"]],
        left_on=["cod_dane_municipio", "anio", "_sem_ref"],
        right_on=["cod_dane_municipio", "anio", "sem_ref"],
        how="left",
    )

    # Respaldo solo para filas con < 2 anios previos en esa semana (anios iniciales / _prueba):
    # ventana creciente estrictamente <= t sobre z = ln(casos + 1)
    sin_ic = merged["ic95_prev"].isna()
    if sin_ic.any():
        sub = merged.loc[sin_ic, ["cod_dane_municipio", "casos_dengue"]].copy()
        sub["z"] = np.log1p(sub["casos_dengue"])
        g_sub = sub.groupby("cod_dane_municipio")["z"]
        exp_mean = g_sub.expanding(min_periods=1).mean().reset_index(level=0, drop=True)
        exp_std = g_sub.expanding(min_periods=2).std().fillna(0.0).reset_index(level=0, drop=True)
        exp_n = g_sub.expanding(min_periods=1).count().reset_index(level=0, drop=True)
        t_exp = np.where(exp_n >= 2, student_t.ppf(q_alpha, np.maximum(exp_n - 1.0, 1.0)), 1.96)
        se_exp = exp_std / np.sqrt(np.maximum(exp_n, 1.0))

        merged.loc[sin_ic, "gm_prev"] = merged.loc[sin_ic, "gm_prev"].fillna(
            np.expm1(np.clip(exp_mean, 0.0, 15.0))
        )
        merged.loc[sin_ic, "ic95_prev"] = np.expm1(np.clip(exp_mean + t_exp * se_exp, 0.0, 15.0))

    merged["media_geom_7a"] = merged["gm_prev"].fillna(0.0).astype("float64")
    merged["ic95_sup_7a"] = merged["ic95_prev"].fillna(0.0).astype("float64")
    merged["umbral_brote"] = np.maximum(merged["ic95_sup_7a"], UMBRAL_MIN_CASOS_BROTE)
    return merged.drop(columns=["_sem_ref", "sem_ref", "gm_prev", "ic95_prev"])


def _agregar_contexto_espacial_sin_fuga(df: pd.DataFrame) -> pd.DataFrame:
    """Agrega senal departamental y nacional en la semana t (estrictamente <= t)."""
    dpto = df["cod_dane_municipio"].str.slice(0, 2)
    tmp = pd.DataFrame(
        {
            "cod_dpto": dpto,
            "periodo_idx": df["periodo_idx"],
            "casos_dengue": df["casos_dengue"],
        }
    )

    dpto_sem = (
        tmp.groupby(["cod_dpto", "periodo_idx"], as_index=False)["casos_dengue"]
        .sum()
        .rename(columns={"casos_dengue": "dpto_casos_sem"})
        .sort_values(["cod_dpto", "periodo_idx"])
    )
    dpto_sem["dpto_casos_ma4"] = (
        dpto_sem.groupby("cod_dpto")["dpto_casos_sem"]
        .rolling(window=4, min_periods=1)
        .mean()
        .reset_index(level=0, drop=True)
    )
    dpto_sem["dpto_tendencia"] = (dpto_sem["dpto_casos_sem"] + 1.0) / (
        dpto_sem["dpto_casos_ma4"] + 1.0
    )

    nac_sem = (
        tmp.groupby("periodo_idx", as_index=False)["casos_dengue"]
        .sum()
        .rename(columns={"casos_dengue": "nacional_casos_sem"})
        .sort_values("periodo_idx")
    )
    nac_sem["nacional_casos_ma4"] = nac_sem["nacional_casos_sem"].rolling(4, min_periods=1).mean()
    nac_sem["nacional_tendencia"] = (nac_sem["nacional_casos_sem"] + 1.0) / (
        nac_sem["nacional_casos_ma4"] + 1.0
    )

    df = df.assign(_cod_dpto=dpto)
    df = df.merge(
        dpto_sem[["cod_dpto", "periodo_idx", "dpto_casos_sem", "dpto_tendencia"]],
        left_on=["_cod_dpto", "periodo_idx"],
        right_on=["cod_dpto", "periodo_idx"],
        how="left",
    ).drop(columns=["_cod_dpto", "cod_dpto"])
    df = df.merge(
        nac_sem[["periodo_idx", "nacional_casos_sem", "nacional_tendencia"]],
        on="periodo_idx",
        how="left",
    )
    return df


def _agregar_misma_semana_anio_anterior(df: pd.DataFrame) -> pd.DataFrame:
    """Agrega casos de la misma semana epidemiologica del anio anterior (sin desfase por anios de 53 sem)."""
    prev = df[["cod_dane_municipio", "anio", "semana_epi", "casos_dengue"]].copy()
    prev["anio"] = prev["anio"] + 1
    prev = prev.rename(columns={"casos_dengue": "casos_lag52"})
    return df.merge(prev, on=["cod_dane_municipio", "anio", "semana_epi"], how="left")


def preparar_dataset(
    df_oro: pd.DataFrame,
    horizonte: int = HORIZONTE_SEMANAS,
) -> tuple[pd.DataFrame, list[str]]:
    """Prepara features (conocidas en t) y objetivos (en t + horizonte) sin fuga de datos."""
    validar_entrada_oro(df_oro)

    df = df_oro.copy()
    df["cod_dane_municipio"] = df["cod_dane_municipio"].astype(str).str.strip().str.zfill(5)
    df["anio"] = df["anio"].astype(int)
    df["semana_epi"] = df["semana_epi"].astype(int)
    df["casos_dengue"] = pd.to_numeric(df["casos_dengue"], errors="coerce").fillna(0.0).astype("float64")
    if "poblacion" in df.columns:
        df["poblacion"] = pd.to_numeric(df["poblacion"], errors="coerce").astype("float64")

    df = df.sort_values(["cod_dane_municipio", "anio", "semana_epi"]).reset_index(drop=True)

    # Indice temporal global estrictamente creciente
    periodos = (
        df[["anio", "semana_epi"]]
        .drop_duplicates()
        .sort_values(["anio", "semana_epi"])
        .reset_index(drop=True)
    )
    periodos["periodo_idx"] = np.arange(len(periodos), dtype=int)
    df = df.merge(periodos, on=["anio", "semana_epi"], how="left")

    # Profundidad historica acumulada por municipio (usada solo para datos_suficientes, NO como feature)
    df["semanas_historia"] = df.groupby("cod_dane_municipio").cumcount() + 1

    # Canal endemico Bortman / INS (media geometrica + limite superior IC 95% de 7 anios previos)
    df = _calcular_canal_bortman_sin_fuga(df)

    # Estacionalidad ciclica
    angulo = 2.0 * np.pi * df["semana_epi"] / 52.18
    df["sin_semana"] = np.sin(angulo)
    df["cos_semana"] = np.cos(angulo)

    # Rezagos de casos 1..8 y misma semana epidemiologica del anio anterior (exacto en anios de 53 sem)
    g = df.groupby("cod_dane_municipio", sort=False)
    for k in range(1, 9):
        col = f"casos_lag{k}"
        if col not in df.columns:
            df[col] = g["casos_dengue"].shift(k)

    df = _agregar_misma_semana_anio_anterior(df)

    g = df.groupby("cod_dane_municipio", sort=False)
    if "casos_ma4" not in df.columns:
        df["casos_ma4"] = (
            g["casos_dengue"]
            .rolling(window=4, min_periods=1)
            .mean()
            .reset_index(level=0, drop=True)
        )
    df["casos_ma8"] = (
        g["casos_dengue"]
        .rolling(window=8, min_periods=1)
        .mean()
        .reset_index(level=0, drop=True)
    )
    df["casos_ma12"] = (
        g["casos_dengue"]
        .rolling(window=12, min_periods=1)
        .mean()
        .reset_index(level=0, drop=True)
    )

    # Variables derivadas epidemiologicas (estrictamente <= t)
    df["delta_casos_1s"] = df["casos_dengue"] - df["casos_lag1"]
    df["delta_casos_2s"] = df["casos_dengue"] - df["casos_lag2"]
    df["delta_casos_4s"] = df["casos_dengue"] - df["casos_lag4"]
    df["aceleracion_casos"] = (df["casos_dengue"] - df["casos_lag1"]) - (
        df["casos_lag1"] - df["casos_lag2"]
    )
    df["tendencia_casos"] = (df["casos_dengue"] + 1.0) / (df["casos_ma4"].fillna(0.0) + 1.0)
    df["tendencia_onda_12s"] = (df["casos_ma4"].fillna(0.0) + 1.0) / (
        df["casos_ma12"].fillna(0.0) + 1.0
    )
    df["ratio_vs_umbral"] = (df["casos_dengue"] + 1.0) / (df["umbral_brote"] + 1.0)
    df["ratio_vs_media_geom"] = (df["casos_dengue"] + 1.0) / (df["media_geom_7a"] + 1.0)
    df["casos_std4"] = (
        g["casos_dengue"]
        .rolling(window=4, min_periods=2)
        .std()
        .reset_index(level=0, drop=True)
    )

    # Senal espacial departamental y nacional en semana t
    df = _agregar_contexto_espacial_sin_fuga(df)

    # Poblacion e incidencia (nulable en 6 municipios; float64 evita ambiguedad con Int64/pd.NA)
    if "poblacion" in df.columns:
        pob = pd.to_numeric(df["poblacion"], errors="coerce").to_numpy(dtype=float)
        casos_arr = df["casos_dengue"].to_numpy(dtype=float)
        pob_ok = np.isfinite(pob) & (pob > 0)
        df["log_poblacion"] = np.where(pob_ok, np.log1p(np.where(pob_ok, pob, 0.0)), np.nan)
        df["tasa_100k"] = np.where(pob_ok, (casos_arr / np.where(pob_ok, pob, 1.0)) * 100_000.0, np.nan)
    else:
        df["log_poblacion"] = np.nan
        df["tasa_100k"] = np.nan

    # Variables climaticas biologicas (cuando exista clima IDEAM en la tabla oro)
    if "n_estaciones" in df.columns:
        df["tiene_clima"] = (
            pd.to_numeric(df["n_estaciones"], errors="coerce").fillna(0).to_numpy(dtype=float) > 0
        ).astype(float)
    else:
        df["tiene_clima"] = 0.0

    if "temp_media" in df.columns:
        tm = pd.to_numeric(df["temp_media"], errors="coerce").to_numpy(dtype=float)
        tm_ok = np.isfinite(tm)
        df["temp_en_optimo"] = np.where(tm_ok, ((tm >= 20.0) & (tm <= 32.0)).astype(float), np.nan)
    if "temp_max" in df.columns and "temp_min" in df.columns:
        df["rango_termico"] = pd.to_numeric(df["temp_max"], errors="coerce").to_numpy(
            dtype=float
        ) - pd.to_numeric(df["temp_min"], errors="coerce").to_numpy(dtype=float)

    # Objetivos a horizonte h semanas (usando el umbral del canal endemico de la semana objetivo t + h)
    g2 = df.groupby("cod_dane_municipio", sort=False)
    df["target_casos"] = g2["casos_dengue"].shift(-horizonte)
    df["target_periodo_idx"] = g2["periodo_idx"].shift(-horizonte)
    df["target_umbral_brote"] = g2["umbral_brote"].shift(-horizonte)

    salto_valido = (df["target_periodo_idx"] - df["periodo_idx"]) == horizonte
    df.loc[~salto_valido, "target_casos"] = np.nan
    df.loc[~salto_valido, "target_umbral_brote"] = np.nan

    df["target_brote"] = np.where(
        df["target_casos"].notna(),
        (df["target_casos"] > df["target_umbral_brote"]).astype(float),
        np.nan,
    )

    feature_cols = [
        c
        for c in df.columns
        if c not in COLUMNAS_EXCLUIDAS_FEATURES and pd.api.types.is_numeric_dtype(df[c])
    ]

    return df, feature_cols
