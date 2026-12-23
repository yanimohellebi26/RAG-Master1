"""
Les deux recherches de la demo en ligne, mesurees sur les questions du banc d'essai.

La demo (frontend/) cherche dans les memes 339 passages que le banc d'essai, avec
deux differences qui changent le classement et sont donc mesurees a part :

- **BM25** : les accents sont retires, pour qu'une question tapee sans accents
  retrouve les mots du cours ;
- **semantique** : vecteurs `gemini-embedding-001` reduits a 768 dimensions,
  normalises puis arrondis a des entiers sur 8 bits (260 Ko pour tout le corpus).

    python -m evaluation.demo_search vectors   # frontend/src/demo/data/embeddings.* (cle)
    python -m evaluation.demo_search measure   # evaluation/results/demo_retrieval.json (cle)

Le tableau est ensuite ecrit par ``python -m evaluation.benchmark report``, sans cle.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import sys
import unicodedata

import numpy as np
from langchain_core.documents import Document

from core import llm as llm_provider
from core.config import PROJECT_ROOT
from core.retrieval import BM25Index
from evaluation import benchmark as bench
from evaluation.dataset import META_CHUNK_ID, load_chunks, load_questions, relevant_chunk_ids

DATA_DIR = PROJECT_ROOT / "frontend" / "src" / "demo" / "data"
VECTORS_FILE = DATA_DIR / "embeddings.bin"
VECTORS_META = DATA_DIR / "embeddings.json"
# Trois questions avec leur vecteur : le test Node verifie le meme classement.
JS_CHECKS = PROJECT_ROOT / "frontend" / "tests" / "semantic_checks.json"
JS_CHECK_IDS = ("algo-01", "cwa-01", "ia-06")

DIMENSIONS = 768
TOP_K = 10


def fold_accents(text: str) -> str:
    """Retire les diacritiques (é -> e) ; meme regle que frontend/src/demo/bm25.js."""
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def corpus_digest(chunks: list[Document]) -> str:
    """Empreinte des passages, dans l'ordre : dit si les vecteurs sont perimes."""
    joined = "\x00".join(chunk.page_content for chunk in chunks)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


def bm25_index(chunks: list[Document]) -> BM25Index:
    return BM25Index([
        Document(page_content=fold_accents(c.page_content), metadata=c.metadata)
        for c in chunks
    ])


def shorten(vectors: np.ndarray, dimensions: int = DIMENSIONS) -> np.ndarray:
    """Garde les premieres dimensions, puis ramene chaque vecteur a une norme de 1."""
    cut = np.asarray(vectors, dtype=np.float64)[..., :dimensions]
    return cut / np.linalg.norm(cut, axis=-1, keepdims=True)


def quantize(vectors: np.ndarray) -> np.ndarray:
    """Entiers sur 8 bits : la plus grande valeur absolue du corpus devient 127."""
    return np.rint(vectors * 127 / np.abs(vectors).max()).astype(np.int8)


def semantic_ranking(query: np.ndarray, vectors: np.ndarray, k: int = TOP_K) -> list[int]:
    """Positions des *k* passages les plus proches (cosinus), comme semantic.js."""
    stored = vectors.astype(np.float64)
    scores = stored @ query / np.linalg.norm(stored, axis=1)
    return np.argsort(-scores, kind="stable")[:k].tolist()


def load_vectors() -> np.ndarray:
    return np.frombuffer(VECTORS_FILE.read_bytes(), dtype=np.int8).reshape(-1, DIMENSIONS)


def write_vectors() -> None:
    """Reprend les vecteurs de l'index du banc d'essai et les reduit."""
    bench.build_index()
    store = bench.Chroma(
        persist_directory=str(bench.INDEX_DIR),
        embedding_function=llm_provider.get_embeddings(),
    )
    rows = store.get(include=["embeddings"])
    by_id = dict(zip(rows["ids"], rows["embeddings"]))
    chunks = load_chunks()
    full = np.array([by_id[c.metadata[META_CHUNK_ID]] for c in chunks])
    VECTORS_FILE.write_bytes(quantize(shorten(full)).tobytes())
    VECTORS_META.write_text(json.dumps({
        "model": llm_provider.embedding_model_name(),
        "dimensions": DIMENSIONS,
        "count": len(chunks),
        "corpus_sha256": corpus_digest(chunks),
    }, indent=1) + "\n", encoding="utf-8")
    print(f"{VECTORS_FILE.name} : {len(chunks)} vecteurs, {VECTORS_FILE.stat().st_size} octets")


def measure() -> None:
    chunks = load_chunks()
    ids = [c.metadata[META_CHUNK_ID] for c in chunks]
    vectors = load_vectors()
    bm25 = bm25_index(chunks)
    embeddings = llm_provider.get_embeddings(dimensions=DIMENSIONS)
    items, checks = {}, []
    for question in load_questions():
        query = shorten(np.array(embeddings.embed_query(question["question"])))
        semantic = semantic_ranking(query, vectors)
        items[question["id"]] = {
            "relevant": sorted(relevant_chunk_ids(question, chunks)),
            "retrieved": {
                bench.BM25: [
                    doc.metadata[META_CHUNK_ID]
                    for doc, _ in bm25.query(fold_accents(question["question"]), k=TOP_K)
                ],
                bench.SIMILARITY: [ids[i] for i in semantic],
            },
        }
        if question["id"] in JS_CHECK_IDS:
            checks.append({
                "id": question["id"],
                "query_float32": base64.b64encode(query.astype("<f4").tobytes()).decode(),
                "ranking": semantic,
            })
    bench.write_json(bench.DEMO_RETRIEVAL_FILE, {
        "config": {
            "embedding_model": llm_provider.embedding_model_name(),
            "dimensions": DIMENSIONS, "quantization": "int8", "k": TOP_K,
        },
        "items": items,
    })
    JS_CHECKS.write_text(json.dumps(checks, indent=1) + "\n", encoding="utf-8")
    print(f"{bench.DEMO_RETRIEVAL_FILE} : {len(items)} questions")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Recherches de la demo en ligne")
    parser.add_argument("step", choices=("vectors", "measure"))
    args = parser.parse_args(argv)
    if not llm_provider.is_configured():
        print(llm_provider.NO_PROVIDER_MESSAGE, file=sys.stderr)
        return 1
    {"vectors": write_vectors, "measure": measure}[args.step]()
    return 0


if __name__ == "__main__":
    sys.exit(main())
