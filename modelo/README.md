# Modulo de prediccion territorial (`modelo/`, Persona 5)

Predice probabilidad de brote y casos esperados de dengue a **+2 semanas** por municipio a partir de `lakehouse/oro/dengue_municipio_semana.parquet` (o `entrega_modelo/casos.parquet` mientras llega clima IDEAM). No expone HTTP: genera un archivo precalculado (`data/predicciones/territoriales.json`) y un paquete Python importable in-process.

## Interfaz publica (contrato con Persona 4)

```python
from modelo import predecir_territorio, version

version()  # -> "terr-0.5.1"
data = predecir_territorio("lakehouse/oro/dengue_municipio_semana.parquet")  # rapido con cache si ya fue precalculado
```

- **Semantica temporal del JSON:** `anio` y `semana_epi` indican la **ultima semana observada** en los datos (ej. `2025`, semana `53`). `anio_objetivo` y `semana_epi_objetivo` indican la **semana exacta del pronostico** (`+ horizonte_semanas`), calculada con el calendario MMWR oficial de `scripts/semana_epi.py` (ej. `2026`, semana `2`).
- **Municipios ausentes y `datos_suficientes: false`:** cualquier municipio de DIVIPOLA ausente de `municipios[]` (42 municipios sin cobertura en `casos.parquet`) o con `datos_suficientes: false` (`nivel: "sin_datos"`) debe pintarse gris ("sin datos"), nunca verde.
- **Definicion oficial de brote y cortes:** documentada en [docs/definicion_brote.md](../docs/definicion_brote.md).
- **Formato visual sugerido:** cuando `prob_brote` es `0.0`, mostrar `<1%` en la UI.
- **Velocidad in-process:** `predecir_territorio(oro_path)` devuelve en milisegundos el JSON precalculado cuando coincide la huella del archivo y la version del modelo; el reentrenamiento completo ocurre en `make predicciones` o `python -m modelo.generar` (o con `forzar_reentreno=True`).

## Comandos

```sh
make predicciones          # orden automatico: lakehouse/oro/ -> entrega_modelo/casos.parquet -> _prueba
python -m modelo.generar --oro lakehouse/oro/dengue_municipio_semana.parquet --salida data/predicciones/territoriales.json
make predicciones-casos    # fuerza ejecucion sobre entrega_modelo/casos.parquet (solo SIVIGILA 2007-2025)
make predicciones-prueba   # fuerza ejecucion sobre lakehouse/oro/_prueba/dengue_municipio_semana.parquet
make test                  # corre pytest (contrato P4, cero fuga, 3 vias, Bortman IC95, offline, cache)
```

## Decisiones metodologicas

1. **Particion temporal estricta en 3 vias (sin fuga ni seleccion sobre test):**
   - **Train (`<=2022`):** entrena candidatos.
   - **Validacion (`2023`, purga 2 semanas):** selecciona modelos ganadores y calibra intervalos conformales Mondrian.
   - **Test intacto (`2024-2025`, purga 2 semanas):** evalua fuera de muestra en dos regimenes opuestos (brote record 2024 ~309k casos y descenso 2025 ~120k casos), reportando metricas globales y por anio.
2. **Definicion oficial de brote (Persona 3 — canal endemico Bortman / INS):** para cada `(cod_dane_municipio, semana_epi)` del anio `Y`, se calcula la media geometrica y el limite superior del **IC 95%** (distribucion *t* de Student sobre `ln(casos + 1)`) usando los **ultimos 7 anios previos `[Y-7, Y-1]`**. Se marca brote cuando `casos > max(ic95_sup, 5)` (piso operativo de 5 casos para evitar ruido de 1-4 casos aislados en municipios frios).
3. **Evaluacion de multiples alternativas (criterio C3):**
   - Regresion (6): `naive_ultima_semana`, `media_movil_4sem`, `misma_semana_anio_anterior`, `ridge_lineal`, `random_forest`, `hist_gradient_boosting`.
   - Clasificacion de brote (4): `naive_persistencia` (esperar a cruzar el IC 95%), `regresion_logistica`, `random_forest_clf`, `hist_gradient_boosting_clf`.
   - Reporta **alerta temprana sobre inicios nuevos de brote** (transicion de no-brote en `t` a brote en `t+2`), tasa real por nivel (`alto`/`medio`/`bajo`), calibracion de probabilidad y donde falla cada alternativa en `modelo/metricas_evaluacion.json`.
4. **Incertidumbre honesta (Mondrian conformal >=80%, conservador):** calibrado en validacion por tramos de casos (`0`, `1-9`, `10-49`, `>=50`) para reflejar la sobredispersión real del dengue, con cobertura condicional >=80% en todos los tramos en test intacto.
5. **Limitaciones declaradas (C4):**
   - El aporte cuantitativo fuerte esta en la **alerta temprana de brote** (PR-AUC y deteccion de inicios nuevos frente a `0%` de persistencia); en conteo puntual el aporte sobre repetir la ultima semana es equivalente a persistencia.
   - En operacion en tiempo real la semana `t` llega incompleta por retraso de notificacion SIVIGILA.
   - `modelo/divipola_municipios.json` incluye **1.124** codigos territoriales de Colombia (1.122 DIVIPOLA base + `27086` Belen de Bajira y `94663` Mapiripana) para operar 100% offline.
