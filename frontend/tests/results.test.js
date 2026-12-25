/** La page Évaluation affiche exactement les nombres de TABLEAUX.md. */

import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

import { ANSWER_COLUMNS, SEARCH_COLUMNS, USAGE_COLUMNS, bins, usageRow } from '../src/demo/results.js'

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

test('durée et coût : lignes identiques à TABLEAUX.md, et médiane retrouvée question par question', () => {
  const rows = benchmark.usage.rows.map(usageRow)
  assert.equal(rows.length, 4)
  for (const item of rows) assert.ok(tables.includes(row(item, USAGE_COLUMNS)), row(item, USAGE_COLUMNS))
  const ms = benchmark.questions.map(q => q.demo.ms).sort((a, b) => a - b)
  assert.equal(((ms[39] + ms[40]) / 2000).toFixed(2), benchmark.usage.rows[0].median.toFixed(2))
})

test('tranches du graphique : aucune question perdue, les valeurs hors échelle dans la dernière', () => {
  const columns = bins([0, 0.1, 0.3, 0.95, 7], v => v, { step: 0.1, max: 1 })
  assert.deepEqual(columns.map(c => c.length), [1, 1, 0, 1, 0, 0, 0, 0, 0, 2])
})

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
