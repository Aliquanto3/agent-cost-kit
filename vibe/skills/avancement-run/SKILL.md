---
name: avancement-run
description: "Synthèse d'avancement d'un run autonome BMAD pour un dirigeant : taux global, heure de fin estimée et météo, points à savoir, tableau par epic. Détails de l'estimation avec --detail, tableau par story avec --stories. À invoquer avec /avancement-run."
user-invocable: true
---

Tu rends la synthèse d'avancement du run autonome.

0. **Chemin du dépôt.** Le dépôt agent-cost-kit se résout ainsi : la variable `AGENT_COST_KIT_HOME` si elle est posée, sinon la clé `depot` de `chemins.toml` à la racine de ce plugin, `~/.vibe/plugins/agent-cost-kit/` (dossier qui contient `plugin.json`, `ai.mistral.vibe/`, `skills/`). Pour savoir si la variable est posée, lis-la par le shell : `echo "$AGENT_COST_KIT_HOME"` (Git Bash ; `$env:AGENT_COST_KIT_HOME` sous PowerShell), commande sans écriture et seule commande shell de cette étape ; sortie vide : variable non posée. `chemins.toml` se lit avec l'outil de lecture de fichier (`read_file`), jamais par une commande shell (`cat`, `Get-Content`, `type`) : l'approbation intelligente la refuse (« couldn't tell whether this command writes … »). Jamais non plus de liste ni de lecture de `~/.vibe/logs` par le shell. Fichier absent et variable non posée : arrête-toi et renvoie vers `scripts/installer_vibe.py` du dépôt du kit (jamais de chemin codé en dur, jamais de repli silencieux).

1. **Lance le script** sur le projet courant (ou celui donné en argument) :

```
uv run --no-project python <depot>/scripts/avancement_run.py . <arguments>
```

`<arguments>` : le texte tapé par l'utilisateur après `/avancement-run` (rien s'il n'a rien tapé). Vibe ne substitue aucune variable dans une skill : n'écris jamais `$ARGUMENTS` ni `<arguments>` tel quel dans la commande, le shell remplacerait `$ARGUMENTS` par une chaîne vide et ferait tomber les options de l'utilisateur sans le dire.

Sans `uv`, lance `python …` (`python3` hors Windows) ; `--no-project` évite que `uv` synchronise l'environnement du projet courant. Le script lit `_bmad-output/implementation-artifacts/sprint-status.yaml`, `run-autonome.md` (périmètre, vagues, journal), `planning-artifacts/epics.md` (titres) et `git log` ; il ne modifie rien. Options : `--json`, `--detail`, `--stories`, `--maintenant AAAA-MM-JJ HH:MM`.

2. **Reproduis le rapport.** La sortie d'une commande shell est repliée dans l'interface : l'utilisateur ne la voit pas. Reproduis donc le rapport Markdown **intégralement dans ta réponse**, tel que le script l'a produit, sans le modifier, le recalculer ni refaire de tableau. Le rapport tient déjà lieu de synthèse : taux d'avancement, fin estimée (centrale et fourchette), météo (🟢 dans les temps, 🟡 vigilance, 🔴 bloqué), « Ce qu'il faut savoir », tableau par epic (le détail par story seulement avec `--stories`, ou sans niveau de consolidation).

Ensuite, seulement si tu as un jugement qui n'est pas déjà dans les puces « Ce qu'il faut savoir », ajoute au plus 3 puces sous le titre « Avis » : risque pour la date de fin (chemin critique, story pivot en retard, reprise en cas d'échec), étape humaine qui va bloquer, créneau libre mal employé. Sans jargon technique. S'il n'y a rien à ajouter, n'ajoute rien.

Convention pour une estimation fiable : chaque ligne du journal de `run-autonome.md` porte date et heure, `- AAAA-MM-JJ HH:MM · story · étape · résultat · commit` (étapes : `dev`, `second-avis`, `review`, `PR`, `fusion`, `CI`, `blocked`, `attente humaine`, `report`, `décision`, `clôture` (story terminée sans PR : `- 2026-11-06 18:00 · 3.6 · clôture · terminée sans PR (raison) · abc1234`), `ménage` (colonne story `run`) ; `PR` : `- 2026-10-19 21:10 · 6.3 · PR · #104 ouverte · abc1234`). Une story est terminée quand elle est fusionnée ou close (`clôture`) ; en repli, une story `done` dans sprint-status sans l'une ni l'autre au journal compte aussi terminée, avec l'alerte « terminée sans fusion journalisée ». Les anciennes lignes sans heure restent lues (heure du commit « suivi du run … fusionnée », puis du commit cité, puis interpolation), avec moins de précision ; le rapport le signale. Si les dernières lignes n'ont pas d'heure, rappelle la convention.

N'invente aucune donnée absente du rapport.
