"""T21 : consigne dev-story allégée (suite complète, contrôle rapide par hook, liste POSIX déportée)."""

from __future__ import annotations

from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
SOURCE = (RACINE / "agents" / "dev-story.md").read_text(encoding="utf-8")


def _cibles_generees() -> list[Path]:
    return [
        *sorted((RACINE / "vibe-agents").glob("*.toml")),
        *sorted((RACINE / "plugins" / "antigravity" / "agents").glob("*.md")),
    ]


def test_consigne_claude_code_renvoie_a_pieges_posix_existant():
    assert "${CLAUDE_PLUGIN_ROOT}/docs/pieges-posix.md" in SOURCE
    assert "dossier du plugin agent-cost-kit" in SOURCE  # repli
    # Fichier introuvable : signalé, et les quatre pièges appliqués quand même (jamais sautés en silence).
    assert "introuvable, signale-le dans ton rapport et applique au moins ces pièges" in SOURCE
    for piege in ("`resolve()`", "`realpath` de macOS", "projeté en mémoire remplacé", "matmul"):
        assert piege in SOURCE, piege
    assert "sans WSL, signale-le dans ton rapport" in SOURCE
    assert (RACINE / "docs" / "pieges-posix.md").is_file()
    doc = (RACINE / "docs" / "pieges-posix.md").read_text(encoding="utf-8")
    for piege in ("`resolve()` perd le venv", "`realpath` de macOS", "projeté en mémoire", "BLAS", "wsl -- git clone"):
        assert piege in doc, piege


def test_cibles_sans_variable_plugin_root_non_resolue_et_avec_liste_complete():
    for cible in _cibles_generees():
        texte = cible.read_text(encoding="utf-8")
        assert "${CLAUDE_PLUGIN_ROOT}" not in texte, cible.name
        if cible.stem.startswith("dev-story"):
            assert "`realpath` de macOS réécrit" in texte, cible.name
            assert "wsl -- git clone" in texte, cible.name


def test_regle_du_projet_prime_pour_la_suite_complete():
    assert "suis la consigne du projet" in SOURCE
    assert "elle prime" in SOURCE
    assert "Si le projet ne dit rien, lance-la une seule fois, à la fin" in SOURCE
    assert "la CI joue la suite" in SOURCE  # exception run parallèle conservée
    assert "(`CLAUDE.md` ou `AGENTS.md`)" in SOURCE  # littéral remplacé pour Antigravity


def test_controle_rapide_non_relance_si_un_hook_le_joue():
    assert "sauf si un hook du projet le joue déjà" in SOURCE
    # Un sous-agent émet SubagentStop, pas Stop : un hook Stop seul ne doit pas dispenser du contrôle.
    assert "`PostToolUse` ou `SubagentStop`" in SOURCE
    assert "un hook `Stop` seul ne compte pas" in SOURCE
    assert "`.claude/settings.local.json`" in SOURCE
    assert "Dans le doute, lance-le." in SOURCE
    assert "`uv run python .claude/cost-kit/controle_rapide.py`" in SOURCE
