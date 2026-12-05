"""El Equipo B edita textos_formulario.py sin tocar Python de la app.

Estas pruebas son la red que eso necesita: si una clave de texto no existe como
campo en `Respuestas`, la pregunta se mostraria y la respuesta se perderia en
silencio. Aqui falla en pytest, no en la demo.
"""

from __future__ import annotations

import dataclasses

import pytest

from reglas.recomendacion_dengue import Respuestas
from reglas.textos_formulario import (
    ALARMA_INVERTIDA,
    AYUDAS,
    ETIQUETAS_ALARMA,
    ETIQUETAS_CONTEXTO,
    ETIQUETAS_RIESGO,
    ETIQUETAS_SINTOMAS,
    PREGUNTAS_SUELTAS,
    TITULOS_ETAPAS,
)
from reglas.adaptador import CAMPOS_ALARMA, CAMPOS_CONTEXTO, CAMPOS_SINTOMAS

CAMPOS_DE_RESPUESTAS = {f.name for f in dataclasses.fields(Respuestas)}

# Campos del formulario que no son campos de Respuestas porque el adaptador los
# traduce (una casilla que solo significa "deja dia_enfermedad en None").
SOLO_DE_FORMULARIO = {"sin_fiebre_nunca"}


@pytest.mark.parametrize(
    "diccionario",
    [ETIQUETAS_ALARMA, ETIQUETAS_SINTOMAS, ETIQUETAS_RIESGO, ETIQUETAS_CONTEXTO,
     PREGUNTAS_SUELTAS],
)
def test_toda_clave_de_texto_existe_en_respuestas(diccionario):
    desconocidas = set(diccionario) - CAMPOS_DE_RESPUESTAS - SOLO_DE_FORMULARIO
    assert not desconocidas, (
        "claves sin campo en Respuestas: " + ", ".join(sorted(desconocidas))
        + ". Equipo B: si renombraste un campo, cambialo tambien en "
          "recomendacion_dengue.py y avisa a Persona 4."
    )


def test_el_adaptador_pregunta_exactamente_lo_que_b_escribio():
    """Si B agrega o quita una pregunta de alarma, el formulario la sigue."""
    assert set(CAMPOS_ALARMA) == set(ETIQUETAS_ALARMA)


def test_sintomas_y_contexto_tambien_siguen_a_b():
    assert set(CAMPOS_SINTOMAS) == set(ETIQUETAS_SINTOMAS)
    assert set(CAMPOS_CONTEXTO) == set(ETIQUETAS_CONTEXTO)


def test_las_invertidas_son_preguntas_que_existen():
    assert ALARMA_INVERTIDA <= set(ETIQUETAS_ALARMA)


def test_no_hay_textos_vacios():
    for d in (ETIQUETAS_ALARMA, ETIQUETAS_SINTOMAS, ETIQUETAS_RIESGO,
              ETIQUETAS_CONTEXTO, PREGUNTAS_SUELTAS, TITULOS_ETAPAS, AYUDAS):
        vacios = [k for k, v in d.items() if not str(v).strip()]
        assert not vacios, f"textos vacios: {vacios}"


def test_cada_etapa_tiene_titulo():
    assert set(TITULOS_ETAPAS) == {"alarma", "fiebre", "perfil", "sintomas"}
