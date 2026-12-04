# IDEAM — Catálogo nacional de estaciones

- **Origen:** datos.gov.co (API Socrata), recurso `hp9r-jxuu` — https://www.datos.gov.co/resource/hp9r-jxuu.json
- **Fuente primaria:** IDEAM
- **Descargado:** 2026-12-04 (carpeta `2026-12-04/`, no se sube a git; se regenera con `ingesta/clima/descargar_catalogos.py`)
- **Cobertura:** ~19.870 estaciones (activas, suspendidas, en mantenimiento), todas las categorías
- **Formato en bronce:** parquet, parquet tal cual, un archivo.

## Limitaciones
- Trae municipio y departamento por **nombre**, sin código DANE.
- Incluye estaciones limnimétricas, etc., que no miden clima; el cruce a municipio se hace con las estaciones que sí aparecen en lluvia/temperatura/humedad (que traen su propio municipio y coordenadas).
- Las coordenadas de la columna `ubicaci_n` vienen invertidas; usar `latitud` y `longitud`.
