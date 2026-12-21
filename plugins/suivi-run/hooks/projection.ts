import type { Limite } from '../types'

/**
 * Projection d'épuisement des quotas : fonctions pures (aucun `$`, aucune horloge : l'instant est un
 * paramètre). L'état des échantillons vit dans `register.tsx`, hors rendu (`REVIEW.md` §4).
 */

export type Niveau = 'vert' | 'jaune' | 'rouge'
export type Echantillon = { t: number; pct: number }
/** Les échantillons d'une fenêtre, et la remise à zéro à laquelle ils appartiennent. */
export type Serie = { remise?: number; points: Echantillon[] }
export type Series = ReadonlyMap<string, Serie>
export type Fenetre = { genre: string; pct: number; remise?: number; epuisement?: number; niveau: Niveau }

const MINUTE = 60_000
/** Un échantillon par minute au plus, gardés 90 min. */
export const PAS_ECHANTILLON = MINUTE
export const GARDE = 90 * MINUTE
/** Le rythme se mesure sur les 60 dernières minutes, s'il couvre au moins 10 min et 1 point. */
export const FENETRE_RYTHME = 60 * MINUTE
export const COUVERTURE_MIN = 10 * MINUTE
export const ECART_MIN = 1
export const SEUIL_JAUNE = 70
export const SEUIL_ROUGE = 90
/** Épuisement estimé dans moins de ce délai : rouge. */
export const DELAI_ROUGE = 60 * MINUTE

export const EMOJI: Record<Niveau, string> = { vert: '🟢', jaune: '🟡', rouge: '🔴' }
const RANG_NIVEAU: Record<Niveau, number> = { vert: 0, jaune: 1, rouge: 2 }

/**
 * Ajoute la lecture `l` (à l'instant `t`) à la série de sa fenêtre. Un échantillon par minute au plus ;
 * série remise à zéro (`remis` vrai) quand le pourcentage baisse ou que la remise à zéro change.
 */
export function suivre(serie: Serie | undefined, l: Limite, t: number): { serie: Serie; remis: boolean } {
  const dernier = serie?.points.at(-1)
  const remis = !!serie && !!dernier && (l.pct < dernier.pct || l.remise !== serie.remise)
  if (!serie || !dernier || remis) return { serie: { remise: l.remise, points: [{ t, pct: l.pct }] }, remis }
  const points = t - dernier.t >= PAS_ECHANTILLON ? [...serie.points, { t, pct: l.pct }] : serie.points
  return { serie: { remise: serie.remise, points: points.filter(p => p.t >= t - GARDE) }, remis }
}

/** Instant d'épuisement estimé d'après les échantillons, ou `undefined` (couverture ou écart trop courts, ou rythme nul). */
export function epuisement(points: readonly Echantillon[]): number | undefined {
  const dernier = points.at(-1)
  if (!dernier) return undefined
  const recents = points.filter(p => p.t >= dernier.t - FENETRE_RYTHME)
  const premier = recents[0] ?? dernier
  const duree = dernier.t - premier.t
  const ecart = dernier.pct - premier.pct
  if (duree < COUVERTURE_MIN || ecart < ECART_MIN) return undefined
  const rythme = ecart / duree
  // arrondi à la milliseconde : le quotient flottant ne doit pas décaler l'heure d'une milliseconde
  return Math.round(dernier.t + Math.max(0, 100 - dernier.pct) / rythme)
}

/**
 * Niveau d'une fenêtre. `epuise` : épuisement estimé avant la remise connue (ou sans remise connue) ;
 * un épuisement après la remise vaut « pas d'épuisement avant la remise » et ne compte pas.
 */
export function niveau(pct: number, epuise: number | undefined, maintenant: number): Niveau {
  if (pct >= SEUIL_ROUGE || (epuise !== undefined && epuise - maintenant < DELAI_ROUGE)) return 'rouge'
  if (pct >= SEUIL_JAUNE || epuise !== undefined) return 'jaune'
  return 'vert'
}

/** Les fenêtres évaluées, dans l'ordre reçu. Les séries manquantes donnent un niveau d'après le seul pourcentage. */
export function evaluer(limites: readonly Limite[], series: Series, maintenant: number): Fenetre[] {
  return limites.map(l => {
    const serie = series.get(l.genre)
    let fin = serie && serie.remise === l.remise ? epuisement(serie.points) : undefined
    // Après la remise connue : pas d'épuisement avant la remise.
    if (fin !== undefined && l.remise !== undefined && fin > l.remise) fin = undefined
    return { genre: l.genre, pct: l.pct, ...(l.remise !== undefined ? { remise: l.remise } : {}), ...(fin !== undefined ? { epuisement: fin } : {}), niveau: niveau(l.pct, fin, maintenant) }
  })
}

/** La pire fenêtre jaune ou rouge (niveau, puis pourcentage), ou `undefined` si toutes sont vertes. */
export function pire(fenetres: readonly Fenetre[]): Fenetre | undefined {
  let p: Fenetre | undefined
  for (const f of fenetres) {
    if (f.niveau === 'vert') continue
    if (!p || RANG_NIVEAU[f.niveau] > RANG_NIVEAU[p.niveau] || (f.niveau === p.niveau && f.pct > p.pct)) p = f
  }
  return p
}

/** Contenu de `quota.json` : pourcentages, heures et niveaux seulement (ni session, ni chemin, ni coût). */
export function contenuQuota(fenetres: readonly Fenetre[], maintenant: number): string {
  return JSON.stringify({
    version: 1,
    maj: new Date(maintenant).toISOString(),
    fenetres: fenetres.map(f => ({
      genre: f.genre,
      pct: Math.floor(f.pct),
      remise: f.remise === undefined ? null : new Date(f.remise).toISOString(),
      epuisement: f.epuisement === undefined ? null : new Date(f.epuisement).toISOString(),
      niveau: f.niveau,
    })),
  })
}

/** Ce qui déclenche une réécriture : le pourcentage entier et le niveau de chaque fenêtre. */
export const signature = (fenetres: readonly Fenetre[]) => fenetres.map(f => `${f.genre}:${Math.floor(f.pct)}:${f.niveau}`).join('|')

/** Clé de notification : une par fenêtre, niveau et période de remise. */
export const cleQuota = (f: Fenetre) => `quota:${f.genre}:${f.niveau}:${f.remise === undefined ? 'sans-remise' : new Date(f.remise).toISOString()}`

/** Faut-il écrire `quota.json` ? Une fois par minute au plus ; au moins toutes les 5 min tant qu'une fenêtre est jaune ou rouge. */
export function doitEcrire(fenetres: readonly Fenetre[], dernier: { t: number; signature: string } | undefined, maintenant: number): boolean {
  if (fenetres.length === 0) return false
  if (!dernier) return true
  const ecoule = maintenant - dernier.t
  if (ecoule < MINUTE) return false
  return signature(fenetres) !== dernier.signature || (fenetres.some(f => f.niveau !== 'vert') && ecoule >= 5 * MINUTE)
}
