/** Nombres du banc d'essai, écrits comme dans evaluation/results/TABLEAUX.md. */

export const decimal = (value, digits = 1) => value.toFixed(digits).replace('.', ',')

/** « 48,3 % [35,0 ; 61,7] » */
export function percentCell(summary) {
  if (!summary) return '—'
  return `${decimal(summary.mean)} % [${decimal(summary.low)} ; ${decimal(summary.high)}]`
}

/** « 0,596 [0,491 ; 0,698] » */
export function mrrCell({ mean, low, high }) {
  return `${decimal(mean, 3)} [${decimal(low, 3)} ; ${decimal(high, 3)}]`
}

export const SEARCH_COLUMNS = [
  ['recall_1', 'Rappel@1', percentCell],
  ['recall_3', 'Rappel@3', percentCell],
  ['recall_5', 'Rappel@5', percentCell],
  ['recall_10', 'Rappel@10', percentCell],
  ['mrr', 'MRR@10', mrrCell],
]

export const ANSWER_COLUMNS = [
  ['completeness', 'Complétude', percentCell],
  ['faithfulness', 'Fidélité au contexte', percentCell],
  ['flag', 'Absence signalée', percentCell],
]
