"""Lista de estaciones con datos a partir de lo YA descargado en bronce (no muestrea ventanas).

    python ingesta/clima/estaciones_desde_bronce.py [--fecha 2026-12-04]

Escribe lakehouse/bronce/ideam_estaciones/<fecha>/estaciones_con_datos_<variable>.csv, el mismo formato que
espera cruzar_estaciones.py (alternativa a estaciones_con_datos.py, sin consultar la API).
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[2]
CARPETAS = {"lluvia": "ideam_precipitacion", "temperatura": "ideam_temperatura", "humedad": "ideam_humedad"}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--fecha", default="2026-12-04")
    a = ap.parse_args()
    bronce = RAIZ / "lakehouse" / "bronce"
    cat = pd.read_parquet(next((bronce / "ideam_estaciones" / a.fecha).glob("hp9r-jxuu.parquet")))
    cat["codigo"] = cat["codigo"].astype(str).str.zfill(10)
    nombres = cat.drop_duplicates("codigo").set_index("codigo")["nombre"]
    destino = bronce / "ideam_estaciones" / a.fecha
    for var, carpeta in CARPETAS.items():
        dfs = [pd.read_parquet(f) for f in sorted((bronce / carpeta / a.fecha).glob("*.parquet"))]
        dfs = [d for d in dfs if "dia" in d.columns]
        d = pd.concat(dfs, ignore_index=True)
        d["codigoestacion"] = d["codigoestacion"].astype(str).str.zfill(10)
        for c in ("latitud", "longitud"):
            d[c] = pd.to_numeric(d[c], errors="coerce")
        g = (d.groupby("codigoestacion", as_index=False)
               .agg(departamento=("departamento", "first"), municipio=("municipio", "first"),
                    latitud=("latitud", "median"), longitud=("longitud", "median")))
        g["nombreestacion"] = g["codigoestacion"].map(nombres)
        g.to_csv(destino / f"estaciones_con_datos_{var}.csv", index=False)
        print(f"{var}: {len(g)} estaciones con datos en bronce")
