# Guide d'utilisation - RAG Master 1

## 1. Configuration externalisée

La configuration est centralisée dans `config.yaml` :

```yaml
courses_dir: ./Master1
chroma_dir: ./chroma_db
chunk_size: 3000
chunk_overlap: 400
```

Les variables d'environnement `RAG_COURSES_DIR` et `RAG_CHROMA_DIR` priment sur ces deux
chemins, par exemple pour indexer le corpus d'exemple :

```bash
RAG_COURSES_DIR=examples/corpus RAG_CHROMA_DIR=chroma_db_example python -m scripts.index
```

---

## 2. Réindexation incrémentale

Chaque fichier indexé garde dans ses métadonnées un hash SHA-256 de son contenu. En mode
incrémental, seuls les fichiers ajoutés ou modifiés sont rechargés, et les chunks des
fichiers supprimés sont retirés de l'index.

```bash
python -m scripts.index        # indexation complète (première fois)
python -m scripts.index -i     # réindexation incrémentale
python -m scripts.index -f     # force la reconstruction complète
```

Intérêt : moins d'appels à l'API d'embeddings quand seuls quelques cours changent.

---

## 3. Mode surveillance (watch mode)

Réindexation automatique quand un cours est modifié.

1. Activer dans `config.yaml` :
   ```yaml
   watch_mode:
     enabled: true
     check_interval_seconds: 60
     auto_reindex: true
   ```

2. Lancer la surveillance :
   ```bash
   python -m scripts.index --watch
   ```

Le dossier des cours est vérifié toutes les 60 secondes.

---

## 4. Tests

```bash
python -m pytest -q                                   # toute la suite
python -m pytest -q -m "not slow"                     # sans l'évaluation complète
python -m pytest tests/test_rag.py::TestRetrieval -v  # un groupe précis
```

Sans `OPENAI_API_KEY`, les tests qui appellent OpenAI sont sautés ; les autres
(BM25, utilitaires d'indexation, métriques, test de bout en bout hors ligne
`tests/test_offline_pipeline.py`) s'exécutent toujours.

---

## Vérifier l'état de l'index

```python
from langchain_openai import OpenAIEmbeddings
from langchain_community.vectorstores import Chroma

embeddings = OpenAIEmbeddings(model="text-embedding-3-small")
vs = Chroma(persist_directory="./chroma_db", embedding_function=embeddings)

all_docs = vs.get(include=["metadatas"])
print(f"Total chunks: {len(all_docs['ids'])}")

files = {meta.get("filename") for meta in all_docs["metadatas"] if meta}
print(f"Fichiers: {len(files)}")
```

---

## Organisation du code

```
config.yaml                  # Configuration centralisée
core/config.py               # Chargement de config.yaml et des variables d'environnement
core/indexer.py              # Indexation (complète ou incrémentale)
├── compute_file_hash()      # Hash SHA-256 des fichiers
├── get_existing_file_hashes()
├── load_all_documents()     # Charge les fichiers (seulement les modifiés en incrémental)
└── main()
core/watcher.py              # Mode surveillance
core/retrieval.py            # Reformulation, BM25, recherche hybride, re-ranking, compression
evaluation/evaluator.py      # Jeu d'évaluation et métriques
scripts/index.py             # CLI : python -m scripts.index [-i|-f|-w]
scripts/evaluate.py          # CLI : python -m scripts.evaluate
tests/                       # Suite pytest
```

---

## Dépannage

### L'indexation incrémentale ne détecte pas les changements

```bash
python -m scripts.index --force   # réindexation complète
```

Vérifier aussi `excluded_patterns` dans `config.yaml` : un fichier situé dans un dossier
exclu (`.git`, `venv`, `node_modules`...) n'est pas indexé.

### Les tests OpenAI sont sautés

Définir `OPENAI_API_KEY` dans l'environnement ou dans `.env`, puis installer les
dépendances : `pip install -r requirements.txt`.

---

## Commandes rapides

```bash
# Indexation
python -m scripts.index          # complète
python -m scripts.index -i       # incrémentale
python -m scripts.index -f       # reconstruction forcée
python -m scripts.index -w       # surveillance

# Application
python web_app.py                # API Flask (port 5000)
cd frontend && npm run dev       # interface React (port 5173)

# Évaluation
python -m scripts.evaluate

# Tests
python -m pytest -q
```

---

**Intégrations MCP :** [MCP_INTEGRATION.md](MCP_INTEGRATION.md)
