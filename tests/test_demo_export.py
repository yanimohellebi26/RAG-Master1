"""
Donnees de la demo en ligne : a jour avec le corpus public, et vecteurs
calcules sur les memes passages. Ni cle ni reseau.

En cas d'echec : python -m scripts.export_demo (et, si le corpus a change,
python -m evaluation.demo_search vectors), puis committer les fichiers.
"""

import json

import numpy as np

from evaluation import benchmark as bench
from evaluation import demo_search
from evaluation.dataset import META_CHUNK_ID, load_chunks, load_questions
from scripts import export_demo


def test_demo_files_are_up_to_date():
    for name, data in export_demo.build_files().items():
        path = export_demo.DATA_DIR / name
        assert path.exists(), f"{name} absent : lancer python -m scripts.export_demo"
        assert path.read_text(encoding="utf-8") == export_demo.serialize(data), (
            f"{name} perime : lancer python -m scripts.export_demo"
        )


def test_demo_corpus_is_the_public_one_with_its_sources():
    corpus = json.loads((export_demo.DATA_DIR / "corpus.json").read_text(encoding="utf-8"))
    assert (len(corpus["articles"]), len(corpus["chunks"])) == (82, 339)
    assert len({a["matiere"] for a in corpus["articles"]}) == 10
    assert all(a["url"].startswith("https://fr.wikipedia.org/wiki/") for a in corpus["articles"])
    assert "/home/" not in json.dumps(corpus)


def test_vectors_match_the_corpus():
    meta = json.loads(demo_search.VECTORS_META.read_text(encoding="utf-8"))
    chunks = load_chunks()
    assert meta["corpus_sha256"] == demo_search.corpus_digest(chunks)
    assert demo_search.load_vectors().shape == (len(chunks), meta["dimensions"])


def test_shortened_vectors_keep_the_ranking():
    full = np.array([[3.0, 4.0, 9.0], [4.0, -3.0, 1.0], [0.0, 2.0, 5.0]])
    short = demo_search.shorten(full, dimensions=2)
    assert np.allclose(np.linalg.norm(short, axis=1), 1.0)
    vectors = demo_search.quantize(short)
    assert vectors.dtype == np.int8 and np.abs(vectors).max() == 127
    assert demo_search.semantic_ranking(short[1], vectors, k=2)[0] == 1


def test_published_bm25_rankings_can_be_recomputed():
    published = bench.read_json(bench.DEMO_RETRIEVAL_FILE)["items"]
    index = demo_search.bm25_index(load_chunks())
    for question in load_questions():
        found = [
            doc.metadata[META_CHUNK_ID]
            for doc, _ in index.query(demo_search.fold_accents(question["question"]), k=10)
        ]
        assert published[question["id"]]["retrieved"][bench.BM25] == found


def test_the_ranks_announced_with_the_examples_are_true():
    index = demo_search.bm25_index(load_chunks())
    expected = {
        0: ("CWA/ajax_informatique.txt#1", None),
        1: ("IA/validation_croisee.txt#1", 8),
        2: ("Algo/tri_fusion.txt#0", 1),
    }
    for position, (passage, rank) in expected.items():
        question = export_demo.DEMO_SUGGESTIONS[position]["question"]
        found = [
            doc.metadata[META_CHUNK_ID]
            for doc, _ in index.query(demo_search.fold_accents(question), k=10)
        ]
        assert (found.index(passage) + 1 if passage in found else None) == rank


def test_fold_accents():
    assert demo_search.fold_accents("Complexité déjà ç œuvre") == "Complexite deja c œuvre"
