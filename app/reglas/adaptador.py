"""Capa entre el formulario web y las reglas clinicas del Equipo B.

`recomendacion_dengue.py` es PROPIEDAD DEL EQUIPO B. Este archivo no lo modifica:
lo envuelve. Asi B puede actualizar sus reglas sin pelear con la capa web.

Lo que agrega esta capa, y por que:

1. **"Sin responder" no es "no".** `Respuestas` tiene todos los booleanos en
   `False` por defecto, lo cual es correcto para un dataclass pero peligroso
   para un formulario: un campo que el usuario nunca vio llegaria a las reglas
   como "no tengo ese signo de alarma". Aqui se exige respuesta explicita
   (si/no) en las preguntas de alarma, y si falta alguna -> urgencias.

2. **Fase sin dia de enfermedad.** Si hay fiebre pero no se sabe el dia, los
   textos de fase quedan sin sentido. Se exige el dia cuando hay fiebre.

Sin estas dos cosas, un formulario a medio llenar produce "manejo en casa".
"""

from __future__ import annotations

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
from reglas.recomendacion_dengue import (
    AVISO,
    SIGNOS_DE_ALARMA_TEXTO,
    VERSION_REGLAS,
    Respuestas,
    Resultado,
    evaluar as evaluar_reglas,
)

RANGOS_EDAD = ("<1", "1-4", "5-14", "15-44", "45-64", "65+")

EVOLUCIONES = ("mejor", "igual", "peor")

# Preguntas de alarma: requieren si/no explicito. Sin respuesta no se asume "no".
CAMPOS_ALARMA = (
    "sa_dolor_abdominal_intenso",
    "sa_vomito_persistente",
    "sa_sangrado_mucosas",
    "sa_letargo_irritabilidad",
    "sg_dificultad_respirar",
    "sg_piel_fria_palida",
    "sa_mareo_al_ponerse_de_pie",
    "orino_ultimas_6h",
)

# Sintomas opcionales de la etapa 4 (solo alimentan el texto y el modelo).
CAMPOS_SINTOMAS = (
    "sx_cefalea",
    "sx_dolor_retroocular",
    "sx_mialgia",
    "sx_artralgia",
    "sx_exantema",
    "sx_petequias",
    "sx_nauseas_vomito",
)

CAMPOS_CONTEXTO = ("viajo_zona_dengue_14d", "conviviente_con_sintomas")



class FormularioDict:
    """Imita starlette FormData sobre un dict de JSON.

    El flujo de tarjetas manda JSON, no `multipart`. Envolverlo aqui evita
    duplicar `construir_respuestas` para cada transporte.
    """

    def __init__(self, datos: dict):
        self._datos = datos or {}

    def get(self, clave, por_defecto=None):
        valor = self._datos.get(clave, por_defecto)
        if isinstance(valor, bool):
            return "si" if valor else "no"
        if valor is None:
            return por_defecto
        if isinstance(valor, (list, tuple)):
            return por_defecto
        return str(valor)

    def getlist(self, clave):
        valor = self._datos.get(clave)
        if isinstance(valor, (list, tuple)):
            return [str(v) for v in valor]
        return [str(valor)] if valor not in (None, "") else []


# Condiciones de la tarjeta de checklist. Todas pesan igual para las reglas:
# `condicion_riesgo` es un solo booleano en `Respuestas`. Se guarda la lista
# para mostrarla en el resultado, no para decidir.
CONDICIONES_SIN_RIESGO = frozenset({"ninguna", ""})


class DatosIncompletos(Exception):
    def __init__(self, faltantes: list[str]):
        self.faltantes = faltantes
        super().__init__("faltan respuestas: " + ", ".join(faltantes))


def booleano_estricto(valor) -> bool | None:
    """'si'/'no' -> bool. Cualquier otra cosa -> None (sin responder)."""
    if isinstance(valor, bool):
        return valor
    if valor in ("si", "sí", "true", "1"):
        return True
    if valor in ("no", "false", "0"):
        return False
    return None


def entero_o_none(valor) -> int | None:
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


def resultado_datos_incompletos(faltantes: list[str]) -> Resultado:
    """Fail-safe. Dato de alarma sin responder nunca puede terminar en 'casa'."""
    etiquetas = [ETIQUETAS_ALARMA.get(c, c) for c in faltantes]
    return Resultado(
        recomendacion="urgencias",
        titulo="Consulta en un servicio de salud",
        mensaje=[
            "No podemos orientarte con seguridad porque faltan respuestas:",
            *[f"- {e}" for e in etiquetas],
            "Mientras no tengamos esos datos, lo prudente es que te valore "
            "personal de salud.",
            SIGNOS_DE_ALARMA_TEXTO,
        ],
        motivos=faltantes,
    )


def construir_respuestas(formulario, tipo_reporte: str = "inicial") -> Respuestas:
    """Arma `Respuestas` desde el formulario. Lanza DatosIncompletos si falta algo."""
    faltantes: list[str] = []
    valores: dict = {"tipo_reporte": tipo_reporte}

    # --- Etapa 1: alarma. Respuesta explicita obligatoria. ---
    for campo in CAMPOS_ALARMA:
        v = booleano_estricto(formulario.get(campo))
        if v is None:
            faltantes.append(campo)
        else:
            valores[campo] = v

    # Pregunta 2 del cuestionario de B llena tambien tolera_liquidos.
    tolera = booleano_estricto(formulario.get("tolera_liquidos"))
    if tolera is None:
        valores["tolera_liquidos"] = not valores.get("sa_vomito_persistente", False)
    else:
        valores["tolera_liquidos"] = tolera

    # --- Etapa 2: contexto ---
    fiebre_hoy = booleano_estricto(formulario.get("fiebre_hoy"))
    if fiebre_hoy is None:
        faltantes.append("fiebre_hoy")
    else:
        valores["fiebre_hoy"] = fiebre_hoy

    sin_fiebre_nunca = booleano_estricto(formulario.get("sin_fiebre_nunca")) or False
    dia = entero_o_none(formulario.get("dia_enfermedad"))

    if sin_fiebre_nunca:
        valores["dia_enfermedad"] = None
    else:
        if dia is None or not 1 <= dia <= 14:
            # Sin el dia, los textos de fase no tienen sentido.
            faltantes.append("dia_enfermedad")
        else:
            valores["dia_enfermedad"] = min(dia, 7)  # B usa 7 para "7 o mas"

    rango = formulario.get("rango_edad")
    if rango not in RANGOS_EDAD:
        faltantes.append("rango_edad")
    else:
        valores["rango_edad"] = rango

    cod = (formulario.get("cod_dane_municipio") or "").strip()
    valores["cod_dane_municipio"] = cod.zfill(5) if cod else None

    # --- Etapa 3: perfil de riesgo. Opcional: la ausencia no es riesgo. ---
    valores["embarazo"] = booleano_estricto(formulario.get("embarazo"))
    valores["riesgo_social"] = booleano_estricto(formulario.get("riesgo_social")) or False

    # La tarjeta de condiciones manda una lista; el formulario clasico, un si/no.
    condiciones = [
        c for c in (formulario.getlist("condiciones")
                    if hasattr(formulario, "getlist") else [])
        if c not in CONDICIONES_SIN_RIESGO
    ]
    valores["condicion_riesgo"] = bool(condiciones) or bool(
        booleano_estricto(formulario.get("condicion_riesgo"))
    )

    # --- Etapa 4: sintomas, opcionales ---
    marcados = set(formulario.getlist("sintomas")) if hasattr(formulario, "getlist") else set()
    for campo in CAMPOS_SINTOMAS:
        valores[campo] = campo in marcados
    for campo in CAMPOS_CONTEXTO:
        valores[campo] = booleano_estricto(formulario.get(campo)) or False

    # --- Seguimiento ---
    if tipo_reporte == "seguimiento":
        valores["fiebre_ayer"] = booleano_estricto(formulario.get("fiebre_ayer"))
        valores["dias_sin_fiebre"] = entero_o_none(formulario.get("dias_sin_fiebre")) or 0
        evolucion = formulario.get("evolucion")
        if evolucion not in EVOLUCIONES:
            faltantes.append("evolucion")
        else:
            valores["evolucion"] = evolucion

    if faltantes:
        raise DatosIncompletos(faltantes)

    return Respuestas(**valores)


def evaluar_respuestas(respuestas: Respuestas) -> Resultado:
    """Delega en las reglas del Equipo B. Punto unico de entrada."""
    return evaluar_reglas(respuestas)


def evaluar_formulario(formulario, tipo_reporte: str = "inicial") -> Resultado:
    """Atajo: construye y evalua. Devuelve urgencias si faltan respuestas."""
    try:
        respuestas = construir_respuestas(formulario, tipo_reporte)
    except DatosIncompletos as exc:
        return resultado_datos_incompletos(exc.faltantes)
    return evaluar_respuestas(respuestas)


# Semaforo visual. urgencias/vigilancia/casa son del Equipo B; rojo/amarillo/
# verde es como se pinta. El mapeo SOLO puede subir de nivel, nunca bajar
# (contrato, seccion 5): un municipio tranquilo jamas vuelve verde un resultado
# que las reglas dejaron en vigilancia.
NIVEL_BASE = {
    "urgencias": "rojo",
    "vigilancia": "amarillo",
    "casa": "verde",
    "sin_fiebre": "verde",
}

FASES_DE_CUIDADO = ("critica", "cede_fiebre")

MOTIVO_ESCALADO = {
    "fase_critica": "Estás en la fase crítica del dengue (días 3 a 7, o el día "
                    "en que cede la fiebre): es cuando aparecen los signos de alarma.",
    "municipio_alto": "Tu municipio está en riesgo alto de brote en las próximas "
                      "2 semanas, así que conviene consultar antes.",
}


def nivel_visual(resultado, nivel_municipio: str | None = None) -> tuple[str, list[str]]:
    """Color del semaforo y por que subio, si subio.

    Devuelve (nivel, motivos_de_escalado). El nivel nunca baja respecto a
    NIVEL_BASE: solo sube de verde a amarillo.
    """
    nivel = NIVEL_BASE.get(resultado.recomendacion, "amarillo")
    motivos: list[str] = []
    if nivel != "verde":
        return nivel, motivos

    if resultado.recomendacion == "casa" and resultado.fase in FASES_DE_CUIDADO:
        motivos.append(MOTIVO_ESCALADO["fase_critica"])
    if resultado.recomendacion != "sin_fiebre" and nivel_municipio == "alto":
        motivos.append(MOTIVO_ESCALADO["municipio_alto"])

    return ("amarillo" if motivos else "verde"), motivos


__all__ = [
    "ALARMA_INVERTIDA",
    "AVISO",
    "AYUDAS",
    "CAMPOS_ALARMA",
    "CAMPOS_CONTEXTO",
    "CAMPOS_SINTOMAS",
    "ETIQUETAS_ALARMA",
    "ETIQUETAS_CONTEXTO",
    "ETIQUETAS_RIESGO",
    "ETIQUETAS_SINTOMAS",
    "EVOLUCIONES",
    "PREGUNTAS_SUELTAS",
    "RANGOS_EDAD",
    "TITULOS_ETAPAS",
    "VERSION_REGLAS",
    "DatosIncompletos",
    "FormularioDict",
    "NIVEL_BASE",
    "Respuestas",
    "nivel_visual",
    "Resultado",
    "construir_respuestas",
    "evaluar_formulario",
    "evaluar_respuestas",
    "resultado_datos_incompletos",
]
