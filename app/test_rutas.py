"""Pruebas de extremo a extremo de las rutas de AnticipaD.

Incluye los dos caminos que importan para la demo:

- el flujo de tarjetas, que manda JSON a `/api/evaluar`;
- el formulario de una sola pagina, sin JavaScript, que manda `multipart`.

Los dos pasan por la misma evaluacion y guardan el mismo reporte anonimo. Si
alguna vez divergen, estas pruebas lo muestran.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from datos import clima as mod_clima
from datos import reportes
from datos import riesgo as mod_riesgo
from main import app
from reglas.adaptador import CAMPOS_ALARMA


@pytest.fixture(autouse=True)
def db_temporal(tmp_path, monkeypatch):
    monkeypatch.setattr(reportes, "RUTA_DB", tmp_path / "test.sqlite")


@pytest.fixture
def cliente():
    return TestClient(app)


def respuestas(**cambios) -> dict:
    datos = {c: "no" for c in CAMPOS_ALARMA}
    datos["orino_ultimas_6h"] = "si"
    datos.update(fiebre_hoy="si", dia_enfermedad="2", rango_edad="15-44",
                 cod_dane_municipio="05001")
    datos.update(cambios)
    return datos


def evaluar(cliente, **cambios):
    r = cliente.post("/api/evaluar", json={"respuestas": respuestas(**cambios)})
    assert r.status_code == 200
    return r.json()


# --- Pantallas -------------------------------------------------------------

@pytest.mark.parametrize("ruta", ["/", "/territorio", "/guia", "/formulario",
                                  "/semaforo", "/info", "/reportar", "/seguimiento"])
def test_rutas_publicas(cliente, ruta):
    assert cliente.get(ruta).status_code == 200


def test_sin_checkbox_bloqueante_antes_de_empezar(cliente):
    """El consentimiento es una linea bajo el boton, no una puerta."""
    texto = cliente.get("/").text
    assert "Al iniciar aceptas el uso anónimo" in texto
    assert "Ver mi riesgo" in texto


def test_aviso_orienta_en_todas_las_pantallas(cliente):
    for ruta in ["/", "/territorio", "/guia", "/formulario", "/seguimiento"]:
        assert "orienta, no diagnostica" in cliente.get(ruta).text


def test_las_tres_pestanas_estan_en_el_layout(cliente):
    texto = cliente.get("/").text
    for etiqueta in ("Personas", "Territorio", "Guia rapida"):
        assert etiqueta in texto


# --- Flujo de tarjetas (JSON) ---------------------------------------------

def test_evaluacion_completa_guarda_y_responde(cliente):
    d = evaluar(cliente)
    assert d["recomendacion"] == "casa"
    assert d["guardado"] is True
    assert reportes.contar_reportes() == 1


def test_alarma_da_rojo(cliente):
    d = evaluar(cliente, sa_sangrado_mucosas="si")
    assert d["nivel"] == "rojo"
    assert d["recomendacion"] == "urgencias"
    assert d["signos"]


def test_falta_una_alarma_no_puede_dar_verde(cliente):
    datos = respuestas()
    del datos["sa_sangrado_mucosas"]
    r = cliente.post("/api/evaluar", json={"respuestas": datos})
    d = r.json()
    assert d["nivel"] == "rojo"
    assert d["guardado"] is False
    assert reportes.contar_reportes() == 0


def test_fase_critica_sube_a_amarillo(cliente):
    """Dia 5 sin signos de alarma: las reglas dicen 'casa', el semaforo avisa."""
    d = evaluar(cliente, dia_enfermedad="5")
    assert d["recomendacion"] == "casa"
    assert d["nivel"] == "amarillo"
    assert d["escalado"]


def test_municipio_en_riesgo_alto_sube_a_amarillo(cliente):
    """Santa Marta (47001) viene en alto en las predicciones reales."""
    riesgo = mod_riesgo.cargar_riesgo()
    alto = next((m for m in riesgo.municipios if m.nivel == "alto"), None)
    if alto is None:
        pytest.skip("las predicciones cargadas no traen ningun municipio en alto")
    d = evaluar(cliente, dia_enfermedad="2", cod_dane_municipio=alto.cod_dane)
    assert d["nivel"] == "amarillo"


def test_condiciones_de_la_tarjeta_llegan_a_las_reglas(cliente):
    d = evaluar(cliente, condiciones=["diabetes"])
    assert d["recomendacion"] == "vigilancia"
    assert d["nivel"] == "amarillo"


def test_ninguna_no_cuenta_como_condicion(cliente):
    d = evaluar(cliente, condiciones=["ninguna"])
    assert d["recomendacion"] == "casa"


def test_el_json_anonimo_no_lleva_datos_personales(cliente):
    d = evaluar(cliente)
    anonimo = d["json_anonimo"]
    assert set(anonimo) == {
        "cod_dane_municipio", "rango_edad", "sintomas", "dia_enfermedad", "fase",
        "evolucion_reportada", "tipo_reporte", "recomendacion", "version_reglas",
        "timestamp",
    }
    for prohibido in reportes.CAMPOS_PROHIBIDOS:
        assert prohibido not in anonimo


# --- Buscador de municipios ------------------------------------------------

def test_buscador_tolera_tildes(cliente):
    d = cliente.get("/api/municipios?q=medellin").json()
    nombres = [m["nombre"] for m in d["municipios"]]
    assert any("Medell" in n for n in nombres)


def test_buscador_por_codigo_dane(cliente):
    d = cliente.get("/api/municipios?q=76001").json()
    assert d["municipios"][0]["cod"] == "76001"


def test_buscador_vacio_devuelve_los_atajos(cliente):
    d = cliente.get("/api/municipios").json()
    assert len(d["municipios"]) == 6


# --- Formulario sin JavaScript --------------------------------------------

def test_formulario_clasico_guarda_y_responde(cliente):
    r = cliente.post("/reportar", data=respuestas())
    assert r.status_code == 200
    assert "Cuidados en casa" in r.text
    assert reportes.contar_reportes() == 1


def test_formulario_clasico_con_alarma_manda_a_urgencias(cliente):
    r = cliente.post("/reportar", data=respuestas(sa_sangrado_mucosas="si"))
    assert "Ve a urgencias ahora" in r.text


def test_formulario_incompleto_no_guarda_y_pide_valoracion(cliente):
    datos = respuestas()
    del datos["sa_sangrado_mucosas"]
    r = cliente.post("/reportar", data=datos)
    assert r.status_code == 200
    assert "Consulta en un servicio de salud" in r.text
    assert reportes.contar_reportes() == 0


# --- Territorio ------------------------------------------------------------

def test_territorio_cae_al_stub_y_lo_dice(cliente, tmp_path, monkeypatch):
    """Sin predicciones del modelo, la app no se cae: avisa que son de demo.

    Se fuerza la ausencia del archivo en vez de depender de si existe en el
    disco: una prueba que pasa o falla segun que ramas hayas mezclado no sirve.
    """
    monkeypatch.setattr(mod_riesgo, "RUTA_REAL", tmp_path / "no_existe.json")
    assert "Datos de demostracion" in cliente.get("/territorio").text


def test_stub_con_datos_insuficientes_no_se_pinta_como_bajo(cliente, tmp_path, monkeypatch):
    """Bello viene en el stub con prob_brote 0.91 y datos_suficientes false."""
    monkeypatch.setattr(mod_riesgo, "RUTA_REAL", tmp_path / "no_existe.json")
    texto = cliente.get("/territorio?nivel=sin_datos").text
    assert "nivel-sin_datos" in texto
    assert "91%" not in texto


def test_panel_municipal_muestra_clima_y_contador(cliente):
    texto = cliente.get("/territorio?municipio=76001").text
    assert "Temp. media" in texto
    assert "Reportes ciudadanos anónimos" in texto


def test_el_clima_simulado_no_se_presenta_como_medicion_del_ideam(cliente):
    """Numeros sinteticos bajo el rotulo "IDEAM" serian un dato falso."""
    texto = cliente.get("/territorio?municipio=76001").text
    assert "Variables climáticas" in texto
    if mod_clima.ES_SIMULADO:
        assert "(simuladas)" in texto
        assert "Variables climáticas\n        (IDEAM)" not in texto
        assert mod_clima.FUENTE in texto


def test_el_panel_no_llama_simulado_al_riesgo_del_modelo(cliente):
    """Con predicciones reales, decir "datos municipales simulados" las borra."""
    riesgo = mod_riesgo.cargar_riesgo()
    if riesgo.es_demo:
        pytest.skip("no hay predicciones reales en este arbol de trabajo")
    texto = cliente.get("/territorio?municipio=76001").text
    assert "Datos municipales simulados" not in texto
    assert riesgo.version_modelo in texto


def test_el_panel_no_atribuye_los_reportes_al_modelo(cliente):
    """Los reportes de la app no entran a la capa oro: no decir que si."""
    texto = cliente.get("/territorio?municipio=76001").text
    assert "no alimentan el modelo" in texto
    assert "INS + IDEAM + reportes ciudadanos" not in texto


# --- Procedencia de los datos en el pie ------------------------------------

@pytest.mark.parametrize("ruta", ["/", "/territorio", "/guia", "/formulario"])
def test_el_pie_no_dice_demostracion_con_datos_reales(cliente, ruta):
    """Con predicciones del modelo, el pie no puede decir que son de demo."""
    riesgo = mod_riesgo.cargar_riesgo()
    if riesgo.es_demo:
        pytest.skip("no hay predicciones reales en este arbol de trabajo")
    texto = cliente.get(ruta).text
    assert "datos de demostracion" not in texto
    assert riesgo.version_modelo in texto


@pytest.mark.parametrize("ruta", ["/", "/guia"])
def test_el_pie_avisa_cuando_son_datos_de_demostracion(cliente, ruta, tmp_path, monkeypatch):
    monkeypatch.setattr(mod_riesgo, "RUTA_REAL", tmp_path / "no_existe.json")
    assert "datos de demostracion" in cliente.get(ruta).text


# --- Seguimiento calculado con la cookie del telefono ----------------------
#
# El seguimiento ya no pregunta de memoria el dia de enfermedad ni los dias sin
# fiebre: los calcula con el reporte anterior, guardado en una cookie del
# telefono. La base NO cambia: estas pruebas tambien vigilan que ningun campo de
# la cookie llegue a `reportes.sqlite`.

from datetime import date, timedelta

from datos import seguimiento as sg


def dia_cookie(dias_atras: int, fiebre: bool, dias_sin_fiebre: int, dia_enfermedad: int):
    return sg.Dia(
        fecha=date.today() - timedelta(days=dias_atras),
        fiebre=fiebre,
        dias_sin_fiebre=dias_sin_fiebre,
        dia_enfermedad=dia_enfermedad,
    )


def poner_cookie(cliente, ultimo, previo=None):
    cliente.cookies.set(sg.NOMBRE, sg.valor_cookie(sg.Estado(ultimo, previo)))


def seguir(cliente, **cambios):
    """Reporte de seguimiento SIN decir el dia ni los dias sin fiebre."""
    datos = {c: "no" for c in CAMPOS_ALARMA}
    datos["orino_ultimas_6h"] = "si"
    datos.update(fiebre_hoy="no", rango_edad="15-44", cod_dane_municipio="05001",
                 evolucion="mejor")
    datos.update(cambios)
    r = cliente.post("/api/evaluar", json={"tipo_reporte": "seguimiento",
                                           "respuestas": datos})
    assert r.status_code == 200
    return r


def cookie_de(respuesta):
    """El Estado que la respuesta acaba de escribir, o None si la borro."""
    return sg.leer(respuesta.cookies.get(sg.NOMBRE))


def borro_la_cookie(respuesta) -> bool:
    enviadas = respuesta.headers.get_list("set-cookie")
    return any(sg.NOMBRE + "=" in c and "Max-Age=0" in c for c in enviadas)


def test_la_cookie_cuenta_el_dia_sin_fiebre_de_hoy():
    """Ayer llevaba 1 dia sin fiebre; hoy tampoco tiene: van 2."""
    estado = sg.Estado(dia_cookie(1, fiebre=False, dias_sin_fiebre=1, dia_enfermedad=6))
    deduccion = sg.deducir(estado)
    assert deduccion.dia_enfermedad == 7
    assert deduccion.fiebre_ayer is False
    assert deduccion.dias_sin_fiebre(fiebre_hoy=False) == 2
    # Con fiebre hoy se reinicia: no son dias "seguidos" sin fiebre.
    assert deduccion.dias_sin_fiebre(fiebre_hoy=True) == 0


def test_dos_dias_sin_fiebre_y_mejor_termina_el_seguimiento(cliente):
    poner_cookie(cliente, dia_cookie(1, fiebre=False, dias_sin_fiebre=1, dia_enfermedad=6))
    r = seguir(cliente, fiebre_hoy="no", evolucion="mejor")
    d = r.json()
    assert d["fase"] == "recuperacion"
    assert d["terminar_seguimiento"] is True
    assert d["seguimiento"]["terminado"] is True
    assert borro_la_cookie(r), "al terminar el seguimiento hay que borrar la cookie"


def test_un_solo_dia_sin_fiebre_todavia_no_termina(cliente):
    """Ayer tenia fiebre: hoy es el primer dia sin ella, no el segundo."""
    poner_cookie(cliente, dia_cookie(1, fiebre=True, dias_sin_fiebre=0, dia_enfermedad=4))
    d = seguir(cliente, fiebre_hoy="no", evolucion="mejor").json()
    assert d["fase"] == "cede_fiebre"
    assert d["terminar_seguimiento"] is False
    assert d["json_anonimo"]["dia_enfermedad"] == 5


def test_el_dia_de_enfermedad_sale_del_reporte_de_ayer(cliente):
    poner_cookie(cliente, dia_cookie(1, fiebre=True, dias_sin_fiebre=0, dia_enfermedad=2))
    d = seguir(cliente, fiebre_hoy="si").json()
    assert d["json_anonimo"]["dia_enfermedad"] == 3
    assert any("día 3" in linea for linea in d["seguimiento"]["lineas"])


def test_dos_reportes_el_mismo_dia_no_suman_un_dia_de_mas(cliente):
    """El segundo reporte del dia se recalcula desde el dia anterior."""
    poner_cookie(
        cliente,
        dia_cookie(0, fiebre=True, dias_sin_fiebre=0, dia_enfermedad=4),
        previo=dia_cookie(1, fiebre=True, dias_sin_fiebre=0, dia_enfermedad=3),
    )
    r = seguir(cliente, fiebre_hoy="si")
    assert r.json()["json_anonimo"]["dia_enfermedad"] == 4

    estado = cookie_de(r)
    assert estado.ultimo.dia_enfermedad == 4
    assert estado.ultimo.fecha == date.today()
    # `previo` sigue siendo el de ayer: si pasara a ser el de hace un rato,
    # manana sumariamos un dia que no existio.
    assert estado.previo.fecha == date.today() - timedelta(days=1)
    assert estado.previo.dia_enfermedad == 3


def test_el_tope_del_dia_de_enfermedad_es_14(cliente):
    poner_cookie(cliente, dia_cookie(10, fiebre=True, dias_sin_fiebre=0, dia_enfermedad=12))
    deduccion = sg.deducir(sg.Estado(
        dia_cookie(10, fiebre=True, dias_sin_fiebre=0, dia_enfermedad=12)
    ))
    assert deduccion.dia_enfermedad == 14
    d = seguir(cliente, fiebre_hoy="no", fiebre_ayer="no", dias_sin_fiebre="3").json()
    # `datos/reportes.py` rechaza cualquier dia fuera de 1..14.
    assert d["guardado"] is True


# --- Sin cookie o con hueco: se pregunta, no se supone --------------------

def test_sin_cookie_no_se_supone_el_dia(cliente):
    """Sin reporte anterior, el seguimiento sin dia es un dato que falta."""
    d = seguir(cliente).json()
    assert d["nivel"] == "rojo"
    assert "dia_enfermedad" in d["motivos"]
    assert d["guardado"] is False
    assert reportes.contar_reportes() == 0
    assert d["seguimiento"]["lineas"] == []


def test_sin_cookie_el_formulario_pregunta_el_dia(cliente):
    texto = cliente.get("/seguimiento").text
    assert "Cuántos días llevas con fiebre" in texto
    assert "Tuviste fiebre ayer" in texto
    assert "Vas en el día" not in texto


def test_con_cookie_de_ayer_el_formulario_no_pregunta_lo_calculado(cliente):
    poner_cookie(cliente, dia_cookie(1, fiebre=True, dias_sin_fiebre=0, dia_enfermedad=4))
    texto = cliente.get("/seguimiento").text
    assert "Vas en el día 5 de la enfermedad." in texto
    assert "En tu reporte de ayer tenías fiebre." in texto
    assert "Cuántos días llevas con fiebre" not in texto
    assert "Tuviste fiebre ayer" not in texto


def test_un_hueco_de_dos_dias_pregunta_en_vez_de_suponer(cliente):
    """Con dos dias sin reportar no se puede saber si hubo fiebre ayer."""
    estado = sg.Estado(dia_cookie(3, fiebre=True, dias_sin_fiebre=0, dia_enfermedad=2))
    deduccion = sg.deducir(estado)
    assert deduccion.dia_enfermedad == 5          # el dia si se puede contar
    assert deduccion.continuo is False
    assert deduccion.fiebre_ayer is None          # esto no
    assert deduccion.dias_sin_fiebre(fiebre_hoy=False) is None

    poner_cookie(cliente, dia_cookie(3, fiebre=True, dias_sin_fiebre=0, dia_enfermedad=2))
    texto = cliente.get("/seguimiento").text
    assert "Vas en el día 5 de la enfermedad." in texto
    assert "Tuviste fiebre ayer" in texto
    assert "Cuántos días llevas con fiebre" not in texto

    d = seguir(cliente, fiebre_hoy="no", fiebre_ayer="no", dias_sin_fiebre="3").json()
    assert d["json_anonimo"]["dia_enfermedad"] == 5


def test_el_formulario_clasico_inicial_sigue_preguntando_el_dia(cliente):
    poner_cookie(cliente, dia_cookie(1, fiebre=True, dias_sin_fiebre=0, dia_enfermedad=4))
    texto = cliente.get("/formulario").text
    assert "Cuántos días llevas con fiebre" in texto
    assert "Vas en el día" not in texto


@pytest.mark.parametrize("valor", [
    "no-es-json",
    '{"fecha":"manana","fiebre":true,"dias_sin_fiebre":0,"dia_enfermedad":3}',
    '{"fecha":"2026-12-04","fiebre":"si","dias_sin_fiebre":0,"dia_enfermedad":3}',
    '{"fecha":"2026-12-04","fiebre":true,"dias_sin_fiebre":0,"dia_enfermedad":99}',
    '{"fecha":"2026-12-04","fiebre":true,"dias_sin_fiebre":-1,"dia_enfermedad":3}',
])
def test_una_cookie_que_no_cuadra_se_ignora(cliente, valor):
    """Alterarla no rompe nada: se ignora y se pregunta como siempre."""
    cliente.cookies.set(sg.NOMBRE, valor)
    assert sg.leer(valor) is None
    assert "Cuántos días llevas con fiebre" in cliente.get("/seguimiento").text


def test_una_cookie_vencida_se_ignora():
    vieja = sg.Estado(dia_cookie(22, fiebre=True, dias_sin_fiebre=0, dia_enfermedad=3))
    assert sg.leer(sg.valor_cookie(vieja)) is None


def test_una_fecha_futura_se_ignora():
    futura = sg.Estado(dia_cookie(-1, fiebre=True, dias_sin_fiebre=0, dia_enfermedad=3))
    assert sg.leer(sg.valor_cookie(futura)) is None


# --- Crear y borrar la cookie ---------------------------------------------

def test_un_reporte_inicial_no_crea_la_cookie(cliente):
    """Reportar una vez no es elegir seguimiento diario."""
    r = cliente.post("/api/evaluar", json={"respuestas": respuestas()})
    assert r.cookies.get(sg.NOMBRE) is None
    assert r.json()["seguimiento"]["activo"] is False
    assert r.json()["seguimiento"]["activacion"] == {
        "dia_enfermedad": 2, "fiebre_hoy": "si", "dias_sin_fiebre": 0,
    }


def test_activar_crea_la_cookie_con_los_datos_del_reporte(cliente):
    r = cliente.post("/seguimiento/activar",
                     json={"dia_enfermedad": 3, "fiebre_hoy": "si", "dias_sin_fiebre": 0})
    assert r.json()["activo"] is True
    estado = cookie_de(r)
    assert estado.ultimo.dia_enfermedad == 3
    assert estado.ultimo.fiebre is True
    assert estado.previo is None


def test_el_resultado_sin_javascript_ofrece_activar_el_seguimiento(cliente):
    r = cliente.post("/reportar", data=respuestas())
    assert "Activar seguimiento diario" in r.text
    assert 'action="/seguimiento/activar"' in r.text
    assert r.cookies.get(sg.NOMBRE) is None


def test_es_de_otra_persona_borra_la_cookie(cliente):
    poner_cookie(cliente, dia_cookie(1, fiebre=True, dias_sin_fiebre=0, dia_enfermedad=4))
    r = cliente.post("/seguimiento/otra-persona", json={})
    assert r.json()["activo"] is False
    assert borro_la_cookie(r)
    # Max-Age=0 es lo que hace que el navegador la tire. El cliente de pruebas
    # no la tira, asi que se limpia a mano para comprobar lo que importa: sin
    # cookie, el formulario vuelve a preguntar todo.
    cliente.cookies.clear()
    assert "Cuántos días llevas con fiebre" in cliente.get("/seguimiento").text


def test_es_de_otra_persona_sin_javascript_redirige(cliente):
    poner_cookie(cliente, dia_cookie(1, fiebre=True, dias_sin_fiebre=0, dia_enfermedad=4))
    r = cliente.post("/seguimiento/otra-persona", data={"redirigir": "1"},
                     follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/?seguimiento=cero"
    assert borro_la_cookie(r)


def test_el_seguimiento_sin_javascript_usa_la_misma_deduccion(cliente):
    poner_cookie(cliente, dia_cookie(1, fiebre=True, dias_sin_fiebre=0, dia_enfermedad=2))
    datos = {c: "no" for c in CAMPOS_ALARMA}
    datos["orino_ultimas_6h"] = "si"
    datos.update(fiebre_hoy="si", rango_edad="15-44", cod_dane_municipio="05001",
                 evolucion="igual")
    r = cliente.post("/seguimiento", data=datos)
    assert r.status_code == 200
    assert "Vas en el día 3 de la enfermedad." in r.text
    assert cookie_de(r).ultimo.dia_enfermedad == 3


# --- La base no cambia ----------------------------------------------------

def test_ningun_campo_de_la_cookie_llega_a_la_base(cliente):
    """Un id de seguimiento en la base reidentificaria en un municipio chico."""
    ultimo = dia_cookie(1, fiebre=True, dias_sin_fiebre=0, dia_enfermedad=4)
    poner_cookie(cliente, ultimo, previo=dia_cookie(2, fiebre=True, dias_sin_fiebre=0,
                                                    dia_enfermedad=3))
    d = seguir(cliente, fiebre_hoy="no", evolucion="igual").json()
    assert d["guardado"] is True

    import sqlite3
    con = sqlite3.connect(reportes.RUTA_DB)
    columnas = {c[1] for c in con.execute("PRAGMA table_info(reportes)")}
    filas = con.execute("SELECT * FROM reportes").fetchall()
    con.close()

    # Nada que encadene reportes de una misma persona ni que copie la cookie.
    for prohibida in ("previo", "dias_sin_fiebre", "fiebre_ayer", "id_seguimiento",
                      "cookie", "seguimiento_id", "dispositivo"):
        assert prohibida not in columnas
    assert columnas == {
        "id_reporte", "cod_dane_municipio", "rango_edad", "dia_enfermedad",
        "senales", "fecha_reporte", "tipo_reporte", "recomendacion", "fase",
        "version_reglas",
    }

    texto_guardado = " ".join(str(v) for fila in filas for v in fila)
    assert sg.valor_cookie(sg.Estado(ultimo)) not in texto_guardado
    assert ultimo.fecha.isoformat() not in texto_guardado


def test_el_json_anonimo_del_seguimiento_no_crece_con_la_cookie(cliente):
    poner_cookie(cliente, dia_cookie(1, fiebre=True, dias_sin_fiebre=0, dia_enfermedad=4))
    anonimo = seguir(cliente, fiebre_hoy="no", evolucion="igual").json()["json_anonimo"]
    assert set(anonimo) == {
        "cod_dane_municipio", "rango_edad", "sintomas", "dia_enfermedad", "fase",
        "evolucion_reportada", "tipo_reporte", "recomendacion", "version_reglas",
        "timestamp",
    }
