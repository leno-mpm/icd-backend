"""Escribe las salidas del pipeline a Postgres, a las mismas tablas que
EF Core migra en `icd-backend/src/Icd.Api/Data` (nombres snake_case via
EFCore.NamingConventions, ver `Data/IcdDbContext.cs`).

Tres escrituras independientes:
1. `cursos` (+ sus dimensiones docentes/materias/periodos): TODOS los
   paralelos reales scrapeados, vengan o no de una fila valida en el
   ranking final (son datos reales, no dependen de si el ICU se pudo
   calcular para ese grupo).
2. `resultados_modelo`: una fila por (docente, materia, periodo) del
   ranking final (salida de `icu_topsis.topsis.calcular_ranking`), bajo un
   `version_modelo` (normalmente el mismo `tag` del pipeline) — un rerun
   con el mismo tag actualiza las filas existentes (upsert), no duplica.
3. `comentarios`: cada comentario sintetico "mantener"/"mejorar" con su
   sentimiento ya calculado (promedio de sus segmentos), para mostrarlos
   en el frontend — ver `generar_contextos_manual.construir_matriz_con_respuestas_manuales`.
"""
from __future__ import annotations

import logging
from collections import defaultdict

import pandas as pd

from db.connection import conectar
from icu_topsis.construir_matriz import cargar_cursos_y_registros

logger = logging.getLogger(__name__)


def _docente_nombre_completo(curso: dict) -> str:
    return f"{curso.get('nombres', '')} {curso.get('apellidos', '')}".strip()


def _upsert_docente(cur, cedula: str, nombres: str, apellidos: str) -> int:
    cur.execute(
        """
        INSERT INTO docentes (cedula, nombres, apellidos)
        VALUES (%s, %s, %s)
        ON CONFLICT (cedula) DO UPDATE SET
            nombres = EXCLUDED.nombres, apellidos = EXCLUDED.apellidos
        RETURNING id
        """,
        (cedula, nombres, apellidos),
    )
    return cur.fetchone()[0]


def _upsert_materia(cur, codigo: str, nombre: str | None) -> int:
    cur.execute(
        """
        INSERT INTO materias (codigo, nombre)
        VALUES (%s, %s)
        ON CONFLICT (codigo) DO UPDATE SET
            nombre = COALESCE(EXCLUDED.nombre, materias.nombre)
        RETURNING id
        """,
        (codigo, nombre),
    )
    return cur.fetchone()[0]


def _upsert_periodo(cur, anio: int, termino: str) -> int:
    cur.execute(
        """
        INSERT INTO periodos (anio, termino)
        VALUES (%s, %s)
        ON CONFLICT (anio, termino) DO UPDATE SET anio = EXCLUDED.anio
        RETURNING id
        """,
        (anio, termino),
    )
    return cur.fetchone()[0]


def _upsert_curso(cur, materia_id: int, periodo_id: int, docente_id: int, paralelo: str,
                   evaluados: int | None, promedio_oficial: float | None) -> int:
    cur.execute(
        """
        INSERT INTO cursos (materia_id, periodo_id, docente_id, paralelo, evaluados, promedio_oficial)
        VALUES (%s, %s, %s, %s, %s, %s)
        ON CONFLICT (materia_id, periodo_id, docente_id, paralelo) DO UPDATE SET
            evaluados = EXCLUDED.evaluados, promedio_oficial = EXCLUDED.promedio_oficial
        RETURNING id
        """,
        (materia_id, periodo_id, docente_id, paralelo, evaluados, promedio_oficial),
    )
    return cur.fetchone()[0]


def _upsert_comentario(cur, docente_id: int, materia_id: int, periodo_id: int,
                        estudiante_anon_id: str, origen: str, texto: str,
                        sentimiento_valor: float | None, version_modelo: str) -> None:
    cur.execute(
        """
        INSERT INTO comentarios (
            docente_id, materia_id, periodo_id, estudiante_anon_id, origen,
            texto, sentimiento_valor, version_modelo
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (docente_id, materia_id, periodo_id, estudiante_anon_id, origen, version_modelo)
        DO UPDATE SET texto = EXCLUDED.texto, sentimiento_valor = EXCLUDED.sentimiento_valor
        """,
        (docente_id, materia_id, periodo_id, estudiante_anon_id, origen,
         texto, sentimiento_valor, version_modelo),
    )


def _construir_lookup_metadata(tag: str) -> dict[tuple[str, str, str], dict]:
    """(docente_nombre, codigo_materia, "anio-termino") -> cedula/nombres/
    apellidos/materia_nombre/anio/termino — compartido entre
    `escribir_resultados_modelo` y `escribir_comentarios`."""
    cursos_por_key, registros = cargar_cursos_y_registros(tag)
    lookup: dict[tuple[str, str, str], dict] = {}
    for r in registros:
        curso = cursos_por_key[r["curso_key"]]
        clave = (_docente_nombre_completo(curso), r["codigo"], f"{r['anio']}-{r['termino']}")
        lookup[clave] = {
            "cedula": str(r["cedula"]),
            "nombres": curso.get("nombres", ""),
            "apellidos": curso.get("apellidos", ""),
            "materia_nombre": curso.get("materia"),
            "anio": int(r["anio"]),
            "termino": str(r["termino"]),
        }
    return lookup


def _upsert_resultado_modelo(cur, docente_id: int, materia_id: int, periodo_id: int,
                              fila: dict, version_modelo: str) -> None:
    cur.execute(
        """
        INSERT INTO resultados_modelo (
            docente_id, materia_id, periodo_id,
            planificacion_curso, proceso_ensenanza_aprendizaje,
            evaluacion_retroalimentacion, gestion_aula_comportamiento,
            satisfaccion_estudiante, indice_cualitativo_icu,
            icd, ranking, dist_ideal_positivo, dist_ideal_negativo,
            version_modelo, generado_en
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, now())
        ON CONFLICT (docente_id, materia_id, periodo_id, version_modelo) DO UPDATE SET
            planificacion_curso = EXCLUDED.planificacion_curso,
            proceso_ensenanza_aprendizaje = EXCLUDED.proceso_ensenanza_aprendizaje,
            evaluacion_retroalimentacion = EXCLUDED.evaluacion_retroalimentacion,
            gestion_aula_comportamiento = EXCLUDED.gestion_aula_comportamiento,
            satisfaccion_estudiante = EXCLUDED.satisfaccion_estudiante,
            indice_cualitativo_icu = EXCLUDED.indice_cualitativo_icu,
            icd = EXCLUDED.icd, ranking = EXCLUDED.ranking,
            dist_ideal_positivo = EXCLUDED.dist_ideal_positivo,
            dist_ideal_negativo = EXCLUDED.dist_ideal_negativo,
            generado_en = now()
        """,
        (
            docente_id, materia_id, periodo_id,
            fila["Planificacion_Curso"], fila["Proceso_Ensenanza_Aprendizaje"],
            fila["Evaluacion_Retroalimentacion"], fila["Gestion_Aula_Comportamiento"],
            fila["Satisfaccion_Estudiante"], fila["Indice_Cualitativo_ICU"],
            fila["ICD"], int(fila["ranking"]), fila["dist_ideal_positivo"], fila["dist_ideal_negativo"],
            version_modelo,
        ),
    )


def escribir_cursos_reales(tag: str) -> None:
    """Vuelca a Postgres TODOS los paralelos reales scrapeados bajo `tag`
    (docentes/materias/periodos/cursos) — independiente de si el pipeline
    de ICU/TOPSIS ya corrio o no para ese tag."""
    cursos_por_key, _registros = cargar_cursos_y_registros(tag)

    with conectar() as conn, conn.cursor() as cur:
        for curso in cursos_por_key.values():
            docente_id = _upsert_docente(
                cur, str(curso["cedula"]), curso.get("nombres", ""), curso.get("apellidos", ""),
            )
            materia_id = _upsert_materia(cur, curso["codigo"], curso.get("materia"))
            periodo_id = _upsert_periodo(cur, int(curso["anio"]), str(curso["termino"]))
            _upsert_curso(
                cur, materia_id, periodo_id, docente_id, str(curso["paralelo"]),
                curso.get("evaluados"), curso.get("promedio"),
            )
    logger.info("cursos reales escritos en Postgres: %d (tag=%s)", len(cursos_por_key), tag)


def escribir_resultados_modelo(tag: str, df_ranking: pd.DataFrame, version_modelo: str) -> None:
    """Escribe el ranking final (salida de `calcular_ranking`) a
    `resultados_modelo`. Requiere que `escribir_cursos_reales(tag)` ya haya
    corrido (o corre igual, re-upsertear docentes/materias/periodos no
    hace dano) para poder resolver cedula/nombre -> id."""
    lookup = _construir_lookup_metadata(tag)

    escritas, saltadas = 0, 0
    with conectar() as conn, conn.cursor() as cur:
        for fila in df_ranking.to_dict(orient="records"):
            clave = (fila["docente"], fila["materia"], fila["periodo"])
            meta = lookup.get(clave)
            if meta is None:
                logger.warning("Sin metadata real para %s — se omite de resultados_modelo", clave)
                saltadas += 1
                continue
            docente_id = _upsert_docente(cur, meta["cedula"], meta["nombres"], meta["apellidos"])
            materia_id = _upsert_materia(cur, fila["materia"], meta["materia_nombre"])
            periodo_id = _upsert_periodo(cur, meta["anio"], meta["termino"])
            _upsert_resultado_modelo(cur, docente_id, materia_id, periodo_id, fila, version_modelo)
            escritas += 1
    logger.info("resultados_modelo escritos: %d (omitidos: %d, version_modelo=%s)",
               escritas, saltadas, version_modelo)


def escribir_comentarios(tag: str, comentarios_entrada: list, segmentos_clasificados: list[dict],
                          version_modelo: str) -> None:
    """Escribe cada comentario original (`ComentarioEntrada`, antes de
    segmentar) a `comentarios`, con su sentimiento = promedio de
    `sentimiento_valor` de los segmentos en los que se partio. Ver
    `generar_contextos_manual.construir_matriz_con_respuestas_manuales`,
    que devuelve ambas listas ya alineadas para este proposito."""
    lookup = _construir_lookup_metadata(tag)

    sentimientos_por_comentario: dict[tuple[str, str, str], list[float]] = defaultdict(list)
    for s in segmentos_clasificados:
        clave = (s["estudiante_anon_id"], s["curso_key"], s["origen_pregunta"])
        sentimientos_por_comentario[clave].append(s["sentimiento_valor"])

    escritos, saltados = 0, 0
    with conectar() as conn, conn.cursor() as cur:
        for c in comentarios_entrada:
            clave_meta = (c.docente, c.materia, c.periodo)
            meta = lookup.get(clave_meta)
            if meta is None:
                logger.warning("Sin metadata real para %s — se omite comentario", clave_meta)
                saltados += 1
                continue
            docente_id = _upsert_docente(cur, meta["cedula"], meta["nombres"], meta["apellidos"])
            materia_id = _upsert_materia(cur, c.materia, meta["materia_nombre"])
            periodo_id = _upsert_periodo(cur, meta["anio"], meta["termino"])

            valores = sentimientos_por_comentario.get((c.estudiante_anon_id, c.curso_key, c.origen))
            sentimiento = round(sum(valores) / len(valores), 3) if valores else None

            _upsert_comentario(cur, docente_id, materia_id, periodo_id, c.estudiante_anon_id,
                               c.origen, c.texto, sentimiento, version_modelo)
            escritos += 1
    logger.info("comentarios escritos: %d (omitidos: %d, version_modelo=%s)",
               escritos, saltados, version_modelo)
