"""App web de alerta de dengue - Persona 4.

Decisiones de arquitectura:

- No lee el lakehouse. Solo `data/predicciones/territoriales.json` (Persona 5).
- La logica clinica vive en `app/reglas/recomendacion_dengue.py`, propiedad del
  Equipo B. Esta app no la duplica ni la reinterpreta: la llama a traves de
  `app/reglas/adaptador.py`.
- La regla siempre gana. El modelo individual, si llega, solo cambia texto.
- El aviso "orienta, no diagnostica" vive en el layout base para que sea
  imposible olvidarlo en una pantalla nueva.
- Corre sin red.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from datos.reportes import ReporteInvalido, guardar_reporte, senales_de_respuestas
from datos.riesgo import cargar_riesgo, filtrar
from reglas.adaptador import (
    ALARMA_INVERTIDA,
    AYUDAS,
    SIGNOS_DE_ALARMA_TEXTO,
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
    TITULOS_ETAPAS,
    VERSION_REGLAS,
    DatosIncompletos,
    construir_respuestas,
    evaluar_respuestas,
    resultado_datos_incompletos,
)

AQUI = Path(__file__).resolve().parent

app = FastAPI(title="Alerta Dengue", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=AQUI / "static"), name="static")
plantillas = Jinja2Templates(directory=str(AQUI / "templates"))

COOKIE_CONSENTIMIENTO = "consentimiento"


def _contexto_base(request: Request) -> dict:
    return {
        "request": request,
        "version_reglas": VERSION_REGLAS,
        "signos_alarma_texto": SIGNOS_DE_ALARMA_TEXTO,
    }


def _contexto_formulario(request: Request) -> dict:
    ctx = _contexto_base(request)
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
        municipios=cargar_riesgo().municipios,
    )
    return ctx


def _tiene_consentimiento(request: Request) -> bool:
    return request.cookies.get(COOKIE_CONSENTIMIENTO) == "1"


@app.get("/", response_class=HTMLResponse)
def inicio(request: Request):
    return plantillas.TemplateResponse(request, "inicio.html", _contexto_base(request))


@app.get("/info", response_class=HTMLResponse)
def info(request: Request):
    return plantillas.TemplateResponse(request, "info.html", _contexto_base(request))


@app.get("/semaforo", response_class=HTMLResponse)
def semaforo(request: Request):
    riesgo = cargar_riesgo()
    nivel = request.query_params.get("nivel", "")
    busqueda = request.query_params.get("q", "")
    ctx = _contexto_base(request)
    ctx.update(
        riesgo=riesgo,
        # Con 1.100 municipios, mandar la lista completa al celular en cada
        # carga es varios MB. Por defecto se muestra lo que exige accion.
        visibles=filtrar(riesgo.municipios, nivel, busqueda),
        nivel=nivel,
        busqueda=busqueda,
        total=len(riesgo.municipios),
    )
    return plantillas.TemplateResponse(request, "semaforo.html", ctx)


@app.get("/consentimiento", response_class=HTMLResponse)
def consentimiento(request: Request):
    ctx = _contexto_base(request)
    ctx["volver_a"] = request.query_params.get("volver_a", "/reportar")
    return plantillas.TemplateResponse(request, "consentimiento.html", ctx)


@app.post("/consentimiento")
async def aceptar_consentimiento(request: Request):
    formulario = await request.form()
    destino = formulario.get("volver_a") or "/reportar"
    if not destino.startswith("/"):
        destino = "/reportar"  # nunca redirigir fuera del sitio
    resp = RedirectResponse(destino, status_code=303)
    resp.set_cookie(COOKIE_CONSENTIMIENTO, "1", httponly=True, samesite="strict")
    return resp


@app.get("/reportar", response_class=HTMLResponse)
def formulario_reporte(request: Request):
    if not _tiene_consentimiento(request):
        return RedirectResponse("/consentimiento?volver_a=/reportar", status_code=303)
    return plantillas.TemplateResponse(request, "reportar.html", _contexto_formulario(request))


@app.get("/seguimiento", response_class=HTMLResponse)
def formulario_seguimiento(request: Request):
    if not _tiene_consentimiento(request):
        return RedirectResponse("/consentimiento?volver_a=/seguimiento", status_code=303)
    return plantillas.TemplateResponse(request, "seguimiento.html", _contexto_formulario(request))


async def _procesar(request: Request, tipo_reporte: str):
    if not _tiene_consentimiento(request):
        return RedirectResponse(
            f"/consentimiento?volver_a=/{tipo_reporte}", status_code=303
        )

    formulario = await request.form()

    respuestas = None
    try:
        respuestas = construir_respuestas(formulario, tipo_reporte)
    except DatosIncompletos as exc:
        resultado = resultado_datos_incompletos(exc.faltantes)
    else:
        resultado = evaluar_respuestas(respuestas)

    error_guardado = None
    if respuestas is not None:
        try:
            guardar_reporte(
                rango_edad=respuestas.rango_edad,
                senales=senales_de_respuestas(respuestas),
                recomendacion=resultado.recomendacion,
                version_reglas=resultado.version_reglas,
                cod_dane_municipio=respuestas.cod_dane_municipio,
                dia_enfermedad=respuestas.dia_enfermedad,
                tipo_reporte=tipo_reporte,
                fase=resultado.fase,
            )
        except ReporteInvalido as exc:
            error_guardado = str(exc)

    ctx = _contexto_base(request)
    ctx["resultado"] = resultado
    ctx["error_guardado"] = error_guardado
    ctx["tipo_reporte"] = tipo_reporte
    ctx["municipio"] = (
        cargar_riesgo().por_codigo(respuestas.cod_dane_municipio)
        if respuestas and respuestas.cod_dane_municipio
        else None
    )
    return plantillas.TemplateResponse(request, "resultado.html", ctx)


@app.post("/reportar", response_class=HTMLResponse)
async def enviar_reporte(request: Request):
    return await _procesar(request, "inicial")


@app.post("/seguimiento", response_class=HTMLResponse)
async def enviar_seguimiento(request: Request):
    return await _procesar(request, "seguimiento")
