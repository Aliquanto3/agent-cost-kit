import { describe, expect, test } from 'claude-code/testing'

import type { Cumul, Segment } from '../types'
import { changements, enchainer, versionAnterieure } from '../hooks/calcul'
import { analyser, fusionner } from '../hooks/historique'
import type { Historique } from '../hooks/historique'
import { colonnes, corps, indicateur, signalements, tete } from '../hooks/rendu'

const T = Date.parse('2026-12-20T10:00:00Z')
const s = (modele: string, minute: number): Segment => ({ modele, instant: T + minute * 60_000 })
const tokens = { input: 10, output: 10, cacheRead: 0, cacheWrite: 0 }
const cumul = (extra: Partial<Cumul> = {}): Cumul => ({
  sessionId: 's', startedAt: T, tours: 1, modeles: { 'claude-opus-5-6': tokens }, agents: {}, ...extra,
})
const entree = (c: Cumul) => ({ cumul: c, niveau: 1 as const, largeur: 120, lignesMax: 30, instant: T + 600_000, decalage: 0 })

describe('tarif d’une version plus ancienne', () => {
  test('numéro de version après la clé : signalé ; date et [1m] : non', () => {
    expect(versionAnterieure('claude-opus-5-7')).toBe('claude-opus-5')
    for (const m of ['claude-opus-5-6', 'claude-opus-5-20261001', 'claude-opus-5-6[1m]', 'claude-opus-9', 'claude-opus-4-0', 'claude-sonnet-4-5-20250929', 'mistral-large-4-0']) {
      expect(versionAnterieure(m)).toBeUndefined()
    }
  })
  test('ligne brève dans la bande', () => {
    expect(signalements(cumul({ modeles: { 'claude-opus-5-7': tokens } }), T, 0)).toEqual([
      '⚠ opus-5-7 au tarif de opus-5, version plus ancienne (tarifs.json à compléter)',
    ])
  })
})

describe('changement de modèle', () => {
  test('5.6 → 5.5 → 4.8 : deux changements ; deux fils sur deux modèles : aucun', () => {
    const fil = enchainer([s('claude-opus-4-8', 3), s('claude-opus-5-6', 0), s('claude-opus-5-6[1m]', 1), s('claude-opus-5-5', 2)])
    expect(changements({ '': fil })).toEqual([
      { de: 'claude-opus-5-6', vers: 'claude-opus-5-5', instant: T + 120_000 },
      { de: 'claude-opus-5-5', vers: 'claude-opus-4-8', instant: T + 180_000 },
    ])
    expect(changements({ '': [s('claude-opus-5-6', 0)], a1: [s('claude-opus-5-5', 1)] })).toEqual([])
  })

  test('ligne du niveau 1 avec le dernier changement et son heure ; absente sans changement', () => {
    const avec = cumul({ fils: { '': [s('claude-opus-5-6', 0), s('claude-opus-5-5', 2), s('claude-opus-4-8', 3)] } })
    expect(corps(entree(avec))).toContain('2 changements de modèle, dernier : opus-5-5 → opus-4-8 (10:03)')
    const sans = cumul({ fils: { '': [s('claude-opus-5-6', 0)] } })
    expect(corps(entree(sans))).toEqual(corps(entree(cumul())))
  })

  test('historique relu puis fusionné avec le direct', () => {
    const ligne = (id: string, modele: string, minute: number) => JSON.stringify({
      timestamp: new Date(T + minute * 60_000).toISOString(),
      message: { id, role: 'assistant', model: modele, usage: { output_tokens: 1 } },
    })
    const suite: Segment[] = []
    const texte = [ligne('a', 'claude-opus-5-6', 0), ligne('z', '<synthetic>', 1), ligne('b', 'claude-opus-5-5', 2)].join('\n')
    analyser(texte, { debut: T, fin: T + 600_000 }, new Set(), true, suite)
    expect(suite).toEqual([s('claude-opus-5-6', 0), s('claude-opus-5-5', 2)])
    const h: Historique = { tours: 1, modeles: {}, agents: {}, partielle: false, jusqua: T, fils: { '': suite } }
    const fusion = fusionner(cumul({ fils: { '': [s('claude-opus-5-5', 11)] } }), h)
    expect(changements(fusion.fils)).toEqual([{ de: 'claude-opus-5-6', vers: 'claude-opus-5-5', instant: T + 120_000 }])
  })
})

describe('indicateur du niveau 0', () => {
  const fils = { '': [s('claude-opus-5-6', 0), s('claude-opus-5-5', 2)] }
  const ancien = { 'claude-opus-5-7': tokens }

  test('bascule, tarif, les deux, ou rien', () => {
    expect(indicateur(cumul({ fils }))).toBe('⚠ bascule')
    expect(indicateur(cumul({ modeles: ancien }))).toBe('⚠ tarif')
    expect(indicateur(cumul({ fils, modeles: ancien }))).toBe('⚠ bascule · ⚠ tarif')
    expect(indicateur(cumul())).toBe('')
    expect(indicateur(null)).toBe('')
    const vide = { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 }
    expect(indicateur(cumul({ modeles: { 'claude-opus-5-7': vide } }))).toBe('')
  })

  test('après le coût et le quota ; ligne inchangée sans cas', () => {
    const c = cumul({ fils })
    expect(tete(c, '▸', 200, 1000, '⏱ 7 j 82 %', indicateur(c))).toContain('$ · ⏱ 7 j 82 % · ⚠ bascule · 📖')
    expect(tete(c, '▸', 200, 1000, '', indicateur(c))).toContain('$ · ⚠ bascule · 📖')
    expect(tete(cumul(), '▸', 200, 1000, '⏱ 7 j 82 %', indicateur(cumul()))).toBe(tete(cumul(), '▸', 200, 1000, '⏱ 7 j 82 %'))
  })

  test('ligne étroite : la mention tombe, puis l’indicateur, avant le quota et le coût', () => {
    const c = cumul({ fils, enCours: { A1: { type: 'x', description: '', debut: 0 } } })
    const ligne = (l: number) => tete(c, '▸', l, 1000, '⏱ 7 j 82 %', '⚠ bascule')
    const plein = ligne(300)
    expect(plein).toContain('⏳')
    const sansMention = ligne(colonnes(plein) - 1)
    expect(sansMention).not.toContain('⏳')
    expect(sansMention).toContain('⚠ bascule')
    const sansSigne = ligne(colonnes(sansMention) - 1)
    expect(sansSigne).not.toContain('⚠')
    expect(sansSigne).toContain('⏱ 7 j 82 %')
    const sansQuota = ligne(colonnes(sansSigne) - 1)
    expect(sansQuota).not.toContain('⏱')
    expect(sansQuota).not.toContain('⚠')
    expect(sansQuota).toContain('💰')
    for (let l = 10; l <= colonnes(plein); l++) expect(colonnes(ligne(l))).toBeLessThanOrEqual(l)
  })
})
