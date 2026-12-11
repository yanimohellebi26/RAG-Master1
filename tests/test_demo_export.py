"""
Demo statique hors ligne : les fichiers de frontend/src/demo/data/ doivent
correspondre au corpus d'exemple et aux resultats d'evaluation versionnes.

En cas d'echec : python -m scripts.export_demo, puis committer les fichiers.
Le portage JavaScript de BM25 est teste a part (cd frontend && npm test).
"""

import json

from scripts import export_demo


def test_demo_files_are_up_to_date():
    files = export_demo.build_files()
    for name, data in files.items():
        path = export_demo.OUTPUT_DIR / name
        assert path.exists(), f"{name} absent : lancer python -m scripts.export_demo"
        assert path.read_text(encoding="utf-8") == export_demo.serialize(data), (
            f"{name} perime : lancer python -m scripts.export_demo"
        )


def test_demo_index_contains_only_the_example_corpus():
    index = json.loads((export_demo.OUTPUT_DIR / "index.json").read_text(encoding="utf-8"))
    files = {c["filename"] for c in index["chunks"]}
    assert files == {"cours_tris.txt", "cours_apprentissage.txt", "cours_prolog.txt"}
    # Seules les metadonnees utiles a l'interface sont exportees (pas de chemin local).
    assert all(
        set(c) == {"text", "matiere", "doc_type", "filename", "length", "tf"}
        for c in index["chunks"]
    )
    assert "/home/" not in json.dumps(index)


def test_demo_reference_rankings_match_bm25():
    index = json.loads((export_demo.OUTPUT_DIR / "index.json").read_text(encoding="utf-8"))
    checks = {c["query"]: c["ranking"] for c in index["checks"]}
    top = checks["Quelle est la complexité du tri fusion ?"][0][0]
    assert index["chunks"][top]["filename"] == "cours_tris.txt"
    top = checks["Expliquer l'unification en Prolog"][0][0]
    assert index["chunks"][top]["filename"] == "cours_prolog.txt"
    assert checks["question sans rapport avec le corpus : recette de cuisine"] == []


def test_fold_accents():
    assert export_demo.fold_accents("Complexité déjà ç œuvre") == "Complexite deja c œuvre"
