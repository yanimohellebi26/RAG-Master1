# Interface de RAG Master 1

React et Vite. Deux versions sortent du même code :

- `npm run dev` ou `npm run build` : l'application complète, qui appelle l'API Flask sur le port 5000.
- `npm run build:demo` puis `npm run preview:demo` : la démo publique, sans Flask. Elle appelle
  `api/answer.js`, que Vercel exécute en ligne et que Vite sert en local avec la clé du `.env` de la
  racine, côté serveur.

| Dossier | Contenu |
|---|---|
| `src/app/components/chat/` | page de cahier : question, réponse, notes de marge, classements |
| `src/pages/` | Évaluation, YouTube, Google Drive, Gmail |
| `src/demo/` | recherches, citations et données exportées par `scripts/export_demo.py` |
| `api/` | fonction Vercel de la démo et ses limites |
| `tests/` | `npm test` (node --test) |

Le reste est dans le [README du dépôt](../README.md).
