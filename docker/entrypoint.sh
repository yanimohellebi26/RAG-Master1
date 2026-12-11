#!/bin/sh
# Indexe le corpus d'exemple au premier demarrage (la cle OpenAI n'est
# disponible qu'a l'execution), puis lance l'API avec gunicorn.
set -e

if [ ! -d "$RAG_CHROMA_DIR" ]; then
    if [ -n "$OPENAI_API_KEY" ]; then
        echo "Indexation du corpus d'exemple ($RAG_COURSES_DIR -> $RAG_CHROMA_DIR)..."
        python -m scripts.index
    else
        echo "ATTENTION : OPENAI_API_KEY absente, corpus non indexe ; le chat ne repondra pas." >&2
    fi
fi

# Un seul processus : le quota par IP de la demo est tenu en memoire.
# Des threads pour servir plusieurs flux SSE en parallele.
exec gunicorn web_app:app \
    --bind "0.0.0.0:${PORT:-7860}" \
    --worker-class gthread --workers 1 --threads 8 \
    --timeout 120
