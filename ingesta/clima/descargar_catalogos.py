"""Descarga a bronce el catalogo de estaciones IDEAM y el catalogo DIVIPOLA de municipios (DANE).

    python ingesta/clima/descargar_catalogos.py
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import pandas as pd
import requests

RAIZ = Path(__file__).resolve().parents[2]
BASE = "https://www.datos.gov.co/resource/{}.json"
HOY = dt.date.today().isoformat()

FUENTES = {
    "ideam_estaciones": "hp9r-jxuu",   # Catalogo nacional de estaciones IDEAM
    "divipola": "gdxc-w37w",           # Departamentos y municipios (codigo DANE + coordenadas)
}


def descargar(id_recurso: str) -> pd.DataFrame:
    filas, offset = [], 0
    while True:
        r = requests.get(BASE.format(id_recurso), params={"$limit": 50000, "$offset": offset,
                                                          "$order": ":id"}, timeout=300)
        r.raise_for_status()
        lote = r.json()
        filas += lote
        if len(lote) < 50000:
            break
        offset += 50000
    return pd.DataFrame(filas)


if __name__ == "__main__":
    for carpeta, id_recurso in FUENTES.items():
        df = descargar(id_recurso)
        destino = RAIZ / "lakehouse" / "bronce" / carpeta / HOY
        destino.mkdir(parents=True, exist_ok=True)
        df.to_parquet(destino / f"{id_recurso}.parquet", index=False)
        print(f"{carpeta}: {len(df)} filas -> {destino}")
