"""Reproduce de punta a punta: entrega_modelo/ -> plata -> oro -> pruebas -> predicciones.

    python scripts/reproducir.py                # todo (el modelo tarda varios minutos)
    python scripts/reproducir.py --sin-modelo   # solo datos: plata, contrato, oro y pruebas de la oro

Usa SIEMPRE la oro como fuente (nunca cae en silencio a casos.parquet) y escribe en
build/reproduccion/ sin tocar data/predicciones/ ni modelo/metricas_evaluacion.json.
Al final compara con el JSON versionado y dice cuantos municipios difieren.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ORO = RAIZ / "lakehouse/oro/dengue_municipio_semana.parquet"
SALIDA = RAIZ / "build/reproduccion"
VERSIONADO = RAIZ / "data/predicciones/territoriales.json"


def paso(titulo: str, *cmd: str) -> None:
    print(f"\n== {titulo}\n$ {' '.join(cmd)}", flush=True)
    r = subprocess.run(cmd, cwd=RAIZ)
    if r.returncode != 0:
        sys.exit(f"[ERROR] fallo el paso: {titulo}")


def comparar(nuevo: Path, versionado: Path) -> None:
    if not versionado.exists():
        print("[--] no hay JSON versionado para comparar")
        return
    a, b = json.loads(nuevo.read_text()), json.loads(versionado.read_text())
    ia = {m["cod_dane_municipio"]: m for m in a["municipios"]}
    ib = {m["cod_dane_municipio"]: m for m in b["municipios"]}
    clave = lambda m: (m["prob_brote"], m["nivel"], m["casos_esperados"], m["intervalo_casos"])
    dif = [k for k in ia if k in ib and clave(ia[k]) != clave(ib[k])]
    niv = [k for k in ia if k in ib and ia[k]["nivel"] != ib[k]["nivel"]]
    print(f"\n== Comparacion con {versionado.relative_to(RAIZ)}")
    print(f"   fuente reproducida: {a['fuente_datos']} | versionada: {b['fuente_datos']}")
    print(f"   municipios con alguna diferencia: {len(dif)} de {len(ia)} | cambian de nivel: {len(niv)}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sin-modelo", action="store_true")
    args = ap.parse_args(argv)
    py = sys.executable

    paso("1/5 Plata desde entrega_modelo/ (verifica SHA-256)", py, "scripts/preparar_plata.py")
    paso("2/5 Contrato de datos", py, "scripts/validar_contrato.py")
    paso("3/5 Tabla oro", py, "scripts/construir_oro.py")
    paso("4/5 Pruebas de la oro", py, "-m", "pytest", "tests/test_oro.py")
    if args.sin_modelo:
        print("\n[OK] datos reproducidos (modelo omitido con --sin-modelo)")
        return 0

    SALIDA.mkdir(parents=True, exist_ok=True)
    salida, metricas = SALIDA / "territoriales.json", SALIDA / "metricas_evaluacion.json"
    paso("5/5 Modelo territorial sobre la oro", py, "-m", "modelo.cli", "--oro", str(ORO),
         "--salida", str(salida), "--metricas", str(metricas))
    comparar(salida, VERSIONADO)
    print(f"\n[OK] reproduccion completa en {SALIDA.relative_to(RAIZ)}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
