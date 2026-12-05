"""Une plata/casos y plata/clima en la tabla oro (JOIN por la llave del contrato).

    python scripts/construir_oro.py                 # usa lakehouse/plata
    python scripts/construir_oro.py --prueba        # usa lakehouse/plata/_prueba
    python scripts/construir_oro.py --plata DIR --salida DIR   # rutas explicitas (pruebas)

Para armar plata/ desde los parquets versionados en entrega_modelo/, usar `make oro`.

Deriva rezagos y promedios moviles POR MUNICIPIO, ordenados en el tiempo.
Se corre entre los dos cuando ambos parquets de plata pasan validar_contrato.py.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import duckdb

RAIZ = Path(__file__).resolve().parent.parent


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prueba", action="store_true")
    ap.add_argument("--plata", type=Path, help="Carpeta con casos.parquet y clima.parquet.")
    ap.add_argument("--salida", type=Path, help="Carpeta de salida de la tabla oro.")
    args = ap.parse_args(argv)

    plata = args.plata or RAIZ / "lakehouse/plata" / ("_prueba" if args.prueba else "")
    salida = args.salida or RAIZ / "lakehouse/oro" / ("_prueba" if args.prueba else "")
    salida.mkdir(parents=True, exist_ok=True)
    destino = salida / "dengue_municipio_semana.parquet"

    # Rezagos de 1..8 semanas para casos y clima; promedios moviles de 4 semanas.
    rez = []
    for k in range(1, 9):
        rez.append(f"LAG(casos_dengue, {k}) OVER w AS casos_lag{k}")
    for col in ("temp_media", "precipitacion_acum", "humedad_media"):
        for k in range(1, 9):
            rez.append(f"LAG({col}, {k}) OVER w AS {col}_lag{k}")
    rez.append("AVG(casos_dengue) OVER (PARTITION BY cod_dane_municipio ORDER BY anio, semana_epi "
               "ROWS BETWEEN 3 PRECEDING AND CURRENT ROW) AS casos_ma4")
    rez.append("AVG(precipitacion_acum) OVER (PARTITION BY cod_dane_municipio ORDER BY anio, semana_epi "
               "ROWS BETWEEN 3 PRECEDING AND CURRENT ROW) AS precipitacion_ma4")
    rez_sql = ",\n            ".join(rez)

    sql = f"""
    COPY (
        SELECT c.*,
            k.temp_media,
            -- 0.0 exacto en temp_min es un sensor que reporta cero, no una lectura (4.013 filas en
            -- 320 municipios, 1.992 solo en 2025). Se anula aqui; el arreglo de fondo es filtrarlo
            -- en ingesta/clima/construir_clima.py (Persona B).
            NULLIF(k.temp_min, 0) AS temp_min,
            k.temp_max, k.precipitacion_acum,
            k.humedad_media, COALESCE(k.n_estaciones, 0) AS n_estaciones,
            {rez_sql}
        FROM read_parquet('{(plata / 'casos.parquet').as_posix()}') c
        LEFT JOIN read_parquet('{(plata / 'clima.parquet').as_posix()}') k
          USING (cod_dane_municipio, anio, semana_epi)
        WINDOW w AS (PARTITION BY c.cod_dane_municipio ORDER BY c.anio, c.semana_epi)
        ORDER BY c.cod_dane_municipio, c.anio, c.semana_epi
    ) TO '{destino.as_posix()}' (FORMAT PARQUET)
    """
    duckdb.sql(sql)
    n = duckdb.sql(f"SELECT count(*) FROM read_parquet('{destino.as_posix()}')").fetchall()[0][0]
    print(f"oro: {n} filas -> {destino}")


if __name__ == "__main__":
    main()
