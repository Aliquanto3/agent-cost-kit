---
name: file-prs
description: >-
  Fusionne une file de PR GitHub dans l'ordre avec scripts/file_prs.py (CLI gh) : attend la fin des contrôles de chaque PR, relance une fois les jobs en échec, vérifie mergeable, fusionne puis vérifie l'état MERGED ; simulation avec --a-sec, jamais de fusion sans CI verte. À invoquer avec le skill file-prs et les numéros de PR (104 105 106).
---

Tu fusionnes une file de PR GitHub dans l'ordre, avec le script du kit. Tu le lances depuis le dépôt des PR (ou avec `--repo`) ; les numéros de PR passent en arguments, dans l'ordre de fusion.

1. **Lance le script** avec les arguments de l'utilisateur (numéros de PR en tête) :

```
uv run --no-project python "$PLUGIN_ROOT/scripts/file_prs.py" <arguments>
```

`<arguments>` : le texte donné par l'utilisateur avec sa demande (rien s'il n'a rien donné).

Sans `uv`, lance `python …` (`python3` hors Windows) ; `--no-project` évite que `uv` synchronise l'environnement du projet courant. Options du script : `--repo OWNER/NOM`, `--methode merge|squash|rebase`, `--supprimer-branche`, `--intervalle` (secondes entre deux sondages, jamais moins de 30, pour ne pas épuiser le quota de l'API), `--delai-max` (minutes d'attente max par PR), `--json`, `--a-sec` (n'appelle ni merge ni rerun).

2. **Garde-fous.** Propose d'abord une simulation (`--a-sec`, qui sort en 0 si toutes les PR sont prêtes) et attends l'accord de l'utilisateur avant toute fusion. Le script attend la fin des contrôles de chaque PR, relance une fois les jobs en échec (`gh run rerun --failed`), vérifie `mergeable`, fusionne, puis vérifie `state == MERGED` : jamais de fusion sans CI verte, jamais de fusion déclarée sans état MERGED — une PR sans contrôle (conflit ?) ou rouge après relance est sautée et la file continue, une PR déjà fusionnée est seulement signalée. Codes de retour : 0 si tout est fusionné, 1 sinon. Dans un run autonome, ne journalise l'étape `fusion` de `run-autonome.md` que sur une PR vérifiée MERGED.
