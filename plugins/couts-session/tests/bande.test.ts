import { describe, expect, test } from 'claude-code/testing'
import type { On, RenderElement, SessionContextBreakdown } from 'claude-code'

import type { Cumul } from '../types'
import { colonnes } from '../hooks/rendu'

const PLUGIN = 'couts-session'
const SURFACES = ['terminal', 'desktop'] as const

const BREAKDOWN = {
  categories: [
    { name: 'System prompt', tokens: 3000, color: 'promptBorder', isDeferred: false, kind: 'used' },
    { name: 'Messages', tokens: 47000, color: 'permission', isDeferred: false, kind: 'used' },
    { name: 'MCP tools (deferred)', tokens: 9000, color: 'inactive', isDeferred: true, kind: 'deferred' },
    { name: 'Free space', tokens: 150000, color: 'inactive', isDeferred: false, kind: 'free' },
  ],
  totalTokens: 50000,
  maxTokens: 200000,
  rawMaxTokens: 200000,
  percentage: 25,
} as unknown as SessionContextBreakdown

type Monde = { sessionId: string; startedAt: number; breakdowns: number; fulls: number; panne?: boolean; rateLimits?: unknown[]; sansLimites?: boolean; now: number }

/** Le moteur sous le plugin : session, usage, agents, fin de tour, store en mémoire (lisible). */
function monde(on: On, store: Record<string, unknown> = {}, bande = true): Monde {
  // Lundi 2026-12-21 10:00 (+01:00) : l'heure du moteur, lue au rendu pour les remises des quotas.
  const m: Monde = { sessionId: 'S1', startedAt: 1000, breakdowns: 0, fulls: 0, now: Date.parse('2026-12-21T10:00:00+01:00') }
  // Le moteur sous la bande : son propre nœud, que la bande garde sous elle.
  if (bande) on('ui.render', { component: 'AbovePrompt' }, () => ({ type: 'engine', ref: 0 }) as RenderElement)
  on('store.get', (_$, e) => ({ value: store[e.key] }))
  on('store.set', (_$, e) => ((store[e.key] = e.value), { value: undefined }))
  on('store.delete', (_$, e) => (delete store[e.key], { value: undefined }))
  on('store.keys', () => ({ value: Object.keys(store) }))
  on('ui.log', () => ({ value: undefined }))
  on('clock.now', () => ({ value: m.now }))
  on('session.id', () => ({ value: m.sessionId }))
  on('session.usage', (_$, e) => {
    if (e.breakdown === 'summary') m.breakdowns += 1
    if (e.breakdown === 'full') m.fulls += 1
    if (m.panne) throw new Error('usage indisponible')
    return {
      value: {
        startedAt: m.startedAt,
        context: { window: 200000, tokens: 50000, percent: 25, breakdown: e.breakdown ? BREAKDOWN : undefined },
        ...(m.sansLimites ? {} : { rateLimits: m.rateLimits ?? [] }),
        cost: { usd: 1.5 },
      },
    } as never
  })
  on('agent.list', () => ({ value: [] }))
  on('agent.spawn', () => ({ model: 'claude-sonnet-5-5', agentId: 'A1' }))
  on('turn.complete', () => ({ text: '' }))
  on('session.start', (_$, e) => ({ cwd: e.cwd }))
  return m
}

const lancement = (description: string, subagentType: string) => ({
  tool_use_id: 'tu1',
  prompt: 'x',
  description,
  subagentType,
  provider: { plugin: 'engine', tier: 'core' as const },
  parentModel: 'claude-opus-5-5',
  background: false,
  fork: false,
})

const tour = (model: string, sortie: number, agentId?: string) => ({
  answer: '',
  durationMs: 10,
  isAborted: false,
  turnId: `t-${Math.random()}`,
  reason: 'answer' as const,
  agentId,
  usage: {
    model,
    input_tokens: 1_000,
    output_tokens: sortie,
    cache_read_input_tokens: 1_000_000,
    cache_creation_input_tokens: 100_000,
  },
})

const plein = { columns: 120, rows: 40, isFullscreen: true }

const props = (bodyColumns: number) => ({
  hasSurvey: false,
  isCollapsed: false,
  isWorking: false,
  maxRows: 20,
  bodyColumns,
  scroll: { offset: 0, bodyRows: 19 },
  view: {},
})

async function texte(ui: { findAll: (q: { type: string }) => Promise<{ text: string }[]> }) {
  return (await ui.findAll({ type: 'Text' })).map(t => t.text)
}

describe('cumuls', () => {
  test('main et sous-agent, par modèle, gardés dans le store de la session', async ($, on) => {
    const store: Record<string, unknown> = {}
    monde(on, store)
    await $.agent.spawn(lancement('Implémente la story 3', 'dev-story'))
    await $.turn.complete(tour('claude-opus-5-5', 2000))
    await $.turn.complete(tour('claude-sonnet-5-5', 5000, 'A1'))
    await $.turn.complete(tour('claude-sonnet-5-5', 1000, 'A1'))
    const value = store['session:S1'] as Cumul | undefined
    expect(value?.tours).toBe(3)
    expect(value?.modeles['claude-sonnet-5-5']).toEqual({
      input: 2000,
      output: 6000,
      cacheRead: 2_000_000,
      cacheWrite: 200_000,
    })
    expect(value?.agents['A1']?.type).toBe('dev-story')
    expect(value?.agents['A1']?.description).toBe('Implémente la story 3')
    expect(Object.keys(value?.agents['A1']?.modeles ?? {})).toEqual(['claude-sonnet-5-5'])
    expect(store['sessions']).toEqual(['S1'])
  })

  test('un champ d’usage absent compte 0, sans NaN dans le cumul', async ($, on) => {
    const store: Record<string, unknown> = {}
    monde(on, store)
    const t = tour('claude-opus-5-5', 500)
    const { cache_read_input_tokens: _l, input_tokens: _e, ...partiel } = t.usage
    await $.turn.complete({ ...t, usage: partiel as typeof t.usage })
    const value = store['session:S1'] as Cumul | undefined
    expect(value?.modeles['claude-opus-5-5']).toEqual({ input: 0, output: 500, cacheRead: 0, cacheWrite: 100_000 })
  })

  test('un tour sans usage (interrompu) ne compte pas', async ($, on) => {
    const store: Record<string, unknown> = {}
    monde(on, store)
    await $.turn.complete({ ...tour('claude-opus-5-5', 10), usage: undefined, isAborted: true, reason: 'aborted' })
    expect(store['session:S1']).toBeUndefined()
  })

  test('reprise depuis le store, remise à zéro quand startedAt change (/clear)', async ($, on) => {
    const avant = {
      sessionId: 'S1',
      startedAt: 1000,
      tours: 1,
      modeles: { 'claude-opus-5-5': { input: 1, output: 1, cacheRead: 1, cacheWrite: 1 } },
      agents: {},
    }
    const store: Record<string, unknown> = { 'session:S1': avant }
    const m = monde(on, store)
    await $.turn.complete(tour('claude-opus-5-5', 10))
    expect((store['session:S1'] as Cumul).tours).toBe(2)
    m.startedAt = 5000
    await $.turn.complete(tour('claude-opus-5-5', 10))
    expect((store['session:S1'] as Cumul).tours).toBe(1)
    expect((store['session:S1'] as Cumul).startedAt).toBe(5000)
  })
})

describe('bande', () => {
  for (const surface of SURFACES) {
    test(`trois niveaux, boutons et niveau gardé (${surface})`, async ($, on) => {
      const store: Record<string, unknown> = {}
      const m = monde(on, store)
      await $.agent.spawn(lancement('Relit la story', 'reviewer'))
      await $.turn.complete(tour('claude-opus-5-5', 2000))
      await $.turn.complete(tour('claude-sonnet-5-5', 3000, 'A1'))
      const ui = await $.ui.mount({
        plugin: PLUGIN,
        surface,
        component: 'AbovePrompt',
        props: props(100),
        viewport: plein,
      })

      // 1. replié : toute la ligne est le bouton, sans tableau.
      expect(await texte(ui)).toHaveLength(0)
      const ligne = await ui.find({ key: 'niveau' })
      expect(JSON.stringify(ligne)).toMatch(/💰 ≈ .+ \$ · 📖 .+ lus · 🪶 .+ écrits · 🧠 50 k · 🌱 .+CO₂e estimé ▸/)
      expect(JSON.stringify(ligne)).not.toContain('touche 1')
      expect(await ui.find({ key: 'moins' })).toBeUndefined()

      // 2. déplié : tableau par modèle, sous-agent, pied.
      await ui.press({ key: 'niveau' })
      let lignes: string[]
      expect(store['niveau']).toBe(1)
      lignes = await texte(ui)
      expect(lignes.some(l => l.startsWith('modèle') && l.includes('écrit') && l.includes('🌱 gCO₂e'))).toBe(true)
      expect(lignes.some(l => l.startsWith('opus-5-5'))).toBe(true)
      expect(lignes.some(l => l.startsWith('· reviewer · ') && l.endsWith('sonnet-5-5 « Relit la story »'))).toBe(true)
      expect(lignes.some(l => l.includes('ImpactIA') && l.includes('entrée comptée'))).toBe(true)
      expect(lignes.some(l => l.includes('moteur : 1,50 $ (officiel)'))).toBe(true)
      expect(lignes.some(l => l.includes('🔍') && l.includes('/agent-cost-kit:mesurer-couts --session S1'))).toBe(true)
      expect(lignes.some(l => l.includes('Contexte'))).toBe(false)
      expect(m.breakdowns).toBe(0)

      // 3. déplié deux fois : contexte, estimation locale, jamais « full ».
      await ui.press({ key: 'niveau' })
      expect(store['niveau']).toBe(2)
      lignes = await texte(ui)
      expect(lignes.some(l => l.startsWith('🧠 Contexte : 50 k / 200 k (25 %)'))).toBe(true)
      expect(lignes.some(l => l.includes('Messages : 47 k'))).toBe(true)
      expect(lignes.some(l => l.includes('deferred'))).toBe(false)
      expect(m.breakdowns).toBeGreaterThan(0)
      expect(m.fulls).toBe(0)

      // 4. le même bouton replie ; « − » remonte d'un niveau.
      await ui.press({ key: 'niveau' })
      expect(await texte(ui)).toHaveLength(0)
      expect(store['niveau']).toBe(0)
      await ui.press({ key: 'niveau' })
      await ui.press({ key: 'niveau' })
      await ui.press({ key: 'moins' })
      expect(store['niveau']).toBe(1)
    })

    test(`largeur étroite (${surface})`, async ($, on) => {
      monde(on, { niveau: 2 })
      await $.session.start({ cwd: '/', surface, isInteractive: true })
      await $.turn.complete(tour('claude-opus-5-5', 2000))
      const ui = await $.ui.mount({ plugin: PLUGIN, surface, component: 'AbovePrompt', props: props(36) })
      const lignes = await texte(ui)
      expect(lignes.some(l => l.includes('Contexte'))).toBe(true)
      for (const l of lignes) expect(colonnes(l)).toBeLessThanOrEqual(36)
      expect(lignes.some(l => l.startsWith('modèle') && !l.includes('écrit'))).toBe(true)
    })
  }

  test('écran principal : la touche est rappelée', async ($, on) => {
    monde(on)
    const ui = await $.ui.mount({
      plugin: PLUGIN,
      surface: 'terminal',
      component: 'AbovePrompt',
      props: props(100),
      viewport: { ...plein, isFullscreen: false },
    })
    expect(JSON.stringify(await ui.find({ key: 'niveau' }))).toContain('(touche 1)')
  })

  describe('quotas', () => {
    const montage = (largeur = 160) => ({ plugin: PLUGIN, surface: 'terminal' as const, component: 'AbovePrompt' as const, props: props(largeur), viewport: plein })

    test('niveau 0 : seven_day à 82 % s’insère après le coût', async ($, on) => {
      const m = monde(on)
      m.rateLimits = [{ kind: 'five_hour', percentUsed: 12 }, { kind: 'seven_day', percentUsed: 82 }]
      await $.turn.complete(tour('claude-opus-5-5', 2000))
      const ligne = JSON.stringify(await (await $.ui.mount(montage())).find({ key: 'niveau' }))
      expect(ligne).toMatch(/💰 ≈ [^·]+ · ⏱ 7 j 82 % · 📖 /)
      expect(ligne).not.toContain('5 h')
    })

    test('niveau 0 : seven_day à 41 % ou à 69,6 % : pas de ⏱', async ($, on) => {
      const m = monde(on)
      await $.turn.complete(tour('claude-opus-5-5', 2000))
      for (const pct of [41, 69.6]) {
        m.rateLimits = [{ kind: 'seven_day', percentUsed: pct }]
        expect(JSON.stringify(await (await $.ui.mount(montage())).find({ key: 'niveau' }))).not.toContain('⏱')
      }
    })

    test('niveau 0 : étroit, le ⏱ tombe avant le coût', async ($, on) => {
      const m = monde(on)
      m.rateLimits = [{ kind: 'seven_day', percentUsed: 82 }]
      await $.turn.complete(tour('claude-opus-5-5', 2000))
      const ligne = JSON.stringify(await (await $.ui.mount(montage(80))).find({ key: 'niveau' }))
      expect(ligne).not.toContain('⏱')
      expect(ligne).toContain('💰 ≈ ')
    })

    test('niveau 1 : ligne « Quotas (officiels) » et pied qui nomme le total du moteur', async ($, on) => {
      const m = monde(on)
      // Remise du 7 j dans 30 h (autre jour quel que soit le fuseau : nom du jour et heure, selon le fuseau du poste), 5 h sans remise.
      m.rateLimits = [
        { kind: 'seven_day', percentUsed: 41.4, resetsAt: new Date(m.now + 30 * 3_600_000).toISOString() },
        { kind: 'five_hour', percentUsed: 63 },
        { kind: 'spend_limit', percentUsed: 104, resetsAt: '2000-01-01T00:00:00Z' },
      ]
      await $.turn.complete(tour('claude-opus-5-5', 2000))
      const ui = await $.ui.mount(montage())
      await ui.press({ key: 'niveau' })
      const lignes = await texte(ui)
      const q = lignes.find(l => l.startsWith('Quotas (officiels)'))
      expect(q).toMatch(/^Quotas \(officiels\) : 5 h 63 % · 7 j 41 % → (dim|lun|mar|mer|jeu|ven|sam)\. \d\d:\d\d · plafond 104 %$/)
      expect(lignes.some(l => l.startsWith('💰 ≈ recalculé par le kit (tarifs publics, sous-agents compris) · moteur : 1,50 $ (officiel)'))).toBe(true)
    })

    test('rateLimits vide ou absent : ni ⏱ ni ligne Quotas, à tous les niveaux', async ($, on) => {
      const m = monde(on)
      await $.turn.complete(tour('claude-opus-5-5', 2000))
      for (const sans of [false, true]) {
        m.sansLimites = sans
        const ui = await $.ui.mount(montage())
        if (!sans) await ui.press({ key: 'niveau' })
        expect((await texte(ui)).length).toBeGreaterThan(0)
        expect((await texte(ui)).some(l => l.includes('Quotas') || l.includes('⏱'))).toBe(false)
        expect(JSON.stringify(await ui.find({ key: 'niveau' }))).not.toContain('⏱')
      }
    })
  })

  test('usage en échec : la bande reste, sans 🧠', async ($, on) => {
    const m = monde(on)
    await $.turn.complete(tour('claude-opus-5-5', 2000))
    m.panne = true
    const ui = await $.ui.mount({ plugin: PLUGIN, surface: 'terminal', component: 'AbovePrompt', props: props(100) })
    const ligne = JSON.stringify(await ui.find({ key: 'niveau' }))
    expect(ligne).toMatch(/💰 ≈ .+ · 📖 .+ lus · 🪶 .+ écrits · 🌱/)
    expect(ligne).not.toContain('🧠')
  })

  test('/clear : la bande quitte l’ancienne session sans attendre un tour', async ($, on) => {
    const m = monde(on)
    on('session.end', (_$, e) => ({ sessionId: e.sessionId }))
    await $.turn.complete(tour('claude-opus-5-5', 2000))
    const ui = await $.ui.mount({ plugin: PLUGIN, surface: 'terminal', component: 'AbovePrompt', props: props(100) })
    expect(JSON.stringify(await ui.find({ key: 'niveau' }))).not.toContain('📖 0 lus')
    await $.session.end({ reason: 'clear', sessionId: 'S1', resume: {} as never })
    m.sessionId = 'S2'
    const apres = await $.ui.mount({ plugin: PLUGIN, surface: 'terminal', component: 'AbovePrompt', props: props(100) })
    expect(JSON.stringify(await apres.find({ key: 'niveau' }))).toContain('📖 0 lus')
  })

  test('garde ce que dessine un plugin en dessous', async ($, on) => {
    monde(on, {}, false)
    on('ui.render', { component: 'AbovePrompt' }, ($, e) => {
      const { Text } = $.ui.resolve(e)
      return h(Text, {}, 'autre bande') as RenderElement
    })
    const ui = await $.ui.mount({ plugin: PLUGIN, surface: 'terminal', component: 'AbovePrompt', props: props(80) })
    expect(await ui.find({ key: 'niveau' })).toBeDefined()
    expect(await texte(ui)).toContain('autre bande')
  })

  test('cède la place à un sondage', async ($, on) => {
    monde(on, {}, false)
    on('ui.render', { component: 'AbovePrompt' }, ($, e) => {
      const { Text } = $.ui.resolve(e)
      return h(Text, {}, 'sondage') as RenderElement
    })
    const ui = await $.ui.mount({
      plugin: PLUGIN,
      surface: 'terminal',
      component: 'AbovePrompt',
      props: { ...props(80), hasSurvey: true },
    })
    expect(await ui.find({ key: 'niveau' })).toBeUndefined()
    expect(await texte(ui)).toEqual(['sondage'])
  })
})

describe('changement de modèle en direct', () => {
  test('par fil : la session principale qui change est notée, un sous-agent sur un autre modèle non', async ($, on) => {
    const store: Record<string, unknown> = {}
    const m = monde(on, store)
    await $.agent.spawn(lancement('Story', 'dev-story'))
    await $.turn.complete(tour('claude-opus-5-6', 10))
    await $.turn.complete(tour('claude-sonnet-5-5', 10, 'A1'))
    m.now += 60_000
    await $.turn.complete(tour('claude-opus-5-5', 10))
    expect((store['session:S1'] as Cumul).fils).toEqual({
      '': [{ modele: 'claude-opus-5-6', instant: m.now - 60_000 }, { modele: 'claude-opus-5-5', instant: m.now }],
      A1: [{ modele: 'claude-sonnet-5-5', instant: m.now - 60_000 }],
    })
  })
  test('niveau 0 : ⚠ bascule dès le changement, rien avant', async ($, on) => {
    monde(on)
    const niveau0 = async () => JSON.stringify(await (await $.ui.mount({ plugin: PLUGIN, surface: 'terminal', component: 'AbovePrompt', props: props(160), viewport: plein })).find({ key: 'niveau' }))
    await $.turn.complete(tour('claude-opus-5-6', 2000))
    expect(await niveau0()).not.toContain('⚠')
    await $.turn.complete(tour('claude-opus-5-5', 2000))
    expect(await niveau0()).toMatch(/💰 ≈ [^·]+ · ⚠ bascule · 📖 /)
  })
})
