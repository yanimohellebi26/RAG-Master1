/**
 * Panel : filtre par matière et, hors démo, réglages du pipeline RAG.
 */

import { t } from '../../../i18n.js'
import React from 'react'
import { X } from 'lucide-react'
import { useApp } from '../../../contexts/AppContext'
import { DEMO_OFFLINE } from '../../../demo/flags'
import { subject } from '../../subjects'

const PIPELINE = [
  ['enableRewrite', 'Reformuler la question'],
  ['enableHybrid', 'Recherche hybride (sens et mots)'],
  ['enableRerank', 'Reclasser les passages avec le modèle'],
  ['enableCompress', 'Compresser les passages'],
]

function PipelineSettings() {
  const { config, settings, updateSettings } = useApp()
  return (
    <>
      <fieldset className="panneau-groupe">
        <legend>Recherche</legend>
        {PIPELINE.map(([key, label]) => (
          <label key={key} className="panneau-ligne">
            <input
              type="checkbox"
              checked={settings[key]}
              onChange={e => updateSettings({ [key]: e.target.checked })}
            />
            {label}
          </label>
        ))}
        <label className="panneau-ligne">
          Passages donnés au modèle : {settings.nbSources}
          <input
            type="range"
            min="2"
            max="30"
            value={settings.nbSources}
            onChange={e => updateSettings({ nbSources: Number(e.target.value) })}
          />
        </label>
      </fieldset>
      <fieldset className="panneau-groupe">
        <legend>Outils Copilot</legend>
        {config.copilot_available ? (
          <>
            {!config.copilot_ready && <p>SDK installé, compte non connecté.</p>}
            <select
              aria-label="Modèle Copilot"
              value={settings.copilotModel}
              onChange={e => updateSettings({ copilotModel: e.target.value })}
            >
              {config.copilot_models.map(name => <option key={name} value={name}>{name}</option>)}
            </select>
          </>
        ) : (
          <p>SDK absent. Pour l’ajouter : <code>pip install github-copilot-sdk</code></p>
        )}
      </fieldset>
    </>
  )
}

export default function Panel({ onClose }) {
  const { config, settings, updateSettings } = useApp()
  if (!config) return null

  const toggle = name => updateSettings({
    subjects: settings.subjects.includes(name)
      ? settings.subjects.filter(s => s !== name)
      : [...settings.subjects, name],
  })

  return (
    <aside id="panneau" className="panneau" aria-label={t('Matières et réglages', 'Subjects and settings')}>
      <div className="panneau-tete">
        <h2>{t('Chercher dans', 'Search in')}</h2>
        <button type="button" className="entete-bouton" onClick={onClose} aria-label={t('Fermer le panneau', 'Close the panel')}>
          <X size={18} aria-hidden="true" />
        </button>
      </div>
      <div className="panneau-matieres">
        <label className="intercalaire">
          <input
            type="checkbox"
            checked={settings.subjects.length === 0}
            onChange={() => updateSettings({ subjects: [] })}
          />
          <span>{t('Toutes les matières', 'All subjects')}</span>
        </label>
        {config.subjects.map(name => {
          const { label, color } = subject(name)
          return (
            <label key={name} className="intercalaire" style={{ '--matiere': color }}>
              <input
                type="checkbox"
                checked={settings.subjects.includes(name)}
                onChange={() => toggle(name)}
              />
              <span>{label}</span>
            </label>
          )
        })}
      </div>
      {!DEMO_OFFLINE && <PipelineSettings />}
    </aside>
  )
}
