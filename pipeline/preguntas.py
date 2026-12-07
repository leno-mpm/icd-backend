"""Mapeo de las preguntas oficiales de heteroevaluacion de ESPOL (SAAC) a
los 5 criterios Likert del modelo ICD (mismos nombres que en
`Notebook/ICD_v1/3.Construccion_ICU_y_Matriz_TOPSIS.ipynb`, para poder
reusar la logica de AHP/TOPSIS sin tocarla).

IMPORTANTE - hallazgo de la validacion con datos reales: ESPOL ha usado
VARIAS versiones del instrumento a lo largo del tiempo. Se investigaron 3:

1. "ESTANDAR 2024" (instrumento VIGENTE, 2024-2026 en adelante — este es el
   unico dentro del alcance real de ICD_v2, ver ANIO_MINIMO en config.py):
   15 preguntas, escala 0-5, y la propia API ya devuelve el campo `area` con
   el nombre de categoria (ej. "Planificación del Curso") — practicamente
   identico a los 5 criterios del proyecto. Para este caso NO hace falta
   adivinar nada: se normaliza `area` y se mapea directo.
2. Instrumento de 2023: 14 preguntas, con un area "Uso de la Tecnología" en
   vez de un equivalente a "Gestión del Aula y Comportamiento" — por eso
   2023 quedo FUERA del alcance (decision tomada con el usuario tras este
   hallazgo): esas filas dejarian una columna del TOPSIS vacia.
3. Instrumento legacy (visto en CCPG1004 2017-2019, fuera de alcance): 8
   preguntas, escala 0-10, SIN campo `area` util. Se dejo el matching por
   TEXTO (`PREGUNTAS_OFICIALES` mas abajo) como fallback por si en el futuro
   se decide ampliar el alcance hacia atras, pero HOY no se ejecuta porque
   ANIO_MINIMO=2024 ya filtra esos periodos antes de llegar aqui.

`mapear_pregunta_a_criterio` intenta primero por `area` (instrumento 2024+)
y cae al matching de texto (instrumento legacy) si el area no es reconocida
— y lanza error si tampoco matchea eso, en vez de adivinar.
"""
from __future__ import annotations

import re
import unicodedata

# Mismos 5 criterios + ICU que usa ICD_v1 (ver Notebook/ICD_v1/README.md).
CRITERIO_PLANIFICACION = "Planificacion_Curso"
CRITERIO_PROCESO_ENSENANZA = "Proceso_Ensenanza_Aprendizaje"
CRITERIO_EVALUACION_RETRO = "Evaluacion_Retroalimentacion"
CRITERIO_GESTION_AULA = "Gestion_Aula_Comportamiento"
CRITERIO_SATISFACCION = "Satisfaccion_Estudiante"

CRITERIOS_LIKERT = [
    CRITERIO_PLANIFICACION,
    CRITERIO_PROCESO_ENSENANZA,
    CRITERIO_EVALUACION_RETRO,
    CRITERIO_GESTION_AULA,
    CRITERIO_SATISFACCION,
]

# Texto canonico tal como aparece HOY en `paralelo-detalle` para CCPG1004
# 2019-2S (ver sesion de investigacion). Se usa solo como ancla de matching,
# normalizado (sin tildes/mayusculas) y recortado a un prefijo estable, por
# si el texto completo varia levemente entre periodos (p. ej. erratas como
# "relaciòn" con tilde grave en el dato real).
PREGUNTAS_OFICIALES = [
    {
        "numero": 1,
        "texto": "Explica con claridad las políticas y los objetivos de aprendizaje, "
        "cumpliendo con los contenidos de la materia.",
        "prefijo_match": "explica con claridad las politicas y los objetivos de aprendizaje",
        "criterio": CRITERIO_PLANIFICACION,
    },
    {
        "numero": 2,
        "texto": "Desarrolla en orden lo planificado para la ejecución de las actividades "
        "académicas, distribuyendo adecuadamente el tiempo en clase.",
        "prefijo_match": "desarrolla en orden lo planificado para la ejecucion",
        "criterio": CRITERIO_PLANIFICACION,
    },
    {
        "numero": 3,
        "texto": "Establece y cumple la relación entre los resultados de aprendizaje de "
        "la materia y los de la carrera.",
        "prefijo_match": "establece y cumple la relacion entre los resultados de aprendizaje",
        "criterio": CRITERIO_PLANIFICACION,
    },
    {
        "numero": 4,
        "texto": "Explica previamente los criterios que utiliza para calificar las "
        "actividades que realizan los estudiantes y analiza con ellos sus "
        "calificaciones obtenidas.",
        "prefijo_match": "explica previamente los criterios que utiliza para calificar",
        "criterio": CRITERIO_EVALUACION_RETRO,
    },
    {
        "numero": 5,
        "texto": "Aplica instrumentos para la evaluación que miden los objetivos de "
        "aprendizaje del curso y utiliza los resultados para mejorar la "
        "comprensión de contenidos.",
        "prefijo_match": "aplica instrumentos para la evaluacion que miden los objetivos",
        "criterio": CRITERIO_EVALUACION_RETRO,
    },
    {
        "numero": 6,
        "texto": "Desarrolla actividades que fomentan el aprendizaje autónomo y "
        "colaborativo de los estudiantes, demostrando disposición para "
        "monitorearlos presencialmente, a través del SIDWeb o de otros medios.",
        "prefijo_match": "desarrolla actividades que fomentan el aprendizaje autonomo",
        "criterio": CRITERIO_PROCESO_ENSENANZA,
    },
    {
        "numero": 7,
        "texto": "Me involucra activamente en el desarrollo de las actividades "
        "académicas, manteniendo mi interés y estimulando mi aprendizaje.",
        "prefijo_match": "me involucra activamente en el desarrollo de las actividades",
        "criterio": CRITERIO_SATISFACCION,
    },
    {
        "numero": 8,
        "texto": "Es cordial y respetuoso con los estudiantes.",
        "prefijo_match": "es cordial y respetuoso con los estudiantes",
        "criterio": CRITERIO_GESTION_AULA,
    },
]


# Nombres de `area` tal como los devuelve el instrumento "ESTANDAR 2024"
# (confirmado con datos reales de CCPG1051, 2026-1S). Se normalizan para el
# match (sin tildes/mayusculas).
AREAS_INSTRUMENTO_2024 = {
    "planificacion del curso": CRITERIO_PLANIFICACION,
    "proceso de ensenanza/aprendizaje": CRITERIO_PROCESO_ENSENANZA,
    "evaluacion y retroalimentacion": CRITERIO_EVALUACION_RETRO,
    "gestion del aula y comportamiento": CRITERIO_GESTION_AULA,
    "satisfaccion del estudiante": CRITERIO_SATISFACCION,
}


def normalizar_texto(texto: str) -> str:
    """minusculas, sin tildes, espacios colapsados — para matching robusto."""
    texto = texto.strip().lower()
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = re.sub(r"\s+", " ", texto)
    return texto


def mapear_pregunta_a_criterio(item_pregunta: dict) -> dict:
    """Devuelve {"criterio": ..., "numero": ..., "texto": ...} para un item
    de `paralelo-detalle` (que trae al menos 'pregunta', y en el
    instrumento nuevo tambien 'area' e 'idpregunta').

    Intenta primero por `area` (instrumento 2024+, confiable porque lo
    etiqueta la propia ESPOL). Si no hay area reconocida, cae al matching
    de texto contra el instrumento viejo (8 preguntas, 2019 y antes).

    Lanza ValueError si no matchea ninguna — preferible a mapear mal en
    silencio y contaminar el ICU/TOPSIS con un criterio equivocado.
    """
    area = item_pregunta.get("area")
    if area:
        criterio = AREAS_INSTRUMENTO_2024.get(normalizar_texto(area))
        if criterio is not None:
            return {
                "criterio": criterio,
                "numero": item_pregunta.get("idpregunta"),
                "texto": item_pregunta["pregunta"],
                "instrumento": "2024",
            }

    normalizado = normalizar_texto(item_pregunta["pregunta"])
    for entrada in PREGUNTAS_OFICIALES:
        if normalizado.startswith(entrada["prefijo_match"]):
            return {
                "criterio": entrada["criterio"],
                "numero": entrada["numero"],
                "texto": item_pregunta["pregunta"],
                "instrumento": "legacy_2019",
            }

    raise ValueError(
        "No se pudo mapear la pregunta a ningun criterio conocido (ni por "
        f"area ni por texto legacy). area={area!r} "
        f"texto={item_pregunta.get('pregunta')!r}. "
        "Puede ser que ESPOL haya cambiado el instrumento otra vez — revisar "
        "preguntas.py."
    )
