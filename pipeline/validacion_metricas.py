"""Metricas de validacion REALES para el proyecto (hasta ahora no existian —
"validacion" en el resto del codigo solo significa "corrida de prueba en 14
cursos", no un numero estadistico). Dos metricas, cada una resuelve un vacio
distinto:

1. `correlacion_icu_cuantitativo(tag)`: Pearson/Spearman entre el ICU
   (componente cualitativa) y el promedio de los 5 criterios cuantitativos,
   sobre la matriz de decision ya generada. Reemplaza el "se ve coherente"
   informal por un numero.

2. `metricas_clasificador_sentimiento(tag)`: Accuracy/Precision/Recall/F1
   del clasificador de sentimiento (RoBERTuito), comparado contra un
   "ground truth por construccion": cada comentario sintetico se redacta
   para una combinacion (origen=mantener/mejorar, banda_polaridad) con un
   tono ya decidido de antemano en `sintetico/banco_comentarios.py` (via
   `_CIERRES_POR_BANDA_MANTENER/MEJORA`) — ese tono esperado es el label
   verdadero, el clasificador nunca lo ve. Se reporta tanto el label final
   (con la regla institucional aplicada) como el label crudo del modelo
   (sin esa regla), para poder distinguir cuanto aporta la regla.

Uso:
    python validacion_metricas.py correlacion validacion
    python validacion_metricas.py sentimiento validacion
"""
from __future__ import annotations

import json
import logging
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

from config import OUTPUT_DIR
from preguntas import CRITERIOS_LIKERT
from nlp.segmentacion import ComentarioEntrada, segmentar_comentarios
from nlp.clasificacion import clasificar_segmentos

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# 1. Correlacion ICU vs. promedio cuantitativo
# ---------------------------------------------------------------------------

def correlacion_icu_cuantitativo(tag: str) -> dict:
    ruta = OUTPUT_DIR / f"matriz_decision_TOPSIS__{tag}.csv"
    df = pd.read_csv(ruta)

    df["promedio_cuantitativo"] = df[CRITERIOS_LIKERT].mean(axis=1)

    pearson = df["Indice_Cualitativo_ICU"].corr(df["promedio_cuantitativo"], method="pearson")
    spearman = df["Indice_Cualitativo_ICU"].corr(df["promedio_cuantitativo"], method="spearman")

    resultado = {
        "tag": tag,
        "n_filas": len(df),
        "pearson_icu_vs_cuantitativo": round(float(pearson), 4),
        "spearman_icu_vs_cuantitativo": round(float(spearman), 4),
    }
    logger.info("Correlacion ICU vs. promedio cuantitativo (%s, n=%d): "
                "Pearson=%.4f, Spearman=%.4f",
                tag, resultado["n_filas"], pearson, spearman)
    return resultado


# ---------------------------------------------------------------------------
# 2. Ground truth por construccion (identico al criterio de diseno de
#    banco_comentarios.py: _CIERRES_POR_BANDA_MANTENER/MEJORA) + metricas
#    del clasificador de sentimiento.
# ---------------------------------------------------------------------------

SENTIMIENTO_ESPERADO: dict[tuple[str, str], str] = {
    ("mantener", "muy_positiva"): "POS",
    ("mantener", "positiva"): "POS",
    ("mantener", "neutra"): "NEU",
    ("mantener", "negativa"): "NEU",
    ("mantener", "muy_negativa"): "NEU",
    ("mejorar", "muy_positiva"): "POS",
    ("mejorar", "positiva"): "NEU",
    ("mejorar", "neutra"): "NEU",
    ("mejorar", "negativa"): "NEG",
    ("mejorar", "muy_negativa"): "NEG",
}

CLASES = ["POS", "NEU", "NEG"]


def _metricas_desde_confusion(y_true: list[str], y_pred: list[str]) -> dict:
    n = len(y_true)
    aciertos = sum(1 for t, p in zip(y_true, y_pred) if t == p)
    accuracy = aciertos / n if n else 0.0

    por_clase = {}
    f1s = []
    for clase in CLASES:
        tp = sum(1 for t, p in zip(y_true, y_pred) if t == clase and p == clase)
        fp = sum(1 for t, p in zip(y_true, y_pred) if t != clase and p == clase)
        fn = sum(1 for t, p in zip(y_true, y_pred) if t == clase and p != clase)
        soporte = sum(1 for t in y_true if t == clase)

        precision = tp / (tp + fp) if (tp + fp) else 0.0
        recall = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
        f1s.append(f1)

        por_clase[clase] = {
            "soporte": soporte,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
        }

    return {
        "n": n,
        "accuracy": round(accuracy, 4),
        "f1_macro": round(sum(f1s) / len(f1s), 4) if f1s else 0.0,
        "por_clase": por_clase,
        "matriz_confusion": {
            t: dict(Counter(p for tt, p in zip(y_true, y_pred) if tt == t))
            for t in CLASES
        },
    }


def metricas_clasificador_sentimiento(tag: str, semilla: int | None = 42) -> dict:
    ruta_contextos = OUTPUT_DIR / f"contextos__{tag}.json"
    ruta_respuestas = OUTPUT_DIR / f"respuestas_manuales__{tag}.json"

    contextos = {c["id"]: c for c in json.loads(Path(ruta_contextos).read_text(encoding="utf-8"))}
    respuestas: dict[str, dict] = json.loads(Path(ruta_respuestas).read_text(encoding="utf-8"))

    comentarios: list[ComentarioEntrada] = []
    meta_por_comentario: list[tuple[str, str]] = []  # (origen, banda) en el mismo orden

    for id_, resp in respuestas.items():
        ctx = contextos.get(id_)
        if ctx is None:
            continue
        banda = ctx["banda_polaridad"]
        curso_key, estudiante_anon_id = id_.split("__", 1)
        base = dict(
            estudiante_anon_id=estudiante_anon_id, curso_key=curso_key,
            docente=ctx["docente"], materia="", periodo="", paralelo="",
        )
        if resp.get("mantener"):
            comentarios.append(ComentarioEntrada(**base, origen="mantener", texto=resp["mantener"]))
            meta_por_comentario.append(("mantener", banda))
        if resp.get("mejorar"):
            comentarios.append(ComentarioEntrada(**base, origen="mejorar", texto=resp["mejorar"]))
            meta_por_comentario.append(("mejorar", banda))

    logger.info("Comentarios cargados para metricas (%s): %d", tag, len(comentarios))

    # banda esperada por (curso_key, estudiante_anon_id, origen) para poder
    # unir contra los SEGMENTOS (que pueden ser varios por comentario)
    banda_por_clave: dict[tuple[str, str, str], str] = {}
    for c, (origen, banda) in zip(comentarios, meta_por_comentario):
        banda_por_clave[(c.curso_key, c.estudiante_anon_id, origen)] = banda

    segmentos = segmentar_comentarios(comentarios)
    logger.info("Segmentos generados: %d", len(segmentos))

    segmentos_clasificados = clasificar_segmentos(segmentos)

    y_true: list[str] = []
    y_pred_final: list[str] = []
    y_pred_bruto: list[str] = []

    for s in segmentos_clasificados:
        clave = (s["curso_key"], s["estudiante_anon_id"], s["origen_pregunta"])
        banda = banda_por_clave.get(clave)
        if banda is None:
            continue
        esperado = SENTIMIENTO_ESPERADO[(s["origen_pregunta"], banda)]
        y_true.append(esperado)
        y_pred_final.append(s["sentimiento_predominante"])
        y_pred_bruto.append(s["sentimiento_bruto_modelo"])

    resultado = {
        "tag": tag,
        "n_segmentos_evaluados": len(y_true),
        "con_regla_institucional": _metricas_desde_confusion(y_true, y_pred_final),
        "modelo_crudo_sin_regla": _metricas_desde_confusion(y_true, y_pred_bruto),
    }
    logger.info(
        "Clasificador de sentimiento (%s, n=%d): accuracy_final=%.4f (F1 macro=%.4f) · "
        "accuracy_bruto=%.4f (F1 macro=%.4f)",
        tag, resultado["n_segmentos_evaluados"],
        resultado["con_regla_institucional"]["accuracy"],
        resultado["con_regla_institucional"]["f1_macro"],
        resultado["modelo_crudo_sin_regla"]["accuracy"],
        resultado["modelo_crudo_sin_regla"]["f1_macro"],
    )
    return resultado


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    argv = sys.argv[1:]
    if len(argv) < 2:
        raise SystemExit("Uso: python validacion_metricas.py [correlacion|sentimiento] <tag>")
    comando, tag = argv[0], argv[1]

    if comando == "correlacion":
        out = correlacion_icu_cuantitativo(tag)
    elif comando == "sentimiento":
        out = metricas_clasificador_sentimiento(tag)
    else:
        raise SystemExit(f"Comando desconocido: {comando}")

    ruta_salida = OUTPUT_DIR / f"metricas_validacion_{comando}__{tag}.json"
    ruta_salida.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))
    logger.info("--> %s", ruta_salida)
