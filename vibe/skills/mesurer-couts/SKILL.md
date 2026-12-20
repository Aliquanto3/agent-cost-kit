---
name: mesurer-couts
description: Calcule le coût réel des agents du projet courant depuis les transcriptions locales, surface Vibe incluse par défaut (--vibe) : par agent et par story, avec pic de contexte, appels, expirations du cache, contrefactuel du TTL et empreinte environnementale estimée (méthode ImpactIA expérimentale ou EcoLogits). À invoquer avec /mesurer-couts.
user-invocable: true
---

Tu mesures le coût réel des agents sur le projet courant, puis tu commentes le résultat.

0. **Chemin du dépôt.** Le dépôt agent-cost-kit se résout ainsi : la variable `AGENT_COST_KIT_HOME` si elle est posée, sinon la clé `depot` de `chemins.toml` à la racine de ce plugin, `~/.vibe/plugins/agent-cost-kit/` (dossier qui contient `plugin.json`, `ai.mistral.vibe/`, `skills/`). Pour savoir si la variable est posée, lis-la par le shell : `echo "$AGENT_COST_KIT_HOME"` (Git Bash ; `$env:AGENT_COST_KIT_HOME` sous PowerShell), commande sans écriture et seule commande shell de cette étape ; sortie vide : variable non posée. `chemins.toml` se lit avec l'outil de lecture de fichier (`read_file`), jamais par une commande shell (`cat`, `Get-Content`, `type`) : l'approbation intelligente la refuse (« couldn't tell whether this command writes … »). Jamais non plus de liste ni de lecture de `~/.vibe/logs` par le shell. Fichier absent et variable non posée : arrête-toi et renvoie vers `scripts/installer_vibe.py` du dépôt du kit (jamais de chemin codé en dur, jamais de repli silencieux).

1. **Lance la mesure** sur le projet courant, la surface Vibe étant ciblée par défaut (`--vibe`), puis commente le résultat :

```
uv run --no-project python <depot>/scripts/mesurer_couts.py --projet . --vibe <arguments>
```

`<arguments>` : le texte tapé par l'utilisateur après `/mesurer-couts` (rien s'il n'a rien tapé). Vibe ne substitue aucune variable dans une skill : n'écris jamais `$ARGUMENTS` ni `<arguments>` tel quel dans la commande, le shell remplacerait `$ARGUMENTS` par une chaîne vide et ferait tomber les options de l'utilisateur sans le dire.

Sans `uv`, lance `python …` (`python3` hors Windows) ; `--no-project` évite que `uv` synchronise l'environnement du projet courant. Options du script : `--session <préfixe>`, `--filtre <motif>`, `--agent <nom>` (un seul type d'agent, colonne `type` d'`agents.csv` : `agentType` Claude Code, `config_name` Vibe ; cumulable avec `--filtre`), `--out <dossier>`, `--methode impactia|ecologits`, `--mix FRA|SWE|USA|WOR` ; les autres surfaces (`--antigravity`, `--opencode`, `--codex`) se lancent chacune seule, sans `--agent`.

2. **Commente le résultat.** Lis `mesures-couts/resume.md` et donne en 12 lignes au plus :
   1. le coût total, et la part des sessions principales ;
   2. le coût médian d'une story (arbre d'agents), ses appels et son pic de contexte médians ;
   3. les expirations médianes par agent, et si le TTL d'une heure serait rentable (il l'est seulement à partir d'environ 1 expiration par agent) ;
   4. le contexte médian du premier appel des sous-agents (au-dessus de 40 k, chercher les skills et serveurs MCP superflus) ;
   5. les trois agents les plus chers, avec ce qui les distingue (appels, pic, modèle) ;
   6. l'empreinte totale en fourchette (gCO2e, Wh, litres d'eau), la part du modèle le plus émetteur, et un rappel selon la méthode (`--methode`, défaut `impactia`) : en ImpactIA, expérimental (PR EcoLogits #259 non fusionnée), l'entrée compte et la fourchette porte surtout la lecture du cache (0 en bas, prefill complet en haut) ; en EcoLogits, seule la sortie compte. Dans les deux cas, la réflexion masquée n'est pas comptée.

Pour savoir ce que le contexte chargé à chaque appel coûte (prompt système, `CLAUDE.md`, skills, serveurs MCP) et quelles capacités n'ont aucun usage observé, le script `contexte_fixe.py`, à côté de `mesurer_couts.py`, prend les mêmes options de sélection (voir `docs/mesurer-couts.md`).

Ne recopie aucun contenu de transcription.

Pour comparer deux à quatre sessions côte à côte (coût décomposé par type de token, sous-agents inclus) et voir d'où vient l'écart, le script `comparer_sessions.py`, à côté de `mesurer_couts.py`, prend `--session` (répété), `--projet` et `--racine` (voir `docs/mesurer-couts.md`).
