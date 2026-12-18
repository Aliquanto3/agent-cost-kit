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

## Hors périmètre

- Aucun run avant validation de la spec et du plafond.
- Pas de modification des TOML d'agents ni de `modeles/` pendant le banc ; la `GRILLE` ne change qu'après, et seulement sur des résultats `confirmé`.
- Combinaisons entre harnais (Claude Code, Antigravity) : `docs/spec-0.34.0-multi-harnais.md`, qui réutilise ce protocole.
