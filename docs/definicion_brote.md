# Definicion de brote, cortes de nivel y criterio de datos suficientes

Acordado entre **Persona 3 (Investigacion y producto)**, **Persona 4 (App web)** y **Persona 5 (Modelo territorial)**.
Implementado en `modelo/features.py` y `modelo/territorial.py` (version `terr-0.5.0`).

## 1. Definicion oficial de brote (target del modelo)

Seguimos el metodo de **canal endemico por media geometrica e IC 95%** (Bortman / INS), definido por Persona 3:

- Para cada municipio (`cod_dane_municipio`) y semana epidemiologica (`semana_epi`) del anio `Y`, se toman las observaciones de los **ultimos 7 anios previos `[Y-7, Y-1]`** (nunca el anio `Y` ni anios futuros -> cero fuga de datos).
  - La semana 53 (solo ocurre en anios como 2008, 2014, 2020 y 2025) usa como referencia historica la serie de la semana 52.
- Se aplica la transformacion logaritmica estandar para conteos con ceros: `z_i = ln(casos_i + 1)`.
- Con media `mean_z` y desviacion muestral `std_z` sobre los `n` anios previos (`n >= 2`), se calcula el limite superior del intervalo de confianza del **95 %** con distribucion *t* de Student (`df = n - 1`):
  - Media geometrica (referencia de alerta): `media_geom_7a = exp(mean_z) - 1`
  - Limite superior IC 95 %: `ic95_sup_7a = exp(mean_z + t_{0.975, n-1} * std_z / sqrt(n)) - 1`
- **Piso operativo de 5 casos** (aprobado por Persona 3):
  - `umbral_brote = max(ic95_sup_7a, 5)`
  - Sin este piso, el 58 % de los "brotes" en Colombia corresponderian a municipios frios pasando de 0 a 1-4 casos aislados.
- **Etiqueta binaria a horizonte +2 semanas:** `target_brote = 1` si `casos(t + 2) > umbral_brote(t + 2)`, `0` en caso contrario.

## 2. Cortes del semaforo territorial (`nivel`)

**Persona 5 es la fuente unica de verdad** para `nivel` (la app nunca recalcula cortes):

| Nivel | Criterio | Significado operativo |
|---|---|---|
| `alto` | `prob_brote >= 0.60` **o** (`casos_esperados > umbral_brote` y `casos_esperados >= 5`) | Alta probabilidad de brote o brote en curso en `t + 2`. En test 2024-2025 la tasa real de brote supera el 75 %. |
| `medio` | No es `alto`, y (`prob_brote >= 0.30` **o** (`casos_esperados > media_geom_7a` y `casos_esperados >= 3`)) | **Zona de alerta temprana** (captura inicios nuevos antes de que el brote explote). |
| `bajo` | Resto de municipios con `datos_suficientes = true` | Por debajo de la media geometrica y baja probabilidad de brote (<1 % tasa real en test). |
| `sin_datos` | `datos_suficientes = false` (o municipio ausente de `municipios[]`) | Ausencia de datos suficientes; la UI pinta gris, nunca verde. |

## 3. Criterio de `datos_suficientes` y calendario objetivo

- `datos_suficientes = true` exige:
  1. Al menos **12 semanas** de historial epidemiologico en la tabla de entrada, **y**
  2. Presencia de registro no nulo en la ultima semana observada `(anio, semana_epi)`.
- **Calendario MMWR unico (`scripts/semana_epi.py`):** `anio` y `semana_epi` en `territoriales.json` son la **ultima semana observada**; `anio_objetivo` y `semana_epi_objetivo` son la semana exacta del pronostico (`+ horizonte_semanas`) calculada con `semanas_en_anio()` (respetando anios de 52 y 53 semanas, p. ej. 2025 S53 + 2 -> 2026 S02).
