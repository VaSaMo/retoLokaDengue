# Reparto: Lakehouse (Persona A y Persona B)

Cada quien lleva sus fuentes de punta a punta (bronce -> plata) y solo toca sus carpetas. Se juntan en `lakehouse/oro/`. Detalle y esquemas exactos en [contrato_datos.md](contrato_datos.md).

> Anotar aqui quien es A y quien es B: A = ____________ · B = ____________

## Persona A: Epidemiologia (casos)

Rama: `feat/casos` · Carpetas: `ingesta/casos/`, `lakehouse/bronce/sivigila|poblacion_dane`, `lakehouse/plata/casos.parquet`

- [x] Descargar SIVIGILA `wns8-p38i` (2022-2024) y `4hyg-wa9d` (2007-2022) a bronce, con fecha de descarga y README de la fuente
- [x] Datos 2025: microdatos INS (evento 210), validados contra SIVIGILA abierto 2020-2024 (0 diferencias); solo dengue, sin grave ni mortalidad. **2026 sigue sin datos**
- [x] Descargar proyecciones de poblacion DANE por municipio y anio (`limpiar_poblacion.py`)
- [x] Plata: pivotar eventos (`DENGUE`, `DENGUE GRAVE`, `MORTALIDAD POR DENGUE`) a columnas
- [x] Plata: completar el calendario con ceros (municipio x semana)
- [x] Unir poblacion (automatico en `limpiar_casos.py` si existe `plata/poblacion.parquet`)
- [x] Verificar que los codigos de municipio coincidan entre los dos datasets de SIVIGILA (2022 identico en ambos)
- [x] `python scripts/validar_contrato.py` en `[OK]` y README por fuente

## Persona B: Clima (IDEAM)

Rama: `feat/clima` · Carpetas: `ingesta/clima/`, `lakehouse/bronce/ideam_*`, `lakehouse/plata/clima.parquet`

- [x] Catalogo nacional de estaciones IDEAM (municipio, latitud, longitud) a bronce
- [ ] Descargar lluvia `s54a-sgyg`, temperatura `sbwg-7ju4` y humedad `uext-mhny` **agregados en el servidor** (`$select`/`$group` por estacion y dia, siempre con `$where` por fecha; sin filtro se cuelga) *(parcial: las tres variables desde 2019-09; faltan 2007-2019-08, la API da timeout; las descargas siguen en la maquina de Persona B)*
- [x] Cruce estacion -> `cod_dane_municipio` (nombre normalizado o distancia)
- [x] Plata: agregacion semanal con `scripts/semana_epi.py` (no reimplementar), nulos donde no hay dato
- [ ] `python scripts/validar_contrato.py` en `[OK]` sobre el `clima.parquet` completo y README por fuente *(la prueba de oct-nov 2025 dio [OK]; falta con la descarga completa)*

## Juntos

- [x] Hora 0: contrato acordado y ajustado (v1 + registro de cambios en `contrato_datos.md`)
- [x] Semana epidemiologica verificada a nivel de anio: los anios con 53 semanas segun `semana_epi.py` (2008, 2014, 2020, 2025) coinciden con los de SIVIGILA y la ultima semana de cada anio coincide. *No se comparo fecha a fecha.*
- [x] Primera tabla oro construida en la maquina de Persona B (`construir_oro.py`, 1,07 M filas, clima parcial 2019+); falta entregarla a quien hace el modelo
- [x] Persona 5 ya recibio `entrega_modelo/casos.parquet` (casos 2007-2025); falta avisarle cuando exista oro con clima
- [x] Limitaciones documentadas en `docs/decisiones_y_limitaciones.md` (actualizar cuando termine el clima)

## Mientras llegan los datos reales

`python scripts/generar_datos_prueba.py` crea datos **falsos** en `lakehouse/plata/_prueba/` y `python scripts/construir_oro.py --prueba` arma una oro de ejemplo. Sirve para probar el JOIN y para que el modelo avance. No usar esas cifras como resultados.
