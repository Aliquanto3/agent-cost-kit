import type { Compteurs, Cumul, Segment } from '../types'
import { additionner, enchainer, VIDE } from './calcul'

/** Fenêtre de temps (ms depuis l'époque) des réponses à compter, bornes comprises. */
export type Fenetre = { debut: number; fin: number }

/** Tokens par modèle, dans l'ordre où les modèles apparaissent. */
export type ParModele = Record<string, Compteurs>

/** Un sous-agent relu : sa fiche et ses tokens. */
export type AgentRepris = { type: string; description: string; modeles: ParModele }

/** Ce que les transcriptions donnent avant la fusion dans le cumul. */
export type Historique = {
  tours: number
  modeles: ParModele
  agents: Record<string, AgentRepris>
  partielle: boolean
  jusqua: number
  /** Modèles successifs par fil (`''` : session principale, sinon l'id du sous-agent). */
  fils?: Record<string, Segment[]>
}

type Usage = Record<string, unknown>
export const nombre = (x: unknown) => (typeof x === 'number' && Number.isFinite(x) ? x : 0)

/**
 * Un appel par `message.id` : une même réponse occupe plusieurs lignes (un bloc par ligne), on garde
 * l'usage dont `output_tokens` est le plus grand, comme `appels()` de mesurer_couts.py. `vus` reçoit
 * les ids comptés et écarte ceux déjà comptés ailleurs (autres fichiers, session reprise qui recopie
 * l'ancienne). Ignorés : lignes non JSON, sans id, hors assistant, modèle `<synthetic>`, hors
 * fenêtre, et `isSidechain: true` si `sansSidechain` (fichier de la session principale).
 */
export function analyser(
  texte: string,
  fenetre: Fenetre,
  vus: Set<string>,
  sansSidechain = false,
  suite?: Segment[],
): ParModele {
  const appels = new Map<string, { modele: string; usage: Usage; instant: number }>()
  for (const ligne of texte.split('\n')) {
    if (!ligne.trim()) continue
    let entree: any
    try {
      entree = JSON.parse(ligne)
    } catch {
      continue
    }
    const message = entree?.message
    if (!message || message.role !== 'assistant' || typeof message.id !== 'string' || !message.id) continue
    if (sansSidechain && entree.isSidechain === true) continue
    const modele = String(message.model ?? '')
    if (!modele || modele === '<synthetic>') continue
    const instant = Date.parse(String(entree.timestamp ?? ''))
    if (!(instant >= fenetre.debut && instant <= fenetre.fin)) continue
    if (vus.has(message.id)) continue
    const usage: Usage = message.usage ?? {}
    const avant = appels.get(message.id)
    if (!avant || nombre(usage.output_tokens) >= nombre(avant.usage.output_tokens)) appels.set(message.id, { modele, usage, instant: avant?.instant ?? instant })
  }
  // `suite` reçoit les modèles successifs de cette transcription.
  suite?.push(...enchainer([...appels.values()].map(a => ({ modele: a.modele, instant: a.instant }))))
  const modeles: ParModele = {}
  for (const [id, { modele, usage }] of appels) {
    vus.add(id)
    const creation = usage.cache_creation as Record<string, unknown> | undefined
    const h = nombre(creation?.ephemeral_1h_input_tokens)
    const tour: Compteurs = {
      input: nombre(usage.input_tokens),
      output: nombre(usage.output_tokens),
      cacheRead: nombre(usage.cache_read_input_tokens),
      cacheWrite: nombre(usage.cache_creation_input_tokens),
      ...(h > 0 ? { cacheWrite1h: h } : {}),
    }
    modeles[modele] = additionner(modeles[modele] ?? VIDE, tour)
  }
  return modeles
}

/** Dossier de projet de Claude Code : tout caractère hors [A-Za-z0-9] devient « - ». */
export function nomDossierProjet(cwd: string): string {
  return cwd.replace(/[^A-Za-z0-9]/g, '-')
}

/** `agent-<id>.jsonl` -> id, sinon undefined. */
export function idSousAgent(nomFichier: string): string | undefined {
  return /^agent-(.+)\.jsonl$/.exec(nomFichier)?.[1]
}

function sommer(a: ParModele, b: ParModele): ParModele {
  const somme = { ...a }
  for (const [m, c] of Object.entries(b)) somme[m] = additionner(somme[m] ?? VIDE, c)
  return somme
}

function moins(a: Compteurs, b: Compteurs): Compteurs {
  const m = (x: number, y: number) => Math.max(0, x - y)
  const ecrit = m(a.cacheWrite, b.cacheWrite)
  // Un tour en direct sans part 1 h retranché d'un historique qui la ventile : la part 1 h restante ne
  // dépasse pas l'écriture restante, sinon elle passerait au tarif 1 h des écritures 5 min du cumul.
  const h = Math.min(m(a.cacheWrite1h ?? 0, b.cacheWrite1h ?? 0), ecrit)
  return {
    input: m(a.input, b.input),
    output: m(a.output, b.output),
    cacheRead: m(a.cacheRead, b.cacheRead),
    cacheWrite: ecrit,
    ...(h > 0 ? { cacheWrite1h: h } : {}),
  }
}

/**
 * Retire de l'historique un tour déjà compté en direct (fin de tour arrivée sans que le mod en ait
 * entendu le début, pour une boucle relue) : ses requêtes sont aussi dans les transcriptions. Planché à 0.
 */
export function retrancher(h: Historique, modele: string, tour: Compteurs, agentId?: string): void {
  if (h.modeles[modele]) h.modeles[modele] = moins(h.modeles[modele]!, tour)
  const a = agentId ? h.agents[agentId] : undefined
  if (a?.modeles[modele]) a.modeles[modele] = moins(a.modeles[modele]!, tour)
  h.tours = Math.max(0, h.tours - 1)
}

function fusionnerFils(a: Cumul['fils'], b: Cumul['fils']): Record<string, Segment[]> {
  const fils = { ...a }
  for (const [fil, suite] of Object.entries(b ?? {})) fils[fil] = enchainer([...(fils[fil] ?? []), ...suite])
  return fils
}

/**
 * Ajoute l'historique au cumul (qui a pu recevoir des `turn.complete` pendant la lecture) et pose la
 * marque `reprise`. Un sous-agent déjà connu du cumul voit ses tokens additionnés, pas écrasés.
 */
export function fusionner(c: Cumul, h: Historique): Cumul {
  const agents = { ...c.agents }
  for (const [id, a] of Object.entries(h.agents)) {
    const connu = agents[id]
    agents[id] = connu ? { ...connu, modeles: sommer(connu.modeles, a.modeles) } : a
  }
  return {
    ...c,
    tours: c.tours + h.tours,
    modeles: sommer(c.modeles, h.modeles),
    agents,
    fils: fusionnerFils(h.fils, c.fils),
    reprise: { jusqua: h.jusqua, ...(h.partielle ? { partielle: true } : {}) },
  }
}

/**
 * Durée de vie du cache selon la dernière réponse de la session principale de la transcription (même
 * lecture que `analyser` : un appel par `message.id`, usage dont `output_tokens` est le plus grand, sans
 * sidechain, ni `<synthetic>`) : `1h` si `ephemeral_1h_input_tokens > 0`, `5m` si `ephemeral_5m_input_tokens > 0`,
 * sinon `undefined` (la réponse n'a rien écrit : l'appelant garde la dernière durée connue).
 */
export function ttlCache(texte: string): '5m' | '1h' | undefined {
  const appels = new Map<string, Usage>()
  for (const ligne of texte.split('\n')) {
    if (!ligne.trim()) continue
    let entree: any
    try {
      entree = JSON.parse(ligne)
    } catch {
      continue
    }
    const message = entree?.message
    if (!message || message.role !== 'assistant' || typeof message.id !== 'string' || !message.id) continue
    if (entree.isSidechain === true) continue
    const modele = String(message.model ?? '')
    if (!modele || modele === '<synthetic>') continue
    const usage: Usage = message.usage ?? {}
    const avant = appels.get(message.id)
    // Une réponse relue plus loin reprend sa place d'ordre : la dernière ligne d'un id le range en dernier.
    if (!avant || nombre(usage.output_tokens) >= nombre(avant.output_tokens)) {
      appels.delete(message.id)
      appels.set(message.id, usage)
    }
  }
  const derniere = [...appels.values()].pop()
  const creation = derniere?.cache_creation as Record<string, unknown> | undefined
  if (nombre(creation?.ephemeral_1h_input_tokens) > 0) return '1h'
  if (nombre(creation?.ephemeral_5m_input_tokens) > 0) return '5m'
  return undefined
}
