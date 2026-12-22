/**
 * Fonction Vercel de la démo : rédige la réponse à partir des passages que BM25
 * retrouve dans le corpus d'exemple.
 *
 * La recherche est refaite ici, sur le même index que le navigateur
 * (src/demo/data/index.json) : le client n'envoie que sa question, il ne peut
 * pas faire écrire le modèle sur un texte de son choix.
 *
 * Modèle : Gemini sur Vertex AI, par l'endpoint compatible OpenAI (clé dans
 * l'en-tête x-goog-api-key). Variables : VERTEX_API_KEY, VERTEX_PROJECT,
 * VERTEX_LOCATION (global par défaut), GEMINI_MODEL (gemini-3.5-flash-lite
 * par défaut, le moins cher). Sans clé, la fonction répond 503 et la démo
 * garde sa réponse extractive.
 */

import { createRequire } from 'node:module'
import { bm25Search, prepareIndex } from '../src/demo/bm25.js'
import { latexToText } from '../src/demo/latex.js'

const require = createRequire(import.meta.url)
const index = prepareIndex(require('../src/demo/data/index.json'))

const LIMIT_PER_HOUR = 20
const MAX_QUESTION = 500
const hits = new Map()

const SYSTEM = [
  "Tu es l'assistant de révision d'un étudiant de Master 1 d'informatique.",
  'Réponds en français, uniquement à partir des extraits de cours fournis.',
  'Après chaque affirmation, cite la fiche entre crochets, par exemple [cours_tri.txt].',
  'Si les extraits ne permettent pas de répondre, dis-le en une phrase.',
  'Réponse de 80 à 220 mots, en Markdown simple (listes, gras, pas de titres).',
  'Jamais de LaTeX ni de dollars : écris les formules en texte, par exemple O(n log n) ou n².',
].join(' ')

export function model(env = process.env) {
  return env.GEMINI_MODEL || 'gemini-3.5-flash-lite'
}

// La réflexion de Gemini compte dans max_tokens ; la valeur qui la coupe dépend du modèle.
export function reasoningOff(name) {
  return /lite/.test(name) ? 'none' : 'minimal'
}

export function vertexURL(env = process.env) {
  const location = env.VERTEX_LOCATION || 'global'
  const host = location === 'global' ? 'aiplatform.googleapis.com' : `${location}-aiplatform.googleapis.com`
  return `https://${host}/v1/projects/${env.VERTEX_PROJECT}/locations/${location}/endpoints/openapi/chat/completions`
}

function limited(ip, now = Date.now()) {
  const recent = (hits.get(ip) || []).filter(t => now - t < 3_600_000)
  if (recent.length >= LIMIT_PER_HOUR) return true
  recent.push(now)
  hits.set(ip, recent)
  return false
}

export function buildContext(question, { subjects = [], k = 6 } = {}) {
  const results = bm25Search(index, question, { k, subjects })
  return results
    .map(r => index.chunks[r.index])
    .map(p => `[${p.filename}] (${p.matiere}, ${p.doc_type})\n${p.text}`)
    .join('\n\n---\n\n')
    .slice(0, 12_000)
}

export default async function handler(req, res) {
  if (req.method !== 'POST') return res.status(405).json({ error: 'POST attendu' })
  const env = process.env
  if (!env.VERTEX_API_KEY || !env.VERTEX_PROJECT) {
    return res.status(503).json({ error: 'Modèle non configuré' })
  }
  const ip = String(req.headers['x-forwarded-for'] || '').split(',')[0].trim() || 'inconnu'
  if (limited(ip)) {
    return res.status(429).json({ error: `Limite de ${LIMIT_PER_HOUR} questions par heure atteinte` })
  }

  const body = req.body && typeof req.body === 'object' ? req.body : {}
  const question = String(body.question || '').trim().slice(0, MAX_QUESTION)
  if (!question) return res.status(400).json({ error: 'Question vide' })
  const subjects = Array.isArray(body.subjects)
    ? body.subjects.filter(s => typeof s === 'string').slice(0, 10)
    : []
  const k = Number.isInteger(body.nb_sources) ? Math.min(Math.max(body.nb_sources, 1), 10) : 6

  const context = buildContext(question, { subjects, k })
  const name = model(env)
  if (!context) return res.status(200).json({ answer: null, model: name })

  try {
    const response = await fetch(vertexURL(env), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'x-goog-api-key': env.VERTEX_API_KEY },
      body: JSON.stringify({
        model: `google/${name}`,
        reasoning_effort: reasoningOff(name),
        temperature: 0.2,
        max_tokens: 700,
        messages: [
          { role: 'system', content: SYSTEM },
          { role: 'user', content: `Extraits de cours :\n\n${context}\n\nQuestion : ${question}` },
        ],
      }),
      signal: AbortSignal.timeout(20_000),
    })
    if (!response.ok) {
      return res.status(502).json({ error: `Modèle indisponible (HTTP ${response.status})` })
    }
    const data = await response.json()
    const answer = data.choices?.[0]?.message?.content?.trim()
    if (!answer) return res.status(502).json({ error: 'Réponse vide du modèle' })
    return res.status(200).json({ answer: latexToText(answer), model: name })
  } catch {
    return res.status(504).json({ error: "Le modèle n'a pas répondu à temps" })
  }
}
