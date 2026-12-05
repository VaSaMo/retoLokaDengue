"""Lectura del riesgo territorial.

La app NO lee el lakehouse y NO corre modelos. Solo consume el JSON que entrega
Persona 5 (ver docs/contrato_predicciones.md). Asi la app no se bloquea si el
lakehouse o el modelo se atrasan, y la demo corre sin red.

Dos cosas que esta capa hace a proposito y conviene no "simplificar":

1. **No calcula la semana del pronostico.** El JSON dice cual fue la ultima
   semana observada y cuantas semanas hacia adelante predice. Sumar semanas
   epidemiologicas requiere saber si el anio tuvo 52 o 53, y esa aritmetica es
   del equipo que tiene el calendario epidemiologico, no de la UI. Si el JSON
   trae `anio_objetivo` y `semana_epi_objetivo`, se muestran; si no, se dice
   "N semanas despues de la ultima observada".

2. **Municipio sin datos nunca se pinta como riesgo bajo.** Se fuerza aqui, en
   el modelo de datos, no en la plantilla, para que ninguna pantalla nueva lo
   olvide.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
RUTA_REAL = RAIZ / "data" / "predicciones" / "territoriales.json"
RUTA_STUB = RAIZ / "data" / "stub" / "territoriales.json"

# Maestra de municipios de Persona 5. Opcional: si no esta, la app funciona
# igual pero no puede listar los municipios ausentes del JSON.
RUTA_DIVIPOLA = RAIZ / "modelo" / "divipola_municipios.json"

NIVELES = ("alto", "medio", "bajo", "sin_datos")
SIN_DATOS = "sin_datos"
ORDEN_NIVEL = {"alto": 0, "medio": 1, SIN_DATOS: 2, "bajo": 3}

# Si el JSON lleva mas de esto sin regenerarse, la UI lo dice.
DIAS_PARA_AVISAR = 7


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
    ausente_del_modelo: bool = False

    @property
    def nombre_visible(self) -> str:
        """Algunos codigos llegan sin nombre (el nombre es el codigo)."""
        if not self.nombre or self.nombre == self.cod_dane:
            return f"Municipio {self.cod_dane}"
        return self.nombre

    @property
    def prob_texto(self) -> str:
        """Persona 5 pidio mostrar <1% cuando la probabilidad es 0.0.

        Si el modelo dice que no hay datos suficientes, no se muestra la
        probabilidad aunque venga en el JSON: se forza aqui, en el modelo de
        datos, para que ninguna pantalla nueva pinte un 91% que el propio
        modelo considera poco confiable.
        """
        if self.prob_brote is None or not self.datos_suficientes:
            return "sin estimar"
        if self.prob_brote < 0.01:
            return "<1%"
        return f"{round(self.prob_brote * 100)}%"


@dataclass
class Riesgo:
    municipios: list[Municipio]
    generado_en: str
    version_modelo: str
    fuente_datos: str
    anio: int | None
    semana_epi: int | None
    horizonte_semanas: int | None
    anio_objetivo: int | None
    semana_epi_objetivo: int | None
    es_demo: bool
    aviso_carga: str | None = None
    municipios_ausentes: int = 0

    def por_codigo(self, cod_dane: str) -> Municipio | None:
        for m in self.municipios:
            if m.cod_dane == cod_dane:
                return m
        return None

    def contar(self, nivel: str) -> int:
        return sum(1 for m in self.municipios if m.nivel == nivel)

    @property
    def edad_horas(self) -> float | None:
        try:
            t = datetime.fromisoformat(self.generado_en.replace("Z", "+00:00"))
        except (ValueError, AttributeError):
            return None
        return (datetime.now(timezone.utc) - t).total_seconds() / 3600

    @property
    def esta_viejo(self) -> bool:
        edad = self.edad_horas
        return edad is not None and edad > DIAS_PARA_AVISAR * 24

    @property
    def texto_pronostico(self) -> str:
        """Nunca inventa la semana objetivo: la dice el JSON o no se dice."""
        if self.anio_objetivo and self.semana_epi_objetivo:
            return f"semana {self.semana_epi_objetivo} de {self.anio_objetivo}"
        if self.horizonte_semanas:
            return f"{self.horizonte_semanas} semanas despues de la ultima observada"
        return "horizonte no declarado"

    @property
    def texto_observado(self) -> str:
        if self.anio and self.semana_epi:
            return f"semana {self.semana_epi} de {self.anio}"
        return "sin declarar"


def _a_municipio(d: dict) -> Municipio:
    suficientes = bool(d.get("datos_suficientes", False))
    nivel = str(d.get("nivel") or SIN_DATOS)

    # Invariante: sin datos suficientes NUNCA se pinta como riesgo bajo.
    if not suficientes or nivel not in NIVELES:
        nivel = SIN_DATOS

    return Municipio(
        cod_dane=str(d.get("cod_dane_municipio", "")).zfill(5),
        nombre=str(d.get("nombre") or ""),
        nivel=nivel,
        prob_brote=d.get("prob_brote"),
        casos_esperados=d.get("casos_esperados"),
        intervalo_casos=d.get("intervalo_casos"),
        casos_ultima_semana=d.get("casos_ultima_semana"),
        confianza=d.get("confianza"),
        datos_suficientes=suficientes,
    )


def _cargar_divipola(ruta: Path | None = None) -> dict[str, str]:
    ruta = ruta or RUTA_DIVIPOLA
    try:
        d = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return {str(k).zfill(5): str(v) for k, v in d.items()} if isinstance(d, dict) else {}


# Cache en memoria. Son 1.082 municipios (~330 KB de JSON) y ahora TODAS las
# pantallas necesitan saber si los datos son reales o de demostracion, asi que
# sin esto cada vista del pie de pagina reparsearia el archivo entero. La clave
# incluye la fecha de modificacion: si Persona 5 regenera el JSON, la siguiente
# peticion lo relee sola, sin reiniciar el servidor.
_CACHE: dict[tuple, Riesgo] = {}


def _firma(ruta: Path, ruta_divipola: Path | None) -> tuple:
    def marca(p: Path) -> tuple:
        try:
            est = p.stat()
            return (str(p), est.st_mtime_ns, est.st_size)
        except OSError:
            return (str(p), None, None)

    return (marca(ruta), marca(RUTA_STUB), marca(ruta_divipola or RUTA_DIVIPOLA))


def cargar_riesgo(ruta_divipola: Path | None = None) -> Riesgo:
    """Carga predicciones reales; cae al stub si no existen o no parsean."""
    firma = _firma(RUTA_REAL, ruta_divipola)
    en_cache = _CACHE.get(firma)
    if en_cache is not None:
        return en_cache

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

    municipios = [_a_municipio(m) for m in doc.get("municipios", [])]
    presentes = {m.cod_dane for m in municipios}

    # Municipios de DIVIPOLA que el modelo no cubre: entran en gris, no se omiten.
    # Omitirlos haria creer que el pais entero esta cubierto.
    ausentes = 0
    for cod, nombre in _cargar_divipola(ruta_divipola).items():
        if cod in presentes:
            continue
        ausentes += 1
        municipios.append(
            Municipio(
                cod_dane=cod,
                nombre=nombre,
                nivel=SIN_DATOS,
                prob_brote=None,
                casos_esperados=None,
                intervalo_casos=None,
                casos_ultima_semana=None,
                confianza=None,
                datos_suficientes=False,
                ausente_del_modelo=True,
            )
        )

    municipios.sort(key=lambda m: (ORDEN_NIVEL[m.nivel], m.nombre_visible))

    riesgo = Riesgo(
        municipios=municipios,
        generado_en=str(doc.get("generado_en", "")),
        version_modelo=str(doc.get("version_modelo", "desconocida")),
        fuente_datos=str(doc.get("fuente_datos", "")),
        anio=doc.get("anio"),
        semana_epi=doc.get("semana_epi"),
        horizonte_semanas=doc.get("horizonte_semanas"),
        anio_objetivo=doc.get("anio_objetivo"),
        semana_epi_objetivo=doc.get("semana_epi_objetivo"),
        es_demo=es_demo,
        aviso_carga=aviso,
        municipios_ausentes=ausentes,
    )

    _CACHE.clear()        # una sola entrada: la version vigente del archivo
    _CACHE[firma] = riesgo
    return riesgo


def filtrar(municipios: list[Municipio], nivel: str = "", busqueda: str = "") -> list[Municipio]:
    """Filtrado en el servidor: con 1.100 municipios, mandar todo el HTML al
    celular es media hora de scroll y varios MB."""
    resultado = municipios
    if nivel in NIVELES:
        resultado = [m for m in resultado if m.nivel == nivel]
    elif nivel != "todos":
        # Vista por defecto: lo que exige accion o no se pudo estimar.
        resultado = [m for m in resultado if m.nivel != "bajo"]
    if busqueda:
        q = busqueda.strip().lower()
        resultado = [
            m for m in resultado
            if q in m.nombre_visible.lower() or q in m.cod_dane
        ]
    return resultado
