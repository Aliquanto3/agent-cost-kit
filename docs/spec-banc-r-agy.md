---
title: "Protocole R-AGY — référence tout-Antigravity (préparation à sec, en attente de M7/M8)"
status: draft
date: 2026-12-25
branche: feat/banc-agy-pistes
---

# Protocole `R-AGY` — référence « tout Antigravity »

> **Statut** : préparation à sec uniquement. Aucune chaîne n'est lancée avant la fin des chaînes **M7** et **M8** de Claude Code et le feu vert d'Anaël.
> **Nommage** : **`R-AGY`** (le nom `R2` est déjà pris pour le rôle `second-avis` dans `docs/spec-0.33.0.md` ; `R0`, `R1` et `M1` à `M8` sont réservés).

## Objet

Établir la référence **100 % Antigravity** (sans aucun autre harnais dans la chaîne : orchestrateur, `dev-story`, `second-avis` et `reviewer` tous sous Antigravity) sur les mêmes stories, mêmes bases et même juge neutre que les configurations Claude Code (`R0`), Vibe (`R1`) et hybrides (`M1`, `M7`, `M8`).

Conformément à la cible fixée par Anaël :
1. Le kit doit marcher **seul** sur chaque harnais évalué (`R0` Claude seul, `R1` Vibe seul, `R-AGY` Antigravity seul).
2. Une version cross-harnais (`M1`, `M7`, `M8`) n'est retenue que si elle bat la meilleure chaîne solo en coût ou en qualité.

## Architecture de la chaîne `R-AGY`

Orchestration Python pure à **0 token LLM de coordination** sur le modèle de [plugins/antigravity/workflows/story_chain.py](../plugins/antigravity/workflows/story_chain.py), pilotée de bout en bout par `agy` (ou `run_workflow` si joué depuis l'application, à trancher au lancement — **`agy` recommandé** pour la reproductibilité scriptée et le relevé automatique de quota) :

| Rôle | Harnais | Modèle / effort candidat (à figer après Piste 2 + Piste 3) |
|---|---|---|
| **Orchestrateur** | Python (`story_chain.py` / pilote `R-AGY`) | 0 token LLM (ou `gemini-pro-orchestrator-neon` si testé en variante) |
| **`dev-story`** | Antigravity (`agy --mode accept-edits`) | `gemini-4-neon-medium` (ou `gemini-helium-medium` en variante sobre) |
| **`second-avis`** | Antigravity (`agy`, lecture seule) | **`gemini-helium-medium`** (retenu par la Piste 2 : 10/27 fiches, 0 faux medium+, 0,19 \$/avis) |
| **`reviewer`** | Antigravity (`agy --mode accept-edits`) | `gemini-4-neon-medium` ou `high` / `gemini-4-carbon-medium` selon le verdict de la Piste 3 (1 passe par défaut, jusqu'à 3 passes si Important corrigé) |

## Périmètre et comparabilité

- **Stories** : `usine-6-12` (base `962ff545`, spec 63 lignes) et `frugal-9-3` (base `7001b34`, spec 107 lignes) — strictement identiques à `R0`, `R1`, `M1` et `M7`.
- **Essais** : 3 essais par story (6 chaînes au total), clones jetables sans remote, `main` locale à la base, `uv sync`, oracles identiques à `banc_p2.py`, aucune fusion, aucun `git push`, aucune écriture hors clone.
- **Fiches** : `bancs/verite-terrain.json`, `f08` exclue (jamais montrée à aucun rôle de la chaîne).
- **Juge neutre** : **DeepSeek `high` par Vibe** (`deepseek-v4-1-flash-1017`, `thinking = "high"`), identique au juge de `M7` et `M8` (Neon participant à la chaîne, il ne peut pas se juger lui-même).

## Mesures et règle de décision

- **Coût par story** : équivalent API mesuré par `scripts/mesurer_couts.py` depuis `~/.gemini/antigravity-cli/brain/<conversation_id>`, détaillé par rôle (`dev-story`, `second-avis`, `reviewer`, `orchestration = 0 $`), plus part de quota Gemini (isolée via `agy usage --json` avant/après si aucun autre run ne tourne).
- **Qualité** : défauts `medium+` certains restés dans le livré (oracles du dépôt, fiches jugées `PRESENT` par DeepSeek, constats `medium+` nouveaux vérifiés), cumulés sur 3 essais par story, selon la même règle que `docs/spec-0.34.0-multi-harnais.md`.
- **Comparaison** :
  - **Solo vs Solo** : `R-AGY` vs `R0` (tout Claude) vs `R1` (tout Vibe) — mesure l'économie réelle de l'orchestration Python (0 \$ vs 0,53–0,70 \$ en `R0`) et la qualité d'une chaîne Antigravity autonome.
  - **Solo vs Cross-harnais** : `R-AGY` vs `M1` / `M7` / `M8` — vérifie si le mélange Opus + Neon bat réellement la meilleure chaîne solo.
