import type { Limite, Operation, SousAgent, Synthese, Usage } from '../types'
import { EMOJI, evaluer, pire } from './projection'
import type { Fenetre, Series } from './projection'

/**
 * Fonctions pures du mod (sans `$`, qui ne traverse pas un import) : lecture de la synthèse du
 * script, localisation du script, lignes du panneau et de la bande, alertes à notifier.
 */

export type Ligne = { texte: string; titre?: boolean }

export type Entree = {
  synthese: Synthese | null
  erreur?: string
  agents: SousAgent[]
  operations: Operation[]
  usage: Usage
  maintenant: number
  /** Décalage horaire (minutes, `getTimezoneOffset()`) ; absent : celui du poste à chaque instant. Les tests le fixent. */
  decalage?: Decalage
  /** Échantillons de quota (état du mod, lu seulement) : sans eux, le niveau suit le seul pourcentage. */
  series?: Series
  largeur: number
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

/** Heure d'un instant : `14:20` le même jour, `mar. 09:00` sous 7 × 24 h, `22/12` au-delà. */
export function quand(t: number, maintenant: number, decalage: Decalage): string {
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
      return l.remise === undefined || l.remise <= maintenant ? base : `${base} → ${quand(l.remise, maintenant, decalageMinutes)}`
    })
}
/** Emoji du plan de base à présentation emoji : deux colonnes (même table que couts-session). */
const LARGES_BMP: [number, number][] = [
  [0x231a, 0x231b], [0x23e9, 0x23ec], [0x23f0, 0x23f0], [0x23f3, 0x23f3], [0x25fd, 0x25fe], [0x2614, 0x2615],
  [0x2648, 0x2653], [0x267f, 0x267f], [0x2693, 0x2693], [0x26a1, 0x26a1], [0x26aa, 0x26ab], [0x26bd, 0x26be],
  [0x26c4, 0x26c5], [0x26ce, 0x26ce], [0x26d4, 0x26d4], [0x26ea, 0x26ea], [0x26f2, 0x26f3], [0x26f5, 0x26f5],
  [0x26fa, 0x26fa], [0x26fd, 0x26fd], [0x2705, 0x2705], [0x270a, 0x270b], [0x2728, 0x2728], [0x274c, 0x274c],
  [0x274e, 0x274e], [0x2753, 0x2755], [0x2757, 0x2757], [0x2795, 0x2797], [0x27b0, 0x27b0], [0x27bf, 0x27bf],
  [0x2b1b, 0x2b1c], [0x2b50, 0x2b50], [0x2b55, 0x2b55],
]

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
  let largeurSortie = 0
  for (const c of texte) {
    // largeur cumulée : une passe, pas un recalcul de tout le préfixe à chaque caractère
    largeurSortie += colonnes(c)
    if (largeurSortie > n - 1) break
    sortie += c
  }
  return `${sortie}…`
}

/** Coupe un texte en lignes d'au plus `largeur` colonnes, aux espaces ; `retrait` devant les suites. */
export function envelopper(texte: string, largeur: number, retrait = ''): string[] {
  const n = Math.max(8, largeur)
  const lignes: string[] = []
  let courante = ''
  for (const mot of texte.split(/\s+/).filter(Boolean)) {
    const essai = courante ? `${courante} ${mot}` : mot
    if (colonnes(essai) <= n || !courante) {
      courante = essai
    } else {
      lignes.push(courante)
      courante = `${retrait}${mot}`
    }
  }
  if (courante) lignes.push(courante)
  return lignes.map(l => couper(l, n))
}

/**
 * Identifiant de story dans un texte, comme `ID` dans avancement_run.py : « 2.11 », « 3.1b », puis
 * « P1.0 » (préfixe, numéro pointé) et « C1 », « O4a » (hors epics) ; ni « v0.17.0 » ni « E2E ».
 */
const ID =
  /(?<![\w.])\d+\.\d+[a-z]?(?!\w|\.\d)|(?<![\w.#/-])[A-Z]{1,3}\d+\.\d+[a-z]?(?!\w|\.\d)|(?<![\w.#/-])[A-Z]{1,3}\d+[a-z]?(?!\w|\.\d)/
export function idStory(texte: string): string | undefined {
  return ID.exec(texte)?.[0]
}

/** Lit la sortie de `avancement_run.py --json` ; lève une erreur lisible si la synthèse manque. */
export function lireSynthese(stdout: string): Synthese {
  let brut: unknown
  try {
    brut = JSON.parse(stdout)
  } catch {
    throw new Error('sortie du script illisible (JSON attendu)')
  }
  const s = (brut as { synthese?: Partial<Synthese> & { erreur?: unknown } } | null)?.synthese
  if (s && typeof s.erreur === 'string') throw new Error(`synthèse en erreur : ${s.erreur}`)
  if (!s || typeof s.pct !== 'number' || !Array.isArray(s.a_agir) || !Array.isArray(s.puces)) {
    throw new Error('sortie du script sans synthèse : agent-cost-kit 0.27.0 ou plus récent requis')
  }
  return s as Synthese
}

/**
 * Chemin du script d'après `installed_plugins.json` (version 2) : l'installation la plus récente
 * (`lastUpdated`) de `agent-cost-kit@agent-cost-kit`, puis `scripts/avancement_run.py`.
 */
export function scriptInstalle(texte: string): string | undefined {
  let brut: unknown
  try {
    brut = JSON.parse(texte.replace(/^﻿/, ''))
  } catch {
    return undefined
  }
  const entrees = (brut as { plugins?: Record<string, unknown> } | null)?.plugins?.['agent-cost-kit@agent-cost-kit']
  if (!Array.isArray(entrees)) return undefined
  const valides = entrees.filter(
    (x): x is { installPath: string; lastUpdated?: string } => !!x && typeof x.installPath === 'string' && x.installPath !== '',
  )
  const date = (x: { lastUpdated?: string }) => {
    const t = Date.parse(x.lastUpdated ?? '')
    return Number.isNaN(t) ? 0 : t
  }
  const choisie = valides.reduce<(typeof valides)[number] | undefined>((m, x) => (!m || date(x) > date(m) ? x : m), undefined)
  return choisie ? `${choisie.installPath.replace(/[\\/]+$/, '')}/scripts/avancement_run.py` : undefined
}

/** Dossiers des worktrees sur une branche `chore/etat-run…`, d'après `git worktree list --porcelain` (CRLF, chemins Windows, détaché, prunable, dernière ligne vide absente). */
export function worktreesEtat(porcelain: string): string[] {
  const sortie: string[] = []
  let chemin: string | undefined
  let branche = ''
  const clore = () => {
    if (chemin !== undefined && branche.startsWith('chore/etat-run')) sortie.push(chemin)
    chemin = undefined
    branche = ''
  }
  for (const brut of porcelain.split('\n')) {
    const ligne = brut.replace(/\r$/, '')
    if (ligne.startsWith('worktree ')) {
      clore()
      chemin = ligne.slice('worktree '.length)
    } else if (ligne.startsWith('branch refs/heads/')) {
      branche = ligne.slice('branch refs/heads/'.length)
    } else if (ligne.trim() === '') {
      clore()
    }
  }
  clore()
  return sortie
}

export function duree(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000))
  if (s < 60) return `${s} s`
  const m = Math.floor(s / 60)
  if (m < 60) return `${m} min`
  return `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, '0')}`
}

export function barre(pct: number, n = 10): string {
  const plein = Math.min(n, Math.max(0, Math.floor((pct / 100) * n + 0.5)))
  return '█'.repeat(plein) + '░'.repeat(n - plein)
}

/** « fin 04:40 », « terminé » (« terminé, suivi incomplet ») ou « fin ? ». */
export function finCourte(s: Synthese): string {
  if (s.fin_texte.startsWith('terminé')) return s.fin_texte
  if (!s.fin) return 'fin ?'
  return `fin ${s.fin_texte.split(' (')[0]}`
}

/** En-tête du panneau (▾) ou ligne repliée de la bande (▸, avec le nombre d'actions en attente). */
export function tete(s: Synthese | null, replie: boolean, erreur: string | undefined, largeur: number, quota?: string): string {
  const fleche = replie ? '▸' : '▾'
  const morceaux = [`${fleche} Run${s ? ` ${s.projet}` : ''}`]
  if (s) morceaux.push(s.meteo.emoji, `${s.pct} %`, finCourte(s))
  if (s && replie && quota) morceaux.push(quota)
  if (s && replie && s.a_agir.length > 0) morceaux.push(`⚠ ${s.a_agir.length}`)
  if (erreur) morceaux.push(s ? '⚠ données non rafraîchies' : `⚠ ${erreur}`)
  if (!s && !erreur) morceaux.push('lecture…')
  // en dernier : coupé avant les alertes dans un panneau étroit
  if (s?.etat_ailleurs) morceaux.push(`état : ${s.etat_ailleurs}${s.etat_modifie ? ` · ${s.etat_modifie.slice(-5)}` : ''}`)
  return couper(morceaux.join(' · '), largeur)
}

const nomAgir = (id: string) => (id === 'run' ? 'le run' : id)

/** La bande du panneau déplié : la première action en attente, le nombre des autres. */
export function ligneAgir(s: Synthese | null, largeur: number): string | undefined {
  const [premier, ...autres] = s?.a_agir ?? []
  if (!premier) return undefined
  const suite = autres.length > 0 ? ` (+${autres.length})` : ''
  const fin = `${suite} · [voir]`
  return `${couper(`🔴 ${nomAgir(premier.id)} ${premier.motif}`, largeur - colonnes(fin))}${fin}`
}

/** Les fenêtres avec leur niveau : `🟡 7 j 72 % → mar. 09:00 (épuisement ≈ 15:40)`. Même ordre que `quotas`. */
export function quotasNiveaux(fenetres: readonly Fenetre[], maintenant: number, decalage: Decalage): string[] {
  const ordre = quotas(fenetres.map(f => ({ genre: f.genre, pct: f.pct, remise: f.remise })), maintenant, decalage)
  // `quotas` trie : on retrouve chaque fenêtre par son rang dans le même tri.
  const triees = fenetres.map((f, i) => ({ f, i })).sort((a, b) => (RANG[a.f.genre] ?? 9) - (RANG[b.f.genre] ?? 9) || a.i - b.i)
  return triees.map(({ f }, k) => {
    const fin = f.epuisement === undefined ? '' : ` (épuisement ≈ ${quand(f.epuisement, maintenant, decalage)})`
    return `${EMOJI[f.niveau]} ${ordre[k]}${fin}`
  })
}

/** `⏱ 7 j 92 %` : la pire fenêtre jaune ou rouge pour la ligne repliée, ou `undefined`. */
export function quotaPire(fenetres: readonly Fenetre[]): string | undefined {
  const p = pire(fenetres)
  return p ? `⏱ ${libelleLimite(p.genre)} ${pctAffiche(p.pct)} %` : undefined
}

/** Texte de notification : `Quota 7 j à 91 %, épuisement estimé vers 15:40 (remise mar. 09:00)`. */
export function texteQuota(f: Fenetre, maintenant: number, decalage: Decalage): string {
  const fin = f.epuisement === undefined ? '' : `, épuisement estimé vers ${quand(f.epuisement, maintenant, decalage)}`
  const rem = f.remise === undefined || f.remise <= maintenant ? '' : ` (remise ${quand(f.remise, maintenant, decalage)})`
  return `Quota ${libelleLimite(f.genre)} à ${pctAffiche(f.pct)} %${fin}${rem}`
}

const modeleCourt = (m?: string) => (m ? m.replace(/^claude-/, '') : '')
const euros = (usd: number) => `${usd.toFixed(2).replace('.', ',')} $`

/** Le corps du panneau déplié, sous l'en-tête : avancement, en cours, à savoir, epics, orchestrateur. */
export function panneau(e: Entree): Ligne[] {
  const n = Math.max(20, e.largeur)
  const L: Ligne[] = []
  const ligne = (texte: string) => L.push({ texte: couper(texte, n) })
  const titre = (texte: string) => L.push({ texte: couper(texte, n), titre: true })
  if (e.erreur) for (const l of envelopper(`⚠ ${e.erreur}`, n, '  ')) ligne(l)
  const s = e.synthese
  if (s) {
    titre('Avancement')
    ligne(`${barre(s.pct)} ${s.pct} % · ${s.faites} / ${s.total} stories`)
    ligne(`${s.en_cours} en cours, ${s.a_faire} à faire`)
    ligne(`Fin estimée : ${s.fin_texte}`)
    ligne(`Météo : ${s.meteo.emoji} ${s.meteo.mot}`)
    for (const r of s.meteo.raisons) for (const l of envelopper(`· ${r}`, n, '  ')) ligne(l)
    ligne(`Données du ${s.maintenant}`)

    titre('En cours')
    if (s.actives.length === 0) ligne('aucune story en cours')
    for (const a of s.actives) ligne(`${a.emoji} ${a.id}${a.pivot ? '★' : ''} · ${a.etape} · ${a.pct} %`)

    titre('À savoir')
    for (const x of s.a_agir) for (const l of envelopper(`⚠ ${nomAgir(x.id)} ${x.motif}`, n, '  ')) ligne(l)
    for (const p of s.puces) for (const l of envelopper(`• ${p}`, n, '  ')) ligne(l)

    if (s.epics.length > 1) {
      titre('Epics')
      for (const ep of s.epics) ligne(`${ep.statut} ${ep.id === -1 ? '—' : ep.id}${ep.nom ? ` · ${ep.nom}` : ''} · ${barre(ep.pct, 6)} ${ep.pct} %`)
    }
  }
  titre('Orchestrateur')
  if (e.agents.length === 0 && e.operations.length === 0) ligne('aucun sous-agent en cours')
  for (const a of e.agents) {
    const parts = [`🤖 ${a.type}`]
    if (a.modele) parts.push(modeleCourt(a.modele))
    parts.push(duree(e.maintenant - a.debut))
    if (a.story) parts.push(`story ${a.story}`)
    ligne(parts.join(' · '))
  }
  for (const o of e.operations) ligne(`⏳ ${o.genre === 'CI' ? 'CI attendue' : 'fusion'} depuis ${duree(e.maintenant - o.debut)}`)
  const u: string[] = []
  if (e.usage.contexte !== undefined) u.push(`🧠 contexte ${Math.round(e.usage.contexte)} %`)
  const q = quotasNiveaux(evaluer(e.usage.limites ?? [], e.series ?? new Map(), e.maintenant), e.maintenant, e.decalage ?? decalagePoste)
  if (q.length > 0) u.push(`⏱ ${q.join(' · ')}`)
  if (e.usage.cout !== undefined) u.push(`💰 ${euros(e.usage.cout)} (moteur)`)
  // Trop large pour une ligne : un groupe par ligne (🧠, ⏱, 💰), les quotas se replient avec un retrait.
  if (u.length > 0 && colonnes(u.join(' · ')) <= n) ligne(u.join(' · '))
  else for (const g of u) for (const l of envelopper(g, n, '  ')) ligne(l)
  return L
}

/**
 * Ce qui mérite une notification et ne l'a pas encore eue : chaque nouvelle action en attente, puis
 * la fin du run. `deja` : les clés déjà notifiées (gardées dans `$.store`).
 */
export function alertes(s: Synthese, deja: readonly string[]): { cle: string; texte: string }[] {
  const vues = new Set(deja)
  return enCours(s).filter(a => !vues.has(a.cle))
}

/** Les alertes que la synthèse porte en ce moment (actions en attente, fin du run). */
function enCours(s: Synthese): { cle: string; texte: string }[] {
  const sortie = s.a_agir.map(x => ({ cle: `${s.projet}|${x.id}|${x.motif}`, texte: `${s.projet} : ${nomAgir(x.id)} ${x.motif}` }))
  // Plan vide (aucune story au périmètre) : rien n'est terminé.
  if (s.reste === 0 && s.total > 0) sortie.push({ cle: `${s.projet}|fin`, texte: `${s.projet} : run terminé (${s.faites} / ${s.total} stories)` })
  return sortie
}

/**
 * Les clés à garder : celles des autres projets, et pour ce projet celles des alertes encore en cours.
 * Une alerte close (action traitée, nouveau run qui n'est plus terminé) oublie sa clé : si elle revient
 * (nouveau blocage, fin du run suivant dans le même projet), elle est notifiée de nouveau.
 */
export function cleGardees(s: Synthese, deja: readonly string[]): string[] {
  const actuelles = new Set(enCours(s).map(a => a.cle))
  return deja.filter(k => !k.startsWith(`${s.projet}|`) || actuelles.has(k))
}
