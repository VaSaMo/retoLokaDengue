"""Pruebas automatizadas del modelo territorial (contrato P4, cero fuga, 3 vias, offline y cache)."""
from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest

from modelo import predecir_territorio, version
from modelo.divipola import nombre_municipio
from modelo.evaluacion import dividir_temporalmente_3_vias
from modelo.features import preparar_dataset
from modelo.territorial import _CACHE_MEMORIA, entrenar_y_predecir, sumar_semanas_epi

RAIZ = Path(__file__).resolve().parent.parent
ORO_PRUEBA = RAIZ / "lakehouse/oro/_prueba/dengue_municipio_semana.parquet"
TERRITORIALES_REAL = RAIZ / "data/predicciones/territoriales.json"

LLAVES_RAIZ_P4 = {
    "generado_en",
    "version_modelo",
    "fuente_datos",
    "anio",
    "semana_epi",
    "anio_objetivo",
    "semana_epi_objetivo",
    "horizonte_semanas",
    "municipios",
}
LLAVES_MPIO_P4 = {
    "cod_dane_municipio",
    "nombre",
    "prob_brote",
    "nivel",
    "casos_esperados",
    "intervalo_casos",
    "casos_ultima_semana",
    "datos_suficientes",
    "confianza",
}


def _validar_esquema_p4(out: dict) -> None:
    assert set(out.keys()) == LLAVES_RAIZ_P4
    assert isinstance(out["version_modelo"], str)
    assert out["horizonte_semanas"] == 2
    assert isinstance(out["anio"], int)
    assert 1 <= out["semana_epi"] <= 53
    assert isinstance(out["anio_objetivo"], int)
    assert 1 <= out["semana_epi_objetivo"] <= 53
    assert isinstance(out["municipios"], list) and len(out["municipios"]) > 0

    orden = {"alto": 0, "medio": 1, "bajo": 2, "sin_datos": 3}
    rangos = []
    for m in out["municipios"]:
        assert set(m.keys()) == LLAVES_MPIO_P4
        assert re.fullmatch(r"\d{5}", m["cod_dane_municipio"])
        assert isinstance(m["nombre"], str) and len(m["nombre"]) > 0
        assert not re.fullmatch(r"\d{5}", m["nombre"]) or m["cod_dane_municipio"].startswith("99")
        assert isinstance(m["datos_suficientes"], bool)
        assert m["confianza"] in {"baja", "media", "alta"}
        rangos.append((0 if m["datos_suficientes"] else 1, orden[m["nivel"]]))

        if m["datos_suficientes"]:
            assert 0.0 <= m["prob_brote"] <= 1.0
            assert m["nivel"] in {"bajo", "medio", "alto"}
            assert isinstance(m["casos_esperados"], int) and m["casos_esperados"] >= 0
            ic = m["intervalo_casos"]
            assert isinstance(ic, list) and len(ic) == 2
            assert 0 <= ic[0] <= m["casos_esperados"] <= ic[1]
            assert isinstance(m["casos_ultima_semana"], int) and m["casos_ultima_semana"] >= 0
        else:
            assert m["prob_brote"] is None
            assert m["nivel"] == "sin_datos"
            assert m["casos_esperados"] is None
            assert m["intervalo_casos"] is None
            assert m["confianza"] == "baja"

    assert rangos == sorted(rangos)
    # Serializacion JSON limpia (sin NaN/Infinity, incluso cuando hay nulls)
    json.dumps(out, allow_nan=False)


def test_version_formato() -> None:
    v = version()
    assert isinstance(v, str)
    assert re.fullmatch(r"terr-\d+\.\d+\.\d+", v)


def test_divipola_offline() -> None:
    assert nombre_municipio("05001") == "Medellín"
    assert nombre_municipio("76001") == "Santiago de Cali"
    assert nombre_municipio("08001") == "Barranquilla"
    assert nombre_municipio("27086") == "Belén de Bajirá"
    assert nombre_municipio("94663") == "Mapiripana"
    assert nombre_municipio("99999") == "99999"


def test_sumar_semanas_epi_mmwr() -> None:
    # 2025 tiene 53 semanas epi (MMWR); 2024 tiene 52 semanas
    assert sumar_semanas_epi(2025, 53, 2) == (2026, 2)
    assert sumar_semanas_epi(2024, 51, 2) == (2025, 1)
    assert sumar_semanas_epi(2024, 10, 2) == (2024, 12)


def test_contrato_json_p4() -> None:
    out = predecir_territorio(str(ORO_PRUEBA), forzar_reentreno=True)
    _validar_esquema_p4(out)
    assert out["version_modelo"] == version()
    assert len(out["municipios"]) == 5


def test_particion_3_vias_sin_fuga() -> None:
    df_oro = pd.read_parquet(ORO_PRUEBA)
    df, _ = preparar_dataset(df_oro, horizonte=2)
    df_valid = df[df["target_casos"].notna()].copy()

    train, val, test, meta = dividir_temporalmente_3_vias(df_valid, horizonte=2)
    assert meta["brecha_purga_semanas"] == 2
    assert int(train["periodo_idx"].max()) + 2 <= int(val["periodo_idx"].min())
    assert int(val["periodo_idx"].max()) + 2 <= int(test["periodo_idx"].min())


def test_cero_fuga_en_features_y_umbrales() -> None:
    """Alterar semanas futuras (> corte) no debe cambiar NINGUNA feature ni umbral en <= corte."""
    df_base = pd.read_parquet(ORO_PRUEBA)
    df_mod = df_base.copy()
    mask_futuro = (df_mod["anio"] == 2024) & (df_mod["semana_epi"] > 20)
    df_mod.loc[mask_futuro, "casos_dengue"] = 9999

    prep_base, feat_cols = preparar_dataset(df_base, horizonte=2)
    prep_mod, _ = preparar_dataset(df_mod, horizonte=2)

    mask_pasado = (prep_base["anio"] < 2024) | (
        (prep_base["anio"] == 2024) & (prep_base["semana_epi"] <= 20)
    )
    for col in feat_cols + ["umbral_brote", "media_geom_7a", "ic95_sup_7a"]:
        np.testing.assert_allclose(
            prep_base.loc[mask_pasado, col].to_numpy(dtype=float),
            prep_mod.loc[mask_pasado, col].to_numpy(dtype=float),
            equal_nan=True,
            err_msg=f"Fuga detectada en columna {col}",
        )


def test_failsafe_insuficientes_sin_ultima_semana_y_reporte(tmp_path: Path) -> None:
    """Valida <12 semanas, municipio ausente en ultima semana, JSON con null y reporte completo."""
    df = pd.read_parquet(ORO_PRUEBA)

    # Caso A: municipio con solo 5 semanas y sin estaciones climaticas (todo NaN)
    corto = df[(df["cod_dane_municipio"] == "05001") & (df["anio"] == 2024)].tail(5).copy()
    corto["cod_dane_municipio"] = "99001"
    for col in ("temp_media", "temp_min", "temp_max", "precipitacion_acum", "humedad_media"):
        corto[col] = np.nan
    corto["n_estaciones"] = 0

    # Caso B: municipio con >=12 semanas pero que dejo de reportar antes de la ultima semana
    desactualizado = df[(df["cod_dane_municipio"] == "05001") & (df["anio"] == 2023)].copy()
    desactualizado["cod_dane_municipio"] = "99002"

    combinado = pd.concat([df, corto, desactualizado], ignore_index=True)
    ruta_tmp = tmp_path / "oro_mixto.parquet"
    combinado.to_parquet(ruta_tmp, index=False)

    out, metricas = entrenar_y_predecir(ruta_tmp)
    _validar_esquema_p4(out)

    por_cod = {m["cod_dane_municipio"]: m for m in out["municipios"]}
    for cod in ("99001", "99002"):
        m = por_cod[cod]
        assert m["datos_suficientes"] is False
        assert m["nivel"] == "sin_datos"
        assert m["prob_brote"] is None
        assert m["casos_esperados"] is None
        assert m["intervalo_casos"] is None
        assert m["confianza"] == "baja"
    assert por_cod["99002"]["casos_ultima_semana"] is None

    # Verificar que la evaluacion reporte todas las alternativas, Mondrian e inicios nuevos
    modelos_reg = metricas["regresion_casos"]["modelos_test"]
    assert set(modelos_reg.keys()) == {
        "naive_ultima_semana",
        "media_movil_4sem",
        "misma_semana_anio_anterior",
        "media_movil_8sem",
        "media_movil_12sem",
        "media_ponderada_4sem",
        "media_ponderada_8sem",
        "suavizamiento_exponencial",
        "holt_amortiguado",
        "holt_winters_log",
        "ridge_lineal",
        "random_forest",
        "hist_gradient_boosting",
    }
    for info in modelos_reg.values():
        assert info["donde_falla"]

    ic = metricas["regresion_casos"]["intervalo_mondrian_80"]
    assert ic["calibrado_en"] == "validacion"
    assert ic["evaluado_en"] == "test_intacto"
    assert "por_tramo_casos_reales" in ic

    modelos_clf = metricas["clasificacion_brote"]["modelos_test"]
    series = {f"{n}_supera_umbral" for n in modelos_reg} & set(modelos_clf)
    assert set(modelos_clf.keys()) - series == {
        "naive_persistencia",
        "regresion_logistica",
        "random_forest_clf",
        "hist_gradient_boosting_clf",
    }
    assert len(series) == 7
    assert "comparacion_inicios_nuevos" in metricas["clasificacion_brote"]["alerta_temprana_test"]
    assert "tasa_brote_real_por_nivel" in metricas["clasificacion_brote"]["alerta_temprana_test"]


def test_excluye_columnas_nulas_2025_y_semanas_historia() -> None:
    df_oro = pd.read_parquet(ORO_PRUEBA)
    df_oro["poblacion"] = df_oro["poblacion"].astype("Int64")
    df_oro.loc[0, "poblacion"] = pd.NA
    prep, feature_cols = preparar_dataset(df_oro, horizonte=2)
    assert "casos_dengue_grave" not in feature_cols
    assert "casos_mortalidad" not in feature_cols
    assert "semanas_historia" not in feature_cols
    assert np.isnan(prep.loc[0, "log_poblacion"])


def test_lag52_exacto_en_anio_53_semanas() -> None:
    """casos_lag52 debe emparejar (anio - 1, semana_epi) incluso tras un anio de 53 semanas."""
    filas = []
    for s in range(1, 54):  # 2020 tuvo 53 semanas
        filas.append({"cod_dane_municipio": "05001", "anio": 2020, "semana_epi": s, "casos_dengue": s * 10})
    for s in range(1, 53):
        filas.append({"cod_dane_municipio": "05001", "anio": 2021, "semana_epi": s, "casos_dengue": s})
    prep, _ = preparar_dataset(pd.DataFrame(filas), horizonte=2)
    sem5_2021 = prep[(prep["anio"] == 2021) & (prep["semana_epi"] == 5)].iloc[0]
    assert sem5_2021["casos_lag52"] == 50.0


def test_ejecucion_offline_sin_red() -> None:
    """predecir_territorio no debe hacer ninguna llamada de red."""
    _CACHE_MEMORIA.clear()
    with patch.object(socket, "socket", side_effect=RuntimeError("Red bloqueada en test offline")):
        out = predecir_territorio(str(ORO_PRUEBA), forzar_reentreno=True)
    _validar_esquema_p4(out)


def test_cache_predecir_territorio_rapido() -> None:
    """Segunda llamada sobre la misma fuente reutiliza cache sin reentrenar."""
    _CACHE_MEMORIA.clear()
    out1 = predecir_territorio(str(ORO_PRUEBA), forzar_reentreno=True)
    with patch("modelo.territorial.entrenar_y_predecir", side_effect=AssertionError("No debe reentrenar")):
        out2 = predecir_territorio(str(ORO_PRUEBA))
    assert out1 == out2


def test_formula_bortman_ic95_media_geometrica() -> None:
    """Verifica la formula exacta de Persona 3: limite superior IC 95% de la media geometrica de 7 anios."""
    from scipy.stats import t as student_t

    valores_7a = [10, 15, 20, 12, 18, 25, 14]
    filas = []
    for idx, val in enumerate(valores_7a):
        anio = 2017 + idx
        filas.append({"cod_dane_municipio": "76001", "anio": anio, "semana_epi": 10, "casos_dengue": val})
    filas.append({"cod_dane_municipio": "76001", "anio": 2024, "semana_epi": 10, "casos_dengue": 30})

    prep, _ = preparar_dataset(pd.DataFrame(filas), horizonte=2)
    fila_2024 = prep[(prep["anio"] == 2024) & (prep["semana_epi"] == 10)].iloc[0]

    z = np.log1p(valores_7a)
    mean_z = float(np.mean(z))
    std_z = float(np.std(z, ddof=1))
    t_crit = float(student_t.ppf(0.975, df=6))
    gm_esperada = float(np.expm1(mean_z))
    ic95_esperado = float(np.expm1(mean_z + t_crit * std_z / np.sqrt(7)))

    assert fila_2024["media_geom_7a"] == pytest.approx(gm_esperada, rel=1e-5)
    assert fila_2024["ic95_sup_7a"] == pytest.approx(ic95_esperado, rel=1e-5)
    assert fila_2024["umbral_brote"] == pytest.approx(max(ic95_esperado, 5.0), rel=1e-5)


def test_territoriales_json_real_si_existe() -> None:
    if not TERRITORIALES_REAL.exists():
        pytest.skip("territoriales.json aun no generado")
    with TERRITORIALES_REAL.open("r", encoding="utf-8") as f:
        data = json.load(f)
    _validar_esquema_p4(data)
    if "entrega_modelo/casos.parquet" in data["fuente_datos"] or "oro/dengue_municipio_semana.parquet" in data["fuente_datos"]:
        assert len(data["municipios"]) == 1082
        assert data["anio_objetivo"] == 2026
        assert data["semana_epi_objetivo"] == 2
        confianzas = {m["confianza"] for m in data["municipios"]}
        assert len(confianzas) >= 2, f"confianza debe diferenciar municipios, solo salio {confianzas}"


def _huella_corrida(resultado: dict, metricas: dict) -> str:
    """Serializa una corrida sin la marca de tiempo, en forma canonica (sort_keys).

    Se compara como texto y no como dict porque las metricas pueden traer NaN,
    y NaN != NaN haria fallar la igualdad de dicts aunque las corridas coincidan.
    Las metricas llevan floats sin redondear (AUC, MAE...), asi que detectan
    diferencias que el JSON P4 esconderia al redondear prob_brote a 2 decimales.
    """
    res = {k: v for k, v in resultado.items() if k != "generado_en"}
    met = {k: v for k, v in metricas.items() if k != "generado_en"}
    return json.dumps({"resultado": res, "metricas": met}, sort_keys=True, ensure_ascii=False)


def test_reproducible_misma_entrada_mismo_resultado() -> None:
    """Mismo oro -> mismo JSON y mismas metricas, en el mismo proceso y en otro proceso.

    El segundo proceso usa otro PYTHONHASHSEED: si algo dependiera del orden de un
    set o de un dict construido desde un set, saldria distinto aqui.
    """
    _CACHE_MEMORIA.clear()
    corrida_1 = _huella_corrida(*entrenar_y_predecir(ORO_PRUEBA))
    _CACHE_MEMORIA.clear()
    corrida_2 = _huella_corrida(*entrenar_y_predecir(ORO_PRUEBA))
    assert corrida_1 == corrida_2, "Dos entrenamientos en el mismo proceso dieron resultados distintos"

    codigo = (
        "import sys\n"
        "from modelo.territorial import entrenar_y_predecir\n"
        "from tests.test_modelo import _huella_corrida\n"
        "sys.stdout.write(_huella_corrida(*entrenar_y_predecir(sys.argv[1])))\n"
    )
    entorno = {**os.environ, "PYTHONHASHSEED": "12345", "PYTHONWARNINGS": "ignore"}
    proc = subprocess.run(
        [sys.executable, "-c", codigo, str(ORO_PRUEBA)],
        cwd=RAIZ,
        env=entorno,
        capture_output=True,
        text=True,
        check=True,
    )
    assert proc.stdout == corrida_1, "Otro proceso (otro PYTHONHASHSEED) dio un resultado distinto"
