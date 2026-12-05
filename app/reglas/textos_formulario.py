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
    "sa_vomito_persistente": "Vómito repetido, o no logras retener líquidos",
    "sa_sangrado_mucosas": (
        "Sangrado: encías, nariz, vómito con sangre, heces negras, orina con "
        "sangre, o sangrado vaginal fuera de lo normal"
    ),
    "sa_letargo_irritabilidad": "Mucho sueño, dificultad para despertar, o irritabilidad",
    "sg_dificultad_respirar": "Dificultad para respirar",
    "sg_piel_fria_palida": "Piel fría, pálida o sudorosa",
    "sa_mareo_al_ponerse_de_pie": "Mareo fuerte o desmayo al ponerte de pie",
    "orino_ultimas_6h": "Has orinado en las últimas 6 horas",
}

# Preguntas donde la respuesta tranquilizadora es "si". El resto: "no".
# Si el Equipo B reformula una pregunta y le invierte el sentido, tiene que
# agregarla o quitarla de aqui.
ALARMA_INVERTIDA = frozenset({"orino_ultimas_6h"})

ETIQUETAS_SINTOMAS = {
    "sx_cefalea": "Dolor de cabeza",
    "sx_dolor_retroocular": "Dolor detrás de los ojos",
    "sx_mialgia": "Dolor muscular",
    "sx_artralgia": "Dolor de articulaciones",
    "sx_exantema": "Manchas rojas en la piel",
    "sx_petequias": "Puntitos rojos en la piel",
    "sx_nauseas_vomito": "Náuseas o vómito",
}

ETIQUETAS_RIESGO = {
    "condicion_riesgo": (
        "Tienes una enfermedad crónica (diabetes, hipertensión, renal, hepática, "
        "cardíaca, autoinmune), cáncer, o tomas anticoagulantes"
    ),
    "riesgo_social": "Vives solo, lejos de un centro de salud, o sin transporte disponible",
}

ETIQUETAS_CONTEXTO = {
    "viajo_zona_dengue_14d": "Viajaste a una zona con dengue en los últimos 14 días",
    "conviviente_con_sintomas": "Alguien de tu casa tiene síntomas parecidos",
}

# Titulos de cada bloque del formulario.
TITULOS_ETAPAS = {
    "alarma": "1. Señales de alarma",
    "fiebre": "2. Fiebre y tiempo",
    "perfil": "3. Sobre ti",
    "sintomas": "4. Otros síntomas",
}

PREGUNTAS_SUELTAS = {
    "fiebre_hoy": "Tienes fiebre hoy",
    "fiebre_ayer": "Tuviste fiebre ayer",
    "embarazo": "Estás embarazada",
    "dia_enfermedad": "Cuántos días llevas con fiebre (1 a 14)",
    "dias_sin_fiebre": "Días seguidos sin fiebre",
    "rango_edad": "Edad",
    "cod_dane_municipio": "Municipio",
    "evolucion": "Comparado con ayer",
    "sin_fiebre_nunca": "No he tenido fiebre en ningún momento",
}

AYUDAS = {
    "alarma": (
        "Hay que responderlas todas: una pregunta sin responder no se "
        "interpreta como \"no\"."
    ),
    "rango_edad": "En rangos, no edad exacta.",
    "cod_dane_municipio": "Solo municipio. No pedimos barrio ni dirección.",
    "sin_fiebre_nunca": "Si no has tenido fiebre, marca la casilla y deja el número vacío.",
    "sintomas": "Opcional. Ayudan a afinar el mensaje.",
}

# DECISIÓN DEL EQUIPO B: preguntas de alarma separadas
# ----------------------------------------------------
# El cuestionario original agrupaba en 6 preguntas lo que aquí son 8 (la
# pregunta 5 juntaba dificultad para respirar, piel fría y mareo). Se quedan
# separadas: las reglas ya trabajan con un campo por signo y el mensaje de
# urgencias nombra exactamente los signos que la persona marcó. Agrupadas, podía
# decir "dificultad para respirar" cuando lo marcado era piel fría.
