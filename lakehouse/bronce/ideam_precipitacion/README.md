# IDEAM — Precipitación

- **Origen:** datos.gov.co (API Socrata), recurso `s54a-sgyg` — https://www.datos.gov.co/resource/s54a-sgyg.json
- **Fuente primaria:** IDEAM (estaciones automáticas)
- **Descargado:** 2026-12-04 (carpeta `2026-12-04/`, no se sube a git; se regenera con `ingesta/clima/descargar_ideam.py lluvia`)
- **Cobertura descargada:** **2018-02 a 2026-12**, sin meses faltantes (107 meses). Antes de 2018-02 no se pudo bajar: la API da timeout y corta la conexión. Solo estaciones automáticas, ~cada 10 min en origen
- **Formato en bronce:** parquet, un archivo por mes, **ya agregado en el servidor** por estación, sensor y día (`suma` = mm del día, `n` = lecturas). No se bajan los datos crudos de 10 min.

## Limitaciones
- Dos sensores de lluvia (0240, GPRS 0257); por estación-día se usa el de más lecturas.
- Un día con pocas lecturas subestima la lluvia; en plata solo se acepta el acumulado semanal con ≥6 días con dato.
- Cobertura de estaciones crece con los años: los años viejos tienen pocos municipios.
- Valores diarios > 400 mm se descartan por implausibles.
- Acumulados semanales por estación > 600 mm se descartan (sensor pegado: 988,00 repetido 13 veces en Cesar). Ver `docs/decisiones_y_limitaciones.md`. Descarga **parcial, dada por cerrada**: lluvia desde 2018-02 (temperatura desde 2019-05 y humedad desde 2019-06); 2007-2018-01 no se pudo bajar (timeouts de la API).
- Se descartan rachas de 3 o más días seguidos con la misma lluvia diaria > 0,5 mm (sensor pegado, p. ej. Venecia con ~236 mm/día).
