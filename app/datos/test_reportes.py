"""Pruebas de la escritura anonimizada.

Lo que se vigila aqui es que la app no pueda guardar datos personales ni por
descuido: los campos prohibidos rechazan el reporte completo en vez de
recortarse en silencio.
"""

from __future__ import annotations

import pytest

from datos import reportes
from datos.reportes import ReporteInvalido, guardar_reporte


@pytest.fixture(autouse=True)
def db_temporal(tmp_path, monkeypatch):
    monkeypatch.setattr(reportes, "RUTA_DB", tmp_path / "test.sqlite")


VALIDO = dict(
    rango_edad="15-44",
    senales=["fiebre_hoy", "sx_cefalea"],
    recomendacion="casa",
    version_reglas="0.1.0",
    cod_dane_municipio="05001",
    dia_enfermedad=3,
)


def test_guarda_y_devuelve_id():
    id_reporte = guardar_reporte(**VALIDO)
    assert len(id_reporte) == 36
    assert reportes.contar_reportes() == 1


@pytest.mark.parametrize(
    "campo", ["nombre", "documento", "telefono", "direccion", "edad", "texto_libre"]
)
def test_campo_personal_rechaza_el_reporte(campo):
    with pytest.raises(ReporteInvalido):
        guardar_reporte(**VALIDO, extra={campo: "cualquier cosa"})


def test_campo_personal_en_mayusculas_tambien_se_rechaza():
    with pytest.raises(ReporteInvalido):
        guardar_reporte(**VALIDO, extra={"Telefono": "300..."})


def test_edad_exacta_no_es_un_rango_valido():
    datos = dict(VALIDO, rango_edad="34")
    with pytest.raises(ReporteInvalido):
        guardar_reporte(**datos)


def test_rango_de_10_anios_ya_no_es_valido():
    """Los rangos son los del Equipo B, no bandas de 10 anios."""
    datos = dict(VALIDO, rango_edad="30-39")
    with pytest.raises(ReporteInvalido):
        guardar_reporte(**datos)


def test_senal_con_texto_libre_se_rechaza():
    datos = dict(VALIDO, senales=["me siento muy mal desde el martes"])
    with pytest.raises(ReporteInvalido):
        guardar_reporte(**datos)


def test_recomendacion_desconocida_se_rechaza():
    datos = dict(VALIDO, recomendacion="quiza")
    with pytest.raises(ReporteInvalido):
        guardar_reporte(**datos)


def test_municipio_invalido_se_rechaza():
    datos = dict(VALIDO, cod_dane_municipio="abcde")
    with pytest.raises(ReporteInvalido):
        guardar_reporte(**datos)


def test_municipio_opcional():
    datos = dict(VALIDO)
    datos.pop("cod_dane_municipio")
    assert guardar_reporte(**datos)


def test_fecha_se_guarda_a_dia_sin_hora():
    guardar_reporte(**VALIDO)
    con = reportes._conectar()
    fecha = con.execute("SELECT fecha_reporte FROM reportes").fetchone()[0]
    con.close()
    assert len(fecha) == 10  # YYYY-MM-DD, sin hora
    assert ":" not in fecha
