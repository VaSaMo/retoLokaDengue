# IDEAM — Temperatura del aire (2 m)

- **Origen:** datos.gov.co (API Socrata), recurso `sbwg-7ju4` — https://www.datos.gov.co/resource/sbwg-7ju4.json
- **Fuente primaria:** IDEAM (estaciones automáticas)
- **Descargado:** 2026-12-04 (carpeta `2026-12-04/`, no se sube a git; se regenera con `ingesta/clima/descargar_ideam.py temperatura`)
- **Cobertura descargada:** **2019-05 a 2026-12**, sin meses faltantes (92 meses). Antes no se pudo bajar (la API da timeout). ~Cada 10 min en origen
- **Formato en bronce:** parquet, un archivo por mes, agregado en el servidor por estación, sensor y día (`media`, `minimo`, `maximo` en °C, `n`).

## Limitaciones
- Sensores 0068 y GPRS 0071; se usa el de más lecturas por estación-día.
- Se descartan valores fuera de -10..45 °C y las medias diarias exactamente 0.0 (sensor dañado).
- Semana aceptada por estación con ≥4 días con dato.
- Pocas estaciones en los años viejos. Descarga **parcial, dada por cerrada**: desde 2019-05; 2007-2019-04 no se pudo bajar (timeouts de la API).
- Se descartan rachas de 5 o más días seguidos con la misma media diaria (a 0,1 °C): sensor pegado.
