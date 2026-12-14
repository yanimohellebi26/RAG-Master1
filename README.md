# RAG Master 1 — Assistant Pédagogique IA

[![CI](https://github.com/yanimohellebi26/RAG-Master1/actions/workflows/ci.yml/badge.svg)](https://github.com/yanimohellebi26/RAG-Master1/actions/workflows/ci.yml)

**Démo : [rag-master1.vercel.app](https://rag-master1.vercel.app)** — version statique hors
ligne : recherche BM25 dans le navigateur sur trois fiches d'exemple, réponses extractives,
sans modèle de langage ni clé API (détails dans « [Démo et déploiement](#démo-et-déploiement) »).

Assistant conversationnel basé sur **RAG (Retrieval-Augmented Generation)** pour répondre aux questions sur les cours du **Master 1 Informatique** — Université de Bourgogne.

![Interface de chat : filtre par matière, nombre de sources et options du pipeline RAG](docs/screenshots/chat.png)

## Fonctionnalités

### RAG Principal (Gemini via Vertex AI, ou OpenAI)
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
Gemini 3.5 Flash (Vertex AI)  GitHub Copilot SDK
 ou OpenAI gpt-4o-mini              |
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
- Une clé LLM : Gemini via Vertex AI (clé en mode express + identifiant du projet Google
  Cloud) ou OpenAI ([obtenir une cle](https://platform.openai.com/api-keys))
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

Editer `.env` et renseigner **l'un des deux** fournisseurs :

```
# Gemini via Vertex AI (clé en mode express)
VERTEX_API_KEY=...
VERTEX_PROJECT=mon-projet-gcp
VERTEX_LOCATION=global
GEMINI_MODEL=gemini-3.5-flash

# ou OpenAI
OPENAI_API_KEY=sk-...
```

Avec Vertex, le chat passe par l'endpoint compatible OpenAI de Vertex AI (même client
`ChatOpenAI`, modèle `google/gemini-3.5-flash`, réflexion réglée sur `minimal`) et les
embeddings par `gemini-embedding-001` (3072 dimensions). Si les deux clés sont présentes,
Vertex est utilisé, sauf `LLM_PROVIDER=openai`. Le choix est fait dans `core/llm.py`.
Les deux modèles d'embedding n'ont pas la même dimension : après un changement de
fournisseur, réindexer avec `python -m scripts.index -f`.

### 3. Indexer les cours

**Corpus d'exemple.** Le dépôt ne contient aucun support de cours. Pour essayer
l'assistant, `examples/corpus/` fournit trois courtes fiches rédigées pour la
démonstration (tris, apprentissage automatique, Prolog) :

```bash
RAG_COURSES_DIR=examples/corpus RAG_CHROMA_DIR=chroma_db_example python -m scripts.index
```

Lancer ensuite l'application avec les mêmes variables d'environnement.

Essai de bout en bout du 14 décembre 2026, avec Gemini 3.5 Flash et
`gemini-embedding-001` : indexation des trois fiches (un passage chacune avec
`chunk_size: 3000`), puis `POST /api/chat` sur le serveur Flask. À la question « Quelle est
la complexité du tri fusion et pourquoi ? », la réponse explique O(n log n) par la
hauteur de l'arbre de récursion et le coût linéaire de la fusion, en citant
`cours_tris.txt` ; 2,2 s pour la reformulation et la recherche, 8,3 s au total.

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
├── src/demo/          # Démo hors ligne : BM25 dans le navigateur, données exportées
scripts/               # Scripts utilitaires (index, evaluate, verify, export_demo)
examples/corpus/       # Corpus d'exemple (3 fiches rédigées pour la démo)
docs/                  # Documentation du projet
config.yaml            # Configuration indexation & MCP
web_app.py             # Serveur Flask
```

## Tests

```bash
python -m pytest -q
```

Sans clé, la suite tourne entièrement hors ligne : 38 tests passent
(BM25, utilitaires d'indexation, métriques de recherche, un test de bout en bout
corpus d'exemple → ChromaDB → `POST /api/chat` avec un embedding lexical et un
modèle de chat factices, voir `tests/test_offline_pipeline.py`, les restrictions
du mode démo, voir `tests/test_demo_mode.py`, et la fraîcheur des données de la démo
hors ligne, voir `tests/test_demo_export.py`, et le choix du fournisseur LLM avec des
réponses HTTP simulées, voir `tests/test_llm.py`). Les 13 tests qui appellent un LLM sont
sautés ; ils s'exécutent avec l'un ou l'autre fournisseur configuré dans `.env` (51 tests
passés avec Gemini via Vertex AI le 14 décembre 2026).

```bash
# Un groupe de tests précis
python -m pytest tests/test_rag.py::TestRetrieval -v

# Frontend : portage JavaScript de BM25 de la démo hors ligne (13 tests, node --test)
cd frontend && npm test
```

## Évaluation

```bash
python -m scripts.evaluate     # ou bouton « Lancer l'évaluation » de la page Évaluation
```

Le jeu d'évaluation (`EVAL_DATASET` dans `evaluation/evaluator.py`) compte 13 questions
couvrant 10 matières, chacune avec une réponse attendue et des mots-clés. Configuration :
10 sources, reformulation de la requête et recherche hybride, sans re-ranking ni
compression ; génération et jugement par le modèle du fournisseur configuré (température
0 pour le juge). Les résultats ci-dessous ont été obtenus avec OpenAI : `gpt-4o-mini` et
embeddings `text-embedding-3-small`.

| Métrique | Calcul |
|---|---|
| Fidélité | juge LLM : la réponse s'appuie-t-elle sur le contexte récupéré ? |
| Pertinence | juge LLM : la réponse traite-t-elle la question ? |
| Complétude | juge LLM : la réponse couvre-t-elle la réponse attendue ? |
| Similarité sémantique | cosinus entre les embeddings de la réponse générée et de la réponse attendue |
| Mots-clés (réponse) | part des mots-clés attendus présents dans la réponse |
| Matière retrouvée | part des documents récupérés étiquetés avec la matière attendue |
| Mots-clés (recherche) | part des mots-clés attendus présents dans les documents récupérés |
| Score global | moyenne pondérée des sept métriques (poids dans `core/constants.py`) |

### Résultats du 9 février 2026

Source : `eval_results/eval_latest.json` (13 questions). Ces chiffres ont été mesurés sur le
corpus complet des cours du Master, qui n'est pas publié dans ce dépôt : ils ne sont pas
reproductibles avec le seul corpus d'exemple.

| Score global | Fidélité | Pertinence | Complétude | Similarité sémantique | Mots-clés (réponse) | Matière retrouvée | Mots-clés (recherche) | Latence moyenne |
|---|---|---|---|---|---|---|---|---|
| 84,2 % | 90,8 % | 100 % | 95,4 % | 72,5 % | 85,3 % | 41,5 % | 70,1 % | 11,6 s |

<details>
<summary>Détail par question</summary>

| # | Matière | Question | Fidélité | Pertinence | Complétude | Sim. sémantique | Matière retrouvée | Latence |
|---|---|---|---|---|---|---|---|---|
| 1 | Algorithmique | Quelle est la complexite temporelle du tri par fusion (merge sort) ? | 100 % | 100 % | 100 % | 42 % | 100 % | 8.4 s |
| 2 | Algorithmique | Qu'est-ce qu'un algorithme glouton et donner un exemple ? | 100 % | 100 % | 70 % | 68 % | 50 % | 13.5 s |
| 3 | Intelligence Artificielle | Quelle est la difference entre l'apprentissage supervise et non supervise ? | 100 % | 100 % | 100 % | 66 % | 100 % | 11.1 s |
| 4 | Intelligence Artificielle | Qu'est-ce que la descente de gradient ? | 100 % | 100 % | 100 % | 79 % | 90 % | 10.8 s |
| 5 | Logique & Prolog | Qu'est-ce que l'unification en Prolog ? | 100 % | 100 % | 100 % | 79 % | 100 % | 16.0 s |
| 6 | Logique & Prolog | Expliquer le principe de resolution en logique des predicats. | 100 % | 100 % | 70 % | 69 % | 100 % | 15.0 s |
| 7 | Systemes Distribues | Qu'est-ce que le paradigme MapReduce et comment fonctionne-t-il ? | 100 % | 100 % | 100 % | 81 % | 0 % | 12.2 s |
| 8 | Systemes Distribues | Expliquer le consensus dans les systemes distribues. | 100 % | 100 % | 100 % | 75 % | 0 % | 10.8 s |
| 9 | Cloud & Reseaux | Quelles sont les couches du modele OSI et a quoi servent-elles ? | 100 % | 100 % | 100 % | 86 % | 0 % | 11.6 s |
| 10 | Genie Logiciel | Quels sont les principes SOLID en genie logiciel ? | 0 % | 100 % | 100 % | 67 % | 0 % | 12.1 s |
| 11 | Conception Web Avancee | Qu'est-ce que le pattern MVC ? | 80 % | 100 % | 100 % | 71 % | 0 % | 11.2 s |
| 12 | Analyse Exploratoire de Donnees | Qu'est-ce que l'ACP (Analyse en Composantes Principales) ? | 100 % | 100 % | 100 % | 82 % | 0 % | 8.1 s |
| 13 | Systemes de Gestion de Donnees | Qu'est-ce que la normalisation dans les bases de donnees relationnelles ? | 100 % | 100 % | 100 % | 76 % | 0 % | 10.3 s |

</details>

![Page Évaluation de l'interface, affichant ces résultats](docs/screenshots/evaluation.png)

### Limites constatées

- **Matière retrouvée à 0 % pour 7 questions sur 13.** Pour plusieurs d'entre elles les
  sources récupérées portent pourtant sur le bon sujet (par exemple `Ch7-MapReduce.pdf`
  pour la question MapReduce) : l'écart vient vraisemblablement de l'étiquetage des
  dossiers de cours plutôt que de la recherche elle-même. Non vérifié, le corpus n'étant
  pas dans le dépôt.
- **Le juge est instable sur la fidélité.** Les exports antérieurs du même jeu de questions
  (`eval_results/file*.csv`, configuration non enregistrée) donnent une fidélité moyenne
  de 31,5 %, 61,5 %, 64,6 % et 80,8 %, avec des questions qui passent de 0 % à 100 %
  d'une exécution à l'autre. Le même modèle génère et juge les réponses, et un appel au
  juge en échec compte pour 0 : le chiffre de fidélité est à lire avec prudence.
- **La pertinence vaut 100 % partout** : sur ce jeu de questions, la métrique ne
  discrimine pas.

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
| `VERTEX_API_KEY` | Clé Vertex AI (mode express) pour Gemini | Vertex ou OpenAI | - |
| `VERTEX_PROJECT` | Projet Google Cloud de la clé Vertex | avec `VERTEX_API_KEY` | - |
| `VERTEX_LOCATION` | Région Vertex AI | Non | `global` |
| `GEMINI_MODEL` | Modèle de chat Gemini | Non | `gemini-3.5-flash` |
| `OPENAI_API_KEY` | Cle API OpenAI | Vertex ou OpenAI | - |
| `LLM_PROVIDER` | `openai` ou `vertex` si les deux clés sont présentes | Non | `vertex` |
| `FLASK_SECRET_KEY` | Secret Flask sessions | Non | Auto-genere |
| `FLASK_ENV` | Environnement | Non | development |
| `RAG_COURSES_DIR` | Dossier des documents à indexer | Non | `courses_dir` de `config.yaml` (`./Master1`) |
| `RAG_CHROMA_DIR` | Dossier de la base ChromaDB | Non | `chroma_dir` de `config.yaml` (`./chroma_db`) |
| `DEMO_MODE` | Mode démo public (voir « Démo et déploiement ») | Non | désactivé |
| `DEMO_DAILY_QUOTA` | Questions par adresse IP et par jour en mode démo | Non | 20 |
| `CORS_ORIGIN` | Origine autorisée si le frontend est servi ailleurs | Non | - |
| `VITE_API_BASE` | URL de l'API, au build du frontend hébergé à part | Non | `/api` |
| `VITE_DEMO_OFFLINE` | `1` : build de la démo statique hors ligne (`npm run build:demo`) | Non | désactivé |

## Démo et déploiement

### Démo en ligne (hors ligne, sans clé)

La démo publique est un site statique (Vercel) : l'interface React fonctionne sans
serveur ni clé API, sur le corpus d'exemple. Ce qu'elle fait réellement :

- **Recherche** : la composante BM25 de la recherche hybride, exécutée dans le navigateur.
  `python -m scripts.export_demo` charge et découpe le corpus d'exemple avec le chargeur
  de l'indexeur (passages de 600 caractères), construit l'index avec
  `core.retrieval.BM25Index` et l'écrit dans `frontend/src/demo/data/` ; le navigateur
  ne fait que tokeniser la question et calculer les scores (`frontend/src/demo/bm25.js`).
  Les accents sont retirés des deux côtés, le corpus d'exemple étant écrit sans accents.
  `npm test` vérifie que les classements sont identiques à ceux de Python.
- **Réponse** : extractive. Aucun modèle de langage n'est appelé : l'interface affiche
  les trois passages les mieux classés, mots de la question surlignés, avec leurs scores.
- **Page Évaluation** : les résultats enregistrés du 9 février 2026 (ci-dessus), en
  lecture seule.
- **Absent de la démo** : reformulation de la requête, recherche sémantique, re-ranking,
  compression, génération par un LLM, outils Copilot, YouTube, Drive, Gmail,
  Notion. Ils demandent un serveur et une clé : voir l'installation ci-dessus ou l'image
  Docker ci-dessous.

```bash
python -m scripts.export_demo           # après une modification du corpus d'exemple
cd frontend && npm run build:demo       # build statique (VITE_DEMO_OFFLINE=1)
npx vercel deploy --prod --yes          # depuis frontend/, vercel.json lance build:demo
```

### Version complète en Docker (avec clé)

Le `Dockerfile` produit une image autonome : interface React compilée servie par Flask
(gunicorn), corpus d'exemple indexé au premier démarrage, `DEMO_MODE=1`. Seule la clé
LLM (`VERTEX_API_KEY` et `VERTEX_PROJECT`, ou `OPENAI_API_KEY`) est à fournir, comme
secret, à l'exécution ; `docker compose` la lit dans `.env`.

```bash
docker compose up --build   # http://localhost:7860
docker compose down
```

Sans clé, l'interface s'affiche mais `/api/chat` renvoie 503 (« Serveur non configuré »).

En mode démo :

- seuls le chat, la configuration et la lecture des résultats d'évaluation répondent ;
  Gmail, Google Drive, Notion, YouTube, Copilot, MCP et le lancement d'une évaluation
  renvoient 403 ; une demande de vidéo dans le chat est traitée comme une question
  ordinaire (pas de recherche YouTube côté serveur) ;
- chaque adresse IP a un quota de questions par jour (`DEMO_DAILY_QUOTA`) ; au-delà,
  `/api/chat` renvoie 429 avec un message lisible dans l'interface ;
- une question coûte au plus deux appels au LLM (reformulation et réponse) : re-ranking
  et compression désactivés, 10 sources au maximum ;
- l'historique de conversation n'est pas partagé entre visiteurs.

Hébergement :

- **Hugging Face Spaces** (SDK Docker) ou **Render** (service web Docker) : pousser le
  dépôt, déclarer la clé LLM en secret. L'image écoute sur `$PORT` (7860 par défaut).
  Sur Hugging Face, le `README.md` du Space doit commencer par l'en-tête YAML
  `sdk: docker` et `app_port: 7860`.
- **Frontend hébergé à part** (optionnel, si l'API est hébergée ailleurs) : build
  `npm run build` (et non `build:demo`, que `frontend/vercel.json` impose sur Vercel)
  avec `VITE_API_BASE=https://<api>/api` ; côté API, `CORS_ORIGIN=https://<frontend>`.

## Depannage

| Erreur | Solution |
|--------|----------|
| "Aucune cle LLM configuree" | Renseigner `VERTEX_API_KEY` + `VERTEX_PROJECT`, ou `OPENAI_API_KEY`, dans `.env` |
| "Collection expecting embedding with dimension ..." | Index construit avec l'autre fournisseur : `python -m scripts.index -f` |
| "Base vectorielle introuvable" | Lancer `python -m scripts.index` |
| "SDK Copilot non installe" | Optionnel : `pip install github-copilot-sdk` |
| Performance lente | Reduire `nb_sources`, desactiver rerank/compress |

## Projet voisin : RAG-M1

`RAG-M1` (dépôt `yanimohellebi26/RAG-M1`, privé à ce jour) vise le même usage — interroger
et réviser les cours du Master 1 — avec une autre architecture : un orchestrateur route
chaque requête vers des agents spécialisés (RAG, notes, exercices, mémoire, web,
recherche). Les deux dépôts restent séparés, leurs piles techniques n'ayant presque rien
en commun :

| | RAG Master 1 (ce dépôt) | RAG-M1 |
|---|---|---|
| Orchestration | pipeline RAG unique (LangChain) | orchestrateur et agents spécialisés (LlamaIndex) |
| Embeddings | `gemini-embedding-001` (Vertex AI) ou OpenAI `text-embedding-3-small` | modèles Hugging Face (sentence-transformers) |
| Base vectorielle | ChromaDB (fichiers locaux) | Qdrant (Docker) |
| Recherche | reformulation, hybride BM25 + MMR, re-ranking LLM en option | re-ranking BGE-M3 (FlagEmbedding) |
| Interface | API Flask (SSE) + interface React | CLI (Typer) et API FastAPI |
| Évaluation | 13 questions, métriques ci-dessus | pas de module d'évaluation |

Ce dépôt est la version avec interface web et évaluation chiffrée.

## Documentation

- `docs/DESCRIPTION.md` -- Description detaillee du projet et du pipeline
- `docs/MCP_INTEGRATION.md` -- Roadmap des integrations MCP et vision globale
- `docs/USAGE_GUIDE.md` -- Guide d'utilisation

## Licence

Code sous licence MIT, voir [LICENSE](LICENSE). Le dépôt ne contient aucun support de
cours : les fiches de `examples/corpus/` ont été rédigées pour la démonstration.
