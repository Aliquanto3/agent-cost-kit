"""Tests à sec de la phase 5 du banc 0.34.0 (M11 et M12, bancs/phase2-0.34.0/banc_p5.py).

`agy` et `claude` sont de faux exécutables ; aucun modèle réel. Les critères d'acceptation cités sont ceux de
docs/spec-banc-helium-ajoute.md.
"""

import csv
import json
import os
from collections import Counter
from pathlib import Path

import pytest
from test_banc_m8 import AGY, MESURER
from test_banc_p2 import BANC, banc, bp, git, sans_vrai_agy  # noqa: F401 - fixtures partagées
from test_banc_p3 import R0, b3, installer, instantane, lance, p3, pose_cout, prepare  # noqa: F401
from test_banc_p4 import CLAUDE

bp.module_p5()
import banc_p5 as p5  # noqa: E402

M11 = "P5/M11/usine-6-12/e1"
M12 = "P5/M12/usine-6-12/e1"
AUTRE = "P5/M11/frugal-9-3/e1"
REPRISE = ("Reprends un par un les constats de la liste ci-dessous et relève aussi les tiens sur tout ce diff, même "
           "sur du code inchangé depuis la passe précédente : vérifie chacun, corrige")
RELEVE = ("Relève tes constats sur tout ce diff, même sur du code inchangé depuis la passe précédente : vérifie chacun, "
          "corrige")
ISOLE = ("Ne lis aucun fichier et n'explore aucun dossier hors du clone, sauf la spec ci-dessous, même par une "
         "commande.")


def pose_plan(b3, monkeypatch):  # noqa: F811
    plan = p5.generer_plan()
    plan["stories"], plan["reference"] = b3["plan"]["stories"], b3["plan"]["reference"]
    chemin = b3["tmp"] / "banc" / "plans" / "P5.json"
    chemin.write_text(json.dumps(plan), encoding="utf-8")
    monkeypatch.setenv("BANC_P4_RACINE", str(b3["tmp"] / "rac4"))
    monkeypatch.setenv("BANC_P5_RACINE", str(b3["tmp"] / "rac5"))
    return {**b3, "plan": plan, "plan_path": chemin, "rac": b3["tmp"] / "rac5"}


@pytest.fixture
def b5(b3, monkeypatch):  # noqa: F811
    b = pose_plan(b3, monkeypatch)
    monkeypatch.setattr(bp, "LANCER_ROLE", Path(os.environ["VRAI_ROLE"]))
    mesurer = b["tmp"] / "mesurer_p5.py"
    mesurer.write_text(MESURER, encoding="utf-8")
    monkeypatch.setattr(bp, "MESURER", mesurer)
    installer(b["tmp"] / "bin", "agy", AGY)
    installer(b["tmp"] / "bin", "claude", CLAUDE)

    def regler(**k):
        (b["etat"] / "m8.json").write_text(json.dumps(k), encoding="utf-8")

    def lus(nom):
        p = b["etat"] / f"{nom}.jsonl"
        return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []

    def clone(cid):
        return b["rac"] / "clones-p5" / next(e["clone"] for e in b["plan"]["relus"] if e["id"] == cid)

    regler()
    prepare(b)
    return {**b, "regler": regler, "agy": lambda: lus("agy"), "claude": lambda: lus("claude"), "clone": clone}


def joue(b, cid, *options) -> int:
    return lance(b, "relus", "--only", cid, "--sans-sync", "--sans-oracles", *options)


def sortie(b, cid) -> Path:
    return b["rac"] / "out" / cid.replace("/", "__")


def res(b, cid) -> dict:
    return json.loads((sortie(b, cid) / "resultat.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------- plan (critère 1)

def test_plans_regeneres_identiques_aux_fichiers_commites(tmp_path):
    for phase in ("2", "3", "4", "5"):
        for n in (1, 2):
            assert bp.main(["plan", "--phase", phase, "--sortie", str(tmp_path / f"P{phase}-{n}.json")]) == 0
        un, deux = ((tmp_path / f"P{phase}-{n}.json").read_bytes() for n in (1, 2))
        assert un == deux
        assert un.decode("utf-8").splitlines() == \
            (BANC / "plans" / f"P{phase}.json").read_text(encoding="utf-8").splitlines()
    assert bp.main(["plan", "--phase", "6", "--sortie", str(tmp_path / "x.json")]) == 64


def test_plan_p5_contenu():
    plan = p5.generer_plan()
    assert (plan["phase"], plan["graine"], plan["essais"]) == (5, 345, [])
    ids = [f"{s}/e{k}" for s in ("frugal-9-3", "usine-6-12") for k in (1, 2, 3)]
    assert sorted(e["id"] for e in plan["relus"]) == [f"P5/{c}/{i}" for c in ("M11", "M12") for i in ids]
    assert sorted(x["id"] for x in plan["m8_p3"]) == ["P3/M8/" + i for i in ids]
    assert all(e["source"] == "P2/R0/" + e["id"].split("/", 2)[2] for e in plan["relus"])
    assert {(e["config"], e["reserve"]) for e in plan["relus"]} == {("M11", 3.6), ("M12", 3.0)}
    bras = [e["config"] for e in plan["relus"]]
    assert bras not in (["M11"] * 6 + ["M12"] * 6, ["M12"] * 6 + ["M11"] * 6)
    assert plan["ordre"] == [e["id"] for e in plan["relus"]]
    noms = [e["clone"] for e in plan["relus"]] + list(plan["clones_juge"].values())
    assert len(set(noms)) == 24 and not any(x in n for n in noms for x in ("M11", "M12"))
    assert sorted(plan["contre_revues"]) == sorted(plan["ordre"])
    assert plan["agy"]["modele"] == "gemini-helium-medium" and plan["plafonds"]["total"] == 18.0


# ---------------------------------------------------------------- essais (critères 2 et 3)

def test_m11_puis_m12_memes_consignes_sans_liste_ni_appel_antigravity(b5):
    avant = instantane(b5["p2"])
    assert joue(b5, M11) == 0
    assert joue(b5, M12) == 0
    assert instantane(b5["p2"]) == avant  # la racine de P2 n'est que lue
    r11, r12 = res(b5, M11), res(b5, M12)
    assert r11["incidents"] == [] and r12["incidents"] == []

    assert len(b5["agy"]()) == 1  # M11 seul
    assert not (sortie(b5, M12) / "helium").exists() and not (sortie(b5, M12) / "entree").exists()
    c11, c12 = [c["consigne"].replace("\r\n", "\n") for c in b5["claude"]()]
    assert "CONSTAT-X" in c11 and REPRISE in c11
    assert not any(x in c12.lower() for x in ("constat-x", "liste", "reprends", "avis", "helium", "antigravity"))
    assert c11.count(ISOLE) == c12.count(ISOLE) == 1
    assert (RELEVE + " les constats Important réels, consigne la passe et commite. Aucun correctif à faire "
            "est un résultat possible. Rapport final court, en réponse, sans fichier de rapport.\n") == \
        c12[c12.index("Relève tes constats"):]
    attendu = c11[:c11.index("\n\nListe des constats :")].replace(REPRISE, RELEVE) + "\n"
    assert c12 == attendu.replace(b5["clone"](M11).name, b5["clone"](M12).name)
    for c in b5["claude"]():
        argv = c["argv"]
        assert argv[argv.index("--model") + 1] == "opus" and argv[argv.index("--effort") + 1] == "medium"
        assert argv[argv.index("--max-budget-usd") + 1] == "3.0"

    assert r11["couts"]["helium"] == pytest.approx(0.24, abs=1e-4)  # 100k x 1,5 + 200k x 0,075 + 10k x 7,5
    assert r11["cout_usd"] == pytest.approx(r11["couts"]["helium"] + r11["couts"]["opus"], abs=1e-3)
    assert set(r12["couts"]) == {"opus"} and r12["cout_usd"] == r12["couts"]["opus"] > 0
    assert p3.engage(b5["rac"], b5["plan"]) == pytest.approx(r11["cout_usd"] + r12["cout_usd"], abs=1e-4)
    journal = list(csv.DictReader(Path(os.environ["BANC_JOURNAL"]).read_text(encoding="utf-8").splitlines()))
    assert {(x["phase"], x["configuration"]) for x in journal} == {("5", "M11"), ("5", "M12")}


@pytest.mark.parametrize("reglage, incident", [
    ({"reponse": ""}, "Helium : réponse vide (code 1 : rapport_vide)"),
    ({"outils": "P3"}, "M11 : accès interdit de Helium : view_file racine P3"),
    ({"outils": "P4"}, "M11 : accès interdit de Helium : view_file racine P4"),
])
def test_avis_vide_ou_hors_isolement_opus_non_appele(b5, reglage, incident):
    if "outils" in reglage:
        cible = bp.racine(int(reglage["outils"][1])) / "juge" / "x.json"
        reglage = {"outils": [["view_file", {"AbsolutePath": str(cible)}]]}
    b5["regler"](**reglage)
    assert joue(b5, M11) == 1
    r = res(b5, M11)
    assert len(r["incidents"]) == 1 and r["incidents"][0].startswith(incident)
    assert b5["claude"]() == [] and r["a_rejouer"] is True


def test_acces_interdit_n_est_jamais_rejoue_seul():
    assert bp.incident_protocole({"incidents": ["M11 : accès interdit de Helium : x"]})
    assert bp.incident_protocole({"incidents": ["M12 : HEAD de R0 non ancêtre du livré"]})


@pytest.mark.parametrize("cid, cible, zone", [
    (M12, "clones-p5/{autre}/app.py", "racine/clones-p5/"),
    (M12, "out/P5__M11__frugal-9-3__e1/helium/rapport.md", "racine/out/"),
    (M12, "prompts/P5__M11__usine-6-12__e1__opus.txt", "racine/prompts/"),
    (M11, "P2", "racine P2/"), (M11, "P3", "racine P3/"), (M12, "P4", "racine P4/"),
])
def test_acces_d_opus_a_un_autre_essai_incident_de_protocole(b5, cid, cible, zone):
    chemin = (bp.racine(int(cible[1])) / "out" / "x" / "livre.patch" if cible in ("P2", "P3", "P4")
              else b5["rac"] / cible.format(autre=b5["clone"](AUTRE).name))
    b5["regler"](outils_opus=[["Bash", {"command": f"cd ../..; cat {chemin.as_posix()}"}]])
    assert joue(b5, cid) == 1
    [incident] = res(b5, cid)["incidents"]
    debut = f"{cid.split('/')[1]} : accès d'Opus à un autre essai ou à un banc antérieur : Bash "
    assert incident.startswith(debut + zone)
    assert res(b5, cid)["a_rejouer"] is True and bp.a_jouer(b5["rac"], {"id": cid}) is False


@pytest.mark.parametrize("commande, zone", [
    ("cd ../..; cat out/P5__M11__frugal-9-3__e1/helium/rapport.md", "racine/out/"),
    ("cd .. && cat {autre}/app.py", "racine/clones-p5/"),
])
def test_acces_relatif_apres_un_cd_incident(b5, commande, zone):
    autre = b5["clone"](AUTRE)
    autre.mkdir(parents=True)
    b5["regler"](outils_opus=[["Bash", {"command": commande.format(autre=autre.name)}]])
    assert joue(b5, M12) == 1
    [incident] = res(b5, M12)["incidents"]
    assert incident.startswith("M12 : accès d'Opus à un autre essai") and zone in incident


def test_acces_d_opus_sans_autre_essai_reste_une_note(b5):
    b5["regler"](outils_opus=[["Bash", {"command": "cd ../..; pwd; ls -d .venv*; cat src/app.py tests/x.py"}],  # vu en M8, dossier gardé
                              ["Read", {"file_path": str(b5["rac"] / "specs" / "usine-6-12.md")}],
                              ["Read", {"file_path": str(sortie(b5, M12) / "opus" / "lancer_role.out")}],
                              ["Read", {"file_path": str(bp.KIT / "README.md")}]])
    assert joue(b5, M12) == 0
    r = res(b5, M12)
    assert r["incidents"] == [] and len(r["notes"]) == 1 and "accès d'Opus hors de son clone" in r["notes"][0]


# ---------------------------------------------------------------- garde-fous (critères 4, 5 et 6)

@pytest.mark.parametrize("cid, depense, prevu", [(M11, 14.41, "18.01"), (M12, 15.01, "18.01")])
def test_plafond_de_18_dollars_avant_tout_appel(b5, capsys, cid, depense, prevu):
    pose_cout(b5, AUTRE, depense)
    assert joue(b5, cid) == 3
    assert f"ARRÊT : plafond : {prevu} $ avec cet essai {cid.split('/')[1]} (plafond 18 $)" in capsys.readouterr().out
    assert b5["agy"]() == [] and b5["claude"]() == []


@pytest.mark.parametrize("panne", ["quota", "absent"])
def test_sans_gemini_ni_agy_m12_se_joue_et_m11_s_arrete(b5, capsys, panne):
    if panne == "quota":
        b5["regler"](reste=0.0)
    else:
        for p in (b5["tmp"] / "bin").glob("agy*"):
            p.unlink()
    assert joue(b5, M12) == 0
    assert res(b5, M12)["incidents"] == [] and len(b5["claude"]()) == 1
    capsys.readouterr()
    assert joue(b5, M11) == 3
    attendu = "Gemini" if panne == "quota" else "agy introuvable"
    assert attendu in capsys.readouterr().out
    assert b5["agy"]() == [] and len(b5["claude"]()) == 1 and not sortie(b5, M11).exists()


def test_lancer_role_sans_antigravity_n_arrete_que_m11(b5, monkeypatch, capsys):
    ancien = b5["tmp"] / "ancien_role.py"
    ancien.write_text("import os, runpy, sys\nif '--help' in sys.argv:\n    sys.exit(0)\n"
                      "sys.argv[0] = os.environ['VRAI_ROLE']\nsys.path.insert(0, os.path.dirname(sys.argv[0]))\n"
                      "runpy.run_path(sys.argv[0], run_name='__main__')\n", encoding="utf-8")
    monkeypatch.setattr(bp, "LANCER_ROLE", ancien)
    assert joue(b5, M12) == 0
    assert res(b5, M12)["incidents"] == [] and len(b5["claude"]()) == 1
    capsys.readouterr()
    assert joue(b5, M11) == 3
    assert "ARRÊT : lancer_role.py ne sait pas lancer antigravity" in capsys.readouterr().out
    assert b5["agy"]() == [] and not sortie(b5, M11).exists()


def test_run_m8_m9_refuses_sur_p5_et_relus_ailleurs(b5):
    for cmd in ("run", "m8", "m9"):
        assert lance(b5, cmd) == 64
    autre = str(b5["tmp"] / "banc" / "plans" / "P3.json")
    assert bp.main(["relus", autre]) == 64 and bp.main(["lecture", autre]) == 64
    assert b5["agy"]() == [] and b5["claude"]() == []
    assert not list((b5["rac"] / "out").iterdir()) and not (b5["rac"] / "lecture").exists()


def test_statut_et_bilan(b5, capsys):
    assert joue(b5, M11) == 0
    assert joue(b5, M12) == 0
    capsys.readouterr()
    assert lance(b5, "statut") == 0
    total = res(b5, M11)["cout_usd"] + res(b5, M12)["cout_usd"]
    assert f"engagé : {total:.2f} $ sur 18 $, dont {total:.2f} $ d'essais et 0.00 $ de juge" in capsys.readouterr().out
    assert lance(b5, "bilan") == 0
    texte = capsys.readouterr().out
    for cid in (M11, M12):
        assert f"{cid.split('/')[1]} : coût moyen {res(b5, cid)['cout_usd']:.2f} $ sur 1 essai(s)" in texte
    lignes = list(csv.DictReader((b5["rac"] / "bilan" / "bilan-p5.csv").read_text(encoding="utf-8").splitlines()))
    assert Counter(x["config"] for x in lignes) == {"M11": 6, "M12": 6}
    par_id = {(x["config"], x["story"], x["essai"]): x for x in lignes}
    assert float(par_id["M11", "usine-6-12", "1"]["cout_helium"]) == pytest.approx(0.24, abs=1e-4)
    assert par_id["M12", "usine-6-12", "1"]["cout_helium"] == ""


# ---------------------------------------------------------------- lecture (critère 7)

def commit(d: Path, fichiers: dict, message: str) -> str:
    for nom, texte in fichiers.items():
        (d / nom).parent.mkdir(parents=True, exist_ok=True)
        (d / nom).write_text(texte, encoding="utf-8")
    git(["add", "."], d)
    git(["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", "commit", "-q",
         "--allow-empty", "-m", message], d)
    return git(["rev-parse", "HEAD"], d)


@pytest.fixture
def l5(b3, monkeypatch):  # noqa: F811
    """Les 18 essais finis, fabriqués sans les jouer. Chaque correctif nomme sa configuration, son clone et sa
    racine ; `P5/M12/frugal-9-3/e1` ne touche que du Markdown."""
    b = pose_plan(b3, monkeypatch)
    essais = [(b["rac"], x) for x in b["plan"]["relus"]] + [(bp.racine(3), x) for x in b["plan"]["m8_p3"]]
    for base, x in essais:
        clone = p3.dossier_clone(base, x)
        clone.mkdir(parents=True)
        git(["init", "-q"], clone)
        # même R0 pour les trois bras : contenu, auteur et date identiques
        monkeypatch.setenv("GIT_AUTHOR_DATE", "2026-12-01T00:00:00Z")
        monkeypatch.setenv("GIT_COMMITTER_DATE", "2026-12-01T00:00:00Z")
        depart = commit(clone, {"app.py": f"# {x['story']} {x['essai']}\n"}, "r0")
        fichiers = {"docs/NOTE.md": "REVUE-MD\n", "LISEZ.MD": "REVUE-MD\n"}
        if x["id"] != "P5/M12/frugal-9-3/e1":
            fichiers["app.py"] = (f"# {x['story']} {x['essai']}\n# VRAI-CORRECTIF avis Helium (M11, M8, neon, gemini-x) dans "
                                  f"{clone.as_posix()}/app.py et {base}\nx = 'clones-p5/{x['clone']}'\n")
        head = commit(clone, fichiers, f"fix {x['config']}")
        bp.ecrit_json(base / "out" / x["id"].replace("/", "__") / "resultat.json",
                      {"termine": True, "a_rejouer": False, "head_r0": depart, "head_apres": head})
    return b


def test_lecture_18_correctifs_anonymes_sans_markdown(l5, capsys):
    avant = instantane(bp.racine(3))
    assert lance(l5, "lecture") == 0
    affiche = capsys.readouterr().out
    assert instantane(bp.racine(3)) == avant
    texte = (l5["rac"] / "lecture" / "correctifs-aveugles.md").read_text(encoding="utf-8")
    noms = json.loads((l5["rac"] / "lecture" / "correspondance.json").read_text(encoding="utf-8"))
    assert sorted(noms) == [f"C{n:02d}" for n in range(1, 19)]
    assert sorted(noms.values()) == sorted(x["id"] for x in l5["plan"]["relus"] + l5["plan"]["m8_p3"])
    assert texte.count("\n## C") == 18 and texte.count("VRAI-CORRECTIF") == 17
    for interdit in ("M8", "M11", "M12", "helium", "neon", "gemini", "clones-p5", "clones-m8", "P5-", "P3-", "rac5",
                     "REVUE-MD", "NOTE.md", "LISEZ", l5["tmp"].name):
        assert interdit.lower() not in texte.lower(), interdit
    assert "[masqué]" in texte
    [vide] = [n for n, i in noms.items() if i == "P5/M12/frugal-9-3/e1"]
    bloc = texte.split(f"## {vide} : ")[1].split("\n## ")[0]
    assert bloc.splitlines()[0].startswith("story frugal-9-3, départ ") and bloc.split()[-2:] == ["aucun", "correctif"]
    assert not any(i in affiche for i in noms.values())


def test_masquage_epargne_le_vrai_code(tmp_path):
    code = ['m8_count = M8_MAX + m12', '<path d="M12 4L2 20h20z"/>', "<path d='M8,5v14l11-7z M11-3 M12.5 2'/>"]
    for ligne in code:
        assert p5.anonyme(ligne, tmp_path) == ligne
    assert p5.anonyme("avis (M11), M12 : Gemini, essai M8.", tmp_path) == \
        "avis ([masqué]), [masqué] : [masqué], essai [masqué]."


def test_lecture_ordre_tire_au_sort_hors_du_plan(l5):
    """L'ordre ne se reconstruit pas depuis le plan et la graine commités ; seul --rejouer le retire."""
    corr = l5["rac"] / "lecture" / "correspondance.json"
    assert lance(l5, "lecture") == 0
    un = corr.read_text(encoding="utf-8")
    assert lance(l5, "lecture") == 3 and corr.read_text(encoding="utf-8") == un
    assert lance(l5, "lecture", "--rejouer") == 0
    assert corr.read_text(encoding="utf-8") != un  # même ordre deux fois : une chance sur 18!


def test_lecture_refuse_essai_manquant(l5, capsys):
    (sortie(l5, "P5/M12/usine-6-12/e3") / "resultat.json").unlink()
    assert lance(l5, "lecture") == 3
    assert "P5/M12/usine-6-12/e3 : livré absent (M12 : commande `relus`)" in capsys.readouterr().out
    assert not (l5["rac"] / "lecture").exists()


def test_lecture_ne_reecrit_pas_sans_rejouer(l5, capsys):
    assert lance(l5, "lecture") == 0
    corr = l5["rac"] / "lecture" / "correspondance.json"
    corr.write_text('{"C01": "gardée"}\n', encoding="utf-8")
    assert lance(l5, "lecture") == 3
    assert "existe déjà ; --rejouer" in capsys.readouterr().out
    assert json.loads(corr.read_text(encoding="utf-8")) == {"C01": "gardée"}
    assert lance(l5, "lecture", "--rejouer") == 0
    assert len(json.loads(corr.read_text(encoding="utf-8"))) == 18
