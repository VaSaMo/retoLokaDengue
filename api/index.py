"""Punto de entrada para Vercel.

El runtime de Python de Vercel busca en este archivo una variable llamada `app`
que sea una aplicacion ASGI, y le enruta las peticiones. No hace falta
adaptador: FastAPI ya es ASGI.

Lo unico que hace este archivo es poner `app/` en sys.path, porque en local la
app se arranca con `uvicorn main:app --app-dir app` y aqui no hay `--app-dir`.
El import tiene que ser identico al de local, si no se repite el fallo de
"pasa en pytest, falla al desplegar".
"""

from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DIRECTORIO_APP = RAIZ / "app"

if str(DIRECTORIO_APP) not in sys.path:
    sys.path.insert(0, str(DIRECTORIO_APP))

from main import app  # noqa: E402  (el sys.path tiene que ir antes)

__all__ = ["app"]
