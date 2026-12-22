"""
Jeu de donnees public de l'evaluation : corpus, questions et passages annotes.

- evaluation/corpus/    : articles de Wikipedia (scripts/fetch_eval_corpus.py) ;
- evaluation/questions/ : un fichier JSON par matiere.

Chaque question avec reponse porte le passage du corpus qui y repond (copie
exacte), ce qui permet de mesurer la recherche sans modele de langage. Les
questions sans reponse dans le corpus servent a mesurer si l'assistant le dit.

Verification (aucune cle necessaire) :
    python -m evaluation.dataset            # tout le jeu
    python -m evaluation.dataset Algo IA    # quelques matieres
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

from langchain_core.documents import Document

import core.corpus
from core.config import SUBJECT_NAMES
from core.constants import META_FILEPATH
from core.corpus import META_CHUNK_ID

EVALUATION_DIR = Path(__file__).resolve().parent
CORPUS_DIR = EVALUATION_DIR / "corpus"
QUESTIONS_DIR = EVALUATION_DIR / "questions"

# Le decoupage fait se chevaucher deux passages voisins de 400 caracteres au
# plus : un extrait annote plus court tient presque toujours dans un seul.
MAX_PASSAGE_LENGTH = 350
MIN_PASSAGE_LENGTH = 40


def normalize(text: str) -> str:
    """Espaces et retours a la ligne reduits a une espace."""
    return re.sub(r"\s+", " ", text).strip()


def load_chunks() -> list[Document]:
    """Passages du corpus public, decoupes comme par l'application."""
    return core.corpus.load_chunks(CORPUS_DIR)


# ---------------------------------------------------------------------------
# Questions
# ---------------------------------------------------------------------------


def load_questions(folders: list[str] | None = None) -> list[dict]:
    """Questions de toutes les matieres (ou de *folders*), triees par id."""
    questions: list[dict] = []
    for path in sorted(QUESTIONS_DIR.glob("*.json")):
        if folders and path.stem not in folders:
            continue
        questions.extend(json.loads(path.read_text(encoding="utf-8")))
    return sorted(questions, key=lambda q: q["id"])


def relevant_chunk_ids(question: dict, chunks: list[Document]) -> set[str]:
    """Identifiants des passages qui contiennent l'extrait annote."""
    source = question.get("source")
    if not source:
        return set()
    needle = normalize(source["passage"])
    return {
        chunk.metadata[META_CHUNK_ID]
        for chunk in chunks
        if chunk.metadata[META_FILEPATH] == source["file"]
        and needle in normalize(chunk.page_content)
    }


def validate(questions: list[dict], chunks: list[Document]) -> list[str]:
    """Liste des defauts du jeu de questions (vide si tout est conforme)."""
    problems = []
    files = {chunk.metadata[META_FILEPATH] for chunk in chunks}
    ids = Counter(q.get("id") for q in questions)
    texts = Counter(normalize(q.get("question", "")).lower() for q in questions)
    problems += [f"{i} : identifiant en double" for i, n in ids.items() if n > 1]
    problems += [f"question en double : {t}" for t, n in texts.items() if n > 1]

    for q in questions:
        label = q.get("id", "?")
        if SUBJECT_NAMES.get(q.get("folder", "")) != q.get("subject"):
            problems.append(f"{label} : matiere et dossier ne correspondent pas")
        if len(q.get("question", "")) < 15:
            problems.append(f"{label} : question trop courte")
        if not q.get("answerable"):
            if q.get("source") or q.get("expected_answer"):
                problems.append(f"{label} : sans reponse, mais source ou reponse donnee")
            if not q.get("why_absent"):
                problems.append(f"{label} : why_absent manquant")
            continue
        if not q.get("expected_answer"):
            problems.append(f"{label} : reponse attendue manquante")
        source = q.get("source") or {}
        if source.get("file") not in files:
            problems.append(f"{label} : fichier inconnu {source.get('file')}")
            continue
        length = len(source.get("passage", ""))
        if not MIN_PASSAGE_LENGTH <= length <= MAX_PASSAGE_LENGTH:
            problems.append(f"{label} : passage de {length} caracteres")
        if not relevant_chunk_ids(q, chunks):
            problems.append(f"{label} : passage introuvable tel quel dans un decoupage")
    return problems


def main(folders: list[str]) -> int:
    chunks = load_chunks()
    questions = load_questions(folders or None)
    problems = validate(questions, chunks)
    for problem in problems:
        print(problem)
    answerable = sum(1 for q in questions if q.get("answerable"))
    print(
        f"{len(questions)} questions ({answerable} avec reponse, "
        f"{len(questions) - answerable} sans), {len(chunks)} passages, "
        f"{len(problems)} defaut(s)"
    )
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
