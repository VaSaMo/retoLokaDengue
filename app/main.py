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

El seguimiento diario calcula `fiebre_ayer`, `dias_sin_fiebre` y
`dia_enfermedad` con una cookie en el telefono de la persona (`datos/
seguimiento.py`) en vez de pedirselos de memoria. Esa cookie nunca entra a la
base: los reportes siguen sueltos. Ver docs/contrato_app.md.
"""

from __future__ import annotations

import json
import unicodedata
from datetime import date, datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from datos import seguimiento as sg
from datos.clima import NACIONALES, clima_municipio
from datos.reportes import (
    ErrorAlmacen,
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
    booleano_estricto,
    construir_respuestas,
    entero_o_none,
    evaluar_respuestas,
    nivel_visual,
    resultado_datos_incompletos,
)
from reglas.textos_formulario import (
    BIENVENIDA,
    EVOLUCION_ETIQUETAS,
    SEGUIMIENTO,
    SEGUIMIENTO_COOKIE,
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

# Confirmaciones del camino sin JavaScript, que vuelve al inicio con ?seguimiento=
AVISOS_SEGUIMIENTO = {
    "activado": SEGUIMIENTO_COOKIE["activado"],
    "cero": SEGUIMIENTO_COOKIE["otra_persona_listo"],
}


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

    # El flujo de tarjetas necesita saber que preguntas del seguimiento ya no
    # hacen falta. Viaja en el guion embebido, con la cookie leida y validada
    # en el servidor: el navegador no la lee (es httponly) ni la interpreta.
    _, deduccion = _deduccion(request, "seguimiento", date.today())

    ctx = _contexto_base(request, "personas")
    ctx.update(
        bienvenida=BIENVENIDA,
        seguimiento_textos=SEGUIMIENTO,
        textos_seguimiento=SEGUIMIENTO_COOKIE,
        deduccion=deduccion,
        aviso_seguimiento=AVISOS_SEGUIMIENTO.get(
            request.query_params.get("seguimiento", "")
        ),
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
                "textos": {
                    "bienvenida": BIENVENIDA,
                    "seguimiento": SEGUIMIENTO,
                    "cookie": SEGUIMIENTO_COOKIE,
                },
                "seguimiento_estado": deduccion.como_dict(),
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
    elegido_por_usuario = seleccionado is not None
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
        elegido_por_usuario=elegido_por_usuario,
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


def _evaluar_y_guardar(datos: dict, tipo_reporte: str) -> tuple[dict, object]:
    """Unico camino de evaluacion: reglas del Equipo B + escritura anonima.

    Devuelve (salida_para_la_vista, respuestas). Las `Respuestas` salen para
    que quien llama pueda actualizar la cookie de seguimiento: solo se avanza
    el contador de dias cuando hubo una evaluacion de verdad, no cuando el
    formulario llego a medias.
    """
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
            # Dato fuera de contrato: es un bug del formulario y se dice cual.
            error_guardado = str(exc)
        except ErrorAlmacen:
            # El dato era valido y el guardado fallo (Supabase caido). La
            # orientacion clinica ya esta calculada y se muestra igual: perder
            # el reporte no puede costarle la respuesta al usuario.
            error_guardado = (
                "No pudimos registrar tu reporte en este momento. "
                "La orientacion de arriba sigue siendo valida."
            )

    salida = {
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
    return salida, respuestas



# ---------------------------------------------------------------------------
# Seguimiento diario: calcular en vez de preguntar de memoria
# ---------------------------------------------------------------------------
#
# Nadie recuerda bien cuantos dias seguidos lleva sin fiebre, y ese dato es el
# criterio de alta (48 h sin fiebre). Se calcula con el reporte anterior, que
# vive en una cookie en el telefono de la persona. La base no cambia: los
# reportes siguen sueltos, sin nada que los una. Ver `datos/seguimiento.py`.


def _deduccion(request: Request, tipo_reporte: str, hoy: date):
    """Lo que se puede calcular hoy. (estado_de_la_cookie, deduccion)."""
    if tipo_reporte != "seguimiento":
        return None, sg.SIN_SEGUIMIENTO
    estado = sg.leer(request.cookies.get(sg.NOMBRE), hoy)
    return estado, sg.deducir(estado, hoy)


def _aplicar_deduccion(datos: dict, deduccion) -> dict:
    """Mete lo deducido en las respuestas, antes de construir `Respuestas`.

    Lo deducido manda sobre lo que venga del formulario: las preguntas
    calculadas se ocultan, asi que si llega un valor es de un cliente viejo o
    de un reenvio, y el calculo con el reporte anterior es mas fiable que la
    memoria de alguien con fiebre.
    """
    if not deduccion.activo:
        return datos

    datos = dict(datos)
    if deduccion.dia_enfermedad is not None:
        datos["dia_enfermedad"] = str(deduccion.dia_enfermedad)
        # La casilla "no he tenido fiebre nunca" dejaria el dia en None y
        # borraria el conteo que acabamos de calcular.
        datos.pop("sin_fiebre_nunca", None)

    if deduccion.continuo:
        datos["fiebre_ayer"] = "si" if deduccion.fiebre_ayer else "no"
        fiebre_hoy = booleano_estricto(datos.get("fiebre_hoy"))
        if fiebre_hoy is not None:
            dias = deduccion.dias_sin_fiebre(fiebre_hoy)
            if dias is not None:
                datos["dias_sin_fiebre"] = str(dias)
    return datos


def _lineas_usadas(deduccion, datos: dict) -> list[str]:
    """Lo que calculamos hoy, en palabras, para mostrarlo en el resultado."""
    if not deduccion.activo:
        return []
    lineas = list(deduccion.lineas)
    dias = entero_o_none(datos.get("dias_sin_fiebre"))
    if deduccion.continuo and dias:
        clave = "dias_sin_fiebre_uno" if dias == 1 else "dias_sin_fiebre_varios"
        lineas.insert(1, SEGUIMIENTO_COOKIE[clave].format(n=dias))
    return lineas


def _cookie_tras_evaluar(tipo_reporte: str, salida: dict, datos: dict,
                         respuestas, estado, hoy: date) -> tuple[str, object, bool]:
    """Que hacer con la cookie. (accion, estado_nuevo, queda_activa).

    Se decide antes de construir la respuesta para no tener que serializar el
    JSON dos veces. Un reporte inicial NO crea la cookie: seguir o no seguir es
    una decision de la persona, no una consecuencia de haber reportado una vez.
    """
    if salida.get("terminar_seguimiento"):
        return "borrar", None, False
    if tipo_reporte != "seguimiento" or respuestas is None:
        return "nada", None, estado is not None

    nuevo = sg.siguiente_estado(
        estado,
        hoy,
        bool(booleano_estricto(datos.get("fiebre_hoy"))),
        entero_o_none(datos.get("dias_sin_fiebre")) or 0,
        entero_o_none(datos.get("dia_enfermedad")),
    )
    if nuevo is None:
        # Sin dia de enfermedad no hay nada que contar (nunca hubo fiebre).
        return "nada", None, estado is not None
    return "guardar", nuevo, True


def _escribir_cookie(respuesta, accion: str, estado) -> None:
    if accion == "guardar":
        sg.guardar(respuesta, estado)
    elif accion == "borrar":
        sg.borrar(respuesta)


def _datos_de_activacion(datos: dict) -> dict | None:
    """Lo que necesita la cookie si la persona elige seguir desde el resultado.

    Son los tres numeros del reporte que acaba de hacer, nada mas. Sin dia de
    enfermedad no hay seguimiento posible: no hubo fiebre que contar.
    """
    dia = entero_o_none(datos.get("dia_enfermedad"))
    if dia is None or not 1 <= dia <= sg.DIA_MAXIMO:
        return None
    fiebre = booleano_estricto(datos.get("fiebre_hoy"))
    return {
        "dia_enfermedad": dia,
        "fiebre_hoy": "si" if fiebre else "no",
        "dias_sin_fiebre": entero_o_none(datos.get("dias_sin_fiebre")) or 0,
    }


async def _cuerpo_de_accion(request: Request) -> dict:
    """Lee el cuerpo de una accion, venga en JSON (fetch) o en form (sin JS)."""
    if (request.headers.get("content-type") or "").startswith("application/json"):
        try:
            cuerpo = await request.json()
        except (ValueError, TypeError):
            return {}
        return cuerpo if isinstance(cuerpo, dict) else {}
    formulario = await request.form()
    return {clave: formulario[clave] for clave in formulario.keys()}


def _respuesta_de_accion(datos: dict, destino: str, payload: dict):
    """El camino sin JavaScript necesita una redireccion; el fetch, JSON."""
    if datos.get("redirigir"):
        return RedirectResponse(destino, status_code=303)
    return JSONResponse(payload)


@app.post("/seguimiento/activar")
async def activar_seguimiento(request: Request):
    """Enciende el seguimiento con los datos del reporte que se acaba de hacer."""
    datos = await _cuerpo_de_accion(request)
    # Sin estado anterior a proposito: activar establece la linea base. Si el
    # telefono traia el seguimiento de otra persona de la casa, sus dias no
    # arrastran a este.
    nuevo = sg.siguiente_estado(
        None,
        date.today(),
        bool(booleano_estricto(datos.get("fiebre_hoy"))),
        entero_o_none(datos.get("dias_sin_fiebre")) or 0,
        entero_o_none(datos.get("dia_enfermedad")),
    )
    respuesta = _respuesta_de_accion(
        datos,
        "/?seguimiento=activado",
        {"activo": nuevo is not None, "mensaje": SEGUIMIENTO_COOKIE["activado"]},
    )
    if nuevo is not None:
        sg.guardar(respuesta, nuevo)
    return respuesta


@app.post("/seguimiento/otra-persona")
async def seguimiento_otra_persona(request: Request):
    """Borra la cookie: en una casa con varios enfermos se comparte el telefono.

    Nuestro propio mensaje de prevencion le pide al conviviente con sintomas que
    haga su reporte. Si lo hace en el mismo telefono, sus dias no son los del
    primero.
    """
    datos = await _cuerpo_de_accion(request)
    respuesta = _respuesta_de_accion(
        datos,
        "/?seguimiento=cero",
        {"activo": False, "mensaje": SEGUIMIENTO_COOKIE["otra_persona_listo"]},
    )
    sg.borrar(respuesta)
    return respuesta


@app.post("/api/evaluar")
async def api_evaluar(request: Request):
    cuerpo = await request.json()
    tipo = "seguimiento" if cuerpo.get("tipo_reporte") == "seguimiento" else "inicial"
    hoy = date.today()

    estado, deduccion = _deduccion(request, tipo, hoy)
    datos = _aplicar_deduccion(cuerpo.get("respuestas") or {}, deduccion)

    salida, respuestas = _evaluar_y_guardar(datos, tipo)
    accion, nuevo, activo = _cookie_tras_evaluar(
        tipo, salida, datos, respuestas, estado, hoy
    )
    salida["seguimiento"] = {
        "activo": activo,
        "terminado": bool(salida["terminar_seguimiento"]) and deduccion.activo,
        "lineas": _lineas_usadas(deduccion, datos),
        "activacion": _datos_de_activacion(datos),
    }
    respuesta = JSONResponse(salida)
    _escribir_cookie(respuesta, accion, nuevo)
    return respuesta


# ---------------------------------------------------------------------------
# Camino sin JavaScript: el mismo flujo en una sola pagina
# ---------------------------------------------------------------------------

def _contexto_formulario(request: Request, deduccion=sg.SIN_SEGUIMIENTO) -> dict:
    ctx = _contexto_base(request, "personas")
    # Las preguntas que se pudieron calcular no se muestran; lo calculado se
    # muestra como texto para que la persona note si algo no cuadra.
    ctx["deduccion"] = deduccion
    ctx["textos_seguimiento"] = SEGUIMIENTO_COOKIE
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
    tipo = "seguimiento" if request.query_params.get("tipo") == "seguimiento" else "inicial"
    _, deduccion = _deduccion(request, tipo, date.today())
    ctx = _contexto_formulario(request, deduccion)
    ctx["tipo_reporte"] = tipo
    return plantillas.TemplateResponse(request, "formulario.html", ctx)


@app.get("/reportar", response_class=HTMLResponse)
def reportar_alias(request: Request):
    return formulario_clasico(request)


@app.get("/seguimiento", response_class=HTMLResponse)
def seguimiento_alias(request: Request):
    _, deduccion = _deduccion(request, "seguimiento", date.today())
    ctx = _contexto_formulario(request, deduccion)
    ctx["tipo_reporte"] = "seguimiento"
    return plantillas.TemplateResponse(request, "formulario.html", ctx)


async def _procesar_formulario(request: Request, tipo_reporte: str):
    formulario = await request.form()
    datos: dict = {}
    for clave in formulario.keys():
        valores = formulario.getlist(clave)
        datos[clave] = valores if len(valores) > 1 or clave in ("sintomas", "condiciones") else valores[0]

    hoy = date.today()
    estado, deduccion = _deduccion(request, tipo_reporte, hoy)
    datos = _aplicar_deduccion(datos, deduccion)

    salida, respuestas = _evaluar_y_guardar(datos, tipo_reporte)
    accion, nuevo, activo = _cookie_tras_evaluar(
        tipo_reporte, salida, datos, respuestas, estado, hoy
    )

    ctx = _contexto_base(request, "personas")
    ctx["r"] = salida
    ctx["tipo_reporte"] = tipo_reporte
    ctx["textos_seguimiento"] = SEGUIMIENTO_COOKIE
    ctx["seguimiento_textos"] = SEGUIMIENTO
    ctx["seguimiento_activo"] = activo
    ctx["seguimiento_terminado"] = bool(salida["terminar_seguimiento"]) and deduccion.activo
    ctx["lineas_seguimiento"] = _lineas_usadas(deduccion, datos)
    ctx["activacion"] = _datos_de_activacion(datos)

    respuesta = plantillas.TemplateResponse(request, "resultado.html", ctx)
    _escribir_cookie(respuesta, accion, nuevo)
    return respuesta


@app.post("/reportar", response_class=HTMLResponse)
async def enviar_reporte(request: Request):
    return await _procesar_formulario(request, "inicial")


@app.post("/seguimiento", response_class=HTMLResponse)
async def enviar_seguimiento(request: Request):
    return await _procesar_formulario(request, "seguimiento")
