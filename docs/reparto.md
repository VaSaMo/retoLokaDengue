# Reparto: Lakehouse (Persona A y Persona B)

Cada quien lleva sus fuentes de punta a punta (bronce -> plata) y solo toca sus carpetas. Se juntan en `lakehouse/oro/`. Detalle y esquemas exactos en [contrato_datos.md](contrato_datos.md).

> Anotar aqui quien es A y quien es B: A = ____________ · B = ____________

## Persona A: Epidemiologia (casos)

Rama: `feat/casos` · Carpetas: `ingesta/casos/`, `lakehouse/bronce/sivigila|poblacion_dane`, `lakehouse/plata/casos.parquet`

- [x] Descargar SIVIGILA `wns8-p38i` (2022-2024) y `4hyg-wa9d` (2007-2022) a bronce, con fecha de descarga y README de la fuente
- [ ] Confirmar con el companero que consiguio los datos de 2025: origen, formato, si trae municipio y semana
- [x] Descargar proyecciones de poblacion DANE por municipio y anio (`limpiar_poblacion.py`)
- [x] Plata: pivotar eventos (`DENGUE`, `DENGUE GRAVE`, `MORTALIDAD POR DENGUE`) a columnas
- [x] Plata: completar el calendario con ceros (municipio x semana)
- [x] Unir poblacion (automatico en `limpiar_casos.py` si existe `plata/poblacion.parquet`)
- [x] Verificar que los codigos de municipio coincidan entre los dos datasets de SIVIGILA (2022 identico en ambos)
- [x] `python scripts/validar_contrato.py` en `[OK]` y README por fuente

## Persona B: Clima (IDEAM)

Rama: `feat/clima` · Carpetas: `ingesta/clima/`, `lakehouse/bronce/ideam_*`, `lakehouse/plata/clima.parquet`

- [x] Catalogo nacional de estaciones IDEAM (municipio, latitud, longitud) a bronce
- [ ] Descargar lluvia `s54a-sgyg`, temperatura `sbwg-7ju4` y humedad `uext-mhny` **agregados en el servidor** (`$select`/`$group` por estacion y dia, siempre con `$where` por fecha; sin filtro se cuelga) *(parcial: lluvia solo 2024-12 en adelante; temp y humedad desde 2019-09; faltan años anteriores, la API da timeout)*
- [x] Cruce estacion -> `cod_dane_municipio` (nombre normalizado o distancia)
- [x] Plata: agregacion semanal con `scripts/semana_epi.py` (no reimplementar), nulos donde no hay dato
- [ ] `python scripts/validar_contrato.py` en `[OK]` y README por fuente

## Juntos

- [ ] Hora 0: acordar y revisar el contrato (ya esta escrito, ajustar lo que haga falta)
- [ ] Verificar que la semana epidemiologica de `semana_epi.py` coincide con la de SIVIGILA en una semana conocida
- [ ] Cuando ambas plata pasen la validacion: `python scripts/construir_oro.py` (primera tabla oro, aunque sea de pocos departamentos)
- [ ] Avisar a quien haga el modelo que `lakehouse/oro/` ya existe
- [ ] Documentar limitaciones (sin 2025-2026 si no llega el archivo, estaciones incompletas)

## Mientras llegan los datos reales

`python scripts/generar_datos_prueba.py` crea datos **falsos** en `lakehouse/plata/_prueba/` y `python scripts/construir_oro.py --prueba` arma una oro de ejemplo. Sirve para probar el JOIN y para que el modelo avance. No usar esas cifras como resultados.
