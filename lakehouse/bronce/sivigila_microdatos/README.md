# Bronce: SIVIGILA microdatos (evento 210, dengue)

**DATOS PERSONALES DE SALUD. No subir a git, no compartir por chats grupales.** La carpeta con fecha esta en `.gitignore`; la deben mover solo por un canal privado.

- **Origen:** archivos `Datos_2020_210.xlsx` ... `Datos_2025_210.xlsx` descargados por el equipo (INS/SIVIGILA, un caso por fila, 69 columnas: edad, sexo, municipio de ocurrencia y residencia, fechas, hospitalizacion, estado final...). Descarga: 2026-12-04.
- **Conversion:** `python ingesta/casos/convertir_microdatos.py "<carpeta con los .xlsx>"` -> `lakehouse/bronce/sivigila_microdatos/<AAAA-MM-DD>/*.parquet` (texto, sin transformar). ~1,5 min en total.
- **Filas:** 2020: 76.419 · 2021: 49.325 · 2022: 65.691 · 2023: 126.411 · 2024: 309.627 · 2025: 120.564.
- **Validacion:** agregando por `COD_DPTO_O*1000+COD_MUN_O`, `ANO`, `SEMANA`, 2020-2024 coincide **exactamente** con SIVIGILA abierto (`wns8-p38i`, evento DENGUE): 0 diferencias en todas las llaves. Por eso se usan las filas tal cual, sin filtrar por ajuste ni estado final.
- **Uso en plata:** solo para 2025 (`limpiar_casos.py` los agrega automaticamente). Nada individual llega a plata.

## Limitaciones
- Solo evento 210: **no hay dengue grave (220) ni mortalidad (580)** en 2025. En `casos.parquet` quedan como nulo.
- **No hay 2026**, el anio del brote actual (97.894 casos hasta la semana 43 segun el INS).
- Contienen variables utiles para un modelo individual (edad, sexo, hospitalizacion, estado final), pero el uso con datos personales requiere consentimiento y anonimizacion antes de entrar a cualquier tabla compartida.
