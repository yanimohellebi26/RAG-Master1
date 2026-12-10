"""
Test de bout en bout hors ligne : corpus d'exemple -> index ChromaDB -> API /api/chat.

Les appels OpenAI sont remplaces par :
- un embedding lexical deterministe (sac de mots hache), suffisant pour que la
  recherche vectorielle retrouve le bon document ;
- un modele de chat factice (FakeListChatModel) qui renvoie des reponses fixees.

Ce test valide la chaine complete (chargement, decoupage, indexation, recherche
hybride, reformulation, streaming SSE) sans cle API. La qualite des reponses du
vrai modele se mesure avec l'evaluation (python -m scripts.evaluate), qui
necessite OPENAI_API_KEY.
"""

import hashlib
import json
import math
import os
from pathlib import Path

import pytest
from langchain_community.vectorstores import Chroma
from langchain_core.embeddings import Embeddings
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_text_splitters import RecursiveCharacterTextSplitter

os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
EXAMPLE_CORPUS = PROJECT_ROOT / "examples" / "corpus"


class HashingEmbeddings(Embeddings):
    """Embedding lexical deterministe : sac de mots projete par hachage, normalise."""

    def __init__(self, dim: int = 512) -> None:
        self.dim = dim

    def _embed(self, text: str) -> list[float]:
        from core.retrieval import _tokenize

        vec = [0.0] * self.dim
        for token in _tokenize(text):
            idx = int(hashlib.md5(token.encode("utf-8")).hexdigest(), 16) % self.dim
            vec[idx] += 1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


@pytest.fixture
def example_documents(monkeypatch):
    """Charge le corpus d'exemple avec le chargeur de l'indexeur."""
    import core.indexer as indexer

    monkeypatch.setattr(indexer, "COURSES_DIR", EXAMPLE_CORPUS)
    docs, processed, current = indexer.load_all_documents()
    return docs, processed, current


@pytest.fixture
def example_chunks(example_documents):
    docs, _, _ = example_documents
    splitter = RecursiveCharacterTextSplitter(chunk_size=600, chunk_overlap=100)
    return splitter.split_documents(docs)


@pytest.fixture
def example_store(tmp_path, example_chunks):
    return Chroma.from_documents(
        example_chunks,
        HashingEmbeddings(),
        persist_directory=str(tmp_path / "chroma"),
    )


def test_example_corpus_is_loaded_with_metadata(example_documents):
    docs, processed, current = example_documents

    assert len(processed) == 3
    assert processed == current
    assert {d.metadata["matiere"] for d in docs} == {
        "Algorithmique",
        "Intelligence Artificielle",
        "Logique & Prolog",
    }
    assert {d.metadata["doc_type"] for d in docs} == {"CM"}
    assert all(len(d.metadata["file_hash"]) == 64 for d in docs)


def test_example_corpus_is_chunked(example_documents, example_chunks):
    docs, _, _ = example_documents
    assert len(example_chunks) > len(docs)
    assert all(len(c.page_content) <= 600 for c in example_chunks)


@pytest.mark.parametrize(
    ("query", "expected_file"),
    [
        ("complexite du tri fusion", "cours_tris.txt"),
        ("unification des termes en Prolog", "cours_prolog.txt"),
        ("surapprentissage et validation croisee", "cours_apprentissage.txt"),
    ],
)
def test_hybrid_search_finds_relevant_course(example_store, example_chunks, query, expected_file):
    from core.retrieval import BM25Index, hybrid_search

    results = hybrid_search(query, example_store, BM25Index(example_chunks), k=3)
    assert results
    assert results[0].metadata["filename"] == expected_file


def test_subject_filter(example_store):
    results = example_store.similarity_search(
        "complexite", k=5, filter={"matiere": "Logique & Prolog"}
    )
    assert results
    assert all(r.metadata["matiere"] == "Logique & Prolog" for r in results)


def test_chat_endpoint_end_to_end(monkeypatch, example_store, example_chunks):
    """POST /api/chat : reformulation, recherche hybride, puis reponse en streaming SSE."""
    from api import create_app
    from api.services.rag import rag_service
    from core.retrieval import BM25Index

    answer = "Le tri fusion a une complexite en O(n log n)."
    llm = FakeListChatModel(
        responses=[
            json.dumps({"rewritten": "complexite tri fusion", "keywords": ["tri fusion"]}),
            answer,
        ]
    )
    monkeypatch.setattr(rag_service, "_vectorstore", example_store)
    monkeypatch.setattr(rag_service, "_llm", llm)
    monkeypatch.setattr(rag_service, "_bm25_index", BM25Index(example_chunks))
    monkeypatch.setattr(rag_service, "_chat_history", [])

    client = create_app().test_client()
    resp = client.post(
        "/api/chat",
        json={"question": "Quelle est la complexite du tri fusion ?", "nb_sources": 3},
    )

    assert resp.status_code == 200
    assert resp.mimetype == "text/event-stream"
    events = [
        json.loads(line[len("data: "):])
        for line in resp.get_data(as_text=True).splitlines()
        if line.startswith("data: ")
    ]

    meta = events[0]
    assert meta["type"] == "meta"
    assert meta["rewritten_query"] == "complexite tri fusion"
    assert meta["steps"] == ["query_rewrite", "hybrid_search"]
    assert meta["sources"][0]["filename"] == "cours_tris.txt"
    assert meta["sources"][0]["matiere"] == "Algorithmique"

    tokens = "".join(e["content"] for e in events if e["type"] == "token")
    assert tokens == answer
    assert events[-1]["type"] == "done"
    assert len(rag_service.chat_history) == 2


def test_chat_endpoint_rejects_invalid_question():
    from api import create_app

    client = create_app().test_client()
    resp = client.post("/api/chat", json={"question": "<script>alert(1)</script>"})
    assert resp.status_code == 400
