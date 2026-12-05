# Datos de casos de dengue para el modelo

Archivo: `casos.parquet` (~675 KB, 1.073.344 filas). Datos **agregados** por municipio y semana: no contienen datos personales.

## Qué es la tabla

Una fila por **municipio y semana epidemiológica**, **2007-2025**, 1.082 municipios de Colombia. El calendario está **completo**: las semanas sin casos aparecen con `0`, no faltan filas. Llave primaria: (`cod_dane_municipio`, `anio`, `semana_epi`), sin duplicados.

## Columnas

| Columna | Tipo | Regla |
|---|---|---|
| `cod_dane_municipio` | texto | 5 dígitos con ceros a la izquierda (`"05001"`). Nunca convertir a número. |
| `anio` | entero | Año de la semana epidemiológica (no del día calendario). |
| `semana_epi` | entero | 1 a 53. MMWR: semana de domingo a sábado; la semana 1 es la primera con al menos 4 días del año nuevo. El 1 de enero puede caer en la semana 52/53 del año anterior. 2008, 2014, 2020 y 2025 tienen 53 semanas. |
| `casos_dengue` | entero >= 0 | Casos del evento SIVIGILA `DENGUE`. |
| `casos_dengue_grave` | entero >= 0, **nulable** | Evento aparte `DENGUE GRAVE`. **Nulo en todo 2025** (no disponible, no es cero). |
| `casos_mortalidad` | entero >= 0, **nulable** | Evento `MORTALIDAD POR DENGUE`. **Nulo en todo 2025** (no disponible, no es cero). |
| `poblacion` | entero > 0 (nulable) | Proyección DANE del año. **Nula en 6 municipios** (13490, 23682, 23815, 27086, 27493, 94663; 2.349 filas). |

Ojo: `casos_dengue` y `casos_dengue_grave` son eventos separados; si quieres el total, súmalos tú (y no para 2025, que no tiene grave).

## Cómo leerla

```python
import pandas as pd
df = pd.read_parquet("casos.parquet")
```

```python
import duckdb
duckdb.sql("""
    SELECT anio, SUM(casos_dengue) AS casos
    FROM 'casos.parquet'
    GROUP BY anio ORDER BY anio
""").show()
```

## Limitaciones (leer antes de modelar)

- **Llega hasta 2025.** No hay 2026 (el año del brote actual): el modelo no lo verá.
- **2007-2024** vienen de SIVIGILA abierto (datos.gov.co); **2025** se agregó desde microdatos del INS (solo evento dengue). Para 2020-2024 ambas fuentes coinciden exactamente.
- **2025 no tiene dengue grave ni mortalidad** (nulos). Si modelas solo `casos_dengue`, no afecta.
- Se **descartaron** casos con procedencia EXTERIOR, procedencia desconocida y MUNICIPIO DESCONOCIDO: no están asignados a ningún municipio (~0,6 % de los casos).
- `poblacion` es una **proyección DANE**, no un conteo; nula en 6 municipios.
- **No hay clima todavía.** Llegará en `clima.parquet` (otra persona) y se unirá a esta tabla en la tabla oro con `scripts/construir_oro.py`. Sin dato de clima será nulo, nunca 0.
- Los casos son notificados a SIVIGILA: hay subregistro y retrasos de notificación.

## Advertencia para entrenar

Es una serie de tiempo: **no mezcles filas al azar** entre entrenamiento y prueba (hay fuga de información del futuro). Valida en el tiempo: entrena con el pasado (p. ej. 2007-2023) y prueba con los últimos años (2024 y 2025). Ojo: **2024 fue un brote récord** (~309 mil casos, el doble del año anterior) y 2025 bajó (~120 mil), así que un modelo que acierta en uno no necesariamente acierta en el otro; reporta las métricas por año. Compara siempre contra una **línea base ingenua** (p. ej. "casos de la semana pasada" o "casos de la misma semana del año anterior"); si el modelo no la supera, no aporta. Usa solo rezagos de información disponible al momento de predecir.

## Qué significa la semana (verificado)

`semana_epi` y `anio` corresponden a la semana de **inicio de síntomas** (`INI_SIN` en SIVIGILA), no a la de notificación. Se comprobó fecha a fecha contra los microdatos 2020-2025: `scripts/semana_epi.py` coincide con SIVIGILA en más del 99,7 % de los casos (100 % en 2022, 2023 y 2025). Consecuencia: los casos de las últimas semanas se notifican con retraso y **se corrigen hacia arriba** después. Un rezago de 1 semana en esta tabla usa más información de la que existiría en tiempo real; si el modelo debe operar en tiempo real, usa rezagos de 3-4 semanas o más.

## Línea base lista

`linea_base.py` calcula tres líneas ingenuas sobre `casos_dengue` (semana anterior, promedio de 4 semanas, misma semana del año anterior) con el error por año. Uso: `python entrega_modelo/linea_base.py entrega_modelo/casos.parquet`. A modo de referencia, el error absoluto medio nacional por semana de "la semana anterior" es ~362 casos en 2024 y ~135 en 2025. Un modelo que no mejore eso no aporta. Mide error de conteo, no detección de brotes.
