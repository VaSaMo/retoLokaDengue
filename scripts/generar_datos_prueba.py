"""Genera parquets de PRUEBA (datos falsos) que cumplen el contrato, para que
quien construya la tabla oro o el modelo pueda trabajar desde el minuto 1.

    python scripts/generar_datos_prueba.py

Escribe en lakehouse/plata/_prueba/ para no pisar los archivos reales.
NO usar estas cifras como resultados: son aleatorias.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "lakehouse/plata/_prueba"

# Codigos DANE reales de 5 municipios, solo como ejemplo de formato.
MUNICIPIOS = ["05001", "76001", "11001", "08001", "54001"]
ANIOS = [2023, 2024]
SEMANAS = range(1, 53)


def main() -> None:
    rng = np.random.default_rng(0)
    SALIDA.mkdir(parents=True, exist_ok=True)
    filas_casos, filas_clima = [], []
    for m in MUNICIPIOS:
        base = rng.integers(20, 200)
        for a in ANIOS:
            for s in SEMANAS:
                est = 1 + np.sin(2 * np.pi * s / 52)
                casos = int(rng.poisson(max(base * est / 10, 0.2)))
                filas_casos.append({
                    "cod_dane_municipio": m, "anio": a, "semana_epi": s,
                    "casos_dengue": casos,
                    "casos_dengue_grave": int(rng.binomial(casos, 0.03)),
                    "casos_mortalidad": 0,
                    "poblacion": int(base * 5000),
                })
                tiene = rng.random() > 0.1  # algunas semanas sin estacion
                filas_clima.append({
                    "cod_dane_municipio": m, "anio": a, "semana_epi": s,
                    "temp_media": round(float(rng.normal(26, 2)), 1) if tiene else np.nan,
                    "temp_min": round(float(rng.normal(21, 2)), 1) if tiene else np.nan,
                    "temp_max": round(float(rng.normal(32, 2)), 1) if tiene else np.nan,
                    "precipitacion_acum": round(float(rng.gamma(2, 15)), 1) if tiene else np.nan,
                    "humedad_media": round(float(np.clip(rng.normal(75, 8), 0, 100)), 1) if tiene else np.nan,
                    "n_estaciones": int(rng.integers(1, 4)) if tiene else 0,
                })
    casos = pd.DataFrame(filas_casos)
    clima = pd.DataFrame(filas_clima)
    casos.to_parquet(SALIDA / "casos.parquet", index=False)
    clima.to_parquet(SALIDA / "clima.parquet", index=False)
    print(f"casos: {len(casos)} filas, clima: {len(clima)} filas -> {SALIDA}")


if __name__ == "__main__":
    main()
