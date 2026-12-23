/**
 * Ce que l'interface affiche pour une question de la démo.
 *
 * { state, answer, notes, semantic, bm25, reason, search }
 * - state : 'redige' (réponse citée), 'absent' (le corpus ne répond pas),
 *   'repli' (pas de modèle : passages seuls), 'vide' (aucun passage) ;
 * - notes : passages de la marge, numérotés dans l'ordre des citations ;
 * - semantic, bm25 : les deux classements, avec le numéro de la note citée.
 */

import { tokenize } from './bm25.js'
import { MARK, splitSentences } from './citations.js'

const NOTES_WITHOUT_ANSWER = 3

function passage(index, position) {
  const { title, url, matiere, part, text } = index.chunks[position]
  return { position, title, url, matiere, part, text, sentences: splitSentences(text) }
}

function ranking(index, results, notes = []) {
  return results.map(({ index: position, score }, i) => ({
    position,
    rank: i + 1,
    score,
    title: index.chunks[position].title,
    part: index.chunks[position].part,
    matiere: index.chunks[position].matiere,
    note: notes.find(n => n.position === position)?.number ?? null,
  }))
}

/** Phrase du passage qui contient le plus de mots différents de la question. */
export function bestSentence(index, question, { text, sentences }) {
  const wanted = new Set(tokenize(question, index.stopWordSet))
  let best = { sentence: 1, found: -1 }
  sentences.forEach(({ start, end }, i) => {
    const words = tokenize(text.slice(start, end), index.stopWordSet)
    const found = new Set(words.filter(w => wanted.has(w))).size
    if (found > best.found) best = { sentence: i + 1, found }
  })
  return best.sentence
}

function uncitedNotes(index, question, positions) {
  return positions.slice(0, NOTES_WITHOUT_ANSWER).map((position, i) => {
    const p = passage(index, position)
    return { ...p, number: i + 1, cited: [bestSentence(index, question, p)] }
  })
}

export function failureOutcome(index, question, bm25, reason = 'panne') {
  const notes = uncitedNotes(index, question, bm25.map(r => r.index))
  return {
    state: notes.length ? 'repli' : 'vide',
    reason,
    notes,
    semantic: null,
    bm25: ranking(index, bm25, notes),
  }
}

export function serverOutcome(index, question, data) {
  const base = {
    search: data.search,
    model: data.model,
    semantic: data.semantic.length ? data.semantic : null,
  }
  const finish = (state, notes, extra = {}) => ({
    ...base,
    state,
    notes,
    ...extra,
    semantic: base.semantic && ranking(index, base.semantic, notes),
    bm25: ranking(index, data.bm25, notes),
  })

  if (!data.passages.length) return finish('vide', [])
  if (data.answer === null) {
    return finish('repli', uncitedNotes(index, question, data.passages), { reason: data.reason })
  }
  if (!data.in_corpus) return finish('absent', [], { answer: data.answer })

  // Une note par passage cité, dans l'ordre où la réponse les cite.
  const notes = []
  for (const [, p, s] of data.answer.matchAll(MARK)) {
    const position = data.passages[p - 1]
    let note = notes.find(n => n.position === position)
    if (!note) {
      note = { ...passage(index, position), number: notes.length + 1, source: Number(p), cited: [] }
      notes.push(note)
    }
    if (!note.cited.includes(Number(s))) note.cited.push(Number(s))
  }
  // Le repère [p.s] devient [numéro de la note.s] : c'est ce que lit l'interface.
  const answer = data.answer.replace(MARK, (_, p, s) => {
    const { number } = notes.find(n => n.source === Number(p))
    return `[${number}.${s}]`
  })
  return finish('redige', notes, { answer })
}
