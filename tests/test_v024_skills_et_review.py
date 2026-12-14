"""0.24.0 : REVIEW.md, skills audit-derive et orienter, plafonds de longueur, version."""
import json
import re
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent


def _lire(rel):
    return (RACINE / rel).read_text(encoding="utf-8")


def _lignes(rel):
    return len(_lire(rel).splitlines())


def _skill(nom):
    texte = _lire(f"skills/{nom}/SKILL.md")
    assert texte.startswith("---\n")
    entete, corps = texte[4:].split("\n---\n", 1)
    champs = dict(re.findall(r"^([\w-]+):\s*(.+)$", entete, re.MULTILINE))
    return entete, champs, corps


@pytest.mark.parametrize("nom", ["audit-derive", "orienter"])
def test_skill_frontmatter(nom):
    entete, champs, _ = _skill(nom)
    assert champs["name"] == nom
    assert len(champs["description"]) > 40
    assert "disable-model-invocation" not in entete
    assert "<" not in champs["description"]


def test_audit_derive_lecture_seule_et_lookup():
    _, _, corps = _skill("audit-derive")
    assert "lecture seule" in corps
    assert "ne modifies, ne crées et ne commites aucun fichier" in corps
    assert "`.env`" in corps
    assert "agent-cost-kit:lookup" in corps
    assert "par document (ou par thème)" in corps and "jamais un seul appel global" in corps
    for rubrique in ("Doc périmée à réaligner", "Écart ou bug potentiel dans le code",
                     "Couverture de test manquante"):
        assert rubrique in corps


def test_orienter_regles_cles():
    _, _, corps = _skill("orienter")
    assert "greenfield" in corps and "brownfield" in corps
    assert "REVIEW.md" in corps
    assert "N'écris jamais sans l'accord explicite" in corps
    assert "/agent-cost-kit:audit-derive" in corps
    assert "5 questions" in corps
    assert "ni à risque ni transverse" in corps and "sans risque transverse" not in corps
    assert "dans la conversation" in corps and "jamais en fichier `.md` isolé" in corps


def test_review_modele():
    texte = _lire("modeles/REVIEW.md")
    assert _lignes("modeles/REVIEW.md") <= 60
    titres = re.findall(r"^## (\d)\. (.+)$", texte, re.MULTILINE)
    assert [n for n, _ in titres] == ["1", "2", "3", "4", "5"]
    assert "Invariants" in titres[0][1]
    assert "Points d'accroche" in titres[1][1]
    assert "Tests exclus" in titres[2][1]
    assert "Concurrence" in titres[3][1]
    assert "Hygiène des tests" in titres[4][1]


@pytest.mark.parametrize("rel,plafond", [
    ("agents/reviewer.md", 40),
    ("agents/second-avis.md", 24),
    ("agents/dev-story.md", 38),
    ("modeles/CLAUDE.global.md", 36),
])
def test_plafonds(rel, plafond):
    assert _lignes(rel) <= plafond


def test_ajouts_agents():
    rev = _lire("agents/reviewer.md")
    assert "`REVIEW.md` existe à la racine" in rev
    assert "@pytest.mark.slow" in rev
    assert "concurrence" in rev and "double-check" in rev
    sec = _lire("agents/second-avis.md")
    assert "`REVIEW.md`" in sec and "@pytest.mark.slow" in sec
    dev = _lire("agents/dev-story.md")
    assert "`REVIEW.md`" in dev
    assert "n'invente pas d'arborescence `_bmad-output/`" in dev


def test_aiguillage_global_et_install():
    g = _lire("modeles/CLAUDE.global.md")
    assert "/agent-cost-kit:orienter" in g and "/agent-cost-kit:audit-derive" in g
    assert "`epics.md`" in g  # règle BMAD conservée
    assert "ni à risque ni transverse → `dev-story` direct" in g  # exclusion du risque
    inst = _lire("skills/cost-kit-install/SKILL.md")
    assert "3 bis." in inst and "modeles/REVIEW.md" in inst
    assert "/agent-cost-kit:audit-derive" in inst


def test_version():
    plugin = json.loads(_lire(".claude-plugin/plugin.json"))
    assert tuple(map(int, plugin["version"].split("."))) >= (0, 24, 0)  # version courante, 0.24.0 ou suivante
    derniere = re.search(r"^- \*\*(\d+\.\d+\.\d+)\*\*", _lire("CHANGELOG.md"), re.MULTILINE)
    assert derniere and derniere[1] == plugin["version"]  # la version publiée a son entrée, en tête
    assert "- **0.24.0**" in _lire("CHANGELOG.md")
