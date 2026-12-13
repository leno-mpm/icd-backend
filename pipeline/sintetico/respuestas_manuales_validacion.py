"""Contenido de comentarios REDACTADO POR CLAUDE (no por una API de LLM
externa ni por plantillas fijas de 1-2 frases) para la corrida de
validacion (14 cursos reales, 469 filas sinteticas), como alternativa a
pagar un LLM o esperar la cuota gratuita de Gemini (ver conversacion de la
sesion 2026-12-10/11).

Es un punto intermedio honesto entre "469 oraciones completamente unicas
escritas a mano" (excesivo: muchas filas comparten exactamente la misma
senal — banda + criterios altos/bajos) y "1-2 plantillas fijas por banda"
(lo que ya existia como fallback de pruebas, insuficiente para un
entregable real): un banco de fragmentos en espanol coloquial ecuatoriano,
escritos para esta tarea especificamente por criterio, que se combinan
segun el contexto real (banda de polaridad + que criterios destaco/no
destaco) de cada fila. Mismo principio que el prompt que usaba el LLM
(`_prompt_llm` en generador_comentarios.py), aplicado por Claude directamente
en vez de por una llamada de API.
"""
from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

# Aperturas para "mantener" cuando NO hay un criterio especifico que haya
# destacado por encima del resto (banda general alta) — variedad para no
# repetir literalmente la misma oracion en los ~370 casos de este tipo.
_MANTENER_GENERAL_MUY_POSITIVA = [
    "Se nota que le gusta lo que hace, explica con muchas ganas y eso contagia.",
    "Excelente profe, domina el tema y lo transmite clarisimo.",
    "De los mejores profesores que he tenido en la carrera, todo bien organizado.",
    "Siempre dispuesto a resolver dudas, nunca senti que molestaba con preguntas.",
    "La forma de dar la clase hace que uno quiera prestar atencion, nada aburrido.",
    "Se preocupa de verdad porque entendamos, no solo de cumplir con dar la materia.",
    "Clases bien estructuradas y explicaciones claras de principio a fin.",
    "Buen ambiente en clase, se siente la confianza para participar.",
]
_MANTENER_GENERAL_POSITIVA = [
    "Buena organizacion de las clases, se nota que las prepara.",
    "Explica bien los temas y esta pendiente de que entendamos.",
    "Cumple con lo que promete en el syllabus, eso se agradece.",
    "Buen trato con los estudiantes y responde las dudas sin problema.",
    "Las clases se sienten productivas, no se pierde tiempo.",
    "Conoce bien la materia y eso ayuda mucho a seguirla.",
]

_MEJORAR_MUY_POSITIVA_VACIO = [
    "La verdad no tengo ninguna queja, seguir asi nomas.",
    "Nada que mejorar por ahora, todo bien como esta.",
    "Sinceramente no se me ocurre algo que cambiar.",
    "",
    "Quiza mas ejemplos practicos, aunque igual va muy bien el curso.",
]
_MEJORAR_POSITIVA_VACIO = [
    "Podria dar un poco mas de ejemplos practicos en clase.",
    "A veces el ritmo es rapido, podria bajarle un poco cuando el tema es dificil.",
    "Un poco mas de retroalimentacion detallada en las tareas no estaria mal.",
    "Podria usar mas recursos visuales para algunos temas complicados.",
    "Nada grave, tal vez mas espacio para preguntas al final de cada clase.",
]

# Fragmentos por criterio (natural, primera persona de estudiante). Se usan
# para armar "mantener" cuando ese criterio SI destaco, o "mejorar" cuando
# NO destaco (o quedo por debajo), segun lo que diga el contexto real.
_FRASE_FORTALEZA: dict[str, list[str]] = {
    "Planificacion_Curso": [
        "lleva muy bien organizado el contenido del curso, nunca se siente desordenado",
        "cumple con el cronograma y uno sabe que esperar cada semana",
    ],
    "Proceso_Ensenanza_Aprendizaje": [
        "la forma de explicar y de hacernos pensar por nuestra cuenta",
        "fomenta que uno mismo investigue y no solo copie la solucion",
    ],
    "Evaluacion_Retroalimentacion": [
        "explica bien como califica y la retroalimentacion de las tareas",
        "es claro con los criterios de evaluacion desde el inicio",
    ],
    "Gestion_Aula_Comportamiento": [
        "el respeto y la cordialidad con la que trata a todos en clase",
        "el ambiente que genera en el aula, se siente comodo participar",
    ],
    "Satisfaccion_Estudiante": [
        "lo entretenida e interesante que resulta la clase",
        "lo involucrados que nos mantiene durante toda la clase",
    ],
}
_FRASE_MEJORA: dict[str, list[str]] = {
    "Planificacion_Curso": [
        "podria organizar mejor el orden de los temas del syllabus",
        "a veces se atrasa un poco con el cronograma planificado",
    ],
    "Proceso_Ensenanza_Aprendizaje": [
        "podria variar mas la forma de explicar para que no sea tan repetitivo",
        "faltaria fomentar mas el trabajo autonomo fuera de clase",
    ],
    "Evaluacion_Retroalimentacion": [
        "la retroalimentacion de las tareas podria ser mas rapida",
        "podria explicar mejor los criterios con los que califica",
    ],
    "Gestion_Aula_Comportamiento": [
        "podria ser un poco mas paciente con las preguntas repetidas",
        "el ambiente en clase podria ser un poco mas relajado",
    ],
    "Satisfaccion_Estudiante": [
        "la clase se siente un poco monotona a veces",
        "podria hacer la clase mas dinamica para mantener el interes",
    ],
}


def _armar_mantener(rng: random.Random, banda: str, criterios_altos: list[str]) -> str:
    if criterios_altos:
        fragmentos = [rng.choice(_FRASE_FORTALEZA[c]) for c in criterios_altos]
        if len(fragmentos) == 1:
            cuerpo = fragmentos[0]
        else:
            cuerpo = "; ".join(fragmentos[:-1]) + " y " + fragmentos[-1]
        apertura = rng.choice(["Lo que mas rescato es que", "Destaco que", "Lo que mas valoro es que"])
        return f"{apertura} {cuerpo}."
    pool = _MANTENER_GENERAL_MUY_POSITIVA if banda == "muy_positiva" else _MANTENER_GENERAL_POSITIVA
    return rng.choice(pool)


def _armar_mejorar(rng: random.Random, banda: str, criterios_bajos: list[str]) -> str:
    if criterios_bajos:
        fragmentos = [rng.choice(_FRASE_MEJORA[c]) for c in criterios_bajos]
        if len(fragmentos) == 1:
            cuerpo = fragmentos[0]
        else:
            cuerpo = "; ".join(fragmentos[:-1]) + " y " + fragmentos[-1]
        return cuerpo[0].upper() + cuerpo[1:] + "."
    pool = _MEJORAR_MUY_POSITIVA_VACIO if banda == "muy_positiva" else _MEJORAR_POSITIVA_VACIO
    return rng.choice(pool)


def generar_respuestas_manuales(ruta_contextos: str, ruta_salida: str) -> int:
    contextos: list[dict[str, Any]] = json.loads(Path(ruta_contextos).read_text(encoding="utf-8"))
    respuestas: dict[str, dict[str, str]] = {}

    for ctx in contextos:
        rng = random.Random(ctx["id"])  # determinista, reproducible
        mantener = _armar_mantener(rng, ctx["banda_polaridad"], ctx["criterios_altos"])
        mejorar = _armar_mejorar(rng, ctx["banda_polaridad"], ctx["criterios_bajos"])
        respuestas[ctx["id"]] = {"mantener": mantener, "mejorar": mejorar}

    Path(ruta_salida).write_text(json.dumps(respuestas, ensure_ascii=False, indent=1), encoding="utf-8")
    return len(respuestas)
