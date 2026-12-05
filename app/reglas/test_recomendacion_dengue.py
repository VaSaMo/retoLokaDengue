"""Las reglas del Equipo B con respuestas tal como llegan del formulario web.

1. Cada caso de EJEMPLOS, convertido en el formulario que mandaría el navegador,
   debe dar exactamente el mismo resultado que llamar a `evaluar` directo. Si
   alguien cambia el formulario o el adaptador y se pierde un dato, falla aquí.
2. Combinaciones que el formulario permite y que antes daban textos rotos.
"""

from __future__ import annotations

import pytest
from starlette.datastructures import FormData

from reglas.adaptador import (
    CAMPOS_ALARMA,
    CAMPOS_CONTEXTO,
    CAMPOS_SINTOMAS,
    construir_respuestas,
    evaluar_formulario,
)
from reglas.recomendacion_dengue import EJEMPLOS, evaluar


def _si_no(valor: bool) -> str:
    return "si" if valor else "no"


def formulario_de(r) -> FormData:
    """Lo que mandaría el navegador para estas Respuestas."""
    campos = [(c, _si_no(getattr(r, c))) for c in CAMPOS_ALARMA]
    campos.append(("fiebre_hoy", _si_no(r.fiebre_hoy)))
    if r.dia_enfermedad is None:
        campos.append(("sin_fiebre_nunca", "si"))
    else:
        campos.append(("dia_enfermedad", str(r.dia_enfermedad)))
    campos.append(("rango_edad", r.rango_edad or ""))
    campos.append(("embarazo", "" if r.embarazo is None else _si_no(r.embarazo)))
    for c in ("condicion_riesgo", "riesgo_social", *CAMPOS_CONTEXTO):
        if getattr(r, c):
            campos.append((c, "si"))
    campos += [("sintomas", c) for c in CAMPOS_SINTOMAS if getattr(r, c)]
    if r.tipo_reporte == "seguimiento":
        if r.fiebre_ayer is not None:
            campos.append(("fiebre_ayer", _si_no(r.fiebre_ayer)))
        campos.append(("dias_sin_fiebre", str(r.dias_sin_fiebre)))
        campos.append(("evolucion", r.evolucion or ""))
    return FormData(campos)


@pytest.mark.parametrize("nombre", list(EJEMPLOS))
def test_ejemplo_da_lo_mismo_por_el_formulario(nombre):
    r = EJEMPLOS[nombre]
    por_formulario = construir_respuestas(formulario_de(r), r.tipo_reporte)
    assert por_formulario == r
    assert evaluar(por_formulario) == evaluar(r)


# Respuestas de alarma tranquilizadoras, adulto sin riesgo.
BASE = [(c, "si" if c == "orino_ultimas_6h" else "no") for c in CAMPOS_ALARMA]
BASE.append(("rango_edad", "15-44"))


def _evaluar(extra, tipo="inicial", cambiar=None):
    cambiar = cambiar or {}
    campos = [(k, cambiar.get(k, v)) for k, v in BASE] + extra
    return evaluar_formulario(FormData(campos), tipo)


def test_fiebre_hoy_sin_dia_no_muestra_none():
    # Marcó "nunca he tenido fiebre" y a la vez "tengo fiebre hoy".
    res = _evaluar([("fiebre_hoy", "si"), ("sin_fiebre_nunca", "si")])
    assert not any("None" in m for m in res.mensaje)


def test_fiebre_hoy_nunca_es_recuperacion():
    # dias_sin_fiebre viene del formulario y puede estar desactualizado.
    res = _evaluar(
        [("fiebre_hoy", "si"), ("fiebre_ayer", "no"), ("dias_sin_fiebre", "2"),
         ("dia_enfermedad", "6"), ("evolucion", "mejor")],
        tipo="seguimiento",
    )
    assert res.fase == "critica"
    assert not res.terminar_seguimiento


def test_vomito_no_repite_el_signo():
    res = _evaluar(
        [("fiebre_hoy", "si"), ("dia_enfermedad", "2")],
        cambiar={"sa_vomito_persistente": "si"},
    )
    assert res.recomendacion == "urgencias"
    vinetas = [m for m in res.mensaje if m.startswith("- ")]
    assert len(vinetas) == 1
    # Los dos siguen en motivos: se guardan completos aunque el texto los junte.
    assert {"sa_vomito_persistente", "tolera_liquidos"} <= set(res.motivos)


@pytest.mark.parametrize("dia", ["2", "5"])
def test_primer_reporte_sin_fiebre_hoy_cuenta_como_cede_fiebre(dia):
    # "Tuve fiebre pero hoy no": lo más probable es que acabe de ceder.
    res = _evaluar([("fiebre_hoy", "no"), ("dia_enfermedad", dia)])
    assert res.fase == "cede_fiebre"
    assert res.titulo == "Hoy es un día de más cuidado"


def test_primer_reporte_con_fiebre_no_cambia():
    assert _evaluar([("fiebre_hoy", "si"), ("dia_enfermedad", "2")]).fase == "febril"
    assert _evaluar([("fiebre_hoy", "si"), ("dia_enfermedad", "4")]).fase == "critica"


def test_sin_fiebre_ayer_ni_hoy_cuenta_al_menos_dos_dias():
    # La persona escribió 0, pero ayer y hoy sin fiebre ya son 2 días.
    res = _evaluar(
        [("fiebre_hoy", "no"), ("fiebre_ayer", "no"), ("dias_sin_fiebre", "0"),
         ("dia_enfermedad", "6"), ("evolucion", "mejor")],
        tipo="seguimiento",
    )
    assert res.fase == "recuperacion"
    assert res.terminar_seguimiento


def test_sin_fiebre_ayer_ni_hoy_pero_peor_no_termina():
    # Recuperación no basta: si se siente peor, consulta hoy.
    res = _evaluar(
        [("fiebre_hoy", "no"), ("fiebre_ayer", "no"), ("dias_sin_fiebre", "0"),
         ("dia_enfermedad", "6"), ("evolucion", "peor")],
        tipo="seguimiento",
    )
    assert res.recomendacion == "vigilancia"
    assert not res.terminar_seguimiento
