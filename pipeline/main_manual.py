"""Orquestador end-to-end de ICD_v2 usando el flujo de comentarios
MANUALES (Claude los redacta en la conversacion, sin LLM pago — ver
`sintetico/generar_contextos_manual.py` y la seccion 6.1-bis del doc de
estado del proyecto). Reemplaza a `main.py` (que todavia apunta al flujo
viejo con Gemini) para las corridas reales.

Tiene DOS pasos porque entre uno y otro hay que pasarle el JSON de
contextos a Claude para que redacte las respuestas:

    # 1) Export de contextos (requiere que `scraper/ingest.py` ya haya
    #    corrido para `tag` y sus archivos esten en output/raw/)
    python main_manual.py exportar-contextos completo

    # <<< en este punto, pasarle output/contextos__completo.json a Claude
    #     para que redacte las respuestas y las guarde en
    #     output/respuestas_manuales__completo.json >>>

    # 2) Con las respuestas ya escritas, corre NLP + ICU + TOPSIS y
    #    guarda matriz/ranking/comentarios en Postgres (o solo CSV con
    #    --sin-db)
    python main_manual.py construir completo
"""
from __future__ import annotations

import argparse
import csv
import logging

from config import OUTPUT_DIR, PIPELINE_DIR, asegurar_directorios
from db.writer import escribir_comentarios, escribir_cursos_reales, escribir_resultados_modelo
from icu_topsis.topsis import calcular_ranking
from sintetico.generar_contextos_manual import construir_matriz_con_respuestas_manuales, exportar_contextos

logger = logging.getLogger(__name__)

PESOS_BASE = PIPELINE_DIR / "pesos_ahp" / "pesos_ahp.csv"
PESOS_ESCENARIOS = PIPELINE_DIR / "pesos_ahp" / "pesos_ahp_escenarios.csv"


def _escribir_csv(ruta, filas: list[dict]) -> None:
    if not filas:
        logger.warning("Nada que escribir en %s (lista vacia)", ruta)
        return
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(filas[0].keys()))
        writer.writeheader()
        writer.writerows(filas)
    logger.info("--> %s (%d filas)", ruta, len(filas))


def paso_exportar_contextos(tag: str, semilla: int | None) -> None:
    asegurar_directorios()
    ruta_salida = OUTPUT_DIR / f"contextos__{tag}.json"
    n = exportar_contextos(tag, str(ruta_salida), semilla=semilla)
    logger.info(
        "Listo. %d contextos en %s — pasarselos a Claude para que redacte las "
        "respuestas y las guarde en %s antes de correr 'construir'.",
        n, ruta_salida, OUTPUT_DIR / f"respuestas_manuales__{tag}.json",
    )


def paso_construir(tag: str, semilla: int | None, escribir_db: bool) -> None:
    asegurar_directorios()
    ruta_respuestas = OUTPUT_DIR / f"respuestas_manuales__{tag}.json"
    if not ruta_respuestas.exists():
        raise SystemExit(
            f"No existe {ruta_respuestas} — corre 'exportar-contextos' primero y "
            "pidele a Claude que redacte las respuestas en ese archivo."
        )

    if escribir_db:
        logger.info("Paso 0/4: escribiendo docentes/materias/periodos/cursos reales a Postgres...")
        escribir_cursos_reales(tag)

    logger.info("Paso 1/4: construyendo matriz de decision (cuantitativa real + ICU manual)...")
    matriz, comentarios_entrada, segmentos_clasificados = construir_matriz_con_respuestas_manuales(
        tag, str(ruta_respuestas), semilla=semilla,
    )
    _escribir_csv(OUTPUT_DIR / f"matriz_decision_TOPSIS__{tag}.csv", matriz)

    if not matriz:
        logger.error("Matriz de decision vacia — no se puede correr TOPSIS. Revisar pasos previos.")
        return

    logger.info("Paso 2/4: corriendo TOPSIS con los pesos AHP de ICD_v1...")
    df_ranking, df_sensibilidad = calcular_ranking(matriz, str(PESOS_BASE), str(PESOS_ESCENARIOS))

    ruta_ranking = OUTPUT_DIR / f"ranking_ICD_TOPSIS__{tag}.csv"
    df_ranking.to_csv(ruta_ranking, index=False, encoding="utf-8")
    logger.info("--> %s (%d filas)", ruta_ranking, len(df_ranking))

    if df_sensibilidad is not None:
        ruta_sens = OUTPUT_DIR / f"ranking_TOPSIS_sensibilidad__{tag}.csv"
        df_sensibilidad.to_csv(ruta_sens, index=False, encoding="utf-8")
        logger.info("--> %s (%d filas)", ruta_sens, len(df_sensibilidad))

    if escribir_db:
        logger.info("Paso 3/4: escribiendo resultados_modelo a Postgres (version_modelo=%s)...", tag)
        escribir_resultados_modelo(tag, df_ranking, version_modelo=tag)

        logger.info("Paso 4/4: escribiendo comentarios a Postgres (version_modelo=%s)...", tag)
        escribir_comentarios(tag, comentarios_entrada, segmentos_clasificados, version_modelo=tag)

    logger.info("Listo. Top 10 del ranking:")
    print(df_ranking.head(10).to_string())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="paso", required=True)

    p_exportar = sub.add_parser("exportar-contextos", help="Exporta los contextos (sin IA) para que Claude redacte las respuestas")
    p_exportar.add_argument("tag")
    p_exportar.add_argument("--semilla", type=int, default=42)

    p_construir = sub.add_parser("construir", help="Corre NLP + ICU + TOPSIS con las respuestas manuales ya redactadas")
    p_construir.add_argument("tag")
    p_construir.add_argument("--semilla", type=int, default=42)
    p_construir.add_argument("--sin-db", action="store_true", help="Solo genera CSV, no escribe a Postgres")

    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if args.paso == "exportar-contextos":
        paso_exportar_contextos(args.tag, args.semilla)
    elif args.paso == "construir":
        paso_construir(args.tag, args.semilla, escribir_db=not args.sin_db)


if __name__ == "__main__":
    main()
