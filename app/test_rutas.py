"""Pruebas de extremo a extremo de las rutas.

Incluye el camino que importa para la demo: enviar el formulario completo y
recibir la orientacion, con el reporte guardado.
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


@pytest.fixture
def cliente_con_consentimiento(cliente):
    cliente.post("/consentimiento", data={"volver_a": "/reportar"}, follow_redirects=False)
    return cliente


def formulario(**cambios) -> dict:
    datos = {c: "no" for c in CAMPOS_ALARMA}
    datos["orino_ultimas_6h"] = "si"
    datos.update(fiebre_hoy="si", dia_enfermedad="2", rango_edad="15-44",
                 cod_dane_municipio="05001")
    datos.update(cambios)
    return datos


@pytest.mark.parametrize("ruta", ["/", "/info", "/semaforo", "/consentimiento"])
def test_rutas_publicas(cliente, ruta):
    assert cliente.get(ruta).status_code == 200


@pytest.mark.parametrize("ruta", ["/reportar", "/seguimiento"])
def test_sin_consentimiento_redirige(cliente, ruta):
    r = cliente.get(ruta, follow_redirects=False)
    assert r.status_code == 303
    assert "/consentimiento" in r.headers["location"]


@pytest.mark.parametrize("ruta", ["/reportar", "/seguimiento"])
def test_con_consentimiento_abre(cliente_con_consentimiento, ruta):
    assert cliente_con_consentimiento.get(ruta).status_code == 200


def test_consentimiento_no_redirige_fuera_del_sitio(cliente):
    r = cliente.post(
        "/consentimiento", data={"volver_a": "https://sitio-ajeno.example"},
        follow_redirects=False,
    )
    assert r.headers["location"] == "/reportar"


def test_reporte_completo_guarda_y_responde(cliente_con_consentimiento):
    r = cliente_con_consentimiento.post("/reportar", data=formulario())
    assert r.status_code == 200
    assert "Cuidados en casa" in r.text
    assert reportes.contar_reportes() == 1


def test_alarma_muestra_urgencias(cliente_con_consentimiento):
    r = cliente_con_consentimiento.post(
        "/reportar", data=formulario(sa_sangrado_mucosas="si")
    )
    assert "Ve a urgencias ahora" in r.text


def test_formulario_incompleto_no_guarda_y_pide_valoracion(cliente_con_consentimiento):
    datos = formulario()
    del datos["sa_sangrado_mucosas"]
    r = cliente_con_consentimiento.post("/reportar", data=datos)
    assert r.status_code == 200
    assert "Consulta en un servicio de salud" in r.text
    assert reportes.contar_reportes() == 0


def test_aviso_orienta_en_todas_las_pantallas(cliente_con_consentimiento):
    for ruta in ["/", "/info", "/semaforo", "/reportar", "/seguimiento"]:
        assert "orienta, no diagnostica" in cliente_con_consentimiento.get(ruta).text


def test_semaforo_cae_al_stub_y_lo_dice(cliente, tmp_path, monkeypatch):
    """Sin predicciones del modelo, la app no se cae: avisa que son de demo.

    Se fuerza la ausencia del archivo en vez de depender de si existe en el
    disco: una prueba que pasa o falla segun que ramas hayas mezclado no sirve.
    """
    monkeypatch.setattr(mod_riesgo, "RUTA_REAL", tmp_path / "no_existe.json")
    texto = cliente.get("/semaforo").text
    assert "Datos de demostracion" in texto


def test_stub_con_datos_insuficientes_no_se_pinta_como_bajo(cliente, tmp_path, monkeypatch):
    """Bello viene en el stub con prob_brote 0.91 y datos_suficientes false."""
    monkeypatch.setattr(mod_riesgo, "RUTA_REAL", tmp_path / "no_existe.json")
    texto = cliente.get("/semaforo?nivel=sin_datos").text
    assert "nivel-sin_datos" in texto
    assert "91%" not in texto
