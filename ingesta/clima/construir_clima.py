"""Bronce IDEAM -> plata/clima.parquet (una fila por municipio y semana epidemiologica).

    python ingesta/clima/construir_clima.py [--fecha 2026-12-04]

Pasos: (1) diario por estacion desde bronce, con filtros de plausibilidad; (2) cruce
estacion -> codigo DANE (nombre normalizado + departamento; si falla, municipio mas cercano
por distancia); (3) semana epidemiologica con scripts/semana_epi.py; (4) agregacion por
municipio-semana. Escribe tambien lakehouse/plata/_aux/ (estaciones cruzadas y diagnostico).
"""
from __future__ import annotations

import argparse
import re
import sys
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
from scripts.semana_epi import anio_semana_epi  # noqa: E402

BRONCE = RAIZ / "lakehouse" / "bronce"
# Umbrales documentados en lakehouse/bronce/ideam_*/README.md
MIN_DIAS_TEMP_HUM = 4    # dias con dato (de 7) para aceptar la media/min/max semanal de una estacion
MIN_DIAS_LLUVIA = 6      # el acumulado semanal con menos dias subestimaria la lluvia: nulo
DIST_MAX_NOMBRE_KM = 80  # un cruce por nombre mas lejos que esto se considera sospechoso
DIST_MAX_CERCANO_KM = 20 # radio maximo del cruce por distancia cuando falla el nombre

CONFIG = {  # variable -> (carpeta bronce, rango plausible diario, columnas)
    "precipitacion": ("ideam_precipitacion", (0, 400)),
    "temperatura": ("ideam_temperatura", (-10, 45)),
    "humedad": ("ideam_humedad", (1, 100)),
}


def norm(s) -> str:
    if s is None or (isinstance(s, float) and np.isnan(s)):
        return ""
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().upper()
    return re.sub(r"[^A-Z0-9]", "", s)


def haversine(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * np.arcsin(np.sqrt(a))


def leer_diario(variable: str, fecha: str) -> pd.DataFrame:
    carpeta, (lo, hi) = CONFIG[variable]
    archivos = sorted((BRONCE / carpeta / fecha).glob("*.parquet"))
    dfs = [pd.read_parquet(a) for a in archivos]
    dfs = [d for d in dfs if "dia" in d.columns]
    df = pd.concat(dfs, ignore_index=True)
    for c in ("n", "suma", "media", "minimo", "maximo", "latitud", "longitud"):
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    df["dia"] = pd.to_datetime(df["dia"]).dt.normalize()
    df["codigoestacion"] = df["codigoestacion"].astype(str).str.zfill(10)
    # varios sensores de una misma estacion-dia: se queda el de mas lecturas
    df = df.sort_values("n", ascending=False).drop_duplicates(["codigoestacion", "dia"])
    cols = {"precipitacion": ["suma"], "temperatura": ["media", "minimo", "maximo"], "humedad": ["media"]}[variable]
    ok = pd.Series(True, index=df.index)
    for c in cols:
        ok &= df[c].between(lo, hi)
    if variable == "temperatura":
        ok &= df["media"] != 0  # 0.0 exacto = sensor danado/sin dato en el origen
    descartadas = int((~ok).sum())
    print(f"{variable}: {len(df)} estacion-dia, {descartadas} fuera de rango plausible descartadas")
    return df[ok]


def divipola(fecha: str) -> pd.DataFrame:
    d = pd.read_parquet(next((BRONCE / "divipola").glob(f"{fecha}/*.parquet")))
    d = d[d["tipo_municipio"] != "Isla"].copy() if False else d.copy()
    d["lat"] = d["latitud"].str.replace(",", ".").astype(float)
    d["lon"] = d["longitud"].str.replace(",", ".").astype(float)
    d["n_mpio"] = d["nom_mpio"].map(norm)
    d["n_dpto"] = d["dpto"].map(norm)
    return d.rename(columns={"cod_mpio": "cod_dane_municipio"})


def cruzar_estaciones(est: pd.DataFrame, div: pd.DataFrame) -> pd.DataFrame:
    """est: codigoestacion, municipio, departamento, latitud, longitud."""
    est = est.copy()
    est["n_mpio"] = est["municipio"].map(norm)
    est["n_dpto"] = est["departamento"].map(norm)
    por_nombre = div.set_index(["n_dpto", "n_mpio"])["cod_dane_municipio"]
    por_nombre = por_nombre[~por_nombre.index.duplicated()]
    unicos = div["n_mpio"].value_counts()
    unicos = set(unicos[unicos == 1].index)
    solo_nombre = div[div["n_mpio"].isin(unicos)].set_index("n_mpio")["cod_dane_municipio"]
    centro = div.set_index("cod_dane_municipio")[["lat", "lon"]]

    cods, metodo, dist = [], [], []
    for r in est.itertuples():
        cod, met = por_nombre.get((r.n_dpto, r.n_mpio)), "nombre+depto"
        if cod is None and r.n_mpio in solo_nombre.index:
            cod, met = solo_nombre[r.n_mpio], "nombre"
        d = np.nan
        if cod is not None and pd.notna(r.latitud):
            d = float(haversine(r.latitud, r.longitud, centro.loc[cod, "lat"], centro.loc[cod, "lon"]))
            if d > DIST_MAX_NOMBRE_KM:  # nombre coincide pero esta lejisimos: sospechoso
                cod = None
        if cod is None and pd.notna(r.latitud) and pd.notna(r.longitud):
            dd = haversine(r.latitud, r.longitud, div["lat"].values, div["lon"].values)
            i = int(np.argmin(dd))
            if dd[i] <= DIST_MAX_CERCANO_KM:
                cod, met, d = div["cod_dane_municipio"].iloc[i], "distancia", float(dd[i])
        if cod is None:
            met = "sin_cruce"
        cods.append(cod)
        metodo.append(met)
        dist.append(d)
    est["cod_dane_municipio"], est["metodo_cruce"], est["dist_km_centroide"] = cods, metodo, dist
    return est


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fecha", default="2026-12-04")
    a = ap.parse_args()

    diarios = {v: leer_diario(v, a.fecha) for v in CONFIG}
    est = pd.concat([d[["codigoestacion", "municipio", "departamento", "latitud", "longitud"]]
                     for d in diarios.values()]).drop_duplicates("codigoestacion")
    div = divipola(a.fecha)
    est = cruzar_estaciones(est, div)
    aux = RAIZ / "lakehouse" / "plata" / "_aux"
    aux.mkdir(parents=True, exist_ok=True)
    est.to_parquet(aux / "estaciones_cruzadas.parquet", index=False)
    print("Cruce estacion -> municipio:\n", est["metodo_cruce"].value_counts().to_string())
    mapa = est.set_index("codigoestacion")["cod_dane_municipio"]

    # semana epidemiologica por dia unico
    dias = pd.Index(sorted(set().union(*[set(d["dia"]) for d in diarios.values()])))
    se = {d: anio_semana_epi(d.date()) for d in dias}

    def semanal(variable: str) -> pd.DataFrame:
        d = diarios[variable].copy()
        d["cod_dane_municipio"] = d["codigoestacion"].map(mapa)
        d = d.dropna(subset=["cod_dane_municipio"])
        d["anio"] = d["dia"].map(lambda x: se[x][0])
        d["semana_epi"] = d["dia"].map(lambda x: se[x][1])
        k = ["cod_dane_municipio", "codigoestacion", "anio", "semana_epi"]
        if variable == "precipitacion":
            g = d.groupby(k).agg(lluvia=("suma", "sum"), dias=("dia", "nunique")).reset_index()
            g = g[(g["dias"] >= MIN_DIAS_LLUVIA) & (g["lluvia"] <= 1000)]  # >1000 mm/semana = error de sensor
            return g.groupby(k[:1] + k[2:]).agg(precipitacion_acum=("lluvia", "mean"),
                                                 e_ll=("codigoestacion", "nunique")).reset_index()
        g = d.groupby(k).agg(m=("media", "mean"), mn=("minimo" if variable == "temperatura" else "media", "min"),
                             mx=("maximo" if variable == "temperatura" else "media", "max"),
                             dias=("dia", "nunique")).reset_index()
        g = g[g["dias"] >= MIN_DIAS_TEMP_HUM]
        if variable == "temperatura":
            return g.groupby(k[:1] + k[2:]).agg(temp_media=("m", "mean"), temp_min=("mn", "min"),
                                                temp_max=("mx", "max"), e_t=("codigoestacion", "nunique")).reset_index()
        return g.groupby(k[:1] + k[2:]).agg(humedad_media=("m", "mean"),
                                            e_h=("codigoestacion", "nunique")).reset_index()

    llave = ["cod_dane_municipio", "anio", "semana_epi"]
    out = None
    for v in CONFIG:
        s = semanal(v)
        out = s if out is None else out.merge(s, on=llave, how="outer")
    out["n_estaciones"] = out[["e_ll", "e_t", "e_h"]].max(axis=1).fillna(0).astype("int64")
    out = out.drop(columns=["e_ll", "e_t", "e_h"])
    out["cod_dane_municipio"] = out["cod_dane_municipio"].astype(str).str.zfill(5)
    out["anio"] = out["anio"].astype("int64")
    out["semana_epi"] = out["semana_epi"].astype("int64")
    cols = llave + ["temp_media", "temp_min", "temp_max", "precipitacion_acum", "humedad_media", "n_estaciones"]
    out = out[cols].sort_values(llave).reset_index(drop=True)
    destino = RAIZ / "lakehouse" / "plata" / "clima.parquet"
    out.to_parquet(destino, index=False)
    print(f"clima.parquet: {len(out)} filas, {out['cod_dane_municipio'].nunique()} municipios, "
          f"anios {out['anio'].min()}-{out['anio'].max()}")


if __name__ == "__main__":
    main()
