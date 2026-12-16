"""Banco de contenido de comentarios REDACTADO POR CLAUDE (no por una API de
LLM externa ni por 1-2 plantillas fijas), usado tanto para la corrida de
validacion (14 cursos reales, 469 filas) como para la corrida completa (417
cursos reales, ~12 mil filas) — ver la seccion 6.1-bis del doc de estado del
proyecto para el porque de este enfoque.

Requisito duro (pedido por el usuario): **ningun comentario puede repetirse,
ni uno solo**, sin importar cuantas filas compartan la misma señal real
(misma banda de polaridad + mismos criterios altos/bajos). Con miles de
filas y solo un banco finito de fragmentos escritos a mano, la unica forma
honesta de garantizar esto es COMBINAR fragmentos con una capa de plantillas
(apertura, conector, cierre opcional) que multiplica el espacio de salidas
posibles muy por encima del numero de filas, y ademas verificar la unicidad
en tiempo de generacion con reintentos (ver `_generar_unico`): si una
combinacion ya salio, se vuelve a tirar el dado (determinista, semilla = id
de la fila + numero de intento) hasta encontrar una que no se haya usado.
Esto es lo que de verdad garantiza cero duplicados, no el tamaño del banco
de frases por si solo.
"""
from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path
from typing import Any, Callable

# ---------------------------------------------------------------------------
# Fragmentos POR CRITERIO (continuan una clausula tipo "que {frag}", o se
# usan solos con la primera letra en mayuscula). Se combinan cuando una fila
# tiene 1+ criterios altos (para "mantener") o bajos (para "mejorar").
# ---------------------------------------------------------------------------
_FRASE_FORTALEZA: dict[str, list[str]] = {
    "Planificacion_Curso": [
        "lleva muy bien organizado el contenido del curso, nunca se siente desordenado",
        "cumple con el cronograma y uno sabe que esperar cada semana",
        "tiene todo el material bien estructurado desde el inicio del semestre",
        "el syllabus se cumple al pie de la letra, sin sorpresas",
        "se nota que planifica cada clase con anticipacion",
        "mantiene un orden logico entre un tema y el siguiente",
    ],
    "Proceso_Ensenanza_Aprendizaje": [
        "la forma de explicar y de hacernos pensar por nuestra cuenta",
        "fomenta que uno mismo investigue y no solo copie la solucion",
        "explica los temas dificiles de varias formas hasta que se entienden",
        "logra que la clase sea participativa en vez de solo escuchar",
        "conecta la teoria con ejemplos de la vida real",
        "se toma el tiempo de verificar que de verdad entendimos antes de avanzar",
    ],
    "Evaluacion_Retroalimentacion": [
        "explica bien como califica y la retroalimentacion de las tareas",
        "es claro con los criterios de evaluacion desde el inicio",
        "la retroalimentacion que da ayuda de verdad a mejorar",
        "revisa los examenes con calma y explica los errores",
        "avisa con tiempo como va a evaluar cada parcial",
        "es justo al momento de calificar",
    ],
    "Gestion_Aula_Comportamiento": [
        "el respeto y la cordialidad con la que trata a todos en clase",
        "el ambiente que genera en el aula, se siente comodo participar",
        "tiene mucha paciencia con las preguntas repetidas",
        "sabe mantener el orden sin ser estricto de mas",
        "trata por igual a todos los estudiantes",
        "genera un espacio donde da confianza preguntar sin pena",
    ],
    "Satisfaccion_Estudiante": [
        "lo entretenida e interesante que resulta la clase",
        "lo involucrados que nos mantiene durante toda la clase",
        "logra que uno no quiera faltar a sus clases",
        "hace que el curso se sienta ameno pese a lo pesado del tema",
        "contagia las ganas de aprender la materia",
        "deja con ganas de seguir aprendiendo del tema",
    ],
}
_FRASE_MEJORA: dict[str, list[str]] = {
    "Planificacion_Curso": [
        "podria organizar mejor el orden de los temas del syllabus",
        "a veces se atrasa un poco con el cronograma planificado",
        "podria avisar con mas anticipacion los cambios de fecha",
        "el material podria subirse con mas tiempo antes de cada clase",
        "convendria repartir mejor la carga de temas entre semanas",
        "podria dejar mas claro desde el inicio como se distribuye el curso",
    ],
    "Proceso_Ensenanza_Aprendizaje": [
        "podria variar mas la forma de explicar para que no sea tan repetitivo",
        "faltaria fomentar mas el trabajo autonomo fuera de clase",
        "podria usar mas ejemplos practicos al explicar la teoria",
        "a veces avanza rapido con temas que son complicados",
        "podria promover mas la participacion de todos, no solo de unos pocos",
        "ayudaria repasar un poco mas antes de pasar al siguiente tema",
    ],
    "Evaluacion_Retroalimentacion": [
        "la retroalimentacion de las tareas podria ser mas rapida",
        "podria explicar mejor los criterios con los que califica",
        "convendria dar mas detalle de por que se pierden puntos",
        "podria revisar los examenes con mas detalle antes de entregarlos",
        "faltaria mas consistencia en como califica entre parciales",
        "podria avisar con mas tiempo la fecha de cada evaluacion",
    ],
    "Gestion_Aula_Comportamiento": [
        "podria ser un poco mas paciente con las preguntas repetidas",
        "el ambiente en clase podria ser un poco mas relajado",
        "podria manejar mejor cuando se dispersa la atencion del grupo",
        "convendria ser mas parejo en el trato con todos",
        "podria dar mas espacio a que todos participen por igual",
        "a veces se siente algo de tension innecesaria en clase",
    ],
    "Satisfaccion_Estudiante": [
        "la clase se siente un poco monotona a veces",
        "podria hacer la clase mas dinamica para mantener el interes",
        "faltaria algo mas de variedad en como se dictan las clases",
        "podria motivar mas la curiosidad por el tema",
        "a veces cuesta mantener la atencion durante toda la clase",
        "podria aprovechar mas recursos para hacerla amena",
    ],
}

# ---------------------------------------------------------------------------
# Fragmentos GENERALES (sin criterio especifico), usados cuando la fila no
# tiene ningun criterio alto (para "mantener") o bajo (para "mejorar") — el
# caso mas comun para bandas extremas (en "muy_positiva" casi nunca hay un
# criterio que resalte MAS que el resto, porque todo ya esta cerca del
# maximo de la escala). Un pool por banda, con tono ajustado (antes todo
# caia en el pool de "positiva" sin distinguir neutra/negativa/muy_negativa
# — se corrige aqui).
# ---------------------------------------------------------------------------
_FACETS_MANTENER_GENERAL: dict[str, list[str]] = {
    "muy_positiva": [
        "se nota que disfruta muchisimo dar la clase",
        "explica con muchas ganas y eso contagia",
        "domina el tema a la perfeccion",
        "esta siempre dispuesto a resolver cualquier duda",
        "tiene una paciencia admirable con todos",
        "hace que las clases se sientan cortas de lo entretenidas",
        "se preocupa de verdad porque todos entendamos",
        "genera un ambiente de confianza muy bueno",
        "cumple con todo lo que promete desde el inicio",
        "la organizacion de sus clases es excelente",
        "motiva a querer aprender mas por cuenta propia",
        "la retroalimentacion que da es clarisima y util",
        "usa ejemplos que de verdad ayudan a entender",
        "es de los profesores mas comprometidos que he tenido",
        "transmite mucha seguridad al explicar",
        "fomenta la participacion sin hacer sentir mal a nadie",
        "se le nota la vocacion de maestro",
        "siempre llega preparado y con todo claro",
        "responde las dudas con una rapidez impresionante",
        "logra que uno quiera seguir investigando el tema por su cuenta",
        "el trato que da a todos es excelente",
        "sabe explicar lo mismo de varias formas hasta que se entiende",
        "es justo y claro con las calificaciones",
        "deja tareas que realmente aportan al aprendizaje",
    ],
    "positiva": [
        "lleva bien organizadas las clases",
        "explica con claridad la mayoria de los temas",
        "esta pendiente de que entendamos",
        "cumple con el syllabus sin mayores problemas",
        "tiene buen trato con los estudiantes",
        "responde las dudas cuando se le pregunta",
        "conoce bien la materia que dicta",
        "las clases suelen ser productivas",
        "se nota que prepara el material con anticipacion",
        "la retroalimentacion que da es util",
        "mantiene un buen ambiente en el aula",
        "es puntual con los horarios de clase",
        "explica con paciencia cuando hace falta",
        "deja tareas acordes a lo visto en clase",
        "es razonable con los tiempos de entrega",
        "sabe mantener el orden sin ser estricto de mas",
        "da ejemplos que ayudan a entender la teoria",
        "es consistente con la forma de calificar",
    ],
    "neutra": [
        "cumple con lo basico de dar la clase",
        "explica el tema aunque a veces falta mas detalle",
        "es accesible cuando se le busca para preguntas",
        "lleva un ritmo de clase razonable",
        "no hay mayor problema con la forma de dar la materia",
        "cumple con el contenido del curso",
        "el trato en general es correcto",
        "la forma de calificar es entendible",
        "las clases son aceptables, ni destacan ni decepcionan",
        "cumple con lo que pide el curso sin mas",
        "responde cuando se le escribe o se le pregunta",
        "el curso en general estuvo dentro de lo esperado",
        "cumple con el rol sin inconvenientes grandes",
        "da la materia de forma correcta, sin mas",
    ],
    "negativa": [
        "al menos es puntual con los horarios",
        "responde si se le insiste con la pregunta",
        "conoce el tema aunque le cuesta explicarlo",
        "cumple con subir el material, aunque tarde",
        "no hay mayor queja del trato personal",
        "al menos deja claro que entra en el examen",
        "se nota que sabe del tema, aunque la forma de enseñarlo falla",
        "cumple con dar las clases en el horario establecido",
        "responde los correos, aunque demora",
        "no tengo mucho que rescatar, pero tampoco fue grosero",
    ],
    "muy_negativa": [
        "la verdad no encuentro mucho que rescatar",
        "al menos cumple con venir a clase",
        "no fue grosero en el trato, eso si",
        "no tengo nada bueno en especifico que mencionar",
        "respondia solo si uno insistia bastante",
        "cumplio con dar las clases, nada mas que destacar",
        "sinceramente no hubo mucho que valorar",
        "no puedo decir mucho positivo de este curso",
    ],
}

_FACETS_MEJORAR_GENERAL: dict[str, list[str]] = {
    "muy_positiva": [
        "no se me ocurre nada que cambiar",
        "la verdad no tengo ninguna queja",
        "sinceramente todo me parecio muy bien",
        "no le veo ningun punto debil",
        "no hay mucho que objetar, esta muy bien asi",
        "de mi parte no tengo nada que agregar",
        "no encuentro algo puntual que mejorar",
        "para mi esta perfecto tal como esta",
        "no tengo quejas realmente",
        "no se me viene nada a la mente para mejorar",
        "sencillamente no hay nada que cambiar",
        "no identifico ninguna debilidad grande",
        "todo estuvo muy bien a mi parecer",
        "no tengo sugerencias en este momento",
        "podria agregar mas ejemplos practicos, aunque igual va muy bien",
        "tal vez mas recursos visuales para algunos temas, nada grave",
        "quizas un poco mas de tiempo para preguntas al final, aunque no afecta",
        "un poco mas de retroalimentacion detallada no estaria mal, aunque ya esta bien asi",
        "podria variar un poco mas la dinamica de clase, aunque no es necesario",
        "nada importante, quiza subir el material con un poco mas de anticipacion",
    ],
    "positiva": [
        "podria dar un poco mas de ejemplos practicos en clase",
        "a veces el ritmo es rapido, podria bajarle un poco",
        "un poco mas de retroalimentacion detallada en las tareas ayudaria",
        "podria usar mas recursos visuales para los temas complicados",
        "mas espacio para preguntas al final de cada clase estaria bien",
        "podria subir el material con un poco mas de anticipacion",
        "a veces falta variar un poco la forma de explicar",
        "podria dar mas practica guiada antes de las evaluaciones",
        "un poco mas de claridad en los criterios de calificacion ayudaria",
        "podria ser un poco mas flexible con los plazos de entrega",
        "estaria bien un repaso rapido antes de cada evaluacion",
        "podria explicar con mas ejemplos de la vida real",
        "a veces se siente apurado el avance de los temas",
        "mas retroalimentacion durante el semestre, no solo al final, ayudaria",
        "podria fomentar mas la participacion en clase",
        "un poco mas de material de apoyo no estaria de mas",
    ],
    "neutra": [
        "podria mejorar bastante la forma de explicar los temas dificiles",
        "falta mas retroalimentacion sobre como se califica",
        "las clases podrian ser mas dinamicas en general",
        "podria organizar mejor el tiempo dentro de cada clase",
        "haria falta mas ejemplos practicos para entender la teoria",
        "podria estar mas disponible para resolver dudas fuera de clase",
        "la forma de evaluar podria ser mas clara desde el inicio",
        "podria variar la metodologia, se siente repetitiva",
        "faltaria mas orden en como se presenta el contenido",
        "podria dar mas herramientas para estudiar antes de los examenes",
        "el ritmo de la clase podria ajustarse, a veces es confuso",
        "podria mejorar la comunicacion de cambios o fechas",
        "faltan mas espacios de practica antes de las evaluaciones",
        "podria ser mas consistente con los criterios de calificacion",
    ],
    "negativa": [
        "deberia mejorar bastante la forma de explicar, cuesta entender",
        "falta mucha mas retroalimentacion sobre los errores",
        "las clases se sienten desorganizadas la mayoria del tiempo",
        "deberia estar mas disponible para resolver dudas",
        "la forma de calificar no queda clara casi nunca",
        "falta mas paciencia con las preguntas de los estudiantes",
        "deberia prepararse mejor antes de cada clase",
        "hace falta mas respeto en el trato con algunos estudiantes",
        "los examenes no reflejan bien lo visto en clase",
        "deberia cumplir mejor con los horarios y el cronograma",
        "falta mucho mas apoyo para quienes se quedan atras",
        "la comunicacion sobre fechas y cambios deja bastante que desear",
        "deberia mejorar notablemente la manera de dar retroalimentacion",
        "hace falta mas estructura en como se dicta el curso",
    ],
    "muy_negativa": [
        "deberia replantear por completo la forma de dar la clase",
        "casi no hay retroalimentacion util en todo el semestre",
        "las clases son dificiles de seguir por la desorganizacion",
        "el trato hacia los estudiantes deberia mejorar bastante",
        "la forma de calificar se siente injusta varias veces",
        "hace mucha falta mas disposicion para resolver dudas",
        "el curso necesita un cambio grande en como se dicta",
        "deberia tomarse mas en serio la preparacion de las clases",
        "la comunicacion con los estudiantes es practicamente nula",
        "faltan explicaciones claras en casi todos los temas",
        "deberia mejorar mucho el respeto hacia las preguntas de los estudiantes",
        "el curso completo necesitaria una revision seria",
    ],
}

# ---------------------------------------------------------------------------
# Capa de plantillas (lo que realmente multiplica el espacio de salidas):
# apertura/prefijo opcional, conector entre 2 fragmentos, y cierre opcional.
# ---------------------------------------------------------------------------
_APERTURAS_MANTENER = [
    "Lo que mas rescato es que",
    "Destaco que",
    "Lo que mas valoro es que",
    "Lo que mas me gusta es que",
    "Algo que hay que resaltar es que",
    "De lo que mas me quedo es que",
    "Para mi lo mejor es que",
    "Hay que reconocer que",
    "Sin duda lo mejor es que",
    "Me parece genial que",
    "",  # standalone (clausula capitalizada directamente)
]
_PREFIJOS_MEJORA = [
    "", "", "",
    "Sinceramente, ",
    "Honestamente, ",
    "En mi opinion, ",
    "Creo que ",
    "Para ser honesto, ",
    "La verdad, ",
    "Si tuviera que decir algo, ",
]
_CONECTORES = [
    " y ",
    "; ademas, ",
    ", y tambien ",
    ", sin dejar de lado que ",
    ", lo mismo que ",
    " y, por si fuera poco, ",
]
_CIERRES_POSITIVO = [
    "", "", "", "",
    " Se nota el compromiso.",
    " Eso se agradece mucho.",
    " Vale la pena mencionarlo.",
    " Eso hace la diferencia.",
    " De verdad se aprecia.",
    " Se lo reconozco.",
]
_CIERRES_NEUTRO = [
    "", "", "", "",
    " Eso es lo que puedo decir.",
    " Asi lo vi yo.",
    " Nada mas por ahora.",
    " Eso seria todo.",
]
_CIERRES_NEGATIVO = [
    "", "", "",
    " Espero que se tome en cuenta.",
    " Ojala se pueda mejorar pronto.",
    " Es algo que afecta bastante.",
    " Seria bueno que se revise.",
]

_CIERRES_POR_BANDA_MANTENER = {
    "muy_positiva": _CIERRES_POSITIVO,
    "positiva": _CIERRES_POSITIVO,
    "neutra": _CIERRES_NEUTRO,
    "negativa": _CIERRES_NEUTRO,
    "muy_negativa": _CIERRES_NEUTRO,
}
_CIERRES_POR_BANDA_MEJORA = {
    "muy_positiva": _CIERRES_POSITIVO,
    "positiva": _CIERRES_NEUTRO,
    "neutra": _CIERRES_NEUTRO,
    "negativa": _CIERRES_NEGATIVO,
    "muy_negativa": _CIERRES_NEGATIVO,
}


def _cap(s: str) -> str:
    return s[0].upper() + s[1:] if s else s


def _unir_fragmentos(rng: random.Random, fragmentos: list[str]) -> str:
    if len(fragmentos) == 1:
        return fragmentos[0]
    out = fragmentos[0]
    for frag in fragmentos[1:]:
        out += rng.choice(_CONECTORES) + frag
    return out


def _armar_mantener(rng: random.Random, banda: str, criterios_altos: list[str]) -> str:
    if criterios_altos:
        orden = list(criterios_altos)
        rng.shuffle(orden)
        fragmentos = [rng.choice(_FRASE_FORTALEZA[c]) for c in orden]
        # Con 1 solo criterio especifico, el espacio de combinaciones es
        # chico (puede haber cientos de filas reales con la misma señal
        # exacta) — se mezcla con un facet general para multiplicar la
        # variedad posible, igual que si tuviera 2 criterios.
        if len(fragmentos) == 1:
            pool = _FACETS_MANTENER_GENERAL[banda]
            if rng.random() < 0.6:
                fragmentos.append(rng.choice(pool))
    else:
        pool = _FACETS_MANTENER_GENERAL[banda]
        n = 2 if (len(pool) > 4 and rng.random() < 0.35) else 1
        fragmentos = rng.sample(pool, k=min(n, len(pool)))

    cuerpo = _unir_fragmentos(rng, fragmentos)
    apertura = rng.choice(_APERTURAS_MANTENER)
    base = f"{apertura} {cuerpo}" if apertura else _cap(cuerpo)
    cierre = rng.choice(_CIERRES_POR_BANDA_MANTENER[banda])
    return f"{base}.{cierre}"


def _armar_mejorar(rng: random.Random, banda: str, criterios_bajos: list[str]) -> str:
    if criterios_bajos:
        orden = list(criterios_bajos)
        rng.shuffle(orden)
        fragmentos = [rng.choice(_FRASE_MEJORA[c]) for c in orden]
        if len(fragmentos) == 1:
            pool = _FACETS_MEJORAR_GENERAL[banda]
            if rng.random() < 0.6:
                fragmentos.append(rng.choice(pool))
    else:
        pool = _FACETS_MEJORAR_GENERAL[banda]
        n = 2 if (len(pool) > 4 and rng.random() < 0.25) else 1
        fragmentos = rng.sample(pool, k=min(n, len(pool)))

    cuerpo = _unir_fragmentos(rng, fragmentos)
    prefijo = rng.choice(_PREFIJOS_MEJORA)
    base = f"{prefijo}{cuerpo}" if prefijo else _cap(cuerpo)
    cierre = rng.choice(_CIERRES_POR_BANDA_MEJORA[banda])
    return f"{base}.{cierre}"


def _generar_unico(semilla_base: str, generador_fn: Callable[[random.Random], str],
                    usados: set[str], intentos_max: int = 300) -> str:
    """Reintenta con una semilla distinta (determinista: semilla_base#intento)
    hasta producir algo que no este en `usados`. Esto es lo que garantiza
    cero duplicados de verdad, no solo el tamaño del banco de frases."""
    candidato = ""
    for intento in range(intentos_max):
        rng = random.Random(f"{semilla_base}#{intento}")
        candidato = generador_fn(rng)
        if candidato not in usados:
            usados.add(candidato)
            return candidato
    # Caida de emergencia (no deberia pasar con los tamaños de banco actuales):
    # fuerza unicidad con un hash de la semilla completa (unico por fila —
    # OJO: semilla_base[-N:] NO sirve aqui porque todas las semillas de una
    # misma columna terminan igual, ej. "|mejorar", y el sufijo saldria
    # identico para todas las filas que caen en esta rama).
    sufijo = hashlib.md5(semilla_base.encode("utf-8")).hexdigest()[:6]
    candidato_final = f"{candidato} ({sufijo})"
    usados.add(candidato_final)
    return candidato_final


def generar_respuestas_manuales(ruta_contextos: str, ruta_salida: str) -> int:
    contextos: list[dict[str, Any]] = json.loads(Path(ruta_contextos).read_text(encoding="utf-8"))
    respuestas: dict[str, dict[str, str]] = {}
    usados_mantener: set[str] = set()
    usados_mejorar: set[str] = set()

    for ctx in contextos:
        mantener = _generar_unico(
            f"{ctx['id']}|mantener",
            lambda rng: _armar_mantener(rng, ctx["banda_polaridad"], ctx["criterios_altos"]),
            usados_mantener,
        )
        mejorar = _generar_unico(
            f"{ctx['id']}|mejorar",
            lambda rng: _armar_mejorar(rng, ctx["banda_polaridad"], ctx["criterios_bajos"]),
            usados_mejorar,
        )
        respuestas[ctx["id"]] = {"mantener": mantener, "mejorar": mejorar}

    Path(ruta_salida).write_text(json.dumps(respuestas, ensure_ascii=False, indent=1), encoding="utf-8")
    return len(respuestas)
