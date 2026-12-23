/**
 * Une couleur d'intercalaire et un nom lisible par matière.
 *
 * Les clés sont les noms de config.yaml (sans accents). Une matière ajoutée
 * dans config.yaml garde son nom et prend la couleur neutre.
 */

const SUBJECTS = {
  'Algorithmique': { label: 'Algorithmique', color: '#3f6fb5' },
  'Analyse Exploratoire de Donnees': { label: 'Analyse de données', color: '#2f8f83' },
  'Cloud & Reseaux': { label: 'Cloud et réseaux', color: '#5b9bc4' },
  'Conception Web Avancee': { label: 'Web avancé', color: '#c9764a' },
  'Genie Logiciel': { label: 'Génie logiciel', color: '#8a7a3c' },
  'Intelligence Artificielle': { label: 'Intelligence artificielle', color: '#b5506f' },
  'Logique & Prolog': { label: 'Logique et Prolog', color: '#5a8a4a' },
  'SGBD Graphes': { label: 'Bases graphes', color: '#a0633f' },
  'Systemes de Gestion de Donnees': { label: 'Bases de données', color: '#4c5f7d' },
  'Systemes Distribues': { label: 'Systèmes distribués', color: '#7d8a99' },
}

export function subject(name) {
  return SUBJECTS[name] || { label: name, color: '#7d8a99' }
}
