"""Descubre que estaciones del IDEAM tienen datos en lluvia, temperatura y humedad (BRONCE).

    python ingesta/clima/estaciones_con_datos.py

Los datasets abiertos son de estaciones AUTOMATICAS (cientos), no las ~19.870 del catalogo. Agrupar
todo el historial se agota (>5 min), asi que se muestrean ventanas de una semana (marzo, junio,
septiembre y diciembre de cada anio) y se unen. Una estacion que solo reporto fuera de esas ventanas
no aparece: es una limitacion documentada en el README de la fuente.

Escribe lakehouse/bronce/ideam_estaciones/<AAAA-MM-DD>/estaciones_con_datos_<variable>.csv
"""
from __future__ import annotations

import argparse
import io
import sys
import time
from datetime import date
from pathlib import Path

import pandas as pd
import requests

RAIZ = Path(__file__).resolve().parents[2]
DATASETS = {"lluvia": "s54a-sgyg", "temperatura": "sbwg-7ju4", "humedad": "uext-mhny"}
ANIOS = range(2019, 2027)
MESES = (3, 6, 9, 12)
CAMPOS = "codigoestacion,nombreestacion,departamento,municipio,latitud,longitud"


def consultar(ds: str, ini: str, fin: str) -> pd.DataFrame | None:
    url = f"https://www.datos.gov.co/resource/{ds}.csv"
    params = {
        "$select": f"{CAMPOS},count(*) as n",
        "$where": f"fechaobservacion between '{ini}T00:00:00' and '{fin}T00:00:00'",
        "$group": CAMPOS, "$limit": 50000,
    }
    for intento in range(3):
        try:
            r = requests.get(url, params=params, timeout=150)
            r.raise_for_status()
            return pd.read_csv(io.StringIO(r.content.decode("utf-8")), dtype={"codigoestacion": str})
        except requests.RequestException as e:
            print(f"    reintento {intento + 1}: {type(e).__name__}", file=sys.stderr)
            time.sleep(3)
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--variables", nargs="+", default=list(DATASETS), choices=list(DATASETS))
    ap.add_argument("--meses", nargs="+", type=int, default=list(MESES))
    ap.add_argument("--desde", type=int, default=2019)
    args = ap.parse_args()
    destino = RAIZ / "lakehouse/bronce/ideam_estaciones" / date.today().isoformat()
    destino.mkdir(parents=True, exist_ok=True)
    for variable in args.variables:
        ds = DATASETS[variable]
        partes, fallos = [], []
        for a in range(args.desde, 2027):
            for m in args.meses:
                ini, fin = f"{a}-{m:02d}-01", f"{a}-{m:02d}-08"
                if date(a, m, 1) > date.today():
                    continue
                df = consultar(ds, ini, fin)
                if df is None:
                    fallos.append(ini)
                    continue
                df["ventana"] = ini
                partes.append(df)
                print(f"{variable} {ini}: {df.codigoestacion.nunique()} estaciones", flush=True)
        if not partes:
            print(f"{variable}: sin datos")
            continue
        todo = pd.concat(partes, ignore_index=True)
        todo.to_csv(destino / f"estaciones_con_datos_{variable}.csv", index=False)
        print(f"== {variable}: {todo.codigoestacion.nunique()} estaciones distintas; ventanas fallidas: {fallos}")


if __name__ == "__main__":
    main()
