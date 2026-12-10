import type { AgentInfo } from 'claude-code'
import type { Synthese } from '../types'

/** Une synthèse type, comme la clé `synthese` de `avancement_run.py --json`. */
export const SYNTHESE: Synthese = {
  projet: 'slm',
  maintenant: '2026-10-28 01:10',
  pct: 52,
  faites: 13,
  total: 25,
  en_cours: 2,
  a_faire: 10,
  reste: 12,
  meteo: { emoji: '🟡', mot: 'vigilance', raisons: ['story 2.4 reprise'] },
  fin: { centrale: '2026-10-28 04:40', optimiste: '2026-10-28 03:50', pessimiste: '2026-10-28 06:10' },
  fin_texte: '04:40 (03:50 – 06:10)',
  puces: ['13 stories sur 25 sont livrées.', "Points d'attention : rien de bloquant."],
  epics: [
    { id: 1, nom: 'Socle', pct: 100, faites: 5, en_cours: 0, a_faire: 0, statut: '✅' },
    { id: 2, nom: 'Banc', pct: 40, faites: 8, en_cours: 2, a_faire: 10, statut: '🔄' },
  ],
  actives: [
    { id: '2.4', pivot: false, etape: 'dev en cours', pct: 30, emoji: '🛠️' },
    { id: '2.6', pivot: true, etape: 'review finie', pct: 90, emoji: '🧪' },
  ],
  a_agir: [],
}

/**
 * Un `AgentInfo` complet pour les doubles de `agent.list` (champs requis sous Claude Code 2.1.341). Les
 * champs absents des versions plus anciennes viennent d'un objet étalé : pas d'erreur de propriété en trop.
 */
const AGENT_COMPLET = {
  kind: 'local_agent' as const,
  label: '',
  startTime: 0,
  cwd: '/',
  tokenCount: 0,
  tokenSamples: [] as number[],
  hasRow: true,
}
export function agent(id: string, type: string, status: AgentInfo['status'], description = ''): AgentInfo {
  const taskStatus = status === 'idle' ? 'paused' : status === 'completed' || status === 'failed' || status === 'killed' ? status : 'running'
  return { ...AGENT_COMPLET, taskStatus, id, type, status, description }
}
