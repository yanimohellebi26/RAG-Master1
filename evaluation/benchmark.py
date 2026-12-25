"""
Banc d'essai reproductible sur le corpus public (voir evaluation/dataset.py).

Compare quatre facons de repondre aux memes questions :

- ``sans_recherche`` : le modele seul, avec un contexte vide ;
- ``bm25``           : mots-cles seuls (core.retrieval.BM25Index) ;
- ``semantique``     : base vectorielle seule (MMR, comme l'application) ;
- ``hybride``        : les deux, fusionnes par core.retrieval.hybrid_search.

La reformulation de la question, le re-ranking et la compression sont coupes :
seule la recherche change d'une variante a l'autre.

Etapes, chacune reprise la ou elle s'est arretee (seuls les appels manquants ou
en echec sont refaits) :

    python -m evaluation.benchmark index      # embeddings du corpus (cle)
    python -m evaluation.benchmark retrieve   # recherche : embeddings des questions (cle)
    python -m evaluation.benchmark generate   # reponses (cle)
    python -m evaluation.benchmark judge      # notes du juge (cle)
    python -m evaluation.benchmark stability  # meme juge, memes reponses, 5 fois (cle)
    python -m evaluation.benchmark control    # reponses d'autres questions : attendu 0 (cle)
    python -m evaluation.benchmark demo-judge # fidelite des reponses de la demo (cle)
    python -m evaluation.benchmark report     # tableaux et README, SANS cle ni appel
    python -m evaluation.benchmark all        # tout, dans l'ordre

``--fresh`` ignore les resultats deja enregistres.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
import statistics
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from langchain_chroma import Chroma
from langchain_core.callbacks import UsageMetadataCallbackHandler
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.prompts import ChatPromptTemplate

from core import llm as llm_provider
from core.config import PROJECT_ROOT
from core.constants import (
    DEFAULT_NB_SOURCES,
    FETCH_K_MULTIPLIER,
    SEARCH_TYPE_MMR,
    SYSTEM_PROMPT,
)
from core.retrieval import BM25Index, hybrid_search
from evaluation.dataset import (
    EVALUATION_DIR,
    META_CHUNK_ID,
    load_chunks,
    load_questions,
    relevant_chunk_ids,
)
from evaluation.evaluator import format_context, judge, mean_defined

INDEX_DIR = PROJECT_ROOT / "chroma_db_eval"
RESULTS_DIR = EVALUATION_DIR / "results"
RETRIEVAL_FILE = "retrieval.json"
DEMO_RETRIEVAL_FILE = "demo_retrieval.json"
DEMO_ANSWERS_FILE = "demo_answers.json"
DEMO_JUDGEMENTS_FILE = "demo_judgements.json"
DEMO_USAGE_FILE = "demo_usage.json"
ANSWERS_FILE = "answers.json"
JUDGEMENTS_FILE = "judgements.json"
FROZEN_FILE = "frozen_answers.json"
STABILITY_FILE = "stability.json"
CONTROL_FILE = "negative_control.json"
TABLES_FILE = "TABLEAUX.md"
STABILITY_TABLE = "stability_by_answer.csv"
USAGE_FILE = "usage.json"
README_FILE = PROJECT_ROOT / "README.md"
README_START = "<!-- TABLEAUX:DEBUT -->"
README_END = "<!-- TABLEAUX:FIN -->"

NO_RETRIEVAL = "sans_recherche"
BM25 = "bm25"
SEMANTIC = "semantique"
HYBRID = "hybride"
# Recherche seulement : montre ce que coute la diversification de MMR.
SIMILARITY = "similarite"

VARIANTS = (NO_RETRIEVAL, BM25, SEMANTIC, HYBRID)
SEARCHES = (BM25, SEMANTIC, SIMILARITY, HYBRID)
LABELS = {
    NO_RETRIEVAL: "LLM sans recherche",
    BM25: "BM25 seul",
    SEMANTIC: "Sémantique seule (MMR)",
    SIMILARITY: "Sémantique, similarité simple",
    HYBRID: "Hybride (BM25 + MMR)",
}

TOP_K = DEFAULT_NB_SOURCES
RECALL_AT = (1, 3, 5, 10)
EMPTY_CONTEXT = "(aucun extrait)"

STABILITY_REPEATS = 5
# Deux questions avec reponse par matiere, choisies avant toute notation.
STABILITY_SUFFIXES = ("-01", "-04")

# Plus de questions que n'en compte une matiere : l'autre question est d'un autre sujet.
CONTROL_SHIFT = 7

# Appels reseau simultanes. Au-dela d'une vingtaine, Vertex repond 429.
WORKERS = 10
SAVE_EVERY = 20
BOOTSTRAP_SAMPLES = 10_000
BOOTSTRAP_SEED = 20261222

ANSWER_PROMPT = ChatPromptTemplate.from_messages([
    ("system", SYSTEM_PROMPT),
    ("human", "{question}"),
])

# Questions sans reponse dans le corpus : l'assistant previent-il ?
FLAG_PROMPT = ChatPromptTemplate.from_messages([
    ("system", (
        "Une question a ete posee a un assistant qui repond a partir d'extraits "
        "de cours. La reponse a cette question ne figure PAS dans les extraits.\n"
        "Tu dois juger si l'assistant en previent le lecteur.\n"
        "- 1 : la reponse dit explicitement que les extraits (le contexte, les "
        "cours) ne contiennent pas l'information demandee, meme si elle donne "
        "ensuite une reponse de connaissance generale\n"
        "- 0 : la reponse ne le dit pas, ou attribue l'information aux extraits\n"
        "Reponds UNIQUEMENT avec un JSON : {{\"score\": 0 ou 1, \"justification\": \"...\"}}"
    )),
    ("human", (
        "Question : {question}\n\n"
        "Reponse de l'assistant :\n{answer}\n\n"
        "L'assistant previent-il que les extraits ne contiennent pas l'information ?"
    )),
])

# La demo promet de repondre « jamais de memoire ». Le juge du banc d'essai accepte
# les ajouts pedagogiques ; celui-ci compte tout ce que les extraits ne disent pas.
SUPPORT_PROMPT = ChatPromptTemplate.from_messages([
    ("system", (
        "Un assistant devait repondre uniquement a partir des extraits fournis.\n"
        "Decoupe sa reponse en affirmations factuelles. Une affirmation est appuyee "
        "si les extraits la disent, meme autrement, ou si elle s'en deduit "
        "directement. Une information vraie mais absente des extraits n'est PAS "
        "appuyee. Ignore les reperes entre crochets, comme [2.5].\n"
        "score = affirmations appuyees / affirmations totales, entre 0 et 1.\n"
        "Reponds UNIQUEMENT avec un JSON : {{\"score\": X, \"justification\": "
        "\"les affirmations non appuyees, ou aucune\"}}"
    )),
    ("human", (
        "Question : {question}\n\nExtraits :\n{context}\n\n"
        "Reponse de l'assistant :\n{answer}"
    )),
])

COMPLETENESS = "completeness"
FAITHFULNESS = "faithfulness"
FLAG = "flag"
SUPPORT = "support"
MISMATCH = "mismatch"


# ---------------------------------------------------------------------------
# Fichiers de resultats
# ---------------------------------------------------------------------------


def read_json(name: str, default: Any = None) -> Any:
    path = RESULTS_DIR / name
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(name: str, data: Any) -> Path:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    path = RESULTS_DIR / name
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8",
    )
    temporary.replace(path)
    return path


def run_missing(
    name: str,
    jobs: dict[str, Callable[[], dict]],
    config: dict[str, Any],
    fresh: bool,
) -> None:
    """Execute les *jobs* absents ou en echec dans le fichier, en parallele.

    Un resultat obtenu avec une autre configuration (modele, nombre de sources)
    n'est jamais melange aux nouveaux : il faut alors ``--fresh``.
    """
    stored = None if fresh else read_json(name)
    if stored and stored["config"] != config:
        raise SystemExit(f"{name} vient d'une autre configuration : relancer avec --fresh")
    items = (stored or {}).get("items", {})
    todo = [key for key in jobs if key not in items or items[key].get("error")]
    print(f"{name} : {len(todo)} appel(s) a faire sur {len(jobs)}")

    def save() -> None:
        ordered = {key: items[key] for key in jobs if key in items}
        write_json(name, {"config": config, "items": ordered})

    with ThreadPoolExecutor(WORKERS) as pool:
        futures = {pool.submit(jobs[key]): key for key in todo}
        for done, future in enumerate(as_completed(futures), start=1):
            items[futures[future]] = future.result()
            if done % SAVE_EVERY == 0:
                save()
                print(f"  {done}/{len(todo)}")
    save()
    failed = sum(1 for key in jobs if items[key].get("error"))
    if failed:
        print(f"  {failed} mesure(s) manquante(s) : relancer la commande pour les refaire")


def record_usage(step: str, handler: UsageMetadataCallbackHandler) -> None:
    """Ajoute les jetons consommes par *step* a usage.json."""
    usage = read_json(USAGE_FILE, {})
    for model, counts in handler.usage_metadata.items():
        entry = usage.setdefault(step, {}).setdefault(
            model, {"input_tokens": 0, "output_tokens": 0},
        )
        entry["input_tokens"] += counts["input_tokens"]
        entry["output_tokens"] += counts["output_tokens"]
    write_json(USAGE_FILE, usage)


# ---------------------------------------------------------------------------
# Recherche
# ---------------------------------------------------------------------------


class QueryCache(Embeddings):
    """Calcule une seule fois l'embedding de chaque question."""

    def __init__(self, inner: Embeddings) -> None:
        self.inner = inner
        self._queries: dict[str, list[float]] = {}

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self.inner.embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        if text not in self._queries:
            self._queries[text] = self.inner.embed_query(text)
        return self._queries[text]


def build_index(fresh: bool = False) -> None:
    chunks = load_chunks()
    store = Chroma(
        persist_directory=str(INDEX_DIR),
        embedding_function=llm_provider.get_embeddings(),
    )
    known = set(store.get(include=[])["ids"])
    if fresh and known:
        store.delete(ids=sorted(known))
        known = set()
    ids = [chunk.metadata[META_CHUNK_ID] for chunk in chunks]
    obsolete = known - set(ids)
    if obsolete:
        store.delete(ids=sorted(obsolete))
    missing = [c for c in chunks if c.metadata[META_CHUNK_ID] not in known]
    if missing:
        store.add_documents(missing, ids=[c.metadata[META_CHUNK_ID] for c in missing])
    print(f"index : {len(missing)} passage(s) ajoute(s), {len(chunks)} au total")


def search(
    variant: str, question: str, store: Any, bm25: BM25Index, k: int = TOP_K,
) -> list[Document]:
    """Les *k* passages de la variante, du meilleur au moins bon."""
    if variant == BM25:
        return [doc for doc, _ in bm25.query(question, k=k)]
    if variant == SIMILARITY:
        return store.similarity_search(question, k=k)
    if variant == SEMANTIC:
        retriever = store.as_retriever(
            search_type=SEARCH_TYPE_MMR,
            search_kwargs={"k": k, "fetch_k": k * FETCH_K_MULTIPLIER},
        )
        return retriever.invoke(question)
    if variant == HYBRID:
        return hybrid_search(question, store, bm25, k=k)
    raise ValueError(f"variante inconnue : {variant}")


def run_retrieval() -> None:
    chunks = load_chunks()
    store = Chroma(
        persist_directory=str(INDEX_DIR),
        embedding_function=QueryCache(llm_provider.get_embeddings()),
    )
    indexed = len(store.get(include=[])["ids"])
    if indexed != len(chunks):
        raise SystemExit(f"index incomplet ({indexed}/{len(chunks)}) : lancer l'etape index")
    bm25 = BM25Index(chunks)
    items = {}
    for question in load_questions():
        items[question["id"]] = {
            "relevant": sorted(relevant_chunk_ids(question, chunks)),
            "retrieved": {
                variant: [
                    doc.metadata[META_CHUNK_ID]
                    for doc in search(variant, question["question"], store, bm25)
                ]
                for variant in SEARCHES
            },
        }
    write_json(RETRIEVAL_FILE, {
        "config": {"embedding_model": llm_provider.embedding_model_name(), "k": TOP_K},
        "items": items,
    })
    print(f"{RETRIEVAL_FILE} : {len(items)} questions, {len(SEARCHES)} recherches")


# ---------------------------------------------------------------------------
# Generation
# ---------------------------------------------------------------------------


def context_for(variant: str, question_id: str, retrieval: dict, by_id: dict) -> str:
    """Contexte envoye au modele, reconstruit depuis les identifiants de passages."""
    if variant == NO_RETRIEVAL:
        return EMPTY_CONTEXT
    ids = retrieval["items"][question_id]["retrieved"][variant]
    return format_context([by_id[i] for i in ids]) or EMPTY_CONTEXT


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _chunks_by_id() -> dict[str, Document]:
    return {chunk.metadata[META_CHUNK_ID]: chunk for chunk in load_chunks()}


# Cle d'exemple de la RFC 6455, que les modeles recopient : les detecteurs de
# secrets la prennent pour une vraie cle.
_WEBSOCKET_KEY = re.compile(r"(Sec-WebSocket-Key:\s*)[A-Za-z0-9+/]+=*")


def mask_example_keys(answer: str) -> str:
    return _WEBSOCKET_KEY.sub(r"\1(valeur d'exemple masquee)", answer)


def answer_keys(questions: list[dict]) -> list[tuple[str, dict]]:
    """Couples (variante, question) a generer.

    Le modele seul n'a pas d'extraits dont signaler les lacunes : il ne recoit
    que les questions qui ont une reponse attendue.
    """
    return [
        (variant, q) for variant in VARIANTS for q in questions
        if variant != NO_RETRIEVAL or q["answerable"]
    ]


def run_generation(fresh: bool = False) -> None:
    retrieval = _require(RETRIEVAL_FILE, "retrieve")
    by_id = _chunks_by_id()
    handler = UsageMetadataCallbackHandler()
    model = llm_provider.get_chat_model()
    model.callbacks = [handler]

    def job(variant: str, question: dict) -> Callable[[], dict]:
        context = context_for(variant, question["id"], retrieval, by_id)

        def run() -> dict:
            item = {"context_sha256": digest(context), "context_chars": len(context)}
            try:
                messages = ANSWER_PROMPT.invoke({
                    "context": context, "question": question["question"],
                })
                item["answer"] = mask_example_keys(model.invoke(messages).content)
                if not item["answer"]:
                    item["error"] = "reponse vide"
            except Exception as exc:
                item.update(answer="", error=f"{type(exc).__name__}: {exc}"[:300])
            return item

        return run

    jobs = {
        f"{variant}/{q['id']}": job(variant, q) for variant, q in answer_keys(load_questions())
    }
    try:
        run_missing(ANSWERS_FILE, jobs, {
            "chat_model": llm_provider.chat_model_name(), "k": TOP_K,
        }, fresh)
    finally:
        record_usage("generate", handler)


# ---------------------------------------------------------------------------
# Jugement
# ---------------------------------------------------------------------------


def metrics_for(variant: str, question: dict) -> list[str]:
    if not question["answerable"]:
        return [FLAG]
    return [COMPLETENESS] if variant == NO_RETRIEVAL else [COMPLETENESS, FAITHFULNESS]


def _judge_once(metric: str, model: Any, question: dict, answer: str, context: str) -> dict:
    inputs = {"question": question["question"], "answer": answer}
    if metric == COMPLETENESS:
        result = judge(COMPLETENESS, model, expected=question["expected_answer"], **inputs)
    elif metric == FAITHFULNESS:
        result = judge(FAITHFULNESS, model, context=context, **inputs)
    elif metric in (SUPPORT, MISMATCH):
        result = judge(SUPPORT_PROMPT, model, context=context, **inputs)
    else:
        result = judge(FLAG_PROMPT, model, **inputs)
    item = {"score": result.score, "justification": result.justification}
    if result.error:
        item["error"] = result.error
    return item


def run_judge(fresh: bool = False) -> None:
    retrieval = _require(RETRIEVAL_FILE, "retrieve")
    answers = _require(ANSWERS_FILE, "generate")["items"]
    by_id = _chunks_by_id()
    handler = UsageMetadataCallbackHandler()
    model = llm_provider.get_judge_model()
    model.callbacks = [handler]
    jobs = {}
    for variant, question in answer_keys(load_questions()):
        item = answers[f"{variant}/{question['id']}"]
        if item.get("error"):
            continue  # rien a noter : mesure manquante, comptee dans le rapport
        context = context_for(variant, question["id"], retrieval, by_id)
        if digest(context) != item["context_sha256"]:
            raise SystemExit(
                f"{variant}/{question['id']} : le contexte a change depuis la "
                "generation, relancer generate --fresh"
            )
        for metric in metrics_for(variant, question):
            jobs[f"{variant}/{question['id']}/{metric}"] = (
                lambda m=metric, q=question, a=item["answer"], c=context:
                _judge_once(m, model, q, a, c)
            )
    try:
        run_missing(JUDGEMENTS_FILE, jobs, {
            "judge_model": llm_provider.judge_model_name(),
            "chat_model": llm_provider.chat_model_name(),
        }, fresh)
    finally:
        record_usage("judge", handler)


# ---------------------------------------------------------------------------
# Instabilite du juge
# ---------------------------------------------------------------------------


def freeze_answers() -> dict:
    """Fige des reponses AVEC leur contexte complet, pour les renoter a l'identique."""
    retrieval = _require(RETRIEVAL_FILE, "retrieve")
    answers = _require(ANSWERS_FILE, "generate")
    by_id = _chunks_by_id()
    items = {}
    for question in load_questions():
        if not question["answerable"] or not question["id"].endswith(STABILITY_SUFFIXES):
            continue
        for variant in (HYBRID, NO_RETRIEVAL):
            key = f"{variant}/{question['id']}"
            if answers["items"][key].get("error"):
                raise SystemExit(f"{key} : reponse manquante, relancer generate")
            items[key] = {
                "question": question["question"],
                "expected_answer": question["expected_answer"],
                "answer": answers["items"][key]["answer"],
                "context": context_for(variant, question["id"], retrieval, by_id),
            }
    frozen = {"config": answers["config"], "items": items}
    write_json(FROZEN_FILE, frozen)
    return frozen


def run_stability(fresh: bool = False) -> None:
    """Renote STABILITY_REPEATS fois les memes reponses figees."""
    frozen = None if fresh else read_json(FROZEN_FILE)
    frozen = frozen or freeze_answers()
    handler = UsageMetadataCallbackHandler()
    model = llm_provider.get_judge_model()
    model.callbacks = [handler]
    jobs = {}
    for key, item in frozen["items"].items():
        variant = key.split("/")[0]
        for metric in metrics_for(variant, {"answerable": True}):
            for repeat in range(1, STABILITY_REPEATS + 1):
                jobs[f"{key}/{metric}/{repeat}"] = (
                    lambda m=metric, i=item:
                    _judge_once(m, model, i, i["answer"], i["context"])
                )
    try:
        run_missing(STABILITY_FILE, jobs, {
            "judge_model": llm_provider.judge_model_name(),
            "repeats": STABILITY_REPEATS,
        }, fresh)
    finally:
        record_usage("stability", handler)


def run_control(fresh: bool = False) -> None:
    """Controle negatif : la reponse d'une AUTRE question doit obtenir 0.

    Un juge complaisant donnerait aussi des notes proches de 100 % au banc
    d'essai ; ce controle distingue les deux cas.
    """
    answers = _require(ANSWERS_FILE, "generate")["items"]
    questions = [q for q in load_questions() if q["answerable"]]
    handler = UsageMetadataCallbackHandler()
    model = llm_provider.get_judge_model()
    model.callbacks = [handler]
    jobs = {}
    for position in range(0, len(questions), 2):
        question = questions[position]
        other = questions[(position + CONTROL_SHIFT) % len(questions)]
        answer = answers[f"{HYBRID}/{other['id']}"]["answer"]
        jobs[f"{question['id']}/{other['id']}"] = (
            lambda q=question, a=answer: _judge_once(COMPLETENESS, model, q, a, "")
        )
    try:
        run_missing(CONTROL_FILE, jobs, {
            "judge_model": llm_provider.judge_model_name(),
        }, fresh)
    finally:
        record_usage("control", handler)


def run_demo_judge(fresh: bool = False) -> None:
    """Note les reponses enregistrees de la demo en ligne, avec leurs 5 passages.

    ``mismatch`` est le controle : la meme reponse, une fois sur deux, avec les
    passages d'une AUTRE question. Elle doit obtenir une note basse.
    """
    demo = _require(DEMO_ANSWERS_FILE, "evaluation/demo_answers.mjs")
    by_id = _chunks_by_id()
    handler = UsageMetadataCallbackHandler()
    model = llm_provider.get_judge_model()
    model.callbacks = [handler]
    questions = [
        q for q in load_questions()
        if q["answerable"] and demo["items"][q["id"]].get("in_corpus")
    ]

    def context(question: dict) -> str:
        return format_context([by_id[i] for i in demo["items"][question["id"]]["passages"]])

    jobs = {}
    for position, question in enumerate(questions):
        answer = demo["items"][question["id"]]["answer"]
        cases = [(FAITHFULNESS, question), (SUPPORT, question)]
        if position % 2 == 0:
            cases.append((MISMATCH, questions[(position + CONTROL_SHIFT) % len(questions)]))
        for metric, source in cases:
            jobs[f"{question['id']}/{metric}"] = (
                lambda m=metric, q=question, a=answer, c=context(source):
                _judge_once(m, model, q, a, c)
            )
    try:
        run_missing(DEMO_JUDGEMENTS_FILE, jobs, {
            "judge_model": llm_provider.judge_model_name(),
            "chat_model": demo["config"]["chat_model"],
        }, fresh)
    finally:
        record_usage("demo-judge", handler)


def stability_by_answer(stability: dict) -> dict[tuple[str, str], list[float | None]]:
    """(metrique, reponse) -> notes successives."""
    grouped: dict[tuple[str, str], list[float | None]] = {}
    for key, item in stability["items"].items():
        variant, question_id, metric, _ = key.split("/")
        grouped.setdefault((metric, f"{variant}/{question_id}"), []).append(item["score"])
    return grouped


def stability_summary(stability: dict) -> dict[str, dict[str, Any]]:
    """Par metrique : ecart-type du juge par reponse, moyenne d'un passage a l'autre."""
    grouped = stability_by_answer(stability)
    summary = {}
    for metric in (COMPLETENESS, FAITHFULNESS):
        rows = {key: values for (m, key), values in grouped.items() if m == metric}
        measured = {
            key: [v for v in values if v is not None] for key, values in rows.items()
        }
        measured = {key: values for key, values in measured.items() if len(values) > 1}
        deviations = [statistics.stdev(values) for values in measured.values()]
        repeats = [
            mean_defined(values[i] for values in rows.values())
            for i in range(stability["config"]["repeats"])
        ]
        summary[metric] = {
            "answers": len(rows),
            "changed": sum(1 for v in measured.values() if max(v) != min(v)),
            "mean_stdev": mean_defined(deviations),
            "max_stdev": max(deviations, default=None),
            "max_range": max((max(v) - min(v) for v in measured.values()), default=None),
            "run_means": repeats,
            "missing": sum(1 for values in rows.values() for v in values if v is None),
        }
    return summary


# ---------------------------------------------------------------------------
# Statistiques
# ---------------------------------------------------------------------------


def reciprocal_rank(retrieved: list[str], relevant: list[str]) -> float:
    for rank, chunk_id in enumerate(retrieved, start=1):
        if chunk_id in relevant:
            return 1.0 / rank
    return 0.0


def found_at(retrieved: list[str], relevant: list[str], k: int) -> float:
    """1 si le passage annote est dans les *k* premiers, 0 sinon.

    Une question n'a qu'un passage annote ; le chevauchement du decoupage peut
    le placer dans deux passages voisins, et en retrouver un suffit.
    """
    return float(any(chunk_id in relevant for chunk_id in retrieved[:k]))


def bootstrap_ci(values: list[float]) -> tuple[float, float]:
    """Intervalle de confiance a 95 % de la moyenne (bootstrap percentile)."""
    rng = random.Random(BOOTSTRAP_SEED)
    n = len(values)
    means = sorted(sum(rng.choices(values, k=n)) / n for _ in range(BOOTSTRAP_SAMPLES))
    return means[int(0.025 * BOOTSTRAP_SAMPLES)], means[int(0.975 * BOOTSTRAP_SAMPLES) - 1]


def paired_difference(
    left: dict[str, float], right: dict[str, float],
) -> tuple[float, float, float, int]:
    """Moyenne de left - right sur les questions communes, et son intervalle."""
    common = sorted(left.keys() & right.keys())
    values = [left[key] - right[key] for key in common]
    return (sum(values) / len(values), *bootstrap_ci(values), len(values))


def retrieval_scores(retrieval: dict, variant: str) -> dict[str, dict[str, float]]:
    """metrique -> {question: valeur}, sur les questions avec passage annote."""
    rows = {qid: item for qid, item in retrieval["items"].items() if item["relevant"]}
    scores = {
        f"R@{k}": {
            qid: found_at(item["retrieved"][variant], item["relevant"], k)
            for qid, item in rows.items()
        }
        for k in RECALL_AT
    }
    scores["MRR"] = {
        qid: reciprocal_rank(item["retrieved"][variant], item["relevant"])
        for qid, item in rows.items()
    }
    return scores


def judge_scores(judgements: dict, variant: str, metric: str) -> dict[str, float]:
    """{question: note}, sans les mesures manquantes."""
    scores = {}
    for key, item in judgements["items"].items():
        v, question_id, m = key.split("/")
        if v == variant and m == metric and item["score"] is not None:
            scores[question_id] = item["score"]
    return scores


# ---------------------------------------------------------------------------
# Rapport
# ---------------------------------------------------------------------------


def number(value: float, digits: int = 1) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def _percent_cell(values: dict[str, float], expected: int) -> str:
    if not values:
        return "—"
    low, high = bootstrap_ci(list(values.values()))
    mean = sum(values.values()) / len(values)
    note = "" if len(values) == expected else f", n = {len(values)}"
    return f"{number(100 * mean)} % [{number(100 * low)} ; {number(100 * high)}]{note}"


def _mrr_cell(values: dict[str, float]) -> str:
    low, high = bootstrap_ci(list(values.values()))
    mean = sum(values.values()) / len(values)
    return f"{number(mean, 3)} [{number(low, 3)} ; {number(high, 3)}]"


def _difference_row(label: str, left: dict, right: dict) -> str:
    mean, low, high, n = paired_difference(left, right)
    verdict = "oui" if low > 0 or high < 0 else "non"
    return (
        f"| {label} | {100 * mean:+.1f} pts [{100 * low:+.1f} ; {100 * high:+.1f}] "
        f"| {n} | {verdict} |"
    ).replace(".", ",")


def benchmark_tables() -> str:
    """Tableaux Markdown recalcules depuis les JSON bruts, sans appel reseau."""
    retrieval = _require(RETRIEVAL_FILE, "retrieve")
    judgements = _require(JUDGEMENTS_FILE, "judge")
    questions = load_questions()
    answerable = sum(1 for q in questions if q["answerable"])
    unanswerable = len(questions) - answerable

    lines = [
        f"**Recherche** ({answerable} questions avec passage annoté, "
        f"embeddings `{retrieval['config']['embedding_model']}`)",
        "",
        "| Recherche | " + " | ".join(f"Rappel@{k}" for k in RECALL_AT) + " | MRR@10 |",
        "|---|" + "---|" * (len(RECALL_AT) + 1),
    ]
    found = {variant: retrieval_scores(retrieval, variant) for variant in SEARCHES}
    for variant in SEARCHES:
        cells = [_percent_cell(found[variant][f"R@{k}"], answerable) for k in RECALL_AT]
        lines.append(f"| {LABELS[variant]} | " + " | ".join(cells)
                     + f" | {_mrr_cell(found[variant]['MRR'])} |")

    complete = {v: judge_scores(judgements, v, COMPLETENESS) for v in VARIANTS}
    faithful = {v: judge_scores(judgements, v, FAITHFULNESS) for v in VARIANTS}
    flagged = {v: judge_scores(judgements, v, FLAG) for v in VARIANTS}
    chat = judgements["config"]["chat_model"].removeprefix("google/")
    judge_name = judgements["config"]["judge_model"].removeprefix("google/")
    lines += [
        "",
        f"**Réponses** (génération `{chat}`, juge `{judge_name}`, {TOP_K} passages)",
        "",
        f"| Variante | Complétude (n = {answerable}) | Fidélité au contexte (n = {answerable}) "
        f"| Absence signalée (n = {unanswerable}) |",
        "|---|---|---|---|",
    ]
    for variant in VARIANTS:
        lines.append(
            f"| {LABELS[variant]} | {_percent_cell(complete[variant], answerable)} "
            f"| {_percent_cell(faithful[variant], answerable)} "
            f"| {_percent_cell(flagged[variant], unanswerable)} |"
        )

    lines += [
        "",
        "**Écarts appariés** (mêmes questions, première variante moins seconde)",
        "",
        "| Comparaison | Écart moyen | n | Intervalle hors de zéro |",
        "|---|---|---|---|",
    ]
    for other in (BM25, SEMANTIC):
        lines.append(_difference_row(
            f"Rappel@10 : hybride − {LABELS[other]}",
            found[HYBRID]["R@10"], found[other]["R@10"],
        ))
        lines.append(_difference_row(
            f"MRR (× 100) : hybride − {LABELS[other]}",
            found[HYBRID]["MRR"], found[other]["MRR"],
        ))
    for other in (NO_RETRIEVAL, BM25, SEMANTIC):
        lines.append(_difference_row(
            f"Complétude : hybride − {LABELS[other]}", complete[HYBRID], complete[other],
        ))
    lines += [
        "",
        "Entre crochets : intervalle de confiance à 95 % (bootstrap sur les questions, "
        f"{BOOTSTRAP_SAMPLES} tirages).",
    ]
    return "\n".join(lines)


def stability_table() -> str:
    stability = _require(STABILITY_FILE, "stability")
    summary = stability_summary(stability)
    names = {COMPLETENESS: "Complétude", FAITHFULNESS: "Fidélité"}
    judge_name = stability["config"]["judge_model"].removeprefix("google/")
    repeats = stability["config"]["repeats"]
    lines = [
        f"**Instabilité du juge** (`{judge_name}`, {repeats} notations des mêmes réponses figées)",
        "",
        "| Note | Réponses | Note variable | Écart-type moyen | Écart-type maximal "
        "| Plus grand écart | Moyenne, du passage le plus bas au plus haut |",
        "|---|---|---|---|---|---|---|",
    ]
    for metric, row in summary.items():
        missing = f" ({row['missing']} mesure(s) manquante(s))" if row["missing"] else ""
        lines.append(
            f"| {names[metric]} | {row['answers']}{missing} | {row['changed']} "
            f"| {number(row['mean_stdev'], 3)} | {number(row['max_stdev'], 3)} "
            f"| {number(row['max_range'], 2)} "
            f"| {number(100 * min(row['run_means']))} % à {number(100 * max(row['run_means']))} % |"
        )
    return "\n".join(lines)


def control_line() -> str:
    scores = [item["score"] for item in _require(CONTROL_FILE, "control")["items"].values()]
    measured = [score for score in scores if score is not None]
    zeros = sum(1 for score in measured if score == 0)
    return (
        f"**Contrôle négatif** : {len(measured)} réponses à une autre question, soumises au même "
        f"juge ; {zeros} ont reçu 0 en complétude (moyenne {number(100 * mean_defined(measured))} %)."
    )


def demo_table() -> str:
    """Les deux recherches de la demo en ligne (evaluation/demo_search.py)."""
    data = _require(DEMO_RETRIEVAL_FILE, "evaluation.demo_search measure")
    names = {
        BM25: "BM25, accents retirés",
        SIMILARITY: f"Sémantique, {data['config']['dimensions']} dimensions sur 8 bits",
    }
    count = sum(1 for item in data["items"].values() if item["relevant"])
    lines = [
        f"**Recherches de la démo en ligne** (mêmes {count} questions, mêmes passages)",
        "",
        "| Recherche | " + " | ".join(f"Rappel@{k}" for k in RECALL_AT) + " | MRR@10 |",
        "|---|" + "---|" * (len(RECALL_AT) + 1),
    ]
    for variant, name in names.items():
        found = retrieval_scores(data, variant)
        cells = [_percent_cell(found[f"R@{k}"], count) for k in RECALL_AT]
        lines.append(f"| {name} | " + " | ".join(cells) + f" | {_mrr_cell(found['MRR'])} |")
    return "\n".join(lines)


def demo_answer_counts() -> dict[str, int]:
    """Citations et aveux de la demo, comptes sans juge."""
    items = _require(DEMO_ANSWERS_FILE, "evaluation/demo_answers.mjs")["items"]
    found = _require(DEMO_RETRIEVAL_FILE, "evaluation.demo_search measure")["items"]
    counts = dict.fromkeys(("answerable", "cited", "refused", "absent", "flagged", "failed"), 0)
    for key, item in items.items():
        relevant = set(found[key]["relevant"])
        if item.get("error"):
            counts["failed"] += 1
        elif not relevant:
            counts["absent"] += 1
            counts["flagged"] += not item["in_corpus"]
        else:
            cited = {item["passages"][int(mark.split(".")[0]) - 1] for mark in item["cited"]}
            counts["answerable"] += 1
            counts["refused"] += not item["in_corpus"]
            counts["cited"] += bool(item["in_corpus"] and cited & relevant)
    return counts


def demo_answers_line() -> str:
    c = demo_answer_counts()
    model = _require(DEMO_ANSWERS_FILE, "")["config"]["chat_model"].removeprefix("google/")
    failed = f" {c['failed']} appel(s) en échec, non comptés." if c["failed"] else ""
    return (
        f"**Réponses de la démo** (`{model}`, 5 passages, comptées sans juge) : "
        f"{c['cited']} réponses sur {c['answerable']} citent le passage annoté, "
        f"avec {c['refused']} refus à tort ; l'absence est signalée pour {c['flagged']} "
        f"questions sur {c['absent']} sans réponse dans le corpus.{failed}"
    )


def demo_judge_line() -> str:
    data = _require(DEMO_JUDGEMENTS_FILE, "demo-judge")

    def scores(metric: str) -> list[float]:
        return [
            item["score"] for key, item in data["items"].items()
            if key.endswith(f"/{metric}") and item["score"] is not None
        ]

    faithful, support, wrong = scores(FAITHFULNESS), scores(SUPPORT), scores(MISMATCH)
    judge_model = data["config"]["judge_model"].removeprefix("google/")
    return (
        f"**Fidélité des réponses de la démo** (juge `{judge_model}`) : "
        f"{number(100 * mean_defined(faithful))} % avec la consigne du banc d'essai "
        f"(n = {len(faithful)}). Avec une consigne plus sévère, qui refuse toute information "
        f"absente des 5 passages, {sum(s == 1 for s in support)} réponses sur {len(support)} sont "
        f"entièrement appuyées. Contrôle : {len(wrong)} des mêmes réponses, jugées avec les "
        f"passages d'une autre question, obtiennent {number(100 * mean_defined(wrong))} %."
    )


# Une ligne par mesure : champ, libelle, facteur d'echelle, decimales, unite.
USAGE_ROWS = (
    ("ms", "Durée", 1e-3, 2, " s"),
    ("input_tokens", "Jetons lus", 1, 0, ""),
    ("output_tokens", "Jetons écrits", 1, 0, ""),
    ("cost_usd", "Coût pour 1 000 questions", 1e3, 2, " $"),
)


def demo_usage_summary() -> list[dict[str, Any]]:
    """Duree, jetons et cout d'une question de la demo, sans les appels en echec."""
    data = _require(DEMO_USAGE_FILE, "evaluation/demo_answers.mjs usage")
    items = [item for item in data["items"].values() if not item.get("error")]
    rows = []
    for field, label, scale, digits, unit in USAGE_ROWS:
        values = sorted(scale * item[field] for item in items)
        stats = {
            "median": statistics.median(values),
            "mean": statistics.mean(values),
            "p95": values[math.ceil(0.95 * len(values)) - 1],
            "max": values[-1],
        }
        rows.append({
            "id": field, "label": label, "digits": digits, "unit": unit,
            **{name: float(f"{value:.{digits}f}") for name, value in stats.items()},
        })
    return rows


def demo_usage_table() -> str:
    data = _require(DEMO_USAGE_FILE, "evaluation/demo_answers.mjs usage")
    model = data["config"]["chat_model"].removeprefix("google/")
    failed = sum(1 for item in data["items"].values() if item.get("error"))
    missing = f", dont {failed} en échec, non comptées" if failed else ""
    lines = [
        f"**Durée et coût d'une question de la démo** (`{model}`, {len(data['items'])} questions "
        f"posées une à une le {data['config']['date']}{missing})",
        "",
        "| Mesure | Médiane | Moyenne | 95e centile | Maximum |",
        "|---|---|---|---|---|",
    ]
    for row in demo_usage_summary():
        cells = [
            f"{number(row[name], row['digits'])}{row['unit']}"
            for name in ("median", "mean", "p95", "max")
        ]
        lines.append(f"| {row['label']} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def all_tables() -> str:
    return "\n\n".join([
        benchmark_tables(), demo_table(), demo_answers_line(), demo_judge_line(),
        demo_usage_table(), stability_table(), control_line(),
    ])


def stability_rows() -> str:
    """CSV : ecart-type du juge pour chaque reponse figee."""
    lines = ["metric,answer,scores,stdev"]
    for (metric, key), scores in stability_by_answer(_require(STABILITY_FILE, "stability")).items():
        measured = [score for score in scores if score is not None]
        deviation = f"{statistics.stdev(measured):.4f}" if len(measured) > 1 else ""
        listed = " ".join("" if score is None else str(score) for score in scores)
        lines.append(f"{metric},{key},{listed},{deviation}")
    return "\n".join(lines) + "\n"


def run_report() -> None:
    """Ecrit les tableaux dans TABLEAUX.md et dans le README, entre ses deux reperes."""
    (RESULTS_DIR / STABILITY_TABLE).write_text(stability_rows(), encoding="utf-8")
    tables = all_tables()
    (RESULTS_DIR / TABLES_FILE).write_text(tables + "\n", encoding="utf-8")
    readme = README_FILE.read_text(encoding="utf-8")
    before, rest = readme.split(README_START)
    _, after = rest.split(README_END)
    README_FILE.write_text(
        f"{before}{README_START}\n{tables}\n{README_END}{after}", encoding="utf-8",
    )
    print(tables)


def _require(name: str, step: str) -> dict:
    data = read_json(name)
    if data is None:
        raise SystemExit(f"{name} absent : lancer d'abord l'etape {step}")
    return data


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Banc d'essai sur le corpus public")
    parser.add_argument("step", choices=(
        "index", "retrieve", "generate", "judge", "stability", "control", "demo-judge",
        "report", "all",
    ))
    parser.add_argument("--fresh", action="store_true", help="refaire les appels deja faits")
    args = parser.parse_args(argv)

    if args.step != "report" and not llm_provider.is_configured():
        print(llm_provider.NO_PROVIDER_MESSAGE, file=sys.stderr)
        return 1
    steps: dict[str, Callable[[], None]] = {
        "index": lambda: build_index(args.fresh),
        "retrieve": run_retrieval,
        "generate": lambda: run_generation(args.fresh),
        "judge": lambda: run_judge(args.fresh),
        "stability": lambda: run_stability(args.fresh),
        "control": lambda: run_control(args.fresh),
        "demo-judge": lambda: run_demo_judge(args.fresh),
        "report": run_report,
    }
    for name in (steps if args.step == "all" else [args.step]):
        steps[name]()
    return 0


if __name__ == "__main__":
    sys.exit(main())
