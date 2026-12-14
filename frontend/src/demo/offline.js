/**
 * Backend simule de la demo hors ligne (build avec VITE_DEMO_OFFLINE=1).
 *
 * services/api.js appelle handleRequest() a la place de fetch() : la reponse
 * est un objet Response, pour que le reste du code reste identique.
 *
 * - GET /config, /eval/latest, /eval/history : fichiers JSON exportes par
 *   scripts/export_demo.py (resultats d'evaluation enregistres, non relances) ;
 * - POST /chat : recherche BM25 dans le navigateur sur le corpus d'exemple,
 *   puis reponse redigee par Gemini via la fonction Vercel api/answer.js, au
 *   format SSE de l'API Flask. Si la fonction ne repond pas (pas de cle,
 *   quota, serveur de dev Vite), reponse extractive : les passages trouves ;
 * - toute autre route : 403, comme le mode demo du backend.
 */

import rawIndex from './data/index.json'
import config from './data/config.json'
import evalLatest from './data/eval_latest.json'
import evalHistory from './data/eval_history.json'
import { bm25Search, extractAnswer, prepareIndex } from './bm25'

const index = prepareIndex(rawIndex)

const JSON_HEADERS = { 'Content-Type': 'application/json' }

function jsonResponse(data, status = 200) {
  return new Response(JSON.stringify(data), { status, headers: JSON_HEADERS })
}

/** Echappe le Markdown d'un extrait cite (le texte des fiches contient _ et *). */
function escapeMarkdown(text) {
  return text.replace(/([\\`*_[\]<>#|~])/g, '\\$1')
}

/** Segments { text, match } -> Markdown, mots de la question dans <mark>. */
function renderParts(parts) {
  const md = parts
    .map(p => (p.match ? `<mark>${escapeMarkdown(p.text)}</mark>` : escapeMarkdown(p.text)))
    .join('')
  // Une ligne qui commence par « - », « + » ou « 1. » deviendrait une liste.
  return md.replace(/^([-+]|\d+\.)(?=\s)/, '\\$1')
}

function formatPassage(ex, rank) {
  const score = ex.score.toFixed(2).replace('.', ',')
  const header = `**${rank}. ${escapeMarkdown(ex.matiere)}** · \`${ex.filename}\` · score BM25 ${score}`
  const blocks = ex.blocks.map((block, i) => {
    let md = renderParts(block.parts)
    if (block.heading) return `> **${md}**`
    if (i === 0 && ex.truncatedStart) md = `…${md}`
    if (i === ex.blocks.length - 1 && ex.truncatedEnd) md = `${md}…`
    return `> ${md}`
  })
  return `${header}\n\n${blocks.join('\n>\n')}`
}

function formatAnswer(excerpts, subjects) {
  if (!excerpts.length) {
    const files = config.demo.files.map(f => `\`${f}\``).join(', ')
    const filter = subjects.length
      ? ` (filtre de matière actif : ${subjects.map(escapeMarkdown).join(', ')})`
      : ''
    return [
      `Aucun passage du corpus d'exemple ne contient les mots de cette question${filter}.`,
      '',
      `La démo ne cherche que dans trois fiches (${files}) : algorithmes de tri, ` +
        'apprentissage automatique, unification et résolution en Prolog. ' +
        "Essayez l'une des questions proposées sur l'écran d'accueil.",
    ].join('\n')
  }

  const parts = [
    "_Le modèle de langage n'a pas répondu (quota ou réseau). Voici les passages " +
      "du corpus d'exemple les mieux classés par BM25 pour cette question, mots de " +
      'la question surlignés._',
    ...excerpts.map((ex, i) => formatPassage(ex, i + 1)),
  ]
  parts.push(
    '_Dans la version complète, gpt-4o-mini rédige la réponse à partir des passages ' +
      'retrouvés, après reformulation de la question et recherche hybride ' +
      '(BM25 et embeddings OpenAI)._',
  )
  return parts.join('\n\n')
}

function sseEvent(payload) {
  return `data: ${JSON.stringify(payload)}\n\n`
}

const MODEL_LABELS = {
  'gemini-3.5-flash-lite': 'Gemini 3.5 Flash-Lite',
  'gemini-3.5-flash': 'Gemini 3.5 Flash',
}

// Réponse rédigée par le modèle (api/answer.js), ou null pour garder la réponse extractive.
async function generate(question, subjects, nbSources) {
  try {
    const response = await fetch('/api/answer', {
      method: 'POST',
      headers: JSON_HEADERS,
      body: JSON.stringify({ question, subjects, nb_sources: nbSources }),
    })
    if (!response.ok) return null
    const data = await response.json()
    return data.answer ? data : null
  } catch {
    return null
  }
}

async function chat(body) {
  const start = performance.now()
  const question = String(body?.question || '').trim()
  if (!question) return jsonResponse({ error: 'Question vide' }, 400)

  const nbSources = Number.isInteger(body.nb_sources) ? body.nb_sources : 10
  const subjects = Array.isArray(body.subjects)
    ? body.subjects.filter(s => typeof s === 'string')
    : []
  const results = bm25Search(index, question, { k: nbSources, subjects })
  const passages = results.map(r => index.chunks[r.index])

  const seen = new Set()
  const sources = []
  for (const p of passages) {
    if (seen.has(p.filename)) continue
    seen.add(p.filename)
    sources.push({ matiere: p.matiere, doc_type: p.doc_type, filename: p.filename })
  }
  const context = passages
    .map(p => `[${p.matiere} -- ${p.doc_type} -- ${p.filename}]\n${p.text}`)
    .join('\n\n---\n\n')
  const retrievalTime = (performance.now() - start) / 1000

  const generated = passages.length ? await generate(question, subjects, nbSources) : null
  const answer = generated
    ? `${generated.answer}\n\n_Réponse rédigée par ${MODEL_LABELS[generated.model] || generated.model} ` +
      `à partir des ${passages.length} passages retrouvés par BM25 dans votre navigateur._`
    : formatAnswer(extractAnswer(index, question, results), subjects)
  const totalTime = (performance.now() - start) / 1000

  const stream = [
    sseEvent({
      type: 'meta',
      sources,
      retrieval_time: Number(retrievalTime.toFixed(3)),
      rewritten_query: question,
      steps: generated ? ['bm25_search', 'generation'] : ['bm25_search'],
      num_docs: passages.length,
      context: context.slice(0, 3000),
    }),
    sseEvent({ type: 'token', content: answer }),
    sseEvent({ type: 'done', total_time: Number(totalTime.toFixed(3)) }),
  ].join('')

  return new Response(stream, {
    status: 200,
    headers: { 'Content-Type': 'text/event-stream' },
  })
}

const DISABLED = {
  error:
    'Fonction désactivée dans la démo hors ligne (pas de serveur ni de clé API). ' +
    'Installez le projet pour y accéder.',
}

/** Remplace fetch(`${BASE}${endpoint}`, init) en mode demo hors ligne. */
export async function handleRequest(endpoint, init = {}) {
  const method = (init.method || 'GET').toUpperCase()
  const route = `${method} ${endpoint.split('?')[0]}`

  switch (route) {
    case 'GET /config':
      return jsonResponse(config)
    case 'GET /eval/latest':
      return evalLatest
        ? jsonResponse(evalLatest)
        : jsonResponse({ error: 'Aucune evaluation disponible' }, 404)
    case 'GET /eval/history':
      return jsonResponse(evalHistory)
    case 'POST /clear':
      return jsonResponse({ status: 'ok' })
    case 'POST /chat': {
      let body = null
      try {
        body = JSON.parse(init.body)
      } catch {
        return jsonResponse({ error: 'Requete invalide' }, 400)
      }
      return chat(body)
    }
    default:
      return jsonResponse(DISABLED, 403)
  }
}
