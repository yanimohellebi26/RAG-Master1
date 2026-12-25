/**
 * Layout : en-tête du cahier, panneau des matières (fermé à l'arrivée) et page.
 *
 * Chaque page s'affiche dans <Outlet />. Pour ajouter une page, compléter LINKS.
 */

import { otherLanguage, t } from '../../../i18n.js'
import React, { useEffect, useRef, useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { Moon, SlidersHorizontal, Sun } from 'lucide-react'
import Panel from './Panel'
import { useApp } from '../../../contexts/AppContext'
import { DEMO_OFFLINE } from '../../../demo/flags'
import './Layout.css'

const LINKS = [
  { to: '/', label: 'Questions', end: true },
  { to: '/evaluation', label: t('Évaluation', 'Evaluation') },
  // YouTube, Drive et Gmail demandent un serveur : absents de la démo.
  ...(DEMO_OFFLINE ? [] : [
    { to: '/youtube', label: 'YouTube' },
    { to: '/gdrive', label: 'Drive' },
    { to: '/gmail', label: 'Gmail' },
  ]),
]

export default function Layout() {
  const { theme, toggleTheme, settings } = useApp()
  const [panelOpen, setPanelOpen] = useState(false)
  const toggleRef = useRef(null)
  const { pathname } = useLocation()
  const onChat = pathname === '/'

  useEffect(() => {
    if (!panelOpen) return undefined
    const close = e => {
      if (e.key !== 'Escape') return
      setPanelOpen(false)
      toggleRef.current?.focus()
    }
    window.addEventListener('keydown', close)
    return () => window.removeEventListener('keydown', close)
  }, [panelOpen])

  const filtered = settings.subjects.length
  const nextTheme = theme === 'dark' ? t('clair', 'light') : t('sombre', 'dark')

  return (
    <div className="app">
      <header className="entete">
        <span className="entete-titre">RAG Master 1</span>
        <nav className="entete-nav" aria-label="Pages">
          {LINKS.map(({ to, label, end }) => (
            <NavLink key={to} to={to} end={end} className="entete-lien">{label}</NavLink>
          ))}
        </nav>
        <div className="entete-actions">
          {DEMO_OFFLINE && (
            <a className="entete-bouton" href={otherLanguage()} lang={t('en', 'fr')} hrefLang={t('en', 'fr')} aria-label={t('English', 'Français')}>
              {t('EN', 'FR')}
            </a>
          )}
          {onChat && (
            <button
              ref={toggleRef}
              type="button"
              className="entete-bouton"
              onClick={() => setPanelOpen(open => !open)}
              aria-expanded={panelOpen}
              aria-controls="panneau"
              aria-label={t('Matières et réglages', 'Subjects and settings')}
            >
              <SlidersHorizontal size={18} aria-hidden="true" />
              <span className="entete-bouton-texte">{t('Matières', 'Subjects')}</span>
              {filtered > 0 && <span className="entete-compte">{filtered}</span>}
            </button>
          )}
          <button type="button" className="entete-bouton" onClick={toggleTheme} aria-label={t(`Passer en thème ${nextTheme}`, `Switch to the ${nextTheme} theme`)}>
            {theme === 'dark' ? <Sun size={18} aria-hidden="true" /> : <Moon size={18} aria-hidden="true" />}
          </button>
        </div>
      </header>
      {onChat && panelOpen && <Panel onClose={() => setPanelOpen(false)} />}
      <Outlet />
    </div>
  )
}
