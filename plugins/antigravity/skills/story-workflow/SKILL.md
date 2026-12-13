---
name: story-workflow
description: >-
  Enchaîne une story complète (dev-story -> second-avis -> reviewer) via run_workflow en Python (0 token d'orchestration LLM, un seul réveil de la session principale). À utiliser dès qu'une story est cadrée et prête à être développée dans un worktree hors dépôt.
---

# Enchaînement de story via `run_workflow`

Exécute la chaîne complète `dev-story` → `second-avis` → `reviewer` sans faire grossir le contexte de la session principale.

## Prérequis

1. Crée (ou vérifie) un worktree Git **hors du dépôt** (ex. `../wt-<story>`) sur une branche dédiée : sous Windows, un dossier `_worktrees/` non suivi à l'intérieur du dépôt casse les modes `workspace="branch"` et `"share"`.
2. Vérifie que `REVIEW.md` existe si le projet est brownfield.

## Lancement

Appelle `run_workflow` avec `ScriptPath` pointant sur `workflows/story_chain.py` du plugin et `Args` :

```json
{
  "story": "Objectif, contraintes, critères Given/When/Then et fichiers concernés",
  "worktree": "C:/chemin/absolu/vers/wt-story",
  "base_branch": "master",
  "dev_model": "flash",
  "second_avis_model": "flash",
  "reviewer_model": "inherit",
  "max_passes": 2
}
```

- Garde `reviewer_model` à `"inherit"` (jamais `"pro"`, qui bascule sur Hydrogen `xhigh`).
- Passe `dev_model` à `"inherit"` uniquement pour une story transverse multi-couches ou à risque.
- Intègre ensuite la branche validée dans la session principale après avoir vérifié le rapport retourné.
