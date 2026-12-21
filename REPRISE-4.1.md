# Reprise story 4.1 (pause avant redémarrage, 2026-12-21)

## Fait
Lecture seulement, aucun code écrit : spec (Story 4.1, P0.1/P0.2), REVIEW.md, relancer_run.py, banc.py `vibe_run`, agents/*.md, vibe-agents/*.toml, docs/banc-vibe.md (écart 2). Le grep `lancer_role|COST_KIT_STORY|appel.json` dans tests/ scripts/ docs/ ne trouve rien hors de la spec, et aucun test de vitrine n'impose d'enregistrer un nouveau script ou une nouvelle doc. Pas de CLAUDE.md dans le dépôt.

## Versions et syntaxe des CLI relevées (`--help`)
- Claude Code 2.1.353 (`~/.local/bin/claude`). `--agent`, `--effort` (low, medium, high, xhigh, max), `--max-budget-usd` (« only works with --print »), `--allowedTools` / `--disallowedTools` (`<tools...>` variadique, « comma or space-separated » : passer UNE valeur jointe par des virgules), `--session-id`, `--permission-mode` et `--model` existent tous. Agents du kit nommés `agent-cost-kit:<role>` (agents du plugin, cf. modeles/CLAUDE.global.md) : la désignation sera donc `--agent agent-cost-kit:<role>`, le repli `--append-system-prompt-file` n'est pas nécessaire.
- Vibe 3.2.3 (`~/.local/bin/vibe`). Options présentes : `-p`, `--trust`, `--auto-approve`, `--max-price`, `--time-limit` (à la limite, Vibe écrit son export et sort en 3), `--prompt-file`, `--system-prompt-file` (headless), `--enabled-tools` (répété), `--model <alias>`, `--thinking`, `--session-id`, `--output`. `--agent` refuse les TOML de type subagent (docs/banc-vibe.md, écart 2).

## Décisions de conception arrêtées (pas encore codées)
- `base` ancêtre de HEAD : `git rev-list --count HEAD..<base>` == 0, au lieu de `merge-base --is-ancestor`, pour qu'aucune constante str ne contienne « merge » (critère 11).
- Aucune constante str (docstrings et aide argparse compris) ne contient push, merge ni --bare, hors `INTERDITS_CLAUDE`.
- TOML : `tomllib` s'il est là, sinon repli par regex (Python 3.10). TOML cherché dans `VIBE_HOME/agents/<role>.toml`, avec repli sur `<kit>/vibe-agents/`. Effort Vibe : `thinking` de l'entrée `[[models]]` de `VIBE_HOME/config.toml` dont l'alias vaut `active_model`. Effort Claude : `effort:` de l'en-tête de `agents/<role>.md`.
- Délai Vibe : le script tue à time-limit + 15 s, pour laisser Vibe écrire son export. Une sortie 3 de Vibe après time-limit compte comme `delai` (code 124, `code_harnais` null).
- Sessions Vibe : il reste à vérifier comment `mesurer_couts.py` identifie une session (meta.json / listing-summary.json) pour remplir `sessions[0].chemin`.

## Reste à faire
Tout : scripts/lancer_role.py, tests/test_lancer_role.py (11 critères), docs/multi-harnais.md, ruff, tests ciblés, `generer_cibles.py --verifier`, commit final `feat(scripts): ...`, puis suppression de ce fichier.

## Tests
Aucun écrit ni lancé.
