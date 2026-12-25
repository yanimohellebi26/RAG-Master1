/**
 * Une question et sa réponse.
 *
 * Dans la démo (message.outcome), chaque phrase de la réponse est reliée à la
 * phrase du passage qui la prouve : cliquer l'une surligne l'autre, et un trait
 * les joint sur grand écran. Avec l'API Flask, la marge liste les sources.
 */

import { t } from '../../../i18n.js'
import { decimal } from '../../../demo/results'
import React, { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { marked } from 'marked'
import DOMPurify from 'dompurify'
import { annotate } from '../../../demo/annotate'
import { latexToText } from '../../../demo/latex'
import ChatVideos from './ChatVideos'
import MarginNote, { SourceNote } from './MarginNote'
import Rankings from './Rankings'

const MODELS = {
  'gemini-3.5-flash-lite': 'Gemini 3.5 Flash-Lite',
  'gemini-3.5-flash': 'Gemini 3.5 Flash',
}

const FAILURES = {
  heure: t('Vous avez posé 20 questions en une heure, la limite de la démo. Le modèle répondra de nouveau dans l’heure.', 'You have asked 20 questions in an hour, the limit of this demo. The model will answer again within the hour.'),
  jour: t('La démo a atteint sa limite de questions pour aujourd’hui. Le modèle répondra de nouveau demain.', 'The demo has reached its question limit for today. The model will answer again tomorrow.'),
  modele: t('Le modèle n’a pas répondu.', 'The model did not answer.'),
  panne: t('Le serveur de la démo n’a pas répondu.', 'The demo server did not answer.'),
}

function render(text) {
  const html = marked(latexToText(text), { breaks: true, gfm: true })
  return DOMPurify.sanitize(html, { USE_PROFILES: { html: true } })
}

const seconds = value => `${decimal(value)} s`

/** Trait entre la phrase surlignée de la marge et celle de la réponse. */
function useThread(rootRef, active, notes) {
  const [path, setPath] = useState(null)

  useLayoutEffect(() => {
    const root = rootRef.current
    if (!root || !active) return undefined
    const draw = () => {
      const mark = root.querySelector('.note-phrase.actif')
      const phrase = root.querySelector(`.phrase[data-group="${active.group}"]`)
      const page = root.querySelector('.reponse')
      if (!mark || !phrase || !page || window.innerWidth < 1000) return setPath(null)
      const box = root.getBoundingClientRect()
      const lines = mark.getClientRects()
      const from = lines[0]
      const to = phrase.getClientRects()[0]
      const margin = page.getBoundingClientRect().left - box.left
      const x1 = Math.max(...[...lines].map(l => l.right)) - box.left + 3
      const y1 = from.top + from.height / 2 - box.top
      const x2 = margin - 8
      const y2 = to.top + to.height / 2 - box.top
      const middle = (x1 + x2) / 2
      return setPath(`M${x1} ${y1} C${middle} ${y1} ${middle} ${y2} ${x2} ${y2}`)
    }
    // observe() déclenche un premier tracé, puis un à chaque changement de taille.
    const observer = new ResizeObserver(draw)
    observer.observe(root)
    document.fonts?.ready.then(draw)
    return () => observer.disconnect()
  }, [rootRef, active, notes])

  return active && path
}

function Waiting() {
  return (
    <div className="attente" role="status">
      <p>{t('Recherche des passages, puis rédaction de la réponse', 'Finding the passages, then writing the answer')}</p>
      <span className="attente-trait" aria-hidden="true" />
      <span className="attente-trait" aria-hidden="true" />
      <span className="attente-trait" aria-hidden="true" />
    </div>
  )
}

function Status({ outcome, onRetry }) {
  if (outcome.state === 'absent') {
    return <p className="constat">{t('Le cours ne répond pas à cette question.', 'The course does not answer this question.')}</p>
  }
  if (outcome.state === 'vide') {
    return (
      <p className="constat">
        {t('Aucun passage ne correspond. Essayez avec d’autres mots, ou dans toutes les matières.', 'No passage matches. Try other words, or search all subjects.')}
      </p>
    )
  }
  if (outcome.state !== 'repli') return null
  const retry = outcome.reason === 'modele' || outcome.reason === 'panne' || outcome.reason === 'cle'
  return (
    <>
      <p className="constat">{FAILURES[outcome.reason] || FAILURES.panne}</p>
      <p>
        {t('Voici les passages les mieux classés', 'Here are the passages ranked highest')}{' '}
        {outcome.semantic ? t('par le sens', 'by meaning') : t('par les mots de la question', 'by the words of the question')}
        {t(', avec la phrase la plus proche surlignée.', ', with the closest sentence highlighted.')}
      </p>
      {retry && (
        <button type="button" className="btn btn-secondary" onClick={onRetry}>{t('Réessayer', 'Try again')}</button>
      )}
    </>
  )
}

export default function Exchange({ question, message, pending, onRetry }) {
  const rootRef = useRef(null)
  const [chosen, setActive] = useState(null)
  const { outcome, content, error, failure, metadata = {}, sources = [], videos } = message

  const { html, groups } = useMemo(() => {
    if (!content) return { html: '', groups: [] }
    return outcome ? annotate(render(content)) : { html: render(content), groups: [] }
  }, [content, outcome])

  // React 19 réécrit innerHTML dès que cet objet change d'identité, ce qui
  // effacerait la classe « actif » posée plus bas : il doit rester le même.
  const markup = useMemo(() => ({ __html: html }), [html])

  const notes = outcome?.notes

  // La première citation est montrée d'emblée : c'est elle qui explique la page.
  const active = useMemo(
    () => chosen ?? (groups.length ? { group: 0, ...groups[0][0] } : null),
    [chosen, groups],
  )

  useEffect(() => {
    rootRef.current?.querySelectorAll('.reponse [data-group]').forEach(el => {
      el.classList.toggle('actif', active !== null && Number(el.dataset.group) === active.group)
    })
  }, [active, html])

  const thread = useThread(rootRef, active, notes)

  const reveal = selector => {
    const el = rootRef.current?.querySelector(selector)
    el?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  }

  const onAnswerClick = e => {
    const el = e.target.closest('[data-group]')
    if (!el) return
    const group = Number(el.dataset.group)
    const mark = el.dataset.note
      ? groups[group].find(c => c.note === Number(el.dataset.note))
      : groups[group][0]
    setActive({ group, ...mark })
    requestAnimationFrame(() => reveal(`#${CSS.escape(noteId(mark.note, mark.sentence))}`))
  }

  const onNoteClick = (note, sentence) => {
    const matching = groups
      .map((marks, group) => (marks.some(m => m.note === note && m.sentence === sentence) ? group : -1))
      .filter(group => group >= 0)
    if (!matching.length) return
    // Phrase citée plusieurs fois : chaque clic passe à la citation suivante.
    const same = active?.note === note && active.sentence === sentence
    const next = same ? matching.find(group => group > active.group) ?? matching[0] : matching[0]
    setActive({ group: next, note, sentence })
    requestAnimationFrame(() => reveal(`.phrase[data-group="${next}"]`))
  }

  const prefix = React.useId()
  const noteId = (note, sentence) => `${prefix}-${note}-${sentence}`
  const waiting = pending && !content && (!outcome || outcome.state === 'attente')
  const activeSentences = active ? groups[active.group]?.filter(m => m.note === active.note).map(m => m.sentence) : []

  return (
    <article className="echange" ref={rootRef}>
      <h2 className="question">{question}</h2>

      <div className="reponse">
        {waiting && <Waiting />}
        {error && <p className="constat">{content}</p>}
        {outcome && !waiting && <Status outcome={outcome} onRetry={onRetry} />}
        {!error && html && (
          // Le clic n'est qu'un raccourci : les repères sont de vrais boutons.
          <div className="redaction" onClick={onAnswerClick} dangerouslySetInnerHTML={markup} />
        )}
        {failure && <p className="constat">{failure}</p>}
        {videos?.videos?.length > 0 && <ChatVideos results={videos} />}
        {outcome?.state === 'redige' && metadata.total_time > 0 && (
          <p className="signature">
            {MODELS[outcome.model] || outcome.model}, {t('en', 'in')} {seconds(metadata.total_time)}
          </p>
        )}
        {!outcome && metadata.total_time > 0 && (
          <p className="signature">
            {metadata.rewritten_query && metadata.rewritten_query !== question &&
              `Question reformulée : ${metadata.rewritten_query}. `}
            Réponse en {seconds(metadata.total_time)}
          </p>
        )}
        {outcome?.bm25 && <Rankings outcome={outcome} pending={waiting} />}
      </div>

      <div className="marge">
        {!waiting && notes?.map(note => (
          <MarginNote
            key={note.position}
            note={note}
            ranks={{
              semantic: outcome.semantic && (outcome.semantic.find(r => r.position === note.position)?.rank ?? 0),
              bm25: outcome.bm25.find(r => r.position === note.position)?.rank ?? 0,
            }}
            active={active?.note === note.number ? activeSentences : []}
            idFor={sentence => noteId(note.number, sentence)}
            onSelect={groups.length ? sentence => onNoteClick(note.number, sentence) : null}
          />
        ))}
        {!outcome && sources.map((source, i) => <SourceNote key={i} source={source} />)}
      </div>

      {thread && (
        <svg className="fil" aria-hidden="true">
          <path d={thread} pathLength="1" key={thread} />
        </svg>
      )}
    </article>
  )
}
