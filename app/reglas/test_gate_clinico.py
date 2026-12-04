"""Gate clinico: falla mientras alguna regla no tenga fuente oficial citada.

Excluido de la corrida normal a proposito (ver pytest.ini). Correrlo asi:

    python -m pytest app/reglas/test_gate_clinico.py -m gate_clinico

Cuando este test pase, la app deja de mostrar el banner de "reglas sin validar".
Hasta entonces, lo muestra.
"""

import pytest

from motor import cargar_reglas, reglas_sin_fuente


@pytest.mark.gate_clinico
def test_toda_regla_cita_su_fuente():
    doc = cargar_reglas()
    pendientes = reglas_sin_fuente(doc)
    assert not pendientes, (
        "Reglas sin fuente oficial citada: "
        + ", ".join(pendientes)
        + ". Equipo B: citar documento, anio y pagina en el campo 'fuente'."
    )


@pytest.mark.gate_clinico
def test_version_de_reglas_no_es_placeholder():
    doc = cargar_reglas()
    assert "PENDIENTE" not in str(doc.get("version", "")), (
        "La version de reglas sigue siendo un placeholder."
    )
