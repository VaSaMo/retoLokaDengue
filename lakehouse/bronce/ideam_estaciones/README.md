# Bronce: estaciones IDEAM

- **Catalogo nacional de estaciones:** [hp9r-jxuu](https://www.datos.gov.co/resource/hp9r-jxuu.json), 19.870 estaciones (pluviometricas, limnimetricas, climatologicas...). Incluye municipio, coordenadas y altitud. **La mayoria NO tiene datos en los datasets abiertos.**
- **Estaciones con datos** (`python ingesta/clima/estaciones_con_datos.py`): los datasets abiertos de lluvia (`s54a-sgyg`), temperatura (`sbwg-7ju4`) y humedad (`uext-mhny`) son de estaciones **automaticas**: 915 (lluvia), 576 (temperatura) y 577 (humedad) distintas entre 2019 y 2026.
- **Metodo:** agrupar todo el historial se agota (>5 min), asi que se muestrean ventanas de una semana (lluvia: mar/jun/sep/dic desde 2019; temperatura y humedad: jun/dic desde 2020). Una estacion que solo reporto fuera de esas ventanas no aparece.

## Limitaciones que afectan al modelo
- **Antes de 2019-2020 el clima abierto no es consultable** (las consultas se agotan): usar 2020 en adelante.
- **La red cambia mucho en el tiempo.** Estaciones con datos en una semana de muestra: temperatura 313 (jun-2020), 84 (dic-2023), 79 (jun-2024), 363 (dic-2025); lluvia 40 (mar-2022). Por eso `n_estaciones` del contrato es obligatorio y hay semanas sin dato.
- Datos crudos sin validar a fondo por el IDEAM.
