import { describe, expect, mock, test } from 'claude-code/testing'
import type { On, RenderElement } from 'claude-code'

import type { Synthese } from '../hooks/rendu'
import { SYNTHESE } from './donnees'

const PLUGIN = 'suivi-run'
const SURFACES = ['terminal', 'desktop'] as const
const RACINE = '/projets/slm'
const DOSSIER = `${RACINE}/_bmad-output/implementation-artifacts`
const SCRIPT = '/kit/0.17.0/scripts/avancement_run.py'

type Monde = {
  store: Record<string, unknown>
  run: boolean
  synthese: Synthese
  echec?: string
  mtime: number
  lancements: (readonly string[])[]
  ouvertures: { id: string; focus?: true }[]
  fermetures: string[]
  notifications: string[]
  agents: string[]
}

/** Le moteur sous le mod : projet, fichiers, script (process.run), panneaux, store, notifications. */
function monde($: unknown, on: On, init: Partial<Monde> = {}): Monde {
  const m: Monde = {
    store: {},
    run: true,
    synthese: SYNTHESE,
    mtime: 1,
    lancements: [],
    ouvertures: [],
    fermetures: [],
    notifications: [],
    agents: [],
    ...init,
  }
  on('ui.render', { component: 'AbovePrompt' }, () => ({ type: 'engine', ref: 0 }) as RenderElement)
  on('store.get', (_$, e) => ({ value: m.store[e.key] }))
  on('store.set', (_$, e) => ((m.store[e.key] = e.value), { value: undefined }))
  on('ui.log', () => ({ value: undefined }))
  on('ui.open', (_$, e) => (m.ouvertures.push({ id: e.id, focus: e.focus }), { value: { isPlaced: true } }))
  on('ui.close', (_$, e) => (m.fermetures.push(e.id), { value: undefined }))
  // `ui.notify` n'existe qu'après 2.1.280 (version de la CI) : le nom littéral y empêcherait ce
  // fichier de charger. Là où il manque, le mod se replie sur un toast, compté pareil.
  if (typeof ($ as { ui?: { notify?: unknown } }).ui?.notify === 'function') {
    const NOTIFY = ['ui', 'notify'].join('.') as 'ui.notify'
    on(NOTIFY, (_$, e) => (m.notifications.push(e.text), { value: { isSent: true, channel: 'terminal' } }) as never)
  }
  on('ui.toast', (_$, e) => (m.notifications.push(e.text.replace(/^suivi-run · /, '')), { value: undefined }))
  on('command.register', () => ({ value: { command: 'suivi-run' } }) as never)
  on('session.root', () => ({ value: RACINE }))
  on('session.usage', () => ({
    value: { startedAt: 0, context: { window: 200000, tokens: 84000, percent: 42 }, rateLimits: [{ kind: 'five_hour', percentUsed: 63 }], cost: { usd: 1.5 } },
  }))
  on('agent.list', () => ({ value: m.agents.map(id => ({ id, description: '', type: 'dev-story', status: 'running' })) }) as never)
  on('env.get', (_$, e) => ({ value: ({ USERPROFILE: '/home/u' } as Record<string, string>)[e.name] }))
  // Le moteur rend les chemins au format du système (`C:\…` sous Windows) : on compare la fin.
  on('fs.exists', (_$, e) => {
    const p = e.path.split('\\').join('/')
    const fin = (s: string) => p.endsWith(s)
    return { value: fin(SCRIPT) || fin('/home/u/.claude/plugins/installed_plugins.json') || (m.run && p.includes(DOSSIER)) }
  })
  on('fs.stat', () => ({ value: { kind: 'file', size: 10, mtimeMs: m.mtime, isLink: false } }) as never)
  on('fs.read', () => ({
    value: JSON.stringify({
      version: 2,
      plugins: { 'agent-cost-kit@agent-cost-kit': [{ scope: 'user', installPath: '/kit/0.17.0', lastUpdated: '2026-10-27T10:00:00Z' }] },
    }),
  }))
  on('process.run', (_$, e) => {
    m.lancements.push(e.argv)
    const value = m.echec
      ? { exitCode: 1, stdout: '', stderr: `Traceback\n${m.echec}\n`, isStdoutTruncated: false, isStderrTruncated: false }
      : { exitCode: 0, stdout: JSON.stringify({ stories: {}, synthese: m.synthese }), stderr: '', isStdoutTruncated: false, isStderrTruncated: false }
    return { value }
  })
  on('agent.spawn', () => ({ model: 'claude-sonnet-5-5', agentId: 'A1' }))
  on('turn.complete', () => ({ text: '' }))
  on('session.start', (_$, e) => ({ cwd: e.cwd }))
  on('command.run', () => ({ text: 'moteur' }))
  return m
}

const PANE = (surface: (typeof SURFACES)[number]) =>
  ({
    plugin: PLUGIN,
    surface,
    component: 'Pane',
    requestId: 'suivi-run',
    props: { title: 'Run', isFocused: false, bodyColumns: 60, placement: 'dock', scroll: { offset: 0, bodyRows: 40 }, view: {} },
  }) as const

const BANDE = (surface: (typeof SURFACES)[number], isFullscreen = true) =>
  ({
    plugin: PLUGIN,
    surface,
    component: 'AbovePrompt',
    props: { hasSurvey: false, isWorking: false, maxRows: 20, bodyColumns: 100, scroll: { offset: 0, bodyRows: 19 }, view: {} },
    viewport: { columns: 120, rows: 40, isFullscreen },
  }) as const

async function textes(ui: { findAll: (q: { type: string }) => Promise<{ text: string }[]> }) {
  return (await ui.findAll({ type: 'Text' })).map(t => t.text)
}

const demarrer = async ($: { session: { start: (e: never) => Promise<unknown> } }, horloge: { settle: () => Promise<void> }) => {
  await $.session.start({ cwd: RACINE, surface: 'terminal', isInteractive: true } as never)
  await horloge.settle()
}

describe('panneau et bande', () => {
  for (const surface of SURFACES) {
    test(`déplié au démarrage, replié en un clic, déplié en un clic (${surface})`, async ($, on) => {
      const horloge = mock.clock(on, { now: 1_000 })
      const m = monde($, on)
      await demarrer($, horloge)
      expect(m.lancements).toEqual([['uv', 'run', '--no-project', 'python', SCRIPT, RACINE, '--json']])
      expect(m.ouvertures).toEqual([{ id: 'suivi-run', focus: undefined }])

      const pane = await $.ui.mount(PANE(surface))
      expect(JSON.stringify(await pane.find({ key: 'entete' }))).toContain('▾ Run slm · 🟡 · 52 % · fin 04:40')
      const lignes = await textes(pane)
      expect(lignes).toContain('Avancement')
      expect(lignes).toContain('🧪 2.6★ · review finie · 90 %')
      expect(lignes).toContain('🧠 contexte 42 % · ⏱ 5 h : 63 % · 💰 1,50 $')
      // déplié sans action en attente : la bande ne montre rien du mod
      const bande = await $.ui.mount(BANDE(surface))
      expect(await bande.find({ key: 'replie' })).toBeUndefined()
      expect(await bande.find({ key: 'agir' })).toBeUndefined()

      await pane.press({ key: 'entete' })
      expect(m.store['replie']).toBe(true)
      expect(m.fermetures).toEqual(['suivi-run'])
      const repliee = await $.ui.mount(BANDE(surface))
      const ligne = JSON.stringify(await repliee.find({ key: 'replie' }))
      expect(ligne).toContain('▸ Run slm · 🟡 · 52 % · fin 04:40')
      expect(ligne).not.toContain('touche 3')

      await repliee.press({ key: 'replie' })
      expect(m.store['replie']).toBe(false)
      expect(m.ouvertures).toHaveLength(2)
      expect(await (await $.ui.mount(BANDE(surface))).find({ key: 'replie' })).toBeUndefined()
    })
  }

  test('replié gardé d’une session à l’autre : pas d’ouverture, la ligne reste', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const m = monde($, on, { store: { replie: true } })
    await demarrer($, horloge)
    expect(m.ouvertures).toEqual([])
    const bande = await $.ui.mount(BANDE('terminal', false))
    expect(JSON.stringify(await bande.find({ key: 'replie' }))).toContain('(touche 3)')
  })

  test('action en attente : bande, notification une seule fois', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const synthese = { ...SYNTHESE, meteo: { emoji: '🔴', mot: 'bloqué', raisons: [] }, a_agir: [{ id: '2.11', motif: 'attend une décision : garder ?' }] }
    const m = monde($, on, { synthese })
    await demarrer($, horloge)
    expect(m.notifications).toEqual(['slm : 2.11 attend une décision : garder ?'])
    expect(m.store['notifiees']).toEqual(['slm|2.11|attend une décision : garder ?'])
    const bande = await $.ui.mount(BANDE('desktop'))
    expect(JSON.stringify(await bande.find({ key: 'agir' }))).toContain('🔴 2.11 attend une décision : garder ? · [voir]')
    await bande.press({ key: 'agir' })
    expect(m.ouvertures.at(-1)).toEqual({ id: 'suivi-run', focus: true })
    // nouvelle lecture (journal modifié) : pas de redite
    m.mtime = 2
    await horloge.advance(30_000)
    expect(m.lancements).toHaveLength(2)
    expect(m.notifications).toHaveLength(1)
  })

  test('fin du run notifiée une fois', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const m = monde($, on, { synthese: { ...SYNTHESE, reste: 0, fin_texte: 'terminé' }, store: { notifiees: [] } })
    await demarrer($, horloge)
    expect(m.notifications).toEqual(['slm : run terminé (13 / 25 stories)'])
  })

  test('relance : seulement si un fichier change, ou toutes les 5 min', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const m = monde($, on)
    await demarrer($, horloge)
    await horloge.advance(30_000)
    expect(m.lancements).toHaveLength(1)
    await horloge.advance(270_000)
    expect(m.lancements).toHaveLength(2)
  })

  test('erreur du script : une ligne dans le panneau, pas de plantage', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    monde($, on, { echec: 'ValueError: boom' })
    await demarrer($, horloge)
    const pane = await $.ui.mount(PANE('terminal'))
    expect(await textes(pane)).toContain('⚠ script en échec : ValueError: boom')
    expect(JSON.stringify(await pane.find({ key: 'entete' }))).toContain('▾ Run · ⚠ script en échec : ValueError: boom')
  })

  test('sous-agent en cours : type, modèle, durée, story', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    monde($, on, { agents: ['A1'] })
    await demarrer($, horloge)
    await $.agent.spawn({
      tool_use_id: 'tu1',
      prompt: 'x',
      description: 'Implémente la story 2.11',
      subagentType: 'dev-story',
      provider: { plugin: 'engine', tier: 'core' as const },
      parentModel: 'claude-opus-5-5',
      background: false,
      fork: false,
    } as never)
    await horloge.advance(120_000)
    const pane = await $.ui.mount(PANE('terminal'))
    let lignes = await textes(pane)
    expect(lignes).toContain('🤖 dev-story · sonnet-5-5 · 2 min · story 2.11')
    await $.turn.complete({ answer: '', durationMs: 1, isAborted: false, turnId: 't', reason: 'answer', agentId: 'A1' } as never)
    lignes = await textes(pane)
    expect(lignes).toContain('aucun sous-agent en cours')
  })

  test('sans run : silencieux, la commande le dit', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const m = monde($, on, { run: false })
    await demarrer($, horloge)
    expect(m.lancements).toEqual([])
    expect(m.ouvertures).toEqual([])
    const bande = await $.ui.mount(BANDE('terminal'))
    expect(await bande.find({ key: 'replie' })).toBeUndefined()
    const r = await $.command.run({ command: 'suivi-run', args: '' } as never)
    expect(r.text).toContain('aucun run autonome ici')
  })

  test('/suivi-run déplie un panneau replié', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const m = monde($, on, { store: { replie: true } })
    await demarrer($, horloge)
    const r = await $.command.run({ command: 'suivi-run', args: '' } as never)
    expect(r.text).toBe('suivi-run : panneau ouvert.')
    expect(m.store['replie']).toBe(false)
    expect(m.ouvertures).toEqual([{ id: 'suivi-run', focus: undefined }])
  })
})
