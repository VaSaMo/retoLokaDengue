# Plata: cobertura de `clima.parquet` y `casos.parquet`

Generado el 2026-12-04 (actualizado con lluvia desde 2021-02). `clima.parquet` se regenera con (en este orden):

```
python ingesta/clima/descargar_catalogos.py
python ingesta/clima/descargar_ideam.py lluvia|temperatura|humedad   # lento: la API da timeouts en anios viejos
python ingesta/clima/estaciones_desde_bronce.py
python ingesta/clima/cruzar_estaciones.py
python ingesta/clima/construir_clima.py
python scripts/validar_contrato.py
```

## Clima: que anios y variables cubre (descarga parcial)

Porcentaje de las filas municipio-semana de `casos.parquet` que tienen cada variable de clima (no nula):

| Anio | Temperatura | Humedad | Lluvia |
|---|---|---|---|
| 2007-2018 | sin datos (no descargado) | sin datos | sin datos |
| 2019 | 29 % | 23 % | sin datos |
| 2020 | 64 % | 63 % | sin datos |
| 2021 | 51 % | 51 % | 49 % (desde feb) |
| 2022 | 44 % | 43 % | 41 % |
| 2023 | 35 % | 33 % | 32 % |
| 2024 | 28 % | 28 % | 26 % |
| 2025 | 57 % | 58 % | 59 % |
| 2026 | en `clima.parquet` pero **no hay casos 2026** | | |

- **Hueco 2022-2024:** pocas estaciones automaticas reportan (la red cambia mucho); el clima cubre 28-44 % de las filas de casos.
- **Lluvia** solo desde febrero de 2021 en esta version; **temperatura y humedad** desde septiembre de 2019. Los meses anteriores no se pudieron bajar (timeouts de datos.gov.co). Las descargas siguen y se regenera el archivo cuando terminen.
- `n_estaciones` indica cuantas estaciones respaldan cada fila. Un municipio sin estacion propia usa hasta 3 a menos de 30 km (puede sesgar la temperatura en zona andina; ver `altitud_estacion` en `estacion_municipio.parquet`).
- Nulo = sin dato; nunca 0.

Detalle de decisiones: [docs/decisiones_y_limitaciones.md](../../docs/decisiones_y_limitaciones.md).
