#!/usr/bin/env python3
"""
Serveur MCP (SDK officiel, transport stdio) : recherche dans les cours.

    python mcp_server.py                              # dossier de config.yaml
    RAG_COURSES_DIR=examples/corpus python mcp_server.py

Deux outils, en lecture seule : ``list_subjects`` et ``search_courses``. Sans
index ni cle, la recherche est BM25 ; si l'index ChromaDB existe et qu'une cle
est configuree, c'est la recherche hybride de l'application.
"""

from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any

from langchain_core.documents import Document
from mcp.server.fastmcp import FastMCP

from core import llm as llm_provider
from core.config import CHROMA_DIR, COURSES_DIR
from core.constants import META_DOC_TYPE, META_FILENAME, META_MATIERE
from core.corpus import load_chunks
from core.retrieval import BM25Index, hybrid_search

logger = logging.getLogger(__name__)

MAX_RESULTS = 20

server = FastMCP("rag-master1")


@lru_cache(maxsize=1)
def course_index() -> BM25Index:
    return BM25Index(load_chunks(COURSES_DIR))


@lru_cache(maxsize=1)
def vector_store() -> Any | None:
    """Base vectorielle de l'application, ou None (pas d'index ou pas de cle)."""
    if not CHROMA_DIR.exists() or not llm_provider.is_configured():
        return None
    from langchain_community.vectorstores import Chroma

    return Chroma(
        persist_directory=str(CHROMA_DIR),
        embedding_function=llm_provider.get_embeddings(),
    )


def subjects() -> list[str]:
    return sorted({doc.metadata[META_MATIERE] for doc in course_index().documents})


def _bm25(question: str, subject: str, k: int) -> list[Document]:
    index = course_index()
    ranked = index.query(question, k=len(index.documents))
    return [doc for doc, _ in ranked if not subject or doc.metadata[META_MATIERE] == subject][:k]


@server.tool()
def list_subjects() -> list[str]:
    """Matieres disponibles, utilisables comme filtre de search_courses."""
    return subjects()


@server.tool()
def search_courses(question: str, subject: str = "", max_results: int = 5) -> dict[str, Any]:
    """Cherche des passages de cours qui repondent a une question.

    Args:
        question: question en langage naturel, en francais.
        subject: matiere a laquelle se limiter (voir list_subjects), vide pour toutes.
        max_results: nombre de passages renvoyes, de 1 a 20.
    """
    if subject and subject not in subjects():
        raise ValueError(f"Matiere inconnue : {subject}. Disponibles : {', '.join(subjects())}")
    k = min(max(max_results, 1), MAX_RESULTS)
    method, docs = "bm25", None
    store = vector_store()
    if store is not None:
        try:
            docs = hybrid_search(
                question, store, course_index(), k=k,
                filter_dict={META_MATIERE: subject} if subject else None,
            )
            method = "hybrid"
        except Exception:
            logger.exception("Recherche hybride impossible, repli sur BM25")
    if docs is None:
        docs = _bm25(question, subject, k)
    return {
        "method": method,
        "passages": [
            {
                "subject": doc.metadata[META_MATIERE],
                "type": doc.metadata[META_DOC_TYPE],
                "file": doc.metadata[META_FILENAME],
                "text": doc.page_content,
            }
            for doc in docs
        ],
    }


if __name__ == "__main__":
    server.run()
