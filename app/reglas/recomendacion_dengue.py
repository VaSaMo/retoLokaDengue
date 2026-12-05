"""
Reglas de recomendación y mensajes personalizados para la app de dengue.

Entrada: las respuestas del cuestionario por etapas (docs/campos_clinicos_app.md).
Salida: la recomendación (urgencias / vigilancia / casa / sin_fiebre) y un mensaje
armado según lo que la persona reportó.

Orden de decisión (no negociable, contrato sección 5):
  1. Signos de alarma o de gravedad  -> urgencias (el modelo nunca lo cambia).
  2. Condiciones de riesgo           -> vigilancia (consulta hoy).
  3. Lo demás                        -> casa, con evaluación por personal de salud
                                        cada 24 a 48 horas.
La recomendación solo puede subir de nivel, nunca bajar.

Fuentes (detalle y enlaces en docs/campos_clinicos_app.md):
  MSPS-2026  Minsalud, adopción de directrices OPS 2022 (julio 2026): signos de alarma
             y criterios de hospitalización.
  MSPS-ALG   Minsalud, algoritmo de diagnóstico y tratamiento de dengue: grupos A/B1,
             cuidados en casa, evaluación cada 24-48 h, no AINE, toldillo.
  OPS-2016   OPS, guía de atención 2016: definición de caso, fases.
  OPS-2022   Guía de bolsillo CDC basada en OPS 2022: señales para volver de inmediato.
Lo marcado como "decisión de producto" no viene de las guías.

ESTE CÓDIGO ORIENTA, NO DIAGNOSTICA. Debe revisarlo un profesional de la salud
antes de usarse con personas reales.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from typing import Optional

VERSION_REGLAS = "0.2.0"

AVISO = (
    "Esta app orienta, no diagnostica. Si tienes dudas o te sientes peor, "
    "consulta a un servicio de salud."
)

SIGNOS_DE_ALARMA_TEXTO = (
    "Ve a urgencias de inmediato si aparece cualquiera de estos: dolor de barriga "
    "fuerte que no se quita, vómito repetido o no poder tomar líquidos, sangrado "
    "(encías, nariz, vómito con sangre, heces negras, orina con sangre o sangrado "
    "vaginal fuera de lo normal), mucho sueño o irritabilidad, dificultad para "
    "respirar, piel fría y sudorosa, desmayo al ponerse de pie, o no orinar en 6 horas."
)


# ---------------------------------------------------------------------------
# Entrada
# ---------------------------------------------------------------------------

@dataclass
class Respuestas:
    # Etapa 1: urgencias (preguntas 1 a 6)
    sa_dolor_abdominal_intenso: bool = False
    sa_vomito_persistente: bool = False      # pregunta 2 (también llena tolera_liquidos)
    tolera_liquidos: bool = True
    sa_sangrado_mucosas: bool = False
    sa_letargo_irritabilidad: bool = False
    sg_dificultad_respirar: bool = False      # pregunta 5 agrupa estos tres
    sg_piel_fria_palida: bool = False
    sa_mareo_al_ponerse_de_pie: bool = False
    orino_ultimas_6h: bool = True

    # Etapa 2: contexto (preguntas 7 a 10)
    dia_enfermedad: Optional[int] = None      # None = no ha tenido fiebre; 7 = "7 o más"
    fiebre_hoy: bool = False
    rango_edad: Optional[str] = None          # "<1", "1-4", "5-14", "15-44", "45-64", "65+"
    cod_dane_municipio: Optional[str] = None

    # Etapa 3: perfil de riesgo
    embarazo: Optional[bool] = None           # None = no aplica / no respondió
    condicion_riesgo: bool = False
    riesgo_social: bool = False

    # Etapa 4 (opcional): síntomas para el modelo
    sx_cefalea: bool = False
    sx_dolor_retroocular: bool = False
    sx_mialgia: bool = False
    sx_artralgia: bool = False
    sx_exantema: bool = False
    sx_petequias: bool = False
    sx_nauseas_vomito: bool = False
    viajo_zona_dengue_14d: bool = False
    conviviente_con_sintomas: bool = False

    # Seguimiento diario
    tipo_reporte: str = "inicial"             # "inicial" o "seguimiento"
    fiebre_ayer: Optional[bool] = None        # del reporte anterior
    dias_sin_fiebre: int = 0                  # días seguidos sin fiebre (lo calcula la app)
    evolucion: Optional[str] = None           # "mejor", "igual", "peor"

    # Salida opcional del modelo individual (0 a 1). Solo cambia el texto.
    prob_dengue_modelo: Optional[float] = None


@dataclass
class Resultado:
    recomendacion: str                        # urgencias / vigilancia / casa / sin_fiebre
    titulo: str
    mensaje: list[str] = field(default_factory=list)
    motivos: list[str] = field(default_factory=list)
    fase: Optional[str] = None
    terminar_seguimiento: bool = False
    version_reglas: str = VERSION_REGLAS

    def texto(self) -> str:
        return "\n\n".join([self.titulo, *self.mensaje, AVISO])


# ---------------------------------------------------------------------------
# Textos por signo o condición
# ---------------------------------------------------------------------------

URGENCIA_POR_SIGNO = {
    "sa_dolor_abdominal_intenso": "Dolor de barriga fuerte y continuo: es un signo de alarma del dengue.",
    "sa_vomito_persistente": "Vómito repetido: es un signo de alarma y puede llevar a deshidratación.",
    "tolera_liquidos": "No poder tomar líquidos sin vomitarlos: necesitas hidratación con ayuda médica.",
    "sa_sangrado_mucosas": "Sangrado: es un signo de alarma del dengue.",
    "sa_letargo_irritabilidad": "Mucho sueño, dificultad para despertar o irritabilidad: es un signo de alarma.",
    "sg_dificultad_respirar": "Dificultad para respirar: puede ser un signo de dengue grave.",
    "sg_piel_fria_palida": "Piel fría, pálida o sudorosa: puede ser un signo de choque.",
    "sa_mareo_al_ponerse_de_pie": "Mareo fuerte o desmayo al ponerse de pie: es un signo de alarma.",
    "orino_ultimas_6h": "No haber orinado en 6 horas: puede indicar deshidratación.",
}

# Signos que sugieren dengue grave o choque -> además de ir, llamar a la línea de emergencias.
SIGNOS_GRAVEDAD = {"sg_dificultad_respirar", "sg_piel_fria_palida", "sa_letargo_irritabilidad"}

VIGILANCIA_POR_MOTIVO = {
    "embarazo": "Estás embarazada: las guías de Minsalud consideran el embarazo un motivo para valorar hospitalización.",
    "edad_menor_1": "Es un bebé menor de 1 año: en esta edad el dengue requiere control médico más cercano.",
    "edad_mayor_65": "Tienes más de 65 años: en esta edad el dengue requiere control médico más cercano.",
    "condicion_riesgo": "Tienes una enfermedad crónica o tomas anticoagulantes: esto puede complicar el dengue.",
    "riesgo_social": "Vives solo, lejos o sin transporte: es más difícil llegar a tiempo si aparece un signo de alarma.",
    "evolucion_peor": "Te sientes peor que ayer.",  # decisión de producto
}


# ---------------------------------------------------------------------------
# Reglas
# ---------------------------------------------------------------------------

def signos_urgencia(r: Respuestas) -> list[str]:
    """Signos de alarma o gravedad presentes, en el orden del cuestionario."""
    presentes = []
    for campo in URGENCIA_POR_SIGNO:
        valor = getattr(r, campo)
        # tolera_liquidos y orino_ultimas_6h son alarma cuando son False
        alarma = (not valor) if campo in ("tolera_liquidos", "orino_ultimas_6h") else valor
        if alarma:
            presentes.append(campo)
    return presentes


def motivos_vigilancia(r: Respuestas) -> list[str]:
    motivos = []
    if r.embarazo:
        motivos.append("embarazo")
    if r.rango_edad == "<1":
        motivos.append("edad_menor_1")
    if r.rango_edad == "65+":
        motivos.append("edad_mayor_65")
    if r.condicion_riesgo:
        motivos.append("condicion_riesgo")
    if r.riesgo_social:
        motivos.append("riesgo_social")
    if r.tipo_reporte == "seguimiento" and r.evolucion == "peor":
        motivos.append("evolucion_peor")
    return motivos


def dias_sin_fiebre_efectivos(r: Respuestas) -> int:
    """
    Días seguidos sin fiebre que usan las reglas.
    - Con fiebre hoy: 0, diga lo que diga dias_sin_fiebre.
    - Sin fiebre ayer ni hoy: al menos 2, aunque dias_sin_fiebre llegue menor.
    Protección temporal mientras la app no calcule dias_sin_fiebre con los reportes
    anteriores del mismo seguimiento (hoy lo escribe la persona y puede venir en 0,
    lo que impediría terminar el seguimiento).
    """
    if r.fiebre_hoy:
        return 0
    if r.fiebre_ayer is False:
        return max(r.dias_sin_fiebre, 2)
    return r.dias_sin_fiebre


def fase_enfermedad(r: Respuestas) -> str:
    """
    febril: días 1-2 con fiebre.
    critica: días 3-7, o el día en que cede la fiebre (OPS-2016: los signos de alarma
             aparecen cerca de la caída de la fiebre; fase crítica hacia los días 3 a 7).
    recuperacion: 2 días o más sin fiebre (decisión de producto basada en el criterio
             de alta de MSPS-ALG: 48 h sin fiebre).
    Si hoy hay fiebre no puede ser recuperación, aunque dias_sin_fiebre diga otra
    cosa (llega del formulario y puede venir desactualizado).
    Primer reporte con fiebre antes pero no hoy (no hay fiebre_ayer): cuenta como
    cede_fiebre. Lo más probable es que acabe de ceder, y es cuando aparecen los
    signos de alarma (OPS-2016). Decisión de producto: errar hacia lo prudente.
    """
    if dias_sin_fiebre_efectivos(r) >= 2:
        return "recuperacion"
    if r.fiebre_ayer and not r.fiebre_hoy:
        return "cede_fiebre"
    if r.fiebre_ayer is None and r.dia_enfermedad is not None and not r.fiebre_hoy:
        return "cede_fiebre"
    if r.dia_enfermedad is not None and r.dia_enfermedad >= 3:
        return "critica"
    return "febril"


def es_nino(r: Respuestas) -> bool:
    return r.rango_edad in ("<1", "1-4", "5-14")


def contar_sintomas_caso(r: Respuestas) -> int:
    """Manifestaciones de la definición de caso (OPS-2016); se necesitan 2 o más."""
    grupos = [
        r.sx_nauseas_vomito,
        r.sx_exantema,
        r.sx_cefalea or r.sx_dolor_retroocular,
        r.sx_mialgia or r.sx_artralgia,
        r.sx_petequias,
    ]
    return sum(grupos)


# ---------------------------------------------------------------------------
# Mensajes
# ---------------------------------------------------------------------------

def _mensaje_urgencias(r: Respuestas, signos: list[str]) -> Resultado:
    quien = "Lleva al niño" if es_nino(r) else "Ve"
    mensaje = [f"{quien} a urgencias ahora. Nos dijiste:"]
    # La pregunta de vómito del formulario cubre también "no retener líquidos":
    # si marcó vómito, no repetir el mismo signo con otras palabras.
    a_mostrar = [s for s in signos
                 if not (s == "tolera_liquidos" and "sa_vomito_persistente" in signos)]
    mensaje += [f"- {URGENCIA_POR_SIGNO[s]}" for s in a_mostrar]
    if SIGNOS_GRAVEDAD.intersection(signos):
        mensaje.append(
            "Si no puedes llegar por tus medios o empeora en el camino, llama a la línea de emergencias 123."
        )
    mensaje.append(
        "Mientras llegas: no tomes ibuprofeno, naproxeno, aspirina ni otros antiinflamatorios. "
        "Si puedes, ve acompañado y lleva la lista de lo que has tomado."
    )
    if r.embarazo:
        mensaje.append("Avisa en la entrada que estás embarazada.")
    return Resultado("urgencias", "Ve a urgencias ahora", mensaje, motivos=signos,
                     fase=fase_enfermedad(r))


def _mensaje_sin_fiebre() -> Resultado:
    return Resultado(
        "sin_fiebre",
        "Por ahora no parece dengue",
        [
            "El dengue empieza con fiebre. Sin fiebre, lo que sientes podría tener otra causa.",
            "Si te da fiebre en los próximos días, vuelve a hacer el reporte.",
            SIGNOS_DE_ALARMA_TEXTO,
        ],
    )


def _consejos_por_sintoma(r: Respuestas) -> list[str]:
    consejos = []
    if r.sx_cefalea or r.sx_dolor_retroocular or r.sx_mialgia or r.sx_artralgia:
        dolores = [n for n, v in [("de cabeza", r.sx_cefalea), ("detrás de los ojos", r.sx_dolor_retroocular),
                                  ("muscular", r.sx_mialgia), ("de articulaciones", r.sx_artralgia)] if v]
        consejos.append(
            f"Para el dolor {', '.join(dolores)} y la fiebre puedes usar acetaminofén (paracetamol), "
            "sin pasar de 4 dosis al día y según la dosis del empaque o de tu médico. "
            "No uses ibuprofeno, naproxeno, aspirina ni otros antiinflamatorios: en el dengue aumentan el riesgo de sangrado."
        )
    if r.sx_nauseas_vomito:
        consejos.append(
            "Por las náuseas, toma líquidos en sorbos pequeños y seguidos: suero oral, jugos, sopas, no solo agua. "
            "Si vomitas 3 o más veces en una hora o no logras retener nada, ve a urgencias."
        )
    if r.sx_exantema:
        consejos.append("Las manchas rojas en la piel son frecuentes en el dengue.")
    if r.sx_petequias:
        consejos.append(
            "Vigila los puntitos rojos en la piel. Si además te sangran las encías o la nariz, o ves sangre "
            "en el vómito, la orina o las heces, ve a urgencias."
        )
    return consejos


def _texto_fase(fase: str, r: Respuestas) -> str:
    if fase == "febril":
        cuando = f"Vas en el día {r.dia_enfermedad} de fiebre." if r.dia_enfermedad else "Tienes fiebre."
        return (f"{cuando} En los primeros días lo más importante es "
                "descansar, tomar muchos líquidos y bajar la fiebre con acetaminofén.")
    if fase == "critica":
        return (f"Vas en el día {r.dia_enfermedad}. Entre el día 3 y el 7 es cuando más pueden aparecer "
                "los signos de alarma, así que estos días hay que estar más atento.")
    if fase == "cede_fiebre":
        return ("Hoy ya no tienes fiebre. Aunque parezca que mejoras, el momento en que baja la fiebre es "
                "cuando más pueden aparecer los signos de alarma. Las próximas 48 horas son las de más cuidado.")
    return "Llevas 2 días o más sin fiebre: probablemente estás en la fase de recuperación."


def _texto_modelo(r: Respuestas) -> Optional[str]:
    """Solo informa. Nunca cambia la recomendación."""
    n = contar_sintomas_caso(r)
    if r.prob_dengue_modelo is not None:
        alta = r.prob_dengue_modelo >= 0.5   # umbral de ejemplo, por definir con el equipo C
    elif r.tipo_reporte == "inicial" and n > 0:
        alta = n >= 2
    else:
        return None
    if alta:
        return "Tus síntomas son compatibles con dengue. Solo un servicio de salud puede confirmarlo."
    return ("Tus síntomas no se parecen mucho al dengue; podría ser otra enfermedad. "
            "Igual conviene que te revise un servicio de salud si la fiebre sigue.")


def _prevencion(r: Respuestas) -> Optional[str]:
    if not (r.conviviente_con_sintomas or r.viajo_zona_dengue_14d or r.tipo_reporte == "inicial"):
        return None
    texto = ("Duerme y descansa bajo toldillo mientras tengas fiebre: así evitas que un mosquito te pique "
             "y lleve el virus a otras personas.")
    if r.conviviente_con_sintomas:
        texto += (" Como alguien de tu casa también tiene síntomas, revisen y vacíen los recipientes con agua "
                  "quieta donde se cría el mosquito, y que esa persona también haga su reporte.")
    return texto


def _mensaje_vigilancia(r: Respuestas, motivos: list[str], fase: str) -> Resultado:
    mensaje = ["Consulta hoy en un servicio de salud. No esperes a mañana. Te lo recomendamos porque:"]
    mensaje += [f"- {VIGILANCIA_POR_MOTIVO[m]}" for m in motivos]
    if "riesgo_social" in motivos:
        mensaje.append("Pide a alguien de confianza que te acompañe o te lleve, y ten a mano un número para pedir ayuda.")
    mensaje.append(_texto_fase(fase, r))
    mensaje += _consejos_por_sintoma(r)
    if (t := _texto_modelo(r)):
        mensaje.append(t)
    mensaje.append(SIGNOS_DE_ALARMA_TEXTO)
    return Resultado("vigilancia", "Consulta hoy", mensaje, motivos=motivos, fase=fase)


def _mensaje_casa(r: Respuestas, fase: str) -> Resultado:
    terminar = fase == "recuperacion" and r.evolucion == "mejor"
    if terminar:
        mensaje = [
            "Llevas 2 días o más sin fiebre y te sientes mejor. Terminamos el seguimiento diario.",
            "Si vuelve la fiebre o aparece algún signo de alarma, haz un nuevo reporte.",
        ]
        return Resultado("casa", "Vas mejorando", mensaje, fase=fase, terminar_seguimiento=True)

    mensaje = [
        "Puedes seguir en casa, con una revisión en un servicio de salud cada 24 a 48 horas "
        "para controlar cómo vas (así lo indica el algoritmo de Minsalud).",
        _texto_fase(fase, r),
    ]
    mensaje += _consejos_por_sintoma(r)
    if not r.sx_nauseas_vomito:
        mensaje.append("Toma muchos líquidos: suero oral, jugos, sopas, no solo agua.")
    if (t := _texto_modelo(r)):
        mensaje.append(t)
    if (t := _prevencion(r)):
        mensaje.append(t)
    if r.tipo_reporte == "seguimiento" and r.evolucion == "igual" and fase in ("critica", "cede_fiebre"):
        mensaje.append("Sigues igual en días de cuidado: no dejes pasar más de 48 horas sin una revisión.")
    if es_nino(r):
        orina = "moja menos pañales" if r.rango_edad in ("<1", "1-4") else "orina menos de lo normal"
        mensaje.append(f"En niños, vigila además si juega menos, come o toma muy poco, o {orina}.")
    mensaje.append(SIGNOS_DE_ALARMA_TEXTO)
    mensaje.append("Mañana te preguntaremos de nuevo cómo sigues.")
    titulo = "Hoy es un día de más cuidado" if fase in ("critica", "cede_fiebre") else "Cuidados en casa"
    return Resultado("casa", titulo, mensaje, fase=fase)


# ---------------------------------------------------------------------------
# Función principal
# ---------------------------------------------------------------------------

def evaluar(r: Respuestas) -> Resultado:
    signos = signos_urgencia(r)
    if signos:
        return _mensaje_urgencias(r, signos)

    if r.dia_enfermedad is None and not r.fiebre_hoy and r.tipo_reporte == "inicial":
        return _mensaje_sin_fiebre()

    fase = fase_enfermedad(r)
    motivos = motivos_vigilancia(r)
    if motivos:
        return _mensaje_vigilancia(r, motivos, fase)
    return _mensaje_casa(r, fase)


# ---------------------------------------------------------------------------
# Ejemplos: python recomendacion_dengue.py
# ---------------------------------------------------------------------------

EJEMPLOS = {
    "1. Sangrado y dificultad para respirar": Respuestas(
        sa_sangrado_mucosas=True, sg_dificultad_respirar=True, dia_enfermedad=4, fiebre_hoy=False,
        rango_edad="15-44"),
    "2. Sin fiebre": Respuestas(dia_enfermedad=None, fiebre_hoy=False, rango_edad="15-44"),
    "3. Embarazada, día 2, con dolores": Respuestas(
        dia_enfermedad=2, fiebre_hoy=True, rango_edad="15-44", embarazo=True,
        sx_cefalea=True, sx_mialgia=True),
    "4. Adulto sin riesgo, día 2, dolor y náuseas": Respuestas(
        dia_enfermedad=2, fiebre_hoy=True, rango_edad="15-44",
        sx_cefalea=True, sx_dolor_retroocular=True, sx_nauseas_vomito=True, conviviente_con_sintomas=True),
    "5. Seguimiento: hoy cedió la fiebre (día 5)": Respuestas(
        tipo_reporte="seguimiento", dia_enfermedad=5, fiebre_hoy=False, fiebre_ayer=True,
        rango_edad="5-14", evolucion="igual"),
    "6. Seguimiento: se siente peor": Respuestas(
        tipo_reporte="seguimiento", dia_enfermedad=3, fiebre_hoy=True, fiebre_ayer=True,
        rango_edad="45-64", evolucion="peor"),
    "7. Seguimiento: recuperado": Respuestas(
        tipo_reporte="seguimiento", dia_enfermedad=7, fiebre_hoy=False, fiebre_ayer=False,
        dias_sin_fiebre=2, rango_edad="15-44", evolucion="mejor"),
}


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        # Uso: python recomendacion_dengue.py respuestas.json
        with open(sys.argv[1], encoding="utf-8") as f:
            res = evaluar(Respuestas(**json.load(f)))
        print(json.dumps(asdict(res), ensure_ascii=False, indent=2))
    else:
        for nombre, resp in EJEMPLOS.items():
            res = evaluar(resp)
            print("=" * 70)
            print(f"{nombre}  ->  {res.recomendacion}  (fase: {res.fase})")
            print("-" * 70)
            print(res.texto())
        print("=" * 70)
