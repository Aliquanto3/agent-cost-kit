---
name: relancer-run
description: Relance un run autonome en nouvelles sessions au-delà d'un seuil de contexte avec scripts/relancer_run.py (expérimental et optionnel) : Brief de reprise de 40 lignes au plus dans modeles/run-autonome.md et ligne ETAT: en fin de tour. Pilote aujourd'hui des sessions claude -p ; l'équivalent Vibe (vibe -p --trust) n'est pas adapté en 0.28.0. À invoquer avec /relancer-run.
user-invocable: true
---

Tu relances un run autonome au-delà d'un seuil de contexte, avec le script du kit. C'est expérimental et optionnel : rien ne change dans la chaîne par défaut.

0. **Chemin du dépôt.** Le dépôt agent-cost-kit se résout ainsi : la variable `AGENT_COST_KIT_HOME` si elle est posée, sinon la clé `depot` de `chemins.toml` à la racine de ce plugin, `~/.vibe/plugins/agent-cost-kit/` (dossier qui contient `plugin.json`, `ai.mistral.vibe/`, `skills/`). Pour savoir si la variable est posée, lis-la par le shell : `echo "$AGENT_COST_KIT_HOME"` (Git Bash ; `$env:AGENT_COST_KIT_HOME` sous PowerShell), commande sans écriture et seule commande shell de cette étape ; sortie vide : variable non posée. `chemins.toml` se lit avec l'outil de lecture de fichier (`read_file`), jamais par une commande shell (`cat`, `Get-Content`, `type`) : l'approbation intelligente la refuse (« couldn't tell whether this command writes … »). Jamais non plus de liste ni de lecture de `~/.vibe/logs` par le shell. Fichier absent et variable non posée : arrête-toi et renvoie vers `scripts/installer_vibe.py` du dépôt du kit (jamais de chemin codé en dur, jamais de repli silencieux).

0 bis. **Accord avant tout lancement réel.** Ce script lance des sessions Claude Code (`claude -p`), pas Vibe : elles consomment l'abonnement ou le crédit API Claude de l'utilisateur. Lance-le d'abord avec `--a-sec` (ajouté aux arguments de l'utilisateur s'il n'y est pas), montre les commandes et la décision, dis clairement que ce sont des sessions Claude Code payantes, et ne relance sans `--a-sec` qu'après un accord explicite de l'utilisateur dans cette session.

1. **Lance le script** sur le projet courant, avec les arguments de l'utilisateur :

```
uv run --no-project python -I "<depot>/scripts/relancer_run.py" --projet . <arguments>
```

`<arguments>` : le texte tapé par l'utilisateur après `/relancer-run` (rien s'il n'a rien tapé). Vibe ne substitue aucune variable dans une skill : n'écris jamais `$ARGUMENTS` ni `<arguments>` tel quel dans la commande, le shell remplacerait `$ARGUMENTS` par une chaîne vide et ferait tomber les options de l'utilisateur sans le dire.

Sans `uv`, lance `python -I …` (`python3 -I` hors Windows) ; `-I` (mode isolé, comme dans docs/relancer-run.md et l'usage du script) et `--no-project` évitent que `uv` synchronise l'environnement du projet courant ou que le venv du projet fuie dans le sous-processus `claude -p`. Options du script : `--etat CHEMIN` (fichier d'état du run, relatif au projet), `--seuil` (pic de contexte en tokens au-delà duquel on ouvre une nouvelle session, défaut 130 000), `--max-sessions`, `--max-tours`, `--modele`, `--effort`, `--budget-tour` ($ par tour), `--permission-mode`, `--claude`, `--a-sec` (affiche les commandes et la décision sans rien exécuter).

2. **Garde-fous.** Le seuil de contexte ne se vérifie qu'entre deux tours, jamais pendant. L'orchestrateur ne s'arrête qu'en fin de vague (aucun agent en cours, journal à jour) et termine par une ligne `ETAT: CONTINUER|FINI|ATTENTE_HUMAINE|BLOQUE — <raison>` ; le Brief de reprise (40 lignes au plus, pas un récit) vit dans la section `## Brief` de `modeles/run-autonome.md` et est réécrit à chaque arrêt de session. Les agents d'une vague partent dans un même message (appels parallèles et bloquants), jamais en arrière-plan. Codes de retour : 0 FINI, 1 usage, 2 ATTENTE_HUMAINE, 3 BLOQUE, 4 erreur de la CLI.

3. **Limite honnête en 0.28.0.** Le script pilote aujourd'hui des sessions `claude -p` (options du script `--modele`, `--permission-mode`, `--budget-tour`, cette dernière transmise à `--max-budget-usd` de la CLI) : l'équivalent Vibe (`vibe -p --trust`) n'est pas adapté dans la 0.28.0, c'est un report. Ne présente jamais ce script comme pilotant une session Vibe : en Vibe, les reprises de session se font à la main (`/clear`, état relu en premier, Brief réécrit).
