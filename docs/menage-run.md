# Ménage de clôture : `scripts/menage_run.py`

À lancer à la clôture du run, après la dernière fusion : les worktrees et branches des stories fusionnées restent sinon (point 28 de `amelioration-continue.md`). Stdlib seulement, `git` et `gh` (facultatif) en ligne de commande.

```
uv run --no-project python <kit>/scripts/menage_run.py [--depot DOSSIER] [--distant-nom origin] [--branche-defaut main] \
  [--age-min-heures 24] [--fetch] [--appliquer] [--distant] [--json] [--liste]
```

`--liste` : inventaire en lecture seule (tableau Markdown, `--json` accepté) — une ligne par worktree, par branche locale et par branche distante sans branche locale (type `distante`) avec tête, dernière activité, PR, verdict (`retirable`/`gardé`) et raison ; refusé avec `--appliquer`, `--fetch` ou `--distant` (code 2). Colonne PR : la PR ouverte de la branche, sinon la plus récente.

**Simulation par défaut** : sans `--appliquer`, rien n'est modifié. `--fetch` lance `git fetch --prune` d'abord (sans lui, aucun accès réseau git). Les branches distantes ne sont supprimées qu'avec `--appliquer --distant`, après avoir montré la liste à Anaël. Code de sortie : 0, 1 si une suppression échoue, 2 en cas d'erreur d'usage.

## Critère « contenu dans la branche par défaut »

Pour la tête T d'une branche (référence : `<distant>/<défaut>`, sinon la branche locale) : T est ancêtre de la référence (`ancêtre`) ; ou `git cherry` ne sort aucun `+` (`patchs équivalents`) ; ou une PR fusionnée **dans la branche par défaut** porte cette branche avec cette tête (`PR #n fusionnée`, un squash par exemple ; une PR empilée fusionnée dans une autre branche ne compte pas).

## Exclusions (prioritaires)

La branche par défaut et celle du worktree principal ; une PR ouverte sur la branche ; une activité récente : commit de tête ou dernière entrée du reflog de moins de `--age-min-heures` (le reflog protège une branche de story qui vient d'être créée sur une vieille tête). Sans `gh` (ou si la liste des PR atteint la limite de 1 000, donc peut-être tronquée), aucune branche locale ni distante n'est supprimée (motif « gh indisponible, PR ouvertes non vérifiables ») et `--distant` est refusé ; worktrees et verrous restent traités, car retirer un worktree ne supprime pas sa branche.

## Worktrees et verrous

Un worktree propre dont la tête est contenue est retiré (`git worktree remove`, sans `-f`). `git worktree remove` efface aussi les fichiers ignorés : un worktree qui en contient hors de la liste des régénérables (`.venv`, `venv`, `node_modules`, `__pycache__`, `.pytest_cache`, `.ruff_cache`, `.mypy_cache`, `.tox`, `.nox`, `dist`, `build`, `*.egg-info`, `.coverage`, `htmlcov`, `*.pyc`, `.hypothesis`) est gardé, le motif nomme les premiers (un `.env` par exemple). Un dossier disparu est traité par `git worktree prune`. Un verrou dont la raison porte un PID (`pid 12345`) est levé si le processus a disparu ; PID vivant, état du PID illisible ou PID absent de la raison : verrou laissé. Ordre : verrous, worktrees, prune, branches locales (une branche extraite dans un worktree restant est sautée), branches distantes. Chaque distante est supprimée avec `--force-with-lease=refs/heads/<nom>:<sha analysé>` : si elle a bougé sur le distant depuis le dernier fetch, git refuse, le refus est rapporté (code 1) et la branche reste.

## Exemple

```
## Branches locales
- supprimer `story-3-1` 1a2b3c4 : PR #41 fusionnée
- garder `story-3-2` 5d6e7f8 : PR #42 ouverte
...
- `git branch story-3-1 1a2b3c4d...`   (restauration)
- 2026-10-27 18:00 · run · ménage · 3 worktrees retirés, 1 verrous levés, 12 branches locales, 0 distantes supprimées · —
```

## Restauration

Après `--appliquer`, une ligne `git branch <nom> <sha>` par branche locale supprimée (et `git push <distant> <sha>:refs/heads/<nom>` pour les distantes) permet de la recréer. La dernière ligne est prête à coller dans le journal de `run-autonome.md` : `scripts/avancement_run.py` la lit comme étape `ménage`.
