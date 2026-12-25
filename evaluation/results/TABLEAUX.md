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
