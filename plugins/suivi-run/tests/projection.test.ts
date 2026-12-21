import { describe, expect, test } from 'claude-code/testing'

import { cleQuota, contenuQuota, doitEcrire, epuisement, evaluer, niveau, pire, signature, suivre } from '../hooks/projection'
import type { Fenetre, Serie } from '../hooks/projection'
import { quotaPire, quotasNiveaux, tete, texteQuota } from '../hooks/rendu'
import { SYNTHESE } from './donnees'

const T = (hhmm: string, jour = '21') => Date.parse(`2026-12-${jour}T${hhmm}:00+01:00`)
const REMISE = T('09:00', '22')

/** Rejoue des lectures `[heure, pct]` d'une fenêtre `seven_day`. */
function rejouer(lectures: [string, number][], remise: number | undefined = REMISE): { serie: Serie; derniere: ReturnType<typeof suivre> } {
  let serie: Serie | undefined
  let derniere!: ReturnType<typeof suivre>
  for (const [h, pct] of lectures) {
    derniere = suivre(serie, { genre: 'seven_day', pct, remise }, T(h))
    serie = derniere.serie
  }
  return { serie: serie!, derniere }
}
const evalue = (serie: Serie, pct: number, h: string, remise: number | undefined = REMISE) =>
  evaluer([{ genre: 'seven_day', pct, remise }], new Map([['seven_day', serie]]), T(h))[0]!

describe('projection des quotas', () => {
  test('50 % à 10:00 puis 60 % à 10:30 : 20 points par heure, épuisement 12:30, jaune', () => {
    const { serie } = rejouer([['10:00', 50], ['10:30', 60]])
    expect(epuisement(serie.points)).toBe(T('12:30'))
    expect(evalue(serie, 60, '10:30')).toEqual({ genre: 'seven_day', pct: 60, remise: REMISE, epuisement: T('12:30'), niveau: 'jaune' })
  })

  test('80 % à 11:15 : l’échantillon de 10:00 sort de la fenêtre de 60 min, épuisement 12:00, rouge', () => {
    const { serie } = rejouer([['10:00', 50], ['10:30', 60], ['11:15', 80]])
    expect(serie.points).toHaveLength(3) // gardé 90 min, mais hors du calcul du rythme
    expect(epuisement(serie.points)).toBe(T('12:00'))
    const f = evalue(serie, 80, '11:15')
    expect(f.epuisement).toBe(T('12:00'))
    expect(f.niveau).toBe('rouge')
  })

  test('5 min d’échantillons seulement : pas de projection, le niveau suit le pourcentage', () => {
    const { serie } = rejouer([['10:00', 50], ['10:05', 58]])
    expect(epuisement(serie.points)).toBeUndefined()
    expect(evalue(serie, 58, '10:05')).toEqual({ genre: 'seven_day', pct: 58, remise: REMISE, niveau: 'vert' })
    expect(evalue(serie, 72, '10:05').niveau).toBe('jaune')
    expect(evalue(serie, 90, '10:05').niveau).toBe('rouge')
  })

  test('couverture de 10 min exactement mais écart de moins d’un point : pas de projection ; 1 point : projection', () => {
    expect(epuisement(rejouer([['10:00', 50], ['10:10', 50.9]]).serie.points)).toBeUndefined()
    expect(epuisement(rejouer([['10:00', 50], ['10:10', 51]]).serie.points)).toBe(T('10:10') + (49 / 1) * 600_000)
  })

  test('une baisse de 95 % à 2 % remet les échantillons à zéro : vert', () => {
    const { serie, derniere } = rejouer([['10:00', 90], ['10:30', 95], ['11:00', 2]])
    expect(derniere.remis).toBe(true)
    expect(serie.points).toEqual([{ t: T('11:00'), pct: 2 }])
    expect(evalue(serie, 2, '11:00').niveau).toBe('vert')
  })

  test('une remise à zéro différente remet les échantillons à zéro', () => {
    const a = suivre(undefined, { genre: 'seven_day', pct: 10, remise: REMISE }, T('10:00'))
    expect(a.remis).toBe(false)
    const b = suivre(a.serie, { genre: 'seven_day', pct: 12, remise: REMISE + 7 * 86_400_000 }, T('10:20'))
    expect(b.remis).toBe(true)
    expect(b.serie.points).toHaveLength(1)
  })

  test('un échantillon par minute au plus, gardés 90 min', () => {
    let { serie } = rejouer([['10:00', 10], ['10:00', 11]])
    expect(serie.points).toHaveLength(1)
    serie = suivre(serie, { genre: 'seven_day', pct: 12, remise: REMISE }, T('10:00') + 59_999).serie
    expect(serie.points).toHaveLength(1)
    serie = suivre(serie, { genre: 'seven_day', pct: 12, remise: REMISE }, T('10:00') + 60_000).serie
    expect(serie.points).toHaveLength(2)
    serie = suivre(serie, { genre: 'seven_day', pct: 13, remise: REMISE }, T('11:30')).serie
    expect(serie.points.map(p => p.t)).toEqual([T('10:00'), T('10:01'), T('11:30')]) // 90 min pile : gardé
    serie = suivre(serie, { genre: 'seven_day', pct: 14, remise: REMISE }, T('11:31')).serie
    expect(serie.points.map(p => p.t)).toEqual([T('10:01'), T('11:30'), T('11:31')])
  })

  test('épuisement après la remise : pas d’épuisement avant la remise, vert', () => {
    const { serie } = rejouer([['10:00', 50], ['10:30', 51]], T('12:00'))
    const f = evalue(serie, 51, '10:30', T('12:00'))
    expect(f.epuisement).toBeUndefined()
    expect(f.niveau).toBe('vert')
  })

  test('niveau : 70 % jaune, 90 % rouge, épuisement dans moins de 60 min rouge, plafond dépassé rouge', () => {
    expect(niveau(69.9, undefined, 0)).toBe('vert')
    expect(niveau(70, undefined, 0)).toBe('jaune')
    expect(niveau(89.9, undefined, 0)).toBe('jaune')
    expect(niveau(90, undefined, 0)).toBe('rouge')
    expect(niveau(40, 59 * 60_000, 0)).toBe('rouge')
    expect(niveau(40, 60 * 60_000, 0)).toBe('jaune')
    expect(niveau(104, undefined, 0)).toBe('rouge')
  })

  test('quota.json : contenu exact, sans identifiant, chemin ni coût', () => {
    const f: Fenetre[] = [
      { genre: 'seven_day', pct: 91.7, remise: T('09:00', '22'), epuisement: T('12:30'), niveau: 'rouge' },
      { genre: 'five_hour', pct: 10, niveau: 'vert' },
    ]
    expect(contenuQuota(f, T('10:30'))).toBe(
      '{"version":1,"maj":"2026-12-21T09:30:00.000Z","fenetres":[' +
        '{"genre":"seven_day","pct":91,"remise":"2026-12-22T08:00:00.000Z","epuisement":"2026-12-21T11:30:00.000Z","niveau":"rouge"},' +
        '{"genre":"five_hour","pct":10,"remise":null,"epuisement":null,"niveau":"vert"}]}',
    )
  })

  test('écriture : une fois par minute au plus, 5 min en jaune ou rouge, jamais sans fenêtre', () => {
    const jaune: Fenetre[] = [{ genre: 'seven_day', pct: 72, niveau: 'jaune' }]
    const vert: Fenetre[] = [{ genre: 'seven_day', pct: 10, niveau: 'vert' }]
    const sig = (f: Fenetre[], t: number) => ({ t, signature: signature(f) })
    expect(doitEcrire([], undefined, 0)).toBe(false)
    expect(doitEcrire(jaune, undefined, 0)).toBe(true)
    expect(doitEcrire(jaune, sig(jaune, 0), 4 * 60_000 + 59_000)).toBe(false)
    expect(doitEcrire(jaune, sig(jaune, 0), 5 * 60_000)).toBe(true)
    expect(doitEcrire(vert, sig(vert, 0), 60 * 60_000)).toBe(false)
    // un point de plus : réécrit, mais pas avant une minute
    const plus: Fenetre[] = [{ genre: 'seven_day', pct: 73, niveau: 'jaune' }]
    expect(doitEcrire(plus, sig(jaune, 0), 59_999)).toBe(false)
    expect(doitEcrire(plus, sig(jaune, 0), 60_000)).toBe(true)
  })

  test('clé de notification par fenêtre, niveau et remise', () => {
    expect(cleQuota({ genre: 'seven_day', pct: 91, remise: T('09:00', '22'), niveau: 'rouge' })).toBe('quota:seven_day:rouge:2026-12-22T08:00:00.000Z')
    expect(cleQuota({ genre: 'five_hour', pct: 71, niveau: 'jaune' })).toBe('quota:five_hour:jaune:sans-remise')
  })

  test('affichage : niveau devant chaque fenêtre, épuisement, pire fenêtre, texte de notification', () => {
    const f: Fenetre[] = [
      { genre: 'seven_day', pct: 91.2, remise: T('09:00', '22'), epuisement: T('15:40'), niveau: 'rouge' },
      { genre: 'five_hour', pct: 63, remise: T('14:20'), niveau: 'vert' },
    ]
    const maintenant = T('10:00')
    expect(quotasNiveaux(f, maintenant, -60)).toEqual(['🟢 5 h 63 % → 14:20', '🔴 7 j 91 % → mar. 09:00 (épuisement ≈ 15:40)'])
    expect(quotaPire(f)).toBe('⏱ 7 j 91 %')
    expect(quotaPire([f[1]!])).toBeUndefined()
    expect(pire([{ genre: 'five_hour', pct: 80, niveau: 'jaune' }, { genre: 'seven_day', pct: 75, niveau: 'rouge' }])?.genre).toBe('seven_day')
    expect(texteQuota(f[0]!, maintenant, -60)).toBe('Quota 7 j à 91 %, épuisement estimé vers 15:40 (remise mar. 09:00)')
    expect(texteQuota({ genre: 'five_hour', pct: 71, niveau: 'jaune' }, maintenant, -60)).toBe('Quota 5 h à 71 %')
    expect(tete(SYNTHESE, true, undefined, 100, '⏱ 7 j 92 %')).toBe('▸ Run slm · 🟡 · 52 % · fin 04:40 · ⏱ 7 j 92 %')
    expect(tete(SYNTHESE, false, undefined, 100, '⏱ 7 j 92 %')).toBe('▾ Run slm · 🟡 · 52 % · fin 04:40')
  })
})
