"""Pruebas de la tabla oro: llave, rezagos, determinismo, filtro de temp_min y reproducibilidad."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from scripts import construir_oro, preparar_plata

RAIZ = Path(__file__).resolve().parent.parent
PLATA_PRUEBA = RAIZ / "lakehouse/plata/_prueba"
LLAVE = ["cod_dane_municipio", "anio", "semana_epi"]


def _construir(plata: Path, salida: Path) -> pd.DataFrame:
    construir_oro.main(["--plata", str(plata), "--salida", str(salida)])
    return pd.read_parquet(salida / "dengue_municipio_semana.parquet")


@pytest.fixture(scope="module")
def oro(tmp_path_factory) -> pd.DataFrame:
    return _construir(PLATA_PRUEBA, tmp_path_factory.mktemp("oro"))


def test_llave_unica_y_mismas_filas_que_casos(oro):
    casos = pd.read_parquet(PLATA_PRUEBA / "casos.parquet")
    assert not oro.duplicated(LLAVE).any()
    assert len(oro) == len(casos)  # LEFT JOIN: nunca crece ni pierde filas


def test_rezagos_son_la_semana_anterior_por_municipio(oro):
    o = oro.sort_values(LLAVE).reset_index(drop=True)
    for k in (1, 4, 8):
        esperado = o.groupby("cod_dane_municipio")["casos_dengue"].shift(k)
        pd.testing.assert_series_equal(o[f"casos_lag{k}"].astype("float64"), esperado.astype("float64"),
                                       check_names=False)


def test_no_hay_fuga_los_rezagos_no_cruzan_municipios(oro):
    primera = oro.sort_values(LLAVE).groupby("cod_dane_municipio").head(1)
    assert primera["casos_lag1"].isna().all()


def test_temp_min_cero_exacto_se_anula(tmp_path):
    casos = pd.read_parquet(PLATA_PRUEBA / "casos.parquet")
    clima = pd.read_parquet(PLATA_PRUEBA / "clima.parquet").copy()
    clima.loc[clima.index[:5], "temp_min"] = 0.0
    carpeta = tmp_path / "plata"
    carpeta.mkdir()
    casos.to_parquet(carpeta / "casos.parquet")
    clima.to_parquet(carpeta / "clima.parquet")
    o = _construir(carpeta, tmp_path / "oro")
    assert not (o["temp_min"] == 0).any()


def test_construir_dos_veces_da_el_mismo_resultado(tmp_path):
    a = _construir(PLATA_PRUEBA, tmp_path / "a")
    b = _construir(PLATA_PRUEBA, tmp_path / "b")
    pd.testing.assert_frame_equal(a, b)


def test_entrega_modelo_coincide_con_sha256sums():
    """Si falla: alguien cambio casos/clima.parquet sin correr `preparar_plata.py --actualizar`."""
    esperadas = preparar_plata.leer_sumas()
    assert set(preparar_plata.ARCHIVOS) <= set(esperadas), "SHA256SUMS incompleto"
    for a in preparar_plata.ARCHIVOS:
        assert preparar_plata.sha256(preparar_plata.ENTREGA / a) == esperadas[a], a
