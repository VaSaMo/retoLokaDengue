# Contrato de datos de la app (Persona 4)

Ultima edicion: 2026-12-04

## Reparto de propiedad

| Archivo | Dueno | Que es |
|---|---|---|
| `app/reglas/recomendacion_dengue.py` | **Equipo B / Persona 3** | Las reglas clinicas y los textos. Fuentes citadas en su encabezado |
| `app/reglas/adaptador.py` | Persona 4 | Capa entre el formulario y las reglas. No contiene logica clinica |
| `app/main.py`, `app/templates/` | Persona 4 | Rutas y pantallas |
| `app/datos/` | Persona 4 | Lectura de predicciones y escritura anonimizada |

El Equipo B edita su archivo sin pedir permiso. Si cambia la forma de
`Respuestas` o de `Resultado`, avisa: eso si rompe el adaptador.

## Principios que la app implementa

1. **Seguridad clinica primero.** Si hay un signo de alarma, la salida es
   `urgencias`. El modelo territorial no la cambia: solo agrega contexto.
2. **Sin responder no es "no".** Las preguntas de alarma exigen si/no explicito.
   Esto lo garantiza el adaptador, no el dataclass: `Respuestas` tiene los
   booleanos en `False` por defecto, lo cual es correcto para Python pero
   peligroso para un formulario a medio llenar.
3. **Fail-safe.** Falta una respuesta de alarma, la edad, o el dia habiendo
   fiebre -> `urgencias`. Desconocido no es seguro.
4. **Orienta, no diagnostica.** El aviso vive en el layout base, no por
   pantalla, para que una pantalla nueva no pueda olvidarlo.
5. **Minimizacion.** Cada campo guardado justifica su existencia abajo.
6. **Anonimizacion al escribir**, no despues.

## Salidas posibles

`urgencias`, `vigilancia`, `casa`, `sin_fiebre`. Las define el Equipo B en
`recomendacion_dengue.py`. La app no inventa salidas ni reinterpreta estas.

## Rangos de edad

`<1`, `1-4`, `5-14`, `15-44`, `45-64`, `65+`

No son bandas de 10 anios: son los cortes con sentido clinico del Equipo B
(menor de 1 anio y 65 y mas son motivo de vigilancia). Una sola definicion en
todo el proyecto: `adaptador.RANGOS_EDAD`, que importa tambien `datos/reportes.py`.

## Reportes de usuario: lo que se guarda

| Campo | Tipo | Oblig. | Por que se pide |
|---|---|---|---|
| `id_reporte` | uuid4 | si | Llave aleatoria. Sin vinculo a dispositivo ni sesion |
| `cod_dane_municipio` | texto 5 | **no** | Senal territorial. Opcional a proposito: obligarlo empuja a mentir. Granularidad minima permitida |
| `rango_edad` | ver arriba | si | Modula riesgo. Rango, no edad exacta: municipio chico + edad exacta + sintomas identifica persona |
| `dia_enfermedad` | 1..14 | no | La fase critica cae entre el dia 3 y el 7 |
| `senales` | ids cerrados | si | Signos y sintomas en `True`. Lista cerrada, **nunca texto libre** |
| `fecha_reporte` | fecha (dia) | si | Serie temporal. Dia, no timestamp: la hora exacta reidentifica |
| `tipo_reporte` | inicial / seguimiento | si | Distingue primera consulta de evolucion |
| `recomendacion` | ver arriba | si | Auditoria: que le dijimos |
| `fase` | febril / critica / cede_fiebre / recuperacion | no | Contexto para el analisis |
| `version_reglas` | texto | si | Con que version de reglas se dijo |

### Prohibido guardar

Nombre, documento, telefono, correo, direccion, barrio, coordenadas, IP,
user-agent, fecha de nacimiento, edad exacta, y texto libre de cualquier tipo.

El texto libre es la fuga de PII mas facil que existe. La app **rechaza el
reporte completo** si llega un campo prohibido; no lo recorta. Un recorte
silencioso esconde un bug del formulario.

Se vigila en `app/datos/test_reportes.py`.

## Consentimiento

Pantalla propia antes de guardar nada, no un checkbox dentro del formulario.
`/reportar` y `/seguimiento` redirigen a `/consentimiento` sin la cookie.
El texto legal definitivo lo redacta el Equipo B.

## Lo que la app consume de otros

| De quien | Artefacto | Documento |
|---|---|---|
| Equipo B | `app/reglas/recomendacion_dengue.py` | su propio encabezado |
| Persona 5 | `data/predicciones/territoriales.json` | `docs/contrato_predicciones.md` |
| Equipo A | nada directo. La app no lee el lakehouse | - |

## Pendientes

- Equipo B: `docs/campos_clinicos_app.md`, que las reglas referencian y aun no
  esta en el repo. Texto de consentimiento. Revision por personal de salud.
- Persona 5: `prob_dengue_modelo` es opcional y hoy va en `None`. Cuando exista,
  acordar el umbral que hoy esta como ejemplo en `_texto_modelo`.

## Flujo de tarjetas (AnticipaD)

El formulario de una sola pagina paso a ser un flujo de una pregunta por
pantalla. Lo que cambio y lo que no:

| Cosa | Donde vive | Cambio |
|---|---|---|
| Guion de preguntas | `reglas/textos_formulario.py` (`TARJETAS`) | nuevo, lo edita el Equipo B |
| Logica clinica | `reglas/recomendacion_dengue.py` | sin tocar |
| Evaluacion | servidor, `/api/evaluar` | el navegador solo dibuja |
| Formulario sin JavaScript | `/formulario` | mismo endpoint, mismos campos |

El navegador NO clasifica. Manda las respuestas a `/api/evaluar` y recibe el
veredicto de las reglas. Una segunda implementacion en JavaScript seria una
segunda verdad clinica.

### Consentimiento

Ya no hay casilla bloqueante ni cookie. El consentimiento es una linea bajo el
boton principal, porque no recogemos ningun dato personal: lo unico que se
guarda es municipio, rango de edad, senales y dia de enfermedad.

### Semaforo visual: solo sube

`adaptador.nivel_visual()` traduce la salida del Equipo B a rojo/amarillo/verde
y puede SUBIR un `casa` a amarillo en dos casos:

- fase critica o el dia en que cede la fiebre;
- municipio en riesgo territorial alto.

Nunca baja. Un municipio tranquilo no puede volver verde lo que las reglas
dejaron en vigilancia.

### Rangos de edad

Se mantienen los del Equipo B (`<1`, `1-4`, `5-14`, `15-44`, `45-64`, `65+`),
con etiquetas en lenguaje comun. Bandas "comodas" de 10 anios borrarian los dos
cortes que cambian la recomendacion: menor de 1 anio y 65 o mas.

### Clima del panel territorial

`datos/clima.py` genera valores deterministas por municipio y semana, marcados
como simulados en la UI. El contrato de Persona 5 no entrega clima todavia.
