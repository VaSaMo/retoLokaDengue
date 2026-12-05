"""Cookie de seguimiento diario: calcular en vez de preguntar de memoria.

PROBLEMA
    El seguimiento diario necesita tres datos que la persona no puede recordar
    bien: si tuvo fiebre ayer, cuantos dias seguidos lleva sin fiebre y en que
    dia de la enfermedad va. Preguntarlos cada dia produce respuestas
    inventadas, y `dias_sin_fiebre` mal contado impide terminar el seguimiento
    (es el criterio de alta: 48 h sin fiebre).

POR QUE UNA COOKIE Y NO LA BASE
    Un id de seguimiento en `reportes.sqlite` encadenaria los reportes de una
    misma persona. En un municipio pequeno, una cadena de reportes con rango de
    edad y senales reidentifica a alguien. Los reportes siguen sueltos: nada en
    la base los une. Lo que hace la cadena es el telefono de la persona, que ya
    sabe quien es.

QUE GUARDA
    Fecha del ultimo reporte, si ese dia hubo fiebre, los dias sin fiebre y el
    dia de enfermedad; y `previo`, los mismos cuatro campos del dia anterior.
    `previo` existe para un caso concreto: dos reportes el mismo dia. Sin el,
    el segundo reporte del dia sumaria un dia de enfermedad que no paso.

POR QUE NO VA FIRMADA
    Alterarla solo cambia la orientacion de quien la altera. No da acceso a
    nada ni afecta a otra persona. Firmarla agregaria una llave que mantener
    sin ganar nada. Lo que SI se hace es validarla al leerla: si no cuadra, se
    ignora y se pregunta como hoy. Datos invalidos no pueden llegar a las
    reglas clinicas.

Ninguno de estos campos se escribe en la base. Ver docs/contrato_app.md.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from urllib.parse import quote, unquote

from reglas.textos_formulario import SEGUIMIENTO_COOKIE

NOMBRE = "seguimiento"

# 21 dias: el dengue dura mucho menos. Es margen, no expectativa de uso.
DIAS_VIGENCIA = 21
MAX_AGE = DIAS_VIGENCIA * 24 * 60 * 60

# Tope del dia de enfermedad. Lo valida `datos/reportes.py` al guardar, asi que
# una suma que lo pase no puede llegar a la base.
DIA_MAXIMO = 14


@dataclass(frozen=True)
class Dia:
    """Un dia de seguimiento ya reportado."""

    fecha: date
    fiebre: bool
    dias_sin_fiebre: int
    dia_enfermedad: int

    def como_dict(self) -> dict:
        return {
            "fecha": self.fecha.isoformat(),
            "fiebre": self.fiebre,
            "dias_sin_fiebre": self.dias_sin_fiebre,
            "dia_enfermedad": self.dia_enfermedad,
        }


@dataclass(frozen=True)
class Estado:
    """Lo que trae la cookie: el ultimo reporte y el de antes."""

    ultimo: Dia
    previo: Dia | None = None

    def como_dict(self) -> dict:
        datos = self.ultimo.como_dict()
        datos["previo"] = self.previo.como_dict() if self.previo else None
        return datos


@dataclass(frozen=True)
class Deduccion:
    """Que se pudo calcular y que hay que seguir preguntando.

    `activo` False es el caso de siempre: sin cookie valida se pregunta todo,
    igual que antes de que esta cookie existiera.
    """

    activo: bool = False
    dias_desde_ultimo: int | None = None
    dia_enfermedad: int | None = None
    # continuo: el reporte de referencia es exactamente el dia anterior, asi
    # que `fiebre_ayer` y `dias_sin_fiebre` se pueden calcular. Con un hueco de
    # dos dias o mas no se puede: hay que preguntar.
    continuo: bool = False
    fiebre_ayer: bool | None = None
    dias_sin_fiebre_previos: int | None = None

    def dias_sin_fiebre(self, fiebre_hoy: bool) -> int | None:
        """Dias seguidos sin fiebre contando el de hoy."""
        if not self.continuo or self.dias_sin_fiebre_previos is None:
            return None
        if fiebre_hoy:
            return 0
        return self.dias_sin_fiebre_previos + 1

    @property
    def campos_deducidos(self) -> tuple[str, ...]:
        campos = []
        if self.dia_enfermedad is not None:
            campos.append("dia_enfermedad")
        if self.continuo:
            campos += ["fiebre_ayer", "dias_sin_fiebre"]
        return tuple(campos)

    @property
    def pregunta_fiebre_ayer(self) -> bool:
        return not self.continuo

    @property
    def hubo_hueco(self) -> bool:
        """Pasaron dos dias o mas sin reportar: por eso hay que preguntar."""
        return (self.dias_desde_ultimo or 0) >= 2

    @property
    def lineas(self) -> list[str]:
        """Lo deducido, en palabras, para que la persona note si no cuadra.

        Mostrar el calculo no es decoracion: es la unica forma de que alguien
        se de cuenta de que vamos contando mal su enfermedad.
        """
        if not self.activo:
            return []
        lineas = []
        if self.dia_enfermedad is not None:
            lineas.append(SEGUIMIENTO_COOKIE["dia"].format(dia=self.dia_enfermedad))
        if self.continuo and self.fiebre_ayer is not None:
            clave = "fiebre_ayer_si" if self.fiebre_ayer else "fiebre_ayer_no"
            lineas.append(SEGUIMIENTO_COOKIE[clave])
        if lineas:
            lineas.append(SEGUIMIENTO_COOKIE["aviso"])
        return lineas

    def como_dict(self) -> dict:
        return {
            "activo": self.activo,
            "dia_enfermedad": self.dia_enfermedad,
            "continuo": self.continuo,
            "hubo_hueco": self.hubo_hueco,
            "fiebre_ayer": self.fiebre_ayer,
            "deducidos": list(self.campos_deducidos),
            "pregunta_fiebre_ayer": self.pregunta_fiebre_ayer,
            "lineas": self.lineas,
        }


SIN_SEGUIMIENTO = Deduccion()


# ---------------------------------------------------------------------------
# Lectura y validacion
# ---------------------------------------------------------------------------

def _entero(valor, minimo: int, maximo: int) -> int | None:
    # bool es int en Python: True pasaria como 1 sin este filtro.
    if isinstance(valor, bool) or not isinstance(valor, int):
        return None
    return valor if minimo <= valor <= maximo else None


def _dia(bruto, hoy: date) -> Dia | None:
    """Valida un dia de la cookie. Cualquier cosa rara -> None."""
    if not isinstance(bruto, dict):
        return None
    try:
        fecha = date.fromisoformat(str(bruto.get("fecha")))
    except (TypeError, ValueError):
        return None
    # Fecha futura: reloj cambiado o cookie manipulada. Mas dias de los que
    # dura la cookie: vencida.
    atras = (hoy - fecha).days
    if atras < 0 or atras > DIAS_VIGENCIA:
        return None
    if not isinstance(bruto.get("fiebre"), bool):
        return None
    dias_sin_fiebre = _entero(bruto.get("dias_sin_fiebre"), 0, DIA_MAXIMO)
    dia_enfermedad = _entero(bruto.get("dia_enfermedad"), 1, DIA_MAXIMO)
    if dias_sin_fiebre is None or dia_enfermedad is None:
        return None
    return Dia(fecha, bruto["fiebre"], dias_sin_fiebre, dia_enfermedad)


def leer(valor: str | None, hoy: date | None = None) -> Estado | None:
    """Cookie -> Estado. Devuelve None si falta o no es valida."""
    if not valor:
        return None
    hoy = hoy or date.today()
    try:
        bruto = json.loads(unquote(valor))
    except (ValueError, TypeError):
        return None
    ultimo = _dia(bruto, hoy)
    if ultimo is None:
        return None
    previo = _dia(bruto.get("previo"), hoy)
    # `previo` tiene que ser anterior al ultimo reporte. Si no, no sirve para
    # lo unico que hace: recalcular el segundo reporte del mismo dia.
    if previo is not None and previo.fecha >= ultimo.fecha:
        previo = None
    return Estado(ultimo, previo)


def valor_cookie(estado: Estado) -> str:
    """Estado -> texto de la cookie. Tambien lo usan las pruebas."""
    return quote(json.dumps(estado.como_dict(), separators=(",", ":")))


# ---------------------------------------------------------------------------
# Deduccion
# ---------------------------------------------------------------------------

def deducir(estado: Estado | None, hoy: date | None = None) -> Deduccion:
    """Que se puede calcular hoy a partir del ultimo reporte.

    - d == 1 (lo normal): el dia anterior es la referencia y se puede todo.
    - d == 0 (segundo reporte el mismo dia): se recalcula desde `previo`, para
      no sumar un dia de enfermedad que no paso.
    - d >= 2: solo el dia de enfermedad. `fiebre_ayer` y `dias_sin_fiebre` se
      preguntan: suponerlos seria inventar dias que nadie reporto.
    """
    if estado is None:
        return SIN_SEGUIMIENTO
    hoy = hoy or date.today()
    d = (hoy - estado.ultimo.fecha).days

    if d == 0:
        if estado.previo is None:
            # Reporto hoy y vuelve hoy, pero no hay dia anterior guardado: el
            # dia de enfermedad es el mismo de hace un rato, nada mas.
            return Deduccion(
                activo=True,
                dias_desde_ultimo=0,
                dia_enfermedad=estado.ultimo.dia_enfermedad,
            )
        base = estado.previo
    else:
        base = estado.ultimo

    salto = (hoy - base.fecha).days
    continuo = salto == 1
    return Deduccion(
        activo=True,
        dias_desde_ultimo=d,
        dia_enfermedad=min(base.dia_enfermedad + salto, DIA_MAXIMO),
        continuo=continuo,
        fiebre_ayer=base.fiebre if continuo else None,
        dias_sin_fiebre_previos=base.dias_sin_fiebre if continuo else None,
    )


# ---------------------------------------------------------------------------
# Escritura y borrado
# ---------------------------------------------------------------------------

def siguiente_estado(
    estado: Estado | None,
    hoy: date,
    fiebre_hoy: bool,
    dias_sin_fiebre: int,
    dia_enfermedad: int,
) -> Estado | None:
    """Estado nuevo con lo de hoy. None si el dia de enfermedad no sirve."""
    dia = _entero(int(dia_enfermedad), 1, DIA_MAXIMO) if dia_enfermedad is not None else None
    if dia is None:
        return None
    hoy_dia = Dia(
        fecha=hoy,
        fiebre=bool(fiebre_hoy),
        dias_sin_fiebre=max(0, min(int(dias_sin_fiebre or 0), DIA_MAXIMO)),
        dia_enfermedad=dia,
    )
    if estado is None:
        previo = None
    elif estado.ultimo.fecha == hoy:
        # Segundo reporte del mismo dia: `previo` sigue siendo el dia anterior,
        # no el reporte de hace un rato. Si no, manana sumariamos de mas.
        previo = estado.previo
    else:
        previo = estado.ultimo
    return Estado(hoy_dia, previo)


def guardar(respuesta, estado: Estado) -> None:
    """Escribe la cookie en la respuesta. httponly: el JavaScript no la lee."""
    respuesta.set_cookie(
        NOMBRE,
        valor_cookie(estado),
        max_age=MAX_AGE,
        httponly=True,
        samesite="strict",
        path="/",
    )


def borrar(respuesta) -> None:
    respuesta.delete_cookie(NOMBRE, path="/", httponly=True, samesite="strict")
