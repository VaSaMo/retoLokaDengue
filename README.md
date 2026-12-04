# retoLokaDengue

Sistema de alerta temprana de dengue en dos niveles: territorial (riesgo de brote
por municipio) e individual (orientacion segun sintomas).

**Prototipo de hackathon. Datos de demostracion. Orienta, no diagnostica.**

## Estado

| Pieza | Responsable | Estado |
|---|---|---|
| App web | Persona 4 | esqueleto funcional, corre sin red |
| Reglas clinicas (`app/reglas/reglas.yaml`) | Equipo B / Persona 3 | **vacio, sin fuentes citadas** |
| Textos educativos y consentimiento | Equipo B / Persona 3 | pendiente |
| Lakehouse (`lakehouse/`) | Equipo A | pendiente |
| Modelo territorial | Persona 5 | pendiente. La app consume un stub |

## Correr la app

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m uvicorn main:app --reload --app-dir app --port 8000
```

Abrir http://127.0.0.1:8000

Mientras las reglas clinicas no tengan fuente citada, **toda** consulta devuelve
"acuda a urgencias". Para ver las otras salidas durante el desarrollo:

```powershell
$env:PERMITIR_REGLAS_SIN_VALIDAR = "1"
```

En ese modo la app muestra un banner de advertencia que no se puede ocultar.

## Pruebas

```powershell
.venv\Scripts\python.exe -m pytest
```

Gate clinico (falla a proposito hasta que el Equipo B cite fuentes):

```powershell
.venv\Scripts\python.exe -m pytest app/reglas/test_gate_clinico.py -m gate_clinico
```

## Estructura

```
app/
  main.py                 rutas FastAPI
  reglas/
    motor.py              evalua reglas. Sin eval(), operadores cerrados
    reglas.yaml           PROPIEDAD DEL EQUIPO B
    test_motor.py         comportamiento del motor
    test_gate_clinico.py  gate de fuentes citadas
  datos/
    riesgo.py             lee predicciones; cae al stub si no existen
    reportes.py           escribe reportes anonimizados a SQLite
  templates/              mobile first
  static/estilos.css
data/
  stub/territoriales.json        datos sinteticos de demo (commiteado)
  predicciones/territoriales.json  lo genera Persona 5 (aun no existe)
docs/
  contrato_app.md          campos de la app y por que se pide cada uno
  contrato_predicciones.md contrato con Persona 5
```

## Decisiones de arquitectura

1. **La app no lee el lakehouse.** Solo consume `data/predicciones/territoriales.json`.
   Asi no se bloquea si el lakehouse o el modelo se atrasan.
2. **Archivos, no API, entre equipos.** Un segundo servicio HTTP mete CORS, dos
   deploys y un 502 en vivo. Ver `docs/contrato_predicciones.md`.
3. **El nivel individual no usa modelo.** Reglas OMS/OPS. No se publican
   probabilidades entrenadas con datos sinteticos.
4. **Fail-safe.** Dato faltante o regla sin validar -> urgencias. Desconocido
   no es seguro.
5. **Las reglas son datos, no codigo.** El Equipo B cambia umbrales sin tocar
   Python, y cada regla exige su fuente citada.
6. **`datos_suficientes: false` se pinta gris, nunca verde.** Ausencia de datos
   no es riesgo bajo.
7. **La app corre sin red**, desde `data/stub/`. La demo no depende de ningun portal.
8. **Anonimizacion al escribir.** Sin texto libre, edad en bandas, fecha a dia,
   nada mas fino que municipio.

## Pendientes que bloquean a otros

- Equipo B: llenar `reglas.yaml` con fuentes citadas, y los textos de `/info`,
  `/consentimiento` y `/seguimiento`.
- Persona 5: confirmar `docs/contrato_predicciones.md` y escribir
  `docs/definicion_brote.md` (sin definicion de brote no hay target que entrenar).
- Equipo A: tabla oro con la llave `(cod_dane_municipio, anio, semana_epi)`
  y una sola definicion de semana epidemiologica.
