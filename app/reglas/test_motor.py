"""Pruebas del motor de reglas.

Lo que se prueba aqui es el COMPORTAMIENTO del motor, no la correccion clinica
de los umbrales (eso lo valida el Equipo B y lo vigila test_gate_clinico.py).

El caso mas importante de este archivo es `test_benigno_sin_validar_da_urgencias`:
mientras las reglas no esten validadas, ni el caso mas benigno puede decir
"manejo en casa".
"""

from __future__ import annotations

import copy

import pytest

from motor import (
    CASA,
    URGENCIAS,
    VIGILANCIA,
    ReglasInvalidas,
    cargar_reglas,
    evaluar,
    reglas_sin_fuente,
    reglas_validadas,
)

PACIENTE_BASE = {
    "dia_enfermedad": 2,
    "rango_edad": "20-29",
    "sintomas": [],
}


@pytest.fixture
def doc():
    return cargar_reglas()


@pytest.fixture
def doc_validado(doc):
    """Copia del yaml real con fuentes ficticias, para probar el camino feliz."""
    d = copy.deepcopy(doc)
    for r in d["reglas"]:
        r["fuente"] = "FUENTE DE PRUEBA - no clinica"
    d["version"] = "test-1.0"
    return d


# --- Fail-safe por datos faltantes ------------------------------------------

@pytest.mark.parametrize("campo", ["dia_enfermedad", "rango_edad", "sintomas"])
def test_campo_requerido_faltante_da_urgencias(doc_validado, campo):
    p = dict(PACIENTE_BASE)
    p[campo] = None
    res = evaluar(p, doc_validado, permitir_sin_validar=True)
    assert res.salida == URGENCIAS
    assert campo in res.campos_faltantes


def test_campo_requerido_ausente_da_urgencias(doc_validado):
    p = dict(PACIENTE_BASE)
    del p["dia_enfermedad"]
    res = evaluar(p, doc_validado, permitir_sin_validar=True)
    assert res.salida == URGENCIAS


def test_datos_vacios_dan_urgencias(doc_validado):
    res = evaluar({}, doc_validado, permitir_sin_validar=True)
    assert res.salida == URGENCIAS


# --- Gate de validacion clinica ---------------------------------------------

def test_benigno_sin_validar_da_urgencias(doc):
    """Reglas sin fuente citada -> nadie se va a casa. Invariante central."""
    assert not reglas_validadas(doc)
    res = evaluar(PACIENTE_BASE, doc)
    assert res.salida == URGENCIAS
    assert res.reglas_validadas is False


def test_benigno_validado_da_casa(doc_validado):
    res = evaluar(PACIENTE_BASE, doc_validado)
    assert res.salida == CASA
    assert res.reglas_validadas is True
    assert res.reglas_disparadas == []


def test_reglas_sin_fuente_lista_los_ids(doc):
    pendientes = reglas_sin_fuente(doc)
    assert len(pendientes) == len(doc["reglas"])


# --- Severidad ---------------------------------------------------------------

def test_signo_de_alarma_da_urgencias(doc_validado):
    p = dict(PACIENTE_BASE, sintomas=["dolor_abdominal_intenso"])
    res = evaluar(p, doc_validado)
    assert res.salida == URGENCIAS
    assert "alarma_dolor_abdominal" in res.reglas_disparadas


def test_fiebre_sola_da_vigilancia(doc_validado):
    p = dict(PACIENTE_BASE, sintomas=["fiebre"])
    res = evaluar(p, doc_validado)
    assert res.salida == VIGILANCIA


def test_gana_la_salida_mas_severa(doc_validado):
    p = dict(PACIENTE_BASE, sintomas=["fiebre", "sangrado_mucosas"])
    res = evaluar(p, doc_validado)
    assert res.salida == URGENCIAS


def test_orden_de_sintomas_no_cambia_el_resultado(doc_validado):
    a = evaluar(dict(PACIENTE_BASE, sintomas=["fiebre", "vomito_persistente"]), doc_validado)
    b = evaluar(dict(PACIENTE_BASE, sintomas=["vomito_persistente", "fiebre"]), doc_validado)
    assert a.salida == b.salida == URGENCIAS


def test_sintoma_desconocido_no_dispara_nada(doc_validado):
    p = dict(PACIENTE_BASE, sintomas=["sintoma_que_no_existe"])
    res = evaluar(p, doc_validado)
    assert res.salida == CASA
    assert res.reglas_disparadas == []


# --- Robustez del yaml -------------------------------------------------------

def test_operador_desconocido_es_rechazado(doc_validado):
    d = copy.deepcopy(doc_validado)
    d["reglas"][0]["operador"] = "ejecutar_cosas"
    with pytest.raises(ReglasInvalidas):
        from motor import _validar_forma

        _validar_forma(d)


def test_salida_desconocida_es_rechazada(doc_validado):
    d = copy.deepcopy(doc_validado)
    d["reglas"][0]["salida"] = "TAL_VEZ"
    with pytest.raises(ReglasInvalidas):
        from motor import _validar_forma

        _validar_forma(d)


def test_regla_sin_fuente_es_rechazada_por_forma(doc_validado):
    d = copy.deepcopy(doc_validado)
    del d["reglas"][0]["fuente"]
    with pytest.raises(ReglasInvalidas):
        from motor import _validar_forma

        _validar_forma(d)


def test_lista_de_reglas_vacia_es_rechazada():
    from motor import _validar_forma

    with pytest.raises(ReglasInvalidas):
        _validar_forma({"reglas": []})


def test_salida_por_defecto_invalida_es_rechazada(doc_validado):
    d = copy.deepcopy(doc_validado)
    d["salida_por_defecto"] = "QUIZAS"
    with pytest.raises(ReglasInvalidas):
        evaluar(PACIENTE_BASE, d)


def test_tipo_incompatible_no_revienta(doc_validado):
    """sintomas como int: el motor no explota y no asume que la regla no dispara."""
    p = dict(PACIENTE_BASE, sintomas=5)
    res = evaluar(p, doc_validado)
    assert res.salida in (CASA, VIGILANCIA, URGENCIAS)
