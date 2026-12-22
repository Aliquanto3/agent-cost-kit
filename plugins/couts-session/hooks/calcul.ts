import type { Compteurs, Segment } from '../types'
import { TARIFS } from './tarifs'

const PRIX = TARIFS.prix
const ECO = TARIFS.ecologits
const IMP = TARIFS.impactia

/** impactia (défaut, expérimental, PR EcoLogits #259) : entrée comptée ; ecologits : sortie seule. */
export type Methode = 'impactia' | 'ecologits'
export const METHODE: Methode = TARIFS.impact_methode_par_defaut

export const VIDE: Compteurs = { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 }

export function additionner(a: Compteurs, b: Compteurs): Compteurs {
  const h = (a.cacheWrite1h ?? 0) + (b.cacheWrite1h ?? 0)
  return {
    input: a.input + b.input,
    output: a.output + b.output,
    cacheRead: a.cacheRead + b.cacheRead,
    cacheWrite: a.cacheWrite + b.cacheWrite,
    ...(h > 0 ? { cacheWrite1h: h } : {}),
  }
}

export function totalTokens(c: Compteurs): number {
  return c.input + c.output + c.cacheRead + c.cacheWrite
}

/** La première famille de la table dont le nom figure dans l'identifiant, comme mesurer_couts.py. */
export function famille(modele: string): string | undefined {
  return Object.keys(PRIX.familles).find(nom => modele.includes(nom))
}

type Tarif = {
  entree: number
  sortie: number
  lecture: number
  ecriture_cache?: { '5m': number; '1h': number }
  long_contexte?: { seuil_tokens: number; facteur: number }
}

/** `cle` préfixe `modele` sans couper un numéro : claude-opus-4-5 couvre claude-opus-4-5[1m], pas claude-opus-4-50. */
export function prefixe(modele: string, cle: string): boolean {
  return modele.startsWith(cle) && !/^\d/.test(modele.slice(cle.length))
}

/** Tarif du modèle : plus long préfixe de l'identifiant, sinon repli par famille (comme mesurer_couts.py). */
export function tarif(modele: string): Tarif | undefined {
  const table: Record<string, Tarif> = PRIX.modeles
  const candidats = Object.keys(table).filter(cle => prefixe(modele, cle))
  if (candidats.length > 0) return table[candidats.reduce((a, b) => (b.length > a.length ? b : a))]
  const nom = famille(modele)
  const familles: Record<string, Tarif> = PRIX.familles
  return nom ? familles[nom] : undefined
}

/**
 * Clé de tarif d'une version plus ancienne appliquée à `modele` (claude-opus-5 pour claude-opus-5-7), comme
 * `version_anterieure` de mesurer_couts.py : un numéro de version après la clé, ni date, ni `[1m]`,
 * ni `-0` (même version), ni clé sans numéro.
 */
export function versionAnterieure(modele: string): string | undefined {
  const candidats = Object.keys(PRIX.modeles).filter(cle => prefixe(modele, cle))
  if (candidats.length === 0) return undefined
  const cle = candidats.reduce((a, b) => (b.length > a.length ? b : a))
  return /\d$/.test(cle) && /^-(?!0)\d{1,2}(?![0-9a-z])/.test(modele.slice(cle.length)) ? cle : undefined
}

/** Les modèles successifs d'un fil : triés par heure, une entrée par série (`[1m]` et date ignorés). */
export function enchainer(segments: readonly Segment[]): Segment[] {
  const suite: Segment[] = []
  for (const s of [...segments].sort((a, b) => a.instant - b.instant)) {
    const avant = suite[suite.length - 1]
    if (!avant || nomCourt(avant.modele) !== nomCourt(s.modele)) suite.push(s)
  }
  return suite
}

/** Les changements de modèle de tous les fils, par heure. Deux fils sur deux modèles n'en font aucun. */
export function changements(fils: Record<string, Segment[]> | undefined): { de: string; vers: string; instant: number }[] {
  return Object.values(fils ?? {})
    .flatMap(suite => suite.slice(1).map((s, i) => ({ de: suite[i]!.modele, vers: s.modele, instant: s.instant })))
    .sort((a, b) => a.instant - b.instant)
}

/**
 * Coût API estimé en dollars, ou undefined pour un modèle hors table. L'écriture du cache est ventilée
 * comme mesurer_couts.py : la part 1 h (`cacheWrite1h`, sous-ensemble de `cacheWrite`) au tarif 1 h, le reste
 * au tarif 5 min ; multiplicateurs de l'entrée du modèle (`ecriture_cache`, 1,0 pour Mistral et Gemini 4),
 * sinon globaux. Sans `cacheWrite1h` (usage qui ne le donne pas), tout est compté à 5 min. Deux limites : le palier Haiku 5.5 au-delà
 * de 100 k tokens de prompt se juge requête par requête, l'usage d'un tour les additionne, il n'est
 * donc pas appliqué ; et l'usage du tour (ModelUsage) ne porte pas inference_geo, le multiplicateur
 * x 1,1 de `inference_geo: "us"` n'est donc pas appliqué non plus.
 */
export function cout(modele: string, c: Compteurs): number | undefined {
  const f = tarif(modele)
  if (!f) return undefined
  const ecriture = f.ecriture_cache ?? PRIX.ecriture_cache
  const h = Math.min(Math.max(c.cacheWrite1h ?? 0, 0), c.cacheWrite)
  const ecrit = ((c.cacheWrite - h) * ecriture['5m'] + h * ecriture['1h']) * f.entree
  return (c.input * f.entree + c.output * f.sortie + c.cacheRead * f.lecture + ecrit) / 1e6
}

type Parametres = readonly [number, number, number, number]

/** (total_min, total_max, actif_min, actif_max) : plus long préfixe, sinon famille, sinon opus. */
export function parametres(modele: string): Parametres {
  const table: Record<string, Parametres> = ECO.parametres
  const candidats = Object.keys(table).filter(cle => modele.startsWith(cle))
  if (candidats.length > 0) {
    const cle = candidats.reduce((a, b) => (b.length > a.length ? b : a))
    return table[cle] as Parametres
  }
  const familles: Record<string, Parametres> = ECO.parametres_famille
  return (familles[famille(modele) ?? ECO.famille_par_defaut] ?? familles[ECO.famille_par_defaut]) as Parametres
}

/** TTFT médian (s) : plus long préfixe, sinon famille, sinon famille par défaut (comme mesurer_couts.py). */
export function ttft(modele: string): number {
  const table: Record<string, number> = IMP.ttft_s
  const candidats = Object.keys(table).filter(cle => modele.startsWith(cle))
  if (candidats.length > 0) return table[candidats.reduce((a, b) => (b.length > a.length ? b : a))] as number
  const familles: Record<string, number> = IMP.ttft_famille_s
  return (familles[famille(modele) ?? ECO.famille_par_defaut] ?? familles[ECO.famille_par_defaut]) as number
}

export type Fourchette = { min: number; max: number }
export type Impact = { energieWh: Fourchette; gco2e: Fourchette }

/**
 * Impact des tokens `c` de `modele`, calcul de mesurer_couts.py (mix USA). impactia : l'entrée et l'écriture
 * du cache allongent la durée (prefill complet), la lecture du cache compte 0 en borne basse et un prefill
 * complet en borne haute ; plus le réseau et le bâtiment. Les cumuls ne disent pas le nombre d'appels :
 * l'ordonnée de 17,88 ms par appel est omise (0,5 à 0,7 % du prefill d'un appel de 10 k tokens d'entrée, moins de 0,1 % à 100 k). ecologits : sortie seule.
 */
export function impact(modele: string, c: Compteurs, methode: Methode = METHODE): Impact {
  const sortie = c.output
  const mix = ECO.mix[ECO.mix_par_defaut]
  const [tMin, tMax, aMin, aMax] = parametres(modele)
  const [alpha, beta, gamma] = ECO.gpu_energie_wh_par_token
  const [la, lb, lg] = ECO.gpu_latence_s_par_token
  const lot = ECO.lot
  const impactia = methode === 'impactia'
  const coef = impactia ? (IMP.prefill_coef_ref_s_par_token * ttft(modele)) / IMP.prefill_ttft_ref_s : 0
  const entree = c.input + c.cacheWrite
  const reseau = impactia ? IMP.reseau_puissance_w : 0
  const borne = (total: number, actif: number, pue: number, prefill: number) => {
    const fEnergie = alpha * Math.exp(beta * lot) * actif + gamma
    const duree = sortie * (la * actif + lb * lot + lg) + prefill
    const gpus = 2 ** Math.ceil(Math.log2(Math.max(1, Math.ceil((1.2 * total * 16) / 8 / ECO.gpu_memoire_go))))
    const part = gpus / ECO.serveur_gpus
    const eTiWh = (duree / 3600) * (ECO.serveur_puissance_w + reseau) * part / lot + gpus * sortie * fEnergie
    const eWh = pue * eTiWh
    let fab =
      (duree / (lot * ECO.duree_vie_s)) * (part * ECO.fabrication_serveur.kgco2e + gpus * ECO.fabrication_gpu.kgco2e)
    if (impactia) {
      fab +=
        (duree / (lot * IMP.reseau_duree_vie_s)) * part * IMP.reseau_fabrication_kgco2e +
        (eTiWh / 1000) * IMP.batiment_kgco2e_par_kwh
    }
    return { eWh, g: ((eWh / 1000) * mix.kgco2e + fab) * 1000 }
  }
  const bas = borne(tMin, aMin, ECO.pue[0], coef * entree)
  const haut = borne(tMax, aMax, ECO.pue[1], coef * (entree + c.cacheRead))
  return { energieWh: { min: bas.eWh, max: haut.eWh }, gco2e: { min: bas.g, max: haut.g } }
}

/** Somme sur un ensemble de modèles. */
export function bilan(modeles: Record<string, Compteurs>) {
  let usd = 0
  let horsTable = false
  let tokens = 0
  let lus = 0
  let ecrits = 0
  const g = { min: 0, max: 0 }
  for (const [modele, c] of Object.entries(modeles)) {
    const prix = cout(modele, c)
    if (prix === undefined) horsTable = horsTable || totalTokens(c) > 0
    else usd += prix
    tokens += totalTokens(c)
    lus += c.input + c.cacheRead + c.cacheWrite
    ecrits += c.output
    const i = impact(modele, c)
    g.min += i.gco2e.min
    g.max += i.gco2e.max
  }
  return { usd, horsTable, tokens, lus, ecrits, gco2e: g }
}

// Formats français, courts.

function decimal(x: number, chiffres: number): string {
  return x.toFixed(chiffres).replace('.', ',')
}

export function dollars(x: number): string {
  return `${decimal(x, x < 10 ? 2 : x < 100 ? 1 : 0)} $`
}

export function tokens(n: number): string {
  if (n < 1000) return `${Math.round(n)}`
  if (n < 1e6) return `${decimal(n / 1e3, n < 1e4 ? 1 : 0)} k`
  return `${decimal(n / 1e6, n < 1e7 ? 1 : 0)} M`
}

/** Une fourchette de gCO2e, en g ou en kg, mêmes unité et décimales aux deux bornes. */
export function carbone(f: Fourchette): string {
  const enKg = f.max >= 1000
  const [bas, haut] = enKg ? [f.min / 1000, f.max / 1000] : [f.min, f.max]
  const chiffres = haut < 1 ? 2 : haut < 10 ? 1 : 0
  return `${decimal(bas, chiffres)}–${decimal(haut, chiffres)} ${enKg ? 'kg' : 'g'}CO₂e`
}

/** claude-sonnet-5-5-20261001[1m] -> sonnet-5-5 */
export function nomCourt(modele: string): string {
  return modele.replace(/^claude-/, '').replace(/\[.*\]$/, '').replace(/-\d{8}$/, '')
}

/** Durée de vie du cache de la session principale : 5 min (défaut) ou 1 h. */
export type Ttl = '5m' | '1h'

/** Le cache de la session principale : départ = dernier `turn.complete` principal ; `suppose` : durée non lue. */
export type CacheEtat = { depart: number; ttl: Ttl; suppose: boolean; modele: string }

export const TTL_MS: Record<Ttl, number> = { '5m': 5 * 60_000, '1h': 60 * 60_000 }
/** Un cache expiré se montre « froid » pendant ce délai, puis plus rien jusqu'au tour suivant. */
export const FROID_MS = 30 * 60_000
/** Au niveau 0, le compte à rebours n'apparaît que sous ce reste. */
export const SEUIL_CACHE_MS: Record<Ttl, number> = { '5m': 2 * 60_000, '1h': 10 * 60_000 }

/** Où en est le cache à `instant` : reste (ms, > 0 vivant), ou froid ; `undefined` s'il n'y a plus rien à montrer. */
export function compteCache(c: CacheEtat | undefined, instant: number): { froid: boolean; resteMs: number } | undefined {
  // Heure antérieure au départ (horloge en repli) : rien à dire plutôt qu'un reste plus long que la durée de vie.
  if (!c || instant < c.depart) return undefined
  const reste = c.depart + TTL_MS[c.ttl] - instant
  if (reste > 0) return { froid: false, resteMs: reste }
  return -reste < FROID_MS ? { froid: true, resteMs: 0 } : undefined
}

/** `N min` (minute supérieure) ou `< 1 min` sous 60 s. */
export function minutesCache(resteMs: number): string {
  return resteMs < 60_000 ? '< 1 min' : `${Math.ceil(resteMs / 60_000)} min`
}

/**
 * Surcoût (dollars) d'une relance après expiration : contexte × (prix d'écriture du TTL − prix de lecture). Hors tarif : `undefined`.
 * Une seule requête, de prompt connu : le palier long contexte (`long_contexte`, Haiku 5.5 au-delà de 100 000 tokens)
 * s'applique, comme dans mesurer_couts.py. `inference_geo` reste hors calcul (absent de l'usage du mod, voir `cout`).
 */
export function surcoutCache(modele: string, tokensContexte: number | undefined, ttl: Ttl): number | undefined {
  const f = tarif(modele)
  if (!f || tokensContexte === undefined || !Number.isFinite(tokensContexte)) return undefined
  const ecriture = f.ecriture_cache ?? PRIX.ecriture_cache
  const facteur = f.long_contexte && tokensContexte > f.long_contexte.seuil_tokens ? f.long_contexte.facteur : 1
  return (tokensContexte * (ecriture[ttl] * f.entree - f.lecture) * facteur) / 1e6
}
