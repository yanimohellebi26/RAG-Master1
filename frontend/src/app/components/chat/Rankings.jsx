/** Les deux classements côte à côte : par le sens et par les mots (BM25). */

import { t } from '../../../i18n.js'
import React, { useState } from 'react'
import { subject } from '../../subjects'

const SHORT = 5

function verdict({ state, semantic, bm25, notes }) {
  if (!semantic) return t('La recherche par le sens passe par le serveur : ici, seuls les mots ont servi.', 'Search by meaning runs on the server: here, only the words were used.')
  if (state === 'absent') return t('Les passages les plus proches, dont aucun ne contient la réponse :', 'The closest passages, none of which holds the answer:')
  const first = notes[0]
  if (!first) return null
  const rank = bm25.find(r => r.position === first.position)?.rank
  const best = semantic.find(r => r.position === first.position)?.rank
  if (rank === 1 && best === 1) return t('Les deux recherches placent le passage 1 en tête.', 'Both searches put passage 1 first.')
  if (!rank) return t('Chercher les mots de la question n’aurait pas suffi : le passage 1 n’est pas dans les dix premiers.', 'Searching for the words of the question would not have been enough: passage 1 is not in the first ten.')
  return t(`Les mots de la question placent le passage 1 au rang ${rank}, leur sens au rang ${best}.`, `The words of the question put passage 1 at rank ${rank}, their meaning at rank ${best}.`)
}

function Column({ title, detail, results, limit, provisional }) {
  return (
    <div className="classement">
      <h4>{title} <span>{detail}</span></h4>
      {results ? (
        <ol>
          {results.slice(0, limit).map(r => (
            <li key={r.position} className={r.note && !provisional ? 'retenu' : undefined} style={{ '--matiere': subject(r.matiere).color }}>
              <span className="classement-rang">{r.rank}</span>
              <span className="classement-titre">{r.title}<small>, {t('partie', 'part')} {r.part}</small></span>
              {r.note && !provisional && <span className="note-numero" title={t(`Passage ${r.note} de la marge`, `Passage ${r.note} in the margin`)}>{r.note}</span>}
            </li>
          ))}
          {!results.length && <li>{t('Aucun mot en commun.', 'No word in common.')}</li>}
        </ol>
      ) : <p className="classement-vide">{t('En cours', 'Searching')}</p>}
    </div>
  )
}

export default function Rankings({ outcome, pending }) {
  const [all, setAll] = useState(false)
  const limit = all ? 10 : SHORT
  const { semantic, bm25 } = outcome
  return (
    <section className="classements" aria-label={t('Classement des passages', 'Passage rankings')}>
      <h3>{!pending && outcome.notes.length ? t('Où étaient ces passages ?', 'Where were these passages?') : t('Classement des passages', 'Passage rankings')}</h3>
      {!pending && <p>{verdict(outcome)}</p>}
      <div className="classements-colonnes">
        {(pending || semantic) && (
          <Column title={t('Par le sens', 'By meaning')} detail="embeddings" results={semantic} limit={limit} />
        )}
        <Column title={t('Par les mots', 'By words')} detail="BM25" results={bm25} limit={limit} provisional={pending} />
      </div>
      {!pending && Math.max(semantic?.length ?? 0, bm25.length) > SHORT && (
        <button type="button" onClick={() => setAll(a => !a)} aria-expanded={all}>
          {all ? t('Voir les 5 premiers', 'Show the first 5') : t('Voir les 10 premiers', 'Show the first 10')}
        </button>
      )}
    </section>
  )
}
