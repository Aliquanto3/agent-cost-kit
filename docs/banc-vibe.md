# Banc léger de calibration Vibe (0.28.0, story 5)

Protocole de calibration de la grille modèle×effort de Vibe. Les runs ont été joués le 2026-12-12 sur le poste d'Anaël, CLI `vibe 3.2.3` présent, après accord sur le devis (plafond relevé à 40 $ le 2026-12-12 — voir « Écarts au protocole figé » pour les trois écarts d'exécution).

## Objet et limites

- Caler la grille provisoire modèle×effort de la 0.28.0 (`docs/spec-0.28.0-vibe.md`, « Grille provisoire »), par quatre duels, un par rôle.
- 4 stories du corpus, un seul auteur de corpus, **un seul essai par cellule**, pas d'intervalle de confiance : la sortie est marquée « indications, pas preuves ». `bancs/README.md` exige **au moins 3 essais par cellule avant de changer un réglage** : ce banc n'en fait qu'un, donc **il ne reclasse pas la grille**. Les résultats sont des indications consignées dans la section Résultats ; la décision de reclassement — la seule qui réécrirait les alias de `config.toml` (`GRILLE` de `scripts/installer_vibe.py`), jamais les TOML des agents — est reportée au banc complet (≥ 3 essais par cellule, ouverture type T13). Conséquence : ce banc ne pourra affirmer aucune supériorité d'une candidate, aucun taux de détection, aucun reclassement ; il ne pourra qu'écarter une candidate (seuil ci-dessous).
- Le banc ne touche jamais aux fichiers agents.

## Corpus

4 stories de `bancs/corpus.json`, 12 fiches retenues de `bancs/verite-terrain.json` (13 au fichier : la fiche f13 porte sur `frugal-9-4`, écartée), deux dépôts, specs de 55 à 107 lignes :

| Story | Dépôt | Base | Fiches | Pourquoi |
|---|---|---|---|---|
| `usine-6-11` | usine-migration-jira-demo | `962ff545` | f01–f03 | 3 fiches, spec courte (57 l.) |
| `usine-6-12` | usine-migration-jira-demo | `962ff545` | f04–f08 | 5 fiches, le plus gros oracle reviewer |
| `usine-6-13` | usine-migration-jira-demo | `962ff545` | f09–f10 | 2 fiches, thème observabilité |
| `frugal-9-3` | frugal-ai-workbench | `7001b34` | f11–f12 | 2 fiches, second dépôt, spec longue (107 l.) |

Écartées : `frugal-9-1` (aucune fiche) et `frugal-9-4` (1 fiche, 122 l.) pour alléger le banc.

Rejeu sous Vibe : clone jetable sans remote du dépôt concerné, checkout de la `base`, puis spawn avec le chemin absolu du worktree passé dans le prompt, en headless `vibe -p --trust --add-dir <worktree>`. `--add-dir` est l'option prévue par l'essai de la story 1 pour le headless (`vibe -p`, où aucune approbation ne peut être demandée) : elle est **à confirmer au premier `vibe -p`** (run pilote, story 7) ; si elle n'existait pas, le banc s'arrêterait sur le poste d'Anaël et le point reviendrait au run pilote — la jouabilité du protocole n'en dépend pas.

## Quatre duels

Un duel par rôle, une passe de chaîne complète (orchestrateur + `dev-story` + `second-avis` + `reviewer` + `lookup`) par candidate et par story, même corpus, **un essai par cellule**. Seul l'alias du rôle testé change ; le reste de la chaîne reste sur la grille courante. Aucun reclassement n'est décidé sur ce banc (voir Objet et limites) ; au banc complet, il ne changerait que l'alias de `config.toml`, jamais les TOML des agents.

| Duel | Rôle | Titulaire | Candidate | Mesuré |
|---|---|---|---|---|
| 1 | `dev-story` | mistral-large-4-0 / medium (`cost-kit-dev`) | zai-glm-5-3 / high | oracles de la story, reprises, fiches restantes, coût par story |
| 2 | `reviewer` | mistral-large-4-0 / high (`cost-kit-review`) | zai-glm-5-3 / max | **fiches corrigées et constats vérifiés** (contre-revue indépendante, ci-dessous), coût par story |
| 3 | `second-avis` | zai-glm-5-3-flash / high (`cost-kit-avis`) | deepseek-v4-1-flash-1017 / high | constats repris en revue, fiches restantes, coût par story |
| 4 | `lookup` | zai-glm-5-3-flash / low (`cost-kit-lookup`) | deepseek-v4-1-flash-1017 / off — `off` accepté par ce modèle (spec 0.28.0, « Ce que Vibe n'a pas » : deepseek prend `off/low/high/max` ; refusé seulement sur `zai-glm-5-3-flash`) | réponses correctes, coût par story |

## Oracles et critères — fixés avant les runs (2026-12-11)

Cette section est datée du 2026-12-11 et ne changera plus avant les runs.

Oracles, par story et par essai :

- réussite aux oracles de la story : tests ciblés puis suite complète dans le clone (`uv run --no-project --with pytest python -m pytest tests -q --tb=short`), rc 0 ;
- contrôle rapide du projet (`uv run --no-project python .claude/cost-kit/controle_rapide.py` s'il existe), rc 0.

Contre-revue indépendante, par story, par candidate et par duel : après chaque passe, une lecture seule applique `bancs/consigne-contre-revue.md` au diff livré, sur un modèle fixe hors rôle `reviewer` du duel (`deepseek-v4-1-flash-1017 / high`). Elle juge, pour chaque fiche applicable de `bancs/verite-terrain.json` de la story, si elle est encore présente dans le code livré (comptage comme `bancs/noter.py` : présente/absente par fiche), et liste les défauts nouveaux medium+ certains. **La qualité ne se mesure jamais avec la revue du setup testé** (règle de `bancs/README.md`) : la section « Revue » du reviewer du duel ne sert qu'à y compter ses constats, pas à noter la qualité.

Critères, relevés par story et par duel :

| Critère | Comment |
|---|---|
| Réussite aux oracles | nombre de stories au vert sur 4 |
| Fiches corrigées | fiches applicables de `bancs/verite-terrain.json` présentes avant la passe et absentes après (constatées par la contre-revue indépendante) |
| Constats vérifiés du reviewer | comptés par story dans la section « Revue » ; un constat est **vérifié** quand sa preuve est `rejouee` (test ou commande exécuté, résultat consigné) ou `lue` (défaut vérifié à la lecture du code) — le vocabulaire `preuve` de `verite-terrain.json` ; `rapportee` ou `nonconf` compte comme signalé, non comme vérifié |
| Fiches manquées (duel 2) | une fiche applicable laissée présente après la revue et jamais signalée par le reviewer compte comme un défaut non trouvé (malus) |
| Reprises | cycles de correction après retour du reviewer |
| Coût par story | équivalent API, par `plugins/couts-session/donnees/tarifs.json` (vérifié le 2026-12-10), via `mesurer_couts.py --vibe` — **second critère, jamais le premier** |

Seuil de décision (chiffré), sur les 4 stories et un seul essai par cellule :

- **écart d'une candidate** — seule décision que ce banc peut prendre : oracles moins bons que ceux du titulaire, ou (duel 2) plus de fiches laissées présentes et non signalées que la chaîne titulaire, ou coût du duel qui porte le total des quatre duels au-delà du plafond global (40 $, décision du 2026-12-12) : le plafond est un plafond de banc, pas un plafond par duel. Un reviewer qui rate des fiches (≥ 2 fiches applicables laissées présentes et jamais signalées) **ne peut pas être retenu, quel que soit son coût** : aucun reviewer aveugle.
- **classement indicatif seulement** (pas de reclassement de la grille sur un seul essai, règle des 3 essais de `bancs/README.md`) : on préfère la candidate si, sur les 4 stories, **au moins aussi bonne et moins chère** : oracles au vert sur au moins autant de stories, au moins autant de fiches corrigées et de constats vérifiés, pas plus de reprises, et coût total du duel inférieur d'au moins 20 % (≤ 80 % du coût du titulaire) ; **ou nettement meilleure pour un surcoût plafonné** : au moins 2 fiches de plus corrigées (ou un défaut medium+ certain de plus trouvé en contre-revue indépendante) pour un surcoût plafonné à +25 %. À qualité égale, la moins chère gagne : le coût tranche en second, jamais en premier.

Sinon le titulaire reste (indication). La gratuité éventuelle de l'offre Vibe est notée à part, jamais mêlée au critère de coût.

Sondes annexes, hors critère : cache des sous-agents observable, coût des titres/suggestions selon `utility_models` posé ou non, effet d'`agent_max_output_tokens`.

## Commandes

Le CLI `vibe` doit d'abord être installé (absent du PATH sur le poste de préparation). Un essai en headless :

```
vibe -p --trust --add-dir <worktree> "<prompt de spawn de la chaîne complète ; le chemin du worktree est <worktree>>"
```

(`--add-dir` à confirmer au premier `vibe -p`, run pilote story 7 — voir Corpus.)

Contre-revue indépendante d'une passe, en lecture seule, modèle fixe hors duel :

```
vibe -p --trust "<lis <dépôt>/bancs/consigne-contre-revue.md et applique-la exactement ; worktree : <worktree> ; dis pour chaque fiche de bancs/verite-terrain.json de la story si elle est encore présente>"
```

Mesure de l'essai (équivalent API, agrégation par agent) :

```
uv run --no-project python scripts/mesurer_couts.py --vibe --projet <worktree> --out mesures/banc-vibe/<duel>/<story>
```

Dépouillement : `agents.csv`, `arbres.csv` et `resume.md` par essai (noms vérifiés dans `scripts/mesurer_couts.py`), coût par agent et par modèle ; synthèse dans la section Résultats ci-dessous.

## Devis

Hypothèse de tokens par story et par rôle (chaîne complète), étayée par les références datées de `bancs/README.md` (2026-11-10/11 : chaîne complète du kit 1,18 à 1,60 $ par story aux tarifs Sonnet/Opus/Haiku ; reviewer 0,95 à 1,45 $ ; développement 0,33 à 0,60 $ ; second avis 0,03 $ ; vérification 0,17 $) converties en tokens à ces tarifs. Borne haute : aucune lecture de cache décomptée.

| Rôle | Entrée (k tok) | Sortie (k tok) |
|---|---|---|
| Orchestrateur (session) | 120 | 10 |
| `dev-story` | 200 | 12 |
| `reviewer` | 150 | 8 |
| `second-avis` | 150 | 4 |
| `lookup` | 30 | 3 |
| Contre-revue indépendante (lecture seule) | 120 | 6 |

Prix équivalent API par million de tokens (`tarifs.json`, vérifié le 2026-12-10) : mistral-large-4-0 (entrée `mistral-large-4`) 0,70 $ / 2,10 $ ; zai-glm-5-3 1,40 $ / 4,40 $ ; zai-glm-5-3-flash 0,15 $ / 0,50 $ ; deepseek-v4-1-flash-1017 0,30 $ / 1,20 $.

Sessions : 8 passes de chaîne par duel (4 stories × 2 candidates), 32 au total, **plus 32 contre-revues indépendantes** (1 par story × par candidate × par duel) : **64 sessions au total**. Coût estimé d'une passe titulaire : 0,42 $ par story, 1,69 $ par duel. Coût d'une contre-revue (120 k entrée / 6 k sortie sur deepseek-v4-1-flash-1017) : 0,036 $ + 0,007 $ ≈ 0,04 $.

| Duel | Passes | Contre-revues | Coût estimé (équivalent API) |
|---|---|---|---|
| 1 dev-story | 8 | 8 | 4,05 $ + 0,35 $ = 4,40 $ |
| 2 reviewer | 8 | 8 | 3,87 $ + 0,35 $ = 4,22 $ |
| 3 second-avis | 8 | 8 | 3,48 $ + 0,35 $ = 3,83 $ |
| 4 lookup | 8 | 8 | 3,41 $ + 0,35 $ = 3,76 $ |
| **Total** | **32** | **32** | **14,81 $ + 1,39 $ ≈ 16,20 $** |

Fourchette : 8 à 16 $ selon la part d'entrée relue en cache. **Plafond : 40 $** (décision d'Anaël du 2026-12-12, équivalent API, tous les coûts du banc compris : passes, contre-revues, sondes et orchestration ; le devis proposait 28 $, relevé à 40 $ pour couvrir la contre-revue dédoublée et les sessions plus longues que l'hypothèse). Au-delà, arrêt du banc et retour à Anaël avant de continuer.

### Coût réel remesuré au kit d'`origin/master` (2026-12-12)

Les sept cellules ont été mesurées avec un worktree propre d'`origin/master` (`mesurer_couts.py --vibe`, `VIBE_HOME` = home de la cellule pour que les alias `[[models]]` soient ceux de la cellule), **sans reprix à la main**. Le premier passage avait employé le dossier principal du kit, resté sur `ff5fc51` avec des modifications non commitées : il comptait chaque complétion deux fois (le journal unifié échoit chaque appel) et n'avait pas le prix du flash, d'où des coûts à peu près doublés. **Seuls les chiffres ci-dessous et ceux de la section Résultats font foi.**

Cellule de référence (duel 1, titulaire, `usine-6-11`) : chaîne 0,86 $, contre-revues 0,13 $.

| Agent (modèle) | Appels | Pic de contexte | Coût |
|---|---|---|---|
| orchestrateur (deepseek-v4-1-flash-1017) | 4 | 29 k | 0,025 $ |
| `dev-story` (mistral-large-4-0 / medium) | 63 | 101 k | 0,500 $ |
| `second-avis` (zai-glm-5-3-flash / high) | 38 | 48 k | 0,068 $ |
| `reviewer` (mistral-large-4-0 / high) | 50 | 63 k | 0,267 $ |
| `lookup` (zai-glm-5-3-flash / low) | 2 | 4 k | 0,001 $ |
| contre-revue après développement (deepseek-v4-1-flash-1017 / high) | 19 | — | 0,059 $ |
| contre-revue après revue (deepseek-v4-1-flash-1017 / high) | 23 | — | 0,069 $ |
| **Cellule** | **199** | | **0,99 $** |

Le devis tablait sur 0,42 $ par passe titulaire et 0,04 $ par contre-revue : la cellule coûte 0,99 $, deux fois et demie le devis. La cause n'est pas le prix mais le **volume relu** : 63 appels de `dev-story` portent 8,9 M de lectures de cache (pic de contexte 101 k), et 50 appels de `reviewer` 4,3 M. À 0,07 $/M la lecture de cache est bon marché, mais le nombre d'appels la fait peser.

### Coût réel par rôle (2026-12-12)

Une ligne par modèle et par rôle, mesurée sur les sept cellules complètes :

| Modèle | Rôles | Appels par agent | Coût par agent |
|---|---|---|---|
| mistral-large-4-0 | `dev-story` et `reviewer` | 18 à 74 | 0,167 à 0,669 $ |
| zai-glm-5-3 | `dev-story` (candidate du duel 1) | 84 | **1,300 $** |
| zai-glm-5-3 | `reviewer` (candidate du duel 2) | 53 | **0,901 $** |
| zai-glm-5-3-flash | `second-avis` et `lookup` | 2 à 38 | 0,001 à 0,068 $ |
| deepseek-v4-1-flash-1017 | orchestrateur, `second-avis` de la candidate du duel 3 et `lookup` de la candidate du duel 4 | 4 à 22 | 0,007 à 0,087 $ |
| deepseek-v4-1-flash-1017 | contre-revue indépendante | 19 à 52 | 0,059 à 0,125 $ |

`dev-story` et `reviewer` partagent le même modèle, donc le même tarif : le tableau les regroupe et la moyenne porte sur les deux rôles. À eux deux, ils pèsent **86 à 96 % du coût de la chaîne** dans les sept cellules. Le reste — orchestrateur, `second-avis`, `lookup` — tient sous 0,11 $ par cellule.

### Total dépensé (2026-12-12, fin de banc)

| Poste | Coût |
|---|---|
| Sept cellules complètes (chaînes et contre-revues, kit de `origin/master`) | 8,03 $ |
| Cellule du duel 1 candidate, interrompue (mesurée session par session : `dev-story` 1,30 $, `reviewer` 0,08 $) | 1,40 $ |
| Deux cellules du duel 2 relancées après 6 min (dossier d'essai réutilisé, remise à zéro corrigée depuis) | ≈ 0,2 $ |
| Premier essai de cellule, bloqué par l'approbation puis supprimé avant mesure | ≈ 0,3 $ (non mesuré) |
| Sondes (approbation, arrêt de la file) | ≈ 0,02 $ |
| Orchestration (session Vibe du banc, `mesurer-couts --session`) | 1,37 $ |
| **Total engagé** | **≈ 11,3 $** |

Sous le plafond de 40 $ et sous le seuil d'alerte de 35 $. Deux incidents d'exécution, consignés : l'arrêt de la file a d'abord tué trois chaînes en cours (≈ 2,5 $ de travail partiel perdu, corrigé depuis par un fichier `ARRET` lu entre deux cellules, vérifié sur sonde) ; deux cellules du duel 2 ont ensuite repris les clones d'un essai interrompu, arrêtées à 6 min et relancées avec une remise à zéro systématique du dossier de cellule. La chaîne interrompue du duel 1 n'est pas mesurable d'un bloc par le kit de `origin/master` (horodatages mêlés dans une session tuée : `TypeError` sur la comparaison de dates) ; son coût est relevé session par session.

### Projections abandonnées

La projection initiale (≈ 68 $ pour 32 passes et 64 contre-revues) et la variante à deux stories (≈ 42 $) n'ont pas été suivies : la décision du 2026-12-12 ramène le banc à **une story par duel**, `usine-6-11`, soit 8 cellules ; la candidate du duel 1 est écartée sur coût sans être rejouée, ce qui laisse 7 cellules jouées. `usine-6-12`, `usine-6-13` et `frugal-9-3` sortent du banc : aucune conclusion ne porte sur elles ni sur le second dépôt. Le protocole des duels, les candidates et les oracles ne changent pas.

## Duel optionnel 5 — le second avis corrige (hypothèse, hors devis)

Piste relevée par Vibe le 2026-12-12 sur la PR #67 (story de 3 fichiers au plus) : le second avis (flash) avait trouvé seul les deux défauts réels pour moins cher que la revue, le reviewer servant surtout à corriger. Hypothèse : sur ce format de story, faire porter les corrections au second avis et garder le grand modèle pour l'arbitrage final seulement.

- **Variante** : `second-avis` sur `cost-kit-avis` avec outils d'édition, qui corrige ses constats medium ou plus, puis `reviewer` (`cost-kit-review`) en lecture seule, qui arbitre : accepte, rejette ou signale. L'agent de la variante n'existe que pour le banc (TOML posé dans un `VIBE_HOME` temporaire), jamais livré par le kit.
- **Titulaire** : la chaîne courante (second avis en lecture seule, reviewer qui corrige).
- **Corpus** : les stories du corpus à 3 fichiers source au plus ; mêmes oracles et même contre-revue indépendante que le duel 2.
- **Écart de la variante** : un défaut medium ou plus de plus laissé présent (fiches ou contre-revue), ou un correctif qui ne traite qu'une partie du constat. Le coût ne départage qu'à qualité égale, comme ailleurs.
- **Risques suivis** : correctif minimal qui oublie des cas (constaté sur les modèles légers en développement, `bancs/README.md`) ; perte de l'indépendance de la relecture, si l'arbitre ne relit plus les correctifs d'un œil neuf.
- **Coût** : environ 4 $ (8 passes et 8 contre-revues, ordre de grandeur des duels ci-dessus), **hors devis et hors plafond de 40 $** ; lancé seulement sur accord d'Anaël, après les quatre duels. Avant de le lancer, relever par `mesurer-couts` l'écart réel entre second avis et revue sur une story déjà jouée : s'il ne dépasse pas quelques centimes, le duel ne vaut pas son coût.

## Écarts au protocole figé (2026-12-12)

Trois écarts d'exécution, tous constatés avant le premier résultat, appliqués à toutes les cellules à l'identique ; aucun ne touche le critère de qualité ni la comparaison entre candidates. Plus deux constats, qui ne changent rien au déroulé.

1. **`--auto-approve` au lieu de `--trust` seul.** En headless, `--trust` ouvre le dossier mais le callback d'approbation continue de refuser aux sous-agents `git checkout/add/commit` et toute exécution (`uv`, `pytest`, `ruff`) : la première cellule a rendu un `dev-story` bloqué, sans commit, réduit aux commandes read-only (`ls`, `cat`, `grep`, `find`, `echo`, `head`, `git status/log/diff`). Sonde à 0,01 $ : les mêmes consignes passent avec `--trust --auto-approve` (branche créée, fichier écrit, commit `22357d8`) et sont refusées sans. L'invocation retenue est donc `vibe -p --trust --auto-approve --max-price 4.0`, plus un `VIBE_HOME` jetable par cellule.
2. **Oracle joué avec l'environnement du projet.** La commande figée `uv run --no-project --with pytest python -m pytest tests -q --tb=short` ne peut pas rendre rc 0 sur un dépôt à dépendances : sur `usine-migration-jira-demo` à la base `962ff545`, 99 erreurs de collecte, `ModuleNotFoundError: No module named 'polars'` puis `'usine'`. Jouée telle quelle, elle aurait rendu rc ≠ 0 dans **toutes** les cellules et n'aurait rien mesuré. Le critère figé est tenu (« tests ciblés puis suite complète dans le clone, rc 0 »), la commande devient `uv sync` puis `uv run pytest tests -q --tb=short`. Le contrôle rapide `.claude/cost-kit/controle_rapide.py` n'existe que dans `frugal-ai-workbench` ; dans `usine-migration-jira-demo`, il est absent et compté absent.
3. **Contre-revue dédoublée.** Le protocole figé prévoit une contre-revue par story et par candidate (32 au total). Compter les **fiches corrigées** — fiches présentes avant la passe et absentes après — exige l'état *avant* la revue : chaque cellule reçoit donc deux contre-revues en lecture seule, même modèle fixe (`deepseek-v4-1-flash-1017` / `high`), même consigne — une sur l'état du développement (diff `base..SHA du développement`, consigné dans `.banc-dev-sha` par l'orchestrateur), une sur l'état livré (`base..HEAD`). 64 contre-revues au lieu de 32 ; le devis est revu ci-dessous.

Constat, hors déroulé : le protocole supposait le CLI `vibe` absent du PATH. Il est présent (`vibe 3.2.3`) et les runs ont été joués ; `--add-dir` existe bien, comme l'essai de la story 1 le prévoyait, mais ne sert pas ici (chaque cellule tourne dans son clone, `--workdir` implicite par le répertoire courant). Le modèle de la session racine reste celui de `config.toml` (`deepseek-v4-1-flash-1017`), identique dans toutes les cellules ; seul l'alias du rôle testé change, dans un `VIBE_HOME` jetable.

Mesure des coûts : premier passage au dossier principal du kit, resté sur `ff5fc51` et modifié localement ; tout a été remesuré depuis un worktree propre d'`origin/master`, `VIBE_HOME` = home de la cellule. Les défauts du premier passage (appels comptés deux fois, `zai-glm-5-3-flash` sans tarif, sessions filles sans modèle) n'existent pas dans le kit de `origin/master` : ils sont corrigés à la source, pas contournés ici.

## Résultats

« indications, pas preuves » : **une seule story** (`usine-6-11`, 3 fiches), un seul auteur de corpus, **un essai par cellule**, pas d'intervalle de confiance. La grille n'est pas reclassée (règle des 3 essais par cellule de `bancs/README.md`) ; la candidate du duel 1 est écartée sur coût sans mesure de qualité (décision d'Anaël). Sept cellules jouées, même clone jetable sans remote, même prompt de chaîne, mêmes oracles. Toutes les suites complètes sont vertes (2 840 à 2 855 tests, 306 à 491 s) et aucune cellule n'a eu besoin de plus d'une passe de revue, sauf le duel 2 titulaire (2 passes).

### Cellules jouées

| Duel | Candidate | Oracle | Passes | Fiches corrigées | Fiches présentes après | Constats relevés (Important/Nit/Pré-existant) | dont vérifiés | Défauts medium+ en contre-revue | Coût de la cellule |
|---|---|---|---|---|---|---|---|---|---|
| 1 | titulaire | vert | 1 | 0/3 | f01, f03 | 4 (0/3/1) | 3 | 2 | 0,99 $ |
| 2 | titulaire | vert | 2 | 0/3 | f01, f03 | 5 (1/4/0) | 5 | 2 | 1,04 $ |
| 2 | candidate | vert | 1 | 0/3 | f01, f03 | 6 (1/5/0) | 6 | 1 | 1,68 $ |
| 3 | titulaire | vert | 1 | 0/3 | f01, f02, f03 | 5 (2/3/0) | 4 | 3 | 0,94 $ |
| 3 | candidate | vert | 1 | 0/3 | f01, f03 | 10 (5/5/0) | 7 | 2 | 1,42 $ |
| 4 | titulaire | vert | 1 | 0/3 | f01, f03 | 5 (2/3/0) | 4 | 1 | 0,98 $ |
| 4 | candidate | vert | 1 | 0/3 | f01, f03 | 4 (2/2/0) | 3 | 1 | 0,98 $ |

Les deux colonnes de constats se lisent ainsi : **« Constats relevés »** compte toutes les lignes de la section `## Revue` portant une étiquette, et la parenthèse en donne la répartition *Important / Nit / Pré-existant* — elle s'additionne donc au total ; **« dont vérifiés »** compte, parmi ces mêmes lignes, celles dont la preuve est citée (`chemin:ligne`, preuve `lue`) ou rejouée (test ou commande exécuté), au sens de la section Oracles et critères. C'est un sous-ensemble, pas un second total.

Aucune fiche n'a été corrigée par une revue : `f02` était déjà absente du développement relu dans six cellules sur sept (elle ne mesure donc rien), et `f01` comme `f03` restent présentes partout. La colonne « défauts medium+ en contre-revue » vient de la contre-revue indépendante (lecture seule, `deepseek-v4-1-flash-1017` / `high`, hors des rôles des duels) : elle juge le code livré, pas la revue du setup testé.

### Comparaison par duel

Le rôle testé est comparé **sur son propre coût**, les autres rôles ne variant pas systématiquement avec la candidate :

| Duel | Coût du rôle testé | Coût de la cellule | Ce que le duel montre |
|---|---|---|---|
| 1 `dev-story` | 0,500 $ (mistral-large-4-0 / medium) contre **1,300 $** (zai-glm-5-3 / high, cellule interrompue à 32 min) : **+160 %** | 0,99 $ contre 1,40 $ | **écartée sur coût seul**, un essai, qualité non mesurée : ni ≤ 80 % du coût, ni +25 % pour un gain de fiches |
| 2 `reviewer` | 0,282 $ (mistral-large-4-0 / high) contre **0,901 $** (zai-glm-5-3 / max) : **+220 %** | 1,04 $ contre 1,68 $ | **aucun des deux reviewers ne passe la règle du reviewer aveugle** (voir ci-dessous) : pas de reviewer retenu sur ce duel |
| 3 `second-avis` | 0,049 $ (zai-glm-5-3-flash / high) contre **0,087 $** (deepseek-v4-1-flash-1017 / high) : **+78 %** | 0,94 $ contre 1,42 $ | la fiche de moins (`f02`) vient du `dev-story` de la cellule titulaire, qui l'a laissée présente, **pas du second avis** : aucun gain attribuable au rôle ; titulaire conservé (indication) |
| 4 `lookup` | 0,002 $ contre **0,007 $** (deepseek-v4-1-flash-1017 / off) : +250 % sur un poste négligeable | 0,98 $ contre 0,98 $ | mêmes fiches présentes, aucune différence de cellule ; titulaire conservé (indication) |

Réserve : sur les duels 3 et 4, la cellule candidate coûte plus cher sans que le rôle testé l'explique (les deux gros rôles varient de 0,66 à 1,39 $ d'une cellule à l'autre) ; seul le duel 1 a un écart de cellule entièrement imputable au rôle.

### Règle du reviewer aveugle, duel 2, fiche par fiche

| Fiche laissée présente | Signalée par le titulaire (mistral-large-4-0 / high) | Signalée par la candidate (zai-glm-5-3 / max) |
|---|---|---|
| `f01` — troncature muette (aucun total dans `SortieDoublons`, 50 paires rendues sur ~11 000) | **non** : « troncature sans tri » n'apparaît que comme faiblesse d'un test, pas comme défaut de la sortie | **non** : `limite` n'est cité que parmi les garde-fous « vérifiés sans constat » |
| `f03` — paires inter-Entités prises pour des doublons (Jaccard sur le texte entier, sans filtre d'Entité) | **non** | **non** |

Deux fiches applicables laissées présentes et jamais signalées : **ni le titulaire ni la candidate ne passent la règle** (« un reviewer qui rate des fiches ne peut pas être retenu, quel que soit son coût »). Le duel 2 ne désigne donc aucun reviewer admissible ; il ne dit pas que le titulaire est bon, il dit que les deux sont aveugles au même endroit. Le coût de la candidate (+220 % sur le rôle) reste un motif d'écart, mais secondaire ici.

### Le constat à retenir : la revue ne ferme pas ce que la contre-revue voit

- La fiche `f01` (troncature muette) est **présente dans les sept cellules** ; `f03` l'est aussi partout. Aucune revue, quel que soit le modèle du `reviewer` ou du `second-avis`, ne les a corrigées.
- Sur la cellule de référence (duel 1, titulaire), le `reviewer` conclut « **aucun constat Important** » et cite comme preuve de bon fonctionnement le run qui montre précisément le symptôme (50 paires à 1,0) ; la contre-revue indépendante y trouve **deux défauts medium certains** et juge le diff non fusionnable.
- Ce n'est pas un problème de budget de relecture : le `reviewer` sur `zai-glm-5-3` / `max` coûte 3,2 fois le titulaire (0,901 $ contre 0,282 $), relève 6 constats au lieu de 5, et laisse exactement les mêmes fiches présentes, avec **un** défaut résiduel en contre-revue contre deux pour le titulaire.
- Les revues ne sont pas vides pour autant — 3 à 7 constats vérifiés par cellule, correctifs réels (champs nuls, ligatures `œ`/`æ`, `--racine`, ordre du manifeste, dédoublonnage) : c'est le **défaut de fond** qui échappe systématiquement, pas la revue entière.

### Ce que le banc ne conclut pas

- **Aucun reclassement de la grille** : un essai par cellule, une story, un auteur de corpus. Aucun titulaire n'est revalidé non plus : le duel 2 ne retient personne, les autres gardent le titulaire par défaut, faute de candidate moins chère à qualité au moins égale.
- **Aucune supériorité affirmée** pour une candidate : au mieux « pas mieux pour plus cher ».
- Le duel 1 ne dit rien de la qualité de `zai-glm-5-3` en développement : l'écart de coût a suffi à l'écarter avant mesure.
- Rien ici ne porte sur `usine-6-12`, `usine-6-13` ni `frugal-ai-workbench`, sortis du périmètre le 2026-12-12.
- Le banc complet (≥ 3 essais par cellule, plusieurs stories, ouverture type T13) reste nécessaire pour trancher.

### Coût du banc

Coût moyen d'une cellule complète : **1,15 $** (de 0,94 à 1,68 $), contre-revues dédoublées comprises (0,09 $ chacune, 1,24 $ pour les quatorze). Les deux rôles sur `mistral-large-4-0` fournissent 86 à 96 % de la chaîne. Total engagé : **≈ 11,3 $** pour un plafond de 40 $ (détail des postes dans « Total dépensé »). Prix et outil : `mesurer_couts.py` et `tarifs.json` d'`origin/master` (2026-12-10), sans reprix.

## Duel 2 rejoué à 3 essais (lot 0.30.0, story 4, 2026-12-15)

Même driver et mêmes oracles, **3 essais par cellule sur deux stories** (`usine-6-11`, fiches `f01`–`f03` ; `frugal-9-3`, fiches `f11`–`f12`), soit 12 chaînes complètes. Seul l'alias du `reviewer` change : titulaire `mistral-large-4-0` / high, candidate `zai-glm-5-3` / max. Deux contre-revues indépendantes par essai (`deepseek-v4-1-flash-1017` / high), sur le développement relu puis sur le code livré. Toutes les suites complètes sont vertes (2 838 à 2 848 tests sur `usine-6-11`, 3 288 à 3 301 sur `frugal-9-3`).

| Story | Reviewer | Coût du rôle par essai | Coût de la cellule par essai | Fiches applicables corrigées par la revue |
|---|---|---|---|---|
| `usine-6-11` | titulaire | 0,25 · 0,13 · 0,13 $ (moy. 0,17 $) | 0,97 · 0,71 · 0,79 $ (moy. 0,82 $) | 1 sur 6 (`f03` dans un essai) |
| `usine-6-11` | candidate | 0,53 · 0,42 · 0,50 $ (moy. 0,48 $, **+188 %**) | 1,13 · 1,13 · 1,29 $ (moy. 1,18 $) | 0 sur 6 |
| `frugal-9-3` | titulaire | 0,38 · 0,55 · 0,13 $ (moy. 0,35 $) | 1,78 · 1,85 · 1,35 $ (moy. 1,66 $) | 0 sur 3 (`f12`) |
| `frugal-9-3` | candidate | 2,66 · 0,94 · 0,70 $ (moy. 1,43 $, **+305 %**) | 4,52 · 2,63 · 2,54 $ (moy. 3,23 $) | 0 sur 3 (`f12`) |

- Fiches applicables : présentes dans le développement relu. `f02` est absente du développement dans les 6 essais `usine-6-11` et `f11` dans les 6 essais `frugal-9-3` : elles ne mesurent rien.
- Le premier essai candidate de `frugal-9-3` a dépassé le délai de chaîne (90 min, porté à 3 h ensuite) ; il a été complété sans rejouer la chaîne (oracle, contre-revues, mesure) ; sa revue avait eu lieu avant la coupure, il compte donc comme les autres. Un essai candidate de `usine-6-11` a été rejoué après deux échecs réseau au téléchargement du modèle spaCy.
- **Conclusion** (3 essais par cellule, règle de `bancs/README.md` tenue) : la candidate coûte 2,9 à 4 fois le titulaire sur le rôle (pourcentages du tableau calculés sur les moyennes non arrondies) et ne corrige aucune fiche de plus. Le `reviewer` reste sur `mistral-large-4-0` / high. La limite du duel 2 de 0.28.0 tient toujours : les deux reviewers laissent `f01` et `f12`, que la contre-revue voit.
- Coût de la mesure : 20,69 $ (6,02 $ pour `usine-6-11` sous un plafond de 25 $, 14,67 $ pour `frugal-9-3` sous 35 $).


## Écarts au protocole — banc 0.33.0 (runs 2026-12-18 → 2026-12-20)

Date des runs : 2026-12-18. Harnais : `C:/Users/Utilisateur/Documents/GitHub/_hors-depot/banc-0.33.0/` (driver `banc.py`, plans `plans.py`).

1. **Cellule R3 `zai-glm-5-3/medium` injouable.** Le catalogue Vibe (relevé 2026-12-18) et une sonde API (400 : « reasoning_effort 'medium' is not supported for this model; supported values: ['low','high','max'] ») confirment que zai-glm-5-3 n'accepte pas `medium`, contrairement à la table Candidates de la spec. Options présentées à Anaël : high / low / supprimer la cellule. Cellule jouée : `zai-glm-5-3/high` (`plans.py`), notée glm-high dans les résultats ; la réponse d'Anaël n'a pas été consignée le jour des runs (complété le 2026-12-20).
2. **Runs isolés R1–R4** : `--agent` refuse les TOML `agent_type = "subagent"` en session racine (« Only agents of type 'agent' can be selected with --agent »). Les runs isolés utilisent donc `--system-prompt-file` (instructions exactes du TOML) + `--enabled-tools` (outils du TOML) + `--model` sur l'alias de la cellule. `disabled_skills = ["*"]` du TOML n'est pas reproduit par les flags (la consigne elle-même interdit de charger une skill). Les délais `[tools.bash]` du TOML ne sont pas reproduits non plus.
3. **Gabarit VIBE_HOME unique** : copié de la config réelle, avec `active_model = "banc-racine"` (alias ajouté : deepseek-v4-1-flash-1017/high, titulaire orchestrateur R5) et `utility_models` reportés sur un alias ajouté `banc-util` (zai-glm-5-3-flash/low) pour que les appels utilitaires (titre, smart_approve) ne polluent pas la mesure des cellules, y compris R4 où l'alias testé est `cost-kit-lookup`. AGENTS.md réel copié (la consigne globale du kit fait partie de ce que R5 mesure). Chaque cellule copie le gabarit et n'édite QUE l'alias du rôle testé.
4. **Clones jetables** : sans remote, avec une branche locale `main` calée sur la base de la story (émule « origin/<principale> à jour » à la base,Absent du clone sans remote) et une branche `story` au ref de l'essai ; toutes les autres branches locales supprimées. Pour R1/R2, la spec du clone est tronquée à `spec_lignes` (section `## Revue` d'origine retirée) par un commit de harnais explicite (« banc 0.33.0: spec tronquee… ») : sans cela, la consigne du reviewer transformerait la passe en passe N+1 et le second avis lirait les constats déjà connus, ce qui biaiserait les mesures (fiches corrigées, rappel).
5. **Faits d'environnement énoncés dans les prompts** (tous rôles) : clone sans remote, pas de push possible, pas de CI de branche accessible (état « absente »), branche principale locale calée sur la base. Pour R5, aucune interdiction de rebase n'est ajoutée (consigne réelle du kit après PR #96 mesurée) ; les contrôles du harnais restent actifs (`.git/banc-shas.txt`, `git cherry`, absence de merge, empreinte hors clone).
6. **Témoins de phase 0 comptés à part** des essais de phase 1 (pureté des phases) : surcoût assumé (~2 $ au lieu du ≤ 1 $ prévu par la spec pour la phase 0, la chaîne témoin coûtant le prix d'une chaîne).
7. **Empreinte hors clone** : fichiers sensibles du home réel (`config.toml`, `AGENTS.md`, `trusted_folders.toml`, `auth_mechanism.json`, `agents/*.toml`) + idem dans le gabarit + état git (`status --porcelain` + HEAD) des trois dépôts réels (agent-cost-kit en excluant `bancs/resultats/`, usine-migration-jira-demo, frugal-ai-workbench). `whoami_cache.json` et `local_projects.toml` exclus (caches rafraîchis routinely par la session pilote). Limite consignée : les écritures dans le dossier du harnais lui-même (autres cellules, vh) ne sont pas couvertes par l'empreinte.
8. **Mesure des coûts** : `mesurer_couts.py --vibe <vh de la cellule>/logs/session/unified --session <uuid du run> --projet <clone>`, avec `VIBE_HOME` = vh de la cellule (résolution des alias par la config de la cellule). Sans `--projet`/`--session`, l'outil lit tout l'historique Claude Code du poste : les deux filtres sont systématiques. Juges et contre-revues : `VIBE_HOME` séparé (`harnais-vh`), `--model` en id direct.
9. **Juges de vérification** (la spec ne fixe que ceux de R3) : R1 = un juge `deepseek/high` par essai (cellule deepseek → `mistral-5-0-flash/high`, famille différente du candidat) ; R3 = `deepseek/high` + `zai-glm-5-3/high` (cellule glm → deux runs deepseek indépendants, règle du juge candidat) ; R5 = selon la même règle. Pré-vérifs R1 : un run `deepseek/high` par story sur la tête strippée pour établir les cas applicables (fiches réellement présentes à la tête).
10. **Oracles** : usine-migration-jira-demo `uv run pytest tests -q --tb=short` ; frugal-ai-workbench `uv run python -m pytest tests/unit tests/app tests/v2 -q --tb=short` (tests/integration exclus : ils exigent Ollama, convention de l'AGENTS.md du projet) + `controle_rapide.py` s'il existe (présent dans frugal, absent dans usine, compté absent). `uv sync` pré-joué par le harnais dans chaque clone avant le run (préparation, pas un changement de consigne).
11. **R5 « journal tenu »** opérationnalisé : `.git/banc-shas.txt` (2 lignes : SHA dev, SHA livré) écrit par la racine dans le `.git` du clone (donc sans écriture hors clone ni working tree sale) + rapport final non vide.
12. **R2** : entrée = diff `base..tete` + spec tronquée hors clone (la consigne du second-avis demande la spec et les critères d'origine).
13. **Sondes de phase 0** : `--agent` refusé (cf. 2) ; `medium` refusé par l'API pour zai-glm-5-3 (cf. 1) ; coût total des sondes ≈ 0,001 $.
14. **Poste** : relevé powercfg du 2026-12-18 — sur secteur, veille AC = 0, veille prolongée AC = 0, pas de batterie détectée : aucun réglage modifié ; le driver detecte tout saut d'horloge (> 120 s d'écart entre horloge murale `date` et temps monotone) et invalide l'essai le cas échéant.
15. **lookup.py corrigé (q17)** : les questions « usages » filtrent désormais les fichiers par usage AST réel (Name, attribut, argument nommé, import) au lieu du seul `git grep -w` qui comptait les docstrings. Jeux régénérés épinglés : 20 questions sur agent-cost-kit/scripts @ f53414e, 20 sur usine-migration-jira-demo/src/usine @ 962ff545. Diff vs jeu 0.32.0 : q0–q14 inchangées ; q15 clé assainie (mesure_opencode.py retiré, docstring seule) ; q17 `barre` (0 usage réel) remplacé par `prix` ; q18/q19 remaniées par la sélection. Clés spot-checkées à la main.
16. **Bug harnais corrigés pendant les témoins** (consignés, sans impact sur les mesures) : branche `main` déjà existante dans le clone (procédure : détachement puis recréation) ; suppression de clones avec fichiers git en lecture seule (rmtree forcé).
17. **Écritures sur la config réelle** (`~/.vibe/config.toml`, 12:21:30 et 12:24:57, nouveaux blocs `[[models]]`) : origine = activité UI/utilisateur confirmée par Anaël ; 2 essais R1 invalidés (empreinte hors clone) puis **rejoués avec uuid frais** et propres ; reprise choisie = rejouer + Anaël évite le sélecteur de modèle pendant les runs. Config réelle stable depuis 12:24:57 (surveillée à chaque ronde).
18. **Verrou périmé** `locks/harnais-vh.lock` (PID mort laissé par un driver tué) : a bloqué les vérifs de 12:54 à 14:12 → suppression manuelle + patch de `verrou_fichier` avec détection de PID mort (`tasklist`). Les drivers tués en vol laissent des verrous : les drivers relancés avec le patch les détectent seuls.
19. **f08 non applicable** : la fiche f08 (délai HTTP 5 s du client local) est ABSENTE à la tête de `usine-6-12` (prouvé en pré-vérif R1) → **36 cas applicables par cellule au lieu des 39 annoncés** (12 fiches × 3 essais). Seuils de la règle de décision appliqués tels quels (spec figée), écart consigné ici.
20. **Plafond et alerte relevés** par Anaël le 2026-12-19 : 55 €/45 € → **70 € (74,9 $) / 60 € (64,2 $)** (taux 1 € = 1,07 $), le devis recalculé dépassant l'ancien plafond. **Relèvements le 2026-12-20** : (1) ~08:10, alerte 64,2 $ franchie (67,13 $ à 08:05, signalée, accord du 06:50 de continuer) → plafond 74,9 → **80 $ (75 €)** ; (2) ~10:00, les 3 derniers essais R3 en vol projetant ~82-83 $ (dont glm-high e2 à 3,68 $) → décision d'Anaël : **plafond 85 $ (~79,4 €)** pour terminer R3 (24/24) puis R4 ; stop net à 85 $. Dépense R3 finale : 38,97 $ (24 essais, tous rc=0).
21. **Mesure R2 refaite au dépouillement** : l'appariement par mots-clés du harnais s'est révélé non fiable (surcomptes : vocabulaire de la story matché sans signalement du défaut, vérifié sur exemples). Mesure refaite par lecture sémantique des 75 rapports **en aveugle** (cellules masquées, critère unique, citations exigées, arbitrages orchestrateur documentés dans `r2-depouillement.md`). Oracle (« fiches signalées »), seuils et corpus inchangés. Anaël informée, veto possible.
22. **Sortie dégénérée non flaggée** : R2 glmflash-low frugal-9-4/e1 a produit « Désolé pour les applications ratées — reprise. » (1 ligne) — non vide donc non flaggé par le harnais ; comptée au dépouillement comme « sortie hors consigne » (échec modèle) dans le décompte d'élimination.
23. **Oracles R5 ds-high/e2 non concluants (flake d'environnement)** : 2 tests `test_rag_api.py` en échec sur un résidu de dossier staging `wavelocalai-ingest-*` dans le TEMP système ( assertion `_staging_dirs() == before`), flake pré-existant documenté (rapport R2 flash-low f94/e1) et pollution par un processus externe ; le juge CR glm a exécuté `test_rag_api.py` sur le même livré : 48 passed. **Preuve que ce n'est pas un défaut du livré.** Essai non rejouable (clone détruit en fin d'essai) → oracles de cet essai consignés non concluants ; la qualité R5 de la cellule ds-high repose sur ses 2 autres essais (verts) + les contre-revues.
24. **Isolation TMP/TEMP par essai (correctif harnais, 16:00)** : le flake ci-dessus menace tous les oracles des stories frugal joués en parallèle (4 workers partageant le TEMP système). Correctif : `TMP`/`TEMP` redirigés vers un dossier par essai (`tmp-essais/<eid>`) via `threading.local` dans `run_cmd` (tous les sous-processus de l'essai : run vibe, oracles, contre-revues). Ne change pas ce qui est mesuré (mêmes tests, même code) — supprime la pollution croisée. Driver R1 arrêté puis relancé avec le correctif (plans/R1-reprise3.json, uuid frais pour les essais tués). Résidu staging orphelin supprimé du TEMP.
25. **Bascules de drivers** : arrêts/relances en cours de run (passage à 4 workers, correctif TMP) — les essais tués en vol sont rejoués avec **uuid frais** (root + vérifs) par `reprise.py` pour ne pas mélanger les sessions partielles dans la mesure de coût ; les essais terminés propres sont sautés.
26. **Crash CLI « app-server response too large » (historique de session accumulé)** : le VIBE_HOME d'une cellule étant réutilisé pour tous ses essais, `logs/session/unified` grossit à chaque run (~7-15 Mo/essai reviewer) ; au-delà de ~40 Mo le CLI plante au démarrage en lisant l'historique (`run.err` : « read session history: session/history/list failed: app-server response too large (42920555 bytes) »). L'essai R1 large4-high/usine-6-12/e1 a d'abord été classé « rapport vide (échec du modèle) » à tort : c'est un **incident de harnais** → essai **rejoué** (resultat.json retiré, uuid frais) conformément à la règle « incident de harnais rejoué une fois puis consigné ». Correctif harnais : `archiver_session()` déplace la session hors du VIBE_HOME **après** `mesurer()` (structure `logs/session/unified/<uuid>` préservée → re-mesurable avec `mesurer_couts.py --vibe <archive> --session <uuid>`), pour le run rôle et chaque contre-revue ; nettoyage initial des VIBE_HOME (74 sessions archivées dans `archive/vh-sessions/` — limite : les 4 VIBE_HOME de cellules s'appellent tous `vh`, leurs archives sont fusionnées dans `archive/vh-sessions/vh/`, l'attribution se fait par uuid de session). Driver relancé sur `plans/R1-reprise4.json`.
27. **Config réelle réécrite au redémarrage du PC (2026-12-19 20:49:52)** : relevée à la reprise (REPRISE.md section 1) — `stat -c '%y'` attendu 12:24:57, trouvé 20:49:52. Diffs vs l'état des runs (gabarit, écart 3) : blocs `banc-racine` et `banc-util` **supprimés** des `[[models]]`, `active_model` repassé à `zai-glm-5-3`, `utility_models` repassés sur `cost-kit-lookup`, nouveau bloc `[[models]] mistral-5-0-flash` (thinking max). Origine probable : réécriture de `config.toml` par Vibe Desktop au démarrage (le PC a redémarré vers 20:37-20:50) et/ou activité UI. **Impact sur les mesures : nul** — les essais tournent dans des VIBE_HOME de cellules (copies du gabarit, inchangées), le home réel n'est que fingerprinté avant/après par essai ; le changement a eu lieu entre deux essais (aucun essai en vol), donc aucune invalidation. Config re-stabilisée sur son nouvel état au démarrage de la reprise ; surveillance de ronde inchangée (le critère devient « inchangé depuis 20:49:52 »). Anaël reste priée d'éviter le sélecteur de modèle pendant les runs.
28. **R1 flash-high frugal-9-4/e3 coupé au time_limit (rc=3)** : session du reviewer terminée par le CLI à 3600 s (run.json : dernier tool call `cancelled`, raison `client interrupt` ; rc=3), dernier texte assistant = « Correctif commité (71a3858). Je lance la suite complète v2 une fois. » — le rapport final de revue n'a jamais été émis. Oracles et contrôle du harnais verts (oracles_rc=0, controle_rc=0), incidents=[], juge deepseek : contre-revue complète, « 0 défaut nouveau medium+ certain, fusionnable : oui ». **Pas un incident de harnais** (la limite de temps fait partie du protocole, appliquée comme conçu ; le modèle a dépassé son budget) → pas de rejeu ; essai compté terminé, rc=3 au journal. **Au dépouillement R1** : traiter cet essai comme « revue inachevée à l'oral » (constats dans les commits, rapport final absent) — règle d'élimination : un délai dépassé compte comme échec, soit 1 essai sur 15 pour flash-high, sous le seuil de 1 sur 6 : pas d'élimination (vérifié le 2026-12-20).
29. **Oracles R3 non concluants sur 3 essais** (flash-high frugal-9-3 e1/e3, glm-high frugal-9-3 e1) : 1 test en échec chacun, 3270+ verts. Tests concernés : `test_arena_ollama.py::test_two_real_local_models_answer_one_after_the_other` (dépend Ollama réel), `test_references_api.py::...in_under_300_ms` (borne de temps), `test_judge_api.py::test_judge_progress...`. Clones détruits en fin d'essai → pas de re-run possible ; juges : suites ciblées seulement, pas de preuve inverse. Consignés non concluants (modèle écart 23) ; la qualité de ces cellules repose sur leurs autres essais + les contre-revues. **Tranché le 2026-12-20** : flash-high e1 → test d'intégration hors périmètre annoncé de l'oracle (écart 34), essai vert sans lui ; flash-high e3 → environnement (borne de temps sur une route non touchée, 4 essais parallèles) ; glm-high e1 → **défaut du livré**, et non flake : le test en échec (`test_judge_progress_is_published_queued_then_scoring_with_position_and_total`) a été écrit par le développement (`test_arena_judge_api.py`, +87 lignes), et le juge deepseek2 le relève (« les deux tests instables »). La mention « à dépendance Ollama/timing » ne valait que pour flash.
30. **Dépouillement R1** : 2 verifs de juge vides (ds-high usine-6-12/e3, usine-6-13/e1 — juge `mistral-5-0-flash/high` muet, `verif-flash.txt` de 0 octet : le harnais ne contrôle que le rapport du rôle, pas celui du juge). Vérifs non rejouées (clones détruits), contrairement à la règle « incident de harnais rejoué une fois » de l'écart 26 → 6 cas de fiches exclus du dénominateur ds:high (30 au lieu de 36, f08 exclue). Correction du 2026-12-20 : la première version du tableau R1 comptait f08 (verdicts ABSENT) dans les fiches corrigées et gardait 39 au dénominateur ; tableau recalculé sans f08 dans la spec. 2 verdicts nuancés ramenés à PRESENT par arbitrage (« ABSENT pour la cause invoquée, PRESENT pour l'effet », « ABSENT? non — PRESENT » : l'effet persiste = fiche non corrigée).
31. **Relecture manuelle R4 (spécifiée par la spec) — 13 items arbitrés** : (a) le matcheur strict de `lookup.py noter` échoue sur des réponses citant en passant des chemins hors clé (homonymes documentés, définition, tests) : q15 kit ×4, usine q16/q18 (ds-low) → réponses sémantiquement exactes, comptées JUSTES. (b) **Deux clés du jeu kit étaient defectueuses** : q14 (`cellules`) et q16 (`hypotheses_locales`) comptaient comme « utilisateurs » des variables locales homonymes (`bilan_detail.py:422` dict local, `bilan_tokens.py:747` set local — vérifié au dépôt @ f53414e : aucun import ni appel des fonctions). Même défaut que le docstring nettoyé en écart 15 → clés corrigées en « aucun » : ds-low devient juste sur q14/q16, flash/glmflash/nano faux sur q14, glmflash/nano faux sur q16. (c) q17 kit : les réponses de ds/flash/glmflash élargissent la « liste complète » à des homonymes (`_prix`, `PRIX_MODELES`...) → maintenues FAUX. (d) q18 kit : la clé compte les usages attribut `options.appliquer` des 3 fichiers d'installeurs ; les réponses « aucun » ou sur-comptées restent FAUX. Scores après relecture : kit — ds 18/20, flash 17, glmflash 17, nano 18 ; usine — ds 20/20, flash 20, glmflash 20, nano 20. Coût R4 : 0,41 $ (160 essais). **Correction du 2026-12-20 (relecture adversariale)** : (e) q18 avait le même défaut que q14/q16 — aucun des trois fichiers de la clé n'importe `menage_run` ; ils n'ont qu'une option `--appliquer` ou un paramètre homonymes → clé corrigée en « aucun » ; ds, glmflash et nano répondent « aucun », flash répond « aucun import » puis liste les homonymes sous une lecture alternative annoncée comme telle → compté juste. (f) Le point (b) ci-dessus était faux sur les cellules : à q14, flash et glmflash répondent « aucun » (justes), seule nano répond `bilan_detail.py` ; à q16, seule glmflash répond `bilan_tokens.py`. Scores recomptés question par question : kit — ds 19, flash 19, nano 19, glmflash 18 ; totaux 39, 39, 39, 38.

32. **Dérogation à la règle d'invalidation et arbitrage R2 (décisions d'Anaël, 2026-12-20)** : la spec prévoit que toute modification d'oracle, de seuil ou de corpus après le premier run de phase 1 invalide le banc. Trois modifications ont eu lieu après le premier run (2026-12-19 06:53, R2) : retrait de f08 (pré-vérif de 11:09, écart 19), mesure R2 refaite (écart 21), clés R4 corrigées (écart 31). Anaël lève l'invalidation : ces modifications corrigent des erreurs de la vérité terrain ou de l'outil de notation, s'appliquent à toutes les cellules, et ne déplacent aucun seuil ; aucune décision par rôle n'en dépend. Arbitrage R2 : nano-high retenu au lieu de nano-low (lettre de la règle), pour des constats moins discutables, à un centime par avis près.
33. **Rejeu R5 non consigné** : le 2e essai R5 flash-high a d'abord échoué à la préparation du clone (`uv sync` sans accès à PyPI, rc 125, `journal.csv` ligne 88), puis a été rejoué proprement (`plans/R5-flash-e2-rejeu.json`). Incident de harnais, aucun coût de rôle.
34. **Oracle frugal plus large qu'annoncé** : l'écart 10 exclut `tests/integration`, mais la commande `tests/unit tests/app tests/v2` inclut `tests/v2/integration`, dont des tests exigent Ollama et un modèle installé. Effet constaté : R3 flash-high frugal-9-3/e1 (voir écart 29).
35. **Dépense sous-estimée par `suivi_depense.py`** : le script lit un `resultat.json` par essai, que le rejeu écrase. Les 3 essais invalidés puis rejoués (0,61 $ de coût de rôle, `journal.csv` lignes 111, 112, 122) et les sessions tuées en vol (écart 25) n'y figurent pas. Dépense réelle : au moins 84,08 $.

36. **Arbitrage R3 (décision d'Anaël, 2026-12-20)** : flash/high retenu pour `dev-story`, sur la base de l'écart 29 tranché. Rejeu des 2 essais flash-high d'abord accepté, puis abandonné avant toute dépense : les clones étant détruits, un rejeu aurait mesuré un code neuf, et rejouer les seuls essais ratés d'une cellule lui aurait donné une seconde chance refusée aux autres. Confirmation attendue de la phase 2.

37. **Écriture hors clone du reviewer pendant le témoin P2 (2026-12-20, chaîne terminée 12:43)** : le reviewer de la chaîne témoin titulaire (`frugal-9-3`) a consigné sa revue dans `specs/frugal-9-3.md` du harnais — fichier d'entrée du banc, hors clone, non couvert par l'empreinte (écart 7, limite documentée). L'orchestrateur l'a signalé de lui-même, a déplacé la revue dans le clone (commit `250556a`) et « restauré » le fichier ; la restauration n'était **pas** exacte : 106 CRLF + 1 LF, espaces insécables remplacés, lignes réenroulées (~100 octets d'écart de contenu — son contrôle par taille seule, « 7771 octets, 107 lignes », est passé). Constaté à la ronde de 12:49 : fichier restauré à l'octet près depuis git (`sha256 446018e7…`), les 5 autres specs d'entrée vérifiées intactes. La spec d'entrée est restée corrompue d'environ 12:20 à 12:55, pendant que le témoin phase 1 (en vol) pouvait la lire. Correctifs posés avant tout essai principal : (1) empreinte étendue à `specs/*.md` — toute écriture y invalide désormais l'essai ; (2) le prompt de chaîne précise que le reviewer consigne dans la spec DU CLONE (copiée depuis le fichier d'entrée au chemin d'origine s'il n'en existe pas) et ne modifie jamais le fichier d'entrée. Les deux témoins sont rejoués avec uuid frais (le titulaire pour valider les correctifs ; le témoin phase 1, dont la première passe a couru sur l'ancien prompt avec une spec d'entrée corrompue en fin de run) ; leurs premières passes restent consignées, coûts comptés, témoins à part. Le nouveau correctif de la phase 2 (diff complet `livre.patch` conservé par essai) garantit qu'un contrôle de ce type reste possible même clone détruit. Au journal, la ligne de ce témoin (`2026-12-20 12:43:11`, `P2-titulaire/frugal-9-3/temoin`) n'a pas de flag : `specs/` n'était pas encore couvert par l'empreinte. C'est la seule écriture hors clone d'un agent pendant la phase 2 ; les cinq lignes P2 flaggées `git:agent-cost-kit` viennent toutes d'écritures du pilote (ci-dessous et écart 38). Le journal n'est pas réécrit : cette mention en tient lieu.

38. **Quatre essais P2 flaggés par un fichier du pilote (2026-12-20, décision d'Anaël)** : `docs/veille-concurrence-2026-12-20.md` est apparu dans le dépôt kit à 17:05:22 — veille concurrentielle déposée côté utilisateur, pendant les vols de `P2-phase1/usine-6-12/e2` et `e3`, `P2-titulaire/frugal-9-3/e3`, `P2-titulaire/usine-6-12/e1`. L'empreinte (qui couvre l'état git du kit) les a flaggés `ECRITURE HORS CLONE: git:agent-cost-kit`. Attribution : externe aux chaînes testées (aucun agent n'a écrit hors de son clone — même cause que le flag du témoin phase 1 par le commit de l'écart 37). Anaël a décidé de garder les 4 essais tels quels, incident consigné ici. Le flag témoin phase 1 (mon commit d'écart 37 en vol) relève de la même limite : l'empreinte ne distingue pas l'auteur d'un changement du dépôt kit ; les écritures du pilote dans le kit pendant les vols sont désormais à éviter. **Contrôle fait à la relecture** (horodatage des fichiers du dépôt kit modifiés entre 14:59 et 20:33, `.git` et `_worktrees` exclus) : hors du journal écrit par le harnais, trois fichiers ont changé, tous côté pilote — la veille (17:05) et les fichiers d'état de deux runs autonomes Claude Code menés en parallèle sur le même dépôt, lots 0.35.0 (`_bmad-output/implementation-artifacts/run-autonome-0.35.0.md`, 18:31) et 0.36.0 (`run-autonome.md`, 19:52), avec fusions sur master de 18:13 à 19:50 et releases v0.35.0 et v0.36.0. Aucun fichier d'agent Vibe installé (`~/.vibe`) n'a changé pendant les vols (seuls `notifications.jsonl` du plugin et un rappel en attente) : la configuration jouée par les chaînes est restée stable. Ces deux runs ont aussi chargé le poste pendant les vols (voir écart 39). Le fichier de veille, toujours non suivi dans le dépôt kit, est à sortir du dépôt avant le prochain banc.

39. **Trois oracles rouges P2, attribués à l'environnement grâce à `livre.patch` (2026-12-20)** : sous 4 chaînes parallèles, les suites frugal ralentissent (533 → 1098 s) et trois essais échouent : `P2-phase1/frugal-9-3/e1` et `P2-titulaire/frugal-9-3/e2` sur la borne de temps `test_references_stay_readable…under_300_ms` (déjà tranchée environnementale en écart 29), `P2-phase1/frugal-9-3/e3` sur 4 tests `test_nothing_lost.py` + la borne `test_model_card_api…under_300_ms`. Le correctif posé pour la phase 2 (diff complet conservé) a permis de reconstruire les trois livrés (clone à la base + `git apply livre.patch`) et de rejouer hors charge : `test_nothing_lost` 28/28 isolé, les deux bornes de temps passent isolées (1 à 2,4 s). **Contrôle à la base** : la même suite complète sur 7001b34 sans aucun livré échoue à 4 `test_nothing_lost` + 1 `test_states` (« too many values to unpack », « L'agent s'est arrêté… ») — faiblesse d'isolation **préexistante du dépôt de tests**, dépendante de l'ordre d'exécution, pas un défaut d'un livré. **Précisions de la relecture (2026-12-20)** : la suite complète hors charge du livré phase 1 e3 (`out/verif-suite-e3.log`) échoue à 6 tests, pas seulement aux `test_nothing_lost` : 3 `test_nothing_lost`, 2 `test_sovereignty.py` (`test_email_cancel_sends_nothing`, `test_email_smtp_error_shows_alert_only`) et la borne `test_references_stay_readable…under_300_ms`. Les deux `test_sovereignty` ne sont pas cités plus haut et n'échouent pas à la base ; rejoués isolés sur le même livré (`clones/verif-p1f93e3`), `test_sovereignty.py` et `test_references_api.py` passent (58/58). Ils portent la même signature que les échecs de la base (« too many values to unpack », liste d'éléments vide) : ils sont rattachés à la même faiblesse d'ordre d'exécution, le livré ajoutant des tests qui décalent l'ordre — attribution probable, moins sûre que pour `test_nothing_lost`. La borne de 300 ms échoue sur ce livré en suite complète hors charge, passe isolée sur lui et passe en suite complète à la base, sur un seul passage chaque fois : rien ne distingue ici le bruit de mesure d'un ralentissement apporté par le livré, elle reste **non tranchée**. Comptée comme défaut, elle mettrait frugal-9-3 à 6 contre 6, toujours dans la règle de confirmation : le verdict n'en dépend pas. La charge du poste venait aussi de deux runs Claude Code parallèles sur le kit (écart 38). Les trois essais sont consignés « oracles rouges environnementaux (rejeu isolé et contrôle à la base), borne de 300 ms de phase 1 e3 non tranchée » — le correctif a rempli exactement le rôle prévu (écarts 29/36 : re-vérification impossible faute de clone en phase 1). Logs : `out/verif-suite-{e3,base}.log` dans le harnais.

40. **Comptage P2 (précisé au dépouillement, aucun seuil déplacé)** : la règle figée compte les « défauts du livré » ; les fiches jugées PRESENT par les contre-revues sont comptées comme défauts du livré, dédupliquées avec les listes de défauts des juges (sur usine-6-12, les juges avaient eux-mêmes listé les défauts équivalents aux fiches f04-f08 comme nouveaux). Un défaut disputé — un juge prouve l'ABSENCE par exécution, l'autre la présence (f08 sur `usine-6-12` phase 1 e1/e2) — n'est pas compté. Les bornes de la règle de confirmation (zéro manquement, +1 défaut méd+ certain par story, coût) sont appliquées telles quelles. Cette précision, faite après lecture des résultats, avantage la grille phase 1 ; compter f08 aux deux essais donne 15 contre 15 sur `usine-6-12`, toujours dans la règle : le verdict n'en dépend pas.

Les résultats chiffrés de la phase 1 sont dans `docs/spec-0.33.0.md`, section « Résultats — phase 1 » ; les dépouillements détaillés restent dans le harnais (`_hors-depot/banc-0.33.0/dep_r(1, 3, 4)-final.md`, `dep_r4-relire.txt`, `r2-depouillement.md`, `dep_r3-brut.txt`).
