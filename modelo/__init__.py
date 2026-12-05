"""Paquete de prediccion territorial de dengue (Persona 5).

Interfaz publica in-process (cero HTTP):
    from modelo import predecir_territorio, version
"""
from __future__ import annotations

from modelo.config import VERSION_MODELO
from modelo.territorial import predecir_territorio


def version() -> str:
    return VERSION_MODELO


__all__ = ["predecir_territorio", "version"]
