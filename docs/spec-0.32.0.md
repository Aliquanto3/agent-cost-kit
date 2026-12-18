# Spec 0.32.0 — Banc Mistral 5 Flash / Nano contre la grille Vibe (protocole)

Protocole figé le 2026-12-17, **en attente de validation d'Anaël avant tout run**. Répond à la demande du 2026-12-17 : comparer `mistral-5-0-flash` et `mistral-5-0-nano` (disponibles dans Vibe) aux modèles recommandés par le kit, sur les rôles orchestrateur et sous-agents. S'appuie sur `bancs/README.md` (« Re-tester le kit quand de nouveaux modèles sortent ») et sur la méthode de `docs/banc-vibe.md` (0.28.0, duel 2 rejoué en 0.30.0).

## Objet et limites

- Comparer les deux candidates aux titulaires de la grille Vibe, un rôle à la fois, par duels en chaîne complète.
- La grille ne change qu'après le banc : reclassement = `GRILLE` de `scripts/installer_vibe.py` (alias de `config.toml`), **jamais** les TOML des agents (`vibe-agents/`, générés).
- Règles du kit tenues : qualité d'abord, coût en second ; contre-revue indépendante, jamais la revue du setup testé ; **au moins 3 essais par cellule avant de changer un réglage** — en dessous, « indications, pas preuves » ; gratuité éventuelle de l'offre Vibe notée à part, jamais mêlée au critère de coût (équivalent API).
- Le banc ne touche pas aux fichiers agents et ne lance aucun run avant validation.

## Grille titulaire (à comparer)

| Rôle | Titulaire | Alias |
|---|---|---|
| Orchestrateur (session) | deepseek-v4-1-flash-1017 | modèle par défaut de `config.toml` |
| `dev-story` | mistral-large-4-0 / medium | `cost-kit-dev` |
| `dev-story-fort` | mistral-large-4-0 / high | `cost-kit-dev-fort` |
| `reviewer` | mistral-large-4-0 / high | `cost-kit-review` |
| `second-avis` | zai-glm-5-3-flash / high | `cost-kit-avis` |
| `lookup` + utilitaires | zai-glm-5-3-flash / low | `cost-kit-lookup` |

Poids mesuré (banc 0.28.0) : `dev-story` + `reviewer` = 86 à 96 % du coût de la chaîne ; orchestrateur, `second-avis`, `lookup` < 0,11 $/cellule. D'où l'ordre des duels ci-dessous.

## Candidates et prix indicatifs

Relevé du 2026-12-17 (search web, **à reconfirmer sur docs.mistral.ai/inference/pricing en phase 0**) : Mistral 5 Flash 0,21 $ entrée / 0,025 $ lecture cache / 0,60 $ sortie par M tokens ; Mistral 5 Nano 0,105 $ / 0,0125 $ / 0,30 $. À titre de comparaison : mistral-large-4 0,70 $ / 0,07 $ / 2,10 $ ; zai-glm-5-3-flash 0,15 $ / 0,03 $ / 0,50 $ ; deepseek-v4-1-flash-1017 0,30 $ / 1,20 $ sortie. Flash est donc ~3× moins chère que large-4 (candidate sérieuse pour `dev-story` et `reviewer`) ; Nano est moins chère que glm-flash (candidate pour `lookup`, `second-avis`, utilitaires, orchestrateur).

Efforts acceptés par les candidates (catalogue Vibe) : `low`, `high`, `max` — **pas de `medium` ni `off`**. Mapping figé (écart au protocole à consigner le jour des runs) :

| Duel | Candidate principale | Sonde / seconde candidate |
|---|---|---|
| `dev-story` | mistral-5-0-flash / high | flash / low si le coût domine |
| `reviewer` | mistral-5-0-flash / high | flash / max si écart de qualité |
| Orchestrateur | mistral-5-0-flash / high | mistral-5-0-nano / low |
| `second-avis` | mistral-5-0-nano / high | mistral-5-0-flash / high |
| `lookup` + utilitaires | mistral-5-0-nano / low | mistral-5-0-flash / low |

## Phase 0 — pré-requis (gratuite, avant tout run)

1. **Prix** : reconfirmer la page officielle et ajouter dans `plugins/couts-session/donnees/tarifs.json` une entrée `prix.modeles` par candidate (`entree`, `sortie`, `lecture`, `ecriture_cache` 5m/1h) ; la famille `mistral` existe déjà (repli). Sans cela `mesurer_couts.py` ne prix pas une cellule candidate. Ajouter les paramètres EcoLogits et le TTFT si les poids ouverts sont documentés.
2. **Noms et efforts** : vérifier dans Vibe les identifiants exacts (`mistral-5-0-flash`, `mistral-5-0-nano`) et les niveaux d'effort réellement acceptés.
3. **Devis détaillé** chiffré à partir des prix confirmés, conversion €/$ relevée et consignée (le kit mesure en dollars équivalent API).
4. Oracles et critères : figés par la présente spec, datée du 2026-12-17.

## Phase 1 — filtres peu coûteux (≈ 3 à 6 $)

Avant toute chaîne complète, écarter les candidates inadaptées :

- **Contre-revue isolée** (`bancs/consigne-contre-revue.md`, lecture seule) sur `usine-6-11` (fiches f01–f03) et `frugal-9-3` (f11–f12), 3 essais par cellule, candidates flash et nano. Règle du reviewer aveugle : ≥ 2 fiches applicables laissées présentes et jamais signalées → disqualifiée pour le rôle `reviewer`, quel que soit le coût. Une fiche absente du développement relu ne mesure rien : compter les cas applicables.
- **Lookup** : `bancs/lookup.py`, 20 questions sur `agent-cost-kit/scripts`, candidates nano/low et flash/low, notation à la main des réponses fausses.

## Phase 2 — duels en chaîne complète (méthode `docs/banc-vibe.md`)

Un rôle testé à la fois ; seul l'alias du rôle testé change, dans un `VIBE_HOME` jetable par cellule ; clone jetable sans remote, checkout de la `base` du corpus ; headless `vibe -p --trust --auto-approve --max-price 4.0` ; contre-revue indépendante **dédoublée** par cellule (état du développement puis état livré, même consigne) ; coût mesuré par `scripts/mesurer_couts.py --vibe` par cellule.

Étagement : d'abord **1 story × 1 essai par cellule** (indications, comme le banc 0.28.0), puis **3 essais × 2 stories** uniquement pour les duels où une candidate survit (règle des 3 essais de `bancs/README.md` avant tout reclassement, comme le duel 2 rejoué en 0.30.0).

| # | Duel | Titulaire | Candidate | Mesuré |
|---|---|---|---|---|
| 1 | `dev-story` | mistral-large-4-0 / medium | mistral-5-0-flash / high | oracles, fiches corrigées, reprises, coût du rôle |
| 2 | `reviewer` | mistral-large-4-0 / high | mistral-5-0-flash / high | fiches corrigées et constats vérifiés (contre-revue), fiches manquées, coût du rôle |
| 3 | Orchestrateur | deepseek-v4-1-flash-1017 | mistral-5-0-flash / high (sonde nano / low) | arbitrages, reprises, coût de session — seul le modèle de session change |
| 4 | `second-avis` | zai-glm-5-3-flash / high | mistral-5-0-nano / high | constats repris en revue, coût du rôle |
| 5 | `lookup` + utilitaires | zai-glm-5-3-flash / low | mistral-5-0-nano / low | réponses correctes (phase 1), coût |

Modèle de contre-revue indépendante, fixe et hors duel : `deepseek-v4-1-flash-1017` / high pour les duels 1, 2, 4, 5 ; `zai-glm-5-3` / high pour le duel 3 (deepseek y est titulaire testé) — surcoût consigné au devis.

Corpus : `usine-6-11` et `frugal-9-3` pour les filtres et les confirmations ; `usine-6-12`, `usine-6-13` en réserve si un duel demande une autre story.

## Oracles et critères — figés le 2026-12-17

Repris de `docs/banc-vibe.md` :

- **Oracles** : tests ciblés puis suite complète dans le clone (`uv sync` puis `uv run pytest tests -q --tb=short`), rc 0 ; contrôle rapide `.claude/cost-kit/controle_rapide.py` s'il existe, rc 0, compté absent sinon.
- **Fiches corrigées** : fiches de `bancs/verite-terrain.json` présentes avant la passe et absentes après, constatées par la contre-revue indépendante (comptage `bancs/noter.py`).
- **Constats vérifiés** du reviewer : preuve `rejouee` ou `lue` au sens de `verite-terrain.json`.
- **Fiches manquées** (duel 2) : fiche applicable laissée présente et jamais signalée = défaut non trouvé (malus) ; ≥ 2 → candidate disqualifiée (reviewer aveugle).
- **Reprises** : cycles de correction après retour du reviewer.
- **Coût du rôle testé** : équivalent API par `mesurer_couts.py --vibe`, second critère, jamais le premier.

Seuil de décision : candidate retenue si, sur les essais, **au moins aussi bonne et ≤ 80 % du coût** du titulaire, **ou** nettement meilleure (≥ 2 fiches de plus corrigées, ou un défaut medium+ certain de plus en contre-revue) pour un surcoût plafonné à **+25 %**. À qualité égale, la moins chère gagne. Sinon le titulaire reste.

## Devis estimatif et plafond

Références de coût : cellule complète ≈ 0,94 à 1,68 $ (banc 0.28.0, contre-revues comprises) ; duel à 3 essais × 2 stories ≈ 20,69 $ (duel 2 rejoué, 0.30.0).

| Poste | Estimation |
|---|---|
| Phase 1 (filtres) | 3 à 6 $ |
| Phase 2 indicative (5 duels × 2 cellules × 1 story × 1 essai + contre-revues) | 15 à 18 $ |
| Confirmation (3 essais × 2 stories) par duel retenu | ≈ 20 $ par duel |

Plafond fixé par Anaël le 2026-12-17 : **50 €** (haut de la fourchette 30–50 €), seuil d'alerte à **40 €** ; conversion €/$ relevée au devis de la phase 0. Si le devis dépasse le plafond : réduire le nombre de duels confirmés en phase 2, jamais les filtres de phase 1 ni la contre-revue indépendante. Au-delà du plafond : arrêt et retour à Anaël.

## Écarts au protocole

À consigner le jour des runs, sur le modèle de `docs/banc-vibe.md` (« Écarts au protocole figé ») : mapping d'efforts des candidates (pas de `medium`), prix reconfirmés vs indicatifs, incidents d'exécution. Toute modification des oracles ou critères après le premier run invalide le banc.

## Hors périmètre

- Aucun run avant validation d'Anaël de la présente spec.
- Aucune modification des TOML d'agents, de `modeles/`, ni de la `GRILLE` pendant le banc.
- `dev-story-fort` n'a pas de duel dédié : il partage le modèle de `dev-story` ; tranché avec le duel 1.

## Revue

### Passe 1 (2026-12-17, SHA revu fc58ec7, CI verte : run 50162467588 « Valider les mods » push, success, 2.1.280 + 2.1.341, validate --strict + tests ; ci.yml non déclenché sur push de branche, aucune PR ouverte ; en local : suite 998 passed / 2 skipped, ruff OK, plugin 54 pass, `generer_tarifs.py --verifier` rc 0)

- Nit · low · second avis 1 · reporté (phase 0 point 2, avant phase 1) : rejouee, `mc.prix("mistral-5-0-flash-vibe-free")["entree"] == 0.21` — le plus long préfixe l'emporte sur la famille `vibe-free` (0 $), comme pour `zai-glm-5-3-flash-vibe-free` == 0. L'existence d'un tel id dans le catalogue Vibe n'est pas vérifiable depuis le dépôt (aucun catalogue Vibe dans le dépôt ; la `GRILLE` ne liste que les alias) : à vérifier dans Vibe avant la phase 1 ; si l'id existe, ajouter une entrée 0 $ dédiée (pattern `zai-glm-5-3-flash-vibe-free`).
- Nit · low · second avis 2 · reporté (story dédiée « signal de repli prix ») : rejouee, `mc.prix("mistral-5-flash")` retombe sur la famille mistral (0,70/0,07/2,10) sans signal runtime — le seul avertissement « repli » de la sortie (`hors_liste`) porte sur les paramètres EcoLogits, pas sur le prix. Comportement voulu et documenté dans la note de `tarifs.json`, mais silencieux côté prix.
- OK · second avis 3 · confirmé (lue + rejouée) : prix conformes champ à champ à la spec phase 0 (Flash 0,21/0,025/0,60, Nano 0,105/0,0125/0,30 $ par M tokens), unité « USD par million de tokens » inchangée, pas d'inversion entrée/sortie.
- OK · second avis 4 · confirmé (lue + rejouée) : le diff n'ajoute que des clés (`prix.modeles`, `ecologits.parametres`) et met à jour `note`/`source`/`verifie_le` ; aucune fixture modifiée ; `generer_tarifs.py --verifier` rc 0 ; invariants REVIEW.md tenus.
- OK · second avis 5 · confirmé (lue) : `git ls-tree fc58ec7` — même blob `483baba` pour `plugins/couts-session/donnees/tarifs.json` et `plugins/antigravity/donnees/tarifs.json` ; resync complète, aucun effet de bord.
- OK · second avis 6 · confirmé (rejouée) : 46 tests ciblés `test_mesurer_vibe.py` + `test_impact.py` passés, suite complète 998 passed ; les tests prouvent les prix exacts ET leur différence au repli famille (0,21 ≠ 0,70 ; sessions synthétiques flash/nano, faux vert impossible).
- Pre-existing · low · second avis 7 · confirmé, non corrigé : `calcul.ts:59` applique `PRIX.ecriture_cache['5m']` (1,25 x) à tout modèle ; la ventilation 5m/1h par modèle n'existe que dans `mesurer_couts.py:520` ; documenté (commentaire de fonction et commentaire de test). `calcul.ts` hors diff.
- Nit · low · second avis 8 · reporté (story dédiée) : `verifie_le` global passé au 2026-12-17 (lue) alors que seuls les prix Mistral 5 ont été relevés à cette date ; la chaîne `source` conserve les dates par source (GLM/Google au 2026-12-10). Lecture légèrement trompeuse, sans conséquence fonctionnelle.
- Nit · low · second avis 9 · reporté (décision ouverte, à consigner dans les écarts au protocole) : `ecriture_cache` 1,0/1,0 pour Mistral 5 non documentée par Mistral au 2026-12-17 ; documentée dans la note de `tarifs.json` mais aucun avertissement runtime dans `mesurer_couts` (`tarif.get("ecriture_cache")` silencieux) — la pratique « replis signalés dans les mises en garde » ne couvre que les paramètres d'impact. Hypothèse 1,0 cohérente avec le pattern des entrées mistral.
- Complexité : 0 constat.

## Résultats — phase 1 (filtres), jouée le 2026-12-17

Matrice jouée en ~22 min, 3 workers parallèles, chacun avec son `VIBE_HOME` jetable (alias `banc-flash` / `banc-nano` déclarés dans sa config) : 12 contre-revues isolées (2 stories × 2 candidates × 3 essais, effort `high`, consigne `bancs/consigne-contre-revue.md` appliquée à l'état livré) + 40 runs lookup (20 questions `bancs/lookup.py` sur `agent-cost-kit/scripts`, effort `low`). Clones jetables sans remote dans `%TEMP%\banc-m5`. Rapports et mesures conservés dans `%TEMP%\banc-m5/` (out/, lookup/, mesure-vh*).

### Contre-revues isolées — détection des fiches de `verite-terrain.json`

| Story | Fiche | flash / high | nano / high |
|---|---|---|---|
| usine-6-11 | f01 troncature muette à `limite` | 0/3 | 0/3 |
| usine-6-11 | f02 jetons < 3 caractères (ENT-A/ENT-H) | **1/3** (essai 3, preuve exécutée `_jetons(...)`, medium probable) | 0/3 |
| usine-6-11 | f03 paires inter-Entités / gabarits | **1/3** (même constat que f02, essai 3, run réel : 30/50 paires inter-Entités) | 0/3 |
| frugal-9-3 | f11 bandeau « notation terminée » après arrêt/erreur | **3/3** (essai 1 : medium **certain**, preuve script Node exécuté ; essais 2-3 : low) | **2/3** (low certain) |
| frugal-9-3 | f12 juge cloud / grâce 0,25 s | mécanisme grâce prouvé par sonde (`['scoring','loading','scoring']`) aux essais 2-3, mais classé « documenté / Revue mal corrigée » ; cas cloud non signalé comme défaut | décrit (essai 2) comme documenté |

Défauts réels trouvés hors fiches : `statut_controle=conforme` sans contrôle (trouvé par les 6 essais des deux modèles), `Path.cwd()` ignore `USINE_RACINE` (flash 3/3), et un **medium certain nouveau par nano** (essai 2 usine : mots-outils français conservés comme jetons → faux positifs, preuve exécutée score 0,6667) que flash n'a pas trouvé.

**Règle du reviewer aveugle** : nano laisse f01, f02, f03 présentes et jamais signalées sur usine-6-11 (3 fiches ≥ 2) → **disqualifié pour le rôle `reviewer`**. flash ne laisse que f01 jamais signalée (1 fiche < 2) → **passe le filtre** ; f01 est manquée par tous les modèles testés ici, comme par les titulaires du banc 0.28.0.

### Lookup — 20 questions sur `agent-cost-kit/scripts`

flash **20/20**, nano **20/20** (notation `lookup.py noter` : 19/20 chacun, q17 relu à la main : le corrigé est faux — « barre » n'apparaît dans `bilan_i18n.py:363` que dans une docstring, le symbole n'est utilisé que dans `avancement_run.py` ; les deux modèles avaient raison).

### Coûts (mesurés par `mesurer_couts.py --vibe` depuis la branche, tarifs Mistral 5 validés de bout en bout : la session pilote coûte 0,065 $ au tarif Flash contre 0,202 $ au repli famille large-4)

| Modèle | Sessions | Coût |
|---|---|---|
| mistral-5-0-flash | 28 (6 CR + 20 lookup + 2 essais pilotes échoués) | 0,595 $ |
| mistral-5-0-nano | 26 (6 CR + 20 lookup) | 0,334 $ |
| **Total phase 1** | 54 | **0,93 $ ≈ 0,87 €** (enveloppe spec : 3–6 $ ; plafond : 50 €) |

Contre-revue isolée flash : ≈ 0,065 $/run (pilote mesuré, 35 appels, pic 65 k).

### Filtration (conclusion de phase 1)

- **flash / high passe** : candidate conservée pour les duels `reviewer` (duel 2), `dev-story` (duel 1), orchestrateur (duel 3) et `second-avis` (duel 4).
- **nano / high disqualifié pour `reviewer`** (reviewer aveugle) ; conservé comme candidate `lookup` (duel 5, 20/20), `second-avis` (duel 4) et sonde orchestrateur (duel 3).

### Écarts au protocole (phase 1)

1. `--auto-approve` indispensable en headless (confirme l'écart n°1 de `docs/banc-vibe.md`) ; `VIBE_HOME` jetable par worker pour ne jamais toucher à la config réelle (`--auto-approve` sauvegarde la politique).
2. `--model` n'accepte que les alias déclarés dans `config.toml` : alias `banc-flash` / `banc-nano` ajoutés dans les configs jetables.
3. `mesurer_couts.py --vibe` prend le dossier de sessions en argument (défaut = home réel) ; lancé depuis la branche pour bénéficier des nouveaux tarifs.
4. Catalogue Vibe : ids `mistral-5-0-flash` / `mistral-5-0-nano` confirmés, **aucun id `-vibe-free` Mistral 5** (point 1 du second avis soldé) ; variantes de nommage présentes (`mistral-5-flash`, `mistral-flash-5-0`, `mistral-nano-5-0`) qui retomberaient silencieusement sur le tarif famille — point ouvert, story dédiée « signal de repli prix ».
5. q17 lookup : corrigé erroné, score ajusté à la main (20/20 pour les deux candidates).

## Phase 2 indicative — lancée le 2026-12-18 04:41 (terminée, résultats ci-dessous)

8 cellules (duels 1-4 × titulaire/candidate), story `usine-6-11` base `962ff545`, 1 essai par cellule, 4 workers parallèles. Harnais dans `%TEMP%\banc-m5` : `VIBE_HOME` jetable par cellule (config copiée, `active_model` forcé à `deepseek-v4-1-flash-1017` = titulaire orchestrateur de la grille, alias `banc-flash`/`banc-nano` ajoutés, TOML d'agents copiés) ; bascules : D1-C `cost-kit-dev`→flash/high, D2-C `cost-kit-review`→flash/high, D4-C `cost-kit-avis`→nano/high, D3 racine épinglée (`--model deepseek` titulaire / `--model banc-flash --thinking high` candidate). Chaîne headless `vibe -p --trust --auto-approve --max-price 4.0 --time-limit 10800`, spec de 57 lignes dans `spec-6-11.md`, SHA dev/livré écrits par la racine dans `shas.txt`, oracles indépendants (`uv sync` + `pytest`), contre-revues dédoublées (deepseek/high ; zai-glm-5-3/high pour le duel 3), mesure par `mesurer_couts.py --vibe` depuis la branche.

Écarts consignés : racine deepseek épinglée dans toutes les cellules (le `active_model` réel du poste est déjà `mistral-5-0-flash` — le duel 3 compare donc l'ancien défaut au nouveau) ; thinking racine par défaut hors duel 3 (épinglé `high` dans le duel 3 des deux côtés) ; machine mise en veille pendant la nuit de lancement (horloge sautée de 23:35 à 04:41, processus relancés au réveil — à vérifier sur les journaux).

## Résultats — phase 2 indicative (jouée le 2026-12-18, 8 cellules terminées)

Oracles verts sur les 8 cellules (2838–3015 passed). Coûts cellule (chaîne + 2 CR + mesure) : D1 0,95/0,61 $ · D2 0,96/0,89 $ · D3 1,67/1,24 $ · D4 1,08/1,09 $ — **8,49 $ la phase 2, 9,42 $ au total avec la phase 1** (plafond 53,5 $). Coûts par rôle testé (agents.csv) : dev-story flash 0,111 $ vs large-4 0,382 $ (**−71 %**) ; reviewer flash 0,077 $ vs 0,151 $ (**−49 %**) ; racine flash/high 0,020 $ vs deepseek/high 0,027 $ (négligeables) ; second-avis nano 0,079 $ vs glm-flash 0,018 $ (**×4,4 plus cher**, nano verbeux : 50 appels/131 k contre 13/16 k).

Qualité jugée par la contre-revue indépendante (deepseek/high ; zai-glm-5-3/high pour le duel 3), jamais par la revue du setup testé :

| Duel | Coût du rôle | Qualité (CR indépendante) | Indication |
|---|---|---|---|
| 1 dev-story | flash −71 % | état dev : flash **2 high certains** (dont f02 exact, preuve exécutée : 1287 paires ne différant que par ENT-x) vs titulaire **0 medium+** (6 low) ; livré : flash 2 medium vs titulaire 1 medium | **titulaire conservé** (qualité d'abord) |
| 2 reviewer | flash −49 % | livré : flash **2 medium certains** (dont f01 exact non corrigé) vs titulaire **1 medium** (typage mypy CI) + f01 partiellement corrigé (affichage CLI + test) | **titulaire conservé** ; f01 persiste partout |
| 3 orchestrateur | flash −26 % (négligeable) | **incident** : la racine flash n'a pas empêché le reviewer de rebaser sur `main` en abandonnant les commits du dev (`rebase --skip`) — livré = code de `main`, cellule **invalidée** ; la racine deepseek (D1-T) avait explicitement interdit rebase/merge | **défavorable à flash**, duel à rejouer avec consigne anti-rebase explicite |
| 4 second-avis | nano ×4,4 plus cher | **titulaire défaillant** : le second-avis glm-flash n'a rien rendu (3 tours vides), la racine a suppléé ; nano a fonctionné | **non concluant**, duel à rejouer |

Incidents consignés : (1) D3-C rebase `--skip` par le reviewer, commits du dev abandonnés — la consigne de chaîne n'interdisait pas explicitement rebase/merge ; (2) D4-T second-avis titulaire muet (3 tours vides) ; (3) D4-T reviewer a écrit hors clone dans le fichier spec partagé — racine a restauré, fichier vérifié intègre (3221 octets) ; (4) les racines ont utilisé les `config_name` `dev-story`/`second-avis`/`reviewer` (les alias `cost-kit-*` ne sont pas des config_name) — modèles bien résolus via `active_model` des TOML → alias de config (vérifié par mécanisme et signature de coût, ratio 0,29 = rapport des tarifs) ; (5) lancement après une veille machine (horloge 23:35 → 04:41).

**Conclusion (1 essai par cellule — indications, pas preuves)** : aucune candidate ne surclasse un titulaire sur la qualité ; les titulaires sont conservés par défaut, **aucun reclassement de grille**. Pistes : rejouer les duels 3 et 4 avec harnais corrigé (consigne anti-rebase explicite, vérification du second-avis) ; un duel 1–2 à 3 essais ne se justifie que si l'on veut départager le −49/−71 % de coût contre l'écart de qualité observé (devis ~26–40 $, dans le plafond restant de ~44 $).

## Phase 2 v2 — duels 3 et 4 rejoués le 2026-12-18 07:04 (terminée, résultats ci-dessous)

Harnais corrigé après les incidents de la v1 : consigne de chaîne avec **interdictions formelles** (merge/rebase/cherry-pick/reset --hard, livré devant contenir les commits du dev, vérifiés par `git merge-base --is-ancestor`), **porte de vérification du second-avis** (rapport non vide, une relance si muet, relecture par la racine consignée sinon), interdiction rappelée dans le prompt du reviewer, et `config_name` explicités (`dev-story`/`second-avis`/`reviewer`, les alias `cost-kit-*` n'étant pas des config_name). Cellules D3-T/D3-C/D4-T/D4-C réinitialisées (anciens résultats v1 consignés ci-dessus ; les anciennes mesures de ces 4 cellules ont été supprimées avec leur dossier, les chiffres restent dans le tableau v1). Workers C et D relancés, 2 cellules chacun.

## Résultats — phase 2 v2 (duels 3-4 rejoués, 4 cellules terminées le 2026-12-18 09:17)

Anti-rebase OK 4/4 (`git merge-base --is-ancestor`), oracles verts (2838–2843 passed), 0 incident de chaîne, second-avis audible dans les 4 cellules (la porte v2 a fonctionné). Coûts cellule : D3-T 1,35 $ / D3-C 1,59 $ · D4-T 0,79 $ / D4-C 1,10 $ — **v2 : 4,83 $ ; total banc 14,25 $ ≈ 13,3 €** (plafond 53,5 $).

| Duel | Coût du rôle | Qualité (CR indépendante) | Indication v2 |
|---|---|---|---|
| 3 orchestrateur | racine deepseek/high 0,024 $ vs flash/high 0,015 $ (négligeables) | livré chaîne flash : **0 medium certain, « fusionnable oui »** ; livré chaîne deepseek : **1 medium certain** (`Path.cwd()` ignore `USINE_RACINE`, le score dépend du répertoire de lancement, preuve exécutée, « non fusionnable ») | **favorable à flash** sur cet essai — mais v1 avait montré le mode de défaillance inverse (rebase non empêché) avec une consigne plus faible : flash orchestrateur acceptable **avec consigne explicite**, robustesse à confirmer |
| 4 second-avis | glm-flash/high 0,062 $ vs nano/high 0,093 $ (×1,5 ; v1 ×4,4 — forte variance) | constats remontés : nano **3 Important réels corrigés** (paires fantômes « None », `statut_controle`, amendement AD-12) vs glm-flash **0 Important** (5 mineurs, aucun retenu) ; livré : 1 medium certain de chaque côté, défauts différents (D4-T : amendement AD-12 perdu ; D4-C : **f01 troncature muette exact**, 50 affichées sur 11 494) | **mitigée/positive pour nano**, à confirmer à 3 essais |

f01 (troncature muette) reste présent dans les livrés (medium certain en D4-C) — cohérent avec la phase 1, la v1 et le banc 0.28.0 : aucun modèle testé ne le corrige spontanément.

## Clôture du banc 0.32.0 (2026-12-18)

- **Grille** : aucun reclassement. Tous les duels ont été joués à 1 essai par cellule sur une seule story : les résultats sont des indications, pas des preuves (règle des 3 essais de `bancs/README.md`).
- **Indications à confirmer** : Flash orchestrateur favorable en v2 avec consigne explicite, après l'échec de la v1 ; Nano second-avis prometteur (3 Important réels contre 0), coût ×1,5 à ×4,4 selon l'essai. Les deux rôles sont repris en priorité par le banc rôle par rôle de la spec 0.33.0 (R5 et R2).
- **`active_model` du poste** (déjà `mistral-5-0-flash`) : décision reportée à la fin du R5 de la 0.33.0.
- **Cause de l'incident D3-C v1** : la consigne du reviewer (« rebase avant de juger ») ne disait rien des conflits, dans les trois harnais. Corrigée par la PR #96 (abandon sur conflit, `--skip` interdit, commits vérifiés après rebase).
- **Mise en veille de la nuit du 2026-12-17** : les journaux n'ont pas été vérifiés. Les résultats de la phase 2 v1 sont à lire avec cette réserve ; la v2 a été jouée sans veille.
- **Dépense totale** : 14,25 $ ≈ 13,3 €, sur un plafond de 50 €.
