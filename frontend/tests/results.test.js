/** La page Évaluation affiche exactement les nombres de TABLEAUX.md. */

import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

import { ANSWER_COLUMNS, SEARCH_COLUMNS } from '../src/demo/results.js'

const read = name => readFileSync(new URL(name, import.meta.url), 'utf-8')
const benchmark = JSON.parse(read('../src/demo/data/benchmark.json'))
const tables = read('../../evaluation/results/TABLEAUX.md')
const row = (item, columns) =>
  `| ${item.label} | ${columns.map(([key, , format]) => format(item[key])).join(' | ')} |`

for (const [name, items, columns] of [
  ['recherche', benchmark.searches, SEARCH_COLUMNS],
  ['réponses', benchmark.answers, ANSWER_COLUMNS],
]) {
  test(`${name} : quatre lignes identiques à TABLEAUX.md`, () => {
    assert.equal(items.length, 4)
    for (const item of items) assert.ok(tables.includes(row(item, columns)), row(item, columns))
  })
}

test('le détail des questions redonne le rappel affiché', () => {
  const answerable = benchmark.questions.filter(q => q.answerable)
  assert.deepEqual([benchmark.questions.length, answerable.length], [80, 60])
  for (const id of ['bm25', 'semantique', 'hybride']) {
    const first = answerable.filter(q => q.ranks[id] === 1).length
    const { recall_1: recall } = benchmark.searches.find(s => s.id === id)
    assert.equal((100 * first / answerable.length).toFixed(1), recall.mean.toFixed(1))
  }
  assert.ok(answerable.every(q => q.passage && q.expected && q.url))
})
