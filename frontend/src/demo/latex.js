/**
 * Formules LaTeX -> texte lisible : « $O(n \log n)$ » devient « O(n log n) ».
 *
 * L'interface n'embarque pas de moteur de formules, et le modèle en écrit
 * parfois malgré la consigne. Seules les paires $...$, $$...$$, \(...\) et
 * \[...\] sont touchées ; le code (`...` et ```...```) et les montants
 * (« 5 $ ou 10 $ ») restent tels quels.
 */

const SYMBOLS = {
  times: '×', cdot: '·', div: '÷', pm: '±', ast: '∗',
  le: '≤', leq: '≤', ge: '≥', geq: '≥', ne: '≠', neq: '≠', approx: '≈', equiv: '≡', sim: '~',
  to: '→', rightarrow: '→', leftarrow: '←', Rightarrow: '⇒', implies: '⇒', iff: '⇔',
  infty: '∞', sum: 'Σ', prod: '∏', int: '∫', partial: '∂', nabla: '∇', sqrt: '√',
  in: '∈', notin: '∉', subset: '⊂', subseteq: '⊆', cup: '∪', cap: '∩', emptyset: '∅',
  forall: '∀', exists: '∃', neg: '¬', lnot: '¬', land: '∧', wedge: '∧', lor: '∨', vee: '∨',
  lfloor: '⌊', rfloor: '⌋', lceil: '⌈', rceil: '⌉', dots: '…', ldots: '…', cdots: '…',
  alpha: 'α', beta: 'β', gamma: 'γ', delta: 'δ', epsilon: 'ε', varepsilon: 'ε', eta: 'η',
  theta: 'θ', lambda: 'λ', mu: 'μ', pi: 'π', rho: 'ρ', sigma: 'σ', tau: 'τ', phi: 'φ', omega: 'ω',
  Gamma: 'Γ', Delta: 'Δ', Theta: 'Θ', Lambda: 'Λ', Sigma: 'Σ', Phi: 'Φ', Omega: 'Ω',
  left: '', right: '', quad: ' ', qquad: ' ', displaystyle: '', limits: '',
}

const SUPERSCRIPT = { 0: '⁰', 1: '¹', 2: '²', 3: '³', 4: '⁴', 5: '⁵', 6: '⁶', 7: '⁷', 8: '⁸', 9: '⁹', '-': '⁻', n: 'ⁿ' }
const SUBSCRIPT = { 0: '₀', 1: '₁', 2: '₂', 3: '₃', 4: '₄', 5: '₅', 6: '₆', 7: '₇', 8: '₈', 9: '₉', '-': '₋' }

function script(content, table, mark) {
  const text = content.trim()
  if ([...text].every(c => c in table)) return [...text].map(c => table[c]).join('')
  return text.length === 1 ? mark + text : `${mark}(${text})`
}

function group(text) {
  const t = text.trim()
  return /^[\p{L}\p{N}]+$/u.test(t) ? t : `(${t})`
}

/** Contenu d'une formule, sans ses délimiteurs. */
export function formulaToText(formula) {
  let text = formula
    .replace(/\\(?:text|mathrm|mathbf|mathit|mathcal|mathbb|operatorname)\*?\s*\{([^{}]*)\}/g, '$1')
    .replace(/\\([{}%$#&_])/g, (_, c) => ({ '{': '\u0001', '}': '\u0002' })[c] || c)
    .replace(/\\\\/g, ' ')
    .replace(/\\[,;:!> ]/g, ' ')
  // Des groupes les plus profonds vers l'extérieur.
  for (let previous = ''; previous !== text;) {
    previous = text
    text = text
      .replace(/\\[dt]?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}/g, (_, a, b) => `${group(a)}/${group(b)}`)
      .replace(/\\sqrt\s*\{([^{}]*)\}/g, (_, a) => `√${group(a)}`)
      .replace(/\^\s*\{([^{}]*)\}/g, (_, a) => script(a, SUPERSCRIPT, '^'))
      .replace(/_\s*\{([^{}]*)\}/g, (_, a) => script(a, SUBSCRIPT, '_'))
  }
  return text
    .replace(/\^([0-9n])/g, (_, c) => SUPERSCRIPT[c])
    .replace(/_([0-9])/g, (_, c) => SUBSCRIPT[c])
    .replace(/\\([A-Za-z]+)/g, (_, name) => (Object.hasOwn(SYMBOLS, name) ? SYMBOLS[name] : name))
    .replace(/[{}\\]/g, '')
    .replaceAll('\u0001', '{')
    .replaceAll('\u0002', '}')
    .replace(/\s+/g, ' ')
    .trim()
}

const CODE = /(```[\s\S]*?(?:```|$)|`[^`\n]*`)/
const FORMULA = new RegExp(
  [
    String.raw`\$\$([\s\S]+?)\$\$`,
    String.raw`\\\[([\s\S]+?)\\\]`,
    String.raw`\\\(([\s\S]+?)\\\)`,
    // Collé à ses dollars, et pas suivi d'un chiffre : « $5 et $10 » n'en est pas une.
    String.raw`(?<![\\$\d])\$(?!\s)([^$\n]+?)(?<!\s)\$(?![\d$])`,
  ].join('|'),
  'g',
)

/** Remplace les formules d'un texte Markdown par du texte lisible. */
export function latexToText(markdown) {
  return String(markdown ?? '')
    .split(CODE)
    .map((part, i) => (i % 2
      ? part
      : part.replace(FORMULA, (_, ...groups) => formulaToText(groups.slice(0, 4).find(g => g !== undefined)))))
    .join('')
}
