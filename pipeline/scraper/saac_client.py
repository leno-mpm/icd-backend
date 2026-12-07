"""Cliente delgado para la API publica de reportes de heteroevaluacion de
ESPOL (SAAC). No requiere autenticacion — verificado manualmente en la
sesion de investigacion (sin login, sin robots.txt que lo prohiba).

Endpoints usados (confirmados via DevTools / curl):
- GET /materias/{page}/{pageSize}/{codigo}/{nombre}
- GET /paralelos-materia/{codigo}/{page}/{pageSize}
- GET /paralelo-detalle/{anio}/{termino}/{codigo}/{paralelo}/{cedula}
- GET /paralelo-frecuencias/{anio}/{termino}/{codigo}/{paralelo}/{cedula}
"""
from __future__ import annotations

import logging
import time
import urllib.parse
from typing import Any

import requests

from config import (
    SAAC_API_BASE,
    SAAC_PAGE_SIZE,
    SAAC_REQUEST_DELAY_SECONDS,
    SAAC_REQUEST_TIMEOUT_SECONDS,
)

logger = logging.getLogger(__name__)

_HEADERS = {
    "User-Agent": (
        "ICD-ESPOL-research-pipeline/0.1 "
        "(proyecto academico Indice de Calidad Docente; uso de solo lectura)"
    ),
    "Accept": "application/json",
}

_session = requests.Session()
_session.headers.update(_HEADERS)


def _get(path: str, intentos: int = 3) -> Any:
    url = f"{SAAC_API_BASE}{path}"
    ultimo_error: Exception | None = None
    for intento in range(1, intentos + 1):
        try:
            resp = _session.get(url, timeout=SAAC_REQUEST_TIMEOUT_SECONDS)
            resp.raise_for_status()
            time.sleep(SAAC_REQUEST_DELAY_SECONDS)
            return resp.json()
        except (requests.RequestException, ValueError) as exc:
            ultimo_error = exc
            logger.warning("Intento %d/%d fallo para %s: %s", intento, intentos, url, exc)
            time.sleep(min(2 ** intento, 8))
    raise RuntimeError(f"No se pudo obtener {url} tras {intentos} intentos") from ultimo_error


def _encode(segmento: str) -> str:
    """Codifica un segmento de ruta (la API usa %20 para 'sin filtro')."""
    return urllib.parse.quote(segmento, safe="")


def buscar_materias_pagina(codigo: str, nombre: str = " ", page: int = 1,
                            page_size: int = SAAC_PAGE_SIZE) -> dict:
    path = f"/materias/{page}/{page_size}/{_encode(codigo)}/{_encode(nombre)}"
    return _get(path)


def listar_todas_materias(codigo_prefijo: str) -> list[dict]:
    """Pagina el catalogo de materias filtrado por prefijo de codigo
    (ej. 'CCPG') hasta traer todas. Devuelve [{codigo, materia}, ...].
    """
    primera = buscar_materias_pagina(codigo_prefijo, page=1)
    total = primera["total"]
    datos = list(primera["datos"])
    page_size = SAAC_PAGE_SIZE
    paginas_totales = (total + page_size - 1) // page_size
    for page in range(2, paginas_totales + 1):
        resp = buscar_materias_pagina(codigo_prefijo, page=page)
        datos.extend(resp["datos"])
    logger.info("Materias con prefijo '%s': %d encontradas", codigo_prefijo, len(datos))
    return datos


def paralelos_de_materia_pagina(codigo: str, page: int = 1,
                                 page_size: int = SAAC_PAGE_SIZE) -> dict:
    path = f"/paralelos-materia/{_encode(codigo)}/{page}/{page_size}"
    return _get(path)


def listar_todos_paralelos(codigo: str) -> list[dict]:
    """Pagina el historico completo (todos los anios) de una materia."""
    primera = paralelos_de_materia_pagina(codigo, page=1)
    total = primera["total"]
    datos = [d for d in primera["datos"] if d]  # la API a veces manda {} de relleno
    page_size = SAAC_PAGE_SIZE
    paginas_totales = (total + page_size - 1) // page_size
    for page in range(2, paginas_totales + 1):
        resp = paralelos_de_materia_pagina(codigo, page=page)
        datos.extend(d for d in resp["datos"] if d)
    return datos


def detalle_paralelo(anio: str, termino: str, codigo: str, paralelo: str,
                      cedula: str) -> list[dict]:
    """Media / desviacion estandar / % obtenido por pregunta, para un
    (docente, materia, paralelo, periodo) especifico."""
    path = f"/paralelo-detalle/{anio}/{termino}/{_encode(codigo)}/{_encode(paralelo)}/{cedula}"
    return _get(path)


def frecuencias_paralelo(anio: str, termino: str, codigo: str, paralelo: str,
                          cedula: str) -> list[dict]:
    """Distribucion real de respuestas (conteo por cada valor 0-10) por
    pregunta. Es la fuente para generar encuestas sinteticas calibradas
    exactamente a la distribucion real."""
    path = f"/paralelo-frecuencias/{anio}/{termino}/{_encode(codigo)}/{_encode(paralelo)}/{cedula}"
    return _get(path)
