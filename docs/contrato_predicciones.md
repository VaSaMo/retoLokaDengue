# Contrato de predicciones (Persona 5 -> Persona 4)

Estado: **propuesta de Persona 4**. Requiere OK de Persona 5 y del grupo.
Ultima edicion: 2026-12-04

## Decision: archivos, no API

Persona 5 entrega **archivos commiteados**, no un servicio HTTP.

Razones:

1. La demo tiene que correr con la red apagada. Un servicio aparte se cae en vivo.
2. Un segundo FastAPI mete CORS, dos deploys, dos puertos y version skew entre equipos.
3. Lo territorial es precalculable por naturaleza: la prediccion es municipio x semana,
   no depende de input del usuario. No hay nada que calcular por request.
4. Git es el transporte. Persona 5 regenera y commitea sin coordinar deploy.

Cuando SI haria falta una API: si la prediccion dependiera de input del usuario en
tiempo real con un modelo pesado. No es el caso.

## Nivel individual: no consume modelo

La pantalla de sintomas va por **reglas clinicas OMS/OPS** (ver `docs/contrato_app.md`
y `app/reglas/recomendacion_dengue.py`), propiedad del Equipo B.

No se publica una probabilidad individual entrenada con datos sinteticos.

El modulo del Equipo B ya tiene el gancho listo: `Respuestas.prob_dengue_modelo`
(0 a 1, opcional). Si Persona 5 llega a entrenarlo con datos reales, ese valor
**solo cambia el texto informativo**, nunca la recomendacion. El umbral de
0.5 que esta hoy en `_texto_modelo` es de ejemplo y hay que acordarlo.

## Artefacto 1: `data/predicciones/territoriales.json`

Lo genera Persona 5. Lo lee la app en `app/datos/riesgo.py`.

```json
{
  "generado_en": "2026-12-04T10:00:00Z",
  "version_modelo": "terr-0.3.1",
  "fuente_datos": "lakehouse/oro/dengue_municipio_semana.parquet@2026-12-04",
  "anio": 2026,
  "semana_epi": 49,
  "horizonte_semanas": 2,
  "municipios": [
    {
      "cod_dane_municipio": "05001",
      "nombre": "Medellin",
      "prob_brote": 0.72,
      "nivel": "alto",
      "casos_esperados": 134,
      "intervalo_casos": [98, 180],
      "casos_ultima_semana": 89,
      "datos_suficientes": true,
      "confianza": "media"
    }
  ]
}
```

### Campos y por que se exigen

| Campo | Tipo | Oblig. | Por que |
|---|---|---|---|
| `generado_en` | ISO 8601 UTC | si | La app muestra "actualizado hace X". Sin esto se puede demostrar data rancia sin saberlo |
| `version_modelo` | texto | si | Cuando algo se vea raro, saber que modelo lo produjo |
| `fuente_datos` | texto | si | Trazabilidad: que tabla oro y de que fecha |
| `anio`, `semana_epi` | int | si | Semana de referencia. Una sola definicion de semana epi en todo el proyecto |
| `horizonte_semanas` | int | si | La app rotula "proximas N semanas" desde aqui, no hardcoded |
| `cod_dane_municipio` | texto 5 digitos | si | Llave. Texto con ceros a la izquierda, NO int |
| `nombre` | texto | si | Para no obligar a la app a cargar la maestra DANE |
| `prob_brote` | float 0..1 | si | |
| `nivel` | `alto` / `medio` / `bajo` / `sin_datos` | si | **Persona 5 calcula los cortes.** Si la app define umbrales, el semaforo y las metricas del modelo se contradicen. Una sola fuente de verdad |
| `casos_esperados` | int | no | |
| `intervalo_casos` | [int, int] | no | Incertidumbre honesta. Un numero pelado se lee como certeza |
| `casos_ultima_semana` | int | no | Contexto observado vs predicho |
| `datos_suficientes` | bool | si | `false` -> la app pinta **gris "sin datos"**, nunca verde. Ausencia de datos NO es riesgo bajo |
| `confianza` | `alta` / `media` / `baja` | no | Permite atenuar visualmente sin logica propia en la app |

### Reglas de consumo (lado app)

- Municipio ausente de `municipios` -> la app muestra "sin datos". No interpola, no inventa.
- `datos_suficientes: false` -> se fuerza `nivel = sin_datos` en la UI aunque venga otro valor.
- Si el archivo no existe o no parsea -> la app cae a `data/stub/territoriales.json`
  y muestra un banner visible de "datos de demostracion".
- La app nunca recalcula `nivel` a partir de `prob_brote`.

## Artefacto 2 (opcional): modulo Python in-process

Si Persona 5 necesita regenerar desde la app o desde un paso de build:

```python
# modelo/__init__.py  -- paquete que entrega Persona 5
def predecir_territorio(oro_path: str) -> dict:
    """Devuelve el dict con el esquema de territoriales.json."""

def version() -> str:
    """Identificador del modelo, igual al campo version_modelo."""
```

Se importa en proceso. Sin HTTP entre equipos.

## Regeneracion

```
python -m modelo.generar --oro lakehouse/oro/dengue_municipio_semana.parquet \
                         --salida data/predicciones/territoriales.json
```

Se commitea el JSON resultante.

## Pendientes de Persona 5

- [ ] Confirmar este esquema o proponer cambios **antes** de escribir el generador.
- [ ] Definir la regla de "brote" (horizonte, umbral) y escribirla en `docs/definicion_brote.md`.
      Sin eso no hay target que entrenar.
- [ ] Definir los cortes de `nivel`.
- [ ] Definir el criterio de `datos_suficientes` (p.ej. minimo de semanas de historia).
