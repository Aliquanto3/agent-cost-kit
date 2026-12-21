import { describe, expect, test } from 'claude-code/testing'

import { alertes, cleGardees, colonnes, envelopper, idStory, ligneAgir, lireLimites, lireSynthese, panneau, quotas, scriptInstalle, tete, worktreesEtat } from '../hooks/rendu'
import { SYNTHESE } from './donnees'

describe('rendu', () => {
  test('identifiant de story tiré d’une description', () => {
    expect(idStory('Implémente la story 2.11 (banc)')).toBe('2.11')
    expect(idStory('story 3.1b')).toBe('3.1b')
    expect(idStory('relit la v0.17.0')).toBeUndefined()
    expect(idStory('aucune story')).toBeUndefined()
    expect(idStory('Implémente la story P1.2 (cadrage)')).toBe('P1.2')
    expect(idStory('Story C1 hors epics')).toBe('C1')
    expect(idStory('tests E2E de la v0.27.0, PR12ab')).toBeUndefined()
  })

  test('script : installation la plus récente, chemin Windows', () => {
    const index = JSON.stringify({
      version: 2,
      plugins: {
        'agent-cost-kit@agent-cost-kit': [
          { scope: 'user', installPath: 'C:\\kit\\0.16.0\\', version: '0.16.0', lastUpdated: '2026-10-20T10:00:00Z' },
          { scope: 'project', installPath: 'C:\\kit\\0.17.0', version: '0.17.0', lastUpdated: '2026-10-27T10:00:00Z' },
          { scope: 'user', installPath: '', lastUpdated: '2026-10-28T10:00:00Z' },
        ],
      },
    })
    expect(scriptInstalle(index)).toBe('C:\\kit\\0.17.0/scripts/avancement_run.py')
    expect(scriptInstalle('{"version":2,"plugins":{}}')).toBeUndefined()
    expect(scriptInstalle('pas du json')).toBeUndefined()
  })

  test('sortie du script : synthèse exigée', () => {
    expect(lireSynthese(JSON.stringify({ stories: {}, synthese: SYNTHESE })).pct).toBe(52)
    expect(() => lireSynthese('{"stories":{}}')).toThrow('agent-cost-kit 0.27.0 ou plus récent requis')
    expect(() => lireSynthese('{"synthese":{"erreur":"KeyError: x"}}')).toThrow('synthèse en erreur : KeyError: x')
    expect(() => lireSynthese('Traceback')).toThrow('sortie du script illisible')
  })

  test('en-tête déplié et ligne repliée', () => {
    expect(tete(SYNTHESE, false, undefined, 100)).toBe('▾ Run slm · 🟡 · 52 % · fin 04:40')
    const agir = { ...SYNTHESE, a_agir: [{ id: '2.11', motif: 'attend une décision : garder ?' }] }
    expect(tete(agir, true, undefined, 100)).toBe('▸ Run slm · 🟡 · 52 % · fin 04:40 · ⚠ 1')
    expect(tete({ ...SYNTHESE, reste: 0, fin_texte: 'terminé' }, true, undefined, 100)).toBe('▸ Run slm · 🟡 · 52 % · terminé')
    expect(tete({ ...SYNTHESE, reste: 0, fin_texte: 'terminé, suivi incomplet' }, false, undefined, 100)).toBe(
      '▾ Run slm · 🟡 · 52 % · terminé, suivi incomplet',
    )
    expect(tete({ ...SYNTHESE, fin: null, fin_texte: 'indisponible' }, false, undefined, 100)).toBe('▾ Run slm · 🟡 · 52 % · fin ?')
    expect(tete(null, true, 'script en échec : boom', 100)).toBe('▸ Run · ⚠ script en échec : boom')
    expect(tete(SYNTHESE, false, 'boom', 100)).toBe('▾ Run slm · 🟡 · 52 % · fin 04:40 · ⚠ données non rafraîchies')
    expect(colonnes(tete(SYNTHESE, false, 'boom', 20))).toBeLessThanOrEqual(20)
    // état lu dans un worktree : nommé avec l'heure ; racine (null) ou vieux script (absent) : rien
    const ailleurs = { ...SYNTHESE, etat_ailleurs: 'etat-run-d', etat_modifie: '2026-10-28 11:05' }
    expect(tete(ailleurs, false, undefined, 100)).toBe('▾ Run slm · 🟡 · 52 % · fin 04:40 · état : etat-run-d · 11:05')
    expect(tete({ ...ailleurs, etat_modifie: undefined }, false, undefined, 100)).toBe('▾ Run slm · 🟡 · 52 % · fin 04:40 · état : etat-run-d')
    expect(tete({ ...SYNTHESE, etat_ailleurs: null }, false, undefined, 100)).toBe('▾ Run slm · 🟡 · 52 % · fin 04:40')
    // les alertes passent avant l'état : c'est lui qui est coupé dans un panneau étroit
    expect(tete(ailleurs, false, 'boom', 100)).toBe('▾ Run slm · 🟡 · 52 % · fin 04:40 · ⚠ données non rafraîchies · état : etat-run-d · 11:05')
    expect(tete(ailleurs, false, 'boom', 64)).toContain('⚠ données non rafraîchies')
  })

  test('bande dépliée : rien sans action, sinon la première et le compte', () => {
    expect(ligneAgir(SYNTHESE, 100)).toBeUndefined()
    const deux = {
      ...SYNTHESE,
      a_agir: [
        { id: '2.11', motif: 'attend une décision : garder ?' },
        { id: 'run', motif: 'attend une décision : httpx ?' },
      ],
    }
    expect(ligneAgir(deux, 100)).toBe('🔴 2.11 attend une décision : garder ? (+1) · [voir]')
    expect(ligneAgir({ ...deux, a_agir: [deux.a_agir[1]!] }, 100)).toBe('🔴 le run attend une décision : httpx ? · [voir]')
    const etroit = ligneAgir(deux, 30)!
    expect(etroit.endsWith('(+1) · [voir]')).toBe(true)
    expect(colonnes(etroit)).toBeLessThanOrEqual(30)
  })

  const MAINTENANT = Date.parse('2026-12-21T10:00:00+01:00')
  const heure = (iso: string) => Date.parse(iso)

  test('quotas : 5 h et 7 j avec heure de remise (lundi 10:00, décalage -60)', () => {
    const l = lireLimites([
      { kind: 'five_hour', percentUsed: 63, resetsAt: '2026-12-21T14:20:00+01:00' },
      { kind: 'seven_day', percentUsed: 41.4, resetsAt: '2026-12-22T09:00:00+01:00' },
    ])
    expect(quotas(l, MAINTENANT, -60)).toEqual(['5 h 63 % → 14:20', '7 j 41 % → mar. 09:00'])
  })

  test('quotas : nom du jour sous 7 j, jj/mm à 7 j exactement', () => {
    const lim = (iso: string) => [{ genre: 'seven_day', pct: 10, remise: heure(iso) }]
    expect(quotas(lim('2026-12-28T09:00:00+01:00'), MAINTENANT, -60)).toEqual(['7 j 10 % → lun. 09:00'])
    expect(quotas(lim('2026-12-28T09:59:00+01:00'), MAINTENANT, -60)).toEqual(['7 j 10 % → lun. 09:59'])
    expect(quotas(lim('2026-12-28T10:00:00+01:00'), MAINTENANT, -60)).toEqual(['7 j 10 % → 28/12'])
    expect(quotas(lim('2026-12-29T10:00:00+01:00'), MAINTENANT, -60)).toEqual(['7 j 10 % → 29/12'])
  })

  test('quotas : le décalage change le jour local de la remise', () => {
    const lim = [{ genre: 'five_hour', pct: 5, remise: heure('2026-12-21T23:30:00Z') }]
    expect(quotas(lim, MAINTENANT, -60)).toEqual(['5 h 5 % → mar. 00:30'])
    expect(quotas(lim, MAINTENANT, 0)).toEqual(['5 h 5 % → 23:30'])
  })

  test('quotas : arrondi inférieur, plafond, genre inconnu, ordre', () => {
    const l = lireLimites([
      { kind: 'autre', percentUsed: 12 },
      { kind: 'spend_limit', percentUsed: 104 },
      { kind: 'seven_day', percentUsed: 69.6 },
      { kind: 'five_hour', percentUsed: 0.9 },
    ])
    expect(quotas(l, MAINTENANT, -60)).toEqual(['5 h 0 %', '7 j 69 %', 'plafond 104 %', 'autre 12 %'])
  })

  test('quotas : resetsAt absent ou illisible, entrée invalide : aucune flèche, aucune erreur', () => {
    const l = lireLimites([
      { kind: 'five_hour', percentUsed: 63, resetsAt: 'pas une date' },
      { kind: 'seven_day', percentUsed: 41 },
      { kind: 'spend_limit', percentUsed: Number.NaN },
    ])
    expect(quotas(l, MAINTENANT, -60)).toEqual(['5 h 63 %', '7 j 41 %'])
    expect(lireLimites(undefined)).toEqual([])
    expect(quotas([], MAINTENANT, -60)).toEqual([])
  })

  test('quotas : remise passée, sans flèche ; rateLimits d’une autre forme, sans erreur', () => {
    const passe = [{ genre: 'five_hour', pct: 63, remise: Date.parse('2026-12-21T09:59:00+01:00') }]
    expect(quotas(passe, MAINTENANT, -60)).toEqual(['5 h 63 %'])
    expect(lireLimites({ five_hour: 63 } as never)).toEqual([])
    expect(lireLimites(null as never)).toEqual([])
  })

  test('quotas : décalage par instant, une remise après le passage à l’heure d’été tombe à la bonne heure', () => {
    const samedi = Date.parse('2027-03-27T10:00:00+01:00')
    const ete = Date.parse('2027-03-28T01:00:00Z')
    const paris = (t: number) => (t >= ete ? -120 : -60)
    const lim = [{ genre: 'seven_day', pct: 10, remise: Date.parse('2027-03-28T14:00:00Z') }]
    expect(quotas(lim, samedi, paris)).toEqual(['7 j 10 % → dim. 16:00'])
  })

  test('panneau : la ligne Orchestrateur porte les quotas et nomme le coût du moteur', () => {
    const lignes = panneau({
      synthese: SYNTHESE,
      agents: [],
      operations: [],
      usage: {
        contexte: 42.4,
        limites: lireLimites([
          { kind: 'five_hour', percentUsed: 63, resetsAt: '2026-12-21T14:20:00+01:00' },
          { kind: 'seven_day', percentUsed: 41.4, resetsAt: '2026-12-22T09:00:00+01:00' },
        ]),
        cout: 1.5,
      },
      maintenant: MAINTENANT,
      decalage: -60,
      largeur: 100,
    })
    expect(lignes.map(l => l.texte)).toContain('🧠 contexte 42 % · ⏱ 🟢 5 h 63 % → 14:20 · 🟢 7 j 41 % → mar. 09:00 · 💰 1,50 $ (moteur)')
  })

  test('panneau : sans limites, pas de ⏱', () => {
    const lignes = panneau({ synthese: SYNTHESE, agents: [], operations: [], usage: { contexte: 42, cout: 1.5 }, maintenant: 0, largeur: 100 })
    expect(lignes.map(l => l.texte).some(t => t.includes('⏱'))).toBe(false)
  })

  test('panneau : sections, sous-agents, CI, usage, largeur', () => {
    const lignes = panneau({
      synthese: SYNTHESE,
      agents: [{ type: 'dev-story', modele: 'claude-sonnet-5-5', debut: 0, story: '2.4' }],
      operations: [{ genre: 'CI', debut: 60_000 }],
      usage: { contexte: 42.4, limites: [{ genre: 'five_hour', pct: 63 }], cout: 1.5 },
      maintenant: 750_000,
      largeur: 60,
    })
    const textes = lignes.map(l => l.texte)
    expect(lignes.filter(l => l.titre).map(l => l.texte)).toEqual(['Avancement', 'En cours', 'À savoir', 'Epics', 'Orchestrateur'])
    expect(textes).toContain('█████░░░░░ 52 % · 13 / 25 stories')
    expect(textes).toContain('Fin estimée : 04:40 (03:50 – 06:10)')
    expect(textes).toContain('Météo : 🟡 vigilance')
    expect(textes).toContain('· story 2.4 reprise')
    expect(textes).toContain('🧪 2.6★ · review finie · 90 %')
    expect(textes).toContain('✅ 1 · Socle · ██████ 100 %')
    const hors = panneau({
      synthese: { ...SYNTHESE, epics: [...SYNTHESE.epics, { id: -1, nom: 'Hors epic', pct: 50, faites: 1, en_cours: 0, a_faire: 1, statut: '🔄' }] },
      agents: [],
      operations: [],
      usage: {},
      maintenant: 0,
      largeur: 60,
    })
    expect(hors.map(l => l.texte)).toContain('🔄 — · Hors epic · ███░░░ 50 %')
    expect(textes).toContain('🤖 dev-story · sonnet-5-5 · 12 min · story 2.4')
    expect(textes).toContain('⏳ CI attendue depuis 11 min')
    expect(textes).toContain('🧠 contexte 42 % · ⏱ 🟢 5 h 63 % · 💰 1,50 $ (moteur)')
    for (const t of textes) expect(colonnes(t)).toBeLessThanOrEqual(60)
    const vide = panneau({ synthese: null, erreur: 'script en échec : boom', agents: [], operations: [], usage: {}, maintenant: 0, largeur: 60 })
    expect(vide.map(l => l.texte)).toEqual(['⚠ script en échec : boom', 'Orchestrateur', 'aucun sous-agent en cours'])
  })

  test('enveloppe aux espaces avec retrait', () => {
    expect(envelopper('• un deux trois quatre', 12, '  ')).toEqual(['• un deux', '  trois', '  quatre'])
  })

  test('alertes : nouvelles seulement, puis fin du run', () => {
    const s = { ...SYNTHESE, a_agir: [{ id: '2.11', motif: 'bloquée' }] }
    expect(alertes(s, [])).toEqual([{ cle: 'slm|2.11|bloquée', texte: 'slm : 2.11 bloquée' }])
    expect(alertes(s, ['slm|2.11|bloquée'])).toEqual([])
    const fini = { ...SYNTHESE, reste: 0, faites: 25 }
    expect(alertes(fini, [])).toEqual([{ cle: 'slm|fin', texte: 'slm : run terminé (25 / 25 stories)' }])
    expect(alertes(fini, ['slm|fin'])).toEqual([])
    // plan vide : reste = 0 sans run terminé
    expect(alertes({ ...SYNTHESE, reste: 0, faites: 0, total: 0, a_agir: [] }, [])).toEqual([])
    expect(cleGardees(s, ['slm|fin', 'slm|2.11|bloquée', 'slm|1.1|bloquée', 'autre|fin'])).toEqual(['slm|2.11|bloquée', 'autre|fin'])
  })

  test('script : index avec BOM', () => {
    const index = JSON.stringify({ plugins: { 'agent-cost-kit@agent-cost-kit': [{ installPath: '/kit', lastUpdated: '2026-10-27T10:00:00Z' }] } })
    expect(scriptInstalle(`﻿${index}`)).toBe('/kit/scripts/avancement_run.py')
  })

  test('worktrees d’état : chemins Windows, CRLF, détaché, prunable, sans ligne vide finale', () => {
    const porcelain = [
      'worktree C:/Users/u/projet', 'HEAD a', 'branch refs/heads/master', '',
      'worktree C:/Users/u/etat run', 'HEAD b', 'branch refs/heads/chore/etat-run-x', '',
      'worktree C:/Users/u/detache', 'HEAD c', 'detached', '',
      'worktree C:/Users/u/feat', 'HEAD d', 'branch refs/heads/feat/etat-run', '',
      'worktree C:/Users/u/disparu', 'HEAD e', 'branch refs/heads/chore/etat-run-y', 'prunable gitdir file points to non-existent location',
    ].join('\r\n')
    expect(worktreesEtat(porcelain)).toEqual(['C:/Users/u/etat run', 'C:/Users/u/disparu'])
    expect(worktreesEtat('worktree /p\nHEAD a\nbranch refs/heads/chore/etat-run-z')).toEqual(['/p'])
    expect(worktreesEtat('')).toEqual([])
  })
})
