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


# ===========================================================================
# GUION DE TARJETAS (AnticipaD) - una sola pregunta por pantalla
# ===========================================================================
#
# El formulario de una sola pagina se volvio un flujo de tarjetas: una pregunta
# protagonista por pantalla, avance automatico al tocar Si/No y boton Atras.
# Razon de producto: Dona Martha (58) se pierde en pantallas llenas de texto, y
# Julian (28) con fiebre no tiene paciencia para un formulario largo.
#
# Cada tarjeta es un diccionario. Claves:
#   id        identificador de la tarjeta (unico).
#   campo     nombre del campo de `Respuestas` que llena. None si la tarjeta
#             llena varios campos (ver `campos`).
#   tipo      sino | sino_detalle | opciones | chequeos | municipio
#   fase      1 (alarma) | 2 (contexto) | 3 (condiciones especiales)
#   pregunta      redaccion en tercera persona (evaluacion para un familiar).
#   pregunta_mi   redaccion en segunda persona (evaluacion para mi).
#   ayuda     texto secundario opcional.
#   icono     clave del icono lineal (ver ICONOS en anticipad.js).
#   alarma_si valor que enciende la alerta: "si" o "no". Solo informativo para
#             la UI; quien decide sigue siendo recomendacion_dengue.py.
#
# El Equipo B puede reescribir cualquier `pregunta`, `ayuda` u `opciones`.
# Lo que NO puede cambiar aqui es `campo`: son los nombres de `Respuestas`.

TARJETAS = (
    # --- Fase 1: signos de alarma -----------------------------------------
    {
        "id": "dolor_abdominal",
        "campo": "sa_dolor_abdominal_intenso",
        "tipo": "sino", "fase": 1, "icono": "abdomen", "alarma_si": "si",
        "pregunta": "¿Tiene dolor de barriga fuerte que no se quita o que va aumentando?",
        "pregunta_mi": "¿Tienes dolor de barriga fuerte que no se quita o que va aumentando?",
    },
    {
        "id": "vomito",
        "campo": "sa_vomito_persistente",
        "tipo": "sino", "fase": 1, "icono": "vomito", "alarma_si": "si",
        "pregunta": "¿Vomita todo lo que toma, o ha vomitado 3 o más veces en una hora?",
        "pregunta_mi": "¿Vomitas todo lo que tomas, o has vomitado 3 o más veces en una hora?",
    },
    {
        "id": "sangrado",
        "campo": "sa_sangrado_mucosas",
        "tipo": "sino", "fase": 1, "icono": "gota", "alarma_si": "si",
        "pregunta": "¿Tiene algún sangrado?",
        "pregunta_mi": "¿Tienes algún sangrado?",
        "ayuda": "Encías, nariz, vómito con sangre, heces negras, orina con sangre "
                 "o sangrado vaginal fuera de lo normal.",
    },
    {
        "id": "somnolencia",
        "campo": "sa_letargo_irritabilidad",
        "tipo": "sino", "fase": 1, "icono": "sueno", "alarma_si": "si",
        "pregunta": "¿Tiene somnolencia extrema, cuesta despertarlo, está confundido "
                    "o muy irritable?",
        "pregunta_mi": "¿Tienes somnolencia extrema, te cuesta mantenerte despierto, "
                       "estás confundido o muy irritable?",
        "ayuda": "Más allá del cansancio normal por la fiebre.",
    },
    {
        # Agrupada como la pregunta 5 del cuestionario clinico. Si la respuesta
        # es Si, se pregunta cual: asi el mensaje nombra el signo exacto y no
        # uno que la persona no tiene. Ver NOTA PARA EL EQUIPO B mas arriba.
        "id": "choque",
        "campo": None,
        "campos": ("sg_dificultad_respirar", "sg_piel_fria_palida",
                   "sa_mareo_al_ponerse_de_pie"),
        "tipo": "sino_detalle", "fase": 1, "icono": "pulmon", "alarma_si": "si",
        "pregunta": "¿Le cuesta respirar, tiene la piel fría y sudorosa, o se marea "
                    "o desmaya al ponerse de pie?",
        "pregunta_mi": "¿Te cuesta respirar, tienes la piel fría y sudorosa, o te "
                       "mareas o desmayas al ponerte de pie?",
        "detalle_pregunta": "¿Cuál de estos? Puedes marcar varios.",
        "opciones": (
            {"campo": "sg_dificultad_respirar", "etiqueta": "Le cuesta respirar",
             "etiqueta_mi": "Me cuesta respirar"},
            {"campo": "sg_piel_fria_palida", "etiqueta": "Piel fría, pálida o sudorosa",
             "etiqueta_mi": "Piel fría, pálida o sudorosa"},
            {"campo": "sa_mareo_al_ponerse_de_pie",
             "etiqueta": "Se marea o desmaya al ponerse de pie",
             "etiqueta_mi": "Me mareo o desmayo al ponerme de pie"},
        ),
    },
    {
        "id": "orina",
        "campo": "orino_ultimas_6h",
        "tipo": "sino", "fase": 1, "icono": "orina", "alarma_si": "no",
        "pregunta": "¿Ha orinado en las últimas 6 horas?",
        "pregunta_mi": "¿Has orinado en las últimas 6 horas?",
    },

    # --- Fase 2: contexto febril y ubicacion -------------------------------
    {
        "id": "dia_fiebre",
        "campo": "dia_enfermedad",
        "tipo": "opciones", "fase": 2, "icono": "calendario",
        "pregunta": "¿Hace cuántos días empezó la fiebre?",
        "pregunta_mi": "¿Hace cuántos días te empezó la fiebre?",
        "opciones": (
            {"valor": "0", "etiqueta": "No ha tenido fiebre",
             "etiqueta_mi": "No he tenido fiebre", "ancha": True},
            {"valor": "1", "etiqueta": "Día 1"},
            {"valor": "2", "etiqueta": "Día 2"},
            {"valor": "3", "etiqueta": "Día 3"},
            {"valor": "4", "etiqueta": "Día 4", "aviso": "critica"},
            {"valor": "5", "etiqueta": "Día 5", "aviso": "critica"},
            {"valor": "6", "etiqueta": "Día 6", "aviso": "critica"},
            {"valor": "7", "etiqueta": "7 días o más", "ancha": True},
        ),
        "avisos": {
            "critica": "Días 4 a 6 = fase crítica. Aunque la fiebre baje, "
                       "requiere especial vigilancia.",
        },
    },
    {
        "id": "fiebre_hoy",
        "campo": "fiebre_hoy",
        "tipo": "sino", "fase": 2, "icono": "termometro",
        "pregunta": "¿Tiene fiebre hoy?",
        "pregunta_mi": "¿Tienes fiebre hoy?",
    },
    {
        "id": "edad",
        "campo": "rango_edad",
        "tipo": "opciones", "fase": 2, "icono": "persona",
        "pregunta": "¿Cuál es su rango de edad?",
        "pregunta_mi": "¿Cuál es tu rango de edad?",
        "ayuda": "En rangos, nunca la edad exacta.",
        # Los cortes son los del Equipo B: menor de 1 anio y 65+ cambian la
        # recomendacion. No se pueden redondear a bandas comodas de 10 anios.
        "opciones": (
            {"valor": "<1", "etiqueta": "Menor de 1 año"},
            {"valor": "1-4", "etiqueta": "1 a 4 años"},
            {"valor": "5-14", "etiqueta": "5 a 14 años"},
            {"valor": "15-44", "etiqueta": "15 a 44 años"},
            {"valor": "45-64", "etiqueta": "45 a 64 años"},
            {"valor": "65+", "etiqueta": "65 años o más"},
        ),
    },
    {
        "id": "municipio",
        "campo": "cod_dane_municipio",
        "tipo": "municipio", "fase": 2, "icono": "pin",
        "pregunta": "¿En qué municipio se encuentra?",
        "pregunta_mi": "¿En qué municipio te encuentras?",
        "ayuda": "Solo el municipio. Nunca pedimos barrio ni dirección.",
    },

    # --- Fase 3: condiciones especiales ------------------------------------
    {
        "id": "embarazo",
        "campo": "embarazo",
        "tipo": "opciones", "fase": 3, "icono": "embarazo",
        "pregunta": "¿Está embarazada?",
        "pregunta_mi": "¿Estás embarazada?",
        # Se omite automaticamente en menores de 10 y mayores de 65.
        "omitir_si_edad": ("<1", "1-4", "65+"),
        "opciones": (
            {"valor": "si", "etiqueta": "Sí"},
            {"valor": "no", "etiqueta": "No"},
            {"valor": "", "etiqueta": "No aplica", "ancha": True},
        ),
    },
    {
        "id": "condiciones",
        "campo": "condicion_riesgo",
        "tipo": "chequeos", "fase": 3, "icono": "corazon",
        "pregunta": "¿Tiene alguna de estas condiciones?",
        "pregunta_mi": "¿Tienes alguna de estas condiciones?",
        "ayuda": "Puedes marcar varias.",
        "opciones": (
            {"valor": "obesidad", "etiqueta": "Obesidad"},
            {"valor": "hipertension", "etiqueta": "Hipertensión"},
            {"valor": "diabetes", "etiqueta": "Diabetes"},
            {"valor": "renal_hepatica", "etiqueta": "Enfermedad de riñones o hígado"},
            {"valor": "asma", "etiqueta": "Asma"},
            {"valor": "gastritis", "etiqueta": "Gastritis o úlcera"},
            {"valor": "sangre", "etiqueta": "Enfermedad de la sangre"},
            {"valor": "anticoagulantes", "etiqueta": "Toma anticoagulantes"},
            {"valor": "ninguna", "etiqueta": "Ninguna", "exclusiva": True},
        ),
    },
    {
        "id": "riesgo_social",
        "campo": "riesgo_social",
        "tipo": "sino", "fase": 3, "icono": "casa",
        "pregunta": "¿Vive solo, lejos de un centro de salud o sin forma de llegar a uno?",
        "pregunta_mi": "¿Vives solo, lejos de un centro de salud o sin forma de llegar a uno?",
    },
    {
        # Opcional. No cambia la recomendacion: afina los consejos (que tomar
        # para el dolor, como hidratarse) que el Equipo B ya escribio.
        "id": "sintomas",
        "campo": None,
        "tipo": "chequeos", "fase": 3, "icono": "lista", "opcional": True,
        "pregunta": "¿Tiene alguno de estos síntomas?",
        "pregunta_mi": "¿Tienes alguno de estos síntomas?",
        "ayuda": "Opcional. Nos sirven para darte consejos más precisos.",
        "opciones": tuple(
            {"valor": clave, "etiqueta": etiqueta}
            for clave, etiqueta in ETIQUETAS_SINTOMAS.items()
        ) + ({"valor": "ninguno", "etiqueta": "Ninguno de estos", "exclusiva": True},),
    },
)

# Textos de la pantalla de bienvenida y del seguimiento diario.
BIENVENIDA = {
    "titulo": "¿Tienes fiebre o sospechas de dengue?",
    "subtitulo": "Evalúa tus síntomas en menos de 1 minuto y recibe orientación clara.",
    "pregunta_para_quien": "¿Para quién es esta evaluación?",
    "para_mi": "Para mí",
    "para_familiar": "Para un familiar",
    "boton_principal": "Ver mi riesgo",
    "boton_secundario": "Hacer seguimiento diario",
    "consentimiento": "Al iniciar aceptas el uso anónimo de tus respuestas para "
                      "orientarte y fortalecer la vigilancia en tu municipio.",
}

SEGUIMIENTO = {
    "titulo": "Seguimiento diario",
    "subtitulo": "30 segundos al día. Así sabemos si vas mejorando.",
    "dia": "¿Qué día de la enfermedad vas?",
    "fiebre": "¿Fiebre hoy?",
    "signo_nuevo": "¿Algún signo de alarma nuevo?",
    "evolucion": "¿Cómo te sientes hoy?",
    "enviar": "Enviar reporte anónimo",
    "confirmacion": "Reporte anónimo enviado. Gracias: con esto tu municipio ve "
                    "el brote antes.",
    "ver_json": "Ver lo que enviamos (JSON anonimizado)",
}

EVOLUCION_ETIQUETAS = {"mejor": "Mejor", "igual": "Igual", "peor": "Peor"}


# ===========================================================================
# SEGUIMIENTO DIARIO CALCULADO (cookie en el telefono)
# ===========================================================================
#
# El seguimiento ya no pregunta de memoria "cuantos dias sin fiebre llevas" ni
# "en que dia de la enfermedad vas": los calcula con el reporte anterior, que
# queda guardado SOLO en el telefono de la persona (cookie `seguimiento`, 21
# dias). Nada de esto se escribe en la base: ver docs/contrato_app.md.
#
# PENDIENTE PARA EL EQUIPO B: redactar el texto de consentimiento sobre esta
# cookie. `aviso` de aqui abajo es provisional y dice lo minimo honesto (que se
# guarda en el telefono y que se puede corregir); falta la redaccion legal, al
# nivel de la linea de consentimiento de BIENVENIDA.
SEGUIMIENTO_COOKIE = {
    "dia": "Vas en el día {dia} de la enfermedad.",
    "fiebre_ayer_si": "En tu reporte de ayer tenías fiebre.",
    "fiebre_ayer_no": "En tu reporte de ayer no tenías fiebre.",
    "dias_sin_fiebre_uno": "Llevas 1 día sin fiebre.",
    "dias_sin_fiebre_varios": "Llevas {n} días seguidos sin fiebre.",
    "aviso": "Esto lo calculamos con tu reporte anterior, guardado solo en este "
             "teléfono. Si algo no cuadra, dinos que el reporte es de otra persona.",
    "activar": "Activar seguimiento diario",
    "activar_ayuda": "Mañana te preguntamos cómo sigues. El día de la enfermedad "
                     "lo contamos nosotros, no tienes que recordarlo.",
    "activado": "Seguimiento activado. Mañana solo te preguntamos cómo sigues.",
    "otra_persona": "Este reporte es de otra persona",
    "otra_persona_ayuda": "Si alguien más de tu casa tiene síntomas y comparten el "
                          "teléfono, toca aquí: su reporte empieza desde cero.",
    "otra_persona_listo": "Listo. El siguiente reporte empieza desde cero.",
    "terminado": "Terminamos el seguimiento. Borramos de este teléfono lo que "
                 "guardábamos para contar tus días.",
    "pregunta_fiebre_ayer": "¿Tuviste fiebre ayer?",
    "pregunta_dias_sin_fiebre": "¿Cuántos días seguidos llevas sin fiebre?",
    "pregunta_dias_sin_fiebre_ayuda": "Pasaron varios días desde tu último reporte, "
                                      "así que esta no la podemos calcular.",
}
