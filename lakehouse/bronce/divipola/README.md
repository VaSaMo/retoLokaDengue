# DANE: DIVIPOLA (municipios con codigo y coordenadas)

- **Origen:** datos.gov.co (API Socrata), recurso `gdxc-w37w`: https://www.datos.gov.co/resource/gdxc-w37w.json
- **Fuente primaria:** DANE (Departamentos y municipios de Colombia)
- **Descargado:** 2026-12-04 (carpeta `2026-12-04/`, no se sube a git; se regenera con `ingesta/clima/descargar_catalogos.py`)
- **Cobertura:** 1.122 entidades (1.103 municipios, areas no municipalizadas, isla)
- **Formato en bronce:** parquet tal cual (los scripts aceptan tambien CSV); latitud/longitud como texto con **coma decimal** (`-75,581775`): convertir antes de usar.

## Limitaciones
- Coordenadas = centroide/cabecera, no poligono: el cruce por distancia es aproximado.
- Se usa para el cruce estacion -> `cod_dane_municipio` (`ingesta/clima/cruzar_estaciones.py` y `construir_clima.py`).
