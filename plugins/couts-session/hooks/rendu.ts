import type { Cumul, Limite, Niveau } from '../types'
import { bilan, carbone, changements, compteCache, cout, dollars, impact, METHODE, minutesCache, nomCourt, SEUIL_CACHE_MS, surcoutCache, tokens, totalTokens, versionAnterieure, VIDE } from './calcul'
import type { CacheEtat } from './calcul'
import { TARIFS } from './tarifs'

/** Ce que la bande sait du contexte au niveau 2 (estimation locale, `breakdown: 'summary'`). */
export type Contexte = {
  total: number
  fenetre: number
  pourcent: number
  categories: { nom: string; tokens: number }[]
}

export type Entree = {
  cumul: Cumul | null
  niveau: Niveau
  largeur: number
  lignesMax: number
  coutMoteur?: number
  /** Les quotas du moteur (vides hors abonnement) : une ligne « Quotas (officiels) » aux niveaux 1 et 2. */
  limites?: Limite[]
  /** L'heure courante (ms) pour les heures de remise des quotas. */
  instant?: number
  /** Décalage horaire (minutes, `getTimezoneOffset()`) ; absent : celui du poste à chaque instant. */
  decalage?: Decalage
  contexte?: Contexte
  /** Le cache de la session principale (départ, durée de vie, modèle) : une ligne « Cache principal » aux niveaux 1 et 2. */
  cache?: CacheEtat
  /** Tokens de contexte de la dernière réponse principale (`usage.context.tokens`), pour le surcoût d'une relance. */
  tokensContexte?: number
  /** L'heure du dernier rafraîchissement (ms), pour les durées des sous-agents en cours. */
  maintenant?: number
}


const RANG: Record<string, number> = { five_hour: 0, seven_day: 1, spend_limit: 2 }
const LIBELLE: Record<string, string> = { five_hour: '5 h', seven_day: '7 j', spend_limit: 'plafond' }
const JOURS = ['dim.', 'lun.', 'mar.', 'mer.', 'jeu.', 'ven.', 'sam.']
const SEPT_JOURS = 7 * 24 * 3_600_000

/** Convertit `rateLimits` de `$.session.usage()` (champ absent ou entrée illisible : ignoré). */
export function lireLimites(brut: readonly { kind: string; percentUsed: number; resetsAt?: string }[] | undefined): Limite[] {
  const sortie: Limite[] = []
  // Champ absent ou d'une autre forme (objet, null) : aucune fenêtre, sans lever.
  if (!Array.isArray(brut)) return sortie
  for (const l of brut) {
    if (!l || typeof l.percentUsed !== 'number' || !Number.isFinite(l.percentUsed)) continue
    const t = typeof l.resetsAt === 'string' ? Date.parse(l.resetsAt) : NaN
    sortie.push({ genre: l.kind, pct: l.percentUsed, ...(Number.isFinite(t) ? { remise: t } : {}) })
  }
  return sortie
}

/** Niveau 0 : `❄ cache 2 min` sous le seuil (2 min en TTL 5 min, 10 min en TTL 1 h), `❄ cache froid` après l'expiration ; vide sinon. */
export function cacheNiveau0(c: CacheEtat | undefined, instant: number): string {
  const etat = compteCache(c, instant)
  if (!c || !etat) return ''
  if (etat.froid) return '❄ cache froid'
  return etat.resteMs < SEUIL_CACHE_MS[c.ttl] ? `❄ cache ${minutesCache(etat.resteMs)}` : ''
}

/** Niveaux 1 et 2 : `Cache principal : expire dans 3 min (TTL 5 min) · relancer après coûtera ≈ +0,72 $` (pas de montant sans tarif). */
export function ligneCache(c: CacheEtat | undefined, instant: number, tokensContexte: number | undefined): string[] {
  const etat = compteCache(c, instant)
  if (!c || !etat) return []
  const ttl = `TTL ${c.ttl === '1h' ? '1 h' : '5 min'}${c.suppose ? ', supposé' : ''}`
  const surcout = surcoutCache(c.modele, tokensContexte, c.ttl)
  const prix = surcout === undefined ? '' : ` ≈ +${dollars(surcout)}`
  if (etat.froid) return [`Cache principal : froid (${ttl})${prix ? ` · la prochaine requête coûtera${prix}` : ''}`]
  return [`Cache principal : expire dans ${minutesCache(etat.resteMs)} (${ttl})${prix ? ` · relancer après coûtera${prix}` : ''}`]
}

export const libelleLimite = (genre: string) => LIBELLE[genre] ?? genre

/** Pourcentage affiché : arrondi à l'unité inférieure (69,6 s'affiche 69), pour ne jamais contredire un seuil. */
export const pctAffiche = (pct: number) => Math.floor(pct)

const deux = (n: number) => String(n).padStart(2, '0')

/**
 * Décalage horaire (minutes, signe de `getTimezoneOffset()`) : un nombre fixe (tests), ou une fonction
 * de l'instant, pour qu'une remise de l'autre côté d'un changement d'heure tombe à la bonne heure.
 */
export type Decalage = number | ((instant: number) => number)

/** Le décalage du poste à chaque instant (point d'appel des mods). */
export const decalagePoste: Decalage = instant => new Date(instant).getTimezoneOffset()

const minutes = (d: Decalage, instant: number) => (typeof d === 'number' ? d : d(instant))

/** Heure de remise : `14:20` le même jour, `mar. 09:00` sous 7 × 24 h, `22/12` au-delà. */
function remise(t: number, maintenant: number, decalage: Decalage): string {
  const loc = new Date(t - minutes(decalage, t) * 60_000)
  const auj = new Date(maintenant - minutes(decalage, maintenant) * 60_000)
  const hhmm = `${deux(loc.getUTCHours())}:${deux(loc.getUTCMinutes())}`
  if (loc.toISOString().slice(0, 10) === auj.toISOString().slice(0, 10)) return hhmm
  if (t - maintenant < SEPT_JOURS) return `${JOURS[loc.getUTCDay()]} ${hhmm}`
  return `${deux(loc.getUTCDate())}/${deux(loc.getUTCMonth() + 1)}`
}

/**
 * Les quotas, un texte par fenêtre : `5 h 63 % → 14:20`. Ordre : 5 h, 7 j, plafond, puis les autres.
 * Aucune flèche sans heure de remise, ni pour une remise passée. Pure : l'heure et le décalage horaire sont des paramètres.
 */
export function quotas(limites: readonly Limite[], maintenant: number, decalageMinutes: Decalage): string[] {
  return limites
    .map((l, i) => ({ l, i }))
    .sort((a, b) => (RANG[a.l.genre] ?? 9) - (RANG[b.l.genre] ?? 9) || a.i - b.i)
    .map(({ l }) => {
      const base = `${libelleLimite(l.genre)} ${pctAffiche(l.pct)} %`
      // Remise passée (fenêtre déjà remise à zéro, chiffre pas encore relu) : pas de flèche vers le passé.
      return l.remise === undefined || l.remise <= maintenant ? base : `${base} → ${remise(l.remise, maintenant, decalageMinutes)}`
    })
}
/** Seuil (%) à partir duquel une fenêtre de quota s'affiche au niveau 0. Repris par l'alerte de 3.2. */
export const SEUIL_VIGILANCE = 70

/** Niveau 0 : `⏱ 7 j 82 %` pour les fenêtres à 70 % ou plus (valeur brute), sans heure de remise. Vide sinon. */
export function vigilance(limites: readonly Limite[] | undefined): string {
  const hautes = quotas((limites ?? []).filter(l => l.pct >= SEUIL_VIGILANCE).map(l => ({ genre: l.genre, pct: l.pct })), 0, 0)
  return hautes.length > 0 ? `⏱ ${hautes.join(' · ')}` : ''
}

/** Emoji du plan de base à présentation emoji (Emoji_Presentation=Yes) : les terminaux les dessinent sur deux colonnes. */
const LARGES_BMP: [number, number][] = [
  [0x231a, 0x231b], [0x23e9, 0x23ec], [0x23f0, 0x23f0], [0x23f3, 0x23f3], [0x25fd, 0x25fe], [0x2614, 0x2615],
  [0x2648, 0x2653], [0x267f, 0x267f], [0x2693, 0x2693], [0x26a1, 0x26a1], [0x26aa, 0x26ab], [0x26bd, 0x26be],
  [0x26c4, 0x26c5], [0x26ce, 0x26ce], [0x26d4, 0x26d4], [0x26ea, 0x26ea], [0x26f2, 0x26f3], [0x26f5, 0x26f5],
  [0x26fa, 0x26fa], [0x26fd, 0x26fd], [0x2705, 0x2705], [0x270a, 0x270b], [0x2728, 0x2728], [0x274c, 0x274c],
  [0x274e, 0x274e], [0x2753, 0x2755], [0x2757, 0x2757], [0x2795, 0x2797], [0x27b0, 0x27b0], [0x27bf, 0x27bf],
  [0x2b1b, 0x2b1c], [0x2b50, 0x2b50], [0x2b55, 0x2b55],
]

/**
 * Colonnes occupées : un emoji (hors plan multilingue de base, ou du plan de base à présentation emoji
 * comme ⏳ ⌛ ⚡ ✅) en prend deux, un sélecteur de variante ou un liant aucune.
 */
export function colonnes(texte: string): number {
  let n = 0
  for (const c of texte) {
    const point = c.codePointAt(0) ?? 0
    if (point === 0xfe0f || point === 0x200d) continue
    n += point >= 0x1f000 || LARGES_BMP.some(([de, a]) => point >= de && point <= a) ? 2 : 1
  }
  return n
}

/** Coupe une ligne à la largeur en colonnes, avec une ellipse. */
export function couper(texte: string, largeur: number): string {
  const n = Math.max(1, largeur)
  if (colonnes(texte) <= n) return texte
  let sortie = ''
  for (const c of texte) {
    if (colonnes(sortie + c) > n - 1) break
    sortie += c
  }
  return `${sortie}…`
}

const completer = (texte: string, n: number, aDroite: boolean) => {
  const blanc = ' '.repeat(Math.max(0, n - colonnes(texte)))
  return aDroite ? blanc + texte : texte + blanc
}

/** Un emoji par grandeur. */
export const EMOJI = { cout: '💰', lus: '📖', ecrits: '🪶', impact: '🌱', contexte: '🧠', analyse: '🔍', enCours: '⏳' } as const

/**
 * Ligne repliée : coût, 📖 lu (tout ce qui est renvoyé au modèle : entrée + cache, tous tours et
 * sous-agents), 🪶 écrit (sortie), 🧠 contexte de la dernière réponse de la session principale, carbone.
 * `ctx` absent (pas encore de réponse, ou juste après /compact) : pas de 🧠. `libelles` faux : « 📖 17 M · 🪶 62 k ».
 */
export function resume(cumul: Cumul | null, ctx?: number, opts: { contexte?: boolean; libelles?: boolean; quota?: string } = {}): string {
  const { contexte: avecCtx = true, libelles = true, quota = '' } = opts
  const b = bilan(cumul?.modeles ?? {})
  // Historique partiel (fichier trop gros sauté) : le coût est un minimum, « ≥ » remplace « ≈ ».
  const prix = `${cumul?.reprise?.partielle ? '≥' : '≈'} ${dollars(b.usd)}${b.horsTable ? '+?' : ''}`
  const parts = [
    `${EMOJI.cout} ${prix}`,
    ...(quota ? [quota] : []),
    `${EMOJI.lus} ${tokens(b.lus)}${libelles ? ' lus' : ''}`,
    `${EMOJI.ecrits} ${tokens(b.ecrits)}${libelles ? ' écrits' : ''}`,
  ]
  if (avecCtx && ctx !== undefined) parts.push(`${EMOJI.contexte} ${tokens(ctx)}`)
  parts.push(`${EMOJI.impact} ${carbone(b.gco2e)} estimé`)
  return parts.join(' · ')
}

/** Durée écoulée, courte : « 45 s », « 3 min 05 », « 1 h 05 ». */
export function duree(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000))
  if (s < 60) return `${s} s`
  const m = Math.floor(s / 60)
  const deux = (n: number) => String(n).padStart(2, '0')
  if (m < 60) return `${m} min ${deux(s % 60)}`
  return `${Math.floor(m / 60)} h ${deux(m % 60)}`
}

/**
 * Ligne de tête repliée : le résumé, la mention `· ⏳ N en cours` quand des sous-agents tournent,
 * puis la flèche. Trop large, on coupe dans cet ordre : la mention entière, l'indicateur
 * ⚠ (`alerte`), le ⏱ (`quota`), le 🧠, les libellés « lus / écrits » ; le coût et le carbone restent, la ligne se coupe en dernier recours.
 */
export function tete(cumul: Cumul | null, fleche: string, dispo: number, ctx?: number, quota = '', alerte = ''): string {
  const n = Object.keys(cumul?.enCours ?? {}).length
  const mention = n > 0 ? ` · ${EMOJI.enCours} ${n} en cours` : ''
  const variantes: string[] = []
  const signes = [quota, alerte].filter(Boolean).join(' · ')
  if (mention) variantes.push(`${resume(cumul, ctx, { quota: signes })}${mention} ${fleche}`)
  if (alerte) variantes.push(`${resume(cumul, ctx, { quota: signes })} ${fleche}`)
  variantes.push(`${resume(cumul, ctx, { quota })} ${fleche}`)
  // Plus étroit : le ⏱ tombe avant le 🧠 et le coût (après la mention des sous-agents).
  if (quota) variantes.push(`${resume(cumul, ctx)} ${fleche}`)
  variantes.push(`${resume(cumul, ctx, { contexte: false })} ${fleche}`)
  const court = `${resume(cumul, ctx, { contexte: false, libelles: false })} ${fleche}`
  variantes.push(court)
  return variantes.find(v => colonnes(v) <= dispo) ?? couper(court, dispo)
}

function tableau(entetes: string[], lignes: string[][]): string[] {
  const largeurs = entetes.map((e, i) => Math.max(colonnes(e), ...lignes.map(l => colonnes(l[i] ?? ''))))
  const format = (l: string[]) => l.map((cellule, i) => completer(cellule, largeurs[i] ?? 0, i > 0)).join('  ')
  return [format(entetes), ...lignes.map(format)]
}

/** Aide sous le tableau complet. */
export const AIDE =
  METHODE === 'impactia'
    ? `${EMOJI.lus} relu à chaque tour (baisse avec /clear) · ${EMOJI.ecrits} généré · les deux portent l’impact`
    : `${EMOJI.lus} relu à chaque tour (baisse avec /clear) · ${EMOJI.ecrits} généré (porte l’impact)`

/** Tableau par modèle : complet s'il tient, sinon modèle, coût et carbone seuls. */
export function parModele(cumul: Cumul | null, largeur: number): string[] {
  const modeles = Object.entries(cumul?.modeles ?? {}).sort(
    ([a, ca], [b, cb]) => (cout(b, cb) ?? 0) - (cout(a, ca) ?? 0),
  )
  if (modeles.length === 0) return ['Aucun tour compté pour l’instant.']
  const prix = (m: string, c: typeof VIDE) => {
    const usd = cout(m, c)
    return usd === undefined ? '?' : dollars(usd)
  }
  const g = (m: string, c: typeof VIDE) => carbone(impact(m, c).gco2e).replace('CO₂e', '')
  const complet = tableau(
    ['modèle', 'entrée', 'sortie', 'lu', 'écrit', `${EMOJI.cout} coût`, `${EMOJI.impact} gCO₂e`],
    modeles.map(([m, c]) => [
      nomCourt(m),
      tokens(c.input),
      tokens(c.output),
      tokens(c.cacheRead),
      tokens(c.cacheWrite),
      prix(m, c),
      g(m, c),
    ]),
  )
  if (Math.max(...complet.map(colonnes)) <= largeur) return [...complet, couper(AIDE, largeur)]
  return tableau(
    ['modèle', `${EMOJI.cout} coût`, `${EMOJI.impact} gCO₂e`],
    modeles.map(([m, c]) => [nomCourt(m), prix(m, c), g(m, c)]),
  ).map(l => couper(l, largeur))
}

/** Une ligne par sous-agent, les plus chers d'abord, au plus `place` lignes. */
export function parAgent(cumul: Cumul | null, largeur: number, place: number, maintenant = 0): string[] {
  const tournent = cumul?.enCours ?? {}
  // En cours d'abord (le plus ancien en tête), à la place du coût et de l'impact.
  const enCours = Object.values(tournent)
    .sort((x, y) => x.debut - y.debut)
    .map(a => {
      const modele = a.model ? ` · ${nomCourt(a.model)}` : ''
      const description = a.description ? ` « ${couper(a.description, 28)} »` : ''
      const ecoule = duree((maintenant || a.debut) - a.debut)
      return couper(`· ${a.type} · ${EMOJI.enCours} en cours · ${ecoule}${modele}${description}`, largeur)
    })
  const agents = Object.entries(cumul?.agents ?? {})
    .filter(([id]) => !(id in tournent))
    .map(([, a]) => a)
    .map(a => {
      const b = bilan(a.modeles)
      const modeles = Object.keys(a.modeles).map(nomCourt).join('+') || '—'
      return { a, b, modeles }
    })
    .filter(x => x.b.tokens > 0)
    .sort((x, y) => y.b.usd - x.b.usd)
  if (enCours.length + agents.length === 0 || place <= 0) return []
  if (enCours.length >= place) {
    const gardes = Math.max(0, place - 1)
    return [...enCours.slice(0, gardes), couper(`· ${enCours.length - gardes + agents.length} autres`, largeur)]
  }
  place -= enCours.length
  if (agents.length === 0) return enCours
  const montres = agents.length > place ? agents.slice(0, Math.max(0, place - 1)) : agents
  const lignes = montres.map(({ a, b, modeles }) => {
    // La description vient en dernier : c'est elle que la largeur coupe d'abord.
    const description = a.description ? ` « ${couper(a.description, 28)} »` : ''
    return couper(`· ${a.type} · ${dollars(b.usd)} · ${carbone(b.gco2e)} · ${modeles}${description}`, largeur)
  })
  if (montres.length < agents.length) {
    const reste = agents.slice(montres.length).reduce((s, x) => s + x.b.usd, 0)
    lignes.push(couper(`· ${agents.length - montres.length} autres · ${dollars(reste)}`, largeur))
  }
  return [...enCours, ...lignes]
}

/** Commande du plugin agent-cost-kit qui relit toute la session depuis les transcriptions. */
export function analyse(sessionId: string | undefined): string {
  const session = sessionId ? ` --session ${sessionId.slice(0, 8)}` : ''
  return `/agent-cost-kit:mesurer-couts${session}`
}

export function pied(coutMoteur: number | undefined, largeur: number, sessionId?: string): string[] {
  const etroit = largeur < 72
  const mix = TARIFS.ecologits.mix_par_defaut
  const moteur =
    coutMoteur === undefined ? '' : ` · moteur : ${dollars(coutMoteur)} (officiel)`
  const methode =
    METHODE === 'impactia'
      ? etroit
        ? `${EMOJI.impact} ImpactIA (expérimental), ${mix} : entrée comptée, cache lu 0 à 100 %`
        : `${EMOJI.impact} Impact : ImpactIA expérimental (PR EcoLogits #259), mix ${mix}, entrée comptée, cache lu compté de 0 à 100 %`
      : etroit
        ? `${EMOJI.impact} EcoLogits, ${mix} : sortie seule, cache non compté`
        : `${EMOJI.impact} Impact : EcoLogits (ecologits.ai), mix ${mix}, sortie seule, cache non compté`
  const lignes = etroit
    ? [
        methode,
        `${EMOJI.cout} ≈ recalculé, cache 5 min / 1 h${moteur}`,
        `${EMOJI.analyse} ${analyse(sessionId)}`,
      ]
    : [
        methode,
        `${EMOJI.cout} ≈ recalculé par le kit (tarifs publics, sous-agents compris)${moteur}`,
        `${EMOJI.analyse} Analyse complète et pistes d’optimisation : ${analyse(sessionId)} (plugin agent-cost-kit)`,
      ]
  return lignes.map(l => couper(l, largeur))
}

export function contexte(c: Contexte | undefined, largeur: number): string[] {
  if (!c) return [`${EMOJI.contexte} Contexte : pas encore mesuré.`]
  const tete = `${EMOJI.contexte} Contexte : ${tokens(c.total)} / ${tokens(c.fenetre)} (${c.pourcent} %), estimation locale`
  const rangs = c.categories
    .filter(k => k.tokens > 0)
    .map(k => `  ${k.nom} : ${tokens(k.tokens)} (${Math.round((100 * k.tokens) / Math.max(1, c.fenetre))} %)`)
  return [tete, ...rangs].map(l => couper(l, largeur))
}

/** Lignes discrètes des niveaux 1 et 2 : tarif d'une version plus ancienne, changements de modèle. Vide le plus souvent. */
export function signalements(cumul: Cumul | null, maintenant: number, decalage: Decalage): string[] {
  const lignes = Object.entries(cumul?.modeles ?? {}).flatMap(([modele, c]) => {
    const cle = totalTokens(c) > 0 ? versionAnterieure(modele) : undefined
    return cle ? [`⚠ ${nomCourt(modele)} au tarif de ${nomCourt(cle)}, version plus ancienne (tarifs.json à compléter)`] : []
  })
  const suite = changements(cumul?.fils)
  const dernier = suite[suite.length - 1]
  if (dernier) {
    const nombre = suite.length > 1 ? `${suite.length} changements de modèle, dernier` : 'Changement de modèle'
    lignes.push(`${nombre} : ${nomCourt(dernier.de)} → ${nomCourt(dernier.vers)} (${remise(dernier.instant, maintenant, decalage)})`)
  }
  return lignes
}

/** Niveau 0 : `⚠ bascule` (changement de modèle dans un fil), `⚠ tarif` (tarif d'une version plus ancienne), ou les deux. Vide sinon. */
export function indicateur(cumul: Cumul | null): string {
  const tarif = Object.entries(cumul?.modeles ?? {}).some(([m, c]) => totalTokens(c) > 0 && versionAnterieure(m))
  return [changements(cumul?.fils).length > 0 ? '⚠ bascule' : '', tarif ? '⚠ tarif' : ''].filter(Boolean).join(' · ')
}

/** Les lignes de texte sous la ligne de tête, selon le niveau. */
export function corps(entree: Entree): string[] {
  const { cumul, niveau, largeur, lignesMax } = entree
  if (niveau === 0) return []
  const modeles = parModele(cumul, largeur)
  const basDePage = pied(entree.coutMoteur, largeur, cumul?.sessionId)
  const ctx = niveau === 2 ? contexte(entree.contexte, largeur) : []
  const q = quotas(entree.limites ?? [], entree.instant ?? 0, entree.decalage ?? decalagePoste)
  const ligneQuotas = q.length > 0 ? [couper(`Quotas (officiels) : ${q.join(' · ')}`, largeur)] : []
  const ligneDuCache = ligneCache(entree.cache, entree.instant ?? 0, entree.tokensContexte).map(l => couper(l, largeur))
  const alertes = signalements(cumul, entree.instant ?? 0, entree.decalage ?? decalagePoste).map(l => couper(l, largeur))
  const place = lignesMax - 1 - modeles.length - alertes.length - ligneDuCache.length - ligneQuotas.length - basDePage.length - ctx.length
  return [...modeles, ...parAgent(cumul, largeur, place, entree.maintenant), ...alertes, ...ligneDuCache, ...ligneQuotas, ...basDePage, ...ctx]
}
