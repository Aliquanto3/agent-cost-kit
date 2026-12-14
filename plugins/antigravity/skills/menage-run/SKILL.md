---
name: menage-run
description: >-
  Ménage de clôture d'un run autonome avec scripts/menage_run.py : worktrees, verrous et branches des stories fusionnées. Simulation par défaut (rien n'est modifié sans --appliquer, accord explicite demandé avant), --distant ne supprime les branches distantes qu'après les avoir montrées à l'utilisateur. À invoquer avec le skill menage-run.
---

Tu fais le ménage de clôture du run, après la dernière fusion, avec le script du kit.

1. **Lance le script** sur le dépôt du run, avec les arguments de l'utilisateur :

```
uv run --no-project python "$PLUGIN_ROOT/scripts/menage_run.py" --depot . <arguments>
```

`<arguments>` : le texte donné par l'utilisateur avec sa demande (rien s'il n'a rien donné).

Sans `uv`, lance `python …` (`python3` hors Windows) ; `--no-project` évite que `uv` synchronise l'environnement du projet courant. Options du script : `--distant-nom` (défaut `origin`), `--branche-defaut` (défaut `main`), `--age-min-heures` (défaut 24), `--fetch` (`git fetch --prune` d'abord ; sans lui, aucun accès réseau git), `--appliquer`, `--distant`, `--json`, `--liste` (inventaire en lecture seule des worktrees, des branches locales et des branches distantes sans branche locale, `--json` accepté, refusé avec `--appliquer`, `--fetch` ou `--distant`).

2. **Garde-fous.** Simulation par défaut : sans `--appliquer`, rien n'est modifié — lance d'abord sans, montre le résultat à l'utilisateur, puis relance avec `--appliquer` seulement avec son accord explicite. Les branches distantes ne sont supprimées qu'avec `--appliquer --distant`, après avoir montré la liste à l'utilisateur ; chaque suppression distante passe par `--force-with-lease` sur le sha analysé, un refus est rapporté (code 1) et la branche reste. Sans `gh`, aucune branche locale ni distante n'est supprimée (les PR ouvertes restent non vérifiables). Sont toujours gardés : la branche par défaut, celle du worktree principal, les branches d'une PR ouverte, et toute branche ou tout worktree ayant eu une activité (commit ou reflog) de moins de `--age-min-heures`. La section « Restauration » du rapport donne les commandes qui recréent les branches supprimées ; la dernière ligne de sortie (résumé, sous « Ligne de journal ») est prête à coller dans le journal de `run-autonome.md` comme étape `ménage`, colonne story `run`. Codes de retour : 0, 1 si une suppression échoue, 2 en cas d'erreur d'usage.
