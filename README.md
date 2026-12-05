# retoLokaDengue (Anticipad)

Sistema de alerta temprana de dengue en Colombia, en dos niveles:

- **Territorial:** riesgo de brote por municipio y semana, a +2 semanas, con un modelo entrenado sobre casos SIVIGILA y clima IDEAM.
- **Individual:** orientación según síntomas, con reglas clínicas (no es un modelo) y seguimiento diario.

**App en vivo:** <https://anticipad.vercel.app>

**Prototipo de hackathon. Orienta, no diagnostica.** Las reglas clínicas piden revisión por personal de salud antes de cualquier uso real.

## Estado (2026-12-05)

| Pieza | Estado |
|---|---|
| Lakehouse de datos (casos + clima + oro) | Hecho. Casos 2007-2025; clima desde 2018 (lluvia) y 2019 (temperatura y humedad), con cobertura parcial |
| Modelo territorial (`modelo/`, `terr-0.5.1`) | Hecho. Genera `data/predicciones/territoriales.json` para 1.082 municipios |
| App web (`app/`) | Hecha y desplegada (Vercel + Supabase), con 135 pruebas pasando |
| Reglas clínicas (`app/reglas/`) | Entregadas con fuentes citadas. **Falta revisión por personal de salud** |
| Texto de consentimiento | Pendiente |
| Casos 2026 | **No hay datos municipales abiertos.** El modelo no ve el brote actual |

## Qué resultados da el modelo (y qué no)

Validación estricta en el tiempo: entrena hasta 2022, valida 2023 y prueba 2024-2025 (dos regímenes opuestos: brote récord y descenso). Detalle en [modelo/README.md](modelo/README.md) y `modelo/metricas_evaluacion.json`.

- **Sí aporta en alerta temprana de brote.** En el test, el semáforo "medio o alto" detecta el 80 % de los inicios nuevos de brote, contra 0 % de la vigilancia reactiva (esperar a que se cruce el umbral). Los municipios en nivel "alto" tuvieron brote real el 76 % de las veces y los de nivel "bajo", el 0,6 %.
- **No supera a repetir la última semana** en el conteo puntual de casos.
- **El clima casi no mejora el modelo.** F1 0,7160 sin clima contra 0,7163 con clima, y tampoco al medir solo las filas con estación. Causas probables: cobertura baja (el clima cubre cerca del 50 % del periodo de prueba, con un hueco en 2022-2024) y ruido por mezclar estaciones de distinta altitud. Ver [docs/decisiones_y_limitaciones.md](docs/decisiones_y_limitaciones.md).
- Los valores climáticos que muestra el panel de la app están **simulados** y marcados así en pantalla (`app/datos/clima.py`); no vienen de IDEAM.

## Correr la app

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m uvicorn main:app --reload --app-dir app --port 8000
```

Abrir http://127.0.0.1:8000. Sin variables de Supabase usa SQLite local.

Las dependencias están partidas en tres: `requirements.txt` trae solo la app web (lo que instala Vercel), `requirements-datos.txt` trae pandas, duckdb y scikit-learn para el lakehouse y el modelo, y `requirements-dev.txt` incluye los dos y pytest.

Pantallas: inicio, `/territorio` (buscador, panel municipal y semáforo de brotes filtrable por nivel; `/semaforo` es un alias), `/formulario` (evaluación de síntomas), `/seguimiento` (diario), `/reportar` (reporte anonimizado), `/guia` e `/info`. API: `/api/municipios` y `/api/evaluar`.

## Pruebas

```powershell
.venv\Scripts\python.exe -m pytest
```

135 pruebas (app, reglas, modelo y series de tiempo). Las que más importan:

- `app/reglas/test_adaptador.py`: una respuesta de alarma sin contestar nunca puede terminar en "manejo en casa".
- `app/datos/test_reportes.py` y `test_almacen.py`: los campos personales rechazan el reporte.
- `app/test_rutas.py`: el aviso "orienta, no diagnostica" está en todas las pantallas; un municipio sin datos no se pinta como riesgo bajo.
- `tests/test_modelo.py`: contrato con la app, cero fuga de información del futuro.

## Reproducir los datos y el modelo

Desde un clon limpio, con `requirements-dev.txt` instalado:

```powershell
make reproducir-datos   # ~10 s: plata -> contrato -> oro -> pruebas de la oro
make reproducir         # lo anterior + modelo territorial (varios minutos, escribe en build/reproduccion/)
```

Equivale a `python scripts/reproducir.py [--sin-modelo]`. Parte de `entrega_modelo/casos.parquet` y `clima.parquet` (verifica su SHA-256 contra `entrega_modelo/SHA256SUMS`), así que no hace falta descargar nada. Detalle en [docs/contrato_datos.md](docs/contrato_datos.md).

Los datos crudos (bronce) no se versionan por peso y por los datos personales de los microdatos del INS. Para regenerar el clima desde IDEAM (lento, la API da timeouts en años viejos; es reanudable):

```powershell
python ingesta/clima/descargar_catalogos.py
python ingesta/clima/descargar_ideam.py lluvia          # y temperatura, humedad
python ingesta/clima/estaciones_desde_bronce.py
python ingesta/clima/cruzar_estaciones.py
python ingesta/clima/construir_clima.py                 # escribe lakehouse/plata/clima.parquet
```

Para publicar las predicciones de la app con el modelo ya validado: `make predicciones` (escribe `data/predicciones/territoriales.json`).

Sin datos reales: `python scripts/generar_datos_prueba.py` crea datos **falsos** en `lakehouse/plata/_prueba/` y `python scripts/construir_oro.py --prueba` arma una oro de ejemplo. No usar esas cifras como resultados.

Cobertura real del clima por año y variable: [lakehouse/plata/README.md](lakehouse/plata/README.md). Diapositivas del pipeline y de la cobertura: [docs/presentacion/pipeline.html](docs/presentacion/pipeline.html).

## Estructura

```
app/                  App FastAPI (templates mobile first, reglas clínicas, almacén de reportes)
  reglas/               recomendacion_dengue.py es del Equipo B; adaptador.py la llama con fail-safe
  datos/                riesgo, reportes, almacén (SQLite o Supabase), seguimiento, clima simulado
api/                  Punto de entrada serverless para Vercel
modelo/               Modelo territorial: features, evaluación, series de tiempo, generador del JSON
data/predicciones/    territoriales.json (salida del modelo, lo consume la app)
data/stub/            Datos sintéticos de demo (la app corre sin red)
lakehouse/
  bronce/<fuente>/      crudo tal como llega + README por fuente (origen, fecha, límites)
  plata/                casos.parquet y clima.parquet (con README de cobertura)
  oro/                  JOIN casos + clima con rezagos y promedios móviles
ingesta/casos|clima/  Scripts de descarga, limpieza y construcción
entrega_modelo/       casos.parquet, clima.parquet y LEEMEs para quien modela
scripts/              semana_epi, validar_contrato, construir_oro, datos de prueba
supabase/             Migración SQL con RLS
docs/                 Contratos, decisiones, despliegue, definición de brote, UX
tests/                Pruebas del modelo
.github/workflows/    Pruebas en cada PR y despliegue
```

## Datos y fuentes

| Dato | Fuente | Cobertura real |
|---|---|---|
| Casos de dengue | SIVIGILA (datos.gov.co) 2007-2024 + microdatos INS 2025 | Municipio × semana. 2025 sin dengue grave ni mortalidad |
| Población | Proyecciones DANE | 6 municipios sin dato |
| Lluvia, temperatura, humedad | IDEAM, estaciones automáticas (datos.gov.co) | Lluvia desde 2018-02; temperatura desde 2019-05; humedad desde 2019-06. Cubren 25-64 % de las filas de casos según el año, con el mínimo en 2024 |
| Municipios | DIVIPOLA (DANE) | 1.122 |

Antes de esas fechas la API abierta del IDEAM da timeout y no se pudo descargar. El hueco 2022-2024 (pocas estaciones) se dejó en nulo, sin imputar.

## Decisiones de arquitectura

1. **La app no lee el lakehouse.** Solo consume `data/predicciones/territoriales.json`. Así no se bloquea si los datos o el modelo se atrasan.
2. **Archivos, no API, entre equipos.** Un segundo servicio HTTP mete CORS, dos deploys y un 502 en vivo. Ver `docs/contrato_predicciones.md`.
3. **El nivel individual no usa modelo.** Reglas de Minsalud/OPS del Equipo B. `prob_dengue_modelo` es opcional y solo cambia texto, nunca la recomendación.
4. **Fail-safe.** Dato faltante o regla sin validar → urgencias. Desconocido no es seguro.
5. **Las reglas viven en un solo archivo, del Equipo B.** La app no duplica ni reinterpreta lógica clínica: la llama a través del adaptador.
6. **`datos_suficientes: false` se pinta gris, nunca verde.** Ausencia de datos no es riesgo bajo.
7. **La app corre sin red**, desde `data/stub/`. La demo no depende de ningún portal.
8. **Anonimización al escribir.** Sin texto libre, edad en bandas, fecha a día, nada más fino que municipio. La base niega lectura a la clave anónima.
9. **Validación solo en el tiempo**, con línea base ingenua. Nunca se mezclan filas al azar entre entrenamiento y prueba.

## Pendientes

- **Casos 2026**, el año del brote actual: solo hay boletín por departamento del INS (contexto). Decidir si se piden los microdatos a los organizadores.
- **Revisión por personal de salud** de las reglas clínicas y texto de consentimiento.
- **Clima 2007-2017** sin descargar. Para mejorar el aporte del clima: probar `cruzar_estaciones.py --max-cercanas 1` en la ablación (menos mezcla de altitudes, pierde ~20 % de cobertura).
- **Clima real en el panel** de la app (hoy simulado).

## Flujo de trabajo

Una rama por tarea, PR a `dev` y `dev` a `main` al final. Antes de mezclar: `python scripts/validar_contrato.py` en `[OK]` y `pytest` en verde. Quien toca datos o contratos lo anota en `docs/` y avisa al grupo.
