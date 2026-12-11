"""0.28.0 story 4 : hooks post_agent de vibe/ai.mistral.vibe/hooks.toml et résolveur vibe/hooks/controle_rapide.py."""

import importlib.util
import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
# Chargé sous un nom distinct : tests/test_controle_rapide.py importe déjà
# scripts/controle_rapide.py sous le nom `controle_rapide` dans le même processus.
_spec = importlib.util.spec_from_file_location(
    "hooks_controle_rapide", RACINE / "vibe" / "hooks" / "controle_rapide.py"
)
cr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cr)

HOOKS_TOML = RACINE / "vibe" / "ai.mistral.vibe" / "hooks.toml"
RESOLVEUR = RACINE / "vibe" / "hooks" / "controle_rapide.py"
CHAMPS_REQUIS = {"name", "type", "match", "command", "timeout", "description"}


def _hooks():
    return tomllib.loads(HOOKS_TOML.read_text(encoding="utf-8"))["hooks"]


def _hook_dev():
    return next(h for h in _hooks() if "dev-story" in h["match"])


def _hook_reviewer():
    return next(h for h in _hooks() if "reviewer" in h["match"])


def _match(hook, agent):
    motif = hook["match"]
    assert motif.startswith("re:"), motif
    return re.search(motif[len("re:"):], agent) is not None


def test_hooks_structure():
    hooks = _hooks()
    assert len(hooks) == 2
    assert all(h["type"] == "post_agent" for h in hooks)
    noms = [h["name"] for h in hooks]
    assert len(set(noms)) == 2  # noms uniques
    for h in hooks:
        assert CHAMPS_REQUIS <= set(h), h
        assert isinstance(h["timeout"], (int, float)) and h["timeout"] > cr.DELAI_CONTROLE
        assert h["description"].strip()
        assert "$PLUGIN_ROOT" in h["command"]
        assert "hooks/controle_rapide.py" in h["command"]


def test_match_attrape_les_agents_de_developpement():
    dev = _hook_dev()
    for agent in ("dev-story", "dev-story-fort", "agent-cost-kit:dev-story", "agent-cost-kit:dev-story-fort"):
        assert _match(dev, agent), agent  # dev-story-fort écrit du code lui aussi : même filet
    reviewer = _hook_reviewer()
    for agent in ("reviewer", "agent-cost-kit:reviewer"):
        assert _match(reviewer, agent), agent


def test_match_n_attrape_ni_second_avis_ni_lookup_ni_main():
    for hook in _hooks():
        for agent in ("second-avis", "lookup", "main", "agent-cost-kit:second-avis", "agent-cost-kit:lookup"):
            assert not _match(hook, agent), (hook["name"], agent)


def test_commande_du_hook_cible_le_resolveur_du_plugin():
    for hook in _hooks():
        relatif = hook["command"].split("$PLUGIN_ROOT/", 1)[1].strip('"')
        assert (RACINE / "vibe" / relatif) == RESOLVEUR
        assert RESOLVEUR.is_file()


def _faux_controle(dossier: Path) -> Path:
    dossier.mkdir(parents=True)
    controle = dossier / "controle_rapide.py"
    controle.write_text(
        "from pathlib import Path\n"
        "Path('temoin.txt').write_text('controle execute', encoding='utf-8')\n"
        "print('contrôle : ok')\n",
        encoding="utf-8",
    )
    return controle


def _executeur_reel(appels):
    """Exécuteur injecté qui lance vraiment la commande (sous-processus réel, borné)."""

    def executer(commande, cwd, delai):
        appels.append((commande, cwd, delai))
        resultat = subprocess.run(commande, cwd=cwd, capture_output=True, text=True, timeout=delai, check=False)
        return resultat.returncode, (resultat.stdout or "") + (resultat.stderr or "")

    return executer


def test_controle_execute_quand_present(tmp_path, capsys):
    controle = _faux_controle(tmp_path / ".claude" / "cost-kit")
    appels = []
    evenement = json.dumps({"agent_name": "dev-story", "cwd": str(tmp_path)})
    # PATH vide injecté : uv absent, repli sur l'interpréteur courant attendu.
    assert cr.main(evenement, environ={"PATH": ""}, executeur=_executeur_reel(appels)) == 0
    assert (tmp_path / "temoin.txt").read_text(encoding="utf-8") == "controle execute"
    assert "contrôle : ok" in capsys.readouterr().out  # la sortie du contrôle est renvoyée
    commande, cwd, delai = appels[0]
    assert cwd == str(tmp_path)
    assert delai == cr.DELAI_CONTROLE
    assert commande == [sys.executable, str(controle)]


def test_absence_signalee_avec_renvoi_a_la_skill(tmp_path, capsys):
    appels = []
    evenement = json.dumps({"agent_name": "reviewer", "cwd": str(tmp_path)})
    assert cr.main(evenement, environ={"PATH": ""}, executeur=_executeur_reel(appels)) == 0
    assert appels == []  # rien exécuté
    sortie = capsys.readouterr().out
    assert sortie.count("\n") == 1  # une seule ligne
    assert "cost-kit-install-vibe" in sortie


def test_lecture_seule_ne_declenche_rien(tmp_path, capsys):
    _faux_controle(tmp_path / ".claude" / "cost-kit")  # le contrôle existe, il ne doit pas être lancé
    for agent in ("second-avis", "lookup", "agent-cost-kit:second-avis", "agent-cost-kit:lookup"):
        appels = []
        evenement = json.dumps({"agent_name": agent, "cwd": str(tmp_path)})
        assert cr.main(evenement, environ={"PATH": ""}, executeur=_executeur_reel(appels)) == 0
        assert appels == []
        assert capsys.readouterr().out == ""
        assert not (tmp_path / "temoin.txt").exists()


def test_cwd_absent_ou_json_invalide_sans_exception(capsys):
    for texte in ('{"agent_name": "dev-story"}', "", "pas du json", '["liste"]'):
        assert cr.main(texte, environ={"PATH": ""}) == 0
    sortie = capsys.readouterr().out
    assert sortie.count("cost-kit-install-vibe") == 4  # signalé, jamais d'exception


def test_executable_seul_en_post_agent(tmp_path):
    """Le fichier reste exécutable seul : second-avis en stdin, code 0 et silence."""
    evenement = json.dumps({"agent_name": "second-avis", "cwd": str(tmp_path)})
    resultat = subprocess.run(
        [sys.executable, str(RESOLVEUR)],
        input=evenement,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert resultat.returncode == 0
    assert resultat.stdout == ""


FLECHE = chr(0x2192)  # hors cp1252, comme la console Windows par défaut


def test_sortie_hors_cp1252_renvoyee_sans_traceback_ni_echec(tmp_path):
    """Console cp1252 (Windows) : un caractère hors cp1252 dans la sortie du contrôle est
    renvoyé en UTF-8 — jamais d'UnicodeEncodeError, code de sortie toujours 0."""
    dossier = tmp_path / ".claude" / "cost-kit"
    dossier.mkdir(parents=True)
    (dossier / "controle_rapide.py").write_text(
        "import sys\n"
        "sys.stdout.buffer.write(" + repr(FLECHE + " controle ok\n") + ".encode('utf-8'))\n",
        encoding="utf-8",
    )
    evenement = json.dumps({"agent_name": "dev-story", "cwd": str(tmp_path)})
    env = {**os.environ, "PYTHONIOENCODING": "cp1252"}  # console Windows simulée
    resultat = subprocess.run(
        [sys.executable, str(RESOLVEUR)],
        input=evenement.encode("utf-8"),
        capture_output=True,
        timeout=30,
        check=False,
        env=env,
    )
    assert resultat.returncode == 0
    assert b"Traceback" not in resultat.stderr
    assert (FLECHE + " controle ok") in resultat.stdout.decode("utf-8")


def test_stdin_utf8_cwd_non_ascii(tmp_path):
    """Console cp1252 (Windows) : l'événement arrive en UTF-8 brut ; un cwd non-ASCII doit être
    lu en UTF-8, sinon le contrôle du projet est introuvable alors qu'il existe."""
    projet = tmp_path / ("projet" + FLECHE)
    dossier = projet / ".claude" / "cost-kit"
    dossier.mkdir(parents=True)
    (dossier / "controle_rapide.py").write_text(
        "from pathlib import Path\n"
        "Path('temoin.txt').write_text('ok', encoding='utf-8')\n"
        "print('controle ok')\n",
        encoding="utf-8",
    )
    evenement = json.dumps({"agent_name": "dev-story", "cwd": str(projet)}, ensure_ascii=False)
    env = {**os.environ, "PYTHONIOENCODING": "cp1252"}
    resultat = subprocess.run(
        [sys.executable, str(RESOLVEUR)],
        input=evenement.encode("utf-8"),
        capture_output=True,
        timeout=30,
        check=False,
        env=env,
    )
    assert resultat.returncode == 0
    assert (projet / "temoin.txt").read_text(encoding="utf-8") == "ok"  # le contrôle a tourné
    assert "controle ok" in resultat.stdout.decode("utf-8")


def test_stdin_corrompu_lu_avec_remplacement_renvoi_sans_traceback_ni_echec():
    """Console cp1252 (Windows) : un événement dont les octets ne sont pas de l'UTF-8 valide est
    lu avec remplacement — jamais d'UnicodeDecodeError, code de sortie toujours 0."""
    evenement = b'{"agent_name": "dev-story", "cwd": "' + b"\xff\xfe" + b'"}'
    env = {**os.environ, "PYTHONIOENCODING": "cp1252"}  # console Windows simulée
    resultat = subprocess.run(
        [sys.executable, str(RESOLVEUR)],
        input=evenement,
        capture_output=True,
        timeout=30,
        check=False,
        env=env,
    )
    assert resultat.returncode == 0
    assert b"Traceback" not in resultat.stderr
    assert "cost-kit-install-vibe" in resultat.stdout.decode("utf-8")  # événement illisible = signaler
