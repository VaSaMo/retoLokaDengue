"""Pruebas de la lectura de predicciones territoriales.

Las fixtures imitan la forma real del archivo de Persona 5 (1.082 municipios,
semana observada 53 de 2025, horizonte +2), sin depender de su archivo: la rama
de la app debe poder correr sus pruebas sola.
"""

from __future__ import annotations

import json

import pytest

from datos import riesgo as mod
from datos.riesgo import cargar_riesgo, filtrar


def doc(municipios, **cambios):
    base = {
        "generado_en": "2026-12-04T23:06:54Z",
        "version_modelo": "terr-0.4.0",
        "fuente_datos": "entrega_modelo/casos.parquet@2025-S53",
        "anio": 2025,
        "semana_epi": 53,
        "horizonte_semanas": 2,
        "municipios": municipios,
    }
    base.update(cambios)
    return base


def muni(cod, nombre, nivel="bajo", prob=0.1, suficientes=True, **extra):
    d = {
        "cod_dane_municipio": cod,
        "nombre": nombre,
        "prob_brote": prob,
        "nivel": nivel,
        "casos_esperados": 5,
        "intervalo_casos": [2, 9],
        "casos_ultima_semana": 4,
        "datos_suficientes": suficientes,
        "confianza": "alta",
    }
    d.update(extra)
    return d


@pytest.fixture
def escribir(tmp_path, monkeypatch):
    def _escribir(documento, divipola=None):
        ruta = tmp_path / "territoriales.json"
        ruta.write_text(json.dumps(documento), encoding="utf-8")
        monkeypatch.setattr(mod, "RUTA_REAL", ruta)
        ruta_div = tmp_path / "divipola.json"
        if divipola is not None:
            ruta_div.write_text(json.dumps(divipola), encoding="utf-8")
        monkeypatch.setattr(mod, "RUTA_DIVIPOLA", ruta_div)
    return _escribir


# --- Semantica temporal ------------------------------------------------------

def test_semana_observada_no_se_presenta_como_la_del_pronostico(escribir):
    escribir(doc([muni("05001", "Medellin")]))
    r = cargar_riesgo()
    assert r.texto_observado == "semana 53 de 2025"
    assert "2 semanas despues" in r.texto_pronostico


def test_no_inventa_la_semana_objetivo(escribir):
    """Sumar semanas epi necesita saber si el anio tuvo 52 o 53. No es de la UI."""
    escribir(doc([muni("05001", "Medellin")]))
    r = cargar_riesgo()
    assert r.anio_objetivo is None
    assert "54" not in r.texto_pronostico and "2026" not in r.texto_pronostico


def test_usa_la_semana_objetivo_si_el_json_la_trae(escribir):
    escribir(doc([muni("05001", "Medellin")], anio_objetivo=2026, semana_epi_objetivo=2))
    assert cargar_riesgo().texto_pronostico == "semana 2 de 2026"


def test_predicciones_viejas_se_marcan(escribir):
    escribir(doc([muni("05001", "Medellin")], generado_en="2020-01-01T00:00:00Z"))
    assert cargar_riesgo().esta_viejo is True


# --- Invariante: sin datos nunca es riesgo bajo ------------------------------

def test_datos_insuficientes_fuerzan_sin_datos(escribir):
    escribir(doc([muni("05001", "Medellin", nivel="alto", prob=0.91, suficientes=False)]))
    assert cargar_riesgo().municipios[0].nivel == "sin_datos"


def test_nivel_nulo_se_vuelve_sin_datos(escribir):
    """Persona 5 manda nivel: null cuando no hay datos."""
    escribir(doc([muni("05001", "Medellin", nivel=None, suficientes=False)]))
    assert cargar_riesgo().municipios[0].nivel == "sin_datos"


def test_municipio_de_divipola_ausente_entra_en_gris(escribir):
    escribir(
        doc([muni("05001", "Medellin")]),
        divipola={"05001": "Medellin", "15051": "Arcabuco"},
    )
    r = cargar_riesgo()
    arcabuco = r.por_codigo("15051")
    assert r.municipios_ausentes == 1
    assert arcabuco.nivel == "sin_datos"
    assert arcabuco.ausente_del_modelo is True


def test_sin_divipola_la_app_sigue_funcionando(escribir):
    escribir(doc([muni("05001", "Medellin")]))
    assert cargar_riesgo().municipios_ausentes == 0


# --- Presentacion ------------------------------------------------------------

def test_probabilidad_cero_se_muestra_como_menor_a_uno(escribir):
    """Pedido de Persona 5: 0.0 no es 'cero riesgo'."""
    escribir(doc([muni("05001", "Medellin", prob=0.0)]))
    assert cargar_riesgo().municipios[0].prob_texto == "<1%"


def test_codigo_sin_nombre_no_se_muestra_como_nombre(escribir):
    """27086 y 94663 llegan con el codigo en el campo nombre."""
    escribir(doc([muni("27086", "27086")]))
    assert cargar_riesgo().municipios[0].nombre_visible == "Municipio 27086"


def test_orden_pone_primero_lo_que_exige_accion(escribir):
    escribir(doc([
        muni("05001", "Bajo", nivel="bajo"),
        muni("05002", "Alto", nivel="alto"),
        muni("05003", "Medio", nivel="medio"),
    ]))
    assert [m.nombre for m in cargar_riesgo().municipios] == ["Alto", "Medio", "Bajo"]


# --- Filtrado ----------------------------------------------------------------

@pytest.fixture
def muchos(escribir):
    escribir(doc([
        muni("05001", "Medellin", nivel="alto"),
        muni("76001", "Cali", nivel="medio"),
        muni("08001", "Barranquilla", nivel="bajo"),
        muni("13001", "Cartagena", nivel="bajo"),
    ]))
    return cargar_riesgo().municipios


def test_vista_por_defecto_esconde_los_de_riesgo_bajo(muchos):
    """1.100 municipios en una pagina son varios MB en el celular."""
    assert {m.nombre for m in filtrar(muchos)} == {"Medellin", "Cali"}


def test_todos_muestra_todo(muchos):
    assert len(filtrar(muchos, "todos")) == 4


def test_filtro_por_nivel(muchos):
    assert [m.nombre for m in filtrar(muchos, "bajo")] == ["Barranquilla", "Cartagena"]


def test_busqueda_por_nombre_ignora_mayusculas(muchos):
    assert [m.nombre for m in filtrar(muchos, "todos", "CARTA")] == ["Cartagena"]


def test_busqueda_por_codigo_dane(muchos):
    assert [m.nombre for m in filtrar(muchos, "todos", "76001")] == ["Cali"]


def test_busqueda_encuentra_tambien_los_de_riesgo_bajo(muchos):
    """Buscar mi municipio debe funcionar aunque este en la vista escondida."""
    assert [m.nombre for m in filtrar(muchos, "todos", "barran")] == ["Barranquilla"]
