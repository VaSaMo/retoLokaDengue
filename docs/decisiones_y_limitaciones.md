# Decisiones, limitaciones y pasos siguientes

Resumen consolidado del trabajo de datos (casos y clima). El detalle por fuente esta en `lakehouse/bronce/<fuente>/README.md` y el esquema en [contrato_datos.md](contrato_datos.md). Ultima actualizacion: 2026-12-04.

## 1. Alcance

- **Que se pronostica:** casos de dengue por **municipio y semana epidemiologica** (nivel territorial), con clima como variable explicativa.
- **Nivel individual:** no hay microdatos clinicos abiertos con gravedad; el seguimiento individual se plantea como **reglas clinicas OMS/OPS**, no como modelo predictivo con cifras de rendimiento.
- **Periodo:** casos 2007-2025; clima util desde 2020 (ver limitaciones).

## 2. Fuentes y cobertura

| Dato | Fuente | Cobertura real | Estado |
|---|---|---|---|
| Casos 2007-2024 | SIVIGILA abierto, datos.gov.co (`4hyg-wa9d`, `wns8-p38i`) | municipio x semana, dengue / grave / mortalidad | Hecho |
| Casos 2025 | Microdatos INS (evento 210), Excel del equipo | solo dengue; grave y mortalidad = nulo | Hecho |
| Casos 2026 | No hay | - | **Pendiente** |
| Poblacion | Proyecciones DANE 2005-2042 | 6 municipios sin dato | Hecho |
| Lluvia, temperatura, humedad | IDEAM, datos.gov.co (estaciones automaticas) | parcial, ver seccion 4 | En curso (Persona B) |
| Cruce estacion-municipio | Catalogo IDEAM + DIVIPOLA | enlaces para el 90-94 % de los municipios con casos | Hecho |

## 3. Decisiones de diseno: ventajas y costos

| Decision | Ventaja | Costo / riesgo |
|---|---|---|
| Agregar a municipio x semana | Datos abiertos, reproducibles, sin datos personales | No permite modelar a nivel individual |
| 2025 desde microdatos | Verificado: agregados 2020-2024 coinciden con SIVIGILA abierto, **0 diferencias** | Sin dengue grave ni mortalidad en 2025; los microdatos son datos personales (nunca al repo) |
| Calendario completo con ceros | El modelo ve las semanas sin casos | Municipios que nunca reportaron dengue no aparecen (1.082 en casos) |
| Descartar EXTERIOR, procedencia desconocida y "municipio desconocido" | No se pueden asignar a un municipio | Se pierde ~0,6 % de los casos |
| Semana epidemiologica MMWR (domingo a sabado) | Las semanas 53 de SIVIGILA (2008, 2014, 2020) coinciden con el calendario | **No se verifico fecha a fecha** contra SIVIGILA |
| Cruce estacion -> municipio con enlaces (propia o hasta 3 cercanas a <30 km) | En una prueba de 2 meses (oct-nov 2025) el clima cubrio **67-71 %** de los municipio-semanas de casos, contra **24-29 %** con una estacion por municipio | Una estacion cercana puede estar a otra altitud y sesgar la temperatura en zona andina (se guarda `altitud_estacion`); promedio simple entre estaciones |
| Umbrales por estacion-semana (minimo de dias con dato, rangos plausibles) | Evita medias con pocos datos y sensores danados | Mas nulos en semanas con pocas lecturas |

## 4. Limitaciones conocidas

**Casos**
- **No hay 2026 por municipio** (los microdatos no se publican abiertos y los organizadores no los tienen). El boletin INS da 97.894 casos acumulados a la semana 43 y 102.164 a la 44, solo por departamento (ver `lakehouse/bronce/ins_boletin/README.md`). Con la incidencia nacional del boletin, 2026 va **por debajo de 2025** al mismo corte (290,3 contra 329,3 por 100.000), asi que no lo llamamos brote record. El modelo no ve 2026.
- 2025: sin dengue grave ni mortalidad.
- Los casos son notificados: hay subregistro y retrasos; los datos recientes se ajustan.
- Poblacion = proyeccion DANE, no censo; nula en 6 municipios (13490, 23682, 23815, 27086, 27493, 94663).

**Clima**
- Los datasets abiertos son de estaciones **automaticas** (~600 a 900 distintas), no las 19.870 del catalogo.
- **Antes de 2019-2020 el clima abierto no es consultable** (la API se agota).
- Cobertura de descarga **parcial** al momento de escribir esto: temperatura y humedad desde 2019-09, lluvia desde 2018-02 y temperatura y humedad desde 2019-05/06 (las descargas siguen hacia atras).
- **La red de estaciones cambia mucho:** en una semana de muestra, temperatura 313 estaciones (jun-2020), 84 (dic-2023), 79 (jun-2024), 363 (dic-2025). Hay semanas con poco o ningun dato; `n_estaciones` indica el respaldo de cada fila.
- La lista de estaciones de `estaciones_con_datos.py` sale de ventanas muestreadas y puede perder alguna; la lista real sale de los datos descargados.
- **Lluvia ~988 mm revisada:** el valor 988,00 se repetía 13 veces en Becerril y Agustín Codazzi (Cesar, zona seca): sensor pegado. El tope semanal por estación bajó de 1.000 a 600 mm (maximo actual 597 mm; afecta a ~0,05 % de las filas).
- **Sensores pegados (revisado):** ademas del 988,00 de Cesar, se descartan rachas de >= 5 dias seguidos con el mismo valor diario (>= 3 en lluvia > 0,5 mm). Afecta 3,7 % de los dias de humedad (136 estaciones, p. ej. Cuitiva 27,1 % por 1.463 dias, Ocana 1,0 %), 0,17 % de temperatura y 0,15 % de lluvia.
- **Efecto del tope de lluvia 600 mm:** descarta 420 de 148.479 estacion-semanas (0,28 %). Captura sensores pegados (Venecia ~236 mm/dia, Quibdo 345,6 mm/dia) pero tambien recorta algunas semanas legitimas muy lluviosas del Choco y la costa Pacifica (Rio Iro, Tumaco, Bojaya): quedan en nulo, no subestimadas.
- **Posible ruido en temperatura (puede explicar que el clima no mejore la ablacion):** 68 % de las filas con temperatura vienen de municipios sin estacion propia (promedio de hasta 3 a < 30 km) y en ~40 % las estaciones enlazadas difieren > 500 m de altitud (~3 C). Alternativa: `cruzar_estaciones.py --max-cercanas 1` (pierde ~20 % de cobertura; 2024: 28 % a 19 %). No se adopto por defecto sin probarla en el modelo.
- **Hueco 2022-2024 (cobertura 25-44 %):** decision de dejarlo en nulo, sin imputar; el modelo debe usar `n_estaciones` o un indicador de dato faltante.
- La prueba de integracion uso solo 2 meses (oct-nov 2025): sirve para comparar metodos, no para estimar la cobertura final.

**Modelo**
- Validar siempre **en el tiempo** (entrenar con el pasado, probar con el futuro) y contra una **linea base ingenua**. 2024 fue un brote record (~309 mil casos) y 2025 bajo (~120 mil): reportar metricas por anio.
- Si el clima solo cubre parte del periodo, entrenar con clima solo donde exista y decirlo.

## 5. Que dice la investigacion (resumen)

Busqueda hecha el 2026-12-04; son resumenes, no una revision sistematica.

- **Hay modelos de pronostico en Colombia** a escala nacional y departamental ([random forest vs redes neuronales, PLOS NTD](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7537891/)) y en ciudades ([Cali, Cucuta, Medellin, Leticia](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12400830/)). Un modelo nacional agrupado predijo mejor que modelos por departamento; el clima aporto mas a 3 y 6 meses que a corto plazo. No encontre un modelo publicado para **todos los municipios**.
- En Brasil, una [LSTM comparada con random forest y LASSO](https://www.medrxiv.org/content/10.1101/2020.01.23.20018556v1.full.pdf) tuvo el menor error; hay trabajos que anaden [movilidad humana y clima](https://nature.com/articles/s41467-024-48465-0.pdf).
- **Factores asociados a brotes:** temperatura, lluvia y humedad con rezago; [El Nino (el efecto varia por lugar)](https://pmc.ncbi.nlm.nih.gov/articles/PMC12259752); urbanizacion y densidad; almacenamiento de agua en casas ([revision](https://pmc.ncbi.nlm.nih.gov/articles/PMC11434940)); cambios de serotipo e inmunidad poblacional; movilidad humana. Serotipos y movilidad no estan en datos abiertos que tengamos: quedan como trabajo futuro.

## 6. Pasos siguientes

1. **Conseguir casos 2026** (microdatos o al menos boletin por departamento): es el mayor hueco.
2. Terminar las descargas de clima (lluvia 2020-2023; temperatura y humedad 2019) y regenerar `clima.parquet` con `construir_clima.py` de la rama integrada.
3. Validar y construir la tabla oro: `python scripts/validar_contrato.py` y `python scripts/construir_oro.py`.
4. Entrenar el modelo con validacion temporal y linea base; documentar metricas por anio.
5. Verificar la semana epidemiologica contra una semana conocida de SIVIGILA.
6. Presentacion: diagrama del pipeline (3 fuentes, bronce-plata-oro), tabla honesta de cobertura y limites.
7. Mezclar `feat/clima-cruce` y `feat/casos` en `dev` (PR) y, al final, `dev` en `main`.

## 7. Sin verificar

- Cobertura final del clima 2020-2025 (depende de las descargas en curso).
- Que `construir_clima.py` rinda igual sobre varios anios (solo probado con 2 meses).
- ~~Que la semana MMWR coincida fecha a fecha con la de SIVIGILA.~~ Verificado (2026-12-04): `scripts/semana_epi.py` aplicado a la fecha de inicio de sintomas (`INI_SIN`) coincide con `SEMANA`/`ANO` de los microdatos 2020-2025 (100 % en 2022, 2023 y 2025; 4 de 309.627 casos difieren en 2024 y 0,2-0,4 % en 2020-2021). La semana de SIVIGILA es la de inicio de sintomas, no la de notificacion: las ultimas semanas se corrigen hacia arriba por rezago.
- Las cifras del boletin INS 2026 (97.894 a la semana 43 y 102.164 a la 44) se leyeron del PDF del BES; son preliminares y se ajustan por rezago.
