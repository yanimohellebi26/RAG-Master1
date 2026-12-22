# Corpus public de l'évaluation

Articles de Wikipédia en français, un sous-dossier par matière. Source : jeu de données
[`wikimedia/wikipedia`](https://huggingface.co/datasets/wikimedia/wikipedia), version
`20231101.fr`.

- **Licence** : [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.fr), et non
  la licence MIT du code. Les auteurs de chaque article sont listés dans son historique ;
  l'adresse de l'article est dans `SOURCES.json`.
- **Modification** : les sections finales (notes, bibliographie, liens) sont retirées. Le jeu
  de données avait déjà perdu les formules et certains modèles de mise en page.
- **Vérifier ou reconstruire** : `python -m scripts.fetch_eval_corpus --check`, ou sans option
  pour télécharger de nouveau.
- Les extraits cités dans `evaluation/questions/` et `evaluation/results/` viennent de ces
  articles et suivent la même licence.
