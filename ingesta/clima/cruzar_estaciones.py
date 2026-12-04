"""Cruce estacion IDEAM -> municipio DANE. Escribe lakehouse/plata/estacion_municipio.parquet.

    python ingesta/clima/cruzar_estaciones.py [--radio-km 30] [--max-cercanas 3]

Entradas (bronce): estaciones con datos por variable (`estaciones_con_datos.py`), catalogo del IDEAM
(altitud) y DIVIPOLA (codigo DANE + coordenadas del municipio).

Regla, por municipio y variable (lluvia, temperatura, humedad):
  1. `mismo_municipio`: estaciones cuyo (departamento, municipio) coincide con el municipio por nombre normalizado.
  2. `cercana`: si el municipio no tiene ninguna, las `max-cercanas` estaciones mas cercanas al centro del
     municipio dentro de `radio-km`.
  3. Sin ninguna: el municipio queda sin fila (clima nulo, n_estaciones = 0 segun el contrato).

Salida (una fila por municipio-estacion-variable):
  cod_dane_municipio, variable, codigoestacion, metodo, distancia_km, altitud_estacion, nombre_estacion
`distancia_km` es del centro del municipio (DIVIPOLA = cabecera) a la estacion. OJO: para temperatura, una
estacion cercana a otra altitud sesga el valor (clima andino); se deja `altitud_estacion` para filtrar.
"""
from __future__ import annotations

import argparse
import re
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[2]
VARIABLES = ("lluvia", "temperatura", "humedad")


def norm(s: object) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().upper()
    s = re.sub(r"\(.*?\)", " ", s)                      # parentesis
    s = re.sub(r"\b(D\.?\s?C\.?|DISTRITO CAPITAL|DISTRITO ESPECIAL)\b", " ", s)
    s = re.sub(r"[^A-Z0-9 ]+", " ", s)
    s = re.sub(r"\b(DE|DEL|LA|LAS|LOS|EL|Y)\b", " ", s)  # articulos: "SAN JOSE DE LA FRAGUA" ~ "SAN JOSE FRAGUA"
    return re.sub(r"\s+", " ", s).strip()


ALIAS_DPTO = {  # nombres de departamento que cambian entre IDEAM y DIVIPOLA
    "SAN ANDRES PROVIDENCIA SANTA CATALINA": "ARCHIPIELAGO SAN ANDRES PROVIDENCIA SANTA CATALINA",
    "SAN ANDRES": "ARCHIPIELAGO SAN ANDRES PROVIDENCIA SANTA CATALINA",
    "ARCHIPIELAGO SAN ANDRES": "ARCHIPIELAGO SAN ANDRES PROVIDENCIA SANTA CATALINA",
    "BOGOTA": "BOGOTA",
}


def haversine_km(lat1, lon1, lat2, lon2):
    p = np.pi / 180
    a = (np.sin((lat2 - lat1) * p / 2) ** 2
         + np.cos(lat1 * p) * np.cos(lat2 * p) * np.sin((lon2 - lon1) * p / 2) ** 2)
    return 12742 * np.arcsin(np.sqrt(a))


def ultima(carpeta: Path) -> Path:
    return sorted(carpeta.glob("20*"))[-1]


def leer_catalogo(carpeta: Path, recurso: str, **kw) -> pd.DataFrame:
    """Lee el catalogo en parquet (descargar_catalogos.py) o, si no esta, en CSV."""
    pq = carpeta / f"{recurso}.parquet"
    return pd.read_parquet(pq) if pq.exists() else pd.read_csv(carpeta / f"{recurso}.csv", **kw)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--radio-km", type=float, default=30)
    ap.add_argument("--max-cercanas", type=int, default=3)
    args = ap.parse_args()

    # --- municipios (DIVIPOLA) ---
    div = leer_catalogo(ultima(RAIZ / "lakehouse/bronce/divipola"), "gdxc-w37w",
                        dtype={"cod_mpio": str, "cod_dpto": str})
    div["cod_mpio"], div["cod_dpto"] = div.cod_mpio.astype(str), div.cod_dpto.astype(str)
    for c in ("latitud", "longitud"):
        div[c] = pd.to_numeric(div[c].astype(str).str.replace(",", "."), errors="coerce")
    div["cod_dane_municipio"] = div.cod_mpio.str.zfill(5)
    div["k_dpto"] = div.dpto.map(norm).replace(ALIAS_DPTO)
    div["k_mun"] = div.nom_mpio.map(norm)
    clave = {(r.k_dpto, r.k_mun): r.cod_dane_municipio for r in div.itertuples()}

    # --- estaciones con datos, por variable ---
    carpeta_est = ultima(RAIZ / "lakehouse/bronce/ideam_estaciones")
    partes = []
    for v in VARIABLES:
        ruta = carpeta_est / f"estaciones_con_datos_{v}.csv"
        if not ruta.exists():
            print(f"Aviso: falta {ruta.name} (corre estaciones_con_datos.py)")
            continue
        d = pd.read_csv(ruta, dtype={"codigoestacion": str})
        d = (d.groupby("codigoestacion", as_index=False)
               .agg(nombre_estacion=("nombreestacion", "first"), departamento=("departamento", "first"),
                    municipio=("municipio", "first"), latitud=("latitud", "median"),
                    longitud=("longitud", "median")))
        d["variable"] = v
        partes.append(d)
    est = pd.concat(partes, ignore_index=True)
    est["codigoestacion"] = est.codigoestacion.str.zfill(10)

    # Altitud desde el catalogo (opcional)
    if (carpeta_est / "hp9r-jxuu.parquet").exists() or (carpeta_est / "hp9r-jxuu.csv").exists():
        c = leer_catalogo(carpeta_est, "hp9r-jxuu", dtype={"codigo": str})[["codigo", "altitud"]]
        c["codigo"] = c.codigo.astype(str).str.zfill(10)
        c["altitud"] = pd.to_numeric(c.altitud, errors="coerce")
        est = est.merge(c.drop_duplicates("codigo").rename(columns={"codigo": "codigoestacion",
                                                                     "altitud": "altitud_estacion"}),
                        on="codigoestacion", how="left")
    else:
        est["altitud_estacion"] = np.nan

    # --- 1) asignar cada estacion a un municipio por nombre ---
    est["k_dpto"] = est.departamento.map(norm).replace(ALIAS_DPTO)
    est["k_mun"] = est.municipio.map(norm)
    est["cod_dane_nombre"] = [clave.get((d, m)) for d, m in zip(est.k_dpto, est.k_mun)]
    # Respaldo: nombre unico en todo el pais (si el departamento viene con otro nombre).
    unico = div.groupby("k_mun").cod_dane_municipio.agg(lambda s: s.iloc[0] if s.nunique() == 1 else None)
    falta = est.cod_dane_nombre.isna()
    est.loc[falta, "cod_dane_nombre"] = est.loc[falta, "k_mun"].map(unico)

    # Respaldo 2: mismo departamento y nombres que se contienen ("VILLA LEIVA" ~ "VILLA LEYVA" no, pero
    # "MARIQUITA" ~ "SAN SEBASTIAN MARIQUITA" y "UBATE" ~ "VILLA SAN DIEGO UBATE" si). Si hay varios, el mas cercano.
    por_dpto = {k: g for k, g in div.groupby("k_dpto")}
    n_resp2 = 0
    for i in est.index[est.cod_dane_nombre.isna()]:
        g = por_dpto.get(est.at[i, "k_dpto"])
        t = set(est.at[i, "k_mun"].split())
        if g is None or not t:
            continue
        cand = g[[(t <= set(n.split())) or (set(n.split()) <= t) for n in g.k_mun]]
        if len(cand):
            d = haversine_km(est.at[i, "latitud"], est.at[i, "longitud"], cand.latitud.to_numpy(),
                             cand.longitud.to_numpy())
            est.at[i, "cod_dane_nombre"] = cand.cod_dane_municipio.iloc[int(np.argmin(d))]
            n_resp2 += 1
    print(f"Asignadas por nombre parcial (mismo departamento): {n_resp2} filas estacion-variable")

    sin_match = est[est.cod_dane_nombre.isna()]
    print(f"Estaciones distintas: {est.codigoestacion.nunique()} | sin municipio por nombre: "
          f"{sin_match.codigoestacion.nunique()}")
    if len(sin_match):
        print("  ej.:", sin_match[["departamento", "municipio"]].drop_duplicates().head(8).values.tolist())

    # Control: la estacion no debe quedar lejos del centro del municipio asignado.
    cen = div.set_index("cod_dane_municipio")[["latitud", "longitud"]]
    m = est.dropna(subset=["cod_dane_nombre"]).join(cen, on="cod_dane_nombre", rsuffix="_mun")
    m["dist_al_centro"] = haversine_km(m.latitud, m.longitud, m.latitud_mun, m.longitud_mun)
    lejos = m[m.dist_al_centro > 80]
    print(f"Estaciones a >80 km del centro de su municipio por nombre (posible error de nombre o municipio "
          f"muy grande): {lejos.codigoestacion.nunique()}")

    # Asignaciones por nombre claramente erradas (p. ej. "EL CARMEN" de Norte de Santander con una estacion de
    # Choco a 400 km): se anulan y esa estacion solo servira a municipios cercanos por coordenadas.
    MAX_NOMBRE_KM = 150
    malas = m[m.dist_al_centro > MAX_NOMBRE_KM].index
    if len(malas):
        print(f"Asignaciones por nombre anuladas (> {MAX_NOMBRE_KM} km): "
              f"{est.loc[malas, ['codigoestacion', 'nombre_estacion']].drop_duplicates().values.tolist()[:6]}")
        est.loc[malas, "cod_dane_nombre"] = None

    # --- 2) enlaces municipio-estacion ---
    filas = []
    for v in VARIABLES:
        ev = est[est.variable == v]
        if ev.empty:
            continue
        por_mun = {k: g for k, g in ev.dropna(subset=["cod_dane_nombre"]).groupby("cod_dane_nombre")}
        elat, elon = ev.latitud.to_numpy(), ev.longitud.to_numpy()
        for r in div.itertuples():
            g = por_mun.get(r.cod_dane_municipio)
            if g is not None:
                d = haversine_km(g.latitud.to_numpy(), g.longitud.to_numpy(), r.latitud, r.longitud)
                for (_, e), dist in zip(g.iterrows(), d):
                    filas.append((r.cod_dane_municipio, v, e.codigoestacion, "mismo_municipio", dist,
                                  e.altitud_estacion, e.nombre_estacion))
                continue
            d = haversine_km(elat, elon, r.latitud, r.longitud)
            orden = np.argsort(d)[: args.max_cercanas]
            for i in orden:
                if d[i] <= args.radio_km:
                    e = ev.iloc[i]
                    filas.append((r.cod_dane_municipio, v, e.codigoestacion, "cercana", d[i],
                                  e.altitud_estacion, e.nombre_estacion))
    out = pd.DataFrame(filas, columns=["cod_dane_municipio", "variable", "codigoestacion", "metodo",
                                       "distancia_km", "altitud_estacion", "nombre_estacion"])
    out["distancia_km"] = out.distancia_km.round(1)
    destino = RAIZ / "lakehouse/plata/estacion_municipio.parquet"
    out.to_parquet(destino, index=False)

    # --- 3) cobertura sobre los municipios de casos ---
    tot = len(div)
    print(f"\nEnlaces: {len(out)} filas -> {destino}")
    ruta_casos = RAIZ / "lakehouse/plata/casos.parquet"
    munis = set(pd.read_parquet(ruta_casos, columns=["cod_dane_municipio"]).cod_dane_municipio) \
        if ruta_casos.exists() else set(div.cod_dane_municipio)
    print(f"Cobertura sobre {len(munis)} municipios de casos (radio {args.radio_km:.0f} km):")
    for v in VARIABLES:
        o = out[(out.variable == v) & out.cod_dane_municipio.isin(munis)]
        con = o.cod_dane_municipio.nunique()
        mm = o[o.metodo == "mismo_municipio"].cod_dane_municipio.nunique()
        print(f"  {v:12s} con estacion: {con} ({con / len(munis):.0%}) | en el propio municipio: {mm} | "
              f"por cercania: {con - mm}")


if __name__ == "__main__":
    main()
