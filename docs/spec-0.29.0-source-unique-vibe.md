---
title: "agent-cost-kit 0.29.0, story 2 : source unique des skills Vibe"
status: review
date: 2026-12-13
source: "Fiche affinée « Story 2 » du lot 0.29.0 (relecture de spec du 2026-12-13)"
---

# Source unique des skills Vibe

`scripts/generer_cibles.py` génère désormais `vibe/skills/<nom>/SKILL.md` en plus de `plugins/antigravity/`. Le contenu servi aux utilisateurs Vibe ne change d'aucun octet ; ce qui change, c'est qu'il a une seule source.

## Conception

- `SKILLS_VIBE` (nom → `mode`, `commande`, `etape_0`) : passer un skill d'un mode à l'autre, c'est changer une entrée.
  - `adapte` : `skills/<nom>/SKILL.md` (source Claude Code), passé par `REMPLACEMENTS_SKILL_VIBE` (table propre à Vibe, `REMPLACEMENTS_SKILL` d'Antigravity n'est pas réutilisée) ; l'étape 0 est insérée après le paragraphe d'introduction si `etape_0` est vrai. `orienter` (avec étape 0) et `audit-derive` (sans).
  - `gabarit` : `sources/vibe/skills/<nom>.md` (jamais sous `vibe/`, que `installer_vibe.py` copie en entier), marqueurs `{{ETAPE_0}}` et `{{ARGUMENTS:<commande>}}`. Les six autres skills.
- `FRAGMENT_ETAPE_0_VIBE` et `fragment_arguments_vibe(commande)` : l'étape 0 (7 skills) et le paragraphe `<arguments>` (5 skills) ont une seule source.
- En-tête Vibe construit par le générateur : `name`, `description` sur une ligne (valeur de la source telle quelle, guillemets compris), `user-invocable: true`.
- `fichiers_vibe()`, `generer_vibe(cible=CIBLE_VIBE)`, `verifier_vibe(cible=CIBLE_VIBE)`, `CIBLE_VIBE = RACINE / "vibe" / "skills"`. Orphelins cherchés dans `vibe/skills/` seulement : `plugin.json`, `hooks/`, `OUTILS.md`, `ai.mistral.vibe/` ne sont jamais touchés. Un dossier de skill vidé est retiré.
- `main()` : sans option, génère les deux cibles ; `--verifier` vérifie les deux, écarts au format `<cible>/<fichier> (différent|absent|inattendu)`, code 1 si l'une diverge ; `--installer-local` reste propre à Antigravity. `verifier(cible=CIBLE_AG)` garde sa signature et son format.

## Garde-fous de génération (`RuntimeError` qui nomme le fichier)

- `$ARGUMENTS` dans un gabarit ; marqueur `{{…}}` inconnu, y compris `{{ARGUMENTS:<autre commande>}}` ; `name` d'en-tête différent du skill ; description sur plusieurs lignes.
- Paire de `REMPLACEMENTS_SKILL_VIBE` qui ne sert à rien sur l'ensemble des skills adaptés : une source reformulée fait échouer la génération au lieu de laisser passer une mention Claude Code (`Haiku`, `Glob`, `${CLAUDE_PLUGIN_ROOT}`) dans la copie Vibe.

## Critères et preuves

1. Génération sur l'arbre (y compris après suppression de `vibe/skills/` et `plugins/antigravity/skills/`) : `git diff --exit-code vibe/ plugins/antigravity/` vide.
2. à 5. `tests/test_generer_cibles_vibe.py`, sur des copies dans `tmp_path` (constantes `RACINE`, `SOURCES_VIBE`, `TARIFS_SRC`, `PLUGIN_CLAUDE`, `CIBLE_VIBE` redirigées par `monkeypatch`).
6. CI : étape « Vérifier les cibles générées (Antigravity, Vibe) », même commande `--verifier`.
7. README : section « Cibles générées », hors du tableau « Ce que vous obtenez ».
8. `test_vibe_skills`, `test_docs_vibe`, `test_vibe_plugin`, `test_antigravity_plugin` inchangés et verts.

## Reports

- TOML d'agents (`vibe-agents/`) laissés à la main, gardés par `DIVERGENCES` de `tests/test_vibe_plugin.py` ; story de suivi possible : déplacer `DIVERGENCES` dans le générateur.
- Dérive connue : les options citées en dur dans les gabarits `mesurer-couts` et `avancement-run` ne sont pas comparées à l'argparse des scripts.
- `REVIEW.md` : ligne de points d'accroche « un skill Vibe → modifier `sources/vibe/skills/` ou `skills/`, puis `generer_cibles.py` » à ajouter avec les stories 3 à 5, qui ajoutent les premiers skills par cette voie.
