"""0.28.0 : plugin natif Vibe (plugin.json, OUTILS.md, hooks) et les cinq agents TOML de vibe-agents/."""
import json
import sys
import tomllib
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "scripts"))
import generer_cibles as gc

AGENTS = ["dev-story", "dev-story-fort", "second-avis", "reviewer", "lookup"]
ALIAS = {
    "dev-story": "cost-kit-dev",
    "dev-story-fort": "cost-kit-dev-fort",
    "second-avis": "cost-kit-avis",
    "reviewer": "cost-kit-review",
    "lookup": "cost-kit-lookup",
}
PLAFONDS = {"dev-story": 38, "dev-story-fort": 38, "second-avis": 24, "reviewer": 40, "lookup": 12}
OUTILS_AGENTS = {
    "dev-story": ["read_file", "edit", "write_file", "bash", "git_bash"],
    "dev-story-fort": ["read_file", "edit", "write_file", "bash", "git_bash"],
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
        (gc.PUCE_POSIX_COURTE, gc.PUCE_POSIX_COMPLETE),
        gc.SANS_CLAUSE_HOOK,  # pas de hooks Claude Code sous Vibe
        gc.SANS_LIGNE_CONSIGNES["dev-story"],  # Vibe charge AGENTS.md nativement
    ],
    # dev-story-fort : même corps que dev-story, seul l'alias diffère (spec 0.28.0, story 2).
    "dev-story-fort": [
        ("Tu n'as pas l'outil `Skill`", "Tu ne charges aucune skill"),
        (gc.PUCE_POSIX_COURTE, gc.PUCE_POSIX_COMPLETE),
        gc.SANS_CLAUSE_HOOK,  # pas de hooks Claude Code sous Vibe
        gc.SANS_LIGNE_CONSIGNES["dev-story"],
    ],
    "reviewer": [
        ("Tu n'as pas l'outil `Skill`", "Tu ne charges aucune skill"),
        ("outil lancé avec le délai maximal (600000 ms)",
         "appelé avec le délai maximal disponible (600 s, réglé dans ce fichier)"),
        gc.SANS_LIGNE_CONSIGNES["reviewer"],
    ],
    "second-avis": [
        ("le prix de Haiku est multiplié par 5", "la lecture coûte cher sans besoin"),
        gc.SANS_LIGNE_CONSIGNES["second-avis"],
    ],
    "lookup": [
        ("le prix de Haiku est multiplié par 5", "la lecture coûte cher sans besoin"),
        gc.SANS_LIGNE_CONSIGNES["lookup"],
    ],
}


def _lire(rel):
    return (RACINE / rel).read_text(encoding="utf-8").replace("\r\n", "\n")


# Source du corps de parité : dev-story-fort reprend le corps de dev-story
# (seuls description et active_model diffèrent, spec 0.28.0 story 2).
SOURCE_CORPS = {"dev-story-fort": "dev-story"}


def _corps_md(nom):
    source = SOURCE_CORPS.get(nom, nom)
    return _lire(f"agents/{source}.md").split("\n---\n", 1)[1].strip("\n").split("\n")


def _toml(nom):
    return tomllib.loads(_lire(f"vibe-agents/{nom}.toml"))


def _attendu_corps(lignes, nom):
    # Sur le texte entier : une divergence peut retirer une ligne (SANS_LIGNE_CONSIGNES), pas seulement la réécrire.
    texte = "\n".join(lignes) + "\n"
    for marqueur, remplacement in DIVERGENCES[nom]:
        texte = texte.replace(marqueur, remplacement)
    return texte.strip("\n").split("\n")


def _attendu(ligne, nom):
    for marqueur, remplacement in DIVERGENCES[nom]:
        ligne = ligne.replace(marqueur, remplacement)
    return ligne


def test_plugin_json():
    manifeste = json.loads(_lire("vibe/plugin.json"))
    assert manifeste["name"] == "agent-cost-kit"
    # Même version que le manifeste Claude Code : un oubli de montée de version échoue ici.
    assert manifeste["version"] == json.loads(_lire(".claude-plugin/plugin.json"))["version"]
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
    if nom in ("dev-story", "dev-story-fort", "reviewer"):  # suite complète, gh run watch
        for shell in ("bash", "git_bash"):
            # default_timeout est obligatoire dès que max_timeout_seconds est posé
            # (rejet du fichier agent au spawn sans lui, constat story 2) ; 120 s = défaut du shell,
            # 600 s = plafond pour les commandes longues (gh run watch --interval 60).
            assert donnees["tools"][shell]["max_timeout_seconds"] == 600.0
            assert donnees["tools"][shell]["default_timeout"] == 120.0


@pytest.mark.parametrize("nom", ["second-avis", "lookup"])
def test_sans_outil_edition(nom):
    outils = _toml(nom)["enabled_tools"]
    assert "edit" not in outils and "write_file" not in outils
    assert outils == ["read_file", "bash", "git_bash"]


@pytest.mark.parametrize("nom", AGENTS)
def test_parite_corps(nom):
    corps_md = _corps_md(nom)
    corps_toml = _toml(nom)["instructions"].strip("\n").split("\n")
    assert corps_toml == _attendu_corps(corps_md, nom)
    assert len(corps_toml) <= PLAFONDS[nom]


@pytest.mark.parametrize("nom", AGENTS)
def test_divergences_presentes(nom):
    corps = "\n".join(_corps_md(nom)) + "\n"
    for marqueur, _ in DIVERGENCES[nom]:
        assert marqueur in corps


def test_dev_story_fort_meme_corps():
    """dev-story-fort : même corps que dev-story, seuls description et alias diffèrent (spec 0.28.0)."""
    fort = _lire("vibe-agents/dev-story-fort.toml")
    simple = _lire("vibe-agents/dev-story.toml")
    assert _toml("dev-story-fort")["instructions"] == _toml("dev-story")["instructions"]
    assert 'active_model = "cost-kit-dev-fort"' in fort
    assert 'active_model = "cost-kit-dev"' in simple
    assert "transverse" in _toml("dev-story-fort")["description"]


def test_aucun_agent_toml_dans_le_plugin_vibe():
    """Défaut A (constat du 2026-12-12, Vibe 3.2.3) : les agents ne sont plus livrés dans le plugin
    natif ; vibe/ ne doit plus contenir de dossier ai.mistral.vibe/agents/ du tout (les TOML vivent
    dans vibe-agents/ à la racine du dépôt, livrés par le miroir ~/.vibe/agents/)."""
    dossier = RACINE / "vibe" / "ai.mistral.vibe" / "agents"
    assert not dossier.exists()
