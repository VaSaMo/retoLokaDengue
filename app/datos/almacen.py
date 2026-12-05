"""Donde se guardan los reportes anonimos.

Dos backends con la misma interfaz:

- **SQLite** (por defecto): desarrollo local y pruebas. Cero configuracion.
- **Supabase/Postgres**: produccion. Se activa solo si estan `SUPABASE_URL` y
  `SUPABASE_ANON_KEY` en el entorno.

Por que la eleccion va por variables de entorno y no por un flag: en Vercel el
sistema de archivos de la funcion es efimero y de solo lectura salvo `/tmp`, asi
que SQLite ahi pierde los datos entre invocaciones. Pero obligar a todo el
equipo a tener credenciales de Supabase para correr `pytest` seria peor. Sin
variables, SQLite; con variables, Supabase.

Se habla con Supabase por PostgREST usando httpx, que ya es dependencia. El
cliente oficial `supabase-py` arrastra mas peso del que cabe comodo en la
funcion serverless y no agrega nada que aqui se necesite.

**Privacidad.** La app usa la clave anonima, y la politica RLS de la migracion
solo permite INSERT. Leer filas es imposible con esa clave. Los dos contadores
van por funciones RPC `SECURITY DEFINER` que devuelven un entero y nunca filas:
aunque alguien saque la clave del HTML, no puede listar reportes.
"""

from __future__ import annotations

import os
import sqlite3
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Protocol

RAIZ = Path(__file__).resolve().parents[2]
RUTA_DB_POR_DEFECTO = RAIZ / "reportes.sqlite"  # ignorado por .gitignore

TIEMPO_LIMITE_S = 5.0

COLUMNAS = (
    "id_reporte",
    "cod_dane_municipio",
    "rango_edad",
    "dia_enfermedad",
    "senales",
    "fecha_reporte",
    "tipo_reporte",
    "recomendacion",
    "fase",
    "version_reglas",
)

ESQUEMA_SQLITE = """
CREATE TABLE IF NOT EXISTS reportes (
    id_reporte          TEXT PRIMARY KEY,
    cod_dane_municipio  TEXT,
    rango_edad          TEXT NOT NULL,
    dia_enfermedad      INTEGER,
    senales             TEXT NOT NULL,
    fecha_reporte       TEXT NOT NULL,
    tipo_reporte        TEXT NOT NULL,
    recomendacion       TEXT NOT NULL,
    fase                TEXT,
    version_reglas      TEXT NOT NULL
);
"""


class ErrorAlmacen(RuntimeError):
    """No se pudo guardar o contar. El dato del usuario era valido."""


class Almacen(Protocol):
    nombre: str

    def guardar(self, fila: dict) -> None: ...
    def contar_todos(self) -> int: ...
    def contar_municipio(self, cod_dane: str, desde: str) -> int: ...


# --- SQLite ------------------------------------------------------------------

class AlmacenSQLite:
    nombre = "sqlite"

    def __init__(self, ruta: Path | None = None):
        self._ruta = ruta

    @property
    def ruta(self) -> Path:
        # Se resuelve en cada uso, no en __init__, para que las pruebas puedan
        # redirigir la base a un tmp_path despues de crear el almacen.
        if self._ruta is not None:
            return self._ruta
        from datos import reportes
        return Path(getattr(reportes, "RUTA_DB", RUTA_DB_POR_DEFECTO))

    def _conectar(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.ruta)
        con.execute(ESQUEMA_SQLITE)
        return con

    def guardar(self, fila: dict) -> None:
        marcadores = ", ".join("?" for _ in COLUMNAS)
        with self._conectar() as con:
            con.execute(
                f"INSERT INTO reportes ({', '.join(COLUMNAS)}) VALUES ({marcadores})",
                tuple(fila[c] for c in COLUMNAS),
            )

    def contar_todos(self) -> int:
        with self._conectar() as con:
            return con.execute("SELECT COUNT(*) FROM reportes").fetchone()[0]

    def contar_municipio(self, cod_dane: str, desde: str) -> int:
        with self._conectar() as con:
            fila = con.execute(
                "SELECT COUNT(*) FROM reportes "
                "WHERE cod_dane_municipio = ? AND fecha_reporte >= ?",
                (cod_dane, desde),
            ).fetchone()
        return fila[0] if fila else 0


# --- Supabase ----------------------------------------------------------------

class AlmacenSupabase:
    nombre = "supabase"

    def __init__(self, url: str, clave: str, tabla: str = "reportes"):
        self.url = url.rstrip("/")
        self.clave = clave
        self.tabla = tabla

    def _cabeceras(self, extra: dict | None = None) -> dict:
        cabeceras = {
            "apikey": self.clave,
            "Authorization": f"Bearer {self.clave}",
            "Content-Type": "application/json",
        }
        cabeceras.update(extra or {})
        return cabeceras

    def _pedir(self, metodo: str, ruta: str, cuerpo: dict | None = None,
               cabeceras: dict | None = None):
        import httpx

        try:
            respuesta = httpx.request(
                metodo,
                f"{self.url}/rest/v1{ruta}",
                json=cuerpo,
                headers=self._cabeceras(cabeceras),
                timeout=TIEMPO_LIMITE_S,
            )
        except httpx.HTTPError as exc:
            raise ErrorAlmacen(f"Supabase no respondio: {exc.__class__.__name__}") from exc

        if respuesta.status_code >= 400:
            # El cuerpo de PostgREST puede nombrar columnas; no se propaga al
            # usuario, solo el codigo.
            raise ErrorAlmacen(f"Supabase respondio {respuesta.status_code}")
        return respuesta

    def guardar(self, fila: dict) -> None:
        self._pedir(
            "POST",
            f"/{self.tabla}",
            cuerpo=fila,
            cabeceras={"Prefer": "return=minimal"},
        )

    def contar_todos(self) -> int:
        r = self._pedir("POST", "/rpc/contar_reportes_total", cuerpo={})
        return int(r.json() or 0)

    def contar_municipio(self, cod_dane: str, desde: str) -> int:
        r = self._pedir(
            "POST",
            "/rpc/contar_reportes_municipio",
            cuerpo={"p_cod_dane": cod_dane, "p_desde": desde},
        )
        return int(r.json() or 0)


# --- Eleccion ----------------------------------------------------------------

def _leer_entorno() -> tuple[str | None, str | None]:
    url = os.environ.get("SUPABASE_URL", "").strip()
    clave = (
        os.environ.get("SUPABASE_ANON_KEY")
        or os.environ.get("SUPABASE_KEY")
        or ""
    ).strip()
    return url or None, clave or None


def crear_almacen() -> Almacen:
    url, clave = _leer_entorno()
    if url and clave:
        return AlmacenSupabase(url, clave)
    return AlmacenSQLite()


@lru_cache(maxsize=1)
def _almacen_cacheado() -> Almacen:
    return crear_almacen()


def almacen() -> Almacen:
    """Instancia compartida. `reiniciar_almacen()` la olvida (pruebas)."""
    return _almacen_cacheado()


def reiniciar_almacen() -> None:
    _almacen_cacheado.cache_clear()


def hoy_iso() -> str:
    return date.today().isoformat()
