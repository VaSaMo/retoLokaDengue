# Bronce: Poblacion municipal (DANE)

Proyecciones y retroproyecciones de poblacion municipal, base Censo Nacional de Poblacion y Vivienda (CNPV) 2018, del DANE. Pagina de origen: https://www.dane.gov.co/index.php/estadisticas-por-tema/demografia-y-poblacion/proyecciones-de-poblacion

| Archivo | Periodo | URL |
|---|---|---|
| `DCD-area-proypoblacion-Mun-2005-2017_VP.xlsx` (1,6 MB) | 2005-2017 (retroproyeccion) | `.../files/censo2018/proyecciones-de-poblacion/Municipal/DCD-area-proypoblacion-Mun-2005-2017_VP.xlsx` |
| `PPED-AreaMun-2018-2042_VP.xlsx` (3,9 MB) | 2018-2042 (proyeccion, actualizacion de julio 2025) | `.../files/censo2018/proyecciones-de-poblacion/Municipal/PPED-AreaMun-2018-2042_VP.xlsx` |

- **Descarga:** manual desde la pagina del DANE, a `lakehouse/bronce/poblacion_dane/<AAAA-MM-DD>/` (no se sube a git). Fecha: 2026-12-04. Sin script: son dos archivos estaticos.
- **Limpieza:** `python ingesta/casos/limpiar_poblacion.py` -> `lakehouse/plata/poblacion.parquet` (`cod_dane_municipio`, `anio`, `poblacion`). Se usa la fila `Total` (cabecera + rural).
- **Verificacion:** Medellin 2018 = 2.427.133 (coincide con el archivo); incidencia nacional 2024 ~ 591 casos por 100 mil habitantes, coherente con los 309 mil casos.

## Limitaciones

- **Es proyeccion, no censo:** la poblacion de un anio es una estimacion, y la actualizacion de 2025 puede diferir de series anteriores.
- **Ceros del DANE = municipio aun no creado:** se descartan (40 filas) y la poblacion queda nula en `casos.parquet` (2.243 filas, 6 municipios: 13490, 23682, 23815, 27086, 27493 y 94663). El contrato permite nulo.
- **Belen de Bajira (27086)** aparece en SIVIGILA pero no tiene poblacion en las series: queda nula.
- **Codigos 5 digitos DIVIPOLA:** coinciden con los de SIVIGILA para 1.074 de los 1.080 municipios.
