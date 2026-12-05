# retoLokaDengue

Sistema de alerta temprana de dengue en dos niveles: territorial (riesgo de brote
por municipio) e individual (orientacion segun sintomas).

**Prototipo de hackathon. Datos de demostracion. Orienta, no diagnostica.**

## Estado

| Pieza | Responsable | Estado |
|---|---|---|
| App web | Persona 4 | esqueleto funcional, corre sin red |
| Reglas clinicas (`app/reglas/recomendacion_dengue.py`) | Equipo B / Persona 3 | entregadas, con fuentes citadas. Pendiente revision por personal de salud |
| Texto de consentimiento | Equipo B / Persona 3 | pendiente |
| Lakehouse (`lakehouse/`) | Equipo A | plata y oro reproducibles con `make reproducir-datos` |
| Modelo territorial (`modelo/`) | Persona 5 | entregado (`terr-0.5.1`); se reproduce con `make reproducir`. Ver `modelo/README.md` |

## Correr la app

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m uvicorn main:app --reload --app-dir app --port 8000
```

Las dependencias estan partidas en tres: `requirements.txt` trae solo la app
web (es lo que instala Vercel, donde el bundle no puede pesar),
`requirements-datos.txt` trae pandas, duckdb y scikit-learn para el lakehouse y
el modelo, y `requirements-dev.txt` incluye los dos mas pytest. En local y en
CI se instala `requirements-dev.txt`.

Abrir http://127.0.0.1:8000

Las reglas clinicas vienen del Equipo B con fuentes citadas, pero su propio
archivo pide revision profesional antes de uso real: la app muestra un banner
de prototipo que no se oculta.

## Reproducir los datos y el modelo

Desde un clon limpio, con `pip install -r requirements-dev.txt`:

```sh
make reproducir-datos   # ~10 s: plata -> contrato -> oro -> pruebas de la oro
make reproducir         # lo anterior + modelo territorial (varios minutos)
```

Equivale a `python scripts/reproducir.py [--sin-modelo]`. Pasos:

1. `scripts/preparar_plata.py` copia `entrega_modelo/casos.parquet` y `clima.parquet` a
   `lakehouse/plata/` verificando su SHA-256 contra `entrega_modelo/SHA256SUMS`.
2. `scripts/validar_contrato.py` revisa llave, nulos, rangos y calendario completo.
3. `scripts/construir_oro.py` une casos y clima y deriva rezagos y promedios moviles.
4. `tests/test_oro.py` verifica llave unica, rezagos por municipio, determinismo y filtros.
5. `python -m modelo.cli --oro ...` entrena, evalua y escribe en `build/reproduccion/`
   (no pisa `data/predicciones/`) y compara con el JSON versionado.

Los datos crudos (bronce) no se versionan por peso y por los datos personales de los
microdatos del INS; se obtienen con los scripts de `ingesta/` (ver `lakehouse/bronce/*/README.md`).
Detalle del contrato: `docs/contrato_datos.md`. Calidad y limitaciones de los datos:
`lakehouse/plata/README.md` y `docs/decisiones_y_limitaciones.md`.

## Pruebas

```powershell
.venv\Scripts\python.exe -m pytest
```

68 pruebas. Las que mas importan:

- `app/reglas/test_adaptador.py` - una respuesta de alarma sin contestar nunca
  puede terminar en "manejo en casa", y los 7 ejemplos del Equipo B quedan
  clavados como regresion.
- `app/datos/test_reportes.py` - los campos personales rechazan el reporte.
- `app/test_rutas.py` - el aviso "orienta, no diagnostica" esta en todas las
  pantallas; un municipio sin datos no se pinta como riesgo bajo.

## Estructura

```
app/
  main.py                      rutas FastAPI
  test_rutas.py                extremo a extremo
  reglas/
    recomendacion_dengue.py    PROPIEDAD DEL EQUIPO B: reglas y textos
    adaptador.py               formulario -> reglas, con fail-safe
    test_adaptador.py
  datos/
    riesgo.py                  lee predicciones; cae al stub si no existen
    reportes.py                escribe reportes anonimizados a SQLite
    test_reportes.py
  templates/                   mobile first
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
3. **El nivel individual no usa modelo.** Reglas de Minsalud/OPS del Equipo B.
   `prob_dengue_modelo` es opcional y solo cambia texto, nunca la recomendacion.
4. **Fail-safe.** Dato faltante o regla sin validar -> urgencias. Desconocido
   no es seguro.
5. **Las reglas viven en un solo archivo, del Equipo B.** La app no duplica ni
   reinterpreta logica clinica: la llama a traves del adaptador. Un segundo
   lugar donde decidir urgencias seria la peor clase de bug.
6. **`datos_suficientes: false` se pinta gris, nunca verde.** Ausencia de datos
   no es riesgo bajo.
7. **La app corre sin red**, desde `data/stub/`. La demo no depende de ningun portal.
8. **Anonimizacion al escribir.** Sin texto libre, edad en bandas, fecha a dia,
   nada mas fino que municipio.

## Pendientes que bloquean a otros

- Equipo B: `docs/campos_clinicos_app.md` (las reglas lo referencian y no esta
  en el repo), texto de consentimiento, y revision por personal de salud.
