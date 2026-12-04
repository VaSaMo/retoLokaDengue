# IDEAM: estaciones

## Catalogo nacional de estaciones
- **Origen:** datos.gov.co (API Socrata), recurso `hp9r-jxuu`: https://www.datos.gov.co/resource/hp9r-jxuu.json (fuente primaria: IDEAM)
- **Descargado:** 2026-12-04 (carpeta `2026-12-04/`, no se sube a git; se regenera con `ingesta/clima/descargar_catalogos.py`)
- **Cobertura:** ~19.870 estaciones (activas, suspendidas, en mantenimiento), todas las categorias
- **Formato en bronce:** parquet tal cual (los scripts aceptan tambien CSV)
- **Limitaciones:** trae municipio y departamento por **nombre**, sin codigo DANE. Incluye estaciones limnimetricas, etc., que no miden clima. Las coordenadas de la columna `ubicaci_n` vienen invertidas: usar `latitud` y `longitud`. **La mayoria NO tiene datos en los datasets abiertos** (ver abajo).

## Estaciones con datos (`ingesta/clima/estaciones_con_datos.py`)
Los datasets abiertos de lluvia (`s54a-sgyg`), temperatura (`sbwg-7ju4`) y humedad (`uext-mhny`) son de estaciones **automaticas**: 915 (lluvia), 576 (temperatura) y 577 (humedad) distintas entre 2019 y 2026. Agrupar todo el historial se agota (>5 min), asi que se muestrean ventanas de una semana (lluvia: mar/jun/sep/dic desde 2019; temperatura y humedad: jun/dic desde 2020). Una estacion que solo reporto fuera de esas ventanas no aparece: la lista real sale de los datos descargados.

## Limitaciones que afectan al modelo
- **Antes de 2019-2020 el clima abierto no es consultable** (las consultas se agotan): usar 2020 en adelante.
- **La red cambia mucho en el tiempo.** Estaciones con datos en una semana de muestra: temperatura 313 (jun-2020), 84 (dic-2023), 79 (jun-2024), 363 (dic-2025); lluvia 40 (mar-2022). Por eso `n_estaciones` del contrato es obligatorio y hay semanas sin dato.
- Datos crudos sin validar a fondo por el IDEAM.

## Cruce estacion -> municipio
`python ingesta/clima/cruzar_estaciones.py` genera `lakehouse/plata/estacion_municipio.parquet` (nombre normalizado y, si el municipio no tiene estacion propia, hasta 3 estaciones a <30 km; cruces por nombre a >150 km se anulan; guarda `altitud_estacion`).
