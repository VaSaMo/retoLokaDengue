"""Semana epidemiologica (MMWR): domingo a sabado, la semana 1 es la primera
con al menos 4 dias del nuevo anio. Unica implementacion del proyecto: importarla,
no reescribirla.

    from scripts.semana_epi import anio_semana_epi, agregar_semana_epi
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

import pandas as pd


def _inicio_semana_1(anio: int) -> date:
    """Domingo que inicia la semana epidemiologica 1 de `anio`."""
    ene1 = date(anio, 1, 1)
    # weekday(): lunes=0 ... domingo=6. Domingo de la semana que contiene el 1 de enero.
    domingo = ene1 - timedelta(days=(ene1.weekday() + 1) % 7)
    # Si esa semana tiene al menos 4 dias del anio (el 1 de enero cae de domingo a miercoles
    # como mucho a +3 dias del domingo), es la semana 1; si no, la semana 1 es la siguiente.
    dias_en_anio = 7 - (ene1 - domingo).days
    return domingo if dias_en_anio >= 4 else domingo + timedelta(days=7)


def semanas_en_anio(anio: int) -> int:
    """Numero de semanas epidemiologicas del anio (52 o 53)."""
    return (_inicio_semana_1(anio + 1) - _inicio_semana_1(anio)).days // 7


def anio_semana_epi(d: date | datetime) -> tuple[int, int]:
    """Devuelve (anio_epi, semana_epi) para una fecha."""
    if isinstance(d, datetime):
        d = d.date()
    for anio in (d.year + 1, d.year, d.year - 1):
        inicio = _inicio_semana_1(anio)
        if d >= inicio:
            return anio, (d - inicio).days // 7 + 1
    raise ValueError(f"Fecha fuera de rango: {d}")


def agregar_semana_epi(df: pd.DataFrame, col_fecha: str) -> pd.DataFrame:
    """Anade columnas `anio` y `semana_epi` a partir de una columna de fechas."""
    pares = df[col_fecha].map(lambda x: anio_semana_epi(pd.Timestamp(x).date()))
    out = df.copy()
    out["anio"] = pares.map(lambda p: p[0]).astype("int64")
    out["semana_epi"] = pares.map(lambda p: p[1]).astype("int64")
    return out
