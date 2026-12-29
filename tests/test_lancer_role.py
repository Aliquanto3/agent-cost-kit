"""Tests de scripts/lancer_role.py avec un faux harnais en tête du PATH (aucun vrai harnais lancé).

Le faux harnais (`claude` ou `vibe`, un `.cmd` sous Windows, un script à shebang ailleurs) lit son
comportement dans des variables d'environnement, journalise argv et l'entrée standard, et peut écrire
le rapport, commiter, créer un fichier, dormir, lancer un petit-enfant ou sortir en erreur.
Les racines de journaux sont redirigées vers tmp_path (CLAUDE_CONFIG_DIR, VIBE_HOME), les worktrees
sont des dépôts git jetables.
"""

import ast
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import lancer_role as lr  # noqa: E402

FAUX = r'''
import json, os, subprocess, sys, time
from pathlib import Path

if "--version" in sys.argv:
    print("9.9.9 (faux)")
    sys.exit(0)
trace = Path(os.environ["FAUX_TRACE"])
entree = sys.stdin.buffer.read() if os.environ.get("FAUX_STDIN") == "1" else b""
trace.write_text(json.dumps({"argv": sys.argv[1:], "stdin_octets": len(entree),
                             "stdin_debut": entree[:40].decode("utf-8", "replace"),
                             "story": os.environ.get("COST_KIT_STORY"), "role": os.environ.get("COST_KIT_ROLE"),
                             "cwd": os.getcwd()}), encoding="utf-8")
actions = os.environ.get("FAUX_ACTIONS", "").split(",")
sid = sys.argv[sys.argv.index("--session-id") + 1]
racine = os.environ.get("FAUX_RACINE_SESSION")
if racine:
    Path(racine).mkdir(parents=True, exist_ok=True)
    if "--trust" in sys.argv:  # option propre à Vibe
        (Path(racine) / sid).mkdir()
    else:
        (Path(racine) / (sid + ".jsonl")).write_text("{}\n", encoding="utf-8")
    if os.environ.get("FAUX_SESSION_EN_PLUS"):
        (Path(racine) / (os.environ["FAUX_SESSION_EN_PLUS"] + ".jsonl")).write_text("{}\n", encoding="utf-8")
if "petit_enfant" in actions:
    code = ("import sys, time\nfrom pathlib import Path\n"
            "while True:\n    Path(sys.argv[1]).write_text(str(time.time()))\n    time.sleep(0.5)\n")
    pe = subprocess.Popen([sys.executable, "-c", code, os.environ["FAUX_TEMOIN"]])
    Path(os.environ["FAUX_TEMOIN"] + ".pid").write_text(str(pe.pid))  # lancé, même s'il n'a pas encore écrit
if "rapport" in actions:
    Path(os.environ["FAUX_RAPPORT"]).write_text("# Rapport\nok\n", encoding="utf-8")
if "sortie" in actions:
    sys.stdout.buffer.write(b"constat\n")
    sys.stdout.buffer.flush()
if "reecrit" in actions:
    Path("brouillon.txt").write_text("autre contenu", encoding="utf-8")
if "fichier" in actions:
    Path("nouveau.txt").write_text("x", encoding="utf-8")
if "commit" in actions:
    Path("code.py").write_text("x = 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "code.py"], check=True)
    subprocess.run(["git", "commit", "-q", "-m", "feat: faux"], check=True)
if os.environ.get("FAUX_ATTENTE"):
    time.sleep(float(os.environ["FAUX_ATTENTE"]))
if "dort" in actions:
    time.sleep(60)
sys.exit(int(os.environ.get("FAUX_RC", "0")))
'''


def installer_faux(bindir: Path, nom: str) -> None:
    bindir.mkdir(parents=True, exist_ok=True)
    (bindir / "faux.py").write_text(FAUX, encoding="utf-8")
    if os.name == "nt":
        (bindir / f"{nom}.cmd").write_text(f'@"{sys.executable}" "%~dp0faux.py" %*\r\n', encoding="utf-8")
    else:
        chemin = bindir / nom
        chemin.write_text(f"#!{sys.executable}\n" + FAUX, encoding="utf-8")
        chemin.chmod(0o755)


def git(args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def env(tmp_path, monkeypatch):
    """Dépôt jetable `depot-4.1`, faux claude et vibe en tête du PATH, racines de journaux sous tmp_path."""
    wt = tmp_path / "depot-4.1"
    wt.mkdir()
    git(["init", "-q"], wt)
    git(["config", "user.email", "test@example.invalid"], wt)
    git(["config", "user.name", "Test"], wt)
    git(["config", "commit.gpgsign", "false"], wt)
    (wt / "README.md").write_text("depot\n", encoding="utf-8")
    git(["add", "."], wt)
    git(["commit", "-q", "-m", "init"], wt)
    bindir = tmp_path / "bin"
    installer_faux(bindir, "claude")
    installer_faux(bindir, "vibe")
    monkeypatch.setenv("PATH", str(bindir) + os.pathsep + os.environ["PATH"])
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude-config"))
    monkeypatch.setenv("VIBE_HOME", str(tmp_path / "vibe-home"))
    monkeypatch.setenv("FAUX_TRACE", str(tmp_path / "trace.json"))
    sortie = tmp_path / "sortie"
    monkeypatch.setenv("FAUX_RAPPORT", str(sortie / "rapport.md"))
    consigne = tmp_path / "consigne.md"
    consigne.write_text("CONSIGNE-UNIQUE fais la story\n", encoding="utf-8")
    for var in ("FAUX_ACTIONS", "FAUX_RC", "FAUX_STDIN", "FAUX_RACINE_SESSION", "FAUX_ATTENTE",
                "FAUX_SESSION_EN_PLUS"):
        monkeypatch.delenv(var, raising=False)
    return {"wt": wt, "base": git(["rev-parse", "HEAD"], wt), "sortie": sortie, "consigne": consigne,
            "tmp": tmp_path, "bindir": bindir}


def lancer(env, harnais="claude", role="dev-story", rapport=None, extra=(), **surcharges):
    args = {"--harnais": harnais, "--role": role, "--story": "4.1", "--worktree": str(env["wt"]),
            "--base": env["base"], "--consigne": str(env["consigne"]),
            "--rapport": str(rapport or env["sortie"] / "rapport.md"), "--time-limit": "60"}
    args.update(surcharges)
    argv = [x for k, v in args.items() for x in (k, v)] + list(extra)
    code = lr.main(argv)
    appel = Path(args["--rapport"]).resolve().parent / "appel.json"
    return code, (json.loads(appel.read_text(encoding="utf-8")) if appel.exists() else None)


def trace(env):
    return json.loads((env["tmp"] / "trace.json").read_text(encoding="utf-8"))


# 1
def test_dev_story_rapport_et_commit_code_0(env, monkeypatch):
    monkeypatch.setenv("FAUX_ACTIONS", "rapport,commit")
    monkeypatch.setenv("FAUX_STDIN", "1")
    racine = lr.racine_claude(env["wt"])
    monkeypatch.setenv("FAUX_RACINE_SESSION", str(racine))
    code, appel = lancer(env)
    assert code == 0
    t = trace(env)
    sid = t["argv"][t["argv"].index("--session-id") + 1]
    assert appel["format"] == 1 and appel["story"] == "4.1" and appel["role"] == "dev-story"
    assert appel["harnais"] == "claude" and appel["code"] == 0 and appel["incident"] is None
    assert appel["incidents"] == [] and appel["code_harnais"] == 0 and appel["arbre_sale"] is False
    assert appel["sessions"][0] == {"id": sid, "chemin": str(racine / f"{sid}.jsonl")}
    assert len(appel["sessions"]) == 1
    assert appel["base"] == env["base"] and len(appel["base"]) == 40
    assert appel["worktree"] == str(env["wt"].resolve())
    assert appel["version_cli"] == "9.9.9 (faux)"
    assert appel["modele"] == "sonnet" and appel["effort"] == "medium"  # en-tête de agents/dev-story.md
    assert t["story"] == "4.1" and t["role"] == "dev-story"
    assert Path(t["cwd"]).resolve() == env["wt"].resolve()
    for cle in ("debut", "fin"):
        assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d", appel[cle])
    assert isinstance(appel["duree_s"], float)


def test_racine_claude_meme_encodage_que_mesurer_couts(env):
    import mesurer_couts as mc

    racine = env["tmp"] / "claude-config" / "projects"
    assert lr.racine_claude(env["wt"]) == mc.dossier_transcriptions(env["wt"], racine)


# 2
def test_sans_rapport_code_1(env, monkeypatch):
    monkeypatch.setenv("FAUX_ACTIONS", "commit")
    code, appel = lancer(env)
    assert code == 1
    assert appel["incident"] == "rapport_vide" and appel["incidents"] == ["rapport_vide"]
    assert appel["code_harnais"] == 0


# 3
def test_dev_story_sans_commit_code_2(env, monkeypatch):
    monkeypatch.setenv("FAUX_ACTIONS", "rapport")
    code, appel = lancer(env)
    assert (code, appel["incident"]) == (2, "commits_absents")


def test_reviewer_base_non_ancetre_code_2(env, monkeypatch):
    git(["checkout", "-q", "-b", "autre"], env["wt"])
    (env["wt"] / "a.txt").write_text("a", encoding="utf-8")
    git(["add", "."], env["wt"])
    git(["commit", "-q", "-m", "autre"], env["wt"])
    base_autre = git(["rev-parse", "HEAD"], env["wt"])
    git(["checkout", "-q", "-"], env["wt"])
    monkeypatch.setenv("FAUX_ACTIONS", "rapport,commit")
    code, appel = lancer(env, role="reviewer", **{"--base": base_autre})
    assert (code, appel["incident"]) == (2, "commits_absents")


def test_dev_story_arbre_sale_avant_et_commit_code_0(env, monkeypatch):
    (env["wt"] / "brouillon.txt").write_text("sale", encoding="utf-8")
    monkeypatch.setenv("FAUX_ACTIONS", "rapport,commit")
    code, appel = lancer(env)
    assert code == 0 and appel["arbre_sale"] is True


# 4
@pytest.mark.parametrize("actions", ["rapport,commit", "rapport,fichier"])
def test_second_avis_qui_ecrit_code_4(env, monkeypatch, actions):
    monkeypatch.setenv("FAUX_ACTIONS", actions)
    code, appel = lancer(env, role="second-avis")
    assert (code, appel["incident"]) == (4, "ecriture_inattendue")


def test_second_avis_reecrit_un_fichier_deja_sale_code_4(env, monkeypatch):
    (env["wt"] / "brouillon.txt").write_text("sale", encoding="utf-8")  # non suivi avant l'appel
    monkeypatch.setenv("FAUX_ACTIONS", "rapport,reecrit")
    code, appel = lancer(env, role="second-avis")
    assert (code, appel["incident"], appel["arbre_sale"]) == (4, "ecriture_inattendue", True)


def test_second_avis_arbre_sale_inchange_code_0(env, monkeypatch):
    (env["wt"] / "brouillon.txt").write_text("sale", encoding="utf-8")
    (env["wt"] / "README.md").write_text("modifié\n", encoding="utf-8")
    monkeypatch.setenv("FAUX_ACTIONS", "rapport")
    code, appel = lancer(env, role="lookup")
    assert (code, appel["incidents"], appel["arbre_sale"]) == (0, [], True)


def test_rapport_preexistant_non_reecrit_code_1(env, monkeypatch):
    rapport = env["sortie"] / "rapport.md"
    rapport.parent.mkdir(parents=True)
    rapport.write_text("# Rapport d'un appel précédent\n", encoding="utf-8")
    os.utime(rapport, (time.time() - 3600, time.time() - 3600))
    monkeypatch.setenv("FAUX_ACTIONS", "commit")
    code, appel = lancer(env)
    assert (code, appel["incident"]) == (1, "rapport_vide")
    monkeypatch.setenv("FAUX_ACTIONS", "rapport")  # réécrit cette fois
    code, appel = lancer(env, role="lookup")
    assert (code, appel["incidents"]) == (0, [])


def test_lecture_seule_recopie_la_sortie_standard(env, monkeypatch):
    monkeypatch.setenv("FAUX_ACTIONS", "sortie")
    code, appel = lancer(env, role="second-avis")
    assert (code, appel["incidents"]) == (0, [])
    assert (env["sortie"] / "rapport.md").read_bytes() == b"constat\n"


def test_lecture_seule_stdout_vide_reste_rapport_vide(env, monkeypatch):
    monkeypatch.setenv("FAUX_ACTIONS", "")
    code, appel = lancer(env, role="second-avis")
    assert (code, appel["incidents"]) == (1, ["rapport_vide"])
    assert not (env["sortie"] / "rapport.md").exists()


def test_lecture_seule_remplace_un_rapport_preexistant_non_reecrit(env, monkeypatch):
    rapport = env["sortie"] / "rapport.md"
    rapport.parent.mkdir(parents=True)
    rapport.write_text("ancien\n", encoding="utf-8")
    os.utime(rapport, (time.time() - 3600, time.time() - 3600))
    monkeypatch.setenv("FAUX_ACTIONS", "sortie")
    code, appel = lancer(env, role="lookup")
    assert (code, appel["incidents"]) == (0, [])
    assert rapport.read_bytes() == b"constat\n"


def test_lecture_seule_rc_non_nul_pas_de_recopie(env, monkeypatch):
    monkeypatch.setenv("FAUX_ACTIONS", "sortie")
    monkeypatch.setenv("FAUX_RC", "7")
    code, appel = lancer(env, role="second-avis")
    assert (code, appel["incidents"]) == (5, ["rc_harnais", "rapport_vide"])
    assert not (env["sortie"] / "rapport.md").exists()


def test_dev_story_ne_recopie_pas_la_sortie_standard(env, monkeypatch):
    monkeypatch.setenv("FAUX_ACTIONS", "sortie,commit")
    code, appel = lancer(env)
    assert (code, appel["incidents"]) == (1, ["rapport_vide"])
    assert not (env["sortie"] / "rapport.md").exists()


def test_lecture_seule_garde_le_rapport_du_harnais(env, monkeypatch):
    monkeypatch.setenv("FAUX_ACTIONS", "rapport,sortie")
    code, appel = lancer(env, role="second-avis")
    assert (code, appel["incidents"]) == (0, [])
    assert (env["sortie"] / "rapport.md").read_text(encoding="utf-8") == "# Rapport\nok\n"


def test_lecture_seule_delai_pas_de_recopie(env, monkeypatch):
    monkeypatch.setenv("FAUX_ACTIONS", "sortie,dort")
    code, appel = lancer(env, role="second-avis", **{"--time-limit": "2"})
    assert (code, appel["incidents"]) == (124, ["delai", "rapport_vide"])
    assert not (env["sortie"] / "rapport.md").exists()


def test_lecture_seule_recopie_sous_le_worktree_code_0(env, monkeypatch):
    rapport = env["wt"] / "_revue" / "rapport.md"
    monkeypatch.setenv("FAUX_ACTIONS", "sortie")
    code, appel = lancer(env, role="second-avis", rapport=rapport)
    assert (code, appel["incidents"]) == (0, [])
    assert rapport.read_bytes() == b"constat\n"


def test_second_avis_rapport_sous_le_worktree_code_0(env, monkeypatch):
    rapport = env["wt"] / "_revue" / "rapport.md"
    monkeypatch.setenv("FAUX_RAPPORT", str(rapport))
    monkeypatch.setenv("FAUX_ACTIONS", "rapport")
    code, appel = lancer(env, role="second-avis", rapport=rapport)
    assert code == 0 and appel["incidents"] == []
    assert (env["wt"] / "_revue" / "appel.json").exists()


# 5
def test_delai_tue_l_arbre_code_124(env, monkeypatch):
    temoin = env["tmp"] / "temoin.txt"
    monkeypatch.setenv("FAUX_TEMOIN", str(temoin))
    monkeypatch.setenv("FAUX_ACTIONS", "petit_enfant,dort")
    t0 = time.monotonic()
    code, appel = lancer(env, role="second-avis", **{"--time-limit": "2"})
    assert code == 124 and time.monotonic() - t0 < 30  # le faux harnais dort 60 s : il a bien été interrompu
    assert Path(str(temoin) + ".pid").exists()  # le petit-enfant a bien été lancé
    # Sur une machine chargée, il peut avoir été tué avant sa première écriture : le témoin reste
    # alors absent. Dans les deux cas, il ne doit plus changer.
    fige = temoin.read_text() if temoin.exists() else None
    time.sleep(3)
    assert (temoin.read_text() if temoin.exists() else None) == fige, "le petit-enfant survit au délai"
    assert appel["code_harnais"] is None and appel["incident"] == "delai"


# 6
def test_delai_et_rapport_vide_incidents(env, monkeypatch):
    monkeypatch.setenv("FAUX_ACTIONS", "dort")
    code, appel = lancer(env, **{"--time-limit": "2"})
    assert code == 124 and appel["incident"] == "delai"
    assert appel["incidents"] == ["delai", "rapport_vide", "commits_absents"]


def test_rc_non_nul_avec_rapport_code_5(env, monkeypatch):
    monkeypatch.setenv("FAUX_ACTIONS", "rapport,commit")
    monkeypatch.setenv("FAUX_RC", "7")
    code, appel = lancer(env)
    assert (code, appel["incident"], appel["code_harnais"]) == (5, "rc_harnais", 7)


def test_vibe_sortie_3_apres_la_limite_est_un_delai(env, monkeypatch):
    monkeypatch.setenv("FAUX_ACTIONS", "rapport,commit")
    monkeypatch.setenv("FAUX_RC", "3")
    code, appel = lancer(env, harnais="vibe", extra=["--max-price", "0.5"], **{"--time-limit": "5"})
    assert (code, appel["incident"], appel["code_harnais"]) == (5, "rc_harnais", 3)  # avant la limite
    monkeypatch.setenv("FAUX_ATTENTE", "1.5")
    monkeypatch.setenv("FAUX_ACTIONS", "rapport")
    code, appel = lancer(env, harnais="vibe", extra=["--max-price", "0.5"], **{"--time-limit": "1"})
    assert (code, appel["incident"], appel["code_harnais"]) == (124, "delai", None)


# 7
@pytest.mark.parametrize("harnais", ["copilot"])
def test_harnais_sans_lancement_code_3(env, monkeypatch, harnais):
    monkeypatch.setenv("FAUX_ACTIONS", "rapport")
    code, appel = lancer(env, harnais=harnais)
    assert (code, appel["incident"], appel["code_harnais"]) == (3, "harnais_absent", None)
    assert not (env["tmp"] / "trace.json").exists() and appel["commande"] is None


def test_cli_absente_du_path_code_3(env, monkeypatch):
    import shutil

    dossier_git = str(Path(shutil.which("git")).parent)
    vide = env["tmp"] / "vide"
    vide.mkdir()
    monkeypatch.setenv("PATH", os.pathsep.join([str(vide), dossier_git]))
    if shutil.which("claude"):
        pytest.skip("claude installé à côté de git")
    code, appel = lancer(env)
    assert (code, appel["incident"]) == (3, "harnais_absent")
    assert not (env["tmp"] / "trace.json").exists()


# 8
def test_base_inconnue_code_64(env, monkeypatch):
    monkeypatch.setenv("FAUX_ACTIONS", "rapport,commit")
    code, appel = lancer(env, **{"--base": "f" * 40})
    assert (code, appel["incident"], appel["base"]) == (64, "usage", None)
    assert not (env["tmp"] / "trace.json").exists()


@pytest.mark.parametrize("surcharge", [{"--story": "9.9"}, {"--story": "4.1;rm"}, {"--role": "inconnu"},
                                       {"--time-limit": "abc"}])
def test_arguments_invalides_code_64(env, surcharge):
    code, appel = lancer(env, **surcharge)
    assert code == 64 and appel["incident"] == "usage"
    assert not (env["tmp"] / "trace.json").exists()


def test_worktree_qui_n_est_pas_un_depot_code_64(env):
    pas_depot = env["tmp"] / "pas-depot-4.1"
    pas_depot.mkdir()
    code, appel = lancer(env, **{"--worktree": str(pas_depot)})
    assert (code, appel["incident"]) == (64, "usage")


def test_vibe_sans_max_price_code_64(env):
    code, appel = lancer(env, harnais="vibe")
    assert (code, appel["incident"]) == (64, "usage")


# 9
def test_commande_claude(env, monkeypatch):
    monkeypatch.setenv("FAUX_ACTIONS", "rapport,commit")
    monkeypatch.setenv("FAUX_STDIN", "1")
    code, appel = lancer(env, role="reviewer", extra=["--max-price", "2", "--modele", "claude-opus-5-5",
                                                       "--effort", "high"])
    assert code == 0
    argv = trace(env)["argv"]
    assert argv[0] == "-p" and "--bare" not in argv and "--dangerously-skip-permissions" not in argv
    assert argv[argv.index("--permission-mode") + 1] == "acceptEdits"
    assert argv[argv.index("--session-id") + 1] == appel["sessions"][0]["id"]
    assert argv[argv.index("--agent") + 1] == "agent-cost-kit:reviewer"
    assert argv[argv.index("--allowedTools") + 1] == "Read,Grep,Glob,Bash,Edit,Write"
    assert argv[argv.index("--disallowedTools") + 1] == "Bash(git push:*),Bash(git merge:*),Bash(gh pr merge:*)"
    assert argv[argv.index("--model") + 1] == "claude-opus-5-5"
    assert argv[argv.index("--effort") + 1] == "high"
    assert argv[argv.index("--max-budget-usd") + 1] == "2.0"
    assert trace(env)["stdin_debut"].startswith("CONSIGNE-UNIQUE")
    assert not any("CONSIGNE-UNIQUE" in a or "consigne.md" in a for a in argv)
    assert appel["commande"][0] == "claude" and appel["commande"][1:] == argv
    assert (appel["modele"], appel["effort"]) == ("claude-opus-5-5", "high")


def test_commande_claude_lecture_et_orchestrateur(env, monkeypatch):
    monkeypatch.setenv("FAUX_ACTIONS", "rapport")
    lancer(env, role="lookup")
    argv = trace(env)["argv"]
    assert argv[argv.index("--allowedTools") + 1] == "Read,Grep,Glob,Bash"
    assert argv[argv.index("--agent") + 1] == "agent-cost-kit:lookup"
    code, appel = lancer(env, role="orchestrateur")
    assert "--agent" not in trace(env)["argv"]
    assert (appel["modele"], appel["effort"]) == (None, None)


def test_commande_vibe(env, monkeypatch):
    vh = env["tmp"] / "vibe-home"
    (vh / "agents").mkdir(parents=True)
    (vh / "config.toml").write_text('active_model = "principal"\n\n[[models]]\nname = "m"\nprovider = "mistral"\n'
                                    'alias = "cost-kit-dev"\nthinking = "high"\n', encoding="utf-8")
    (vh / "agents" / "dev-story.toml").write_text(
        'agent_type = "subagent"\nactive_model = "cost-kit-dev"\nenabled_tools = ["read_file", "bash"]\n'
        "instructions = '''\nINSTRUCTIONS-ROLE\n'''\n", encoding="utf-8")
    monkeypatch.setenv("FAUX_ACTIONS", "rapport,commit")
    racine = lr.racine_vibe()
    monkeypatch.setenv("FAUX_RACINE_SESSION", str(racine))
    code, appel = lancer(env, harnais="vibe", extra=["--max-price", "0.5"])
    assert code == 0
    argv = trace(env)["argv"]
    assert "--agent" not in argv and "--bare" not in argv
    for option in ("-p", "--trust", "--auto-approve"):
        assert option in argv
    assert argv[argv.index("--max-price") + 1] == "0.5"
    assert argv[argv.index("--time-limit") + 1] == "60"
    assert argv[argv.index("--prompt-file") + 1] == str(env["consigne"].resolve())
    assert argv[argv.index("--model") + 1] == "cost-kit-dev"
    assert "--thinking" not in argv
    outils = [argv[i + 1] for i, x in enumerate(argv) if x == "--enabled-tools"]
    assert outils == ["read_file", "bash"]
    instr = Path(argv[argv.index("--system-prompt-file") + 1])
    assert instr.read_text(encoding="utf-8") == "INSTRUCTIONS-ROLE\n" and instr.parent == env["sortie"].resolve()
    sid = argv[argv.index("--session-id") + 1]
    assert appel["sessions"] == [{"id": sid, "chemin": str(racine / sid)}]
    assert (appel["modele"], appel["effort"]) == ("cost-kit-dev", "high")


@pytest.mark.parametrize("toml", ['agent_type = "subagent"\nenabled_tools = ["bash"]\n',  # sans active_model
                                  'active_model = "x\n[[[',  # TOML invalide
                                  b"active_model = \"\xff\xfe\"\n",  # pas de l'UTF-8
                                  'active_model = "m"\ninstructions = 3\n',  # mal typé (tomllib seulement)
                                  'active_model = "m"\nenabled_tools = "bash"\n'])
def test_vibe_toml_de_role_invalide_code_64(env, monkeypatch, toml):
    if lr.tomllib is None and isinstance(toml, str) and toml.startswith("active_model = \"m\""):
        pytest.skip("types vérifiés seulement avec tomllib (Python 3.11+)")
    agents = env["tmp"] / "vibe-home" / "agents"
    agents.mkdir(parents=True)
    chemin = agents / "dev-story.toml"
    if isinstance(toml, bytes):
        chemin.write_bytes(toml)
    else:
        chemin.write_text(toml, encoding="utf-8")
    monkeypatch.setenv("FAUX_ACTIONS", "rapport,commit")
    code, appel = lancer(env, harnais="vibe", extra=["--max-price", "0.5"])
    assert (code, appel["incident"], appel["code_harnais"]) == (64, "usage", None)
    assert not (env["tmp"] / "trace.json").exists()


def test_vibe_orchestrateur_sans_model(env, monkeypatch):
    monkeypatch.setenv("FAUX_ACTIONS", "rapport,commit")
    code, _ = lancer(env, harnais="vibe", role="orchestrateur", extra=["--max-price", "1"])
    argv = trace(env)["argv"]
    assert code == 0 and "--model" not in argv and "--system-prompt-file" not in argv


def test_sessions_supplementaires_par_balayage(env, monkeypatch):
    racine = lr.racine_claude(env["wt"])
    racine.mkdir(parents=True)
    ancienne = racine / "ancienne.jsonl"
    ancienne.write_text("{}", encoding="utf-8")
    os.utime(ancienne, (time.time() - 3600, time.time() - 3600))
    monkeypatch.setenv("FAUX_ACTIONS", "rapport,commit")
    monkeypatch.setenv("FAUX_RACINE_SESSION", str(racine))
    sid_fixe = "11111111-1111-4111-8111-111111111111"
    monkeypatch.setenv("FAUX_SESSION_EN_PLUS", sid_fixe)
    code, appel = lancer(env)
    ids = [s["id"] for s in appel["sessions"]]
    assert code == 0 and ids[1:] == [sid_fixe] and "ancienne" not in ids


def test_session_d_un_appel_precedent_tout_juste_fini_non_listee(env, monkeypatch):
    """Passes enchaînées : la transcription de la passe précédente a moins d'une seconde au lancement (ici datée
    dans le futur, pour ne pas dépendre de la vitesse du poste). Intacte, elle n'est pas à cet appel."""
    racine = lr.racine_claude(env["wt"])
    (racine / "avec-agents" / "subagents").mkdir(parents=True)
    (racine / "avec-agents" / "subagents" / "agent-a.jsonl").write_text("{}\n", encoding="utf-8")
    (racine / "precedente.jsonl").write_text("{}\n", encoding="utf-8")
    (racine / "reprise.jsonl").write_text("{}\n", encoding="utf-8")
    bientot = time.time() + 30
    for nom in ("precedente.jsonl", "reprise.jsonl", "avec-agents"):
        os.utime(racine / nom, (bientot, bientot))
    monkeypatch.setenv("FAUX_ACTIONS", "rapport,commit")
    monkeypatch.setenv("FAUX_RACINE_SESSION", str(racine))
    monkeypatch.setenv("FAUX_SESSION_EN_PLUS", "reprise")  # réécrite pendant l'appel : elle reste listée
    code, appel = lancer(env)
    assert code == 0
    assert [s["id"] for s in appel["sessions"]][1:] == ["reprise"]


def session_vibe(ident, cwd=None, meta=None, **liens):
    """Dossier de session Vibe ; `meta` : contenu brut de meta.json à la place du JSON construit."""
    dossier = lr.racine_vibe() / ident
    dossier.mkdir(parents=True)
    if meta is None and cwd is not None:
        meta = json.dumps({"session_id": ident, "environment": {"working_directory": str(cwd)}, **liens})
    if meta is not None:
        (dossier / "meta.json").write_text(meta, encoding="utf-8")
    return dossier


def ids_vibe(wt, sid):
    return [s["id"] for s in lr.sessions("vibe", wt, sid, time.time() - 5)]


def test_sessions_vibe_anterieure_intacte_ecartee_reprise_listee(env):
    assert lr.empreinte_entrees("vibe", env["wt"]) == {}  # racine absente au premier appel
    session_vibe("precedente", env["wt"])
    reprise = session_vibe("reprise", env["wt"])
    avant = lr.empreinte_entrees("vibe", env["wt"])
    session_vibe("nouvelle", env["wt"])
    (reprise / "messages.jsonl").write_text("{}\n", encoding="utf-8")
    bientot = time.time() + 30  # date avancée : ne dépend pas de la résolution de l'horloge du disque
    os.utime(reprise, (bientot, bientot))
    liste = lr.sessions("vibe", env["wt"], "sid", time.time() - 5, avant)
    assert [s["id"] for s in liste] == ["sid", "nouvelle", "reprise"]


@pytest.mark.parametrize("harnais", ["claude", "vibe"])
def test_empreinte_entree_disparue_pendant_le_releve(env, monkeypatch, harnais):
    """La racine de Vibe est commune à tous les projets : une session supprimée ailleurs n'arrête pas le relevé."""
    racine = lr.racine_claude(env["wt"]) if harnais == "claude" else lr.racine_vibe()
    racine.mkdir(parents=True)
    (racine / "restante").mkdir()
    monkeypatch.setattr(Path, "iterdir", lambda self: iter([self / "disparue", self / "restante"]))
    assert list(lr.empreinte_entrees(harnais, env["wt"])) == ["restante"]


def test_sessions_vibe_paralleles_chacune_dans_son_worktree(env):
    wt_a, wt_b = env["tmp"] / "wt-a", env["tmp"] / "wt-b"
    session_vibe("a", wt_a)
    session_vibe("b", wt_b)
    assert ids_vibe(wt_a, "a") == ["a"]
    assert ids_vibe(wt_b, "b") == ["b"]


def test_sessions_vibe_autre_session_du_meme_worktree(env):
    dossier = session_vibe("autre", str(env["wt"]) + os.sep)
    liste = lr.sessions("vibe", env["wt"], "sid", time.time() - 5)
    assert liste == [{"id": "sid", "chemin": None}, {"id": "autre", "chemin": str(dossier)}]


@pytest.mark.skipif(os.name != "nt", reason="casse et séparateurs indifférents sous Windows seulement")
def test_sessions_vibe_worktree_casse_et_separateurs(env):
    session_vibe("autre", str(env["wt"]).upper().replace("\\", "/"))
    assert ids_vibe(env["wt"], "sid") == ["sid", "autre"]


@pytest.mark.parametrize("lien", ["parent_session_id", "spawned_by_session_id", "started_by_session_id"])
def test_sessions_vibe_descendance_quel_que_soit_l_ordre(env, lien):
    ailleurs = env["tmp"] / "ailleurs"
    session_vibe("a-petite-fille", ailleurs, **{lien: "b-fille"})  # lue avant sa mère
    session_vibe("b-fille", ailleurs, **{lien: "sid"})
    session_vibe("c-etrangere", ailleurs, **{lien: "inconnue"})
    assert ids_vibe(env["wt"], "sid") == ["sid", "a-petite-fille", "b-fille"]


@pytest.mark.parametrize("meta", [None, "{pas du json", "[]", '{"environment": "x"}',
                                  '{"environment": {"working_directory": 3}, "parent_session_id": ["sid"]}',
                                  '{"environment": {"working_directory": ""}}'])
def test_sessions_vibe_meta_absent_ou_invalide_exclue(env, monkeypatch, meta):
    monkeypatch.chdir(env["wt"])  # un chemin vide ne doit pas désigner le répertoire courant
    session_vibe("autre", meta=meta)
    assert ids_vibe(env["wt"], "sid") == ["sid"]


def resume_vibe(dossier, identity=None, session=None, brut=None):
    """listing-summary.json d'une session Vibe ; `brut` : contenu à la place du JSON construit."""
    dossier.mkdir(parents=True, exist_ok=True)
    texte = brut if brut is not None else json.dumps(
        {"summary_version": 1, "entry": {"identity": identity or {}, "session": session or {}}})
    (dossier / "listing-summary.json").write_text(texte, encoding="utf-8")


@pytest.mark.parametrize("champs", [{"identity": {"parent_session_id": "sid"}},
                                    {"session": {"parentSessionId": "sid"}}])
def test_sessions_vibe_fille_sans_meta_reliee_par_listing_summary(env, champs):
    resume_vibe(lr.racine_vibe() / "b-fille", **champs)
    resume_vibe(lr.racine_vibe() / "a-petite-fille", identity={"parent_session_id": "b-fille"})
    resume_vibe(lr.racine_vibe() / "c-etrangere", identity={"parent_session_id": "inconnue"})
    assert ids_vibe(env["wt"], "sid") == ["sid", "a-petite-fille", "b-fille"]


@pytest.mark.parametrize("brut", ["{pas du json", "[]", '{"entry": "x"}', '{"entry": {"identity": 1, "session": []}}',
                                  '{"entry": {"identity": {"parent_session_id": ["sid"]}}}'])
def test_sessions_vibe_listing_summary_invalide_sans_exception(env, brut):
    resume_vibe(lr.racine_vibe() / "autre", brut=brut)
    session_vibe("du-worktree", env["wt"])
    resume_vibe(lr.racine_vibe() / "du-worktree", brut=brut)
    assert ids_vibe(env["wt"], "sid") == ["sid", "du-worktree"]


def test_sessions_vibe_sous_dossier_retenu_voisin_de_meme_prefixe_exclu(env):
    session_vibe("dedans", env["wt"] / "src" / "pkg")
    session_vibe("voisin", env["wt"].parent / (env["wt"].name + "-2"))
    session_vibe("au-dessus", env["wt"].parent)
    assert ids_vibe(env["wt"], "sid") == ["sid", "dedans"]


def test_sessions_vibe_worktree_imbrique_exclu_sauf_descendance(env):
    """Appel sur le dépôt principal, stories en parallèle dans ses propres .claude/worktrees."""
    imbrique = env["wt"] / ".claude" / "worktrees" / "x"
    git(["worktree", "add", "-q", "-b", "story-x", str(imbrique)], env["wt"])
    (imbrique / "src").mkdir()
    session_vibe("fille", imbrique, parent_session_id="sid")
    session_vibe("parallele", imbrique)
    session_vibe("parallele-src", imbrique / "src")
    session_vibe("principal", env["wt"] / ".claude", checkout_root=str(env["wt"]))
    assert ids_vibe(env["wt"], "sid") == ["sid", "fille", "principal"]
    assert ids_vibe(imbrique, "parallele") == ["parallele", "fille", "parallele-src"]


def test_sessions_vibe_worktree_imbrique_supprime_pendant_l_appel(env):
    imbrique = env["wt"] / ".claude" / "worktrees" / "x"  # plus sur le disque : seul checkout_root le dit
    session_vibe("parallele", imbrique, checkout_root=str(imbrique))
    assert ids_vibe(env["wt"], "sid") == ["sid"]


def test_sessions_claude_sans_memory_ni_dossier_sans_transcription(env):
    racine = lr.racine_claude(env["wt"])
    for sous in ("memory", "vide/tool-results", "avec-agents/subagents"):
        (racine / sous).mkdir(parents=True)
    (racine / "memory" / "MEMORY.md").write_text("x", encoding="utf-8")
    (racine / "avec-agents" / "subagents" / "agent-1.jsonl").write_text("{}", encoding="utf-8")
    (racine / "autre.jsonl").write_text("{}", encoding="utf-8")
    liste = lr.sessions("claude", env["wt"], "sid", time.time() - 5)
    assert liste == [{"id": "sid", "chemin": None},
                     {"id": "autre", "chemin": str(racine / "autre.jsonl")},
                     {"id": "avec-agents", "chemin": str(racine / "avec-agents")}]


# 10
def test_consigne_100_ko_et_appel_sans_secret(env, monkeypatch, tmp_path):
    home = tmp_path / "home-faux"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("VALEUR_ENV_TEST", "valeur-env-unique-42")
    consigne = home / "consigne.md"
    consigne.write_text("CONSIGNE-UNIQUE " + "é" * 50_000 + "\n", encoding="utf-8")  # ~100 ko
    assert consigne.stat().st_size > 100_000
    monkeypatch.setenv("FAUX_ACTIONS", "rapport,commit")
    monkeypatch.setenv("FAUX_STDIN", "1")
    code, appel = lancer(env, **{"--consigne": str(consigne)})
    assert code == 0 and trace(env)["stdin_octets"] == consigne.stat().st_size
    texte = (env["sortie"] / "appel.json").read_text(encoding="utf-8")
    assert "CONSIGNE-UNIQUE" not in texte and "valeur-env-unique-42" not in texte
    assert str(home) not in texte and json.dumps(str(home))[1:-1] not in texte


def test_masquer_secrets_et_home(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    args = ["--api-key", "abc", "--token=xyz", "--prompt-file", str(tmp_path / "c.md"), "--model", "m"]
    sortie = lr.masquer(args)
    assert sortie[:3] == ["--api-key", "***", "--token=***"]
    assert sortie[4] == "~" + os.sep + "c.md"
    assert sortie[5:] == ["--model", "m"]


def test_lecture_toml_sans_tomllib_egale_tomllib():
    tomllib = pytest.importorskip("tomllib")
    texte = (SCRIPTS.parent / "vibe-agents" / "dev-story.toml").read_text(encoding="utf-8")
    attendu = tomllib.loads(texte)
    orig = lr.tomllib
    try:
        lr.tomllib = None
        repli = lr.lire_toml(texte)
        config = lr.lire_toml('active_model = "a"\n[[models]]\nalias = "x"\nthinking = "low"\n[autre]\nk = "v"\n')
    finally:
        lr.tomllib = orig
    for cle in ("active_model", "enabled_tools", "instructions"):
        assert repli[cle] == attendu[cle], cle
    assert config["active_model"] == "a" and config["models"] == [{"alias": "x", "thinking": "low"}]


# 11
def test_source_sans_commande_interdite():
    arbre = ast.parse((SCRIPTS / "lancer_role.py").read_text(encoding="utf-8"))
    permis = set()  # seules les constantes de refus citent ces mots
    REFUS = ("INTERDITS_CLAUDE", "ECRITURES_GIT", "REFUS_AGY_PUBLICATION")
    for noeud in ast.walk(arbre):
        if isinstance(noeud, ast.Assign) and any(getattr(c, "id", None) in REFUS for c in noeud.targets):
            permis |= {id(n) for n in ast.walk(noeud.value)}
    assert permis, "constante INTERDITS_CLAUDE absente"
    for noeud in ast.walk(arbre):
        if isinstance(noeud, ast.Constant) and isinstance(noeud.value, str) and id(noeud) not in permis:
            valeur = noeud.value.lower()
            for mot in ("--bare", "push", "merge", "dangerously"):
                assert mot not in valeur, f"{mot!r} dans {noeud.value[:60]!r} (ligne {noeud.lineno})"
        if isinstance(noeud, ast.keyword) and noeud.arg == "shell":
            pytest.fail(f"shell= ligne {noeud.value.lineno}")


def test_empreinte_par_blocs_sans_suivre_ni_bloquer(tmp_path):
    import hashlib
    gros = tmp_path / "gros.bin"
    gros.write_bytes(b"a" * (3 << 20) + b"fin")  # plus de deux blocs
    assert lr.empreinte(gros) == hashlib.sha256(gros.read_bytes()).hexdigest()
    assert lr.empreinte(tmp_path) is None  # dossier : pas de lecture
    assert lr.empreinte(tmp_path / "absent") is None
    if hasattr(os, "mkfifo"):
        os.mkfifo(tmp_path / "tube")
        assert lr.empreinte(tmp_path / "tube") is None  # pas d'ouverture bloquante
    lien = tmp_path / "lien"
    try:
        lien.symlink_to(gros)
    except OSError:
        return  # liens symboliques non permis (Windows sans mode développeur)
    assert lr.empreinte(lien) == hashlib.sha256(os.fsencode(os.readlink(lien))).hexdigest()
