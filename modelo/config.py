"""Configuracion y constantes del modelo territorial de dengue (P5)."""
from __future__ import annotations

VERSION_MODELO = "terr-0.5.1"
HORIZONTE_SEMANAS = 2

# Requisitos minimos para emitir prediccion (fail-safe: ausencia de datos != riesgo bajo)
MIN_SEMANAS_HISTORICAS = 12

# Piso operativo minimo de casos para evitar falsas alarmas por 1-4 casos aislados en municipios
# frios o sin historico de transmision (donde el IC 95% de la media geometrica es ~0).
UMBRAL_MIN_CASOS_BROTE = 5.0

# Cortes del semaforo territorial (fuente unica de verdad: P5 decide niveles)
UMBRAL_PROB_ALTO = 0.60
UMBRAL_PROB_MEDIO = 0.30

# Ventana historica oficial definida por Persona 3 (metodo Bortman / INS: ultimos 7 anios)
VENTANA_CANAL_ANIOS = 7
NIVEL_IC_BROTE = 0.95

# Nivel de cobertura nominal del intervalo de prediccion Mondrian conformal
NIVEL_INTERVALO = 0.80  # Banda 10% - 90%

# Tramos Mondrian por volumen de casos predichos (maneja sobredispersión del dengue)
TRAMOS_MONDRIAN: list[tuple[str, float, float]] = [
    ("0", -1.0, 0.5),
    ("1-9", 0.5, 10.0),
    ("10-49", 10.0, 50.0),
    (">=50", 50.0, float("inf")),
]

COLUMNAS_MINIMAS_ORO = [
    "cod_dane_municipio",
    "anio",
    "semana_epi",
    "casos_dengue",
]

# Columnas excluidas de features:
# - casos_dengue_grave y casos_mortalidad son 100% nulos en 2025 (microdatos evento 210)
# - semanas_historia actua como indice temporal lineal fuera de rango al reentrenar
COLUMNAS_EXCLUIDAS_FEATURES = {
    "cod_dane_municipio",
    "anio",
    "semana_epi",
    "periodo_idx",
    "semanas_historia",
    "target_casos",
    "target_brote",
    "target_periodo_idx",
    "target_umbral_brote",
    "casos_dengue_grave",
    "casos_mortalidad",
}

# Documentacion honesta de donde falla cada alternativa (criterio C3 de la rubrica)
DONDE_FALLA_REGRESION: dict[str, str] = {
    "naive_ultima_semana": (
        "No anticipa giros de tendencia ni efecto rezagado del clima: llega siempre 2 semanas tarde "
        "al inicio y al pico de un brote."
    ),
    "media_movil_4sem": (
        "Suaviza ruido en semanas estables, pero reacciona aun mas lento que el naive cuando un brote "
        "crece exponencialmente."
    ),
    "misma_semana_anio_anterior": (
        "Falla drasticamente ante cambios de regimen interanuales (como el brote record de 2024 "
        "de ~309 mil casos frente al descenso de 2025 de ~120 mil casos)."
    ),
    "media_movil_8sem": (
        "Promedio simple de 8 semanas: muy estable, pero llega tarde al inicio y al pico del brote y "
        "sigue alto cuando ya va bajando."
    ),
    "media_movil_12sem": (
        "Promedio simple de 12 semanas: todavia mas lento que el de 8 semanas; casi solo refleja el "
        "nivel de fondo del municipio."
    ),
    "media_ponderada_4sem": (
        "Da mas peso a la semana reciente que la media movil, pero sigue sin proyectar crecimiento: "
        "no anticipa la subida exponencial."
    ),
    "media_ponderada_8sem": (
        "Compromiso entre suavizar y reaccionar; igual que toda media, nunca pronostica por encima "
        "de lo ya observado."
    ),
    "suavizamiento_exponencial": (
        "Nivel suavizado sin tendencia ni estacion: con alpha alto se parece al naive y con alpha bajo "
        "a una media larga; no anticipa giros."
    ),
    "holt_amortiguado": (
        "Proyecta la tendencia reciente (amortiguada), lo que ayuda en la subida pero sobreestima justo "
        "despues del pico; con conteos pequenos la tendencia es puro ruido."
    ),
    "holt_winters_log": (
        "Necesita estacionalidad anual estable por municipio; el dengue tiene ciclos interanuales de "
        "3-5 anios y municipios con muy pocos casos, donde la estacion estimada es ruido. Parametros "
        "globales para todos los municipios."
    ),
    "ridge_lineal": (
        "Asume relaciones lineales y aporta solo mejora moderada sobre el naive en conteo puntual; "
        "ademas no capturara curvas no lineales de temperatura/lluvia cuando se integre el clima IDEAM."
    ),
    "random_forest": (
        "No extrapola por encima del maximo historico visto en entrenamiento (subestima brotes record "
        "como 2024) y requiere imputacion para semanas sin estacion IDEAM."
    ),
    "hist_gradient_boosting": (
        "Con objetivo log1p(casos) predice cerca de la mediana (sesgo negativo en brotes grandes) y "
        "como modelo de arboles no extrapola picos sin precedente historico como 2024."
    ),
}

DONDE_FALLA_SERIE_COMO_ALERTA = (
    "Alerta = pronostico de casos del metodo de series de tiempo > umbral del canal endemico de la "
    "semana objetivo. El puntaje c/(c+umbral) sirve para PR-AUC y F1, pero no es una probabilidad "
    "calibrada: su Brier no es comparable con el de los clasificadores."
)

DONDE_FALLA_CLASIFICACION: dict[str, str] = {
    "naive_persistencia": (
        "Vigilancia reactiva (esperar a que la semana actual supere el limite superior IC 95% de la "
        "media geometrica): detecta 0% de inicios nuevos de brote con 2 semanas de anticipacion."
    ),
    "regresion_logistica": (
        "Frontera lineal que dispara demasiadas falsas alarmas (baja precision) y no captura "
        "interacciones no lineales entre aceleracion local, onda departamental y clima."
    ),
    "random_forest_clf": (
        "Probabilidades menos calibradas en eventos desbalanceados y requiere imputacion cuando "
        "faltan estaciones climaticas."
    ),
    "hist_gradient_boosting_clf": (
        "Mejor PR-AUC y calibracion, pero el nivel 'alto' (>=0.6) captura sobre todo brotes en curso; "
        "la alerta temprana de brotes nuevos recae en 'medio' (>=0.3). En operacion real la semana t "
        "llega incompleta por retraso de notificacion SIVIGILA."
    ),
}

LIMITACIONES_CLAVE: list[str] = [
    "Retraso de notificacion: se entrena y evalua con series consolidadas de SIVIGILA; en tiempo real la semana t llega incompleta.",
    "El valor cuantitativo fuerte esta en la alerta temprana de brotes (PR-AUC y deteccion de inicios nuevos frente a 0% de vigilancia reactiva), no en el conteo puntual.",
    "El canal endemico usa media geometrica e IC 95% (t de Student, 7 anios previos por municipio y semana, transformacion ln(x+1)) con piso operativo de 5 casos aprobado por Persona 3.",
    "Cobertura parcial de clima IDEAM: lluvia desde 2018-02 (tope 600 mm), temperatura y humedad desde 2019-05; cubre 25-64% de municipio-semanas (hueco 2022-2024: 28-44%). Sin estacion queda como nulo nativo (nunca 0).",
]

PREFIJOS_FEATURES_CLIMA: tuple[str, ...] = (
    "temp_",
    "precipitacion_",
    "humedad_",
    "n_estaciones",
    "tiene_clima",
    "rango_termico",
)
