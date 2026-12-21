/** Une action en attente : `id` d'une story (`2.11`, `C1`, `P1.0`) ou `run`, et son motif. */
export type Agir = { id: string; motif: string }

/** Un epic de la synthèse : `id` -1 pour les stories hors epics (« Hors epic », affiché `—`). */
export type EpicSynthese = { id: number; nom: string; pct: number; faites: number; en_cours: number; a_faire: number; statut: string }

/** Une story en cours. */
export type Active = { id: string; pivot: boolean; etape: string; pct: number; emoji: string }

/** La clé `synthese` de `avancement_run.py --json` (agent-cost-kit 0.27.0 et suivants). Dates `AAAA-MM-JJ HH:MM`. */
export type Synthese = {
  projet: string
  maintenant: string
  pct: number
  faites: number
  total: number
  en_cours: number
  a_faire: number
  reste: number
  meteo: { emoji: string; mot: string; raisons: string[] }
  fin: { centrale: string; optimiste: string; pessimiste: string } | null
  /** `04:40 (03:50 – 06:10)`, `20/10 04:40 (…)`, `terminé`, `terminé, suivi incomplet` ou `indisponible`. */
  fin_texte: string
  puces: string[]
  epics: EpicSynthese[]
  actives: Active[]
  a_agir: Agir[]
  /** Dossier d'état lu par le script (chemin absolu, slashes) ; absent d'un script plus ancien que 0.31.0. */
  dossier_etat?: string
  /** Dernière modification de `run-autonome.md` dans ce dossier, `AAAA-MM-JJ HH:MM`. */
  etat_modifie?: string
  /** Nom du dossier du worktree d'état quand ce n'est pas la racine du projet, sinon `null`. */
  etat_ailleurs?: string | null
}

/** Un sous-agent lancé dans la session, vu en direct (`agent.spawn`). `debut` en ms depuis l'époque. */
export type SousAgent = { type: string; modele?: string; debut: number; story?: string }

/** Une attente de CI (`gh run watch`) ou une fusion (`gh pr merge`) lancée par Bash au premier plan. */
export type Operation = { genre: 'CI' | 'fusion'; debut: number }

/** Ce que la session dit d'elle-même, lu au rendu (gratuit). */
export type Usage = { contexte?: number; limites?: Limite[]; cout?: number }

/** Une fenêtre de quota du moteur. `remise` : heure de remise à zéro (ms depuis l'époque), absente si `resetsAt` manque ou est illisible. */
export type Limite = { genre: string; pct: number; remise?: number }
