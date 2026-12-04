"""Escritura de reportes de usuario, ya anonimizados.

Se anonimiza AL ESCRIBIR, no despues. Lo que no entra aqui no existe en ninguna
parte, y por lo tanto no se puede filtrar.

Ver docs/contrato_app.md para el porque de cada campo.
"""

from __future__ import annotations

import sqlite3
import uuid
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
RUTA_DB = RAIZ / "reportes.sqlite"  # ignorado por .gitignore

# Si alguno de estos llega, se rechaza el reporte completo. No se recorta en
# silencio: un recorte silencioso esconde un bug del formulario.
CAMPOS_PROHIBIDOS = frozenset({
    "nombre", "apellido", "documento", "cedula", "telefono", "celular",
    "correo", "email", "direccion", "barrio", "latitud", "longitud",
    "ip", "user_agent", "observaciones", "comentario", "comentarios",
    "texto", "texto_libre", "notas", "edad",
})

RANGOS_EDAD = (
    "0-9", "10-19", "20-29", "30-39", "40-49",
    "50-59", "60-69", "70-79", "80+",
)

ESQUEMA = """
CREATE TABLE IF NOT EXISTS reportes (
    id_reporte          TEXT PRIMARY KEY,
    cod_dane_municipio  TEXT NOT NULL,
    rango_edad          TEXT NOT NULL,
    dia_enfermedad      INTEGER NOT NULL,
    sintomas            TEXT NOT NULL,
    fecha_reporte       TEXT NOT NULL,
    salida_entregada    TEXT NOT NULL,
    version_reglas      TEXT NOT NULL
);
"""


class ReporteInvalido(ValueError):
    """El reporte trae datos personales o campos fuera de contrato."""


def _conectar() -> sqlite3.Connection:
    con = sqlite3.connect(RUTA_DB)
    con.execute(ESQUEMA)
    return con


def guardar_reporte(
    cod_dane_municipio: str,
    rango_edad: str,
    dia_enfermedad: int,
    sintomas: list[str],
    salida_entregada: str,
    version_reglas: str,
    extra: dict | None = None,
) -> str:
    """Guarda un reporte anonimizado. Devuelve el id aleatorio."""

    if extra:
        intrusos = CAMPOS_PROHIBIDOS & set(k.lower() for k in extra)
        if intrusos:
            raise ReporteInvalido(
                "campos personales no permitidos: " + ", ".join(sorted(intrusos))
            )

    cod = str(cod_dane_municipio).zfill(5)
    if len(cod) != 5 or not cod.isdigit():
        raise ReporteInvalido(f"cod_dane_municipio invalido: {cod_dane_municipio!r}")

    if rango_edad not in RANGOS_EDAD:
        raise ReporteInvalido(
            f"rango_edad invalido: {rango_edad!r}. Se usan bandas, no edad exacta."
        )

    if not isinstance(dia_enfermedad, int) or not 1 <= dia_enfermedad <= 14:
        raise ReporteInvalido(f"dia_enfermedad fuera de 1..14: {dia_enfermedad!r}")

    if not isinstance(sintomas, (list, tuple)):
        raise ReporteInvalido("sintomas debe ser lista de ids cerrados")
    for s in sintomas:
        if not isinstance(s, str) or " " in s:
            raise ReporteInvalido(
                f"sintoma {s!r} no es un id cerrado. Texto libre esta prohibido."
            )

    id_reporte = str(uuid.uuid4())

    with _conectar() as con:
        con.execute(
            "INSERT INTO reportes VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                id_reporte,
                cod,
                rango_edad,
                dia_enfermedad,
                ",".join(sintomas),
                date.today().isoformat(),   # dia, no timestamp
                salida_entregada,
                version_reglas,
            ),
        )
    return id_reporte


def contar_reportes() -> int:
    with _conectar() as con:
        return con.execute("SELECT COUNT(*) FROM reportes").fetchone()[0]
