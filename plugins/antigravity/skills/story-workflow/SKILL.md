---
name: story-workflow
description: >-
  Enchaîne une story complète (dev-story Helium Medium -> second-avis Helium Medium -> reviewer Opus via claude en mode A1, ou natif Antigravity en mode R-AGY) via run_workflow en Python (0 token d'orchestration LLM, un seul réveil de la session principale). À utiliser dès qu'une story est cadrée et prête à être développée dans un worktree hors dépôt.
---

# Enchaînement de story via `run_workflow`

Exécute la chaîne optimisée **A1** (`dev-story` Gemini Helium Medium → `second-avis` Gemini Helium Medium → `reviewer` Claude Opus via `scripts/lancer_role.py --harnais claude`), ou le mode **100 % Antigravity (`R-AGY`)** (`reviewer_harnais: "antigravity"`), sans faire grossir le contexte de la session principale.

## Prérequis

1. Crée (ou vérifie) un worktree Git **hors du dépôt** (ex. `../wt-<story>`) sur une branche dédiée : sous Windows, un dossier `_worktrees/` non suivi à l'intérieur du dépôt casse les modes `workspace="branch"` et `"share"`.
2. Vérifie que `REVIEW.md` existe si le projet est brownfield.

## Lancement

Appelle `run_workflow` avec `ScriptPath` pointant sur `workflows/story_chain.py` du plugin et `Args` :

```json
{
  "story": "Objectif, contraintes, critères Given/When/Then et fichiers concernés",
  "story_id": "story-1-1",
  "worktree": "C:/chemin/absolu/vers/wt-story",
  "base_branch": "master",
  "dev_model": "Gemini Helium (Medium)",
  "avec_second_avis": true,
  "second_avis_model": "Gemini Helium (Medium)",
  "reviewer_harnais": "auto",
  "reviewer_model": "inherit",
  "max_passes": 2
}
```

- `dev_model` et `second_avis_model` valent `"Gemini Helium (Medium)"` par défaut (mesurés en `R-AGY`/`A1` : 0,27–0,77 $ en dev et 0,20–0,29 $ en second avis, 4× moins cher que `flash`).
- `avec_second_avis` (booléen JSON strict : une chaîne est refusée) vaut `true` par défaut.
- `reviewer_harnais` vaut `"auto"` par défaut : si la CLI `claude` est sur le `PATH`, la revue tourne sur **Claude Opus (`medium`)** via `scripts/lancer_role.py --harnais claude` (chaîne **A1**, Q = 6 vs 13 en `R-AGY` et 11 en `R0`, pour 68–92 % du coût de `R0`) ; sinon il bascule explicitement sur le relecteur natif Antigravity (`R-AGY`). Passe `"claude"` pour exiger Claude (échec sans CLI, aucun repli silencieux) ou `"antigravity"` pour rester 100 % Antigravity.
- `reviewer_model` (utilisé quand le relecteur tourne sous Antigravity) vaut `"inherit"` (Neon Medium pour les stories simples ; Carbon Medium ou une session Claude Opus 5.5 pour les stories à risque, en surveillant le quota tiers Google AI Pro). `"pro"` est refusé (`ValueError`) car il bascule sur Hydrogen `xhigh`.
- Options avancées du mode `claude` : `reviewer_claude_model` (défaut `"opus"`), `reviewer_claude_effort` (défaut `"medium"`), `reviewer_time_limit` (défaut `1800` s), `story_id` (défaut `"story"`).
- Intègre ensuite la branche validée dans la session principale après avoir vérifié le rapport retourné.
