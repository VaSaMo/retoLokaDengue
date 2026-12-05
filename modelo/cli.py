"""CLI para regenerar data/predicciones/territoriales.json y metricas de evaluacion.

Orden automatico de fuente en `make predicciones`:
1. lakehouse/oro/dengue_municipio_semana.parquet (SIVIGILA + clima IDEAM)
2. entrega_modelo/casos.parquet (SIVIGILA real 2007-2025 + poblacion DANE)
3. lakehouse/oro/_prueba/dengue_municipio_semana.parquet (solo si no existe ninguno real)
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from modelo.config import HORIZONTE_SEMANAS
from modelo.territorial import entrenar_y_predecir

RAIZ = Path(__file__).resolve().parent.parent
ORO_REAL = RAIZ / "lakehouse/oro/dengue_municipio_semana.parquet"
CASOS_REALES = RAIZ / "entrega_modelo/casos.parquet"
ORO_PRUEBA = RAIZ / "lakehouse/oro/_prueba/dengue_municipio_semana.parquet"
SALIDA_DEFAULT = RAIZ / "data/predicciones/territoriales.json"
METRICAS_DEFAULT = RAIZ / "modelo/metricas_evaluacion.json"


def _imprimir_resumen(metricas: dict, destino_json: Path, destino_metricas: Path) -> None:
    print(f"\n[modelo {metricas['version_modelo']}] Fuente: {metricas['fuente_datos']}")
    if metricas["es_datos_prueba"]:
        print("  AVISO: Ejecutado sobre datos SINTETICOS (_prueba). NO reportar estas metricas como reales.")
    part = metricas["particion_temporal"]
    print(
        f"  Particion 3 vias ({part['criterio_particion']}, purga={part['brecha_purga_semanas']}s): "
        f"train={part['train']['filas']:,} | val={part['validacion']['filas']:,} | test={part['test']['filas']:,}"
    )

    print("\n  --- Regresion en TEST intacto (casos esperados a +2 semanas) ---")
    reg_sel = metricas["regresion_casos"]["modelo_seleccionado_en_validacion"]
    for nombre, m in metricas["regresion_casos"]["modelos_test"].items():
        marca = " *ELEGIDO EN VAL*" if nombre == reg_sel else ""
        print(
            f"  {nombre:40s} MAE={m['mae']:7.3f}  RMSE={m['rmse']:7.3f}  "
            f"MAE_rel={str(m['mae_rel_vs_naive']):>6s}{marca}"
        )
        if "por_anio" in m:
            detalle = " | ".join(
                f"{anio}: MAE={v['mae']:.3f} (rel={v['mae_rel_vs_naive']})"
                for anio, v in m["por_anio"].items()
            )
            print(f"      por anio -> {detalle}")

    ic = metricas["regresion_casos"]["intervalo_mondrian_80"]
    print(
        f"  Intervalo Mondrian 80% (calibrado en VAL, medido en TEST): "
        f"global={ic['cobertura_global_test']:.1%}"
    )
    tramos_txt = " | ".join(
        f"{t}: {v['cobertura']:.1%} (n={v['n_filas']})"
        for t, v in ic["por_tramo_casos_reales"].items()
        if v["cobertura"] is not None
    )
    print(f"      cobertura condicional -> {tramos_txt}")

    print("\n  --- Clasificacion en TEST intacto (probabilidad de brote a +2 semanas) ---")
    clf_sel = metricas["clasificacion_brote"]["modelo_seleccionado_en_validacion"]
    for nombre, m in metricas["clasificacion_brote"]["modelos_test"].items():
        marca = " *ELEGIDO EN VAL*" if nombre == clf_sel else ""
        print(
            f"  {nombre:40s} P={m['precision']:.3f}  R={m['recall']:.3f}  "
            f"F1={m['f1']:.3f}  PR-AUC={str(m['pr_auc']):>6s}  Brier={m['brier_score']:.3f}{marca}"
        )
        if "por_anio" in m:
            detalle = " | ".join(
                f"{anio}: F1={v['f1']:.3f} PR-AUC={v['pr_auc']}"
                for anio, v in m["por_anio"].items()
            )
            print(f"      por anio -> {detalle}")

    at = metricas["clasificacion_brote"]["alerta_temprana_test"]
    print(f"\n  --- Alerta temprana en INICIOS NUEVOS de brote (n={at['n_inicios_nuevos_test']:,} en TEST) ---")
    for k, v in at["comparacion_inicios_nuevos"].items():
        print(
            f"  {k:40s} recall_inicios={v['recall_inicios_nuevos']:6.1%}  "
            f"precision={v['precision_en_no_brote']:6.1%}  alertas={v['alertas_emitidas_no_brote']:,}"
        )
    niv_txt = " | ".join(
        f"{n}: {v['tasa_brote_real']:.1%} (n={v['n_filas']:,})"
        for n, v in at["tasa_brote_real_por_nivel"].items()
        if v["tasa_brote_real"] is not None
    )
    print(f"  Tasa real de brote por nivel -> {niv_txt}")

    print(
        f"  Pronostico: ultima semana observada {metricas['anio']}-S{metricas['semana_epi']:02d} -> "
        f"objetivo {metricas['anio_objetivo']}-S{metricas['semana_epi_objetivo']:02d} (+{metricas['horizonte_semanas']}s)"
    )

    abl = metricas.get("ablacion_clima_test")
    if abl:
        print(
            f"\n  --- Ablacion SIN clima vs CON clima IDEAM "
            f"({abl['n_features_clima']} features clima, cobertura test={abl['cobertura_clima_test']:.1%}) ---"
        )
        t_all = abl["todo_test_2024_2025"]
        print(
            f"  Todo test 2024-25   | sin clima: PR-AUC={t_all['sin_clima']['pr_auc']} F1={t_all['sin_clima']['f1']} Brier={t_all['sin_clima']['brier_score']} "
            f"| con clima: PR-AUC={t_all['con_clima']['pr_auc']} F1={t_all['con_clima']['f1']} Brier={t_all['con_clima']['brier_score']}"
        )
        t_est = abl["solo_filas_con_estacion_test"]
        print(
            f"  Con estacion (n={t_est['n_filas']:,}) | sin clima: PR-AUC={t_est['sin_clima']['pr_auc']} F1={t_est['sin_clima']['f1']} Brier={t_est['sin_clima']['brier_score']} "
            f"| con clima: PR-AUC={t_est['con_clima']['pr_auc']} F1={t_est['con_clima']['f1']} Brier={t_est['con_clima']['brier_score']}"
        )
        v20 = abl.get("ventana_2020_2025_train_2020_2023")
        if v20:
            s20 = v20["solo_con_estacion"]
            print(
                f"  Ventana 2020-25 (con estacion) | sin clima: PR-AUC={s20['sin_clima']['pr_auc']} F1={s20['sin_clima']['f1']} "
                f"| con clima: PR-AUC={s20['con_clima']['pr_auc']} F1={s20['con_clima']['f1']}"
            )

    print(
        f"\n  Salida JSON: {destino_json} "
        f"({metricas['n_municipios_datos_suficientes']}/{metricas['n_municipios_total']} municipios con datos suficientes)"
    )
    print(f"  Metricas:    {destino_metricas}\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Genera predicciones territoriales de dengue (P5).")
    ap.add_argument("--oro", type=Path, help="Ruta a tabla oro o casos parquet.")
    ap.add_argument("--casos", action="store_true", help="Usa entrega_modelo/casos.parquet (SIVIGILA real 2007-2025).")
    ap.add_argument("--prueba", action="store_true", help="Usa lakehouse/oro/_prueba/dengue_municipio_semana.parquet.")
    ap.add_argument("--horizonte", type=int, default=HORIZONTE_SEMANAS, help="Horizonte en semanas (default: 2).")
    ap.add_argument("--salida", type=Path, default=SALIDA_DEFAULT, help="Ruta del JSON territorial.")
    ap.add_argument("--metricas", type=Path, default=METRICAS_DEFAULT, help="Ruta del JSON de metricas.")
    args = ap.parse_args(argv)

    if args.oro is not None:
        oro_path = args.oro
    elif args.prueba:
        oro_path = ORO_PRUEBA
    elif args.casos:
        oro_path = CASOS_REALES
    elif ORO_REAL.exists():
        oro_path = ORO_REAL
    elif CASOS_REALES.exists():
        print(f"[INFO] Aun no existe {ORO_REAL}; usando casos reales {CASOS_REALES} (sin clima todavia).")
        oro_path = CASOS_REALES
    else:
        print(f"[AVISO] No hay tablas reales; usando datos de prueba {ORO_PRUEBA}.")
        oro_path = ORO_PRUEBA

    predicciones, metricas = entrenar_y_predecir(
        oro_path=oro_path,
        horizonte=args.horizonte,
        guardar_metricas_en=args.metricas,
    )

    args.salida.parent.mkdir(parents=True, exist_ok=True)
    with args.salida.open("w", encoding="utf-8") as f:
        json.dump(predicciones, f, ensure_ascii=False, indent=2)

    _imprimir_resumen(metricas, args.salida, args.metricas)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
