# IDEAM — Precipitación

- **Origen:** datos.gov.co (API Socrata), recurso `s54a-sgyg` — https://www.datos.gov.co/resource/s54a-sgyg.json
- **Fuente primaria:** IDEAM (estaciones automáticas)
- **Descargado:** 2026-12-04 (carpeta `2026-12-04/`, no se sube a git; se regenera con `ingesta/clima/descargar_ideam.py lluvia`)
- **Cobertura:** 2007-01 a 2026-12 (lo que haya en la API); solo estaciones automáticas, ~cada 10 min en origen
- **Formato en bronce:** parquet, un archivo por mes, **ya agregado en el servidor** por estación, sensor y día (`suma` = mm del día, `n` = lecturas). No se bajan los datos crudos de 10 min.

## Limitaciones
- Dos sensores de lluvia (0240, GPRS 0257); por estación-día se usa el de más lecturas.
- Un día con pocas lecturas subestima la lluvia; en plata solo se acepta el acumulado semanal con ≥6 días con dato.
- Cobertura de estaciones crece con los años: los años viejos tienen pocos municipios.
- Valores diarios > 400 mm se descartan por implausibles.
- Acumulados semanales > 1000 mm por estación se descartan (error de sensor). **La descarga de lluvia está incompleta: solo 2024-12 a 2026-12 al 2026-12-04**; temperatura y humedad desde 2019-09. Los meses anteriores no se pudieron bajar (la API da timeout).
