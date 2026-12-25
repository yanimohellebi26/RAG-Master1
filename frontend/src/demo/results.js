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
