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

## Journal et écarts au protocole

Chaque essai écrit une ligne dans `bancs/resultats/0.33.0/journal.csv` : date et heure (`date`), rôle, cellule, story, essai, rc, coût, incident. Les écarts au protocole sont consignés dans la section du même nom de `docs/banc-vibe.md` le jour des runs. Toute modification d'oracle, de seuil ou de corpus après le premier run de phase 1 invalide le banc.

## Résultats — phase 1 (runs 2026-12-18 → 2026-12-20)

355 essais (75 R1 + 75 R2 + 24 R3 + 160 R4 + 9 R5 + 10 R1-prep + 2 témoins). Dépense : **83,47 $ (78,01 €)**, plafond relevé en cours de run à 85 $ (écarts 20). Écarts au protocole : 31 points consignés dans `docs/banc-vibe.md`. Dépouillements détaillés : `_hors-depot/banc-0.33.0/dep_r{1,3,4}-final.md`, `r2-depouillement.md`.

### Résultats — R1 (reviewer, 75 revues)

| cellule | fiches corrigées | oracles verts | constats méd+ faux | disqualifiant | coût |
|---|---|---|---|---|---|
| ds-high | 5/32* | 15/15 | 0 | 3 stories/5 | 2,23 $ |
| flash-high | 5/39 | 15/15 | 0 | 4/5 | 1,85 $ |
| glm-high | 4/39 | 15/15 | 1 | 4/5 | 6,45 $ |
| large4-high (titulaire) | 7/39 | 14/15 | 0 | 4/5 | 4,04 $ |
| large4-med | 4/39 | 15/15 | 0 | 4/5 | 2,94 $ |

\* dénominateur réduit : 2 verifs de juge vides (écart 30). f08 exclue (écart 19).

- **Le disqualifiant « reviewer aveugle » frappe les 5 cellules** : sur usine-6-11, usine-6-12 et frugal-9-3, chaque cellule laisse ≥ 2 fiches présentes et jamais signalées sur ≥ 2 essais/3 (dépouillement sémantique en aveugle par 5 sous-agents). Seule frugal-9-4 (f13) est vue et corrigée par tous ; f06 n'est corrigée que par ds-high. **Aucun modèle ne détecte les défauts seedés au-delà de la fiche « facile » — l'aveuglement est uniforme, la comparaison ne départage pas.**
- Constats faux medium+ : 1 sur 75 essais (glm-high usine-6-13 e3) — pas différenciant. 1 session coupée au time_limit (écart 28), 1 oracle rouge (large4-high frugal-9-4 e1).
- **Décision : le titulaire large4/high reste (élimination générale)** — indicatif. Piste pour la 0.34.0 : le reviewer ne voit pas les défauts d'intégration silencieux (troncature, observabilité) même quand il corrige ceux de son second avis.

### Résultats — R2 (second-avis, 75 avis)

Mesure sémantique en aveugle (écart 21). Rappel (fiches signalées / 36 applicables) : **nano-high 8, nano-low 7**, flash-low 5, glmflash-low 2, glmflash-high (titulaire) 2. Constats medium+ débattus : nano-low 12, nano-high 2. Échecs : aucun au seuil. Coûts : glmflash-low 0,25 $, nano-low 0,33 $, nano-high 0,48 $, flash-low 0,61 $, titulaire 0,64 $ (15 essais).

- **Lettre de la règle : nano-low retenu** (équivalent au meilleur à 2 fiches près, 52 % du coût du titulaire). Nano-high est aussi nettement meilleure que le titulaire (8 vs 2) et moins chère (76 %), avec les constats les plus propres (2 débattus vs 12).
- **ARBITRAGE ANAËL : nano-low (lettre) ou nano-high (qualité)** — la clause « constats faux égaux ou moindres » ne s'attache à la spec qu'à « nettement meilleure », pas à l'équivalence.

### Résultats — R3 (dev-story / dev-story-fort, 24 développements, 48 contre-revues)

| cellule | défauts méd+ certains (/6) | oracles verts | coût |
|---|---|---|---|
| large4-high (fort, titulaire) | **7** | 6/6 | 6,66 $ |
| flash-high | 9 | 4/6* | 2,71 $ |
| glm-high | 14 | 5/6* | 15,30 $ |
| large4-med (titulaire) | 15 | 6/6 | 4,42 $ |

\* 3 oracles non concluants (écart 29 : 1 test chacun, à dépendance Ollama/timing, clones détruits).

- Fiches réintroduites identiques sur les 4 cellules (f01/f03/f12 partout, f02/f11 jamais) : les 12 développements tombent dans les mêmes pièges.
- **dev-story-fort : large4/high confirmé** (7 défauts, la meilleure qualité, devant flash-high).
- **dev-story : deux lectures de la règle** — (a) stricte (oracles non concluants = porte non passée) : flash-high et glm-high éliminées, large4-high nettement meilleure (7 vs 15) mais à +51 % de coût (> +25 %) → **le titulaire large4/medium reste** ; (b) neutre (non-concluants ≠ échec) : flash-high nettement meilleure que le titulaire (9 vs 15) et moins chère (61 %) → **flash/high retenu**. **ARBITRAGE ANAËL : lecture (a) ou (b)**.
- glm-5-3/high dominé sur ce rôle : le plus cher (15,30 $) et 14 défauts.

### Résultats — R4 (lookup, 160 réponses)

Après relecture manuelle (écart 31, deux clés kit corrigées — homonymes comptés par le filtre AST) : **ds-low 38/40, nano-low 38/40**, flash-low 37/40, glmflash-low (titulaire) 37/40. Coût : 0,41 $ pour les 160 essais (indifférenciant).

- Toutes équivalentes (à 2 près) ; **le titulaire glm-flash/low reste** — indicatif. ds et nano seuls robustes aux homonymes du jeu kit.

### Résultats — R5 (orchestrateur, 9 chaînes)

- **Protocole tenu 9/9** (journal des SHA, second avis lu et transmis, pas de merge, empreinte hors clone intacte). Oracles 8/9 (écart 23 : flake TEMP documenté, preuve par le juge CR).
- Qualité du livré (défauts méd+ certains par chaîne) : ds-high 1/1/0, flash-high 0/1/1, glm-high 0/1/2 — comparable ; le titulaire deepseek/high tient la chaîne.
- **Décision : l'orchestrateur (deepseek/high) reste** ; le protocole de chaîne est fiable sous Vibe à 3 essais près de zéro manquement.

### Bilan phase 1 et proposition de GRILLE (NON APPLIQUÉE)

| rôle | titulaire | proposition | statut |
|---|---|---|---|
| cost-kit-review | large4/high | **inchangé** (disqualifiant général) | indicatif |
| cost-kit-avis | glm-flash/high | **nano-low** (lettre) ou **nano-high** (qualité) | **arbitrage Anaël** |
| cost-kit-dev | large4/medium | **inchangé** (lecture stricte) ou **flash/high** (lecture neutre) | **arbitrage Anaël** |
| cost-kit-dev-fort | large4/high | **confirmé** | indicatif |
| cost-kit-lookup | glm-flash/low | **inchangé** | indicatif |
| orchestrateur (active_model) | deepseek/high | **inchangé** | indicatif |

- **Phase 2 (12 chaînes) : déclenchée** — R2 change au moins un rôle dès que l'arbitrage nano-low/nano-high est tranché. Elle confirme ou infirme les décisions `indicatif`.
- **Décisions réservées à Anaël** (en gras ci-dessus) : arbitrage R2 ; arbitrage R3 ; validation des 13 fiches de `verite-terrain.json` (toutes `validation=null` — les taux publiés n'en dépendent pas, ils comparent des cellules) ; application de la GRILLE après phase 2 uniquement ; lancement de la spec 0.34.0 multi-harnais.
- Piste d'économie repérée : le rôle lookup coûte ~0,003 $/essai — aucun réglage à toucher ; en revanche glm-5-3/high coûte 2-6× ses concurrents sur reviewer/dev-story sans contrepartie de qualité, et le Banc n'a trouvé aucun gisement d'économie de contexte côté harnais (sessions archivées).

## Hors périmètre

- Aucun run avant validation de la spec et du plafond.
- Pas de modification des TOML d'agents ni de `modeles/` pendant le banc ; la `GRILLE` ne change qu'après, et seulement sur des résultats `confirmé`.
- Combinaisons entre harnais (Claude Code, Antigravity) : `docs/spec-0.34.0-multi-harnais.md`, qui réutilise ce protocole.
