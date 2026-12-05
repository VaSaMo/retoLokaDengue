"""Escritura de reportes de usuario, ya anonimizados.

Se anonimiza AL ESCRIBIR, no despues. Lo que no entra aqui no existe en ninguna
parte, y por lo tanto no se puede filtrar.

Los rangos de edad son los del Equipo B (`adaptador.RANGOS_EDAD`): no son bandas
de 10 anios arbitrarias, son los cortes con sentido clinico (menor de 1 anio,
65 y mas). Una sola definicion en todo el proyecto.

Ver docs/contrato_app.md para el porque de cada campo.
"""

from __future__ import annotations

import uuid
from datetime import date, timedelta
from pathlib import Path

from datos.almacen import ESQUEMA_SQLITE, ErrorAlmacen, almacen
from reglas.adaptador import RANGOS_EDAD

RAIZ = Path(__file__).resolve().parents[2]

# Solo la usa el backend SQLite. En produccion (Supabase) se ignora.
# Las pruebas la redirigen con monkeypatch a un tmp_path.
RUTA_DB = RAIZ / "reportes.sqlite"  # ignorado por .gitignore

# Si alguno de estos llega, se rechaza el reporte completo. No se recorta en
# silencio: un recorte silencioso esconde un bug del formulario.
CAMPOS_PROHIBIDOS = frozenset({
    "nombre", "apellido", "documento", "cedula", "telefono", "celular",
    "correo", "email", "direccion", "barrio", "latitud", "longitud",
    "ip", "user_agent", "observaciones", "comentario", "comentarios",
    "texto", "texto_libre", "notas", "edad", "fecha_nacimiento",
})

RECOMENDACIONES = ("urgencias", "vigilancia", "casa", "sin_fiebre")

ESQUEMA = ESQUEMA_SQLITE


class ReporteInvalido(ValueError):
    """El reporte trae datos personales o campos fuera de contrato."""


def _conectar():
    """Compatibilidad: algunas pruebas inspeccionan la base directamente."""
    import sqlite3

    con = sqlite3.connect(RUTA_DB)
    con.execute(ESQUEMA_SQLITE)
    return con


def guardar_reporte(
    rango_edad: str,
    senales: list[str],
    recomendacion: str,
    version_reglas: str,
    cod_dane_municipio: str | None = None,
    dia_enfermedad: int | None = None,
    tipo_reporte: str = "inicial",
    fase: str | None = None,
    extra: dict | None = None,
) -> str:
    """Guarda un reporte anonimizado. Devuelve el id aleatorio.

    Lanza `ReporteInvalido` si el dato viola el contrato, y `ErrorAlmacen` si el
    dato era valido pero el guardado fallo. Son cosas distintas: la primera es
    un bug del formulario, la segunda una caida de Supabase.
    """

    if extra:
        intrusos = CAMPOS_PROHIBIDOS & {k.lower() for k in extra}
        if intrusos:
            raise ReporteInvalido(
                "campos personales no permitidos: " + ", ".join(sorted(intrusos))
            )

    cod = None
    if cod_dane_municipio:
        cod = str(cod_dane_municipio).zfill(5)
        if len(cod) != 5 or not cod.isdigit():
            raise ReporteInvalido(f"cod_dane_municipio invalido: {cod_dane_municipio!r}")

    if rango_edad not in RANGOS_EDAD:
        raise ReporteInvalido(
            f"rango_edad invalido: {rango_edad!r}. Se usan los rangos del Equipo B, "
            "no la edad exacta."
        )

    if dia_enfermedad is not None:
        if not isinstance(dia_enfermedad, int) or not 1 <= dia_enfermedad <= 14:
            raise ReporteInvalido(f"dia_enfermedad fuera de 1..14: {dia_enfermedad!r}")

    if recomendacion not in RECOMENDACIONES:
        raise ReporteInvalido(f"recomendacion desconocida: {recomendacion!r}")

    if not isinstance(senales, (list, tuple)):
        raise ReporteInvalido("senales debe ser lista de ids cerrados")
    for s in senales:
        if not isinstance(s, str) or " " in s:
            raise ReporteInvalido(
                f"senal {s!r} no es un id cerrado. Texto libre esta prohibido."
            )

    id_reporte = str(uuid.uuid4())

    almacen().guardar({
        "id_reporte": id_reporte,
        "cod_dane_municipio": cod,
        "rango_edad": rango_edad,
        "dia_enfermedad": dia_enfermedad,
        "senales": ",".join(senales),
        "fecha_reporte": date.today().isoformat(),   # dia, no timestamp
        "tipo_reporte": tipo_reporte,
        "recomendacion": recomendacion,
        "fase": fase,
        "version_reglas": version_reglas,
    })
    return id_reporte


def senales_de_respuestas(respuestas) -> list[str]:
    """Ids de los signos y sintomas en True. Entra al lakehouse como senal."""
    from reglas.adaptador import CAMPOS_ALARMA, CAMPOS_CONTEXTO, CAMPOS_SINTOMAS

    senales = []
    for campo in (*CAMPOS_ALARMA, *CAMPOS_SINTOMAS, *CAMPOS_CONTEXTO):
        valor = getattr(respuestas, campo, False)
        # orino_ultimas_6h es senal cuando es False
        if campo == "orino_ultimas_6h":
            if valor is False:
                senales.append("no_orina_6h")
            continue
        if valor:
            senales.append(campo)
    if getattr(respuestas, "tolera_liquidos", True) is False:
        senales.append("no_tolera_liquidos")
    if getattr(respuestas, "fiebre_hoy", False):
        senales.append("fiebre_hoy")
    if getattr(respuestas, "embarazo", None):
        senales.append("embarazo")
    for campo in ("condicion_riesgo", "riesgo_social"):
        if getattr(respuestas, campo, False):
            senales.append(campo)
    return senales


def contar_reportes() -> int:
    return almacen().contar_todos()


def contar_reportes_municipio(cod_dane_municipio: str | None, dias: int = 7) -> int:
    """Reportes ciudadanos anonimos de un municipio en los ultimos N dias.

    Alimenta el contador del panel territorial. Cuenta filas, nunca devuelve
    nada que identifique a una persona.
    """
    if not cod_dane_municipio:
        return 0
    cod = str(cod_dane_municipio).zfill(5)
    desde = (date.today() - timedelta(days=dias)).isoformat()
    try:
        return almacen().contar_municipio(cod, desde)
    except ErrorAlmacen:
        # Un contador de contexto no puede tumbar la pagina territorial.
        return 0


__all__ = [
    "CAMPOS_PROHIBIDOS",
    "ESQUEMA",
    "RECOMENDACIONES",
    "RUTA_DB",
    "ErrorAlmacen",
    "ReporteInvalido",
    "contar_reportes",
    "contar_reportes_municipio",
    "guardar_reporte",
    "senales_de_respuestas",
]
