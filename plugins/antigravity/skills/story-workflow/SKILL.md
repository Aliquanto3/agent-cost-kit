---
name: story-workflow
description: >-
  Enchaîne une story complète (dev-story -> reviewer ; second-avis optionnel sous Antigravity, désactivé par défaut, provisoire) via run_workflow en Python (0 token d'orchestration LLM, un seul réveil de la session principale). À utiliser dès qu'une story est cadrée et prête à être développée dans un worktree hors dépôt.
---

# Enchaînement de story via `run_workflow`

Exécute la chaîne `dev-story` → `reviewer` (`second-avis` optionnel sous Antigravity, désactivé par défaut, provisoire) sans faire grossir le contexte de la session principale.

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
  "avec_second_avis": false,
  "reviewer_model": "inherit",
  "max_passes": 2
}
```

- `dev_model` vaut `"flash"` par défaut (aucune mesure de dev-story sous Google) ; `"inherit"` reste possible.
- Garde `reviewer_model` à `"inherit"` : **Neon Medium** est le défaut provisoire (6/6 sur 2 fiches de `frugal-9-3`, mais 0/9 sur `usine-6-11`), **Carbon Medium** pour les stories à risque (jamais `"pro"`, qui bascule sur Hydrogen `xhigh`).
- `avec_second_avis` (booléen JSON strict : `"false"` ou `"true"` entre guillemets est refusé) est `false` par défaut sous Antigravity : exception propre à Antigravity et provisoire, justifiée par `flash_lite` 0/15 et le coût de `flash` (0,82–1,19 $ par revue, au moins autant que `reviewer` Neon Medium : 0,82 $ et 0,47 $), pas par une preuve contre le rôle. Passe-le à `true` pour une passe `second-avis` ; sous Claude Code, le second avis n'est jamais sauté.
- Intègre ensuite la branche validée dans la session principale après avoir vérifié le rapport retourné.
