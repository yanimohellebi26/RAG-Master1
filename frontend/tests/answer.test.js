/**
 * Fonction Vercel api/answer.js : les deux recherches refaites côté serveur,
 * appels à Gemini (Vertex AI) avec la bonne configuration, replis et limites.
 * Le réseau est remplacé par un faux fetch.
 */

import { beforeEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

import handler, { PASSAGES, chatURL, embeddingURL, reasoningOff } from '../api/answer.js'
import { createLimiter } from '../api/_limits.js'

const [check] = JSON.parse(readFileSync(new URL('semantic_checks.json', import.meta.url), 'utf-8'))
const bytes = Buffer.from(check.query_float32, 'base64')
const VECTOR = Array.from({ length: bytes.length / 4 }, (_, i) => bytes.readFloatLE(4 * i))

let sent
let logs
let visitor = 0

function fakeVertex({ content = 'En O(n log n) [1.1].', embedding = true, chat = true, usage } = {}) {
  sent = []
  globalThis.fetch = async (url, init) => {
    sent.push({ url, init, body: JSON.parse(init.body) })
    if (url.endsWith(':predict')) {
      return embedding
        ? { ok: true, json: async () => ({ predictions: [{ embeddings: { values: VECTOR } }] }) }
        : { ok: false, status: 500 }
    }
    return chat
      ? { ok: true, json: async () => ({ choices: [{ message: { content } }], usage }) }
      : { ok: false, status: 503 }
  }
}

function call(body, { method = 'POST', ip = `10.0.0.${visitor++}` } = {}) {
  return new Promise(resolve => {
    const res = {
      statusCode: 200,
      status(code) { this.statusCode = code; return this },
      json(payload) { resolve({ status: this.statusCode, payload }); return this },
    }
    handler({ method, body, headers: { 'x-forwarded-for': ip } }, res)
  })
}

beforeEach(() => {
  process.env.VERTEX_API_KEY = 'cle-de-test'
  process.env.VERTEX_PROJECT = 'projet'
  delete process.env.GEMINI_MODEL
  console.error = () => {}
  logs = []
  console.log = line => logs.push(line)
  fakeVertex()
})

test('adresses Vertex, et réflexion coupée selon le modèle', () => {
  assert.equal(reasoningOff('gemini-3.5-flash-lite'), 'none')
  assert.equal(reasoningOff('gemini-3.5-flash'), 'minimal')
  const base = 'https://aiplatform.googleapis.com/v1/projects/p/locations/global'
  assert.equal(chatURL({ VERTEX_PROJECT: 'p' }), `${base}/endpoints/openapi/chat/completions`)
  assert.equal(
    embeddingURL({ VERTEX_PROJECT: 'p' }),
    `${base}/publishers/google/models/gemini-embedding-001:predict`,
  )
})

test('réponse citée, avec les deux classements', async () => {
  fakeVertex({ content: 'Le tri est en $O(n \\log n)$ [1.1], stable [1.2, 77.1].' })
  const { status, payload } = await call({ question: 'Quelle est la complexité du tri fusion ?' })
  assert.equal(status, 200)
  assert.equal(payload.answer, 'Le tri est en O(n log n) [1.1], stable [1.2].')
  assert.equal(payload.in_corpus, true)
  assert.equal(payload.search, 'semantic')
  assert.deepEqual(payload.semantic.map(r => r.index), check.ranking)
  assert.deepEqual(payload.passages, check.ranking.slice(0, PASSAGES))
  assert.equal(payload.bm25.length, 10)

  const [embedding, chat] = sent
  assert.equal(embedding.body.parameters.outputDimensionality, 768)
  assert.equal(chat.init.headers['x-goog-api-key'], 'cle-de-test')
  assert.equal(chat.body.model, 'google/gemini-3.5-flash-lite')
  assert.equal(chat.body.reasoning_effort, 'none')
  assert.match(chat.body.messages[1].content, /Extrait 1, article « [^»]+ » \([^)]+\)\n\[1\.1\] /)
})

test('interface anglaise : réponse demandée en anglais, français sinon', async () => {
  await call({ question: 'How fast is merge sort?', lang: 'en' })
  assert.match(sent[1].body.messages[0].content, /Réponds en anglais/)
  fakeVertex()
  await call({ question: 'tri fusion', lang: 'xx' })
  assert.match(sent[1].body.messages[0].content, /Réponds en français/)
})

test('hors corpus : l’aveu du modèle devient un état, pas du texte', async () => {
  fakeVertex({ content: 'HORS_CORPUS\nLes extraits parlent de tri.' })
  const { payload } = await call({ question: 'Qui a inventé le tri par tas ?' })
  assert.equal(payload.in_corpus, false)
  assert.equal(payload.answer, 'Les extraits parlent de tri.')
})

test('embeddings en panne : la réponse part des passages de BM25', async () => {
  fakeVertex({ embedding: false })
  const { payload } = await call({ question: 'complexité du tri fusion' })
  assert.equal(payload.search, 'bm25')
  assert.deepEqual(payload.passages, payload.bm25.slice(0, PASSAGES).map(r => r.index))
  assert.ok(payload.answer)
})

test('modèle en panne : pas de réponse, mais les classements', async () => {
  fakeVertex({ chat: false })
  const { status, payload } = await call({ question: 'complexité du tri fusion' })
  assert.equal(status, 200)
  assert.equal(payload.answer, null)
  assert.equal(payload.reason, 'modele')
  assert.equal(payload.semantic.length, 10)
})

test('chaque question laisse une ligne de journal : durée, jetons, coût, et rien du visiteur', async () => {
  fakeVertex({ usage: { prompt_tokens: 2000, completion_tokens: 400, total_tokens: 2400 } })
  const { payload } = await call({ question: 'complexité du tri fusion' }, { ip: '10.9.9.9' })
  assert.equal(logs.length, 1)
  assert.doesNotMatch(logs[0], /tri fusion|10\.9\.9\.9/)
  const { ms, ...line } = JSON.parse(logs[0])
  assert.ok(ms >= 0)
  assert.deepEqual(line, {
    event: 'question', model: 'gemini-3.5-flash-lite', search: 'semantic', answered: true,
    in_corpus: true, input_tokens: 2000, output_tokens: 400, cost_usd: 0.0016,
  })
  assert.deepEqual(payload.usage, { ms, input_tokens: 2000, output_tokens: 400, cost_usd: 0.0016 })
  fakeVertex({ chat: false })
  await call({ question: 'complexité du tri fusion' })
  assert.equal(JSON.parse(logs[1]).answered, false)
})

test('le filtre par matière vaut pour les deux recherches', async () => {
  const { payload } = await call({ question: 'tri fusion logique', subjects: ['Logique & Prolog'] })
  const { articles, chunks } = JSON.parse(
    readFileSync(new URL('../src/demo/data/corpus.json', import.meta.url), 'utf-8'),
  )
  for (const { index } of [...payload.semantic, ...payload.bm25]) {
    assert.equal(articles[chunks[index].article].matiere, 'Logique & Prolog')
  }
})

test('sans clé 503, GET 405, question vide 400', async () => {
  assert.equal((await call({}, { method: 'GET' })).status, 405)
  assert.equal((await call({ question: '  ' })).status, 400)
  delete process.env.VERTEX_API_KEY
  assert.equal((await call({ question: 'tri fusion' })).status, 503)
})

test('au-delà de 20 questions par heure et par adresse : 429', async () => {
  let last
  for (let i = 0; i < 21; i++) last = await call({ question: 'tri fusion' }, { ip: '9.9.9.9' })
  assert.deepEqual([last.status, last.payload.reason], [429, 'heure'])
})

test('plafond quotidien commun, rouvert le lendemain', () => {
  const hit = createLimiter({ perHour: 2, perDay: 3 })
  assert.deepEqual(['a', 'a', 'a', 'b', 'c'].map(v => hit(v, 1000)), [null, null, 'heure', null, 'jour'])
  assert.equal(hit('c', 1000 + 24 * 3_600_000), null)
})
