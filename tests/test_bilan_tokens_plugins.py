"""0.29.0 story 4 : skill ``bilan-tokens`` dans les plugins Vibe et Antigravity, généré depuis skills/bilan-tokens/."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
VIBE = RACINE / "vibe" / "skills" / "bilan-tokens" / "SKILL.md"
AG = RACINE / "plugins" / "antigravity" / "skills" / "bilan-tokens" / "SKILL.md"
SOURCE = RACINE / "skills" / "bilan-tokens" / "SKILL.md"
OPTION = re.compile(r"(?<![\w-])--[a-z][a-z0-9-]*")
FUITES = ("${CLAUDE_PLUGIN_ROOT}", "/agent-cost-kit:", "$ARGUMENTS")


def _options_argparse() -> set[str]:
    sortie = subprocess.run(
        [sys.executable, str(RACINE / "scripts" / "bilan_tokens.py"), "--help"],
        capture_output=True, text=True, encoding="utf-8", check=True,
    ).stdout
    return set(OPTION.findall(sortie))


def test_les_deux_skills_sont_generes_avec_leur_option_de_surface():
    vibe, ag = VIBE.read_text(encoding="utf-8"), AG.read_text(encoding="utf-8")
    assert vibe.startswith("---\nname: bilan-tokens\n")
    assert 'bilan_tokens.py" --vibe --mois AAAA-MM' in vibe
    assert 'bilan_tokens.py" --fusionner' in vibe
    assert "<depot>/scripts/bilan_tokens.py" in vibe and "AGENT_COST_KIT_HOME" in vibe
    assert ag.startswith("---\nname: bilan-tokens\ndescription: >-\n")
    assert '"$PLUGIN_ROOT/scripts/bilan_tokens.py" --antigravity --mois AAAA-MM' in ag
    assert '"$PLUGIN_ROOT/scripts/bilan_tokens.py" --fusionner' in ag
    assert "<depot>" not in ag and "AGENT_COST_KIT_HOME" not in ag


def test_options_citees_existent_dans_argparse():
    reelles = _options_argparse()
    assert {"--vibe", "--antigravity", "--mois", "--fusionner", "--methode", "--detail"} <= reelles
    for chemin in (SOURCE, VIBE, AG):
        citees = set(OPTION.findall(chemin.read_text(encoding="utf-8"))) - {"--no-project"}  # option de uv
        assert citees, chemin
        assert not citees - reelles, f"{chemin.name} cite des options absentes du script : {sorted(citees - reelles)}"


def test_aucune_fuite_propre_a_l_autre_outil():
    for chemin in (VIBE, AG):
        texte = chemin.read_text(encoding="utf-8")
        for fuite in FUITES:
            assert fuite not in texte, f"{chemin.parent.parent.parent.name}/{chemin.parent.name} : {fuite}"


def test_antigravity_embarque_script_gabarit_et_catalogues():
    plugin = RACINE / "plugins" / "antigravity"
    copies = {
        "scripts/bilan_tokens.py": "scripts/bilan_tokens.py",
        "scripts/bilan_detail.py": "scripts/bilan_detail.py",
        "scripts/bilan_i18n.py": "scripts/bilan_i18n.py",
        "skills/bilan-tokens/gabarit.html": "skills/bilan-tokens/gabarit.html",
        "skills/bilan-tokens/i18n/en.json": "skills/bilan-tokens/i18n/en.json",
        "skills/bilan-tokens/i18n/de.json": "skills/bilan-tokens/i18n/de.json",
    }
    for rel_plugin, rel_source in copies.items():
        copie = (plugin / rel_plugin).read_text(encoding="utf-8")
        assert copie == (RACINE / rel_source).read_text(encoding="utf-8").replace("\r\n", "\n"), rel_plugin
    # Le script embarqué démarre hors dépôt avec ses dépendances.
    res = subprocess.run([sys.executable, str(plugin / "scripts" / "bilan_tokens.py"), "--help"],
                         capture_output=True, text=True, encoding="utf-8", check=False)
    assert res.returncode == 0 and "--antigravity" in res.stdout, res.stderr
