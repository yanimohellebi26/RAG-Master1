/**
 * Une couleur d'intercalaire et un nom lisible par matière.
 *
 * Les clés sont les noms de config.yaml (sans accents). Une matière ajoutée
 * dans config.yaml garde son nom et prend la couleur neutre.
 */

import { t } from '../i18n.js'

const SUBJECTS = {
  'Algorithmique': { label: t('Algorithmique', 'Algorithms'), color: '#3f6fb5' },
  'Analyse Exploratoire de Donnees': { label: t('Analyse de données', 'Data analysis'), color: '#2f8f83' },
  'Cloud & Reseaux': { label: t('Cloud et réseaux', 'Cloud and networks'), color: '#5b9bc4' },
  'Conception Web Avancee': { label: t('Web avancé', 'Advanced web'), color: '#c9764a' },
  'Genie Logiciel': { label: t('Génie logiciel', 'Software engineering'), color: '#8a7a3c' },
  'Intelligence Artificielle': { label: t('Intelligence artificielle', 'Artificial intelligence'), color: '#b5506f' },
  'Logique & Prolog': { label: t('Logique et Prolog', 'Logic and Prolog'), color: '#5a8a4a' },
  'SGBD Graphes': { label: t('Bases graphes', 'Graph databases'), color: '#a0633f' },
  'Systemes de Gestion de Donnees': { label: t('Bases de données', 'Databases'), color: '#4c5f7d' },
  'Systemes Distribues': { label: t('Systèmes distribués', 'Distributed systems'), color: '#7d8a99' },
}

export function subject(name) {
  return SUBJECTS[name] || { label: name, color: '#7d8a99' }
}
