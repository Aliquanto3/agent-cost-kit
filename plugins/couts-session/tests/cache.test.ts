import { describe, expect, test, mock } from 'claude-code/testing'
import type { Engine } from 'claude-code/testing'
import type { On, RenderElement } from 'claude-code'

import type { CacheEtat } from '../hooks/calcul'
import { compteCache, minutesCache, surcoutCache } from '../hooks/calcul'
import { ttlCache } from '../hooks/historique'
import { cacheNiveau0, ligneCache } from '../hooks/rendu'

const PLUGIN = 'couts-session'
const DOSSIER = '/home/x/.claude/projects/-w'
const PRINCIPAL = `${DOSSIER}/S1.jsonl`
const DEPART = Date.parse('2026-12-21T10:00:00+01:00')
const MIN = 60_000
const OPUS = 'claude-opus-5-5'

type Monde = { fichiers: Record<string, string>; lectures: number; rendus: number; tokens: number }

/** Le moteur sous le plugin : session, usage (contexte réglable), fichiers en mémoire, store. */
function monde(on: On, fichiers: Record<string, string> = {}): Monde {
  const m: Monde = { fichiers, lectures: 0, rendus: 0, tokens: 150_000 }
  const store: Record<string, unknown> = {}
  const norme = (p: string) => p.split(String.fromCharCode(92)).join('/').replace(/^[A-Za-z]:/, '')
  on('ui.render', { component: 'AbovePrompt' }, () => ({ type: 'engine', ref: 0 }) as RenderElement)
  on('store.get', (_$, e) => ({ value: store[e.key] }))
  on('store.set', (_$, e) => ((store[e.key] = e.value), { value: undefined }))
  on('store.delete', (_$, e) => (delete store[e.key], { value: undefined }))
  on('store.keys', () => ({ value: Object.keys(store) }))
  on('ui.log', () => ({ value: undefined }))
  on('session.id', () => ({ value: 'S1' }))
  on('session.cwd', () => ({ value: '/w' }))
  on('session.root', () => ({ value: '/w' }))
  on('session.usage', () => {
    m.rendus += 1
    return { value: { startedAt: 1000, context: { window: 200000, tokens: m.tokens, percent: 25 }, rateLimits: [], cost: { usd: 1 } } } as never
  })
  on('env.get', (_$, e) => ({ value: e.name === 'USERPROFILE' ? '/home/x' : undefined }))
  on('fs.exists', (_$, e) => ({ value: norme(e.path) in m.fichiers || Object.keys(m.fichiers).some(k => k.startsWith(`${norme(e.path)}/`)) }))
  on('fs.list', () => ({ value: [] }))
  on('fs.read', (_$, e) => {
    const chemin = norme(e.path)
    if (chemin === PRINCIPAL) m.lectures += 1
    const texte = m.fichiers[chemin]
    if (texte === undefined || texte === 'TROP_GROS') throw new Error('over 4 MiB')
    return { value: texte }
  })
  on('agent.list', () => ({ value: [] }))
  on('turn.start', (_$, e) => ({ turnId: e.turnId }))
  on('turn.complete', () => ({ text: '' }))
  on('session.start', (_$, e) => ({ cwd: e.cwd }))
  on('session.end', (_$, e) => ({ sessionId: e.sessionId }))
  return m
}

const fin = (agentId?: string, model = OPUS) => ({
  answer: '',
  durationMs: 10,
  isAborted: false,
  turnId: `t-${Math.random()}`,
  reason: 'answer' as const,
  agentId,
  usage: { model, input_tokens: 10, output_tokens: 20, cache_read_input_tokens: 1000, cache_creation_input_tokens: 100 },
})

/** Une ligne de transcription principale : une réponse de l'assistant et sa ventilation d'écriture de cache. */
const ligne = (id: string, creation?: Record<string, number>, extra: Record<string, unknown> = {}) =>
  JSON.stringify({
    type: 'assistant',
    timestamp: '2026-12-21T09:00:00Z',
    message: { id, role: 'assistant', model: OPUS, usage: { output_tokens: 10, ...(creation ? { cache_creation: creation } : {}) } },
    ...extra,
  })
const transcription = (...lignes: string[]) => lignes.join('\n')
const H1 = transcription(ligne('m1', { ephemeral_1h_input_tokens: 5000, ephemeral_5m_input_tokens: 0 }))
const M5 = transcription(ligne('m1', { ephemeral_1h_input_tokens: 0, ephemeral_5m_input_tokens: 5000 }))

const plein = { columns: 120, rows: 40, isFullscreen: true }
const props = { hasSurvey: false, isCollapsed: false, isWorking: false, maxRows: 20, bodyColumns: 140, scroll: { offset: 0, bodyRows: 19 }, view: {} }
const monter = ($: Engine) => $.ui.mount({ plugin: PLUGIN, surface: 'terminal', component: 'AbovePrompt', props, viewport: plein })
const enTete = async (ui: { find: (q: { key: string }) => Promise<unknown> }) => JSON.stringify(await ui.find({ key: 'niveau' }))
const lignes = async (ui: { findAll: (q: { type: string }) => Promise<{ text: string }[]> }) => (await ui.findAll({ type: 'Text' })).map(t => t.text)

describe('compte à rebours, niveau 0', () => {
  test('TTL de 5 min : rien à 10:01, « 2 min » à 10:03:30, « < 1 min », froid à 10:06, plus rien à 10:40', async ($, on) => {
    monde(on, { [PRINCIPAL]: M5 })
    const horloge = mock.clock(on, { now: DEPART })
    await $.turn.complete(fin())
    const ui = await monter($)
    await horloge.advance(1 * MIN)
    expect(await enTete(ui)).not.toContain('❄')
    await horloge.advance(2.5 * MIN)
    expect(await enTete(ui)).toContain('❄ cache 2 min')
    await horloge.advance(1 * MIN) // 10:04:30
    expect(await enTete(ui)).toContain('❄ cache < 1 min')
    await horloge.advance(1.5 * MIN) // 10:06:00
    expect(await enTete(ui)).toContain('❄ cache froid')
    await horloge.advance(34 * MIN) // 10:40:00
    expect(await enTete(ui)).not.toContain('❄')
  })

  test('TTL d’une heure (ephemeral_1h_input_tokens > 0) : rien à 10:30, « 8 min » à 10:52', async ($, on) => {
    monde(on, { [PRINCIPAL]: H1 })
    const horloge = mock.clock(on, { now: DEPART })
    await $.turn.complete(fin())
    const ui = await monter($)
    await horloge.advance(30 * MIN)
    expect(await enTete(ui)).not.toContain('❄')
    await horloge.advance(22 * MIN) // 10:52
    expect(await enTete(ui)).toContain('❄ cache 8 min')
  })

  test('un tour de sous-agent à 10:04 ne relance pas le compte : le départ reste 10:00', async ($, on) => {
    monde(on, { [PRINCIPAL]: M5 })
    const horloge = mock.clock(on, { now: DEPART })
    await $.turn.complete(fin())
    const ui = await monter($)
    await horloge.advance(4 * MIN)
    await $.turn.complete(fin('A1', 'claude-sonnet-5-5'))
    await horloge.advance(30_000) // 10:04:30 : reste 30 s sur le départ de 10:00 (un départ à 10:04 n'afficherait rien)
    expect(await enTete(ui)).toContain('❄ cache < 1 min')
    await horloge.advance(1 * MIN) // 10:05:30 : expiré depuis 10:05
    expect(await enTete(ui)).toContain('❄ cache froid')
  })

  test('un nouveau tour principal relance le compte', async ($, on) => {
    monde(on, { [PRINCIPAL]: M5 })
    const horloge = mock.clock(on, { now: DEPART })
    await $.turn.complete(fin())
    const ui = await monter($)
    await horloge.advance(6 * MIN)
    expect(await enTete(ui)).toContain('❄ cache froid')
    await $.turn.complete(fin())
    expect(await enTete(ui)).not.toContain('❄')
  })

  test('/clear : le compte disparaît', async ($, on) => {
    monde(on, { [PRINCIPAL]: M5 })
    const horloge = mock.clock(on, { now: DEPART })
    await $.turn.complete(fin())
    const ui = await monter($)
    await horloge.advance(6 * MIN)
    expect(await enTete(ui)).toContain('❄ cache froid')
    await $.session.end({ reason: 'clear', sessionId: 'S1', resume: {} as never })
    expect(await enTete(ui)).not.toContain('❄')
  })
})

describe('ligne « Cache principal », niveaux 1 et 2', () => {
  test('150 000 tokens sur claude-opus-5-5, TTL de 5 min : « expire dans 3 min » et « +0,72 $ »', async ($, on) => {
    monde(on, { [PRINCIPAL]: M5 })
    const horloge = mock.clock(on, { now: DEPART })
    await $.turn.complete(fin())
    const ui = await monter($)
    await ui.press({ key: 'niveau' })
    await horloge.advance(2 * MIN)
    expect(await lignes(ui)).toContain('Cache principal : expire dans 3 min (TTL 5 min) · relancer après coûtera ≈ +0,72 $')
    await ui.press({ key: 'niveau' }) // niveau 2 : même ligne
    expect((await lignes(ui)).some(l => l.startsWith('Cache principal : expire dans 3 min'))).toBe(true)
  })

  test('TTL d’une heure : surcoût à 8 $ − 0,20 $ par Mtok', async ($, on) => {
    monde(on, { [PRINCIPAL]: H1 })
    mock.clock(on, { now: DEPART })
    await $.turn.complete(fin())
    const ui = await monter($)
    await ui.press({ key: 'niveau' })
    expect(await lignes(ui)).toContain('Cache principal : expire dans 60 min (TTL 1 h) · relancer après coûtera ≈ +1,17 $')
  })

  test('sans transcription lisible : 5 min « supposé » ; transcription de plus de 4 Mio : idem', async ($, on) => {
    monde(on, {})
    mock.clock(on, { now: DEPART })
    await $.turn.complete(fin())
    const ui = await monter($)
    await ui.press({ key: 'niveau' })
    expect(await lignes(ui)).toContain('Cache principal : expire dans 5 min (TTL 5 min, supposé) · relancer après coûtera ≈ +0,72 $')
  })

  test('transcription trop grosse : 5 min supposé, sans échec du tour', async ($, on) => {
    monde(on, { [PRINCIPAL]: 'TROP_GROS' })
    mock.clock(on, { now: DEPART })
    await $.turn.complete(fin())
    const ui = await monter($)
    await ui.press({ key: 'niveau' })
    expect((await lignes(ui)).some(l => l.includes('(TTL 5 min, supposé)'))).toBe(true)
  })

  test('modèle sans tarif : pas de montant', async ($, on) => {
    monde(on, { [PRINCIPAL]: M5 })
    mock.clock(on, { now: DEPART })
    await $.turn.complete(fin(undefined, 'modele-inconnu'))
    const ui = await monter($)
    await ui.press({ key: 'niveau' })
    expect(await lignes(ui)).toContain('Cache principal : expire dans 5 min (TTL 5 min)')
  })

  test('usage sans modèle : ligne sans montant, sans erreur', async ($, on) => {
    monde(on, { [PRINCIPAL]: M5 })
    mock.clock(on, { now: DEPART })
    const { model: _m, ...usage } = fin().usage
    await $.turn.complete({ ...fin(), usage: usage as never })
    const ui = await monter($)
    await ui.press({ key: 'niveau' })
    expect(await lignes(ui)).toContain('Cache principal : expire dans 5 min (TTL 5 min)')
  })
})

describe('durée de vie lue dans la transcription', () => {
  test('au plus une lecture par 5 min ; sans écriture dans la réponse, la dernière durée connue', async ($, on) => {
    const m = monde(on, { [PRINCIPAL]: H1 })
    const horloge = mock.clock(on, { now: DEPART })
    await $.turn.complete(fin())
    expect(m.lectures).toBe(1)
    await horloge.advance(2 * MIN)
    m.fichiers[PRINCIPAL] = M5 // changement non vu : la lecture est limitée à une par 5 min
    await $.turn.complete(fin())
    expect(m.lectures).toBe(1)
    await horloge.advance(4 * MIN) // 10:06 : 6 min après la première lecture
    m.fichiers[PRINCIPAL] = transcription(ligne('m2')) // réponse sans écriture de cache
    await $.turn.complete(fin())
    expect(m.lectures).toBe(2)
    const ui = await monter($)
    await ui.press({ key: 'niveau' })
    expect(await lignes(ui)).toContain('Cache principal : expire dans 60 min (TTL 1 h) · relancer après coûtera ≈ +1,17 $')
  })

  test('un tour de sous-agent ne lit pas la transcription', async ($, on) => {
    const m = monde(on, { [PRINCIPAL]: H1 })
    mock.clock(on, { now: DEPART })
    await $.turn.complete(fin('A1'))
    expect(m.lectures).toBe(0)
  })

  test('durée supposée (réponse pas encore écrite au turn.complete) : une seule relecture au battement suivant', async ($, on) => {
    const m = monde(on, { [PRINCIPAL]: '' }) // transcription présente, réponse du tour pas encore écrite
    const horloge = mock.clock(on, { now: DEPART })
    await $.turn.complete(fin())
    expect(m.lectures).toBe(1)
    m.fichiers[PRINCIPAL] = H1 // la réponse arrive dans la transcription après la fin du tour
    const ui = await monter($)
    await ui.press({ key: 'niveau' })
    await horloge.advance(30_000)
    expect(m.lectures).toBe(2)
    expect(await lignes(ui)).toContain('Cache principal : expire dans 60 min (TTL 1 h) · relancer après coûtera ≈ +1,17 $')
    await horloge.advance(2 * MIN)
    expect(m.lectures).toBe(2)
  })

  test('durée toujours introuvable : une seule relecture, pas une par battement', async ($, on) => {
    const m = monde(on, { [PRINCIPAL]: transcription(ligne('m1')) })
    const horloge = mock.clock(on, { now: DEPART })
    await $.turn.complete(fin())
    await horloge.advance(4 * MIN)
    expect(m.lectures).toBe(2)
  })
})

describe('minuteur', () => {
  test('sans sous-agent, tourne tant que le compte est à montrer, puis s’arrête 30 min après l’expiration', async ($, on) => {
    const m = monde(on, { [PRINCIPAL]: M5 })
    const horloge = mock.clock(on, { now: DEPART })
    await $.turn.complete(fin())
    await monter($)
    const avant = m.rendus
    await horloge.advance(30_000)
    expect(m.rendus).toBeGreaterThan(avant) // le battement redessine
    await horloge.advance(34 * MIN) // 10:34:30 : froid depuis 29 min 30 s
    const encore = m.rendus
    await horloge.advance(30_000) // 10:35:00 : fin des 30 min, ce battement arrête le minuteur
    await horloge.advance(10 * MIN)
    const apres = m.rendus
    await horloge.advance(10 * MIN)
    expect(encore).toBeGreaterThan(avant)
    expect(m.rendus).toBe(apres) // plus aucun battement
  })

  test('aucun tour principal : pas de minuteur', async ($, on) => {
    const m = monde(on, {})
    const horloge = mock.clock(on, { now: DEPART })
    await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
    await monter($)
    const avant = m.rendus
    await horloge.advance(10 * MIN)
    expect(m.rendus).toBe(avant)
  })
})

describe('ttlCache (lecture de la transcription)', () => {
  test('1 h, 5 min, ou rien', () => {
    expect(ttlCache(H1)).toBe('1h')
    expect(ttlCache(M5)).toBe('5m')
    expect(ttlCache(transcription(ligne('m1')))).toBeUndefined()
    expect(ttlCache(transcription(ligne('m1', { ephemeral_1h_input_tokens: 0, ephemeral_5m_input_tokens: 0 })))).toBeUndefined()
    expect(ttlCache('')).toBeUndefined()
    expect(ttlCache('pas du json\n{}')).toBeUndefined()
  })

  test('la dernière réponse décide ; sidechain et synthétique ignorés', () => {
    expect(ttlCache(transcription(ligne('m1', { ephemeral_1h_input_tokens: 5 }), ligne('m2', { ephemeral_5m_input_tokens: 5 })))).toBe('5m')
    expect(ttlCache(transcription(ligne('m1', { ephemeral_5m_input_tokens: 5 }), ligne('m2', { ephemeral_1h_input_tokens: 5 })))).toBe('1h')
    expect(ttlCache(transcription(ligne('m1', { ephemeral_5m_input_tokens: 5 }), ligne('m2', { ephemeral_1h_input_tokens: 5 }, { isSidechain: true })))).toBe('5m')
    const synthetique = JSON.stringify({ message: { id: 'm3', role: 'assistant', model: '<synthetic>', usage: { cache_creation: { ephemeral_1h_input_tokens: 5 } } } })
    expect(ttlCache(transcription(ligne('m1', { ephemeral_5m_input_tokens: 5 }), synthetique))).toBe('5m')
  })

  test('plusieurs lignes d’une même réponse : celle dont la sortie est la plus grande', () => {
    const a = JSON.stringify({ message: { id: 'm1', role: 'assistant', model: OPUS, usage: { output_tokens: 1, cache_creation: { ephemeral_5m_input_tokens: 5 } } } })
    const b = JSON.stringify({ message: { id: 'm1', role: 'assistant', model: OPUS, usage: { output_tokens: 9, cache_creation: { ephemeral_1h_input_tokens: 5 } } } })
    expect(ttlCache(transcription(a, b))).toBe('1h')
  })
})

describe('calculs du cache', () => {
  const c5: CacheEtat = { depart: 0, ttl: '5m', suppose: false, modele: OPUS }
  const c1: CacheEtat = { depart: 0, ttl: '1h', suppose: false, modele: OPUS }

  test('compteCache : vivant, froid (30 min), plus rien', () => {
    expect(compteCache(undefined, 0)).toBeUndefined()
    expect(compteCache(c5, 0)).toEqual({ froid: false, resteMs: 300_000 })
    expect(compteCache(c5, 299_999)).toEqual({ froid: false, resteMs: 1 })
    expect(compteCache(c5, 300_000)).toEqual({ froid: true, resteMs: 0 })
    expect(compteCache(c5, 300_000 + 30 * MIN - 1)).toEqual({ froid: true, resteMs: 0 })
    expect(compteCache(c5, 300_000 + 30 * MIN)).toBeUndefined()
    expect(compteCache(c5, -1)).toBeUndefined() // horloge avant le départ
  })

  test('minutesCache : minute supérieure, « < 1 min » sous 60 s', () => {
    expect(minutesCache(1)).toBe('< 1 min')
    expect(minutesCache(59_999)).toBe('< 1 min')
    expect(minutesCache(60_000)).toBe('1 min')
    expect(minutesCache(90_000)).toBe('2 min')
  })

  test('niveau 0 : seuils 2 min (5 min) et 10 min (1 h), froid, rien après', () => {
    expect(cacheNiveau0(c5, 3 * MIN)).toBe('')
    expect(cacheNiveau0(c5, 3 * MIN + 1)).toBe('❄ cache 2 min')
    expect(cacheNiveau0(c5, 5 * MIN)).toBe('❄ cache froid')
    expect(cacheNiveau0(c5, 36 * MIN)).toBe('')
    expect(cacheNiveau0(c1, 50 * MIN)).toBe('')
    expect(cacheNiveau0(c1, 50 * MIN + 1)).toBe('❄ cache 10 min')
    expect(cacheNiveau0(undefined, 0)).toBe('')
  })

  test('surcoutCache : opus 5.5 à 150 k, 5 min et 1 h ; hors tarif ou sans contexte : rien', () => {
    expect(Math.round((surcoutCache(OPUS, 150_000, '5m') ?? 0) * 100)).toBe(72)
    expect(Math.round((surcoutCache(OPUS, 150_000, '1h') ?? 0) * 100)).toBe(117)
    expect(surcoutCache('modele-inconnu', 150_000, '5m')).toBeUndefined()
    expect(surcoutCache(OPUS, undefined, '5m')).toBeUndefined()
  })

  test('surcoutCache : palier long contexte de Haiku 5.5 (x 5 au-delà de 100 000 tokens)', () => {
    // (1,25 × 0,10 − 0,01) $/Mtok = 0,115 $/Mtok ; x 5 au-delà du seuil.
    expect(Math.round((surcoutCache('claude-haiku-5-5', 100_000, '5m') ?? 0) * 1e6)).toBe(11_500)
    expect(Math.round((surcoutCache('claude-haiku-5-5', 150_000, '5m') ?? 0) * 1e6)).toBe(86_250)
  })

  test('ligneCache : vivant, froid, supposé, sans montant', () => {
    expect(ligneCache(c5, 2 * MIN, 150_000)).toEqual(['Cache principal : expire dans 3 min (TTL 5 min) · relancer après coûtera ≈ +0,72 $'])
    expect(ligneCache(c5, 4.5 * MIN, 150_000)).toEqual(['Cache principal : expire dans < 1 min (TTL 5 min) · relancer après coûtera ≈ +0,72 $'])
    expect(ligneCache(c5, 6 * MIN, 150_000)).toEqual(['Cache principal : froid (TTL 5 min) · la prochaine requête coûtera ≈ +0,72 $'])
    expect(ligneCache({ ...c5, suppose: true }, 2 * MIN, undefined)).toEqual(['Cache principal : expire dans 3 min (TTL 5 min, supposé)'])
    expect(ligneCache(c5, 40 * MIN, 150_000)).toEqual([])
    expect(ligneCache(undefined, 0, 150_000)).toEqual([])
  })
})
