"""Flujo alternativo a `GeneradorComentarios` para cuando no hay (o no
conviene gastar) un LLM pago ni cuota gratuita suficiente: en vez de llamar
a una API, se exportan los "contextos" (sin texto, sin IA) para que Claude
los redacte directamente en la conversacion, y luego se re-arma la matriz
de decision con esas respuestas en vez de llamar a `GeneradorComentarios`.

Uso:
    1. `exportar_contextos(tag, ruta_salida)` -> JSON con un contexto por
       fila sintetica (id estable + materia/docente/banda/criterios).
    2. Claude redacta manualmente mantener/mejorar para cada id y los
       guarda en otro JSON: {id: {"mantener": ..., "mejorar": ...}}.
    3. `construir_matriz_con_respuestas_manuales(tag, ruta_respuestas)` -
       corre el mismo NLP/ICU/TOPSIS que el flujo normal, pero con esas
       respuestas en vez de las de un LLM.
"""
from __future__ import annotations

import json
import logging
from collections import defaultdict
from pathlib import Path
from typing import Any

from icu_topsis.construir_matriz import cargar_cursos_y_registros, construir_componente_cuantitativa
from sintetico.generador_comentarios import construir_contexto
from sintetico.generador_respuestas import generar_filas_sinteticas

logger = logging.getLogger(__name__)


def _docente_nombre(curso: dict) -> str:
    return f"{curso.get('nombres', '')} {curso.get('apellidos', '')}".strip()


def exportar_contextos(tag: str, ruta_salida: str, semilla: int | None = 42) -> int:
    cursos_por_key, registros = cargar_cursos_y_registros(tag)
    contextos: list[dict[str, Any]] = []

    for registro in registros:
        filas_sinteticas = generar_filas_sinteticas(registro, semilla=semilla)
        if not filas_sinteticas:
            continue
        promedio_paralelo = sum(f["promedio_fila"] for f in filas_sinteticas) / len(filas_sinteticas)
        curso = cursos_por_key[registro["curso_key"]]
        docente_nombre = _docente_nombre(curso)
        materia_nombre = curso.get("materia") or registro["codigo"]

        for fila_est in filas_sinteticas:
            ctx = construir_contexto(fila_est, promedio_paralelo, materia_nombre, docente_nombre)
            id_ = f"{registro['curso_key']}__{fila_est['estudiante_anon_id']}"
            contextos.append({
                "id": id_,
                "docente": docente_nombre,
                "materia_nombre": materia_nombre,
                "banda_polaridad": ctx.banda_polaridad,
                "criterios_altos": ctx.criterios_altos,
                "criterios_bajos": ctx.criterios_bajos,
            })

    Path(ruta_salida).write_text(json.dumps(contextos, ensure_ascii=False, indent=1), encoding="utf-8")
    logger.info("Contextos exportados: %d -> %s", len(contextos), ruta_salida)
    return len(contextos)


def construir_matriz_con_respuestas_manuales(
    tag: str, ruta_respuestas: str, semilla: int | None = 42,
) -> tuple[list[dict], list[Any], list[dict]]:
    """Devuelve (matriz_decision, comentarios_entrada, segmentos_clasificados)
    — los dos ultimos sirven para que el caller escriba los comentarios con
    su sentimiento a Postgres (ver db.writer.escribir_comentarios)."""
    from nlp.clasificacion import clasificar_segmentos
    from nlp.segmentacion import ComentarioEntrada, segmentar_comentarios

    with open(ruta_respuestas, encoding="utf-8") as f:
        respuestas_manual: dict[str, dict] = json.load(f)

    cursos_por_key, registros = cargar_cursos_y_registros(tag)
    cuantitativa = construir_componente_cuantitativa(registros, cursos_por_key)

    comentarios_entrada: list[ComentarioEntrada] = []
    sin_respuesta = 0
    for registro in registros:
        filas_sinteticas = generar_filas_sinteticas(registro, semilla=semilla)
        if not filas_sinteticas:
            continue
        curso = cursos_por_key[registro["curso_key"]]
        docente_nombre = _docente_nombre(curso)

        for fila_est in filas_sinteticas:
            id_ = f"{registro['curso_key']}__{fila_est['estudiante_anon_id']}"
            resp = respuestas_manual.get(id_)
            if resp is None:
                sin_respuesta += 1
                continue
            base = dict(
                estudiante_anon_id=fila_est["estudiante_anon_id"],
                curso_key=registro["curso_key"],
                docente=docente_nombre,
                materia=registro["codigo"],
                periodo=f"{registro['anio']}-{registro['termino']}",
                paralelo=registro["paralelo"],
            )
            if resp.get("mantener"):
                comentarios_entrada.append(ComentarioEntrada(**base, origen="mantener", texto=resp["mantener"]))
            if resp.get("mejorar"):
                comentarios_entrada.append(ComentarioEntrada(**base, origen="mejorar", texto=resp["mejorar"]))

    if sin_respuesta:
        logger.warning("%d filas sinteticas sin respuesta manual (quedan sin aportar al ICU)", sin_respuesta)
    logger.info("Comentarios manuales cargados: %d", len(comentarios_entrada))

    segmentos = segmentar_comentarios(comentarios_entrada)
    logger.info("Segmentos tras segmentacion/limpieza: %d", len(segmentos))
    segmentos_clasificados = clasificar_segmentos(segmentos)

    grupos: dict[tuple, list[int]] = defaultdict(list)
    for s in segmentos_clasificados:
        clave = (s["docente"], s["materia"], s["periodo"])
        grupos[clave].append(s["sentimiento_valor"])

    icu_por_clave = {}
    for (docente, materia, periodo), valores in grupos.items():
        tsn = sum(valores) / len(valores)
        icu = min(5.0, max(1.0, 1 + 4 * ((tsn + 1) / 2)))
        icu_por_clave[(docente, materia, periodo)] = round(icu, 3)

    matriz = []
    for fila in cuantitativa:
        clave = (fila["docente"], fila["materia"], fila["periodo"])
        icu_valor = icu_por_clave.get(clave)
        if icu_valor is None:
            logger.warning("Sin ICU para %s — se omite de la matriz final", clave)
            continue
        fila_final = dict(fila)
        fila_final["Indice_Cualitativo_ICU"] = icu_valor
        matriz.append(fila_final)

    logger.info("Matriz de decision final: %d filas (de %d con componente cuantitativa)",
               len(matriz), len(cuantitativa))
    return matriz, comentarios_entrada, segmentos_clasificados
