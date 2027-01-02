---
title: "Banc pistes libres Antigravity — consigne relecteur, second avis léger, effort Neon/Carbon, référence tout-Antigravity"
status: joué (2026-12-25), résultats dans docs/banc-agy-pistes.md
date: 2026-12-24
branche: feat/banc-agy-pistes
---

# Banc pistes libres Antigravity (hors périmètre Claude Code)

Travail isolé sur la branche `feat/banc-agy-pistes` (worktree `agent-cost-kit-wt-agy`, racine hors dépôt `_hors-depot/banc-agy-pistes`), strictement disjoint de la session Claude Code (`feat/banc-neon`, `banc-0.34.0-p2`, `sonde-agy`, `run-neon`, `scripts/lancer_role.py`, `bancs/phase2-0.34.0/`).

**Cible fixée par Anaël** : le kit doit fonctionner **seul** avec chaque harnais évalué ; une configuration cross-harnais n'est retenue que si une combinaison mesurée fait mieux que la meilleure chaîne solo. Chaque conclusion sépare donc ce qui améliore **Antigravity seul** de ce qui ne vaut qu'en **cross-harnais**.

## Relevé d'environnement (2026-12-24)

- `agy` : **1.6.4** (`%LOCALAPPDATA%\agy\bin\agy.exe`)
- `claude` : **2.1.357 (Claude Code)**
- Quota relevé avant les essais (`agy usage --json`) : Gemini Models 95,3 % hebdo / 98,0 % 5 h ; Claude and GPT models 100 % hebdo / 100 % 5 h (`agy` sert Claude Opus 5.5 et Sonnet 5.5, pas 5.6).
- En concurrence avec les 18 contre-revues de Claude Code, la part de quota Gemini de chaque essai est consignée comme `non isolable` (seul le coût en équivalent API mesuré par `mesurer_couts.py` fait foi). Arrêt automatique si une fenêtre Gemini tombe à 15 % ou moins (marge au-dessus du seuil de 10 % de Claude Code).

## Règles de mesure (figées avant dépouillement)

1. **Aucune fuite** : `bancs/verite-terrain.json` n'est jamais transmis à un modèle testé ; les dépôts `agent-cost-kit*` et les dossiers de Claude Code sont refusés en lecture dans les réglages `agy`.
2. **Spécifications tronquées** : dans chaque clone jetable (tête du corpus [bancs/corpus.json](../bancs/corpus.json), sans remote), la spec est tronquée à `spec_lignes` pour retirer `## Revue` et tout rapport de dev.
3. **Critère de signalement (0.33.0)** : une fiche n'est comptée signalée que si le rapport en fait une ligne de constat dédiée (et non une mention incidente dans un autre constat). La fiche `f08` est exclue.
4. **Faux constats** : tout constat `medium` ou `high` hors fiches est vérifié sur le code pour distinguer un vrai défaut hors fiches d'un **faux constat medium+**.
5. **Comparabilité** : les résultats sur têtes du corpus se comparent au tableau de [bancs/README.md](../bancs/README.md), pas à la phase 1 de la 0.34.0 (qui portait sur des livraisons Vibe figées).

---

## Piste 1 — Diagnostic et validation A/B de la consigne relecteur

### Diagnostic sur `usine-6-11` (`962ff545..5413074`)

Pourquoi tous les modèles (Opus 5.5, Neon Medium, Helium, Hydrogen, 5 cellules Vibe) ont-ils manqué `f01`, `f02` et `f03`, alors que seul Carbon Medium a vu `f02` + `f03` (2/3 essais) ?

1. **Code propre et tests synthétiques trompeurs** : `src/usine/ia/doublons.py` respecte littéralement la matrice I/O de la spec, et `tests/unit/ia/test_doublons.py` ne teste que 3–5 tickets synthétiques (`"alpha beta gamma"`, une seule entité `"E1"`). À la lecture seule du diff et de la spec, rien ne semble casser.
2. **Défauts de comportement réel sur données de démo** : les trois fiches apparaissent dès qu'on exécute la commande sur les données réelles/démo du dépôt (`demo/`, `donnees/`) et qu'on examine la sortie utile : 50 paires affichées sur 10 665 sans avertissement (`f01`), scores 1,0 sur des tickets distincts dont seuls les discriminants courts changent (`f02`), collisions massives de gabarits entre entités différentes (`f03`).
3. **Angles morts des consignes actuelles** :
   - [bancs/consigne-contre-revue.md](../bancs/consigne-contre-revue.md) rend l'exécution purement facultative (*« Tu peux exécuter… pour prouver un défaut »*) et ne demande ni essai exploratoire sur données réalistes, ni contrôle des pertes d'information silencieuses, ni vérification des discriminants métier.
   - [agents/reviewer.md](../agents/reviewer.md) contient bien une phrase sur l'exécution sur données de démo, mais noyée au milieu de 22 puces dominées par Git/CI et formulée comme une preuve *a posteriori* (*« Prouve plutôt que de supposer »*) : si le diff paraît propre, le relecteur n'a rien à prouver et n'exécute pas le scénario réel.

### Variante B (règles générales, sans fuite de `f01`/`f02`/`f03`)

Trois règles générales ajoutées à la consigne (testées sans rien fusionner dans `agents/` ni `modeles/REVIEW.md` avant la fin des chaînes de Claude Code) :

1. **Essai sur données réalistes** : pour toute nouvelle commande, calcul, filtrage, classement ou comportement visible par l'utilisateur, exécuter le code sur les données de démo ou fixtures réalistes du dépôt (s'il en existe) ou sur un petit jeu d'exemples contrastés (cas devant correspondre **et** cas proches qui ne doivent **pas** se confondre) via `uv run python -c`, et examiner concrètement la sortie produite — pas seulement les tests unitaires synthétiques.
2. **Perte d'information et résultats trompeurs en silence** : vérifier si la sortie (CLI, UI, API, état, compteur, statut) peut induire l'utilisateur ou l'appelant en erreur en masquant une troncature, un filtrage, une erreur ou un état incomplet derrière un résultat d'apparence normale.
3. **Validité métier des frontières et discriminants** : quand le code filtre, rapproche, agrège, route ou mesure des données, vérifier que les discriminants courts ou structurels (identifiants, périmètre/contexte, états d'erreur, valeurs de configuration/délais) ne sont ni écrasés, ni ignorés, ni confondus à tort.

Garde-fou anti-surapprentissage : *« Ne rapporte un constat medium ou high que s'il est étayé par une preuve concrète (sortie exécutée ou chemin de code vérifié) ; n'invente pas de faux constats. »*

### Protocole de validation A/B (avec hors-échantillon)

- Modèle fixe : `gemini-4-neon-medium` (3 essais par bras A et B).
- Stories :
  - `usine-6-11` (story diagnostiquée : `f01`, `f02`, `f03`, où Neon Medium A est à 0/9) ;
  - **`usine-6-13`** (hors-échantillon #1 : `f09`, `f10`, non utilisée pour rédiger les règles) ;
  - **`frugal-9-4`** (hors-échantillon #2 : `f13`, non utilisée pour rédiger les règles).
- Mesures : fiches trouvées (critère strict 0.33.0), vrais défauts hors fiches, **faux constats medium+**, coût API équivalent et durée.

---

## Piste 2 — Second avis léger (`Helium` / `Hydrogen` `low` et `medium` vs `Haiku 5.5`)

- Entrées strictement identiques : même clone jetable sans remote, même `diff.patch`, même `spec.md` tronquée sans `## Revue`, même consigne de rôle `second-avis` (en lecture seule).
- Cellules (3 essais chacune, une revue à la fois) :
  - `haiku:medium` (`claude -p --agent agent-cost-kit:second-avis --model haiku --effort medium`, repère ~0,03 \$) ;
  - `helium:low` (`agy --model gemini-helium-low`) ;
  - `helium:medium` (`agy --model gemini-helium-medium`) ;
  - `hydrogen:low` (`agy --model gemini-4-hydrogen-low`) ;
  - `hydrogen:medium` (`agy --model gemini-4-hydrogen-medium`).
- Stories : `usine-6-11` (3 fiches), `usine-6-12` (4 fiches, `f08` exclue), `frugal-9-3` (2 fiches) — soit 45 essais.
- Décisions éclairées :
  - **Antigravity seul** : réactiver ou non `second-avis` par défaut dans `plugins/antigravity/workflows/story_chain.py` (et avec quel modèle/effort).
  - **Cross-harnais** : un second avis Gemini (`Helium`/`Hydrogen` `low`) vaut-il Haiku 5.5 (~0,03 \$) ou reste-t-il dominé en coût/qualité ?

---

## Piste 3 — Effort de Neon (`high`, `xhigh`) et Carbon (`medium`, `high`) — *après les 18 contre-revues de Claude Code*

Sans rejouer ce qui figure déjà dans [bancs/README.md](../bancs/README.md) (`Neon Medium` sur `usine-6-11` et `frugal-9-3` ; `Carbon Medium` sur `usine-6-11`) :
- `gemini-4-neon-medium` sur `usine-6-12` (complément de base) ;
- `gemini-4-neon-high` et `gemini-4-neon-xhigh` sur `usine-6-11`, `usine-6-12`, `frugal-9-3` (3 essais) ;
- `gemini-4-carbon-medium` sur `usine-6-12` et `frugal-9-3` (complément), et `gemini-4-carbon-high` sur `usine-6-11` / `usine-6-12` si pertinent.
- `f08` exclue ; comparaison directe au tableau de [bancs/README.md](../bancs/README.md).

---

## Piste 4 — Référence tout-Antigravity (`R-AGY`, `story_chain.py`) — *après M7 et M8 de Claude Code*

- Nom choisi : **`R-AGY`** (`R2` étant déjà pris pour le rôle `second-avis` dans [docs/spec-0.33.0.md](../docs/spec-0.33.0.md)).
- Chaîne 100 % Antigravity (orchestrateur `story_chain.py` + `dev-story` + `second-avis` selon Piste 2 + `reviewer` selon Piste 3), aucun autre harnais dans la chaîne.
- Stories : `usine-6-12` et `frugal-9-3`, mêmes bases, 3 essais chacune.
- Juge neutre : DeepSeek `high` par Vibe (identique à M7/M8).
