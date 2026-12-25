/**
 * Passe les 80 questions du banc d'essai dans la fonction de la démo en ligne
 * (frontend/api/answer.js) et enregistre les réponses, sans juge :
 *
 *     node --env-file=.env evaluation/demo_answers.mjs
 *
 * Écrit evaluation/results/demo_answers.json (80 embeddings et 80 réponses de
 * Gemini Flash-Lite, quelques centimes). Le tableau est ensuite produit par
 * `python -m evaluation.benchmark report`.
 *
 *     node --env-file=.env evaluation/demo_answers.mjs usage
 *
 * mesure la durée et le coût de chaque question, une à la fois, dans
 * evaluation/results/demo_usage.json, sans toucher aux réponses déjà notées.
 */

import { readdirSync, readFileSync, writeFileSync } from 'node:fs'
import handler, { model } from '../frontend/api/answer.js'

// Le modèle de la démo, et non celui que .env choisit pour l'application locale.
process.env.GEMINI_MODEL = 'gemini-3.5-flash-lite'

const here = name => new URL(name, import.meta.url)
const read = name => JSON.parse(readFileSync(here(name), 'utf-8'))

const { articles, chunks } = read('../frontend/src/demo/data/corpus.json')
const seen = {}
const ids = chunks.map(({ article }) => {
  const { file } = articles[article]
  seen[file] = (seen[file] ?? -1) + 1
  return `${file}#${seen[file]}`
})

const questions = readdirSync(here('questions/'))
  .flatMap(file => read(`questions/${file}`))
  .sort((a, b) => (a.id < b.id ? -1 : 1))

function ask(question, visitor) {
  return new Promise((resolve, reject) => {
    const res = {
      status(code) { this.code = code; return this },
      json(payload) {
        if (this.code === 200) resolve(payload)
        else reject(new Error(`HTTP ${this.code} : ${payload.error}`))
      },
    }
    handler({ method: 'POST', body: { question }, headers: { 'x-forwarded-for': visitor } }, res)
      .catch(reject)
  })
}

async function record({ id, question }) {
  const r = await ask(question, id)
  if (r.answer === null) return { error: r.reason ?? 'aucun passage' }
  return {
    search: r.search,
    in_corpus: r.in_corpus,
    passages: r.passages.map(i => ids[i]),
    cited: r.cited,
    answer: r.answer,
  }
}

async function measure({ id, question }) {
  const { search, usage, reason } = await ask(question, id)
  return usage ? { search, ...usage } : { error: reason ?? 'aucun passage' }
}

const usageOnly = process.argv[2] === 'usage'
const [file, run] = usageOnly ? ['demo_usage.json', measure] : ['demo_answers.json', record]
// Appels simultanés : bien en dessous du seuil où Vertex répond 429. Une seule
// question à la fois pour les durées, comme un visiteur isolé.
const WORKERS = usageOnly ? 1 : 8
const results = new Map()
const queue = [...questions]
await Promise.all(Array.from({ length: WORKERS }, async () => {
  for (let q = queue.shift(); q; q = queue.shift()) results.set(q.id, await run(q))
}))
const items = Object.fromEntries(questions.map(({ id }) => [id, results.get(id)]))
const config = { chat_model: `google/${model()}` }
if (usageOnly) config.date = new Date().toISOString().slice(0, 10)
writeFileSync(here(`results/${file}`), `${JSON.stringify({ config, items }, null, 1)}\n`)
console.log(`${file} : ${questions.length} questions, ` +
  `${Object.values(items).filter(i => i.error).length} en échec`)
