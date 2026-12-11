/**
 * API Service -- Centralized client for all backend calls.
 *
 * Every backend interaction goes through this module so that:
 * - URL management lives in one place
 * - Error handling is consistent
 * - Adding auth headers later is trivial
 */

import { DEMO_OFFLINE } from '../demo/flags'

// '/api' (meme origine, ou proxy Vite en dev) par defaut ; une URL absolue
// (ex. https://mon-backend.onrender.com/api) si le frontend est heberge a part.
const BASE = import.meta.env.VITE_API_BASE || '/api'

/**
 * fetch() vers l'API. Dans la demo hors ligne (VITE_DEMO_OFFLINE=1), la
 * requete est servie dans le navigateur par src/demo/offline.js, charge a la
 * demande : il n'est pas inclus dans le build normal.
 */
async function apiFetch(endpoint, init) {
  if (DEMO_OFFLINE) {
    const { handleRequest } = await import('../demo/offline.js')
    return handleRequest(endpoint, init)
  }
  return fetch(`${BASE}${endpoint}`, init)
}

/** Generic JSON POST. */
async function post(endpoint, body) {
  const res = await apiFetch(endpoint, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }))
    throw new Error(err.error || res.statusText)
  }
  return res.json()
}

/** Generic JSON GET. */
async function get(endpoint) {
  const res = await apiFetch(endpoint)
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }))
    throw new Error(err.error || res.statusText)
  }
  return res.json()
}

// ---------------------------------------------------------------------------
// Config
// ---------------------------------------------------------------------------

export function fetchConfig() {
  return get('/config')
}

// ---------------------------------------------------------------------------
// Chat
// ---------------------------------------------------------------------------

/**
 * Send a chat message and return a ReadableStream reader for SSE parsing.
 * The caller is responsible for reading the stream.
 */
export async function sendChatMessage(payload) {
  const res = await apiFetch('/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }))
    throw new Error(err.error || res.statusText)
  }
  return res.body.getReader()
}

export function clearChat() {
  return post('/clear', {})
}

// ---------------------------------------------------------------------------
// Copilot
// ---------------------------------------------------------------------------

export function generateCopilotTool({ toolType, content, model, sources }) {
  return post('/copilot', {
    tool_type: toolType,
    content,
    model,
    sources,
  })
}

// ---------------------------------------------------------------------------
// Evaluation
// ---------------------------------------------------------------------------

export function runEvaluation() {
  return post('/eval/run', {})
}

export function fetchLatestEval() {
  return get('/eval/latest')
}

export function fetchEvalHistory() {
  return get('/eval/history')
}

// ---------------------------------------------------------------------------
// YouTube
// ---------------------------------------------------------------------------

export function fetchYouTubeStatus() {
  return get('/youtube/status')
}

export function fetchYouTubeTranscript(payload) {
  return post('/youtube/transcript', payload)
}

export function indexYouTubeTranscript(payload) {
  return post('/youtube/index', payload)
}

export function searchYouTubeVideos(payload) {
  return post('/youtube/search', payload)
}

export function fetchYouTubeHistory(subject) {
  const qs = subject ? `?subject=${encodeURIComponent(subject)}` : ''
  return get(`/youtube/history${qs}`)
}

export async function deleteYouTubeVideo(videoId) {
  const res = await apiFetch(`/youtube/history/${encodeURIComponent(videoId)}`, {
    method: 'DELETE',
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }))
    throw new Error(err.error || res.statusText)
  }
  return res.json()
}

/**
 * Stream an AI analysis of a YouTube video via SSE.
 * Returns a ReadableStream reader for the caller to consume.
 */
export async function analyzeYouTubeStream(payload) {
  const res = await apiFetch('/youtube/analyze/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }))
    throw new Error(err.error || res.statusText)
  }
  return res.body.getReader()
}

// ---------------------------------------------------------------------------
// Notion
// ---------------------------------------------------------------------------

export function fetchNotionStatus() {
  return get('/notion/status')
}

export function connectNotion() {
  return post('/notion/connect', {})
}

export function saveToNotion(payload) {
  return post('/notion/save-synthesis', payload)
}

export function searchNotionPages(payload) {
  return post('/notion/search', payload)
}

export function fetchNotionPages() {
  return get('/notion/pages')
}

export function syncNotionPages(payload) {
  return post('/notion/sync', payload || {})
}

export function syncNotionSelectedPages(pageIds) {
  return post('/notion/sync', { page_ids: pageIds })
}

// ---------------------------------------------------------------------------
// Google Drive
// ---------------------------------------------------------------------------

export function fetchGDriveStatus() {
  return get('/gdrive/status')
}

export function connectGDrive() {
  return post('/gdrive/connect', {})
}

export function fetchGDriveFiles(folderId, query) {
  const params = new URLSearchParams()
  if (folderId) params.set('folder_id', folderId)
  if (query) params.set('query', query)
  const qs = params.toString()
  return get(`/gdrive/files${qs ? `?${qs}` : ''}`)
}

export function previewGDriveFile(fileId) {
  return get(`/gdrive/file/${encodeURIComponent(fileId)}/preview`)
}

export function syncGDriveFolder(payload) {
  return post('/gdrive/sync', payload)
}

// ---------------------------------------------------------------------------
// Gmail
// ---------------------------------------------------------------------------

export function fetchGmailStatus() {
  return get('/gmail/status')
}

export function connectGmail() {
  return post('/gmail/connect', {})
}

export function fetchGmailUnread({ filter = 'month', page = 1, pageSize = 20 } = {}) {
  const params = new URLSearchParams()
  params.set('filter', filter)
  params.set('page', page)
  params.set('page_size', pageSize)
  return get(`/gmail/unread?${params.toString()}`)
}

export function setGmailEmailStatus(uid, status) {
  return post('/gmail/email-status', { uid, status })
}

export function fetchGmailEmail(uid) {
  return get(`/gmail/email/${encodeURIComponent(uid)}`)
}

export function summarizeGmailUnread(payload) {
  return post('/gmail/summarize', payload || {})
}

export function draftGmailReply(payload) {
  return post('/gmail/draft', payload)
}

export async function sendGmailEmail(payload) {
  if (payload.attachments && payload.attachments.length > 0) {
    const formData = new FormData()
    formData.append('to', payload.to)
    formData.append('subject', payload.subject)
    formData.append('body', payload.body)
    for (const file of payload.attachments) {
      formData.append('attachments', file)
    }
    const res = await apiFetch('/gmail/send', {
      method: 'POST',
      body: formData,
    })
    if (!res.ok) {
      const err = await res.json().catch(() => ({ error: res.statusText }))
      throw new Error(err.error || res.statusText)
    }
    return res.json()
  }
  return post('/gmail/send', payload)
}

export function fetchGmailCategories() {
  return get('/gmail/categories')
}

export function classifyGmailAI() {
  return post('/gmail/classify-ai', {})
}

export function categorizeGmailEmail(uid, category) {
  return post('/gmail/categorize', { uid, category })
}

export async function uncategorizeGmailEmail(uid) {
  const res = await apiFetch(`/gmail/categorize/${encodeURIComponent(uid)}`, {
    method: 'DELETE',
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }))
    throw new Error(err.error || res.statusText)
  }
  return res.json()
}
