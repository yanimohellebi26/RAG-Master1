# RAG Master 1 — Assistant Pédagogique IA

[![CI](https://github.com/yanimohellebi26/RAG-Master1/actions/workflows/ci.yml/badge.svg)](https://github.com/yanimohellebi26/RAG-Master1/actions/workflows/ci.yml)

Assistant conversationnel basé sur **RAG (Retrieval-Augmented Generation)** pour répondre aux questions sur les cours du **Master 1 Informatique** — Université de Bourgogne.

## Fonctionnalités

### RAG Principal (OpenAI)
- **Chat conversationnel** avec historique de session sécurisé
- **Filtrage par matière** pour cibler les recherches
- **Pipeline avancé** : query rewriting, hybrid search (BM25 + sémantique), re-ranking
- **Sources affichées** avec traçabilité complète
- **Évaluation automatique** avec métriques détaillées

### Copilot Tools
- **Quiz** — Generation de QCM interactifs
- **Tableau** — Tableaux récapitulatifs / comparatifs
- **Graphique** — Visualisation en barres, lignes, aires
- **Concepts clés** — Extraction avec niveaux d'importance
- **Flashcards** — Cartes de révision recto-verso
- **Mind Map** — Carte mentale structurée

### Serveurs MCP intégrés
- **YouTube Transcript** — Indexation de cours vidéo
- **Brave Search, Arxiv, Wikipedia** — Recherche externe
- **Gmail, Google Drive, Notion** — Acquisition de contenu


## Architecture

```
OpenAI (gpt-4o-mini)          GitHub Copilot SDK
       |                            |
   RAG principal              Outils visuels
   (reponses)             (quiz, tableaux, graphs)
       |                            |
       +------------+---------------+
                    |
          Flask API + React Frontend
                    |
        +----------+----------+
        |                     |
   ChromaDB              Serveurs MCP
  (Vector Store)      (YouTube, Gmail, ...)
```

## Prerequis

- Python 3.10+
- Node.js 18+ (pour le frontend React)
- Cle API OpenAI ([obtenir une cle](https://platform.openai.com/api-keys))
- GitHub Copilot (CLI) -- optionnel pour les outils visuels
- 2GB+ RAM (pour ChromaDB et embeddings)

## Installation

### 1. Cloner et configurer l'environnement

```bash
python3 -m venv venv
source venv/bin/activate  # Linux/Mac
# ou
venv\Scripts\activate  # Windows

pip install --upgrade pip
pip install -r requirements.txt
```

### 2. Configuration

```bash
cp .env.example .env
```

Editer `.env` et ajouter votre cle API :

```
OPENAI_API_KEY=sk-...
```

### 3. Indexer les cours

**Corpus d'exemple.** Le dépôt ne contient aucun support de cours. Pour essayer
l'assistant, `examples/corpus/` fournit trois courtes fiches rédigées pour la
démonstration (tris, apprentissage automatique, Prolog) :

```bash
RAG_COURSES_DIR=examples/corpus RAG_CHROMA_DIR=chroma_db_example python -m scripts.index
```

Lancer ensuite l'application avec les mêmes variables d'environnement.

**Vos propres documents.** Placer les fichiers (PDF, TXT, CSV) dans `Master1/`,
un sous-dossier par matière (noms de dossiers → matières dans `config.yaml`) :

```bash
python -m scripts.index        # indexation complète (première fois)
python -m scripts.index -i     # incrémentale (fichiers modifiés seulement)
python -m scripts.index -f     # forcer une réindexation complète
```

### 4. Lancer l'application

```bash
# Terminal 1 : API Flask (port 5000)
python web_app.py

# Terminal 2 : frontend React (port 5173, proxy /api vers Flask)
cd frontend && npm ci && npm run dev
```

Ouvrir http://localhost:5173. Variante sans serveur Node : `cd frontend && npm run build`,
puis Flask sert l'interface compilée sur http://localhost:5000.

## Structure du projet

```
core/                  # Modules principaux
├── config.py          # Configuration centralisee
├── indexer.py         # Indexation documents -> ChromaDB
├── retrieval.py       # Pipeline RAG ameliore
├── validators.py      # Validation des entrees
└── exceptions.py      # Exceptions personnalisees
api/                   # Endpoints Flask (blueprints)
evaluation/            # Systeme d'evaluation automatique
├── evaluator.py       # Metriques et evaluation
tools/                 # Integrations externes
├── copilot.py         # GitHub Copilot SDK
mcp/                   # Serveurs MCP
├── base.py            # Classe de base MCP
├── registry.py        # Registre des serveurs
└── discovery.py       # Decouverte automatique
tests/                 # Tests unitaires et integration
frontend/              # Interface React (Vite)
scripts/               # Scripts utilitaires (index, evaluate, verify)
examples/corpus/       # Corpus d'exemple (3 fiches rédigées pour la démo)
docs/                  # Documentation du projet
config.yaml            # Configuration indexation & MCP
web_app.py             # Serveur Flask
```

## Tests

```bash
python -m pytest -q
```

Sans clé OpenAI, la suite tourne entièrement hors ligne : 12 tests passent
(BM25, utilitaires d'indexation, métriques de recherche, et un test de bout en bout
corpus d'exemple → ChromaDB → `POST /api/chat` avec un embedding lexical et un
modèle de chat factices, voir `tests/test_offline_pipeline.py`). Les 13 tests qui
appellent l'API OpenAI sont sautés ; ils s'exécutent si `OPENAI_API_KEY` est défini.

```bash
# Un groupe de tests précis
python -m pytest tests/test_rag.py::TestRetrieval -v
```

## Evaluation

```bash
python -m scripts.evaluate
```

Ou depuis l'interface Streamlit : section "Evaluation du systeme RAG"

**Metriques calculees :**
- Faithfulness (fidelite aux sources)
- Relevance (pertinence de la reponse)
- Completeness (completude)
- Semantic similarity (similarite semantique)
- Keyword coverage (couverture mots-cles)

## Configuration avancee

### Parametres RAG (`config.yaml`)

```yaml
chunk_size: 3000
chunk_overlap: 400
embedding_model: text-embedding-3-small
supported_extensions: [.pdf, .txt, .csv]
```

### Serveurs MCP (`config.yaml`)

```yaml
mcp:
  youtube-transcript:
    enabled: true
    default_language: fr
  brave-search:
    enabled: false
    # api_key: ""
```

### Variables d'environnement

| Variable | Description | Requis | Defaut |
|----------|-------------|--------|--------|
| `OPENAI_API_KEY` | Cle API OpenAI | Oui | - |
| `FLASK_SECRET_KEY` | Secret Flask sessions | Non | Auto-genere |
| `FLASK_ENV` | Environnement | Non | development |
| `RAG_COURSES_DIR` | Dossier des documents à indexer | Non | `courses_dir` de `config.yaml` (`./Master1`) |
| `RAG_CHROMA_DIR` | Dossier de la base ChromaDB | Non | `chroma_dir` de `config.yaml` (`./chroma_db`) |

## Depannage

| Erreur | Solution |
|--------|----------|
| "Cle API OpenAI introuvable" | Verifier que `.env` contient `OPENAI_API_KEY` |
| "Base vectorielle introuvable" | Lancer `python core/indexer.py` |
| "SDK Copilot non installe" | Optionnel : `pip install github-copilot-sdk` |
| Performance lente | Reduire `nb_sources`, desactiver rerank/compress |

## Documentation

- `docs/DESCRIPTION.md` -- Description detaillee du projet et du pipeline
- `docs/MCP_INTEGRATION.md` -- Roadmap des integrations MCP et vision globale
- `docs/USAGE_GUIDE.md` -- Guide d'utilisation

## Licence

MIT License -- Voir [LICENSE](LICENSE) pour details
