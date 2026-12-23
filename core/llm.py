"""
LLM provider -- chat model and embeddings used by the RAG pipeline.

Two providers, chosen from the environment (``.env``):

- **Gemini through Vertex AI** (``VERTEX_API_KEY`` + ``VERTEX_PROJECT``).
  Chat goes through the OpenAI-compatible endpoint of Vertex, so the same
  ``ChatOpenAI`` client serves both providers; in Vertex express mode the key
  travels in the ``x-goog-api-key`` header. That endpoint refuses API keys for
  embeddings, so ``gemini-embedding-001`` is called through ``:predict``.
- **OpenAI** (``OPENAI_API_KEY``): ``gpt-4o-mini`` and
  ``text-embedding-3-small``.

Vertex wins when both are configured; ``LLM_PROVIDER=openai`` (or ``vertex``)
forces the choice. The two embedding models do not share a vector space
(1536 vs 3072 dimensions): switching provider means re-indexing
(``python -m scripts.index -f``).

The environment is read at call time, so tests can change it with
``monkeypatch.setenv`` / ``delenv``.
"""

from __future__ import annotations

import os
import time

import httpx
from langchain_core.embeddings import Embeddings
from langchain_openai import ChatOpenAI, OpenAIEmbeddings

import core.config  # noqa: F401  -- loads .env before the variables are read
from core.constants import (
    EMBEDDING_MODEL,
    LLM_JUDGE_TEMPERATURE,
    LLM_MODEL,
    LLM_TEMPERATURE,
)

PROVIDER_VERTEX = "vertex"
PROVIDER_OPENAI = "openai"

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash"
# Evaluation judge: another model than the one that writes the answers. Same
# family, so a shared bias remains possible (see the limits in the README).
DEFAULT_GEMINI_JUDGE_MODEL = "gemini-3.8-flash"
VERTEX_EMBEDDING_MODEL = "gemini-embedding-001"

# One retry and a bounded wait: a stuck request must not hang a chat stream.
REQUEST_TIMEOUT_S = 60.0
MAX_RETRIES = 2

NO_PROVIDER_MESSAGE = (
    "Aucune cle LLM configuree : definir VERTEX_API_KEY et VERTEX_PROJECT "
    "(Gemini via Vertex AI) ou OPENAI_API_KEY dans .env."
)


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


def provider() -> str | None:
    """Return ``"vertex"``, ``"openai"`` or None when no key is configured."""
    vertex_ready = bool(_env("VERTEX_API_KEY") and _env("VERTEX_PROJECT"))
    openai_ready = bool(_env("OPENAI_API_KEY"))
    forced = _env("LLM_PROVIDER").lower()
    if forced == PROVIDER_OPENAI and openai_ready:
        return PROVIDER_OPENAI
    if forced == PROVIDER_VERTEX and vertex_ready:
        return PROVIDER_VERTEX
    if vertex_ready:
        return PROVIDER_VERTEX
    if openai_ready:
        return PROVIDER_OPENAI
    return None


def is_configured() -> bool:
    return provider() is not None


def chat_model_name() -> str:
    """Model id sent to the API (``google/...`` on the Vertex endpoint)."""
    if provider() == PROVIDER_VERTEX:
        return f"google/{_env('GEMINI_MODEL', DEFAULT_GEMINI_MODEL)}"
    return LLM_MODEL


def judge_model_name() -> str:
    """Model id of the evaluation judge (``JUDGE_MODEL`` to change it).

    On Vertex the default differs from the chat model. With OpenAI the chat
    model also judges unless ``JUDGE_MODEL`` is set.
    """
    if provider() == PROVIDER_VERTEX:
        return f"google/{_env('JUDGE_MODEL', DEFAULT_GEMINI_JUDGE_MODEL)}"
    return _env("JUDGE_MODEL", LLM_MODEL)


def embedding_model_name() -> str:
    if provider() == PROVIDER_VERTEX:
        return VERTEX_EMBEDDING_MODEL
    return EMBEDDING_MODEL


def _vertex_host(location: str) -> str:
    if location == "global":
        return "aiplatform.googleapis.com"
    return f"{location}-aiplatform.googleapis.com"


def _vertex_base(project: str, location: str) -> str:
    return f"https://{_vertex_host(location)}/v1/projects/{project}/locations/{location}"


def vertex_openai_base_url(project: str, location: str = "global") -> str:
    """Base URL of the OpenAI-compatible chat endpoint of Vertex AI."""
    return f"{_vertex_base(project, location)}/endpoints/openapi"


def vertex_predict_url(project: str, location: str, model: str) -> str:
    return f"{_vertex_base(project, location)}/publishers/google/models/{model}:predict"


# ---------------------------------------------------------------------------
# Chat model
# ---------------------------------------------------------------------------


def get_chat_model(
    temperature: float = LLM_TEMPERATURE,
    model: str | None = None,
    reasoning_effort: str = "minimal",
) -> ChatOpenAI:
    """Chat model of the configured provider (raises if none is configured)."""
    name = provider()
    if name == PROVIDER_VERTEX:
        return ChatOpenAI(
            model=model or chat_model_name(),
            temperature=temperature,
            # Ignored by Vertex: the OpenAI client always sends a bearer token,
            # the real key goes in the x-goog-api-key header.
            api_key="vertex-express",
            base_url=vertex_openai_base_url(
                _env("VERTEX_PROJECT"), _env("VERTEX_LOCATION", "global"),
            ),
            default_headers={"x-goog-api-key": _env("VERTEX_API_KEY")},
            # Gemini thinks before answering and that counts against the
            # output budget: "minimal" skips it (short, uncut answers).
            reasoning_effort=reasoning_effort,
            timeout=REQUEST_TIMEOUT_S,
            max_retries=MAX_RETRIES,
        )
    if name == PROVIDER_OPENAI:
        return ChatOpenAI(
            model=model or LLM_MODEL,
            temperature=temperature,
            api_key=_env("OPENAI_API_KEY"),
            timeout=REQUEST_TIMEOUT_S,
            max_retries=MAX_RETRIES,
        )
    raise RuntimeError(NO_PROVIDER_MESSAGE)


def get_judge_model() -> ChatOpenAI:
    """Evaluation judge: temperature 0, short reasoning before the score.

    ``low`` rather than ``minimal``: Gemini 3.8 Flash refuses ``minimal``.
    """
    return get_chat_model(
        temperature=LLM_JUDGE_TEMPERATURE,
        model=judge_model_name(),
        reasoning_effort="low",
    )


# ---------------------------------------------------------------------------
# Embeddings
# ---------------------------------------------------------------------------


class VertexEmbeddings(Embeddings):
    """``gemini-embedding-001`` through the ``:predict`` endpoint of Vertex AI.

    Documents and queries are embedded with the matching task type
    (``RETRIEVAL_DOCUMENT`` / ``RETRIEVAL_QUERY``), in batches.
    """

    RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})

    def __init__(
        self,
        api_key: str,
        project: str,
        location: str = "global",
        model: str = VERTEX_EMBEDDING_MODEL,
        batch_size: int = 20,
        max_retries: int = MAX_RETRIES,
        client: httpx.Client | None = None,
        dimensions: int | None = None,
    ) -> None:
        self.model = model
        # None: full size (3072). A shorter vector is not normalized by the API.
        self.dimensions = dimensions
        self.batch_size = batch_size
        self.max_retries = max_retries
        self._url = vertex_predict_url(project, location, model)
        self._headers = {"x-goog-api-key": api_key}
        self._client = client or httpx.Client(timeout=REQUEST_TIMEOUT_S)

    def _post(self, payload: dict) -> dict:
        for attempt in range(self.max_retries + 1):
            resp = self._client.post(self._url, headers=self._headers, json=payload)
            if resp.status_code in self.RETRYABLE_STATUS and attempt < self.max_retries:
                time.sleep(2 ** attempt)
                continue
            if resp.status_code != 200:
                raise RuntimeError(
                    f"Vertex embeddings ({self.model}) : HTTP {resp.status_code} "
                    f"{resp.text[:200]}"
                )
            return resp.json()
        raise AssertionError("unreachable")

    def _embed(self, texts: list[str], task_type: str) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start : start + self.batch_size]
            payload: dict = {
                "instances": [{"content": t, "task_type": task_type} for t in batch],
            }
            if self.dimensions:
                payload["parameters"] = {"outputDimensionality": self.dimensions}
            data = self._post(payload)
            vectors.extend(p["embeddings"]["values"] for p in data["predictions"])
        return vectors

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._embed(list(texts), "RETRIEVAL_DOCUMENT")

    def embed_query(self, text: str) -> list[float]:
        return self._embed([text], "RETRIEVAL_QUERY")[0]


def get_embeddings(dimensions: int | None = None) -> Embeddings:
    """Embedding model of the configured provider (raises if none is configured)."""
    name = provider()
    if name == PROVIDER_VERTEX:
        return VertexEmbeddings(
            api_key=_env("VERTEX_API_KEY"),
            project=_env("VERTEX_PROJECT"),
            location=_env("VERTEX_LOCATION", "global"),
            dimensions=dimensions,
        )
    if name == PROVIDER_OPENAI:
        return OpenAIEmbeddings(
            model=EMBEDDING_MODEL, api_key=_env("OPENAI_API_KEY"), dimensions=dimensions,
        )
    raise RuntimeError(NO_PROVIDER_MESSAGE)
