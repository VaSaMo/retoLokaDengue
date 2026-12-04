"""BRONCE -> PLATA de poblacion: lakehouse/plata/poblacion.parquet (cod_dane_municipio, anio, poblacion).

    python ingesta/casos/limpiar_poblacion.py [--bronce lakehouse/bronce/poblacion_dane/AAAA-MM-DD]

Lee las dos series municipales del DANE (2005-2017 retroproyeccion y 2018-2042 proyeccion,
base CNPV 2018), se queda con la fila "Total" por municipio y anio.
Los dos Excel tienen encabezados en filas distintas y columnas en distinto orden
(en uno MPIO es el codigo, en el otro es el nombre), asi que se detecta por contenido.
"""
from __future__ import annotations

import argparse
import re
import unicodedata
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[2]


def _norm(s: object) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "", s)


def leer_serie(ruta: Path) -> pd.DataFrame:
    xl = pd.ExcelFile(ruta)
    for hoja in xl.sheet_names:
        crudo = pd.read_excel(xl, sheet_name=hoja, header=None)
        # fila de encabezado = la que contiene "ano" y "area..."
        for i in range(min(40, len(crudo))):
            celdas = [_norm(c) for c in crudo.iloc[i].tolist()]
            if "ano" in celdas and any(c.startswith("area") for c in celdas):
                enc = crudo.iloc[i].tolist()
                df = crudo.iloc[i + 1:].copy()
                df.columns = [_norm(c) for c in enc]
                return _extraer(df, ruta.name)
    raise SystemExit(f"No encontre la tabla de poblacion en {ruta.name}")


def _extraer(df: pd.DataFrame, nombre: str) -> pd.DataFrame:
    df = df.dropna(how="all")
    col_area = next(c for c in df.columns if c.startswith("area"))
    col_pob = next(c for c in df.columns if c in ("total", "poblacion"))
    # Columna del codigo: la que tiene valores de 5 digitos
    col_cod = next(c for c in ("mpio", "dpmp") if df[c].astype(str).str.fullmatch(r"\d{5}").mean() > 0.9)
    out = df[df[col_area].map(_norm) == "total"][[col_cod, "ano", col_pob]].copy()
    out.columns = ["cod_dane_municipio", "anio", "poblacion"]
    out["cod_dane_municipio"] = out["cod_dane_municipio"].astype(str).str.zfill(5)
    out["anio"] = out["anio"].astype(int)
    out["poblacion"] = pd.to_numeric(out["poblacion"]).round().astype("int64")
    print(f"  {nombre}: {out.cod_dane_municipio.nunique()} municipios, anios {out.anio.min()}-{out.anio.max()}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bronce", type=Path)
    args = ap.parse_args()
    carpeta = args.bronce or sorted((RAIZ / "lakehouse/bronce/poblacion_dane").glob("20*"))[-1]
    print(f"Bronce: {carpeta}")
    partes = [leer_serie(p) for p in sorted(carpeta.glob("*.xlsx"))]
    pob = pd.concat(partes, ignore_index=True)
    dup = pob.duplicated(["cod_dane_municipio", "anio"])
    if dup.any():
        raise SystemExit(f"{int(dup.sum())} (municipio, anio) repetidos entre las series")
    # DANE pone 0 en municipios que aun no existian (p. ej. 94663 hasta 2042): es ausencia de dato, no poblacion cero.
    ceros = int((pob.poblacion <= 0).sum())
    pob = pob[pob.poblacion > 0]
    print(f"  Filas con poblacion 0 descartadas (municipio aun no creado): {ceros}")
    pob = pob.sort_values(["cod_dane_municipio", "anio"]).reset_index(drop=True)
    destino = RAIZ / "lakehouse/plata/poblacion.parquet"
    pob.to_parquet(destino, index=False)
    print(f"Plata: {len(pob)} filas -> {destino}")


if __name__ == "__main__":
    main()
