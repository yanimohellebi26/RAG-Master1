#!/usr/bin/env python3
"""
Donnees de la demo en ligne (frontend/ sans l'API Flask), sans cle ni reseau.

Ecrit dans frontend/src/demo/data/ :

- corpus.json    : les 339 passages du corpus public (evaluation/corpus), leurs
                   articles, et des classements BM25 de reference calcules par
                   core.retrieval.BM25Index pour verifier le portage JS ;
- config.json    : equivalent de GET /api/config pour la demo ;
- benchmark.json : resultats du banc d'essai public (evaluation/results), que
                   la page Evaluation affiche tels quels.

Les vecteurs de la recherche semantique (embeddings.bin) demandent une cle :
``python -m evaluation.demo_search vectors``.

Usage :
    python -m scripts.export_demo            # ecrit les fichiers
    python -m scripts.export_demo --check    # echoue si les fichiers sont perimes
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from langchain_core.documents import Document  # noqa: E402

from core.config import PROJECT_ROOT  # noqa: E402
from core.constants import META_FILEPATH, META_MATIERE, STOP_WORDS_FR, TOOL_LABELS  # noqa: E402
from evaluation import benchmark as bench  # noqa: E402
from evaluation.dataset import CORPUS_DIR, load_chunks, load_questions  # noqa: E402
from evaluation.demo_search import DATA_DIR, bm25_index, fold_accents  # noqa: E402

# Questions dont le classement BM25 calcule ici sert de reference au test du
# portage JavaScript (frontend/tests/bm25.test.js).
REFERENCE_QUERIES = [
    "Quelle est la complexité du tri fusion ?",
    "complexite du tri rapide dans le pire des cas",
    "Expliquer l'unification en Prolog",
    "Mes classes sont très déséquilibrées : comment découper mes données ?",
    "xyzzy plugh",
]
REFERENCE_DEPTH = 20

# Questions proposees a l'ouverture de la demo, une par cas a montrer. Les rangs
# cites en note viennent de l'index BM25 (tests/test_demo_export.py).
DEMO_SUGGESTIONS = [
    {
        "question": "Pourquoi Google ignore-t-il certains sites remplis par des scripts ?",
        "note": "Par les mots, le bon passage n'est pas dans les dix premiers.",
    },
    {
        "question": "Comment valider un modèle quand une classe est rare ?",
        "note": "8e résultat par les mots, 1er par le sens.",
    },
    {
        "question": "Pourquoi le tri fusion est-il en n log n ?",
        "note": "La question reprend les mots du cours : les deux recherches s'accordent.",
    },
    {
        "question": "Quel port Neo4j ouvre-t-il par défaut pour Bolt ?",
        "note": "Absent du cours. L'assistant doit le dire, pas l'inventer.",
    },
]
# Interface anglaise : questions en anglais, posées au même corpus français.
DEMO_SUGGESTIONS_EN = [
    {
        "question": "Why does Google ignore some sites that are full of scripts?",
        "note": "English question, French course: by words, the right passage is not in the first ten.",
    },
    {
        "question": "How do you validate a model when one class is rare?",
        "note": "The passage is in French: search by meaning still puts it first.",
    },
    {
        "question": "What does the CAP theorem say?",
        "note": "The acronym is the same in both languages: 3rd result by words, 1st by meaning.",
    },
    {
        "question": "Which port does Neo4j open by default for Bolt?",
        "note": "Not in the course. The assistant has to say so, not make it up.",
    },
]


def build_corpus(chunks: list[Document]) -> dict:
    sources = json.loads((CORPUS_DIR / "SOURCES.json").read_text(encoding="utf-8"))
    articles = {a["file"]: a for a in sources["articles"]}
    files = sorted({c.metadata[META_FILEPATH] for c in chunks})
    position = {file: i for i, file in enumerate(files)}
    subjects = {c.metadata[META_FILEPATH]: c.metadata[META_MATIERE] for c in chunks}

    bm25 = bm25_index(chunks)
    order = {id(doc): i for i, doc in enumerate(bm25.documents)}
    return {
        "description": (
            "Passages d'articles de Wikipedia en francais (CC BY-SA 4.0), "
            "generes par scripts/export_demo.py depuis evaluation/corpus."
        ),
        "k1": bm25.k1,
        "b": bm25.b,
        "stop_words": sorted(STOP_WORDS_FR),
        "articles": [
            {
                "file": file,
                "title": articles[file]["title"],
                "url": articles[file]["url"],
                "matiere": subjects[file],
            }
            for file in files
        ],
        "chunks": [
            {"article": position[c.metadata[META_FILEPATH]], "text": c.page_content}
            for c in chunks
        ],
        "checks": [
            {
                "query": query,
                "ranking": [
                    [order[id(doc)], score]
                    for doc, score in bm25.query(fold_accents(query), k=REFERENCE_DEPTH)
                ],
            }
            for query in REFERENCE_QUERIES
        ],
    }


def _summary(values: dict[str, float], scale: float = 100, digits: int = 1) -> dict | None:
    """Moyenne et intervalle a 95 %, arrondis comme dans TABLEAUX.md."""
    if not values:
        return None
    low, high = bench.bootstrap_ci(list(values.values()))
    mean = sum(values.values()) / len(values)
    mean, low, high = (float(f"{scale * x:.{digits}f}") for x in (mean, low, high))
    return {"mean": mean, "low": low, "high": high, "n": len(values)}


def build_benchmark() -> dict:
    retrieval = bench.read_json(bench.RETRIEVAL_FILE)
    judgements = bench.read_json(bench.JUDGEMENTS_FILE)
    sources = json.loads((CORPUS_DIR / "SOURCES.json").read_text(encoding="utf-8"))
    articles = {a["file"]: a for a in sources["articles"]}
    questions = load_questions()
    usage = bench.read_json(bench.DEMO_USAGE_FILE)

    searches = []
    for variant in bench.SEARCHES:
        scores = bench.retrieval_scores(retrieval, variant)
        searches.append({
            "id": variant,
            "label": bench.LABELS[variant],
            **{f"recall_{k}": _summary(scores[f"R@{k}"]) for k in bench.RECALL_AT},
            "mrr": _summary(scores["MRR"], scale=1, digits=3),
        })

    grades = {
        (variant, metric): bench.judge_scores(judgements, variant, metric)
        for variant in bench.VARIANTS
        for metric in (bench.COMPLETENESS, bench.FAITHFULNESS, bench.FLAG)
    }
    details = []
    for q in questions:
        item = retrieval["items"][q["id"]]
        detail = {
            "id": q["id"],
            "matiere": q["subject"],
            "question": q["question"],
            "answerable": q["answerable"],
        }
        if q["answerable"]:
            source = articles[q["source"]["file"]]
            ranks = {}
            for variant in (bench.BM25, bench.SEMANTIC, bench.HYBRID):
                rank = bench.reciprocal_rank(item["retrieved"][variant], item["relevant"])
                ranks[variant] = round(1 / rank) if rank else None
            detail |= {
                "expected": q["expected_answer"],
                "passage": q["source"]["passage"],
                "title": source["title"],
                "url": source["url"],
                "ranks": ranks,
            }
        metric = bench.COMPLETENESS if q["answerable"] else bench.FLAG
        detail["grades"] = {
            variant: grades[variant, metric].get(q["id"])
            for variant in bench.VARIANTS
            if q["answerable"] or variant != bench.NO_RETRIEVAL
        }
        measured = usage["items"][q["id"]]
        if not measured.get("error"):
            detail["demo"] = {"ms": measured["ms"], "cost_usd": measured["cost_usd"]}
        details.append(detail)

    return {
        "embedding_model": retrieval["config"]["embedding_model"],
        "chat_model": judgements["config"]["chat_model"].removeprefix("google/"),
        "judge_model": judgements["config"]["judge_model"].removeprefix("google/"),
        "top_k": bench.TOP_K,
        "answerable": sum(q["answerable"] for q in questions),
        "unanswerable": sum(not q["answerable"] for q in questions),
        "searches": searches,
        "answers": [
            {
                "id": variant,
                "label": bench.LABELS[variant],
                "completeness": _summary(grades[variant, bench.COMPLETENESS]),
                "faithfulness": _summary(grades[variant, bench.FAITHFULNESS]),
                "flag": _summary(grades[variant, bench.FLAG]),
            }
            for variant in bench.VARIANTS
        ],
        "usage": {
            "chat_model": usage["config"]["chat_model"].removeprefix("google/"),
            "date": usage["config"]["date"],
            "rows": bench.demo_usage_summary(),
        },
        "questions": details,
    }


def build_files() -> dict[str, object]:
    chunks = load_chunks()
    config = {
        "subjects": sorted({c.metadata[META_MATIERE] for c in chunks}),
        "copilot_available": False,
        "copilot_ready": False,
        "copilot_models": [],
        "tool_labels": TOOL_LABELS,
        "demo": {
            "num_articles": len({c.metadata[META_FILEPATH] for c in chunks}),
            "num_chunks": len(chunks),
            "suggestions": DEMO_SUGGESTIONS,
            "suggestions_en": DEMO_SUGGESTIONS_EN,
        },
    }
    return {
        "corpus.json": build_corpus(chunks),
        "config.json": config,
        "benchmark.json": build_benchmark(),
    }


def serialize(data: object) -> str:
    return json.dumps(data, ensure_ascii=False, indent=1) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Donnees de la demo en ligne")
    parser.add_argument(
        "--check",
        action="store_true",
        help="verifie que les fichiers versionnes sont a jour, sans les ecrire",
    )
    args = parser.parse_args()

    files = build_files()
    stale = []
    for name, data in files.items():
        path = DATA_DIR / name
        content = serialize(data)
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != content:
                stale.append(name)
            continue
        DATA_DIR.mkdir(parents=True, exist_ok=True)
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
