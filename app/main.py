"""App web de alerta de dengue - Persona 4.

Esqueleto. Decisiones de arquitectura:

- No lee el lakehouse. Solo `data/predicciones/territoriales.json` (Persona 5).
- No corre modelos. El nivel individual va por reglas (Equipo B).
- La regla siempre gana. El aviso "orienta, no diagnostica" vive en el layout
  base para que sea imposible olvidarlo en una pantalla nueva.
- Corre sin red.
"""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from datos.reportes import RANGOS_EDAD, ReporteInvalido, guardar_reporte
from datos.riesgo import cargar_riesgo
from reglas.motor import cargar_reglas, evaluar, reglas_sin_fuente, sintomas_declarados

AQUI = Path(__file__).resolve().parent

app = FastAPI(title="Alerta Dengue", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=AQUI / "static"), name="static")
plantillas = Jinja2Templates(directory=str(AQUI / "templates"))

# Modo desarrollo: deja ver las salidas calculadas aunque las reglas no esten
# validadas. En ese modo el banner de advertencia es obligatorio.
PERMITIR_SIN_VALIDAR = os.environ.get("PERMITIR_REGLAS_SIN_VALIDAR") == "1"

COOKIE_CONSENTIMIENTO = "consentimiento"


def _contexto_base(request: Request) -> dict:
    doc = cargar_reglas()
    pendientes = reglas_sin_fuente(doc)
    return {
        "request": request,
        "reglas_validadas": not pendientes,
        "reglas_pendientes": pendientes,
        "modo_permisivo": PERMITIR_SIN_VALIDAR,
        "version_reglas": doc.get("version", "desconocida"),
    }


@app.get("/", response_class=HTMLResponse)
def inicio(request: Request):
    return plantillas.TemplateResponse("inicio.html", _contexto_base(request))


@app.get("/info", response_class=HTMLResponse)
def info(request: Request):
    return plantillas.TemplateResponse("info.html", _contexto_base(request))


@app.get("/semaforo", response_class=HTMLResponse)
def semaforo(request: Request):
    ctx = _contexto_base(request)
    ctx["riesgo"] = cargar_riesgo()
    return plantillas.TemplateResponse("semaforo.html", ctx)


@app.get("/consentimiento", response_class=HTMLResponse)
def consentimiento(request: Request):
    return plantillas.TemplateResponse("consentimiento.html", _contexto_base(request))


@app.post("/consentimiento")
def aceptar_consentimiento():
    resp = RedirectResponse("/reportar", status_code=303)
    resp.set_cookie(COOKIE_CONSENTIMIENTO, "1", httponly=True, samesite="strict")
    return resp


@app.get("/reportar", response_class=HTMLResponse)
def formulario_reporte(request: Request):
    if request.cookies.get(COOKIE_CONSENTIMIENTO) != "1":
        return RedirectResponse("/consentimiento", status_code=303)

    doc = cargar_reglas()
    ctx = _contexto_base(request)
    ctx["sintomas"] = sintomas_declarados(doc)
    ctx["rangos_edad"] = RANGOS_EDAD
    ctx["municipios"] = cargar_riesgo().municipios
    return plantillas.TemplateResponse("reportar.html", ctx)


@app.post("/reportar", response_class=HTMLResponse)
async def enviar_reporte(request: Request):
    if request.cookies.get(COOKIE_CONSENTIMIENTO) != "1":
        return RedirectResponse("/consentimiento", status_code=303)

    formulario = await request.form()
    doc = cargar_reglas()

    sintomas = [s for s in formulario.getlist("sintomas") if s]
    try:
        dia = int(formulario.get("dia_enfermedad", ""))
    except ValueError:
        dia = None

    datos_paciente = {
        "dia_enfermedad": dia,
        "rango_edad": formulario.get("rango_edad") or None,
        "sintomas": sintomas,
    }

    resultado = evaluar(
        datos_paciente, doc, permitir_sin_validar=PERMITIR_SIN_VALIDAR
    )

    cod_dane = formulario.get("cod_dane_municipio") or ""
    error_guardado = None
    if dia is not None and datos_paciente["rango_edad"]:
        try:
            guardar_reporte(
                cod_dane_municipio=cod_dane,
                rango_edad=datos_paciente["rango_edad"],
                dia_enfermedad=dia,
                sintomas=sintomas,
                salida_entregada=resultado.salida,
                version_reglas=resultado.version_reglas,
            )
        except ReporteInvalido as exc:
            error_guardado = str(exc)

    ctx = _contexto_base(request)
    ctx["resultado"] = resultado
    ctx["error_guardado"] = error_guardado
    ctx["municipio"] = cargar_riesgo().por_codigo(cod_dane.zfill(5))
    return plantillas.TemplateResponse("resultado.html", ctx)


@app.get("/seguimiento", response_class=HTMLResponse)
def seguimiento(request: Request):
    return plantillas.TemplateResponse("seguimiento.html", _contexto_base(request))
