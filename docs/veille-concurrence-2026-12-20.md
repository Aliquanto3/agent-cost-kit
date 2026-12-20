<!-- Veille concurrentielle du 2026-12-20, faite depuis la recherche par topic GitHub et le web. Synthèse des dix projets : https://claude.ai/artifact/V3WtjaFGqRpjUdtVXCkREA -->

# agent-cost-kit

**Objectif initial** : un plugin Claude Code pour développer par agents en payant 4 à 5 fois moins sans perdre en qualité de revue, avec des règles tirées de mesures (109 stories, ~1 850 $ d'équivalent API) et des outils pour mesurer son propre coût. Public : développeurs qui font coder des stories par des sous-agents (BMAD ou non), d'abord sous Claude Code, puis Mistral Vibe, Antigravity, Codex et OpenCode.
**Topics étudiés** : claude-code, claude-code-plugin, llm-cost, subagents, ai-coding-agents, anthropic, cost-tracking, token-optimization, token-usage.

Note de tri : les topics `claude-code`, `anthropic` et `ai-coding-agents` sont dominés par des outils sans rapport (mémoire, design, orchestration de flottes). Seuls les outils qui mesurent ou réduisent le coût d'un agent de code sont retenus. Aucun concurrent retenu n'est abandonné : tous ont un commit en décembre 2026.

## Concurrents principaux

| Concurrent (lien) | Type / maturité (étoiles, dernière activité) | Features | Fond technique | Interface |
|---|---|---|---|---|
| [Claude Code natif](https://code.claude.com/docs/en/costs) (`/usage`, status line, `/insights`) | Fonction intégrée, Anthropic, mise à jour continue | `/usage` : coût estimé de la session, ligne « Prompt cache (main) » (part servie par le cache, ratés, cause probable), part de l'usage par skill, sous-agent, plugin et serveur MCP, recommandations chiffrées (« Trim CLAUDE.md · 49k tokens per request ») et touche `f` qui en applique une partie ; modèle par sous-agent ; `--max-budget-usd` ; `modelPricing` pour les tarifs négociés ; export OpenTelemetry ; analytics équipe | Calcul local depuis les comptes de tokens de l'API ; statistiques de cache limitées à la conversation principale, pas aux sous-agents ; historique de cette machine seulement | Aucun outil à installer ; écran `/usage` avec bascule 24 h / 7 j ; champ coût dans la status line |
| [ccusage](https://github.com/ccusage/ccusage) | CLI open source, ~20 k étoiles, actif (2026-12-20) | Rapports par jour, semaine, mois et session ; 20 sources (Claude Code, Codex, OpenCode, Gemini CLI, Antigravity, Copilot CLI, Goose…) | Lecture des journaux locaux, sans appel d'API | `npx ccusage@latest`, zéro configuration ; la référence de fait du domaine |
| [CodeBurn](https://github.com/getagentseal/codeburn) | Outil local + appli bureau, ~12 k étoiles, actif (2026-12-19) | Coût par outil, modèle, projet, **branche git** et type de tâche (coder, déboguer, planifier) ; **comparaison de deux périodes** après un changement ; coût rapproché des PR (« Yield ») ; `codeburn optimize` liste le gaspillage (fichier relu à chaque tour, MCP jamais appelé, CLAUDE.md trop long) avec gain estimé, `--apply`, `undo`, puis `act report` vérifie le gain promis contre le gain réel | Lecture des fichiers de session de 37 outils ; tâche déduite du contenu de la session | `npx codeburn` (TUI), appli bureau signée, barre de menus macOS, `codeburn web` |
| [cost-xray](https://github.com/tigerless-labs/cost-xray) | Outil local, ~4,2 k étoiles, actif (2026-12-16) | Attribue le coût de chaque requête à sa source : prompt système, schéma de chaque outil, chaque serveur MCP, chaque appel `Read` ; occupation de la fenêtre de contexte ; MCP chargés mais jamais appelés | **Proxy local** qui capte le trafic réel vers l'API (Claude Code, Codex), estimateur de tokens, stockage dédupliqué ; ne voit que l'avenir, pas l'historique | Installateur `curl | bash`, TUI `cx` en descente (agent → projet → session → outil → appel) ; macOS et Linux seulement |
| [Token Optimizer](https://github.com/alexgreensh/token-optimizer) | Plugin Claude Code, ~3,4 k étoiles, actif (2026-12-20) | Audit guidé des configs, skills et mémoire inutiles ; `next` chiffre chaque changement en dollars par mois ; `apply-safe` ; compaction protégée ; note de qualité de session ; `route` conseille modèle et effort avant la tâche ; rapport d'économies hebdomadaire | Hooks automatiques, base SQLite locale (15 tables), compression des sorties | Même canal que le kit : plugin + **mod barre de statut** au-dessus du prompt, tableau de bord web, 4 langues |
| [TokenEconomizer](https://github.com/microsoft/TokenEconomizer) | Recherche Microsoft / UC Berkeley, ~9,5 k étoiles, actif (2026-12-18) | Mémorise les faits du dépôt (« micro-skills »), retire les outils jamais utilisés, détecte les boucles d'échec | Apprend des sessions passées ; mesuré sur SWE-Bench : 18 à 31 % moins cher sur 5 couples agent-modèle, réussite en hausse 4 fois sur 5 | Plugin multi-harnais (Claude Code, Codex, Copilot CLI…), une ligne par action ; ne tourne pas sous Windows (constat de la veille d'Anaël) |
| [rtk](https://github.com/rtk-ai/rtk) et [caveman](https://github.com/JuliusBrussee/caveman) | Compresseurs, ~90 k et ~128 k étoiles, actifs (déc. 2026) | rtk : compresse les sorties de 100+ commandes (tests, diffs, logs), `rtk gain` ; caveman : réponses plus courtes et lectures réduites, annonce 42,9 % de moins sur des sessions Claude Code (chiffre de l'auteur) | Proxy ou hook entre l'agent et le shell ; rtk vend une offre Pro de passerelle d'entreprise | Binaire Rust « installer et oublier » ; page de preuves avec intervalles de confiance chez caveman |
| [wshobson/agents](https://github.com/wshobson/agents) | Catalogue d'agents et plugins, ~44 k étoiles, actif (2026-12-14) | Agents avec alias de modèle (`opus`, `sonnet`, `haiku`) par rôle, portés sur 7 harnais ; évaluation de plugins | Source Markdown unique, adaptateurs générés par harnais ; workflows mesurés sur cas fixes, publiés avec intervalles de confiance | Marketplace Claude Code, matrice de compatibilité par harnais |

Aussi vu : [tokscale](https://github.com/junhoyeo/tokscale) (6 k, suivi multi-agents avec classement public), [claude-devtools](https://github.com/matt1398/claude-devtools) (4 k, arbre d'exécution des sous-agents avec tokens et coût, appli bureau).

## Ce qui distingue déjà le projet

- **Une méthode, pas seulement un compteur** : tous les concurrents mesurent ou compressent ; aucun ne prescrit une chaîne de rôles (Sonnet code, Haiku second avis, Opus revue) justifiée par des mesures de qualité de revue. C'est le cœur à garder.
- **Coût par story et par agent**, avec pic de contexte, nombre d'appels, expirations du cache et contrefactuel du TTL à 1 h : ni ccusage, ni CodeBurn, ni `/usage` ne descendent au niveau story ni ne testent un réglage « et si ».
- **Statistiques de cache des sous-agents** : le natif ne les donne que pour la conversation principale.
- **Empreinte carbone** (ImpactIA, EcoLogits) : absente chez tous les concurrents vus.
- **Bancs de re-mesure** à chaque sortie de modèle (`bancs/`, `/agent-cost-kit:new-model`) et règles déjà confrontées à 47 dépôts et 20 tests : seuls TokenEconomizer et caveman publient un protocole comparable.
- **Pilotage de run autonome** (`avancement-run`, mod `suivi-run`, `menage_run.py`) : aucun équivalent.
- **Windows d'abord** : cost-xray et TokenEconomizer ne tournent pas sous Windows.

**Recoupements avec Claude Code natif** :
- `/usage` (attribution par sous-agent et plugin, recommandations, touche `f`) recouvre une partie des conseils de `/cost-kit-install` sur le contexte fixe et l'usage courant de `mesurer-couts` pour un utilisateur seul.
- La ligne « Prompt cache » et le champ coût de la status line recouvrent une partie du mod `couts-session` pour la session principale. Le mod garde l'avantage du détail par sous-agent et du carbone : c'est cela qu'il faut mettre en avant.
- Le natif propose aussi « un seul modèle pour tous les sous-agents ». Le kit va plus loin avec un modèle par rôle.

**Écart de version repéré, puis infirmé** : la veille a lu `0.31.0` dans `.claude-plugin/plugin.json` sur une branche locale plus ancienne ; vérifié le 2026-12-20, `master` est en `0.31.1` dans les trois manifestes et le `CHANGELOG.md`, comme le tag `v0.31.1`. Rien à corriger.

## Pistes d'inspiration

Classées par rapport gain / effort, du meilleur au moins bon.

1. **Mesurer « avant / après » et vérifier la promesse** : une option `mesurer-couts --comparer <période A> <période B>` (ou avant / après la date de `/cost-kit-install`) qui affiche le coût par story des deux côtés et l'écart. Source : CodeBurn (*Compare periods*, `act report`). Gain : l'utilisateur voit son propre « 4 à 5 fois moins » au lieu de croire les chiffres du README, c'est la preuve directe de l'objectif. Effort **S** (les données par story existent déjà).
2. **Se brancher sur `/usage` au lieu de le refaire, et combler ses trous** : dans la doc et dans `couts-session`, renvoyer vers `/usage` et la touche `f` pour la session principale. Concentrer le kit sur ce que le natif ne fait pas : cache et coût des sous-agents, coût par story, contrefactuels, carbone. Source : Claude Code natif. Gain : moins de code à maintenir, pas de chiffres en double qui divergent, message plus net. Effort **S**.
3. **Audit chiffré et réversible du contexte fixe des sous-agents** : lister, par agent du kit, les skills, outils et MCP chargés mais jamais appelés, avec leur coût par appel, puis proposer une liste `tools:` resserrée, appliquée avec sauvegarde et annulation. Sources : cost-xray (MCP inutilisés), Token Optimizer (`next`, `apply-safe`), TokenEconomizer (élagage d'outils). Gain : la règle 4 (« réduire le contexte fixe ») devient automatique au lieu d'être un conseil. Effort **M**.
4. **Coût par PR fusionnée ou abandonnée** : relier le coût de chaque story à sa PR (déjà connue par `file_prs.py`) et isoler le coût des stories reprises ou abandonnées. Source : CodeBurn (*Yield*). Gain : montre où part l'argent sans livrer, au cœur du « sans perdre en qualité ». Effort **M**.
5. **Intervalles de confiance sur les chiffres de tête** : publier les gains du README (4 à 5 fois, 36 à 47 %, 28 à 30 %) avec leur intervalle et la taille d'échantillon, comme les bancs le permettent. Sources : caveman, TokenEconomizer, wshobson/agents. Gain : crédibilité face à des concurrents qui affichent 60 à 90 % de gains sans protocole. Effort **S** à **M**.
6. **Essai d'une seule commande, sans installer le plugin** : un `uvx` (ou `uv run` depuis l'URL du dépôt) qui lance `mesurer_couts.py` sur les transcriptions locales, sur le modèle de `npx ccusage`. Source : ccusage, CodeBurn. Gain : un visiteur voit son coût par agent en 30 secondes, puis adopte la méthode. Effort **S**.

À ne pas copier : la compression des sorties shell (rtk). La veille d'Anaël l'a mesurée à environ 2,7 % de gain sur son usage et l'a écartée.

## Sources

- https://code.claude.com/docs/en/costs
- https://github.com/ccusage/ccusage
- https://github.com/getagentseal/codeburn
- https://github.com/tigerless-labs/cost-xray
- https://github.com/alexgreensh/token-optimizer
- https://github.com/microsoft/TokenEconomizer
- https://github.com/rtk-ai/rtk
- https://github.com/JuliusBrussee/caveman
- https://github.com/wshobson/agents
- https://github.com/junhoyeo/tokscale
- https://github.com/matt1398/claude-devtools
- `gh search repos --topic <topic> --sort stars` pour les 9 topics (2026-12-20)
- Dépôt local `agent-cost-kit` (README, CHANGELOG, plugin.json) et `veille-agents-code/synthese/bilan.json` (verdicts rtk, TokenEconomizer)
