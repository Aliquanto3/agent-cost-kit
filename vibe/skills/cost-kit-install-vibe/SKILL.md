---
name: cost-kit-install-vibe
description: Installe le setup économe de agent-cost-kit pour Mistral Vibe - réglages machine (cinq alias de rôle, politique d'approbation, modèles utilitaires, consignes globales, plugin natif) puis préparation du projet courant (contrôle rapide dans .claude/cost-kit/), en aperçu puis avec l'accord de l'utilisateur. À invoquer avec « install cost kit vibe », « installer le kit de coût » ou /cost-kit-install-vibe.
user-invocable: true
---

Tu installes le kit pour Mistral Vibe : la partie machine (une fois par PC), puis le dépôt courant. Procède dans l'ordre, et demande confirmation avant chaque écriture dans `~/.vibe/` ou `.claude/`.

0. **Chemin du dépôt.** Le dépôt agent-cost-kit se résout ainsi : la variable `AGENT_COST_KIT_HOME` si elle est posée, sinon la clé `depot` de `chemins.toml` à la racine de ce plugin, `~/.vibe/plugins/agent-cost-kit/` (dossier qui contient `plugin.json`, `ai.mistral.vibe/`, `skills/`). Pour savoir si la variable est posée, lis-la par le shell : `echo "$AGENT_COST_KIT_HOME"` (Git Bash ; `$env:AGENT_COST_KIT_HOME` sous PowerShell), commande sans écriture et seule commande shell de cette étape ; sortie vide : variable non posée. `chemins.toml` se lit avec l'outil de lecture de fichier (`read_file`), jamais par une commande shell (`cat`, `Get-Content`, `type`) : l'approbation intelligente la refuse (« couldn't tell whether this command writes … »). Jamais non plus de liste ni de lecture de `~/.vibe/logs` par le shell. Fichier absent et variable non posée : arrête-toi et renvoie vers `scripts/installer_vibe.py` du dépôt du kit (jamais de chemin codé en dur, jamais de repli silencieux).

1. **Partie machine, une fois par PC.** Lance `uv run --no-project python <depot>/scripts/installer_vibe.py` (sous Windows, `uv run python`, jamais `python` nu) : c'est un aperçu, rien n'est écrit. Si tout est « déjà conforme », passe à l'étape 2. Sinon, montre les changements, explique-les, puis, avec l'accord de l'utilisateur, relance avec `--appliquer`. Le script :
   - écrit les cinq alias de rôle `[[models]]` (`cost-kit-dev`, `cost-kit-review`, `cost-kit-avis`, `cost-kit-lookup`, `cost-kit-dev-fort`) entre marqueurs dans `~/.vibe/config.toml`, sans toucher au reste du fichier ; refuse d'écrire un alias dont le modèle est absent du catalogue connu du kit, plutôt qu'un repli silencieux ;
   - pose `default_approval_policy = "accept-edits"` et `utility_models` (titre, smart-approve, suggestions de prompt → `cost-kit-lookup` : sinon le modèle de la session paie ces appels) seulement s'ils sont absents ; une valeur déjà posée et différente est signalée, jamais écrasée ;
   - écrit les consignes de coût du kit dans `~/.vibe/AGENTS.md` entre marqueurs : elles remplacent le portage manuel « Coût de développement (porté d'agent-cost-kit) », les consignes personnelles hors marqueurs sont conservées ;
   - copie le plugin natif `vibe/` vers `~/.vibe/plugins/agent-cost-kit/` et y écrit `chemins.toml` (clé `depot`) ; une installation au format Claude Code du kit (dossier `.claude-plugin/`) est signalée avec sa proposition de retrait, jamais supprimée par le script : la retirer avec l'accord de l'utilisateur, puis relancer ;
   - miroite les cinq TOML d'agents de `vibe-agents/` dans `~/.vibe/agents/` (sauvegardés, idempotents) : seul mode de livraison des agents, Vibe 3.2.3 refusant les agents de plugin au chargement (format sans délais de shell ni `disabled_skills`) ; le plugin ne contient plus d'agents ;
   - sauvegarde chaque fichier modifié (`.avant-cost-kit-AAAAMMJJ`) et signale les réglages contraires (modèle par défaut hors grille, `bypass_tool_permissions`, valeurs déjà posées) sans les modifier.

2. **Contrôle rapide du projet.** Copie `<depot>/scripts/controle_rapide.py` vers `.claude/cost-kit/controle_rapide.py` (même emplacement que côté Claude Code : une seule copie par projet pour les deux outils), puis adapte la liste `COMMANDES` au projet : lint, format, typage, règles d'architecture. Le tout doit tenir en une dizaine de secondes, jamais la suite de tests complète. L'agent `dev-story` le lance avant son rapport ; le hook du plugin y renvoie aussi.

3. **Enchaînement des agents.** Explique à l'utilisateur comment l'orchestrateur (la session principale) procède pour chaque story, avec attente explicite du rapport de chaque sous-agent (le spawn rend la main immédiatement) :
   1. `dev-story` (ou `dev-story-fort` pour une story transverse multi-couches ou à risque, sans toucher aux `dev-story` déjà lancés) implémente et commite dans un worktree ;
   2. `second-avis` (modèle flash, lecture seule par consigne) relit le diff ;
   3. `reviewer` relit le diff avec la liste du second avis, puis corrige et consigne ;
   4. l'orchestrateur intègre.

   Pour les recherches dans le dépôt, utiliser `lookup`, plutôt que lire soi-même.

4. **Vérification.** Rappelle à l'utilisateur de redémarrer Vibe (plugin, alias et consignes ne se chargent qu'au démarrage d'une session), puis de vérifier qu'aucun avertissement de configuration n'apparaît au démarrage ; avec le CLI : `vibe config schema` pour la liste des clés reconnues, `VIBE_STRICT_CONFIG=1` pour un contrôle strict. Un spawn d'essai de chaque agent ne doit pas renvoyer `subagent_type_rejected`.

Termine par un récapitulatif de 5 lignes au plus : ce qui a été écrit, ce qui a été refusé, et la prochaine étape.
