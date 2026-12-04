"""Catalogo offline DIVIPOLA (cod_dane_municipio -> nombre oficial de municipio)."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

_RUTA_CATALOGO = Path(__file__).resolve().parent / "divipola_municipios.json"


@lru_cache(maxsize=1)
def cargar_catalogo_divipola() -> dict[str, str]:
    if not _RUTA_CATALOGO.exists():
        return {}
    with _RUTA_CATALOGO.open("r", encoding="utf-8") as f:
        return json.load(f)


def nombre_municipio(cod_dane_municipio: str) -> str:
    cod = str(cod_dane_municipio).strip().zfill(5)
    return cargar_catalogo_divipola().get(cod, cod)
