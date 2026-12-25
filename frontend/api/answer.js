/**
 * Fonction Vercel de la démo : cherche dans les 339 passages du corpus public,
 * par le sens (embeddings) et par les mots (BM25), puis fait rédiger la réponse
 * à partir des passages trouvés par le sens.
 *
 * Le client n'envoie que sa question : il ne peut pas faire écrire le modèle
 * sur un texte de son choix.
 *
 * Réponse : { answer, in_corpus, model, search, passages, semantic, bm25, usage }.
 * - passages : positions (dans corpus.json) des extraits donnés au modèle ; le
 *   repère [2.5] de la réponse désigne la 5e phrase du 2e ;
 * - answer vaut null si le modèle n'a pas répondu : les classements restent ;
 * - usage : durée côté serveur, jetons et coût de la rédaction, comme dans les journaux.
 *
 * Gemini sur Vertex AI : la rédaction passe par l'endpoint compatible OpenAI,
 * les embeddings par :predict (clé dans x-goog-api-key). Variables :
 * VERTEX_API_KEY, VERTEX_PROJECT, VERTEX_LOCATION (global par défaut),
 * GEMINI_MODEL (gemini-3.5-flash-lite par défaut, le moins cher).
 */

import { readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { bm25Search, prepareIndex } from '../src/demo/bm25.js'
import { cleanCitations, numberSentences, splitSentences } from '../src/demo/citations.js'
import { latexToText } from '../src/demo/latex.js'
import { prepareVectors, semanticSearch } from '../src/demo/semantic.js'
import { createLimiter } from './_limits.js'

const require = createRequire(import.meta.url)
const index = prepareIndex(require('../src/demo/data/corpus.json'))
const meta = require('../src/demo/data/embeddings.json')
const vectors = prepareVectors(
  readFileSync(new URL('../src/demo/data/embeddings.bin', import.meta.url)),
  meta.dimensions,
)

export const LIMIT_PER_HOUR = 20
export const LIMIT_PER_DAY = 400
const MAX_QUESTION = 500
const RANKING = 10
// Le passage annoté est dans les 5 premiers pour les 60 questions du banc d'essai.
export const PASSAGES = 5
const EMBED_TIMEOUT = 6_000
const ANSWER_TIMEOUT = 18_000
const NOT_IN_CORPUS = 'HORS_CORPUS'
// Dollars par million de jetons (entrée, sortie), tarif global de Vertex AI en décembre 2026 :
// https://cloud.google.com/vertex-ai/generative-ai/pricing
const PRICES = { 'gemini-3.5-flash-lite': [0.3, 2.5], 'gemini-3.5-flash': [1.5, 9] }

const hit = createLimiter({ perHour: LIMIT_PER_HOUR, perDay: LIMIT_PER_DAY })

const SYSTEM = [
  "Tu es l'assistant de révision d'un étudiant de Master 1 d'informatique.",
  'Réponds en français, à partir des extraits fournis et jamais de mémoire.',
  'Chaque phrase des extraits commence par un repère, par exemple [2.5].',
  'Termine chaque phrase de ta réponse par le ou les repères des phrases qui la prouvent, recopiés tels quels, par exemple [2.5] ou [2.5][3.1].',
  "La question reprend rarement les mots des extraits : cherche d'abord, dans tous les extraits, la phrase qui y répond, même dite autrement. Tu peux appliquer au cas posé une règle ou une formule des extraits.",
  'Réponds en premier à ce qui est demandé, puis explique, sans introduction : 40 à 160 mots, en Markdown simple (paragraphes, listes, gras ; pas de titres). Ne dis pas deux fois la même chose, et ne récapitule pas les repères à la fin.',
  `Seulement si aucune phrase des extraits ne donne l'information demandée, écris ${NOT_IN_CORPUS} sur la première ligne, puis une seule phrase, sans repère, qui dit ce que les extraits abordent. Ne donne pas la réponse, même si tu la connais.`,
  'Jamais de LaTeX ni de dollars : écris les formules en texte, par exemple O(n log n) ou n².',
].join(' ')
// Question en anglais : réponse en anglais, preuves dans les mêmes passages français.
const SYSTEM_EN = SYSTEM.replace('Réponds en français', 'Les extraits sont en français. Réponds en anglais')

export function model(env = process.env) {
  return env.GEMINI_MODEL || 'gemini-3.5-flash-lite'
}

// La réflexion de Gemini compte dans max_tokens ; la valeur qui la coupe dépend du modèle.
export function reasoningOff(name) {
  return /lite/.test(name) ? 'none' : 'minimal'
}

function vertexBase(env) {
  const location = env.VERTEX_LOCATION || 'global'
  const host = location === 'global' ? 'aiplatform.googleapis.com' : `${location}-aiplatform.googleapis.com`
  return `https://${host}/v1/projects/${env.VERTEX_PROJECT}/locations/${location}`
}

export function chatURL(env = process.env) {
  return `${vertexBase(env)}/endpoints/openapi/chat/completions`
}

export function embeddingURL(env = process.env) {
  return `${vertexBase(env)}/publishers/google/models/${meta.model}:predict`
}

async function post(url, body, timeout, env) {
  const response = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'x-goog-api-key': env.VERTEX_API_KEY },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(timeout),
  })
  if (!response.ok) throw new Error(`HTTP ${response.status}`)
  return response.json()
}

async function embed(question, env) {
  const data = await post(embeddingURL(env), {
    instances: [{ content: question, task_type: 'RETRIEVAL_QUERY' }],
    parameters: { outputDimensionality: meta.dimensions },
  }, EMBED_TIMEOUT, env)
  return data.predictions[0].embeddings.values
}

export function buildContext(positions) {
  return positions
    .map((position, i) => {
      const { title, matiere, text } = index.chunks[position]
      return `Extrait ${i + 1}, article « ${title} » (${matiere})\n${numberSentences(text, i + 1)}`
    })
    .join('\n\n---\n\n')
}

/** Sépare l'aveu « hors corpus » du texte, et ne garde que les repères valides. */
export function readAnswer(content, positions) {
  const absent = content.includes(NOT_IN_CORPUS)
  const counts = positions.map(p => splitSentences(index.chunks[p].text).length)
  const { text, cited } = cleanCitations(
    latexToText(content.replace(NOT_IN_CORPUS, '')), counts,
  )
  return { answer: text, in_corpus: !absent, cited }
}

async function write(question, positions, env, lang) {
  const name = model(env)
  const data = await post(chatURL(env), {
    model: `google/${name}`,
    reasoning_effort: reasoningOff(name),
    temperature: 0,
    max_tokens: 700,
    messages: [
      { role: 'system', content: lang === 'en' ? SYSTEM_EN : SYSTEM },
      { role: 'user', content: `${buildContext(positions)}\n\nQuestion : ${question}` },
    ],
  }, ANSWER_TIMEOUT, env)
  const usage = usageOf(name, data.usage)
  const content = data.choices?.[0]?.message?.content?.trim()
  if (!content) throw Object.assign(new Error('réponse vide'), { usage })
  return { result: readAnswer(content, positions), usage }
}

function usageOf(name, usage = {}) {
  const input = usage.prompt_tokens ?? null
  // Le total compte aussi la réflexion éventuelle, facturée comme la sortie.
  const output = usage.total_tokens ? usage.total_tokens - (input ?? 0) : usage.completion_tokens ?? null
  const price = PRICES[name]
  const known = price && input !== null && output !== null
  return {
    input_tokens: input,
    output_tokens: output,
    cost_usd: known ? Number(((input * price[0] + output * price[1]) / 1e6).toFixed(6)) : null,
  }
}

/** Une ligne par question dans les journaux Vercel, sans la question ni l'adresse du visiteur. */
function logQuestion(ms, details) {
  console.log(JSON.stringify({ event: 'question', ms, ...details }))
}

const rounded = results => results.map(r => ({ index: r.index, score: Number(r.score.toFixed(4)) }))

export default async function handler(req, res) {
  if (req.method !== 'POST') return res.status(405).json({ error: 'POST attendu' })
  const env = process.env
  if (!env.VERTEX_API_KEY || !env.VERTEX_PROJECT) {
    return res.status(503).json({ error: 'Modèle non configuré', reason: 'cle' })
  }
  const body = req.body && typeof req.body === 'object' ? req.body : {}
  const question = String(body.question || '').trim().slice(0, MAX_QUESTION)
  if (!question) return res.status(400).json({ error: 'Question vide' })
  const subjects = Array.isArray(body.subjects)
    ? body.subjects.filter(s => typeof s === 'string').slice(0, 10)
    : []

  const ip = String(req.headers['x-forwarded-for'] || '').split(',')[0].trim() || 'inconnu'
  const reached = hit(ip)
  if (reached) {
    const error = reached === 'heure'
      ? `Limite de ${LIMIT_PER_HOUR} questions par heure atteinte`
      : 'Limite quotidienne de la démo atteinte'
    return res.status(429).json({ error, reason: reached })
  }

  const started = Date.now()
  const bm25 = bm25Search(index, question, { k: RANKING, subjects })
  let semantic = []
  try {
    const keep = i => !subjects.length || subjects.includes(index.chunks[i].matiere)
    semantic = semanticSearch(vectors, await embed(question, env), { k: RANKING, keep })
  } catch (error) {
    console.error('embedding :', error.message)
  }
  const best = semantic.length ? semantic : bm25
  const passages = best.slice(0, PASSAGES).map(r => r.index)
  const found = {
    model: model(env),
    search: semantic.length ? 'semantic' : 'bm25',
    passages,
    semantic: rounded(semantic),
    bm25: rounded(bm25),
  }
  if (!passages.length) return res.status(200).json({ answer: null, in_corpus: false, ...found })

  const log = { model: found.model, search: found.search }
  try {
    const { result, usage } = await write(question, passages, env, body.lang)
    const ms = Date.now() - started
    logQuestion(ms, { ...log, answered: true, in_corpus: result.in_corpus, ...usage })
    return res.status(200).json({ ...result, ...found, usage: { ms, ...usage } })
  } catch (error) {
    console.error('rédaction :', error.message)
    logQuestion(Date.now() - started, { ...log, answered: false, ...error.usage })
    return res.status(200).json({ answer: null, in_corpus: null, reason: 'modele', ...found })
  }
}
