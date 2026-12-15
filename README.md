# agent-cost-kit

Un plugin Claude Code pour développer par agents en payant 4 à 5 fois moins, sans perdre en qualité de revue. Les choix du kit viennent de mesures sur 109 stories et environ 1 850 $ d'équivalent API ([détail](docs/mesures.md)). Ils ont ensuite été mis à l'épreuve d'une veille de 47 dépôts et de 20 tests pratiques : [d'où vient le kit et ce que les tests ont conclu](docs/genese.md).

![La bande couts-session au-dessus du prompt : coût, tokens lus et écrits, contexte, carbone, puis le tableau par modèle et par sous-agent](docs/demo.svg)

*English summary at the end.*

## Démarrer en 3 commandes

```
/plugin marketplace add Aliquanto3/agent-cost-kit
/plugin install agent-cost-kit@agent-cost-kit
/cost-kit-install
```

`/cost-kit-install` applique, avec votre accord et après un aperçu, les réglages qui économisent (pas d'imbrication d'agents, skills claude.ai désactivés, modèle Haiku 5.5), puis prépare le projet courant. Redémarrez ensuite Claude Code. Détail : [installation et contenu](docs/installation.md).

Pour voir en direct ce que coûte la session, au-dessus du prompt, le mod seul suffit :

```
/plugin install couts-session@agent-cost-kit
```

Le mod exige les mods de code de Claude Code, en accès anticipé : ajoutez `"CLAUDE_CODE_ENABLE_FUNCTION_HOOKS": "1"` au bloc `env` de `~/.claude/settings.json`, puis redémarrez Claude Code. Sans cette variable, la bande ne s'affiche pas, sans message d'erreur. Testé avec Claude Code 2.1.280 et 2.1.306.

Pour suivre un run autonome sans relancer `/agent-cost-kit:avancement-run`, le mod `suivi-run` (même variable, kit installé, `uv` dans le `PATH`) :

```
/plugin install suivi-run@agent-cost-kit
```

## Ce que vous obtenez

| Quoi | Pour quoi faire |
|---|---|
| 4 agents : `dev-story` (Sonnet), `second-avis` (Haiku), `reviewer` (Opus), `lookup` (Haiku) | Coder avec Sonnet, relire avec Haiku puis Opus, chercher avec Haiku. Aucun relecteur ne trouve tout seul. |
| Mod `couts-session` | Coût, tokens, contexte et carbone estimé de la session, par modèle et par sous-agent ([doc](docs/couts-session.md)). |
| `/agent-cost-kit:mesurer-couts` | Le coût réel de chaque agent et de chaque story, relu dans vos transcriptions locales (Claude Code) ou journaux de session (Mistral Vibe, Google Antigravity, OpenAI Codex, OpenCode), sans appel d'API ([doc](docs/mesurer-couts.md)). |
| `/agent-cost-kit:avancement-run` | La synthèse d'avancement d'un run autonome BMAD ([doc](docs/avancement-run.md)). |
| Mod `suivi-run` | L'avancement du run autonome au-dessus du prompt (taux, météo, fin estimée, actions qui vous attendent, sous-agents en cours), sans relancer `avancement-run` ni dépenser de token ([doc](docs/suivi-run.md)). |
| `scripts/menage_run.py` | Le ménage de clôture d'un run : worktrees, verrous et branches des stories fusionnées, en simulation par défaut ([doc](docs/menage-run.md)). |
| `scripts/relancer_run.py` | Expérimental : pilote un run autonome en sessions `claude -p` successives, nouvelle session seulement au-delà d'un seuil de contexte, avec un `## Brief` de reprise ([doc](docs/relancer-run.md)). |
| `/bilan-tokens` | Le bilan mensuel des tokens par modèle (coût API équivalent, impact ImpactIA ou EcoLogits), en page HTML en français, anglais et allemand, avec consolidation de plusieurs PC, période en jours et, avec `--detail`, détail par projet, étape et rôle avec recommandations chiffrées. Avec `--vibe` ou `--antigravity`, ajoute les sessions Mistral Vibe ou Google Antigravity. Avec `--opencode`, ajoute les sessions OpenCode (coût stocké par OpenCode, impact hébergé ou local). Avec `--codex`, ajoute les sessions Codex : tokens observés, coût en équivalent aux tarifs API OpenAI publics (pas la facture de l'abonnement) quand le modèle a un tarif, impact indisponible. |
| Voie légère : `modeles/REVIEW.md`, `/agent-cost-kit:orienter`, `/agent-cost-kit:audit-derive` | Aiguiller un besoin vers la voie la plus sobre et vérifier la doc contre le code ([doc](docs/spec-0.24.0.md)). |
| `bancs/` | Les protocoles pour refaire les mesures quand de nouveaux modèles sortent ([bancs/README.md](bancs/README.md)). |
| 5 agents Mistral Vibe : `dev-story`, `dev-story-fort`, `second-avis`, `reviewer`, `lookup` | La même chaîne que Claude Code sous Vibe, routée par les alias `cost-kit-*` de `config.toml` ; grille provisoire (Large 4 medium/high, GLM 5.3 Flash high/low, à caler par le banc) — [installation](docs/installation.md#mistral-vibe). |
| 9 skills du plugin Vibe : `cost-kit-install-vibe`, `mesurer-couts`, `bilan-tokens`, `avancement-run`, `orienter`, `audit-derive`, `file-prs`, `relancer-run`, `menage-run` | Installation, mesure, avancement et pilotage de run depuis Vibe — [installation](docs/installation.md#mistral-vibe), [banc de calibration](docs/banc-vibe.md). |
| Plugin natif Google Antigravity (`plugins/antigravity/`) | 4 sous-agents sans imbrication (`dev-story`, `second-avis`, `reviewer`, `lookup`), règles voie légère, 8 skills (`orienter`, `audit-derive`, `mesurer-couts`, `bilan-tokens`, `avancement-run`, `file-prs`, `menage-run`, `story-workflow`) et workflow Python `story_chain.py` générés depuis la source canonique (`uv run --no-project python scripts/generer_cibles.py --installer-local --appliquer`, aperçu sans `--appliquer`). Sous Antigravity seulement, `second-avis` est désactivé par défaut dans `story_chain.py` (exception provisoire : `flash_lite` 0/15, `flash` au moins aussi cher que `reviewer` ; pas une preuve contre le rôle) ; `reviewer` en Neon Medium est le défaut provisoire (6/6 sur 2 fiches de `frugal-9-3`, 0/9 sur `usine-6-11`), Carbon Medium pour les stories à risque. Sous Claude Code, on ne saute jamais le second avis. |

Les sessions **Mistral Vibe** se mesurent aussi : `python scripts/mesurer_couts.py --vibe` lit les journaux de `~/.vibe/logs/session/unified/` (une ligne MAIN par session, usage entrée/cache/sortie), et le bilan mensuel les ajoute avec `python scripts/bilan_tokens.py --vibe`. Les alias `cost-kit-*` posés par l'installation Vibe sont résolus en modèle pour la mesure : chaque sous-agent est attribué par le `config_name` de son spawn. Les tarifs des modèles hébergés par Mistral sont dans `tarifs.json` : Mistral Large 4 et 3, Medium, Small 4, GLM 5.3 et 5.3 Flash, DeepSeek V4.1 Flash. Les sessions **Google Antigravity** se mesurent de même : `python scripts/mesurer_couts.py --antigravity` lit les transcriptions de `~/.gemini/antigravity/brain/` (arbres parent → sous-agents, rôle, niveau d'effort, filtre `--projet`, tarifs Gemini 4 et 3.5 Flash-Lite), et `python scripts/bilan_tokens.py --antigravity` les ajoute au bilan mensuel. Les sessions **OpenAI Codex** s'ajoutent au bilan avec `python scripts/bilan_tokens.py --codex` (journaux de `~/.codex/sessions`, coût en équivalent aux tarifs API OpenAI publics, impact non calculé). Les sessions **OpenCode** se mesurent avec `python scripts/mesurer_couts.py --opencode` et s'ajoutent au bilan avec `python scripts/bilan_tokens.py --opencode` (base `~/.local/share/opencode/opencode.db` ou `$OPENCODE_DB`, lue en lecture seule : coût stocké, impact hébergé ou formule locale Ollama). Le reste du kit (mods `couts-session` et `suivi-run`, commandes non portées du plugin Claude Code) reste propre à Claude Code.

## L'enchaînement par story

```
orchestrateur (Opus, medium) → dev-story (Sonnet) → second-avis (Haiku) → reviewer (Opus) → fusion
```

Chaque appel est bloquant, la revue tient en une passe par défaut (relancée seulement après correction d'un constat Important, medium ou high réel, 3 passes au plus), et un sous-agent ne lance jamais d'autre sous-agent.

Étape optionnelle et expérimentale, après dev-story et avant second-avis, pour une story qui crée ou réécrit un fichier source : la [mutation guidée](docs/mutation-guidee.md) (survivants de cosmic-ray montrés à un second appel `dev-story`).

Autre étape optionnelle et expérimentale, pour une story qui change un écran dans un projet où le modèle `verif-front` est installé : la [vérification dans le navigateur](docs/verif-front.md) après dev-story, correction seulement sur un FAIL de la spec.

Autre règle expérimentale, avant dev-story : une petite story bien décrite dans `epics.md` (au plus 3 fichiers source, au moins deux critères Given/When/Then, noms à créer), ni à risque ni transverse, part directement en développement, sans cadrage BMAD ; cadrage sinon ou dans le doute ([aiguillage](docs/aiguillage-stories.md)).

## Les cinq règles qui comptent

1. **Pas d'agent qui relance des agents.** L'agent intermédiaire pèse 36 à 47 % d'une story.
2. **Garder le cache des sous-agents à 5 min.** Le cache à 1 h coûte 28 à 30 % de plus, et 78 à 86 % des sous-agents n'ont aucune expiration.
3. **Compter les appels et le contexte lu.** Le cache représente environ 80 % du coût ; sur Opus, une story coûte 0,31 à 0,36 $ par million de « pic de contexte × appels ».
4. **Réduire le contexte fixe.** Couper les skills claude.ai retire 8,4 k tokens à chaque agent.
5. **Sonnet pour coder, Opus pour relire, Haiku pour le second avis.** Sur une nuit de 5 stories : 2,36 $ par story en médiane, contre 16,57 $ avec l'ancien setup.

Mesurez votre point de départ avant de changer de méthode : `/agent-cost-kit:mesurer-couts`.

## Cibles générées

Trois dossiers du dépôt sont des copies générées par `scripts/generer_cibles.py` : modifier la source, jamais la copie. Une copie retouchée à la main est écrasée à la génération suivante, et la CI la refuse avant (`--verifier`).

| Cible | Source | Commande |
|---|---|---|
| `plugins/antigravity/` (plugin Google Antigravity) | `agents/`, `commands/`, `skills/`, `modeles/REVIEW.md`, tarifs de `plugins/couts-session/donnees/` | `uv run --no-project python scripts/generer_cibles.py` |
| `vibe/skills/` (skills du plugin Mistral Vibe) | `skills/orienter/`, `skills/audit-derive/` et `skills/bilan-tokens/` adaptés ; gabarits `sources/vibe/skills/<nom>.md` pour les six autres | `uv run --no-project python scripts/generer_cibles.py` |
| `vibe-agents/` (cinq TOML d'agents Vibe, livrés par le miroir `~/.vibe/agents/`) | `agents/*.md` (corps, traduit par `REMPLACEMENTS_AGENTS_VIBE`) ; alias, outils et délais dans `AGENTS_VIBE` du générateur | `uv run --no-project python scripts/generer_cibles.py` |
| Les trois, sans rien écrire (CI) | — | `uv run --no-project python scripts/generer_cibles.py --verifier` |

Dans `vibe/`, seul `skills/` est généré : `plugin.json`, `hooks/`, `OUTILS.md`, `ai.mistral.vibe/` restent écrits à la main ; les agents de `vibe-agents/` sont générés depuis `agents/`. L'étape 0 commune (résolution du dépôt par `AGENT_COST_KIT_HOME` ou `chemins.toml`) et le paragraphe `<arguments>` ont une seule source dans le générateur : les gabarits les appellent par `{{ETAPE_0}}` et `{{ARGUMENTS:<commande>}}`.

## Pour aller plus loin

- [D'où vient le kit](docs/genese.md) : la facture de départ, la veille, les 20 tests, ce qui a été ajouté et ce qui a été écarté.
- [Les mesures](docs/mesures.md) : corpus, revue, setup mesuré en série, ce qui dépend de votre projet, limites.
- [Mesurer les coûts et l'empreinte](docs/mesurer-couts.md) : le script, les pièges du calcul, l'impact (ImpactIA expérimental, EcoLogits), la mise à jour quand de nouveaux modèles sortent.
- [Bilan mensuel des tokens](docs/bilan-tokens.md) : le script, la page HTML et ses trois langues, la consolidation de plusieurs PC, le détail par projet, étape et rôle.
- [Pièges vus en run autonome](docs/pieges-runs.md) : tests instables sous charge, extension SQLite, push refusé, `python` nu sous Windows.
- [Catalogue d'essais](docs/experimental.md) (expérimental) : outils de la veille à essayer avec le skill `/agent-cost-kit:essai-outil`, commit épinglé et critère de sortie par fiche.
- [Voie légère, `orienter` et `audit-derive`](docs/spec-0.24.0.md) : modèle `REVIEW.md` à copier dans le dépôt (lu par `reviewer`, `second-avis` et `dev-story`), skill `/agent-cost-kit:orienter` (aiguillage d'entrée) et skill `/agent-cost-kit:audit-derive` (dérive doc ↔ code, lecture seule), chiffres de l'essai A/B.
- [Mutation guidée](docs/mutation-guidee.md) (expérimental) : étape optionnelle après dev-story, script `scripts/mutation_story.py`, chiffres de la veille (T4, T10, T10b).
- [Vérification front](docs/verif-front.md) (expérimental) : sous-agent `verif-front` (Playwright MCP) copié par l'installation, chiffres de la veille (T12).
- [Aiguillage sans cadrage](docs/aiguillage-stories.md) (expérimental) : règle de l'orchestrateur pour les petites stories, chiffres de la veille (T13, T13 bis).
- [Re-tester le kit à la sortie d'un modèle](bancs/README.md) : corpus, bancs et références datées ; le skill `/agent-cost-kit:new-model` vérifie s'il existe un modèle à évaluer, ou déroule l'évaluation pour un identifiant donné.

- [Prise en charge de Mistral Vibe](docs/installation.md#mistral-vibe) : installation (alias `cost-kit-*`, consignes, plugin natif, hooks), cinq agents et huit skills ; [banc léger de calibration Vibe](docs/banc-vibe.md) (sept cellules jouées, indications et non preuves).
- [Historique des versions](CHANGELOG.md).

**Contribuer** : la CI lance les tests sur Linux et Windows et valide le plugin (`claude plugin validate . --strict`) à chaque PR ; `master` est protégé, une PR ne fusionne que si la CI est verte.

## English summary

A Claude Code plugin for agent-based development at a fraction of the cost. Measured on 3 projects, 109 stories and about $1,850 of API-equivalent spend: cache reads and writes make up about 80 % of the cost, an agent that spawns agents takes 36 to 47 % of a story, and a 1-hour subagent cache costs about 30 % more for most subagents. The kit ships Sonnet for coding, a Haiku second opinion, an Opus reviewer, a Haiku lookup agent, a cost-measurement script that reads local transcripts, and a live cost band above the prompt (`couts-session`). A second mod, `suivi-run`, shows an autonomous run's progress (rate, weather, estimated end, actions waiting for you, running subagents) in a pane that folds into one line above the prompt, at zero tokens: `/plugin install suivi-run@agent-cost-kit` (French doc: `docs/suivi-run.md`). Mistral Vibe sessions are measured too (`mesurer_couts.py --vibe`), with tariffs for the Mistral-hosted models (Mistral, GLM, DeepSeek) built in. The kit also ships as a native Mistral Vibe plugin (`vibe/`: eight user-invocable skills and hooks) plus five agents (`dev-story`, `dev-story-fort`, `second-avis`, `reviewer`, `lookup`) delivered into `~/.vibe/agents/` — Vibe 3.2.3 rejects plugin agents at load time — installed once per machine by `scripts/installer_vibe.py` (see [installation](docs/installation.md#mistral-vibe)). Google Antigravity (`--antigravity`), OpenAI Codex (`mesurer_couts.py --codex`, monthly report `bilan_tokens.py --codex`) and OpenCode (`--opencode`) sessions are supported in the same way. Its rules were then checked against a review of 47 public repositories and 20 practical tests (blind human ratings, seeded defects, pre-registered criteria): none of the tools reviewed did strictly better than the simplest option of the setup studied, native Claude Code or BMAD with the kit (`docs/genese.md`). Install with the three commands above. Details are in `docs/` (in French).

## Licence

MIT.
