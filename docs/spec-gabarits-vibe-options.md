---
title: "Story 1.2 : options des gabarits Vibe confrontées à l'argparse"
status: review
date: 2026-12-14
source: "Report de docs/spec-0.29.0-source-unique-vibe.md (dérive connue des options)"
---

# Options des gabarits Vibe confrontées à l'argparse

Couvre la dérive signalée en story 2 du lot 0.29.0 : vérifier par test que chaque option `--…` citée dans un gabarit de `sources/vibe/skills/` lançant un script de `scripts/` existe réellement dans l'aide (`--help`) produite par ce script.

## Conception

- `tests/test_gabarits_vibe_options.py` repère dans `sources/vibe/skills/*.md` chaque gabarit qui lance un script de `scripts/` (`avancement-run.md`, `cost-kit-install-vibe.md`, `file-prs.md`, `menage-run.md`, `mesurer-couts.md`, `relancer-run.md`).
- Pour chaque script, le test exécute `python scripts/<script>.py --help` en sous-processus et extrait les options déclarées dans la section `options:` / `optional arguments:` (jamais par regex sur le code source).
- Toute option `--…` citée dans le gabarit doit figurer dans cet ensemble, hormis `--no-project` (`uv`) et les options d'autres CLI explicitement citées dans le texte (`--failed` de `gh`, `--prune` et `--force-with-lease` de `git`, `--max-budget-usd` de `claude`, `--trust` de `vibe`).
- Aucun gabarit n'a dû être modifié : toutes les options de script citées existent déjà dans leur `--help`.

## Critères et preuves

1. `test_options_des_gabarits_existent_dans_argparse` : vérifie les 6 gabarits et les options listées de `mesurer-couts.md` et `avancement-run.md`.
2. `test_option_inventee_dans_copie_echoue_en_nommant_gabarit_et_option` : copie `sources/vibe/skills/` dans `tmp_path`, ajoute une option inventée (avec et sans backticks), redirige `DOSSIER_GABARITS` via `monkeypatch`, et vérifie que le test échoue en nommant le gabarit et l'option.
3. `uv run --no-project python scripts/generer_cibles.py --verifier` : cibles Antigravity et Vibe conformes.

## Revue

### Passe 1 (2026-12-14, SHA revu e5a0564, CI absente)

- **Nit** (low, reviewer, corrigé) : `tests/test_gabarits_vibe_options.py:21` — `OPTION_CITEE` ne capturait ni `_` ni majuscules (`--mix_local` était tronqué en `--mix` et passait silencieusement) ; motif étendu à `(?<![\w-])--[A-Za-z][A-Za-z0-9_-]*`.
- Complexité : 0 constat.

