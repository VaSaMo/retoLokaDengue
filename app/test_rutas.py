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
    assert "simulados para demostración" in texto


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
