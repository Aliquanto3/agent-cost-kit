---
description: Calcule le coût réel des agents Claude Code du projet courant depuis les transcriptions locales (par agent, par story, avec pic de contexte, appels, expirations du cache, contrefactuel du TTL et empreinte environnementale estimée, méthode ImpactIA expérimentale ou EcoLogits).
argument-hint: "[--session <préfixe>] [--filtre <motif>] [--agent <nom>] [--out <dossier>]"
allowed-tools: Bash(python:*), Bash(uv run:*), Read
---

Lance le script de mesure sur le projet courant, puis commente le résultat :

```
uv run --no-project python "${CLAUDE_PLUGIN_ROOT}/scripts/mesurer_couts.py" --projet . $ARGUMENTS
```

Sans `uv`, lance `python …` (`python3` hors Windows) ; `--no-project` évite que `uv` synchronise l'environnement du projet courant.

Lis ensuite `mesures-couts/resume.md` et donne en 12 lignes au plus :
1. le coût total, et la part des sessions principales ;
2. le coût médian d'une story (arbre d'agents), ses appels et son pic de contexte médians ;
3. les expirations médianes par agent, et si le TTL d'une heure serait rentable (il l'est seulement à partir d'environ 1 expiration par agent) ;
4. le contexte médian du premier appel des sous-agents (au-dessus de 40 k, chercher les skills et serveurs MCP superflus) ;
5. les trois agents les plus chers, avec ce qui les distingue (appels, pic, modèle) ;
6. l'empreinte totale en fourchette (gCO2e, Wh, litres d'eau), la part du modèle le plus émetteur, et un rappel selon la méthode (`--methode`, défaut `impactia`) : en ImpactIA, expérimental (PR EcoLogits #259 non fusionnée), l'entrée compte et la fourchette porte surtout la lecture du cache (0 en bas, prefill complet en haut) ; en EcoLogits, seule la sortie compte. Dans les deux cas, la réflexion masquée n'est pas comptée.

Pour savoir ce que le contexte chargé à chaque appel coûte (prompt système, `CLAUDE.md`, skills, serveurs MCP) et quelles capacités n'ont aucun usage observé, lance `uv run --no-project python "${CLAUDE_PLUGIN_ROOT}/scripts/contexte_fixe.py" --projet .` (voir `docs/mesurer-couts.md`).

Ne recopie aucun contenu de transcription.

Pour comparer deux à quatre sessions côte à côte (coût décomposé par type de token, sous-agents inclus) et voir d'où vient l'écart, le script `comparer_sessions.py`, à côté de `mesurer_couts.py`, prend `--session` (répété), `--projet` et `--racine` (voir `docs/mesurer-couts.md`).
