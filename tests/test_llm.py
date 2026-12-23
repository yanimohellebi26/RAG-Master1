"""
Choix du fournisseur LLM (core.llm), sans appel reseau.

Les embeddings Vertex sont testes avec un transport httpx simule.
"""

import json

import httpx
import pytest

from core import llm

KEY_VARS = ("VERTEX_API_KEY", "VERTEX_PROJECT", "VERTEX_LOCATION", "GEMINI_MODEL",
            "OPENAI_API_KEY", "LLM_PROVIDER")


@pytest.fixture
def clean_env(monkeypatch):
    for var in KEY_VARS:
        monkeypatch.delenv(var, raising=False)
    return monkeypatch


def test_no_key_means_no_provider(clean_env):
    assert llm.provider() is None
    assert not llm.is_configured()
    with pytest.raises(RuntimeError, match="VERTEX_API_KEY"):
        llm.get_chat_model()
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        llm.get_embeddings()


def test_vertex_needs_key_and_project(clean_env):
    clean_env.setenv("VERTEX_API_KEY", "test-key")
    assert llm.provider() is None
    clean_env.setenv("VERTEX_PROJECT", "demo-project")
    assert llm.provider() == "vertex"


def test_vertex_wins_unless_openai_is_forced(clean_env):
    clean_env.setenv("VERTEX_API_KEY", "test-key")
    clean_env.setenv("VERTEX_PROJECT", "demo-project")
    clean_env.setenv("OPENAI_API_KEY", "sk-test")
    assert llm.provider() == "vertex"
    clean_env.setenv("LLM_PROVIDER", "openai")
    assert llm.provider() == "openai"
    assert llm.chat_model_name() == "gpt-4o-mini"
    assert llm.embedding_model_name() == "text-embedding-3-small"


def test_vertex_chat_model_uses_openai_compatible_endpoint(clean_env):
    clean_env.setenv("VERTEX_API_KEY", "test-key")
    clean_env.setenv("VERTEX_PROJECT", "demo-project")
    chat = llm.get_chat_model(temperature=0.0)
    assert chat.model_name == "google/gemini-3.5-flash"
    assert chat.openai_api_base == (
        "https://aiplatform.googleapis.com/v1/projects/demo-project"
        "/locations/global/endpoints/openapi"
    )
    assert chat.default_headers == {"x-goog-api-key": "test-key"}
    assert chat.reasoning_effort == "minimal"
    assert chat.temperature == 0.0


def test_regional_vertex_host(clean_env):
    assert llm.vertex_openai_base_url("p", "europe-west1").startswith(
        "https://europe-west1-aiplatform.googleapis.com/v1/projects/p/locations/europe-west1/"
    )


def _fake_vertex(calls, fail_first=False):
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        calls.append({
            "url": str(request.url),
            "key": request.headers.get("x-goog-api-key"),
            "instances": body["instances"],
        })
        if fail_first and len(calls) == 1:
            return httpx.Response(429, json={"error": "quota"})
        preds = [
            {"embeddings": {"values": [float(len(inst["content"])), 1.0]}}
            for inst in body["instances"]
        ]
        return httpx.Response(200, json={"predictions": preds})

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_vertex_embeddings_batches_and_task_types():
    calls = []
    emb = llm.VertexEmbeddings(
        api_key="test-key", project="demo-project", batch_size=2,
        client=_fake_vertex(calls),
    )
    vectors = emb.embed_documents(["a", "bb", "ccc"])
    assert vectors == [[1.0, 1.0], [2.0, 1.0], [3.0, 1.0]]
    assert [len(c["instances"]) for c in calls] == [2, 1]
    assert all(i["task_type"] == "RETRIEVAL_DOCUMENT" for c in calls for i in c["instances"])
    assert calls[0]["key"] == "test-key"
    assert calls[0]["url"].endswith(
        "/projects/demo-project/locations/global/publishers/google/models/"
        "gemini-embedding-001:predict"
    )

    assert emb.embed_query("dddd") == [4.0, 1.0]
    assert calls[-1]["instances"] == [{"content": "dddd", "task_type": "RETRIEVAL_QUERY"}]


def test_vertex_embeddings_ask_for_a_shorter_vector_only_when_told():
    sent = []

    def handler(request):
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"predictions": [{"embeddings": {"values": [1.0]}}]})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    llm.VertexEmbeddings(api_key="k", project="p", client=client).embed_query("a")
    llm.VertexEmbeddings(api_key="k", project="p", client=client, dimensions=768).embed_query("a")
    assert "parameters" not in sent[0]
    assert sent[1]["parameters"] == {"outputDimensionality": 768}


def test_vertex_embeddings_retry_on_429(monkeypatch):
    monkeypatch.setattr(llm.time, "sleep", lambda _s: None)
    calls = []
    emb = llm.VertexEmbeddings(
        api_key="k", project="p", client=_fake_vertex(calls, fail_first=True),
    )
    assert emb.embed_query("abc") == [3.0, 1.0]
    assert len(calls) == 2


def test_vertex_embeddings_error_is_raised():
    client = httpx.Client(transport=httpx.MockTransport(
        lambda request: httpx.Response(403, json={"error": "denied"}),
    ))
    emb = llm.VertexEmbeddings(api_key="k", project="p", client=client)
    with pytest.raises(RuntimeError, match="HTTP 403"):
        emb.embed_query("abc")
