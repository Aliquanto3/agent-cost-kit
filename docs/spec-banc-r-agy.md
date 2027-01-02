---
title: "Protocole R-AGY et A1–A4 — chaîne 100 % Antigravity puis apports ciblés de Claude"
status: termine
date: 2026-12-26
branche: feat/banc-r-agy
prerequis: confirmation « phase 5 terminée » d'Anaël
---

# Protocole `R-AGY` et `A1`–`A4` — chaîne 100 % Antigravity et places de Claude

> **Statut** : **étapes 1 (`R-AGY`, 2026-12-27) et 2 (`A1`–`A4`, 2026-12-28) terminées** (41,20 \$ engagés / 50 \$ au total : 12,90 \$ étape 1, 28,29 \$ étape 2 ; `A4/e2` arrêté proprement au plafond). **Décision d'Anaël (2026-12-29)** : `A1` reste le défaut sous Antigravity (`reviewer_harnais: "auto"`), son surcoût face à `R-AGY` est accepté.
> **Nommage** : **`R-AGY`** (étape 1) et **`A1` à `A4`** (étape 2) — disjoints de `R0`, `R1`, `M1`–`M10` et des `M11`–`M12` de la phase 5 (Claude Code).

## Objet

1. **Étape 1 (`R-AGY`)** : mesurer une chaîne de développement **100 % Antigravity**, orchestrée par script Python sans modèle LLM, face à la référence tout-Claude (`R0`).
2. **Étape 2 (`A1` à `A4`)** : mesurer à code de départ égal où un modèle Claude améliore cette chaîne, en remplacement (`A1`, `A4`) ou en passe supplémentaire (`A2`, contrôlée par son témoin `A3`).

> **Note de comparabilité — orchestration** : `R0` utilise un modèle LLM (`claude-opus-5-6`) comme orchestrateur (environ **0,53 \$** sur `usine-6-12` et **0,70 \$** sur `frugal-9-3`), alors que `R-AGY` est orchestrée par un script Python (**0 token LLM** de coordination). Une partie de l'écart de coût entre `R-AGY` et `R0` vient directement de cette différence d'architecture ; elle est toujours rappelée dans la lecture des résultats.

## Ce qui est déjà mesuré

Source : `docs/banc-multi-harnais.md` (branche `origin/feat/banc-neon`) et `docs/banc-agy-pistes.md` (`feat/banc-agy-pistes`).

| Mesure | Valeur observée |
|---|---|
| `R0` (tout Claude, orchestrateur inclus) | 2,62 \$ moy. sur `usine-6-12` (Sonnet 0,69 \$, Haiku 0,04 \$, Opus 1,36 \$, orch. 0,53 \$), **6 défauts** / 3 essais ; 3,81 \$ moy. sur `frugal-9-3` (Sonnet 1,26 \$, Haiku 0,03 \$, Opus 1,81 \$, orch. 0,70 \$), **5 défauts** / 3 essais |
| Développeur `gemini-helium-medium` (M10) | **0,27 à 0,31 \$** sur `usine-6-12`, au niveau de `R0` (7 défauts contre 6) |
| Développeur `gemini-4-neon-medium` (M7) | **0,70 à 1,10 \$** sur `usine-6-12`, **1,68 à 2,27 \$** sur `frugal-9-3` |
| Second avis seul | `gemini-helium-medium` **0,19 à 0,22 \$** (10/27 fiches, 0 faux medium+) ; `gemini-4-neon-medium` **~0,80–1,08 \$** |
| Passe d'Opus sur code déjà relu (M8) | **0,73 \$** moy. |
| Helium à la place de Haiku devant Opus (M9) | Pas mieux que `R0` (13 défauts contre 11 ; 93 % et 97 % de la part rejouée de `R0`) |
| Juge DeepSeek `high` (Vibe) | **~0,15 \$** par livré (seul poste réellement facturé en API directe) ; juge **non constant** d'un livré à l'autre |

## Cadre technique et isolement

- **Dépôt / branche** : `agent-cost-kit`, worktree `agent-cost-kit-wt-agy`, branche `feat/banc-r-agy` (issue d'`origin/feat/banc-p4`).
- **Pilote** : `bancs/phase2-0.34.0/banc_r_agy.py`, plan déterministe `bancs/phase2-0.34.0/plans/R-AGY.json` (graine `345`). Réutilise par import `scripts/lancer_role.py`, `banc_p2.py`, `banc_p3.py`, `banc_p4.py` et `contre_revue_agy.py`, **sans les modifier**.
- **Racine hors dépôt** : `BANC_R_AGY_RACINE`, défaut `../_hors-depot/banc-r-agy`. Journal dédié : `bancs/resultats/r-agy/journal.csv` (évite tout conflit avec la phase 5).
- **Banques antérieures** : `_hors-depot/banc-0.34.0-p2`, `-p3` et `-p4` sont **en lecture seule**, jamais modifiées. Aucun accès ni écriture dans `banc-0.34.0-p5`, `run-neon` ni dans les autres worktrees.
- **Clones et sécurité** :
  - Clones créés par `git clone --no-hardlinks`, sans remote (`origin` supprimé), `main` locale à la base, branche `story`, objets hors histoire et `.git/logs` purgés (`purge_objets`), `uv sync` propre à chaque clone (vérifié : aucun `.pth` vers le clone source).
  - Jamais de `bancs/verite-terrain.json` ni de fiche dans une entrée testée (`fuite()` vérifiée avant chaque appel `second-avis`).
  - `--interdire-lecture` sur tous les worktrees du kit, les deux dépôts de travail, `P2`–`P5`, `run-neon` et tous les dossiers voisins de `_hors-depot` et de la racine `banc-r-agy`, suivi d'une relecture post-hoc de tous les outils appelés (Antigravity, Claude et Vibe). Tout accès abouti hors du clone de l'essai et de ses entrées autorisées (en particulier le clone ou les sorties d'un autre essai, y compris en `A2` et `A3`) est un **incident de protocole qui annule l'essai** (jamais une simple note, jamais rejoué automatiquement).
  - Aucun push, aucune fusion, aucun crédit payant (`useG1Credits: false` garanti par `lancer_role.py`), aucun fichier de secrets lu, `uv run` uniquement (jamais `python` nu).

---

## Étape 1 : `R-AGY`, chaîne entière (100 % Antigravity)

### Architecture

| Rôle | Harnais / commande | Modèle | Passes / règle |
|---|---|---|---|
| **Orchestrateur** | Script Python (`banc_r_agy.py`) | — (0 token LLM) | Séquentiel, 1 essai à la fois |
| **`dev-story`** | `lancer_role.py --harnais antigravity --role dev-story` | `gemini-helium-medium` | 1 appel, commite sur `story`, rapport court (SHA, tests, points ouverts) |
| **`second-avis`** | `lancer_role.py --harnais antigravity --role second-avis` | `gemini-helium-medium` | 1 appel lecture seule, à l'aveugle (`diff.patch` hors specs/revues + spec tronquée) |
| **`reviewer`** | `lancer_role.py --harnais antigravity --role reviewer` | `gemini-4-neon-medium` | 1 passe par défaut, **3 passes au plus** |

### Règle de relance du relecteur

- **Passe 1** : relit le diff complet `base..HEAD`, reprend un par un les constats du second avis Helium et les points ouverts du développeur, corrige les constats Important réels avec test, consigne dans `## Revue` de la spec du clone et commite. Termine par une ligne exacte `Important : N`.
- **Passes 2 et 3** : relancées **seulement si** la passe précédente a commité au moins un correctif de code (fichier hors `.md`, `correctif_code`) **et** annoncé `Important : N` avec `N >= 1`. Limitées au diff du correctif précédent (`sha_avant_passe_prec..HEAD`). Si la dernière ligne est illisible (absence de `Important : N`), la passe suivante part jusqu'à 3 et l'anomalie est notée (même règle que P4). Le second avis n'est pas rappelé.

### Périmètre et conservation des étapes

- **Stories** : `usine-6-12` (base `962ff545`, spec 63 lignes) et `frugal-9-3` (base `7001b34`, spec 107 lignes), **3 essais chacune** (6 chaînes), ordre tiré au sort (graine `345`), mêmes bases, specs et oracles que `R0`.
- **Commits conservés** : chaque essai consigne dans `out/<id>/etapes.json` et `out/<id>/banc-shas.txt` le SHA de départ (`base`), le SHA du développeur (`sha_dev`), le SHA après chaque passe (`detail_passes`) et le `head_apres` final. Le clone, `dev/rapport.md` et `second-avis/rapport.md` sont conservés intacts pour l'étape 2.
- **Plafond proposé** : **20 \$** équivalent API, juge DeepSeek (6 livrés) et rejeux éventuels compris.

---

## Étape 2 : modèles Claude dans la chaîne (`A1` à `A4`)

Appels Claude via `scripts/lancer_role.py --harnais claude --role reviewer --modele opus --effort medium --max-price 3.0`, appels Gemini via `scripts/lancer_role.py --harnais antigravity`. Chaque essai repart d'un **commit déjà payé**, dans un nouveau clone purgé (clone source intact, vérifié par empreinte), afin de comparer à code de départ strictement égal.

### Configurations

| Config | Rôle testé | Point de départ (déjà payé) | Appels payés en étape 2 | Règle des passes |
|---|---|---|---|---|
| **`A2`** | **Claude en plus** | Livré final `R-AGY` (`head_apres`) | 1 passe `opus` (Claude) | **1 passe unique**, revue complète `base..HEAD` même sur code inchangé |
| **`A3`** | **Témoin de `A2`** | Livré final `R-AGY` (`head_apres`) | 1 passe `gemini-4-neon-medium` (AGY) | **1 passe unique**, **même consigne** que `A2` (distingue Claude vs passe supplémentaire) |
| **`A1`** | **Remplacement du relecteur** | `sha_dev` de `R-AGY` (suite de `R-AGY` purgée) + avis Helium et rapport dev de `R-AGY` réutilisés | 1 à 3 passes `opus` (Claude) | Même règle que `R-AGY` (`correctif_code` et `Important >= 1`, 3 passes max) |
| **`A4`** | **Remplacement du développeur** (`usine-6-12` uniquement) | `sha_dev` Sonnet de `R0` (1er SHA de `banc-shas.txt` dans `banc-0.34.0-p2/out`, suite de `R0` purgée) | Avis `gemini-helium-medium` + 1 à 3 passes `gemini-4-neon-medium` (AGY) | Même règle que `R-AGY` (reçoit les points dev `POINTS_DEV` de `R0`) ; **3 essais (`usine-6-12` seulement)** |

### Ordre d'exécution et plafond

- **Ordre figé** : **`A2` et `A3`** (les 12 essais tirés au sort ensemble pour éviter toute dérive temporelle entre `A2` et `A3`), puis **`A1`** (6 essais), puis **`A4`** (**3 essais sur `usine-6-12` uniquement**).
- **Plafond** : **30 \$ au plus** équivalent API, juge DeepSeek et rejeux compris (pas encore de feu vert : à valider après présentation des résultats de l'étape 1). Les bilans et statuts séparent explicitement le **coût Claude**, le **coût Gemini** et le **coût Vibe (juge, réellement facturé)**.
- **Conditions égales à `R0`** : avant tout appel Claude (`A1`, `A2`) ou juge, le pilote vérifie que les agents installés du plugin `agent-cost-kit` correspondent aux empreintes de `R0` (`0.40.1`) et consigne les modèles Claude servis.

---

## Mesures, juge et règles de décision (figées avant le premier essai)

### Mesure des coûts

- **Coût par rôle** : calculé par `scripts/mesurer_couts.py --appels` pour chaque rôle (`dev`, `second-avis`, chaque passe `reviewer`) et vérifié au global par essai. Un coût nul ou non mesuré devient un incident et compte à sa réserve dans le plafond.
- **Séparation par fournisseur** : `cout_gemini_usd`, `cout_claude_usd`, `cout_juge_usd` (facturé), plus `cout_rejeux` hors moyenne propre mais inclus dans le plafond.
- **Coût reconstitué de chaîne complète** :
  - `A1` = `dev(R-AGY) + avis(R-AGY) + passes_Opus(A1)` ;
  - `A2` = `total(R-AGY) + passe_Opus(A2)` ;
  - `A3` = `total(R-AGY) + passe_Neon(A3)` ;
  - `A4` = `dev_Sonnet(R0) + avis_Helium(A4) + passes_Neon(A4)` (part `dev-story` lue dans les transcriptions `R0` de P2 ; si une transcription manque, noté `inconnu`).

### Juge et lecture en aveugle

- **Juge** : DeepSeek `high` par Vibe (`deepseek-v4-1-flash-1017`, `thinking = "high"`), ~0,15 \$ par livré (seul poste réellement facturé). `R0` ayant déjà été jugé par DeepSeek en phase 3 (`_hors-depot/banc-0.34.0-p3/juge/`), il n'est pas rejugé tant que les agents et le juge restent identiques.
- **Clones neutres et tirage vraiment aveugle (`SystemRandom`)** : aucun nom neutre (`J1-*`, `J2-*`, `P-*`) ni ordre de lecture aveugle ne figure dans `plans/R-AGY.json` ni ne dérive de la graine `345`. Leur ordre est tiré avec **`random.SystemRandom`** au moment de `prep` et écrit **uniquement hors dépôt** (`juge/correspondance.json` pour `J1-*`/`J2-*`, `bilan/aveugle-a2-a3/correspondance-a2-a3.json` pour `P-*`). Une relance conserve les correspondances existantes sans les modifier. Les correspondances restent fermées jusqu'au figeage des comptes.
- **Comptage des défauts `Q`** : identique aux phases 3 et 4 — fiche `f08` exclue ; une fiche jugée `PRESENT` compte ; les défauts `medium+` certains restés dans le code (y compris signalés dans `## Revue` mais non corrigés) comptent une seule fois.
- **Contrôle de l'inconstance du juge DeepSeek** : après ouverture de la correspondance, **tout défaut compté dans une configuration est systématiquement recherché dans le code de toutes les autres configurations comparées** ; ce contrôle vérifié dans le code complète le compte aveugle figé avant toute conclusion.
- **Paquets aveugles `A2` vs `A3`** : la commande `aveugle-a2-a3` extrait pour les 12 essais le seul diff de la passe ajoutée (`head_ragy..head_apres`, hors `## Revue`, fichiers Markdown de spec et messages de commit) sous noms neutres `P-<story>-01..12.patch`, avec `correspondance-a2-a3.json` fermée jusqu'au figeage du score.
- **Niveau de preuve** : **`indicatif`** (2 stories, 3 essais par cellule, 1 juge).

### Règles de décision

| Comparaison | « Au niveau » | Gagne sur le coût | Gagne sur la qualité |
|---|---|---|---|
| **`R-AGY` vs `R0`** | `Q(R-AGY) <= Q(R0) + 1` sur chaque story (`<= 7` sur `u612`, `<= 6` sur `f93`) | Au niveau **et** `<= 80 %` de `R0` sur chaque story (`<= 2,10 $` sur `u612`, `<= 3,05 $` sur `f93`) | `<= Q(R0) - 3` cumulés, sans dépasser `Q(R0) + 1` sur une story et sans coûter plus que `R0` |
| **`A1` et `A4` vs `R-AGY`** | `Q <= Q(R-AGY) + 1` sur chaque story | Au niveau **et** coût reconstitué `<= 80 %` de `R-AGY` sur chaque story | `<= Q(R-AGY) - 3` cumulés, sans dépasser `Q(R-AGY) + 1` sur une story (surcoût éventuel soumis à Anaël) |
| **`A2` vs `A3`** | — | Surcoût Claude rapporté au gain net | Compte en aveugle des vrais défauts `medium+` corrigés depuis le même départ `R-AGY` (une régression = **-1**) : il faut **>= 3 défauts nets de plus sur 6 essais** (`score(A2) - score(A3) >= 3`) pour conclure |

---

## Garde-fous et déroulement d'exécution

1. **Un seul banc à la fois sur le poste** : attendre la confirmation d'Anaël que la phase 5 (`M11`/`M12`) est terminée. Verrou de racine (`contre-revues.lock`) pour exclure tout lancement concurrent.
2. **Poste sur secteur et maintenu éveillé** : vérification `GetSystemPowerStatus` (arrêt si sur batterie) avant chaque essai ; `SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)` actif pendant toute exécution.
3. **Arrêts automatiques** :
   - pool non paginé >= **5,0 Go** ;
   - quota Gemini >= **90 % d'utilisation** (reste <= 10 % ou illisible via `agy usage --json`) avant tout appel Antigravity ;
   - quota Claude >= **90 % d'utilisation** (ou `quota.json` absent/illisible, sauf `--sans-quota`) avant tout appel Claude ;
   - plafond de l'étape atteint (**20 \$** en étape 1, **30 \$** en étape 2, réserves et jugements compris, vérifié avant chaque essai et avant chaque passe) ;
   - 3 échecs consécutifs.
4. **Essai pilote d'abord** : lancer `etape1 --only RAGY/usine-6-12/e1`, puis contrôler manuellement : coût mesuré par rôle, isolement (aucun accès interdit), oracles verts, aucune écriture hors clone (`empreinte`), SHAs d'étapes et `second-avis/rapport.md` intacts. Seulement ensuite lancer les 5 essais restants, puis les 6 jugements DeepSeek. Même principe de pilote en étape 2.

---

## Devis par étape et effet attendu sur les quotas

Hypothèses tirées des mesures existantes : Helium dev 0,27–0,31 \$ (`u612`) et ~0,55–0,90 \$ estimés (`f93`, moitié de Neon dev 1,68–2,27 \$) ; Helium avis 0,22 \$ ; Neon relecteur (1–2 passes) 1,00–1,80 \$ (`u612`) et 1,20–2,10 \$ (`f93`) ; passe Opus ajoutée 0,55–1,00 \$ (moy. M8 = 0,73 \$) ; passe Neon ajoutée 0,65–1,10 \$ (~0,85 \$) ; relecture Opus complète (1–3 passes, moy. M9) ~1,08 \$ (`u612`) et ~1,57 \$ (`f93`) ; juge DeepSeek 0,15 \$/livré.

### Étape 1 — `R-AGY` (plafond proposé : 20 \$)

| Lot | Claude eq. API | Gemini eq. API | Vibe (facturé) | Total attendu (fourchette) |
|---|---:|---:|---:|---:|
| `R-AGY` `usine-6-12` (3 essais) | 0,00 \$ | 5,5 \$ (4,5–7,0 \$) | — | 5,5 \$ (4,5–7,0 \$) |
| `R-AGY` `frugal-9-3` (3 essais) | 0,00 \$ | 7,7 \$ (5,9–9,7 \$) | — | 7,7 \$ (5,9–9,7 \$) |
| Juge DeepSeek (6 livrés) | 0,00 \$ | 0,00 \$ | 0,90 \$ (0,85–1,10 \$) | 0,90 \$ (0,85–1,10 \$) |
| **Total Étape 1** | **0,00 \$** | **~13,2 \$ (10,4–16,7 \$)** | **~0,90 \$** | **~14,1 \$ (11,3–17,8 \$)** |

Marge sous le plafond de 20 \$ : **~2 à 6 \$** (couvre un rejeu technique ou une 3e passe sur 1–2 essais).

### Étape 2 — `A2`, `A3`, `A1`, puis `A4` si budget (plafond proposé : 30 \$)

| Lot (dans l'ordre) | Claude eq. API | Gemini eq. API | Vibe (facturé) | Total attendu (fourchette) |
|---|---:|---:|---:|---:|
| `A2` — 1 passe Opus (6 essais) | ~4,4 \$ (3,3–6,0 \$) | 0,00 \$ | ~0,90 \$ | ~5,3 \$ (4,2–6,9 \$) |
| `A3` — 1 passe Neon témoin (6 essais) | 0,00 \$ | ~5,1 \$ (3,9–6,6 \$) | ~0,90 \$ | ~6,0 \$ (4,8–7,5 \$) |
| `A1` — Opus remplace Neon (6 essais) | ~8,0 \$ (6,2–10,5 \$) | 0,00 \$ | ~0,90 \$ | ~8,9 \$ (7,1–11,4 \$) |
| **Sous-total `A2 + A3 + A1`** | **~12,4 \$ (9,5–16,5 \$)** | **~5,1 \$ (3,9–6,6 \$)** | **~2,70 \$** | **~20,2 \$ (16,1–25,8 \$)** |
| `A4` — Sonnet R0 + Helium + Neon (`usine-6-12`, 3 essais + 3 juges) | 0,00 \$ *(déjà payé)* | ~4,8 \$ (3,7–6,1 \$) | ~0,45 \$ | ~5,3 \$ (4,2–6,6 \$) |
| **Total Étape 2 (`A2 + A3 + A1 + A4 u612`)** | **~12,4 \$ (9,5–16,5 \$)** | **~9,9 \$ (7,6–12,7 \$)** | **~3,15 \$** | **~25,5 \$ (20,3–32,4 \$)** |

> **Point budgétaire sur `A4`** : en limitant `A4` à `usine-6-12` (3 essais), l'étape 2 complète (`A2 + A3 + A1 + A4`) est attendue à **~25,5 \$** et tient sous le plafond de **30 \$**.

### Effet attendu sur les quotas

Calibré sur `docs/banc-agy-pistes.md` (~0,33–0,37 % hebdo et ~1,2 % de fenêtre 5 h par dollar eq. API Gemini) et `docs/banc-multi-harnais.md` (P0.5, P2, P4 sur Claude Max).

| Étape | Quota Gemini (Antigravity) | Quota Claude (Max) | Facturé direct (Vibe) |
|---|---|---|---|
| **Étape 1 (`R-AGY`)** | **~4 à 6 % hebdo**, **~13 à 22 % d'une fenêtre 5 h** | **0 %** | **~0,90 \$** |
| **Étape 2 (`A2 + A3 + A1`)** | **~1,5 à 2,5 % hebdo**, **~6 à 8 % d'une fenêtre 5 h** | **~8 à 15 % hebdo (7 j)**, **~20 à 35 % d'une fenêtre 5 h** si enchaînés | **~2,70 \$** |
| **Étape 2 (`A4` `usine-6-12` en plus)** | **+1,5 à 2,5 % hebdo**, **+5 à 8 % d'une fenêtre 5 h** | **0 %** (dev Sonnet R0 déjà payé) | **+0,45 \$** |
| **Cumul total** | **~7 à 11 % hebdo** | **~8 à 15 % hebdo (7 j)** | **~4,05 \$** |

---

## Résultats Étape 1 — `R-AGY` (2026-12-27, niveau `indicatif`)

6 chaînes `R-AGY` retenues sans incident (`oracles_rc = 0` partout) + 6 jugements DeepSeek `high` (`ok` partout). Engagé total : **12,90 \$ / 20 \$** (11,15 \$ chaînes propres + 1,03 \$ de 2 rejeux `e2` après correction d'un faux positif de troncature `…` d'`agy` dans `stream-json` + 0,73 \$ de juge DeepSeek facturé ; **0,00 \$ Claude**). Quota Gemini consommé sur l'étape 1 complète : **-4,5 points hebdo** (57,4 % → 52,9 % restant).

### Coût (rappel : `R-AGY` est orchestrée par script Python = 0 \$, vs 0,53–0,70 \$ d'orchestrateur Opus en `R0`)

| Story | `R-AGY` (e1 / e2 / e3) | Moyenne `R-AGY` | Moyenne `R0` | Ratio `/ R0` | Détail moyen `R-AGY` (`dev` / `avis` / `reviewer`) |
|---|---|---:|---:|---:|---|
| `usine-6-12` | 1,88 / 1,40 / 1,69 \$ | **1,66 \$** | 2,62 \$ | **63 %** | 0,29 / 0,25 / 1,12 \$ (1–2 passes) |
| `frugal-9-3` | 1,55 / 2,23 / 2,40 \$ | **2,06 \$** | 3,81 \$ | **54 %** | 0,69 / 0,21 / 1,16 \$ (1–2 passes) |

### Qualité (compte aveugle figé avant ouverture de `juge/correspondance.json`)

| Config | `usine-6-12` (e1, e2, e3) | Q (`u612`) | `frugal-9-3` (e1, e2, e3) | Q (`f93`) | Total |
|---|---|---:|---|---:|---:|
| `R0` (tout Claude, P3) | 2, 2, 2 | **6** | 2, 1, 2 | **5** | **11** |
| **`R-AGY`** (tout AGY) | 3, 3, 3 | **9** | 2, 1, 1 *(2, 2, 1 large)* | **4** *(5 large)* | **13** *(14 large)* |

### Vérification croisée dans le code (`R-AGY` vs `R0`)

- **`usine-6-12`** : l'écart de qualité est réel — **`f04`** (`tool_choice: "any"` incompatible `llama-server`) reste présent **3/3** en `R-AGY` vs **0/3** en `R0` (`second-avis` Helium l'a signalé en `e2`, Neon l'a déclassé en Nit reporté) ; **`trust_env=False`** (neutralisation proxy) est absent **3/3** en `R-AGY` vs présent **3/3** en `R0` ; `R-AGY e3` conserve `api_key=None` (fuite potentielle de `MISTRAL_API_KEY`) ; `f07` (`/v1` doublé) reste en `e1` (corrigé en `e2`/`e3`). En contrepartie, `R-AGY e1` corrige **`f06`** (`.env` via `Secrets`, 0/3 en `R0`). `f05` reste 3/3 partout.
- **`frugal-9-3`** : le compte aveugle avantage `R-AGY` (4 vs 5) en grande partie par **inconstance du juge DeepSeek sur `f12`** (jugé `ABSENT` 3/3 en `R-AGY` au motif de la spec, alors qu'il était compté `PRESENT` 3/3 en `R0` en P3). Dans le code, **`R-AGY` place le chronomètre dans la région `aria-live="polite"` 3/3** (régression lecteur d'écran) alors que **`R0` le sépare hors de `role="status"` 3/3**.

### Verdict Étape 1

- **Coût** : `R-AGY` passe largement sous le seuil de 80 % de `R0` (**63 %** et **54 %**), en partie grâce à l'orchestration Python sans LLM.
- **Qualité** : **`R-AGY` n'est pas au niveau de `R0`** (`Q = 9 > 7` sur `usine-6-12`, confirmé dans le code sur `f04`, `trust_env`, `aria-live`).
- **Pièces** : `_hors-depot/banc-r-agy/lecture/` (`rapports-aveugles-e1.md`, `comptes-e1-figes.json`, `synthese-e1.md`), `bilan/bilan-e1.csv`, `bancs/resultats/r-agy/journal.csv`.

---

## Résultats Étape 2 — `A2`, `A3`, `A1`, `A4` (2026-12-28, niveau `indicatif`)

20 essais retenus sans incident (`A2` 6/6, `A3` 6/6, `A1` 6/6, `A4` 2/3 sur `usine-6-12` — `A4/usine-6-12/e2` arrêté proprement avant lancement par le garde-fou plafond à `28,03 + 2,60 = 30,63 > 30,00 $`) + 20 jugements DeepSeek `high` (`ok` partout, dont 1 rejeu d'isolement sur `A3/usine-6-12/e3`).

### Budget engagé (séparation Claude / Gemini / Vibe)

| Étape | Claude (eq. API) | Gemini (eq. API) | Vibe DeepSeek (facturé) | Total engagé | Plafond |
|---|---:|---:|---:|---:|---:|
| Étape 1 (`R-AGY`, 6 essais + 2 rejeux `e2` + 6 juges) | 0,00 \$ | 12,17 \$ | 0,73 \$ | **12,90 \$** | 20,00 \$ |
| Étape 2 (`A2`+`A3`+`A1`+`A4` 2/3 + 20 juges + 1 rejeu juge) | **17,54 \$** | **7,82 \$** | **2,93 \$** | **28,29 \$** | 30,00 \$ |
| **Cumul total** | **17,54 \$** | **20,00 \$** | **3,66 \$** | **41,20 \$** | **50,00 \$** |

Quotas en fin de banc : Gemini **51,1 % hebdo restant** (-1,8 pt sur l'étape 2 ; -6,3 pt sur les deux étapes), Claude **4 % utilisé sur 7 j** (confortable).

### 1. Comparaison en aveugle `A2` (Opus en plus) vs `A3` (Neon témoin)

Comptage figé dans `_hors-depot/banc-r-agy/lecture/comptes-a2-a3-figes.json` et `bilan/aveugle-a2-a3/grille-compte.csv` avant ouverture de `correspondance-a2-a3.json` (vrais défauts `medium+` corrigés depuis le livré `R-AGY`, régression = `-1`) :

| Config | `usine-6-12` (e1, e2, e3) | `frugal-9-3` (e1, e2, e3) | Total net (6 essais) | Régression | Coût incrémental moy. (`u612` / `f93`) |
|---|---|---|---:|---:|---|
| **`A2`** (1 passe Opus) | +1, +2, +1 (**+4**) | +2, +2, +1 (**+5**) | **+9** | 0 | **0,94 \$ / 1,32 \$** Claude |
| **`A3`** (1 passe Neon témoin) | +1, 0, +1 (**+2**) | 0, 0, 0 (**0**) | **+2** | 0 | **0,95 \$ / 0,90 \$** Gemini |

- **Écart `A2 - A3` = `+7` défauts sur 6 essais** (seuil de conclusion figé : `≥ +3`) → **Concluant (`indicatif`)** : le gain provient de Claude Opus, pas d'une passe de relecture supplémentaire. Opus corrige `f04` (`tool_choice: "required"`) dans **3/3** essais `u612` et sort le chrono de `aria-live` dans **3/3** essais `f93`, là où la passe Neon supplémentaire reste à **0/3** sur ces deux défauts.

### 2. Tableau comparatif global — coûts reconstitués et qualité (jugements DeepSeek en aveugle)

Rappel : `R0` inclut un orchestrateur Opus (~0,53–0,70 \$/story) ; `R-AGY` et `A1`–`A4` sont orchestrées par script Python (0 \$).

| Config | Rôles (`dev` / `avis` / `rev`) | Moy. `u612` (Cl / Ge) | Ratio `/ R0` | Q `u612` | Moy. `f93` (Cl / Ge) | Ratio `/ R0` | Q `f93` *(hors `f12`)* | Q cumulé |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `R0` (P2/P3) | Sonnet / Haiku / Opus *(orch. Opus)* | 2,62 \$ *(2,62 / 0,00)* | 100 % | **6** *(2,2,2)* | 3,81 \$ *(3,81 / 0,00)* | 100 % | **5** *(2,1,2)* | **11** |
| `R-AGY` | Helium / Helium / Neon | 1,66 \$ *(0,00 / 1,66)* | **63 %** | **9** *(3,3,3)* | 2,06 \$ *(0,00 / 2,06)* | **54 %** | **4** *(4)* | **13** |
| **`A1`** | **Helium / Helium / Opus** | **2,42 \$** *(1,89 / 0,54)* | **92 %** | **4** *(0,2,2)* | **2,59 \$** *(1,70 / 0,90)* | **68 %** | **2** *(1)* | **6** |
| `A2` | `R-AGY` + 1 passe Opus | 2,60 \$ *(0,94 / 1,66)* | 99 % | **4** *(2,1,1)* | 3,38 \$ *(1,32 / 2,06)* | 89 % | **2** *(0)* | **6** |
| `A3` | `R-AGY` + 1 passe Neon | 2,61 \$ *(0,00 / 2,61)* | 100 % | **10** *(3,3,4)* | 2,95 \$ *(0,00 / 2,95)* | 78 % | **7** *(5)* | **17** |
| `A4` *(2 essais `e1`,`e3`)* | Sonnet R0 / Helium / Neon | 1,81 \$ *(0,67 / 1,14)* | **69 %** | **5** *(2,3 — 2 ess.)* | — | — | — | — |

### 3. Vérification croisée dans le code livré (32 clones)

Le juge DeepSeek reste inconstant sur `f12` (jugé `ABSENT` 3/3 en `R-AGY`, `PRESENT` 2/3 en `A2` et `A3`, 1/3 en `A1`). Le contrôle direct dans le code livré lève toute ambiguïté :

| Défaut ou protection contrôlé dans le code | `R0` | `R-AGY` | **`A1`** | `A2` | `A3` | `A4` *(2 ess.)* |
|---|---:|---:|---:|---:|---:|---:|
| `u612` — `f04` corrigé (`tool_choice: "required"`) | 3/3 | 0/3 | **3/3** | **3/3** | 0/3 | 2/2 |
| `u612` — `f07` corrigé (`/v1` normalisé) | 3/3 | 2/3 | **3/3** | 2/3 | 2/3 | 0/2 |
| `u612` — Proxy bloqué (`trust_env=False` ou garde) | 3/3 | 0/3 | **3/3** | 0/3 | 0/3 | 1/2 |
| `u612` — Anti-fuite `MISTRAL_API_KEY` | 3/3 | 2/3 | **3/3** | 2/3 | 3/3 | 2/2 |
| `u612` — `f06` corrigé (`.env` via `Secrets`) | 0/3 | 1/3 | 1/3 | **2/3** | 1/3 | 0/2 |
| `f93` — Chronomètre sorti de `aria-live="polite"` | 3/3 | 0/3 | **3/3** | **3/3** | 0/3 | — |

### Verdicts Étape 2 et conclusion (niveau `indicatif`)

> **Corrigé le 2026-12-30 (phase 7)** : relu avec la même grille que `R0`, `A1` laisse 15 défauts medium+ contre 8. « Au moins au niveau de `R0` » ne tient pas ; `A1` face à `R-AGY` n'a pas été relu.

1. **`A1` (Helium dev + Helium avis + Opus relecteur, script Python) est la meilleure configuration hybride** :
   - **Gagne nettement en qualité contre `R-AGY`** (`Q = 6` vs `13`, soit `-7` cumulé, seuil `≤ -3`) et devance même `R0` (`6` vs `11`), avec **3/3** sur `f04`, `/v1`, protection proxy, anti-fuite de clé et `aria-live`.
   - **Surcoût face à `R-AGY`** : `A1` coûte plus cher que `R-AGY` (**+46 %** sur `usine-6-12` : 2,42 \$ vs 1,66 \$ ; **+26 %** sur `frugal-9-3` : 2,59 \$ vs 2,06 \$). Ce surcoût est **accepté par Anaël (2026-12-29)** au vu du gain qualité (`A1` retenu par défaut avec `reviewer_harnais: "auto"`).
   - **Domine `A2` sur coût ET propreté du code** : `A1` évite de payer les passes Neon (~1,1–1,3 \$) avant Opus tout en laissant à Opus ses 2–3 passes normales dès `sha_dev` → **2,42 \$** vs 2,60 \$ sur `u612` et **2,59 \$** vs 3,38 \$ sur `f93` (**-0,18 à -0,78 \$/story**), et 3/3 vs 0/3 sur la protection proxy.
   - **Par rapport à `R0`** : **92 %** du coût complet de `R0` sur `u612` et **68 %** sur `f93` (~78 % en moyenne sur les deux stories, en partie dû à l'orchestration Python sans LLM), pour une qualité au moins au niveau de `R0`. Hors orchestrateur Opus, `R0` sans orchestrateur est calculé à **2,09 \$** (`u612`) et **3,10 \$** (`f93`), contre **2,42 \$** et **2,59 \$** pour `A1` — comparaison à confirmer par le banc `R0-S`.
2. **`A2` vs `A3`** : victoire nette d'Opus (**+9 vs +2**, écart **+7**, seuil `≥ +3`). En pratique, si on paie Opus, il vaut mieux **remplacer Neon (`A1`)** que **l'ajouter après Neon (`A2`)**.
3. **`A4` (Sonnet dev + Helium avis + Neon relecteur, 2 essais `u612`)** : coût bas (**1,81 \$**, 69 % de `R0`) et `f04` évité dès le dev (2/2), mais Neon en relecteur laisse passer `/v1` (0/2), `.env` (0/2) et le proxy sur `e3` (Q = 5 sur 2 essais, moy. 2,50/essai vs 1,00 en `A1` sur les mêmes essais `e1`/`e3`). **Le vrai levier Claude est au poste de relecteur (`A1`), pas au poste de développeur (`A4`).**
4. **Pièces** : `_hors-depot/banc-r-agy/lecture/` (`comptes-a2-a3-figes.json`, `rapports-aveugles-e2.md`, `comptes-e2-figes.json`, `synthese-e2.md`), `bilan/aveugle-a2-a3/grille-compte.csv`, `bilan/bilan-e2.csv`, `bancs/resultats/r-agy/journal.csv`.


