# Image de demonstration : API Flask + interface React compilee, corpus d'exemple.
# Compatible Hugging Face Spaces (Docker, port 7860, utilisateur 1000) et Render
# (variable PORT). Secret a fournir a l'execution : VERTEX_API_KEY
# (+ VERTEX_PROJECT) ou OPENAI_API_KEY.

# --- Etape 1 : build du frontend -------------------------------------------
FROM node:22-alpine AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# --- Etape 2 : API Python ----------------------------------------------------
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    ANONYMIZED_TELEMETRY=False \
    DEMO_MODE=1 \
    DEMO_DAILY_QUOTA=20 \
    RAG_COURSES_DIR=examples/corpus \
    RAG_CHROMA_DIR=chroma_db_example \
    PORT=7860

RUN useradd --create-home --uid 1000 app
WORKDIR /app

COPY requirements.txt ./
RUN pip install -r requirements.txt gunicorn==23.0.0

COPY --chown=app:app . .
COPY --from=frontend --chown=app:app /frontend/dist ./frontend/dist

USER app
EXPOSE 7860
CMD ["sh", "docker/entrypoint.sh"]
