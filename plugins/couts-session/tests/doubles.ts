import type { AgentInfo } from 'claude-code'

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

export function agent(id: string, description: string, type: string, status: AgentInfo['status']): AgentInfo {
  const taskStatus = status === 'idle' ? 'paused' : status === 'completed' || status === 'failed' || status === 'killed' ? status : 'running'
  return { ...AGENT_COMPLET, taskStatus, id, description, type, status }
}
