# IDEAM — Humedad relativa del aire (2 m)

- **Origen:** datos.gov.co (API Socrata), recurso `uext-mhny` — https://www.datos.gov.co/resource/uext-mhny.json
- **Fuente primaria:** IDEAM (estaciones automáticas)
- **Descargado:** 2026-12-04 (carpeta `2026-12-04/`, no se sube a git; se regenera con `ingesta/clima/descargar_ideam.py humedad`)
- **Cobertura descargada:** **2019-06 a 2026-12**, sin meses faltantes (91 meses). Antes no se pudo bajar (la API da timeout). ~Cada 10 min en origen
- **Formato en bronce:** parquet, un archivo por mes, agregado en el servidor por estación, sensor y día (`media` en %, `n`).

## Limitaciones
- **No usar `xh2z-7kiv`** (es solo un gráfico).
- El sensor 0027 aparece rotulado en unos años como "humedad del aire" y en otros como "humedad del suelo", pero los valores (~70-90 %) son de aire; se trata como humedad del aire.
- Se descartan valores fuera de 1..100 %. Semana aceptada con ≥4 días con dato. Descarga **parcial, dada por cerrada**: desde 2019-06; 2007-2019-05 no se pudo bajar (timeouts de la API).
- Se descartan rachas de 5 o más días seguidos con la misma media diaria (a 0,1 %): sensor pegado (3,7 % de los días, 136 estaciones, p. ej. Cuítiva con 27,1 % durante 1.463 días).
