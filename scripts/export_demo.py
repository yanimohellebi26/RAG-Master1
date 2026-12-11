#!/usr/bin/env python3
"""
Export de la demo statique hors ligne (frontend seul, sans backend ni cle d'API).

Charge le corpus d'exemple (examples/corpus) avec le chargeur de l'indexeur,
le decoupe en passages, construit l'index BM25 de core.retrieval et ecrit dans
frontend/src/demo/data/ :

- index.json        : passages, statistiques BM25 (idf, frequences, longueurs)
                      et classements de reference pour verifier le portage JS ;
- config.json       : equivalent de GET /api/config pour la demo ;
- eval_latest.json  : equivalent de GET /api/eval/latest ;
- eval_history.json : equivalent de GET /api/eval/history.

Le navigateur ne fait que tokeniser la question et calculer le score BM25
(frontend/src/demo/bm25.js). Aucun modele de langage n'est appele.

Usage :
    python -m scripts.export_demo            # ecrit les fichiers
    python -m scripts.export_demo --check    # echoue si les fichiers sont perimes
"""

from __future__ import annotations

import argparse
import json
import sys
import unicodedata
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from langchain_core.documents import Document  # noqa: E402
from langchain_text_splitters import RecursiveCharacterTextSplitter  # noqa: E402

import core.indexer as indexer  # noqa: E402
from core.config import PROJECT_ROOT  # noqa: E402
from core.constants import (  # noqa: E402
    META_DOC_TYPE,
    META_FILENAME,
    META_MATIERE,
    STOP_WORDS_FR,
    TOOL_LABELS,
)
from core.retrieval import BM25Index  # noqa: E402
from evaluation.evaluator import list_eval_history, load_results  # noqa: E402

EXAMPLE_CORPUS = PROJECT_ROOT / "examples" / "corpus"
OUTPUT_DIR = PROJECT_ROOT / "frontend" / "src" / "demo" / "data"

# Le corpus d'exemple tient en trois fiches courtes : des passages de 600
# caracteres (comme les tests hors ligne) plutot que les 3000 de config.yaml,
# prevus pour des supports de cours complets.
DEMO_CHUNK_SIZE = 600
DEMO_CHUNK_OVERLAP = 100

# Questions dont le classement BM25 calcule ici sert de reference au test du
# portage JavaScript (frontend/tests/bm25.test.js).
REFERENCE_QUERIES = [
    "Quelle est la complexité du tri fusion ?",
    "Pourquoi le tri rapide n'est-il pas stable ?",
    "Expliquer l'unification en Prolog",
    "Que fait la coupure (cut) en Prolog ?",
    "Différence entre apprentissage supervisé et non supervisé",
    "Comment limiter le surapprentissage ?",
    "precision rappel score F1",
    "question sans rapport avec le corpus : recette de cuisine",
]

# Questions proposees sur l'ecran d'accueil de la demo.
DEMO_SUGGESTIONS = REFERENCE_QUERIES[:6]


def fold_accents(text: str) -> str:
    """Retire les diacritiques (e accent aigu -> e) ; meme regle que bm25.js.

    Le corpus d'exemple est ecrit sans accents : sans ce pliage, une question
    tapee avec accents (complexite accentue) ne retrouverait pas le mot.
    """
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def load_chunks() -> list[Document]:
    """Charge et decoupe le corpus d'exemple, dans un ordre deterministe."""
    previous = indexer.COURSES_DIR
    indexer.COURSES_DIR = EXAMPLE_CORPUS
    try:
        docs, _, _ = indexer.load_all_documents()
    finally:
        indexer.COURSES_DIR = previous

    docs.sort(key=lambda d: d.metadata.get(META_FILENAME, ""))
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=DEMO_CHUNK_SIZE,
        chunk_overlap=DEMO_CHUNK_OVERLAP,
    )
    return splitter.split_documents(docs)


def build_index(chunks: list[Document]) -> dict:
    """Index BM25 (core.retrieval.BM25Index) serialise pour le navigateur."""
    folded = [
        Document(page_content=fold_accents(c.page_content), metadata=c.metadata)
        for c in chunks
    ]
    bm25 = BM25Index(folded)
    position = {id(doc): i for i, doc in enumerate(folded)}

    checks = []
    for query in REFERENCE_QUERIES:
        ranked = bm25.query(fold_accents(query), k=len(folded))
        checks.append({
            "query": query,
            "ranking": [[position[id(doc)], score] for doc, score in ranked],
        })

    return {
        "description": (
            "Index BM25 du corpus d'exemple, genere par scripts/export_demo.py "
            "avec core.retrieval.BM25Index (texte sans accents)."
        ),
        "chunk_size": DEMO_CHUNK_SIZE,
        "chunk_overlap": DEMO_CHUNK_OVERLAP,
        "k1": bm25.k1,
        "b": bm25.b,
        "avgdl": bm25._avgdl,
        "stop_words": sorted(STOP_WORDS_FR),
        "idf": dict(sorted(bm25._idf.items())),
        "chunks": [
            {
                "text": chunk.page_content,
                META_MATIERE: chunk.metadata.get(META_MATIERE, ""),
                META_DOC_TYPE: chunk.metadata.get(META_DOC_TYPE, ""),
                META_FILENAME: chunk.metadata.get(META_FILENAME, ""),
                "length": len(tokens),
                "tf": dict(freq),
            }
            for chunk, tokens, freq in zip(chunks, bm25._doc_tokens, bm25._doc_freqs)
        ],
        "checks": checks,
    }


def build_files() -> dict[str, object]:
    chunks = load_chunks()
    subjects = sorted({c.metadata.get(META_MATIERE, "") for c in chunks})

    latest = load_results()
    config = {
        "subjects": subjects,
        "copilot_available": False,
        "copilot_ready": False,
        "copilot_models": [],
        "tool_labels": TOOL_LABELS,
        "demo": {
            "mode": "offline",
            "files": sorted({c.metadata.get(META_FILENAME, "") for c in chunks}),
            "num_chunks": len(chunks),
            "suggestions": DEMO_SUGGESTIONS,
        },
    }
    return {
        "index.json": build_index(chunks),
        "config.json": config,
        "eval_latest.json": asdict(latest) if latest is not None else None,
        "eval_history.json": list_eval_history(),
    }


def serialize(data: object) -> str:
    return json.dumps(data, ensure_ascii=False, indent=1) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Export de la demo hors ligne")
    parser.add_argument(
        "--check",
        action="store_true",
        help="verifie que les fichiers versionnes sont a jour, sans les ecrire",
    )
    args = parser.parse_args()

    files = build_files()
    stale = []
    for name, data in files.items():
        path = OUTPUT_DIR / name
        content = serialize(data)
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != content:
                stale.append(name)
            continue
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        print(f"  {path.relative_to(PROJECT_ROOT)} ({len(content.encode())} octets)")

    if stale:
        print(
            "Fichiers de la demo perimes : " + ", ".join(stale)
            + "\nRegenerer avec : python -m scripts.export_demo",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
