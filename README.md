# retoLokaDengue

Hackathon Loka x WIE ICESI: alerta temprana de dengue en Colombia.

**Quien hace que:** ver [docs/reparto.md](docs/reparto.md).

**Decisiones, limitaciones y pasos siguientes:** ver [docs/decisiones_y_limitaciones.md](docs/decisiones_y_limitaciones.md).

## Lakehouse de datos (casos SIVIGILA + clima IDEAM)
**Lee primero `docs/contrato_datos.md`.**

## Setup
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Estructura
```
lakehouse/bronce/<fuente>/<AAAA-MM-DD>/   crudo tal como llega + README.md por fuente
lakehouse/plata/casos.parquet             Persona A
lakehouse/plata/clima.parquet             Persona B
lakehouse/oro/                            JOIN de ambas + rezagos (entre los dos)
ingesta/casos/  ingesta/clima/            scripts de descarga y limpieza (uno por persona)
scripts/                                  semana_epi, validar_contrato, construir_oro, datos de prueba
docs/                                     contrato y decisiones
app/  modelo/                             otros equipos
```

## Reproducir todo (resumen)
```powershell
# Clima (IDEAM): lento, la API da timeouts en anios viejos; es reanudable
python ingesta/clima/descargar_catalogos.py
python ingesta/clima/descargar_ideam.py lluvia      # y temperatura, humedad
python ingesta/clima/estaciones_desde_bronce.py
python ingesta/clima/cruzar_estaciones.py
python ingesta/clima/construir_clima.py
# Casos: ver ingesta/casos/ y entrega_modelo/LEEME.md (casos.parquet ya viene en entrega_modelo/)
python scripts/validar_contrato.py
python scripts/construir_oro.py                    # escribe lakehouse/oro/dengue_municipio_semana.parquet
```
Cobertura real del clima por anio: [lakehouse/plata/README.md](lakehouse/plata/README.md). Diapositivas del pipeline y de cobertura: [docs/presentacion/pipeline.html](docs/presentacion/pipeline.html).

## Flujo de trabajo
1. Cada uno trabaja en su rama (`feat/casos`, `feat/clima`) y solo toca sus carpetas.
2. Antes de merge: `python scripts/validar_contrato.py` debe dar `[OK]`.
3. Con ambas plata validadas: `python scripts/construir_oro.py`.

## Para empezar sin datos reales
```powershell
python scripts/generar_datos_prueba.py        # escribe plata/_prueba/ (datos FALSOS)
python scripts/validar_contrato.py lakehouse/plata/_prueba/casos.parquet lakehouse/plata/_prueba/clima.parquet
python scripts/construir_oro.py --prueba
```
