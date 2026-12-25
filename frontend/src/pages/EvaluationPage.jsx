/**
 * Page Évaluation : banc d'essai public (80 questions, 4 variantes).
 *
 * Les nombres viennent de src/demo/data/benchmark.json, écrit par
 * scripts/export_demo.py depuis evaluation/results/. Hors démo, la page permet
 * aussi d'évaluer ses propres cours (API Flask).
 */

import { LANG, ordinal, t } from '../i18n.js'
import React, { useEffect, useState } from 'react'
import benchmark from '../demo/data/benchmark.json'
import { subject } from '../app/subjects'
import { ANSWER_COLUMNS, SEARCH_COLUMNS, decimal, percent, percentCell } from '../demo/results'
import { DEMO_OFFLINE, REPO_URL } from '../demo/flags'
import { fetchLatestEval, runEvaluation } from '../services/api'
import './EvaluationPage.css'

const NAMES = {
  sans_recherche: t('Sans recherche', 'No search'),
  bm25: t('Par les mots (BM25)', 'By words (BM25)'),
  semantique: t('Par le sens', 'By meaning'),
  hybride: t('Hybride', 'Hybrid'),
}
const ROWS_EN = {
  bm25: 'BM25 only',
  semantique: 'Semantic only (MMR)',
  similarite: 'Semantic, plain similarity',
  hybride: 'Hybrid (BM25 + MMR)',
  sans_recherche: 'LLM without search',
}
const COMPARED = ['semantique', 'hybride', 'bm25']
const TICKS = [0, 25, 50, 75, 100]

/** Moyenne (point) et intervalle à 95 % (trait), une ligne par variante. */
function Intervals({ title, note, rows }) {
  return (
    <figure className="intervalles">
      <figcaption>
        <h3>{title}</h3>
        <p>{note}</p>
      </figcaption>
      <div className="intervalles-corps">
        {rows.map(({ id, summary, best }) => (
          <div key={id} className={`intervalle${best ? ' meilleur' : ''}`} title={`${NAMES[id]}${t(' : ', ': ')}${percentCell(summary)}`}>
            <span className="intervalle-nom">{NAMES[id]}</span>
            <span className="intervalle-axe" aria-hidden="true">
              <span
                className="intervalle-trait"
                style={{ left: `${summary.low}%`, width: `${summary.high - summary.low}%` }}
              />
              <span className="intervalle-point" style={{ left: `${summary.mean}%` }} />
            </span>
            <span className="intervalle-valeur">
              <strong>{percent(decimal(summary.mean))}</strong>
              <small>{decimal(summary.low)} {t('à', 'to')} {decimal(summary.high)}</small>
            </span>
          </div>
        ))}
        <div className="intervalle graduations" aria-hidden="true">
          <span className="intervalle-axe">
            {TICKS.map(t => <span key={t} style={{ left: `${t}%` }}>{t}</span>)}
          </span>
        </div>
      </div>
    </figure>
  )
}

/** « 48,3 % [35,0 ; 61,7] » : l'intervalle passe à la ligne en bloc s'il manque de place. */
function Cell({ text }) {
  const [value, interval] = text.split(' [')
  return (
    <span className="cellule">
      <span>{value}</span>{interval && <>{' '}<span>[{interval}</span></>}
    </span>
  )
}

function Table({ caption, first, columns, rows }) {
  return (
    <div className="tableau">
      <table>
        <caption>{caption}</caption>
        <thead>
          <tr>
            <th scope="col">{first}</th>
            {columns.map(([key, label]) => <th key={key} scope="col">{label}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map(row => (
            <tr key={row.id}>
              <th scope="row">{row.label}</th>
              {columns.map(([key, label, format]) => <td key={key} data-colonne={label}><Cell text={format(row[key])} /></td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

const FILTERS = [
  ['toutes', t('Toutes', 'All'), () => true],
  ['ecart', t('Où les mots ratent le bon passage', 'Where words miss the right passage'), q => q.answerable && !q.ranks.bm25],
  ['hybride', t('Où l’hybride recule', 'Where hybrid does worse'), q => q.answerable && (q.ranks.hybride ?? 99) > (q.ranks.semantique ?? 99)],
  ['absentes', t('Sans réponse dans le cours', 'No answer in the course'), q => !q.answerable],
]

const rankText = rank => (rank ? ordinal(rank) : t('au-delà du 10e', 'beyond the 10th'))
const gradeText = grade => (grade == null ? t('non mesurée', 'not measured') : percent(Math.round(100 * grade)))

function Question({ q }) {
  return (
    <details className="cas" style={{ '--matiere': subject(q.matiere).color }}>
      <summary>
        <span className="cas-question" lang="fr">{q.question.replace(/ ([?!:;»])/g, '\u00a0$1')}</span>
        <span className="cas-rangs">
          {q.answerable
            ? COMPARED.map(id => (
              <span key={id} className={q.ranks[id] === 1 ? 'premier' : undefined}>
                <small>{{ semantique: t('sens', 'meaning'), hybride: t('hybride', 'hybrid'), bm25: t('mots', 'words') }[id]}</small> {q.ranks[id] ?? '–'}
              </span>
            ))
            : <span className="cas-absente">{t('sans réponse', 'no answer')}</span>}
        </span>
      </summary>
      <div className="cas-detail">
        {q.answerable ? (
          <>
            <p><strong>{t('Réponse attendue.', 'Expected answer.')}</strong> <span lang="fr">{q.expected}</span></p>
            <blockquote lang="fr">
              <mark>{q.passage}</mark>
              <footer><a href={q.url} target="_blank" rel="noopener noreferrer">{q.title}</a>, {subject(q.matiere).label}</footer>
            </blockquote>
            <p>
              <strong>{t('Rang du passage.', 'Rank of the passage.')}</strong>{' '}
              {COMPARED.map(id => `${NAMES[id]}${t(' : ', ': ')}${rankText(q.ranks[id])}`).join('. ')}.
            </p>
            <p>
              <strong>{t('Complétude des réponses.', 'Completeness of the answers.')}</strong>{' '}
              {Object.entries(q.grades).map(([id, g]) => `${NAMES[id]}${t(' : ', ': ')}${gradeText(g)}`).join('. ')}.
            </p>
          </>
        ) : (
          <p>
            <strong>{t('Le cours ne contient pas la réponse.', 'The course does not hold the answer.')}</strong>{' '}
            {Object.entries(q.grades)
              .map(([id, g]) => `${NAMES[id]}${t(' : ', ': ')}${g == null ? t('non mesuré', 'not measured') : g ? t('l’assistant le dit', 'the assistant says so') : t('l’assistant ne le dit pas', 'the assistant does not say so')}`)
              .join('. ')}.
          </p>
        )}
      </div>
    </details>
  )
}

/** Hors démo : la même notation, sur les documents indexés par l'utilisateur. */
function OwnCourses() {
  const [results, setResults] = useState(null)
  const [state, setState] = useState('repos')

  useEffect(() => {
    // Les résultats d'avant la notation 2 ne sont pas comparables : ignorés.
    fetchLatestEval()
      .then(data => data.scoring_version >= 2 && setResults(data))
      .catch(() => {})
  }, [])

  const run = async () => {
    setState('en cours')
    try {
      setResults(await runEvaluation())
      setState('repos')
    } catch (err) {
      setState(`L’évaluation a échoué : ${err.message}`)
    }
  }
  const pct = v => (v == null ? 'non mesurée' : `${decimal(100 * v)} %`)

  return (
    <section>
      <h2>Vos propres cours</h2>
      <p>13 questions générales, posées à l’index de vos documents avec les réglages de l’application.</p>
      <button type="button" className="btn btn-primary" onClick={run} disabled={state === 'en cours'}>
        {state === 'en cours' ? 'Évaluation en cours, quelques minutes' : 'Lancer l’évaluation'}
      </button>
      {state !== 'repos' && state !== 'en cours' && <p role="alert">{state}</p>}
      {results && (
        <p>
          Le {results.timestamp?.slice(0, 10)}, sur {results.total_questions} questions : complétude{' '}
          {pct(results.avg_completeness)}, fidélité {pct(results.avg_faithfulness)}, pertinence {pct(results.avg_relevance)}.
        </p>
      )}
    </section>
  )
}

export default function EvaluationPage() {
  const [filter, setFilter] = useState('toutes')
  const shown = benchmark.questions.filter(FILTERS.find(([id]) => id === filter)[2])
  const search = id => benchmark.searches.find(s => s.id === id)
  const answer = id => benchmark.answers.find(a => a.id === id)

  return (
    <main className="evaluation">
      <div className="evaluation-page">
        <h1>{t('La recherche hybride ne gagne pas', 'Hybrid search does not win')}</h1>
        <p className="evaluation-chapeau">
          {t(
            `${benchmark.questions.length} questions posées à ${benchmark.answers.length} variantes de l’assistant, sur un corpus public. Combiner mots et sens fait mieux que les mots seuls, mais classe le bon passage moins haut que le sens seul. Avec ${benchmark.top_k} passages fournis au modèle, les deux donnent des réponses aussi complètes.`,
            `${benchmark.questions.length} questions in French, put to ${benchmark.answers.length} versions of the assistant on a public corpus. Combining words and meaning beats words alone, but ranks the right passage lower than meaning alone. With ${benchmark.top_k} passages given to the model, both give equally complete answers.`,
          )}
        </p>

        <div className="evaluation-figures">
          <Intervals
            title={t('Le bon passage arrive en tête', 'The right passage comes first')}
            note={t(`Part des ${benchmark.answerable} questions où il est classé premier`, `Share of the ${benchmark.answerable} questions where it is ranked first`)}
            rows={COMPARED.map(id => ({ id, summary: search(id).recall_1, best: id === 'semantique' }))}
          />
          <Intervals
            title={t('La réponse est complète', 'The answer is complete')}
            note={t(`Complétude moyenne sur les mêmes ${benchmark.answerable} questions`, `Average completeness on the same ${benchmark.answerable} questions`)}
            rows={[...COMPARED, 'sans_recherche'].map(id => ({ id, summary: answer(id).completeness, best: false }))}
          />
        </div>
        <p className="evaluation-legende">
          {t(
            'Point : moyenne. Trait : intervalle de confiance à 95 %. Sans recherche, le modèle répond déjà bien : il connaît sans doute Wikipédia.',
            'Dot: average. Line: 95% confidence interval. Without any search the model already answers well: it probably knows Wikipedia.',
          )}
        </p>

        <h2>{t('Tous les résultats', 'All results')}</h2>
        <Table
          caption={t(`Recherche, sur ${benchmark.answerable} questions avec passage annoté`, `Search, on ${benchmark.answerable} questions with an annotated passage`)}
          first={t('Recherche', 'Search')}
          columns={SEARCH_COLUMNS}
          rows={benchmark.searches.map(s => ({ ...s, label: t(s.label, ROWS_EN[s.id]) }))}
        />
        <Table
          caption={t(`Réponses de ${benchmark.chat_model}, notées par ${benchmark.judge_model}`, `Answers by ${benchmark.chat_model}, graded by ${benchmark.judge_model}`)}
          first={t('Variante', 'Version')}
          columns={ANSWER_COLUMNS}
          rows={benchmark.answers.map(a => ({ ...a, label: t(a.label, ROWS_EN[a.id]) }))}
        />
        <p>
          {t(
            `Rappel@k : part des questions dont le bon passage est dans les k premiers. MRR : moyenne de 1/rang. L’absence signalée porte sur les ${benchmark.unanswerable} questions sans réponse dans le corpus.`,
            `Recall@k: share of questions whose right passage is in the first k. MRR: average of 1/rank. Absence reported covers the ${benchmark.unanswerable} questions the corpus cannot answer.`,
          )}
        </p>

        <h2>{t('Ce que ces chiffres ne disent pas', 'What these figures do not say')}</h2>
        <p>
          {t(
            'Le juge et le modèle évalué sont tous deux des Gemini : ils peuvent partager les mêmes erreurs. Les questions ont été écrites par un agent IA et contrôlées par script, pas par un enseignant.',
            'The judge and the model it grades are both Gemini, so they may share the same errors. The questions were written by an AI agent and checked by a script, not by a teacher. They are in French: nothing here measures questions asked in English.',
          )}{' '}
          <a href={`${REPO_URL}#évaluation`} target="_blank" rel="noopener noreferrer">{t('Méthode, données brutes et commandes', 'Method, raw data and commands (in French)')}</a>.
        </p>

        <h2>{t('Question par question', 'Question by question')}</h2>
        <p>
          {t(
            'À droite, le rang du bon passage dans chaque recherche ; un tiret s’il n’est pas dans les dix premiers.',
            'On the right, the rank of the right passage in each search; a dash if it is not in the first ten.',
          )}
        </p>
        <div className="filtres" role="group" aria-label={t('Filtrer les questions', 'Filter the questions')}>
          {FILTERS.map(([id, label, keep]) => (
            <button key={id} type="button" aria-pressed={filter === id} onClick={() => setFilter(id)}>
              {label} ({benchmark.questions.filter(keep).length})
            </button>
          ))}
        </div>
        <div className="liste-cas">
          {shown.map(q => <Question key={q.id} q={q} />)}
        </div>

        {!DEMO_OFFLINE && <OwnCourses />}
        <p className="evaluation-pied">
          {t('Passages :', 'Passages:')}{' '}
          <a href={`${REPO_URL}/blob/main/evaluation/corpus/README.md`} target="_blank" rel="noopener noreferrer">{t('Wikipédia', 'Wikipedia')}</a>,{' '}
          <a href={`https://creativecommons.org/licenses/by-sa/4.0/deed.${LANG}`} target="_blank" rel="noopener noreferrer">CC BY-SA 4.0</a>.
        </p>
      </div>
    </main>
  )
}
