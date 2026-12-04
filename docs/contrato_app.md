# Contrato de datos de la app (Persona 4)

Estado: **esqueleto**. Los campos clinicos y sus umbrales los define y cita el Equipo B.
Ultima edicion: 2026-12-04

## Principios que la app implementa

1. **Seguridad clinica primero.** Si se dispara una regla de alarma, la salida es
   URGENCIAS sin consultar ningun modelo.
2. **Fail-safe.** Dato faltante o regla no definida -> URGENCIAS, nunca "manejo en casa".
   Desconocido no es seguro.
3. **Orienta, no diagnostica.** El aviso vive en el layout base, no por pantalla,
   para que sea imposible olvidarlo en una pantalla nueva.
4. **Minimizacion.** Cada campo pedido tiene que justificar su existencia en la columna
   "por que" de esta tabla. Si no la tiene, no se pide.
5. **Anonimizacion al escribir**, no despues.

## Reportes de usuario: lo que se guarda

| Campo | Tipo | Oblig. | Por que se pide |
|---|---|---|---|
| `id_reporte` | uuid4 | si | Llave aleatoria. Sin vinculo a dispositivo ni a sesion |
| `cod_dane_municipio` | texto 5 | si | Senal territorial. Granularidad minima permitida |
| `rango_edad` | banda de 10 anios | si | Edad modula riesgo. Banda, no anio exacto: municipio chico + edad exacta + sintomas identifica persona |
| `dia_enfermedad` | int 1..14 | si | La etapa critica es dia 4-6. Sin esto no se puede orientar |
| `sintomas` | lista de ids cerrados | si | Entrada de las reglas. Lista cerrada, **nunca texto libre** |
| `fecha_reporte` | fecha (dia) | si | Serie temporal. Dia, no timestamp: la hora exacta reidentifica |
| `salida_entregada` | URGENCIAS/VIGILANCIA/CASA | si | Auditoria: que le dijimos y con que version de reglas |
| `version_reglas` | texto | si | Idem |

### Prohibido guardar

Nombre, documento, telefono, correo, direccion, barrio, coordenadas, IP,
user-agent, texto libre de cualquier tipo.

El texto libre es la fuga de PII mas facil que existe. La app rechaza el campo
si llega, no lo recorta.

## Consentimiento

Pantalla propia antes de guardar cualquier cosa. No un checkbox escondido en el
formulario. Textos: Equipo B.

## Campos clinicos: PENDIENTE EQUIPO B

La app trae el **motor** de reglas listo (`app/reglas/motor.py`). El Equipo B llena
`app/reglas/reglas.yaml`: ids de sintomas, umbrales y la **fuente citada por regla**.

El gate `app/reglas/test_gate_clinico.py` falla mientras alguna regla tenga
`fuente: PENDIENTE_B`. Correrlo asi:

```
python -m pytest app/reglas/test_gate_clinico.py -m gate_clinico
```

Mientras ese gate no pase, la app muestra en pantalla un banner de
"reglas sin validar". No se oculta.

## Lo que la app consume de otros

| De quien | Artefacto | Documento |
|---|---|---|
| Persona 5 | `data/predicciones/territoriales.json` | `docs/contrato_predicciones.md` |
| Equipo B | `app/reglas/reglas.yaml` + textos | este documento |
| Equipo A | nada directo. La app no lee el lakehouse | - |

La app **no** lee la tabla oro. Solo el JSON de predicciones. Asi no se bloquea
si el lakehouse se atrasa.
