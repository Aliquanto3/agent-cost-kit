"""0.28.0 : plugin natif Vibe (plugin.json, OUTILS.md, quatre agents TOML)."""
import json
import tomllib
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
AGENTS = ["dev-story", "second-avis", "reviewer", "lookup"]
ALIAS = {
    "dev-story": "cost-kit-dev",
    "second-avis": "cost-kit-avis",
    "reviewer": "cost-kit-review",
    "lookup": "cost-kit-lookup",
}
PLAFONDS = {"dev-story": 38, "second-avis": 24, "reviewer": 40, "lookup": 12}
OUTILS_AGENTS = {
    "dev-story": ["read_file", "edit", "write_file", "bash", "git_bash"],
    "second-avis": ["read_file", "bash", "git_bash"],
    "reviewer": ["read_file", "edit", "write_file", "bash", "git_bash"],
    "lookup": ["read_file", "bash", "git_bash"],
}

# Divergences acceptées entre le corps de agents/<nom>.md et les instructions du
# TOML Vibe (traductions de vibe/OUTILS.md) : appliquées à la ligne du `.md` par
# remplacement de `marqueur` par `remplacement`. Toute autre divergence échoue.
DIVERGENCES = {
    "dev-story": [
        ("Tu n'as pas l'outil `Skill`", "Tu ne charges aucune skill"),
    ],
    "reviewer": [
        ("Tu n'as pas l'outil `Skill`", "Tu ne charges aucune skill"),
        ("outil lancé avec le délai maximal (600000 ms)",
         "appelé avec le délai maximal disponible (600 s, réglé dans ce fichier)"),
    ],
    "second-avis": [
        ("le prix de Haiku est multiplié par 5", "la lecture coûte cher sans besoin"),
    ],
    "lookup": [
        ("le prix de Haiku est multiplié par 5", "la lecture coûte cher sans besoin"),
    ],
}


def _lire(rel):
    return (RACINE / rel).read_text(encoding="utf-8").replace("\r\n", "\n")


def _corps_md(nom):
    return _lire(f"agents/{nom}.md").split("\n---\n", 1)[1].strip("\n").split("\n")


def _toml(nom):
    return tomllib.loads(_lire(f"vibe/ai.mistral.vibe/agents/{nom}.toml"))


def _attendu(ligne, nom):
    for marqueur, remplacement in DIVERGENCES[nom]:
        ligne = ligne.replace(marqueur, remplacement)
    return ligne


def test_plugin_json():
    manifeste = json.loads(_lire("vibe/plugin.json"))
    assert manifeste["name"] == "agent-cost-kit"
    assert manifeste["version"] == "0.28.0"
    extension = manifeste["extensions"]["ai.mistral.vibe"]
    assert extension["schemaVersion"] == 1
    assert len(manifeste["description"]) > 40


def test_outils_md():
    outils = _lire("vibe/OUTILS.md")
    for nom_vibe in ("read_file", "edit", "write_file", "bash", "git_bash"):
        assert f"`{nom_vibe}`" in outils
    assert "aucun outil dédié" in outils
    assert "search_replace" not in outils  # table corrigée d'après les essais de la story 1
    for nom_claude in ("Read", "Edit", "Write", "Grep", "Bash", "LSP", "Skill"):
        assert f"`{nom_claude}`" in outils


@pytest.mark.parametrize("nom", AGENTS)
def test_agent_structure(nom):
    donnees = _toml(nom)
    assert donnees["agent_type"] == "subagent"
    assert donnees["active_model"] == ALIAS[nom]
    assert len(donnees["description"]) > 40
    assert len(donnees["instructions"]) <= 65536
    assert donnees["disabled_skills"] == ["*"]
    assert donnees["enabled_tools"] == OUTILS_AGENTS[nom]
    if nom in ("dev-story", "reviewer"):  # suite complète, gh run watch
        for shell in ("bash", "git_bash"):
            assert donnees["tools"][shell]["max_timeout_seconds"] == 600.0


@pytest.mark.parametrize("nom", ["second-avis", "lookup"])
def test_sans_outil_edition(nom):
    outils = _toml(nom)["enabled_tools"]
    assert "edit" not in outils and "write_file" not in outils
    assert outils == ["read_file", "bash", "git_bash"]


@pytest.mark.parametrize("nom", AGENTS)
def test_parite_corps(nom):
    corps_md = _corps_md(nom)
    corps_toml = _toml(nom)["instructions"].strip("\n").split("\n")
    assert corps_toml == [_attendu(ligne, nom) for ligne in corps_md]
    assert len(corps_toml) <= PLAFONDS[nom]


@pytest.mark.parametrize("nom", AGENTS)
def test_divergences_presentes(nom):
    corps = "\n".join(_corps_md(nom))
    for marqueur, _ in DIVERGENCES[nom]:
        assert marqueur in corps
