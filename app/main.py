"""AnticipaD - app web de alerta temprana de dengue (Persona 4).

Decisiones de arquitectura:

- No lee el lakehouse. Solo `data/predicciones/territoriales.json` (Persona 5).
- La logica clinica vive en `app/reglas/recomendacion_dengue.py`, propiedad del
  Equipo B. Esta app no la duplica ni la reinterpreta: la llama a traves de
  `app/reglas/adaptador.py`.
- La regla siempre gana. El riesgo territorial y el modelo individual solo
  pueden SUBIR el nivel mostrado, nunca bajarlo (`adaptador.nivel_visual`).
- El aviso "orienta, no diagnostica" vive en el layout base para que sea
  imposible olvidarlo en una pantalla nueva.
- Corre sin red.

Por que el servidor evalua y el navegador solo dibuja:

  El flujo de tarjetas (una pregunta por pantalla, avance automatico) necesita
  estado en el cliente. Pero la clasificacion NO se hace en JavaScript: el
  navegador manda las respuestas a `/api/evaluar` y el servidor responde con el
  veredicto de las reglas del Equipo B. Asi hay una sola implementacion de la
  logica clinica, y un navegador viejo o un script bloqueado no pueden producir
  un "verde" que las reglas nunca dieron. `/formulario` es el mismo flujo en una
  sola pagina, sin JavaScript.
"""

from __future__ import annotations

import json
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from datos.clima import NACIONALES, clima_municipio
from datos.reportes import (
    ReporteInvalido,
    contar_reportes_municipio,
    guardar_reporte,
    senales_de_respuestas,
)
from datos.riesgo import cargar_riesgo, filtrar
from reglas.adaptador import (
    ALARMA_INVERTIDA,
    AYUDAS,
    CAMPOS_ALARMA,
    CAMPOS_CONTEXTO,
    CAMPOS_SINTOMAS,
    ETIQUETAS_ALARMA,
    ETIQUETAS_CONTEXTO,
    ETIQUETAS_RIESGO,
    ETIQUETAS_SINTOMAS,
    EVOLUCIONES,
    PREGUNTAS_SUELTAS,
    RANGOS_EDAD,
    SIGNOS_DE_ALARMA_TEXTO,
    TITULOS_ETAPAS,
    VERSION_REGLAS,
    DatosIncompletos,
    FormularioDict,
    construir_respuestas,
    evaluar_respuestas,
    nivel_visual,
    resultado_datos_incompletos,
)
from reglas.textos_formulario import (
    BIENVENIDA,
    EVOLUCION_ETIQUETAS,
    SEGUIMIENTO,
    TARJETAS,
)

AQUI = Path(__file__).resolve().parent

app = FastAPI(title="AnticipaD", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=AQUI / "static"), name="static")
plantillas = Jinja2Templates(directory=str(AQUI / "templates"))

# Atajos del buscador de municipio. Son los de mayor carga de la demo; el
# buscador completo cubre los 1.100 restantes.
MUNICIPIOS_RAPIDOS = ("76001", "41001", "68001", "08001", "05001", "11001")

MAX_RESULTADOS_BUSQUEDA = 12


def _sin_tildes(texto: str) -> str:
    """Busqueda tolerante a tildes: 'medellin' encuentra 'Medellín'."""
    return "".join(
        c for c in unicodedata.normalize("NFD", texto.lower())
        if unicodedata.category(c) != "Mn"
    )


def _contexto_base(request: Request, pestana: str = "") -> dict:
    # El pie nombra la procedencia de los datos territoriales en TODAS las
    # pantallas, asi que tiene que saber si son reales o de demostracion. Con
    # datos reales, decir "datos de demostracion" seria una frase falsa delante
    # de un jurado; al reves, peor. `cargar_riesgo` cachea, no relee el JSON.
    riesgo = cargar_riesgo()
    return {
        "request": request,
        "version_reglas": VERSION_REGLAS,
        "signos_alarma_texto": SIGNOS_DE_ALARMA_TEXTO,
        "pestana": pestana,
        "datos_son_demo": riesgo.es_demo,
        "version_modelo": riesgo.version_modelo,
    }


# ---------------------------------------------------------------------------
# Pestana 1: AnticipaD Personas
# ---------------------------------------------------------------------------

@app.get("/", response_class=HTMLResponse)
def personas(request: Request):
    riesgo = cargar_riesgo()
    rapidos = [m for cod in MUNICIPIOS_RAPIDOS if (m := riesgo.por_codigo(cod))]

    ctx = _contexto_base(request, "personas")
    ctx.update(
        bienvenida=BIENVENIDA,
        seguimiento_textos=SEGUIMIENTO,
        evolucion_etiquetas=EVOLUCION_ETIQUETAS,
        # El guion de tarjetas viaja embebido: una peticion menos en un celular
        # con mala senal, y el flujo arranca sin esperar red.
        guion=json.dumps(
            {
                "tarjetas": TARJETAS,
                "municipios_rapidos": [
                    {"cod": m.cod_dane, "nombre": m.nombre_visible, "nivel": m.nivel}
                    for m in rapidos
                ],
                "evoluciones": [
                    {"valor": v, "etiqueta": EVOLUCION_ETIQUETAS[v]} for v in EVOLUCIONES
                ],
                "textos": {"bienvenida": BIENVENIDA, "seguimiento": SEGUIMIENTO},
            },
            ensure_ascii=False,
        ),
    )
    return plantillas.TemplateResponse(request, "personas.html", ctx)


# ---------------------------------------------------------------------------
# Pestana 2: AnticipaD Territorio
# ---------------------------------------------------------------------------

def _vista_territorio(request: Request):
    riesgo = cargar_riesgo()
    nivel = request.query_params.get("nivel", "")
    busqueda = request.query_params.get("q", "")
    cod = (request.query_params.get("municipio") or "").strip()

    # Con 1.100 municipios, mandar la lista completa al celular en cada carga
    # son varios MB. Por defecto se muestra lo que exige accion.
    visibles = filtrar(riesgo.municipios, nivel, busqueda)

    seleccionado = riesgo.por_codigo(cod.zfill(5)) if cod else None
    if seleccionado is None:
        # Sin seleccion, el panel abre en el municipio de mayor riesgo: es el
        # que justifica que exista una alerta temprana.
        seleccionado = next((m for m in riesgo.municipios if m.nivel == "alto"), None)

    ctx = _contexto_base(request, "territorio")
    ctx.update(
        riesgo=riesgo,
        visibles=visibles[:120],
        total_visibles=len(visibles),
        nivel=nivel,
        busqueda=busqueda,
        total=len(riesgo.municipios),
        seleccionado=seleccionado,
        clima=clima_municipio(seleccionado.cod_dane, riesgo.semana_epi) if seleccionado else None,
        reportes_semana=contar_reportes_municipio(seleccionado.cod_dane) if seleccionado else 0,
        nacionales=NACIONALES,
        rapidos=[m for c in MUNICIPIOS_RAPIDOS if (m := riesgo.por_codigo(c))],
    )
    return plantillas.TemplateResponse(request, "territorio.html", ctx)


@app.get("/territorio", response_class=HTMLResponse)
def territorio(request: Request):
    return _vista_territorio(request)


@app.get("/semaforo", response_class=HTMLResponse)
def semaforo_alias(request: Request):
    """Nombre anterior de la pestana. Se mantiene para no romper enlaces."""
    return _vista_territorio(request)


# ---------------------------------------------------------------------------
# Pestana 3: Guia rapida
# ---------------------------------------------------------------------------

def _vista_guia(request: Request):
    return plantillas.TemplateResponse(request, "guia.html", _contexto_base(request, "guia"))


@app.get("/guia", response_class=HTMLResponse)
def guia(request: Request):
    return _vista_guia(request)


@app.get("/info", response_class=HTMLResponse)
def info_alias(request: Request):
    """Nombre anterior de la guia."""
    return _vista_guia(request)


# ---------------------------------------------------------------------------
# API que consume el flujo de tarjetas
# ---------------------------------------------------------------------------

@app.get("/api/municipios")
def api_municipios(q: str = "", limite: int = MAX_RESULTADOS_BUSQUEDA):
    """Buscador tolerante a tildes y a codigo DANE."""
    riesgo = cargar_riesgo()
    consulta = _sin_tildes(q.strip())
    if not consulta:
        encontrados = [m for c in MUNICIPIOS_RAPIDOS if (m := riesgo.por_codigo(c))]
    else:
        encontrados = [
            m for m in riesgo.municipios
            if consulta in _sin_tildes(m.nombre_visible) or consulta in m.cod_dane
        ]
        # Orden por cercania: "cali" tiene que dar "Santiago de Cali" antes que
        # "California". Sin esto, el municipio grande queda enterrado.
        def cercania(m) -> tuple:
            nombre = _sin_tildes(m.nombre_visible)
            palabras = nombre.split()
            if m.cod_dane == consulta or nombre == consulta:
                orden = 0
            elif consulta in palabras:
                orden = 1
            elif nombre.startswith(consulta):
                orden = 2
            elif any(p.startswith(consulta) for p in palabras):
                orden = 3
            else:
                orden = 4
            return (orden, len(nombre), m.nombre_visible)

        encontrados.sort(key=cercania)

    return {
        "municipios": [
            {
                "cod": m.cod_dane,
                "nombre": m.nombre_visible,
                "nivel": m.nivel,
                "prob": m.prob_texto,
            }
            for m in encontrados[: max(1, min(limite, 50))]
        ]
    }


def _json_anonimo(respuestas, resultado, senales: list[str]) -> dict:
    """Lo que viaja al lakehouse. Sin un solo dato personal."""
    return {
        "cod_dane_municipio": respuestas.cod_dane_municipio,
        "rango_edad": respuestas.rango_edad,
        "sintomas": senales,
        "dia_enfermedad": respuestas.dia_enfermedad,
        "fase": resultado.fase,
        "evolucion_reportada": respuestas.evolucion,
        "tipo_reporte": respuestas.tipo_reporte,
        "recomendacion": resultado.recomendacion,
        "version_reglas": resultado.version_reglas,
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def _evaluar_y_guardar(datos: dict, tipo_reporte: str) -> dict:
    """Unico camino de evaluacion: reglas del Equipo B + escritura anonima."""
    formulario = FormularioDict(datos)

    respuestas = None
    try:
        respuestas = construir_respuestas(formulario, tipo_reporte)
    except DatosIncompletos as exc:
        resultado = resultado_datos_incompletos(exc.faltantes)
    else:
        resultado = evaluar_respuestas(respuestas)

    municipio = None
    if respuestas and respuestas.cod_dane_municipio:
        municipio = cargar_riesgo().por_codigo(respuestas.cod_dane_municipio)

    nivel, escalado = nivel_visual(resultado, municipio.nivel if municipio else None)

    senales: list[str] = []
    guardado, error_guardado = False, None
    if respuestas is not None:
        senales = senales_de_respuestas(respuestas)
        try:
            guardar_reporte(
                rango_edad=respuestas.rango_edad,
                senales=senales,
                recomendacion=resultado.recomendacion,
                version_reglas=resultado.version_reglas,
                cod_dane_municipio=respuestas.cod_dane_municipio,
                dia_enfermedad=respuestas.dia_enfermedad,
                tipo_reporte=tipo_reporte,
                fase=resultado.fase,
            )
            guardado = True
        except ReporteInvalido as exc:
            error_guardado = str(exc)

    return {
        "nivel": nivel,
        "recomendacion": resultado.recomendacion,
        "titulo": resultado.titulo,
        "mensaje": resultado.mensaje,
        "motivos": resultado.motivos,
        "signos": [ETIQUETAS_ALARMA.get(m, m) for m in resultado.motivos
                   if m in ETIQUETAS_ALARMA],
        "fase": resultado.fase,
        "escalado": escalado,
        "terminar_seguimiento": resultado.terminar_seguimiento,
        "version_reglas": resultado.version_reglas,
        "aviso_alarma": SIGNOS_DE_ALARMA_TEXTO,
        "municipio": None if municipio is None else {
            "cod": municipio.cod_dane,
            "nombre": municipio.nombre_visible,
            "nivel": municipio.nivel,
            "prob": municipio.prob_texto,
        },
        "guardado": guardado,
        "error_guardado": error_guardado,
        "json_anonimo": (
            _json_anonimo(respuestas, resultado, senales) if respuestas else None
        ),
    }


@app.post("/api/evaluar")
async def api_evaluar(request: Request):
    cuerpo = await request.json()
    tipo = "seguimiento" if cuerpo.get("tipo_reporte") == "seguimiento" else "inicial"
    return JSONResponse(_evaluar_y_guardar(cuerpo.get("respuestas") or {}, tipo))


# ---------------------------------------------------------------------------
# Camino sin JavaScript: el mismo flujo en una sola pagina
# ---------------------------------------------------------------------------

def _contexto_formulario(request: Request) -> dict:
    ctx = _contexto_base(request, "personas")
    ctx.update(
        campos_alarma=CAMPOS_ALARMA,
        alarma_invertida=ALARMA_INVERTIDA,
        etiquetas_alarma=ETIQUETAS_ALARMA,
        campos_sintomas=CAMPOS_SINTOMAS,
        etiquetas_sintomas=ETIQUETAS_SINTOMAS,
        etiquetas_riesgo=ETIQUETAS_RIESGO,
        campos_contexto=CAMPOS_CONTEXTO,
        etiquetas_contexto=ETIQUETAS_CONTEXTO,
        rangos_edad=RANGOS_EDAD,
        evoluciones=EVOLUCIONES,
        # Textos del Equipo B: editan textos_formulario.py y la UI cambia sola.
        titulos=TITULOS_ETAPAS,
        preguntas=PREGUNTAS_SUELTAS,
        ayudas=AYUDAS,
        municipios_rapidos=[
            m for c in MUNICIPIOS_RAPIDOS if (m := cargar_riesgo().por_codigo(c))
        ],
    )
    return ctx


@app.get("/formulario", response_class=HTMLResponse)
def formulario_clasico(request: Request):
    ctx = _contexto_formulario(request)
    ctx["tipo_reporte"] = request.query_params.get("tipo", "inicial")
    return plantillas.TemplateResponse(request, "formulario.html", ctx)


@app.get("/reportar", response_class=HTMLResponse)
def reportar_alias(request: Request):
    return formulario_clasico(request)


@app.get("/seguimiento", response_class=HTMLResponse)
def seguimiento_alias(request: Request):
    ctx = _contexto_formulario(request)
    ctx["tipo_reporte"] = "seguimiento"
    return plantillas.TemplateResponse(request, "formulario.html", ctx)


async def _procesar_formulario(request: Request, tipo_reporte: str):
    formulario = await request.form()
    datos: dict = {}
    for clave in formulario.keys():
        valores = formulario.getlist(clave)
        datos[clave] = valores if len(valores) > 1 or clave in ("sintomas", "condiciones") else valores[0]

    salida = _evaluar_y_guardar(datos, tipo_reporte)
    ctx = _contexto_base(request, "personas")
    ctx["r"] = salida
    ctx["tipo_reporte"] = tipo_reporte
    return plantillas.TemplateResponse(request, "resultado.html", ctx)


@app.post("/reportar", response_class=HTMLResponse)
async def enviar_reporte(request: Request):
    return await _procesar_formulario(request, "inicial")


@app.post("/seguimiento", response_class=HTMLResponse)
async def enviar_seguimiento(request: Request):
    return await _procesar_formulario(request, "seguimiento")
