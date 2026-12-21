import { describe, expect, mock, test } from 'claude-code/testing'
import type { On, RenderElement } from 'claude-code'

import type { Synthese } from '../types'
import { agent, SYNTHESE } from './donnees'
import { SORTIE } from './sortie-avancement'

const PLUGIN = 'suivi-run'
const SURFACES = ['terminal', 'desktop'] as const
const RACINE = '/projets/slm'
const DOSSIER = `${RACINE}/_bmad-output/implementation-artifacts`
const SCRIPT = '/kit/0.27.0/scripts/avancement_run.py'

type Monde = {
  store: Record<string, unknown>
  run: boolean
  synthese: Synthese
  /** Sortie brute du script, à la place de `{ synthese }` (sortie réelle versionnée, synthèse en erreur). */
  stdout?: string
  echec?: string
  mtime: number
  lancements: (readonly string[])[]
  ouvertures: { id: string; focus?: true }[]
  fermetures: string[]
  notifications: string[]
  agents: string[]
  /** Racine du projet de la session ; `apres` : celle d'après le lancement du script (projet changé pendant le calcul). */
  racine: string
  apres?: string
  /** Code de sortie forcé du script (2 : fichiers du run absents). */
  code?: number
  /** Variables d'environnement vues par le mod. */
  env: Record<string, string>
  /** Dossier d'état d'un worktree (existe sans que la racine ait des fichiers) et sa date de modification. */
  etat?: string
  mtimeEtat: number
  /** Appelé pendant le calcul du script (écriture concurrente d'un fichier du run). */
  pendant?: () => void
  /** Sortie de `git worktree list --porcelain` ; `gitEchec` : `code` de sortie non nul, ou `delai` (le moteur rejette). */
  porcelain: string
  gitEchec?: 'code' | 'delai'
  /** Racine d'après la recherche git (projet changé pendant la recherche). */
  apresGit?: string
  gits: (readonly string[])[]
  /** `rateLimits` rendus par `session.usage` ; `'absent'` : le champ manque. Défaut : `five_hour` à 63 %. */
  limites?: unknown[] | 'absent' | (() => unknown[])
  /** Écritures de `fs.write` (`$.fs.write` n'existe pas en 2.1.280) : chemin et texte. */
  ecritures: { path: string; text: string }[]
  /** Faux écho d'un moteur sans `fs.write` : l'écriture lève. */
  ecritureEchec?: boolean
  /** Vrai si le moteur testé connaît `fs.write`. */
  ecrit: boolean
  /** Faux : le moteur garde le panneau ouvert non dessiné (ouverture non demandée sous 144 colonnes). */
  place: boolean
}

/** Le moteur sous le mod : projet, fichiers, script (process.run), panneaux, store, notifications. */
function monde($: unknown, on: On, init: Partial<Monde> = {}): Monde {
  const m: Monde = {
    store: {},
    run: true,
    synthese: SYNTHESE,
    mtime: 1,
    mtimeEtat: 1,
    lancements: [],
    ouvertures: [],
    fermetures: [],
    notifications: [],
    ecritures: [],
    ecrit: false,
    agents: [],
    place: true,
    porcelain: '',
    gits: [],
    env: { USERPROFILE: '/home/u' },
    racine: RACINE,
    ...init,
  }
  on('ui.render', { component: 'AbovePrompt' }, () => ({ type: 'engine', ref: 0 }) as RenderElement)
  on('store.get', (_$, e) => ({ value: m.store[e.key] }))
  on('store.set', (_$, e) => ((m.store[e.key] = e.value), { value: undefined }))
  on('ui.log', () => ({ value: undefined }))
  on('ui.open', (_$, e) => (m.ouvertures.push({ id: e.id, focus: e.focus }), { value: m.place ? { isPlaced: true } : { isPlaced: false, reason: 'narrow' } }) as never)
  on('ui.panes', () => {
    const ouvert = m.ouvertures.length > 0 && m.fermetures.length < m.ouvertures.length
    return { value: ouvert ? [{ id: 'suivi-run', title: 'Run', isShown: m.place, isFocused: false, isPlaced: m.place }] : [] }
  })
  on('ui.close', (_$, e) => (m.fermetures.push(e.id), { value: undefined }))
  // `ui.notify` n'existe qu'après 2.1.280 (version de la CI) : le nom littéral y empêcherait ce
  // fichier de charger. Là où il manque, le mod se replie sur un toast, compté pareil.
  if (typeof ($ as { ui?: { notify?: unknown } }).ui?.notify === 'function') {
    const NOTIFY = ['ui', 'notify'].join('.') as 'ui.notify'
    on(NOTIFY, (_$, e) => (m.notifications.push(e.text), { value: { isSent: true, channel: 'terminal' } }) as never)
  }
  // `fs.write` manque peut-être à la version testée (2.1.280) : sans lui, `ecrit` reste faux et les tests d'écriture se sautent.
  try {
    const WRITE = ['fs', 'write'].join('.') as 'fs.write'
    on(WRITE, (_$, e) => {
      if (m.ecritureEchec) throw new Error('fs.write is not a function')
      const v = e as unknown as { path: string; content?: string; text?: string }
      m.ecritures.push({ path: v.path.split('\\').join('/'), text: v.content ?? v.text ?? '' })
      return { value: undefined } as never
    })
    m.ecrit = true
  } catch {
    m.ecrit = false
  }
  on('ui.toast', (_$, e) => (m.notifications.push(e.text.replace(/^suivi-run · /, '')), { value: undefined }))
  on('command.register', () => ({ value: { command: 'suivi-run' } }) as never)
  on('session.root', () => ({ value: m.racine }))
  on('session.usage', () => ({
    value: {
      startedAt: 0,
      context: { window: 200000, tokens: 84000, percent: 42 },
      ...(m.limites === 'absent' ? {} : { rateLimits: (typeof m.limites === 'function' ? m.limites() : m.limites) ?? [{ kind: 'five_hour', percentUsed: 63 }] }),
      cost: { usd: 1.5 },
    },
  }) as never)
  on('agent.list', () => ({ value: m.agents.map(id => agent(id, 'dev-story', 'running')) }))
  on('env.get', (_$, e) => ({ value: m.env[e.name] }))
  // Le moteur rend les chemins au format du système (`C:\…` sous Windows) : on compare la fin.
  on('fs.exists', (_$, e) => {
    const p = e.path.split('\\').join('/')
    const fin = (s: string) => p.endsWith(s)
    return { value: fin(SCRIPT) || fin('/home/u/.claude/plugins/installed_plugins.json') || (m.run && p.includes(DOSSIER)) || (m.etat !== undefined && p.includes(m.etat)) }
  })
  on('fs.stat', (_$, e) => {
    const dansEtat = m.etat !== undefined && e.path.split('\\').join('/').includes(m.etat)
    return { value: { kind: 'file', size: 10, mtimeMs: dansEtat ? m.mtimeEtat : m.mtime, isLink: false } } as never
  })
  on('fs.read', () => ({
    value: JSON.stringify({
      version: 2,
      plugins: { 'agent-cost-kit@agent-cost-kit': [{ scope: 'user', installPath: '/kit/0.27.0', lastUpdated: '2026-10-27T10:00:00Z' }] },
    }),
  }))
  on('process.run', (_$, e) => {
    if (e.argv[0] === 'git') {
      m.gits.push(e.argv)
      if (m.apresGit) m.racine = m.apresGit
      if (m.gitEchec === 'delai') throw new Error('timeout')
      const code = m.gitEchec === 'code' ? 128 : 0
      return { value: { exitCode: code, stdout: code ? '' : m.porcelain, stderr: code ? 'fatal: not a git repository' : '', isStdoutTruncated: false, isStderrTruncated: false } }
    }
    m.lancements.push(e.argv)
    m.pendant?.()
    if (m.apres) m.racine = m.apres
    const value = m.code !== undefined
      ? { exitCode: m.code, stdout: '', stderr: 'Introuvable', isStdoutTruncated: false, isStderrTruncated: false }
      : m.echec
      ? { exitCode: 1, stdout: '', stderr: `Traceback\n${m.echec}\n`, isStdoutTruncated: false, isStderrTruncated: false }
      : { exitCode: 0, stdout: m.stdout ?? JSON.stringify({ stories: {}, synthese: m.synthese }), stderr: '', isStdoutTruncated: false, isStderrTruncated: false }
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
    props: { hasSurvey: false, isCollapsed: false, isWorking: false, maxRows: 20, bodyColumns: 100, scroll: { offset: 0, bodyRows: 19 }, view: {} },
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
      expect(lignes).toContain('🧠 contexte 42 % · ⏱ 🟢 5 h 63 % · 💰 1,50 $ (moteur)')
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

  test('notifications : une alerte close puis revenue, et le run suivant du même projet, sont notifiés de nouveau', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const bloquee = { ...SYNTHESE, a_agir: [{ id: '2.4', motif: 'bloquée' }] }
    const m = monde($, on, { synthese: bloquee })
    await demarrer($, horloge)
    const relire = async (s: Synthese) => {
      m.synthese = s
      m.mtime += 1
      await horloge.advance(30_000)
    }
    await relire({ ...SYNTHESE, reste: 0, fin_texte: 'terminé', faites: 25 })
    await relire({ ...SYNTHESE, reste: 0, fin_texte: 'terminé', faites: 25 })
    expect(m.notifications).toEqual(['slm : 2.4 bloquée', 'slm : run terminé (25 / 25 stories)'])
    expect(m.store['notifiees']).toEqual(['slm|fin'])
    // nouveau run dans le même projet : la fin d'avant est oubliée, la nouvelle sera notifiée
    await relire(bloquee)
    await relire({ ...SYNTHESE, reste: 0, fin_texte: 'terminé', faites: 25 })
    expect(m.notifications).toEqual([
      'slm : 2.4 bloquée',
      'slm : run terminé (25 / 25 stories)',
      'slm : 2.4 bloquée',
      'slm : run terminé (25 / 25 stories)',
    ])
  })

  test('les clés des autres projets restent dans le store', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const m = monde($, on, { store: { notifiees: ['autre|fin', 'slm|2.4|bloquée'] } })
    await demarrer($, horloge)
    expect(m.store['notifiees']).toEqual(['autre|fin'])
  })

  test('run retiré en cours de session : plus rien de périmé dans la bande ni le panneau', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const m = monde($, on, { store: { replie: true } })
    await demarrer($, horloge)
    expect(await (await $.ui.mount(BANDE('terminal'))).find({ key: 'replie' })).toBeDefined()
    m.run = false
    await horloge.advance(30_000)
    expect(await (await $.ui.mount(BANDE('terminal'))).find({ key: 'replie' })).toBeUndefined()
    expect(await textes(await $.ui.mount(PANE('terminal')))).toContain('Aucun run autonome dans ce projet.')
  })

  test('panneau ouvert au démarrage mais non dessiné (terminal étroit) : la ligne repliée le remplace', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const m = monde($, on, { place: false })
    await demarrer($, horloge)
    expect(m.ouvertures).toEqual([{ id: 'suivi-run', focus: undefined }])
    const bande = await $.ui.mount(BANDE('terminal', false))
    expect(JSON.stringify(await bande.find({ key: 'replie' }))).toContain('▸ Run slm · 🟡 · 52 % · fin 04:40 (touche 3)')
    m.place = true
    await bande.press({ key: 'replie' })
    expect(m.ouvertures).toHaveLength(2)
    expect(m.store['replie']).toBeUndefined()
    expect(await (await $.ui.mount(BANDE('terminal'))).find({ key: 'replie' })).toBeUndefined()
  })

  test('sous-agent réveillé après sa fin de tour : de nouveau en cours', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    on('turn.start', (_$, e) => ({ turnId: e.turnId }) as never)
    monde($, on, { agents: ['A1'] })
    await demarrer($, horloge)
    await $.agent.spawn({
      tool_use_id: 'tu1',
      prompt: 'x',
      description: 'Revue de la story 2.4',
      subagentType: 'reviewer',
      provider: { plugin: 'engine', tier: 'core' as const },
      parentModel: 'claude-opus-5-5',
      background: true,
      fork: false,
    } as never)
    await $.turn.complete({ answer: '', durationMs: 1, isAborted: false, turnId: 't', reason: 'answer', agentId: 'A1' } as never)
    const pane = await $.ui.mount(PANE('terminal'))
    expect(await textes(pane)).toContain('aucun sous-agent en cours')
    await horloge.advance(60_000)
    await $.turn.start({ text: 'suite', turnId: 't2', agentId: 'A1' } as never)
    expect(await textes(pane)).toContain('🤖 reviewer · sonnet-5-5 · 0 s · story 2.4')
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
  test('sortie réelle du script (fixture versionnée) : taux arrondi, météo et fin dans le panneau', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    monde($, on, { stdout: JSON.stringify(SORTIE) })
    await demarrer($, horloge)
    const pane = await $.ui.mount(PANE('terminal'))
    expect(JSON.stringify(await pane.find({ key: 'entete' }))).toContain('▾ Run exemple · 🟢 · 25 % · fin 19/10 06:19')
    const lignes = await textes(pane)
    expect(lignes).toContain('███░░░░░░░ 25 % · 13 / 62 stories')
    expect(lignes).toContain('4 en cours, 45 à faire')
    expect(lignes).toContain('Fin estimée : 19/10 06:19 (19/10 03:28 – 19/10 09:10)')
    expect(lignes).toContain('Météo : 🟢 dans les temps')
    expect(lignes).toContain('🧪 2.6★ · review en cours · 75 %')
    expect(lignes).toContain('Données du 2026-10-18 20:30')
  })

  test('synthèse en erreur dans le JSON : le message dans le panneau, pas de plantage', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const m = monde($, on, { stdout: JSON.stringify({ stories: {}, synthese: { erreur: "KeyError: 'fin'" } }) })
    await demarrer($, horloge)
    const pane = await $.ui.mount(PANE('terminal'))
    expect(await textes(pane)).toContain("⚠ synthèse en erreur : KeyError: 'fin'")
    expect(m.notifications).toEqual([])
    // au cycle suivant (fichier modifié), une synthèse valide remplace l'erreur
    m.stdout = undefined
    m.mtime = 2
    await horloge.advance(30_000)
    expect(JSON.stringify(await pane.find({ key: 'entete' }))).toContain('▾ Run slm · 🟡 · 52 % · fin 04:40')
  })

  test('story bloquée : signalée une fois ; débloquée puis bloquée de nouveau, renotifiée', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const bloquee = { ...SYNTHESE, a_agir: [{ id: '2.4', motif: 'bloquée' }] }
    const m = monde($, on)
    await demarrer($, horloge)
    expect(m.notifications).toEqual([])
    const relire = async (s: Synthese) => {
      m.synthese = s
      m.mtime += 1
      await horloge.advance(30_000)
    }
    await relire(bloquee)
    expect(JSON.stringify(await (await $.ui.mount(BANDE('terminal'))).find({ key: 'agir' }))).toContain('🔴 2.4 bloquée · [voir]')
    await relire(bloquee)
    expect(m.notifications).toEqual(['slm : 2.4 bloquée'])
    await relire(SYNTHESE)
    expect(await (await $.ui.mount(BANDE('terminal'))).find({ key: 'agir' })).toBeUndefined()
    await relire(bloquee)
    expect(m.notifications).toEqual(['slm : 2.4 bloquée', 'slm : 2.4 bloquée'])
  })

  test('run terminé : notification de fin, pas de bande d’alerte', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    monde($, on, { synthese: { ...SYNTHESE, reste: 0, fin_texte: 'terminé', fin: null } })
    await demarrer($, horloge)
    const bande = await $.ui.mount(BANDE('terminal'))
    expect(await bande.find({ key: 'agir' })).toBeUndefined()
    expect(await bande.find({ key: 'replie' })).toBeUndefined()
  })

  test('SUIVI_RUN_ETAT passé au script comme --etat', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const m = monde($, on, { env: { USERPROFILE: '/home/u', SUIVI_RUN_ETAT: '/projets/slm-etat' } })
    await demarrer($, horloge)
    expect(m.lancements).toEqual([['uv', 'run', '--no-project', 'python', SCRIPT, RACINE, '--json', '--etat', '/projets/slm-etat']])
  })

  test('actif sans fichiers à la racine si SUIVI_RUN_ETAT désigne un dossier qui les a', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const m = monde($, on, { run: false, etat: '/projets/slm-etat', env: { USERPROFILE: '/home/u', SUIVI_RUN_ETAT: '/projets/slm-etat' } })
    await demarrer($, horloge)
    expect(m.lancements).toHaveLength(1)
    expect(m.ouvertures).toHaveLength(1)
  })

  test('sans run à la racine ni SUIVI_RUN_ETAT : le mod se tait', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const m = monde($, on, { run: false, etat: '/projets/slm-etat' })
    await demarrer($, horloge)
    expect(m.lancements).toEqual([])
  })

  test('fichiers du worktree d’état surveillés : modifiés, relance sans attendre 5 min ; en-tête nomme le worktree', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const dossier = '/projets/etat-run-d/_bmad-output/implementation-artifacts'
    const synthese = { ...SYNTHESE, dossier_etat: dossier, etat_modifie: '2026-10-28 11:05', etat_ailleurs: 'etat-run-d' }
    const m = monde($, on, { synthese, etat: '/projets/etat-run-d' })
    await demarrer($, horloge)
    expect(m.lancements).toHaveLength(1)
    const pane = await $.ui.mount({ ...PANE('terminal'), props: { ...PANE('terminal').props, bodyColumns: 100 } })
    expect(JSON.stringify(await pane.find({ key: 'entete' }))).toContain('▾ Run slm · 🟡 · 52 % · fin 04:40 · état : etat-run-d · 11:05')
    // rien n'a changé : pas de relance (le lancement a recalculé l'empreinte avec les fichiers du worktree)
    await horloge.advance(30_000)
    expect(m.lancements).toHaveLength(1)
    m.mtimeEtat = 2
    await horloge.advance(30_000)
    expect(m.lancements).toHaveLength(2)
  })

  test('écriture pendant le calcul du script : relance au cycle suivant, racine comme worktree', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const dossier = '/projets/etat-run-d/_bmad-output/implementation-artifacts'
    const synthese = { ...SYNTHESE, dossier_etat: dossier, etat_modifie: '2026-10-28 11:05', etat_ailleurs: 'etat-run-d' }
    const m = monde($, on, { synthese, etat: '/projets/etat-run-d' })
    await demarrer($, horloge)
    expect(m.lancements).toHaveLength(1)
    // le worktree est surveillé : une écriture faite pendant le lancement suivant n'est pas absorbée
    m.mtimeEtat = 2
    m.pendant = () => (m.mtimeEtat = 3)
    await horloge.advance(30_000)
    expect(m.lancements).toHaveLength(2)
    m.pendant = undefined
    await horloge.advance(30_000)
    expect(m.lancements).toHaveLength(3)
    await horloge.advance(30_000)
    expect(m.lancements).toHaveLength(3)
    // même chose pour les fichiers de la racine
    m.mtime = 2
    m.pendant = () => (m.mtime = 3)
    await horloge.advance(30_000)
    expect(m.lancements).toHaveLength(4)
    m.pendant = undefined
    await horloge.advance(30_000)
    expect(m.lancements).toHaveLength(5)
  })

  const PORCELAIN = (branche: string, dossier: string) =>
    `worktree ${RACINE}\nHEAD aaa\nbranch refs/heads/master\n\nworktree ${dossier}\nHEAD bbb\nbranch refs/heads/${branche}`

  test('racine sans fichiers, worktree chore/etat-run-x qui les a : actif, en-tête nomme le worktree', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const dossier = '/projets/etat-run-x/_bmad-output/implementation-artifacts'
    const synthese = { ...SYNTHESE, dossier_etat: dossier, etat_modifie: '2026-10-28 11:05', etat_ailleurs: 'etat-run-x' }
    const m = monde($, on, { run: false, synthese, etat: '/projets/etat-run-x', porcelain: PORCELAIN('chore/etat-run-x', '/projets/etat-run-x') })
    await demarrer($, horloge)
    expect(m.gits).toEqual([['git', '-C', RACINE, 'worktree', 'list', '--porcelain']])
    expect(m.lancements).toEqual([['uv', 'run', '--no-project', 'python', SCRIPT, RACINE, '--json']])
    expect(m.ouvertures).toHaveLength(1)
    const pane = await $.ui.mount({ ...PANE('terminal'), props: { ...PANE('terminal').props, bodyColumns: 100 } })
    expect(JSON.stringify(await pane.find({ key: 'entete' }))).toContain('état : etat-run-x · 11:05')
    // trouvé : plus de git aux cycles suivants
    await horloge.advance(60_000)
    expect(m.gits).toHaveLength(1)
  })

  test('worktree feat/x qui a les fichiers : ignoré, mod inactif', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const m = monde($, on, { run: false, etat: '/projets/feat-x', porcelain: PORCELAIN('feat/x', '/projets/feat-x') })
    await demarrer($, horloge)
    expect(m.gits).toHaveLength(1)
    expect(m.lancements).toEqual([])
    expect(m.ouvertures).toEqual([])
  })

  for (const echec of ['code', 'delai'] as const) {
    test(`git en échec (${echec}) : mod inactif, aucune erreur affichée`, async ($, on) => {
      const horloge = mock.clock(on, { now: 1_000 })
      const m = monde($, on, { run: false, etat: '/projets/etat-run-x', porcelain: PORCELAIN('chore/etat-run-x', '/projets/etat-run-x'), gitEchec: echec })
      await demarrer($, horloge)
      expect(m.gits).toHaveLength(1)
      expect(m.lancements).toEqual([])
      expect(m.ouvertures).toEqual([])
      expect(await textes(await $.ui.mount(PANE('terminal')))).toEqual(['Aucun run autonome dans ce projet.'])
    })
  }

  test('recherche négative : pas relancée avant 5 min, puis worktree trouvé', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const m = monde($, on, { run: false, etat: '/projets/etat-run-x', porcelain: PORCELAIN('feat/y', '/projets/etat-run-x') })
    await demarrer($, horloge)
    expect(m.gits).toHaveLength(1)
    await horloge.advance(240_000)
    expect(m.gits).toHaveLength(1)
    m.porcelain = PORCELAIN('chore/etat-run-x', '/projets/etat-run-x')
    await horloge.advance(60_000)
    expect(m.gits).toHaveLength(2)
    expect(m.lancements).toHaveLength(1)
  })

  const PAR_WORKTREE = () => ({
    run: false,
    synthese: { ...SYNTHESE, dossier_etat: '/projets/etat-run-x/_bmad-output/implementation-artifacts', etat_ailleurs: 'etat-run-x' },
    etat: '/projets/etat-run-x',
    porcelain: PORCELAIN('chore/etat-run-x', '/projets/etat-run-x'),
  })

  test('actif par le worktree : une écriture dans le worktree relance le script, le panneau ne s’ouvre qu’une fois', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const m = monde($, on, PAR_WORKTREE())
    await demarrer($, horloge)
    expect(m.lancements).toHaveLength(1)
    expect(m.ouvertures).toHaveLength(1)
    await horloge.advance(30_000)
    expect(m.lancements).toHaveLength(1)
    m.mtimeEtat = 2
    await horloge.advance(30_000)
    expect(m.lancements).toHaveLength(2)
    await horloge.advance(90_000)
    expect(m.ouvertures).toHaveLength(1)
    expect(m.gits).toHaveLength(1)
  })

  test('fichiers du worktree absents un cycle (rebase) : inactif, recherche relancée au cycle suivant, actif de nouveau', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const m = monde($, on, PAR_WORKTREE())
    await demarrer($, horloge)
    m.etat = undefined
    await horloge.advance(30_000)
    expect(m.gits).toHaveLength(2)
    expect(await textes(await $.ui.mount(PANE('terminal')))).toEqual(['Aucun run autonome dans ce projet.'])
    m.etat = '/projets/etat-run-x'
    await horloge.advance(30_000)
    expect(m.gits).toHaveLength(3)
    expect(m.lancements).toHaveLength(2)
  })

  test('worktree retiré pour de bon : une recherche de plus au cycle suivant, puis attente de 5 min', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const m = monde($, on, PAR_WORKTREE())
    await demarrer($, horloge)
    m.etat = undefined
    m.porcelain = `worktree ${RACINE}\nHEAD aaa\nbranch refs/heads/master\n`
    await horloge.advance(30_000)
    await horloge.advance(30_000)
    expect(m.gits).toHaveLength(3)
    await horloge.advance(270_000)
    expect(m.gits).toHaveLength(3)
    await horloge.advance(30_000)
    expect(m.gits).toHaveLength(4)
    expect(m.lancements).toHaveLength(1)
  })

  test('racine avec les fichiers : aucun appel git du mod', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const m = monde($, on, { porcelain: PORCELAIN('chore/etat-run-x', '/projets/etat-run-x'), etat: '/projets/etat-run-x' })
    await demarrer($, horloge)
    await horloge.advance(300_000)
    expect(m.gits).toEqual([])
    expect(m.lancements.length).toBeGreaterThan(0)
  })

  test('SUIVI_RUN_ETAT posé sans fichiers : pas de recherche git', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const m = monde($, on, { run: false, env: { USERPROFILE: '/home/u', SUIVI_RUN_ETAT: '/projets/vide' } })
    await demarrer($, horloge)
    expect(m.gits).toEqual([])
  })

  test('projet changé pendant la recherche git : résultat ignoré', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const m = monde($, on, { run: false, etat: '/projets/etat-run-x', porcelain: PORCELAIN('chore/etat-run-x', '/projets/etat-run-x'), apresGit: '/projets/autre' })
    await demarrer($, horloge)
    expect(m.gits).toHaveLength(1)
    expect(m.lancements).toEqual([])
    expect(m.ouvertures).toEqual([])
  })

  test('SUIVI_RUN_ETAT sans les fichiers du run, racine valide : erreur lisible, pas « lecture… »', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const m = monde($, on, { code: 2, env: { USERPROFILE: '/home/u', SUIVI_RUN_ETAT: '/projets/ailleurs' } })
    await demarrer($, horloge)
    const pane = await $.ui.mount(PANE('terminal'))
    const entete = JSON.stringify(await pane.find({ key: 'entete' }))
    expect(entete).toContain('⚠ SUIVI_RUN_ETAT : Introuvable')
    expect(entete).not.toContain('lecture…')
    // nouvel essai au cycle suivant, comme pour les autres échecs
    await horloge.advance(30_000)
    expect(m.lancements).toHaveLength(2)
  })

  test('SUIVI_RUN_ETAT relatif : résolu contre la racine de la session, pour le mod comme pour le script', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const m = monde($, on, { run: false, etat: 'slm-etat', env: { USERPROFILE: '/home/u', SUIVI_RUN_ETAT: '../slm-etat' } })
    await demarrer($, horloge)
    expect(m.lancements).toEqual([['uv', 'run', '--no-project', 'python', SCRIPT, RACINE, '--json', '--etat', '/projets/slm/../slm-etat']])
    // Windows : un chemin absolu à lettre de lecteur est passé tel quel
    m.env.SUIVI_RUN_ETAT = 'C:\\projets\\slm-etat'
    m.run = true
    await horloge.advance(5 * 60_000)
    expect(m.lancements.at(-1)?.at(-1)).toBe('C:\\projets\\slm-etat')
  })

  test('sortie d’un script sans dossier_etat : rien ne change, rien ne casse', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const m = monde($, on)
    await demarrer($, horloge)
    const pane = await $.ui.mount(PANE('terminal'))
    const entete = JSON.stringify(await pane.find({ key: 'entete' }))
    expect(entete).toContain('fin 04:40')
    expect(entete).not.toContain('état :')
    m.mtime = 2
    await horloge.advance(30_000)
    expect(m.lancements).toHaveLength(2)
  })

  test('script introuvable : message court, nouvel essai au cycle suivant', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const m = monde($, on, { env: {} })
    await demarrer($, horloge)
    expect(m.lancements).toEqual([])
    const pane = await $.ui.mount(PANE('terminal'))
    expect((await textes(pane)).some(l => l.startsWith('⚠ agent-cost-kit introuvable'))).toBe(true)
    m.env['SUIVI_RUN_SCRIPT'] = SCRIPT
    await horloge.advance(30_000)
    expect(m.lancements).toEqual([['uv', 'run', '--no-project', 'python', SCRIPT, RACINE, '--json']])
    expect(JSON.stringify(await pane.find({ key: 'entete' }))).toContain('▾ Run slm · 🟡 · 52 % · fin 04:40')
  })
  test('projet changé pendant le calcul : résultat ignoré, aucune notification', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const synthese = { ...SYNTHESE, a_agir: [{ id: '2.11', motif: 'bloquée' }] }
    const m = monde($, on, { synthese, apres: '/projets/autre' })
    await demarrer($, horloge)
    expect(m.lancements).toHaveLength(1)
    expect(m.notifications).toEqual([])
    expect(m.store['notifiees']).toBeUndefined()
    expect(await (await $.ui.mount(BANDE('terminal'))).find({ key: 'agir' })).toBeUndefined()
  })

  test('script en échec : relancé au cycle suivant, sans changement de fichier', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const m = monde($, on, { echec: 'ValueError: boom' })
    await demarrer($, horloge)
    expect(m.lancements).toHaveLength(1)
    m.echec = undefined
    await horloge.advance(30_000)
    expect(m.lancements).toHaveLength(2)
    const pane = await $.ui.mount(PANE('terminal'))
    expect((await textes(pane)).some(l => l.startsWith('⚠'))).toBe(false)
  })

  test('projet changé pendant une relecture : la synthèse de l’ancien projet est effacée', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    const m = monde($, on, { synthese: { ...SYNTHESE, a_agir: [{ id: '2.11', motif: 'bloquée' }] } })
    await demarrer($, horloge)
    const bande = await $.ui.mount(BANDE('terminal'))
    expect(JSON.stringify(await bande.find({ key: 'agir' }))).toContain('2.11')
    m.apres = '/projets/autre'
    m.mtime = 2
    await horloge.advance(30_000)
    expect(m.lancements).toHaveLength(2)
    expect(await bande.find({ key: 'agir' })).toBeUndefined()
  })

  test('quotas : 5 h et 7 j avec remise, plafond, dans la section Orchestrateur', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    monde($, on, {
      limites: [
        { kind: 'seven_day', percentUsed: 41.4, resetsAt: '2000-01-01T00:00:00Z' },
        { kind: 'five_hour', percentUsed: 63 },
        { kind: 'spend_limit', percentUsed: 104 },
      ],
    })
    await demarrer($, horloge)
    const lignes = await textes(await $.ui.mount(PANE('terminal')))
    // Largeur étroite : un groupe par ligne, les quotas se replient.
    const i = lignes.indexOf('🧠 contexte 42 %')
    expect(i).toBeGreaterThan(0)
    expect(lignes.slice(i, i + 4).join(' | ')).toMatch(/^🧠 contexte 42 % \| ⏱ 🟢 5 h 63 % · 🟢 7 j 41 % → \d\d\/\d\d · 🔴 plafond 104 %( \|.*)? \|.*💰 1,50 \$ \(moteur\)/)
  })

  test('rateLimits vide : ni ⏱ ni erreur, le contexte et le coût restent', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    monde($, on, { limites: [] })
    await demarrer($, horloge)
    const lignes = await textes(await $.ui.mount(PANE('terminal')))
    expect(lignes).toContain('🧠 contexte 42 % · 💰 1,50 $ (moteur)')
  })

  test('rateLimits absent du moteur : le contexte et le coût restent', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    monde($, on, { limites: 'absent' })
    await demarrer($, horloge)
    const lignes = await textes(await $.ui.mount(PANE('terminal')))
    expect(lignes).toContain('🧠 contexte 42 % · 💰 1,50 $ (moteur)')
  })

  test('script en code 2 (fichiers du run retirés entre-temps) : pas de run, pas d’erreur', async ($, on) => {
    const horloge = mock.clock(on, { now: 1_000 })
    monde($, on, { code: 2 })
    await demarrer($, horloge)
    const lignes = await textes(await $.ui.mount(PANE('terminal')))
    expect(lignes.some(l => l.startsWith('⚠'))).toBe(false)
    expect(lignes).toContain('aucun sous-agent en cours')
  })

  describe('quotas : projection, notification, quota.json', () => {
    const DEPART = Date.parse('2026-12-21T10:00:00+01:00')
    const REMISE = '2026-12-22T09:00:00+01:00'



    test('50 % à 10:00 puis 60 % à 10:30 : jaune, épuisement 12:30 dans le panneau, quota.json exact', async ($, on) => {
      const horloge = mock.clock(on, { now: DEPART })
      // un seven_day qui monte de 20 points par heure depuis 50 % à 10:00 : un tiers de point par minute
      let minute = 0
      const m = monde($, on, { limites: () => [{ kind: 'seven_day', percentUsed: 50 + minute / 3, resetsAt: REMISE }] })
      await demarrer($, horloge)
      expect(m.ecrit).toBe(true) // `fs.write` se double sous 2.1.280 comme sous 2.1.341 : les assertions tournent partout
      for (minute = 1; minute <= 30; minute++) await horloge.advance(60_000)
      // dernière écriture : au tick de 10:29:30, où le pourcentage passe à 60 (le tick suivant ne change rien)
      const dernier = m.ecritures.at(-1)!
      expect(dernier.path.endsWith('/home/u/.claude/cost-kit/quota.json')).toBe(true) // le moteur ajoute le lecteur sous Windows
      expect(dernier.text).toBe(
        '{"version":1,"maj":"2026-12-21T09:29:30.000Z","fenetres":[{"genre":"seven_day","pct":60,"remise":"2026-12-22T08:00:00.000Z","epuisement":"2026-12-21T11:30:00.000Z","niveau":"jaune"}]}',
      )
      const lignes = await textes(await $.ui.mount(PANE('terminal')))
      expect(lignes.join('\n')).toMatch(/🟡 7 j 60 % → .+\(épuisement ≈ .+\)/)
      // une seule notification pour ce couple (fenêtre, niveau, remise), malgré 30 lectures
      expect(m.notifications).toHaveLength(1)
      expect(m.notifications[0]).toMatch(/^Quota 7 j à 53 %, épuisement estimé vers .+ \(remise .+\)$/)
      expect(m.store['notifiees']).toEqual(['quota:seven_day:jaune:2026-12-22T08:00:00.000Z'])
    })

    test('usage() en échec le temps d’une lecture : les échantillons restent, la projection aussi', async ($, on) => {
      const horloge = mock.clock(on, { now: DEPART })
      let minute = 0
      let panne = false
      monde($, on, {
        limites: () => {
          if (panne) throw new Error('usage indisponible')
          return [{ kind: 'seven_day', percentUsed: 50 + minute / 3, resetsAt: REMISE }]
        },
      })
      await demarrer($, horloge)
      for (minute = 1; minute <= 30; minute++) await horloge.advance(60_000)
      panne = true
      await horloge.advance(60_000)
      panne = false
      await horloge.advance(30_000)
      // sans les échantillons d'avant la panne, la couverture (30 s) ne permettrait aucune projection
      expect((await textes(await $.ui.mount(PANE('terminal')))).join('\n')).toMatch(/🟡 7 j 60 % → .+\(épuisement ≈ .+\)/)
    })

    test('fenêtre rouge stable 12 min : une seule notification, quota.json réécrit toutes les 5 min', async ($, on) => {
      const horloge = mock.clock(on, { now: DEPART })
      const m = monde($, on, { limites: [{ kind: 'seven_day', percentUsed: 91, resetsAt: REMISE }] })
      await demarrer($, horloge)
      expect(m.ecrit).toBe(true) // `fs.write` se double sous 2.1.280 comme sous 2.1.341 : les assertions tournent partout
      expect(m.ecritures).toHaveLength(1)
      await horloge.advance(12 * 60_000)
      expect(m.ecritures.map(e => JSON.parse(e.text).maj)).toEqual(['2026-12-21T09:00:00.000Z', '2026-12-21T09:05:00.000Z', '2026-12-21T09:10:00.000Z'])
      expect(JSON.parse(m.ecritures[2]!.text).fenetres).toEqual([
        { genre: 'seven_day', pct: 91, remise: '2026-12-22T08:00:00.000Z', epuisement: null, niveau: 'rouge' },
      ])
      expect(m.notifications).toHaveLength(1)
      expect(m.notifications[0]).toMatch(/^Quota 7 j à 91 % \(remise .+\)$/)
    })

    test('vert stable : une seule écriture, aucune notification', async ($, on) => {
      const horloge = mock.clock(on, { now: DEPART })
      const m = monde($, on, { limites: [{ kind: 'five_hour', percentUsed: 12, resetsAt: REMISE }] })
      await demarrer($, horloge)
      expect(m.ecrit).toBe(true) // `fs.write` se double sous 2.1.280 comme sous 2.1.341 : les assertions tournent partout
      await horloge.advance(20 * 60_000)
      expect(m.ecritures).toHaveLength(1)
      expect(m.notifications).toEqual([])
    })

    test('baisse de 95 % à 2 % : retour au vert, et une alerte de la période suivante est notifiée de nouveau', async ($, on) => {
      const horloge = mock.clock(on, { now: DEPART })
      let pct = 95
      const m = monde($, on, { limites: () => [{ kind: 'seven_day', percentUsed: pct, resetsAt: REMISE }] })
      await demarrer($, horloge)
      expect(m.notifications).toHaveLength(1)
      pct = 2
      await horloge.advance(60_000)
      expect(m.store['notifiees']).toEqual([])
      expect((await textes(await $.ui.mount(PANE('terminal')))).join('\n')).toMatch(/🟢 7 j 2 %/)
      pct = 93
      await horloge.advance(60_000)
      expect(m.notifications).toHaveLength(2)
      expect(m.store['notifiees']).toEqual(['quota:seven_day:rouge:2026-12-22T08:00:00.000Z'])
    })

    test('ligne repliée : la pire fenêtre jaune ou rouge', async ($, on) => {
      const horloge = mock.clock(on, { now: DEPART })
      monde($, on, { store: { replie: true }, limites: [{ kind: 'five_hour', percentUsed: 30 }, { kind: 'seven_day', percentUsed: 92.4, resetsAt: REMISE }] })
      await demarrer($, horloge)
      const bande = await $.ui.mount(BANDE('terminal'))
      expect(JSON.stringify(await bande.find({ key: 'replie' }))).toContain('▸ Run slm · 🟡 · 52 % · fin 04:40 · ⏱ 7 j 92 %')
    })

    test('quotas tous verts : la ligne repliée garde sa forme', async ($, on) => {
      const horloge = mock.clock(on, { now: DEPART })
      monde($, on, { store: { replie: true } })
      await demarrer($, horloge)
      const bande = await $.ui.mount(BANDE('terminal'))
      const texte = JSON.stringify(await bande.find({ key: 'replie' }))
      expect(texte).toContain('▸ Run slm · 🟡 · 52 % · fin 04:40')
      expect(texte).not.toContain('⏱')
    })

    test('sans accueil (ni USERPROFILE ni HOME) : rien d’écrit, sans erreur', async ($, on) => {
      const horloge = mock.clock(on, { now: DEPART })
      const m = monde($, on, { env: {}, limites: [{ kind: 'seven_day', percentUsed: 91, resetsAt: REMISE }] })
      await demarrer($, horloge)
      expect(m.ecritures).toEqual([])
      expect(m.notifications).toHaveLength(1)
    })

    test('HOME à défaut de USERPROFILE', async ($, on) => {
      const horloge = mock.clock(on, { now: DEPART })
      const m = monde($, on, { env: { HOME: '/h' }, limites: [{ kind: 'seven_day', percentUsed: 91, resetsAt: REMISE }] })
      await demarrer($, horloge)
      expect(m.ecrit).toBe(true) // `fs.write` se double sous 2.1.280 comme sous 2.1.341 : les assertions tournent partout
      expect(m.ecritures.map(e => e.path.replace(/^C:/, ''))).toEqual(['/h/.claude/cost-kit/quota.json'])
    })

    test('$.fs.write absent ou en échec : rien d’écrit, le mod charge et affiche', async ($, on) => {
      const horloge = mock.clock(on, { now: DEPART })
      // l'écriture échoue comme en 2.1.280, où `$.fs.write` n'existe pas
      const m = monde($, on, { ecritureEchec: true, limites: [{ kind: 'seven_day', percentUsed: 91, resetsAt: REMISE }] })
      await demarrer($, horloge)
      await horloge.advance(60_000)
      expect(m.ecritures).toEqual([])
      expect((await textes(await $.ui.mount(PANE('terminal')))).join('\n')).toMatch(/🔴 7 j 91 %/)
    })
  })
})
