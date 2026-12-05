# Contrato de datos del lakehouse

Version 1 · 2026-12-04. Si alguien necesita cambiar una columna, una clave o una regla, **avisa al grupo antes** y actualiza este archivo. Un cambio silencioso rompe el trabajo de los demas.

## 1. Reparto (cada quien lleva sus fuentes de punta a punta)

| | Persona A: Epidemiologia | Persona B: Clima |
|---|---|---|
| Fuentes | SIVIGILA, poblacion DANE, archivo 2025 | IDEAM: lluvia, temperatura, humedad, catalogo de estaciones |
| Escribe en | `lakehouse/bronce/sivigila`, `.../poblacion_dane`, `lakehouse/plata/casos.parquet`, `ingesta/casos/` | `lakehouse/bronce/ideam_*`, `lakehouse/plata/clima.parquet`, `ingesta/clima/` |
| Entrega | `plata/casos.parquet` + README por fuente | `plata/clima.parquet` + README por fuente |

Regla: **nadie edita los archivos del otro**. Se juntan solo en `lakehouse/oro/` con un JOIN sobre la llave.

## 2. Llave comun (obligatoria en todas las tablas)

| Columna | Tipo | Regla |
|---|---|---|
| `cod_dane_municipio` | texto | 5 digitos, con ceros a la izquierda (`"05001"`, no `5001`). Nunca numerico. |
| `anio` | entero | Anio de la semana epidemiologica (no del dia calendario). |
| `semana_epi` | entero | 1 a 53. Ver seccion 3. |

Llave primaria de plata y oro: **(`cod_dane_municipio`, `anio`, `semana_epi`)**, sin duplicados.

## 3. Semana epidemiologica (una sola definicion)

- Semana de domingo a sabado. La semana 1 es la primera que tiene al menos 4 dias del nuevo anio (regla MMWR, la que usa SIVIGILA).
- Los **casos** ya traen `semana` y `ano` de SIVIGILA: se usan tal cual.
- Los **datos con fecha** (clima, casos individuales) se convierten con `scripts/semana_epi.py`. **No reimplementar esa funcion**: importarla.
- Por la regla, el 1 de enero puede caer en la semana 52 o 53 del anio anterior.

## 4. Tablas de plata

### `lakehouse/plata/casos.parquet` (Persona A)

Una fila por municipio y semana, **calendario completo**.

| Columna | Tipo | Regla |
|---|---|---|
| `cod_dane_municipio`, `anio`, `semana_epi` | ver seccion 2 | |
| `casos_dengue` | entero >= 0 | SIVIGILA evento `DENGUE`. |
| `casos_dengue_grave` | entero >= 0, **nulo permitido** | SIVIGILA evento `DENGUE GRAVE` (es un evento aparte, hay que pivotar). **Nulo = no disponible** (anio 2025: los microdatos descargados son solo del evento 210). |
| `casos_mortalidad` | entero >= 0, **nulo permitido** | SIVIGILA evento `MORTALIDAD POR DENGUE`. Nulo = no disponible (igual que arriba). |
| `poblacion` | entero > 0 | Proyeccion DANE del anio. Nulo si no hay dato. |

**Semanas sin casos = 0, no nulo.** SIVIGILA solo trae las semanas con casos: hay que completar el calendario.

### `lakehouse/plata/clima.parquet` (Persona B)

Una fila por municipio y semana **donde haya al menos una estacion**.

| Columna | Tipo | Regla |
|---|---|---|
| `cod_dane_municipio`, `anio`, `semana_epi` | ver seccion 2 | |
| `temp_media`, `temp_min`, `temp_max` | decimal, grados C | Nulo si no hay dato. |
| `precipitacion_acum` | decimal >= 0, mm | Acumulado semanal. |
| `humedad_media` | decimal, 0 a 100, % | |
| `n_estaciones` | entero >= 0 | Cuantas estaciones respaldan el dato. |

**Sin dato de clima = nulo, nunca 0** (un 0 de lluvia es informacion; un nulo es ausencia). Municipio sin estacion cercana: nulo y `n_estaciones = 0`.

## 5. Tabla oro (se construye entre los dos)

`lakehouse/oro/dengue_municipio_semana.parquet` = `casos` LEFT JOIN `clima` por la llave, mas variables derivadas (rezagos de casos y clima, promedios moviles, estacionalidad). Columnas minimas: las de ambas tablas de plata.

**Como regenerarla desde un clon limpio:**

```sh
make oro     # entrega_modelo/*.parquet -> lakehouse/plata/ -> valida el contrato -> lakehouse/oro/
```

- `plata/` y `oro/` estan en `.gitignore`; la plata ya validada vive versionada en `entrega_modelo/` (agregada, sin datos personales). `scripts/preparar_plata.py` verifica su SHA-256 contra `entrega_modelo/SHA256SUMS` y la copia a `plata/`.
- Si Persona A o B regeneran su parquet desde bronce, deben correr `python scripts/preparar_plata.py --actualizar` y commitear `entrega_modelo/` junto con `SHA256SUMS`. Una prueba (`tests/test_oro.py`) falla si no coinciden.
- El bronce no se versiona (peso y datos personales de los microdatos INS); se obtiene con los scripts de `ingesta/`.
- En la oro, `temp_min` igual a 0.0 exacto se anula (sensor que reporta cero). El arreglo de fondo es filtrarlo en `ingesta/clima/construir_clima.py`.

## 6. Rango y formato

- Anios: 2007 a 2025 en casos (2007-2024 de SIVIGILA abierto, 2025 desde microdatos del INS). 2026 no disponible todavia.
- Formato: Parquet. Consulta con DuckDB.
- Bronce: datos **tal como llegan**, 1 subcarpeta por fuente y 1 subcarpeta por fecha de descarga (`AAAA-MM-DD`), mas un `README.md` **en la carpeta de la fuente** (`bronce/<fuente>/README.md`, no dentro de la carpeta con fecha, que no se sube a git) con origen (URL o ID), fecha, version, periodicidad, cobertura y limitaciones.

## 7. Fuentes y trampas conocidas

| Fuente | ID / URL | Nota |
|---|---|---|
| SIVIGILA 2022-2024 | datos.gov.co `wns8-p38i` | Municipio x semana x evento. Solo semanas con casos. |
| SIVIGILA 2007-2022 | datos.gov.co `4hyg-wa9d` | Mismas columnas. Verificar que el codigo de municipio coincida con el anterior. |
| IDEAM lluvia | datos.gov.co `s54a-sgyg` | Cada 10 min. Agregar en el servidor con `$select`/`$group`; **nunca consultar sin filtro de fecha** (se cuelga). |
| IDEAM temperatura | datos.gov.co `sbwg-7ju4` | Idem. |
| IDEAM humedad | datos.gov.co `uext-mhny` | **No usar `xh2z-7kiv`** (es solo un grafico). |
| IDEAM estaciones | catalogo nacional de estaciones del IDEAM | Trae municipio por nombre y coordenadas, **sin codigo DANE**: hay que cruzar por nombre normalizado o por distancia. |
| Poblacion | proyecciones DANE | Por confirmar el archivo exacto. |
| 2020-2025 microdatos | `Datos_AAAA_210.xlsx` (INS, un caso por fila) | Solo evento 210 (dengue). Agregados por `COD_DPTO_O*1000+COD_MUN_O`, `ANO`, `SEMANA` reproducen SIVIGILA abierto con 0 diferencias en 2020-2024; se usan para 2025. **Datos personales: no subir al repo.** 2026 no esta. |

## 8. Cambios al contrato

| Fecha | Quien | Cambio |
|---|---|---|
| 2026-12-04 | inicial | Version 1 |
| 2026-12-04 | Persona A | `casos_dengue_grave` y `casos_mortalidad` admiten nulo (= no disponible); casos llega hasta 2025 |
| 2026-12-05 | Persona 4/5 | La oro se reconstruye con `make oro` desde `entrega_modelo/`; `temp_min == 0` pasa a nulo en oro |
