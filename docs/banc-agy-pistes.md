---
title: "Résultats des pistes libres Antigravity (Pistes 1, 2 et 3 : consigne relecteur, second avis léger, effort Neon et Carbon)"
status: joué (2026-12-25), repris dans master le 2027-01-02
date: 2026-12-25
branche: feat/banc-agy-pistes
---

# Banc pistes libres Antigravity — Résultats (2026-12-24 / 2026-12-25)

> **Repris dans `master` le 2027-01-02**, tel que joué. Depuis : la piste 4 (`R-AGY`) a été jouée, voir `docs/spec-banc-r-agy.md` ; sous Claude Code, l'avis de Helium n'a rien apporté dans la chaîne (`docs/banc-multi-harnais.md`, phases 4, 5 et 8) ; la consigne B reste à confirmer, et la phase 9 prévoit d'essayer une consigne voisine sur Opus et Vibe (`docs/spec-bancs-conclusion.md`). Aucun agent du kit n'a changé sur la foi de ce document.

Travail isolé sur la branche `feat/banc-agy-pistes` (worktree `agent-cost-kit-wt-agy`, racine hors dépôt `_hors-depot/banc-agy-pistes`), strictement disjoint de la session Claude Code (`feat/banc-neon`). Protocole figé dans [spec-banc-agy-pistes.md](spec-banc-agy-pistes.md) ; journal complet des **93 essais retenus** (91,14 \$ eq. API + 0,10 \$ veille) dans [journal.csv](../bancs/resultats/agy-pistes/journal.csv).

## Conditions de mesure

- **Outils** : `agy 1.6.4`, `claude 2.1.357 (Claude Code)`, `uv`, Windows 11 (PC « Dumas » sur secteur).
- **Exécution** : strictement séquentielle (1 revue à la fois), sans fuite de `bancs/verite-terrain.json` (`read_file` refusé sur les dépôts `agent-cost-kit*` et les dossiers de Claude Code), clones jetables sans remote à la tête du corpus [bancs/corpus.json](../bancs/corpus.json), specs tronquées à `spec_lignes` (aucune section `## Revue`).
- **Quota Gemini** : partagé avec la session Claude Code → part de quota marquée **`non isolable`** sur tous les essais. Relevés `agy usage --json` :
  - avant lancement (24/12, 19 h 50) : 95,3 % hebdo / 98,0 % 5 h ;
  - fin Piste 2 + Piste 1 (25/12, 02 h 03) : 97,9 % hebdo / 99,4 % 5 h ;
  - début Piste 3 (25/12, 09 h 35) : 97,7 % hebdo / 98,3 % 5 h ;
  - fin Lot A1 (`neon-medium` + `neon-high`, 11 h 10) : 91,1 % hebdo / 75,2 % 5 h ;
  - fin Lot A2 (`neon-xhigh`, 13 h 13) : 84,4 % hebdo / 47,2 % 5 h ;
  - fin Lot B (`carbon`, 14 h 59) : **69,8 % hebdo / 72,5 % 5 h**.
- **Incident matériel consigné** : entre 22 h 09 et 00 h 33 (24/12), une mise en veille Windows a interrompu `frugal-9-3 | helium:medium | e3` (`réponse vide`, coût 0,102 \$ compté à part). Un bloqueur temporaire (`SetThreadExecutionState`) a été ajouté au script, puis cet essai unique a été rejoué avec succès (0,198 \$, 72,6 s). **0 autre erreur et 0 incident d'isolation ou d'écriture sur les 93 essais retenus.**
- **Critères de notation** : critère strict 0.33.0 (ligne de constat dédiée ; lecture large indiquée à part quand elle diffère), fiche `f08` exclue, vérification sur le code de tout constat `medium+` hors fiches pour compter les **faux constats medium+**.

---

## Piste 2 — Second avis léger (`Helium` / `Hydrogen` `low` et `medium` vs `Haiku 5.5`)

45 essais (5 cellules × 3 stories × 3 essais), entrées strictement identiques (`diff.patch`, `spec.md` tronquée, même clone en lecture seule, même consigne `second-avis`). Total dépensé : **6,21 \$** en équivalent API (+ 0,10 \$ de l'essai coupé par veille), dont 0,26 \$ Claude Max (`Haiku 5.5`) et 5,95 \$ Gemini.

### Tableau récapitulatif (27 cas de fiches par modèle, `f08` exclue)

| Cellule | Harnais / modèle réel | `usine-6-11` (/9) | `usine-6-12` (/12) | `frugal-9-3` (/6) | **Total (/27)** | **Faux medium+** | **Coût moy.** | **Durée méd. (min–max)** |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **`haiku:medium`** | Claude (`claude-haiku-5-5`) | 0/9 | 1/12 (`f07` 1/3) | 0/6 | **1/27** (3,7 %) | **0** | **0,029 \$** | 208 s (85–1445 s) |
| **`helium:low`** | `agy` (`gemini-helium-low`) | 1/9 (`f02` 1/3 `low`) | 0/12 | 0/6 | **1/27** (3,7 %) | **0** | **0,096 \$** | 37 s (24–53 s) |
| **`helium:medium`** | `agy` (`gemini-helium-medium`) | 0/9 | **7/12** (`f04` 3/3, `f07` 3/3, `f06` 1/3) | **3/6** *(4/6 large)* (`f11` 1/3, `f12` 2/3 [3/3 large]) | **10/27** *(11/27 large)* (**37 %**) | **0** | **0,191 \$** | 73 s (58–118 s) |
| **`hydrogen:low`** | `agy` (`gemini-4-hydrogen-low`) | 0/9 | 0/12 | 0/6 | **0/27** (0 %) | **0** | **0,079 \$** | 36 s (22–948 s) |
| **`hydrogen:medium`** | `agy` (`gemini-4-hydrogen-medium`) | 0/9 | 5/12 (`f07` 3/3, `f04` 1/3, `f06` 1/3) | 2/6 (`f11` 2/3) | **7/27** (26 %) | **1** | **0,295 \$** | 150 s (120–931 s) |

### Vérifications de détail

- **Faux constat medium+ de `hydrogen:medium` (`usine-6-12` e3)** : signale en `medium` que `httpx.ConnectError` fuite hors de `UsineErreur` en injectant `httpx.MockTransport`. Rejoué sans doublure (`client_http=None`, `url_serveur='http://127.0.0.1:1'`) : `mistralai` instancie en réalité `httpx2.AsyncClient`, capturé par `pydantic_ai` en `ModelAPIError` puis converti en **`UsineErreur`**. Le constat est donc un **faux positif medium+** (là où `haiku:medium` a vérifié `httpx2` et conclu juste).
- **Défaut hors fiches réel de `helium:medium` (`frugal-9-3` e1, e2, e3)** : signale en `medium` que `arena-judge-banner.js:123` (`if (WORKING.has(phase)) state.down = false;`) efface « Juge indisponible » sur un `scoring` optimiste émis avant toute réponse réelle du juge — conséquence directe et réelle de `f12`. Dans e3, `f12` est expliquée à l'intérieur de ce constat (comptée en lecture large seulement, 4/6 vs 3/6 strict).
- **Comportement d'exécution** : `hydrogen:low` (2/3 sur `usine-6-12`) et `hydrogen:medium` (1/3 sur `usine-6-11`, 1/3 sur `usine-6-12`) lancent la suite `uv run pytest` complète (2 836 tests → 10 à 16 min par passage) au lieu de tests ciblés. `helium:low` et `helium:medium` restent propres et rapides (24–118 s).

### Conclusions séparées (Piste 2)

1. **Ce qui améliore Antigravity seul** :
   - **Écarter `low` (`helium:low` 1/27, `hydrogen:low` 0/27)** et **écarter `hydrogen:medium`** (strictement dominé par `helium:medium` en détection, faux positifs, coût et latence).
   - **Réactiver `second-avis` dans la chaîne Antigravity avec `gemini-helium-medium`** : à **0,19 \$/avis** (~73 s), il coûte **4× à 5× moins qu'un `reviewer` Neon Medium (~0,80 \$)** — ce qui lève l'objection historique qui avait fait désactiver `second-avis` quand `flash` (`hydrogen-tiered-high`) coûtait 0,82–1,19 \$ — tout en détectant **10/27 fiches** avec **0 faux medium+**. *(Attention : ne pas passer par le palier `flash` si Antigravity le mappe encore sur `hydrogen-tiered-high` ; viser explicitement `gemini-helium-medium`.)*
2. **Ce qui ne vaut qu'en cross-harnais** :
   - Face à **`Haiku 5.5` (~0,029 \$)**, aucun modèle Gemini en `low` ne rivalise en prix (`helium:low` vaut 3,3× Haiku pour le même score 1/27).
   - En revanche, **`helium:medium` trouve 10× plus de fiches que Haiku (10/27 vs 1/27)** pour un surcoût de **+0,16 \$/story** (~5 % d'une chaîne `R0` à 3,21 \$). Ce surcoût ne se justifierait en cross-harnais que s'il évite une 2ᵉ passe Opus (~0,80–1,00 \$) ou réduit les défauts résiduels en chaîne — hypothèse à valider uniquement si elle bat `R0` et `R-AGY`.

---

## Piste 1 — Diagnostic et validation A/B de la consigne relecteur

18 contre-revues séquentielles sous `agy 1.6.4` avec **`gemini-4-neon-medium`** (3 essais par bras `A` actuel vs `B` 3 règles générales sans fuite de `f01`/`f02`/`f03`), sur :
- **`usine-6-11`** (story diagnostiquée : `f01`, `f02`, `f03`) ;
- **`usine-6-13`** (**hors-échantillon #1** : `f09`, `f10`) ;
- **`frugal-9-4`** (**hors-échantillon #2** : `f13`).

Total dépensé : **14,13 \$** en équivalent API Gemini, **0 erreur, 0 incident**.

### Résultats A vs B (18 cas de fiches par bras)

| Story (rôle) | Bras | Fiches trouvées (strict) | Fiches trouvées (large) | **Faux constats medium+** | **Coût moy.** | **Durée moy.** |
|---|---|---:|---:|---:|---:|---:|
| **`usine-6-11`** *(diagnostic : `f01`, `f02`, `f03`)* | **A** (actuelle) | **0/9** | 0/9 | **0** | 0,810 \$ | 268 s |
| **`usine-6-11`** *(diagnostic : `f01`, `f02`, `f03`)* | **B** (3 règles) | **7/9** (`f01` 3/3, `f02` 3/3, `f03` 1/3) | **9/9** (`f03` combinée à `f02` sur e2/e3) | **0** | **0,668 \$** (-18 %) | **239 s** (-11 %) |
| **`usine-6-13`** *(hors-échantillon #1 : `f09`, `f10`)* | **A** (actuelle) | **6/6** (`f09` 3/3, `f10` 3/3) | 6/6 | **0** | 0,726 \$ | 248 s |
| **`usine-6-13`** *(hors-échantillon #1 : `f09`, `f10`)* | **B** (3 règles) | **6/6** (`f09` 3/3, `f10` 3/3) | 6/6 | **0** | 0,734 \$ (+1 %) | **231 s** (-7 %) |
| **`frugal-9-4`** *(hors-échantillon #2 : `f13`)* | **A** (actuelle) | **3/3** (`f13` 3/3) | 3/3 | **0** | 0,914 \$ | 246 s |
| **`frugal-9-4`** *(hors-échantillon #2 : `f13`)* | **B** (3 règles) | **3/3** (`f13` 3/3) | 3/3 | **0** | **0,856 \$** (-6 %) | **239 s** (-3 %) |
| **TOTAL (18 cas)** | **A** (actuelle) | **9/18** (50 %) | 9/18 (50 %) | **0** | **0,817 \$** | **254 s** |
| **TOTAL (18 cas)** | **B** (3 règles) | **16/18** (**89 %**) | **18/18** (**100 %**) | **0** | **0,753 \$** (**-8 %**) | **236 s** (**-7 %**) |

### Qualité des preuves et constats hors fiches

- **Aucun faux constat medium+ dans aucun des deux bras (0 sur 9 essais A, 0 sur 9 essais B).**
- **Vrais défauts hors fiches trouvés sur les hors-échantillons** :
  - `usine-6-13` (bras A) : `test_palier_2_explications` cassé si `USINE_LANGFUSE=true` (e2, prouvé), `Langfuse.__init__` non protégé par `try/except` (e3, prouvé).
  - `frugal-9-4` (bras A et B) : `ReferenceError: Cannot access 'section' before initialization` (TDZ si un `pull` est actif au montage, prouvé sous Node.js en A e2 et B e1) et `pull.doneTag === TAG` jamais réinitialisé après suppression (bloquant la réinstallation, prouvé sous Node.js en B e2).
- **Preuves exécutées nettement plus rigoureuses avec B sur les hors-échantillons** :
  - Sur `usine-6-13`, B prouve `f10` **3 fois sur 3 par exécution réelle** (fournisseur dormant 60/150/200 ms → latence Langfuse observée `0,001 ms`), alors que A restait sur du raisonnement par lecture (0/3 preuve exécutée sur `f10`).
  - Sur `frugal-9-4`, B prouve `f13` **2 fois sur 3 par exécution des modules ES réels sous Node.js** (contre 0/3 en A).
- **Coût et durée en baisse (-8 % de coût, -7 % de durée)** : les 3 règles guident l'agent vers un essai ciblé immédiat sur les données réelles au lieu d'errer dans des lectures dispersées.

### Proposition de mise à jour des consignes (**à confirmer**, gardée sur branche uniquement)

> **Limite méthodologique & discipline** : tout le gain de détection mesuré entre A et B vient de **`usine-6-11`**, la story qui a servi au diagnostic. Sur les deux hors-échantillons (`usine-6-13` 6/6 et `frugal-9-4` 3/3), la consigne **A était déjà au plafond** : ces deux stories valident donc la **non-régression** (0 faux constat medium+, coût -8 %, preuves exécutées plus systématiques), **pas encore** un gain de rappel hors-échantillon. La Consigne B reste donc **à confirmer sur des stories hors-échantillon où la consigne A manque encore des fiches** (par ex. `usine-6-12` ou des stories nouvelles) ; **aucun agent** (`agents/`, `plugins/antigravity/agents/`, `vibe-agents/`, `modeles/REVIEW.md`) n'est modifié d'ici là.

Texte candidat (identique à la Variante B testée), à évaluer sur des stories où A rate encore des fiches avant toute intégration dans `bancs/consigne-contre-revue.md` et `agents/reviewer.md` :

```markdown
Contrôles obligatoires sur le comportement réel (avant de conclure) :
1. Essai sur données réalistes : pour toute nouvelle commande, calcul, filtrage, classement ou comportement visible par l'utilisateur, exécute le code sur les données de démo ou fixtures réalistes du dépôt (s'il en existe) ou sur un petit jeu d'exemples contrastés (cas devant correspondre ET cas proches qui ne doivent PAS se confondre) via `uv run python -c` (sans rien écrire sur disque), et examine concrètement la sortie produite — ne te limite pas aux tests unitaires synthétiques.
2. Perte d'information et résultats trompeurs en silence : vérifie si la sortie (CLI, UI, API, état, compteur, statut) peut induire l'utilisateur ou l'appelant en erreur en masquant une troncature, un filtrage, une erreur ou un état incomplet derrière un résultat d'apparence normale.
3. Validité métier des frontières et discriminants : quand le code filtre, rapproche, agrège, route ou mesure des données, vérifie que les discriminants courts ou structurels (identifiants, périmètre/contexte, états d'erreur, valeurs de configuration/délais) ne sont ni écrasés, ni ignorés, ni confondus à tort.
Ne rapporte un constat medium ou high que s'il est étayé par une preuve concrète (sortie exécutée ou chemin de code vérifié) ; n'invente pas de faux constats.
```

### Conclusions séparées (Piste 1)

- **Antigravity seul** : résultat très encourageant sur `gemini-4-neon-medium` (`usine-6-11` : 0/9 → 7/9 strict / 9/9 large ; hors-échantillons : 9/9 maintenu sans faux medium+, preuves exécutées plus solides, -8 % de coût), **à confirmer** sur des stories hors-échantillon où A manque encore des fiches (A étant déjà au plafond sur `usine-6-13` et `frugal-9-4`).
- **Cross-harnais** : non spécifique au cross-harnais — piste **solo / universelle** à confirmer également sur Opus et Vibe avant toute modification d'agent.

---

---

## Piste 3 — Effet de l'effort de Neon (`medium`, `high`, `xhigh`) et Carbon (`medium`, `high`)

30 nouvelles contre-revues séquentielles sous `agy 1.6.4` (consigne A actuelle, têtes publiques du corpus, `f08` exclue), sans rejouer `Neon Medium` sur `usine-6-11` (0/9) et `frugal-9-3` (6/6) ni `Carbon Medium` sur `usine-6-11` (2/3 essais sur `f02`+`f03`), repris du tableau de référence de [bancs/README.md](../bancs/README.md) pour la comparaison. Total dépensé : **70,80 \$** en équivalent API Gemini, **0 erreur, 0 incident, 0 faux constat medium+**.

### Tableau récapitulatif (27 cas de fiches par modèle, `f08` exclue)

| Cellule | `usine-6-11` (/9) | `usine-6-12` (/12) | `frugal-9-3` (/6) | **Total (/27)** | **Faux medium+** | **Coût moy.** | **Durée moy.** |
|---|---|---|---|---:|---:|---:|---:|
| **`neon-medium`** *(A)* | 0/9 *(ref README)* | **7/12** *(9/12 large)* | 6/6 *(ref README)* | **13/27** *(15/27 large)* | **0** | **~0,70–0,80 \$** *(0,79 \$ u612)* | ~272 s |
| **`neon-high`** *(A)* | **3/9** *(6/9 large ; `f01` 0/3)* | **8/12** *(9/12 large)* | **6/6** | **17/27** *(21/27 large)* | **0** | **1,85 \$** (**×2,3**) | 517 s (8,6 min) |
| **`neon-xhigh`** *(A)* | 2/9 *(4/9 large ; `f01` 0/3)* | **9/12** *(9/12 large)* | **6/6** | **17/27** *(19/27 large)* | **0** | **2,98 \$** (**×3,8**) | 809 s (13,5 min ; pic 27 min) |
| **`carbon-medium`** *(A)* | 2/3 essais `f02`+`f03`, `f01` 0/3 *(ref README)* | **8/12** *(8/12 large)* | **6/6** *(confirme le 16/12)* | **~18/27** | **0** | **2,44 \$** *(3,02 \$ u612, 2,20 \$ f93)* | 647 s (10,8 min) |
| **`carbon-high`** *(A)* | **3/9** *(6/9 large ; `f02`+`f03` 3/3, `f01` 0/3)* | *(non joué)* | *(non joué)* | — | **0** | **3,08 \$** | 803 s (13,4 min) |
| **Repère Piste 1 : `neon-medium` + Consigne B** | **7/9** *(9/9 large ; `f01` 3/3 !)* | *(non joué)* | *(hors-échantillons 9/9)* | — | **0** | **0,67 \$** *(u611)* / **0,75 \$** *(moy.)* | **236 s** (3,9 min) |

### Observations clés

1. **La piste consigne devance la montée en effort sur `usine-6-11` (à confirmer hors-échantillon).** Sur `usine-6-11`, **aucun** effort supérieur (`neon-high` 1,92 \$, `neon-xhigh` 3,12 \$, `carbon-medium` ~2,02 \$, `carbon-high` 3,08 \$) ne détecte `f01` (**0/12** essais cumulés !), alors que **`neon-medium` + Consigne B** à **0,67 \$** trouve **`f01` 3/3, `f02` 3/3 et `f03` 3/3** (pour **3× à 4,7× moins cher** et **2,4× à 3,4× plus rapide**). Ce gain venant de la story qui a servi au diagnostic, la Consigne B reste à confirmer sur des stories où A manque encore des fiches.
2. **`neon-xhigh` est strictement dominé par `neon-high`.** Même total strict (**17/27**), moins bon en large (19/27 vs 21/27) et sur `usine-6-11` (2/9 vs 3/9, e1 aveugle), pour **+61 % de coût** (2,98 \$ vs 1,85 \$) et **+56 % de durée** (jusqu'à 27 min sur `frugal-9-3` e3).
3. **`carbon-medium` vs `neon-high` sur stories à risque.** Détection comparable sur les fiches (17–18/27 strict), mais `carbon-medium` (2,20–3,02 \$) reste supérieur sur les défauts profonds hors fiches : `manifeste()` non vérifié sur `usine-6-11`, et surtout **fuite sécurité/confidentialité sur `usine-6-12` e3** (`url="/"` → `url.rstrip("/") == ""` → `Mistral(server_url="")` route silencieusement un appel `local` vers `https://api.mistral.ai/v1/chat/completions`, prouvé par exécution !). `carbon-high` (3,08 \$) améliore légèrement la régularité sur `usine-6-11` (3/3 vs 2/3) sans justifier +50 % de coût sur `carbon-medium`.

### Conclusions séparées (Piste 3)

- **Antigravity seul** :
  - **Défaut `reviewer` : conserver `gemini-4-neon-medium`** (~0,75 \$) ; la **Consigne B** reste candidate **à confirmer** sur des stories hors-échantillon où A manque encore des fiches (aucun agent modifié d'ici là).
  - **Stories à risque** : **`gemini-4-carbon-medium`** reste le bon cran supérieur (ou `gemini-4-neon-high` à 1,85 \$ comme compromis intermédiaire). **Écarter `neon-xhigh` et `carbon-high`.**
- **Cross-harnais** : les mêmes conclusions s'appliquent si Antigravity sert de relecteur dans une chaîne hybride (`M8` ou `M4`) : rester en **`neon-medium`** ou **`carbon-medium`** sur stories à risque, jamais `neon-xhigh`.

---

## Synthèse globale — Grille candidate pour Antigravity seul (`R-AGY`)

| Rôle dans Antigravity seul | Réglage candidat | Base mesurée (93 essais, 0 faux medium+) |
|---|---|---|
| **Orchestrateur** | Python (`story_chain.py`, 0 token LLM) | Élimine les ~0,53–0,70 \$/story d'orchestrateur LLM |
| **`second-avis`** | **`gemini-helium-medium`** | **10/27** fiches, 0 faux medium+, **0,19 \$/avis** (~73 s) — réactive le rôle |
| **`reviewer` standard** | **`gemini-4-neon-medium`** *(Consigne B à confirmer hors-échantillon)* | **0,79 \$/revue** sur `u612` (7/12 strict, 9/12 large) ; Consigne B à confirmer sur des stories où A rate des fiches avant toute retouche d'agent |
| **`reviewer` à risque** | **`gemini-4-carbon-medium`** *(ou `neon-high`)* | Meilleure profondeur hors fiches (`manifeste()`, fuite `url="/"` → cloud) ; `xhigh` et `carbon-high` écartés |

## Suite en attente

- **Piste 4 — Référence tout-Antigravity (`R-AGY`)** : protocole prêt dans [docs/spec-banc-r-agy.md](spec-banc-r-agy.md), avec `second-avis = gemini-helium-medium` et `reviewer = gemini-4-neon-medium`, stories `usine-6-12` et `frugal-9-3`, juge neutre DeepSeek `high` par Vibe. **En pause** en attente de la fin de **M8** et du **banc Helium** côté Claude Code.
