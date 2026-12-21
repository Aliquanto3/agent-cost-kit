# Installation et contenu du kit

[← README](../README.md)

## Installation

```
/plugin marketplace add Aliquanto3/agent-cost-kit
/plugin install agent-cost-kit@agent-cost-kit
```

Ou, pour l'essayer sans installer : `claude --plugin-dir ./agent-cost-kit`.

Sur un nouveau PC, ces deux commandes et un `/cost-kit-install` suffisent : les réglages globaux ne sont pas synchronisés d'une machine à l'autre, le script les réapplique. Après une mise à jour du kit, relancez-le (`uv run --no-project python scripts/installer_global.py`) : il ne remplace que le bloc du kit dans `~/.claude/CLAUDE.md`.

Puis, dans votre projet : `/cost-kit-install`. Le skill :
- une fois par PC, applique avec votre accord les réglages utilisateur (`~/.claude/settings.json`) et les consignes de coût globales (`~/.claude/CLAUDE.md`), par `scripts/installer_global.py` : aperçu d'abord, sauvegarde, rien d'autre n'est touché ; il propose de relever `cleanupPeriodDays` à 180 jours (30 par défaut : Claude Code supprime les transcriptions plus anciennes, que les bilans relisent), sans jamais baisser une valeur plus haute, et il affiche la taille actuelle de `~/.claude/projects` (les transcriptions contiennent du code et des sorties d'outils, gardés plus longtemps sur le disque) ; il propose aussi le plugin `pyright-lsp` pour les projets Python le blocage des connecteurs claude.ai inutiles et, en option, la coupure des résumés d'avancement des sous-agents (`CLAUDE_CODE_DISABLE_AGENT_PROGRESS_SUMMARIES=1`, variable non documentée, à revérifier à chaque version) ;
- propose les réglages du projet (un plugin ne peut pas les imposer) ;
- copie le modèle de contrôle rapide ;
- explique l'enchaînement des agents ;
- pour un projet à interface web, propose en option (expérimental) le sous-agent `verif-front`, un modèle copié dans `.claude/agents/` : après dev-story, il vérifie les critères dans un vrai navigateur (`docs/verif-front.md`) ;
- explique la règle expérimentale d'aiguillage : une petite story bien décrite dans `epics.md` (au plus 3 fichiers source, au moins deux critères Given/When/Then, noms à créer), ni à risque ni transverse, part directement en dev-story, sans cadrage BMAD ; cadrage sinon ou dans le doute (`docs/aiguillage-stories.md`) ;
- explique les niveaux expérimentaux retouche et doc : un correctif court dont la décision est consignée passe par dev-story puis second-avis, le reviewer seulement sur constat medium ou high ; la documentation seule se passe de revue (`docs/aiguillage-stories.md`) ;
- vous rappelle de redémarrer Claude Code.

## Mistral Vibe

Le kit existe aussi pour Mistral Vibe (Desktop et CLI) : un plugin natif (`vibe/` du dépôt) avec cinq sous-agents, huit skills user-invocable et des hooks, installé une fois par PC par :

```
uv run --no-project python scripts/installer_vibe.py             # aperçu, rien n'est écrit
uv run --no-project python scripts/installer_vibe.py --appliquer   # écrit, après votre accord
```

(sur un poste déjà installé — jamais au premier lancement, où la skill n'est pas encore dans la barre `/` — la skill `/cost-kit-install-vibe` enchaîne la partie machine puis la préparation du projet courant).

`--appliquer` pose, avec une sauvegarde `.avant-cost-kit-AAAAMMJJ` de chaque fichier modifié :

- cinq alias `[[models]]` `cost-kit-*` (`cost-kit-dev`, `cost-kit-review`, `cost-kit-avis`, `cost-kit-lookup`, `cost-kit-dev-fort`) écrits entre marqueurs dans `~/.vibe/config.toml`, le reste du fichier préservé tel quel (les entrées du kit sont reconnues à leur alias et replacées entre marqueurs quand Vibe a réécrit le fichier et effacé les siens) ; un alias dont le modèle est absent du catalogue connu du kit est refusé, jamais replié silencieusement ;
- `default_approval_policy = "accept-edits"` et `utility_models` (titres de session, approbation intelligente, suggestions de prompt) pointés sur `cost-kit-lookup`, posés seulement s'ils sont absents ;
- le bloc de consignes de coût (`modeles/VIBE.global.md`) entre marqueurs dans `~/.vibe/AGENTS.md`, le contenu personnel hors marqueurs conservé ;
- le plugin natif copié dans `~/.vibe/plugins/agent-cost-kit/` avec `chemins.toml` (clé `depot` = chemin absolu du clone ; la variable `AGENT_COST_KIT_HOME`, si elle est posée, l'emporte) ;
- le miroir des cinq TOML d'agents dans `~/.vibe/agents/`, seul mode de livraison des agents : Vibe 3.2.3 refuse les agents de plugin au chargement (le plugin ne contient plus que manifeste, hooks et skills).

Signalé sans être écrasé : une valeur déjà posée et différente de `default_approval_policy` ou `utility_models`, un modèle par défaut hors grille, `bypass_tool_permissions`. Contre-indication : si le kit est aussi installé au format Claude Code dans `~/.vibe/plugins/`, retirez cette installation — collision de noms de skills ; l'installateur la signale avec sa proposition de retrait, sans la supprimer seul.

Vérification : redémarrez Vibe (aucun avertissement de configuration au démarrage), puis `vibe config schema`.

Run autonome en headless : `vibe -p` ne peut pas demander d'approbation. Le run pilote se lance en `--auto-approve`, dans un clone dédié du dépôt, avec `AGENT_COST_KIT_HOME` sur une copie propre de `master`, une borne `--time-limit` (`--max-price` est posé aussi, mais n'agit qu'avec une clé API facturée : sous abonnement, Vibe compte tout à 0 $), et sans fusion (Anaël fusionne). Détail et commande type : section « Spécificités Mistral Vibe » de `modeles/run-autonome.md`.

Les skills user-invocable du plugin (barre `/` en Desktop et CLI) :

| Skill | Rôle |
|---|---|
| `cost-kit-install-vibe` | Installation guidée : partie machine (alias, consignes, plugin natif) puis projet (contrôle rapide dans `.claude/cost-kit/`). |
| `mesurer-couts` | Coût réel par agent et par story, surface Vibe incluse par défaut (`scripts/mesurer_couts.py --vibe`). |
| `avancement-run` | Synthèse d'avancement d'un run autonome (`scripts/avancement_run.py`). |
| `bilan-tokens` | Bilan mensuel des tokens Vibe et Claude Code, page HTML trilingue (`scripts/bilan_tokens.py --vibe`). |
| `orienter` | Aiguillage d'entrée : voie légère, fiche courte, cadrage amont, `REVIEW.md`. |
| `audit-derive` | Audit de la dérive doc ↔ code, en lecture seule. |
| `file-prs` | Fusion d'une file de PR GitHub (`scripts/file_prs.py`). |
| `relancer-run` | Relance d'un run autonome au-delà d'un seuil de contexte (`scripts/relancer_run.py`) ; pilote des sessions Claude Code (`claude -p`), pas Vibe : simulation `--a-sec` d'abord, lancement réel après accord explicite. |
| `menage-run` | Ménage de clôture d'un run : worktrees, verrous, branches (`scripts/menage_run.py`). |

Les hooks du plugin : `post_agent` sur `dev-story`/`dev-story-fort` et `reviewer` lancent le contrôle rapide du projet courant — `.claude/cost-kit/controle_rapide.py` s'il existe (résolu depuis le dossier de travail de la session, jamais depuis le dossier du plugin), sinon un message d'une ligne qui renvoie à `cost-kit-install-vibe`. `second-avis` et `lookup`, en lecture seule, ne déclenchent rien. Un hook `notification` journalise les arrêts réservés (approbation demandée, question posée, tour en échec) dans `PLUGIN_DATA/notifications.jsonl` et notifie visuellement sous Windows.

## Google Antigravity

Le kit existe aussi pour Antigravity : un plugin natif (`plugins/antigravity/`, généré depuis la source canonique) avec quatre sous-agents, les règles voie légère, huit skills (dont `bilan-tokens`, `file-prs` et `menage-run`) et le workflow `story_chain.py`.

Prérequis : Antigravity installé et lancé au moins une fois (il crée `~/.gemini/`), un clone du kit à jour, `uv`. Le plugin versionné dans le dépôt est installé tel quel : si le doute existe, `uv run --no-project python scripts/generer_cibles.py --verifier` doit répondre « Cibles conformes ».

```
uv run --no-project python scripts/generer_cibles.py --installer-local             # aperçu, rien n'est écrit
uv run --no-project python scripts/generer_cibles.py --installer-local --appliquer   # écrit
```

L'aperçu liste, fichier par fichier, ce qui serait `créé`, `remplacé` ou `supprimé` dans la destination. `--appliquer` remplace l'installation : si elle existe, elle est d'abord copiée, avec les fichiers que vous y auriez ajoutés, dans `~/.gemini/config/avant-cost-kit/agent-cost-kit-AAAAMMJJ` (suffixe `-2`, `-3`… si la sauvegarde du jour existe déjà ; jamais dans le dossier des plugins, pour qu'elle ne soit pas chargée comme plugin). Une installation déjà conforme n'est pas touchée : relancer la commande ne change rien et ne crée pas de sauvegarde. La nouvelle version est copiée avant que l'ancienne soit retirée : si la copie échoue, l'installation reste intacte ; si le remplacement échoue ensuite (fichier verrouillé par Antigravity ouvert), le message dit que la destination est incomplète et donne le chemin de la sauvegarde et de la nouvelle version en attente. Si la destination est un lien symbolique ou une jonction, la sauvegarde copie le contenu pointé, puis seul le lien est retiré (« lien retiré, cible intacte ») et remplacé par un vrai dossier ; un lien cassé est retiré sans sauvegarde ; un lien qui recouvre la source ou le dossier de sauvegarde, ou qui pointe vers un dossier parent de la destination, est refusé sans rien écrire, comme une destination qui contient un lien vers l'un de ses dossiers parents (la sauvegarde le recopierait sans fin). `--appliquer` sans `--installer-local` est refusé, comme l'installation d'un plugin versionné qui ne correspond plus à la source.

Chemin d'installation : `~/.gemini/config/plugins/agent-cost-kit/`. Un autre dossier se passe en argument (`--installer-local DOSSIER`) ; la sauvegarde va alors dans `DOSSIER/../../avant-cost-kit/` (dossier créé au besoin), soit deux niveaux au-dessus de `DOSSIER`.

Vérification : relancez la commande sans `--appliquer`, elle doit répondre « déjà conforme » ; puis redémarrez Antigravity, le plugin `agent-cost-kit` et ses skills apparaissent.

Désinstallation : supprimez `~/.gemini/config/plugins/agent-cost-kit/` (le script ne supprime jamais seul le plugin), puis redémarrez Antigravity. Les sauvegardes de `~/.gemini/config/avant-cost-kit/` se suppriment à la main.

## Contenu

| Élément | Rôle |
|---|---|
| `agents/dev-story.md` | Sonnet, `medium`, sans sous-agent (outil retiré) ni arrière-plan (par consigne). Implémente une story dans un worktree, tests ciblés pendant, suite complète une fois à la fin, au plus 3 cycles sur un même échec, rapport de 5 lignes. |
| `agents/second-avis.md` | Haiku, lecture seule. Relecture adversariale du diff pour quelques centimes ; sa liste est transmise au reviewer. |
| `agents/reviewer.md` | Opus, `medium`. Une passe par défaut, relancée seulement après correction d'un constat Important, 3 passes au plus : suit les appelants au-delà du diff, exécute le code, questionne les tests, vérifie ce que la CI installe, corrige les constats Important (medium ou high réels), consigne la revue dans la spec. |
| `agents/lookup.md` | Haiku, `low`, lecture seule. Trouve un symbole, résume un log : 20 bonnes réponses sur 20, comme Sonnet, pour 18 fois moins cher. |
| `skills/cost-kit-install` | Installation guidée : partie globale, réglages du projet, contrôle rapide, enchaînement, vérification. |
| `scripts/installer_global.py` | Partie globale, une fois par PC : fusionne les réglages utilisateur, écrit le bloc de consignes entre marqueurs, signale les réglages contraires. Aperçu par défaut, `--appliquer` pour écrire. Python 3.10+, aucune dépendance. |
| `modeles/agents/verif-front.md` | Modèle d'agent expérimental (Sonnet, `medium`, lecture seule, Playwright MCP 0.0.83 en ligne), copié par `cost-kit-install` dans un projet front ; absent de `agents/` car les sous-agents de plugin ignorent `mcpServers`. |
| `modeles/CLAUDE.global.md` | Les consignes de coût écrites dans `~/.claude/CLAUDE.md`. |
| `commands/mesurer-couts.md` | `/agent-cost-kit:mesurer-couts` : coût réel par agent et par story, pic de contexte, appels, expirations du cache, contrefactuel du TTL. |
| `scripts/mesurer_couts.py` | Le script derrière la commande. Python 3.10+, aucune dépendance. Lit `~/.claude/projects/<projet>/` et la table des prix `plugins/couts-session/donnees/tarifs.json` du dépôt. |
| `commands/avancement-run.md` | `/agent-cost-kit:avancement-run` : synthèse d'avancement d'un run autonome BMAD (taux global, fin estimée, météo, epics, stories). |
| `scripts/avancement_run.py` | Le script derrière la commande. Python 3.10+, aucune dépendance, lecture seule. Lit `sprint-status.yaml`, `run-autonome.md` et `git log`. |
| `scripts/controle_rapide.py` | Modèle de contrôle de fin de story (lint, format, typage), à adapter. |
| `modeles/run-autonome.md` | Modèle du fichier d'état d'un run autonome (périmètre, vagues, contrats partagés, journal), au format lu par `avancement-run`. |
| `scripts/file_prs.py` | Fusion d'une file de PR : contrôles présents, mergeable, relance unique des jobs en échec, PR suivante au lieu de s'arrêter, vérification de `MERGED` (`docs/file-prs.md`). |
| `docs/pieges-runs.md` | Pièges vus en run : tests instables sous charge, SQLite sur macOS, push refusé, `python` nu. |
| `docs/pieges-posix.md` | Pièges POSIX (venv, `realpath` de macOS, mmap, BLAS) et vérification sous WSL, lus par `dev-story` avant de pousser. |
| `modeles/REVIEW.md`, `skills/orienter`, `skills/audit-derive` | Voie légère : canevas `REVIEW.md` à copier à la racine d'un dépôt, skill d'aiguillage d'entrée (`/agent-cost-kit:orienter`) et skill d'audit de dérive doc ↔ code en lecture seule (`/agent-cost-kit:audit-derive`). |
| `skills/essai-outil`, `docs/experimental.md` | Expérimental : catalogue d'outils de la veille à essayer, et skill (invocation manuelle) qui guide l'essai : lecture avant installation, SkillSpector, installation au niveau projet, retour dans `mesures/essais/`. |
| `bancs/`, `skills/new-model` | Protocole, corpus et scripts pour re-tester le kit quand de nouveaux modèles sortent (`bancs/README.md`), et skill (invocation manuelle) qui vérifie les modèles publiés puis déroule l'évaluation après accord sur le devis. |

Le `model` et l'`effort` déclarés dans le frontmatter des agents s'appliquent bien aux agents de plugin. Vérifié : depuis une session Opus en `high`, `lookup` tourne en Haiku `low`.

### Les agents ne voient pas vos `CLAUDE.md` (0.37.0)

Les quatre agents du kit portent `omitClaudeMd: true` : ils ne reçoivent ni votre `CLAUDE.md` utilisateur, ni celui du projet, ni `CLAUDE.local.md` (8 à 12 k tokens de contexte fixe en moins par appel, coût −8,9 % sur `dev-story`, mesure T23). Ils lisent eux-mêmes le `CLAUDE.md` du projet (ou `AGENTS.md`) et les fichiers qu'il importe par `@chemin`, par l'outil Read. Une consigne globale qui doit s'appliquer aux sous-agents va donc dans le `CLAUDE.md` du projet ; sinon, copiez l'agent dans `.claude/agents/` du projet (ou `~/.claude/agents/`) sans la clé. Version minimale de Claude Code : 2.1.271 ; avant, la clé est ignorée et le comportement reste celui d'avant. La clé est sans effet quand l'agent tourne en session principale (`--agent`).
