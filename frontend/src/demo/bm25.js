/**
 * Recherche BM25 de la demo, dans le navigateur et dans api/answer.js.
 *
 * Portage de core.retrieval.BM25Index (tokenisation, statistiques et score).
 * scripts/export_demo.py ecrit les passages et des classements de reference
 * calcules en Python ; tests/bm25.test.js verifie qu'ils sont identiques.
 *
 * Module sans dependance a Vite : il est importe tel quel par les tests Node.
 */

const TOKEN_RE = /[a-zàâäéèêëïîôùûüÿçœæ0-9]+/g

/** Retire les diacritiques, comme fold_accents() dans scripts/export_demo.py. */
export function foldAccents(text) {
  return text.normalize('NFD').replace(/[̀-ͯ]/g, '')
}

/** Equivalent de core.retrieval._tokenize applique au texte sans accents. */
export function tokenize(text, stopWords) {
  const tokens = foldAccents(text).toLowerCase().match(TOKEN_RE) || []
  return tokens.filter(t => !stopWords.has(t) && t.length > 1)
}

/**
 * Prepare le corpus exporte : frequences par passage, idf et longueur moyenne.
 * Chaque passage recoit aussi son article (titre, adresse, matiere).
 */
export function prepareIndex(raw) {
  const stopWordSet = new Set(raw.stop_words)
  const documentFrequency = new Map()
  const partsSeen = new Map()
  let total = 0
  const chunks = raw.chunks.map(({ article, text }) => {
    const tokens = tokenize(text, stopWordSet)
    const tf = new Map()
    for (const t of tokens) tf.set(t, (tf.get(t) || 0) + 1)
    for (const t of tf.keys()) documentFrequency.set(t, (documentFrequency.get(t) || 0) + 1)
    total += tokens.length
    // Un article long est découpé : « partie 2 » distingue ses passages.
    const part = (partsSeen.get(article) || 0) + 1
    partsSeen.set(article, part)
    return { ...raw.articles[article], part, text, tf, length: tokens.length }
  })
  const n = chunks.length
  const idf = new Map()
  for (const [t, df] of documentFrequency) idf.set(t, Math.log((n - df + 0.5) / (df + 0.5) + 1))
  return { k1: raw.k1, b: raw.b, stopWordSet, chunks, idf, avgdl: n ? total / n : 1 }
}

/**
 * Classement BM25 de tous les passages pour *query*.
 * Renvoie [{ index, score }] par score decroissant, scores nuls exclus,
 * en ne gardant que les passages dont la matiere est dans *subjects*
 * (tous si la liste est vide).
 */
export function bm25Search(index, query, { k = 10, subjects = [] } = {}) {
  const queryTokens = tokenize(query, index.stopWordSet)
  const { k1, b, avgdl, idf } = index

  const scored = index.chunks.map((chunk, i) => {
    let score = 0
    for (const qt of queryTokens) {
      const tf = chunk.tf.get(qt)
      if (!tf) continue
      const numerator = tf * (k1 + 1)
      const denominator = tf + k1 * (1 - b + b * chunk.length / avgdl)
      score += (idf.get(qt) ?? 0) * numerator / denominator
    }
    return { index: i, score }
  })

  // Tri stable, comme sorted(..., reverse=True) en Python.
  scored.sort((x, y) => y.score - x.score)
  const allowed = subjects.length ? new Set(subjects) : null
  return scored
    .filter(r => r.score > 0)
    .filter(r => !allowed || allowed.has(index.chunks[r.index].matiere))
    .slice(0, k)
}
