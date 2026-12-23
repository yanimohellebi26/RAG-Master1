/**
 * Recherche sémantique de la démo : cosinus entre la question et les 339
 * passages, dont les vecteurs (768 entiers sur 8 bits) tiennent en mémoire.
 * Même classement que evaluation/demo_search.py (tests/semantic.test.js).
 */

export function prepareVectors(bytes, dimensions) {
  const values = new Int8Array(bytes.buffer, bytes.byteOffset, bytes.byteLength)
  const count = values.length / dimensions
  const norms = new Float64Array(count)
  for (let i = 0; i < count; i++) {
    let sum = 0
    for (let d = i * dimensions; d < (i + 1) * dimensions; d++) sum += values[d] * values[d]
    norms[i] = Math.sqrt(sum)
  }
  return { values, dimensions, count, norms }
}

/** [{ index, score }] par cosinus décroissant ; *keep* filtre les passages. */
export function semanticSearch(vectors, query, { k = 10, keep = () => true } = {}) {
  const { values, dimensions, count, norms } = vectors
  if (query.length !== dimensions) throw new Error(`vecteur de ${query.length} dimensions`)
  const queryNorm = Math.sqrt(query.reduce((sum, x) => sum + x * x, 0)) || 1
  const results = []
  for (let i = 0; i < count; i++) {
    if (!keep(i)) continue
    let dot = 0
    for (let d = 0; d < dimensions; d++) dot += values[i * dimensions + d] * query[d]
    results.push({ index: i, score: dot / (norms[i] * queryNorm) })
  }
  return results.sort((x, y) => y.score - x.score).slice(0, k)
}
