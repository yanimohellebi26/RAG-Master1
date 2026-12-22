import { test } from 'node:test'
import assert from 'node:assert/strict'

import { latexToText } from '../src/demo/latex.js'

const CASES = [
  [String.raw`Le tri fusion est en $O(n \log n)$.`, 'Le tri fusion est en O(n log n).'],
  [String.raw`hauteur $\log n$, pire cas $O(n^2)$`, 'hauteur log n, pire cas O(n²)'],
  [String.raw`$\log_2(n)$ niveaux`, 'log₂(n) niveaux'],
  [String.raw`$$T(n) = 2T\left(\frac{n}{2}\right) + O(n)$$`, 'T(n) = 2T(n/2) + O(n)'],
  [String.raw`\(\Theta(n^{k+1})\) et \[a \leq b\]`, 'Θ(n^(k+1)) et a ≤ b'],
  [String.raw`$\frac{n(n-1)}{2}$`, '(n(n-1))/2'],
  [String.raw`$\{X \mapsto \text{pierre}\}$`, '{X mapsto pierre}'],
  ['$n$ éléments', 'n éléments'],
]

for (const [input, expected] of CASES) {
  test(`${input} -> ${expected}`, () => assert.equal(latexToText(input), expected))
}

test('le code et les montants ne changent pas', () => {
  for (const text of [
    '`echo $HOME$PATH`',
    '```sh\nx=$a; y=$b\n```',
    'entre $5 et $10',
    'entre 5 $ et 10 $',
    'un seul $ isolé',
  ]) assert.equal(latexToText(text), text)
})

test('texte vide ou absent', () => {
  assert.equal(latexToText(undefined), '')
  assert.equal(latexToText(''), '')
})
