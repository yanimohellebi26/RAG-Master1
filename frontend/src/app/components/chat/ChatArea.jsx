/**
 * La page du cahier : questions et réponses à droite de la marge rouge, passages
 * cités dans la marge, zone de saisie en bas.
 */

import React, { useEffect, useRef, useState } from 'react'
import { useChat } from '../../../contexts/ChatContext'
import { useApp } from '../../../contexts/AppContext'
import { DEMO_OFFLINE, REPO_URL } from '../../../demo/flags'
import SaveToNotionButton from '../ui/SaveToNotionButton'
import Exchange from './Exchange'
import './ChatArea.css'

const LOCAL_EXAMPLES = [
  { question: 'Quelle est la complexité du tri fusion ?' },
  { question: "Expliquer l'unification en Prolog" },
  { question: "Qu'est-ce que le patron MVC ?" },
  { question: 'Quelle différence entre apprentissage supervisé et non supervisé ?' },
]

function Welcome({ demo, onAsk }) {
  return (
    <section className="accueil">
      <h1>Posez une question, la réponse cite le cours</h1>
      <p className="accueil-texte">
        {demo
          ? `Le cours, ici : ${demo.num_articles} articles de Wikipédia sur les 10 matières du master. Chaque phrase de la réponse renvoie au passage qui la prouve.`
          : 'La réponse est rédigée à partir de vos documents indexés, et ses sources sont notées dans la marge.'}
      </p>
      <ul className="exemples">
        {(demo?.suggestions || LOCAL_EXAMPLES).map(({ question, note }) => (
          <li key={question}>
            {note && <p className="exemple-note">{note}</p>}
            <button type="button" onClick={() => onAsk(question)}>{question}</button>
          </li>
        ))}
      </ul>
    </section>
  )
}

export default function ChatArea({ onOpenCopilot }) {
  const { messages, sendMessage, clearMessages, isStreaming } = useChat()
  const { config } = useApp()
  const [input, setInput] = useState('')
  const lastRef = useRef(null)
  const textareaRef = useRef(null)
  const count = messages.length

  // Une nouvelle question se place en haut de la page.
  useEffect(() => {
    if (count) lastRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [count])

  useEffect(() => {
    const el = textareaRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 144)}px`
  }, [input])

  const ask = question => {
    if (question.trim() && !isStreaming) sendMessage(question.trim())
  }

  const submit = e => {
    e.preventDefault()
    if (!input.trim() || isStreaming) return
    ask(input)
    setInput('')
  }

  const exchanges = []
  for (let i = 0; i < count; i += 2) exchanges.push([messages[i], messages[i + 1]])
  const last = messages[count - 1]

  return (
    <main className="cahier">
      <div className="cahier-defile">
        <div className="feuille">
          {count === 0 && <Welcome demo={config?.demo} onAsk={ask} />}
          {exchanges.map(([question, answer], i) => (
            <div key={question.timestamp} ref={i === exchanges.length - 1 ? lastRef : null}>
              <Exchange
                question={question.content}
                message={answer}
                pending={isStreaming && i === exchanges.length - 1}
                onRetry={() => ask(question.content)}
              />
            </div>
          ))}
          {!DEMO_OFFLINE && last?.role === 'assistant' && !isStreaming && (
            <div className="outils">
              <button type="button" className="btn btn-secondary btn-sm" onClick={onOpenCopilot}>
                Outils Copilot
              </button>
              <SaveToNotionButton messages={messages} sources={last.sources || []} subjects={[]} />
            </div>
          )}
        </div>
      </div>

      <div className="saisie">
        <form onSubmit={submit}>
          <textarea
            ref={textareaRef}
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={e => {
              if (e.key === 'Enter' && !e.shiftKey) submit(e)
            }}
            placeholder="Votre question"
            aria-label="Votre question"
            maxLength={DEMO_OFFLINE ? 500 : undefined}
            rows={1}
          />
          <button type="submit" className="demander" disabled={!input.trim() || isStreaming}>
            Demander
          </button>
        </form>
        <p className="saisie-pied">
          {count > 0 && (
            <button type="button" className="effacer" onClick={clearMessages} disabled={isStreaming}>
              Effacer la page
            </button>
          )}
          {DEMO_OFFLINE && (
            <span>
              Textes :{' '}
              <a href={`${REPO_URL}/blob/main/evaluation/corpus/README.md`} target="_blank" rel="noopener noreferrer">Wikipédia</a>
              {', '}
              <a href="https://creativecommons.org/licenses/by-sa/4.0/deed.fr" target="_blank" rel="noopener noreferrer">CC BY-SA 4.0</a>
              . <a href={REPO_URL} target="_blank" rel="noopener noreferrer">Code source</a>
            </span>
          )}
        </p>
      </div>
    </main>
  )
}
