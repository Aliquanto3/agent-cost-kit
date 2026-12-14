"""0.29.0 (suivi story 2) : options citées dans les gabarits Vibe confrontées au --help réel des scripts."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
DOSSIER_GABARITS = RACINE / "sources" / "vibe" / "skills"
DOSSIER_SCRIPTS = RACINE / "scripts"

LANCEMENT_SCRIPT = re.compile(
    r"(?:uv run|python3?)\b[^\n`]*scripts/([A-Za-z0-9_]+\.py)"
)
OPTION_CITEE = re.compile(r"(?<![\w-])--[A-Za-z][A-Za-z0-9_-]*")

OPTIONS_UV = {"--no-project"}
# Options d'autres CLI citées dans le texte de ces gabarits, exclues par fragment
# exact (et non par nom) : une même option citée ailleurs pour le script reste
# vérifiée. Chaque fragment doit exister, sinon l'exclusion est périmée.
# `gh` (--failed), `git` (--prune, --force-with-lease), `claude` (--max-budget-usd),
# `vibe` (--trust).
FRAGMENTS_AUTRES_OUTILS: dict[str, tuple[str, ...]] = {
    "file-prs.md": ("gh run rerun --failed",),
    "menage-run.md": ("git fetch --prune", "passe par `--force-with-lease`"),
    "relancer-run.md": ("transmise à `--max-budget-usd`", "vibe -p --trust"),
}

GABARITS_ATTENDUS = {
    "avancement-run.md": "avancement_run.py",
    "cost-kit-install-vibe.md": "installer_vibe.py",
    "file-prs.md": "file_prs.py",
    "menage-run.md": "menage_run.py",
    "mesurer-couts.md": "mesurer_couts.py",
    "relancer-run.md": "relancer_run.py",
}


def _options_argparse(script: Path) -> set[str]:
    """Lit la section des options du ``--help`` réel du script par sous-processus."""
    assert script.is_file(), f"script introuvable : {script}"
    sortie = subprocess.run(
        [sys.executable, str(script), "--help"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONUTF8": "1"},
        check=True,
    ).stdout.replace("\r\n", "\n")
    morceaux = re.split(
        r"^(?:options|optional arguments):$", sortie, maxsplit=1, flags=re.MULTILINE
    )
    assert len(morceaux) == 2, (
        f"section des options introuvable dans --help de {script.name}"
    )
    return set(
        re.findall(
            r"^\s{2}(?:-[A-Za-z],\s*)?(--[a-z][a-z0-9-]*)", morceaux[1], re.MULTILINE
        )
    )


def _verifier_dossier_gabarits(
    dossier_gabarits: Path, dossier_scripts: Path
) -> dict[str, tuple[str, set[str]]]:
    """Vérifie chaque gabarit lançant un script de ``scripts/`` et renvoie {gabarit: (script, options)}."""
    verifies: dict[str, tuple[str, set[str]]] = {}
    for gabarit in sorted(dossier_gabarits.glob("*.md")):
        texte = gabarit.read_text(encoding="utf-8").replace("\r\n", "\n")
        scripts = sorted(set(LANCEMENT_SCRIPT.findall(texte)))
        if not scripts:
            continue
        assert len(scripts) == 1, f"{gabarit.name} lance plusieurs scripts : {scripts}"
        script_nom = scripts[0]
        reelles = _options_argparse(dossier_scripts / script_nom)
        for fragment in FRAGMENTS_AUTRES_OUTILS.get(gabarit.name, ()):
            assert fragment in texte, (
                f"{gabarit.name} : fragment exclu introuvable (exclusion périmée) : {fragment!r}"
            )
            texte = texte.replace(fragment, "")
        citees = set(OPTION_CITEE.findall(texte)) - OPTIONS_UV
        assert citees, f"{gabarit.name} ({script_nom}) : aucune option détectée"
        inconnues = sorted(citees - reelles)
        assert not inconnues, (
            f"{gabarit.name} ({script_nom}) cite des options absentes de --help : {inconnues}"
        )
        verifies[gabarit.name] = (script_nom, citees)
    return verifies


def test_options_des_gabarits_existent_dans_argparse():
    verifies = _verifier_dossier_gabarits(DOSSIER_GABARITS, DOSSIER_SCRIPTS)
    assert {nom: script for nom, (script, _) in verifies.items()} == GABARITS_ATTENDUS
    assert {
        "--session",
        "--filtre",
        "--agent",
        "--out",
        "--methode",
        "--mix",
        "--antigravity",
        "--opencode",
        "--codex",
        "--vibe",
        "--projet",
    } <= verifies["mesurer-couts.md"][1]
    assert {"--json", "--detail", "--stories", "--maintenant"} <= verifies[
        "avancement-run.md"
    ][1]


@pytest.mark.parametrize(
    ("gabarit_nom", "option_inventee", "ajout"),
    [
        (
            "mesurer-couts.md",
            "--option-inventee",
            "\nOption test : `--option-inventee`.\n",
        ),
        ("avancement-run.md", "--fausse-option", " --fausse-option"),
        # Option d'une autre CLI citée pour le script lui-même : reste vérifiée.
        ("file-prs.md", "--failed", "\nRelance : `file_prs.py 12 --failed`.\n"),
    ],
)
def test_option_inventee_dans_copie_echoue_en_nommant_gabarit_et_option(
    tmp_path, gabarit_nom, option_inventee, ajout
):
    copie = tmp_path / "sources" / "vibe" / "skills"
    shutil.copytree(RACINE / "sources" / "vibe" / "skills", copie)
    cible = copie / gabarit_nom
    cible.write_text(cible.read_text(encoding="utf-8") + ajout, encoding="utf-8")

    with pytest.raises(AssertionError) as erreur:
        _verifier_dossier_gabarits(copie, DOSSIER_SCRIPTS)
    message = str(erreur.value)
    assert gabarit_nom in message
    assert option_inventee in message
