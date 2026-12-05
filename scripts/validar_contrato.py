"""Valida que casos.parquet y clima.parquet cumplan docs/contrato_datos.md.

    python scripts/validar_contrato.py                 # valida plata/casos y plata/clima
    python scripts/validar_contrato.py ruta/a.parquet  # valida un archivo suelto

Sale con codigo 1 si hay errores. Correrlo antes de hacer merge a main.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
LLAVE = ["cod_dane_municipio", "anio", "semana_epi"]

ESQUEMAS = {
    "casos": {
        "columnas": LLAVE + ["casos_dengue", "casos_dengue_grave", "casos_mortalidad", "poblacion"],
        # casos_dengue_grave y casos_mortalidad pueden ser nulos = "no disponible" (anios 2025+ desde microdatos).
        "sin_nulos": LLAVE + ["casos_dengue"],
        "no_negativas": ["casos_dengue", "casos_dengue_grave", "casos_mortalidad"],
    },
    "clima": {
        "columnas": LLAVE + ["temp_media", "temp_min", "temp_max", "precipitacion_acum",
                             "humedad_media", "n_estaciones"],
        "sin_nulos": LLAVE + ["n_estaciones"],
        "no_negativas": ["precipitacion_acum", "n_estaciones"],
    },
}


def validar(df: pd.DataFrame, tipo: str) -> list[str]:
    esq = ESQUEMAS[tipo]
    errores: list[str] = []

    faltan = [c for c in esq["columnas"] if c not in df.columns]
    if faltan:
        return [f"faltan columnas: {faltan}"]

    # Llave
    cod = df["cod_dane_municipio"]
    if not pd.api.types.is_string_dtype(cod) and cod.dtype != object:
        errores.append("cod_dane_municipio debe ser texto (no numerico)")
    else:
        malos = cod[~cod.astype(str).str.fullmatch(r"\d{5}")]
        if len(malos):
            errores.append(f"cod_dane_municipio con formato invalido (5 digitos): ej. {malos.head(3).tolist()}")
    if not df["semana_epi"].between(1, 53).all():
        errores.append("semana_epi fuera de 1..53")
    if df.duplicated(LLAVE).any():
        errores.append(f"{int(df.duplicated(LLAVE).sum())} filas duplicadas en la llave {LLAVE}")

    # Nulos
    for c in esq["sin_nulos"]:
        n = int(df[c].isna().sum())
        if n:
            errores.append(f"{c}: {n} nulos (no permitidos)")
    # Negativos
    for c in esq["no_negativas"]:
        if (df[c] < 0).any():
            errores.append(f"{c}: valores negativos")

    # Reglas especificas
    if tipo == "clima":
        if not df["humedad_media"].dropna().between(0, 100).all():
            errores.append("humedad_media fuera de 0..100")
        sin_est = df[df["n_estaciones"] == 0]
        con_valor = sin_est[["temp_media", "precipitacion_acum", "humedad_media"]].notna().any(axis=1)
        if con_valor.any():
            errores.append("hay filas con n_estaciones=0 pero con valores de clima (deben ser nulos)")
    if tipo == "casos":
        if (df["poblacion"].dropna() <= 0).any():
            errores.append("poblacion <= 0")
        # Calendario completo: todas las semanas entre la primera y la ultima por municipio.
        por_mun = df.groupby("cod_dane_municipio").size()
        n_sem = df.drop_duplicates(["anio", "semana_epi"]).shape[0]
        incompletos = por_mun[por_mun != n_sem]
        if len(incompletos):
            errores.append(
                f"calendario incompleto: {len(incompletos)} municipios no tienen las {n_sem} semanas "
                f"(rellenar con 0). Ej: {incompletos.head(3).index.tolist()}"
            )
    return errores


def main(argv: list[str]) -> int:
    if argv:
        objetivos = [(Path(a), "clima" if "clima" in Path(a).name else "casos") for a in argv]
    else:
        objetivos = [(RAIZ / "lakehouse/plata/casos.parquet", "casos"),
                     (RAIZ / "lakehouse/plata/clima.parquet", "clima")]
    hubo_error = False
    for ruta, tipo in objetivos:
        if not ruta.exists():
            print(f"[--] {ruta.name}: no existe todavia")
            continue
        df = pd.read_parquet(ruta)
        errs = validar(df, tipo)
        if errs:
            hubo_error = True
            print(f"[ERROR] {ruta.name} ({len(df)} filas)")
            for e in errs:
                print(f"   - {e}")
        else:
            print(f"[OK] {ruta.name}: {len(df)} filas, cumple el contrato")
    return 1 if hubo_error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
