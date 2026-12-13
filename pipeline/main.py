"""Orquestador end-to-end de ICD_v2: scraping real de SAAC -> encuestas
sinteticas calibradas -> NLP -> ICU -> matriz de decision -> TOPSIS.

Uso:
    python main.py validacion CCPG1051          # scrapea 1 materia y corre todo
    python main.py completo                     # pipeline completo (lento)

No reemplaza `scraper/ingest.py` (que puede correrse solo, para dejar el
scraping avanzando sin esperar a la parte de NLP) — este script asume que
`scraper/ingest.py` ya corrio para el `tag` pedido y sus archivos estan en
`output/raw/`.
"""
from __future__ import annotations

import csv
import logging
import sys

from config import GEMINI_API_KEY, OUTPUT_DIR, PIPELINE_DIR, asegurar_directorios
from db.writer import escribir_cursos_reales, escribir_resultados_modelo
from icu_topsis.construir_matriz import construir_matriz_decision
from icu_topsis.topsis import calcular_ranking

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


def correr_pipeline_completo(tag: str, semilla: int | None = None, escribir_db: bool = True) -> None:
    asegurar_directorios()

    if escribir_db:
        logger.info("Paso 0/3: escribiendo docentes/materias/periodos/cursos reales a Postgres...")
        escribir_cursos_reales(tag)

    logger.info("Paso 1/3: construyendo matriz de decision (cuantitativa real + ICU sintetico)...")
    matriz = construir_matriz_decision(tag, api_key=GEMINI_API_KEY, semilla=semilla)
    _escribir_csv(OUTPUT_DIR / f"matriz_decision_TOPSIS__{tag}.csv", matriz)

    if not matriz:
        logger.error("Matriz de decision vacia — no se puede correr TOPSIS. Revisar pasos previos.")
        return

    logger.info("Paso 2/3: corriendo TOPSIS con los pesos AHP de ICD_v1...")
    df_ranking, df_sensibilidad = calcular_ranking(matriz, str(PESOS_BASE), str(PESOS_ESCENARIOS))

    ruta_ranking = OUTPUT_DIR / f"ranking_ICD_TOPSIS__{tag}.csv"
    df_ranking.to_csv(ruta_ranking, index=False, encoding="utf-8")
    logger.info("--> %s (%d filas)", ruta_ranking, len(df_ranking))

    if df_sensibilidad is not None:
        ruta_sens = OUTPUT_DIR / f"ranking_TOPSIS_sensibilidad__{tag}.csv"
        df_sensibilidad.to_csv(ruta_sens, index=False, encoding="utf-8")
        logger.info("--> %s (%d filas)", ruta_sens, len(df_sensibilidad))

    if escribir_db:
        logger.info("Paso 3/3: escribiendo resultados_modelo a Postgres (version_modelo=%s)...", tag)
        escribir_resultados_modelo(tag, df_ranking, version_modelo=tag)

    logger.info("Listo. Top 10 del ranking:")
    print(df_ranking.head(10).to_string())


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    argv = sys.argv[1:]
    sin_db = "--sin-db" in argv
    argv = [a for a in argv if a != "--sin-db"]
    tag_arg = argv[0] if argv else "completo"
    correr_pipeline_completo(tag_arg, escribir_db=not sin_db)
