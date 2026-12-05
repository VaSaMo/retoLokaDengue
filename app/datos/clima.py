"""Variables climaticas del panel municipal.

SIMULADAS. El contrato con Persona 5 (docs/contrato_predicciones.md) entrega
probabilidad de brote, no las variables que la alimentan. Hasta que el JSON las
traiga, el panel muestra valores derivados del codigo DANE y la semana
epidemiologica.

Dos decisiones:

1. **Deterministas, no aleatorias.** El mismo municipio en la misma semana
   muestra siempre lo mismo. Un panel que cambia al refrescar hace que nadie
   le crea a la demo.
2. **Marcadas como simuladas en la UI, no solo en el codigo.** `ES_SIMULADO`
   viaja hasta la plantilla. Si manana el JSON trae clima real, se lee de ahi
   y esta bandera se apaga en un solo sitio.
"""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import blake2b

ES_SIMULADO = True

FUENTE = "IDEAM (valores simulados para la demostración del prototipo)"


@dataclass
class Clima:
    temp_media: float
    precipitacion: int
    humedad: int
    es_simulado: bool = ES_SIMULADO
    fuente: str = FUENTE


def _semilla(cod_dane: str, semana: int | None) -> list[int]:
    crudo = f"{cod_dane}-{semana or 0}".encode("utf-8")
    return list(blake2b(crudo, digest_size=6).digest())


def clima_municipio(cod_dane: str, semana: int | None = None) -> Clima:
    """Clima plausible y estable para un municipio. No es un dato real."""
    s = _semilla(str(cod_dane).zfill(5), semana)
    return Clima(
        # Rango del Aedes aegypti en Colombia: templado a calido.
        temp_media=round(23.0 + (s[0] / 255) * 10.0, 1),
        precipitacion=int(20 + (s[1] / 255) * 230),
        humedad=int(58 + (s[2] / 255) * 34),
    )


# Contexto nacional 2026 (boletin INS, semana 43). Se muestra como cifra de
# contexto, no como salida del modelo.
NACIONALES = {
    "casos_acumulados": "97.894",
    "casos_detalle": "casos acumulados hasta la semana 43",
    "pct_signos_alarma": "38%",
    "pct_detalle": "de los casos con signos de alarma",
    "territorios": "23 de 37",
    "territorios_detalle": "territorios por encima de lo esperado",
    "fuente": "INS, boletín epidemiológico 2026 (semana 43)",
}
