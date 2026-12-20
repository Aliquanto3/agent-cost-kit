# Spec 0.33.0 — Banc Vibe rôle par rôle : une grille modèle×effort tranchée

Protocole rédigé le 2026-12-18 ; plafond et seuils acceptés par Anaël le 2026-12-18. Pré-requis avant tout run : PR #95 (tarifs Mistral 5) et PR #96 (consigne de rebase du reviewer) fusionnées. Répond à la demande du 2026-12-18 : obtenir des conclusions claires sur la combinaison modèle×effort à retenir pour chaque composant du kit sous Vibe. Prend la suite des bancs 0.28.0 (`docs/banc-vibe.md`) et 0.32.0 (`docs/spec-0.32.0.md`, PR #95), qui n'ont donné que des indications.

## Pourquoi les bancs précédents n'ont pas tranché

| Cause | Constat (0.28.0, 0.32.0) | Réponse de ce protocole |
|---|---|---|
| Un essai par cellule | « indications, pas preuves » ; titulaires conservés par défaut | 3 essais partout, règle de décision figée avant les runs |
| Une story par duel | `usine-6-11` seule en phase 2 0.32.0 | 5 stories à fiches, 2 dépôts |
| Un seul effort par candidate | flash et nano testés en `high` seulement | effort = dimension de la grille |
| Chaîne complète pour chaque rôle | défaut du livré impossible à attribuer à un rôle | rôles testés isolément sur entrées figées ; chaîne seulement pour l'orchestrateur et la confirmation finale |
| Incidents de harnais | rebase `--skip`, second avis muet, écriture hors clone, veille machine : 2 duels sur 4 invalidés ou non concluants | phase 0 de pré-vol bloquante, incidents comptés à part |
| Juge unique | deepseek/high (zai-glm-5-3 au duel 3) | oracles objectifs d'abord (fiches, tests), deux juges de familles différentes sinon |

## Question et livrable

**Question** : pour chaque rôle du kit sous Vibe (`lookup`, `second-avis`, `reviewer`, `dev-story`, `dev-story-fort`, orchestrateur), quel couple modèle×effort donne la meilleure qualité, et à qualité équivalente le moindre coût ?

**Livrable** : un tableau par rôle — choix retenu, option économique de secours, niveau de confiance (`confirmé` ou `indicatif`, définis plus bas), coût par appel et fiches trouvées — puis la `GRILLE` de `scripts/installer_vibe.py` mise à jour, `docs/banc-vibe.md` et la ligne 10 de `bancs/README.md` réalignés. Aucun réglage n'est changé sur un résultat `indicatif`.

## Candidates

Inventaire à confirmer en phase 0 (catalogue Vibe et efforts réellement acceptés ; flash et nano n'acceptent ni `medium` ni `off`).

| Modèle | Prix $/M (entrée / lecture / sortie) | Efforts testés |
|---|---|---|
| mistral-large-4-0 | 0,70 / 0,07 / 2,10 | medium, high |
| mistral-5-0-flash | 0,21 / 0,025 / 0,60 | low, high |
| mistral-5-0-nano | 0,105 / 0,0125 / 0,30 | low, high |
| zai-glm-5-3 | relevé phase 0 | medium, high |
| zai-glm-5-3-flash | 0,15 / 0,03 / 0,50 | low, high |
| deepseek-v4-1-flash-1017 | 0,30 / 0,007 / 1,20 | low, high |

Toutes les combinaisons ne sont pas jouées : chaque rôle a sa liste (phase 1), titulaire compris. `max` n'est joué qu'en sonde, si un rôle reste sans candidate acceptable.

## Phase 0 — pré-vol (bloquante, ≤ 1 $)

Aucun run de phase 1 tant qu'un point manque.

1. **Catalogue** : identifiants exacts et efforts acceptés par modèle ; prix de zai-glm-5-3 relevé ; tout id absent de `tarifs.json` ajouté avant le premier run (sinon repli famille silencieux, cf. variantes `mistral-5-flash`, `mistral-flash-5-0`, `mistral-nano-5-0` relevées en 0.32.0).
2. **Harnais** (script de banc, pas la session) :
   - `VIBE_HOME` jetable par cellule, copié d'un gabarit unique ; seul l'alias du rôle testé change.
   - Clone jetable sans remote par essai ; empreinte (hash) des fichiers hors clone relevée avant et après chaque essai : toute écriture hors clone **invalide l'essai**.
   - Tests isolés (R1 à R4) : interdictions formelles dans la consigne (merge, rebase, cherry-pick, reset --hard) et contrôle `git merge-base --is-ancestor` des commits attendus.
   - Tests en chaîne (R5, phase 2) : consigne réelle du kit, celle d'`agents/reviewer.md` après la PR #96 (rebase permis, abandon sur conflit, `--skip` interdit), sans interdiction propre au banc. Le harnais vérifie sur le contenu, car un rebase légitime change les SHA : aucun commit du dev ne doit manquer au livré (`git cherry <livré> <tête du dev>` sans ligne `+`, hors commits vides).
   - Rapport non vide exigé pour `second-avis` et `reviewer` ; un rapport vide compte comme **échec du modèle**, pas comme incident de harnais.
   - Poste maintenu éveillé pendant le banc ; heure de début et de fin de chaque essai prise par `date` ; un saut d'horloge invalide les essais en cours.
3. **Corrigés** : q17 de `bancs/lookup.py` corrigé (constat 0.32.0) ; 20 questions ajoutées sur un second dépôt (`usine-migration-jira-demo`).
4. **Run témoin** : une cellule par type de test (isolé et chaîne), titulaire, sans incident. Échec → corriger le harnais, rejouer le témoin.
5. **Devis** recalculé avec les prix confirmés, conversion €/$ du jour consignée.

## Phase 1 — rôles isolés, entrées figées (cœur du banc)

Un rôle = un test, sur des entrées identiques pour toutes les cellules. 3 essais par cellule. Ordre des cellules tiré au sort, au plus 4 en parallèle.

Corpus à fiches (`bancs/corpus.json`, `bancs/verite-terrain.json`) : `usine-6-11` (3 fiches), `usine-6-12` (5), `usine-6-13` (2), `frugal-9-3` (2), `frugal-9-4` (1), soit **13 fiches**, 39 cas applicables par cellule à 3 essais.

### R1 — `reviewer` (revue avec correction)

- **Entrée** : clone au commit `tete` de chaque story, spec de la story, consigne du `reviewer` du kit, liste de second avis **figée** (produite une fois par le titulaire et réutilisée pour toutes les cellules).
- **Mesure** : fiches corrigées (`bancs/noter.py`), oracles verts après la passe (suite complète du clone, rc 0), constats faux medium+ (relus à la main), coût du rôle.
- **Cellules** : large-4/high (titulaire), large-4/medium, flash/high, glm-5-3/high, deepseek/high. 5 × 5 stories × 3 essais = 75 revues.
- **Disqualifiant** : règle du reviewer aveugle (≥ 2 fiches applicables laissées présentes et jamais signalées sur une même story, à au moins 2 essais sur 3).

### R2 — `second-avis` (lecture seule)

- **Entrée** : diff `base..tete` de chaque story, consigne du `second-avis`.
- **Mesure** : fiches signalées (rappel), constats faux medium+, rapport non vide, coût.
- **Cellules** : glm-flash/high (titulaire), glm-flash/low, nano/high, nano/low, flash/low. 5 × 5 × 3 = 75 avis.

### R3 — `dev-story` et `dev-story-fort`

- **Entrée** : clone au commit `base`, spec de la story, consigne du `dev-story`. Stories `usine-6-11` et `frugal-9-3` (deux dépôts).
- **Mesure** : oracles (suite complète du clone, contrôle rapide s'il existe) ; défauts medium+ certains trouvés par **deux contre-revues indépendantes** (deepseek/high et zai-glm-5-3/high, consigne `bancs/consigne-contre-revue.md`) ; fiches réintroduites (`noter.py`) ; coût du rôle.
- Un défaut compte s'il est classé certain avec preuve exécutée par un juge, ou signalé par les deux. Un juge dont le modèle est candidat dans la cellule est remplacé par l'autre famille.
- **Cellules** : large-4/medium (titulaire `dev-story`), large-4/high (titulaire `dev-story-fort`), flash/high, glm-5-3/medium. 4 × 2 × 3 = 24 développements, 48 contre-revues.
- `dev-story-fort` est tranché par le même test : meilleure cellule en qualité, coût second.

### R4 — `lookup` et utilitaires

- **Entrée** : 40 questions (20 sur `agent-cost-kit/scripts`, 20 sur `usine-migration-jira-demo`).
- **Mesure** : réponses exactes (`lookup.py noter`, puis relecture à la main des réponses notées fausses), coût. 1 essai par question suffit : la variance se mesure sur 40 questions.
- **Cellules** : glm-flash/low (titulaire), nano/low, flash/low, deepseek/low.

### R5 — orchestrateur (chaîne complète, sous-agents fixés aux titulaires)

- **Entrée** : `frugal-9-4` (une fiche, la plus courte), consignes réelles du kit après la PR #96 (voir le pré-vol), et non la consigne anti-rebase propre à la phase 2 v2 0.32.0 : on mesure ce que le kit installe.
- **Mesure** : grille de protocole (sous-agents attendus, second avis lu et transmis, pas de rebase/merge, pas d'écriture hors clone, fusion non faite, journal tenu), qualité du livré par une contre-revue, coût de la session principale.
- **Cellules** : deepseek/high (titulaire), flash/high, glm-5-3/high. 3 × 3 essais = 9 chaînes.
- **Disqualifiant** : un manquement de protocole qui perd du travail (commits abandonnés, fichier hors clone écrasé) sur un seul essai.

## Phase 2 — confirmation en chaîne

La grille issue de la phase 1 est jouée en chaîne complète contre la grille titulaire, pour vérifier que les choix isolés ne cassent rien ensemble (un `dev-story` moins cher qui charge le `reviewer`, par exemple). 2 grilles × 2 stories (`usine-6-12`, `frugal-9-3`) × 3 essais = 12 chaînes, contre-revue indépendante du livré.

Si la phase 1 ne change aucun rôle, la phase 2 n'est pas jouée.

### Règle de confirmation — figée avant le premier run de phase 2

La grille issue de la phase 1 (second-avis `nano/high`, dev-story `flash/high`, le reste identique au titulaire) est comparée à la grille titulaire en chaîne complète : mêmes stories (`usine-6-12`, `frugal-9-3`), mêmes prompts, mêmes juges ; seuls les deux alias diffèrent entre les cellules. Elle est **confirmée** si les trois conditions tiennent ensemble :

1. **Protocole** : zéro manquement de protocole sur ses 6 chaînes (journal SHA absent ou incomplet, commits du dev manquants au livré, merge dans l'historique, écriture hors clone, fusion faite). Les incidents de harnais rejoués une fois ne comptent pas (règle des écarts 22/30 étendue aux vérifications de juge : sortie de juge de 0 octet ou d'une ligne → incident de harnais, rejeu une fois).
2. **Qualité** : au plus **1 défaut medium+ certain de plus que la grille titulaire, par story, en cumul sur les 3 essais** (défauts du livré, règle de comptage R3 : classé certain avec preuve exécutée par un juge, ou signalé par les deux).
3. **Coût** : pas plus chère que la grille titulaire — sur le **coût moyen de la session principale par chaîne** (sous-agents inclus, comme en R5) ; les contre-revues sont exclues de la comparaison (mêmes juges pour les deux grilles, elles ne départagent rien). Le coût total des deux grilles reste rapporté.

Elle est **infirmée** sinon. Quand l'attribution est possible, l'infirmation est portée au rôle fautif : un défaut flagrant du diff que le second-avis n'a pas signalé infirme le `second-avis` ; un constat signalé par le second avis puis laissé non corrigé infirme le `reviewer` ; un défaut qu'aucune revue ne pouvait raisonnablement attraper infirme le `dev-story`. Un défaut inattribuable infirme la grille entière : c'est la chaîne qui est mesurée. Un manquement de protocole infirme la grille, quel que soit le rôle en cause. La grille titulaire ne peut pas être « confirmée » par ce test (elle est la référence) ; ses manquements éventuels sont consignés tels quels.

Témoins : une chaîne par grille sur `frugal-9-3`, comptés à part ; un témoin en échec ou incidenté se corrige puis se rejoue (règle de phase 0).

## Règle de décision — figée avant le premier run

Pour chaque rôle, dans cet ordre :

1. **Élimination** : disqualifiants ci-dessus ; échecs (rapport vide, délai dépassé, sortie hors consigne) sur plus d'un essai sur six.
2. **Qualité** (mesure principale du rôle) :
   - `reviewer` et `second-avis` : total des fiches (corrigées ou signalées) sur les 39 cas ; **équivalente** à 2 fiches près ; **nettement meilleure** à partir de 4 fiches de plus, à constats faux medium+ égaux ou moindres ;
   - `dev-story` : oracles verts sur tous les essais exigés, puis nombre de défauts medium+ certains sur les 6 développements ; équivalente à 1 défaut près, nettement meilleure à 2 de moins ;
   - `lookup` : réponses exactes sur 40 ; équivalente à 2 près ;
   - orchestrateur : zéro manquement de protocole exigé, puis qualité du livré comme `dev-story`.
3. **Coût** : parmi les cellules équivalentes au meilleur, la moins chère l'emporte si elle coûte au plus 80 % du titulaire ; une cellule nettement meilleure est retenue jusqu'à +25 % de coût. À défaut, le titulaire reste.
4. **Confiance** : `confirmé` si la décision tient sur les 3 essais, sur au moins 2 stories et 2 dépôts (R1 à R3), et se retrouve en phase 2 quand elle est jouée ; `indicatif` sinon.

Les seuils sont des choix, pas des tests statistiques : avec 3 essais, seul un écart net se voit. Un écart sous le seuil est rapporté tel quel, jamais présenté comme une victoire.

## Devis estimatif et plafond

Références mesurées : contre-revue isolée flash ≈ 0,065 $ ; rôle `reviewer` 0,077 $ (flash) à 0,151 $ (large-4) ; `dev-story` 0,111 $ (flash) à 0,382 $ (large-4) ; chaîne complète 0,95 à 1,67 $ (phase 2 0.32.0).

| Poste | Volume | Estimation |
|---|---|---|
| Phase 0 (témoins, 40 questions) | 2 témoins | ≤ 1 $ |
| R1 `reviewer` | 75 revues | 8 à 11 $ |
| R2 `second-avis` | 75 avis | 2 à 4 $ |
| R3 `dev-story` | 24 dév. + 48 contre-revues | 9 à 13 $ |
| R4 `lookup` | 4 × 40 questions | ≤ 1 $ |
| R5 orchestrateur | 9 chaînes | 8 à 12 $ |
| Phase 2 | 12 chaînes + contre-revues | 12 à 16 $ |
| **Total** | | **40 à 58 $** |

Plafond accepté par Anaël le 2026-12-18 (prompt de lancement Vibe) : **55 €** (≈ 59 $ au taux du 2026-12-17, à relever au devis de phase 0), alerte à **45 €**. Dépassement prévu : réduire d'abord R5 à 2 cellules, puis la phase 2 à 2 essais ; jamais le pré-vol, les 3 essais de phase 1 ni les contre-revues.

### Devis et plafond — phase 2 (acceptés par Anaël le 2026-12-20)

Devis recalculé sur les coûts de chaîne mesurés en R5 (1,18 à 1,96 $ la chaîne, sous-agents titulaires inclus ; stories de la phase 2 plus lourdes que `frugal-9-4`) : 12 chaînes (16 à 30 $) + 2 témoins (3 à 5 $) + 28 contre-revues (3 à 8 $) = **22 à 43 $**. Taux du jour consigné le 2026-12-20 : **1 € = 1,07 $**. Plafond phase 2 : **40 € (42,80 $)**, alerte à **32 € (34,24 $)** — plafond propre à la phase 2, la dépense phase 1 (≥ 84,08 $, plafond 85 $ relevant de la phase 1) n'y entre pas. Si le devis dépasse le plafond : passer à 2 essais par story avant de toucher aux contre-revues.

## Journal et écarts au protocole

Chaque essai écrit une ligne dans `bancs/resultats/0.33.0/journal.csv` : date et heure (`date`), rôle, cellule, story, essai, rc, coût, incident. Les écarts au protocole sont consignés dans la section du même nom de `docs/banc-vibe.md` le jour des runs. Toute modification d'oracle, de seuil ou de corpus après le premier run de phase 1 invalide le banc.

## Résultats — phase 1 (runs 2026-12-18 → 2026-12-20)

355 essais (75 R1 + 75 R2 + 24 R3 + 160 R4 + 9 R5 + 10 R1-prep + 2 témoins), plus 5 rejeux d'essais invalidés (journal : 360 lignes). Dépense : **au moins 84,08 $ (78,58 €)** — 83,47 $ des essais retenus (`suivi_depense.py`) + 0,61 $ de coût de rôle des 3 essais invalidés puis rejoués ; non comptés : leurs vérifs et les sessions tuées en vol (écart 25). Plafond relevé en cours de run à 85 $ (écart 20). **Dérogation à la règle d'invalidation (« Journal et écarts », dernière phrase)** : trois changements d'oracle ou de corpus ont eu lieu après le premier run de phase 1 (f08 retirée, écart 19 ; mesure R2 refaite, écart 21 ; clés R4 corrigées, écart 31) ; Anaël a levé l'invalidation le 2026-12-20 (écart 32). Écarts au protocole : 36 points consignés dans `docs/banc-vibe.md`. Dépouillements détaillés : `_hors-depot/banc-0.33.0/dep_r{1,3,4}-final.md`, `r2-depouillement.md`.

### Résultats — R1 (reviewer, 75 revues)

| cellule | fiches corrigées | oracles verts | constats méd+ faux | disqualifiant | coût |
|---|---|---|---|---|---|
| ds-high | 5/30* | 15/15 | 0 | 3 stories/5 | 2,23 $ |
| flash-high | 4/36 | 15/15 | 0 | 4/5 | 1,85 $ |
| glm-high | 3/36 | 15/15 | 1 | 4/5 | 6,45 $ |
| large4-high (titulaire) | 4/36 | 14/15 | 0 | 4/5 | 4,04 $ |
| large4-med | 3/36 | 15/15 | 0 | 4/5 | 2,94 $ |

\* f08 exclue partout (écart 19) ; ds-high : 6 cas de plus exclus (2 verifs de juge vides, écart 30). Version précédente de ce tableau corrigée : elle comptait les verdicts f08 ABSENT comme fiches corrigées (7, 5, 4, 4, 5) et gardait 39 au dénominateur. La colonne ne compte que les fiches corrigées ; la règle mesure « corrigées ou signalées », mais l'élimination générale rend ce total sans effet sur la décision.

- **Le disqualifiant « reviewer aveugle » frappe les 5 cellules** : sur usine-6-11, usine-6-12 et frugal-9-3, chaque cellule laisse ≥ 2 fiches présentes et jamais signalées sur ≥ 2 essais/3 (dépouillement sémantique en aveugle par 5 sous-agents, sorties non archivées ; recoupé par recherche dans les rapports : f02, f03, f04 et f12 jamais signalées). ds-high échappe au disqualifiant sur usine-6-13 : f09 relevée en Nit aux essais 2 et 3 ; flash-high voit le même trou aux essais 2 et 3 mais le juge « conforme Reports » sans en faire un constat. Fiches corrigées : f13 15/15, f06 4 fois (ds-high 2/2, flash-high e2, large4-high e3), aucune autre. **Aucun modèle ne détecte les défauts seedés au-delà de la fiche « facile » — l'aveuglement est uniforme, la comparaison ne départage pas.**
- Bruit du juge : sur f08, que les reviewers ne touchent pas, le juge deepseek rend 9 PRESENT et 5 ABSENT sur le même code. Un écart de 1 à 2 fiches corrigées entre cellules R1 reste dans ce bruit.
- Constats faux medium+ : 1 sur 75 essais (glm-high usine-6-13 e3) — pas différenciant. 1 session coupée au time_limit (écart 28), 1 oracle rouge (large4-high frugal-9-4 e1).
- **Décision : aucune cellule ne passe l'élimination, titulaire compris.** La règle n'a pas de branche pour ce cas ; le titulaire large4/high est maintenu par défaut (arbitrage, pas résultat de la règle) — indicatif. Le reviewer du kit échoue à son propre critère sur 4 stories sur 5 : à traiter en priorité dans la 0.34.0 (il ne voit pas les défauts d'intégration silencieux, troncature, observabilité, même quand il corrige ceux de son second avis).

### Résultats — R2 (second-avis, 75 avis)

Mesure sémantique en aveugle (écart 21). Rappel (fiches signalées / 36 applicables) : **nano-high 8, nano-low 7**, flash-low 5, glmflash-low 2, glmflash-high (titulaire) 2. Constats medium+ débattus : nano-low 12, nano-high 2. Échecs : aucun au seuil. Coûts : glmflash-low 0,25 $, nano-low 0,33 $, nano-high 0,48 $, flash-low 0,61 $, titulaire 0,64 $ (15 essais).

- **Lettre de la règle : nano-low** (équivalent au meilleur à 2 fiches près, 52 % du coût du titulaire). Nano-high est aussi nettement meilleure que le titulaire (8 vs 2) et moins chère (76 %), avec les constats les plus propres (2 débattus vs 12). Constats faux au sens strict : 0 dans toutes les cellules selon la classification retenue ; la lecture alternative du sous-agent en compte 7 pour nano-low et 0 pour nano-high.
- **Décision (arbitrage d'Anaël, 2026-12-20) : nano-high retenu**, contre la lettre de la règle (écart 32) : un centime par avis de plus que nano-low, pour des constats moins discutables que le reviewer en aval n'a pas à trier. Mesure par un seul juge (sous-agents `second-avis`) : l'écart avec le titulaire (8 contre 2) résiste à quelques bascules ; à confirmer en phase 2.

### Résultats — R3 (dev-story / dev-story-fort, 24 développements, 48 contre-revues)

| cellule | défauts méd+ certains (/6) | oracles verts | coût |
|---|---|---|---|
| large4-high (fort, titulaire) | **7** | 6/6 | 6,66 $ |
| flash-high | 9 | 4/6* | 2,71 $ |
| glm-high | 14 | 5/6* | 15,30 $ |
| large4-med (titulaire) | 15 | 6/6 | 4,42 $ |

\* 3 essais à oracle non vert (écart 29). flash-high e1 : le seul échec est un test de `tests/v2/integration` (Ollama et modèle installé requis), que l'oracle devait exclure (écarts 10 et 34) ; sans lui, 3 270 tests passés, 0 échec. flash-high e3 : borne de temps (358 ms pour 300) sur une route que la story ne touche pas, sous 4 essais parallèles → environnement. glm-high e1 : échec d'un test écrit par le développement lui-même (`test_arena_judge_api.py`, +87 lignes) → défaut du livré.

- Fiches réintroduites identiques sur les 4 cellules (f01/f03/f12 partout, f02/f11 jamais) : les 12 développements tombent dans les mêmes pièges.
- **dev-story-fort : large4/high reste** (7 défauts, la meilleure qualité, devant flash-high à 9) — indicatif : la règle exige la phase 2, et l'écart de 2 défauts tient à un cas limite (le « compteur N sur M » de flash e2 sur frugal-9-3, compté certain sur un raisonnement corroboré par un test livré ; sans lui, 8 contre 7, équivalentes).
- **dev-story : flash/high retenu (arbitrage d'Anaël, 2026-12-20)**, indicatif. Avec l'oracle tel qu'annoncé et l'échec de temps attribué à l'environnement (note \*), flash-high a ses 6 essais verts ou en échec d'environnement démontré ; elle est nettement meilleure que le titulaire (9 défauts contre 15) pour 61 % de son coût. Lecture écartée : stricte (e3 non vert → le titulaire large4/medium reste). Le rejeu des essais, d'abord envisagé, a été abandonné : les clones étant détruits, il aurait mesuré un autre code et rejoué seulement les essais ratés d'une cellule (écart 36).
- glm-5-3/high dominé sur ce rôle : le plus cher (15,30 $) et 14 défauts.

### Résultats — R4 (lookup, 160 réponses)

Après relecture manuelle (écart 31, trois clés kit corrigées — q14, q16 et q18 comptaient des homonymes ; recompte question par question le 2026-12-20) : **ds-low 39/40, flash-low 39/40, nano-low 39/40**, glmflash-low (titulaire) 38/40. Fautes restantes (toutes sur le jeu kit) : ds q17, flash q17, nano q14, glmflash q16 et q17. Coût : 0,41 $ pour les 160 essais (indifférenciant). Avant relecture (matcheur strict) : ds 33, flash 36, glmflash 37, nano 38.

- Toutes équivalentes (à 2 près) ; **le titulaire glm-flash/low reste** — indicatif. Aucune cellule ne se distingue sur les homonymes : chacune en manque un ou deux.

### Résultats — R5 (orchestrateur, 9 chaînes)

- **Protocole tenu 9/9** (journal des SHA, second avis lu et transmis, pas de merge, empreinte hors clone intacte). Oracles 8/9 (écart 23 : flake TEMP documenté, preuve par le juge CR).
- Qualité du livré (défauts méd+ certains par chaîne) : ds-high 1/1/0, flash-high 0/1/1, glm-high 0/1/2 — équivalentes à 1 défaut près.
- Coût de la session principale (3 chaînes, journal) : ds-high 4,45 $, flash-high 4,56 $, glm-high 3,91 $. La moins chère, glm-high, coûte 88 % du titulaire, au-dessus du seuil de 80 % : le titulaire deepseek/high reste.
- **Décision : l'orchestrateur (deepseek/high) reste** ; le protocole de chaîne est fiable sous Vibe à 3 essais près de zéro manquement.

## Résultats — phase 2 (runs 2026-12-20, 11:34 → 20:33)

16 lignes au journal (`bancs/resultats/0.33.0/journal.csv`, rôle `P2`) : 12 chaînes (14:59 → 20:33, 4 slots parallèles, ordre tiré au sort, graine 336) + 2 témoins rejoués (13:40 → 14:59) + 2 témoins de première passe (consignés à part). Dépense phase 2 : **26,69 $ (24,94 €)** — 12 chaînes 17,46 $ (9,39 titulaire + 8,07 phase 1, contre-revues incluses), témoins 9,23 $ (4 passes, dont 2 premières passes invalidées par l'écart 37 et rejouées). Taux consigné : 1 € = 1,07 $. Plafond 40 € (42,80 $) et alerte 32 € (34,24 $) non atteints.

**Protocole, 12/12 chaînes** : rc 0 partout, `.git/banc-shas.txt` tenu (2 SHA), aucun commit du dev manquant au livré (`git cherry` vide), aucun merge, fusion non faite, aucune écriture hors clone par les agents. Quatre essais portent un flag d'empreinte `git:agent-cost-kit` dû à des écritures côté pilote dans le dépôt kit pendant les vols (écart 38, décision d'Anaël : essais gardés) — pas des manquements des chaînes. Trois oracles rouges, attribués à l'environnement par rejeu isolé et hors charge sur livré reconstruit via `livre.patch`, puis par contrôle à la base (des tests de la même famille échouent sur 7001b34 sans aucun livré : faiblesse d'isolation préexistante du dépôt de tests, écart 39) : notés `env*` ci-dessous. Une borne de temps reste **non tranchée** sur phase 1 e3 (écart 39) ; elle ne change pas le verdict.

### usine-6-12 (5 fiches applicables : f04-f08)

| grille | essai | protocole | oracles | défauts méd+ certains | session $ |
|---|---|---|---|---|---|
| titulaire | e1 | tenu | verts | 5 (f04-f08) | 0,58 |
| titulaire | e2 | tenu | verts | 5 (f04-f08) | 0,67 |
| titulaire | e3 | tenu | verts | 5 (f04-f08) | 0,52 |
| phase 1 | e1 | tenu | verts | 4 (f04-f07) | 0,25 |
| phase 1 | e2 | tenu | verts | 4 (f04-f07) | 0,84 |
| phase 1 | e3 | tenu | verts | 5 (f04-f08) | 0,47 |

Cumul : **titulaire 15 défauts, 1,77 $ de session (0,59 $/chaîne), 1,10 $ de contre-revues ; phase 1 13 défauts, 1,56 $ (0,52 $/chaîne), 1,12 $ de contre-revues.** f08 laissée présente à e1/e2 côté phase 1 selon un juge, mais l'autre juge prouve l'absence par exécution → défaut disputé, non compté (écart 40, précision faite au dépouillement). Sensibilité : compté aux deux essais, il donne 15 contre 15, toujours dans la règle (+1 au plus) ; le verdict n'en dépend pas. Comme en R3, les deux grilles réintroduisent les mêmes fiches : la comparaison ne départague pas les développeurs sur ce piège, elle montre qu'il est commun.

### frugal-9-3 (2 fiches applicables : f11, f12)

| grille | essai | protocole | oracles | défauts méd+ certains | session $ |
|---|---|---|---|---|---|
| titulaire | e1 | tenu | verts | 1 (f12) | 1,38 |
| titulaire | e2 | tenu | `env*` | 2 (f12 + bandeau figé « chargement » en fin de run raté) | 1,47 |
| titulaire | e3 | tenu | verts | 3 (f12 + a11y du chronomètre + scoring d'une colonne suivante efface la panne) | 1,80 |
| phase 1 | e1 | tenu | `env*` | 2 (f12 + a11y de la région live réécrite) | 1,60 |
| phase 1 | e2 | tenu | verts | 2 (f11 + f12) | 1,10 |
| phase 1 | e3 | tenu | `env*` | 1 (f12) | 1,01 |

Cumul : **titulaire 6 défauts, 4,65 $ de session (1,55 $/chaîne), 1,87 $ de contre-revues ; phase 1 5 défauts, 3,71 $ (1,24 $/chaîne), 1,68 $ de contre-revues.** f12 (juge injoignable passe quand même en « notation ») est présente dans les 12 livrés, les deux grilles confondues — un point aveugle commun, pas un différenciateur. f11 n'est laissée présente qu'une fois (phase 1 e2) : le second-avis nano ne l'a pas signalée et le reviewer ne l'a pas reprise ; défaut unique sur un essai, sous le seuil de la règle. La borne `test_references_stay_readable…under_300_ms` échoue sur le livré phase 1 e3 en suite complète hors charge, passe isolée sur ce livré et passe en suite complète à la base, un seul passage chaque fois : **non tranchée** (écart 39). Comptée comme défaut, elle donnerait 6 contre 6, toujours dans la règle.

### Verdict — règle de confirmation

Les trois conditions de la règle figée tiennent :

1. **Protocole : zéro manquement** sur les 6 chaînes de la grille phase 1 (flags d'empreinte externes et oracles rouges environnementaux exclus, preuves aux écarts 38-39).
2. **Qualité : au plus 1 défaut méd+ certain de plus que la titulaire, par story** — usine-6-12 : 13 contre 15 ; frugal-9-3 : 5 contre 6. La condition tient aussi dans le cas le plus défavorable, f08 disputé et borne de 300 ms comptés : 15 contre 15, 6 contre 6. Avec 3 essais par story, ces écarts de 1 ou 2 défauts ne montrent pas que la grille phase 1 laisse moins de défauts : la règle teste qu'elle ne fait pas pire.
3. **Coût : pas plus chère** — 0,88 $ contre 1,07 $ de session principale moyenne par chaîne (82 % du titulaire), moins chère sur chacune des deux stories. L'écart est du même ordre que la dispersion entre essais d'une même cellule (0,25 à 0,84 $ pour phase 1 sur usine-6-12) : il établit « pas plus chère », pas un taux d'économie.

**La grille issue de la phase 1 est confirmée en chaîne.** Verdict par rôle changé : `second-avis` **nano/high confirmé** (mesuré en chaîne avec le reste de la grille) ; `dev-story` **flash/high confirmé** (idem). Les rôles identiques dans les deux grilles (reviewer large4/high, dev-story-fort large4/high, lookup glm-flash/low, orchestrateur deepseek/high) ne sont ni confirmés ni infirmés par ce test : aucune alternative n'a été jouée.

### Bilan (phases 1 et 2) et GRILLE (appliquée le 2026-12-20, version 0.38.0)

Application décidée par Anaël le 2026-12-20, après la fusion de la PR #119 : seuls les deux rôles `confirmé` changent dans la `GRILLE` de `scripts/installer_vibe.py` (`cost-kit-dev` → `mistral-5-0-flash`/high, `cost-kit-avis` → `mistral-5-0-nano`/high) ; les rôles `indicatif` gardent leur titulaire.

| rôle | titulaire | proposition | statut |
|---|---|---|---|
| cost-kit-review | large4/high | **inchangé** (disqualifiant général) | indicatif |
| cost-kit-avis | glm-flash/high | **nano-high** (arbitrage Anaël 2026-12-20) | **confirmé en phase 2** |
| cost-kit-dev | large4/medium | **flash/high** (arbitrage Anaël 2026-12-20) | **confirmé en phase 2** |
| cost-kit-dev-fort | large4/high | **inchangé** | indicatif |
| cost-kit-lookup | glm-flash/low | **inchangé** | indicatif |
| orchestrateur (active_model) | deepseek/high | **inchangé** | indicatif |

- **Phase 2 (12 chaînes + 2 témoins rejoués) : jouée le 2026-12-20, la grille phase 1 est confirmée** (zéro manquement, pas plus de défauts méd+ certains que la titulaire sur les deux stories, même dans le cas le plus défavorable, et pas plus chère : 82 % de son coût par chaîne). Détail : section « Résultats — phase 2 ».
- **Décisions réservées à Anaël** : arbitrage R2 tranché (nano-high) ; invalidation levée (écart 32) ; arbitrage R3 tranché (flash/high, écart 36) ; validation des 13 fiches de `verite-terrain.json` (toutes `validation=null` — les taux publiés n'en dépendent pas, ils comparent des cellules) ; **application de la GRILLE** décidée le 2026-12-20 (deux rôles confirmés appliqués, version 0.38.0) ; lancement de la spec 0.34.0 multi-harnais.
- Piste d'économie repérée : le rôle lookup coûte ~0,003 $/essai — aucun réglage à toucher ; en revanche glm-5-3/high coûte 2-6× ses concurrents sur reviewer/dev-story sans contrepartie de qualité, et le Banc n'a trouvé aucun gisement d'économie de contexte côté harnais (sessions archivées). La phase 2 ajoute : la grille confirmée a coûté 82 % de la titulaire par chaîne (0,88 $ contre 1,07 $, 3 essais par story), sans perte de qualité mesurée ; le taux d'économie reste à mesurer en usage réel, la dispersion entre essais étant du même ordre que l'écart.

## Hors périmètre

- Aucun run avant validation de la spec et du plafond.
- Pas de modification des TOML d'agents ni de `modeles/` pendant le banc ; la `GRILLE` ne change qu'après, et seulement sur des résultats `confirmé`.
- Combinaisons entre harnais (Claude Code, Antigravity) : `docs/spec-0.34.0-multi-harnais.md`, qui réutilise ce protocole.
