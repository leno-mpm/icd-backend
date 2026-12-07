"""Configuracion central del pipeline ICD_v2 (datos reales de ESPOL)."""
from __future__ import annotations

import os
from pathlib import Path

# ---------------------------------------------------------------------------
# Alcance de la extraccion (decidido con el usuario)
# ---------------------------------------------------------------------------
PROGRAMA_OBJETIVO = "Computación"
# Decidido tras validar con datos reales: 2023 usa un instrumento distinto
# (14 preguntas, sin area equivalente a "Gestion del Aula y Comportamiento",
# tiene en su lugar "Uso de la Tecnologia") que dejaria esa columna vacia y
# rompe la normalizacion del TOPSIS (necesita las 5 columnas completas en
# todas las filas). Desde 2024 ESPOL usa un instrumento unico y estable
# ("ESTANDAR 2024": 15 preguntas, 5 areas, escala 0-5) que mapea 1:1 a los
# 5 criterios del proyecto. Por eso el alcance real queda en 2024+.
ANIO_MINIMO = 2024
CODIGO_PREFIJO_MATERIAS = "CCPG"  # prefijo real de las materias de Computacion en SAAC

# ---------------------------------------------------------------------------
# API publica de SAAC (sin autenticacion, confirmado en esta sesion)
# ---------------------------------------------------------------------------
SAAC_API_BASE = "https://wssaac.espol.edu.ec/heteroevaluacion-reportes/api/reportes"

# Pausa entre requests (segundos) para no saturar un servidor institucional
# que no fue diseñado para scraping masivo.
SAAC_REQUEST_DELAY_SECONDS = float(os.environ.get("SAAC_REQUEST_DELAY_SECONDS", "0.4"))
SAAC_REQUEST_TIMEOUT_SECONDS = 30
SAAC_PAGE_SIZE = 50

# ---------------------------------------------------------------------------
# Rutas de salida (primer entregable: archivos locales, no Postgres todavia)
# ---------------------------------------------------------------------------
PIPELINE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = PIPELINE_DIR / "output"
RAW_DIR = OUTPUT_DIR / "raw"
SINTETICO_DIR = OUTPUT_DIR / "sintetico"

# ---------------------------------------------------------------------------
# Generacion de comentarios sinteticos (LLM)
# ---------------------------------------------------------------------------
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")
LLM_MODEL_COMENTARIOS = os.environ.get("LLM_MODEL_COMENTARIOS", "claude-haiku-4-5-20251001")
# Limite duro por corrida para controlar costo mientras se valida el enfoque.
LLM_MAX_COMENTARIOS_POR_CORRIDA = int(os.environ.get("LLM_MAX_COMENTARIOS_POR_CORRIDA", "40"))

# Escala real del instrumento "ESTANDAR 2024" de ESPOL: 0 a 5 (NO 1-5 como
# el diseño sintetico original de ICD_v1, aunque el rango es parecido). Se
# mantiene nativa en ICD_v2 — ver README.md de este folder. El instrumento
# legacy pre-2021 usaba 0-10; no esta en alcance (ver nota en ANIO_MINIMO).
ESCALA_MIN = 0
ESCALA_MAX = 5


def asegurar_directorios() -> None:
    for d in (OUTPUT_DIR, RAW_DIR, SINTETICO_DIR):
        d.mkdir(parents=True, exist_ok=True)
