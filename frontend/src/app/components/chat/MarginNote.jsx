/** Notes de la marge : passage cité (démo) ou simple source (API Flask). */

import { ordinal, t } from '../../../i18n.js'
import React, { useState } from 'react'
import { subject } from '../../subjects'

/** Phrases à montrer : celles citées et leurs voisines, ou tout le passage. */
function visibleSentences(note, whole) {
  if (whole) return note.sentences.map((_, i) => i + 1)
  const kept = new Set()
  for (const s of note.cited) {
    kept.add(s)
    if (note.cited.length < 3 && s > 1) kept.add(s - 1)
  }
  return [...kept].sort((a, b) => a - b)
}

export default function MarginNote({ note, ranks, active, idFor, onSelect }) {
  const [whole, setWhole] = useState(false)
  const { label, color } = subject(note.matiere)
  const shown = visibleSentences(note, whole)

  return (
    <section className="note" style={{ '--matiere': color }} aria-label={`Passage ${note.number}`}>
      <h3>
        <span className="note-numero">{note.number}</span>
        <a href={note.url} target="_blank" rel="noopener noreferrer">{note.title}</a>
      </h3>
      <p className="note-matiere">{label}</p>
      <p className="note-texte" lang="fr">
        {shown.map((s, i) => {
          const { start, end } = note.sentences[s - 1]
          const text = note.text.slice(start, end)
          const gap = i === 0 ? s > 1 : s > shown[i - 1] + 1
          const newLine = whole && i > 0 && note.text.slice(note.sentences[s - 2].end, start).includes('\n')
          const cited = note.cited.includes(s)
          return (
            <React.Fragment key={s}>
              {newLine && <br />}
              {gap && '[…] '}
              {cited ? (
                <mark
                  id={idFor(s)}
                  className={`note-phrase${active.includes(s) || !onSelect ? ' actif' : ''}`}
                  {...(onSelect && {
                    role: 'button',
                    tabIndex: 0,
                    onClick: () => onSelect(s),
                    onKeyDown: e => {
                      if (e.key !== 'Enter' && e.key !== ' ') return
                      e.preventDefault()
                      onSelect(s)
                    },
                  })}
                >
                  {text}
                </mark>
              ) : text}{' '}
            </React.Fragment>
          )
        })}
      </p>
      <p className="note-pied">
        <span>
          {ranks.semantic !== null && `${ranks.semantic ? ordinal(ranks.semantic) : t('Non classé', 'Not ranked')} ${t('par le sens', 'by meaning')}, `}
          {ranks.bm25 ? `${ordinal(ranks.bm25)} ${t('par les mots', 'by words')}` : t('au-delà du 10e par les mots', 'beyond the 10th by words')}
        </span>
        <button type="button" onClick={() => setWhole(w => !w)} aria-expanded={whole}>
          {whole ? t('Réduire', 'Show less') : t('Tout le passage', 'Whole passage')}
        </button>
      </p>
    </section>
  )
}

export function SourceNote({ source }) {
  const { label, color } = subject(source.matiere)
  return (
    <section className="note" style={{ '--matiere': color }}>
      <h3>{source.filename}</h3>
      <p className="note-matiere">{label}{source.doc_type && `, ${source.doc_type}`}</p>
    </section>
  )
}
