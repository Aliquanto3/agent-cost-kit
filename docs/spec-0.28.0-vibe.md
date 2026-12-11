---
title: "agent-cost-kit 0.28.0 : prise en charge comportementale de Vibe (agents, efforts, installation, banc)"
status: proposée (plan validé le 2026-12-10 : cible Desktop + CLI ; banc léger d'abord ; run pilote auto-hébergé sur agent-cost-kit ; relue contre le dépôt le 2026-12-10, 13 corrections ; essais de la story 1 joués le 2026-12-10 en session Vibe Desktop ; renumérotée 0.28.0, la 0.27.0 étant laissée à la PR 61 ; revue passe 1 du 2026-12-10, SHA revu ff48c6b, CI verte : 2 Important corrigés ; passe 2 du 2026-12-10, SHA revu 153a946, CI verte : 1 Important corrigé ; vérifications de la story 2 jouées le 2026-12-10 sur le poste d'Anaël : installation sans avertissement, cinq spawns réels, miroir des agents et correctif default_timeout consignés ; vérification réelle de la story 3 jouée le 2026-12-10 : attribution par config_name, dédoublonnage du journal et recomptage du journal élagué, mesure par agent et par modèle cohérente avec les totaux de session sur le corpus réel, prix GLM 5.3 et 5.3 Flash relevés)
date: 2026-12-10
source: "Vibe : skill de référence vibe:vibe relu le 2026-12-10 (subagents TOML, thinking par [[models]], hooks.toml, plugins natifs Agent Plugins 1.0) ; catalogue modèles de la session (mistral-large-4-0, zai-glm-5-3, zai-glm-5-3-flash, deepseek-v4-1-flash-1017) ; demande d'Anaël du 2026-12-10 ; cadrage de session consigné"
---

# agent-cost-kit 0.28.0 : prise en charge comportementale de Vibe

La mesure Vibe existe depuis la 0.25.0 (`mesurer_couts.py --vibe`, prix DeepSeek/GLM, ImpactIA) ; ce qui manque est le cœur comportemental du kit : ses quatre agents, la grille modèle/effort par rôle, l'installation des réglages, et les skills de pilotage. Cette spec porte les deux, pour Vibe Desktop et le CLI, avec le même dépôt.

Surface : `vibe/` (nouveau plugin natif : `plugin.json`, `ai.mistral.vibe/agents/*.toml`, `ai.mistral.vibe/hooks.toml`, `skills/`), `scripts/installer_vibe.py` (nouveau), `skills/cost-kit-install/SKILL.md`, `scripts/mesurer_couts.py`, `plugins/couts-session/donnees/tarifs.json` (et `tarifs.ts` régénéré), `modeles/VIBE.global.md` (nouveau), `modeles/run-autonome.md`, `bancs/` (protocole Vibe), `docs/installation.md`, `docs/banc-vibe.md` (nouveau), `README.md`, `CHANGELOG.md`, `tests/`.

## Objectif

Faire tourner sur Vibe la chaîne complète du kit — `dev-story` → `second-avis` → `reviewer`, plus `lookup` — avec une grille modèle×effort calibrée par un banc léger, installée par une commande du kit, mesurée par les scripts existants, et pilotable en run autonome jusqu'aux fusions et à la release. Aucun agent Claude Code ne change.

## Ce que fournit Vibe (vérifié le 2026-12-10)

| Besoin du kit | Mécanisme Vibe |
|---|---|
| Sous-agents routés par rôle | TOML dans `~/.vibe/agents/NAME.toml` ou `ai.mistral.vibe/agents/` d'un plugin, `agent_type = "subagent"`, spawn par le modèle via `agents.spawn` avec `config_name` |
| Modèle par agent | `active_model` du fichier agent = alias d'une entrée `[[models]]` (jamais un nom de catalogue direct) |
| Effort par agent | `thinking` se règle sur l'entrée `[[models]]`, pas sur l'agent : un alias par couple modèle×effort |
| Consignes globales | `~/.vibe/AGENTS.md`, chargé à chaque session |
| Réglages utilisateur | `~/.vibe/config.toml` (TOML, avertissement sur toute clé inconnue au démarrage) |
| Hooks | `hooks.toml` : `pre_tool`, `post_agent` (avec `match` par `config_name` de subagent), `notification`, etc. |
| Commandes du kit | Pas de commandes custom en Desktop (que `/compact`, `/goal`) : les commandes deviennent des skills `user-invocable: true` |
| Packaging | Plugin natif Agent Plugins 1.0 : skills + agents + hooks ensemble ; un plugin au format Claude Code n'exporte que skills et MCP |

## Ce que Vibe n'a pas (écart à Claude Code)

- **Pas d'équivalent à `subagentPromptCacheTtl`** : le cache des sous-agents n'est pas réglable. Piste d'économie fermée côté Vibe ; le banc mesure s'il existe un comportement de cache observable dans les sessions.
- **Pas de réglage natif de profondeur d'imbrication** (`CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH=1`) : reste une règle de consigne dans `VIBE.global.md`.
- **Pas d'outil LSP** (pyright-lsp) : navigation par `grep`/`read_file` ; les agents Vibe n'héritent donc pas les consignes LSP.
- **`thinking_levels` dépend du modèle** : `mistral-large-4-0` prend `low/medium/high` ; `zai-glm-5-3` prend `low/high/max` ; `zai-glm-5-3-flash` prend `low/high/max` (pas de `medium`, `off` refusé à l'essai) ; `deepseek-v4-1-flash-1017` prend `off/low/high/max`. La grille ne peut pas copier les efforts Claude (Sonnet/Haiku `medium`).
- **Un alias inconnu rejette le fichier agent** (pas de repli silencieux sur le modèle de session) : l'installateur doit définir les alias avant tout spawn.

## Essais de la story 1 (joués le 2026-12-10, session Vibe Desktop)

Les quatre points de la revue ont été tranchés par des essais réels (sous-agents génériques, worktree jetable nettoyé ensuite, tentative de démarrage de session) ; la story les reprend dans son journal. Reste hors de ces essais : le comportement headless (`vibe -p`), vérifié au run pilote (story 7).

- **Spawn bloquant** : `agents.spawn` rend la main immédiatement ; le rapport n'arrive au parent qu'après un `wait` explicite (constaté sur deux sous-agents). La consigne « attends le rapport de chaque sous-agent » de `VIBE.global.md` est donc nécessaire, pas optionnelle (story 2).
- **Worktrees** : un sous-agent a écrit par `write_file` dans un worktree hors du dossier de session **sans approbation** (fichier créé, aucun blocage), avec la politique d'approbation de la session du jour ; le chemin se transmet par le prompt du spawn. Le repli « un seul dev à la fois, dans le dépôt » n'est pas nécessaire en interactif ; en headless, où aucune approbation ne peut être demandée, le run pilote vérifie le comportement et prévoit `--add-dir` sur les worktrees (story 7).
- **Noms d'outils** (constatés par un sous-agent réel, forme qualifiée `file_system.*`) : `Read` → `read_file`, `Edit` → `edit`, `Write` → `write_file`, `Bash`/`PowerShell` → `bash`, `Grep`/`Glob` → **aucun outil dédié** (recherche par le shell : `rg`/`grep` via `bash`), `LSP` → aucun. La table de la revue est corrigée d'après ces noms (`edit`, pas `search_replace` ; pas d'outil `grep`) ; `vibe/OUTILS.md`, les listes d'outils des TOML et le test de parité partent de là. Le corps des agents qui cite un outil Claude par son nom est réécrit avec le nom Vibe (divergence acceptée, listée).
- **Thinking `off`** : refusé sur `zai-glm-5-3-flash` (« Pick one of: low, high, max »), rejet explicite, aucune écriture silencieuse : l'installateur peut s'appuyer dessus. Offert par `deepseek-v4-1-flash-1017` (catalogue ; non retenté en démarrage, pour ne pas créer une session jetable). Candidate `lookup` du banc : glm-flash/low contre deepseek-flash/off (story 5).

## Vérifications de la story 2 (jouées le 2026-12-10, poste d'Anaël, Windows natif, Git Bash)

Installation réelle : aperçu puis `--appliquer` avec l'accord d'Anaël ; sauvegardes `.avant-cost-kit-20261210` de `config.toml` et `AGENTS.md` ; installation au format Claude Code du kit détectée (`~/.vibe/plugins/agent-cost-kit`, copie du 2026-11-24), retirée avec son accord, plugin natif copié ; second passage « Rien à faire » (idempotence) ; aucun avertissement de configuration au démarrage de Vibe (`vibe.log` silencieux sur les clés, le plugin et les agents ; le CLI `vibe` est absent du PATH du poste, la vérification `VIBE_STRICT_CONFIG` du test reste donc sautée, comme en CI).

Spawns réels (sessions neuves, `agents.spawn` par `config_name`) :

- **Les agents du plugin ne s'enregistrent pas au spawn dans la build Desktop du jour** : `subagent_type_not_found` pour les cinq, formes nue et préfixée (`agent-cost-kit:<nom>`), avant et après redémarrage du serveur d'app, alors que le plugin se charge (skill visible, instantané complet) et qu'un spawn générique fonctionne ; les agents de `~/.vibe/agents/` se résolvent eux à l'ouverture de session (sonde dédiée). Décision : `installer_vibe.py` miroite les cinq TOML dans `~/.vibe/agents/` (étape 3 bis de l'Architecture), le plugin reste la source de vérité.
- **`max_timeout_seconds` sans `default_timeout` rejette le fichier agent** (`subagent_type_rejected` : « Set both, or neither ») : le correctif de la passe 2 rendait `dev-story`, `dev-story-fort` et `reviewer` non spawnables. Corrigé dans la story : `default_timeout = 120.0` (défaut du shell, inchangé) posé à côté du plafond 600 s dans les trois TOML, test étendu aux deux clés.
- **Après correctif, les cinq agents se spawnent** (`dev-story`, `dev-story-fort`, `second-avis`, `reviewer`, `lookup`), aucun `subagent_type_rejected` ni `not_found`, chaque shell répond (`echo verification-ok`), aucun avertissement dans `vibe.log`. Un alias inconnu rejetant le fichier agent (aucun repli), chaque spawn réussi prouve que l'alias `active_model` est résolu et appliqué ; les journaux enfants ne consignent pas le modèle par tour (attribution : story 3) et les réponses de rôle sont des paraphrases libres (un enfant refuse de citer ses instructions) : elles ne servent pas de preuve.
- **Point reporté de la passe 2, tranché** : la session n'expose qu'un des deux shells (`bash` ici, pas `git_bash`) ; nommer la forme absente dans `enabled_tools` est silencieusement ignorée — les cinq agents démarrent et leur shell répond, sans avertissement. La forme absente est inerte, pas bloquante. La variante inverse (session POSIX n'exposant que `git_bash`) n'a pas pu être essayée sur ce poste (CI sans `vibe`) : à couvrir au run pilote (story 7) ou au banc (story 5) sur un poste Linux.

## Vérifications de la story 3 (jouées le 2026-12-10, poste d'Anaël, corpus réel des sessions de vérification de la story 2)

Mesure réelle (`mesurer_couts.py --vibe`, puis `bilan_tokens.py --vibe`) sur les sessions de vérification de la story 2 qui ont spawné par `config_name` : `01b057a4` (les cinq agents), `b2cb0fd1` (`second-avis`, `lookup`), `f3b6b4fb` (`dev-story`), 11 lignes d'agent au total (3 sessions principales, 8 sous-agents). Aucune compaction dans ces sessions (courtes) : la mesure est du chat complet.

- **Attribution et modèle effectif constatés** : le `config_name` du spawn vit dans le `runtime-state` du parent (`subagents.children[].agent_type` + `child_session_id`), jamais dans le dossier de l'enfant ; l'alias (`active_model` du TOML) se résout par le `[[models]]` de `~/.vibe/config.toml`. Modèles et efforts effectifs mesurés, conformes à la grille : `dev-story` et `dev-story-fort` sur mistral-large-4-0 (effort medium / high), `reviewer` sur mistral-large-4-0 (high), `second-avis` sur zai-glm-5-3-flash (high), `lookup` sur zai-glm-5-3-flash (low). Un spawn générique hérite du modèle de sa session ; le `config_name` « sonde-kit » d'une session d'essai, dont le fichier agent a disparu, est signalé sur stderr et ses tours restent non chiffrés (aucun repli) — le corpus entier se mesure sans échouer.
- **Cohérence avec les totaux de session** : pour les 11 agents, l'entrée (cache compris) et la sortie déclarée somment exactement au `tokenUsage` cumulé du `listing-summary` de chaque session (11/11 OK). Note de revue : cette égalité tient par construction dès qu'un appel « journal-élagué » comble l'écart (9 des 11 agents en portent un) ; elle prouve l'absence de surcompte du journal, pas l'exactitude du journal seul. Sur ces sessions, la part élaguée pèse la majorité des tokens (321 k sur 412 k pour `01b057a4`), « aucune compaction » ne voulant pas dire « journal complet ». Coût équivalent API total : 0,21 $ (0,185 $ pour les 3 sessions principales, 0,025 $ pour les 8 sous-agents), au tarif de `tarifs.json` ; l'offre Vibe du poste étant forfaitaire, ce coût est un équivalent API, pas une facture.
- **Constats structurels du journal unifié, corrigés dans `appels_vibe`** : (1) chaque complétion y est échoïée deux fois — `action_result` puis le `core_input` du tour suivant (même `action_id`, même usage) : avant la story 3, tout était compté en double ; dédoublonnage par `action_id`. (2) Les `action_result` ne portent aucune heure : l'heure vient du `determinism.time_unix_ms` du `core_input` qui suit. (3) Une session fermée ne garde que le dernier segment de son journal (les records antérieurs sont élagués à chaque génération) : la part perdue est recomptée en un appel « journal-élagué » depuis le total cumulé du `listing-summary` — entrée et écriture confondues (écriture sans surcoût chez Mistral), lecture du cache reprise, sortie déclarée seulement, le reasoning des tours perdus restant invisible (borne basse). Sans delta ni `listing-summary`, rien n'est inventé.
- **`bilan_tokens.py --vibe` inchangé** : il lit par `mesurer_couts.agents_vibe` et profite de l'attribution sans modification — le bilan du mois distingue zai-glm-5-3, zai-glm-5-3-flash et mistral-large-4-0, et passe l'alias inconnu en « non chiffré » signalé.
- **Prix** : `zai-glm-5-3` (1,40 / 0,14 / 4,40 $) et `zai-glm-5-3-flash` (0,15 / 0,03 / 0,50 $ par Mtok, entrée / lecture du cache / sortie) ajoutés à `tarifs.json` au prix public API relevé le 2026-12-10 (docs.mistral.ai, source et date dans la note) ; `tarifs.ts` régénéré ; le flash ne retombe plus sur la famille `glm` au tarif du 5.3 complet, et l'entrée `zai-glm-5-3-flash-vibe-free` (0 $) garde son identifiant propre (préfixe le plus long).

## Vérifications de la story 4 (jouées le 2026-12-11, poste d'Anaël, Vibe Desktop, Windows natif)

Installation mise à jour avec l'accord d'Anaël, en deux temps. D'abord un constat : les cinq alias `[[models]]` de `~/.vibe/config.toml` n'étaient plus entre les marqueurs du kit (Vibe réécrit le fichier et perd les commentaires), et l'installateur refusait d'écrire plutôt que de dupliquer un alias ; les deux lignes de marqueurs ont été reposées à la main, TOML identique avant/après (contrôle par `tomllib`), sauvegarde `config.toml.avant-cost-kit-20261211`. Ensuite aperçu puis `--appliquer` : 20 fichiers du plugin copiés plus `chemins.toml`, miroir des cinq agents et bloc de consignes déjà conformes, second passage « Rien à faire » (idempotence). `chemins.toml` garde le dépôt principal (`AGENT_COST_KIT_HOME` posé à l'invocation pour ne pas y inscrire le worktree du run).

- **CLI installé** (`uv tool install mistral-vibe`, `vibe` 3.2.3 dans `~/.local/bin`, sur le PATH) : `vibe config schema` sort à 0 sans message, y compris avec `VIBE_STRICT_CONFIG=1` — la vérification que `tests/test_installer_vibe.py` saute faute de CLI est donc jouée sur le poste (le test continue de sauter en CI).
- **Skills visibles et invoquées** : dans une session ouverte après l'installation, la liste des skills disponibles porte les huit du plugin (`audit-derive`, `avancement-run`, `cost-kit-install-vibe`, `file-prs`, `menage-run`, `mesurer-couts`, `orienter`, `relancer-run`, toutes `user-invocable`) et `agent-cost-kit:avancement-run` s'invoque (SKILL.md rendu, description lue, résolution du dépôt comprise). La barre `/` de Desktop n'est pas observable par un agent : la liste d'une session neuve est la preuve disponible, et elle vaut pour Desktop comme pour le CLI.
- **Résolveur des hooks `post_agent`** exécuté avec de vrais payloads (JSON sur stdin, `cwd` d'un dossier temporaire portant un `controle_rapide.py` témoin) : `reviewer` et `dev-story-fort` lancent le contrôle et renvoient sa sortie, `second-avis` et `lookup` ne produisent rien, code de sortie 0 dans tous les cas. Dossier de travail sans contrôle : une ligne qui renvoie à `cost-kit-install-vibe`, rc 0.
- **Non constaté, à voir au run pilote** : le déclenchement par le dispatcher de Vibe lui-même (une session fige l'instantané du plugin à son démarrage, donc la session qui a installé les hooks ne peut pas les jouer) et le chemin « contrôle trouvé » sur un vrai projet — `.claude/cost-kit/controle_rapide.py` n'existe pas dans ce dépôt, le chemin est prouvé sur un dossier temporaire.

## Vérifications de la story 6 (jouées le 2026-12-11, mêmes conditions)

- **Hook `notification`** : `vibe/hooks/notifier.py` exécuté sur de vrais payloads avec un `PLUGIN_DATA` temporaire. Un `approval_requested` écrit exactement une ligne JSONL (`ts` ISO 8601, `notification_type`, `agent_name`, message, cwd, session), un `turn_completed` n'écrit rien, code de sortie 0 et stdout vide dans les deux cas. La notification visuelle Windows et l'écriture dans le `PLUGIN_DATA` du plugin installé restent à constater en session réelle (même limite de l'instantané de plugin que pour la story 4).
- **Skills de run autonome** : `file-prs`, `relancer-run` et `menage-run` figurent dans la liste d'une session neuve, aux côtés des cinq autres (même vérification que la story 4).
- **Limite consignée** : `relancer-run` pilote encore des sessions `claude -p` ; l'équivalent `vibe -p` n'est pas adapté dans la 0.28.0, et sa skill le dit au lieu de le laisser croire.

## Vérifications de la story 7 (préparations et décisions du 2026-12-11)

- **Backlog du run pilote choisi par Anaël** : A `mesurer_couts.py --agent <nom>` (filtre un sous-agent, agrégat par story), B `bilan_tokens.py` (dédoublonnage multi-PC par identifiant de session), C `menage_run.py --liste` (rapport Markdown en lecture seule). D (`avancement_run.py --json` documenté) est écarté de ce run. Le run pilote lui-même n'est pas lancé ici : il se joue de nuit, en headless, après la revue d'Anaël.
- **Documentation du lot** : `docs/installation.md` (section « Mistral Vibe »), `README.md` (agents, skills, banc, synthèse anglaise), `bancs/README.md` (renvoi au banc Vibe), `CHANGELOG.md`. La version n'est touchée nulle part (`.claude-plugin/plugin.json` reste 0.27.0, `vibe/plugin.json` reste 0.28.0 comme depuis la story 1), aucun tag, aucune release ; l'entrée du CHANGELOG s'écrit « **0.28.0 — en préparation, non publiée** » pour que le test de cohérence de version reste vert jusqu'à la découpe.
- **Banc** : protocole, oracles et devis figés dans `docs/banc-vibe.md` (64 sessions, ≈ 16,20 $, plafond 28 $ accordé par Anaël) ; CLI installé et options du protocole confirmées (`vibe -p --help` : `--trust`, `--add-dir`, `--max-price`, `--max-turns`, `--output json`). **Aucun run joué** : le mode headless exige `MISTRAL_API_KEY`, absente du poste (Desktop s'authentifie par abonnement) — activation manuelle réservée à Anaël ; la section Résultats du protocole reste vide, marquée « indications, pas preuves ».

## Décisions

- **Un plugin natif dans le dépôt, `vibe/`** : le dépôt reste le plugin Claude Code (`.claude-plugin/plugin.json`) et devient en plus la racine d'un plugin Vibe natif. Un dossier séparé évite la détection « format étranger » : un plugin portant le marqueur Claude Code n'exporte ni agents ni hooks côté Vibe. Installation : copie de `vibe/` vers `~/.vibe/plugins/agent-cost-kit/` (une fois par machine) par `installer_vibe.py`. Les skills du plugin natif remplacent l'actuelle adaptation du format Claude Code, à retirer à l'installation (collision de noms sinon, signalée par l'installateur).
- **Alias de rôle, pas de noms de modèles dans les agents** : les quatre TOML pointent des alias stables — `cost-kit-dev`, `cost-kit-review`, `cost-kit-avis`, `cost-kit-lookup` — que l'installateur définit dans `[[models]]` de `config.toml`. Un cinquième alias `cost-kit-dev-fort` et un agent `dev-story-fort` (story 2) servent les stories transverses multi-couches ou à risque : monter l'effort de l'alias `cost-kit-dev` global changerait l'effort de tous les `dev-story` en cours en run parallèle (recommandation de la revue de la story 1). Le banc reclasse la grille en réécrivant les alias, sans toucher aux agents. Les entrées reprennent `name`, `provider`, `alias`, `thinking` du catalogue (prix : le catalogue fait foi, aucune entrée de prix locale).
- **Grille provisoire** (à caler par le banc léger, story 5) :

  | Rôle | Modèle | Effort | Alias |
  |---|---|---|---|
  | `dev-story` | mistral-large-4-0 | medium | `cost-kit-dev` |
  | `reviewer` | mistral-large-4-0 | high | `cost-kit-review` |
  | `second-avis` | zai-glm-5-3-flash | high (pas de medium sur ce modèle) | `cost-kit-avis` |
  | `lookup` | zai-glm-5-3-flash | low | `cost-kit-lookup` |

- **Instructions portées, pas réécrites** : chaque TOML reprend le corps de son `agents/*.md` correspondant (règles, plafonds de rapport), moins ce qui n'existe pas côté Vibe (`Skill` absent : déjà le cas, PowerShell/LSP retirés de la liste d'outils), avec les noms d'outils traduits par la table `vibe/OUTILS.md`. Un test de parité liste les divergences acceptées ; toute autre divergence échoue.
- **Consignes Vibe entre marqueurs** : `modeles/VIBE.global.md` (adapté de `modeles/CLAUDE.global.md` : les règles déjà portées à la main dans `~/.vibe/AGENTS.md` d'Anaël y retournent), écrit par l'installateur entre marqueurs, remplacé à chaque mise à jour du kit, sauvegardes `.avant-cost-kit-AAAAMMJJ` comme côté Claude Code. Les réglages natifs remplacent les règles portées : l'installateur pose `default_approval_policy = "accept-edits"` et `utility_models` pointés sur `zai-glm-5-3-flash` thinking `low` (alias `cost-kit-lookup` réutilisé ; titres de session et suggestions, sinon le modèle de session paie ces appels), seulement s'ils sont absents, et signale sans les écraser une valeur déjà posée et différente. La profondeur 1, l'attente du rapport de chaque sous-agent et l'interdiction des skills `bmad-build` restent en consigne.
- **Contrôle rapide : l'agent d'abord, le hook en filet** : comme côté Claude Code (`skills/cost-kit-install/SKILL.md`, étape 2), `dev-story` lance le contrôle rapide du projet avant son rapport ; sa consigne est portée telle quelle. En plus, `ai.mistral.vibe/hooks.toml` du plugin déclare deux hooks `post_agent`, `match = "dev-story"` et `match = "reviewer"` (le reviewer corrige du code lui aussi), qui lancent le contrôle du projet courant : `.claude/cost-kit/controle_rapide.py` s'il existe (même emplacement que côté Claude Code, une seule copie par projet pour les deux outils), sinon rien et un message d'une ligne qui renvoie à `cost-kit-install-vibe`. Le hook résout ce chemin depuis le dossier de travail de la session, jamais depuis le dossier du plugin. `second-avis` et `lookup`, en lecture seule, ne déclenchent rien.
- **Commandes en skills** : `mesurer-couts` et `avancement-run` deviennent des skills `user-invocable` du plugin natif (mêmes scripts Python, invoqués par `uv run python`). `file_prs`, `relancer-run` et `menage-run` suivent en story 6.
- **Banc léger d'abord, banc complet en ouverture** : la 0.28.0 livre un protocole court (story 5) et ses résultats, marqués « indications, pas preuves » ; un banc complet type T13 reste une ouverture, hors périmètre.

## Architecture

```
vibe/
├── plugin.json                  # Agent Plugins 1.0, name "agent-cost-kit", extension ai.mistral.vibe
├── skills/
│   ├── cost-kit-install-vibe/   # skill de la variante Vibe (machine puis projet) ; skills/cost-kit-install n'en garde qu'un renvoi d'une ligne
│   ├── mesurer-couts/           # user-invocable, appelle scripts/mesurer_couts.py
│   ├── avancement-run/           # user-invocable, appelle scripts/avancement_run.py
│   ├── orienter/                # porté de skills/orienter (lecture seule)
│   └── audit-derive/             # porté de skills/audit-derive
└── ai.mistral.vibe/
    ├── agents/
    │   ├── dev-story.toml       # active_model = "cost-kit-dev"
    │   ├── dev-story-fort.toml  # même corps que dev-story, active_model = "cost-kit-dev-fort" (stories transverses ou à risque)
    │   ├── second-avis.toml     # active_model = "cost-kit-avis", sans outil d'édition
    │   ├── reviewer.toml         # active_model = "cost-kit-review"
    │   └── lookup.toml           # active_model = "cost-kit-lookup", sans outil d'édition
    └── hooks.toml               # post_agent match "dev-story" et "reviewer" → .claude/cost-kit/controle_rapide.py du projet
```

Les skills du plugin natif trouvent les scripts du dépôt par un seul fichier, `~/.vibe/plugins/agent-cost-kit/chemins.toml` (clé `depot = "<chemin absolu du clone agent-cost-kit>"`), écrit par l'installateur à la copie du plugin (installation par machine, donc pas de `.env` de projet). Une variable d'environnement `AGENT_COST_KIT_HOME`, si elle est posée, l'emporte (utile en test et sur un poste à plusieurs clones). Fichier absent ou dépôt introuvable : la skill s'arrête avec un message qui renvoie à `installer_vibe.py`, jamais un chemin codé en dur ni un repli silencieux.

L'installateur `scripts/installer_vibe.py` (Python 3.11+, `tomllib` en lecture, aucune dépendance, aperçu par défaut, `--appliquer` pour écrire) :

1. définit les cinq alias `[[models]]` (les quatre de la grille courante plus `cost-kit-dev-fort`) dans `~/.vibe/config.toml`, entrées du kit écrites entre marqueurs de commentaires et reste du fichier préservé tel quel (jamais de réécriture entière : la bibliothèque standard n'écrit pas de TOML), sauvegarde ; pose `default_approval_policy` et `utility_models` s'ils sont absents (voir Décisions) ;
2. écrit le bloc `VIBE.global.md` entre marqueurs dans `~/.vibe/AGENTS.md`, sauvegarde ;
3. copie `vibe/` vers `~/.vibe/plugins/agent-cost-kit/`, en écrasant une version antérieure du plugin natif, et y écrit `chemins.toml` ;
3 bis. miroite les cinq TOML d'agents dans `~/.vibe/agents/` (sauvegardés, idempotents) : la build Vibe Desktop du 2026-12-10 n'enregistre pas les agents de plugin au spawn (voir « Vérifications de la story 2 ») ; à retirer quand une version de Vibe corrige ;
4. signale l'installation au format Claude Code du kit si présente (collision de skills), sans la supprimer seul : proposition affichée ;
5. signale sans les modifier les réglages contraires (modèle par défaut hors grille, `bypass_tool_permissions`, `default_approval_policy` ou `utility_models` déjà posés à une autre valeur) ;
6. vérifie : `config.toml` sans avertissement au démarrage (`vibe config schema`, `VIBE_STRICT_CONFIG=1` en test), alias connus, dossier plugin visible.

## Mesure (story 3)

`mesurer_couts.py --vibe` lit déjà les sessions. À vérifier sur des sessions réelles avec sous-agents du plugin : l'attribution des tours à chaque agent (le `config_name` du spawn, ou son équivalent dans le journal de session), le modèle effectif (l'alias, pas le modèle de session), cache et reasoning tokens par agent. Toute agrégation parent/enfants déjà écrite pour Vibe est reprise telle quelle ; ce qui manque est ajouté. Les alias `cost-kit-*` sont résolus en nom de modèle (par le `[[models]]` de `config.toml`) pour la table des prix ; un alias inconnu est signalé, jamais replié silencieusement.

**Prix : `tarifs.json` est la table de la mesure.** « Le catalogue fait foi » vaut pour `config.toml` (aucun prix dans les entrées `[[models]]`), pas pour la mesure, qui calcule sur `plugins/couts-session/donnees/tarifs.json`. Or ce fichier n'a pas d'entrée `zai-glm-5-3` ni `zai-glm-5-3-flash` : seule `zai-glm-5-3-flash-vibe-free` (0 $) existe, qui ne correspond pas à l'identifiant `zai-glm-5-3-flash` (préfixe le plus long), et le flash tombe sur la famille `glm` au prix du GLM 5.3 complet (1,40 $ / 4,40 $). La story 3 ajoute les deux entrées au prix public relevé à date (source et date dans la `note`), régénère `tarifs.ts`, et le banc compare le **coût équivalent API** ; la gratuité éventuelle dans l'offre Vibe est notée à part, pas mêlée au critère de coût. Test : `zai-glm-5-3-flash` ne retombe plus sur la famille.

`bilan_tokens.py` n'est pas modifié : il lit les sessions par `mesurer_couts.agents_vibe` et profite de l'attribution par agent sans changement ; un test de non-régression du bilan Vibe le vérifie.

## Découpage

### Story 1 — Plugin natif : arborescence et quatre agents

Les essais sont joués (section « Essais de la story 1 ») ; la story les reprend dans son journal. Puis `vibe/plugin.json`, `vibe/OUTILS.md` (table constatée), les quatre TOML, tests de parité et de plafonds. Terminé quand `tests/test_vibe_plugin.py` passe. Le spawn réel sur alias se vérifie en story 2 (les alias n'existent qu'après l'installateur), la confirmation par la mesure en story 3.

### Story 2 — Installateur et consignes

`scripts/installer_vibe.py`, `modeles/VIBE.global.md`, skill `vibe/skills/cost-kit-install-vibe` (copie du contrôle rapide dans `.claude/cost-kit/` comme côté Claude Code ; `skills/cost-kit-install` n'y renvoie que d'une ligne). Terminé quand l'installation sur le poste d'Anaël (aperçu → `--appliquer`) aboutit sans avertissement de configuration au démarrage, avec sauvegardes, que le bloc de consignes remplace le portage manuel actuel, et qu'un spawn réel depuis une session Vibe (Desktop et CLI) fait tourner chaque agent sur son alias.

### Story 3 — Mesure de bout en bout

Attribution des sous-agents Vibe dans `mesurer_couts.py` (aujourd'hui un seul modèle par session, lu dans `meta.json`), entrées `zai-glm-5-3` et `zai-glm-5-3-flash` dans `tarifs.json`, non-régression de `bilan_tokens.py`. À faire avant le banc (story 5). Terminé quand une story jouée par la chaîne complète donne un coût par agent et par modèle cohérent (chat, hors compaction, cohérent avec les totaux de session), modèle et effort effectifs de chaque agent compris.

### Story 4 — Skills de pilotage et contrôle rapide

Skills `user-invocable` (`mesurer-couts`, `avancement-run`, `orienter`, `audit-derive`), hooks `post_agent` sur `dev-story` et `reviewer`, résolution des chemins par `chemins.toml`. Terminé quand chaque skill s'invoque en Desktop (barre `/`) et en CLI, et que le contrôle rapide du projet s'exécute à la fin des tours de `dev-story` et du reviewer, jamais de `second-avis` ni de `lookup`.

### Story 5 — Banc léger de calibration

Protocole dans `docs/banc-vibe.md`, dérivé de `bancs/README.md` et de `skills/new-model` : 3 à 4 stories du corpus `bancs/corpus.json`, une passe de chaîne complète par candidate et par rôle, en CLI headless (`vibe -p --trust`, oracles et critères fixés avant les runs). Candidates : `dev-story` sur large-4-0/medium contre glm-5-3/high ; `reviewer` sur large-4-0/high contre glm-5-3/max ; `second-avis` sur glm-5-3-flash/high contre deepseek-v4-1-flash/high ; `lookup` sur glm-5-3-flash/low contre deepseek-v4-1-flash/off. Coût comparé : équivalent API, par `tarifs.json` complété en story 3. Critères : réussite aux oracles, constats Important du reviewer par story, reprises, coût par story (`mesurer-couts`). Sortie : grille validée ou ajustée dans `docs/banc-vibe.md` et le README, marquée « indications, pas preuves » (3-4 stories, un seul auteur de corpus, pas d'IC). Sondes annexes : cache des sous-agents observable, coût des titres/suggestions (`utility_models` posé ou non), effet d'`agent_max_output_tokens`.

### Story 6 — Skills de run autonome

`file_prs`, `relancer-run`, `menage-run` en skills `user-invocable` du plugin natif (mêmes scripts), `modeles/run-autonome.md` relu pour Vibe (état dans `_bmad-output/implementation-artifacts/run-autonome.md`, notification d'Anaël par le hook `notification` du plugin, attente du rapport de chaque sous-agent, worktrees selon l'essai de la story 1). Terminé quand chaque skill s'invoque en Desktop et en CLI et qu'une notification de test parvient à Anaël.

### Story 7 — Run autonome pilote, docs, version

Un run autonome de nuit sur le dépôt du kit, sur un backlog de 3 à 5 petites stories Python du kit (scripts et tests, vérifiables par la CI), choisi par Anaël avant le lancement. Pas de mod d'interface Claude Code (non testable depuis Vibe) ni de story de documentation (la doc de la version est écrite ensuite, hors run, pour ne pas mêler les deux). Puis documentation (`docs/installation.md` section Vibe, README, CHANGELOG), version, tag annoté et release GitHub avec notes (CI verte du commit tagué vérifiée par `gh run watch --interval 60`). Terminé quand le run est allé au bout de son backlog ou s'est arrêté seul sur une décision réservée, journal et avancement tenus par les scripts du kit, et que la release est publiée.

## Tests

- `tests/test_vibe_plugin.py` (nouveau) : `plugin.json` conforme (nom, version, extension `ai.mistral.vibe`) ; chaque TOML parse (`tomllib`), `agent_type = "subagent"`, `description` non vide, instructions ≤ 65 536 caractères ; `second-avis` et `lookup` sans outil d'édition (`edit`, `write_file` absents ; lecture seule par consigne, comme l'outil `Bash` côté Claude Code : l'outil shell peut écrire et un fichier d'agent ne peut pas l'interdire) ; `active_model` parmi les alias de rôle ; parité des instructions avec `agents/*.md` (divergences acceptées listées dans le test) ; plafonds de lignes du corps.
- `tests/test_installer_vibe.py` (nouveau) : aperçu sans écriture ; `--appliquer` sur un `VIBE_HOME` temporaire : alias fusionnés sans toucher aux autres clés, `default_approval_policy` et `utility_models` posés seulement s'ils sont absents, `chemins.toml` écrit, marqueurs du bloc consignes (remplacement d'un bloc existant, contenu personnel hors marqueurs conservé), sauvegardes datées, détection de l'installation au format Claude Code, avertissements sur les réglages contraires ; idempotence (second passage : rien à faire). La vérification par `vibe config schema` et `VIBE_STRICT_CONFIG=1` est sautée (`pytest.skip`, motif affiché) quand `vibe` n'est pas sur le PATH, comme sur les runners de CI : elle se joue sur le poste d'Anaël en fin de story 2.
- Hooks : test du résolveur de `hooks.toml` (contrôle trouvé dans `.claude/cost-kit/` du dossier de travail, absence signalée en une ligne, aucun déclenchement pour `second-avis` et `lookup`).
- `tests/test_mesurer_vibe.py` couvre aussi les prix : `zai-glm-5-3-flash` a son entrée et ne retombe pas sur la famille `glm`.
- `tests/test_mesurer_vibe.py` (étendu) : attribution des tours de sous-agents par `config_name`, résolution des alias de rôle en modèle de la table des prix, signal d'alias inconnu.
- Banc léger : oracles et critères consignés dans `docs/banc-vibe.md` **avant** les runs ; résultats bruts dans `mesures/` ; aucun test automatisé du banc lui-même (coût), mais un test vérifie que `docs/banc-vibe.md` déclare des résultats marqués « indications, pas preuves ».

## Risques et limites

- **Vibe évolue vite** : la surface (TOML des agents, hooks, plugin) est vérifiée sur la version du jour ; un changement cassant se verra au spawn (`subagent_type_rejected`) ou aux avertissements de démarrage, et l'installateur le signale. La skill `new-model` du kit s'étend à « nouvelle version de Vibe ».
- **Grille calée sur 4 modèles du catalogue** : un modèle ajouté ou retiré du catalogue invalide des alias ; l'installateur refuse d'écrire un alias dont le modèle est absent plutôt que de replier silencieusement.
- **Banc léger** : 3-4 stories, un seul auteur de corpus, pas d'intervalle de confiance ; la grille qui en sort guide, elle ne prouve pas.
- **Efforts non transposables** : pas de `medium` sur les modèles flash ; l'équivalent Haiku/low du `lookup` dépend du banc.
- **Cache des sous-agents non réglable** : l'économie mesurée côté Claude Code (TTL) n'a pas d'équivalent ; rien à régler, mais rien à promettre non plus.
- **Numéro de version** : tranché le 2026-12-10 : la 0.27.0 reste à la PR 61 (mod `suivi-run`, branche `feat/0.27.0-suivi-run`) et ce lot cible **0.28.0** ; la spec est déjà renumérotée.
- **Coûts du banc et du run pilote** : ordre de grandeur quelques dizaines de dollars, décidé par Anaël avant lancement (devis par la skill `new-model` comme aujourd'hui).

## Hors périmètre

- Banc complet type T13 (plusieurs dizaines de stories, IC) : ouverture après le banc léger.
- Portage des hooks `pilotage-projets` (sync multi-PC) : non portables, hors périmètre confirmé.
- Instrumentation LSP côté Vibe : pas d'outil LSP ; rien à porter.
- `bilan-tokens` (bilan mensuel HTML) : déjà compatible Vibe depuis la 0.25.0, code inchangé ici (seul un test de non-régression est ajouté, story 3).
- Adaptation des autres surfaces (Codex, Antigravity, OpenCode) : déjà couvertes par les versions précédentes.

## Revue

### Passe 1 (2026-12-10, SHA revu ff48c6b, CI verte)

Relecture Claude Code (Opus 5.5) avec second avis, vérifiée contre la skill de référence Vibe, publiée en commentaire de la PR #62.

- Important, high, reviewer 1 : nom de l'outil shell selon la variante de Vibe — `bash` par défaut, `git_bash` sous Windows natif avec outils shell gérés, qui lit `[tools.git_bash]` et jamais `[tools.bash]` : `dev-story` et `reviewer` auraient perdu le shell (ni tests ni commit) et le délai de 600 s n'aurait eu aucun effet. Corrigé : `bash` et `git_bash` dans les `enabled_tools` des quatre agents, `max_timeout_seconds` posé pour les deux tables du reviewer, `OUTILS.md` et tests ajustés.
- Important, medium, reviewer 2 : « lecture seule » surpromise pour `second-avis` et `lookup` — l'outil shell peut écrire et un fichier d'agent ne peut poser ni allowlist ni denylist. Corrigé : reformulé « sans outil d'édition, lecture seule par consigne comme l'outil `Bash` côté Claude Code » (spec, `OUTILS.md`), test renommé `test_sans_outil_edition`.
- Nit, low, reviewer : `set(enabled_tools) <= {...}` passait avec une liste vide. Corrigé : liste exacte par agent (`OUTILS_AGENTS`).
- Nit, low, reviewer : les descriptions de `dev-story` et `reviewer` référençaient `docs/banc-vibe.md`, qui n'existe qu'en story 5. Corrigé : référence retirée.
- Nit, low, reviewer : branche en retard de 9 commits sur `master` (0.27.0 fusionnée). Reporté au moment de la fusion : l'arbre de travail du poste porte des changements non commités d'autres sessions ; rebase juste avant la fusion, CI rejouée sur la base réelle.
- Report (story 2) : installer en Python 3.11+ (`tomllib` est 3.11) et écriture de `config.toml` par blocs entre marqueurs plutôt que par réécriture du fichier — consigné dans la spec (Architecture).
- Report (story 2) : alias `cost-kit-dev-fort` et agent `dev-story-fort` pour monter l'effort d'un dev sans toucher aux `dev-story` en cours en run parallèle — consigné dans la spec (Décisions).
- Report (story 5) : niveaux de thinking de `zai-glm-5-3` relevés (`low/high/max`) — consigné dans la spec (« Ce que Vibe n'a pas »).
- Écarté : consigne d'attente du spawn livrée en story 2 seulement — ces agents ne lancent pas de sous-agents, sans effet.
- Écarté : worktree protégé par consigne seulement — accepté par la spec, comme côté Claude Code.

Décision : les deux constats Important sont corrigés ; une passe de revue sur le correctif reste à jouer.

### Passe 2 (2026-12-10, SHA revu 153a946, CI verte)

Relecture Claude Code (Opus 5.5) du delta `ff48c6b..153a946`, avec second avis (Haiku).

- Important, medium, second avis 1 : `dev-story.toml` sans `max_timeout_seconds`, alors que `dev-story` lance la suite complète et attend la CI (`gh run watch --interval 60`) : plafond par défaut de Vibe, commande longue coupée. Constat nouveau (le 600 s de passe 1 ne visait que le reviewer, seul à le porter). Corrigé : tables `[tools.bash]` et `[tools.git_bash]` à 600 s dans `dev-story.toml`, `test_agent_structure` les contrôle pour `dev-story` et `reviewer`.
- Nit, low, second avis 2 : la ligne « Corrigé » du constat high de passe 1 ne cite que le reviewer pour le délai. Traité par la ligne précédente (dev-story désormais couvert) ; passe 1 laissée telle quelle.
- Report (story 2), second avis 3 : tolérance de Vibe à un nom d'outil absent de la session (`git_bash` hors Windows natif, `bash` sous Windows natif à outils gérés), ni vérifiable ici (pas de `vibe` sur le poste de revue ni en CI). À vérifier au spawn réel de la story 2, sur les deux variantes si possible : l'agent démarre sans `subagent_type_rejected` ni avertissement, et son shell répond.
- Vérifié sans défaut : `bash` et `git_bash` dans les quatre `enabled_tools` ; `second-avis` et `lookup` sans `edit`/`write_file` ; `OUTILS_AGENTS` exact ; référence à `docs/banc-vibe.md` retirée ; TOML valides (`tomllib`).
- Écart local attendu, pas un constat : `test_parite_corps[lookup]` échoue sur le poste à cause d'une modification non commitée de `agents/lookup.md` par une autre session ; la parité vaut sur l'état commité (CI).

Décision : constat Important corrigé dans la passe ; correctif mécanique et couvert par le test, pas de passe 3 nécessaire sauf CI rouge.

### Story 2, passe 1 (2026-12-10, SHA revu 2328d15, CI verte)

Relecture Claude Code (Opus 5.5) de la PR #63 (écrite par Mistral Vibe), base à jour de `master`, avec second avis (Haiku).

- Important, medium, second avis 1 : le portage manuel était coupé au prochain « ## » seulement ; un « # Mes notes perso » qui le suivait était supprimé sans avertissement (reproduit), contre « contenu personnel hors marqueurs conservé ». Corrigé : `span_portage` s'arrête au prochain titre de niveau 1 ou 2 ou au prochain marqueur du kit (le bloc du kit n'est jamais emporté) ; tests `test_portage_suivi_d_un_titre_de_niveau_un`, `test_portage_ne_mange_pas_le_bloc_du_kit`.
- Nit, low, second avis 2 : une seconde application le même jour écrasait la sauvegarde `.avant-cost-kit-AAAAMMJJ` (perte de l'état d'origine). Corrigé : `sauvegarder()` prend `-2`, `-3`… si la sauvegarde du jour existe, pour `config.toml`, `AGENTS.md` et le miroir d'agents ; test `test_seconde_application_le_meme_jour_garde_la_premiere_sauvegarde`.
- Nit, low, second avis 4 : `test_appliquer` dépendait de `AGENT_COST_KIT_HOME` du poste. Corrigé : fixture autouse qui retire `AGENT_COST_KIT_HOME` et `VIBE_HOME`, plus `test_variables_vibe_home_et_depot` qui couvre les deux variables.
- Nit, low, second avis 5 et 6 : une ligne `[1, 2],` d'un tableau multiligne était prise pour un en-tête (clé insérée dans le tableau, refus « config composé invalide », reproduit) ; `[utility_models]  # note` n'était pas reconnu (message « table inline » trompeur). Corrigé : en-têtes reconnus par expression (`ENTETE_TABLE`, `est_entete`), commentaire final permis ; test `test_tableau_multiligne_et_entete_commente`.
- Nit, low, second avis 3 : `rmtree` de `~/.vibe/plugins/agent-cost-kit` sans sauvegarde. Écarté : dossier propre au kit (n'est remplacé que s'il porte `plugin.json` sans marqueur Claude Code), régénéré depuis le dépôt ; une copie de sauvegarde à côté, avec son `plugin.json`, risquerait d'être chargée par Vibe comme second plugin.
- Nit, low, second avis 7 : fins de ligne CRLF converties selon l'OS à l'écriture. Écarté : contenu conservé, TOML et Markdown acceptent les deux, la sauvegarde garde l'original ; préserver les fins de ligne mélangerait les deux dans le bloc inséré.
- Nit, low, second avis 8 : tests manquants. Traité par les tests ci-dessus ; marqueurs orphelins ou dupliqués déjà refusés par le code (`ValueError`), non retestés.
- Écarté, second avis 9 : `test_config_chargee_par_vibe` sauté partout (pas de `vibe` en CI ni sur le poste) ; déjà consigné dans « Vérifications de la story 2 », vérification au démarrage réel faite.
- Pre-existing, low, reviewer : `ruff` (règles du dépôt) relève SIM102, F541 et PLW1510 dans le code de la story hors correctifs ; la CI ne lance pas ruff. Non corrigé.

Décision : le constat Important est corrigé dans la passe, avec tests de régression qui échouent sur l'ancien code ; correctifs locaux et couverts, pas de passe 2 nécessaire sauf CI rouge.

### Story 3, passe 1 (2026-12-10, SHA revu fa5e4f3, CI verte)

Relecture Claude Code (Opus 5.5) de la PR #64 (écrite par Mistral Vibe), base à jour de `master` (07b8296), avec second avis (Haiku). Mesure rejouée sur les 24 sessions Vibe du poste.

- Important, medium, reviewer : l'appel « journal-élagué » (cumul des tours perdus) comptait comme une requête dans `premier_ctx` et `pic_ctx` d'`agents.csv` et du tableau : pic de 321 k pour `01b057a4` (contexte réel 31 k), de 24 M pour `3b5cbdbe`. Corrigé : marqueur `elague` sur cet appel, exclu des métriques de contexte (0 si la session n'a que lui) ; test `test_journal_elague_hors_contexte_de_pic`. Le prix n'était pas touché (aucun `long_contexte` sur les modèles Mistral).
- Important, medium, reviewer : un `config_name` ou alias inconnu dont l'étiquette contient un nom de famille (« relecteur-opus », « mon-glm ») était chiffré au tarif de la famille, puisque `couts` ne faisait que lever le mode strict : repli silencieux, contre la promesse. Corrigé : un appel `vibe-alias-inconnu` n'est jamais chiffré et se regroupe sous son étiquette ; test `test_alias_inconnu_au_nom_de_famille_jamais_chiffre`.
- Nit, low, second avis 3 : un journal verrouillé (session ouverte sous Windows) faisait échouer toute la mesure. Corrigé : signalé sur stderr et sauté, le recomptage depuis le `listing-summary` couvre la part non lue ; test `test_journal_illisible_signale_sans_faire_echouer`.
- Nit, low, reviewer : la « cohérence 11/11 » des vérifications tenait par construction (note ajoutée à la section des vérifications).
- Rejeté, second avis 1 : `fam` du flash = `glm`. La famille sert d'étiquette de regroupement (comme `opus` pour Opus 4.5 et 5.5) ; prix et impact se calculent par identifiant complet (`prix`, `impact_appels` par `modele`), le bilan regroupe par identifiant. La spec ne vise que le tarif.
- Rejeté, second avis 2 : heure de repli d'un `action_result` sans `core_input`. Le cas réel est la dernière action du journal, pour laquelle la dernière heure vue est la plus proche ; sans effet sur le coût (écriture sans surcoût chez Mistral).
- Report (story 5 ou run pilote), second avis 4 : le `tokenUsage` d'une session parente inclut-il celui de ses enfants ? Indécidable sur ce corpus (contextes compatibles avec les deux lectures). Vérification : une session parente brève qui spawne un enfant long (≥ 100 k tokens) ; si l'appel « journal-élagué » du parent dépasse ses propres tours, retrancher la somme des enfants.
- Nit, low, second avis 4 : `thinking` non cité ou chaîne à apostrophes dans `[[models]]` → alias inconnu signalé (jamais un mauvais prix) ; l'installateur écrit toujours des guillemets. Non corrigé.
- Nit, low, reviewer : l'appel « journal-élagué » est daté du début de session (un bilan mensuel met la part perdue au mois de création) et prend le modèle courant de la session (un changement de modèle en cours de session le prix au dernier). Bornes acceptées, non corrigé.
- Nit, low, reviewer : `spawnDepth` vaut 1 pour tout sous-agent, petits-enfants compris. Non corrigé.
- Vérifié sans défaut : `tarifs.ts` régénéré identique ; dédoublonnage par `action_id` ; heure par `time_unix_ms` ; résolution `config_name` → `active_model` → `[[models]]` sur le poste (cinq agents au bon modèle, `sonde-kit` signalé) ; `bilan_tokens.py` inchangé, tests du bilan verts.
- Pre-existing, low : `ruff` relève FURB162, TRY004 et ISC004 dans `mesurer_couts.py` hors du diff.

Décision : deux constats Important corrigés dans la passe, avec tests qui échouent sur l'ancien code ; correctifs locaux, pas de passe 2 nécessaire sauf CI rouge.

### Story 3, passe 2 (2026-12-10, SHA revu 24b0416, CI verte)

Relecture Claude Code (Opus 5.5) du correctif `fa5e4f3..24b0416`, base à jour de `master` (07b8296), consommateurs suivis jusqu'à `bilan_tokens.py` et `bilan_detail.py`.

- Important, medium, reviewer : le correctif 2 ne tenait que dans `couts`. Les autres consommateurs chiffrent par identifiant : `bilan_tokens.par_modele` voyait `prix("relecteur-opus-glm")` connu par la famille, d'où un coût de 0 $ (et non `null`) absent de « prix inconnu », et `impact_appels`, `bilan_detail.impact_modeles` estimaient l'impact avec les paramètres de la famille (reproduit). Corrigé à la source : les tours d'un alias non résolu prennent l'identifiant `alias-inconnu:<étiquette>` (`ALIAS_INCONNU`), que `famille()` ne rattache à rien, donc ni tarif, ni paramètres, ni TTFT par repli ; test `test_alias_inconnu_ni_prix_ni_impact_dans_le_bilan` (échoue sur l'ancien code), `test_alias_inconnu_signale_non_chiffre` réaligné sur le nouvel identifiant.
- Nit, low, reviewer : l'appel « journal-élagué » reste une requête pour `couts` (seuil `long_contexte`, précédent de la pause et du contexte). Sans effet aujourd'hui (aucun `long_contexte` ni surcoût d'écriture chez Mistral) ; à reprendre si un modèle Vibe en reçoit un. Non corrigé.
- Nit, low, reviewer : `test_journal_illisible_signale_sans_faire_echouer` ne joue que le cas sans `listing-summary` ; le recomptage de la part non lue n'est pas testé (il réutilise le chemin du journal élagué, couvert). Non corrigé.
- Vérifié sans défaut : `elague` exclu de `premier_ctx` et `pic_ctx` dans le seul calcul de contexte des appels Claude Code/Vibe (`main`) ; Antigravity et Codex ont leur propre calcul, inchangé ; regroupement d'impact par `fam` sous l'étiquette ; journal sauté sans double comptage (le recomptage part de ce qui a été lu). Tests mesurer et bilan : 303 verts.

Décision : constat Important corrigé dans la passe, avec test ; correctif local, pas de passe 3 nécessaire sauf CI rouge.

### Story 3, passe 3 (2026-12-11, SHA revu ba1143e, CI verte)

Relecture Claude Code (Opus 5.5) du correctif `24b0416..ba1143e`, base à jour de `master` (07b8296).

- Vérifié sans défaut : `famille("alias-inconnu:…")` vaut `None`, et aucune clé de `prix.modeles`, `PARAMETRES` ni `TTFT` n'est préfixe de `alias-inconnu:` ; donc `prix(strict=False)`, `parametres`, `ttft`, `impact`, `impact_appels`, `bilan_detail.impact_modeles`, `bilan_tokens.par_modele`, `table_prix` et `couverture_modeles` le traitent comme inconnu. `prix` strict sort en erreur, mais `couts` l'évite par la source `vibe-alias-inconnu`, et `reco_modele_ancien` ne l'appelle pas (`version_modele` est ancré sur `claude-`). `bilan_detail` (part Opus) ne le compte plus comme Opus. Le garde ne joue que sur le préfixe : Claude Code, Antigravity et Codex sont inchangés (sondés : opus, mistral, glm).
- Vérifié sans défaut : affichage. `agents.csv`, `arbres.csv` et les tableaux gardent l'étiquette nue (`fam`) ; seuls les messages « non chiffré » et « non estimé » montrent l'identifiant préfixé, ce qui reste lisible. Le seul découpage sur « : » (`derapages`) porte sur `type`, pas sur le modèle. Bout en bout via `main` : sortie correcte.
- Vérifié : les deux tests `alias_inconnu` échouent sur `24b0416` et passent sur `ba1143e`. L'étiquette `relecteur-opus-glm` contient bien deux familles, donc le test vise le repli qu'il nomme.
- Nit, low, reviewer : dans `resume.md`, la table « Part du GWP » liste l'alias non résolu à « 0 %, 0.0-0.0 gCO2e » au lieu de l'exclure. Le chiffre est juste et l'appel figure dans « Impact non estimé ». Non corrigé.

Tests : vibe, antigravity, codex, bilan_tokens, bilan_detail, bilan_opencode, derapage, impact, impact_opencode, mesure_codex et mesure_opencode, soit 365 verts.

Décision : aucun constat Important ; correctif de la passe 2 complet, PR prête à fusionner.

### Story 4 — passe 1 (2026-12-11, SHA revu ccc1fe0, CI en attente)

Relecture du diff `3b49661..ccc1fe0` (skills user-invocable, hooks post_agent, résolveur `vibe/hooks/controle_rapide.py`), avec la liste du second avis triée. Branche non poussée : pas de CI de branche à ce stade, l'orchestrateur pousse après la revue.

- Important, high, second avis : `vibe/hooks/controle_rapide.py` ne reconfigure pas stdout en UTF-8 (contrairement à `scripts/controle_rapide.py` et `mesurer_couts.py`) : sous Windows (console cp1252), un caractère hors cp1252 dans la sortie du contrôle levait `UnicodeEncodeError` → traceback et code de sortie 1, rompant le contrat « code de sortie 0 toujours ». Reproduit sur ccc1fe0 (`PYTHONIOENCODING=cp1252`, rc=1, traceback). Corrigé : `reconfigure(encoding="utf-8")` de stdout dans `main` (helper `_utf8`, même motif que `scripts/controle_rapide.py`) ; test `test_sortie_hors_cp1252_renvoyee_sans_traceback_ni_echec` (rc=1 sur l'ancien code).
- Important, medium, second avis : stdin non reconfiguré — un événement UTF-8 brut avec un `cwd` non-ASCII était lu en cp1252, le chemin déformé et le contrôle introuvable alors qu'il existe. Reproduit sur ccc1fe0 (témoin absent, message « signaler »). Corrigé : `reconfigure(encoding="utf-8")` de stdin dans le bloc `__main__` avant la lecture ; test `test_stdin_utf8_cwd_non_ascii` (pas de témoin sur l'ancien code).
- Nit, low, second avis : `hooks.toml` exige `uv` sans repli alors que le résolveur prévoit un repli `sys.executable`. Écarté : cohérent avec le reste du kit (skills et consignes exigent `uv`) ; le repli du résolveur vaut pour l'exécution du contrôle du projet, pas pour le lancement du hook.
- Nit, low, second avis : `_match` de `tests/test_vibe_hooks.py` redéfinit la sémantique du match (`re.search`) au lieu du match de Vibe. Écarté : helper de test seulement ; les `config_name` réels (dev-story, reviewer, second-avis, lookup, formes préfixées) sont couverts dans les deux sens, aucun défaut produit.
- Nit, low, second avis : l'étape 0 des skills dit « chemins.toml à la racine de ce plugin » sans nommer le dossier `~/.vibe/plugins/agent-cost-kit/` qu'une skill doit chercher. Corrigé : le dossier est nommé dans l'étape 0 des quatre skills qui citent un chemin du kit (avancement-run, cost-kit-install-vibe, mesurer-couts, orienter).
- Vérifié sans défaut (revue et second avis) : drapeaux CLI des skills conformes aux scripts (`--vibe` ; `--json/--detail/--stories/--maintenant`) ; match des hooks (dev-story(-fort) et reviewer attrapons, second-avis/lookup/main non) ; `timeout` 90 > délai du contrôle 60 ; commande `$PLUGIN_ROOT/hooks/controle_rapide.py` résolue vers le résolveur ; copie du plugin transporte `hooks/` et les cinq skills octet pour octet ; aucun chemin absolu codé en dur ni `${CLAUDE_PLUGIN_ROOT}` dans les skills ; pas d'injection de commande ; tests portables (la console cp1252 est simulée par `PYTHONIOENCODING`, rejouable en CI Linux).

Décision : les deux constats Important (encodage UTF-8 de stdin/stdout du résolveur) sont corrigés dans la passe, avec deux tests de régression qui échouent sur ccc1fe0 ; correctifs locaux, CI de branche à jouer au push.

### Story 4 — passe 2 (2026-12-11, SHA revu 952daaa, CI verte)

Relecture ciblée du correctif `ccc1fe0..952daaa` (reconfigure UTF-8 de stdin/stdout du résolveur, dossier du plugin nommé dans l'étape 0 des skills, deux tests de régression), la CI de branche étant verte sur 952daaa (run 48728023683 : tests ubuntu/windows, validation et validation Claude Code 2.1.341 toutes SUCCESS).

- Correctif vérifié : les deux tests de régression échouent bien sur ccc1fe0, rejoués hors branche en extrayant `git show ccc1fe0:vibe/hooks/controle_rapide.py` dans un dossier temporaire — `PYTHONIOENCODING=cp1252` avec une flèche (U+2192) dans la sortie du contrôle donnait rc=1 + `UnicodeEncodeError` (test `test_sortie_hors_cp1252_renvoyee_sans_traceback_ni_echec`), et un cwd non-ASCII lu en cp1252 laissait le contrôle introuvable, témoin absent (test `test_stdin_utf8_cwd_non_ascii`). Sur 952daaa les deux passent, et le contrat « code de sortie 0 toujours » tient aussi quand le contrôle sort en erreur (rc 2) avec du non-ASCII en console cp1252 simulée : rc hook 0, aucune traceback, sortie conservée (vérifié en sous-processus réel).
- Nit, low, revue : stdin reconfiguré en UTF-8 strict — un événement dont les octets ne sont pas de l'UTF-8 valide levait `UnicodeDecodeError` sur `sys.stdin.read()` → rc=1 + traceback, rompant le contrat « code de sortie 0 toujours » (reproduit sur 952daaa : rc=1). Corrigé : `_utf8(sys.stdin, errors="replace")` dans le bloc `__main__` (un flux corrompu devient un JSON invalide → décision « signaler », rc 0) ; test `test_stdin_corrompu_lu_avec_remplacement_renvoi_sans_traceback_ni_echec` (rc=1 sur 952daaa). Aucun impact sur un cwd non-ASCII valide (octets UTF-8 décodés normalement). Motif `errors="replace"` déjà présent dans le kit (`scripts/controle_rapide.py` sur stderr).
- Nit, low, revue : nommage du dossier `~/.vibe/plugins/agent-cost-kit/` dans l'étape 0 des quatre skills conforme à `scripts/installer_vibe.py` (`vibe_dir / "plugins" / NOM_PLUGIN`, `NOM_PLUGIN` = `agent-cost-kit`). Aucun défaut.
- Vérifié sans défaut : `_utf8` tolère les flux sans `reconfigure` (capture de test, flux détaché) ; cwd avec caractère nul → `is_file()` False → « signaler », rc 0, le sous-processus n'est jamais lancé ; JSON invalide → rc 0 ; `main` ne retourne que 0 et `_executer` capture `TimeoutExpired`/`OSError` ; aucun chemin absolu codé en dur dans le delta.

Décision : aucun constat Important restant ; le correctif de la passe 1 tient sur les deux OS (console cp1252 simulée par `PYTHONIOENCODING`, rejouable en CI Linux), un Nit low (stdin corrompu) corrigé dans cette passe avec son test de régression. Tests : 53 passed, 1 skipped sur les quatre fichiers vibe ciblés, suite complète 771 passed, 2 skipped.

### Story 6 — passe 1 (2026-12-11, SHA revu 64853c3, CI de la story 6 rejouée après)

Relecture du diff `6051062..64853c3` (skills de run autonome Vibe, hook notification `vibe/hooks/notifier.py`, spécificités Vibe de `modeles/run-autonome.md`), avec la liste du second avis triée. SHA non poussé : la CI de branche de la story 6 est rejouée juste après cette revue (verte sur 6051062, story 4). `REVIEW.md` vérifié : l'invariant « tout hook enveloppé pour ne jamais faire échouer la session » s'applique au hook notification.

- Important, medium, second avis : un `message` contenant un surrogate isolé (échappement `\udXXX` d'un JSON ASCII pur, donc non filtré par le `reconfigure(errors="replace")` de stdin) levait `UnicodeEncodeError` à l'écriture de la ligne — traceback et rc 1 en sous-processus, contrat « rc 0 toujours » violé (reproduit sur 64853c3 : `rendre_ligne` non encodable, `main` lève, sous-processus rc 1 + traceback). Corrigé : `_sans_surrogates` dans `rendre_ligne` (un U+FFFD par surrogate, la ligne retournée est toujours encodable en UTF-8), `errors="replace"` sur l'ouverture du fichier et `except (OSError, ValueError)` en défense en profondeur ; test `test_notifier_message_avec_surrogate_isole_ne_fait_pas_echouer` (échoue sur 64853c3, rejoué hors branche depuis `git show 64853c3:vibe/hooks/notifier.py`).
- Nit, low, second avis : les trois noms du match (`approval_requested|question_asked|turn_failed`) n'étaient attestés par aucun fichier du dépôt. Corrigé : commentaire de traçabilité dans `hooks.toml` (énumération de la skill de référence Vibe `vibe:vibe`, section Hooks : `approval_requested | question_asked | turn_completed | turn_failed` ; `turn_completed` exclu volontairement du match).
- Nit, low, second avis : deux sessions appendent en même temps dans `notifications.jsonl`. Corrigé en tant que de besoin : le mode `"a"` est `O_APPEND` sur toutes les plateformes (Windows compris) et la ligne entière part en une seule écriture — commenté dans le code ; pas de verrou ajouté (journal append-only, une ligne ne s'entrelace pas avec O_APPEND).
- Nit, low, second avis : `relancer-run/SKILL.md` omettait `-I`, contrairement à `docs/relancer-run.md` et à l'usage du script. Corrigé : `python -I` dans la commande (et le repli sans `uv`), test `test_skills_run_autonome_invoquent_leur_script_du_kit` renforcé.
- Vérifié sans défaut (revue et second avis) : drapeaux des skills conformes aux scripts (`--vibe`, `--a-sec`, `--appliquer`, `--distant`, options listées) ; hooks `post_agent` de la story 4 intacts (2 post_agent inchangés, `timeout` 90 > délai du contrôle, commande résolue vers le résolveur) ; hook notification `timeout` 10 court, commande résolue vers `notifier.py` ; stdout vide / rc 0 testés, exécution seule en sous-processus ; repli `PLUGIN_DATA` sur le dossier temporaire testé, jamais le dépôt ; filtrage `turn_completed`/noms inconnus testé ; visuel Windows best effort (notificateur qui lève avalé) ; pas de chemin codé en dur ni d'appel réseau ; `modeles/run-autonome.md` : section « Spécificités Mistral Vibe » après « ## Règles » (état relu après `/clear`, attente du rapport de chaque sous-agent, worktree transmis au spawn, hook notification) ; copie du plugin transporte `hooks/` et les huit skills octet pour octet.

Décision : un constat Important (medium) corrigé dans la passe, avec un test de régression qui échoue sur 64853c3 ; les trois Nit low corrigés à la ligne ; pas de passe 2 nécessaire sauf CI rouge. Tests : 47 passed, 1 skipped sur les trois fichiers vibe ciblés, suite complète 785 passed, 2 skipped.

### Story 6 — passe 2 (2026-12-11, SHA revu fcf9093, CI verte)

Relecture ciblée du correctif `64853c3..fcf9093` (robustesse de `notifier.py` aux surrogates isolés, `-I` dans `relancer-run/SKILL.md`, commentaire de traçabilité du match dans `hooks.toml`). CI de branche verte sur fcf9093 (run 48734367053 : tests ubuntu-latest et windows-latest, validation, validation Claude Code 2.1.341). `REVIEW.md` relu : l'invariant « tout hook enveloppé pour ne jamais faire échouer la session » s'applique au hook notification.

- Vérifié sans défaut : le test de régression échoue réellement sur 64853c3 — rejoué hors branche depuis `git show 64853c3:vibe/hooks/notifier.py`, en sous-processus avec un message à surrogate isolé (JSON ASCII pur, échappement `\udXXX`) : rc 1, `UnicodeEncodeError` + traceback, aucune ligne écrite ; sur fcf9093 : rc 0, stdout vide, une ligne JSONL valide, message nettoyé (`emoji \ufffd fin`).
- Vérifié sans défaut : le contrat « rc 0, stdout vide, une ligne JSONL par événement pertinent » tient en sous-processus sur douze scénarios rejoués hors branche : événement pertinent normal (1 ligne) ; surrogate isolé (1 ligne nettoyée U+FFFD) ; `PLUGIN_DATA` absent (repli `<tempdir>/agent-cost-kit/notifications/` écrit, jamais le dépôt) ; `PLUGIN_DATA` non inscriptible (rc 0 silencieux) ; stdin vide, JSON corrompu, JSON non-dict, `turn_completed`/nom inconnu (rc 0, 0 ligne) ; `OS=Windows_NT` simulé (visuel best effort avalé, `powershell` absent → rc 0) ; deux événements successifs (2 lignes, append sans entrelacement) ; stdin non-UTF-8 (`reconfigure(errors="replace")` → ligne lisible). Aucun traceback, rc 0 partout, stdout toujours vide.
- Vérifié sans défaut : la story 4 est intacte — `git diff 6051062..fcf9093` ne touche ni les deux hooks `post_agent` (24 insertions, 0 suppression dans `hooks.toml` : bloc notification + commentaire seuls) ni les skills `mesurer-couts`, `avancement-run`, `orienter`, `audit-derive` ; `relancer-run/SKILL.md` porte désormais `python -I` comme `docs/relancer-run.md` (assertion ajoutée au test, passée).
- Rien à corriger : aucun constat Important, Nit ou Pre-existing nouveau sur le delta ; les nits réglés en passe 1 ne sont pas rouverts.

Décision : aucun constat, donc aucun correctif dans cette passe — consignation seule. Le correctif de la passe 1 tient sur les deux OS (CI verte ubuntu-latest et windows-latest sur fcf9093). Tests : 31 passed sur `tests/test_vibe_hooks.py` + `tests/test_vibe_skills.py`, 51 passed avec `tests/test_vibe_plugin.py`.

### Story 5 — passe 1 (2026-12-11, SHA revu 6f1e13c, CI de la story 5 rejouée après)

Relecture du diff `5966ddd..6f1e13c` (protocole du banc léger Vibe : `docs/banc-vibe.md` + `tests/test_banc_vibe.py`), avec la liste du second avis triée. SHA non poussé : la CI de branche de la story 5 est rejouée juste après cette revue (verte sur 5966ddd, story 6). `REVIEW.md` vérifié : doc et tests seulement, aucun script modifié, aucun appel réseau. Aucun run de banc joué (CLI `vibe` absent du PATH) : les oracles restent fixés avant les runs.

- Important, high, second avis : le critère du duel 2 (« au moins un constat Important de moins ») récompensait un reviewer trouvant MOINS de défauts, et aucun critère ne confrontait les constats aux 12 fiches de `bancs/verite-terrain.json`, contre la règle de `bancs/README.md` (« comparez la qualité avec une contre-revue indépendante, jamais avec la revue du setup testé ») — un reviewer aveugle pouvait être retenu. Corrigé dans `docs/banc-vibe.md` : la qualité se mesure par les fiches de `verite-terrain.json` (présentes avant / absentes après la passe, constatées comme `bancs/noter.py`) plus une contre-revue indépendante en lecture seule (`bancs/consigne-contre-revue.md`, modèle fixe `deepseek-v4-1-flash-1017 / high`, hors rôle `reviewer` du duel) ; un constat est « vérifié » quand sa preuve est `rejouee` ou `lue` (vocabulaire `preuve` de `verite-terrain.json`), `rapportee`/`nonconf` = signalé seulement ; une fiche applicable laissée présente et jamais signalée compte comme défaut non trouvé (malus), et un reviewer qui en rate ≥ 2 ne peut pas être retenu quel que soit son coût ; le coût passe second critère, jamais premier. Test : `test_critere_duel2_appuye_sur_fiches_et_contre_revue_independante`.
- Important, medium, second avis : le protocole reclassait la grille après un seul essai par cellule, contre la règle « au moins 3 essais par cellule avant de changer un réglage » de `bancs/README.md`. Corrigé : le banc à un essai par cellule ne reclasse pas la grille — indications consignées dans Résultats, décision de reclassement (réécriture des alias de `config.toml`) reportée au banc complet ; le document dit explicitement ce que la conclusion ne pourra pas affirmer (aucune supériorité, aucun taux de détection, aucun reclassement — seule une disqualification est possible). Devis rechiffré en conséquence : 64 sessions (32 passes de chaîne + 32 contre-revues ≈ 0,04 $ pièce), 14,81 $ + 1,39 $ ≈ 16,20 $ ≈ 16 $, plafond porté à 28 $. Tests : `test_un_essai_par_cellule_et_reclassement_reporte_au_banc_complet`, `test_devis_recalcule_avec_les_contre_revues`.
- Nit, low, second avis : `--add-dir` n'était étayé que par la prévision du run pilote (story 7). Traité : réserve ajoutée dans le protocole (« à confirmer au premier `vibe -p` », la jouabilité du banc n'en dépend pas).
- Low, second avis : effort `off` sur `deepseek-v4-1-flash-1017`. Écarté : attesté par la spec (« Ce que Vibe n'a pas » : deepseek prend `off/low/high/max` ; `off` refusé seulement sur `zai-glm-5-3-flash`) ; la citation est posée dans le duel 4 du document.
- Low, second avis : noms des fichiers de sortie de `mesurer_couts.py`. Vérifié : `agents.csv`, `arbres.csv`, `resume.md` (docstring de `scripts/mesurer_couts.py`, ligne 40, et les écritures de `main*`) — `arbres.csv` ajouté au dépouillement du document ; rien d'autre à corriger.
- Vérifié sans défaut (revue et second avis, revérifié après correctifs) : corpus (4 stories, bases `962ff545` / `7001b34`, fiches f01–f12), titulaires conformes à `GRILLE` de `scripts/installer_vibe.py`, quatre prix conformes à `tarifs.json` (0,70/2,10 ; 1,40/4,40 ; 0,15/0,50 ; 0,30/1,20 $ par Mtok), arithmétique du devis (0,42 $ par story titulaire, 1,69 $ par duel ; 4,05 + 3,87 + 3,48 + 3,41 = 14,81 $ de passes).

Décision : les deux constats Important du second avis (high et medium) sont corrigés dans `docs/banc-vibe.md`, le test `tests/test_banc_vibe.py` est recalé avec des assertions sur le critère du duel 2 et sur le nombre d'essais par cellule ; les trois lows sont traités ou écartés avec motif. CI de la story 5 rejouée après le push.

### Story 5 — passe 2 (2026-12-11, SHA revu d78dc44, CI verte)

Relecture du delta `6f1e13c..d78dc44` (correctif de la passe 1 : `docs/banc-vibe.md`, `tests/test_banc_vibe.py`, consignation dans cette spec), CI verte sur d78dc44 (run 48738851777, tests ubuntu + windows + validation). `REVIEW.md` vérifié : doc et tests seulement, aucun script modifié, aucun appel réseau, aucun mock de module interne (les nouveaux tests lisent le vrai document et assertent des mentions écrites en dur). Aucun run de banc joué (CLI `vibe` absent du PATH) : les oracles restent fixés avant les runs.

- Vérifié sans défaut : jouabilité du protocole tel quel — commandes complètes pour Anaël (`vibe -p --trust --add-dir <worktree> "…"`, contre-revue `vibe -p --trust "…"`, `uv run --no-project python scripts/mesurer_couts.py --vibe --projet <worktree> --out mesures/banc-vibe/<duel>/<story>`) ; `--vibe`/`--projet`/`--out` et les sorties `agents.csv`, `arbres.csv`, `resume.md` confirmés dans `scripts/mesurer_couts.py` (docstring ligne 40, arguments du parser) ; `--add-dir` gardé en réserve (« à confirmer au premier `vibe -p` », run pilote story 7), la jouabilité n'en dépend pas.
- Vérifié sans défaut : le duel 2 mesure des défauts réels sans récompenser un reviewer aveugle et sans circularité — qualité mesurée par les fiches de `bancs/verite-terrain.json` (présentes avant / absentes après la passe, constatées comme `bancs/noter.py` : PRESENT/ABSENT/SANS_OBJET) par une contre-revue indépendante en lecture seule (`bancs/consigne-contre-revue.md`, modèle fixe `deepseek-v4-1-flash-1017 / high` hors rôle `reviewer` du duel) ; un constat « vérifié » est défini par le vocabulaire `preuve` du fichier (`rejouee`/`lue` vérifiés, `rapportee`/`nonconf` signalés seulement — les quatre valeurs existent bien dans le JSON) ; une fiche laissée présente et jamais signalée compte comme défaut non trouvé (malus), ≥ 2 fiches ratées = non retenu quel que soit le coût ; le coût est second critère, jamais premier. Règles citées conformes à `bancs/README.md` (lignes 105-106 : au moins 3 essais par cellule avant de changer un réglage ; contre-revue indépendante, jamais la revue du setup testé).
- Vérifié sans défaut : le document dit explicitement, trois fois (Objet et limites, Quatre duels, Résultats), qu'aucune grille n'est reclassée sur ce banc seul, avec les limites écrites (aucune supériorité affirmable, aucun taux de détection, aucun reclassement — seule une disqualification est possible) et la décision reportée au banc complet (≥ 3 essais par cellule, ouverture type T13).
- Vérifié sans défaut : arithmétique du devis recalculée à la main — passe titulaire 0,4225 $ (orchestrateur 120/10, dev-story 200/12, reviewer 150/8 sur mistral-large-4 à 0,70/2,10 ; second-avis 150/4, lookup 30/3 sur zai-glm-5-3-flash à 0,15/0,50) ≈ 0,42 $ par story, 1,69 $ par duel ; duels 4,05 + 3,87 + 3,48 + 3,41 = 14,81 $ de passes (candidates glm-5-3 à 1,40/4,40, deepseek à 0,30/1,20, lookup `off` compté aux consommations 30/3) ; contre-revue 0,0432 $ × 8 = 0,35 $ par duel, × 32 = 1,38 $ (le document arrondit à 1,39) ; total 16,19 ≈ 16,20 $ pour 64 sessions (32 passes + 32 contre-revues) ; plafond 28 $ = marge 72,8 %, cohérent avec « ~70 % ». Prix conformes à `plugins/couts-session/donnees/tarifs.json` ; titulaires conformes à `GRILLE` de `scripts/installer_vibe.py` ; corpus conforme à `bancs/corpus.json` (bases `962ff545`/`7001b34`, spec_lignes 57/107, `frugal-9-1` sans fiche et `frugal-9-4` à 122 l. écartées) ; `off` sur deepseek attesté par la spec (« Ce que Vibe n'a pas »).
- Nit, low : « 12 fiches de `bancs/verite-terrain.json` au total » — le fichier en contient 13 (f13 rattachée à `frugal-9-4`, écartée) ; les 12 fiches retenues (f01–f12) sont exactes et le tableau du corpus est juste. Formulation seule, non corrigée.
- Nit, low : dans le seuil d'écart, « coût du duel au-delà du plafond » vise le plafond global de 28 $ du banc (le contrôle réel est « au-delà, retour à Anaël » dans Devis), pas un plafond par duel. Formulation seule, non corrigée.

Décision : aucun constat Important — le correctif de la passe 1 tient (duel 2 appuyé sur les fiches et la contre-revue indépendante, un essai par cellule sans reclassement de la grille, devis recalculé juste), aucun correctif dans cette passe, consignation seule. Tests : `uv run --no-project --with pytest python -m pytest tests/test_banc_vibe.py -q --tb=short` — 8 passed.

### Story 7 — passe 1 (2026-12-11, SHA revu 6ada6b7, CI de la story 7 rejouée après)

Relecture du diff `794993b..6ada6b7` (documentation du lot Vibe : `docs/installation.md`, README, `bancs/README.md`, CHANGELOG, `tests/test_docs_vibe.py`), avec la liste du second avis triée. SHA non poussé : la CI de branche de la story 7 est rejouée juste après cette revue (verte sur 794993b). `REVIEW.md` vérifié : doc et tests seulement, aucun script modifié, aucun appel réseau. La doc dit la vérité sur ce qui reste à Anaël : entrée 0.28.0 « en préparation, non publiée », version du plugin laissée à Anaël, aucun tag ni release, banc « aucun run joué ».

- Important, high, second avis : table des 8 skills de `docs/installation.md` (l.50-68) cassée — lignes vides entre l'en-tête, le séparateur et les rangées, donc aucun tableau rendu en GFM. Corrigé : lignes vides retirées, tableau contigu (10 lignes). Garde-fou : `test_tableau_skills_installation_sans_ligne_vide` (vérifié : échoue sur 6ada6b7, passe après).
- Important, high, second avis : `README.md` l.48 et 50 — deux rangées Vibe insérées hors du tableau existant (qui finissait l.46), sans en-tête ni séparateur : rendues en texte à barres. Corrigé : rangées rattachées au tableau « Ce que vous obtenez » (14 lignes). Garde-fou : `test_lignes_vibe_du_readme_dans_le_tableau_existant` (vérifié : échoue sur 6ada6b7, passe après).
- Important, medium, second avis : `bancs/README.md` l.27 — rangée 10 séparée du tableau (l.15-25) par une ligne vide, rendue hors tableau et rompant la liste des 10 questions. Corrigé : ligne vide retirée (tableau de 12 lignes). Garde-fou : `test_ligne_banc_vibe_dans_le_tableau_de_bancs_readme` (vérifié : échoue sur 6ada6b7, passe après).
- Important, medium, second avis : `README.md` l.52 « Le reste du kit (agents, mod, commandes) reste propre à Claude Code » contredisait les l.48-50 du même bloc (5 agents et 8 skills existent sous Vibe). Corrigé : « Le reste du kit (mods `couts-session` et `suivi-run`, commandes non portées du plugin Claude Code) reste propre à Claude Code ».
- Nit, medium, second avis : `docs/installation.md` l.34 présentait `/cost-kit-install-vibe` comme alternative à `installer_vibe.py` pour la partie machine, alors que la skill vit dans le plugin que seul l'installateur copie (poste neuf : absente de la barre `/`). Corrigé : formulée pour un poste déjà installé, « jamais au premier lancement ».
- Nit, low, second avis : `docs/installation.md` l.39 décrivait `utility_models` comme « titres, suggestions » alors que le script pose aussi `smart_approve` (`installer_vibe.py`, `UTILITAIRES` : `title`, `smart_approve`, `prompt_suggestion`). Corrigé : « titres de session, approbation intelligente, suggestions de prompt ». Le CHANGELOG ne détaille pas les clés d'`utility_models` : rien à y changer, constat écarté pour ce fichier.
- Nit, low, second avis : synthèse anglaise du README (l.99) non actualisée (plugin, agents, skills Vibe absents), alors que `REVIEW.md` exige README FR et EN à chaque version. Corrigé : phrase ajoutée sur le plugin natif Vibe, ses cinq agents, huit skills et hooks, et l'installateur.
- Vérifié sans défaut (revue et second avis) : commandes, chemins, 8/8 skills user-invocable, hooks (`post_agent` sur `dev-story`/`dev-story-fort`/`reviewer`, `second-avis` et `lookup` exclus, `notification`), drapeaux, sauvegardes `.avant-cost-kit-AAAAMMJJ`, mesure (`config_name` → alias → `[[models]]`, tarifs `zai-glm-5-3` et `zai-glm-5-3-flash` dans `tarifs.json`), ancres (`docs/installation.md#mistral-vibe`), fichiers cités.

Décision : les quatre constats Important (deux high, deux medium) et les trois nits du second avis sont corrigés dans cette passe, avec trois garde-fous dans `tests/test_docs_vibe.py` contre le retour des tables cassées (chacun vérifié en échec sur 6ada6b7). CI de la story 7 rejouée après le push. Tests : `tests/test_docs_vibe.py` + `tests/test_v024_skills_et_review.py` — 19 passed, puis suite complète.

### Story 7 — passe 2 (2026-12-11, SHA revu 0b410f7, CI verte)

Relecture ciblée du correctif `6ada6b7..0b410f7` (README, `bancs/README.md`, `docs/installation.md`, `docs/spec-0.28.0-vibe.md`, `tests/test_docs_vibe.py`) : doc et tests seulement, aucun script modifié. Branche à jour de `origin/master` (0 commit de retard). CI verte sur le SHA revu (run 48748024026, success, tests ubuntu + windows + validation).

- Vérifié : les trois tableaux GFM se rendent — parcours des trois fichiers, chaque bloc `|…|` est contigu (en-tête + séparateur + rangées, aucune ligne vide interne) : skills de `docs/installation.md` (10 lignes), « Ce que vous obtenez » du README (14 lignes, rangées Vibe l.47-48 rattachées), questions de `bancs/README.md` (12 lignes, question 10 rattachée).
- Vérifié : les trois garde-fous échouent bien sur `6ada6b7` — rejoués hors branche depuis `git show 6ada6b7:<fichier>` dans un dossier temporaire (`test_tableau_skills_installation_sans_ligne_vide` : 1 ligne au lieu de 10 ; `test_lignes_vibe_du_readme_dans_le_tableau_existant` : 12 au lieu de 14 ; `test_ligne_banc_vibe_dans_le_tableau_de_bancs_readme` : 11 au lieu de 12) et passent sur `0b410f7` (7 passed).
- Vérifié : la doc dit la vérité — livré : `vibe/` existe (5 TOML d'agents, 8 skills toutes `user-invocable: true`, hooks `post_agent` couvrant `dev-story(-fort)` et `reviewer` + `notification`), `installer_vibe.py` pose bien `UTILITAIRES = {title, smart_approve, prompt_suggestion}` (formulation « approbation intelligente » juste) ; reste à Anaël : entrée 0.28.0 « en préparation, non publiée », « Aucun tag, aucune release », `.claude-plugin/plugin.json` à 0.27.0 (cohérence exigée par `test_version`), banc « aucun run joué à ce jour » (CHANGELOG, `bancs/README.md` q10, `docs/banc-vibe.md` Résultats vide), run pilote non lancé (`--add-dir` « à confirmer au premier `vibe -p` », CLI absent du PATH du poste de préparation consigné). La phrase du README « reste propre à Claude Code » est désormais qualifiée (mods `couts-session`/`suivi-run`, commandes non portées) et ne contredit plus les rangées Vibe ; la synthèse EN mentionne le plugin natif, ses cinq agents, huit skills, hooks et l'installateur ; `/cost-kit-install-vibe` est formulée pour un poste déjà installé.

Décision : aucun constat Important dans le delta — le correctif de la passe 1 tient, aucun correctif dans cette passe, consignation seule. Tests : `uv run --no-project --with pytest python -m pytest tests/test_docs_vibe.py tests/test_v024_skills_et_review.py -q --tb=short` — 19 passed.

