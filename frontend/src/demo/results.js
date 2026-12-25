/** Nombres du banc d'essai, écrits comme dans evaluation/results/TABLEAUX.md. */

import { t } from '../i18n.js'

export const decimal = (value, digits = 1) => value.toFixed(digits).replace('.', t(',', '.'))
/** « 35 % » / “35%” */
export const percent = value => `${value}${t(' %', '%')}`
const SEP = t(' ; ', ', ')

/** « 48,3 % [35,0 ; 61,7] » */
export function percentCell(summary) {
  if (!summary) return '—'
  return `${percent(decimal(summary.mean))} [${decimal(summary.low)}${SEP}${decimal(summary.high)}]`
}

/** « 0,596 [0,491 ; 0,698] » */
export function mrrCell({ mean, low, high }) {
  return `${decimal(mean, 3)} [${decimal(low, 3)}${SEP}${decimal(high, 3)}]`
}

/** « 1,49 $ » / “$1.49” */
export const dollars = value => t(`${decimal(value, 2)} $`, `$${decimal(value, 2)}`)

/** Durée, jetons et coût d'une question : cellules « 1,03 s », lignes de TABLEAUX.md. */
export const USAGE_COLUMNS = [
  ['median', t('Médiane', 'Median')],
  ['mean', t('Moyenne', 'Mean')],
  ['p95', t('95e centile', '95th percentile')],
  ['max', 'Maximum'],
].map(([key, label]) => [key, label, text => text])

export const usageRow = row => ({
  id: row.id,
  label: row.label,
  ...Object.fromEntries(USAGE_COLUMNS.map(([key]) => [
    key, row.unit === ' $' ? dollars(row[key]) : decimal(row[key], row.digits) + row.unit,
  ])),
})

/** Range les valeurs par tranches de `step`, de 0 à `max` : une liste par tranche. */
export function bins(items, value, { step, max }) {
  const columns = Array.from({ length: Math.round(max / step) }, () => [])
  for (const item of items) {
    columns[Math.min(columns.length - 1, Math.floor(value(item) / step + 1e-9))].push(item)
  }
  return columns
}

export const SEARCH_COLUMNS = [
  ['recall_1', t('Rappel', 'Recall') + '@1', percentCell],
  ['recall_3', t('Rappel', 'Recall') + '@3', percentCell],
  ['recall_5', t('Rappel', 'Recall') + '@5', percentCell],
  ['recall_10', t('Rappel', 'Recall') + '@10', percentCell],
  ['mrr', 'MRR@10', mrrCell],
]

export const ANSWER_COLUMNS = [
  ['completeness', t('Complétude', 'Completeness'), percentCell],
  ['faithfulness', t('Fidélité au contexte', 'Faithfulness to context'), percentCell],
  ['flag', t('Absence signalée', 'Absence reported'), percentCell],
]
