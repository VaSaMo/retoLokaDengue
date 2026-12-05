"""Pruebas de los dos backends de almacenamiento.

Supabase se prueba con httpx interceptado: no hay red ni credenciales en CI.
Lo que se verifica no es que Supabase funcione, sino que la app le hable como
la migracion espera, y sobre todo **que nunca pida filas**: los contadores van
por RPC porque RLS solo permite insertar.
"""

from __future__ import annotations

import httpx
import pytest

from datos import almacen as mod
from datos import reportes
from datos.almacen import (
    AlmacenSQLite,
    AlmacenSupabase,
    ErrorAlmacen,
    crear_almacen,
    reiniciar_almacen,
)

FILA = {
    "id_reporte": "0ca1d1f6-0000-4000-8000-000000000001",
    "cod_dane_municipio": "05001",
    "rango_edad": "15-44",
    "dia_enfermedad": 3,
    "senales": "fiebre_hoy,sx_cefalea",
    "fecha_reporte": "2026-12-05",
    "tipo_reporte": "inicial",
    "recomendacion": "casa",
    "fase": "febril",
    "version_reglas": "0.1.0",
}


@pytest.fixture(autouse=True)
def entorno_limpio(monkeypatch):
    for clave in ("SUPABASE_URL", "SUPABASE_ANON_KEY", "SUPABASE_KEY"):
        monkeypatch.delenv(clave, raising=False)
    reiniciar_almacen()
    yield
    reiniciar_almacen()


# --- Eleccion de backend -----------------------------------------------------

def test_sin_variables_usa_sqlite():
    """Nadie necesita credenciales de Supabase para correr pytest."""
    assert crear_almacen().nombre == "sqlite"


def test_con_variables_usa_supabase(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://proyecto.supabase.co")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "clave-de-prueba")
    assert crear_almacen().nombre == "supabase"


def test_url_sin_clave_no_alcanza(monkeypatch):
    """Media configuracion es peor que ninguna: se cae a SQLite, no a medias."""
    monkeypatch.setenv("SUPABASE_URL", "https://proyecto.supabase.co")
    assert crear_almacen().nombre == "sqlite"


def test_acepta_supabase_key_como_alias(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://proyecto.supabase.co")
    monkeypatch.setenv("SUPABASE_KEY", "clave-de-prueba")
    assert crear_almacen().nombre == "supabase"


# --- SQLite ------------------------------------------------------------------

def test_sqlite_guarda_y_cuenta(tmp_path):
    a = AlmacenSQLite(tmp_path / "x.sqlite")
    a.guardar(FILA)
    assert a.contar_todos() == 1
    assert a.contar_municipio("05001", "2026-12-01") == 1
    assert a.contar_municipio("05001", "2026-12-31") == 0
    assert a.contar_municipio("76001", "2026-12-01") == 0


# --- Supabase (httpx interceptado) -------------------------------------------

class Respuesta:
    def __init__(self, codigo=201, datos=None):
        self.status_code = codigo
        self._datos = datos

    def json(self):
        return self._datos


@pytest.fixture
def espia(monkeypatch):
    llamadas = []

    def falso_request(metodo, url, **kwargs):
        llamadas.append({"metodo": metodo, "url": url, **kwargs})
        if url.endswith("/rpc/contar_reportes_total"):
            return Respuesta(200, 7)
        if url.endswith("/rpc/contar_reportes_municipio"):
            return Respuesta(200, 3)
        return Respuesta(201)

    monkeypatch.setattr(httpx, "request", falso_request)
    return llamadas


@pytest.fixture
def supa():
    return AlmacenSupabase("https://proyecto.supabase.co/", "clave-de-prueba")


def test_supabase_inserta_en_la_tabla(supa, espia):
    supa.guardar(FILA)
    llamada = espia[0]
    assert llamada["metodo"] == "POST"
    assert llamada["url"] == "https://proyecto.supabase.co/rest/v1/reportes"
    assert llamada["json"] == FILA


def test_supabase_no_pide_que_le_devuelvan_la_fila(supa, espia):
    """Prefer: return=minimal. Menos datos de vuelta, menos que filtrar."""
    supa.guardar(FILA)
    assert espia[0]["headers"]["Prefer"] == "return=minimal"


def test_supabase_manda_la_clave_en_las_dos_cabeceras(supa, espia):
    supa.guardar(FILA)
    cab = espia[0]["headers"]
    assert cab["apikey"] == "clave-de-prueba"
    assert cab["Authorization"] == "Bearer clave-de-prueba"


def test_supabase_tiene_tiempo_limite(supa, espia):
    """Sin limite, una caida de Supabase cuelga la funcion serverless."""
    supa.guardar(FILA)
    assert espia[0]["timeout"] == mod.TIEMPO_LIMITE_S


def test_contadores_van_por_rpc_nunca_por_select(supa, espia):
    """RLS solo permite insertar: leer filas es imposible y no se intenta."""
    supa.contar_todos()
    supa.contar_municipio("05001", "2026-12-01")
    urls = [ll["url"] for ll in espia]
    assert all("/rpc/" in u for u in urls)
    assert not any("select" in u for u in urls)


def test_contar_municipio_pasa_los_parametros_de_la_funcion(supa, espia):
    assert supa.contar_municipio("05001", "2026-12-01") == 3
    assert espia[0]["json"] == {"p_cod_dane": "05001", "p_desde": "2026-12-01"}


def test_contar_todos_devuelve_entero(supa, espia):
    assert supa.contar_todos() == 7


@pytest.mark.parametrize("codigo", [400, 401, 403, 500])
def test_error_http_se_convierte_en_error_almacen(supa, monkeypatch, codigo):
    monkeypatch.setattr(httpx, "request", lambda *a, **k: Respuesta(codigo))
    with pytest.raises(ErrorAlmacen):
        supa.guardar(FILA)


def test_caida_de_red_se_convierte_en_error_almacen(supa, monkeypatch):
    def cae(*a, **k):
        raise httpx.ConnectTimeout("sin ruta")

    monkeypatch.setattr(httpx, "request", cae)
    with pytest.raises(ErrorAlmacen):
        supa.guardar(FILA)


def test_el_error_no_filtra_el_cuerpo_de_postgrest(supa, monkeypatch):
    """El cuerpo puede nombrar columnas; al usuario solo le llega el codigo."""
    monkeypatch.setattr(
        httpx, "request",
        lambda *a, **k: Respuesta(400, {"message": 'column "telefono" does not exist'}),
    )
    with pytest.raises(ErrorAlmacen) as exc:
        supa.guardar(FILA)
    assert "telefono" not in str(exc.value)


# --- Integracion con reportes.py ---------------------------------------------

def test_guardar_reporte_propaga_el_fallo_de_almacen(monkeypatch):
    """Perder un reporte no es lo mismo que recibir un dato invalido."""
    class Roto:
        nombre = "roto"
        def guardar(self, fila): raise ErrorAlmacen("caido")
        def contar_todos(self): raise ErrorAlmacen("caido")
        def contar_municipio(self, c, d): raise ErrorAlmacen("caido")

    monkeypatch.setattr(reportes, "almacen", lambda: Roto())
    with pytest.raises(ErrorAlmacen):
        reportes.guardar_reporte(
            rango_edad="15-44", senales=["fiebre_hoy"],
            recomendacion="casa", version_reglas="0.1.0",
        )


def test_contador_de_municipio_no_tumba_la_pagina(monkeypatch):
    """Un contador de contexto que falla vale 0, no un error 500."""
    class Roto:
        nombre = "roto"
        def guardar(self, fila): raise ErrorAlmacen("caido")
        def contar_todos(self): raise ErrorAlmacen("caido")
        def contar_municipio(self, c, d): raise ErrorAlmacen("caido")

    monkeypatch.setattr(reportes, "almacen", lambda: Roto())
    assert reportes.contar_reportes_municipio("05001") == 0
