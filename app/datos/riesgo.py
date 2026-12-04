"""Lectura del riesgo territorial.

La app NO lee el lakehouse y NO corre modelos. Solo consume el JSON que entrega
Persona 5 (ver docs/contrato_predicciones.md). Asi la app no se bloquea si el
lakehouse o el modelo se atrasan, y la demo corre sin red.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
RUTA_REAL = RAIZ / "data" / "predicciones" / "territoriales.json"
RUTA_STUB = RAIZ / "data" / "stub" / "territoriales.json"

NIVELES = ("alto", "medio", "bajo", "sin_datos")
SIN_DATOS = "sin_datos"


@dataclass
class Municipio:
    cod_dane: str
    nombre: str
    nivel: str
    prob_brote: float | None
    casos_esperados: int | None
    intervalo_casos: list[int] | None
    casos_ultima_semana: int | None
    confianza: str | None
    datos_suficientes: bool


@dataclass
class Riesgo:
    municipios: list[Municipio]
    generado_en: str
    version_modelo: str
    anio: int | None
    semana_epi: int | None
    horizonte_semanas: int | None
    es_demo: bool
    aviso_carga: str | None = None

    def por_codigo(self, cod_dane: str) -> Municipio | None:
        for m in self.municipios:
            if m.cod_dane == cod_dane:
                return m
        return None

    @property
    def edad_horas(self) -> float | None:
        try:
            t = datetime.fromisoformat(self.generado_en.replace("Z", "+00:00"))
        except (ValueError, AttributeError):
            return None
        return (datetime.now(timezone.utc) - t).total_seconds() / 3600


def _a_municipio(d: dict) -> Municipio:
    suficientes = bool(d.get("datos_suficientes", False))
    nivel = str(d.get("nivel", SIN_DATOS))

    # Invariante de UI: sin datos suficientes NUNCA se pinta como riesgo bajo.
    # Se fuerza aqui, no en la plantilla, para que ninguna pantalla lo olvide.
    if not suficientes or nivel not in NIVELES:
        nivel = SIN_DATOS

    return Municipio(
        cod_dane=str(d.get("cod_dane_municipio", "")).zfill(5),
        nombre=str(d.get("nombre", "sin nombre")),
        nivel=nivel,
        prob_brote=d.get("prob_brote"),
        casos_esperados=d.get("casos_esperados"),
        intervalo_casos=d.get("intervalo_casos"),
        casos_ultima_semana=d.get("casos_ultima_semana"),
        confianza=d.get("confianza"),
        datos_suficientes=suficientes,
    )


def cargar_riesgo() -> Riesgo:
    """Carga predicciones reales; cae al stub si no existen o no parsean."""
    aviso = None
    ruta = RUTA_REAL
    es_demo = False

    if not ruta.exists():
        ruta, es_demo = RUTA_STUB, True
        aviso = "No hay predicciones del modelo todavia."

    try:
        doc = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        doc = json.loads(RUTA_STUB.read_text(encoding="utf-8"))
        es_demo = True
        aviso = f"El archivo de predicciones no se pudo leer ({exc.__class__.__name__})."

    orden = {"alto": 0, "medio": 1, "bajo": 2, SIN_DATOS: 3}
    municipios = sorted(
        (_a_municipio(m) for m in doc.get("municipios", [])),
        key=lambda m: (orden[m.nivel], m.nombre),
    )

    return Riesgo(
        municipios=municipios,
        generado_en=str(doc.get("generado_en", "")),
        version_modelo=str(doc.get("version_modelo", "desconocida")),
        anio=doc.get("anio"),
        semana_epi=doc.get("semana_epi"),
        horizonte_semanas=doc.get("horizonte_semanas"),
        es_demo=es_demo,
        aviso_carga=aviso,
    )
