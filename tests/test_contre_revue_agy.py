"""Tests à sec des contre-revues de la phase 2 par `agy` (bancs/phase2-0.34.0/contre_revue_agy.py).

`agy` est un faux exécutable en tête du PATH ; il écrit sa transcription au format réel dans un dossier brain
sous tmp_path, lu par le vrai mesurer_couts. Fixtures partagées avec tests/test_banc_p2.py.
"""

import csv
import json
import os
import sys
import time
from pathlib import Path

import contre_revue_agy as cr
import pytest
from test_banc_p2 import BANC, banc, bp, sans_vrai_agy  # noqa: F401 - fixtures partagées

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
if mode == "ecrit":
    Path("intrus.txt").write_text("x", encoding="utf-8")
emet({"event": "result", "result": {"conversation_id": conv, "status": "ERROR" if mode == "erreur" else "SUCCESS",
                                    "response": "" if mode == "vide" else os.environ["FAUX_AGY_RAPPORT"]}})
sys.exit(1 if mode == "code" else 0)
'''


@pytest.fixture
def agy(banc, monkeypatch):  # noqa: F811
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
    assert bp.prep(banc["plan_path"], sync=False) == 0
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


def test_appel_consigne_et_reglages(agy):
    cid = agy["r1"][0]
    assert lance(agy, "--only", cid) == 0
    (a,) = agy["appels"]()
    argv = a["argv"]
    assert argv[:6] == ["--input-format", "stream-json", "--output-format", "stream-json", "--model",
                        "gemini-4-neon-medium"]
    assert argv[argv.index("--print-timeout") + 1] == "1860s"
    assert "--mode" not in argv and "--dangerously-skip-permissions" not in argv
    assert not any("Lis la consigne" in x for x in argv)
    entree = Path(argv[argv.index("--add-dir") + 1])
    assert argv.count("--add-dir") == 1 and entree.parent.name == cid.replace("/", "__")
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
    assert reglages["permissions"]["deny"][0] == "write_file(*)"
    assert reglages["permissions"]["deny"][1].startswith("command(regex:git (commit|push|")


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


@pytest.mark.parametrize(("chaines", "code", "appels"), [(36.5, 3, 0), (35.5, 3, 2), (20.0, 0, 6)])
def test_plafond_de_la_phase(agy, capsys, chaines, code, appels):
    """36,50 + 1 > 37 : rien ne part ; 35,50 : deux revues à 0,48 $, puis 36,46 + 1 > 37."""
    out = agy["rac"] / "out" / "P2__R0__usine-6-12__e1"
    out.mkdir(parents=True)
    (out / "resultat.json").write_text(json.dumps({"cout_usd": chaines}), encoding="utf-8")
    assert lance(agy) == code
    assert len(agy["appels"]()) == appels
    assert ("ARRÊT : plafond 37 $" in capsys.readouterr().out) is (code == 3)


def test_plafond_contre_revues_et_echecs_comptes(agy):
    for cid, nom, cout in (("P2/R1/usine-6-12/e1", "echec-x.json", 16.0), ("P2/R1/usine-6-12/e2", "cr-x.json", 20.5)):
        out = agy["rac"] / "antigravity" / cid.replace("/", "__") / "out"
        out.mkdir(parents=True)
        (out / nom).write_text(json.dumps({"total_cost_usd": cout}), encoding="utf-8")
    assert lance(agy) == 3  # 36,50 $ déjà payés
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
