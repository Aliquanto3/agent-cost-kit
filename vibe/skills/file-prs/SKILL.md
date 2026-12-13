---
name: file-prs
description: Fusionne une file de PR GitHub dans l'ordre avec scripts/file_prs.py (CLI gh) : attend la fin des contrôles de chaque PR, relance une fois les jobs en échec, vérifie mergeable, fusionne puis vérifie l'état MERGED ; simulation avec --a-sec, jamais de fusion sans CI verte. À invoquer avec /file-prs 104 105 106.
user-invocable: true
---

Tu fusionnes une file de PR GitHub dans l'ordre, avec le script du kit. Tu le lances depuis le dépôt des PR (ou avec `--repo`) ; les numéros de PR passent en arguments, dans l'ordre de fusion.

0. **Chemin du dépôt.** Le dépôt agent-cost-kit se résout ainsi : la variable `AGENT_COST_KIT_HOME` si elle est posée, sinon la clé `depot` de `chemins.toml` à la racine de ce plugin, `~/.vibe/plugins/agent-cost-kit/` (dossier qui contient `plugin.json`, `ai.mistral.vibe/`, `skills/`). Pour savoir si la variable est posée, lis-la par le shell : `echo "$AGENT_COST_KIT_HOME"` (Git Bash ; `$env:AGENT_COST_KIT_HOME` sous PowerShell), commande sans écriture et seule commande shell de cette étape ; sortie vide : variable non posée. `chemins.toml` se lit avec l'outil de lecture de fichier (`read_file`), jamais par une commande shell (`cat`, `Get-Content`, `type`) : l'approbation intelligente la refuse (« couldn't tell whether this command writes … »). Jamais non plus de liste ni de lecture de `~/.vibe/logs` par le shell. Fichier absent et variable non posée : arrête-toi et renvoie vers `scripts/installer_vibe.py` du dépôt du kit (jamais de chemin codé en dur, jamais de repli silencieux).

1. **Lance le script** avec les arguments de l'utilisateur (numéros de PR en tête) :

```
uv run --no-project python "<depot>/scripts/file_prs.py" <arguments>
```

`<arguments>` : le texte tapé par l'utilisateur après `/file-prs` (rien s'il n'a rien tapé). Vibe ne substitue aucune variable dans une skill : n'écris jamais `$ARGUMENTS` ni `<arguments>` tel quel dans la commande, le shell remplacerait `$ARGUMENTS` par une chaîne vide et ferait tomber les options de l'utilisateur sans le dire.

Sans `uv`, lance `python …` (`python3` hors Windows) ; `--no-project` évite que `uv` synchronise l'environnement du projet courant. Options du script : `--repo OWNER/NOM`, `--methode merge|squash|rebase`, `--supprimer-branche`, `--intervalle` (secondes entre deux sondages, jamais moins de 30, pour ne pas épuiser le quota de l'API), `--delai-max` (minutes d'attente max par PR), `--json`, `--a-sec` (n'appelle ni merge ni rerun).

2. **Garde-fous.** Propose d'abord une simulation (`--a-sec`, qui sort en 0 si toutes les PR sont prêtes) et attends l'accord de l'utilisateur avant toute fusion. Le script attend la fin des contrôles de chaque PR, relance une fois les jobs en échec (`gh run rerun --failed`), vérifie `mergeable`, fusionne, puis vérifie `state == MERGED` : jamais de fusion sans CI verte, jamais de fusion déclarée sans état MERGED — une PR sans contrôle (conflit ?) ou rouge après relance est sautée et la file continue, une PR déjà fusionnée est seulement signalée. Codes de retour : 0 si tout est fusionné, 1 sinon. Dans un run autonome, ne journalise l'étape `fusion` de `run-autonome.md` que sur une PR vérifiée MERGED.
