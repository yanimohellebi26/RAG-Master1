/**
 * Langue de la démo : t('français', 'English') au plus près du texte.
 *
 * Choix : ?lang=en ou ?lang=fr, sinon le dernier choix, sinon la langue du
 * navigateur. L'application installée (avec serveur) reste en français.
 */
import { DEMO_OFFLINE } from './demo/flags.js'

function detect() {
  if (!DEMO_OFFLINE) return 'fr'
  const asked = new URLSearchParams(window.location.search).get('lang')
  let saved = null
  try {
    if (asked === 'en' || asked === 'fr') localStorage.setItem('langue', asked)
    saved = localStorage.getItem('langue')
  } catch {
    // Stockage refusé : le choix vaut pour cette page seulement.
  }
  const lang = asked || saved || navigator.language || 'fr'
  return lang.toLowerCase().startsWith('fr') ? 'fr' : 'en'
}

export const LANG = detect()
export const t = (fr, en) => (LANG === 'en' ? en : fr)

/** 1er, 2e / 1st, 2nd */
export function ordinal(n) {
  if (LANG === 'fr') return n === 1 ? '1er' : `${n}e`
  const end = n % 100 > 10 && n % 100 < 14 ? 'th' : { 1: 'st', 2: 'nd', 3: 'rd' }[n % 10] || 'th'
  return `${n}${end}`
}

/** La même page dans l'autre langue. */
export function otherLanguage() {
  const url = new URL(window.location.href)
  url.searchParams.set('lang', LANG === 'en' ? 'fr' : 'en')
  return url.href
}
