# Clima para el modelo

Archivo: `clima.parquet` (~4 MB, 302.146 filas, 1.066 municipios). Datos **agregados** del IDEAM por municipio y semana epidemiológica: no contienen datos personales. Es la salida de `ingesta/clima/construir_clima.py` (ver README del repo para regenerarlo) y valida con `python scripts/validar_contrato.py`.

## Cómo unirlo con los casos

Llave: (`cod_dane_municipio`, `anio`, `semana_epi`). Pon `clima.parquet` en `lakehouse/plata/` junto a `casos.parquet` y corre `python scripts/construir_oro.py` (tabla oro con rezagos y promedios móviles), o haz tú el `LEFT JOIN` de casos con clima.

## Columnas

| Columna | Tipo | Regla |
|---|---|---|
| `cod_dane_municipio`, `anio`, `semana_epi` | texto / entero / entero | Igual que en casos. |
| `temp_media`, `temp_min`, `temp_max` | decimal, °C | Nulo si no hay dato. |
| `precipitacion_acum` | decimal >= 0, mm | Acumulado semanal (promedio entre las estaciones del municipio). |
| `humedad_media` | decimal, 1 a 100, % | |
| `n_estaciones` | entero | Estaciones que respaldan la fila. |

**Nulo = sin dato, nunca 0.** Solo hay filas donde al menos una estación aportó dato; el resto de municipio-semanas de casos queda sin fila (al unir, serán nulos).

## Limitaciones (leer antes de modelar)

- **Lluvia desde febrero de 2018; temperatura y humedad desde mayo-junio de 2019; hasta 2026.** Antes, la API abierta del IDEAM da timeout y no se pudo descargar. Entrenar con clima solo desde 2019 y decirlo.
- **Cobertura parcial.** Porcentaje de filas de casos con temperatura: 2019 46 %, 2020 63 %, 2021 51 %, 2022 44 %, 2023 35 %, **2024 28 %**, 2025 56 %. Hay un hueco en 2022-2024 por pocas estaciones automáticas; **se dejó en nulo, no se imputó**: trata la falta de dato como información (usa `n_estaciones` o un indicador de dato faltante). Detalle por variable: `lakehouse/plata/README.md`.
- Los datasets abiertos son de estaciones **automáticas** (~600-900), no las 19.870 del catálogo.
- Un municipio sin estación propia usa hasta 3 estaciones a menos de 30 km: puede sesgar la temperatura en zona andina (otra altitud). El detalle de enlaces y altitud está en `estacion_municipio.parquet` (se regenera con `cruzar_estaciones.py`).
- **Sensores pegados:** se descartaron rachas de 5 o más días seguidos con el mismo valor (temperatura, humedad; 3 en lluvia > 0,5 mm). En humedad eran 3,7 % de los días (136 estaciones).
- **Posible ruido en temperatura:** el 68 % de las filas con temperatura vienen de municipios sin estación propia (promedian hasta 3 estaciones a < 30 km) y en ~40 % las estaciones enlazadas difieren más de 500 m de altitud (≈3 °C). Variante con la estación más cercana solamente: `python ingesta/clima/cruzar_estaciones.py --max-cercanas 1` y luego `construir_clima.py`; pierde ~20 % de cobertura (2024: 28 % a 19 %). Pruébala en la ablación.
- Se descartaron lecturas implausibles (lluvia diaria > 400 mm o semanal por estación > 600 mm, temperatura media exactamente 0, humedad < 1 %). Máximo semanal en el archivo: 597 mm (Chocó y costa Pacífica tienen lluvias legítimas muy altas); revisa outliers.
- **No hay 2026 en casos**, así que el clima 2026 no se puede usar para entrenar.
- Valida en el tiempo y compara contra una línea base ingenua (ver `LEEME.md`).
