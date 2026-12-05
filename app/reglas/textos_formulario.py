"""Textos del formulario. PROPIEDAD DEL EQUIPO B (Persona 3).

Persona 4 saco estos textos del codigo de la app para que el Equipo B los pueda
cambiar sin tocar Python de rutas ni plantillas. Editar este archivo cambia lo
que ve el usuario; no hay que tocar nada mas.

Que SI se puede cambiar aqui:
  - La redaccion de cualquier pregunta o etiqueta.
  - El orden de las preguntas dentro de cada bloque.
  - Agrupar o separar preguntas (ver nota al final).

Que NO se puede cambiar aqui:
  - Las claves de la izquierda. Son los nombres de campo de `Respuestas` en
    `recomendacion_dengue.py`. Si cambia una clave, hay que cambiarla tambien
    alla y avisar a Persona 4: se rompe el formulario.
  - La logica de que respuesta lleva a urgencias. Eso vive en las reglas.

Las pruebas verifican que las claves de aqui existan en `Respuestas`, asi que un
error de nombre sale en `pytest`, no en la demo.
"""

from __future__ import annotations

# Preguntas de senal de alarma. Se muestran como si/no obligatorio: una
# pregunta sin responder NO se interpreta como "no".
ETIQUETAS_ALARMA = {
    "sa_dolor_abdominal_intenso": "Dolor de barriga fuerte que no se quita",
    "sa_vomito_persistente": "Vomito repetido, o no logras retener liquidos",
    "sa_sangrado_mucosas": (
        "Sangrado: encias, nariz, vomito con sangre, heces negras, orina con "
        "sangre, o sangrado vaginal fuera de lo normal"
    ),
    "sa_letargo_irritabilidad": "Mucho sueno, dificultad para despertar, o irritabilidad",
    "sg_dificultad_respirar": "Dificultad para respirar",
    "sg_piel_fria_palida": "Piel fria, palida o sudorosa",
    "sa_mareo_al_ponerse_de_pie": "Mareo fuerte o desmayo al ponerte de pie",
    "orino_ultimas_6h": "Has orinado en las ultimas 6 horas",
}

# Preguntas donde la respuesta tranquilizadora es "si". El resto: "no".
# Si el Equipo B reformula una pregunta y le invierte el sentido, tiene que
# agregarla o quitarla de aqui.
ALARMA_INVERTIDA = frozenset({"orino_ultimas_6h"})

ETIQUETAS_SINTOMAS = {
    "sx_cefalea": "Dolor de cabeza",
    "sx_dolor_retroocular": "Dolor detras de los ojos",
    "sx_mialgia": "Dolor muscular",
    "sx_artralgia": "Dolor de articulaciones",
    "sx_exantema": "Manchas rojas en la piel",
    "sx_petequias": "Puntitos rojos en la piel",
    "sx_nauseas_vomito": "Nauseas o vomito",
}

ETIQUETAS_RIESGO = {
    "condicion_riesgo": (
        "Tienes una enfermedad cronica (diabetes, hipertension, renal, hepatica, "
        "cardiaca, autoinmune), cancer, o tomas anticoagulantes"
    ),
    "riesgo_social": "Vives solo, lejos de un centro de salud, o sin transporte disponible",
}

ETIQUETAS_CONTEXTO = {
    "viajo_zona_dengue_14d": "Viajaste a una zona con dengue en los ultimos 14 dias",
    "conviviente_con_sintomas": "Alguien de tu casa tiene sintomas parecidos",
}

# Titulos de cada bloque del formulario.
TITULOS_ETAPAS = {
    "alarma": "1. Senales de alarma",
    "fiebre": "2. Fiebre y tiempo",
    "perfil": "3. Sobre ti",
    "sintomas": "4. Otros sintomas",
}

PREGUNTAS_SUELTAS = {
    "fiebre_hoy": "Tienes fiebre hoy",
    "fiebre_ayer": "Tuviste fiebre ayer",
    "embarazo": "Estas embarazada",
    "dia_enfermedad": "Cuantos dias llevas con fiebre (1 a 14)",
    "dias_sin_fiebre": "Dias seguidos sin fiebre",
    "rango_edad": "Edad",
    "cod_dane_municipio": "Municipio",
    "evolucion": "Comparado con ayer",
    "sin_fiebre_nunca": "No he tenido fiebre en ningun momento",
}

AYUDAS = {
    "alarma": (
        "Hay que responderlas todas: una pregunta sin responder no se "
        "interpreta como \"no\"."
    ),
    "rango_edad": "En rangos, no edad exacta.",
    "cod_dane_municipio": "Solo municipio. No pedimos barrio ni direccion.",
    "sin_fiebre_nunca": "Si no has tenido fiebre, marca la casilla y deja el numero vacio.",
    "sintomas": "Opcional. Ayudan a afinar el mensaje.",
}

# NOTA PARA EL EQUIPO B
# --------------------
# El cuestionario original agrupaba en 6 preguntas lo que aqui son 8 radios
# (la pregunta 5 juntaba dificultad para respirar, piel fria y mareo).
# Persona 4 las separo porque, agrupadas, el mensaje nombra un signo que puede
# no ser el que la persona tiene: dice "dificultad para respirar" cuando lo que
# marco fue piel fria. Agrupar es mas rapido de responder; separar da un mensaje
# exacto. La decision es del Equipo B: para volver a agrupar, borra las claves
# sobrantes de ETIQUETAS_ALARMA y ajusta el mapeo en adaptador.py.
