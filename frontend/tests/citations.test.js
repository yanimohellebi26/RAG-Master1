/** Citations : du repère écrit par le modèle au passage surligné dans la marge. */

import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

import { annotate } from '../src/demo/annotate.js'
import { bm25Search, prepareIndex } from '../src/demo/bm25.js'
import { cleanCitations, numberSentences, splitSentences } from '../src/demo/citations.js'
import { failureOutcome, serverOutcome } from '../src/demo/outcome.js'

const index = prepareIndex(JSON.parse(
  readFileSync(new URL('../src/demo/data/corpus.json', import.meta.url), 'utf-8'),
))

const TEXT = "Le tri fusion est stable. Il a été décrit par M. von Neumann en 1945, d'après Knuth.\nIntuition\nOn fusionne deux listes triées."

test('découpage en phrases, sans couper après une abréviation', () => {
  assert.deepEqual(splitSentences(TEXT).map(({ start, end }) => TEXT.slice(start, end)), [
    'Le tri fusion est stable.',
    "Il a été décrit par M. von Neumann en 1945, d'après Knuth.",
    'Intuition',
    'On fusionne deux listes triées.',
  ])
  assert.match(numberSentences(TEXT, 3), /^\[3\.1\] Le tri fusion/)
})

test('le découpage garde tout le texte de chaque passage', () => {
  for (const { text } of index.chunks) {
    const kept = splitSentences(text).map(({ start, end }) => text.slice(start, end)).join('')
    assert.equal(kept.replace(/\s+/g, ''), text.replace(/\s+/g, ''))
  }
})

test('repères : groupes et intervalles développés, numéros inventés retirés', () => {
  assert.deepEqual(cleanCitations('Stable [1.1, 1.2]. En O(n) [2.1-2.3] [9.9].', [4, 3]), {
    text: 'Stable [1.1][1.2]. En O(n) [2.1][2.2][2.3].',
    cited: ['1.1', '1.2', '2.1', '2.2', '2.3'],
  })
  assert.equal(cleanCitations('Stable [1.1]. Vite [1.2]. [1.1] [1.2]', [4]).text, 'Stable [1.1]. Vite [1.2].')
  assert.deepEqual(cleanCitations('Un tableau [3] et a[0].', [4]).cited, [])
})

test('chaque phrase de la réponse est reliée à ses passages', () => {
  const { html, groups } = annotate(
    '<p>Il est <strong>stable</strong> [1.2][2.1]. Il fusionne [1.4].</p><p>Sans preuve.</p>',
  )
  assert.deepEqual(groups, [
    [{ note: 1, sentence: 2 }, { note: 2, sentence: 1 }],
    [{ note: 1, sentence: 4 }],
  ])
  assert.match(html, /<strong><span class="phrase" data-group="0">stable<\/span><\/strong>/)
  assert.match(html, /<span class="phrase" data-group="1">Il fusionne<\/span>/)
  assert.match(html, /data-note="2" data-sentences="1"/)
  assert.match(html, /<p>Sans preuve\.<\/p>/)
  assert.doesNotMatch(html, /\[\d/)
})

test('réponse du serveur : notes numérotées dans l’ordre des citations', () => {
  const outcome = serverOutcome(index, 'q', {
    answer: 'A [3.2]. B [1.1][3.4].', in_corpus: true, search: 'semantic', model: 'm',
    passages: [10, 20, 30, 40, 50],
    semantic: [{ index: 10, score: 0.8 }, { index: 30, score: 0.7 }],
    bm25: [{ index: 5, score: 3 }],
  })
  assert.equal(outcome.state, 'redige')
  assert.equal(outcome.answer, 'A [1.2]. B [2.1][1.4].')
  assert.deepEqual(outcome.notes.map(n => [n.number, n.position, n.cited]), [[1, 30, [2, 4]], [2, 10, [1]]])
  assert.deepEqual(outcome.semantic.map(r => r.note), [2, 1])
  assert.equal(outcome.bm25[0].note, null)
})

test('hors corpus, modèle muet, quota et aucun passage ont chacun leur état', () => {
  const data = { search: 'semantic', model: 'm', passages: [1, 2], semantic: [{ index: 1, score: 1 }], bm25: [] }
  assert.equal(serverOutcome(index, 'q', { ...data, answer: 'Autre sujet.', in_corpus: false }).state, 'absent')
  const silent = serverOutcome(index, 'q', { ...data, answer: null, reason: 'modele' })
  assert.deepEqual([silent.state, silent.reason, silent.notes.length], ['repli', 'modele', 2])

  const question = 'Quelle est la complexité du tri fusion ?'
  const found = bm25Search(index, question)
  const quota = failureOutcome(index, question, found, 'heure')
  assert.deepEqual([quota.state, quota.reason, quota.notes.length], ['repli', 'heure', 3])
  const [first] = quota.notes
  const { start, end } = first.sentences[first.cited[0] - 1]
  assert.match(first.text.slice(start, end), /tri|fusion|complexité/i)
  assert.equal(failureOutcome(index, 'xyzzy', bm25Search(index, 'xyzzy')).state, 'vide')
})
