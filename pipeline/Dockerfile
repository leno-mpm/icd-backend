# Imagen pesada (varios GB): spaCy + transformers + torch descargan modelos
# grandes de NLP. Pensada para correrse puntualmente (`docker compose run`),
# no como servicio siempre-vivo — ver perfil "pipeline" en docker-compose.yml.
FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends gcc \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && python -m spacy download es_core_news_lg

COPY . .

# Sin CMD por defecto: se invoca explicitamente, ej.
#   docker compose run pipeline python -m scraper.ingest CCPG1051
#   docker compose run pipeline python main.py validacion
