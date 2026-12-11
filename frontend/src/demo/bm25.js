/**
 * Recherche BM25 et reponse extractive pour la demo hors ligne.
 *
 * Portage de core.retrieval (tokenisation et score BM25) : les statistiques
 * de l'index (idf, frequences, longueurs) sont calculees en Python par
 * scripts/export_demo.py ; ici on ne fait que tokeniser la question et
 * sommer les scores. tests/bm25.test.js verifie que les classements sont
 * identiques a ceux de core.retrieval.BM25Index.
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

/** Prepare l'index JSON (ensemble de mots vides). */
export function prepareIndex(raw) {
  return { ...raw, stopWordSet: new Set(raw.stop_words) }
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
      const tf = chunk.tf[qt]
      if (!tf) continue
      const numerator = tf * (k1 + 1)
      const denominator = tf + k1 * (1 - b + b * chunk.length / avgdl)
      score += (idf[qt] ?? 0) * numerator / denominator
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

// Titre de section dans les fiches : ligne courte, majuscule initiale, sans
// ponctuation finale, apres une ligne qui termine une phrase.
const HEADING_RE = /^[A-ZÀ-Ý][^.!?]{0,78}[^.!?:,;]$/
const SENTENCE_END_RE = /[.!?)]$/
const WORD_RE = /[\p{L}\p{N}]+/gu

/** Decoupe *text* en segments { text, match } : match = mot de la question. */
function highlight(text, queryTokens, stopWords) {
  const parts = []
  let last = 0
  for (const m of text.matchAll(WORD_RE)) {
    const tokens = tokenize(m[0], stopWords)
    if (tokens.length === 1 && queryTokens.has(tokens[0])) {
      if (m.index > last) parts.push({ text: text.slice(last, m.index), match: false })
      parts.push({ text: m[0], match: true })
      last = m.index + m[0].length
    }
  }
  if (last < text.length) parts.push({ text: text.slice(last), match: false })
  return parts
}

/**
 * Met en forme un passage : les lignes coupees a ~95 caracteres sont
 * recollees en paragraphes, les titres de section isoles.
 * Renvoie [{ heading: bool, text }].
 */
function passageBlocks(text) {
  const blocks = []
  let buffer = []
  let previousEnded = true
  const flush = () => {
    if (buffer.length) blocks.push({ heading: false, text: buffer.join(' ') })
    buffer = []
  }
  for (const raw of text.split('\n')) {
    const line = raw.trim()
    if (!line) {
      flush()
      previousEnded = true
      continue
    }
    if (previousEnded && HEADING_RE.test(line)) {
      flush()
      blocks.push({ heading: true, text: line })
    } else {
      buffer.push(line)
    }
    previousEnded = SENTENCE_END_RE.test(line) || HEADING_RE.test(line)
  }
  flush()
  return blocks
}

/**
 * Reponse extractive : les *maxPassages* passages les mieux classes, mis en
 * forme, avec les mots de la question reperes. truncatedStart / truncatedEnd
 * signalent un passage qui commence ou finit au milieu d'une phrase
 * (decoupage en passages de taille fixe).
 */
export function extractAnswer(index, query, results, { maxPassages = 3 } = {}) {
  const queryTokens = new Set(tokenize(query, index.stopWordSet))
  return results.slice(0, maxPassages).map(({ index: i, score }) => {
    const chunk = index.chunks[i]
    const text = chunk.text.trim()
    const blocks = passageBlocks(text)
    // Un titre en fin de passage annonce une section coupee : on l'omet.
    while (blocks.length > 1 && blocks[blocks.length - 1].heading) {
      blocks.pop()
    }
    return {
      matiere: chunk.matiere,
      doc_type: chunk.doc_type,
      filename: chunk.filename,
      score,
      truncatedStart: /^[a-zà-ÿ]/.test(text),
      truncatedEnd: !SENTENCE_END_RE.test(blocks[blocks.length - 1].text),
      blocks: blocks.map(block => ({
        heading: block.heading,
        parts: highlight(block.text, queryTokens, index.stopWordSet),
      })),
    }
  })
}
