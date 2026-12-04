# IDEAM — Temperatura del aire (2 m)

- **Origen:** datos.gov.co (API Socrata), recurso `sbwg-7ju4` — https://www.datos.gov.co/resource/sbwg-7ju4.json
- **Fuente primaria:** IDEAM (estaciones automáticas)
- **Descargado:** 2026-12-04 (carpeta `2026-12-04/`, no se sube a git; se regenera con `ingesta/clima/descargar_ideam.py temperatura`)
- **Cobertura:** 2007-01 a 2026-12 (lo que haya en la API); ~cada 10 min en origen
- **Formato en bronce:** parquet, un archivo por mes, agregado en el servidor por estación, sensor y día (`media`, `minimo`, `maximo` en °C, `n`).

## Limitaciones
- Sensores 0068 y GPRS 0071; se usa el de más lecturas por estación-día.
- Se descartan valores fuera de -10..45 °C y las medias diarias exactamente 0.0 (sensor dañado).
- Semana aceptada por estación con ≥4 días con dato.
- Pocas estaciones en los años viejos. **Descarga incompleta: solo 2019-09 a 2026-12 al 2026-12-04** (la API da timeout en años anteriores).
