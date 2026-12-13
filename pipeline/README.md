# ICD_v2 — pipeline de datos reales de ESPOL (Computación)

Primer entregable del track ICD_v2: extrae datos **reales** de la carrera de
Computación desde la API pública de SAAC, y genera encuestas **sintéticas
pero calibradas** a esos datos reales (no inventadas al azar), para alimentar
el mismo tipo de pipeline de NLP + AHP + TOPSIS que ya existe en
`Notebook/ICD_v1/` del proyecto (ver ese folder para el diseño original).

Este folder vive dentro de `icd-backend` pero es independiente del código
.NET — es Python puro, pensado para correr aparte (job/contenedor) y
eventualmente escribir a la misma Postgres que usa el backend.

## Qué hay hoy (validado contra datos reales)

- `config.py` — alcance y parámetros (ver más abajo el porqué de 2024+).
- `preguntas.py` — mapeo pregunta→criterio, validado contra el instrumento
  real vigente ("ESTÁNDAR 2024").
- `scraper/saac_client.py` + `scraper/ingest.py` — scraping real de SAAC,
  paginado, resumible, sin necesitar login (confirmado: es una API pública).
- `sintetico/generador_respuestas.py` — reconstruye encuestas individuales
  sintéticas a partir de la distribución REAL de respuestas (no una
  aproximación estadística: literalmente el mismo multiconjunto de valores
  que respondieron los estudiantes reales, solo que no sabemos qué
  estudiante dio qué respuesta).
- `sintetico/generador_comentarios.py` — genera los comentarios
  "mantener"/"mejorar" (que no existen públicamente en ningún lado) con un
  LLM, con tono condicionado al promedio de esa fila sintética.
- `db/writer.py` — escribe a Postgres (mismas tablas que migra EF Core en
  `src/Icd.Api/Data`, ver abajo).

## Base de datos (Postgres)

`src/Icd.Api` (.NET) es dueño del esquema vía migraciones EF Core — el
pipeline Python solo hace upserts a esas tablas (`docentes`, `materias`,
`periodos`, `cursos`, `resultados_modelo`), nunca las crea ni las altera.

```bash
# Levantar Postgres local (puerto 5433 — el 5432 puede estar ocupado por un
# Postgres nativo de Windows, ver docker-compose.yml)
cd icd-backend
docker compose up -d postgres

# Aplicar/actualizar el esquema (solo la primera vez o tras cambiar entidades)
cd src/Icd.Api
dotnet ef database update
```

`main.py` escribe a Postgres automáticamente al final de cada corrida
(`DATABASE_URL` en el entorno, default = credenciales de `docker-compose.yml`
para dev local). Usar `--sin-db` para solo generar los CSV de `output/` sin
tocar la base (por ejemplo, si Postgres no está levantado):

```bash
python main.py validacion --sin-db
```

## Lo que todavía NO está (próximas fases, ver el plan aprobado)

- Adaptar `Notebook/ICD_v1/2.NLP.ipynb` y `3..5.*.ipynb` para correr sobre
  esta data (el ICU/AHP/TOPSIS en sí).
- Backend .NET y frontend Angular (hoy `src/Icd.Api` solo tiene el DbContext
  y las migraciones, no endpoints).

## Decisiones de alcance (tomadas con el usuario, con el porqué)

- **Carrera**: Computación (prefijo de código real `CCPG` en SAAC — NO se
  puede filtrar por el campo `programa` de la API porque viene `null` en
  periodos recientes; el prefijo de código es el filtro confiable).
- **Período: 2024 en adelante** (no "2023" como el pedido original). Se
  investigó y ESPOL usó 3 instrumentos distintos en los últimos años:
  2017-2020 (8 preguntas, escala 0-10, sin `area` útil), 2023 (14 preguntas,
  con "Uso de la Tecnología" en vez de un equivalente a "Gestión del Aula y
  Comportamiento"), y 2024-2026 ("ESTÁNDAR 2024": 15 preguntas, escala 0-5,
  5 áreas que la propia API etiqueta casi igual que los 5 criterios del
  proyecto). Incluir 2023 dejaría una columna del TOPSIS sistemáticamente
  vacía para esas filas — se decidió no hacerlo.
- **Nombres reales** de docentes y materias (ya públicos en SAAC).
- **Comentarios con LLM**, no plantillas — requiere `GEMINI_API_KEY` (capa
  gratuita de aistudio.google.com).
- **`CCPG1035` (Materia Integradora de Computación) queda excluida**: es un
  curso tipo capstone con su propio instrumento de evaluación ("Evaluación
  de aprendizaje", preguntas distintas a las del "ESTÁNDAR 2024"). Son 20
  de los 437 cursos reales 2024+ (los otros 417, en 54 materias, sí usan el
  instrumento estándar y se procesan sin problema). `scraper/ingest.py`
  simplemente loggea el error y sigue — no hace falta tocar nada para que
  el resto del pipeline funcione, el dato de CCPG1035 nunca llega a
  `preguntas_por_curso__completo.jsonl`.

## Cómo correr (validación en un subconjunto chico)

```bash
pip install -r requirements.txt

# Scraping real de 1 materia (rápido, para probar el flujo)
python -m scraper.ingest CCPG1051

# Scraping real de TODO el catálogo de Computación (lento, pega ~110+
# materias x ~pocos paralelos x periodos 2024+ x 2 llamadas c/u — dejar
# correr en background)
python -m scraper.ingest
```

Los archivos quedan en `output/raw/`:
- `materias_computacion__{tag}.json`
- `cursos_2023_plus__{tag}.json` (el nombre quedó del diseño original; en la
  práctica solo contiene cursos 2024+, ver `config.ANIO_MINIMO`)
- `preguntas_por_curso__{tag}.jsonl` (uno por línea, resumible — si se corta
  a la mitad, correr de nuevo salta lo ya hecho)

`{tag}` es `validacion` cuando se pasan códigos explícitos o un límite, y
`completo` para la corrida real sin argumentos.

### Generar las encuestas sintéticas de un curso ya scrapeado

```python
import json
from sintetico.generador_respuestas import generar_filas_sinteticas

with open("output/raw/preguntas_por_curso__completo.jsonl", encoding="utf-8") as f:
    registros = [json.loads(l) for l in f if l.strip()]

filas = generar_filas_sinteticas(registros[0])
```

### Generar comentarios (requiere `GEMINI_API_KEY` en el entorno)

Key gratuita en https://aistudio.google.com/apikey.

```bash
export GEMINI_API_KEY=AIza...
```

Sin la key, `GeneradorComentarios` cae a un modo plantilla (frases fijas) —
**solo para probar que el resto del pipeline no se rompe**, no es el
entregable final. `config.LLM_MAX_COMENTARIOS_POR_CORRIDA` limita cuántos
comentarios reales se piden al LLM por corrida (control de costo/cuota
mientras se valida el enfoque a mayor escala — la capa gratuita de Gemini
tiene límite de solicitudes por minuto, ver `config.LLM_MODEL_COMENTARIOS`
si hace falta cambiar de modelo).

## Sé un buen ciudadano con el servidor de SAAC

Esto le pega a un servidor institucional que no fue diseñado para scraping
masivo. `config.SAAC_REQUEST_DELAY_SECONDS` (default 0.4s) pausa entre
requests — no lo bajes para "ir más rápido" sin pensarlo dos veces.
