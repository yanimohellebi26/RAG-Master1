/**
 * Limites de la démo publique : par adresse et par heure, et en tout par jour.
 *
 * Les compteurs vivent en mémoire : chaque instance de la fonction a les siens.
 * C'est un frein à l'abus ; le plafond de dépense se règle chez Google Cloud.
 */

const HOUR = 3_600_000
const DAY = 24 * HOUR

export function createLimiter({ perHour, perDay }) {
  const visitors = new Map()
  let all = []

  /** Compte un appel. Renvoie null, ou la limite atteinte : 'heure' | 'jour'. */
  return function hit(visitor, now = Date.now()) {
    for (const [key, times] of visitors) {
      if (now - times.at(-1) >= HOUR) visitors.delete(key)
    }
    all = all.filter(t => now - t < DAY)
    if (all.length >= perDay) return 'jour'
    const recent = (visitors.get(visitor) || []).filter(t => now - t < HOUR)
    if (recent.length >= perHour) return 'heure'
    recent.push(now)
    visitors.set(visitor, recent)
    all.push(now)
    return null
  }
}
