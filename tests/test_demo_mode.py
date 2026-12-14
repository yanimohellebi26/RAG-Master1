"""
Mode demo public (DEMO_MODE=1) : liste blanche d'endpoints, quota par IP,
historique non partage entre visiteurs. Aucun appel reseau.
"""

import json

import pytest
from langchain_core.language_models.fake_chat_models import FakeListChatModel


@pytest.fixture
def demo_client(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "1")
    monkeypatch.setenv("DEMO_DAILY_QUOTA", "2")
    from api import create_app

    app = create_app()
    return app.test_client()


def _ask(client, question, ip):
    return client.post(
        "/api/chat",
        json={"question": question, "nb_sources": 3},
        headers={"X-Forwarded-For": ip},
    )


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/gmail/status"),
        ("GET", "/api/gdrive/status"),
        ("GET", "/api/notion/status"),
        ("POST", "/api/eval/run"),
        ("POST", "/api/copilot"),
        ("GET", "/api/mcp/servers"),
    ],
)
def test_personal_and_costly_endpoints_are_disabled(demo_client, method, path):
    resp = demo_client.open(path, method=method, json={})
    assert resp.status_code == 403
    assert "demo" in resp.get_json()["error"]


def test_read_only_endpoints_stay_available(demo_client):
    assert demo_client.get("/api/config").status_code == 200
    assert demo_client.get("/api/eval/history").status_code == 200


def test_quota_per_ip(demo_client):
    # Questions invalides : rejetees par la validation (400) mais comptees.
    first = _ask(demo_client, "<script>", "203.0.113.1")
    assert first.status_code == 400
    assert first.headers["X-Demo-Quota-Remaining"] == "1"
    assert _ask(demo_client, "<script>", "203.0.113.1").status_code == 400

    blocked = _ask(demo_client, "<script>", "203.0.113.1")
    assert blocked.status_code == 429
    assert "Quota" in blocked.get_json()["error"]

    # Une autre adresse IP garde son propre quota.
    assert _ask(demo_client, "<script>", "203.0.113.2").status_code == 400


def test_demo_chat_is_capped_and_stateless(monkeypatch, demo_client, example_store, example_chunks):
    """Ni historique partage, ni re-ranking/compression, sources plafonnees."""
    from api.demo import DEMO_MAX_SOURCES
    from api.services.rag import rag_service
    from core.retrieval import BM25Index

    rewrite = json.dumps({"rewritten": "tri fusion", "keywords": []})
    llm = FakeListChatModel(responses=[rewrite, "Reponse A."])
    monkeypatch.setattr(rag_service, "_vectorstore", example_store)
    monkeypatch.setattr(rag_service, "_llm", llm)
    monkeypatch.setattr(rag_service, "_bm25_index", BM25Index(example_chunks))
    monkeypatch.setattr(rag_service, "_chat_history", [])

    resp = demo_client.post(
        "/api/chat",
        json={
            "question": "Quelle est la complexite du tri fusion ?",
            "nb_sources": 50,
            "enable_rerank": True,
            "enable_compress": True,
        },
        headers={"X-Forwarded-For": "198.51.100.7"},
    )
    assert resp.status_code == 200
    events = [
        json.loads(line[len("data: "):])
        for line in resp.get_data(as_text=True).splitlines()
        if line.startswith("data: ")
    ]
    meta = events[0]
    assert meta["steps"] == ["query_rewrite", "hybrid_search"]
    assert meta["num_docs"] <= DEMO_MAX_SOURCES
    assert "".join(e["content"] for e in events if e["type"] == "token") == "Reponse A."

    assert rag_service.chat_history == []


def test_demo_chat_never_scrapes_youtube(monkeypatch, demo_client, example_store, example_chunks):
    """Une demande de video passe par le RAG : pas de requete sortante vers YouTube."""
    from api.services.rag import rag_service
    from api.services.youtube import youtube_service
    from core.retrieval import BM25Index

    calls = []
    monkeypatch.setattr(youtube_service, "search_videos", lambda *a, **kw: calls.append(a) or {})
    rewrite = json.dumps({"rewritten": "tri fusion", "keywords": []})
    monkeypatch.setattr(rag_service, "_vectorstore", example_store)
    monkeypatch.setattr(rag_service, "_llm", FakeListChatModel(responses=[rewrite, "Reponse B."]))
    monkeypatch.setattr(rag_service, "_bm25_index", BM25Index(example_chunks))

    resp = _ask(demo_client, "je veux une video sur le tri fusion", "198.51.100.8")
    assert resp.status_code == 200
    meta = json.loads(resp.get_data(as_text=True).splitlines()[0][len("data: "):])
    assert calls == []
    assert meta["steps"] == ["query_rewrite", "hybrid_search"]


def test_chat_without_api_key_returns_503(monkeypatch, demo_client):
    """Sans cle ni index, erreur JSON lisible avant le flux (et non un 500)."""
    import api.services.rag as rag_module

    for var in ("VERTEX_API_KEY", "VERTEX_PROJECT", "OPENAI_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(rag_module.rag_service, "_vectorstore", None)
    monkeypatch.setattr(rag_module.rag_service, "_llm", None)

    resp = _ask(demo_client, "Quelle est la complexite du tri fusion ?", "198.51.100.9")
    assert resp.status_code == 503
    error = resp.get_json()["error"]
    assert "VERTEX_API_KEY" in error and "OPENAI_API_KEY" in error


def test_demo_mode_is_off_by_default(monkeypatch):
    monkeypatch.delenv("DEMO_MODE", raising=False)
    from api import create_app

    app = create_app()
    assert not app.config.get("DEMO_MODE")
    resp = app.test_client().post("/api/chat", json={"question": "<script>"})
    assert "X-Demo-Quota-Remaining" not in resp.headers
