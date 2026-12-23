/** Les deux classements côte à côte : par le sens et par les mots (BM25). */

import React, { useState } from 'react'
import { subject } from '../../subjects'

const SHORT = 5

function verdict({ state, semantic, bm25, notes }) {
  if (!semantic) return 'La recherche par le sens passe par le serveur : ici, seuls les mots ont servi.'
  if (state === 'absent') return 'Les passages les plus proches, dont aucun ne contient la réponse :'
  const first = notes[0]
  if (!first) return null
  const rank = bm25.find(r => r.position === first.position)?.rank
  const best = semantic.find(r => r.position === first.position)?.rank
  if (rank === 1 && best === 1) return 'Les deux recherches placent le passage 1 en tête.'
  if (!rank) return 'Chercher les mots de la question n’aurait pas suffi : le passage 1 n’est pas dans les dix premiers.'
  return `Les mots de la question placent le passage 1 au rang ${rank}, leur sens au rang ${best}.`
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
              <span className="classement-titre">{r.title}<small>, partie {r.part}</small></span>
              {r.note && !provisional && <span className="note-numero" title={`Passage ${r.note} de la marge`}>{r.note}</span>}
            </li>
          ))}
          {!results.length && <li>Aucun mot en commun.</li>}
        </ol>
      ) : <p className="classement-vide">En cours</p>}
    </div>
  )
}

export default function Rankings({ outcome, pending }) {
  const [all, setAll] = useState(false)
  const limit = all ? 10 : SHORT
  const { semantic, bm25 } = outcome
  return (
    <section className="classements" aria-label="Classement des passages">
      <h3>{!pending && outcome.notes.length ? 'Où étaient ces passages ?' : 'Classement des passages'}</h3>
      {!pending && <p>{verdict(outcome)}</p>}
      <div className="classements-colonnes">
        {(pending || semantic) && (
          <Column title="Par le sens" detail="embeddings" results={semantic} limit={limit} />
        )}
        <Column title="Par les mots" detail="BM25" results={bm25} limit={limit} provisional={pending} />
      </div>
      {!pending && Math.max(semantic?.length ?? 0, bm25.length) > SHORT && (
        <button type="button" onClick={() => setAll(a => !a)} aria-expanded={all}>
          {all ? 'Voir les 5 premiers' : 'Voir les 10 premiers'}
        </button>
      )}
    </section>
  )
}
