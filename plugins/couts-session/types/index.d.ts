/** Tokens cumulés, tels que l'usage de `turn.complete` les compte. */
export type Compteurs = {
  input: number
  output: number
  cacheRead: number
  cacheWrite: number
  /** Part de `cacheWrite` écrite avec le cache de 1 h (`cache_creation.ephemeral_1h_input_tokens`) ; absent = 0, tout à 5 min. */
  cacheWrite1h?: number
}

/** Un sous-agent : son type, sa description courte et ses tokens par modèle. */
export type AgentCumul = {
  type: string
  description: string
  modeles: Record<string, Compteurs>
}

/** Un sous-agent qui tourne : lancé ou repris, sans `turn.complete` encore. `debut` en ms depuis l'époque. */
export type AgentEnCours = {
  type: string
  description: string
  model?: string
  debut: number
}

/** Un modèle d'un fil et l'heure (ms) à partir de laquelle il y est. */
export type Segment = { modele: string; instant: number }

/** Les cumuls d'une session : tous les tours par modèle, et les sous-agents à part. */
export type Cumul = {
  sessionId: string
  startedAt: number
  tours: number
  modeles: Record<string, Compteurs>
  agents: Record<string, AgentCumul>
  /** Les sous-agents qui tournent (absent d'un cumul écrit avant 0.1.2) ; jamais repris d'une session stockée. */
  enCours?: Record<string, AgentEnCours>
  /**
   * Marque de la reprise de l'historique depuis les transcriptions (mod chargé en cours de session) :
   * `jusqua` en ms depuis l'époque, `partielle` si un fichier trop gros ou illisible a été sauté.
   */
  reprise?: { jusqua: number; partielle?: boolean }
  /** Modèles successifs par fil (`''` : session principale, sinon l'id du sous-agent). */
  fils?: Record<string, Segment[]>
}

/** 0 : une ligne ; 1 : tableau par modèle et sous-agents ; 2 : plus le contexte. */
export type Niveau = 0 | 1 | 2

/** Une fenêtre de quota du moteur. `remise` : heure de remise à zéro (ms depuis l'époque), absente si `resetsAt` manque ou est illisible. */
export type Limite = { genre: string; pct: number; remise?: number }
