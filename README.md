# RAG Master 1 — Assistant Pédagogique IA

[![CI](https://github.com/yanimohellebi26/RAG-Master1/actions/workflows/ci.yml/badge.svg)](https://github.com/yanimohellebi26/RAG-Master1/actions/workflows/ci.yml)

> **In English.** An assistant that answers questions about Master 1 computer science courses and cites the passage behind each sentence. It combines keyword (BM25) and semantic search, and comes with a public benchmark of 80 questions. Retrieval raises the completeness of answers from 88.7% to 100%, but hybrid search does not beat semantic search alone. The course files are not published, so the online demo runs on 82 Wikipedia articles instead. [Ask it a question in English](https://rag-master1.vercel.app/?lang=en): the answer comes in English and cites the French passages.

**Démo : [rag-master1.vercel.app](https://rag-master1.vercel.app)**. Posez une question sur 82 articles
de Wikipédia : Gemini 3.5 Flash-Lite rédige la réponse, et chaque phrase renvoie à la phrase du
passage qui la prouve. La page montre aussi où chaque recherche, par le sens et par les mots, avait
classé ce passage (détails dans « [Démo et déploiement](#démo-et-déploiement) »).

Assistant conversationnel basé sur **RAG (Retrieval-Augmented Generation)** pour répondre aux questions sur les cours du **Master 1 Informatique** — Université de Bourgogne.

![Une réponse sur une page de cahier ; dans la marge, le passage cité est surligné et relié à la phrase](docs/screenshots/chat.png)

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

### Connecteurs
- **YouTube** — transcription, résumé et indexation de cours vidéo
- **Notion, Google Drive** — import et indexation de documents
- **Gmail** — lecture, résumé, classement et rédaction de mails

Notion, Google Drive et Gmail demandent vos identifiants.

### Serveur MCP
`mcp_server.py`, écrit avec le SDK officiel, expose la recherche de cours (`search_courses`,
`list_subjects`) aux clients MCP. Voir [docs/MCP.md](docs/MCP.md).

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
   ChromaDB               Connecteurs
  (Vector Store)      (YouTube, Gmail, ...)
```

## Prerequis

- Python 3.11+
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

L'application complète n'a pas d'authentification : elle écoute sur `127.0.0.1` et son API refuse les
requêtes envoyées par la page d'un autre site. `FLASK_HOST` permet de l'ouvrir à un réseau de
confiance ; `CORS_ORIGIN` doit alors contenir l'adresse tapée dans le navigateur.

`requirements.txt` fige toutes les versions, celles que la CI et l'image Docker installent. Les
dépendances directes sont dans `requirements.in`, avec la commande qui régénère le fichier.

## Structure du projet

```
core/                  # Modules principaux
├── config.py          # Configuration centralisee
├── indexer.py         # Indexation documents -> ChromaDB
├── retrieval.py       # Pipeline RAG ameliore
├── corpus.py          # Passages d'un dossier, sans base vectorielle ni cle
├── llm.py             # Choix du fournisseur (Vertex AI ou OpenAI)
├── validators.py      # Validation des entrees
└── exceptions.py      # Exceptions personnalisees
api/                   # Endpoints Flask (blueprints)
evaluation/            # Systeme d'evaluation automatique
├── evaluator.py       # Metriques et evaluation sur vos cours
├── benchmark.py       # Banc d'essai reproductible (corpus public)
├── corpus/            # 82 articles de Wikipedia (CC BY-SA)
├── questions/         # 80 questions, avec passage source
└── results/           # Reponses, notes brutes et mesures de la demo
tools/                 # Integrations externes
├── copilot.py         # GitHub Copilot SDK
connectors/            # Connecteurs YouTube, Notion, Google Drive, Gmail
mcp_server.py          # Serveur MCP (SDK officiel) : recherche de cours
tests/                 # Tests unitaires et integration
frontend/              # Interface React (Vite)
├── src/demo/          # Démo en ligne : recherches, citations, données exportées
├── api/answer.js      # Démo en ligne : fonction Vercel (recherche par le sens, réponse)
scripts/               # Scripts utilitaires (index, evaluate, verify, export_demo)
examples/corpus/       # Corpus d'exemple (3 fiches) pour essayer l'application
docs/                  # Documentation du projet
config.yaml            # Configuration indexation et connecteurs
web_app.py             # Serveur Flask
```

## Tests

```bash
python -m pytest -q
```

Sans clé, la suite tourne entièrement hors ligne (101 tests) : BM25, indexation, un parcours
de bout en bout du corpus d'exemple à `POST /api/chat` avec des modèles factices, pannes en cours
de réponse, origine des requêtes, mode démo,
export de la démo,
notation de l'évaluation, connecteurs, serveur MCP appelé par le client du SDK officiel, et
accord entre les tableaux de ce README et les résultats bruts. Les 13 tests qui appellent un LLM
sont alors sautés ; ils s'exécutent si `.env` contient une clé.

```bash
# Un groupe de tests précis
python -m pytest tests/test_rag.py::TestRetrieval -v

# Frontend : recherches, citations, fonction de réponse, page Évaluation (40 tests, node --test)
cd frontend && npm test
```

## Évaluation

### Banc d'essai public

Quatre façons de répondre aux mêmes 80 questions, sur un corpus que chacun peut réutiliser :
82 articles de Wikipédia en français couvrant les 10 matières (version figée,
[CC BY-SA](evaluation/corpus/README.md)). 60 questions ont leur réponse dans le corpus, avec le
passage exact annoté ; 20 n'y ont pas de réponse, et servent à voir si l'assistant prévient.

**À retenir :**

- **La recherche hybride ne gagne pas.** Elle fait mieux que BM25, mais place le bon passage
  moins haut que la recherche sémantique seule. BM25 pénalise la fusion sur ces questions, qui
  reformulent le cours au lieu d'en reprendre les mots.
- **Pour la réponse finale, hybride et sémantique font jeu égal** : avec 10 passages, le bon est
  presque toujours fourni au modèle.
- **Le modèle seul répond déjà bien.** Wikipédia fait très probablement partie de ses données
  d'entraînement ; l'écart serait sans doute plus grand sur des cours inédits.
- **L'assistant ne prévient pas toujours** quand le cours ne contient pas la réponse : 3 ou 4
  fois sur 20, il répond de mémoire sans le dire.

<!-- TABLEAUX:DEBUT -->
**Recherche** (60 questions avec passage annoté, embeddings `gemini-embedding-001`)

| Recherche | Rappel@1 | Rappel@3 | Rappel@5 | Rappel@10 | MRR@10 |
|---|---|---|---|---|---|
| BM25 seul | 48,3 % [35,0 ; 61,7] | 66,7 % [55,0 ; 78,3] | 75,0 % [63,3 ; 85,0] | 85,0 % [75,0 ; 93,3] | 0,596 [0,491 ; 0,698] |
| Sémantique seule (MMR) | 83,3 % [73,3 ; 91,7] | 98,3 % [95,0 ; 100,0] | 98,3 % [95,0 ; 100,0] | 98,3 % [95,0 ; 100,0] | 0,906 [0,847 ; 0,958] |
| Sémantique, similarité simple | 83,3 % [73,3 ; 91,7] | 95,0 % [88,3 ; 100,0] | 100,0 % [100,0 ; 100,0] | 100,0 % [100,0 ; 100,0] | 0,901 [0,843 ; 0,956] |
| Hybride (BM25 + MMR) | 66,7 % [55,0 ; 78,3] | 91,7 % [85,0 ; 98,3] | 96,7 % [91,7 ; 100,0] | 98,3 % [95,0 ; 100,0] | 0,792 [0,714 ; 0,867] |

**Réponses** (génération `gemini-3.5-flash`, juge `gemini-3.8-flash`, 10 passages)

| Variante | Complétude (n = 60) | Fidélité au contexte (n = 60) | Absence signalée (n = 20) |
|---|---|---|---|
| LLM sans recherche | 88,7 % [81,7 ; 94,8] | — | — |
| BM25 seul | 97,3 % [93,0 ; 100,0] | 95,2 % [92,2 ; 97,8] | 85,0 % [70,0 ; 100,0] |
| Sémantique seule (MMR) | 100,0 % [100,0 ; 100,0] | 97,8 % [95,7 ; 99,5] | 80,0 % [60,0 ; 95,0] |
| Hybride (BM25 + MMR) | 100,0 % [100,0 ; 100,0] | 98,8 % [97,3 ; 99,8] | 85,0 % [70,0 ; 100,0] |

**Écarts appariés** (mêmes questions, première variante moins seconde)

| Comparaison | Écart moyen | n | Intervalle hors de zéro |
|---|---|---|---|
| Rappel@10 : hybride − BM25 seul | +13,3 pts [+5,0 ; +23,3] | 60 | oui |
| MRR (× 100) : hybride − BM25 seul | +19,6 pts [+12,6 ; +26,8] | 60 | oui |
| Rappel@10 : hybride − Sémantique seule (MMR) | +0,0 pts [+0,0 ; +0,0] | 60 | non |
| MRR (× 100) : hybride − Sémantique seule (MMR) | -11,3 pts [-18,0 ; -4,9] | 60 | oui |
| Complétude : hybride − LLM sans recherche | +11,3 pts [+5,2 ; +18,3] | 60 | oui |
| Complétude : hybride − BM25 seul | +2,7 pts [+0,0 ; +7,0] | 60 | non |
| Complétude : hybride − Sémantique seule (MMR) | +0,0 pts [+0,0 ; +0,0] | 60 | non |

Entre crochets : intervalle de confiance à 95 % (bootstrap sur les questions, 10000 tirages).

**Recherches de la démo en ligne** (mêmes 60 questions, mêmes passages)

| Recherche | Rappel@1 | Rappel@3 | Rappel@5 | Rappel@10 | MRR@10 |
|---|---|---|---|---|---|
| BM25, accents retirés | 46,7 % [33,3 ; 60,0] | 65,0 % [53,3 ; 76,7] | 75,0 % [63,3 ; 85,0] | 85,0 % [75,0 ; 93,3] | 0,584 [0,480 ; 0,687] |
| Sémantique, 768 dimensions sur 8 bits | 85,0 % [75,0 ; 93,3] | 96,7 % [91,7 ; 100,0] | 100,0 % [100,0 ; 100,0] | 100,0 % [100,0 ; 100,0] | 0,911 [0,854 ; 0,963] |

**Réponses de la démo** (`gemini-3.5-flash-lite`, 5 passages, comptées sans juge) : 60 réponses sur 60 citent le passage annoté, avec 0 refus à tort ; l'absence est signalée pour 20 questions sur 20 sans réponse dans le corpus.

**Fidélité des réponses de la démo** (juge `gemini-3.8-flash`) : 100,0 % avec la consigne du banc d'essai (n = 60). Avec une consigne plus sévère, qui refuse toute information absente des 5 passages, 59 réponses sur 60 sont entièrement appuyées. Contrôle : 30 des mêmes réponses, jugées avec les passages d'une autre question, obtiennent 0,0 %.

**Durée et coût d'une question de la démo** (`gemini-3.5-flash-lite`, 80 questions posées une à une le 2026-12-25)

| Mesure | Médiane | Moyenne | 95e centile | Maximum |
|---|---|---|---|---|
| Durée | 1,03 s | 1,07 s | 1,48 s | 2,41 s |
| Jetons lus | 4181 | 4270 | 4963 | 5838 |
| Jetons écrits | 86 | 85 | 152 | 168 |
| Coût pour 1 000 questions | 1,45 $ | 1,49 $ | 1,88 $ | 1,99 $ |

**Instabilité du juge** (`gemini-3.8-flash`, 5 notations des mêmes réponses figées)

| Note | Réponses | Note variable | Écart-type moyen | Écart-type maximal | Plus grand écart | Moyenne, du passage le plus bas au plus haut |
|---|---|---|---|---|---|---|
| Complétude | 40 | 1 | 0,003 | 0,110 | 0,20 | 98,0 % à 98,5 % |
| Fidélité | 20 | 2 | 0,008 | 0,110 | 0,20 | 97,2 % à 98,2 % |

**Contrôle négatif** : 30 réponses à une autre question, soumises au même juge ; 30 ont reçu 0 en complétude (moyenne 0,0 %).
<!-- TABLEAUX:FIN -->

Les réponses de la démo ont servi à régler son prompt : la première version refusait à tort de
répondre à 7 des 60 questions, et la consigne a été reformulée une fois. Le 60 sur 60 est donc
mesuré sur les questions qui ont servi au réglage ; sur d'autres, il peut être plus bas. La
fidélité est mesurée sur ces mêmes réponses, avec un juge Gemini : la même réserve s'applique.

Durée et coût sont mesurés depuis un poste personnel, sans le trajet entre le visiteur et le serveur
ni le démarrage à froid de la fonction. Le coût est celui de la rédaction ; l'embedding de la question
n'est pas compté.

- **Rappel@k** : part des questions dont le passage annoté est dans les k premiers résultats.
  **MRR** : moyenne de 1 / rang de ce passage.
- **Complétude** : la réponse couvre-t-elle la réponse attendue ? **Fidélité** : s'appuie-t-elle
  sur les passages fournis ? **Absence signalée** : dit-elle que le cours ne contient pas
  l'information ? Les trois sont notées de 0 à 1 par un juge LLM.
- Reformulation de la question, re-ranking et compression sont coupés, pour ne comparer que la
  recherche. L'application, elle, reformule par défaut.

Reproduire :

```bash
python -m evaluation.benchmark report   # recalcule ces tableaux depuis les JSON, sans clé
python -m evaluation.benchmark all --fresh   # refait tout : index, réponses, notes (clé Vertex)
```

Un nouveau passage complet fait environ 1 100 appels et coûte à peu près 6,50 $ aux tarifs Vertex AI
de décembre 2026. Les réponses du modèle varient d'un passage à l'autre, donc les chiffres aussi.
Données brutes : `evaluation/results/` (écart-type du juge pour chaque réponse dans
`stability_by_answer.csv`).

### Limites

- **Juge de la même famille que le générateur** (Gemini tous les deux) : un biais commun reste
  possible. Aucune note n'a été vérifiée par un humain de façon systématique.
- **Questions et passages écrits par un agent IA**, puis contrôlés par script (le passage existe
  mot pour mot dans le corpus), pas par un enseignant.
- **Notes proches du maximum** : avec le bon passage, ces questions précises sont faciles. La
  complétude ne départage donc pas les recherches, et la stabilité du juge est mesurée surtout
  sur de bonnes réponses ; elle peut être moindre sur des réponses moyennes.
- **Un seul passage annoté par question** : un autre passage peut aussi contenir la réponse, ce
  qui sous-estime un peu le rappel. BM25 obtient ainsi 1 en complétude sur 6 des 9 questions dont
  il n'a pas retrouvé le passage, grâce à un autre passage ou à la mémoire du modèle.

### Évaluer vos propres cours

```bash
python -m scripts.evaluate     # ou bouton « Lancer l'évaluation » de la page Évaluation
```

Cette évaluation pose 13 questions générales, sur 9 des 10 matières (aucune sur SGBD Graphes),
à l'index de vos documents, avec les réglages de l'application. Sept métriques (poids dans
`core/constants.py`) : fidélité, pertinence et complétude notées par le juge, similarité avec la
réponse attendue, mots-clés dans la réponse et dans les documents, matière des documents. Un appel
au juge en échec ou une note illisible est une mesure manquante, comptée à part et exclue des
moyennes.

![Page Évaluation : intervalles à 95 % des variantes et tableaux du banc d'essai](docs/screenshots/evaluation.png)

La page Évaluation lit ces mêmes résultats, exportés par script ; un test compare ses nombres à
`evaluation/results/TABLEAUX.md`. Les scores antérieurs à décembre 2026 (`eval_results/`) ne sont pas
comparables : le corpus n'était pas publié et la notation coupait le contexte du juge.

## Configuration avancee

### Parametres RAG (`config.yaml`)

```yaml
chunk_size: 3000
chunk_overlap: 400
embedding_model: text-embedding-3-small
supported_extensions: [.pdf, .txt, .csv]
```

### Connecteurs (`config.yaml`)

```yaml
connectors:
  youtube-transcript:
    enabled: true
    default_language: fr
  google-drive:
    enabled: false
    credentials_path: ./credentials/gdrive_service_account.json
```

### Variables d'environnement

| Variable | Description | Requis | Defaut |
|----------|-------------|--------|--------|
| `VERTEX_API_KEY` | Clé Vertex AI (mode express) pour Gemini | Vertex ou OpenAI | - |
| `VERTEX_PROJECT` | Projet Google Cloud de la clé Vertex | avec `VERTEX_API_KEY` | - |
| `VERTEX_LOCATION` | Région Vertex AI | Non | `global` |
| `GEMINI_MODEL` | Modèle de chat Gemini | Non | `gemini-3.5-flash` |
| `JUDGE_MODEL` | Modèle qui note les réponses de l'évaluation | Non | `gemini-3.8-flash` (Vertex), `gpt-4o-mini` (OpenAI) |
| `OPENAI_API_KEY` | Cle API OpenAI | Vertex ou OpenAI | - |
| `LLM_PROVIDER` | `openai` ou `vertex` si les deux clés sont présentes | Non | `vertex` |
| `FLASK_SECRET_KEY` | Secret Flask sessions | Non | Auto-genere |
| `FLASK_ENV` | Environnement | Non | development |
| `FLASK_HOST` | Adresse d'écoute de `web_app.py` ; l'application n'a pas d'authentification | Non | `127.0.0.1` |
| `RAG_COURSES_DIR` | Dossier des documents à indexer | Non | `courses_dir` de `config.yaml` (`./Master1`) |
| `RAG_CHROMA_DIR` | Dossier de la base ChromaDB | Non | `chroma_dir` de `config.yaml` (`./chroma_db`) |
| `DEMO_MODE` | Mode démo public (voir « Démo et déploiement ») | Non | désactivé |
| `DEMO_DAILY_QUOTA` | Questions par adresse IP et par jour en mode démo | Non | 20 |
| `CORS_ORIGIN` | Origine autorisée si le frontend est servi ailleurs | Non | - |
| `VITE_API_BASE` | URL de l'API, au build du frontend hébergé à part | Non | `/api` |
| `VITE_DEMO_OFFLINE` | `1` : build de la démo publique (`npm run build:demo`) | Non | désactivé |

## Démo et déploiement

### Démo en ligne

La démo publique (Vercel) est l'interface React sans l'API Flask. Elle cherche dans les 339 passages
des 82 articles du banc d'essai.

- **Recherche par le sens** : la fonction Vercel `frontend/api/answer.js` calcule l'embedding de la
  question (`gemini-embedding-001`, 768 dimensions) et le compare aux vecteurs des passages,
  précalculés et arrondis à 8 bits (260 Ko, gardés en mémoire).
- **Recherche par les mots** : BM25, accents retirés, calculé dans le navigateur. `npm test` vérifie
  que les deux classements sont identiques à ceux de Python.
- **Réponse** : Gemini 3.5 Flash-Lite reçoit les 5 premiers passages par le sens, phrases numérotées,
  et note après chaque affirmation la phrase qui la prouve. Le serveur retire les numéros qui
  n'existent pas. Si le cours ne contient pas la réponse, le modèle le signale et la page l'affiche.
- **Limites** : 20 questions par heure et par adresse IP, 400 par jour. Les compteurs sont en mémoire,
  donc propres à chaque instance de la fonction : ce sont des ordres de grandeur.
- **Suivi** : chaque question laisse une ligne dans les journaux Vercel (durée, jetons et coût de la
  rédaction, sans la question ni l'adresse du visiteur), et la réponse de l'API donne ces mêmes
  mesures dans `usage`. La page Évaluation montre leur répartition sur les 80 questions.
- **Sans modèle** (limite atteinte, panne) : la page affiche les trois passages les mieux classés,
  avec la phrase la plus proche de la question surlignée. Si le serveur entier est injoignable, le
  classement par les mots suffit.
- **Absent de la démo** : historique de conversation envoyé au modèle, reformulation, fusion hybride,
  re-ranking, outils Copilot et connecteurs. Ils demandent l'installation ci-dessus ou l'image Docker
  ci-dessous.

Les textes viennent de Wikipédia, sous licence CC BY-SA 4.0 ; chaque passage renvoie à son article.

```bash
python -m evaluation.demo_search vectors   # vecteurs des passages (clé Vertex)
python -m evaluation.demo_search measure   # rappel des deux recherches (clé Vertex)
node --env-file=.env evaluation/demo_answers.mjs   # les 80 questions, sans juge (clé Vertex)
node --env-file=.env evaluation/demo_answers.mjs usage   # leur durée et leur coût (clé Vertex)
python -m evaluation.benchmark report      # tableaux de ce README
python -m scripts.export_demo              # corpus, exemples et résultats lus par l'interface
npm --prefix frontend run preview:demo     # essai local sur http://localhost:4173, après build:demo
npx vercel deploy --prod --yes             # depuis frontend/, vercel.json lance build:demo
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
  Gmail, Google Drive, Notion, YouTube, Copilot et le lancement d'une évaluation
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

[RAG-M1](https://github.com/yanimohellebi26/RAG-M1) vise le même usage (interroger et réviser les
cours du Master 1) avec une autre architecture : un orchestrateur confie chaque question à l'un de
six agents spécialisés. Les deux dépôts restent séparés, leurs piles techniques n'ayant presque
rien en commun :

| | RAG Master 1 (ce dépôt) | RAG-M1 |
|---|---|---|
| Orchestration | pipeline RAG unique (LangChain) | routeur LLM et six agents, sans LangChain |
| Embeddings | `gemini-embedding-001` (Vertex AI) ou OpenAI `text-embedding-3-small` | bge-m3 (sentence-transformers) |
| Base vectorielle | ChromaDB (fichiers locaux) | Qdrant |
| Recherche | reformulation, hybride BM25 + MMR, re-ranking LLM en option | re-ranking par cross-encoder (bge-reranker-v2-m3) |
| Interface | API Flask (SSE) + interface React | CLI (Typer) et API FastAPI |

## Documentation

- `docs/DESCRIPTION.md` -- Description detaillee du projet et du pipeline
- `docs/MCP.md` -- Serveur MCP : outils, configuration d'un client
- `docs/USAGE_GUIDE.md` -- Guide d'utilisation

## Licence

Code sous licence MIT, voir [LICENSE](LICENSE). Le dépôt ne contient aucun support de
cours : les fiches de `examples/corpus/` ont été rédigées pour la démonstration, et le corpus
d'évaluation vient de Wikipédia, sous licence CC BY-SA
(voir [evaluation/corpus/README.md](evaluation/corpus/README.md)).
