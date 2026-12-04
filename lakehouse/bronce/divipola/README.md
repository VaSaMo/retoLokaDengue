# DANE — DIVIPOLA (municipios con código y coordenadas)

- **Origen:** datos.gov.co (API Socrata), recurso `gdxc-w37w` — https://www.datos.gov.co/resource/gdxc-w37w.json
- **Fuente primaria:** DANE (Departamentos y municipios de Colombia)
- **Descargado:** 2026-12-04 (carpeta `2026-12-04/`, no se sube a git; se regenera con `ingesta/clima/descargar_catalogos.py`)
- **Cobertura:** 1.122 entidades (1.103 municipios, áreas no municipalizadas, isla)
- **Formato en bronce:** parquet, parquet tal cual; latitud/longitud como texto con coma decimal.

## Limitaciones
- Coordenadas = centroide/cabecera, no polígono: el cruce por distancia es aproximado.
- Se usa para el cruce estación → `cod_dane_municipio`.
