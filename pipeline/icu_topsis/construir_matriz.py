"""Equivalente de `Notebook/ICD_v1/3.Construccion_ICU_y_Matriz_TOPSIS.ipynb`
para ICD_v2, con una simplificacion importante que SI cambia el flujo de
datos (no solo el codigo):

En ICD_v1 la componente cuantitativa (5 criterios Likert) se calculaba
promediando respuestas individuales de una encuesta sintetica completa.
En ICD_v2 las medias por pregunta YA SON reales (vienen directo de SAAC via
`paralelo-detalle`) — no hace falta generar encuestas individuales
sinteticas para la parte cuantitativa, alcanza con agregar esas medias
reales por criterio. Las encuestas individuales sinteticas
(`sintetico/generador_respuestas.py`) solo hacen falta para la parte
CUALITATIVA (el ICU), porque ahi si necesitamos un texto "mantener"/
"mejorar" por estudiante sobre el que correr sentimiento — y ese texto no
existe públicamente en ningún lado (ver pipeline/README.md).

Entonces este modulo arma la matriz de decision en dos partes independientes
que luego se cruzan (inner join), igual que ICD_v1:

1. `construir_componente_cuantitativa`: 100% de datos reales de SAAC.
2. `construir_componente_cualitativa_icu`: 100% de datos sinteticos
   (respuestas + comentarios + NLP), igual de principio que ICD_v1.
"""
from __future__ import annotations

import json
import logging
from collections import defaultdict
from typing import Any

from preguntas import CRITERIOS_LIKERT
from scraper.ingest import rutas
from sintetico.generador_comentarios import GeneradorComentarios, construir_contexto
from sintetico.generador_respuestas import generar_filas_sinteticas
from nlp.segmentacion import ComentarioEntrada, segmentar_comentarios
from nlp.clasificacion import clasificar_segmentos

logger = logging.getLogger(__name__)


def cargar_cursos_y_registros(tag: str) -> tuple[dict[str, dict], list[dict]]:
    """Devuelve (cursos_por_key, registros_preguntas)."""
    rutas_tag = rutas(tag)
    with open(rutas_tag["cursos"], encoding="utf-8") as f:
        cursos = json.load(f)
    cursos_por_key: dict[str, dict] = {}
    for c in cursos:
        ck = "|".join([c["codigo"], str(c["paralelo"]), str(c["anio"]), str(c["termino"]), str(c["cedula"])])
        cursos_por_key[ck] = c

    with open(rutas_tag["preguntas"], encoding="utf-8") as f:
        registros = [json.loads(linea) for linea in f if linea.strip()]

    return cursos_por_key, registros


def _docente_nombre(curso: dict) -> str:
    return f"{curso.get('nombres', '')} {curso.get('apellidos', '')}".strip()


def _clave_grupo(registro: dict) -> tuple[str, str, str, str]:
    """(cedula, codigo, anio, termino) — agrupa paralelos del mismo docente
    dictando la misma materia en el mismo periodo (independiente del
    paralelo), igual que ICD_v1 agrupaba por (docente, materia, periodo)."""
    return (registro["cedula"], registro["codigo"], registro["anio"], registro["termino"])


def _media_criterio_en_registro(registro: dict, criterio: str) -> float | None:
    valores = [p["media"] for p in registro["preguntas"] if p["criterio"] == criterio]
    if not valores:
        return None
    return sum(valores) / len(valores)


def construir_componente_cuantitativa(registros: list[dict],
                                       cursos_por_key: dict[str, dict]) -> list[dict]:
    """5 criterios Likert por (docente, materia, periodo), 100% de datos
    reales — promedio ponderado por `evaluados` entre paralelos cuando un
    docente dicta mas de una seccion de la misma materia en el mismo
    periodo."""
    grupos: dict[tuple, list[dict]] = defaultdict(list)
    for r in registros:
        grupos[_clave_grupo(r)].append(r)

    filas = []
    for (cedula, codigo, anio, termino), regs_grupo in grupos.items():
        curso_ejemplo = cursos_por_key[regs_grupo[0]["curso_key"]]
        fila = {
            "docente": _docente_nombre(curso_ejemplo),
            "materia": codigo,
            "materia_nombre": curso_ejemplo.get("materia"),
            "periodo": f"{anio}-{termino}",
        }
        for criterio in CRITERIOS_LIKERT:
            num, den = 0.0, 0.0
            for r in regs_grupo:
                media = _media_criterio_en_registro(r, criterio)
                evaluados = r.get("evaluados") or 0
                if media is not None and evaluados > 0:
                    num += media * evaluados
                    den += evaluados
            fila[criterio] = round(num / den, 3) if den > 0 else None
        filas.append(fila)

    faltantes = [f for f in filas if any(f[c] is None for c in CRITERIOS_LIKERT)]
    if faltantes:
        logger.warning("%d filas con algun criterio incompleto (revisar instrumento/mapeo)",
                       len(faltantes))
    return filas


def construir_componente_cualitativa_icu(registros: list[dict],
                                          cursos_por_key: dict[str, dict],
                                          api_key: str | None,
                                          semilla: int | None = None) -> list[dict]:
    """ICU por (docente, materia, periodo), 100% de datos sinteticos:
    respuestas individuales calibradas -> comentarios LLM -> segmentacion ->
    sentimiento -> TSNd -> ICU. Mismo calculo que ICD_v1 notebook 3
    (TSNd = suma_sentimiento / total_segmentos; ICU = 1 + 4*((TSNd+1)/2))."""
    generador_coment = GeneradorComentarios(api_key=api_key)

    comentarios_entrada: list[ComentarioEntrada] = []
    promedio_por_curso: dict[str, float] = {}

    for registro in registros:
        filas_sinteticas = generar_filas_sinteticas(registro, semilla=semilla)
        if not filas_sinteticas:
            continue
        promedio_paralelo = sum(f["promedio_fila"] for f in filas_sinteticas) / len(filas_sinteticas)
        promedio_por_curso[registro["curso_key"]] = promedio_paralelo

        curso = cursos_por_key[registro["curso_key"]]
        docente_nombre = _docente_nombre(curso)
        materia_nombre = curso.get("materia") or registro["codigo"]

        for fila_est in filas_sinteticas:
            ctx = construir_contexto(fila_est, promedio_paralelo, materia_nombre, docente_nombre)
            mantener, mejorar = generador_coment.generar(ctx)
            base = dict(
                estudiante_anon_id=fila_est["estudiante_anon_id"],
                curso_key=registro["curso_key"],
                docente=docente_nombre,
                materia=registro["codigo"],
                periodo=f"{registro['anio']}-{registro['termino']}",
                paralelo=registro["paralelo"],
            )
            if mantener:
                comentarios_entrada.append(ComentarioEntrada(**base, origen="mantener", texto=mantener))
            if mejorar:
                comentarios_entrada.append(ComentarioEntrada(**base, origen="mejorar", texto=mejorar))

    logger.info("Comentarios sinteticos generados: %d (de %d cursos)",
               len(comentarios_entrada), len(promedio_por_curso))

    segmentos = segmentar_comentarios(comentarios_entrada)
    logger.info("Segmentos tras segmentacion/limpieza: %d", len(segmentos))

    segmentos_clasificados = clasificar_segmentos(segmentos)

    # Agregacion TSNd / ICU por (docente, materia, periodo) — igual formula que ICD_v1
    grupos: dict[tuple, list[int]] = defaultdict(list)
    for s in segmentos_clasificados:
        clave = (s["docente"], s["materia"], s["periodo"])
        grupos[clave].append(s["sentimiento_valor"])

    filas = []
    for (docente, materia, periodo), valores in grupos.items():
        tsn = sum(valores) / len(valores)
        icu = min(5.0, max(1.0, 1 + 4 * ((tsn + 1) / 2)))
        filas.append({
            "docente": docente, "materia": materia, "periodo": periodo,
            "total_segmentos": len(valores), "TSNd": round(tsn, 3),
            "Indice_Cualitativo_ICU": round(icu, 3),
        })
    return filas


def construir_matriz_decision(tag: str, api_key: str | None = None,
                               semilla: int | None = None) -> list[dict]:
    """Punto de entrada: arma la matriz de decision completa (ICU + 5
    criterios) para los cursos ya scrapeados bajo `tag`."""
    cursos_por_key, registros = cargar_cursos_y_registros(tag)
    logger.info("Registros con detalle de preguntas cargados: %d", len(registros))

    cuantitativa = construir_componente_cuantitativa(registros, cursos_por_key)
    cualitativa = construir_componente_cualitativa_icu(registros, cursos_por_key, api_key, semilla)

    cualitativa_por_clave = {(f["docente"], f["materia"], f["periodo"]): f for f in cualitativa}

    matriz = []
    for fila in cuantitativa:
        clave = (fila["docente"], fila["materia"], fila["periodo"])
        icu_fila = cualitativa_por_clave.get(clave)
        if icu_fila is None:
            logger.warning("Sin ICU para %s — se omite de la matriz final", clave)
            continue
        fila_final = dict(fila)
        fila_final["Indice_Cualitativo_ICU"] = icu_fila["Indice_Cualitativo_ICU"]
        matriz.append(fila_final)

    logger.info("Matriz de decision final: %d filas (de %d con componente cuantitativa)",
               len(matriz), len(cuantitativa))
    return matriz
