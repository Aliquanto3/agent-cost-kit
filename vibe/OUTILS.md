# Outils Claude Code → Vibe (constatés le 2026-12-10, session Vibe Desktop)

Table utilisée par les agents de `ai.mistral.vibe/agents/` (listes d'outils et corps des instructions) et par `tests/test_vibe_plugin.py` (parité avec `agents/*.md`).

| Claude Code | Vibe (forme qualifiée) | Remarques |
|---|---|---|
| `Read` | `read_file` (`file_system.read_file`) | |
| `Edit` | `edit` (`file_system.edit`) | remplacement exact d'une chaîne, pas une recherche |
| `Write` | `write_file` (`file_system.write_file`) | |
| `Grep`, `Glob` | aucun outil dédié | recherche par le shell : `rg`/`grep` via `bash` |
| `Bash`, `PowerShell` | `bash` (`file_system.bash`) | Git Bash sous Windows |
| `LSP` | aucun | navigation par recherche de texte |
| `Skill` | chargement désactivé | les agents du kit posent `disabled_skills = ["*"]`, équivalent de l'absence d'outil `Skill` côté Claude Code |

Le shell Vibe sous Windows est Git Bash : les commandes POSIX du kit (`uv run`, `gh`, `git`) passent telles quelles. Les délais des commandes se règlent par appel (`timeout_seconds`) et par agent (`max_timeout_seconds` dans le fichier de l'agent).
