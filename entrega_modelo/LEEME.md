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

---

# Clima (IDEAM): entrega PARCIAL, solo semanas 40-48 de 2025

Archivo: `clima_prueba_2025_sem40-48.parquet` (8.092 filas, 946 municipios). **No es el clima completo**: es el resultado de la prueba de ingesta (descarga de octubre-noviembre 2025). Las descargas 2020-2025 corren en la máquina de la persona de clima y aún no están subidas. Cuando lleguen se reemplazará por `clima.parquet` con el mismo esquema.

## Cobertura medida sobre `casos.parquet` (municipio-semana)

| Periodo de casos | Filas de casos | Con clima |
|---|---|---|
| 2007-2024 | todas | **0 %** (no hay clima) |
| 2025 completo (53 semanas) | 57.346 | 13,6 % con alguna fila; temp 12,0 %, lluvia 11,4 %, humedad 11,9 % |
| 2025 semanas 40-48 | 9.738 | 79,9 % con alguna fila; temp 70,6 %, lluvia 67,3 %, humedad 70,0 % |

Con solo 9 semanas **no se puede entrenar ni comparar modelos con clima**; sirve para probar el esquema y el cruce con casos. La comparación sin clima vs. con clima necesita el clima 2020-2025.

## Columnas

Llave: (`cod_dane_municipio` texto 5 dígitos, `anio`, `semana_epi`; mismo calendario MMWR de casos). Variables: `temp_media`, `temp_min`, `temp_max` (°C), `precipitacion_acum` (mm, suma semanal), `humedad_media` (%), `n_estaciones`.

- `n_estaciones` = estaciones IDEAM que respaldan esa fila (propias del municipio o hasta 3 cercanas a < 30 km; promedio simple). Casi todas tienen 1-3; unas pocas filas llegan a 66-68 (municipios con muchísimas estaciones): trátalo como indicador de respaldo, no como cantidad física comparable.
- **Nulo = sin dato** (nunca 0). Una variable es nula si la estación tuvo pocos días válidos (temperatura/humedad < 4 de 7 días; lluvia < 6 de 7). Una fila puede tener lluvia y no temperatura.
- En la tabla oro, los municipio-semana sin fila de clima quedan con `n_estaciones = 0` y variables nulas.

## Limitaciones

- La red de estaciones cambia mucho entre años (aparecen y desaparecen estaciones): la cobertura de un municipio puede variar de un año a otro.
- Antes de 2019-2020 el clima abierto del IDEAM no es consultable: no habrá clima para 2007-2019.
- Una estación cercana puede estar a otra altitud que el municipio (sesga temperatura en zona andina). Cruce estación→municipio por nombre+departamento o por distancia.
- Datos agregados por estación y semana; no contienen datos personales.
