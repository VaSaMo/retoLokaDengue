"""Motor de reglas clinicas.

Las reglas son DATOS (`reglas.yaml`), no codigo. El Equipo B es dueno del yaml;
este modulo solo las evalua.

Invariantes que este modulo garantiza:

1. La regla siempre gana. Este motor no consulta ningun modelo predictivo.
2. Fail-safe: si falta un dato requerido -> URGENCIAS. Desconocido no es seguro.
3. Si alguna regla no tiene fuente citada, el resultado llega con
   `reglas_validadas=False` y por defecto se fuerza URGENCIAS.
4. Sin `eval()`: los operadores son un conjunto cerrado. Un yaml hostil no
   ejecuta codigo.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

RUTA_REGLAS_POR_DEFECTO = Path(__file__).with_name("reglas.yaml")

URGENCIAS = "URGENCIAS"
VIGILANCIA = "VIGILANCIA"
CASA = "CASA"

# Orden de severidad. Gana la mas severa entre las reglas disparadas.
SEVERIDAD = {CASA: 0, VIGILANCIA: 1, URGENCIAS: 2}

MARCA_PENDIENTE = "PENDIENTE_B"


class ReglasInvalidas(Exception):
    """El yaml no cumple la forma esperada."""


@dataclass
class Resultado:
    salida: str
    motivos: list[str] = field(default_factory=list)
    reglas_disparadas: list[str] = field(default_factory=list)
    campos_faltantes: list[str] = field(default_factory=list)
    reglas_validadas: bool = False
    version_reglas: str = "desconocida"

    @property
    def es_urgencia(self) -> bool:
        return self.salida == URGENCIAS


# --- Operadores -------------------------------------------------------------
# Conjunto cerrado a proposito. Agregar uno nuevo es un cambio de codigo
# revisable, no una linea de yaml.

def _es_verdadero(valor: Any, _esperado: Any) -> bool:
    return valor is True


def _es_falso(valor: Any, _esperado: Any) -> bool:
    return valor is False


def _mayor_o_igual(valor: Any, esperado: Any) -> bool:
    return valor >= esperado


def _menor_o_igual(valor: Any, esperado: Any) -> bool:
    return valor <= esperado


def _igual(valor: Any, esperado: Any) -> bool:
    return valor == esperado


def _en(valor: Any, esperado: Any) -> bool:
    return valor in esperado


def _contiene(valor: Any, esperado: Any) -> bool:
    try:
        return esperado in valor
    except TypeError:
        return False


OPERADORES = {
    "es_verdadero": _es_verdadero,
    "es_falso": _es_falso,
    "mayor_o_igual": _mayor_o_igual,
    "menor_o_igual": _menor_o_igual,
    "igual": _igual,
    "en": _en,
    "contiene": _contiene,
}


# --- Carga ------------------------------------------------------------------

def cargar_reglas(ruta: Path | str | None = None) -> dict:
    ruta = Path(ruta) if ruta else RUTA_REGLAS_POR_DEFECTO
    if not ruta.exists():
        raise ReglasInvalidas(f"no existe {ruta}")
    with ruta.open(encoding="utf-8") as fh:
        doc = yaml.safe_load(fh) or {}
    _validar_forma(doc)
    return doc


def _validar_forma(doc: dict) -> None:
    if not isinstance(doc, dict):
        raise ReglasInvalidas("el yaml raiz debe ser un mapa")
    reglas = doc.get("reglas")
    if not isinstance(reglas, list) or not reglas:
        raise ReglasInvalidas("'reglas' debe ser una lista no vacia")
    for r in reglas:
        faltan = {"id", "campo", "operador", "salida", "fuente"} - set(r)
        if faltan:
            raise ReglasInvalidas(f"regla {r.get('id', '?')} sin claves {sorted(faltan)}")
        if r["operador"] not in OPERADORES:
            raise ReglasInvalidas(
                f"regla {r['id']}: operador '{r['operador']}' desconocido"
            )
        if r["salida"] not in SEVERIDAD:
            raise ReglasInvalidas(f"regla {r['id']}: salida '{r['salida']}' desconocida")


def reglas_validadas(doc: dict) -> bool:
    """True solo si TODA regla tiene una fuente real citada."""
    for r in doc.get("reglas", []):
        fuente = str(r.get("fuente", "")).strip()
        if not fuente or MARCA_PENDIENTE in fuente:
            return False
    return True


def reglas_sin_fuente(doc: dict) -> list[str]:
    pendientes = []
    for r in doc.get("reglas", []):
        fuente = str(r.get("fuente", "")).strip()
        if not fuente or MARCA_PENDIENTE in fuente:
            pendientes.append(r["id"])
    return pendientes


# --- Evaluacion -------------------------------------------------------------

def evaluar(
    datos: dict,
    doc: dict | None = None,
    permitir_sin_validar: bool = False,
) -> Resultado:
    """Evalua los datos del paciente contra las reglas.

    `permitir_sin_validar=True` deja ver las salidas calculadas aunque las reglas
    no tengan fuente citada. Solo para desarrollo y demo: en ese modo la UI
    DEBE mostrar el banner de reglas sin validar.
    """
    if doc is None:
        doc = cargar_reglas()

    version = str(doc.get("version", "desconocida"))
    validadas = reglas_validadas(doc)

    res = Resultado(
        salida=URGENCIAS,
        reglas_validadas=validadas,
        version_reglas=version,
    )

    # 1. Fail-safe por datos incompletos.
    requeridos = doc.get("campos_requeridos", []) or []
    faltantes = [c for c in requeridos if datos.get(c) is None]
    if faltantes:
        res.campos_faltantes = faltantes
        res.motivos.append(
            "Faltan datos requeridos: " + ", ".join(faltantes)
            + ". Por seguridad se recomienda valoracion presencial."
        )
        return res  # ya es URGENCIAS

    # 2. Disparar reglas.
    salida_calculada = doc.get("salida_por_defecto", URGENCIAS)
    if salida_calculada not in SEVERIDAD:
        raise ReglasInvalidas(f"salida_por_defecto invalida: {salida_calculada}")

    motivos: list[str] = []
    disparadas: list[str] = []
    ausentes: list[str] = []

    for r in doc["reglas"]:
        campo = r["campo"]
        if campo not in datos or datos[campo] is None:
            ausentes.append(campo)
            continue
        op = OPERADORES[r["operador"]]
        try:
            dispara = op(datos[campo], r.get("valor"))
        except TypeError:
            # Tipo incompatible: no se asume que no dispara, se marca ausente.
            ausentes.append(campo)
            continue
        if dispara:
            disparadas.append(r["id"])
            if r.get("mensaje"):
                motivos.append(r["mensaje"])
            if SEVERIDAD[r["salida"]] > SEVERIDAD[salida_calculada]:
                salida_calculada = r["salida"]

    res.reglas_disparadas = disparadas
    res.campos_faltantes = sorted(set(ausentes))
    res.motivos = motivos

    # 3. Gate de validacion clinica.
    if not validadas and not permitir_sin_validar:
        res.salida = URGENCIAS
        res.motivos.insert(
            0,
            "Las reglas clinicas aun no estan validadas contra fuente oficial. "
            "Por seguridad se recomienda valoracion presencial.",
        )
        return res

    res.salida = salida_calculada
    return res


def sintomas_declarados(doc: dict) -> list[str]:
    """Ids de sintomas que aparecen en las reglas.

    El formulario de la app se construye desde aqui, no desde una lista propia.
    Asi el formulario y las reglas no pueden desalinearse: si el Equipo B agrega
    un sintoma al yaml, aparece en la UI sin tocar codigo.
    """
    vistos: list[str] = []
    for r in doc.get("reglas", []):
        if r.get("campo") == "sintomas" and r.get("operador") == "contiene":
            valor = r.get("valor")
            if isinstance(valor, str) and valor not in vistos:
                vistos.append(valor)
    return vistos
