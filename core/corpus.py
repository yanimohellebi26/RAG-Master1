"""Passages d'un dossier de cours, en memoire : sans base vectorielle ni cle."""

from __future__ import annotations

import contextlib
import io
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

import core.indexer as indexer
from core.config import CHUNK_OVERLAP, CHUNK_SIZE
from core.constants import META_FILEPATH

META_CHUNK_ID = "chunk_id"


@contextlib.contextmanager
def _indexing(corpus_dir: Path) -> Iterator[None]:
    """Fait lire *corpus_dir* au chargeur de l'indexeur, sans son journal."""
    previous = indexer.COURSES_DIR
    indexer.COURSES_DIR = corpus_dir
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            yield
    finally:
        indexer.COURSES_DIR = previous


def load_chunks(corpus_dir: Path) -> list[Document]:
    """Passages du corpus, charges et decoupes comme par l'application.

    Memes chargeur et reglages (chunk_size, chunk_overlap de config.yaml) que
    ``python -m scripts.index``. L'ordre et les identifiants
    (``Algo/tri_fusion.txt#0``) sont deterministes, et le chemin local est
    remplace par le chemin relatif au corpus.
    """
    with _indexing(corpus_dir):
        docs, _, _ = indexer.load_all_documents()
    for doc in docs:
        relative = Path(doc.metadata[META_FILEPATH]).relative_to(corpus_dir)
        doc.metadata[META_FILEPATH] = relative.as_posix()
        doc.metadata.pop("source", None)
    docs.sort(key=lambda d: d.metadata[META_FILEPATH])

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    chunks = splitter.split_documents(docs)
    seen: Counter = Counter()
    for chunk in chunks:
        name = chunk.metadata[META_FILEPATH]
        chunk.metadata[META_CHUNK_ID] = f"{name}#{seen[name]}"
        seen[name] += 1
    return chunks
