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

**Instabilité du juge** (`gemini-3.8-flash`, 5 notations des mêmes réponses figées)

| Note | Réponses | Note variable | Écart-type moyen | Écart-type maximal | Plus grand écart | Moyenne, du passage le plus bas au plus haut |
|---|---|---|---|---|---|---|
| Complétude | 40 | 1 | 0,003 | 0,110 | 0,20 | 98,0 % à 98,5 % |
| Fidélité | 20 | 2 | 0,008 | 0,110 | 0,20 | 97,2 % à 98,2 % |
