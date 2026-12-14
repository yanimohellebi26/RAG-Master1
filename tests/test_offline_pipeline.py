"""
Test de bout en bout hors ligne : corpus d'exemple -> index ChromaDB -> API /api/chat.

Les appels OpenAI sont remplaces par :
- un embedding lexical deterministe (sac de mots hache), suffisant pour que la
  recherche vectorielle retrouve le bon document ;
- un modele de chat factice (FakeListChatModel) qui renvoie des reponses fixees.

Ce test valide la chaine complete (chargement, decoupage, indexation, recherche
hybride, reformulation, streaming SSE) sans cle API. La qualite des reponses du
vrai modele se mesure avec l'evaluation (python -m scripts.evaluate), qui
necessite une cle LLM (Vertex AI ou OpenAI).

Les fixtures example_documents / example_chunks / example_store et
l'embedding HashingEmbeddings sont definis dans conftest.py.
"""

import json

import pytest
from langchain_core.language_models.fake_chat_models import FakeListChatModel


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


@pytest.mark.parametrize("filter_dict", [
    {"matiere": {"$in": ["Logique & Prolog"]}},  # forme envoyee par /api/chat
    {"matiere": "Logique & Prolog"},
])
def test_hybrid_search_applies_subject_filter_to_bm25(example_store, example_chunks, filter_dict):
    """Le filtre par matiere vaut aussi pour la partie BM25 de la recherche hybride."""
    from core.retrieval import BM25Index, hybrid_search

    # Mots des fiches de tris et d'apprentissage : sans filtre, BM25 remonte
    # ces fiches-la, hors de la matiere demandee. k depasse le nombre de chunks
    # Prolog, sinon les resultats semantiques (filtres) occupent toutes les places.
    results = hybrid_search(
        "complexite tri fusion apprentissage supervise", example_store,
        BM25Index(example_chunks), k=10, filter_dict=filter_dict,
    )
    assert results
    assert {r.metadata["matiere"] for r in results} == {"Logique & Prolog"}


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
