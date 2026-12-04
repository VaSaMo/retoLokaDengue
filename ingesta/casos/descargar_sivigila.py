"""Descarga SIVIGILA (dengue) de datos.gov.co a la capa BRONCE, sin transformar.

    python ingesta/casos/descargar_sivigila.py

Escribe lakehouse/bronce/sivigila/<AAAA-MM-DD>/<id>.csv y _meta.json.
Solo filtra por evento (DENGUE, DENGUE GRAVE, MORTALIDAD POR DENGUE) para no bajar
los ~700 mil registros de todos los eventos; las columnas llegan tal cual.
"""
from __future__ import annotations

import csv
import io
import json
import sys
import time
from datetime import date
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parents[2]
BASE = "https://www.datos.gov.co/resource/{id}.csv"
DATASETS = {
    "wns8-p38i": "SIVIGILA (INS), 2022-2024",
    "4hyg-wa9d": "Datos de Vigilancia en Salud Publica de Colombia (INS), 2007-2022",
}
FILTRO = "upper(nombre_evento) like '%DENGUE%'"
PAGINA = 50_000


def descargar(dataset_id: str, destino: Path) -> int:
    url = BASE.format(id=dataset_id)
    salida = destino / f"{dataset_id}.csv"
    total, offset, encabezado = 0, 0, None
    with salida.open("w", newline="", encoding="utf-8") as f:
        while True:
            params = {"$where": FILTRO, "$order": ":id", "$limit": PAGINA, "$offset": offset}
            for intento in range(4):
                try:
                    r = requests.get(url, params=params, timeout=120)
                    r.raise_for_status()
                    break
                except requests.RequestException as e:
                    if intento == 3:
                        raise
                    espera = 2 ** (intento + 1)
                    print(f"  reintento en {espera}s ({e})", file=sys.stderr)
                    time.sleep(espera)
            filas = list(csv.reader(io.StringIO(r.content.decode("utf-8"))))
            if len(filas) <= 1:  # solo encabezado o vacio
                break
            if encabezado is None:
                encabezado = filas[0]
                csv.writer(f).writerow(encabezado)
            csv.writer(f).writerows(filas[1:])
            total += len(filas) - 1
            offset += PAGINA
            print(f"  {dataset_id}: {total} filas")
            if len(filas) - 1 < PAGINA:
                break
    return total


def main() -> None:
    hoy = date.today().isoformat()
    destino = RAIZ / "lakehouse/bronce/sivigila" / hoy
    destino.mkdir(parents=True, exist_ok=True)
    meta = {"fecha_descarga": hoy, "filtro": FILTRO, "datasets": {}}
    for did, nombre in DATASETS.items():
        print(f"Descargando {did} ({nombre})")
        n = descargar(did, destino)
        meta["datasets"][did] = {"nombre": nombre, "url": f"https://www.datos.gov.co/resource/{did}.json",
                                 "filas": n}
    (destino / "_meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Listo -> {destino}")


if __name__ == "__main__":
    main()
