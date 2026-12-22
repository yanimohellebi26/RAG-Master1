"""
Evaluation -- Automated evaluation framework for the RAG system.

Measures retrieval quality, answer faithfulness, answer relevance,
and provides detailed per-question diagnostics.  Can be run standalone
(CLI) or from the Evaluation page of the interface.

A judge call that fails, or whose score cannot be read, is a **missing
value** (``None``): it is left out of the averages and counted apart. A zero
always means that the judge gave zero.

The reproducible benchmark on a public corpus is in ``evaluation/benchmark.py``.
"""

import json
import logging
import time
import re
import unicodedata
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path
from typing import Any
from dataclasses import dataclass, field, asdict

import numpy as np
from langchain_community.vectorstores import Chroma
from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from langchain_core.prompts import ChatPromptTemplate

from core import llm as llm_provider
from core.config import CHROMA_DIR, EVAL_RESULTS_DIR
from core.constants import (
    META_MATIERE,
    META_DOC_TYPE,
    META_FILENAME,
    DEFAULT_MATIERE,
    DEFAULT_DOC_TYPE,
    FETCH_K_MULTIPLIER,
    SEARCH_TYPE_MMR,
    SYSTEM_PROMPT,
    EVAL_WEIGHT_FAITHFULNESS,
    EVAL_WEIGHT_RELEVANCE,
    EVAL_WEIGHT_COMPLETENESS,
    EVAL_WEIGHT_SEMANTIC_SIM,
    EVAL_WEIGHT_KEYWORD_COV,
    EVAL_WEIGHT_SUBJECT_MATCH,
    EVAL_WEIGHT_KEYWORD_HIT,
    EVAL_LATEST_FILENAME,
    EVAL_HISTORY_GLOB,
    EVAL_MAX_EMBED_LENGTH,
    EVAL_SCORING_VERSION,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Evaluation dataset -- ground-truth Q&A pairs per subject
# ---------------------------------------------------------------------------

EVAL_DATASET: list[dict[str, Any]] = [
    # -- Algorithmique --
    {
        "question": "Quelle est la complexite temporelle du tri par fusion (merge sort) ?",
        "expected_answer": "O(n log n) dans tous les cas (meilleur, moyen, pire).",
        "subject": "Algorithmique",
        "keywords": ["O(n log n)", "merge sort", "tri fusion", "diviser pour regner"],
    },
    {
        "question": "Qu'est-ce qu'un algorithme glouton et donner un exemple ?",
        "expected_answer": "Un algorithme glouton fait a chaque etape le choix localement optimal. Exemple : algorithme de Kruskal pour l'arbre couvrant minimum.",
        "subject": "Algorithmique",
        "keywords": ["glouton", "greedy", "optimal local", "Kruskal", "Dijkstra"],
    },
    # -- Intelligence Artificielle --
    {
        "question": "Quelle est la difference entre l'apprentissage supervise et non supervise ?",
        "expected_answer": "L'apprentissage supervise utilise des donnees etiquetees pour entrainer le modele, tandis que le non supervise decouvre des structures dans des donnees non etiquetees.",
        "subject": "Intelligence Artificielle",
        "keywords": ["supervise", "non supervise", "etiquetees", "labels", "clustering", "classification"],
    },
    {
        "question": "Qu'est-ce que la descente de gradient ?",
        "expected_answer": "La descente de gradient est un algorithme d'optimisation qui ajuste iterativement les parametres d'un modele en suivant le gradient negatif de la fonction de cout.",
        "subject": "Intelligence Artificielle",
        "keywords": ["gradient", "optimisation", "fonction de cout", "learning rate", "parametres"],
    },
    # -- Logique & Prolog --
    {
        "question": "Qu'est-ce que l'unification en Prolog ?",
        "expected_answer": "L'unification est le mecanisme par lequel Prolog tente de rendre deux termes identiques en trouvant une substitution de variables appropriee.",
        "subject": "Logique & Prolog",
        "keywords": ["unification", "substitution", "variable", "termes", "Prolog"],
    },
    {
        "question": "Expliquer le principe de resolution en logique des predicats.",
        "expected_answer": "La resolution est une regle d'inference qui, a partir de deux clauses contenant des litteraux complementaires, derive une nouvelle clause (resolvante). C'est la base du moteur d'inference de Prolog.",
        "subject": "Logique & Prolog",
        "keywords": ["resolution", "clause", "litteral", "inference", "resolvante"],
    },
    # -- Systemes Distribues --
    {
        "question": "Qu'est-ce que le paradigme MapReduce et comment fonctionne-t-il ?",
        "expected_answer": "MapReduce est un modele de programmation pour le traitement distribue de grandes quantites de donnees. Il se compose de deux phases : Map (applique une fonction a chaque element pour produire des paires cle-valeur) et Reduce (aggrege les valeurs par cle).",
        "subject": "Systemes Distribues",
        "keywords": ["MapReduce", "Map", "Reduce", "cle", "valeur", "distribue"],
    },
    {
        "question": "Expliquer le consensus dans les systemes distribues.",
        "expected_answer": "Le consensus est un probleme fondamental ou un ensemble de processus doivent se mettre d'accord sur une valeur commune, meme en presence de pannes. Algorithmes : Paxos, Raft.",
        "subject": "Systemes Distribues",
        "keywords": ["consensus", "Paxos", "Raft", "accord", "pannes", "processus"],
    },
    # -- Cloud & Reseaux --
    {
        "question": "Quelles sont les couches du modele OSI et a quoi servent-elles ?",
        "expected_answer": "Le modele OSI comporte 7 couches : Physique, Liaison, Reseau, Transport, Session, Presentation, Application. Chaque couche fournit des services a la couche superieure et utilise les services de la couche inferieure.",
        "subject": "Cloud & Reseaux",
        "keywords": ["OSI", "couche", "transport", "reseau", "application", "physique", "liaison"],
    },
    # -- Genie Logiciel --
    {
        "question": "Quels sont les principes SOLID en genie logiciel ?",
        "expected_answer": "SOLID : Single Responsibility, Open/Closed, Liskov Substitution, Interface Segregation, Dependency Inversion.",
        "subject": "Genie Logiciel",
        "keywords": ["SOLID", "Single Responsibility", "Open/Closed", "Liskov", "Interface Segregation", "Dependency Inversion"],
    },
    # -- Conception Web Avancee --
    {
        "question": "Qu'est-ce que le pattern MVC ?",
        "expected_answer": "MVC (Modele-Vue-Controleur) est un patron d'architecture qui separe l'application en trois composants : le Modele (donnees), la Vue (interface) et le Controleur (logique).",
        "subject": "Conception Web Avancee",
        "keywords": ["MVC", "Modele", "Vue", "Controleur", "separation", "architecture"],
    },
    # -- Analyse Exploratoire de Donnees --
    {
        "question": "Qu'est-ce que l'ACP (Analyse en Composantes Principales) ?",
        "expected_answer": "L'ACP est une methode de reduction de dimensionnalite qui projette les donnees sur les axes de variance maximale (composantes principales).",
        "subject": "Analyse Exploratoire de Donnees",
        "keywords": ["ACP", "composantes principales", "variance", "dimensionnalite", "projection"],
    },
    # -- SGD --
    {
        "question": "Qu'est-ce que la normalisation dans les bases de donnees relationnelles ?",
        "expected_answer": "La normalisation est un processus de structuration des tables pour eliminer la redondance et les anomalies. Formes normales : 1NF, 2NF, 3NF, BCNF.",
        "subject": "Systemes de Gestion de Donnees",
        "keywords": ["normalisation", "1NF", "2NF", "3NF", "BCNF", "redondance", "anomalie"],
    },
]

# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------


@dataclass
class RetrievalMetrics:
    """Metrics about the quality of retrieved documents."""
    num_docs_retrieved: int = 0
    subject_match_ratio: float = 0.0
    keyword_hit_ratio: float = 0.0
    avg_doc_length: float = 0.0
    unique_sources: int = 0


@dataclass
class AnswerMetrics:
    """Metrics about the generated answer quality (``None``: not measured)."""
    faithfulness_score: float | None = None
    relevance_score: float | None = None
    completeness_score: float | None = None
    keyword_coverage: float | None = None
    semantic_similarity: float | None = None
    answer_length: int = 0
    errors: dict[str, str] = field(default_factory=dict)


@dataclass
class SingleEvalResult:
    """Full evaluation result for a single question."""
    question: str = ""
    expected_answer: str = ""
    generated_answer: str = ""
    subject: str = ""
    retrieval: RetrievalMetrics = field(default_factory=RetrievalMetrics)
    answer: AnswerMetrics = field(default_factory=AnswerMetrics)
    latency_seconds: float = 0.0
    retrieved_sources: list[str] = field(default_factory=list)


@dataclass
class EvalSummary:
    """Aggregated summary over all evaluation questions.

    Averages leave missing values out; ``missing`` counts them per metric. An
    average without any measure is ``None``, and so is the overall score then.
    """
    total_questions: int = 0
    avg_faithfulness: float | None = None
    avg_relevance: float | None = None
    avg_completeness: float | None = None
    avg_keyword_coverage: float | None = None
    avg_semantic_similarity: float | None = None
    avg_subject_match: float | None = None
    avg_keyword_hit: float | None = None
    avg_latency: float | None = None
    overall_score: float | None = None
    timestamp: str = ""
    # 1 for the files written before the field existed (see core/constants.py).
    scoring_version: int = 1
    missing: dict[str, int] = field(default_factory=dict)
    config: dict[str, Any] = field(default_factory=dict)
    results: list[dict] = field(default_factory=list)


# ---------------------------------------------------------------------------
# LLM-as-Judge prompts
# ---------------------------------------------------------------------------

FAITHFULNESS_PROMPT = ChatPromptTemplate.from_messages([
    ("system", (
        "Tu es un evaluateur de fidelite pour un systeme RAG universitaire.\n"
        "Tu dois juger si la reponse generee est coherente avec le contexte fourni.\n\n"
        "GUIDE DE SCORING :\n"
        "- 1.0 : La reponse est entierement fondee sur le contexte\n"
        "- 0.8 : Essentiel correct, quelques elaborations pedagogiques mineures\n"
        "- 0.7 : Majoritairement fidele, ajouts de connaissance generale acceptables\n"
        "- 0.5 : Mix de contenu source et d'ajouts significatifs non fondes\n"
        "- 0.3 : Beaucoup d'informations inventees\n"
        "- 0.0 : Completement hallucine, rien ne vient du contexte\n\n"
        "REGLES IMPORTANTES :\n"
        "- Les explications pedagogiques qui CLARIFIENT le contexte sont acceptables\n"
        "- Les definitions standards en informatique coherentes avec le contexte sont OK\n"
        "- Seules les CONTRADICTIONS ou INVENTIONS factuelles = hallucination\n"
        "- Si la reponse dit que les documents ne couvrent pas le sujet, score >= 0.7\n\n"
        "Reponds UNIQUEMENT avec un JSON : {{\"score\": X, \"justification\": \"...\"}}"
    )),
    ("human", (
        "Question : {question}\n\n"
        "Contexte (documents recuperes) :\n{context}\n\n"
        "Reponse generee :\n{answer}\n\n"
        "Evalue la fidelite de la reponse par rapport au contexte."
    )),
])

RELEVANCE_PROMPT = ChatPromptTemplate.from_messages([
    ("system", (
        "Tu es un evaluateur strict. Tu dois juger si la reponse repond bien "
        "a la question posee.\n"
        "Donne un score entre 0 et 1 :\n"
        "- 1.0 : Repond parfaitement a la question\n"
        "- 0.7 : Repond correctement mais manque de precision\n"
        "- 0.5 : Repond partiellement\n"
        "- 0.3 : Repond vaguement ou hors sujet en partie\n"
        "- 0.0 : Ne repond pas du tout a la question\n"
        "Reponds UNIQUEMENT avec un JSON : {{\"score\": X, \"justification\": \"...\"}}"
    )),
    ("human", (
        "Question : {question}\n\n"
        "Reponse generee :\n{answer}\n\n"
        "Evalue la pertinence de la reponse."
    )),
])

COMPLETENESS_PROMPT = ChatPromptTemplate.from_messages([
    ("system", (
        "Tu es un evaluateur strict. Tu dois juger si la reponse generee "
        "couvre les memes informations que la reponse attendue.\n"
        "Donne un score entre 0 et 1 :\n"
        "- 1.0 : Couvre toutes les informations attendues\n"
        "- 0.7 : Couvre la majorite des points\n"
        "- 0.5 : Couvre environ la moitie\n"
        "- 0.3 : Couvre peu de points\n"
        "- 0.0 : Ne couvre aucun point attendu\n"
        "Reponds UNIQUEMENT avec un JSON : {{\"score\": X, \"justification\": \"...\"}}"
    )),
    ("human", (
        "Question : {question}\n\n"
        "Reponse attendue :\n{expected}\n\n"
        "Reponse generee :\n{answer}\n\n"
        "Evalue la completude de la reponse."
    )),
])


# ---------------------------------------------------------------------------
# Evaluation functions
# ---------------------------------------------------------------------------

JUDGE_PROMPTS: dict[str, ChatPromptTemplate] = {
    "faithfulness": FAITHFULNESS_PROMPT,
    "relevance": RELEVANCE_PROMPT,
    "completeness": COMPLETENESS_PROMPT,
}

UNREADABLE_SCORE = "note illisible"

# A score field in a reply that is not valid JSON: cut short, or with LaTeX
# backslashes in the justification. "8/10" and "80 %" carry their own scale.
_SCORE_FIELD_RE = re.compile(
    r"""\bscore\b["'*\s]*[:=]["'*\s]*(\d+(?:[.,]\d+)?)\s*(/\s*\d+|%)?""",
    re.IGNORECASE,
)
_SCALED_VALUE_RE = re.compile(r"\s*(\d+(?:[.,]\d+)?)\s*(/\s*\d+|%)?\s*")


@dataclass
class JudgeScore:
    """One judgement. ``score`` is ``None`` when there is no usable measure."""
    score: float | None = None
    justification: str = ""
    error: str = ""


def _scaled(value: str, scale: str | None) -> float | None:
    """Read a number and its optional scale; ``None`` outside [0, 1].

    Without a scale, 8 could mean 0.8 or 0.08: that is not a readable score.
    """
    number = float(value.replace(",", "."))
    if scale:
        divisor = 100.0 if scale == "%" else float(scale.lstrip("/ "))
        if divisor <= 0:
            return None
        number /= divisor
    return number if 0.0 <= number <= 1.0 else None


def _parse_llm_score(response_text: str) -> tuple[float | None, str]:
    """Extract score and justification from the judge's reply.

    Returns ``None`` as the score when it is absent, ambiguous or off scale.
    """
    start = response_text.find("{")
    end = response_text.rfind("}")
    if start != -1 and end > start:
        try:
            data = json.loads(response_text[start:end + 1])
        except json.JSONDecodeError:
            data = None
        if isinstance(data, dict):
            raw = data.get("score")
            justification = str(data.get("justification") or "")
            if isinstance(raw, bool) or not isinstance(raw, (int, float, str)):
                return None, justification
            match = _SCALED_VALUE_RE.fullmatch(str(raw))
            return (_scaled(*match.groups()) if match else None), justification

    match = _SCORE_FIELD_RE.search(response_text)
    if match:
        return _scaled(*match.groups()), "Score extrait d'une reponse mal formee"
    return None, ""


def judge(
    prompt: str | ChatPromptTemplate, llm: BaseChatModel, **inputs: str,
) -> JudgeScore:
    """Ask the judge for one score. The inputs are sent whole, never cut.

    *prompt* is a key of ``JUDGE_PROMPTS`` or a prompt of its own.
    """
    template = JUDGE_PROMPTS[prompt] if isinstance(prompt, str) else prompt
    try:
        content = llm.invoke(template.invoke(inputs)).content
    except Exception as exc:
        logger.warning("Judge call failed: %s", exc)
        return JudgeScore(error=f"{type(exc).__name__}: {exc}"[:300])
    text = content if isinstance(content, str) else str(content)
    score, justification = _parse_llm_score(text)
    if score is None:
        logger.warning("Unreadable judge score: %.200s", text)
        return JudgeScore(
            justification=justification, error=f"{UNREADABLE_SCORE} : {text[:200]}",
        )
    return JudgeScore(score=score, justification=justification)


def mean_defined(values: Iterable[float | None]) -> float | None:
    """Mean of the values that exist; ``None`` if there is none."""
    defined = [v for v in values if v is not None]
    return sum(defined) / len(defined) if defined else None


def _normalize_text(text: str) -> str:
    """Normalize text: lowercase, strip accents, collapse whitespace."""
    text = text.lower()
    text = unicodedata.normalize("NFD", text)
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    return text


def compute_keyword_ratio(text: str, keywords: list[str]) -> float:
    """Compute the fraction of *keywords* found in *text*.

    A keyword counts when it appears whole (accents and case aside), including
    inside a longer word: "distribue" is found in "distribuees".
    """
    if not keywords:
        return 1.0
    text_norm = _normalize_text(text)
    hits = sum(1 for kw in keywords if _normalize_text(kw) in text_norm)
    return hits / len(keywords)


def compute_semantic_similarity(
    text_a: str,
    text_b: str,
    embeddings: Embeddings,
) -> float | None:
    """Cosine similarity between two texts (``None`` if the embedding fails)."""
    try:
        vecs = embeddings.embed_documents([text_a[:EVAL_MAX_EMBED_LENGTH], text_b[:EVAL_MAX_EMBED_LENGTH]])
        a = np.array(vecs[0])
        b = np.array(vecs[1])
        cos_sim = float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-10))
        return max(0.0, cos_sim)
    except Exception as exc:
        logger.warning("Embedding failed: %s", exc)
        return None


def evaluate_retrieval(
    docs: list,
    expected_subject: str,
    expected_keywords: list[str],
) -> RetrievalMetrics:
    """Compute retrieval-quality metrics from a list of LangChain documents."""
    if not docs:
        return RetrievalMetrics()

    subject_matches = sum(
        1 for d in docs
        if d.metadata.get(META_MATIERE, "").lower() == expected_subject.lower()
    )

    all_text = " ".join(d.page_content for d in docs)
    keyword_hits = compute_keyword_ratio(all_text, expected_keywords)

    unique_files = {d.metadata.get(META_FILENAME, "") for d in docs}

    return RetrievalMetrics(
        num_docs_retrieved=len(docs),
        subject_match_ratio=subject_matches / len(docs) if docs else 0.0,
        keyword_hit_ratio=keyword_hits,
        avg_doc_length=sum(len(d.page_content) for d in docs) / len(docs),
        unique_sources=len(unique_files),
    )


def evaluate_answer(
    question: str,
    expected_answer: str,
    generated_answer: str,
    context: str,
    keywords: list[str],
    llm: BaseChatModel,
    embeddings: Embeddings | None = None,
) -> AnswerMetrics:
    """Compute answer-quality metrics using LLM-as-judge, keywords, and semantic similarity."""
    metrics = AnswerMetrics(answer_length=len(generated_answer))

    metrics.keyword_coverage = compute_keyword_ratio(generated_answer, keywords)

    if embeddings is not None:
        metrics.semantic_similarity = compute_semantic_similarity(
            expected_answer, generated_answer, embeddings,
        )

    judgements = {
        "faithfulness": judge(
            "faithfulness", llm,
            question=question, context=context, answer=generated_answer,
        ),
        "relevance": judge(
            "relevance", llm, question=question, answer=generated_answer,
        ),
        "completeness": judge(
            "completeness", llm,
            question=question, expected=expected_answer, answer=generated_answer,
        ),
    }
    metrics.faithfulness_score = judgements["faithfulness"].score
    metrics.relevance_score = judgements["relevance"].score
    metrics.completeness_score = judgements["completeness"].score
    metrics.errors = {
        name: result.error for name, result in judgements.items() if result.error
    }

    return metrics


# ---------------------------------------------------------------------------
# Main evaluation pipeline
# ---------------------------------------------------------------------------

def format_context(docs: list) -> str:
    """Context sent to the model: each passage under its subject and file."""
    parts = []
    for doc in docs:
        matiere = doc.metadata.get(META_MATIERE, DEFAULT_MATIERE)
        doc_type = doc.metadata.get(META_DOC_TYPE, DEFAULT_DOC_TYPE)
        filename = doc.metadata.get(META_FILENAME, "")
        parts.append(f"[{matiere} -- {doc_type} -- {filename}]\n{doc.page_content}")
    return "\n\n---\n\n".join(parts)


def summarize(results: list[SingleEvalResult], config: dict[str, Any]) -> EvalSummary:
    """Averages over the measured values, with the missing ones counted apart."""
    columns = {
        "faithfulness": [r.answer.faithfulness_score for r in results],
        "relevance": [r.answer.relevance_score for r in results],
        "completeness": [r.answer.completeness_score for r in results],
        "semantic_similarity": [r.answer.semantic_similarity for r in results],
        "keyword_coverage": [r.answer.keyword_coverage for r in results],
        "subject_match": [r.retrieval.subject_match_ratio for r in results],
        "keyword_hit": [r.retrieval.keyword_hit_ratio for r in results],
    }
    weights = {
        "faithfulness": EVAL_WEIGHT_FAITHFULNESS,
        "relevance": EVAL_WEIGHT_RELEVANCE,
        "completeness": EVAL_WEIGHT_COMPLETENESS,
        "semantic_similarity": EVAL_WEIGHT_SEMANTIC_SIM,
        "keyword_coverage": EVAL_WEIGHT_KEYWORD_COV,
        "subject_match": EVAL_WEIGHT_SUBJECT_MATCH,
        "keyword_hit": EVAL_WEIGHT_KEYWORD_HIT,
    }
    means = {name: mean_defined(values) for name, values in columns.items()}
    overall = None
    if all(value is not None for value in means.values()):
        overall = round(sum(weights[name] * means[name] for name in weights), 4)

    return EvalSummary(
        total_questions=len(results),
        avg_faithfulness=means["faithfulness"],
        avg_relevance=means["relevance"],
        avg_completeness=means["completeness"],
        avg_keyword_coverage=means["keyword_coverage"],
        avg_semantic_similarity=means["semantic_similarity"],
        avg_subject_match=means["subject_match"],
        avg_keyword_hit=means["keyword_hit"],
        avg_latency=mean_defined(r.latency_seconds for r in results),
        overall_score=overall,
        timestamp=datetime.now().isoformat(timespec="seconds"),
        scoring_version=EVAL_SCORING_VERSION,
        missing={
            name: count
            for name, values in columns.items()
            if (count := sum(1 for v in values if v is None))
        },
        config=config,
        results=[asdict(r) for r in results],
    )


def run_evaluation(
    vectorstore: Chroma,
    llm: BaseChatModel,
    dataset: list[dict[str, Any]] | None = None,
    nb_sources: int = 10,
    progress_callback=None,
    bm25_index=None,
    enable_enhanced: bool = True,
) -> EvalSummary:
    """Run the full evaluation pipeline on the given dataset."""
    from langchain_core.prompts import ChatPromptTemplate as CPT

    if dataset is None:
        dataset = EVAL_DATASET

    enhanced_retrieve = None
    if enable_enhanced:
        try:
            from core.retrieval import enhanced_retrieve as _er
            enhanced_retrieve = _er
        except ImportError:
            pass

    judge_llm = llm_provider.get_judge_model()
    eval_embeddings = llm_provider.get_embeddings()

    eval_prompt = CPT.from_messages([
        ("system", SYSTEM_PROMPT),
        ("human", "{question}"),
    ])

    results: list[SingleEvalResult] = []

    for idx, item in enumerate(dataset):
        question = item["question"]
        expected = item["expected_answer"]
        subject = item.get("subject", "")
        keywords = item.get("keywords", [])

        if progress_callback:
            progress_callback(idx, len(dataset), question)

        start = time.time()

        if enhanced_retrieve is not None:
            retrieval_result = enhanced_retrieve(
                question=question,
                vectorstore=vectorstore,
                llm=llm,
                bm25_index=bm25_index,
                nb_sources=nb_sources,
                enable_rewrite=True,
                enable_hybrid=(bm25_index is not None),
                enable_rerank=False,
                enable_compress=False,
            )
            docs = retrieval_result["documents"]
        else:
            search_kwargs = {"k": nb_sources, "fetch_k": nb_sources * FETCH_K_MULTIPLIER}
            retriever = vectorstore.as_retriever(
                search_type=SEARCH_TYPE_MMR,
                search_kwargs=search_kwargs,
            )
            docs = retriever.invoke(question)

        context = format_context(docs)

        messages = eval_prompt.invoke({
            "context": context,
            "question": question,
        })
        generation_error = ""
        try:
            generated = llm.invoke(messages).content
        except Exception as exc:
            logger.warning("Generation failed: %s", exc)
            generated = ""
            generation_error = f"{type(exc).__name__}: {exc}"[:300]

        elapsed = time.time() - start

        ret_metrics = evaluate_retrieval(docs, subject, keywords)

        if generation_error:
            # No answer to judge: every answer metric is missing, none is zero.
            ans_metrics = AnswerMetrics(errors={"generation": generation_error})
        else:
            ans_metrics = evaluate_answer(
                question, expected, generated, context, keywords, judge_llm,
                embeddings=eval_embeddings,
            )

        source_names = list({
            doc.metadata.get(META_FILENAME, "") for doc in docs
        })

        result = SingleEvalResult(
            question=question,
            expected_answer=expected,
            generated_answer=generated,
            subject=subject,
            retrieval=ret_metrics,
            answer=ans_metrics,
            latency_seconds=round(elapsed, 2),
            retrieved_sources=source_names,
        )
        results.append(result)

    return summarize(results, config={
        "chat_model": llm_provider.chat_model_name(),
        "judge_model": llm_provider.judge_model_name(),
        "embedding_model": llm_provider.embedding_model_name(),
        "nb_sources": nb_sources,
        "rewrite": enhanced_retrieve is not None,
        "hybrid": enhanced_retrieve is not None and bm25_index is not None,
        "rerank": False,
        "compress": False,
    })


def save_results(summary: EvalSummary, filename: str = EVAL_LATEST_FILENAME) -> Path:
    """Persist evaluation results to a JSON file + timestamped copy."""
    EVAL_RESULTS_DIR.mkdir(exist_ok=True)
    filepath = EVAL_RESULTS_DIR / filename
    with open(filepath, "w", encoding="utf-8") as fh:
        json.dump(asdict(summary), fh, ensure_ascii=False, indent=2)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    history_path = EVAL_RESULTS_DIR / f"eval_{ts}.json"
    with open(history_path, "w", encoding="utf-8") as fh:
        json.dump(asdict(summary), fh, ensure_ascii=False, indent=2)
    return filepath


def list_eval_history() -> list[dict]:
    """List all past evaluation runs with their scores, sorted newest first."""
    if not EVAL_RESULTS_DIR.exists():
        return []
    history = []
    for fp in sorted(EVAL_RESULTS_DIR.glob(EVAL_HISTORY_GLOB), reverse=True):
        try:
            with open(fp, encoding="utf-8") as fh:
                data = json.load(fh)
            history.append({
                "filename": fp.name,
                "timestamp": data.get("timestamp", fp.stem.replace("eval_", "")),
                "overall_score": data.get("overall_score"),
                "avg_faithfulness": data.get("avg_faithfulness"),
                "avg_relevance": data.get("avg_relevance"),
                "avg_completeness": data.get("avg_completeness"),
                "avg_semantic_similarity": data.get("avg_semantic_similarity"),
                "avg_keyword_coverage": data.get("avg_keyword_coverage"),
                "total_questions": data.get("total_questions", 0),
                "scoring_version": data.get("scoring_version", 1),
            })
        except Exception:
            continue
    return history


def load_results(filename: str = EVAL_LATEST_FILENAME) -> EvalSummary | None:
    """Load previously saved evaluation results."""
    filepath = EVAL_RESULTS_DIR / filename
    if not filepath.exists():
        return None
    with open(filepath, encoding="utf-8") as fh:
        data = json.load(fh)
    return EvalSummary(**{k: v for k, v in data.items()})


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def main() -> None:
    """Run evaluation from the command line and print results."""
    print("=" * 55)
    print("Evaluation du systeme RAG - Master 1")
    print("=" * 55)

    if not llm_provider.is_configured():
        print(f"ERREUR: {llm_provider.NO_PROVIDER_MESSAGE}")
        return

    if not CHROMA_DIR.exists():
        print("ERREUR: Base vectorielle introuvable. Lancez: python -m scripts.index")
        return

    embeddings = llm_provider.get_embeddings()
    vectorstore = Chroma(
        persist_directory=str(CHROMA_DIR),
        embedding_function=embeddings,
    )

    from core.retrieval import BM25Index
    from langchain_core.documents import Document as LCDoc

    print("Construction de l'index BM25...")
    bm25_index = None
    all_docs = vectorstore.get(include=["documents", "metadatas"])
    if all_docs and all_docs.get("documents"):
        docs = [
            LCDoc(page_content=content, metadata=meta or {})
            for content, meta in zip(
                all_docs["documents"], all_docs["metadatas"]
            )
        ]
        bm25_index = BM25Index(docs)
        print(f"  Index BM25: {len(docs)} documents indexes")

    def progress(idx, total, q):
        print(f"\n  [{idx + 1}/{total}] {q[:70]}...")

    summary = run_evaluation(
        vectorstore, llm_provider.get_chat_model(), progress_callback=progress,
        bm25_index=bm25_index, enable_enhanced=True,
    )

    print("\n" + "=" * 55)
    print("RESULTATS GLOBAUX")
    print("=" * 55)

    def pct(value: float | None) -> str:
        return "non mesure" if value is None else f"{value:.2%}"

    print(f"  Questions evaluees   : {summary.total_questions}")
    print(f"  Juge                 : {summary.config['judge_model']}")
    print(f"  Score global         : {pct(summary.overall_score)}")
    print(f"  Fidelite (faithf.)   : {pct(summary.avg_faithfulness)}")
    print(f"  Pertinence (relev.)  : {pct(summary.avg_relevance)}")
    print(f"  Completude           : {pct(summary.avg_completeness)}")
    print(f"  Couverture mots-cles : {pct(summary.avg_keyword_coverage)}")
    print(f"  Match matiere        : {pct(summary.avg_subject_match)}")
    print(f"  Keywords retrieval   : {pct(summary.avg_keyword_hit)}")
    print(f"  Latence moyenne      : {summary.avg_latency or 0:.1f}s")
    if summary.missing:
        print(f"  Mesures manquantes   : {summary.missing} (exclues des moyennes)")

    filepath = save_results(summary)
    print(f"\nResultats sauvegardes dans {filepath}")


if __name__ == "__main__":
    main()
