---
name: menage-run
description: Ménage de clôture d'un run autonome avec scripts/menage_run.py : worktrees, verrous et branches des stories fusionnées. Simulation par défaut (rien n'est modifié sans --appliquer, accord explicite demandé avant), --distant ne supprime les branches distantes qu'après les avoir montrées à l'utilisateur. À invoquer avec /menage-run.
user-invocable: true
---

Tu fais le ménage de clôture du run, après la dernière fusion, avec le script du kit.

0. **Chemin du dépôt.** Le dépôt agent-cost-kit se résout ainsi : la variable `AGENT_COST_KIT_HOME` si elle est posée, sinon la clé `depot` de `chemins.toml` à la racine de ce plugin, `~/.vibe/plugins/agent-cost-kit/` (dossier qui contient `plugin.json`, `ai.mistral.vibe/`, `skills/`). Pour savoir si la variable est posée, lis-la par le shell : `echo "$AGENT_COST_KIT_HOME"` (Git Bash ; `$env:AGENT_COST_KIT_HOME` sous PowerShell), commande sans écriture et seule commande shell de cette étape ; sortie vide : variable non posée. `chemins.toml` se lit avec l'outil de lecture de fichier (`read_file`), jamais par une commande shell (`cat`, `Get-Content`, `type`) : l'approbation intelligente la refuse (« couldn't tell whether this command writes … »). Jamais non plus de liste ni de lecture de `~/.vibe/logs` par le shell. Fichier absent et variable non posée : arrête-toi et renvoie vers `scripts/installer_vibe.py` du dépôt du kit (jamais de chemin codé en dur, jamais de repli silencieux).

1. **Lance le script** sur le dépôt du run, avec les arguments de l'utilisateur :

```
uv run --no-project python "<depot>/scripts/menage_run.py" --depot . <arguments>
```

`<arguments>` : le texte tapé par l'utilisateur après `/menage-run` (rien s'il n'a rien tapé). Vibe ne substitue aucune variable dans une skill : n'écris jamais `$ARGUMENTS` ni `<arguments>` tel quel dans la commande, le shell remplacerait `$ARGUMENTS` par une chaîne vide et ferait tomber les options de l'utilisateur sans le dire.

Sans `uv`, lance `python …` (`python3` hors Windows) ; `--no-project` évite que `uv` synchronise l'environnement du projet courant. Options du script : `--distant-nom` (défaut `origin`), `--branche-defaut` (défaut `main`), `--age-min-heures` (défaut 24), `--fetch` (`git fetch --prune` d'abord ; sans lui, aucun accès réseau git), `--appliquer`, `--distant`, `--json`, `--liste` (inventaire en lecture seule des worktrees, des branches locales et des branches distantes sans branche locale, `--json` accepté, refusé avec `--appliquer`, `--fetch` ou `--distant`).

2. **Garde-fous.** Simulation par défaut : sans `--appliquer`, rien n'est modifié — lance d'abord sans, montre le résultat à l'utilisateur, puis relance avec `--appliquer` seulement avec son accord explicite. Les branches distantes ne sont supprimées qu'avec `--appliquer --distant`, après avoir montré la liste à l'utilisateur ; chaque suppression distante passe par `--force-with-lease` sur le sha analysé, un refus est rapporté (code 1) et la branche reste. Sans `gh`, aucune branche locale ni distante n'est supprimée (les PR ouvertes restent non vérifiables). Sont toujours gardés : la branche par défaut, celle du worktree principal, les branches d'une PR ouverte, et toute branche ou tout worktree ayant eu une activité (commit ou reflog) de moins de `--age-min-heures`. La section « Restauration » du rapport donne les commandes qui recréent les branches supprimées ; la dernière ligne de sortie (résumé, sous « Ligne de journal ») est prête à coller dans le journal de `run-autonome.md` comme étape `ménage`, colonne story `run`. Codes de retour : 0, 1 si une suppression échoue, 2 en cas d'erreur d'usage.
