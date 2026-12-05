"""Pruebas de la capa entre el formulario y las reglas del Equipo B.

Dos grupos:

1. **Invariantes de seguridad del formulario.** Lo que esta capa existe para
   garantizar: una respuesta ausente nunca se interpreta como "no tengo ese
   signo", y por lo tanto un formulario a medio llenar no puede terminar en
   "manejo en casa". El caso central es
   `test_falta_una_alarma_no_puede_dar_casa`.

2. **Regresion sobre las reglas de B.** Los ejemplos de
   `recomendacion_dengue.EJEMPLOS` quedan clavados aqui. Si el Equipo B cambia
   una regla y mueve una recomendacion, estas pruebas lo muestran en el diff
   en vez de que aparezca en la demo.
"""

from __future__ import annotations

import pytest

from reglas.adaptador import (
    CAMPOS_ALARMA,
    DatosIncompletos,
    construir_respuestas,
    evaluar_formulario,
)
from reglas.recomendacion_dengue import EJEMPLOS, evaluar


class FormularioFalso:
    """Imita lo que necesitamos de starlette FormData."""

    def __init__(self, datos: dict, listas: dict | None = None):
        self._datos = datos
        self._listas = listas or {}

    def get(self, clave, por_defecto=None):
        return self._datos.get(clave, por_defecto)

    def getlist(self, clave):
        return self._listas.get(clave, [])


def formulario_base(**cambios) -> FormularioFalso:
    """Formulario completo, sin ningun signo de alarma."""
    datos = {campo: "no" for campo in CAMPOS_ALARMA}
    datos["orino_ultimas_6h"] = "si"  # aqui la respuesta tranquila es "si"
    datos.update(
        fiebre_hoy="si",
        dia_enfermedad="2",
        rango_edad="15-44",
        cod_dane_municipio="05001",
    )
    listas = cambios.pop("_sintomas", None)
    datos.update(cambios)
    return FormularioFalso(datos, {"sintomas": listas} if listas else None)


# --- 1. Invariantes de seguridad --------------------------------------------

@pytest.mark.parametrize("campo", CAMPOS_ALARMA)
def test_falta_una_alarma_no_puede_dar_casa(campo):
    """Sin responder != "no". Es el hueco que esta capa cierra."""
    f = formulario_base()
    del f._datos[campo]
    res = evaluar_formulario(f)
    assert res.recomendacion == "urgencias"
    assert campo in res.motivos


def test_formulario_vacio_da_urgencias():
    res = evaluar_formulario(FormularioFalso({}))
    assert res.recomendacion == "urgencias"


def test_falta_rango_edad_da_urgencias():
    """Sin edad, B no puede aplicar las reglas de menor de 1 anio ni 65+."""
    res = evaluar_formulario(formulario_base(rango_edad=""))
    assert res.recomendacion == "urgencias"
    assert "rango_edad" in res.motivos


def test_fiebre_sin_dia_da_urgencias():
    """Con fiebre pero sin dia, los textos de fase no tienen sentido."""
    res = evaluar_formulario(formulario_base(dia_enfermedad=""))
    assert res.recomendacion == "urgencias"
    assert "dia_enfermedad" in res.motivos


def test_dia_fuera_de_rango_da_urgencias():
    res = evaluar_formulario(formulario_base(dia_enfermedad="99"))
    assert res.recomendacion == "urgencias"


def test_valor_de_radio_invalido_no_se_lee_como_no():
    res = evaluar_formulario(formulario_base(sa_sangrado_mucosas="quiza"))
    assert res.recomendacion == "urgencias"
    assert "sa_sangrado_mucosas" in res.motivos


def test_respuestas_completas_no_lanzan():
    r = construir_respuestas(formulario_base())
    assert r.rango_edad == "15-44"
    assert r.dia_enfermedad == 2


def test_dia_mayor_a_7_se_tope_en_7():
    """B usa 7 para "7 o mas"."""
    r = construir_respuestas(formulario_base(dia_enfermedad="12"))
    assert r.dia_enfermedad == 7


def test_construir_respuestas_lanza_datos_incompletos():
    f = formulario_base()
    del f._datos["fiebre_hoy"]
    with pytest.raises(DatosIncompletos):
        construir_respuestas(f)


def test_vomito_implica_no_tolerar_liquidos():
    r = construir_respuestas(formulario_base(sa_vomito_persistente="si"))
    assert r.tolera_liquidos is False


def test_no_orinar_6h_dispara_urgencias():
    res = evaluar_formulario(formulario_base(orino_ultimas_6h="no"))
    assert res.recomendacion == "urgencias"


def test_municipio_vacio_es_permitido():
    """El municipio es opcional: pedirlo obligatorio empujaria a mentir."""
    r = construir_respuestas(formulario_base(cod_dane_municipio=""))
    assert r.cod_dane_municipio is None


def test_municipio_se_rellena_con_ceros():
    r = construir_respuestas(formulario_base(cod_dane_municipio="5001"))
    assert r.cod_dane_municipio == "05001"


# --- Caminos normales --------------------------------------------------------

def test_sin_fiebre_nunca():
    res = evaluar_formulario(
        formulario_base(fiebre_hoy="no", dia_enfermedad="", sin_fiebre_nunca="si")
    )
    assert res.recomendacion == "sin_fiebre"


def test_alarma_da_urgencias():
    res = evaluar_formulario(formulario_base(sa_dolor_abdominal_intenso="si"))
    assert res.recomendacion == "urgencias"


def test_embarazo_da_vigilancia():
    res = evaluar_formulario(formulario_base(embarazo="si"))
    assert res.recomendacion == "vigilancia"


def test_menor_de_un_anio_da_vigilancia():
    res = evaluar_formulario(formulario_base(rango_edad="<1"))
    assert res.recomendacion == "vigilancia"


def test_adulto_sano_sin_alarmas_da_casa():
    res = evaluar_formulario(formulario_base())
    assert res.recomendacion == "casa"


def test_alarma_gana_sobre_embarazo():
    """Una alarma no puede quedar debajo de un motivo de vigilancia."""
    res = evaluar_formulario(
        formulario_base(embarazo="si", sg_dificultad_respirar="si")
    )
    assert res.recomendacion == "urgencias"


def test_seguimiento_peor_da_vigilancia():
    res = evaluar_formulario(
        formulario_base(evolucion="peor", fiebre_ayer="si", dias_sin_fiebre="0"),
        tipo_reporte="seguimiento",
    )
    assert res.recomendacion == "vigilancia"


def test_seguimiento_sin_evolucion_da_urgencias():
    res = evaluar_formulario(formulario_base(fiebre_ayer="si"), tipo_reporte="seguimiento")
    assert res.recomendacion == "urgencias"
    assert "evolucion" in res.motivos


def test_seguimiento_recuperado_termina():
    res = evaluar_formulario(
        formulario_base(
            fiebre_hoy="no", dia_enfermedad="7", fiebre_ayer="no",
            dias_sin_fiebre="2", evolucion="mejor",
        ),
        tipo_reporte="seguimiento",
    )
    assert res.recomendacion == "casa"
    assert res.terminar_seguimiento is True


def test_mensaje_nunca_sale_vacio():
    for f in (formulario_base(), formulario_base(sa_sangrado_mucosas="si")):
        res = evaluar_formulario(f)
        assert res.mensaje
        assert res.titulo


# --- 2. Regresion de las reglas del Equipo B --------------------------------

ESPERADO_EJEMPLOS = {
    # Día 4 sin fiebre hoy en el primer reporte: cede_fiebre desde reglas 0.2.0.
    "1. Sangrado y dificultad para respirar": ("urgencias", "cede_fiebre"),
    "2. Sin fiebre": ("sin_fiebre", None),
    "3. Embarazada, día 2, con dolores": ("vigilancia", "febril"),
    "4. Adulto sin riesgo, día 2, dolor y náuseas": ("casa", "febril"),
    "5. Seguimiento: hoy cedió la fiebre (día 5)": ("casa", "cede_fiebre"),
    "6. Seguimiento: se siente peor": ("vigilancia", "critica"),
    "7. Seguimiento: recuperado": ("casa", "recuperacion"),
}


@pytest.mark.parametrize("nombre", list(ESPERADO_EJEMPLOS))
def test_ejemplos_de_equipo_b_no_cambian(nombre):
    recomendacion, fase = ESPERADO_EJEMPLOS[nombre]
    res = evaluar(EJEMPLOS[nombre])
    assert (res.recomendacion, res.fase) == (recomendacion, fase)


def test_todos_los_ejemplos_estan_cubiertos():
    assert set(EJEMPLOS) == set(ESPERADO_EJEMPLOS)
