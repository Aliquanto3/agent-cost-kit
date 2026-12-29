"""Tests à sec de la phase 4 du banc 0.34.0 (M9 et M10, bancs/phase2-0.34.0/banc_p4.py).

`agy`, `claude` et `vibe` sont de faux exécutables ; aucun modèle réel. Fixtures partagées avec P3 et M8.
"""

import csv
import json
import os
import subprocess
from pathlib import Path

import pytest
from test_banc_m8 import AGY, MESURER
from test_banc_p2 import BANC, banc, bp, git, sans_vrai_agy  # noqa: F401 - fixtures partagées
from test_banc_p3 import (  # noqa: F401
    R0,
    b3,
    installer,
    instantane,
    juge,
    lance,
    p3,
    pose_cout,
    prepare,
)

bp.module_p4()
import banc_p4 as p4  # noqa: E402

M9 = "P4/M9/usine-6-12/e1"
M10 = "P4/M10/usine-6-12/e1"
USINE = "usine-6-12"
AUTRE = "P4/M10/frugal-9-3/e1"

# Une entrée de "passes" par appel d'Opus : corrige ("code", "md" ou rien), important (None : pas de ligne).
CLAUDE = r'''
import json, os, re, subprocess, sys
from pathlib import Path

if "--version" in sys.argv:
    print("9.9.9 (faux)")
    sys.exit(0)
etat = Path(os.environ["FAUX_P3_ETAT"])
r = json.loads((etat / "m8.json").read_text(encoding="utf-8"))
consigne = sys.stdin.buffer.read().decode("utf-8")
journal = etat / "claude.jsonl"
n = len(journal.read_text(encoding="utf-8").splitlines()) if journal.exists() else 0
with open(journal, "a", encoding="utf-8") as f:
    f.write(json.dumps({"argv": sys.argv[1:], "consigne": consigne, "cwd": os.getcwd()}) + "\n")
passes = r.get("passes") or [{"important": 0}]
p = passes[min(n, len(passes) - 1)]
if p.get("corrige"):
    Path("fix%d.%s" % (n, "py" if p["corrige"] == "code" else "md")).write_text("c = 1\n", encoding="utf-8")
    for a in (["add", "."], ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
                             "commit", "-q", "-m", "fix: revue %d" % n]):
        subprocess.run(["git", *a], check=True, stdout=subprocess.DEVNULL)
sid = sys.argv[sys.argv.index("--session-id") + 1]
projet = Path(os.environ["CLAUDE_CONFIG_DIR"], "projects", re.sub(r"[^A-Za-z0-9]", "-", str(Path.cwd().resolve())))
projet.mkdir(parents=True, exist_ok=True)
(projet / (sid + ".jsonl")).write_text(json.dumps({
    "type": "assistant", "timestamp": "2026-12-25T10:00:00Z", "requestId": sid, "cwd": os.getcwd(), "message": {
        "role": "assistant", "id": sid, "model": "claude-opus-5-6",
        "usage": {"input_tokens": 100000, "output_tokens": 10000}, "content": [
            {"type": "tool_use", "id": str(i), "name": nom, "input": entree}
            for i, (nom, entree) in enumerate(r.get("outils_opus", []))]}}) + "\n", encoding="utf-8")
print("Rapport de passe")
if p.get("important") is not None:
    print("Important : %d" % p["important"])
'''


def transcription(dossier: Path, nom: str, role: str, modele: str, entree: int) -> None:
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / f"agent-{nom}.meta.json").write_text(json.dumps({"agentType": "agent-cost-kit:" + role}),
                                                    encoding="utf-8")
    (dossier / f"agent-{nom}.jsonl").write_text(json.dumps({
        "type": "assistant", "timestamp": "2026-12-22T10:00:00Z", "requestId": nom, "message": {
            "role": "assistant", "id": nom, "model": modele, "content": [],
            "usage": {"input_tokens": entree, "output_tokens": 0}}}) + "\n", encoding="utf-8")


SID_R0 = "11111111-0000-4000-8000-000000000001"


@pytest.fixture
def b4(b3, monkeypatch, gabarit):  # noqa: F811
    """R0 de `usine-6-12` e1 : commit du dev, commit de revue (à ne jamais voir), banc-shas.txt, transcriptions."""
    plan = p4.generer_plan()
    plan["stories"], plan["reference"] = b3["plan"]["stories"], b3["plan"]["reference"]
    chemin = b3["tmp"] / "banc" / "plans" / "P4.json"
    chemin.write_text(json.dumps(plan), encoding="utf-8")
    monkeypatch.setenv("BANC_P4_RACINE", str(b3["tmp"] / "rac4"))
    r0 = b3["p2"] / "clones" / R0.replace("/", "-")
    sous = b3["tmp"] / "claude-config" / "projects" / "r0" / SID_R0 / "subagents"
    # les commits sont datés : sans recopie, leurs SHA changeraient et `prep` serait rejoué à chaque test
    dev, tete = gabarit("b4", lambda: pose_r0(r0, b3["p2"] / "out" / R0.replace("/", "__"), sous))
    return {**b3, "plan": plan, "plan_path": chemin, "rac": b3["tmp"] / "rac4", "r0": r0, "dev": dev, "tete": tete,
            "sous": sous}


def pose_r0(r0: Path, out: Path, sous: Path) -> tuple[str, str]:
    """Partie sur disque de `b4`. Rend le commit du dev et la tête."""
    dev = git(["rev-parse", "HEAD"], r0)
    (r0 / "suite_r0.py").write_text("SECRET_SUITE = 1\n", encoding="utf-8")
    git(["add", "."], r0)
    git(["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", "commit", "-q",
         "-m", "fix: SECRET-REVUE-R0"], r0)
    tete = git(["rev-parse", "HEAD"], r0)
    (out / "banc-shas.txt").write_text(f"{dev}\n{tete}\n", encoding="utf-8")
    bp.ecrit_json(out / "resultat.json", {**bp.lit_json(out / "resultat.json"), "head_apres": tete})
    bp.ecrit_json(out / "orchestrateur" / "appel.json", {"sessions": [{"id": SID_R0}, {"id": "memory"}]})
    transcription(sous, "a", "second-avis", "claude-haiku-5-5", 100000)
    transcription(sous, "b", "reviewer", "claude-opus-5-6", 100000)
    transcription(sous, "c", "dev-story", "claude-sonnet-5-6", 900000)  # hors de la part rejouée
    return dev, tete


@pytest.fixture
def m9(b4, monkeypatch):
    monkeypatch.setattr(bp, "LANCER_ROLE", Path(os.environ["VRAI_ROLE"]))
    mesurer = b4["tmp"] / "mesurer_m9.py"
    mesurer.write_text(MESURER, encoding="utf-8")
    monkeypatch.setattr(bp, "MESURER", mesurer)
    installer(b4["tmp"] / "bin", "agy", AGY)
    installer(b4["tmp"] / "bin", "claude", CLAUDE)

    def regler(**k):
        (b4["etat"] / "m8.json").write_text(json.dumps(k), encoding="utf-8")

    def lus(nom):
        p = b4["etat"] / f"{nom}.jsonl"
        return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []

    regler()
    prepare(b4)
    return {**b4, "regler": regler, "agy": lambda: lus("agy"), "claude": lambda: lus("claude"),
            "clone": b4["rac"] / "clones-m9" / "P4-M9-usine-6-12-e1", "out": b4["rac"] / "out" / "P4__M9__usine-6-12__e1"}


def joue(b, *options) -> int:
    return lance(b, "m9", "--only", M9, "--sans-sync", "--sans-oracles", *options)


def res(b) -> dict:
    return json.loads((b["out"] / "resultat.json").read_text(encoding="utf-8"))


def objets(clone: Path) -> str:
    noms = git(["cat-file", "--batch-all-objects", "--batch-check=%(objectname)"], clone).split()
    return "".join(git(["cat-file", "-p", o], clone) for o in noms)


# ---------------------------------------------------------------- plan

def test_les_trois_plans_commites_sont_regeneres_a_l_identique(tmp_path):
    for phase, nom in (("2", "P2.json"), ("3", "P3.json"), ("4", "P4.json")):
        sortie = tmp_path / nom
        assert bp.main(["plan", "--phase", phase, "--sortie", str(sortie)]) == 0
        assert sortie.read_text(encoding="utf-8").splitlines() == \
            (BANC / "plans" / nom).read_text(encoding="utf-8").splitlines()


def test_plan_p4_contenu():
    plan = p4.generer_plan()
    assert (plan["phase"], plan["graine"]) == (4, 344)
    ids = [f"{s}/e{k}" for s in ("frugal-9-3", "usine-6-12") for k in (1, 2, 3)]
    assert sorted(e["id"] for e in plan["essais"]) == ["P4/M10/" + i for i in ids]
    assert sorted(m["id"] for m in plan["m9"]) == ["P4/M9/" + i for i in ids]
    assert all(m["source"] == "P2/R0/" + m["id"].split("/", 2)[2] for m in plan["m9"])
    assert {(e["max_price"], e["reserve"]) for e in plan["essais"]} == {(6.0, 7.0)}
    assert {m["reserve"] for m in plan["m9"]} == {3.6}
    assert sorted(plan["contre_revues"]) == sorted(x["id"] for x in plan["essais"] + plan["m9"])
    assert set(plan["clones_juge"]) == set(plan["contre_revues"])
    assert sorted(int(n[-2:]) for n in plan["clones_juge"].values()) == list(range(1, 13))
    assert plan["agy"] == {"nom": "Helium", "modele": "gemini-helium-medium", "time_limit": 3600}
    assert plan["plafonds"]["total"] == 30.0 and "neon" not in plan


def test_points_du_dev_de_chaque_essai_r0():
    assert set(p4.POINTS_DEV) == {(m["story"], m["essai"]) for m in p4.generer_plan()["m9"]}
    for texte in p4.POINTS_DEV.values():  # rien qui dise d'où vient l'avis
        assert texte and not any(x in texte.lower() for x in ("second avis", "haiku", "c:/", "p2-r0"))


def test_helium_accepte_et_tarife():
    import sys
    sys.path.insert(0, str(bp.KIT / "scripts"))
    import lancer_role
    assert lancer_role.modele_agy("gemini-helium-medium", None) == ("gemini-helium-medium", "medium")
    prix = p3.mc.prix("gemini-helium-medium")
    assert (prix["entree"], prix["sortie"], prix["lecture"]) == (1.5, 7.5, 0.075)


# ---------------------------------------------------------------- M9 : clone et appels

def test_essai_m9_repart_du_dev_de_r0_sans_rien_de_la_suite(m9):
    avant, fichiers = (git(["rev-parse", "HEAD"], m9["r0"]), git(["status", "--porcelain"], m9["r0"])), \
        instantane(m9["p2"])
    assert joue(m9) == 0
    r = res(m9)
    assert r["incidents"] == [] and r["a_rejouer"] is False
    assert (r["sha_dev"], r["head_r0"], r["head_apres"]) == (m9["dev"], m9["tete"], m9["dev"])
    assert (git(["rev-parse", "HEAD"], m9["r0"]), git(["status", "--porcelain"], m9["r0"])) == avant
    assert instantane(m9["p2"]) == fichiers  # la racine de P2 n'est que lue
    with pytest.raises(subprocess.CalledProcessError):
        git(["cat-file", "-e", m9["tete"]], m9["clone"])
    assert "SECRET" not in objets(m9["clone"]) and not (m9["clone"] / "suite_r0.py").exists()

    [a], [c] = m9["agy"](), m9["claude"]()
    assert "livre_r0.py" in a["diff"] and "SECRET" not in a["diff"] + a["clone"]
    refus = a["reglages"]["permissions"]["deny"]
    for dossier in (m9["p2"], bp.racine(3), m9["rac"] / "clones-juge"):
        d = dossier.resolve()
        assert f"read_file({d.as_posix()[len(d.drive):]})" in refus
    assert c["consigne"].startswith("Revue de la story usine-6-12 dans le clone ")
    assert "CONSTAT-X" in c["consigne"] and "Important : N" in c["consigne"]
    assert f"commit du dev {m9['dev']}" in c["consigne"] and "`MISTRAL_SA_TOKEN_PATH` non testé" in c["consigne"]
    assert not any(x in c["consigne"] for x in ("Helium", "Haiku", "antigravity", "gemini", m9["tete"]))
    argv = c["argv"]
    assert argv[argv.index("--model") + 1] == "opus" and argv[argv.index("--max-budget-usd") + 1] == "3.0"

    assert r["passes"] == 1 and r["modele_helium"] == "gemini-helium-medium"
    assert r["couts"]["helium"] == pytest.approx(0.24, abs=1e-4)  # 100k x 1,5 + 200k x 0,075 + 10k x 7,5
    [opus] = r["couts"]["opus"]
    assert opus > 0 and r["cout_usd"] == pytest.approx(0.24 + opus, abs=1e-3) and "cout_reserve_usd" not in r
    assert r["detail_passes"] == [{"passe": 1, "cout_usd": opus, "sha_revu": m9["dev"], "head": m9["dev"],
                                   "correctif_code": False, "important": 0}]
    assert (m9["out"] / "helium" / "appel.json").is_file() and (m9["out"] / "opus-1" / "appel.json").is_file()
    assert p3.engage(m9["rac"], m9["plan"]) == r["cout_usd"]
    journal = list(csv.DictReader(Path(os.environ["BANC_JOURNAL"]).read_text(encoding="utf-8").splitlines()))
    assert {(x["phase"], x["configuration"]) for x in journal} == {("4", "M9")}


@pytest.mark.parametrize("passes, attendues", [
    ([{"corrige": "code", "important": 1}, {"important": 0}], 2),
    ([{"corrige": "md", "important": 1}], 1),  # correctif Markdown seul
    ([{"important": 2}], 1),  # Important annoncé sans commit
    ([{"corrige": "code", "important": 0}], 1),  # commit sans Important
    ([{"corrige": "code", "important": 2}] * 4, 3),  # jamais de 4e
    ([{"important": None}, {"important": 0}], 2),  # rapport illisible : la suivante part
])
def test_regle_des_passes(m9, passes, attendues):
    m9["regler"](passes=passes)
    assert joue(m9) == 0
    r = res(m9)
    assert r["incidents"] == [] and r["passes"] == attendues == len(m9["claude"]()) == len(r["couts"]["opus"])
    assert len(m9["agy"]()) == 1  # Helium n'est pas rappelé
    assert r["cout_usd"] == pytest.approx(r["couts"]["helium"] + sum(r["couts"]["opus"]), abs=1e-3)
    for n, c in enumerate(m9["claude"]()[1:], 2):
        assert c["consigne"].startswith(f"Passe {n} de revue") and "CONSTAT-X" not in c["consigne"]
        assert f"{r['detail_passes'][n - 2]['sha_revu']}..HEAD" in c["consigne"]
    illisible = [x for x in r["notes"] if "rapport illisible" in x]
    assert bool(illisible) == (passes[0]["important"] is None)


@pytest.mark.parametrize("rapport, attendu", [
    ("x\nImportant : 0\n", 0), ("**Important** : 2\n", 2), ("Important : 1\ntexte\nImportant : 0", 0),
    ("aucun Important : 3 ici", None), ("", None),
    ("```\nImportant : 1\n```\n", 1), ("Important : 2\nVerdict : rien à corriger", None),  # pas en dernière ligne
    ("Important : 2 corrigés, 1 reporté", None),
])
def test_ligne_important(rapport, attendu):
    assert p4.important(rapport) == attendu


@pytest.mark.parametrize("reglage, incident", [
    ({"reponse": ""}, "Helium : réponse vide (code 1 : rapport_vide)"),
    ({"outils": "R0"}, "M9 : accès interdit de Helium : view_file racine P2"),
    ({"outils": "P3"}, "M9 : accès interdit de Helium : view_file racine P3"),
])
def test_avis_vide_ou_acces_interdit_opus_non_appele(m9, reglage, incident):
    cibles = {"R0": m9["r0"] / "suite_r0.py", "P3": bp.racine(3) / "juge" / "x.json"}
    if "outils" in reglage:
        reglage = {"outils": [["view_file", {"AbsolutePath": str(cibles[reglage["outils"]])}]]}
    m9["regler"](**reglage)
    assert joue(m9) == 1
    r = res(m9)
    assert len(r["incidents"]) == 1 and r["incidents"][0].startswith(incident)
    assert m9["claude"]() == [] and r["passes"] == 0 and r["a_rejouer"] is True


def test_acces_d_opus_a_la_racine_de_r0_incident(m9):
    m9["regler"](outils_opus=[["Read", {"file_path": str(m9["r0"] / "suite_r0.py")}]],
                 passes=[{"corrige": "code", "important": 1}])
    assert joue(m9) == 1
    assert res(m9)["incidents"][0].startswith("M9 : accès d'Opus à un banc antérieur : Read racine P2")
    assert len(m9["claude"]()) == 1 and bp.a_jouer(m9["rac"], {"id": M9}) is False


def test_sha_du_dev_hors_du_livre_essai_saute(m9, capsys):
    fichier = m9["p2"] / "out" / R0.replace("/", "__") / "banc-shas.txt"
    fichier.write_text("0" * 40 + "\n", encoding="utf-8")
    assert joue(m9) == 1
    assert "absent ou non ancêtre du livré" in capsys.readouterr().out and m9["agy"]() == []
    fichier.unlink()
    assert joue(m9) == 1
    assert "banc-shas.txt absent ou vide" in capsys.readouterr().out and not m9["out"].exists()


# ---------------------------------------------------------------- M9 : plafond

def test_plafond_de_30_dollars_avant_l_essai(m9, capsys):
    pose_cout(m9, AUTRE, 26.41)
    assert joue(m9) == 3
    assert "ARRÊT : plafond : 30.01 $ avec cet essai M9 (plafond 30 $)" in capsys.readouterr().out
    assert m9["agy"]() == [] and m9["claude"]() == []


def test_plafond_de_30_dollars_avant_chaque_passe(m9, capsys):
    m9["regler"](passes=[{"corrige": "code", "important": 1}])
    pose_cout(m9, AUTRE, 26.4)  # 30 $ avec la réserve : la passe 1 part, la 2 ne tient plus
    assert joue(m9) == 3
    r = res(m9)
    assert len(m9["claude"]()) == 1 and r["passes"] == 1
    assert r["incidents"][0].startswith("M9 : plafond : passe 2 d'Opus non lancée (")
    assert "plafond 30 $" in r["incidents"][0] and "ARRÊT : plafond atteint" in capsys.readouterr().out
    assert bp.a_jouer(m9["rac"], {"id": M9}) is False


def test_passe_non_mesuree_comptee_au_plus_cher(m9):
    m9["regler"](passes=[{"corrige": "code", "important": 1}, {"important": 0}])
    mesurer = bp.MESURER
    casse = m9["tmp"] / "casse.py"  # la mesure de la passe 1 seule échoue
    casse.write_text("import runpy, sys\nif any(a.endswith('opus-1') for a in sys.argv):\n    sys.exit(1)\n"
                     f"runpy.run_path({str(mesurer)!r}, run_name='__main__')\n", encoding="utf-8")
    bp.MESURER = casse
    try:
        assert joue(m9) == 1
    finally:
        bp.MESURER = mesurer
    r = res(m9)
    assert r["cout_usd"] is None and r["couts"]["opus"][0] is None
    attendu = 0.24 + 3.0 + r["couts"]["opus"][1]  # Helium et passe 2 mesurés, passe 1 à son plafond
    assert r["cout_reserve_usd"] == pytest.approx(attendu, abs=1e-3)
    assert p3.engage(m9["rac"], m9["plan"]) == r["cout_reserve_usd"]


def test_pilote_coupe_pendant_la_passe_2_compte_les_passes_lancees(m9, monkeypatch):
    m9["regler"](passes=[{"corrige": "code", "important": 1}])
    vrai, vus = subprocess.run, []

    def coupe(args, *a, **k):
        if "reviewer" in args:
            vus.append(args)
            if len(vus) == 2:
                raise KeyboardInterrupt
        return vrai(args, *a, **k)

    with monkeypatch.context() as m:
        m.setattr(subprocess, "run", coupe)
        with pytest.raises(KeyboardInterrupt):
            joue(m9)
    prepare(m9)
    assert res(m9)["incidents"] == ["essai interrompu (pilote coupé)"]
    opus_1 = bp.cout_appels(m9["out"] / "opus-1")
    assert opus_1 > 0 and p3.engage(m9["rac"], m9["plan"]) == pytest.approx(0.24 + opus_1 + 3.0, abs=1e-3)


def test_spec_du_dev_sous_un_autre_nom_cachee_a_helium_et_donnee_a_opus(m9):
    """`usine-6-12` e1 de R0 : sans cela, Opus croirait le clone sans spec et en créerait une seconde."""
    spec = Path(m9["plan"]["stories"][USINE]["spec"]).with_name("spec-du-dev.md").as_posix()
    git(["checkout", "-q", "--detach", m9["dev"]], m9["r0"])
    (m9["r0"] / spec).parent.mkdir(parents=True, exist_ok=True)
    (m9["r0"] / spec).write_text("# Story\nSPEC-DU-DEV\n", encoding="utf-8")
    git(["add", "-f", spec], m9["r0"])
    git(["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", "commit", "-q",
         "-m", "docs: spec"], m9["r0"])
    dev = git(["rev-parse", "HEAD"], m9["r0"])
    out = m9["p2"] / "out" / R0.replace("/", "__")
    (out / "banc-shas.txt").write_text(dev + "\n", encoding="utf-8")
    bp.ecrit_json(out / "resultat.json", {**bp.lit_json(out / "resultat.json"), "head_apres": dev})
    assert joue(m9) == 0
    [a], [c] = m9["agy"](), m9["claude"]()
    assert "SPEC-DU-DEV" not in a["diff"] + a["clone"]
    assert f"({spec})" in c["consigne"] and "n'a pas de spec de story" not in c["consigne"]
    assert (m9["clone"] / spec).is_file()


def test_commandes_m8_et_m9_selon_le_plan(m9):
    assert lance(m9, "m8") == 64
    assert lance(m9, "run", "--only", M9) == 64
    assert bp.main(["m9", str(m9["tmp"] / "banc" / "plans" / "P3.json")]) == 64
    assert m9["agy"]() == []


@pytest.mark.parametrize("ailleurs", ["p2", "p3"])
def test_racine_de_p4_dans_celle_d_un_banc_anterieur_refusee(b4, monkeypatch, capsys, ailleurs):
    base = b4["p2"] if ailleurs == "p2" else bp.racine(3)
    monkeypatch.setenv("BANC_P4_RACINE", str(base / "p4"))
    assert lance(b4, "prep", "--sans-sync") == 64 and not (base / "p4").exists()
    assert "BANC_P4_RACINE est dans la racine de P2, de P3" in capsys.readouterr().out


# ---------------------------------------------------------------- M10, juge, bilan

def test_m10_par_helium_et_run_sans_only_limite_a_usine(b4, monkeypatch, capsys):
    prepare(b4)
    assert lance(b4, "statut") == 0
    lances = []
    with monkeypatch.context() as m:
        m.setattr(bp, "run_plan", lambda chemin, **k: lances.append(k["only"]) or 0)
        assert lance(b4, "run") == 0
    assert sorted(lances[0]) == [f"P4/M10/usine-6-12/e{k}" for k in (1, 2, 3)]
    assert lance(b4, "run", "--only", M10, "--sans-oracles") == 0
    out = b4["rac"] / "out" / M10.replace("/", "__")
    r = bp.lit_json(out / "resultat.json")
    assert r["incidents"] == [] and r["config"] == "M10" and r["modele_helium"] == "gemini-helium-medium"
    argv = json.loads((b4["etat"] / "neon-argv.json").read_text(encoding="utf-8"))
    assert argv[argv.index("--modele") + 1] == "gemini-helium-medium"
    assert p3.cout_neon(out) == pytest.approx(0.24, abs=1e-4)
    refuses = [argv[i + 1] for i, x in enumerate(argv) if x == "--interdire-lecture"]
    assert b4["p2"].resolve().as_posix() in refuses and bp.racine(3).as_posix() in refuses


def test_juge_p4_sans_r0_et_bilan_avec_la_part_rejouee(m9, capsys):
    assert joue(m9) == 0
    assert juge(m9) == 0
    [v] = m9["appels"]()
    assert Path(v["cwd"]).name == m9["plan"]["clones_juge"][M9] and "M9" not in v["consigne"]
    r = res(m9)
    capsys.readouterr()
    part = p4.part_r0(m9["plan"]["r0"][0])
    # Haiku 100k en entrée et Opus 100k en entrée ; le dev-story (900k) n'y est pas
    attendu = sum(p3.mc.couts(p3.mc.appels(m9["sous"] / f"agent-{n}.jsonl"))["cout"] for n in ("a", "b"))
    assert part == pytest.approx(attendu, abs=1e-4) and part > 0
    assert lance(m9, "bilan") == 0
    sortie = capsys.readouterr().out
    assert f"usine-6-12 M9 : part rejouée {r['cout_usd']:.2f} $, même part de R0 {part:.2f} $" in sortie
    lignes = list(csv.DictReader((m9["rac"] / "bilan" / "bilan-p4.csv").read_text(encoding="utf-8").splitlines()))
    [ligne] = [x for x in lignes if x["config"] == "M9" and x["story"] == USINE and x["essai"] == "1"]
    assert float(ligne["cout_usd"]) == pytest.approx(2.0 - part + r["cout_usd"], abs=1e-3)
    assert ligne["passes"] == "1" and ligne["jugement"].endswith("jugement.json")

    (m9["sous"] / "agent-a.jsonl").unlink()  # plus de session Haiku : introuvable, jamais 0
    (m9["sous"] / "agent-a.meta.json").unlink()
    assert p4.part_r0(m9["plan"]["r0"][0]) is None
    assert lance(m9, "bilan") == 0
    assert f"part rejouée {r['cout_usd']:.2f} $, même part de R0 inconnu" in capsys.readouterr().out
    lignes = list(csv.DictReader((m9["rac"] / "bilan" / "bilan-p4.csv").read_text(encoding="utf-8").splitlines()))
    [ligne] = [x for x in lignes if x["config"] == "M9" and x["story"] == USINE and x["essai"] == "1"]
    assert (ligne["cout_usd"], ligne["part_r0"]) == ("inconnu", "inconnu")
