"""Descarga lluvia, temperatura y humedad del IDEAM (datos.gov.co) a bronce, YA AGREGADO
en el servidor por estacion, sensor y dia (los datos crudos son cada 10 min: no se bajan).

    python ingesta/clima/descargar_ideam.py lluvia|temperatura|humedad [--desde 2007-01-01] [--hasta AAAA-MM-DD]

- Siempre filtra por fecha con $where (sin filtro la API se cuelga).
- Un archivo parquet por mes en lakehouse/bronce/ideam_<variable>/<fecha_descarga>/.
- Reanudable: salta los meses ya descargados. Si un mes da timeout lo parte en mitades.
"""
from __future__ import annotations

import argparse
import calendar
import datetime as dt
import time
from pathlib import Path

import pandas as pd
import requests

RAIZ = Path(__file__).resolve().parents[2]
FECHA_DESCARGA = "2026-12-04"  # carpeta de esta descarga (AAAA-MM-DD); cambiarla para una descarga nueva

VARIABLES = {
    "lluvia": ("s54a-sgyg", "ideam_precipitacion", "sum(valorobservado) as suma"),
    "temperatura": ("sbwg-7ju4", "ideam_temperatura",
                    "avg(valorobservado) as media, min(valorobservado) as minimo, max(valorobservado) as maximo"),
    "humedad": ("uext-mhny", "ideam_humedad", "avg(valorobservado) as media"),
}


PASO_DIAS = {"lluvia": 7, "temperatura": 7, "humedad": 7}


def consultar(id_recurso: str, agregados: str, ini: dt.date, fin: dt.date) -> list[dict]:
    """Consulta [ini, fin] agregada por estacion/sensor/dia. Si hay timeout, parte el rango."""
    if ini == fin:  # un solo dia: sin date_trunc (mucho mas barato), el dia se agrega aqui
        sel_dia, grp_dia = "", ""
    else:
        sel_dia, grp_dia = "date_trunc_ymd(fechaobservacion) as dia,", ",dia"
    params = {
        "$select": ("codigoestacion,codigosensor,municipio,departamento,latitud,longitud,"
                    f"{sel_dia}{agregados},count(*) as n"),
        "$group": f"codigoestacion,codigosensor,municipio,departamento,latitud,longitud{grp_dia}",
        "$where": f"fechaobservacion between '{ini}T00:00:00' and '{fin}T23:59:59'",
        "$limit": 50000,
    }
    for intento in range(3 if ini == fin else 1):
        try:
            r = requests.get(f"https://www.datos.gov.co/resource/{id_recurso}.json",
                             params=params, timeout=90)
            r.raise_for_status()
            filas = r.json()
            if len(filas) >= 50000:
                raise RuntimeError("limite de filas alcanzado: partir el rango")
            if ini == fin:
                for f in filas:
                    f["dia"] = f"{ini}T00:00:00.000"
            return filas
        except (requests.RequestException, RuntimeError) as e:
            print(f"  fallo {ini}..{fin} ({str(e)[:50]}), intento {intento + 1}", flush=True)
            time.sleep(3)
    if ini == fin:
        raise RuntimeError(f"No se pudo descargar {ini}")
    medio = ini + (fin - ini) // 2
    return (consultar(id_recurso, agregados, ini, medio)
            + consultar(id_recurso, agregados, medio + dt.timedelta(days=1), fin))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("variable", choices=VARIABLES)
    ap.add_argument("--desde", default="2007-01-01")
    ap.add_argument("--hasta", default=dt.date.today().isoformat())
    a = ap.parse_args()
    id_recurso, carpeta, agregados = VARIABLES[a.variable]
    destino = RAIZ / "lakehouse" / "bronce" / carpeta / FECHA_DESCARGA
    destino.mkdir(parents=True, exist_ok=True)

    d0, hasta = dt.date.fromisoformat(a.desde).replace(day=1), dt.date.fromisoformat(a.hasta)
    meses = []
    d = d0
    while d <= hasta:
        meses.append(d)
        d = (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    meses.reverse()  # de lo mas reciente a lo mas antiguo (los anios viejos son lentos)
    for d in meses:
        fin = min(d.replace(day=calendar.monthrange(d.year, d.month)[1]), hasta)
        archivo = destino / f"{d:%Y-%m}.parquet"
        if not archivo.exists():
            t = time.time()
            filas = []
            paso = PASO_DIAS[a.variable]  # lluvia: tramos de 7 dias (un mes entero da timeout)
            ini = d
            while ini <= fin:
                f = min(ini + dt.timedelta(days=paso - 1), fin)
                filas += consultar(id_recurso, agregados, ini, f)
                ini = f + dt.timedelta(days=1)
            df = pd.DataFrame(filas)
            if df.empty:  # mes sin datos: se deja marca vacia para no repetir
                df = pd.DataFrame({"codigoestacion": pd.Series(dtype="string")})
            df.to_parquet(archivo, index=False)
            print(f"{a.variable} {d:%Y-%m}: {len(df)} filas ({time.time() - t:.0f}s)", flush=True)


if __name__ == "__main__":
    main()
