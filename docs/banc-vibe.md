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
