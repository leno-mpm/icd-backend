"""Port de `Notebook/ICD_v1/1.Segmentacion_y_Limpieza.ipynb` a modulo
reutilizable (misma logica de regex/segmentacion, validada en ICD_v1 — NO
se reescribe el criterio, solo se adapta de "notebook que lee un xlsx de
Drive" a "funcion que recibe una lista de comentarios en memoria").

Entrada esperada aqui (en vez de `consolidado_evaluacion.xlsx`): las filas
sinteticas de `sintetico/generador_respuestas.py` + sus comentarios de
`sintetico/generador_comentarios.py`, ya que en ICD_v2 el texto abierto es
sintetico (no viene de un Excel real).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

# ---------------------------------------------------------------------------
# 2. Limpieza de fuga semantica (identico a ICD_v1, notebook 1 celda c3)
# ---------------------------------------------------------------------------
PATRONES_FUGA_AFECTIVA = [
    r"\bvalor[oé]\s+(mucho|bastante|much[íi]simo|enormemente)?\s*",
    r"\baprecio\s+(mucho|bastante|much[íi]simo)?\s*",
    r"\bagradezco\s+(mucho|bastante)?\s*(que\s+)?",
    r"\brescato\s+",
    r"\bdestaco\s+",
    r"\bresalto\s+",
    r"\breconozco\s+",
    r"\bme\s+gusta\s+(mucho|bastante)?\s*(que\s+)?",
    r"\bme\s+agrada\s+(mucho|bastante)?\s*(que\s+)?",
    r"\bme\s+encanta\s+(que\s+)?",
    r"\blo que m[áa]s valoro( del (curso|profesor|docente|clase))?\s+es\s+",
    r"\blo que m[áa]s rescato\s+es\s+",
    r"\bun punto (a favor|positivo)\s+es\s+",
    r"\bcomo (aspecto|punto) positivo,?\s*",
    r"\bsin duda,?\s+lo mejor fue\s+",
    r"\bfelicito\s+(al|a la)?\s*(profesor|docente)?\s*(por)?\s*",
    r"\baplaudo\s+",
]
_REGEX_FUGA = [re.compile(p, flags=re.IGNORECASE) for p in PATRONES_FUGA_AFECTIVA]


def limpiar_fuga_afectiva(texto: str) -> str:
    limpio = texto
    for regex in _REGEX_FUGA:
        limpio = regex.sub("", limpio)
    limpio = limpio.strip()
    if limpio:
        limpio = limpio[0].upper() + limpio[1:]
    return limpio if limpio else texto


# ---------------------------------------------------------------------------
# 3. Fusion anaforica y segmentacion (identico a ICD_v1, notebook 1 celda c4)
# ---------------------------------------------------------------------------
_ANAFORAS_ORDENADAS = sorted([
    "esto ayudaria", "eso mejoraria", "eso beneficiaria", "eso ayudaria",
    "fue algo que valore", "fue algo que", "lo valore", "sería de gran",
    "sería un buen", "eso motiva", "eso hace", "con esto", "lo cual",
    "lo que", "creo que", "aquello", "ayudaria", "mejoraria", "valore",
    "valoré", "fue algo", "sería", "esto", "eso",
], key=len, reverse=True)

_PATRON_ANAFORA = re.compile(
    r"^\s*(" + "|".join(re.escape(a) for a in _ANAFORAS_ORDENADAS) + r")\b",
    flags=re.IGNORECASE,
)

CONECTORES = [" pero ", " aunque ", " sin embargo ", " no obstante ", " además de ", " además "]

_nlp_spacy = None


def _cargar_spacy():
    global _nlp_spacy
    if _nlp_spacy is None:
        import spacy
        _nlp_spacy = spacy.load("es_core_news_lg", disable=["ner", "parser"])
        _nlp_spacy.add_pipe("sentencizer")
    return _nlp_spacy


def segmentar_texto(texto) -> list[str]:
    if texto is None or str(texto).strip() == "" or str(texto).strip().lower() == "ninguno":
        return []

    nlp_spacy = _cargar_spacy()
    doc = nlp_spacy(str(texto).strip())
    oraciones_raw = [sent.text.strip() for sent in doc.sents if len(sent.text.strip()) > 0]

    oraciones_fusionadas = []
    for oracion in oraciones_raw:
        es_dependiente = bool(_PATRON_ANAFORA.match(oracion))
        if es_dependiente and oraciones_fusionadas:
            oraciones_fusionadas[-1] += " " + oracion
        else:
            oraciones_fusionadas.append(oracion)

    segmentos_finales = []
    for texto_oracion in oraciones_fusionadas:
        partes = [texto_oracion]
        for conector in CONECTORES:
            nuevas_partes = []
            for p in partes:
                if conector in p.lower():
                    nuevas_partes.extend(p.split(conector))
                else:
                    nuevas_partes.append(p)
            partes = nuevas_partes

        for p in partes:
            p_clean = p.strip().strip(",.").strip()
            if len(p_clean) >= 12:
                segmentos_finales.append(p_clean)

    return segmentos_finales


# ---------------------------------------------------------------------------
# 4. Retiro del cierre anaforico generico (identico a ICD_v1, celda c5)
# ---------------------------------------------------------------------------
def quitar_cierre_generico(segmento: str) -> str:
    oraciones = re.split(r"(?<=[.!?])\s+", segmento.strip())
    if len(oraciones) <= 1:
        return segmento
    nucleo = [oraciones[0]]
    for oracion in oraciones[1:]:
        if _PATRON_ANAFORA.match(oracion.strip()):
            break
        nucleo.append(oracion)
    return " ".join(nucleo).strip()


# ---------------------------------------------------------------------------
# 5. Orquestacion: de comentarios sinteticos a segmentos (adapta la celda
#    c6 de ICD_v1, que ahi iteraba un DataFrame leido de un xlsx)
# ---------------------------------------------------------------------------
@dataclass
class ComentarioEntrada:
    estudiante_anon_id: str
    curso_key: str
    docente: str
    materia: str
    periodo: str
    paralelo: str
    origen: str  # "mantener" | "mejorar"
    texto: str


def segmentar_comentarios(comentarios: Iterable[ComentarioEntrada]) -> list[dict]:
    """Equivalente a la celda c6 de `1.Segmentacion_y_Limpieza.ipynb`, pero
    recibiendo los comentarios ya en memoria (sinteticos) en vez de leerlos
    de `consolidado_evaluacion.xlsx`."""
    segmentos = []
    for c in comentarios:
        for s in segmentar_texto(c.texto):
            texto_sin_cierre = quitar_cierre_generico(s)
            segmentos.append({
                "estudiante_anon_id": c.estudiante_anon_id,
                "curso_key": c.curso_key,
                "periodo": c.periodo,
                "materia": c.materia,
                "paralelo": c.paralelo,
                "docente": c.docente,
                "origen_pregunta": c.origen,
                "texto_segmento": s,
                "texto_limpio_nlp": limpiar_fuga_afectiva(texto_sin_cierre),
                "cierre_recortado": len(texto_sin_cierre) < len(s),
            })
    return segmentos
