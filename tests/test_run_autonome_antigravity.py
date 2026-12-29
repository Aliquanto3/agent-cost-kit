"""0.29.0 story 5 : skills ``file-prs`` et ``menage-run`` du plugin Antigravity, section du modèle de run."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
PLUGIN = RACINE / "plugins" / "antigravity"
FUITES = ("${CLAUDE_PLUGIN_ROOT}", "/agent-cost-kit:", "$ARGUMENTS", "{{", "<depot>", "AGENT_COST_KIT_HOME")
SKILLS = {"file-prs": "file_prs.py", "menage-run": "menage_run.py"}


def _aide(script: Path) -> str:
    return subprocess.run(
        [sys.executable, str(script), "--help"], capture_output=True, text=True, encoding="utf-8", check=True
    ).stdout


def _options_argparse(script: Path) -> set[str]:
    morceaux = re.split(r"^(?:options|optional arguments):$", _aide(script), maxsplit=1, flags=re.MULTILINE)
    assert len(morceaux) == 2, "section des options introuvable dans --help"
    return set(re.findall(r"^\s{2}(--[a-z][a-z0-9-]*)", morceaux[1], re.MULTILINE))


@pytest.mark.parametrize("nom,script", SKILLS.items())
def test_skill_present_avec_son_script_embarque(nom, script):
    texte = (PLUGIN / "skills" / nom / "SKILL.md").read_text(encoding="utf-8")
    assert texte.startswith(f"---\nname: {nom}\ndescription: >-\n  ")
    assert f'"$PLUGIN_ROOT/scripts/{script}"' in texte
    assert (PLUGIN / "scripts" / script).read_bytes().replace(b"\r\n", b"\n") == (RACINE / "scripts" / script).read_bytes().replace(b"\r\n", b"\n")


@pytest.mark.parametrize("nom", SKILLS)
def test_aucune_fuite_claude_code_ou_vibe(nom):
    texte = (PLUGIN / "skills" / nom / "SKILL.md").read_text(encoding="utf-8")
    for fuite in FUITES:
        assert fuite not in texte, f"{nom} : {fuite!r}"
    assert "`<arguments>` : le texte donné par l'utilisateur" in texte


@pytest.mark.parametrize("nom,script", SKILLS.items())
def test_options_citees_existent_dans_argparse(nom, script):
    texte = (PLUGIN / "skills" / nom / "SKILL.md").read_text(encoding="utf-8")
    # --no-project (uv) et --force-with-lease (git) ne sont pas des options du script.
    citees = set(re.findall(r"`(--[a-z][a-z0-9-]*)`", texte)) - {"--no-project", "--force-with-lease"}
    assert citees, nom
    reelles = _options_argparse(RACINE / "scripts" / script)
    assert citees <= reelles, f"{nom} cite des options inconnues : {sorted(citees - reelles)}"


def test_vibe_inchange_par_la_source_unique():
    for nom in SKILLS:
        vibe = (RACINE / "vibe" / "skills" / nom / "SKILL.md").read_text(encoding="utf-8")
        assert '"<depot>/scripts/' in vibe and "AGENT_COST_KIT_HOME" in vibe


@pytest.mark.parametrize("nom,script", SKILLS.items())
def test_script_embarque_tourne_hors_du_depot(nom, script, tmp_path):
    copie = tmp_path / "agent-cost-kit"
    shutil.copytree(PLUGIN, copie)
    aide = subprocess.run(
        [sys.executable, str(copie / "scripts" / script), "--help"],
        check=False, capture_output=True, text=True, encoding="utf-8", cwd=tmp_path, env={**os.environ, "PYTHONUTF8": "1"},
    )
    assert aide.returncode == 0 and "--json" in aide.stdout


def test_menage_run_liste_en_lecture_seule_depuis_la_copie(tmp_path):
    copie = tmp_path / "plugin"
    shutil.copytree(PLUGIN, copie)
    depot = tmp_path / "depot"
    depot.mkdir()
    env_git = ["git", "-C", str(depot)]
    subprocess.run([*env_git, "init", "-q", "-b", "main"], check=True)
    subprocess.run(
        [*env_git, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "--allow-empty", "-m", "i"],
        check=True,
    )
    avant = subprocess.run([*env_git, "worktree", "list"], capture_output=True, text=True, check=True).stdout
    r = subprocess.run(
        [sys.executable, str(copie / "scripts" / "menage_run.py"), "--depot", str(depot), "--liste"],
        check=False, capture_output=True, text=True, encoding="utf-8", cwd=tmp_path, env={**os.environ, "PYTHONUTF8": "1"},
    )
    assert r.returncode == 0, r.stderr
    assert "main" in r.stdout
    assert subprocess.run([*env_git, "worktree", "list"], capture_output=True, text=True, check=True).stdout == avant


def test_file_prs_a_sec_sans_pr_depuis_la_copie(tmp_path):
    copie = tmp_path / "plugin"
    shutil.copytree(PLUGIN, copie)
    r = subprocess.run(
        [sys.executable, str(copie / "scripts" / "file_prs.py"), "--a-sec"],
        check=False, capture_output=True, text=True, encoding="utf-8", cwd=tmp_path, env={**os.environ, "PYTHONUTF8": "1"},
    )
    assert r.returncode != 0  # aucun numéro de PR : erreur d'usage argparse, rien n'est appelé
    assert "Traceback" not in r.stderr


def test_section_antigravity_du_modele_et_options_de_story_chain():
    modele = (RACINE / "modeles" / "run-autonome.md").read_text(encoding="utf-8")
    assert "## Spécificités Google Antigravity" in modele
    section = modele.split("## Spécificités Google Antigravity", 1)[1].split("\n## ", 1)[0]
    chaine = (PLUGIN / "workflows" / "story_chain.py").read_text(encoding="utf-8")
    for option in (
        "dev_model",
        "avec_second_avis",
        "second_avis_model",
        "reviewer_harnais",
        "reviewer_model",
        "reviewer_claude_model",
        "reviewer_claude_effort",
        "reviewer_claude_max_price",
        "reviewer_time_limit",
        "story_id",
        "max_passes",
        "base_branch",
    ):
        assert f"`{option}`" in section, option
        assert f'args.get("{option}"' in chaine, option
    # Chaque défaut écrit dans le modèle est celui du code (les défauts exécutés sont testés dans test_antigravity_plugin.py).
    for option, defaut in re.findall(r"`([a-z_]+)` \([^)]*?défaut `([^`]+)`", section):
        assert re.search(rf'args\.get\("{option}", "?{re.escape(defaut)}"?\)', chaine, re.IGNORECASE), (option, defaut)
    assert "max(1, min(int(args.get(\"max_passes\", 3)), 3))" in chaine
    assert "Anaël fusionne" in section
    assert "n'a ni borne de durée ni borne de coût" in section
    assert "3 revues Carbon ont vidé le quota de 5 h" in section
    assert (PLUGIN / "scripts" / "lancer_role.py").read_bytes().replace(b"\r\n", b"\n") == (
        RACINE / "scripts" / "lancer_role.py"
    ).read_bytes().replace(b"\r\n", b"\n")


def test_avancement_run_antigravity_lit_le_meme_fichier_d_etat():
    skill = (PLUGIN / "skills" / "avancement-run" / "SKILL.md").read_text(encoding="utf-8")
    assert '"$PLUGIN_ROOT/scripts/avancement_run.py" .' in skill
    embarque = (PLUGIN / "scripts" / "avancement_run.py").read_bytes()
    assert embarque.replace(b"\r\n", b"\n") == (RACINE / "scripts" / "avancement_run.py").read_bytes().replace(b"\r\n", b"\n")
    assert b"_bmad-output" in embarque and b"run-autonome.md" in embarque
