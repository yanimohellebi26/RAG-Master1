#!/usr/bin/env python3
"""
Corpus public de l'evaluation : articles de Wikipedia en francais.

Les textes viennent de l'instantane publie par Wikimedia sur Hugging Face
(jeu de donnees wikimedia/wikipedia, version 20231101.fr) : la version est
figee, donc le corpus est reproductible. Ils sont versionnes dans
evaluation/corpus/ : ce script n'est utile que pour les reconstruire.

Un sous-dossier par matiere, avec les memes noms que le corpus de cours
(subject_names dans config.yaml). Modification apportee aux articles : les
sections finales (notes, bibliographie, liens) sont retirees.

Licence des textes : CC BY-SA, voir evaluation/corpus/README.md.

Usage :
    python -m scripts.fetch_eval_corpus            # telecharge et ecrit
    python -m scripts.fetch_eval_corpus --check    # verifie les empreintes
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

CORPUS_DIR = Path(__file__).resolve().parent.parent / "evaluation" / "corpus"
SOURCES_FILE = CORPUS_DIR / "SOURCES.json"

DATASET = "wikimedia/wikipedia"
CONFIG = "20231101.fr"
API_URL = "https://datasets-server.huggingface.co/filter"
MAX_ATTEMPTS = 6
WORKERS = 4

ARTICLES: dict[str, list[str]] = {
    "Algo": [
        "Tri fusion", "Tri rapide", "Algorithme glouton", "Programmation dynamique",
        "Algorithme de Dijkstra", "Algorithme de Kruskal", "Tas binaire", "Table de hachage",
    ],
    "AnalyseExplo": [
        "Analyse en composantes principales", "Boîte à moustaches", "K-moyennes",
        "Analyse factorielle des correspondances", "Donnée aberrante",
        "Corrélation (statistiques)", "Regroupement hiérarchique",
    ],
    "Cloud": [
        "Cloud computing", "Modèle OSI", "Transmission Control Protocol", "Virtualisation",
        "Sous-réseau", "User Datagram Protocol", "Infrastructure as a service",
        "Domain Name System",
    ],
    "CWA": [
        "Modèle-vue-contrôleur", "Ajax (informatique)", "Representational state transfer",
        "WebSocket", "Cross-site scripting", "Application web monopage",
        "Cross-site request forgery",
    ],
    "GenieLog": [
        "Patron de conception", "Observateur (patron de conception)",
        "Scrum (développement)", "Test unitaire", "Cycle en V", "Intégration continue",
        "Dette technique", "Test driven development", "Principe de substitution de Liskov",
    ],
    "IA": [
        "Apprentissage supervisé", "Algorithme du gradient",
        "Rétropropagation du gradient", "Surapprentissage", "Algorithme A*",
        "Machine à vecteurs de support", "Algorithme minimax", "Élagage alpha-bêta",
        "Validation croisée",
    ],
    "Logique": [
        "Prolog", "Unification", "Règle de résolution", "Clause de Horn",
        "Forme normale conjonctive", "Algorithme DPLL", "Skolémisation",
        "Programmation logique", "Négation par l'échec",
    ],
    "SGBDGraphes": [
        "Base de données orientée graphe", "Neo4j", "SPARQL",
        "Resource Description Framework", "Triplestore", "Web Ontology Language",
        "RDF Schema", "NoSQL",
    ],
    "SGD": [
        "Forme normale (bases de données relationnelles)", "Algèbre relationnelle",
        "Structured Query Language", "Propriétés ACID", "Transaction informatique",
        "Jointure (informatique)", "Index (base de données)",
        "Modèle entité-association", "Arbre B",
    ],
    "SystDistri": [
        "MapReduce", "Théorème CAP", "Horloge de Lamport", "Horloge vectorielle",
        "Problème des généraux byzantins", "Hadoop", "Table de hachage distribuée",
        "Pair-à-pair",
    ],
}

# Sections finales sans contenu de cours : le texte est coupe a la premiere.
END_SECTIONS = re.compile(
    r"^(Notes et références|Notes|Références|Voir aussi|Annexes|Bibliographie|"
    r"Articles connexes|Liens externes|Lien externe)\s*$",
    re.MULTILINE,
)


def slugify(title: str) -> str:
    """« Élagage alpha-bêta » -> elagage_alpha_beta"""
    decomposed = unicodedata.normalize("NFD", title)
    ascii_text = "".join(c for c in decomposed if not unicodedata.combining(c)).lower()
    ascii_text = ascii_text.replace("*", " etoile")
    return re.sub(r"[^a-z0-9]+", "_", ascii_text).strip("_")


def clean(text: str) -> str:
    """Retire les sections finales et les espaces en trop."""
    match = END_SECTIONS.search(text)
    if match:
        text = text[: match.start()]
    text = text.replace("\u00a0", " ").replace("\u202f", " ").replace("\u200b", "")
    text = re.sub(r"[ \t]+$", "", text, flags=re.MULTILINE)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip() + "\n"


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def fetch_folder(client: httpx.Client, titles: list[str]) -> dict[str, dict]:
    """Articles d'une matiere, en une requete ; titre -> ligne du jeu de donnees."""
    where = " OR ".join("\"title\"='" + t.replace("'", "''") + "'" for t in titles)
    params = {
        "dataset": DATASET, "config": CONFIG, "split": "train",
        "where": where, "length": 100,
    }
    for attempt in range(MAX_ATTEMPTS):
        resp = client.get(API_URL, params=params)
        if resp.status_code == 200:
            rows = {r["row"]["title"]: r["row"] for r in resp.json()["rows"]}
            missing = [t for t in titles if t not in rows]
            if missing:
                raise RuntimeError(f"articles absents de {CONFIG} : {missing}")
            return rows
        time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"{API_URL} : HTTP {resp.status_code} {resp.text[:200]}")


def download() -> None:
    with httpx.Client(timeout=60) as client, ThreadPoolExecutor(WORKERS) as pool:
        futures = {
            folder: pool.submit(fetch_folder, client, titles)
            for folder, titles in ARTICLES.items()
        }
        fetched = {folder: future.result() for folder, future in futures.items()}

    entries = []
    for folder, titles in ARTICLES.items():
        (CORPUS_DIR / folder).mkdir(parents=True, exist_ok=True)
        for title in titles:
            row = fetched[folder][title]
            text = clean(row["text"])
            path = CORPUS_DIR / folder / f"{slugify(title)}.txt"
            path.write_text(text, encoding="utf-8")
            entries.append({
                "file": path.relative_to(CORPUS_DIR).as_posix(),
                "title": title,
                "url": row["url"],
                "page_id": row["id"],
                "chars": len(text),
                "sha256": sha256(text),
            })
    SOURCES_FILE.write_text(json.dumps({
        "dataset": DATASET,
        "config": CONFIG,
        "license": "CC BY-SA",
        "changes": "sections finales (notes, bibliographie, liens) retirees",
        "articles": entries,
    }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(entries)} articles, {sum(e['chars'] for e in entries)} caracteres")


def check() -> list[str]:
    """Fichiers absents ou modifies par rapport a SOURCES.json."""
    entries = json.loads(SOURCES_FILE.read_text(encoding="utf-8"))["articles"]
    problems = []
    for entry in entries:
        path = CORPUS_DIR / entry["file"]
        if not path.exists():
            problems.append(f"{entry['file']} : absent")
        elif sha256(path.read_text(encoding="utf-8")) != entry["sha256"]:
            problems.append(f"{entry['file']} : contenu different")
    known = {e["file"] for e in entries}
    for path in sorted(CORPUS_DIR.rglob("*.txt")):
        rel = path.relative_to(CORPUS_DIR).as_posix()
        if rel not in known:
            problems.append(f"{rel} : absent de SOURCES.json")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description="Corpus public de l'evaluation")
    parser.add_argument("--check", action="store_true", help="verifie les empreintes")
    if parser.parse_args().check:
        problems = check()
        for problem in problems:
            print(problem, file=sys.stderr)
        print("corpus conforme" if not problems else f"{len(problems)} ecart(s)")
        return 1 if problems else 0
    download()
    return 0


if __name__ == "__main__":
    sys.exit(main())
