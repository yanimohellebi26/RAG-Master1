"""
Banc d'essai public : jeu de questions, calculs, et accord entre les JSON bruts,
les tableaux et le README. Ni cle ni reseau.
"""

import json
from pathlib import Path

import pytest
from langchain_core.documents import Document

from core.retrieval import BM25Index
from evaluation import benchmark as bench
from evaluation import dataset
from scripts import fetch_eval_corpus

README = Path(__file__).resolve().parent.parent / "README.md"


@pytest.fixture(scope="module")
def chunks():
    return dataset.load_chunks()


@pytest.fixture(scope="module")
def questions():
    return dataset.load_questions()


# -- Jeu de questions --------------------------------------------------------


def test_the_public_dataset_is_valid(chunks, questions):
    assert dataset.validate(questions, chunks) == []
    assert fetch_eval_corpus.check() == []
    assert sum(q["answerable"] for q in questions) >= 60
    assert sum(not q["answerable"] for q in questions) >= 10
    assert len({q["subject"] for q in questions}) == 10


# -- Calculs -----------------------------------------------------------------


def test_rank_metrics():
    assert bench.reciprocal_rank(["a", "b", "c"], ["b", "c"]) == 0.5
    assert bench.reciprocal_rank(["a"], ["z"]) == 0.0
    assert bench.found_at(["a", "b"], ["b"], 1) == 0.0
    assert bench.found_at(["a", "b"], ["b"], 2) == 1.0


def test_bootstrap_interval_contains_the_mean_and_is_repeatable():
    values = [0.0] * 20 + [1.0] * 40
    low, high = bench.bootstrap_ci(values)
    assert low < 2 / 3 < high
    assert (low, high) == bench.bootstrap_ci(values)
    assert bench.bootstrap_ci([1.0] * 10) == (1.0, 1.0)


def test_paired_difference_ignores_missing_questions():
    mean, low, high, n = bench.paired_difference({"a": 1.0, "b": 0.5}, {"b": 0.0, "c": 1.0})
    assert (mean, low, high, n) == (0.5, 0.5, 0.5, 1)


def test_missing_scores_are_left_out():
    judgements = {"items": {
        "bm25/q1/completeness": {"score": 0.0},
        "bm25/q2/completeness": {"score": None, "error": "delai"},
    }}
    assert bench.judge_scores(judgements, "bm25", "completeness") == {"q1": 0.0}


def test_stability_summary_separates_constant_and_changing_scores():
    items = {}
    for repeat, (steady, moving) in enumerate(zip([1.0, 1.0, 1.0], [0.5, 1.0, None]), 1):
        items[f"hybride/q1/completeness/{repeat}"] = {"score": steady}
        items[f"hybride/q2/completeness/{repeat}"] = {"score": moving}
    row = bench.stability_summary({"config": {"repeats": 3}, "items": items})["completeness"]
    assert (row["answers"], row["changed"], row["missing"]) == (2, 1, 1)
    assert row["max_range"] == 0.5
    assert row["run_means"] == [0.75, 1.0, 1.0]


def test_failed_calls_are_retried_and_others_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(bench, "RESULTS_DIR", tmp_path)
    calls = []

    def job(name, result):
        return lambda: calls.append(name) or result

    bench.run_missing("t.json", {
        "ok": job("ok", {"score": 1.0}), "ko": job("ko", {"score": None, "error": "429"}),
    }, {"m": 1}, fresh=False)
    bench.run_missing("t.json", {
        "ok": job("ok", {}), "ko": job("ko", {"score": 0.5}),
    }, {"m": 1}, fresh=False)
    assert sorted(calls) == ["ko", "ko", "ok"]
    assert json.loads((tmp_path / "t.json").read_text())["items"]["ko"] == {"score": 0.5}
    with pytest.raises(SystemExit):  # autre modele : pas de melange
        bench.run_missing("t.json", {}, {"m": 2}, fresh=False)


def test_bm25_variant_needs_no_vector_store():
    docs = [Document(page_content="le tri fusion divise la liste"),
            Document(page_content="une base relationnelle normalisee"),
            Document(page_content="un graphe oriente")]
    found = bench.search(bench.BM25, "tri fusion", None, BM25Index(docs))
    assert found[0] is docs[0]


# -- Resultats publies -------------------------------------------------------


def test_every_answer_and_score_is_published(questions):
    answers = bench.read_json(bench.ANSWERS_FILE)["items"]
    judgements = bench.read_json(bench.JUDGEMENTS_FILE)["items"]
    for variant, question in bench.answer_keys(questions):
        key = f"{variant}/{question['id']}"
        assert key in answers
        if not answers[key].get("error"):
            for metric in bench.metrics_for(variant, question):
                assert f"{key}/{metric}" in judgements


def test_bm25_results_can_be_recomputed_without_a_key(chunks, questions):
    published = bench.read_json(bench.RETRIEVAL_FILE)["items"]
    index = BM25Index(chunks)
    for question in questions:
        found = [
            doc.metadata[dataset.META_CHUNK_ID]
            for doc in bench.search(bench.BM25, question["question"], None, index)
        ]
        assert published[question["id"]]["retrieved"][bench.BM25] == found


def test_the_readme_shows_the_tables_computed_from_the_raw_files():
    readme = README.read_text(encoding="utf-8")
    assert bench.all_tables() in readme
    tables = bench.RESULTS_DIR / bench.TABLES_FILE
    assert tables.read_text(encoding="utf-8") == bench.all_tables() + "\n"
    published = bench.RESULTS_DIR / bench.STABILITY_TABLE
    assert bench.stability_rows() == published.read_text(encoding="utf-8")
