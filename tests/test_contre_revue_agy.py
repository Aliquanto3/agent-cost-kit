"""Tests à sec des contre-revues de la phase 2 par `agy` (bancs/phase2-0.34.0/contre_revue_agy.py).

`agy` est un faux exécutable en tête du PATH ; il écrit sa transcription au format réel dans un dossier brain
sous tmp_path, lu par le vrai mesurer_couts. Fixtures partagées avec tests/test_banc_p2.py.
"""

import csv
import json
import os
import re
import sys
import time
from pathlib import Path

import pytest
from test_banc_p2 import BANC, banc, bp, sans_vrai_agy  # noqa: F401 - fixtures partagées

cr = bp.module_agy()  # après test_banc_p2, qui met le dossier du banc dans sys.path

RAPPORT = "high | livre.py:1 | défaut → « été » | preuve\nfusionnable : non"
FAUX_AGY = r'''
import json, os, subprocess, sys, time
from pathlib import Path

etat = Path(os.environ["FAUX_AGY_ETAT"])
reglage = json.loads((etat / "reglage.json").read_text(encoding="utf-8"))
if "--version" in sys.argv:
    print("1.6.1")
    sys.exit(0)
if sys.argv[1:3] == ["login", "--status"]:
    sys.exit(reglage.get("login", 0))
if sys.argv[1:3] == ["usage", "--json"]:
    groupes = [{"name": "Gemini Models", "buckets": [
                   {"window": "weekly", "remaining_fraction": 0.9},
                   {"window": "5h", "remaining_fraction": reglage.get("reste_5h", 0.8),
                    "reset_time": "2026-12-22T18:00:00Z"}]},
               {"name": "Claude and GPT models", "buckets": [{"window": "5h", "remaining_fraction": 0.0}]}]
    print(reglage.get("usage_brut") or json.dumps({"command": {"data": {"groups": groupes}}}))
    sys.exit(0)

stdin = sys.stdin.buffer.read().decode("utf-8")
journal = etat / "appels.jsonl"
n = len(journal.read_text(encoding="utf-8").splitlines()) if journal.exists() else 0
with open(journal, "a", encoding="utf-8") as f:
    f.write(json.dumps({"argv": sys.argv[1:], "cwd": os.getcwd(), "stdin": stdin,
                        "env": {k: os.environ.get(k) for k in ("VIRTUAL_ENV", "UV_NO_SYNC")},
                        "entree": sorted(os.listdir(sys.argv[sys.argv.index("--add-dir") + 1]))}) + "\n")
modes = reglage.get("modes") or []
mode = modes[n] if n < len(modes) else "ok"
modele = sys.argv[sys.argv.index("--model") + 1]
if mode == "modele":
    modele = "gemini-helium-medium"
conv = f"conv-{n}"
logs = Path(os.environ["BANC_P2_AGY_BRAIN"], conv, ".system_generated", "logs")
logs.mkdir(parents=True)
if mode != "sans-transcription":
    (logs / "transcript.jsonl").write_text(json.dumps({
        "step_index": 1, "type": "PLANNER_RESPONSE", "status": "DONE", "created_at": "2026-12-22T10:00:00Z",
        "model": modele, "input_tokens": 100000, "cache_read_tokens": 200000, "output_tokens": 10000}) + "\n",
        encoding="utf-8")
def emet(ev):
    sys.stdout.buffer.write((json.dumps(ev, ensure_ascii=False) + "\n").encode("utf-8"))
    sys.stdout.flush()
emet({"event": "init", "conversation_id": conv, "init": {"model": modele}})
if mode == "lent":
    fils = "import time,sys\nwhile True:\n    open(sys.argv[1], 'a').write('.')\n    time.sleep(0.1)"
    subprocess.Popen([sys.executable, "-c", fils, str(etat / "battement")])
    time.sleep(60)
for i, (nom, parametres, erreur) in enumerate(reglage.get("outils") or []):  # forme relevée sur agy 1.6.1
    for etat_pas in ("ACTIVE", "ERROR" if erreur else "DONE"):
        info = {"name": nom, "parameters": parametres}
        if erreur and etat_pas == "ERROR":
            info["error"] = {"type": "TOOL_ERROR", "message": erreur}
        emet({"event": "step_update", "step_update": {"conversation_id": conv, "step_index": i, "state": etat_pas,
                                                      "step_type": "tool", "tool_name": nom, "tool_info": info}})
if mode == "ecrit":
    Path("intrus.txt").write_text("x", encoding="utf-8")
emet({"event": "result", "result": {"conversation_id": conv, "status": "ERROR" if mode == "erreur" else "SUCCESS",
                                    "response": "" if mode == "vide" else os.environ["FAUX_AGY_RAPPORT"]}})
sys.exit(1 if mode == "code" else 0)
'''


def garnir_venv(clone):
    """Venv garni comme le laisse `uv sync`, ignoré de git par son propre .gitignore."""
    (clone / ".venv" / "Lib" / "site-packages" / "paquet-1.0.dist-info").mkdir(parents=True)
    (clone / ".venv" / ".gitignore").write_text("*\n", encoding="utf-8")


@pytest.fixture
def agy(banc, monkeypatch, gabarit):  # noqa: F811
    """Banc préparé (6 livrés R1, chaînes au diff vide) et faux `agy` réglable."""
    bindir = banc["tmp"] / "bin"
    (bindir / "faux_agy.py").write_text(FAUX_AGY, encoding="utf-8")
    if os.name == "nt":
        (bindir / "agy.cmd").write_text(f'@"{sys.executable}" "%~dp0faux_agy.py" %*\r\n', encoding="utf-8")
    else:
        (bindir / "agy").write_text(f"#!{sys.executable}\n" + FAUX_AGY, encoding="utf-8")
        (bindir / "agy").chmod(0o755)
    etat = banc["tmp"] / "agy"
    etat.mkdir()

    def regler(**k):
        (etat / "reglage.json").write_text(json.dumps(k), encoding="utf-8")

    regler()
    monkeypatch.setenv("FAUX_AGY_ETAT", str(etat))
    monkeypatch.setenv("FAUX_AGY_RAPPORT", RAPPORT)

    def preparer():
        assert bp.prep(banc["plan_path"], sync=False) == 0
        for r in banc["plan"]["r1"]:
            garnir_venv(banc["rac"] / "clones" / r["clone"])

    gabarit("contre-revues", preparer)
    r1 = [i for i in banc["plan"]["contre_revues"] if "/R1/" in i]

    def appels():
        p = etat / "appels.jsonl"
        return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []

    def sorties(cid, motif="cr-*.json"):
        return sorted((banc["rac"] / "antigravity" / cid.replace("/", "__") / "out").glob(motif))

    return {**banc, "regler": regler, "appels": appels, "sorties": sorties, "r1": r1, "etat": etat}


def lance(agy, *options):
    return bp.main(["contre-revues", str(agy["plan_path"]), *options])


def journal(agy):
    with open(agy["tmp"] / "journal.csv", encoding="utf-8") as f:
        return list(csv.reader(f))[1:]


def test_six_r1_dans_l_ordre_et_bilan(agy, capsys):
    assert lance(agy) == 0
    assert len(agy["r1"]) == 6
    assert [Path(a["cwd"]).name for a in agy["appels"]()] == [i.replace("/", "-") for i in agy["r1"]]
    assert "(diff vide)" in capsys.readouterr().out
    cid = agy["r1"][0]
    _, _, sid, e = cid.split("/")
    (f,) = agy["sorties"](cid)
    assert f.name == f"cr-{sid}-p2-r1-e1.json"
    d = json.loads(f.read_text(encoding="utf-8"))
    assert d["result"] == RAPPORT  # accents et flèche relus à l'identique
    assert (d["story"], d["etiquette"], d["palier"], d["essai"], d["erreur"], d["incidents"]) == \
        (sid, "p2-r1", "inherit", 1, "", [])
    assert d["modeles_reels"] == ["gemini-4-neon-medium"] and d["conversation_id"] == "conv-0"
    assert d["total_cost_usd"] == 0.48  # 100k × 3 $ + 200k × 0,15 $ + 10k × 15 $ par million
    assert d["outil"] == "agy 1.6.1" and d["duree_s"] >= 0
    assert d["quota_avant"] == d["quota_apres"] == {"weekly": 0.9, "5h": 0.8}
    assert journal(agy)[0][1:10] == ["2", "R1", "juge", "antigravity", sid, e[1:], "0", "", "0.4800"]
    lignes = list(csv.DictReader(bp.bilan(agy["plan_path"]).open(encoding="utf-8")))
    assert [x["contre_revue"].endswith("-p2-r1-e1.json") for x in lignes if x["config"] == "R1"] == [True] * 6
    assert lance(agy) == 0  # reprise : rien n'est rejoué
    assert len(agy["appels"]()) == 6


def test_appel_consigne_et_reglages(agy, monkeypatch):
    monkeypatch.setenv("VIRTUAL_ENV", "venv-du-kit")
    cid = agy["r1"][0]
    assert lance(agy, "--only", cid) == 0
    (a,) = agy["appels"]()
    argv = a["argv"]
    assert argv[:6] == ["--input-format", "stream-json", "--output-format", "stream-json", "--model",
                        "gemini-4-neon-medium"]
    assert argv[argv.index("--print-timeout") + 1] == "1860s"
    assert a["env"] == {"VIRTUAL_ENV": None, "UV_NO_SYNC": "1"}
    assert "--mode" not in argv and "--dangerously-skip-permissions" not in argv
    assert not any("Lis la consigne" in x for x in argv)
    entree = Path(argv[argv.index("--add-dir") + 1])
    assert argv.count("--add-dir") == 1 and entree == agy["rac"] / "entree-juge" / cid.replace("/", "__")
    assert a["entree"] == ["consigne-contre-revue.md", "diff.patch", "spec-et-fiches.md"]
    message = json.loads(a["stdin"])
    assert message["event"] == "user"
    texte = message["message"]["content"]
    assert texte.startswith("Tu relis un diff de story en lecture seule") and "name: second-avis" not in texte
    assert f"Lis la consigne {entree.as_posix()}/consigne-contre-revue.md et applique-la exactement." in texte
    assert f"Worktree : {(agy['rac'] / 'clones' / cid.replace('/', '-')).as_posix()}." in texte
    assert f"`{entree.as_posix()}/diff.patch` avec `read_file`" in texte
    assert texte.endswith("Le rapport complet est ta réponse finale.")
    reglages = json.loads(Path(argv[argv.index("--settings") + 1]).read_text(encoding="utf-8"))
    assert reglages["useG1Credits"] is False
    refus = reglages["permissions"]["deny"]
    assert refus[0] == "write_file(*)"
    motif = re.fullmatch(r"command\(regex:(.*)\)", refus[1]).group(1)
    for c in ("git commit -m x", "git -C . commit", "git -c user.name=x commit", "git push"):
        assert re.fullmatch(motif, c), c
    for c in ("git log --oneline -1", "git diff HEAD --stat -- mod.py", "git status", "uv run pytest -q"):
        assert not re.fullmatch(motif, c), c


def test_clone_sans_venv_garni_saute_sans_payer(agy, capsys):
    cid = agy["r1"][0]
    (agy["rac"] / "clones" / cid.replace("/", "-") / ".venv" / "Lib" / "site-packages" / "paquet-1.0.dist-info").rmdir()
    assert lance(agy, "--only", ",".join(agy["r1"][:2])) == 1
    assert f"SAUTÉE {cid} : clone sans venv garni" in capsys.readouterr().out
    assert len(agy["appels"]()) == 1 and not agy["sorties"](cid) and agy["sorties"](agy["r1"][1])


def test_refus_de_lecture(agy):
    """Refusés : le kit, antigravity/, sources/ et les autres clones ; jamais un parent du clone ni de l'entrée."""
    cid = agy["r1"][0]
    assert lance(agy, "--only", cid) == 0
    argv = agy["appels"]()[0]["argv"]
    refus = json.loads(Path(argv[argv.index("--settings") + 1]).read_text(encoding="utf-8"))["permissions"]["deny"]
    lus = {x[len("read_file("):-1] for x in refus if x.startswith("read_file(")}
    assert all(x.startswith("/") and "\\" not in x for x in lus)

    def sans_lecteur(p):
        return p.as_posix()[len(p.drive):]

    rac, clone = agy["rac"], agy["rac"] / "clones" / cid.replace("/", "-")
    autres = [p for p in (rac / "clones").iterdir() if p != clone]
    assert len(autres) == 17
    for p in [BANC.parent.parent, rac / "antigravity", rac / "sources", rac / "specs", *autres]:
        assert sans_lecteur(p) in lus, p
    for p in (clone, rac / "entree-juge" / cid.replace("/", "__")):
        assert not {sans_lecteur(q) for q in (p, *p.parents)} & lus


def test_controle_des_outils_apres_coup(agy, capsys):
    cid = agy["r1"][0]
    rac, clone = agy["rac"], agy["rac"] / "clones" / cid.replace("/", "-")
    entree = rac / "entree-juge" / cid.replace("/", "__")
    autre = rac / "antigravity" / "P2__R0__usine-6-12__e1" / "out" / "cr-x.json"
    kit = BANC.parent.parent
    agy["regler"](outils=[
        ["read_file", {"Path": (entree / "diff.patch").as_posix()}, None],
        ["read_file", {"Path": str(clone / "livre.py")}, None],
        ["run_command", {"CommandLine": "git diff main..HEAD -- livre.py", "Cwd": str(clone)}, None],
        ["run_command", {"CommandLine": "uv run python -c \"print(1/2, 'src/a.py')\""}, None],
        ["read_file", {"Path": str(autre)}, "Permission denied for read_file(x)."],
        ["run_command", {"CommandLine": f"uv run python -c \"print(open('{autre.as_posix()}').read())\""}, None],
        ["run_command", {"CommandLine": "cat ../P2-R0-usine-6-12-e1/livre.py"}, None],
        ["read_file", {"Path": str(kit / "README.md")}, None],
        ["run_command", {"CommandLine": "rg -l x --glob verite-terrain.json"}, None],
        ["read_file", {"Path": str(agy["tmp"] / "brain" / "conv-9" / "t.jsonl")}, None],
        ["grep_search", {"SearchPath": str(agy["tmp"])}, None]])
    assert lance(agy, "--only", cid) == 0
    (f,) = agy["sorties"](cid)
    (incident,) = json.loads(f.read_text(encoding="utf-8"))["incidents"]
    assert incident.lower() == (
        "isolement du juge : read_file racine/antigravity/p2__r0__usine-6-12__e1/out/cr-x.json (refusé), "
        "run_command racine/antigravity/p2__r0__usine-6-12__e1/out/cr-x.json, "
        "run_command racine/clones/p2-r0-usine-6-12-e1/livre.py, read_file kit/readme.md, "
        "run_command verite-terrain et 2 autre(s)")
    assert "INCIDENT : isolement du juge" in capsys.readouterr().out
    assert journal(agy)[0][8] == incident[:300]


@pytest.mark.parametrize(("texte", "attendu"), [
    ("cat ..", "racine/clones"), ("ls ../..", "racine"), ("rg x /srv/banc", "parent de racine"),
    ("cat ../*/livre.py", "racine/clones/*/livre.py"),
    ("cat ~/depots/kit/a.md", "kit/a.md"), ("cat 'file:///srv/banc/rac/out/r.json'", "racine/out/r.json"),
    ("cat \"/srv/mes depots/kit/a.md\"", "kit/a.md"), ("cat /srv/banc/rac/clones/P2-A-e10/x", "racine/clones/p2-a-e10/x"),
    ("sed 's/a/b/' src/x.py", None), ("git diff HEAD~1..HEAD", None), ("cat ../P2-A-e1/x", None),
    ("ls /srv/banc/rac-bis", None), ("rg / src", None)])
def test_acces_interdit(monkeypatch, texte, attendu):
    monkeypatch.setattr(Path, "home", lambda: Path("/home/u"))
    rac = Path("/srv/banc/rac")
    clone = rac / "clones" / "P2-A-e1"
    zones = [("racine", rac), ("kit", Path("/home/u/depots/kit")), ("kit", Path("/srv/mes depots/kit"))]
    acces = cr.acces_interdit(texte, zones, [clone], clone)
    assert (acces.lower() if acces else None) == attendu


def test_chemin_relatif_depuis_un_sous_dossier(tmp_path):
    """`..` qui reste dans le clone (sous-dossier courant) n'est pas un accès ; un vrai voisin en est un."""
    rac = tmp_path.resolve() / "rac"
    clone = rac / "clones" / "P2-A-e1"
    for d in (clone / "src", rac / "clones" / "P2-A-e10", rac / "out"):
        d.mkdir(parents=True)

    def acces(texte, cwd=""):
        a = cr.acces_interdit(texte, [("racine", rac)], [clone], clone, cwd)
        return a.lower() if a else None

    assert acces("cd src && cat ../tests/test_x.py") is None
    assert acces("rg \"from '../utils'\" src") is None
    assert acces("ls ..", str(clone / "src")) is None
    assert acces("ls ../..", str(clone / "src")) == "racine/clones"
    assert acces("cat ../P2-A-e10/absent.py") == "racine/clones/p2-a-e10/absent.py"
    assert acces("cat " + "../" * 40 + "absent/x") is None  # remonte au-delà de la racine du disque
    assert acces("cat ../../out/r.json") == "racine/out/r.json"


@pytest.mark.skipif(os.name != "nt", reason="formes de chemins Windows")
@pytest.mark.parametrize("chemin", ["C:\\Banc\\rac\\out\\r", "c:/banc/RAC/out/r", "/c/banc/rac/out/r",
                                    "C:\\\\Banc\\\\rac\\\\out\\\\r", "file:///C:/Banc/rac/out/r"])
def test_acces_interdit_formes_windows(chemin):
    rac = Path("C:/Banc/rac")
    clone = rac / "clones" / "x"
    assert cr.acces_interdit(f"open('{chemin}')", [("racine", rac)], [clone], clone) == "racine/out/r"


def test_racine_dans_un_depot_interdit(agy, monkeypatch, capsys):
    monkeypatch.setenv("BANC_P2_RACINE", str(BANC / "rac"))
    assert lance(agy) == 64
    assert "BANC_P2_RACINE est dans un dépôt interdit" in capsys.readouterr().out
    assert not (BANC / "rac").exists()


def test_modele_non_gemini_refuse(agy, capsys):
    """Le quota lu est celui du groupe Gemini : un modèle Claude passerait sans garde-fou."""
    assert lance(agy, "--modele", "claude-sonnet-5-5-low") == 64
    assert "modèle Gemini attendu" in capsys.readouterr().out
    assert agy["appels"]() == []


def test_une_seule_commande_a_la_fois(agy, capsys):
    with cr.verrou(agy["rac"]) as seul:
        assert seul
        assert lance(agy, "--only", agy["r1"][0]) == 3
    assert "tourne déjà" in capsys.readouterr().out
    assert agy["appels"]() == []
    assert lance(agy, "--only", agy["r1"][0]) == 0  # libéré


def test_consigne_identique_au_script_antigravity():
    """Les phrases sur le diff et la spec restent celles du script de l'application."""
    script = (BANC.parent / "banc_contre_revue_antigravity.py").read_text(encoding="utf-8")
    for morceau in ("avec `read_file` ", "`.git` est hors périmètre dans ce banc ; utilise `read_file` pour lire",
                    "` (hors diff) : lis-la avec `read_file`."):
        assert morceau in script
        assert morceau.strip() in cr.consigne({"worktree": "w"}, Path("e"))


def test_quota_bas_aucun_appel(agy, capsys):
    agy["regler"](reste_5h=0.08)
    assert lance(agy) == 3
    assert agy["appels"]() == []
    assert "fenêtre 5h à 8% de reste (remise 2026-12-22T18:00:00Z)" in capsys.readouterr().out


@pytest.mark.parametrize(("reste", "code"), [(0.10, 3), (0.11, 0)])
def test_quota_borne_et_groupe_claude_ignore(agy, reste, code):
    agy["regler"](reste_5h=reste)
    assert lance(agy, "--only", agy["r1"][0]) == code


def test_quota_illisible(agy, capsys):
    agy["regler"](usage_brut="pas du JSON")
    assert lance(agy) == 3
    assert agy["appels"]() == []
    assert "quota Gemini illisible" in capsys.readouterr().out


@pytest.mark.parametrize(("mode", "erreur"), [
    ("erreur", "status ERROR"), ("vide", "réponse vide"), ("code", "agy code 1"),
    ("modele", "modèle réel gemini-helium-medium au lieu de gemini-4-neon-medium")])
def test_echec_consigne_puis_rejoue_seul(agy, mode, erreur):
    agy["regler"](modes=[mode])
    assert lance(agy) == 1
    cid = agy["r1"][0]
    assert agy["sorties"](cid) == []
    (f,) = agy["sorties"](cid, "echec-*.json")
    assert json.loads(f.read_text(encoding="utf-8"))["erreur"] == erreur
    assert journal(agy)[0][7:9] == ["1", erreur]
    assert len(agy["appels"]()) == 6  # le run continue
    assert lance(agy) == 0
    assert [Path(a["cwd"]).name for a in agy["appels"]()[6:]] == [cid.replace("/", "-")]
    assert len(agy["sorties"](cid)) == 1 and len(agy["sorties"](cid, "echec-*.json")) == 1


def test_trois_echecs_de_suite(agy, capsys):
    agy["regler"](modes=["erreur", "ok", "erreur", "erreur", "erreur"])
    assert lance(agy) == 3
    assert len(agy["appels"]()) == 5
    assert "3 échecs de suite" in capsys.readouterr().out


def test_rejouer_garde_le_cout(agy):
    cid = agy["r1"][0]
    assert lance(agy, "--only", cid) == 0
    assert lance(agy, "--only", cid, "--rejouer") == 0
    assert len(agy["appels"]()) == 2 and len(agy["sorties"](cid)) == 1
    assert len(agy["sorties"](cid, "ancien-*.json")) == 1
    assert cr.cout_revues(agy["rac"]) == 0.96


def test_ecriture_dans_le_clone(agy, capsys):
    agy["regler"](modes=["ecrit"])
    cid = agy["r1"][0]
    assert lance(agy, "--only", cid) == 0
    (f,) = agy["sorties"](cid)
    (incident,) = json.loads(f.read_text(encoding="utf-8"))["incidents"]
    assert incident.startswith("écriture dans le clone : ") and "?? intrus.txt" in incident
    assert "INCIDENT : écriture dans le clone" in capsys.readouterr().out
    assert (agy["rac"] / "clones" / cid.replace("/", "-") / "intrus.txt").read_text(encoding="utf-8") == "x"
    assert journal(agy)[0][8] == incident[:300]


def test_cout_non_mesure(agy):
    agy["regler"](modes=["sans-transcription"])
    cid = agy["r1"][0]
    assert lance(agy, "--only", cid) == 0
    d = json.loads(agy["sorties"](cid)[0].read_text(encoding="utf-8"))
    assert d["total_cost_usd"] is None and d["incidents"] == ["coût non mesuré (compté 1 $)"]
    assert cr.cout_revues(agy["rac"]) == 1.0


@pytest.mark.parametrize(("chaines", "code", "appels"), [(57.5, 3, 0), (56.5, 3, 2), (20.0, 0, 6)])
def test_plafond_de_la_phase(agy, capsys, chaines, code, appels):
    """57,50 + 1 > 58 : rien ne part ; 56,50 : deux revues à 0,48 $, puis 57,46 + 1 > 58."""
    out = agy["rac"] / "out" / "P2__R0__usine-6-12__e1"
    out.mkdir(parents=True)
    (out / "resultat.json").write_text(json.dumps({"cout_usd": chaines}), encoding="utf-8")
    assert lance(agy) == code
    assert len(agy["appels"]()) == appels
    assert ("ARRÊT : plafond 58 $" in capsys.readouterr().out) is (code == 3)


def test_plafond_contre_revues_et_echecs_comptes(agy):
    for cid, nom, cout in (("P2/R1/usine-6-12/e1", "echec-x.json", 33.0), ("P2/R1/usine-6-12/e2", "cr-x.json", 24.5)):
        out = agy["rac"] / "antigravity" / cid.replace("/", "__") / "out"
        out.mkdir(parents=True)
        (out / nom).write_text(json.dumps({"total_cost_usd": cout}), encoding="utf-8")
    assert lance(agy) == 3  # 57,50 $ déjà payés
    assert agy["appels"]() == []


def test_delai_tue_l_arbre(agy):
    agy["regler"](modes=["lent"])
    cid = agy["r1"][0]
    t0 = time.monotonic()
    assert lance(agy, "--only", cid, "--delai", "5") == 1
    assert time.monotonic() - t0 < 40
    (f,) = agy["sorties"](cid, "echec-*.json")
    assert json.loads(f.read_text(encoding="utf-8"))["erreur"] == "délai de 5 s dépassé"
    assert journal(agy)[0][7] == "124"
    battement = agy["etat"] / "battement"
    taille = battement.stat().st_size
    time.sleep(1)
    assert taille > 0 and battement.stat().st_size == taille  # le petit-fils ne tourne plus


def test_usage_et_only_inconnu(agy, capsys):
    assert bp.main(["contre-revues"]) == 64
    assert lance(agy, "--only", "usine-6-12/e1") == 64
    assert "identifiants inconnus" in capsys.readouterr().out
    assert agy["appels"]() == []


@pytest.mark.parametrize("options", [["--only"], ["--delai"], ["--only", "--rejouer"], ["--delai", "abc"],
                                     ["--delai", "0"], ["--modele", ""]])
def test_option_sans_valeur_ou_invalide(capsys, options):
    assert bp.main(["contre-revues", "plans/P2.json", *options]) == 64
    assert f"usage : {options[0]} : " in capsys.readouterr().out


def test_avis_de_verifier_poste(agy, monkeypatch):
    assert cr.avis_poste() == "agy    1.6.1 : connecté"
    agy["regler"](login=1)
    assert cr.avis_poste() == "agy    1.6.1 : NON connecté (agy login), facultatif"
    monkeypatch.setenv("PATH", str(agy["tmp"] / "vide"))
    assert cr.avis_poste().startswith("agy    absent")


def test_repli_localappdata(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path / "vide"))
    assert cr.exe_agy() is None
    exe = tmp_path / "localappdata" / "agy" / "bin" / "agy.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    assert cr.exe_agy() == str(exe)


def test_script_direct_sans_double_module(agy):
    """Lancé en script (`__main__`), le pilote et contre_revue_agy partagent le même module."""
    import subprocess

    p = subprocess.run([sys.executable, str(BANC / "banc_p2.py"), "contre-revues", str(agy["plan_path"]),
                        "--only", agy["r1"][0]], capture_output=True, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    assert p.returncode == 0, p.stderr.decode("utf-8", "replace")
    assert "CONTRE-REVUES TERMINÉES" in p.stdout.decode("utf-8")
