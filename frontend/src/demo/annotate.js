/**
 * Relie chaque phrase de la réponse à ses citations.
 *
 * Entrée : HTML déjà nettoyé par DOMPurify, avec des repères [2.5] (5e phrase de
 * la note 2). Sortie : le texte qui précède un groupe de repères est enveloppé
 * dans <span class="phrase" data-group="k">, et le groupe devient un bouton par
 * note. Une phrase ne franchit jamais la limite d'un paragraphe ou d'une puce.
 */

import { t } from '../i18n.js'

const BLOCK = /^<\/?(?:p|li|ul|ol|h[1-6]|blockquote|pre|table|thead|tbody|tr|td|th|div|br)\b/i
const MARKS = /\s*((?:\[\d+\.\d+\]\s*)+)/
const ONE = /\[(\d+)\.(\d+)\]/g

function buttons(marks, group) {
  const byNote = new Map()
  for (const [, note, sentence] of marks.matchAll(ONE)) {
    byNote.set(note, [...(byNote.get(note) || []), sentence])
  }
  return [...byNote]
    .map(([note, sentences]) =>
      `<button type="button" class="repere" data-group="${group}" data-note="${note}" ` +
      `data-sentences="${sentences.join(' ')}" aria-label="${t('Voir le passage', 'Show passage')} ${note}">${note}</button>`)
    .join('')
}

/** Renvoie { html, groups } ; groups[k] = [{ note, sentence }]. */
export function annotate(html) {
  const out = []
  const groups = []
  let pending = [] // positions, dans out, des bouts de texte de la phrase en cours

  for (const token of html.split(/(<[^>]+>)/)) {
    if (!token) continue
    if (token.startsWith('<')) {
      if (BLOCK.test(token)) pending = []
      out.push(token)
      continue
    }
    // split avec un groupe capturant : texte, repères, texte, repères…, texte.
    token.split(MARKS).forEach((part, i) => {
      if (i % 2 === 0) {
        // La ponctuation qui suit un repère appartient à la phrase d'avant.
        const lead = i > 0 ? part.match(/^[.,;:!?…]+\s*/)?.[0] ?? '' : ''
        if (lead) out.push(lead)
        const rest = part.slice(lead.length)
        if (rest.trim()) pending.push(out.length)
        if (rest) out.push(rest)
        return
      }
      const group = groups.length
      groups.push([...part.matchAll(ONE)].map(([, n, s]) => ({ note: Number(n), sentence: Number(s) })))
      for (const position of pending) {
        const [, before, text] = out[position].match(/^(\s*)([\s\S]*)$/)
        out[position] = `${before}<span class="phrase" data-group="${group}">${text}</span>`
      }
      pending = []
      out.push(buttons(part, group))
    })
  }
  return { html: out.join(''), groups }
}
