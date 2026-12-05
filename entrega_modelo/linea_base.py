"""Linea base ingenua sobre casos.parquet (solo casos_dengue), con metricas por anio.

Uso:  python entrega_modelo/linea_base.py [entrega_modelo/casos.parquet]

Predice casos_dengue de la semana t con informacion de semanas anteriores:
  - lag1:   casos de la semana anterior
  - media4: promedio de las 4 semanas anteriores
  - anio_ant: casos de la misma semana del anio anterior
Un modelo solo aporta si supera estas lineas en el anio de prueba.
Metricas: MAE por municipio-semana, y MAE sobre el total nacional por semana.

Limitaciones: solo evalua casos_dengue (no grave ni mortalidad), no tiene pruebas
automaticas y mide el error de conteo, no la deteccion de brotes (ver modelo/).
Usa el rezago de 1 semana de la tabla, que en tiempo real estaria incompleto.
"""
import sys

import pandas as pd

ruta = sys.argv[1] if len(sys.argv) > 1 else "casos.parquet"
df = pd.read_parquet(ruta, columns=["cod_dane_municipio", "anio", "semana_epi", "casos_dengue"])
df = df.sort_values(["cod_dane_municipio", "anio", "semana_epi"]).reset_index(drop=True)

g = df.groupby("cod_dane_municipio")["casos_dengue"]
df["lag1"] = g.shift(1)
df["media4"] = g.transform(lambda s: s.shift(1).rolling(4).mean())
# misma semana del anio anterior (semana 53 sin par queda nula)
prev = df[["cod_dane_municipio", "anio", "semana_epi", "casos_dengue"]].copy()
prev["anio"] += 1
prev = prev.rename(columns={"casos_dengue": "anio_ant"})
df = df.merge(prev, on=["cod_dane_municipio", "anio", "semana_epi"], how="left")

filas = []
for anio in sorted(df.anio.unique()):
    if anio < 2010:
        continue
    d = df[df.anio == anio].dropna(subset=["lag1", "media4", "anio_ant"])
    nac = d.groupby("semana_epi")[["casos_dengue", "lag1", "media4", "anio_ant"]].sum()
    for m in ["lag1", "media4", "anio_ant"]:
        filas.append(
            {
                "anio": anio,
                "baseline": m,
                "casos_anio": int(d.casos_dengue.sum()),
                "MAE_municipio_semana": round((d.casos_dengue - d[m]).abs().mean(), 3),
                "MAE_nacional_semana": round((nac.casos_dengue - nac[m]).abs().mean(), 1),
            }
        )
res = pd.DataFrame(filas)
print(res.pivot(index="anio", columns="baseline", values=["MAE_municipio_semana", "MAE_nacional_semana"]).to_string())
