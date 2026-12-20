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
    # Fichier introuvable : signalé, et les quatre pièges vérifiés quand même (jamais sautés en silence).
    puce = next(ligne for ligne in SOURCE.splitlines() if "pieges-posix.md" in ligne)
    assert "introuvable" in puce and "signale-le" in puce
    for piege in ("`resolve()`", "`realpath` de macOS", "mmap", "matmul"):
        assert piege in puce, piege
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
    puce = next(ligne for ligne in SOURCE.splitlines() if "contrôle rapide du projet" in ligne)
    assert "`uv run python .claude/cost-kit/controle_rapide.py`" in puce
    # Un sous-agent émet SubagentStop, pas Stop : un hook Stop seul ne doit pas dispenser du contrôle.
    for jeton in ("sauf si", "`PostToolUse`", "`SubagentStop`", "`.claude/settings.json`",
                  "`.claude/settings.local.json`", "`Stop` seul ne compte pas", "Dans le doute, lance-le"):
        assert jeton in puce, jeton
