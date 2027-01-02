# Run autonome — plan et état

Fichier d'état de l'orchestrateur, à relire en premier après chaque `/clear`. Lu par `/agent-cost-kit:avancement-run`. À copier dans `_bmad-output/implementation-artifacts/run-autonome.md` (nom exact) avant la première story, puis tenu à jour après chaque étape. Règles, décisions, reports et recettes propres au run : dans ce fichier ou dans un fichier compagnon qu'il cite.

## Périmètre

| Périmètre | Epics | Note |
|---|---|---|
| Dans le run | Epics 1 à 3 | |
| Hors run | Epics 4 à 5 | raison |

Au plus 3 stories en développement à la fois, chacune dans son worktree.
Plafond global : 5 agents actifs à la fois sous Windows (développement, revue et rebase confondus), sauf limites propres au poste citées par le `CLAUDE.md` global (plafonds mesurés, mémoire), qui priment.

## Règles

- Types : `dev` (dev-story → second-avis → reviewer → intégration), `mixte` (code par l'agent, puis « attente humaine »), `humaine` (jamais confiée à un agent). ★ = story pivot, dev-story sur Opus.
- Deux stories du même écran ou du même fichier partagé (textes, CSS, API, routes) ne vont jamais dans la même vague. Découper tôt ces fichiers.
- Fichiers d'état du run (ce fichier, sprint status) : jamais dans une PR de story. L'orchestrateur les écrit dans un worktree sur la branche `chore/etat-run…` et les commite là (PR à part), sans les recopier à la racine : le panneau `suivi-run` et `avancement-run` trouvent seuls le dossier le plus récent entre la racine et ce worktree (`--etat <dossier>` ou `SUIVI_RUN_ETAT` pour en forcer un ; dès que le worktree a ces deux fichiers, le panneau s'active seul, même si la racine n'en a aucun). `.gitattributes` : `<chemin du fichier d'état> merge=union` (ajouts du journal) ; une ligne de table modifiée des deux côtés en ressort en double, à vérifier après la fusion.
- Quota : avant de lancer une story, lire `~/.claude/cost-kit/quota.json` (écrit par le mod `suivi-run`, pourcentages et heures seulement : `fenetres[]` avec `genre`, `pct`, `remise`, `epuisement`, `niveau` vert, jaune ou rouge, et `maj`). Trois cas :
  - **fenêtre rouge dont la `remise` n'est pas passée** : elle reste valable jusqu'à cette remise, quel que soit l'âge du fichier (un quota ne baisse pas avant sa remise). Ne pas lancer. Journaliser `blocked · quota <genre> <pct> %, remise <heure>` et notifier Anaël ; avancer sur ce qui ne consomme pas de quota (fusions déjà vertes, ménage), puis reprendre après la remise. **Rouge sans remise** (`remise` null, un `spend_limit` par exemple), fichier de moins de 10 min : ne pas lancer non plus, journaliser `blocked · quota <genre> <pct> %, remise inconnue`, notifier Anaël et relire le fichier toutes les 10 min (le mod le réécrit au moins toutes les 5 min tant qu'une fenêtre est rouge) ;
  - **fenêtre jaune, fichier de moins de 10 min** (d'après `maj`) : lancer seulement si l'`epuisement` estimé laisse au moins la durée médiane d'une story (50 min) ; `epuisement` null (pas d'épuisement estimé avant la remise) : lancer ;
  - **sinon** (fichier absent, illisible après une relecture 2 s plus tard, vert, ou jaune de plus de 10 min) : quota inconnu ou sain, lancer comme avant. Le fichier n'est pas écrit de façon atomique (`$.fs` n'a pas de renommage) : un JSON illisible se relit une fois après 2 s.
- Arrêts : le run ne s'arrête que pour une décision qui revient à l'utilisateur ou une ressource qu'il doit activer (Ollama, GPU, annotation humaine). Il le prévient par notification et avance en attendant sur ce qui n'en dépend pas.
- Réveil : toujours garder un signal de réveil (agent attendu, CI surveillée, ou minuterie `sleep 1200` en fond ; en `claude -p`, voir la règle `relancer_run.py` plus bas, où l'on attend ses agents en bloquant). Un sous-agent qui rend la main « en attente de sa tâche de fond » se relance tout de suite (3 h perdues le 2026-12-21).
- Contrats partagés (noms, constantes, formats) : décidés tôt, envoyés par message aux agents en cours et notés dans « Contrats partagés en cours ».
- Prompts de dev-story et de revue : nommer les tests garde-fous du dépôt et faire chercher (`grep`) dans `tests/` et `tools/` les textes ou fichiers modifiés. Une CI rouge sur un test oublié coûte un aller-retour d'environ 30 min.
- E2E : un seul à la fois, par une file d'attente ou un verrou réel (la consigne seule n'a pas suffi : jusqu'à 4 simultanés mesurés). Un E2E en échec est rejoué par le relecteur sur la branche principale seule avant d'être attribué à la story (4 échecs sur 4 préexistants au run HarnessLab de 2026-12) ; un échec préexistant devient un petit correctif à part.
- CHANGELOG commun : fragments par story (un fichier chacun) ou écriture à la release ; sinon il est en conflit à presque chaque rebase.
- Suite complète : pas en local pendant un run parallèle, la CI de branche la joue et sert de porte de fusion. Attente : `gh run watch <id> --interval 60`, jamais l'intervalle par défaut (plusieurs attentes simultanées épuisent le quota de l'API GitHub, erreur 403).
- Prompt de dev-story, story qui touche chemins, venv, sous-processus, mmap ou flottants : rappeler la liste de portabilité POSIX de l'agent (lien du venv, `realpath` de macOS, fichier projeté remplacé, déterminisme de BLAS) et, si WSL est disponible, demander les tests ciblés sous WSL avant le push.
- Revue : la branche est rebasée sur la principale avant le second avis et la revue (sur une base en retard, le second avis signale de faux « high »). Ne lancer une passe du reviewer qu'avec l'état de la CI de la branche dans le prompt (`gh run list --branch <branche> --limit 1`). CI en cours : attendre. CI rouge : corriger d'abord (dev-story, ou le reviewer avant de juger), revoir ensuite ; un échec remonté sans revue ne compte pas comme une passe. Toute CI rouge va au journal, même corrigée dans la foulée : `- AAAA-MM-JJ HH:MM · <story> · CI · rouge (<test>, <OS>) · <sha>`.
- Levée d'un point d'arrêt par l'utilisateur : elle ne lui retire pas les questions de protocole, de méthode ou de publication. L'orchestrateur ne tranche que les questions techniques ; les autres vont dans `decisions-a-confirmer.md`, à côté de ce fichier (une ligne par question : story, question, réponse proposée, statut), que l'utilisateur valide avant la fusion de la story concernée. Story en attente de cette validation : ligne `attente humaine` au journal, et le run avance sur le reste.
- Release : seulement après une CI verte de la branche principale sur le commit tagué (`gh run list --branch <principale> --commit <sha>`, puis `gh run watch <id> --interval 60`). CI rouge ou en cours : pas de tag ni de release.
- Fusion : empiler les branches revues ; la file de PR se fusionne par `scripts/file_prs.py`, à qui l'on passe les PR dans l'ordre où leur CI a passé (il les traite dans l'ordre reçu). PR empilée : recibler chaque PR fille sur la branche principale (`gh pr edit <n> --base <principale>`) avant de fusionner sa base, sinon GitHub ferme les PR filles. Journaliser `fusion` seulement après avoir vérifié `MERGED`. Après chaque fusion, la PR suivante est rebasée par un sous-agent Sonnet (conflits résolus en gardant les deux côtés, E2E rejoués ; environ 8 min).
- Fusion de la branche principale à conflits de fond (refusée aux sous-agents) : l'orchestrateur la lance, résout les fichiers d'état et le trivial, et confie la fusion en cours au reviewer (« étape 1 »).
- `git worktree prune` avant chaque lancement. Les worktrees ne sont supprimés qu'en fin de run. Clôture : après la dernière fusion, `scripts/menage_run.py` en simulation, puis `--appliquer` (ligne `ménage` au journal) ; branches distantes seulement avec `--distant`, liste montrée à Anaël.
- Capitalisation, à la clôture du lot : relever les lignes « Proposé pour REVIEW.md » des revues et les CI rouges du journal. Garder ce qui peut revenir et n'est pas déjà couvert par un test, puis ouvrir une seule PR sur `REVIEW.md`, fusionnée par l'utilisateur. 60 lignes au plus : à la limite, une règle nouvelle en remplace une moins utile.
- Run lancé par `scripts/relancer_run.py` : s'arrêter seulement en fin de vague, aucun agent en cours, puis Brief + ligne `ETAT:`. Les agents d'une vague partent dans un même message (appels parallèles et bloquants), jamais en arrière-plan : en `claude -p`, une notification d'agent arrivée après la fin du tour est perdue.
- Heure du journal : toujours prise par `date` au moment d'écrire, jamais devinée ; sans heure sûre, la date seule. `uv run python` sous Windows, jamais `python` nu.
- Récapitulatif demandé par l'utilisateur : partir du résultat attendu à la fin, remonter les epics du dernier au premier (ce que fait chacun, pourquoi il sert le résultat final, son état avec son chiffre clé), puis finir par ce qui reste, dans l'ordre, en gras ce qui revient à l'utilisateur. Langage clair, sans jargon de code.

## Spécificités Mistral Vibe

- État du run copié dans `_bmad-output/implementation-artifacts/run-autonome.md` (nom exact) et relu en premier après chaque `/clear`.
- Attente explicite du rapport de chaque sous-agent : le spawn rend la main immédiatement, sans attente l'orchestrateur avance sans le retour (essai de la story 1).
- Le worktree de la story est transmis dans le prompt du spawn : un sous-agent écrit hors du dossier de session sans approbation (essai de la story 1).
- Pas d'imbrication de sous-agents (consigne ; Vibe n'a pas de réglage de profondeur).
- Les skills user-invocable du plugin natif (`/file-prs`, `/relancer-run`, `/menage-run`, `/mesurer-couts`, `/avancement-run`, …) remplacent les commandes `/agent-cost-kit:*`.
- Notification d'Anaël par le hook `notification` du plugin (journal `PLUGIN_DATA/notifications.jsonl` + visuel sous Windows) aux arrêts réservés : approbation demandée, question posée, tour en échec.
- En run parallèle, la suite complète est jouée par la CI de branche, pas en local.
- Politique d'approbation du headless (`vibe -p`), vérifiée en vibe 3.2.3 : sans réponse possible, une demande d'approbation fait échouer le tour (constat 1) ; `--smart-approve` refuse les commandes dont il ne sait pas si elles écrivent, par exemple la lecture de `chemins.toml` par le shell (constat 2). Les skills lisent donc `chemins.toml` avec `read_file`.
- Décision d'Anaël (2026-12-13) : le run pilote se lance en `--auto-approve`, dans un clone dédié du dépôt (pas le dépôt principal, aucun worktree d'une autre session) ; les worktrees des stories sont créés sous ce clone, donc pas de `--add-dir`.
- `AGENT_COST_KIT_HOME` pointe vers une copie propre de `master` (worktree du clone dédié), jamais vers le dépôt principal ni vers le clone dont les stories modifient les scripts.
- Le run pilote headless (`--auto-approve`, décision d'Anaël ci-dessus) pousse ses branches et ouvre les PR (`gh pr create`), attend la CI verte (`gh run watch <id> --interval 60`), mais ne fusionne pas : Anaël fusionne. Pour ce run seulement, cette règle l'emporte sur les règles « Fusion » et « Clôture » ci-dessus (un run interactif, Claude Code ou Vibe, les suit telles quelles) : jamais de `gh pr merge`, `/file-prs` seulement en simulation (`--a-sec`, qui n'appelle ni merge ni rerun ; le script n'a pas de mode qui ouvre les PR), pas de `/menage-run` (il suit la dernière fusion). Aucun garde-fou technique ne l'impose (`--auto-approve` approuve aussi `gh pr merge`, et le jeton `gh` du poste a le droit de fusionner) : l'interdiction est écrite dans le brief du run.
- Le brief du run nomme en clair le chemin de la copie propre (même valeur que `AGENT_COST_KIT_HOME`) et l'interdiction de fusionner. Après le run, Anaël fusionne ; documentation, version, tag et release se font ensuite hors run, après son accord.
- Bornes toujours posées : `--time-limit` en secondes (sortie de code 3 au dépassement), seule borne réelle sous abonnement avec `--max-turns` quand on le pose ; `--max-price` (15 $ pour le run pilote, 2 $ pour une vérification) est posé aussi, mais n'agit qu'avec une clé API facturée (ci-dessous). `--auto-approve` est ignoré sans erreur si `enable_auto_approve` vaut `false` dans la configuration : vérifier avant de lancer qu'il n'est pas à `false` dans `~/.vibe/config.toml` (aucune commande `vibe config` ne montre la configuration effective ; `export.json` de `--output-dir` la consigne après coup).
- `--max-price` ne borne que les modèles qui ont un prix : sous abonnement (authentification par le trousseau), Vibe les compte tous à 0 $ et le plafond n'agit pas (vérifié le 2026-12-13, `cost_usd` 0,0 dans `export.json`, modèles de la grille compris). Le run se borne alors par `--time-limit` (et `--max-turns` s'il est posé), et son coût en équivalent API se mesure après coup (`mesurer_couts.py --vibe`). `--max-price` reste posé : il mord avec une clé API facturée.
- Lancement type (Git Bash ; `--prompt-file` suffit à lancer le mode headless) :

```
git clone <url-du-dépôt> <clone-dédié>            # ou, clone réutilisé : git -C <clone-dédié> fetch origin
git -C <clone-dédié> worktree add --detach <kit-propre> origin/master   # copie d'un run précédent : git -C <clone-dédié> worktree remove <kit-propre> d'abord
cd <clone-dédié>
AGENT_COST_KIT_HOME=<kit-propre> vibe --auto-approve --trust --max-price 15 --time-limit 28800 --output json --output-dir <dossier-export> --prompt-file <brief>
```

- Même lancement sous PowerShell (la variable reste posée pour la suite de la console) :

```
git -C <clone-dédié> fetch origin
git -C <clone-dédié> worktree add --detach <kit-propre> origin/master
Set-Location <clone-dédié>
$env:AGENT_COST_KIT_HOME = '<kit-propre>'; vibe --auto-approve --trust --max-price 15 --time-limit 28800 --output json --output-dir <dossier-export> --prompt-file <brief>
```

## Spécificités Google Antigravity

Section écrite avant le run pilote Antigravity, puis confrontée à lui (2026-12-14, 3 stories en 41 min, détail dans `docs/spec-0.29.1.md`) : chaque inconnue dit ce que le pilote a observé, une fois, sur un seul poste Windows ; ce qu'il n'a pas exercé reste une inconnue.

- État du run : même fichier que sous Claude Code et Vibe, `_bmad-output/implementation-artifacts/run-autonome.md` (nom exact, même format), relu en premier après chaque reprise. Le skill `avancement-run` du plugin lance le même `scripts/avancement_run.py` que la commande Claude Code (copié dans `plugins/antigravity/scripts/`) et lit donc ce fichier, sans variante.
- Skills du plugin natif utiles à un run (le run pilote, lui, se limite à `file-prs` en simulation et n'utilise pas `menage-run`, voir plus bas) : `story-workflow`, `avancement-run`, `file-prs`, `menage-run`, `mesurer-couts`, `bilan-tokens`, `orienter`, `audit-derive`. `relancer-run` n'existe pas sous Antigravity (le script `relancer_run.py` n'est pas embarqué).
- Chaîne par story : le workflow `workflows/story_chain.py` du plugin, lancé par `run_workflow` (`ScriptPath` sur le workflow, `Args` en JSON). Options réelles : `story` et `worktree` (requis, validé avant `dev-story`), `base_branch` (défaut `master`, validé avant `dev-story`), `dev_model` (défaut `Gemini Helium (Medium)` ; `flash` ou `inherit` possibles), `avec_second_avis` (booléen JSON, défaut `true`), `second_avis_model` (défaut `Gemini Helium (Medium)`), `reviewer_harnais` (défaut `auto` : appelle Claude Opus via `scripts/lancer_role.py --harnais claude --max-price 3.0` si `claude` est sur le `PATH` — chaîne **A1**, utilise le quota Claude — sinon repli explicite sur `antigravity` ; `claude` pour l'exiger sans repli ; `antigravity` pour éviter le quota Claude et rester en 100 % Gemini `R-AGY`), `reviewer_model` (défaut `inherit`, utilisé en mode `antigravity` ; `pro` est refusé par le workflow), `reviewer_claude_model` (défaut `opus`), `reviewer_claude_effort` (défaut `medium`), `reviewer_claude_max_price` (défaut `3.0`), `reviewer_time_limit` (défaut `1800`), `story_id` (optionnel, déduit du nom du worktree sinon et validé avant `dev-story`), `max_passes` (défaut `3`, borné entre 1 et 3 ; passes 2 et 3 limitées au diff du correctif précédent). `worktree` est un chemin absolu d'un worktree créé hors du dépôt, comme le demande la docstring du workflow. Au run pilote, trois worktrees hors dépôt (`<clone>-worktrees/<id>`) ont tout passé sans accroc sous Windows : workflow, tests `uv run`, `git push`, `gh pr create`, `gh run watch`. Raison du hors-dépôt, observée hors dépôt et non rejouée au pilote (aucun worktree n'y a été créé dans le dépôt) : un dossier `_worktrees/` non suivi dans le dépôt casserait `workspace="branch"` et `"share"` sous Windows.
- Second avis : réactivé par défaut sous Antigravity sur `Gemini Helium (Medium)` (mesuré à 0,20–0,29 $ en `R-AGY`/`A1`, 4× moins cher que `flash`).
- Reviewer : chaîne **A1** recommandée par défaut (`reviewer_harnais: "auto"`, Claude Opus 5.6 via `claude` CLI : `Q = 6` contre `13` en `R-AGY` ; relu en phase 7, `A1` reste derrière `R0` : 15 défauts contre 8, surcoût de +46 % / +26 % face à `R-AGY` accepté par Anaël, en répartissant sur le quota Claude Max ~0,3 %/relecture). En mode 100 % Antigravity (`R-AGY`, `reviewer_harnais: "antigravity"`, évite le quota Claude) : Neon Medium (`inherit`) pour les stories simples, Carbon Medium ou session Claude Opus 5.5 pour une story à risque (en surveillant le bucket tiers `Claude and GPT models`, beaucoup plus serré que Claude Max).
- Approbations et sandbox : au run pilote, dans le sandbox par défaut, `git fetch origin` et `git worktree add` échouent (`.git/` non inscriptible : `Permission denied` sur `FETCH_HEAD` et `refs/heads/…`). Lancées avec `BypassSandbox: true`, ces commandes passent, et aucune action du run (terminal, `run_workflow`, `git push`, `gh pr create`, `gh run watch`) n'a demandé de confirmation : la session sans humain n'est jamais restée bloquée. Le brief nomme donc le clone dédié et demande `BypassSandbox: true` pour les commandes `git` qui écrivent dans `.git/`. Non exercé : une écriture hors du clone et du dossier des worktrees.
- Pas de fusion par le run pilote : il pousse ses branches, ouvre les PR (`gh pr create`) et attend la CI verte (`gh run watch <id> --interval 60`), mais ne fusionne jamais : Anaël fusionne. `file-prs` seulement en simulation (`--a-sec`), pas de `menage-run`. Aucun garde-fou technique ne l'impose : l'interdiction est écrite dans le brief du run.
- Bornes : `story_chain.py` n'a ni borne de durée ni borne de coût ; sa seule borne est `max_passes` (passes de reviewer). Le run pilote n'a trouvé ni plafond de prix ni plafond de durée côté Antigravity (pas d'équivalent connu de `--max-price` et `--time-limit` de Vibe) et n'en a atteint aucun : 41 min et 2,78 $ en équivalent API pour 3 stories. Les seules bornes sont `max_passes` et les interdits du brief ; un run plus long se découpe en briefs plus courts. Le coût se mesure après coup : `mesurer_couts.py --antigravity --projet .` (skill `mesurer-couts`).
- Quota Google AI Pro : observation d'un essai (pas une mesure du dépôt, à confirmer au run pilote) : 3 revues Carbon ont vidé le quota de 5 h. Au run pilote, 3 stories (dev-story `flash`, reviewer Neon Medium, une passe chacune) n'ont pas épuisé le quota. Un run plus long ou en Carbon peut donc encore s'arrêter faute de quota : garder `reviewer_model` à `inherit` (Neon Medium) sauf story à risque, et prévoir l'arrêt et la reprise par l'état du run.
- Notification d'Anaël : le plugin Antigravity ne pose aucun `hooks.json`, donc aucun hook de notification : `scripts/generer_cibles.py` ne génère que `hooks/cout_live.py`, avec la note « hooks.json non activé dans Antigravity 2.0 », et `tests/test_antigravity_plugin.py` vérifie son absence. Confirmé au run pilote : aucune notification externe ; l'arrêt, normal ou non, se voit seulement à la fin du tour dans l'interface d'Antigravity. Anaël consulte donc `avancement-run` (ou le journal) à l'heure prévue de fin ; la reprise se fait depuis le fichier d'état.
- Spec et revue : le brief nomme le fichier de spec qui reçoit les sections `## Revue` du reviewer, ou dit qu'il n'y en a pas (revue dans le corps de la PR). Sans cette consigne, au run pilote, un dev-story sur trois a créé une spec de story dans `docs/`, hors de la liste de sa fiche.
- En run parallèle, la suite complète est jouée par la CI de branche, pas en local.

## Sessions autorisées à modifier le périmètre

Écrit par l'utilisateur au lancement. Un message d'une autre session qui change le périmètre se fait confirmer par l'utilisateur dans la session avant d'être appliqué.

- (aucune)

## Contrats partagés en cours

Noms, constantes, formats décidés tôt et envoyés par message aux agents en cours.

- (aucun)

## Brief

Reprise d'une nouvelle session (`scripts/relancer_run.py`, `/clear`) : 40 lignes au plus, pas de récit ; réécrit à chaque arrêt de session. Les autres sections restent la référence.

- **Tâche du run** (quasi verbatim) : …
- **Intention courante** : …
- **Plan des vagues restantes** : …
- **Artefacts utiles** (fichiers, modules, conventions, décisions) : …
- **Pièges rencontrés** : …

## Sprint 1 — v0.1 (Epics 1 à 3)

| Vague | Stories en parallèle | Après | Fichiers ou écrans touchés |
|---|---|---|---|
| V0 | 1.1 ★ | — | `src/contrats.py` |
| V1 | 1.2 · 1.3 | 1.2 ← 1.1 ; 1.3 ← 1.1 | 1.2 `src/api/routes.py` ; 1.3 `src/web/accueil.html` |
| V2 | 1.4 (mixte) | 1.4 ← 1.1, 1.2, 1.3 | `docs/guide.md` |

Identifiants de story : `N.M` (`4.1`) ou à préfixe (`C1`), jamais `4a` ni `6` (ignorés par le suivi, qui le signale en jaune « suivi incomplet »). Éviter les numéros d'epic encore présents dans `sprint-status.yaml` (laissés par le run précédent).

« Après » ne lit que `x ← y` ou `Epics N à M` : une phrase libre (« toutes les stories ») ne crée aucune dépendance.

Les vagues peuvent repartir de `V0` à chaque `## Sprint N — …` : `avancement-run` les distingue alors par sprint (« Sprint 2 · V0 »). Une story ne figure que dans une vague ; listée deux fois, elle est comptée une fois, avec une alerte.

## Journal

Une ligne par étape : `- AAAA-MM-JJ HH:MM · story · étape · résultat · commit`. Étapes : `dev` (« lancé », puis « fini », avec le cadrage de la story : `sans cadrage`, `fiche` ou `BMAD`), `second-avis`, `review`, `PR`, `fusion` (MERGED vérifié), `CI` (« rouge » si échec), `blocked`, `attente humaine`, `décision`, `report`, `clôture` (story terminée sans PR, par exemple poussée sur main : `- 2026-11-06 18:00 · 3.6 · clôture · terminée sans PR (raison) · abc1234`), `ménage` (ménage de fin de run, colonne story `run`). Une story est terminée quand sa PR est fusionnée, ou à sa ligne `clôture`.

- 2026-10-19 09:00 · 1.1 · dev · lancé (dev-story Opus, worktree) · —
- 2026-10-19 09:40 · 1.1 · dev · fini, 61 tests verts · abc1234
- 2026-10-19 09:45 · 1.1 · second-avis · 1 medium, 3 low · —
- 2026-10-19 10:05 · 1.1 · review · 1 medium corrigé · def5678
- 2026-10-19 10:10 · 1.1 · PR · #104 ouverte · def5678
- 2026-10-19 10:30 · 1.1 · CI · verte sur les trois OS · def5678
- 2026-10-19 10:35 · 1.1 · fusion · #104 fusionnée, MERGED vérifié · 0a1b2c3
