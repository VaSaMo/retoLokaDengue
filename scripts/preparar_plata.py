"""Arma lakehouse/plata/ desde los parquets versionados en entrega_modelo/.

    python scripts/preparar_plata.py               # verifica hashes y copia
    python scripts/preparar_plata.py --actualizar  # recalcula entrega_modelo/SHA256SUMS

plata/ y oro/ estan en .gitignore (se regeneran), pero entrega_modelo/casos.parquet y clima.parquet
si estan en git: son la plata ya validada. Este paso las copia a plata/ para que
`scripts/construir_oro.py` funcione en un clon limpio, y verifica su SHA-256 contra
entrega_modelo/SHA256SUMS para detectar que alguien las cambio sin avisar.
Si Persona A o B regeneran su archivo, deben correr --actualizar y commitear el resultado.
"""
from __future__ import annotations

import argparse
import hashlib
import shutil
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ENTREGA = RAIZ / "entrega_modelo"
PLATA = RAIZ / "lakehouse/plata"
ARCHIVOS = ("casos.parquet", "clima.parquet")
SUMAS = ENTREGA / "SHA256SUMS"


def sha256(ruta: Path) -> str:
    h = hashlib.sha256()
    with ruta.open("rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def leer_sumas() -> dict[str, str]:
    if not SUMAS.exists():
        return {}
    pares = (linea.split() for linea in SUMAS.read_text().splitlines() if linea.strip())
    return {nombre: huella for huella, nombre in pares}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--actualizar", action="store_true", help="Recalcula SHA256SUMS con los archivos actuales.")
    args = ap.parse_args(argv)

    faltan = [a for a in ARCHIVOS if not (ENTREGA / a).exists()]
    if faltan:
        print(f"[ERROR] faltan en entrega_modelo/: {faltan}")
        return 1

    if args.actualizar:
        SUMAS.write_text("".join(f"{sha256(ENTREGA / a)}  {a}\n" for a in ARCHIVOS))
        print(f"[OK] {SUMAS.relative_to(RAIZ)} actualizado")
        return 0

    esperadas = leer_sumas()
    for a in ARCHIVOS:
        real = sha256(ENTREGA / a)
        if a not in esperadas:
            print(f"[ERROR] {a} no figura en {SUMAS.name}; corre --actualizar y commitea el resultado")
            return 1
        if real != esperadas[a]:
            print(f"[ERROR] {a} cambio: {real[:12]} != {esperadas[a][:12]} (SHA256SUMS). "
                  "Si el cambio es intencional, avisa al grupo, corre --actualizar y commitea.")
            return 1

    PLATA.mkdir(parents=True, exist_ok=True)
    for a in ARCHIVOS:
        shutil.copyfile(ENTREGA / a, PLATA / a)
        print(f"[OK] {a} -> lakehouse/plata/ (sha256 {esperadas[a][:12]})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
