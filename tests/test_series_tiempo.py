"""Pruebas de los metodos clasicos de series de tiempo (modelo/series_tiempo.py)."""
from __future__ import annotations

import numpy as np
import pytest

from modelo.series_tiempo import (
    holt_amortiguado,
    holt_winters_log,
    media_ponderada,
    prob_desde_conteo,
    suavizamiento_exponencial,
)

H = 2


def _semanas(T: int) -> np.ndarray:
    return (np.arange(T + H) % 52) + 1


def test_media_ponderada_simple_y_lineal() -> None:
    y = np.array([[1.0], [2.0], [3.0], [4.0]])
    simple = media_ponderada(y, 4, lineal=False)
    lineal = media_ponderada(y, 4, lineal=True)
    assert simple[-1, 0] == pytest.approx(2.5)
    # pesos 1,2,3,4 sobre 1,2,3,4 -> 30/10
    assert lineal[-1, 0] == pytest.approx(3.0)
    # con menos historia que la ventana usa lo que hay
    assert simple[0, 0] == pytest.approx(1.0)


def test_media_ponderada_ignora_nan() -> None:
    y = np.array([[2.0], [np.nan], [4.0]])
    assert media_ponderada(y, 3, lineal=False)[-1, 0] == pytest.approx(3.0)


@pytest.mark.parametrize(
    "fn",
    [
        lambda y: media_ponderada(y, 4, lineal=True),
        lambda y: suavizamiento_exponencial(y, 0.5),
        lambda y: holt_amortiguado(y, 0.5, 0.1, 0.9, H),
        lambda y: holt_winters_log(y, _semanas(len(y)), 0.3, 0.05, 0.15, 0.9, H),
    ],
)
def test_sin_fuga_el_futuro_no_cambia_el_pasado(fn) -> None:
    rng = np.random.default_rng(0)
    y = rng.poisson(5, size=(200, 3)).astype(float)
    y_alterado = y.copy()
    y_alterado[150:] *= 10  # cambia el futuro a partir de t=150
    a, b = fn(y), fn(y_alterado)
    np.testing.assert_allclose(a[:150], b[:150])
    assert not np.allclose(a[150:], b[150:])


def test_holt_winters_aprende_estacion_anual() -> None:
    T = 52 * 6
    sem = _semanas(T)
    patron = 3.0 + 20.0 * (np.sin(2 * np.pi * (sem[:T] - 1) / 52) > 0.5)
    y = patron[:, None].astype(float)
    pron = holt_winters_log(y, sem, 0.2, 0.01, 0.3, 0.9, H)
    ses = suavizamiento_exponencial(y, 0.5)
    # Ultimo anio: pron[t] apunta a y[t + H]
    t = np.arange(T - 52, T - H)
    mae_hw = np.mean(np.abs(pron[t, 0] - y[t + H, 0]))
    mae_ses = np.mean(np.abs(ses[t, 0] - y[t + H, 0]))
    assert mae_hw < 0.5 * mae_ses


def test_holt_amortiguado_sigue_tendencia_y_no_es_negativo() -> None:
    y = np.arange(1.0, 41.0)[:, None]
    pron = holt_amortiguado(y, 0.8, 0.5, 0.98, H)
    assert pron[-1, 0] > y[-1, 0]  # proyecta subida
    bajada = np.linspace(40, 0, 40)[:, None]
    assert (holt_amortiguado(bajada, 0.8, 0.5, 0.98, H) >= 0).all()


def test_prob_desde_conteo_corta_en_el_umbral() -> None:
    p = prob_desde_conteo(np.array([0.0, 5.0, 10.0]), np.array([5.0, 5.0, 5.0]))
    assert p[0] == 0.0
    assert p[1] == pytest.approx(0.5)
    assert 0.5 < p[2] < 1.0


def test_reporte_incluye_series_tiempo_en_test() -> None:
    from modelo.territorial import entrenar_y_predecir
    from tests.test_modelo import ORO_PRUEBA

    _, metricas = entrenar_y_predecir(ORO_PRUEBA)
    reg = metricas["regresion_casos"]
    clf = metricas["clasificacion_brote"]
    for nombre in ("media_movil_8sem", "media_ponderada_4sem", "suavizamiento_exponencial",
                   "holt_amortiguado", "holt_winters_log"):
        assert nombre in reg["modelos_test"]
        assert nombre in reg["series_tiempo_seleccion_validacion"]
        assert f"{nombre}_supera_umbral" in clf["modelos_test"]
    # Los metodos clasicos son referencia: nunca se eligen como modelo de produccion
    assert reg["modelo_seleccionado_en_validacion"] in reg["seleccion_validacion"]
    assert "holt_winters_log" in clf["alerta_temprana_test"]["comparacion_inicios_nuevos"]
