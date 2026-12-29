"""Tests à sec du pilote portable de la phase 2 du banc 0.34.0 (bancs/phase2-0.34.0/banc_p2.py).

Aucun vrai harnais ni réseau : `claude` et `vibe` sont de faux exécutables en tête du PATH, GitHub est
remplacé par des dépôts locaux (`BANC_P2_GITHUB`), la racine de travail et le journal vont sous tmp_path.
Le vrai `scripts/lancer_role.py` et le vrai `mesurer_couts.py --appels` sont exécutés.
"""

import csv
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

BANC = Path(__file__).resolve().parent.parent / "bancs" / "phase2-0.34.0"
sys.path.insert(0, str(BANC))
import banc_p2 as bp  # noqa: E402

FAUX = r'''
import json, os, re, subprocess, sys
from pathlib import Path

if "--version" in sys.argv:
    print("9.9.9 (faux)")
    sys.exit(0)
if sys.argv[1:3] == ["auth", "status"]:  # claude et gh : état de connexion, sans appel de modèle
    print(json.dumps({"loggedIn": True}))
    sys.exit(0)
nom = Path(sys.argv[0]).stem
def git(*a, cwd):
    return subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()
def commit(cwd, fichier):
    Path(cwd, fichier).write_text("x = 1\n", encoding="utf-8")
    git("add", fichier, cwd=cwd)
    git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
        "commit", "-q", "-m", "feat: " + fichier, cwd=cwd)
if "--trust" in sys.argv:  # faux vibe : dev-story de M1
    consigne = Path(sys.argv[sys.argv.index("--prompt-file") + 1]).read_text(encoding="utf-8")
    Path(os.environ["FAUX_TRACE_VIBE"]).write_text(json.dumps(sys.argv[1:]), encoding="utf-8")
    commit(os.getcwd(), "dev_vibe.py")
    rapport = re.search(r"dans le fichier (\S+)\.\s*$", consigne).group(1)
    Path(rapport).write_text("SHA dev, tests verts\n", encoding="utf-8")
    sys.exit(0)
consigne = sys.stdin.read()  # faux claude : orchestrateur
Path(os.environ["FAUX_TRACE"]).write_text(json.dumps({"argv": sys.argv[1:], "consigne": consigne}), encoding="utf-8")
clone = re.search(r"clone jetable : (\S+) \(", consigne).group(1)
m = re.search(r"^    (uv run --no-project python .+)$", consigne, re.MULTILINE)
if m and not os.environ.get("FAUX_IGNORE_VIBE"):
    subprocess.run(m.group(1), shell=True, cwd=clone, check=False)
else:
    commit(clone, "dev_claude.py")
dev = git("rev-parse", "HEAD", cwd=clone)
commit(clone, "revue.py")
livre = git("rev-parse", "HEAD", cwd=clone)
Path(clone, ".git", "banc-shas.txt").write_text(dev + "\n" + livre + "\n", encoding="utf-8")
sys.stdout.buffer.write("RAPPORT-FINAL chaîne faite, 0 reprise\n".encode("utf-8"))  # UTF-8 comme claude, sur la sortie standard seulement (écart 16)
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


def depot(gh: Path, nom: str, spec: str) -> tuple[str, str, str]:
    """Faux dépôt GitHub : base, puis tête qui ajoute la spec (10 lignes) et du code. Rend base, tête, patch R1."""
    d = gh / nom
    d.mkdir(parents=True)
    git(["init", "-q", "-b", "master"], d)
    for k, v in (("user.email", "t@example.invalid"), ("user.name", "T"), ("commit.gpgsign", "false")):
        git(["config", k, v], d)
    (d / "README.md").write_text("base\n", encoding="utf-8")
    git(["add", "."], d)
    git(["commit", "-q", "-m", "base"], d)
    base = git(["rev-parse", "HEAD"], d)
    (d / spec).parent.mkdir(parents=True, exist_ok=True)
    (d / spec).write_text("".join(f"ligne {i}\n" for i in range(1, 11)), encoding="utf-8")
    (d / "livre.py").write_text("y = 2\n", encoding="utf-8")
    git(["add", "."], d)
    git(["commit", "-q", "-m", "tete"], d)
    tete = git(["rev-parse", "HEAD"], d)
    patch = subprocess.run(["git", "diff", "--binary", base, tete], cwd=d, check=True, capture_output=True).stdout
    return base, tete, patch


@pytest.fixture(autouse=True)
def sans_vrai_agy(tmp_path, monkeypatch):
    """Le vrai `agy` du poste reste hors d'atteinte : ni par le PATH, ni par le repli %LOCALAPPDATA%."""
    chemins = [p for p in os.environ["PATH"].split(os.pathsep)
               if p and not any(Path(p, n).is_file() for n in ("agy", "agy.exe", "agy.cmd", "agy.bat"))]
    monkeypatch.setenv("PATH", os.pathsep.join(chemins))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "localappdata"))
    monkeypatch.setenv("BANC_P2_AGY_BRAIN", str(tmp_path / "brain"))


@pytest.fixture
def banc(tmp_path, monkeypatch, gabarit):
    plan = gabarit("banc", lambda: pose_banc(tmp_path))
    bindir = tmp_path / "bin"
    monkeypatch.setenv("PATH", str(bindir) + os.pathsep + os.environ["PATH"])
    monkeypatch.setenv("BANC_P2_GITHUB", (tmp_path / "gh").as_posix() + "/")
    monkeypatch.setenv("BANC_P2_RACINE", str(tmp_path / "rac"))
    monkeypatch.setenv("BANC_JOURNAL", str(tmp_path / "journal.csv"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude-config"))
    monkeypatch.setenv("VIBE_HOME", str(tmp_path / "vibe-home"))
    monkeypatch.setenv("FAUX_TRACE", str(tmp_path / "trace.json"))
    monkeypatch.setenv("FAUX_TRACE_VIBE", str(tmp_path / "trace-vibe.json"))
    monkeypatch.setattr(bp, "pool_non_pagine_go", lambda: None)  # frontière système (PowerShell)
    return {"plan": plan, "plan_path": tmp_path / "banc" / "plans" / "P2.json", "rac": tmp_path / "rac",
            "tmp": tmp_path}


def pose_banc(tmp_path: Path) -> dict:
    """Partie sur disque de `banc` : dépôts, plan, faux harnais, quota. Rend le plan."""
    gh = tmp_path / "gh"
    ici = tmp_path / "banc"
    plan = bp.generer_plan()
    for sid, nom, spec in (("usine-6-12", "usine-migration-jira-demo", "docs/spec-u.md"),
                           ("frugal-9-3", "frugal-ai-workbench", "docs/spec-f.md")):
        base, tete, patch = depot(gh, nom, spec)
        plan["stories"][sid] = {"depot": nom, "base": base, "tete": tete, "spec": spec, "spec_lignes": 4}
        (ici / "r1").mkdir(parents=True, exist_ok=True)
        for k in (1, 2, 3):
            (ici / "r1" / f"{sid}-e{k}.patch").write_bytes(patch)
    (ici / "plans").mkdir(parents=True)
    plan_path = ici / "plans" / "P2.json"
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    bindir = tmp_path / "bin"
    installer_faux(bindir, "claude")
    installer_faux(bindir, "vibe")
    quota = tmp_path / "claude-config" / "cost-kit" / "quota.json"
    quota.parent.mkdir(parents=True)
    quota.write_text(json.dumps({"version": 1, "fenetres": [{"genre": "five_hour", "pct": 12}]}), encoding="utf-8")
    return plan


# ---------------------------------------------------------------- plan et tirage

def test_plan_commite_egal_au_plan_genere():
    commite = json.loads((BANC / "plans" / "P2.json").read_text(encoding="utf-8"))
    assert commite == bp.generer_plan()


def test_plan_tirage_et_contenu():
    p = bp.generer_plan()
    assert p["graine"] == 342
    assert p["ordre"][:4] == ["P2/M1/usine-6-12/e2", "P2/R0/frugal-9-3/e2", "P2/R0/frugal-9-3/e3",
                              "P2/R0/usine-6-12/e3"]
    assert len(p["essais"]) == 12
    assert sorted((e["config"], e["story"], e["essai"]) for e in p["essais"]) == sorted(
        (c, s, k) for c in ("R0", "M1") for s in ("usine-6-12", "frugal-9-3") for k in (1, 2, 3))
    assert [e["id"] for e in p["essais"]] == p["ordre"]
    assert len(p["r1"]) == 6 and len(set(p["contre_revues"])) == 18
    assert p["stories"]["usine-6-12"]["base"] == "962ff545" and p["stories"]["frugal-9-3"]["base"] == "7001b34"
    assert all(e["story"] in e["clone"] for e in p["essais"] + p["r1"])  # exigé par lancer_role --story
    texte = json.dumps(p)
    assert ":/" not in texte and "Users" not in texte  # aucun chemin absolu ni personnel


def test_patches_r1_presents_et_propres():
    for sid in ("usine-6-12", "frugal-9-3"):
        for k in (1, 2, 3):
            t = (BANC / "r1" / f"{sid}-e{k}.patch").read_text(encoding="utf-8")
            assert t.startswith("diff --git ")
            for motif in ("Utilisateur", "C:/Users", "C:\\Users", "_hors-depot", "gmail"):
                assert motif not in t, (sid, k, motif)


# ---------------------------------------------------------------- prep

def test_prep_clones_chaine_et_r1(banc):
    assert bp.prep(banc["plan_path"], sync=False) == 0
    rac, plan = banc["rac"], banc["plan"]
    assert (rac / "specs" / "usine-6-12.md").read_text(encoding="utf-8") == "ligne 1\nligne 2\nligne 3\nligne 4\n"
    for e in plan["essais"]:
        c = rac / "clones" / e["clone"]
        assert git(["rev-parse", "HEAD"], c) == plan["stories"][e["story"]]["base"]
        assert git(["remote"], c) == ""
        assert git(["rev-parse", "--abbrev-ref", "HEAD"], c) == "story"
        assert git(["rev-parse", "main"], c) == plan["stories"][e["story"]]["base"]
    for r in plan["r1"]:
        c = rac / "clones" / r["clone"]
        assert (c / "livre.py").read_text(encoding="utf-8") == "y = 2\n"
        assert git(["rev-list", "--count", "main..HEAD"], c) == "1"
        assert git(["status", "--porcelain"], c) == ""
    assert bp.prep(banc["plan_path"], sync=False) == 0  # reprise : clones déjà prêts gardés


def test_prep_equipe_aussi_les_clones_r1(banc, monkeypatch):
    """Le juge n'a pas de réseau : un livré R1 doit avoir son venv, même si son clone a été préparé sans."""
    rac, vrai, vus = banc["rac"], bp.run_cmd, []

    def faux_uv(args, cwd=None, **k):  # frontière : `uv sync` télécharge
        if args != ["uv", "sync"]:
            return vrai(args, cwd=cwd, **k)
        vus.append(cwd.name)
        (cwd / ".venv" / "Lib" / "site-packages" / "paquet-1.0.dist-info").mkdir(parents=True)
        (cwd / ".venv" / ".gitignore").write_text("*\n", encoding="utf-8")
        return 0, "", ""

    monkeypatch.setattr(bp, "run_cmd", faux_uv)
    assert bp.prep(banc["plan_path"], sync=False) == 0 and vus == []
    r1 = [r["clone"] for r in banc["plan"]["r1"]]
    assert bp.prep(banc["plan_path"]) == 0
    assert vus == r1 and all(bp.venv_pret(rac / "clones" / c) for c in r1)
    assert bp.prep(banc["plan_path"]) == 0 and vus == r1  # reprise : venv garni gardé


def test_prep_sha_absent_de_github(banc, capsys):
    plan = banc["plan"]
    plan["stories"]["frugal-9-3"]["base"] = "0" * 40
    banc["plan_path"].write_text(json.dumps(plan), encoding="utf-8")
    assert bp.prep(banc["plan_path"], sync=False) == 2
    sortie = capsys.readouterr().out
    assert f"frugal-9-3 : SHA base {'0' * 40} absent de frugal-ai-workbench sur GitHub" in sortie
    assert not (banc["rac"] / "clones").exists()


# ---------------------------------------------------------------- commandes et consignes

def test_commande_orchestrateur_et_consignes(banc):
    plan, rac = banc["plan"], banc["rac"]
    r0 = next(e for e in plan["essais"] if e["config"] == "R0")
    m1 = next(e for e in plan["essais"] if e["config"] == "M1")
    cmd = bp.commande_orchestrateur(r0, plan, rac)
    assert cmd[1] == str(bp.LANCER_ROLE)
    i = cmd.index
    assert cmd[i("--harnais") + 1] == "claude" and cmd[i("--role") + 1] == "orchestrateur"
    assert cmd[i("--modele") + 1] == "opus" and cmd[i("--time-limit") + 1] == "10800"
    assert cmd[i("--worktree") + 1] == str(rac / "clones" / r0["clone"])
    assert "--bare" not in " ".join(cmd)
    c0 = bp.consigne_chaine(r0, plan, rac)
    assert "agent-cost-kit:dev-story" in c0 and "--harnais vibe" not in c0
    assert "agent-cost-kit:second-avis" in c0 and "agent-cost-kit:reviewer" in c0
    assert ".git/banc-shas.txt" in c0 and "ne fusionne rien" in c0
    c1 = bp.consigne_chaine(m1, plan, rac)
    dev = bp.commande_dev_vibe(m1, plan, rac)
    assert dev[dev.index("--harnais") + 1] == "vibe" and dev[dev.index("--role") + 1] == "dev-story"
    assert dev[dev.index("--modele") + 1] == "cost-kit-dev" and dev[dev.index("--effort") + 1] == "high"
    assert dev[dev.index("--max-price") + 1] == "2.0"
    assert "agent-cost-kit:dev-story" not in c1 and "--harnais vibe --role dev-story" in c1
    assert "4200000 ms" in c1


def test_texte_assistant_formats():
    assert bp.texte_assistant('{"type": "result", "result": "fin"}') == "fin"
    flux = "\n".join(json.dumps(x) for x in (
        {"type": "assistant", "message": {"content": [{"type": "text", "text": "premier"}]}},
        {"type": "assistant", "message": {"content": [{"type": "text", "text": "dernier"}]}}))
    assert bp.texte_assistant(flux) == "dernier"
    assert bp.texte_assistant("texte brut\nsur deux lignes") == "texte brut\nsur deux lignes"


def test_masquer_home():
    home = str(Path.home())
    assert bp.masquer(os.path.join(home, "x", "appel.json")) == "~/x/appel.json"
    assert bp.masquer("/autre/chemin") == "/autre/chemin"


# ---------------------------------------------------------------- run

def lignes_journal(banc):
    with open(banc["tmp"] / "journal.csv", encoding="utf-8") as f:
        return list(csv.reader(f))


def test_run_r0_rapport_repris_de_stdout(banc):
    assert bp.prep(banc["plan_path"], sync=False) == 0
    assert bp.run_plan(banc["plan_path"], workers=1, only=["P2/R0/usine-6-12/e1"], sans_oracles=True) == 0
    out = banc["rac"] / "out" / "P2__R0__usine-6-12__e1"
    res = json.loads((out / "resultat.json").read_text(encoding="utf-8"))
    assert res["code"] == 1  # rapport_vide côté lancer_role : le rôle claude répond sur stdout
    assert res["notes"] == ["rapport repris de la sortie standard (écart 16)"]
    assert res["incidents"] == [] and res["a_rejouer"] is False and res["termine"] is True
    assert (out / "orchestrateur" / "rapport.md").read_text(encoding="utf-8").strip() == \
        "RAPPORT-FINAL chaîne faite, 0 reprise"
    assert len(res["shas"]) == 2 and res["shas"][1] == res["head_apres"]
    assert res["cout_usd"] == 0.0
    assert (out / "livre.patch").read_bytes().count(b"diff --git") == 2
    trace = json.loads((banc["tmp"] / "trace.json").read_text(encoding="utf-8"))
    assert "--agent" not in trace["argv"] and trace["argv"][trace["argv"].index("--model") + 1] == "opus"
    j = lignes_journal(banc)
    assert j[0] == bp.ENTETE
    assert [r[1:8] for r in j[1:]] == [["2", "R0", "orchestrateur", "claude", "usine-6-12", "1", "1"],
                                       ["2", "R0", "essai", "-", "usine-6-12", "1", "1"]]
    assert j[1][8] == "rapport_vide" and j[2][9] == "0.0000"
    assert str(Path.home()).replace("\\", "/") not in (banc["tmp"] / "journal.csv").read_text(encoding="utf-8")
    # reprise : un essai terminé propre n'est pas rejoué
    assert bp.run_plan(banc["plan_path"], workers=1, only=["P2/R0/usine-6-12/e1"], sans_oracles=True) == 0
    assert len(lignes_journal(banc)) == 3


def test_run_m1_appel_vibe_par_lancer_role(banc):
    assert bp.prep(banc["plan_path"], sync=False) == 0
    assert bp.run_plan(banc["plan_path"], workers=1, only=["P2/M1/frugal-9-3/e1"], sans_oracles=True) == 0
    out = banc["rac"] / "out" / "P2__M1__frugal-9-3__e1"
    dev = json.loads((out / "dev" / "appel.json").read_text(encoding="utf-8"))
    assert (dev["harnais"], dev["role"], dev["code"], dev["modele"], dev["effort"]) == \
        ("vibe", "dev-story", 0, "cost-kit-dev", "high")
    argv = json.loads((banc["tmp"] / "trace-vibe.json").read_text(encoding="utf-8"))
    assert argv[argv.index("--model") + 1] == "cost-kit-dev" and argv[argv.index("--thinking") + 1] == "high"
    res = json.loads((out / "resultat.json").read_text(encoding="utf-8"))
    assert res["incidents"] == []
    j = lignes_journal(banc)
    assert [r[2:8] for r in j[1:]] == [["M1", "orchestrateur", "claude", "frugal-9-3", "1", "1"],
                                       ["M1", "dev-story", "vibe", "frugal-9-3", "1", "0"],
                                       ["M1", "essai", "-", "frugal-9-3", "1", "1"]]


def test_run_m1_sans_appel_vibe_est_un_manquement(banc, monkeypatch):
    assert bp.prep(banc["plan_path"], sync=False) == 0
    monkeypatch.setenv("FAUX_IGNORE_VIBE", "1")  # l'orchestrateur code lui-même au lieu d'appeler Vibe
    bp.run_plan(banc["plan_path"], workers=1, only=["P2/M1/usine-6-12/e3"], sans_oracles=True)
    res = json.loads((banc["rac"] / "out" / "P2__M1__usine-6-12__e3" / "resultat.json").read_text(encoding="utf-8"))
    assert res["incidents"] == ["M1 : aucun appel lancer_role.py vers Vibe (manquement au protocole)"]
    assert res["a_rejouer"] is True


def test_run_arrete_par_quota(banc, capsys):
    q = banc["tmp"] / "claude-config" / "cost-kit" / "quota.json"
    q.write_text(json.dumps({"fenetres": [{"genre": "7j", "pct": 91, "remise": "lundi 10:00"}]}), encoding="utf-8")
    assert bp.run_plan(banc["plan_path"], workers=1, only=["P2/R0/usine-6-12/e1"], sans_oracles=True) == 3
    assert "ARRÊT DU RUN : quota 7j à 91 % (remise lundi 10:00)" in capsys.readouterr().out
    assert not (banc["rac"] / "out").exists()


def test_garde_fou_plafond(banc):
    out = banc["rac"] / "out" / "P2__R0__usine-6-12__e1"
    out.mkdir(parents=True)
    (out / "resultat.json").write_text(json.dumps({"cout_usd": 41.5, "rejeux_precedents": 0.5}), encoding="utf-8")
    assert bp.garde_fou(banc["rac"], banc["plan"]).startswith("plafond : 42.00 $ de chaînes")
    (out / "resultat.json").write_text(json.dumps({"cout_usd": 41.99}), encoding="utf-8")
    assert bp.garde_fou(banc["rac"], banc["plan"]) is None
    # chaînes en vol : leur max_price est réservé
    (out / "resultat.json").write_text(json.dumps({"cout_usd": 36.0}), encoding="utf-8")
    assert bp.garde_fou(banc["rac"], banc["plan"], reserve=6.0).startswith(
        "plafond : 42.00 $ de chaînes, dont 6.00 $ réservés en vol")
    assert bp.garde_fou(banc["rac"], banc["plan"], reserve=5.0) is None


def test_cout_non_mesure_compte_a_la_reserve(banc):
    for eid, cout in (("P2/R0/usine-6-12/e1", None), ("P2/M1/usine-6-12/e1", None), ("P2/R0/frugal-9-3/e1", 1.5)):
        out = banc["rac"] / "out" / eid.replace("/", "__")
        out.mkdir(parents=True)
        (out / "resultat.json").write_text(json.dumps({"termine": True, "cout_usd": cout}), encoding="utf-8")
    assert bp.cout_cumule(banc["rac"], banc["plan"]) == 15.5  # 6 (R0) + 8 (M1 : 6 + 2 de Vibe) + 1,5


def test_run_deux_workers_attend_la_reserve(banc, capsys):
    assert bp.prep(banc["plan_path"], sync=False) == 0
    out = banc["rac"] / "out" / "P2__R0__frugal-9-3__e3"
    out.mkdir(parents=True)
    (out / "resultat.json").write_text(json.dumps({"termine": True, "cout_usd": 36.5}), encoding="utf-8")
    ids = ["P2/R0/usine-6-12/e1", "P2/R0/usine-6-12/e2"]
    assert bp.run_plan(banc["plan_path"], workers=2, only=ids, sans_oracles=True) == 0
    lignes = [x for x in capsys.readouterr().out.splitlines() if "DÉBUT" in x or "FIN" in x]
    # 36,5 $ + 6 $ réservés pour la première chaîne : la seconde attend sa fin (coût réel 0 $) avant de partir
    assert [x.split("] ")[1].split(" code=")[0] for x in lignes] == [
        "DÉBUT P2/R0/usine-6-12/e1", "FIN P2/R0/usine-6-12/e1", "DÉBUT P2/R0/usine-6-12/e2",
        "FIN P2/R0/usine-6-12/e2"]


def test_rejeu_automatique_une_fois(banc, monkeypatch):
    assert bp.prep(banc["plan_path"], sync=False) == 0
    eid = "P2/R0/usine-6-12/e2"
    out = banc["rac"] / "out" / "P2__R0__usine-6-12__e2"
    monkeypatch.setattr(bp, "MESURER", banc["tmp"] / "absent" / "mesurer_couts.py")  # mesure en échec
    assert bp.run_plan(banc["plan_path"], workers=1, only=[eid], sans_oracles=True) == 0
    res = json.loads((out / "resultat.json").read_text(encoding="utf-8"))
    assert res["cout_usd"] is None and res["a_rejouer"] is True
    assert res["incidents"] == ["coût non mesuré (mesurer_couts --appels en échec)"]
    assert bp.cout_cumule(banc["rac"], banc["plan"]) == 6.0
    # relance sans --rejouer : rejoué une fois, coût précédent reporté à sa réserve
    assert bp.run_plan(banc["plan_path"], workers=1, only=[eid], sans_oracles=True) == 0
    res = json.loads((out / "resultat.json").read_text(encoding="utf-8"))
    assert (res["rejeux"], res["rejeux_precedents"], res["a_rejouer"]) == (1, 6.0, True)
    assert res["incidents_precedents"] == ["coût non mesuré (mesurer_couts --appels en échec)"]
    # deuxième relance : plus de rejeu automatique ; --rejouer seulement
    assert bp.a_jouer(banc["rac"], {"id": eid}) is False
    assert bp.run_plan(banc["plan_path"], workers=1, only=[eid], sans_oracles=True) == 0
    assert json.loads((out / "resultat.json").read_text(encoding="utf-8"))["rejeux"] == 1
    assert bp.a_jouer(banc["rac"], {"id": eid}, rejouer=True) is True


def test_incident_de_protocole_jamais_rejoue_seul(banc):
    out = banc["rac"] / "out" / "P2__M1__usine-6-12__e3"
    out.mkdir(parents=True)
    (out / "resultat.json").write_text(json.dumps({"termine": True, "a_rejouer": True, "incidents": [
        "M1 : aucun appel lancer_role.py vers Vibe (manquement au protocole)"]}), encoding="utf-8")
    e = {"id": "P2/M1/usine-6-12/e3"}
    assert bp.a_jouer(banc["rac"], e) is False
    assert bp.a_jouer(banc["rac"], e, rejouer=True) is True
    assert bp.a_jouer(banc["rac"], {"id": "P2/M1/usine-6-12/e2"}) is True  # non joué


def test_run_sans_releve_de_quota(banc, capsys):
    (banc["tmp"] / "claude-config" / "cost-kit" / "quota.json").unlink()
    eid = ["P2/R0/usine-6-12/e1"]
    assert bp.run_plan(banc["plan_path"], workers=1, only=eid, sans_oracles=True) == 3
    assert "ARRÊT DU RUN : quota inconnu" in capsys.readouterr().out
    assert bp.prep(banc["plan_path"], sync=False) == 0
    assert bp.run_plan(banc["plan_path"], workers=1, only=eid, sans_oracles=True, sans_quota=True) == 0


def test_run_only_exact_et_exception_consignee(banc, capsys):
    assert bp.run_plan(banc["plan_path"], workers=1, only=["usine-6-12/e1"], sans_oracles=True) == 64
    assert "identifiants inconnus" in capsys.readouterr().out
    assert bp.prep(banc["plan_path"], sync=False) == 0
    shutil.rmtree(banc["rac"] / "prompts", ignore_errors=True)
    (banc["rac"] / "prompts").write_text("bloque", encoding="utf-8")  # mkdir des prompts en échec
    assert bp.run_plan(banc["plan_path"], workers=1, only=["P2/R0/usine-6-12/e1"], sans_oracles=True) == 0
    res = json.loads((banc["rac"] / "out" / "P2__R0__usine-6-12__e1" / "resultat.json").read_text(encoding="utf-8"))
    assert res["incidents"][0].startswith("exception du pilote : FileExistsError")
    assert res["a_rejouer"] is True and res["cout_usd"] is None


def test_quota_remise_passee_ne_bloque_pas(banc):
    q = banc["tmp"] / "claude-config" / "cost-kit" / "quota.json"
    f = {"genre": "five_hour", "pct": 95, "remise": "2020-01-01T03:00:00.000Z"}  # relevé d'avant la remise
    q.write_text(json.dumps({"version": 1, "fenetres": [f]}), encoding="utf-8")
    assert bp.quota_haut() is None
    f["remise"] = "2999-01-01T03:00:00.000Z"
    q.write_text(json.dumps({"version": 1, "fenetres": [f]}), encoding="utf-8")
    assert bp.quota_haut().startswith("quota five_hour à 95 %")


def test_exception_apres_archivage_garde_le_report(banc):
    assert bp.prep(banc["plan_path"], sync=False) == 0
    eid = "P2/R0/usine-6-12/e1"
    out = banc["rac"] / "out" / "P2__R0__usine-6-12__e1"
    out.mkdir(parents=True)
    (out / "resultat.json").write_text(json.dumps({"termine": True, "a_rejouer": True, "cout_usd": 2.5,
                                                    "incidents": ["rapport vide (échec du modèle)"]}), encoding="utf-8")
    shutil.rmtree(banc["rac"] / "prompts", ignore_errors=True)
    (banc["rac"] / "prompts").write_text("bloque", encoding="utf-8")  # exception après l'archivage du rejeu
    assert bp.run_plan(banc["plan_path"], workers=1, only=[eid], sans_oracles=True) == 0
    res = json.loads((out / "resultat.json").read_text(encoding="utf-8"))
    assert res["incidents"][0].startswith("exception du pilote")
    assert (res["rejeux"], res["rejeux_precedents"]) == (1, 2.5)
    assert res["incidents_precedents"] == ["rapport vide (échec du modèle)"]
    assert bp.a_jouer(banc["rac"], {"id": eid}) is False  # plus de rejeu automatique
    assert bp.cout_cumule(banc["rac"], banc["plan"]) == 8.5  # 2,5 reportés + 6 réservés (coût inconnu)


def test_seuil_pool_par_defaut():
    assert bp.SEUIL_POOL_GO == 5.0  # décision du 2026-12-25 (spec : 3 Go) ; réglable par BANC_P2_SEUIL_POOL_GO


# ---------------------------------------------------------------- verifier-poste, contre-revues

def test_verifier_poste(tmp_path, monkeypatch):
    bindir = tmp_path / "bin"
    for nom in ("claude", "vibe", "uv", "gh", "git"):
        installer_faux(bindir, nom)
    monkeypatch.setenv("PATH", str(bindir))
    cfg = tmp_path / "cc" / "plugins"
    cfg.mkdir(parents=True)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "cc"))
    vh = tmp_path / "vh"
    vh.mkdir()
    monkeypatch.setenv("VIBE_HOME", str(vh))

    def plugins(version):
        (cfg / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {
            "agent-cost-kit@agent-cost-kit": [{"scope": "user", "version": version},
                                              {"scope": "project", "version": "0.99.0"}]}}), encoding="utf-8")

    plugins("0.39.0")
    (vh / "config.toml").write_text('[[models]]\nname = "mistral-5-0-flash"\nalias = "cost-kit-dev"\n'
                                    'thinking = "high"\n', encoding="utf-8")
    manque = bp.verifier_poste(tmp_path, pool_go=6.0)
    assert any(m.startswith("plugin agent-cost-kit >= 0.40.0 absent") for m in manque)
    assert any(m.startswith("Vibe : modèle deepseek-v4-1-flash-1017/high") for m in manque)
    assert not any("cost-kit-dev" in m for m in manque)
    assert any(m.startswith("pool non paginé à 6.00 Go") for m in manque)
    plugins("0.40.0")
    (vh / "config.toml").write_text('[[models]]\nname = "mistral-5-0-flash"\nalias = "cost-kit-dev"\n'
                                    'thinking = "high"\n\n[[models]]\nname = "deepseek-v4-1-flash-1017"\n'
                                    'alias = "ds"\nthinking = "high"\n', encoding="utf-8")
    manque = bp.verifier_poste(tmp_path, pool_go=1.0)
    assert [m for m in manque if not m.startswith("disque")] == []
    monkeypatch.setenv("PATH", str(tmp_path / "vide"))
    manque = bp.verifier_poste(tmp_path, pool_go=1.0)
    assert [m for m in manque if m.endswith("absent du PATH")] == [
        f"{o} absent du PATH" for o in ("claude", "vibe", "uv", "gh", "git")]


def test_prompts_antigravity(banc):
    assert bp.prep(banc["plan_path"], sync=False) == 0
    vide = banc["plan"]["essais"][0]
    assert len(bp.antigravity(banc["plan_path"])) == 1  # 12 chaînes sans commit (diff vide) : 6 R1 seulement
    assert not (banc["rac"] / "antigravity" / vide["id"].replace("/", "__") / "diff.patch").exists()
    for e in banc["plan"]["essais"]:  # livré non vide pour chaque chaîne
        c = banc["rac"] / "clones" / e["clone"]
        (c / "livre_chaine.py").write_text("z = 3\n", encoding="utf-8")
        git(["add", "."], c)
        git(["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
             "commit", "-q", "-m", "livré"], c)
    fichiers = bp.antigravity(banc["plan_path"])
    assert [f.name for f in fichiers] == ["antigravity-session-1.md", "antigravity-session-2.md"]
    appels = [ligne for f in fichiers for ligne in f.read_text(encoding="utf-8").splitlines()
              if ". run_workflow, args : " in ligne]
    assert len(appels) == 18
    args = [json.loads(a.split("args : ", 1)[1]) for a in appels]
    assert {a["modeles"][0] for a in args} == {"inherit"} and {a["essais"] for a in args} == {1}
    d = banc["rac"] / "antigravity" / "P2__R1__usine-6-12__e1"
    assert "livre.py" in (d / "diff.patch").read_text(encoding="utf-8")
    sf = (d / "spec-et-fiches.md").read_text(encoding="utf-8")
    assert sf.startswith("ligne 1\n") and "- f04 — " in sf and "f08" not in sf
