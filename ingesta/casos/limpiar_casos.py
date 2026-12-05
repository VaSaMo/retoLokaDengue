"""BRONCE -> PLATA de casos: construye lakehouse/plata/casos.parquet (contrato v1).

    python ingesta/casos/limpiar_casos.py [--bronce lakehouse/bronce/sivigila/AAAA-MM-DD]
                                          [--poblacion ruta.parquet]

Pasos: une los dos datasets de SIVIGILA, deduplica el traslape (2022), descarta
"procedencia desconocida" (codigo 0), rellena codigos DANE a 5 digitos, pivota los
tres eventos a columnas y completa el calendario con ceros (municipio x semana).

`--poblacion` es opcional: un parquet con cod_dane_municipio, anio, poblacion.
Sin el, `poblacion` queda nulo (permitido por el contrato).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
from scripts.semana_epi import semanas_en_anio  # noqa: E402

EVENTOS = {
    "DENGUE": "casos_dengue",
    "DENGUE GRAVE": "casos_dengue_grave",
    "MORTALIDAD POR DENGUE": "casos_mortalidad",
}
LLAVE = ["cod_dane_municipio", "anio", "semana_epi"]


def leer_bronce(carpeta: Path) -> pd.DataFrame:
    partes = []
    for ruta in sorted(carpeta.glob("*.csv")):
        df = pd.read_csv(ruta)
        df["_origen"] = ruta.stem
        partes.append(df)
    if not partes:
        raise SystemExit(f"No hay CSV en {carpeta}. Corre descargar_sivigila.py primero.")
    return pd.concat(partes, ignore_index=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bronce", type=Path)
    ap.add_argument("--poblacion", type=Path)
    ap.add_argument("--salida", type=Path, help="parquet de salida (por defecto lakehouse/plata/casos.parquet)")
    args = ap.parse_args()

    carpeta = args.bronce or sorted((RAIZ / "lakehouse/bronce/sivigila").glob("20*"))[-1]
    print(f"Bronce: {carpeta}")
    df = leer_bronce(carpeta)
    n_bruto = len(df)

    # 0) Anios que SIVIGILA abierto aun no trae: se agregan desde los microdatos (evento 210).
    #    Verificado: para 2020-2024 los microdatos agregados por (cod_dpto*1000+cod_mun, ano, semana)
    #    reproducen el agregado oficial con 0 diferencias.
    anios_solo_dengue: list[int] = []
    micro = sorted((RAIZ / "lakehouse/bronce/sivigila_microdatos").glob("20*"))
    if micro:
        ultimo_agregado = int(df.ano.max())
        extra = []
        for ruta in sorted(micro[-1].glob("Datos_*_210.parquet")):
            anio = int(ruta.stem.split("_")[1])
            if anio <= ultimo_agregado:
                continue
            m = pd.read_parquet(ruta, columns=["ANO", "SEMANA", "COD_DPTO_O", "COD_MUN_O"])
            dpto = m.COD_DPTO_O.astype(int)
            g = (pd.DataFrame({"cod_mun_o": dpto * 1000 + m.COD_MUN_O.astype(int),
                               "ano": m.ANO.astype(int), "semana": m.SEMANA.astype(int),
                               "exterior": dpto == 1})
                   .groupby(["cod_mun_o", "ano", "semana", "exterior"]).size().rename("conteo").reset_index())
            g["nombre_evento"] = "DENGUE"
            g["departamento_ocurrencia"] = g.exterior.map({True: "EXTERIOR", False: "COLOMBIA"})
            extra.append(g.drop(columns="exterior"))
            anios_solo_dengue.append(anio)
            print(f"Microdatos {anio}: {int(g.conteo.sum())} casos de dengue agregados (sin dengue grave ni mortalidad)")
        if extra:
            df = pd.concat([df] + extra, ignore_index=True)

    # 1) Traslape entre datasets: mismo (municipio, anio, semana, evento) -> debe traer el mismo conteo.
    k = ["cod_mun_o", "ano", "semana", "nombre_evento"]
    dif = df.groupby(k).conteo.nunique()
    if (dif > 1).any():
        raise SystemExit(f"Los datasets difieren en {int((dif > 1).sum())} llaves; revisar antes de seguir.")
    df = df.drop_duplicates(k)
    print(f"Filas: {n_bruto} -> {len(df)} tras quitar el traslape entre datasets")

    # 2) Procedencia desconocida (cod 0): no se puede asignar a un municipio.
    desconocidos = df[df.cod_mun_o == 0]
    print(f"Descartados por procedencia desconocida: {int(desconocidos.conteo.sum())} casos "
          f"({int(desconocidos.conteo.sum() / df.conteo.sum() * 1000) / 10}% del total)")
    df = df[df.cod_mun_o != 0].copy()

    # 2b) Casos importados: "EXTERIOR" (codigos 1xxx = paises, no municipios colombianos).
    exterior = df[df.departamento_ocurrencia.str.upper() == "EXTERIOR"]
    print(f"Descartados por EXTERIOR (casos de otros paises): {int(exterior.conteo.sum())} casos")
    df = df[df.departamento_ocurrencia.str.upper() != "EXTERIOR"].copy()

    # 2c) "* DEPARTAMENTO. MUNICIPIO DESCONOCIDO" (codigos DD000): se sabe el departamento pero no el municipio.
    sin_mun = df[df.cod_mun_o % 1000 == 0]
    print(f"Descartados por MUNICIPIO DESCONOCIDO (codigos DD000): {int(sin_mun.conteo.sum())} casos")
    df = df[df.cod_mun_o % 1000 != 0].copy()

    # 3) Llave y evento.
    df["cod_dane_municipio"] = df.cod_mun_o.astype(int).astype(str).str.zfill(5)
    df = df.rename(columns={"ano": "anio", "semana": "semana_epi"})
    df["evento"] = df.nombre_evento.map(EVENTOS)
    if df.evento.isna().any():
        raise SystemExit(f"Eventos inesperados: {df[df.evento.isna()].nombre_evento.unique()}")
    ancho = (df.pivot_table(index=LLAVE, columns="evento", values="conteo", aggfunc="sum", fill_value=0)
               .reindex(columns=list(EVENTOS.values()), fill_value=0))

    # 4) Calendario completo: todos los municipios que alguna vez reportaron x todas las semanas del periodo.
    municipios = sorted(ancho.index.get_level_values(0).unique())
    anios = range(int(df.anio.min()), int(df.anio.max()) + 1)
    semanas = [(a, s) for a in anios for s in range(1, semanas_en_anio(a) + 1)]
    # Control: cualquier semana de los datos debe existir en el calendario MMWR.
    fuera = set(map(tuple, df[["anio", "semana_epi"]].drop_duplicates().values)) - set(semanas)
    if fuera:
        raise SystemExit(f"Semanas en SIVIGILA que no existen en el calendario MMWR: {sorted(fuera)[:10]}")
    # Ultimo periodo con datos: no extender el calendario mas alla de lo reportado.
    ultima = max(map(tuple, df[["anio", "semana_epi"]].drop_duplicates().values))
    semanas = [p for p in semanas if p <= ultima]
    idx = pd.MultiIndex.from_product([municipios, semanas], names=["cod_dane_municipio", "_p"])
    cal = pd.DataFrame(index=idx).reset_index()
    cal["anio"] = cal._p.map(lambda p: p[0]).astype("int64")
    cal["semana_epi"] = cal._p.map(lambda p: p[1]).astype("int64")
    cal = cal.drop(columns="_p")
    out = cal.merge(ancho.reset_index(), on=LLAVE, how="left")
    for c in EVENTOS.values():
        out[c] = out[c].fillna(0).astype("int64")
    # Anios agregados desde microdatos del evento 210: dengue grave y mortalidad NO estan disponibles (nulo, no 0).
    for c in ("casos_dengue_grave", "casos_mortalidad"):
        out[c] = out[c].astype("Int64")
        out.loc[out.anio.isin(anios_solo_dengue), c] = pd.NA

    # 5) Poblacion (opcional).
    ruta_pob = args.poblacion or (RAIZ / "lakehouse/plata/poblacion.parquet")
    if ruta_pob.exists():
        pob = pd.read_parquet(ruta_pob)
        out = out.merge(pob[["cod_dane_municipio", "anio", "poblacion"]], on=["cod_dane_municipio", "anio"],
                        how="left")
        out["poblacion"] = out["poblacion"].astype("Int64")
        sin_pob = out[out.poblacion.isna()].cod_dane_municipio.unique()
        print(f"Poblacion unida ({ruta_pob.name}). Municipios sin poblacion DANE: {len(sin_pob)} {list(sin_pob)[:5]}")
    else:
        out["poblacion"] = pd.array([pd.NA] * len(out), dtype="Int64")
        print("Aviso: no hay plata/poblacion.parquet (corre limpiar_poblacion.py); poblacion queda nula.")

    out = out[LLAVE + list(EVENTOS.values()) + ["poblacion"]].sort_values(LLAVE).reset_index(drop=True)
    destino = args.salida or (RAIZ / "lakehouse/plata/casos.parquet")
    out.to_parquet(destino, index=False)

    total_in = int(df.conteo.sum())
    total_out = int(out[["casos_dengue", "casos_dengue_grave", "casos_mortalidad"]].sum().sum())  # NA no suma
    assert total_in == total_out, f"Se perdieron casos: {total_in} vs {total_out}"
    print(f"Plata: {len(out)} filas, {len(municipios)} municipios, {len(semanas)} semanas "
          f"({semanas[0]} a {semanas[-1]}), casos conservados: {total_out}")
    print(f"-> {destino}")


if __name__ == "__main__":
    main()
