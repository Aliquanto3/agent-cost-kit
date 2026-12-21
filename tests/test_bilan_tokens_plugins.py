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
# Chemins relatifs au dépôt du kit, introuvables depuis le poste de l'utilisateur Vibe ou Antigravity.
CHEMINS_DEPOT = re.compile(r"`(?:docs|plugins|skills)/[^`]+`")


def _options_argparse() -> set[str]:
    """Options déclarées au parser : seule la section des options de ``--help`` est lue (ni l'usage ni la
    docstring, qui peut citer une option sans qu'elle existe), et seulement en tête de ligne."""
    sortie = subprocess.run(
        [sys.executable, str(RACINE / "scripts" / "bilan_tokens.py"), "--help"],
        capture_output=True, text=True, encoding="utf-8", check=True,
    ).stdout
    morceaux = re.split(r"^(?:options|optional arguments):$", sortie, maxsplit=1, flags=re.MULTILINE)
    assert len(morceaux) == 2, "section des options introuvable dans --help"
    return set(re.findall(r"^\s{2}(--[a-z][a-z0-9-]*)", morceaux[1], re.MULTILINE))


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


def test_chemins_du_depot_resolus_et_surface_additive_dite():
    vibe, ag = VIBE.read_text(encoding="utf-8"), AG.read_text(encoding="utf-8")
    for nom, texte in (("vibe", vibe), ("antigravity", ag)):
        nus = [m.start() for m in CHEMINS_DEPOT.finditer(texte)
               if "du dépôt du kit" not in texte[m.start():m.start() + 80]]
        assert not nus, f"{nom} : chemin relatif au dépôt du kit : {[texte[i:i + 50] for i in nus]}"
    assert "`<depot>/docs/bilan-tokens.md`" in vibe and "`$PLUGIN_ROOT/donnees/tarifs-openai.json`" in ag
    assert (RACINE / "plugins" / "antigravity" / "donnees" / "tarifs-openai.json").is_file()
    assert "tokens Mistral Vibe et Claude Code" in vibe and "tokens Antigravity et Claude Code" in ag
    assert "`--vibe` ajoute les sessions Vibe au bilan de Claude Code" in vibe
    assert "`--antigravity` ajoute les sessions Antigravity au bilan de Claude Code" in ag


def test_fusionner_refuse_les_options_de_collecte(tmp_path):
    script = RACINE / "scripts" / "bilan_tokens.py"
    for options in (["--vibe"], ["--antigravity", str(tmp_path)], ["--mois", "2026-12"], ["--du", "2026-12-01", "--au", "2026-12-02"]):
        res = subprocess.run([sys.executable, str(script), "--fusionner", str(tmp_path / "a.json"), *options,
                              "--out", str(tmp_path)], capture_output=True, text=True, encoding="utf-8", check=False)
        assert res.returncode == 2, (options, res.stderr)
        assert "option(s) de collecte refusée(s)" in res.stderr and options[0] in res.stderr
    assert not list(tmp_path.iterdir())


def test_fusionner_dossier_plusieurs_mois_code_2(tmp_path):
    """Un dossier à deux mois sans --mois : code 2, avec les mois trouvés."""
    for nom in ("2026-11-pc1.json", "2026-12-pc1.json"):
        (tmp_path / nom).write_text('{"schema": 1}', encoding="utf-8")
    script = RACINE / "scripts" / "bilan_tokens.py"
    res = subprocess.run([sys.executable, str(script), "--fusionner", str(tmp_path), "--out", str(tmp_path / "o")],
                         capture_output=True, text=True, encoding="utf-8", check=False)
    assert res.returncode == 2 and "2026-11, 2026-12" in res.stderr
    # --mois admis avec un dossier au niveau CLI : le mois choisi passe, l'arrêt vient alors du bilan vide de contenu.
    res = subprocess.run([sys.executable, str(script), "--fusionner", str(tmp_path), "--mois", "2027-01", "--out", str(tmp_path / "o")],
                         capture_output=True, text=True, encoding="utf-8", check=False)
    assert res.returncode == 2 and "aucun bilan pour le mois 2027-01" in res.stderr
    # Sans dossier, --mois reste refusé.
    res = subprocess.run([sys.executable, str(script), "--fusionner", str(tmp_path / "2026-12-pc1.json"), "--mois", "2026-12"],
                         capture_output=True, text=True, encoding="utf-8", check=False)
    assert res.returncode == 2 and "--mois" in res.stderr
