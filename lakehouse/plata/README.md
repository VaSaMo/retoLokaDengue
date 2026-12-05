# Plata: cobertura de `clima.parquet` y `casos.parquet`

Generado el 2026-12-04 (actualizado: lluvia, temperatura y humedad desde 2019-09). `clima.parquet` se regenera con (en este orden):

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
| 2007-2017 | sin datos (no descargado) | sin datos | sin datos |
| 2018 | sin datos | sin datos | 52 % (desde feb) |
| 2019 | 46 % | 40 % | 65 % |
| 2020 | 63 % | 62 % | 62 % |
| 2021 | 51 % | 49 % | 46 % |
| 2022 | 44 % | 42 % | 38 % |
| 2023 | 35 % | 32 % | 30 % |
| 2024 | 28 % | 27 % | 25 % |
| 2025 | 56 % | 58 % | 57 % |
| 2026 | en `clima.parquet` pero **no hay casos 2026** | | |

- **Hueco 2022-2024:** pocas estaciones automaticas reportan (la red cambia mucho); el clima cubre 25-44 % de las filas de casos. **Decision: se deja en nulo, no se imputa** (rellenar con estaciones lejanas inventaria una senal); el modelo debe tratar la falta de dato como informacion (usar `n_estaciones` o un indicador de dato faltante).
- Lluvia cubre desde febrero de 2018; temperatura y humedad desde mayo-junio de 2019 en esta version. Los meses anteriores no se pudieron bajar (timeouts de datos.gov.co). Las descargas siguen y se regenera el archivo cuando terminen.
- `n_estaciones` indica cuantas estaciones respaldan cada fila. Un municipio sin estacion propia usa hasta 3 a menos de 30 km (puede sesgar la temperatura en zona andina; ver `altitud_estacion` en `estacion_municipio.parquet`).
- Nulo = sin dato; nunca 0.

Detalle de decisiones: [docs/decisiones_y_limitaciones.md](../../docs/decisiones_y_limitaciones.md).
