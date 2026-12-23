/**
 * Repères de citation : [2.5] désigne la 5e phrase du 2e passage fourni.
 *
 * Le modèle ne recopie pas le texte cité, il donne le numéro d'une phrase que
 * le serveur a numérotée. Un repère pointe donc toujours vers un extrait exact,
 * et un numéro inventé se reconnaît : il est retiré.
 */

const MIN_SENTENCE = 25
// Fin de phrase (avec guillemet ou parenthèse fermante), ou fin de ligne.
const BOUNDARY = /[.!?…]+[»")\]]*\s+(?=[\p{Lu}«"(\d])|\n+/gu

/** Découpe *text* en phrases [{ start, end }], sans les espaces du bord. */
export function splitSentences(text) {
  const spans = []
  let start = 0
  const push = end => {
    const raw = text.slice(start, end)
    const left = start + (raw.length - raw.trimStart().length)
    const right = start + raw.trimEnd().length
    if (right > left) spans.push({ start: left, end: right })
    start = end
  }
  for (const m of text.matchAll(BOUNDARY)) {
    const end = m.index + m[0].length
    // « M. Dijkstra », « 1. Choisir » : trop court pour être une phrase.
    if (!m[0].includes('\n') && text.slice(start, end).trim().length < MIN_SENTENCE) continue
    push(end)
  }
  push(text.length)
  return spans
}

/** Le passage tel que le modèle le lit : chaque phrase précédée de son repère. */
export function numberSentences(text, passage) {
  return splitSentences(text)
    .map(({ start, end }, i) => `[${passage}.${i + 1}] ${text.slice(start, end)}`)
    .join('\n')
}

const ONE = String.raw`\d+\.\d+`
const GROUP = new RegExp(String.raw`\s*\[\s*(${ONE}(?:\s*(?:[,;–-]|et|à)\s*${ONE})*)\s*\]`, 'g')
const PART = new RegExp(String.raw`(${ONE})(?:\s*(?:[–-]|à)\s*(${ONE}))?`, 'g')

// Repères recopiés en bloc après la dernière phrase, déjà citée.
const RECAP = /(\[\d+\.\d+\][.!?])\s+(?:\[\d+\.\d+\]\s*)+$/

function expand(group) {
  const found = []
  for (const [, from, to] of group.matchAll(PART)) {
    const [passage, first] = from.split('.').map(Number)
    const [lastPassage, last] = to ? to.split('.').map(Number) : [passage, first]
    if (lastPassage !== passage || last < first || last - first > 5) {
      found.push([passage, first], [lastPassage, last])
    } else {
      for (let s = first; s <= last; s++) found.push([passage, s])
    }
  }
  return found
}

/**
 * Remet les repères sous la forme [p.s], un par phrase, et retire ceux qui ne
 * désignent aucune phrase. *counts* : nombre de phrases de chaque passage.
 */
export function cleanCitations(answer, counts) {
  const cited = []
  const text = answer.replace(GROUP, (_, group) => {
    const marks = new Set()
    for (const [p, s] of expand(group)) {
      if (s >= 1 && s <= (counts[p - 1] ?? 0)) marks.add(`${p}.${s}`)
    }
    cited.push(...marks)
    return marks.size ? ` ${[...marks].map(m => `[${m}]`).join('')}` : ''
  })
  return { text: text.trim().replace(RECAP, '$1'), cited: [...new Set(cited)] }
}

/** Repères d'un texte déjà nettoyé, dans l'ordre : [{ passage, sentence }]. */
export const MARK = /\[(\d+)\.(\d+)\]/g
