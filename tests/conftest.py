"""
Shared pytest fixtures for the RAG Master 1 test suite.
"""

import hashlib
import math
import os
import tempfile
import shutil
from pathlib import Path

import pytest
from dotenv import load_dotenv
from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from langchain_community.vectorstores import Chroma
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

load_dotenv()
os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
EXAMPLE_CORPUS = PROJECT_ROOT / "examples" / "corpus"


# ---------------------------------------------------------------------------
# Offline fixtures (no API key): example corpus + deterministic embedding
# ---------------------------------------------------------------------------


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
    return indexer.load_all_documents()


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


# ---------------------------------------------------------------------------
# OpenAI fixtures (tests marked requires_openai)
# ---------------------------------------------------------------------------


@pytest.fixture
def temp_chroma_dir():
    """Create a temporary directory for ChromaDB during tests."""
    temp_dir = tempfile.mkdtemp()
    yield Path(temp_dir)
    shutil.rmtree(temp_dir, ignore_errors=True)


@pytest.fixture
def embeddings():
    """Create embeddings instance for tests."""
    return OpenAIEmbeddings(
        model="text-embedding-3-small",
        openai_api_key=OPENAI_API_KEY,
    )


@pytest.fixture
def llm():
    """Create LLM instance for tests."""
    return ChatOpenAI(
        model="gpt-4o-mini",
        temperature=0.1,
        openai_api_key=OPENAI_API_KEY,
    )


@pytest.fixture
def sample_documents():
    """Create sample documents for testing."""
    return [
        Document(
            page_content="Le tri fusion est un algorithme de tri avec une complexite O(n log n).",
            metadata={"matiere": "Algorithmique", "doc_type": "CM", "filename": "algo.txt"},
        ),
        Document(
            page_content="L'apprentissage supervise utilise des donnees etiquetees pour entrainer un modele.",
            metadata={"matiere": "Intelligence Artificielle", "doc_type": "CM", "filename": "ia.txt"},
        ),
        Document(
            page_content="Prolog utilise l'unification pour rendre deux termes identiques.",
            metadata={"matiere": "Logique & Prolog", "doc_type": "CM", "filename": "prolog.txt"},
        ),
    ]


@pytest.fixture
def vectorstore(temp_chroma_dir, embeddings, sample_documents):
    """Create a test vectorstore with sample documents."""
    return Chroma.from_documents(
        sample_documents,
        embeddings,
        persist_directory=str(temp_chroma_dir),
    )
