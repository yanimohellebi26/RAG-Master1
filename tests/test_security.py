"""Application locale : écoute sur cette machine, origines, et corps de requête mal formés."""

import json

import pytest
from langchain_core.language_models.fake_chat_models import FakeListChatModel

from api import create_app
from core.constants import FLASK_HOST


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("DEMO_MODE", raising=False)
    monkeypatch.delenv("CORS_ORIGIN", raising=False)
    return create_app().test_client()


def test_listens_on_this_machine_by_default():
    assert FLASK_HOST == "127.0.0.1"


def test_pages_of_other_sites_cannot_call_the_api(client, monkeypatch):
    from api.services.gmail import gmail_service

    monkeypatch.setattr(type(gmail_service), "connected", property(lambda self: True))
    monkeypatch.setattr(gmail_service, "send_email", lambda **mail: {"success": True})
    mail = {"to": "a@example.org", "subject": "Objet", "body": "Texte"}

    def send(origin):
        return client.post(
            "/api/gmail/send", data=mail, content_type="multipart/form-data",
            headers={"Origin": origin} if origin else {},
        ).status_code

    for origin in ("https://example.com", "null", "http://localhost.example.com", "http://[mal"):
        assert send(origin) == 403
    # L'interface (Flask ou Vite) et les outils en ligne de commande
    for origin in ("http://localhost:5173", "http://127.0.0.1:5000", None):
        assert send(origin) == 200


def test_host_of_another_name_is_not_trusted(client):
    response = client.post(
        "/api/clear", json={}, headers={"Origin": "http://site.example", "Host": "site.example"}
    )
    assert response.status_code == 403


def test_configured_origin_is_accepted(client, monkeypatch):
    monkeypatch.setenv("CORS_ORIGIN", "https://interface.example")
    response = client.post("/api/clear", json={}, headers={"Origin": "https://interface.example"})
    assert response.status_code == 200


def test_public_demo_accepts_its_own_page(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "1")
    demo = create_app().test_client()
    for origin, code in (("https://demo.example", 200), ("https://autre.example", 403)):
        headers = {"Origin": origin, "Host": "demo.example"}
        assert demo.post("/api/clear", json={}, headers=headers).status_code == code


@pytest.mark.parametrize("body", [[1], "x", 5, {"question": 5}, {"question": ["a"]}])
def test_malformed_chat_request_is_a_400(client, body):
    response = client.post("/api/chat", json=body)
    assert response.status_code == 400
    assert response.get_json()["error"]


class BrokenAfterOneToken(FakeListChatModel):
    def _stream(self, *args, **kwargs):
        yield next(super()._stream(*args, **kwargs))
        raise RuntimeError("503 du fournisseur")


@pytest.mark.parametrize("broken", ["recherche", "modèle"])
def test_failure_during_the_stream_is_reported(
    client, monkeypatch, example_store, example_chunks, broken
):
    from api.blueprints import chat
    from api.services.rag import rag_service
    from core.retrieval import BM25Index

    monkeypatch.setattr(rag_service, "_vectorstore", example_store)
    monkeypatch.setattr(rag_service, "_llm", BrokenAfterOneToken(responses=["Bonjour"]))
    monkeypatch.setattr(rag_service, "_bm25_index", BM25Index(example_chunks))
    monkeypatch.setattr(rag_service, "_chat_history", [])
    if broken == "recherche":
        def unavailable(**kwargs):
            raise RuntimeError("503 des embeddings")
        monkeypatch.setattr(chat, "enhanced_retrieve", unavailable)

    response = client.post(
        "/api/chat", json={"question": "Le tri fusion ?", "enable_rewrite": False}
    )
    events = [
        json.loads(line[6:])
        for line in response.get_data(as_text=True).splitlines() if line.startswith("data: ")
    ]
    assert events[-1]["type"] == "error"
    assert "Réessayez" in events[-1]["message"]
    assert "503" not in events[-1]["message"]
    assert [e["type"] for e in events[:-1]] == ([] if broken == "recherche" else ["meta", "token"])
    assert rag_service.chat_history == []
