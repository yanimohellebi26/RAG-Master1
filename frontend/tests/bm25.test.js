/**
 * Demo hors ligne : le portage JavaScript de BM25 (src/demo/bm25.js) doit
 * classer les passages exactement comme core.retrieval.BM25Index.
 *
 * Les classements de reference ("checks") sont calcules en Python par
 * scripts/export_demo.py et enregistres dans src/demo/data/index.json.
 *
 * Lancement : npm test (node --test, sans dependance).
 */

import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

import { bm25Search, extractAnswer, foldAccents, prepareIndex, tokenize } from '../src/demo/bm25.js'

const raw = JSON.parse(
  readFileSync(new URL('../src/demo/data/index.json', import.meta.url), 'utf-8'),
)
const index = prepareIndex(raw)

test('le texte est replie sans accents et tokenise comme en Python', () => {
  assert.equal(foldAccents('Complexité déjà œuvre ç'), 'Complexite deja œuvre c')
  assert.deepEqual(
    tokenize("Quelle est la complexité du tri fusion ?", index.stopWordSet),
    ['quelle', 'complexite', 'tri', 'fusion'],
  )
})

for (const check of raw.checks) {
  test(`classement identique a Python : ${check.query}`, () => {
    const results = bm25Search(index, check.query, { k: raw.chunks.length })
    assert.deepEqual(
      results.map(r => r.index),
      check.ranking.map(([i]) => i),
    )
    results.forEach((r, pos) => {
      assert.ok(Math.abs(r.score - check.ranking[pos][1]) < 1e-9)
    })
  })
}

test('le filtre par matiere ne garde que les passages de la matiere', () => {
  const results = bm25Search(index, 'complexite tri unification', {
    k: 20,
    subjects: ['Logique & Prolog'],
  })
  assert.ok(results.length > 0)
  for (const r of results) {
    assert.equal(raw.chunks[r.index].matiere, 'Logique & Prolog')
  }
})

test('k limite le nombre de passages', () => {
  assert.equal(bm25Search(index, 'tri', { k: 2 }).length, 2)
})

test('la reponse extractive reprend les meilleurs passages, mots de la question reperes', () => {
  const query = 'Quelle est la complexité du tri fusion ?'
  const results = bm25Search(index, query, { k: 10 })
  const excerpts = extractAnswer(index, query, results)

  assert.equal(excerpts.length, 3)
  assert.deepEqual(excerpts.map(e => e.score), results.slice(0, 3).map(r => r.score))
  assert.equal(excerpts[0].filename, 'cours_tris.txt')

  for (const [pos, ex] of excerpts.entries()) {
    // Le texte du passage est restitue tel quel, aux retours a la ligne pres
    // (sauf un titre de section coupe en fin de passage).
    const restored = ex.blocks.map(b => b.parts.map(p => p.text).join('')).join(' ')
    const original = raw.chunks[results[pos].index].text
    assert.ok(original.replace(/\s+/g, ' ').trim().startsWith(restored.replace(/\s+/g, ' ')))
    assert.ok(restored.length > 0.8 * original.trim().length)
    assert.ok(!ex.blocks.at(-1).heading)
    // Seuls des mots de la question sont reperes.
    for (const b of ex.blocks) {
      for (const p of b.parts.filter(part => part.match)) {
        assert.ok(['complexite', 'tri', 'fusion'].includes(foldAccents(p.text).toLowerCase()), p.text)
      }
    }
  }

  const first = excerpts[0]
  assert.ok(first.truncatedStart, 'le passage commence au milieu d\'une phrase')
  assert.ok(first.blocks.some(b => b.parts.some(p => p.match && p.text === 'Complexite')))
  assert.ok(first.blocks.some(b => b.heading && b.parts.map(p => p.text).join('') === 'Tri rapide (quicksort)'))
})

test('une question hors corpus ne renvoie rien', () => {
  const query = 'recette de cuisine'
  const results = bm25Search(index, query, { k: 10 })
  assert.equal(results.length, 0)
  assert.deepEqual(extractAnswer(index, query, results), [])
})
