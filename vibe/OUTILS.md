# Outils Claude Code → Vibe (constatés le 2026-12-10, session Vibe Desktop)

Table utilisée par les agents de `vibe-agents/` (listes d'outils et corps des instructions, livrés par le miroir `~/.vibe/agents/` — le plugin natif ne contient plus d'agents) et par `scripts/generer_cibles.py` (`REMPLACEMENTS_AGENTS_VIBE`) ; `tests/test_vibe_plugin.py` vérifie en seconde barrière la parité avec `agents/*.md`.

| Claude Code | Vibe (forme qualifiée) | Remarques |
|---|---|---|
| `Read` | `read_file` (`file_system.read_file`) | |
| `Edit` | `edit` (`file_system.edit`) | remplacement exact d'une chaîne, pas une recherche |
| `Write` | `write_file` (`file_system.write_file`) | |
| `Grep`, `Glob` | aucun outil dédié | recherche par le shell : `rg`/`grep` via `bash` |
| `Bash`, `PowerShell` | `bash` ou `git_bash` (`file_system.bash`, `file_system.git_bash`) | variante par défaut : `bash` ; outils shell gérés sous Windows natif : `git_bash` (repli `powershell` sans Git Bash). Une session n'expose qu'une des deux : les agents du kit activent les deux noms |
| `LSP` | aucun | navigation par recherche de texte |
| `Skill` | chargement désactivé | les agents du kit posent `disabled_skills = ["*"]`, équivalent de l'absence d'outil `Skill` côté Claude Code |

Le shell Vibe sous Windows est Git Bash : les commandes POSIX du kit (`uv run`, `gh`, `git`) passent telles quelles. Les délais des commandes se règlent par appel (`timeout_seconds`) et par agent (`max_timeout_seconds` dans le fichier de l'agent, posé pour les deux variantes `bash` et `git_bash`).

`second-avis` et `lookup` n'ont pas d'outil d'édition (`edit`, `write_file` absents) ; leur lecture seule est affaire de consigne, comme l'outil `Bash` côté Claude Code : l'outil shell peut écrire et un fichier d'agent ne peut pas l'interdire (pas d'allowlist ni de denylist par agent).
