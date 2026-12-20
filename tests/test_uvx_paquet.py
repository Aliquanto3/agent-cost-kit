"""Story 2.4 : paquet `agent-cost-kit` (essai par `uvx`) : version, roue, script installé.

La roue embarque quatre modules de `scripts/` et `tarifs.json` (copié par `force-include`).
Les tests de roue construisent la roue avec `uv build` : ils sautent si `uv` est absent (la CI l'a).
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_mesurer_agent import DEPOT, transcriptions  # noqa: E402

RACINE = Path(__file__).resolve().parent.parent
UV = shutil.which("uv")
sans_uv = pytest.mark.skipif(UV is None, reason="uv absent")

MODULES = {"mesurer_couts.py", "mesure_codex.py", "mesure_opencode.py", "stats_kit.py", "tarifs.json"}


def _version_pyproject(texte: str) -> str:
    return tomllib.loads(texte)["project"]["version"] if sys.version_info >= (3, 11) else re.search(
        r'^version = "([^"]+)"', texte, re.MULTILINE
    ).group(1)


def test_version_pyproject_egale_a_plugin_json():
    plugin = json.loads((RACINE / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    assert _version_pyproject((RACINE / "pyproject.toml").read_text(encoding="utf-8")) == plugin


def test_versions_differentes_detectees():
    # Le contrôle ci-dessus échoue bien sur deux versions différentes.
    texte = (RACINE / "pyproject.toml").read_text(encoding="utf-8")
    plugin = json.loads((RACINE / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    modifie = texte.replace(f'version = "{plugin}"', 'version = "0.0.1"', 1)
    assert _version_pyproject(modifie) != plugin


@pytest.fixture(scope="module")
def installation(tmp_path_factory):
    """Roue construite, installée dans un environnement vide ; renvoie l'exécutable installé."""
    if UV is None:
        pytest.skip("uv absent")
    base = tmp_path_factory.mktemp("roue")
    roues = base / "dist"
    subprocess.run([UV, "build", "--wheel", "--out-dir", str(roues), str(RACINE)], check=True,
                   capture_output=True, text=True)
    roue = next(roues.glob("agent_cost_kit-*.whl"))
    env = base / "venv"
    subprocess.run([UV, "venv", "--python", f"{sys.version_info.major}.{sys.version_info.minor}", str(env)],
                   check=True, capture_output=True, text=True)
    exe = env / ("Scripts" if sys.platform == "win32" else "bin") / "agent-cost-kit-mesurer"
    if sys.platform == "win32":
        exe = exe.with_suffix(".exe")
    python = env / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    subprocess.run([UV, "pip", "install", "--python", str(python), str(roue)], check=True,
                   capture_output=True, text=True)
    return roue, exe


@sans_uv
def test_roue_contient_les_modules_et_tarifs(installation):
    import zipfile

    roue, _ = installation
    noms = {n for n in zipfile.ZipFile(roue).namelist() if "/" not in n}
    assert noms == MODULES
    source = (RACINE / "plugins" / "couts-session" / "donnees" / "tarifs.json").read_bytes()
    assert zipfile.ZipFile(roue).read("tarifs.json") == source


@sans_uv
def test_aide_hors_du_depot_code_zero(installation, tmp_path):
    _, exe = installation
    r = subprocess.run([str(exe), "--help"], cwd=tmp_path, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    assert "--projet" in r.stdout


@sans_uv
def test_script_installe_et_depot_produisent_le_meme_agents_csv(installation, tmp_path):
    _, exe = installation
    racine = transcriptions(tmp_path)
    args = ["--projet", str(DEPOT), "--racine", str(racine)]
    out_installe, out_depot = tmp_path / "out-installe", tmp_path / "out-depot"
    r1 = subprocess.run([str(exe), *args, "--out", str(out_installe)], cwd=tmp_path,
                        capture_output=True, text=True, encoding="utf-8")
    r2 = subprocess.run([sys.executable, str(RACINE / "scripts" / "mesurer_couts.py"), *args, "--out", str(out_depot)],
                        cwd=tmp_path, capture_output=True, text=True, encoding="utf-8")
    assert r1.returncode == 0, r1.stderr
    assert r2.returncode == 0, r2.stderr
    contenu = (out_depot / "agents.csv").read_bytes()
    assert len(contenu.splitlines()) > 1
    assert (out_installe / "agents.csv").read_bytes() == contenu
