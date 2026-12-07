"""Genera filas de encuesta sinteticas (1 fila = 1 estudiante) a partir de
la distribucion REAL de respuestas de SAAC (`paralelo-frecuencias`).

Por que esto no es "data inventada al azar": `frecuencias[valor]` es el
conteo real de cuantos estudiantes de ESE paralelo respondieron exactamente
ESE valor (en la escala 0-5 del instrumento "ESTANDAR 2024" de ESPOL, ver
config.ESCALA_MIN/MAX) a esa pregunta. Reconstruimos esa lista exacta de valores
y la barajamos — asi la media/desviacion de las filas sinteticas coincide
EXACTO con la real (no es una aproximacion estadistica, es el mismo
multiconjunto de valores, solo que no sabemos la asociacion real
estudiante-respuesta porque esa parte no es publica).

Limitacion conocida y deliberada: cada pregunta se baraja de forma
INDEPENDIENTE entre si. Esto significa que no hay correlacion artificial
forzada entre preguntas para un mismo estudiante sintetico (no asumimos que
"el que puso 10 en la pregunta 1 tambien puso 10 en la 2"). El promedio por
pregunta y por paralelo sigue siendo exacto; lo que es sintetico es
unicamente la asociacion fila-a-fila entre preguntas. El promedio de cada
fila sintetica (que se usa para condicionar el tono del comentario generado
en `generador_comentarios.py`) emerge de este sorteo, no se fuerza.
"""
from __future__ import annotations

import logging
import random
import re
from typing import Any

from config import ESCALA_MAX, ESCALA_MIN

logger = logging.getLogger(__name__)

_VALOR_NEUTRO = round((ESCALA_MIN + ESCALA_MAX) / 2)

# La API de SAAC devuelve la alternativa a veces como numero puro ("4") y a
# veces como "4 - Parcialmente de acuerdo" (confirmado: ambos formatos
# conviven incluso dentro del mismo instrumento/periodo). Se extrae siempre
# el entero inicial.
_PATRON_VALOR_ALTERNATIVA = re.compile(r"^\s*(-?\d+)")


def _parsear_valor_alternativa(valor_str: str) -> int:
    m = _PATRON_VALOR_ALTERNATIVA.match(str(valor_str))
    if not m:
        raise ValueError(f"No se pudo extraer un valor numerico de la alternativa: {valor_str!r}")
    return int(m.group(1))


def _expandir_frecuencias(frecuencias: dict[str, int], n_filas: int,
                          rng: random.Random) -> list[int]:
    """Convierte {'0': 0, '6': 1, '7': 2, ...} en una lista de `n_filas`
    enteros que reproduce esa distribucion. Si el total de la distribucion
    real no coincide exactamente con `n_filas` (algunas preguntas tienen
    menos respuestas que `evaluados`), se ajusta por muestreo sin
    reemplazo truncando o volviendo a muestrear del mismo multiconjunto —
    se loggea cuando pasa, para que quede trazable."""
    expandido: list[int] = []
    for valor_str, conteo in frecuencias.items():
        expandido.extend([_parsear_valor_alternativa(valor_str)] * int(conteo))

    total_real = len(expandido)
    if total_real == 0:
        # pregunta sin respuestas registradas para este curso — no se puede
        # reconstruir, se rellena con el punto medio de la escala como ultimo recurso
        logger.warning("Frecuencias vacias, rellenando con valor neutro (%s) x%d",
                       _VALOR_NEUTRO, n_filas)
        return [_VALOR_NEUTRO] * n_filas

    if total_real != n_filas:
        logger.debug("Frecuencias suman %d, se esperaban %d filas — ajustando",
                     total_real, n_filas)
        if total_real > n_filas:
            expandido = rng.sample(expandido, n_filas)
        else:
            faltantes = n_filas - total_real
            expandido.extend(rng.choices(expandido, k=faltantes))

    rng.shuffle(expandido)
    return expandido


def generar_filas_sinteticas(registro_curso: dict[str, Any],
                              semilla: int | None = None) -> list[dict[str, Any]]:
    """`registro_curso` es un objeto de `preguntas_por_curso__*.jsonl`
    (ver scraper/ingest.py). Devuelve una lista de `evaluados` filas:
    [{"estudiante_anon_id": "...", "respuestas": {criterio: {numero: valor}},
      "promedio_fila": float}, ...]
    """
    n_filas = registro_curso.get("evaluados") or 0
    if n_filas <= 0:
        logger.warning("Curso %s sin 'evaluados' valido, se omite",
                       registro_curso.get("curso_key"))
        return []

    rng = random.Random(semilla if semilla is not None else registro_curso["curso_key"])

    # claves de pregunta SIEMPRE como string: estas filas se persisten como
    # JSON entre este paso y el de comentarios, y JSON fuerza claves de
    # dict a string al recargarlas — mantenerlo string desde el inicio
    # evita bugs de "int en memoria vs string tras round-trip".
    columnas: dict[str, list[int]] = {}
    criterio_por_numero: dict[str, str] = {}
    for pregunta in registro_curso["preguntas"]:
        numero = str(pregunta["numero"])
        criterio_por_numero[numero] = pregunta["criterio"]
        columnas[numero] = _expandir_frecuencias(pregunta["frecuencias"], n_filas, rng)

    filas = []
    curso_key = registro_curso["curso_key"]
    for i in range(n_filas):
        respuestas = {numero: columnas[numero][i] for numero in columnas}
        promedio_fila = sum(respuestas.values()) / len(respuestas)
        filas.append({
            "estudiante_anon_id": f"{curso_key}#{i:03d}",
            "curso_key": curso_key,
            "respuestas": respuestas,  # {numero_pregunta: valor 0-10}
            "criterio_por_numero": criterio_por_numero,
            "promedio_fila": promedio_fila,
        })
    return filas
