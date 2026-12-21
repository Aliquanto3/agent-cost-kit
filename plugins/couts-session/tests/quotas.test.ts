import { describe, expect, test } from 'claude-code/testing'

import { lireLimites, quotas, SEUIL_VIGILANCE, vigilance } from '../hooks/rendu'

const MAINTENANT = Date.parse('2026-12-21T10:00:00+01:00')
const lim = (iso: string) => [{ genre: 'seven_day', pct: 10, remise: Date.parse(iso) }]

// Même contrat que les tests de suivi-run : les deux mods dupliquent `quotas` (aucun code partagé).
describe('quotas', () => {
  test('5 h et 7 j avec heure de remise (lundi 10:00, décalage -60)', () => {
    const l = lireLimites([
      { kind: 'seven_day', percentUsed: 41.4, resetsAt: '2026-12-22T09:00:00+01:00' },
      { kind: 'five_hour', percentUsed: 63, resetsAt: '2026-12-21T14:20:00+01:00' },
    ])
    expect(quotas(l, MAINTENANT, -60)).toEqual(['5 h 63 % → 14:20', '7 j 41 % → mar. 09:00'])
  })

  test('nom du jour sous 7 j, jj/mm à 7 j exactement', () => {
    expect(quotas(lim('2026-12-28T09:59:00+01:00'), MAINTENANT, -60)).toEqual(['7 j 10 % → lun. 09:59'])
    expect(quotas(lim('2026-12-28T10:00:00+01:00'), MAINTENANT, -60)).toEqual(['7 j 10 % → 28/12'])
  })

  test('arrondi inférieur, plafond, genre inconnu, ordre', () => {
    const l = lireLimites([
      { kind: 'autre', percentUsed: 12 },
      { kind: 'spend_limit', percentUsed: 104 },
      { kind: 'seven_day', percentUsed: 69.6 },
    ])
    expect(quotas(l, MAINTENANT, -60)).toEqual(['7 j 69 %', 'plafond 104 %', 'autre 12 %'])
  })

  test('resetsAt absent ou illisible : aucune flèche, aucune erreur', () => {
    const l = lireLimites([{ kind: 'five_hour', percentUsed: 63, resetsAt: 'x' }, { kind: 'seven_day', percentUsed: 41 }])
    expect(quotas(l, MAINTENANT, -60)).toEqual(['5 h 63 %', '7 j 41 %'])
    expect(lireLimites(undefined)).toEqual([])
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

  test('vigilance : seuil à 70 % sur la valeur brute, sans heure de remise', () => {
    expect(SEUIL_VIGILANCE).toBe(70)
    expect(vigilance(lireLimites([{ kind: 'seven_day', percentUsed: 82, resetsAt: '2026-12-22T09:00:00+01:00' }]))).toBe('⏱ 7 j 82 %')
    expect(vigilance(lireLimites([{ kind: 'seven_day', percentUsed: 69.9 }]))).toBe('')
    expect(vigilance(lireLimites([{ kind: 'seven_day', percentUsed: 70 }, { kind: 'five_hour', percentUsed: 90.5 }]))).toBe('⏱ 5 h 90 % · 7 j 70 %')
    expect(vigilance(undefined)).toBe('')
  })
})
