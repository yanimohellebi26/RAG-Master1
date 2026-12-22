"""
Notation de l'evaluation, sans appel reseau : ce que le juge recoit, ce que
devient un appel en echec ou une note illisible, et le compte des mots-cles.
"""

import json

import pytest
from langchain_core.documents import Document
from langchain_core.language_models.fake_chat_models import FakeListChatModel

from evaluation import evaluator
from evaluation.evaluator import (
    AnswerMetrics,
    RetrievalMetrics,
    SingleEvalResult,
    _parse_llm_score,
    compute_keyword_ratio,
    compute_semantic_similarity,
    evaluate_answer,
    judge,
    load_results,
    run_evaluation,
    summarize,
)


class RecordingLLM:
    """Faux modele : garde les invites recues, renvoie les reponses fournies."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.prompts = []

    def invoke(self, messages):
        self.prompts.append("\n".join(m.content for m in messages.to_messages()))
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        return type("Reply", (), {"content": reply})()


def score(value):
    return json.dumps({"score": value, "justification": "test"})


# ---------------------------------------------------------------------------
# Ce que le juge recoit
# ---------------------------------------------------------------------------


def test_the_judge_gets_the_whole_context_and_answer():
    context = "debut-contexte " + "x" * 15_000 + " fin-contexte"
    answer = "debut-reponse " + "y" * 6_000 + " fin-reponse"
    llm = RecordingLLM(score(1.0))

    evaluate_answer("Question ?", "Attendu", answer, context, ["mot"], llm)

    faithfulness, relevance, completeness = llm.prompts
    assert context in faithfulness
    assert all(answer in prompt for prompt in (faithfulness, relevance, completeness))


# ---------------------------------------------------------------------------
# Echec d'appel et note illisible : valeur manquante, jamais 0
# ---------------------------------------------------------------------------


def test_a_failed_call_is_missing_not_zero():
    llm = RecordingLLM(TimeoutError("delai depasse"), score(0.7), score(0.0))
    metrics = evaluate_answer("Q ?", "Attendu", "Reponse", "Contexte", ["mot"], llm)

    assert metrics.faithfulness_score is None
    assert metrics.relevance_score == 0.7
    assert metrics.completeness_score == 0.0  # un vrai zero du juge reste un zero
    assert list(metrics.errors) == ["faithfulness"]
    assert "delai depasse" in metrics.errors["faithfulness"]


def test_an_unreadable_score_is_missing_not_zero():
    result = judge("relevance", RecordingLLM("Je ne peux pas noter."), question="q", answer="a")
    assert result.score is None
    assert "illisible" in result.error


@pytest.mark.parametrize(("text", "expected"), [
    ('{"score": 0.8, "justification": "ok"}', 0.8),
    ('```json\n{"score": 1, "justification": "ok"}\n```', 1.0),
    ('{"score": 0, "justification": "rien"}', 0.0),
    ('{"score": "0,5"}', 0.5),
    ('{"score": "8/10"}', 0.8),
    ("Score : 80 %", 0.8),
    # Antislashs LaTeX : JSON invalide, mais le champ score reste lisible.
    (r'{"score": 0.7, "justification": "en $O(n \log n)$"}', 0.7),
    # Reponse coupee avant la fin du JSON.
    ('{"score": 0.3, "justification": "la reponse', 0.3),
])
def test_readable_scores(text, expected):
    assert _parse_llm_score(text)[0] == pytest.approx(expected)


@pytest.mark.parametrize("text", [
    "",
    "Impossible de noter cette reponse.",
    '{"justification": "pas de note"}',
    '{"score": null}',
    '{"score": true}',
    '{"score": NaN}',
    '{"score": 8}',  # 0,8 ou 0,08 ? ambigu
    '{"score": -1}',
    "La reponse couvre 2 points sur 3.",  # un nombre n'est pas une note
])
def test_unreadable_scores_are_none(text):
    assert _parse_llm_score(text)[0] is None


def test_a_failed_embedding_is_missing():
    class Broken:
        def embed_documents(self, texts):
            raise RuntimeError("HTTP 503")

    assert compute_semantic_similarity("a", "b", Broken()) is None


def _result(faithfulness, **answer):
    defaults = {
        "relevance_score": 1.0, "completeness_score": 1.0,
        "keyword_coverage": 1.0, "semantic_similarity": 1.0,
    }
    return SingleEvalResult(
        answer=AnswerMetrics(faithfulness_score=faithfulness, **{**defaults, **answer}),
        retrieval=RetrievalMetrics(subject_match_ratio=1.0, keyword_hit_ratio=1.0),
        latency_seconds=2.0,
    )


def test_missing_values_leave_the_average_and_are_counted():
    summary = summarize([_result(1.0), _result(None), _result(0.5)], config={})
    assert summary.avg_faithfulness == pytest.approx(0.75)  # et non 0,5
    assert summary.missing == {"faithfulness": 1}
    assert summary.total_questions == 3
    assert summary.scoring_version == 2


def test_overall_score_needs_every_metric():
    summary = summarize([_result(None), _result(None)], config={})
    assert summary.avg_faithfulness is None
    assert summary.overall_score is None
    assert summarize([_result(1.0)], config={}).overall_score == pytest.approx(1.0)


def test_a_failed_generation_does_not_stop_the_run(monkeypatch, example_store):
    monkeypatch.setattr(evaluator.llm_provider, "get_judge_model",
                        lambda: FakeListChatModel(responses=[score(1.0)]))
    monkeypatch.setattr(evaluator.llm_provider, "get_embeddings", lambda: None)
    dataset = [
        {"question": f"Question {i} ?", "expected_answer": "x", "keywords": ["x"]}
        for i in range(2)
    ]
    llm = RecordingLLM(ConnectionError("coupure"), "reponse avec x")
    summary = run_evaluation(
        example_store, llm, dataset=dataset, nb_sources=2, enable_enhanced=False,
    )
    first, second = summary.results
    assert "coupure" in first["answer"]["errors"]["generation"]
    assert first["answer"]["faithfulness_score"] is None
    assert second["answer"]["faithfulness_score"] == 1.0
    assert summary.avg_faithfulness == 1.0
    assert summary.missing["faithfulness"] == 1
    assert summary.config["judge_model"]


def test_results_written_before_the_change_are_marked_as_version_1():
    summary = load_results()
    assert summary.scoring_version == 1
    assert len({r["subject"] for r in summary.results}) == 9


# ---------------------------------------------------------------------------
# Mots-cles : le mot entier ou rien
# ---------------------------------------------------------------------------


def test_a_shared_prefix_gives_no_point():
    assert compute_keyword_ratio("la distance entre deux points", ["distribue"]) == 0.0
    assert compute_keyword_ratio("un graphe", ["graphique", "gradient"]) == 0.0


def test_keywords_ignore_case_and_accents():
    text = "Les données DISTRIBUÉES sur plusieurs nœuds"
    assert compute_keyword_ratio(text, ["distribue", "donnees", "absent"]) == pytest.approx(2 / 3)


def test_retrieval_without_document_scores_zero():
    metrics = evaluator.evaluate_retrieval([], "Algorithmique", ["tri"])
    assert metrics.num_docs_retrieved == 0
    assert metrics.keyword_hit_ratio == 0.0


def test_context_names_the_source_of_each_passage():
    docs = [Document(page_content="texte", metadata={
        "matiere": "Algorithmique", "doc_type": "CM", "filename": "tri.txt",
    })]
    assert evaluator.format_context(docs) == "[Algorithmique -- CM -- tri.txt]\ntexte"
