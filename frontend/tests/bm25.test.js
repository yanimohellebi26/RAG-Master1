/**
 * Les deux recherches de la démo classent les passages comme Python.
 *
 * Références : "checks" de corpus.json (scripts/export_demo.py) pour BM25,
 * semantic_checks.json (evaluation/demo_search.py) pour les vecteurs.
 */

import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

import { bm25Search, foldAccents, prepareIndex, tokenize } from '../src/demo/bm25.js'
import { prepareVectors, semanticSearch } from '../src/demo/semantic.js'

const file = name => readFileSync(new URL(name, import.meta.url))
const raw = JSON.parse(file('../src/demo/data/corpus.json'))
const index = prepareIndex(raw)

test('le texte est replié sans accents et tokenisé comme en Python', () => {
  assert.equal(foldAccents('Complexité déjà œuvre ç'), 'Complexite deja œuvre c')
  assert.deepEqual(
    tokenize('Quelle est la complexité du tri fusion ?', index.stopWordSet),
    ['quelle', 'complexite', 'tri', 'fusion'],
  )
})

for (const check of raw.checks) {
  test(`BM25, classement identique à Python : ${check.query}`, () => {
    const results = bm25Search(index, check.query, { k: 20 })
    assert.deepEqual(results.map(r => r.index), check.ranking.map(([i]) => i))
    results.forEach((r, i) => assert.ok(Math.abs(r.score - check.ranking[i][1]) < 1e-9))
  })
}

test('BM25 : filtre par matière et nombre de passages', () => {
  const results = bm25Search(index, 'complexité unification arbre', { k: 4, subjects: ['Logique & Prolog'] })
  assert.equal(results.length, 4)
  for (const r of results) assert.equal(index.chunks[r.index].matiere, 'Logique & Prolog')
})

const { dimensions, count } = JSON.parse(file('../src/demo/data/embeddings.json'))
const vectors = prepareVectors(file('../src/demo/data/embeddings.bin'), dimensions)

test('un vecteur par passage', () => {
  assert.equal(vectors.count, count)
  assert.equal(count, raw.chunks.length)
})

for (const { id, query_float32: encoded, ranking } of JSON.parse(file('semantic_checks.json'))) {
  test(`sémantique, classement identique à Python : ${id}`, () => {
    const bytes = Buffer.from(encoded, 'base64')
    const query = Array.from({ length: dimensions }, (_, i) => bytes.readFloatLE(4 * i))
    assert.deepEqual(semanticSearch(vectors, query, { k: 10 }).map(r => r.index), ranking)
  })
}

test('sémantique : filtre, et refus d’un vecteur de mauvaise taille', () => {
  const query = Array.from({ length: dimensions }, (_, i) => vectors.values[i])
  assert.equal(semanticSearch(vectors, query, { k: 1 })[0].index, 0)
  assert.ok(semanticSearch(vectors, query, { keep: i => i > 100 }).every(r => r.index > 100))
  assert.throws(() => semanticSearch(vectors, [1, 2]))
})
