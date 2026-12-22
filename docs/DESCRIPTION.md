# RAG Master 1 -- Description du projet

## Presentation

RAG Master 1 est un assistant pedagogique concu pour les etudiants du
Master 1 Informatique de l'Universite de Bourgogne. Il s'appuie sur le
paradigme **Retrieval-Augmented Generation (RAG)** : chaque reponse est
fondee sur les documents de cours reellement indexes, puis generee par un
modele de langage.

Le systeme combine deux moteurs complementaires :

- **Gemini 3.5 Flash (Vertex AI) ou OpenAI (gpt-4o-mini)** -- moteur principal des reponses,
  avec affichage des sources utilisees.
- **GitHub Copilot SDK** -- moteur secondaire pour la generation d'outils
  visuels de revision (quiz, tableaux, graphiques, concepts cles, flashcards,
  mind map).

## Pipeline

1. **Indexation** -- Les documents du dossier `Master1/` (PDF, TXT, CSV) sont
   decoupes en chunks puis vectorises dans ChromaDB (`gemini-embedding-001` ou
   `text-embedding-3-small` selon le fournisseur).
2. **Recherche** -- La question est d'abord reformulee par le LLM, puis les
   passages sont retrouves par recherche hybride : MMR (Maximal Marginal
   Relevance) sur les embeddings et BM25 sur les mots, fusionnes par Reciprocal
   Rank Fusion. Re-ranking et compression par LLM sont disponibles en option.
3. **Generation** -- Le LLM produit une reponse structuree en francais, en
   s'appuyant d'abord sur le contexte recupere. La consigne lui permet de completer
   avec des connaissances generales, a condition de le signaler.
4. **Outils visuels** -- L'etudiant peut, en un clic, generer du contenu
   complementaire (quiz interactif, tableau comparatif, graphique, etc.) via
   le SDK Copilot.

## Stack technique

| Composant            | Role                                |
|----------------------|-------------------------------------|
| React + Vite         | Interface web                       |
| Flask                | API (streaming SSE des reponses)    |
| LangChain            | Orchestration du pipeline RAG       |
| ChromaDB             | Base vectorielle                    |
| Vertex AI ou OpenAI  | Embeddings + LLM principal          |
| GitHub Copilot SDK   | Outils visuels complementaires      |

## Utilisation rapide

```bash
python -m scripts.index          # indexer les cours
python web_app.py                # lancer l'API Flask
cd frontend && npm run dev       # lancer l'interface React
```
