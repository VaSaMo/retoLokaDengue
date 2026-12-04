# IDEAM — Humedad relativa del aire (2 m)

- **Origen:** datos.gov.co (API Socrata), recurso `uext-mhny` — https://www.datos.gov.co/resource/uext-mhny.json
- **Fuente primaria:** IDEAM (estaciones automáticas)
- **Descargado:** 2026-12-04 (carpeta `2026-12-04/`, no se sube a git; se regenera con `ingesta/clima/descargar_ideam.py humedad`)
- **Cobertura:** 2007-01 a 2026-12 (lo que haya en la API); ~cada 10 min en origen
- **Formato en bronce:** parquet, un archivo por mes, agregado en el servidor por estación, sensor y día (`media` en %, `n`).

## Limitaciones
- **No usar `xh2z-7kiv`** (es solo un gráfico).
- El sensor 0027 aparece rotulado en unos años como "humedad del aire" y en otros como "humedad del suelo", pero los valores (~70-90 %) son de aire; se trata como humedad del aire.
- Se descartan valores fuera de 1..100 %. Semana aceptada con ≥4 días con dato. **Descarga incompleta: solo 2019-09 a 2026-12 al 2026-12-04.**
