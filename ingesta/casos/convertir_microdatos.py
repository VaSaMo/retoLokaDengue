"""Excel de microdatos SIVIGILA (evento 210, dengue) -> parquet en BRONCE local.

    python ingesta/casos/convertir_microdatos.py "C:/ruta/a/carpeta/con/Datos_AAAA_210.xlsx"

Lee Datos_<anio>_210.xlsx (un caso por fila, 69 columnas) con el lector rapido `calamine`
y escribe lakehouse/bronce/sivigila_microdatos/<AAAA-MM-DD>/Datos_<anio>_210.parquet,
todo como texto y sin transformar.

PRIVACIDAD: son registros INDIVIDUALES de salud (edad, sexo, fecha de nacimiento, IPS...).
La carpeta de bronce esta en .gitignore: NUNCA subir estos archivos al repo.
"""
from __future__ import annotations

import sys
import time
from datetime import date
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[2]


def main(origen: Path) -> None:
    archivos = sorted(origen.glob("Datos_*_210.xlsx"))
    if not archivos:
        raise SystemExit(f"No hay Datos_*_210.xlsx en {origen}")
    destino = RAIZ / "lakehouse/bronce/sivigila_microdatos" / date.today().isoformat()
    destino.mkdir(parents=True, exist_ok=True)
    for f in archivos:
        t = time.time()
        df = pd.read_excel(f, engine="calamine", dtype=str)
        df = df.apply(lambda s: s.str.strip())  # los campos traen espacios de relleno
        salida = destino / f"{f.stem}.parquet"
        df.to_parquet(salida, index=False)
        print(f"{f.name}: {len(df)} filas, {df.shape[1]} columnas -> {salida.name} ({time.time() - t:.0f}s)")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else RAIZ.parent)
