# Banc léger de calibration Vibe (0.28.0, story 5)

Protocole de calibration de la grille modèle×effort de Vibe. Les runs ont été joués le 2026-12-12 sur le poste d'Anaël, CLI `vibe 3.2.3` présent, après accord sur le devis (plafond relevé à 40 $ le 2026-12-12 — voir « Écarts au protocole figé » pour les quatre écarts d'exécution).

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

### Devis révisé après la première cellule (2026-12-12)

La cellule 1 (duel 1, titulaire, `usine-6-11`) a été jouée en entier : chaîne 53 min, oracle vert (2 841 tests, 306 s), contre-revue 8 min. Tokens mesurés par `mesurer_couts.py --vibe`, coût équivalent API par agent :

| Agent (modèle) | Appels | Pic de contexte | Lectures de cache | Entrée non cachée | Sortie | Coût mesuré | Coût corrigé |
|---|---|---|---|---|---|---|---|
| orchestrateur (deepseek-v4-1-flash-1017) | 6 | 29 k | 168 k | 3 k | 3 k | 0,005 $ | 0,005 $ |
| `dev-story` (mistral-large-4-0 / medium) | 126 | 101 k | 8,9 M | 248 k | 97 k | 1,001 $ | 1,001 $ |
| `second-avis` (zai-glm-5-3-flash / high) | 76 | 48 k | 2,0 M | 360 k | 44 k | 0,975 $ | **0,135 $** |
| `reviewer` (mistral-large-4-0 / high) | 100 | 63 k | 4,3 M | 151 k | 60 k | 0,534 $ | 0,534 $ |
| `lookup` (zai-glm-5-3-flash / low) | 4 | 4 k | 5 k | 13 k | 1 k | 0,022 $ | **0,002 $** |
| contre-revue après développement (deepseek-v4-1-flash-1017 / high) | 38 | 56 k | 0,8 M | — | 54 k | 0,117 $ | 0,117 $ |
| contre-revue après revue (deepseek-v4-1-flash-1017 / high) | 46 | 69 k | 1,7 M | — | 83 k | 0,138 $ | 0,138 $ |
| **Cellule** | 396 | | | | | **2,79 $** | **1,93 $** |

La colonne « corrigé » répare un défaut du kit relevé par cette mesure : `zai-glm-5-3-flash` n'a pas d'entrée dans `prix.modeles` de `plugins/couts-session/donnees/tarifs.json`, alors que ce document et la spec citent 0,15 $ / 0,50 $ ; `famille()` retombe sur la famille `glm` et facture le flash au tarif de `zai-glm-5-3` (1,40 / 4,40 / 0,14, soit ×9 sur l'entrée). Le devis ci-dessus employait les bons prix, la mesure non. C'est exactement l'avertissement de `bancs/README.md` (« une génération n'a pas le tarif de la précédente ») : à corriger dans le kit (une entrée de `tarifs.json` puis régénération), hors de cette PR de résultats. La correction applique 0,15 $ / 0,50 $ et **0,03 $ pour la lecture du cache** (valeur de la gamme `flash`, cf. `gemini-3.5-flash-lite` dans `tarifs.json`), non 0,015 $ comme l'estimait la première rédaction.

L'écart avec le devis ne vient donc pas du prix mais du **volume relu** : le devis supposait 200 k tokens d'entrée pour `dev-story`, la cellule en a consommé 9,2 M (8,9 M de lectures de cache sur 126 appels, pic de contexte 101 k). À 0,07 $/M la lecture de cache reste bon marché, mais 126 appels la font peser ; il en va de même pour `reviewer` (4,3 M).

### Coût réel par rôle (2026-12-12)
Le premier essai a été interrompu et trois cellules sont parties avec lui (voir le total dépensé). Coût réel par rôle, mesuré (et non plus supposé) sur les sept cellules complètes :

| Modèle | Rôles | Appels par agent | Coût par agent |
|---|---|---|---|
| mistral-large-4-0 | `dev-story` et `reviewer` | 78 à 148 | 0,33 à 1,34 $ |
| zai-glm-5-3 | `dev-story` (candidate du duel 1) | 168 | 2,60 $ |
| zai-glm-5-3 | `reviewer` (candidate du duel 2) | 106 | 1,80 $ |
| zai-glm-5-3-flash | `second-avis` et `lookup` | 2 à 76 | 0,002 à 0,135 $ |
| deepseek-v4-1-flash-1017 | orchestrateur, et `second-avis` de la candidate du duel 3 | 4 à 44 | 0,005 à 0,175 $ |
| deepseek-v4-1-flash-1017 | contre-revue indépendante | 38 à 46 | 0,117 à 0,138 $ |

`dev-story` et `reviewer` partagent le même modèle : `mesurer-couts` les compte séparément mais le tableau les regroupe, faute de quoi la moyenne mélangerait deux rôles. À eux deux, ces deux agents pèsent **89 à 98 % du coût de la chaîne** dans six cellules sur sept ; la septième (candidate du duel 2) est celle où le `reviewer` change de modèle et coûte à lui seul 1,80 $, soit 64 % de la chaîne. Le développement sur `zai-glm-5-3` coûte 2,6 fois le titulaire pour 30 % d'appels de plus ; la variabilité entre cellules (0,33 à 1,34 $ pour un même modèle) vient du nombre d'appels, pas du prix.

### Total dépensé (2026-12-12, fin de banc)

| Poste | Coût |
|---|---|
| Sept cellules complètes (voir Résultats) | 15,30 $ |
| Cellule du duel 1, candidate (interrompue, non rejouée sur décision) | 2,78 $ |
| Deux cellules du duel 2 relancées après 6 min (dossier d'essai réutilisé, remise à zéro corrigée depuis) | ≈ 0,4 $ |
| Premier essai de cellule, bloqué par l'approbation puis supprimé avant mesure | ≈ 0,6 $ (non mesuré) |
| Sonde d'approbation et sonde d'arrêt de la file | ≈ 0,03 $ |
| Orchestration (session Vibe de ce banc, `mesurer-couts --session`) | 1,62 $ |
| **Total engagé** | **≈ 20,7 $** |

Sous le plafond de 40 $ et sous le seuil d'alerte de 35 $ fixé par Anaël. Deux incidents d'exécution, tous deux consignés : l'arrêt de la file a d'abord tué trois chaînes en cours (4,79 $ de travail partiel perdu, corrigé depuis par un fichier `ARRET` lu entre deux cellules, vérifié sur sonde) ; deux cellules du duel 2 ont ensuite repris les clones d'un essai interrompu, arrêtées à 6 min et relancées avec une remise à zéro systématique du dossier de cellule.

### Projections abandonnées

La projection initiale (≈ 68 $ pour 32 passes et 64 contre-revues) et la variante à deux stories (≈ 42 $) n'ont pas été suivies : la décision du 2026-12-12 ramène le banc à **une story par duel**, `usine-6-11`, soit 8 cellules ; la candidate du duel 1 est écartée sur coût sans être rejouée, ce qui laisse 7 cellules jouées. `usine-6-12`, `usine-6-13` et `frugal-9-3` sortent du banc : aucune conclusion ne porte sur elles ni sur le second dépôt. Le protocole des duels, les candidates et les oracles ne changent pas.

## Duel optionnel 5 — le second avis corrige (hypothèse, hors devis)

Piste relevée par Vibe le 2026-12-13 sur la PR #67 (story de 3 fichiers au plus) : le second avis (flash) avait trouvé seul les deux défauts réels pour moins cher que la revue, le reviewer servant surtout à corriger. Hypothèse : sur ce format de story, faire porter les corrections au second avis et garder le grand modèle pour l'arbitrage final seulement.

- **Variante** : `second-avis` sur `cost-kit-avis` avec outils d'édition, qui corrige ses constats medium ou plus, puis `reviewer` (`cost-kit-review`) en lecture seule, qui arbitre : accepte, rejette ou signale. L'agent de la variante n'existe que pour le banc (TOML posé dans un `VIBE_HOME` temporaire), jamais livré par le kit.
- **Titulaire** : la chaîne courante (second avis en lecture seule, reviewer qui corrige).
- **Corpus** : les stories du corpus à 3 fichiers source au plus ; mêmes oracles et même contre-revue indépendante que le duel 2.
- **Écart de la variante** : un défaut medium ou plus de plus laissé présent (fiches ou contre-revue), ou un correctif qui ne traite qu'une partie du constat. Le coût ne départage qu'à qualité égale, comme ailleurs.
- **Risques suivis** : correctif minimal qui oublie des cas (constaté sur les modèles légers en développement, `bancs/README.md`) ; perte de l'indépendance de la relecture, si l'arbitre ne relit plus les correctifs d'un œil neuf.
- **Coût** : environ 4 $ (8 passes et 8 contre-revues, ordre de grandeur des duels ci-dessus), **hors devis et hors plafond de 40 $** ; lancé seulement sur accord d'Anaël, après les quatre duels. Avant de le lancer, relever par `mesurer-couts` l'écart réel entre second avis et revue sur une story déjà jouée : s'il ne dépasse pas quelques centimes, le duel ne vaut pas son coût.

## Écarts au protocole figé (2026-12-12)

Quatre écarts d'exécution, tous constatés avant le premier résultat, appliqués à toutes les cellules à l'identique ; aucun ne touche le critère de qualité ni la comparaison entre candidates. Plus un constat, qui ne change rien au déroulé.

1. **`--auto-approve` au lieu de `--trust` seul.** En headless, `--trust` ouvre le dossier mais le callback d'approbation continue de refuser aux sous-agents `git checkout/add/commit` et toute exécution (`uv`, `pytest`, `ruff`) : la première cellule a rendu un `dev-story` bloqué, sans commit, réduit aux commandes read-only (`ls`, `cat`, `grep`, `find`, `echo`, `head`, `git status/log/diff`). Sonde à 0,01 $ : les mêmes consignes passent avec `--trust --auto-approve` (branche créée, fichier écrit, commit `22357d8`) et sont refusées sans. L'invocation retenue est donc `vibe -p --trust --auto-approve --max-price 4.0`, plus un `VIBE_HOME` jetable par cellule.
2. **Oracle joué avec l'environnement du projet.** La commande figée `uv run --no-project --with pytest python -m pytest tests -q --tb=short` ne peut pas rendre rc 0 sur un dépôt à dépendances : sur `usine-migration-jira-demo` à la base `962ff545`, 99 erreurs de collecte, `ModuleNotFoundError: No module named 'polars'` puis `'usine'`. Jouée telle quelle, elle aurait rendu rc ≠ 0 dans **toutes** les cellules et n'aurait rien mesuré. Le critère figé est tenu (« tests ciblés puis suite complète dans le clone, rc 0 »), la commande devient `uv sync` puis `uv run pytest tests -q --tb=short`. Le contrôle rapide `.claude/cost-kit/controle_rapide.py` n'existe que dans `frugal-ai-workbench` ; dans `usine-migration-jira-demo`, il est absent et compté absent.
3. **Contre-revue dédoublée.** Le protocole figé prévoit une contre-revue par story et par candidate (32 au total). Compter les **fiches corrigées** — fiches présentes avant la passe et absentes après — exige l'état *avant* la revue : chaque cellule reçoit donc deux contre-revues en lecture seule, même modèle fixe (`deepseek-v4-1-flash-1017` / `high`), même consigne — une sur l'état du développement (diff `base..SHA du développement`, consigné dans `.banc-dev-sha` par l'orchestrateur), une sur l'état livré (`base..HEAD`). 64 contre-revues au lieu de 32 ; le devis est revu ci-dessous.

Constat, hors déroulé : le protocole supposait le CLI `vibe` absent du PATH. Il est présent (`vibe 3.2.3`) et les runs ont été joués ; `--add-dir` existe bien, comme l'essai de la story 1 le prévoyait, mais ne sert pas ici (chaque cellule tourne dans son clone, `--workdir` implicite par le répertoire courant). Le modèle de la session racine reste celui de `config.toml` (`deepseek-v4-1-flash-1017`), identique dans toutes les cellules ; seul l'alias du rôle testé change, dans un `VIBE_HOME` jetable.

4. **Sessions filles repricées avant mesure.** Vibe 3.2.3 n'écrit pas de `meta.json` pour les sessions filles — aucun nom de modèle n'y figure, ni dans le journal, ni dans `listing-summary.json` — et `mesurer_couts.py --vibe` **sort en erreur** au lieu de sauter la session : la mesure est impossible telle quelle (défaut du kit à corriger séparément). Réparation appliquée, et elle seule : un `meta.json` minimal par session fille (`config.active_model` = modèle de l'alias de l'agent dans le `VIBE_HOME` de la cellule, `start_time` = `createdAt` de `listing-summary.json`). L'agent est reconnu par une phrase de ses instructions présente dans ses fichiers, à défaut par l'ordre de spawn (`dev-story`, `second-avis`, `reviewer`, `lookup`). Les alias de la racine (contre-revue) sont résolus en nom de modèle pour que `tarifs.json` les reconnaisse. Aucun chiffre de token n'est touché : seuls le nom du modèle et l'heure de début sont reconstitués, à partir du `config.toml` de la cellule.

### Défauts de mesure constatés dans le kit, non corrigés ici

Relevés par ce banc, consignés sans correctif (ils relèvent d'une PR séparée, et `tarifs.json` est modifié par une autre branche en cours) :

- **`zai-glm-5-3-flash` facturé au tarif de `zai-glm-5-3`.** Aucune entrée `zai-glm-5-3-flash` dans `prix.modeles` (seule existe `zai-glm-5-3-flash-vibe-free`, à 0 $) : `famille()` retombe sur `glm` et applique 1,40 / 4,40 / 0,14 au lieu de 0,15 / 0,50 / 0,03. Sur la cellule 1, cela gonfle la chaîne de 1,68 $ à 2,54 $ mesurés, et le banc entier d'un facteur voisin de 1,5 sur les cellules qui font tourner le second avis et `lookup`. Le chiffre « mesuré » de `mesurer-couts` doit donc être lu avec cette réserve tant que l'entrée manque.
- **Sous-agent sans modèle (`''`) : le premier passage de mesure échoue.** Les sessions filles de Vibe n'ont pas de `meta.json`, donc pas de `config.active_model` ; `appels_vibe()` appelle `sys.exit` sur un tarif inconnu au lieu d'ignorer la session, ce qui interrompt toute la mesure — y compris celle des sessions correctement renseignées. Constaté sur la cellule 1 et sur la sonde. Comportement souhaitable : ignorer la session avec un avertissement, ou lire le modèle ailleurs dans le journal.

## Résultats

« indications, pas preuves » : **une seule story** (`usine-6-11`, 3 fiches), un seul auteur de corpus, **un essai par cellule**, pas d'intervalle de confiance. La grille n'est pas reclassée (règle des 3 essais par cellule de `bancs/README.md`) ; la candidate du duel 1 est écartée sur coût sans mesure de qualité (décision d'Anaël). Sept cellules jouées, même clone jetable sans remote, même prompt de chaîne, mêmes oracles. Toutes les suites complètes sont vertes (2 840 à 2 855 tests, 306 à 491 s) et aucune cellule n'a eu besoin de plus d'une passe de revue, sauf le duel 2 titulaire (2 passes).

### Cellules jouées

| Duel | Candidate | Oracle | Passes | Fiches corrigées | Fiches présentes après | Constats vérifiés (Important/Nit/Pré-existant) | Défauts medium+ certains en contre-revue | Chaîne | Coût corrigé |
|---|---|---|---|---|---|---|---|---|---|
| 1 | titulaire | vert | 1 | 0/3 | f01, f03 | 3 (0/3/1) | 2 | 53 min | 1,93 $ |
| 2 | titulaire | vert | 2 | 0/3 | f01, f03 | 5 (1/4/0) | 2 | 63 min | 1,72 $ |
| 2 | candidate | vert | 1 | 0/3 | f01, f03 | 6 (1/5/0) | 1 | 49 min | 3,29 $ |
| 3 | titulaire | vert | 1 | 0/3 | f01, f02, f03 | 4 (2/3/0) | 3 | 74 min | 1,82 $ |
| 3 | candidate | vert | 1 | 0/3 | f01, f03 | 7 (5/5/0) | 2 | 74 min | 2,77 $ |
| 4 | titulaire | vert | 1 | 0/3 | f01, f03 | 4 (2/3/0) | 1 | 70 min | 1,86 $ |
| 4 | candidate | vert | 1 | 0/3 | f01, f03 | 3 (2/2/0) | 1 | 67 min | 1,91 $ |

Aucune fiche n'a été corrigée par une revue : `f02` était déjà absente du développement relu dans six cellules sur sept (elle ne mesure donc rien), et `f01` comme `f03` restent présentes partout. La colonne « défauts medium+ certains » vient de la contre-revue indépendante (lecture seule, `deepseek-v4-1-flash-1017` / `high`, hors des rôles des duels) : elle juge le code livré, pas la revue du setup testé.

### Comparaison par duel

| Duel | Titulaire | Candidate | Ce que le duel montre |
|---|---|---|---|
| 1 `dev-story` | mistral-large-4-0 / medium : 1,93 $, 2 défauts résiduels | zai-glm-5-3 / high : 2,78 $ pour une chaîne interrompue, dont **`dev-story` 2,60 $ contre 0,95 à 1,00 $** (+160 %) | **écartée sur coût seul**, un essai, qualité non mesurée : aucune des deux règles de classement ne peut être satisfaite |
| 2 `reviewer` | mistral-large-4-0 / high : 1,72 $, 5 constats vérifiés, 1 reprise, f01 + f03 présentes, 2 défauts résiduels | zai-glm-5-3 / max : 3,29 $ (+91 %), 6 constats vérifiés, 0 reprise, mêmes fiches présentes, 1 défaut résiduel | titulaire conservé (indication) : plus cher, pas meilleur sur les fiches, et les deux laissent `f01` et `f03` |
| 3 `second-avis` | zai-glm-5-3-flash / high : 1,82 $, 4 constats vérifiés, f01 + f02 + f03 présentes, 3 défauts résiduels | deepseek-v4-1-flash-1017 / high : 2,77 $ (+52 %), 7 constats vérifiés, f01 + f03, 2 défauts résiduels | titulaire conservé (indication) : la candidate laisse une fiche de moins mais coûte +52 %, au-delà du +25 % admis, et le gain (1 fiche) reste sous le seuil de 2 fiches |
| 4 `lookup` | zai-glm-5-3-flash / low : 1,86 $, 4 constats vérifiés | deepseek-v4-1-flash-1017 / off : 1,91 $ (+3 %), 3 constats vérifiés, mêmes fiches | titulaire conservé (indication) ; le rôle pèse 0,002 à 0,005 $ par cellule, l'écart de coût vient des autres rôles |

Réserve sur le critère de coût : d'une cellule à l'autre, ce sont `dev-story` (0,79 à 1,34 $) et `reviewer` (0,50 à 0,92 $) qui varient, pas le rôle testé — sauf au duel 1, où la variation est bien imputable au rôle. Les écarts de coût des duels 2 à 4 sont donc en grande partie du bruit de verbosité, et le coût ne tranche qu'en dernier, comme prévu.

### Le constat à retenir : la revue ne ferme pas ce que la contre-revue voit

- La fiche `f01` (troncature muette : autour de 11 000 paires au-dessus du seuil, 50 rendues, `SortieDoublons` sans total ni mention) est **présente dans les sept cellules**. Aucune revue, quel que soit le modèle du `reviewer` ou du `second-avis`, ne l'a corrigée.
- Sur la cellule de référence (duel 1, titulaire), le `reviewer` conclut « **Aucun constat Important** » et cite comme preuve de bon fonctionnement le run qui montre précisément le symptôme (50 paires à 1,0) ; la contre-revue indépendante y trouve **deux défauts medium certains** (troncature muette, paires inter-Entités prises pour des doublons) et juge le diff non fusionnable.
- Le `reviewer` sur `zai-glm-5-3` / `max` ne rattrape pas ce déficit : il coûte presque le double, laisse les deux mêmes fiches présentes et ne trouve qu'**un** défaut medium certain en contre-revue, contre deux pour le titulaire. Plus cher et pas meilleur : il n'est pas retenu.
- Les revues ne sont pas vides pour autant — 3 à 7 constats vérifiés par cellule, correctifs réels (champs nuls, ligatures `œ`/`æ`, `--racine`, ordre du manifeste, dédoublonnage) : c'est le **défaut de fond** qui échappe systématiquement, pas la revue entière.

### Ce que le banc ne conclut pas

- **Aucun reclassement de la grille** : un essai par cellule, une story, un auteur de corpus. Les titulaires restent en place à titre d'indication, non par démonstration.
- **Aucune supériorité affirmée** pour une candidate : au mieux « pas mieux pour plus cher ».
- Le duel 1 ne dit rien de la qualité de `zai-glm-5-3` en développement : l'écart de coût a suffi à l'écarter avant mesure.
- Rien ici ne porte sur `usine-6-12`, `usine-6-13` ni `frugal-ai-workbench`, sortis du périmètre le 2026-12-12.
- Le banc complet (≥ 3 essais par cellule, plusieurs stories, ouverture type T13) reste nécessaire pour trancher.

### Coût du banc

Coût moyen d'une cellule complète : **2,19 $** (de 1,72 à 3,29 $), contre-revues dédoublées comprises (0,26 $). Les deux rôles sur `mistral-large-4-0` fournissent l'essentiel de la facture (89 à 98 % de la chaîne hors cellule du duel 2 candidate) ; les rôles flash et le `lookup` restent sous 0,20 $ par cellule à eux tous. Total engagé : **≈ 20,7 $** pour un plafond de 40 $ (détail des postes et des incidents dans « Total dépensé »). Prix employés : `tarifs.json` du 2026-12-10, corrigé du prix `zai-glm-5-3-flash` (0,15 / 0,50 / 0,03 $) — voir « Défauts de mesure constatés ».
