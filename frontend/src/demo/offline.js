/**
 * Backend de la démo en ligne (build avec VITE_DEMO_OFFLINE=1).
 *
 * services/api.js appelle handleRequest() à la place de fetch() : la réponse
 * est un objet Response, pour que le reste du code reste identique.
 *
 * POST /chat répond en deux temps, au format SSE de l'API Flask :
 * 1. BM25 classe les passages dans le navigateur, sans attendre ;
 * 2. api/answer.js ajoute la recherche par le sens et la réponse rédigée. Si
 *    elle ne répond pas (quota, panne, réseau), les passages de BM25 restent.
 */

import { LANG } from '../i18n'
import corpus from './data/corpus.json'
import config from './data/config.json'
import { bm25Search, prepareIndex } from './bm25'
import { failureOutcome, serverOutcome } from './outcome'

const index = prepareIndex(corpus)

const JSON_HEADERS = { 'Content-Type': 'application/json' }
const RANKING = 10

function jsonResponse(data, status = 200) {
  return new Response(JSON.stringify(data), { status, headers: JSON_HEADERS })
}

async function askServer(question, subjects) {
  try {
    const response = await fetch('/api/answer', {
      method: 'POST',
      headers: JSON_HEADERS,
      body: JSON.stringify({ question, subjects, lang: LANG }),
      signal: AbortSignal.timeout(28_000),
    })
    const data = await response.json()
    return response.ok ? { data } : { reason: data.reason || 'panne' }
  } catch {
    return { reason: 'panne' }
  }
}

function chat(body) {
  const question = String(body?.question || '').trim()
  if (!question) return jsonResponse({ error: 'Question vide' }, 400)
  const subjects = Array.isArray(body.subjects)
    ? body.subjects.filter(s => typeof s === 'string')
    : []

  const start = performance.now()
  const seconds = () => Number(((performance.now() - start) / 1000).toFixed(2))
  const bm25 = bm25Search(index, question, { k: RANKING, subjects })
  const encoder = new TextEncoder()

  const stream = new ReadableStream({
    async start(controller) {
      const send = event => controller.enqueue(encoder.encode(`data: ${JSON.stringify(event)}\n\n`))
      send({ type: 'demo', outcome: { state: 'attente', bm25: failureOutcome(index, question, bm25).bm25 } })
      const { data, reason } = await askServer(question, subjects)
      const outcome = data
        ? serverOutcome(index, question, data)
        : failureOutcome(index, question, bm25, reason)
      send({ type: 'demo', outcome })
      if (outcome.answer) send({ type: 'token', content: outcome.answer })
      send({ type: 'done', total_time: seconds() })
      controller.close()
    },
  })
  return new Response(stream, { status: 200, headers: { 'Content-Type': 'text/event-stream' } })
}

const DISABLED = {
  error: 'Fonction absente de la démo en ligne. Installez le projet pour y accéder.',
}

/** Remplace fetch(`${BASE}${endpoint}`, init) dans la démo. */
export async function handleRequest(endpoint, init = {}) {
  const method = (init.method || 'GET').toUpperCase()
  switch (`${method} ${endpoint.split('?')[0]}`) {
    case 'GET /config':
      return jsonResponse(config)
    case 'POST /clear':
      return jsonResponse({ status: 'ok' })
    case 'POST /chat': {
      let body = null
      try {
        body = JSON.parse(init.body)
      } catch {
        return jsonResponse({ error: 'Requête invalide' }, 400)
      }
      return chat(body)
    }
    default:
      return jsonResponse(DISABLED, 403)
  }
}
