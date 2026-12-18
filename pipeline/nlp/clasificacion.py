"""Port de `Notebook/ICD_v1/2.NLP.ipynb` a modulo reutilizable (mismo
modelo, mismas 6 dimensiones de Marsh, mismos umbrales — NO se reescribe el
criterio, solo se adapta de "notebook que lee/escribe CSV en Drive" a
"funcion que recibe/devuelve listas de dicts en memoria").

Requiere `transformers` + `torch`, y descarga ~2 modelos preentrenados
(RoBERTuito sentiment + bert-base-spanish-wwm-cased-xnli) la primera vez
que se usa — pesado, pensado para correr donde haya GPU o al menos tiempo
de sobra, no para iterar rapido en cada cambio de codigo.
"""
from __future__ import annotations

import re

from tqdm import tqdm

# ---------------------------------------------------------------------------
# 2. Micro-etiquetas -> 6 dimensiones Marsh (1984) — identico a ICD_v1
# ---------------------------------------------------------------------------
MAPEO_CATEGORIAS = {
    "claridad al explicar los temas": "claridad",
    "facilidad para entender la clase": "claridad",
    "dominio del tema que dicta": "claridad",
    "forma sencilla de explicar temas complejos": "claridad",
    "conectar la teoria con ejemplos practicos": "claridad",
    "manera dinamica de dictar la clase": "claridad",

    "organizacion del programa de la asignatura": "organizacion",
    "orden con el que presenta los contenidos": "organizacion",
    "distribucion de los temas a lo largo del semestre": "organizacion",
    "variedad de material y recursos didacticos": "organizacion",
    "puntualidad al iniciar y terminar las clases": "organizacion",
    "cumplimiento del cronograma y los horarios": "organizacion",
    "uso constante del aula virtual": "organizacion",
    "estructura del syllabus desde el inicio del curso": "organizacion",

    "retroalimentacion oportuna sobre las tareas": "calificaciones_retroalimentacion",
    "rapidez para revisar y corregir trabajos": "calificaciones_retroalimentacion",
    "objetividad al momento de calificar": "calificaciones_retroalimentacion",
    "claridad de los criterios de evaluacion y el calculo de notas": "calificaciones_retroalimentacion",
    "justicia al calificar los trabajos": "calificaciones_retroalimentacion",
    "agilidad en la entrega de calificaciones": "calificaciones_retroalimentacion",

    "rapidez para responder correos electronicos": "comunicacion",
    "uso de canales institucionales para avisos": "comunicacion",
    "aviso anticipado de cambios de horario": "comunicacion",
    "actividades grupales y participacion en clase": "comunicacion",

    "trato respetuoso hacia los estudiantes": "respeto",
    "ambiente de confianza dentro del aula": "respeto",
    "paciencia para resolver dudas de los estudiantes": "respeto",
    "empatia ante problemas personales de los estudiantes": "respeto",
    "atencion a inquietudes fuera del horario de clase": "respeto",

    "cantidad de trabajo autonomo fuera de clase": "carga_academica",
    "relacion entre las tareas asignadas y el tiempo disponible": "carga_academica",
    "nivel de dificultad de los temas del curso": "carga_academica",
    "ritmo de avance de la clase": "carga_academica",
}

micro_etiquetas = list(MAPEO_CATEGORIAS.keys())

CATEGORIAS_MAESTRAS = [
    "claridad", "organizacion", "calificaciones_retroalimentacion",
    "comunicacion", "respeto", "carga_academica",
]

NOMBRES_FINALES = {
    "claridad": "claridad",
    "organizacion": "organización",
    "calificaciones_retroalimentacion": "calificaciones_retroalimentacion",
    "comunicacion": "comunicación",
    "respeto": "respeto",
    "carga_academica": "carga académica",
}

# ---------------------------------------------------------------------------
# 3. Parametros de decision — identico a ICD_v1 (recalibrar si hace falta
#    con el notebook auxiliar de pruebas de umbral, cuando exista para v2)
# ---------------------------------------------------------------------------
UMBRAL_CORTE = 0.40
MARGEN_DECISION = 0.08
PESO_ZEROSHOT = 0.65
PESO_LEXICO = 0.35
BATCH_SIZE = 32

# ---------------------------------------------------------------------------
# 4. Prior lexico por categoria — identico a ICD_v1
# ---------------------------------------------------------------------------
LEXICO_CATEGORIAS = {
    "claridad": [r"explic\w*", r"entend\w*", r"domin\w+ del tema", r"ejempl\w* pr[áa]ctic\w*", r"clar[oa]s?", r"claridad"],
    "organizacion": [r"aula virtual", r"puntual\w*", r"cronograma", r"syllabus", r"horario", r"orden(?:ad\w*)?", r"material(?:es)?"],
    "calificaciones_retroalimentacion": [r"calific\w*", r"\bnotas?\b", r"retroalimentaci[óo]n", r"corri?g\w* (?:las |los )?(?:tareas|trabajos)", r"revis\w* (?:las |los )?(?:tareas|trabajos)", r"objetiv\w*"],
    "comunicacion": [r"correos?", r"mensajes?", r"whatsapp", r"canales? institucional\w*", r"avis[ao]r?\w*"],
    "respeto": [r"\btrato\b", r"respeto\w*", r"empat[íi]a", r"paciencia", r"confianza", r"human\w*"],
    "carga_academica": [r"carga (?:acad[ée]mica|de trabajo)", r"\btareas?\b", r"\btiempo\b", r"dificultad", r"dif[íi]cil(?:es)?", r"exigente"],
}
_REGEX_LEXICO = {
    cat: [re.compile(p, flags=re.IGNORECASE) for p in patrones]
    for cat, patrones in LEXICO_CATEGORIAS.items()
}


def prior_lexico(texto_limpio_lower: str) -> dict:
    return {
        cat: 1.0 if any(r.search(texto_limpio_lower) for r in regs) else 0.0
        for cat, regs in _REGEX_LEXICO.items()
    }


# ---------------------------------------------------------------------------
# 5. Regla institucional sobre el sentimiento — identico a ICD_v1
# ---------------------------------------------------------------------------
def aplicar_regla_institucional(label: str, origen: str) -> str:
    if origen == "mejorar" and label == "POS":
        return "NEU"
    if origen == "mantener" and label == "NEG":
        return "POS"
    return label


# ---------------------------------------------------------------------------
# Carga perezosa de los modelos HF (pesados — una sola vez por proceso)
# ---------------------------------------------------------------------------
_classifier_sentiment = None
_classifier_zero_shot = None


def _cargar_modelos():
    global _classifier_sentiment, _classifier_zero_shot
    if _classifier_sentiment is None:
        import torch
        from transformers import pipeline

        device = 0 if torch.cuda.is_available() else -1
        _classifier_sentiment = pipeline(
            "sentiment-analysis",
            model="pysentimiento/robertuito-sentiment-analysis",
            device=device,
        )
        _classifier_zero_shot = pipeline(
            "zero-shot-classification",
            model="Recognai/bert-base-spanish-wwm-cased-xnli",
            device=device,
        )
    return _classifier_sentiment, _classifier_zero_shot


def clasificar_segmentos(segmentos: list[dict]) -> list[dict]:
    """Recibe la salida de `nlp.segmentacion.segmentar_comentarios` (lista
    de dicts con al menos 'texto_segmento', 'texto_limpio_nlp',
    'origen_pregunta') y le agrega, por cada segmento, las mismas columnas
    que exportaba `2.NLP.ipynb`: sentimiento + las 6 dimensiones + metadata
    de confianza/margen para poder auditar/recalibrar despues."""
    if not segmentos:
        return []

    classifier_sentiment, classifier_zero_shot = _cargar_modelos()

    textos_originales = [s["texto_segmento"] for s in segmentos]
    textos_limpios = [s["texto_limpio_nlp"] for s in segmentos]
    origenes = [s["origen_pregunta"] for s in segmentos]

    # Paso 1: sentimiento (texto original) + regla institucional
    resultados_sentimiento = []
    for i in tqdm(range(0, len(textos_originales), BATCH_SIZE), desc="sentimiento"):
        batch_textos = textos_originales[i:i + BATCH_SIZE]
        batch_origenes = origenes[i:i + BATCH_SIZE]
        preds = classifier_sentiment(batch_textos)
        for p, origen in zip(preds, batch_origenes):
            lbl = aplicar_regla_institucional(p["label"], origen)
            num_val = 1 if lbl == "POS" else (-1 if lbl == "NEG" else 0)
            resultados_sentimiento.append({
                "sentimiento_predominante": lbl,
                "sentimiento_valor": num_val,
                # label crudo del modelo, ANTES de la regla institucional —
                # se guarda para poder auditar cuanto aporta la regla (ver
                # validacion_metricas.py), no se usa en el resto del pipeline.
                "sentimiento_bruto_modelo": p["label"],
            })

    # Paso 2: zero-shot hibrido (texto limpio)
    resultados_criterios = []
    for i in tqdm(range(0, len(textos_limpios), BATCH_SIZE), desc="zero-shot"):
        batch = textos_limpios[i:i + BATCH_SIZE]
        preds = classifier_zero_shot(
            batch, candidate_labels=micro_etiquetas, multi_label=True,
            hypothesis_template="Este texto evalúa {}.",
        )
        for texto_limpio, p in zip(batch, preds):
            score_zeroshot = {cat: 0.0 for cat in CATEGORIAS_MAESTRAS}
            for etiqueta, score in zip(p["labels"], p["scores"]):
                cat = MAPEO_CATEGORIAS[etiqueta]
                score_zeroshot[cat] = max(score_zeroshot[cat], score)

            score_lexico = prior_lexico(texto_limpio.lower())
            score_final = {
                cat: PESO_ZEROSHOT * score_zeroshot[cat] + PESO_LEXICO * score_lexico[cat]
                for cat in CATEGORIAS_MAESTRAS
            }

            ranking = sorted(score_final.items(), key=lambda kv: kv[1], reverse=True)
            top1_cat, top1_score = ranking[0]
            top2_score = ranking[1][1]
            margen = top1_score - top2_score

            fila_binaria = {cat: 0 for cat in CATEGORIAS_MAESTRAS}
            clasificado = 0
            if top1_score >= UMBRAL_CORTE and margen >= MARGEN_DECISION:
                fila_binaria[top1_cat] = 1
                clasificado = 1

            fila_binaria["categoria_top1"] = top1_cat
            fila_binaria["confianza_top1"] = round(top1_score, 3)
            fila_binaria["margen_decision"] = round(margen, 3)
            fila_binaria["clasificado"] = clasificado
            resultados_criterios.append(fila_binaria)

    salida = []
    for seg, sent, crit in zip(segmentos, resultados_sentimiento, resultados_criterios):
        fila = dict(seg)
        fila.update(sent)
        for cat in CATEGORIAS_MAESTRAS:
            fila[NOMBRES_FINALES[cat]] = crit[cat]
        fila["categoria_top1"] = crit["categoria_top1"]
        fila["confianza_top1"] = crit["confianza_top1"]
        fila["margen_decision"] = crit["margen_decision"]
        fila["clasificado"] = crit["clasificado"]
        salida.append(fila)
    return salida
