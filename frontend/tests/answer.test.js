/**
 * Fonction Vercel api/answer.js : recherche refaite côté serveur, appel à Gemini
 * (Vertex AI) avec la bonne configuration, et refus propres (méthode, clé, quota).
 * Le réseau est remplacé par un faux fetch.
 */

import { test } from 'node:test'
import assert from 'node:assert/strict'

import handler, { buildContext, reasoningOff, vertexURL } from '../api/answer.js'

function call(body, { method = 'POST', ip = '1.2.3.4' } = {}) {
  return new Promise(resolve => {
    const res = {
      statusCode: 200,
      status(code) { this.statusCode = code; return this },
      json(payload) { resolve({ status: this.statusCode, payload }); return this },
    }
    handler({ method, body, headers: { 'x-forwarded-for': ip } }, res)
  })
}

test('le contexte vient du corpus de la démo, pas du client', () => {
  const context = buildContext('Quelle est la complexité du tri fusion ?')
  assert.match(context, /\[cours_[a-z_]+\.txt\]/)
  assert.equal(buildContext('xyzzy plugh'), '')
})

test('Flash-Lite coupe la réflexion avec none, Flash avec minimal', () => {
  assert.equal(reasoningOff('gemini-3.5-flash-lite'), 'none')
  assert.equal(reasoningOff('gemini-3.5-flash'), 'minimal')
  assert.equal(
    vertexURL({ VERTEX_PROJECT: 'p' }),
    'https://aiplatform.googleapis.com/v1/projects/p/locations/global/endpoints/openapi/chat/completions',
  )
})

test('sans clé : 503, la démo garde sa réponse extractive', async () => {
  delete process.env.VERTEX_API_KEY
  const { status } = await call({ question: 'tri fusion' })
  assert.equal(status, 503)
})

test('avec clé : appel à Vertex, réponse et modèle renvoyés', async () => {
  process.env.VERTEX_API_KEY = 'cle-de-test'
  process.env.VERTEX_PROJECT = 'projet'
  const sent = []
  globalThis.fetch = async (url, init) => {
    sent.push({ url, init, body: JSON.parse(init.body) })
    return { ok: true, json: async () => ({ choices: [{ message: { content: 'Le tri fusion est en $O(n \\log n)$ [cours_tri.txt].' } }] }) }
  }
  const { status, payload } = await call({ question: 'Quelle est la complexité du tri fusion ?' }, { ip: '5.6.7.8' })
  assert.equal(status, 200)
  assert.equal(payload.model, 'gemini-3.5-flash-lite')
  assert.equal(payload.answer, 'Le tri fusion est en O(n log n) [cours_tri.txt].')
  assert.match(sent[0].body.messages[0].content, /Jamais de LaTeX/)
  assert.equal(sent[0].init.headers['x-goog-api-key'], 'cle-de-test')
  assert.equal(sent[0].body.model, 'google/gemini-3.5-flash-lite')
  assert.equal(sent[0].body.reasoning_effort, 'none')
  assert.match(sent[0].body.messages[1].content, /Extraits de cours/)
})

test('au-delà de 20 questions par heure et par adresse : 429', async () => {
  let last
  for (let i = 0; i < 21; i++) last = await call({ question: 'tri fusion' }, { ip: '9.9.9.9' })
  assert.equal(last.status, 429)
})

test('GET refusé, question vide refusée', async () => {
  assert.equal((await call({}, { method: 'GET' })).status, 405)
  assert.equal((await call({ question: '  ' }, { ip: '8.8.8.8' })).status, 400)
})
