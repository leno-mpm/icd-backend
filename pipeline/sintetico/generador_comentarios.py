"""Genera los comentarios abiertos sinteticos ("mantener"/"mejorar") que no
existen publicamente en SAAC, usando un LLM, con el tono condicionado al
`promedio_fila` de cada estudiante sintetico (ver generador_respuestas.py)
relativo al promedio del paralelo completo.

Requiere `GEMINI_API_KEY` en el entorno (capa gratuita de aistudio.google.com).
Si no esta configurada, cae a un modo "plantilla" (frases fijas por rango de
polaridad) para que el resto del pipeline (NLP/ICU/TOPSIS) se pueda probar
sin costo ni dependencia externa — pero ese modo NO debe usarse para el
entregable final, solo para pruebas (ver README.md de este folder).
"""
from __future__ import annotations

import logging
import random
import time
from dataclasses import dataclass
from typing import Any

from config import ESCALA_MAX, ESCALA_MIN, LLM_MAX_COMENTARIOS_POR_CORRIDA, LLM_MODEL_COMENTARIOS

logger = logging.getLogger(__name__)

try:
    from google import genai
except ImportError:  # el paquete es opcional si se usa solo el modo plantilla
    genai = None

# La capa gratuita de Gemini devuelve 503/errores de conexion con cierta
# frecuencia bajo carga — casi la mitad de las llamadas fallaron en una
# corrida real sin reintentos (ver sesion 2026-12-10). Backoff lineal simple.
REINTENTOS_LLM = 3
ESPERA_BASE_REINTENTO_SEGUNDOS = 2.0


# RECALIBRADO (sesion 2026-12-10/11) tras validar contra datos reales: la
# version original comparaba solo la posicion relativa de cada estudiante
# dentro de SU PROPIO paralelo (delta vs promedio_paralelo). Por la ley de
# los grandes numeros (promedio de 15 preguntas), casi todos los estudiantes
# sinteticos caen cerca del promedio de su clase — en una corrida real
# (14 cursos, 469 filas) eso dio 453 "neutra" y 0 "positiva"/"muy_positiva",
# sin importar que esos cursos reales tuvieran promedios oficiales de
# 95-99%. La relativa por si sola no distingue "una clase excelente" de
# "una clase mediocre": en ambas, la mayoria de estudiantes quedan cerca de
# SU promedio. La señal principal ahora es el NIVEL ABSOLUTO en la escala
# (que tan bueno es el profesor en terminos reales); la posicion relativa
# dentro del paralelo queda como matiz secundario.
_RANGO_ESCALA = ESCALA_MAX - ESCALA_MIN
NIVEL_MUY_POSITIVO = 0.90
NIVEL_POSITIVO = 0.75
NIVEL_NEUTRO = 0.55
NIVEL_NEGATIVO = 0.35
BANDA_NEGATIVA_RELATIVA = -0.3 * _RANGO_ESCALA  # matiz: ¿quedo bajo su propia clase?


def _banda_polaridad(promedio_fila: float, promedio_paralelo: float) -> str:
    nivel = (promedio_fila - ESCALA_MIN) / _RANGO_ESCALA
    delta_relativo = promedio_fila - promedio_paralelo

    if nivel >= NIVEL_MUY_POSITIVO:
        return "muy_positiva" if delta_relativo >= 0 else "positiva"
    if nivel >= NIVEL_POSITIVO:
        return "positiva" if delta_relativo >= BANDA_NEGATIVA_RELATIVA else "neutra"
    if nivel >= NIVEL_NEUTRO:
        return "neutra"
    if nivel >= NIVEL_NEGATIVO:
        return "negativa"
    return "muy_negativa"


@dataclass
class ContextoComentario:
    materia_nombre: str
    docente_nombre: str
    criterios_altos: list[str]  # criterios donde esta fila puntuo por encima de su propio promedio
    criterios_bajos: list[str]  # criterios donde puntuo por debajo
    banda_polaridad: str


def construir_contexto(fila: dict[str, Any], promedio_paralelo: float,
                        materia_nombre: str, docente_nombre: str) -> ContextoComentario:
    respuestas = fila["respuestas"]
    criterio_por_numero = fila["criterio_por_numero"]
    promedio_fila = fila["promedio_fila"]

    # claves de pregunta son string (ver nota en generador_respuestas.py)
    por_criterio: dict[str, list[int]] = {}
    for numero, valor in respuestas.items():
        criterio = criterio_por_numero[str(numero)]
        por_criterio.setdefault(criterio, []).append(valor)
    medias_criterio = {c: sum(v) / len(v) for c, v in por_criterio.items()}

    altos = [c for c, m in medias_criterio.items() if m > promedio_fila + 0.5]
    bajos = [c for c, m in medias_criterio.items() if m < promedio_fila - 0.5]

    return ContextoComentario(
        materia_nombre=materia_nombre,
        docente_nombre=docente_nombre,
        criterios_altos=altos,
        criterios_bajos=bajos,
        banda_polaridad=_banda_polaridad(promedio_fila, promedio_paralelo),
    )


_NOMBRES_CRITERIO_LEGIBLE = {
    "Planificacion_Curso": "la planificación del curso y el cumplimiento del contenido",
    "Proceso_Ensenanza_Aprendizaje": "la forma de enseñar y fomentar el aprendizaje autónomo",
    "Evaluacion_Retroalimentacion": "la claridad de la evaluación y la retroalimentación",
    "Gestion_Aula_Comportamiento": "el trato y respeto hacia los estudiantes",
    "Satisfaccion_Estudiante": "qué tan involucrador e interesante resulta el curso",
}


def _prompt_llm(ctx: ContextoComentario) -> str:
    altos_txt = ", ".join(_NOMBRES_CRITERIO_LEGIBLE.get(c, c) for c in ctx.criterios_altos) or "ninguno en particular"
    bajos_txt = ", ".join(_NOMBRES_CRITERIO_LEGIBLE.get(c, c) for c in ctx.criterios_bajos) or "ninguno en particular"

    return f"""Eres un estudiante universitario ecuatoriano que acaba de llenar la
encuesta de heteroevaluación docente de su materia "{ctx.materia_nombre}",
dictada por el profesor {ctx.docente_nombre}.

Tu experiencia general con este docente fue: {ctx.banda_polaridad.replace('_', ' ')}.
Los aspectos donde el docente destacó más (relativo al resto) son: {altos_txt}.
Los aspectos donde destacó menos son: {bajos_txt}.

Escribe DOS respuestas breves (1-2 frases cada una, en español coloquial de
estudiante universitario ecuatoriano, sin formalismos de encuesta oficial):

1. "mantener": qué debería mantener el docente (enfocado en sus fortalezas)
2. "mejorar": qué debería mejorar (enfocado en sus debilidades) — si la
   experiencia fue "muy_positiva" esta respuesta puede ser breve o casi
   vacía ("nada que mejorar", "seguir así"), no inventes una crítica dura
   que no calce con una experiencia positiva.

Responde SOLO en este formato exacto, sin texto adicional:
MANTENER: <texto>
MEJORAR: <texto>"""


def _parsear_respuesta_llm(texto: str) -> tuple[str, str]:
    mantener, mejorar = "", ""
    for linea in texto.splitlines():
        linea = linea.strip()
        if linea.upper().startswith("MANTENER:"):
            mantener = linea.split(":", 1)[1].strip()
        elif linea.upper().startswith("MEJORAR:"):
            mejorar = linea.split(":", 1)[1].strip()
    return mantener, mejorar


class GeneradorComentarios:
    def __init__(self, api_key: str | None, modelo: str = LLM_MODEL_COMENTARIOS,
                 limite_por_corrida: int = LLM_MAX_COMENTARIOS_POR_CORRIDA):
        self.modelo = modelo
        self.limite_por_corrida = limite_por_corrida
        self._generados_esta_corrida = 0
        self._cliente = None
        if api_key and genai is not None:
            self._cliente = genai.Client(api_key=api_key)
        elif api_key and genai is None:
            logger.warning("GEMINI_API_KEY configurada pero falta 'pip install google-genai' "
                           "— usando modo plantilla")
        else:
            logger.warning("Sin GEMINI_API_KEY — usando modo PLANTILLA (solo para pruebas, "
                           "ver README.md). Los comentarios NO se deben tomar como entregable final.")

    def generar(self, ctx: ContextoComentario) -> tuple[str, str]:
        if self._cliente is None:
            return _comentario_plantilla(ctx)

        if self._generados_esta_corrida >= self.limite_por_corrida:
            logger.info("Limite de %d comentarios LLM alcanzado en esta corrida, "
                       "usando plantilla para el resto", self.limite_por_corrida)
            return _comentario_plantilla(ctx)

        ultimo_error: Exception | None = None
        for intento in range(1, REINTENTOS_LLM + 1):
            try:
                respuesta = self._cliente.models.generate_content(
                    model=self.modelo,
                    contents=_prompt_llm(ctx),
                )
                texto = respuesta.text
                self._generados_esta_corrida += 1
                mantener, mejorar = _parsear_respuesta_llm(texto)
                if not mantener and not mejorar:
                    logger.warning("Respuesta LLM no parseable, usando plantilla: %r", texto[:200])
                    return _comentario_plantilla(ctx)
                return mantener, mejorar
            except Exception as exc:  # 503/conexion son comunes en la capa gratuita, reintentar
                ultimo_error = exc
                if intento < REINTENTOS_LLM:
                    espera = ESPERA_BASE_REINTENTO_SEGUNDOS * intento
                    logger.warning("LLM fallo (intento %d/%d): %s — reintentando en %.1fs",
                                   intento, REINTENTOS_LLM, exc, espera)
                    time.sleep(espera)

        logger.error("LLM fallo tras %d intentos (%s), usando plantilla para esta fila",
                     REINTENTOS_LLM, ultimo_error)
        return _comentario_plantilla(ctx)


# ---------------------------------------------------------------------------
# Modo plantilla (fallback de pruebas, sin costo ni dependencia externa)
# ---------------------------------------------------------------------------
_PLANTILLAS_MANTENER = {
    "muy_positiva": ["Explica súper claro, se nota que le gusta enseñar.",
                     "Siempre dispuesto a ayudar, excelente profe."],
    "positiva": ["Buena organización de las clases.",
                 "Se preocupa porque entendamos el tema."],
    "neutra": ["Cumple con dar la materia.", "Normal, sin quejas grandes."],
    "negativa": ["Al menos responde cuando uno pregunta.",
                 "Conoce el tema aunque explique poco."],
    "muy_negativa": ["Nada que destacar sinceramente."],
}
_PLANTILLAS_MEJORAR = {
    "muy_positiva": ["Nada que mejorar, seguir así.", ""],
    "positiva": ["Podría dar más ejemplos prácticos.", "Un poco más de retroalimentación en las tareas."],
    "neutra": ["Podría explicar con más calma algunos temas.", "Faltó más interacción en clase."],
    "negativa": ["Las clases se sienten desorganizadas.", "Debería explicar con más claridad."],
    "muy_negativa": ["No explica bien y cuesta mucho entenderle.",
                     "Muy poco respeto hacia los estudiantes."],
}


def _comentario_plantilla(ctx: ContextoComentario) -> tuple[str, str]:
    rng = random.Random(ctx.banda_polaridad + "".join(ctx.criterios_altos + ctx.criterios_bajos))
    mantener = rng.choice(_PLANTILLAS_MANTENER[ctx.banda_polaridad])
    mejorar = rng.choice(_PLANTILLAS_MEJORAR[ctx.banda_polaridad])
    return mantener, mejorar
