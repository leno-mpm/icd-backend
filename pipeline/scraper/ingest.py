"""Orquesta la extraccion real de SAAC: catalogo de materias de Computacion,
sus cursos (docente/paralelo/periodo) desde 2023, y el detalle + frecuencias
por pregunta de cada uno.

Nota de alcance encontrada en esta corrida: el campo `programa` que devuelve
`paralelos-materia` a veces viene `null` en periodos recientes (ej. 2026),
asi que el filtro de carrera NO se hace por ese campo — se hace por el
prefijo de codigo de materia (`CODIGO_PREFIJO_MATERIAS = "CCPG"`), que es
estable en todos los periodos observados.

Disenado para poder parar y retomar: los archivos .jsonl se escriben
incrementalmente y se saltan los `curso_key` ya presentes si se vuelve a
correr.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Iterable

from config import ANIO_MINIMO, CODIGO_PREFIJO_MATERIAS, RAW_DIR, asegurar_directorios
from preguntas import mapear_pregunta_a_criterio
from scraper import saac_client as sc

logger = logging.getLogger(__name__)


def rutas(tag: str) -> dict[str, Path]:
    """Rutas publicas de los 3 archivos de salida para un `tag` dado —
    para que otros modulos (ej. icu_topsis) no dependan de los helpers
    privados de abajo."""
    return {
        "materias": _materias_path(tag),
        "cursos": _cursos_path(tag),
        "preguntas": _preguntas_path(tag),
    }


def _materias_path(tag: str) -> Path:
    return RAW_DIR / f"materias_computacion__{tag}.json"


def _cursos_path(tag: str) -> Path:
    return RAW_DIR / f"cursos_2023_plus__{tag}.json"


def _preguntas_path(tag: str) -> Path:
    return RAW_DIR / f"preguntas_por_curso__{tag}.jsonl"


def curso_key(curso: dict) -> str:
    return "|".join([
        curso["codigo"], str(curso["paralelo"]), str(curso["anio"]),
        str(curso["termino"]), str(curso["cedula"]),
    ])


def extraer_catalogo_computacion(tag: str = "completo") -> list[dict]:
    """Devuelve [{codigo, materia}, ...] de las materias reales de
    Computacion (prefijo CCPG). Cachea a disco (separado por `tag` para que
    una corrida de validacion con pocas materias no pise el cache de la
    corrida completa, o viceversa)."""
    asegurar_directorios()
    materias_path = _materias_path(tag)
    if materias_path.exists():
        with open(materias_path, encoding="utf-8") as f:
            materias = json.load(f)
        logger.info("Catalogo de materias cargado de cache (%s): %d", tag, len(materias))
        return materias

    materias = sc.listar_todas_materias(CODIGO_PREFIJO_MATERIAS)
    with open(materias_path, "w", encoding="utf-8") as f:
        json.dump(materias, f, ensure_ascii=False, indent=2)
    return materias


def extraer_cursos_recientes(materias: Iterable[dict],
                              anio_minimo: int = ANIO_MINIMO,
                              tag: str = "completo") -> list[dict]:
    """Para cada materia, trae su historico completo de paralelos-docente-
    periodo y filtra por anio >= anio_minimo. Devuelve la lista completa
    (de todas las materias) ya filtrada."""
    asegurar_directorios()
    cursos_path = _cursos_path(tag)
    if cursos_path.exists():
        with open(cursos_path, encoding="utf-8") as f:
            cursos = json.load(f)
        logger.info("Cursos cargados de cache (%s): %d", tag, len(cursos))
        return cursos

    cursos: list[dict] = []
    for materia in materias:
        codigo = materia["codigo"]
        filas = sc.listar_todos_paralelos(codigo)
        recientes = [f for f in filas if _anio_valido(f.get("anio"), anio_minimo)]
        logger.info("%s: %d filas totales, %d desde %d", codigo, len(filas),
                    len(recientes), anio_minimo)
        cursos.extend(recientes)

    with open(cursos_path, "w", encoding="utf-8") as f:
        json.dump(cursos, f, ensure_ascii=False, indent=2)
    return cursos


def _anio_valido(anio_raw, anio_minimo: int) -> bool:
    try:
        return int(anio_raw) >= anio_minimo
    except (TypeError, ValueError):
        return False


def _cursos_ya_procesados(tag: str) -> set[str]:
    preguntas_path = _preguntas_path(tag)
    if not preguntas_path.exists():
        return set()
    procesados = set()
    with open(preguntas_path, encoding="utf-8") as f:
        for linea in f:
            linea = linea.strip()
            if not linea:
                continue
            procesados.add(json.loads(linea)["curso_key"])
    return procesados


def enriquecer_con_preguntas(cursos: list[dict], tag: str = "completo") -> None:
    """Para cada curso, trae `paralelo-detalle` + `paralelo-frecuencias` y
    los deja normalizados (con criterio ya asignado) en
    `preguntas_por_curso__{tag}.jsonl`, un objeto JSON por linea.

    Escribe incrementalmente (append) y salta los cursos ya procesados, asi
    que es seguro de interrumpir y volver a correr.
    """
    asegurar_directorios()
    ya_procesados = _cursos_ya_procesados(tag)
    pendientes = [c for c in cursos if curso_key(c) not in ya_procesados]
    logger.info("Cursos pendientes de detalle/frecuencias: %d (ya hechos: %d)",
                len(pendientes), len(ya_procesados))

    with open(_preguntas_path(tag), "a", encoding="utf-8") as out:
        for i, curso in enumerate(pendientes, start=1):
            ck = curso_key(curso)
            try:
                registro = _procesar_un_curso(curso, ck)
            except Exception:
                logger.exception("Fallo procesando curso %s — se salta, reintentar despues", ck)
                continue
            out.write(json.dumps(registro, ensure_ascii=False) + "\n")
            out.flush()
            if i % 10 == 0:
                logger.info("Progreso: %d/%d cursos procesados", i, len(pendientes))


def _procesar_un_curso(curso: dict, ck: str) -> dict:
    anio, termino = str(curso["anio"]), str(curso["termino"])
    codigo, paralelo, cedula = curso["codigo"], str(curso["paralelo"]), curso["cedula"]

    detalle = sc.detalle_paralelo(anio, termino, codigo, paralelo, cedula)
    frecuencias_raw = sc.frecuencias_paralelo(anio, termino, codigo, paralelo, cedula)

    # Agrupar frecuencias por idpregunta: {idpregunta: {valor: conteo}}
    frecs_por_pregunta: dict[int, dict[str, int]] = {}
    for fila in frecuencias_raw:
        idp = fila["idpregunta"]
        frecs_por_pregunta.setdefault(idp, {})[fila["alternativa"]] = fila["frecuencia"]

    preguntas = []
    instrumentos_vistos = set()
    for item in detalle:
        entrada = mapear_pregunta_a_criterio(item)
        instrumentos_vistos.add(entrada["instrumento"])
        preguntas.append({
            "numero": entrada["numero"],
            "criterio": entrada["criterio"],
            "texto": entrada["texto"],
            "media": item["media"],
            "desviacionestandar": item["desviacionestandar"],
            "porcentaje": item["porcentaje"],
            "frecuencias": frecs_por_pregunta.get(item["idpregunta"], {}),
        })

    return {
        "curso_key": ck,
        "codigo": codigo,
        "paralelo": paralelo,
        "anio": anio,
        "termino": termino,
        "cedula": cedula,
        "evaluados": curso.get("evaluados"),
        "promedio_oficial": curso.get("promedio"),
        "instrumento": instrumentos_vistos.pop() if len(instrumentos_vistos) == 1
        else "mixto:" + ",".join(sorted(instrumentos_vistos)),
        "preguntas": preguntas,
    }


def correr_extraccion_completa(limite_materias: int | None = None,
                                codigos_explicitos: list[str] | None = None) -> None:
    """Punto de entrada principal.

    - `codigos_explicitos`: para validar con materias puntuales que ya se
      sabe que tienen datos recientes (ej. ['CCPG1051']) — util porque el
      catalogo CCPG mezcla codigos viejos de una reforma curricular anterior
      (sin datos desde ~2020) con los codigos vigentes.
    - `limite_materias`: toma las primeras N del catalogo completo (menos
      control sobre si tendran datos recientes, pero sirve para probar la
      paginacion del catalogo en si).

    Ambos casos usan tag='validacion' para no pisar el cache de la corrida
    completa real.
    """
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    es_validacion = limite_materias is not None or codigos_explicitos is not None
    tag = "validacion" if es_validacion else "completo"

    if codigos_explicitos is not None:
        materias = [{"codigo": c, "materia": None} for c in codigos_explicitos]
    else:
        materias = extraer_catalogo_computacion(tag=tag)
        if limite_materias is not None:
            materias = materias[:limite_materias]
            logger.info("Modo validacion: limitando a %d materia(s)", limite_materias)

    cursos = extraer_cursos_recientes(materias, tag=tag)
    enriquecer_con_preguntas(cursos, tag=tag)
    logger.info("Extraccion completa (tag=%s). Ver %s", tag, RAW_DIR)


if __name__ == "__main__":
    import sys

    argv = sys.argv[1:]
    if argv and not argv[0].isdigit():
        correr_extraccion_completa(codigos_explicitos=argv)
    else:
        limite = int(argv[0]) if argv else None
        correr_extraccion_completa(limite_materias=limite)
