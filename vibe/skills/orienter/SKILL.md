---
name: orienter
description: Point d'entrée quand on arrive sur un dépôt ou qu'on démarre un besoin sans savoir quelle étape ni quel niveau de formalisme appliquer. Diagnostique le dépôt (nouveau ou existant), choisit entre voie légère, fiche courte, cadrage amont ou audit de dérive, et propose de mettre en place REVIEW.md. À invoquer avec /orienter.
user-invocable: true
---

Tu orientes l'utilisateur vers la voie la plus sobre qui convient. Tu ne codes pas ici. Pose 1 à 2 questions courtes au plus, seulement si la situation est ambiguë.

0. **Chemin du dépôt.** Le dépôt agent-cost-kit se résout ainsi : la variable `AGENT_COST_KIT_HOME` si elle est posée, sinon la clé `depot` de `chemins.toml` à la racine de ce plugin, `~/.vibe/plugins/agent-cost-kit/` (dossier qui contient `plugin.json`, `ai.mistral.vibe/`, `skills/`). Pour savoir si la variable est posée, lis-la par le shell : `echo "$AGENT_COST_KIT_HOME"` (Git Bash ; `$env:AGENT_COST_KIT_HOME` sous PowerShell), commande sans écriture et seule commande shell de cette étape ; sortie vide : variable non posée. `chemins.toml` se lit avec l'outil de lecture de fichier (`read_file`), jamais par une commande shell (`cat`, `Get-Content`, `type`) : l'approbation intelligente la refuse (« couldn't tell whether this command writes … »). Jamais non plus de liste ni de lecture de `~/.vibe/logs` par le shell. Fichier absent et variable non posée : arrête-toi et renvoie vers `scripts/installer_vibe.py` du dépôt du kit (jamais de chemin codé en dur, jamais de repli silencieux).

1. **Diagnostic du dépôt (lecture seule).** Via l'agent `lookup` s'il est disponible, sinon par le shell (`rg`/`grep` via `bash`) : le dépôt est-il nouveau (greenfield) ou existant (brownfield) ? Y a-t-il `CLAUDE.md` ou `AGENTS.md`, `REVIEW.md`, `.claude/cost-kit/`, des tests, des docs ou specs (`docs/`, `_bmad-output/`, `openspec/`) ?

2. **Aiguillage selon l'état du besoin.**
   - **Idée encore floue** : propose un cadrage critique court en 5 questions (problème réel, périmètre minimal, hors périmètre, risques, critères observables) avant toute écriture de code. Cite `bmad-forge-idea` ou `bmad-party-mode` seulement s'ils sont présents sur la machine et que l'utilisateur préfère un débat multi-rôles.
   - **Reprise d'un dépôt à l'ancienne documentation** : propose `/audit-derive` avant de toucher au code.
   - **Besoin clair, projet existant, petit** (3 fichiers au plus, ni à risque ni transverse) : `dev-story` → `second-avis` → `reviewer`, sans fiche de spec.
   - **Besoin clair, projet existant, moyen ou multi-couches** (4 à 10 fichiers) : rédige une fiche courte (40 à 60 lignes au plus : objectif, fichiers et points d'accroche touchés, critères d'acceptation vérifiables, hors périmètre), dans la conversation et transmise dans le prompt de `dev-story`, ou dans le dossier de specs seulement s'il existe déjà, jamais en fichier `.md` isolé ; puis `dev-story` → `second-avis` → `reviewer`.
   - **Gros démarrage de zéro** (greenfield, plusieurs epics) : un cadrage amont dédié (découpage d'architecture et d'epics, ou BMAD) reste adapté, puis `modeles/run-autonome.md`.
   - **Contexte client contraint ou audité** : signale, sans les installer, les options externes : `OpenSpec v2.3` avec `OPENSPEC_TELEMETRY=0` si le client exige des delta-specs versionnées dans Git (surcoût mesuré d'environ ×2), `GitHub Spec Kit` ou `hve-core` si Copilot Enterprise seulement.

3. **`REVIEW.md`.** S'il manque sur un dépôt existant, propose de le créer à la racine à partir de `<depot>/modeles/REVIEW.md`, pré-rempli avec les vrais invariants, points d'accroche et tests lents trouvés dans le dépôt (60 lignes au plus). N'écris jamais sans l'accord explicite de l'utilisateur.
