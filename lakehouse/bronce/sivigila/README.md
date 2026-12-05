# Bronce: SIVIGILA (dengue)

Casos de dengue notificados al Sistema Nacional de Vigilancia en Salud Publica (INS), publicados en datos.gov.co.

| Dataset | ID | Cobertura | Filas (solo dengue) |
|---|---|---|---|
| SIVIGILA | [wns8-p38i](https://www.datos.gov.co/resource/wns8-p38i.json) | 2022-2024, semana 1 a 52 | 61.234 |
| Datos de Vigilancia en Salud Publica de Colombia | [4hyg-wa9d](https://www.datos.gov.co/resource/4hyg-wa9d.json) | 2007-2022, semana 1 a 53 | 223.629 |

- **Descarga:** `python ingesta/casos/descargar_sivigila.py` (escribe `lakehouse/bronce/sivigila/<AAAA-MM-DD>/`, que no se sube a git). Fecha de la descarga actual: 2026-12-04.
- **Filtro unico:** `upper(nombre_evento) like '%DENGUE%'` (eventos `DENGUE`, `DENGUE GRAVE`, `MORTALIDAD POR DENGUE`). Las columnas llegan sin tocar.
- **Granularidad:** municipio de **ocurrencia** x semana x evento, con `conteo`. Solo aparecen las semanas con casos.
- **Periodicidad:** los datasets se publican de forma irregular; ultima actualizacion vista en datos.gov.co: mayo-nov 2026 (la fecha no implica que haya datos nuevos: no hay 2025 ni 2026).

## Limitaciones y decisiones (aplicadas en `ingesta/casos/limpiar_casos.py`)

- **Sin 2025-2026** en estas fuentes. Pendiente el archivo que consiguio el equipo.
- **Traslape en 2022:** los dos datasets traen 2022 y son **identicos** (13.576 llaves, mismos conteos, verificado). Se deduplica.
- **Codigo 0 = "procedencia desconocida":** no se puede asignar a un municipio. Se descartan (964 casos).
- **Departamento `EXTERIOR` (codigos 1xxx):** casos de otros paises. Se descartan (3.362 casos).
- **Codigo DANE** viene como numero (`5001`): se rellena a 5 digitos (`05001`).
- **Calendario MMWR:** las semanas 53 de SIVIGILA caen en 2008, 2014 y 2020, que coincide con `scripts/semana_epi.py`.
- **Municipios:** solo los que alguna vez reportaron dengue (1.112). Los municipios sin ningun caso historico no aparecen; si el modelo los necesita, hay que agregar la lista oficial DANE.
- **Fecha de ocurrencia vs notificacion:** estos datasets no la especifican; los conteos pueden revisarse con retraso (los datos recientes se ajustan).
