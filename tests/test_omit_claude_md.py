"""0.37.0 : les agents Claude Code portent omitClaudeMd et lisent les consignes du projet ; pas les cibles Vibe/Antigravity."""
import re
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "scripts"))
import generer_cibles as gc  # noqa: E402

AGENTS = ("dev-story", "second-avis", "reviewer", "lookup")


def _lire(rel):
    return (RACINE / rel).read_text(encoding="utf-8").replace("\r\n", "\n")


def _front(nom):
    return _lire(f"agents/{nom}.md").split("\n---\n", 1)[0].splitlines()


@pytest.mark.parametrize("nom", AGENTS)
def test_frontmatter_omit_claude_md(nom):
    front = _front(nom)
    assert front.count("omitClaudeMd: true") == 1
    assert [l.split(":")[0] for l in front[1:]] == ["name", "description", "model", "effort", "tools", "omitClaudeMd"]


@pytest.mark.parametrize("nom", AGENTS)
def test_corps_lit_les_consignes(nom):
    ligne = gc.LIGNES_CONSIGNES_PROJET[nom]
    corps = _lire(f"agents/{nom}.md")
    assert corps.count(ligne) == 1
    assert "`CLAUDE.md`" in ligne and "AGENTS.md" in ligne


def test_cibles_sans_cle_ni_ligne():
    cibles = list((RACINE / "vibe-agents").glob("*.toml")) + list((RACINE / "plugins/antigravity/agents").glob("*.md"))
    assert len(cibles) >= 9
    for c in cibles:
        txt = c.read_text(encoding="utf-8")
        assert "omitClaudeMd" not in txt, c.name
        assert "ne reçois pas les `CLAUDE.md`" not in txt, c.name
        assert "tu ne le reçois pas en contexte" not in txt, c.name


def test_garde_antigravity_si_ligne_reformulee(monkeypatch):
    monkeypatch.setitem(gc.SANS_LIGNE_CONSIGNES, "lookup", ("ligne absente", ""))
    with pytest.raises(RuntimeError, match="lookup.*lecture des consignes absente"):
        gc._generer_agent("lookup")


def test_garde_vibe_si_ligne_reformulee(monkeypatch):
    monkeypatch.setitem(gc.REMPLACEMENTS_AGENTS_VIBE, "reviewer", ((("ligne absente"), ""),))
    with pytest.raises(RuntimeError, match="reviewer.*formulation absente"):
        gc._generer_agent_vibe("reviewer")


def test_doc_installation_et_versions():
    doc = _lire("docs/installation.md")
    assert "omitClaudeMd: true" in doc and "2.1.271" in doc and ".claude/agents/" in doc
    assert re.search(r"^- \*\*0\.37\.0\*\* \(2026-12-20\)", _lire("CHANGELOG.md"), re.MULTILINE)
    # Manifestes à 0.37.0 ou après (la version courante elle-même est vérifiée par test_vitrine.py).
    for rel in (".claude-plugin/plugin.json", "vibe/plugin.json", "plugins/antigravity/plugin.json"):
        m = re.search(r'"version": "(\d+)\.(\d+)\.(\d+)"', _lire(rel))
        assert m and tuple(map(int, m.groups())) >= (0, 37, 0), rel
