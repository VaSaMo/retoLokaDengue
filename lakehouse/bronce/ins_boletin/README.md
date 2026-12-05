# Boletin Epidemiologico Semanal (BES) del INS - 2026

- **Fuente:** Instituto Nacional de Salud, `https://www.ins.gov.co/buscador-eventos/BoletinEpidemiologico/2026_Boletin_epidemiologico_semana_<NN>.pdf`
- **Descargado:** 2026-12-05, semanas 43 y 44 (los PDF pesan ~27 MB y quedan fuera de git, como el resto de bronce).
- **Uso:** solo **contexto** para 2026. No entra a `casos.parquet` ni al modelo.

## Que trae (dengue)
- Tabla 18: casos **acumulados del anio** por entidad territorial de procedencia, con % de signos de alarma y % de dengue grave, y casos esperados contra observados de las ultimas 4 semanas. Es una foto acumulada, **no una serie semanal**, y es por departamento o distrito, no por municipio.
- Casos notificados en la semana: SE43 = 3.821 (2.646 de la semana y 1.175 de semanas anteriores); SE44 = 4.914 (3.664 y 1.250).
- Acumulado nacional: **97.894** a la SE43 y **102.164** a la SE44 (38,1 % con signos de alarma, 1,0 % dengue grave).
- Incidencia nacional a la SE43: **290,3** por 100.000 en riesgo en 2026, contra **329,3** en el mismo periodo de 2025.
- Mayor carga acumulada a la SE44: Meta 14.395, Bolivar 10.484, Santander 7.851, Cesar 6.960, Norte de Santander 6.320.

## Limitaciones
- Cifras preliminares: el INS avisa que se ajustan por rezago de notificacion y clasificacion.
- Acumulado por departamento; no permite entrenar ni evaluar el modelo municipal.
- Las tablas salen del PDF; la extraccion automatica de la tabla 18 es desordenada (columnas intercaladas), por eso aqui solo se citan cifras leidas del texto.
