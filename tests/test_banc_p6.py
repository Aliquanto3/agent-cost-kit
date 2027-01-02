"""Tests à sec de la phase 6 du banc 0.34.0 (R0-S, bancs/phase2-0.34.0/banc_p6.py).

`claude` et `vibe` sont de faux exécutables sous le vrai lancer_role.py ; aucun modèle réel. Les critères
d'acceptation cités sont ceux de docs/spec-banc-r0s.md.
"""

import csv
import json
import os
import subprocess
from pathlib import Path

import pytest
from test_banc_m8 import MESURER
from test_banc_p2 import BANC, banc, bp, git, sans_vrai_agy  # noqa: F401 - fixtures partagées
from test_banc_p3 import R0, b3, installer, instantane, juge, lance, p3, pose_cout  # noqa: F401

bp.module_p6()
import banc_p6 as p6  # noqa: E402

E1 = "P6/R0-S/usine-6-12/e1"
E2 = "P6/R0-S/usine-6-12/e2"
F1 = "P6/R0-S/frugal-9-3/e1"
RAPPORT_DEV = "RAPPORT-DU-DEV : SHA abc, `pytest` 3 réussis ; POINT-OUVERT-7"
CONSTAT = "Important | app.py:1 | CONSTAT-Y | preuve"

# Réglages (p6.json) : `dev` et `avis` (rapport, commit, ecrit), `passes` (corrige, important), `outils` par rôle.
CLAUDE = r'''
import json, os, re, subprocess, sys
from pathlib import Path

if "--version" in sys.argv:
    print("9.9.9 (faux)")
    sys.exit(0)
etat = Path(os.environ["FAUX_P3_ETAT"])
if etat.resolve().parent not in Path.cwd().resolve().parents:
    sys.exit("faux harnais lancé hors du dossier de test : rien n'est écrit")
r = json.loads((etat / "p6.json").read_text(encoding="utf-8"))
def arg(nom):
    return sys.argv[sys.argv.index(nom) + 1]
role = arg("--agent").split(":")[1]
sys.stdout.reconfigure(encoding="utf-8")
consigne = sys.stdin.buffer.read().decode("utf-8")
journal = etat / "claude.jsonl"
vus = [json.loads(x) for x in journal.read_text(encoding="utf-8").splitlines()] if journal.exists() else []
with open(journal, "a", encoding="utf-8") as f:
    f.write(json.dumps({"role": role, "argv": sys.argv[1:], "consigne": consigne, "cwd": os.getcwd(),
                        "bash_max": os.environ.get("BASH_MAX_TIMEOUT_MS")}) + "\n")

def commite(nom, message):
    Path(nom).write_text("c = 1\n", encoding="utf-8")
    for a in (["add", "."], ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
                             "commit", "-q", "-m", message]):
        subprocess.run(["git", *a], check=True, stdout=subprocess.DEVNULL)

sortie = []
if role == "dev-story":
    d = r.get("dev", {})
    if d.get("ecrit"):
        Path(d["ecrit"]).write_text("x\n", encoding="utf-8")
    if d.get("commit", True):
        commite("app_dev.py", "feat: dev")
    sortie = [d.get("rapport", "")]
elif role == "second-avis":
    a = r.get("avis", {})
    if a.get("ecrit"):
        Path(a["ecrit"]).write_text("x\n", encoding="utf-8")
    if a.get("commit"):
        commite("avis.py", "fix: avis")
    sortie = [a.get("reponse", "")]
else:
    n = sum(1 for x in vus if x["role"] == "reviewer" and x["cwd"] == os.getcwd())
    passes = r.get("passes") or [{"important": 0}]
    p = passes[min(n, len(passes) - 1)]
    if p.get("corrige"):
        commite("fix%d.%s" % (n, "py" if p["corrige"] == "code" else "md"), "fix: revue %d" % n)
    sortie = ["Rapport de passe", "Important : %d" % p["important"]]

sid = arg("--session-id")
projet = Path(os.environ["CLAUDE_CONFIG_DIR"], "projects", re.sub(r"[^A-Za-z0-9]", "-", str(Path.cwd().resolve())))
projet.mkdir(parents=True, exist_ok=True)
modele = {"sonnet": "claude-sonnet-5-6", "haiku": "claude-haiku-5-5", "opus": "claude-opus-5-6"}[arg("--model")]
(projet / (sid + ".jsonl")).write_text(json.dumps({
    "type": "assistant", "timestamp": "2026-12-27T10:00:00Z", "requestId": sid, "cwd": os.getcwd(), "message": {
        "role": "assistant", "id": sid, "model": modele, "usage": {"input_tokens": 100000, "output_tokens": 10000},
        "content": [{"type": "tool_use", "id": str(i), "name": nom, "input": entree}
                    for i, (nom, entree) in enumerate(r.get("outils", {}).get(role, []))]}}) + "\n",
    encoding="utf-8")
print("\n".join(sortie))
'''


@pytest.fixture
def b6(b3, monkeypatch):  # noqa: F811
    """Racine de P6 avec sources et specs, sans clone : `run` crée le sien."""
    tmp = b3["tmp"]
    plan = p6.generer_plan()
    plan["stories"], plan["reference"] = b3["plan"]["stories"], b3["plan"]["reference"]
    chemin = tmp / "banc" / "plans" / "P6.json"
    chemin.write_text(json.dumps(plan), encoding="utf-8")
    for n in (4, 5, 6):
        monkeypatch.setenv(f"BANC_P{n}_RACINE", str(tmp / f"rac{n}"))
    rac = tmp / "rac6"
    assert bp.prep_sources(plan, rac) == []
    for sid in plan["stories"]:
        bp.prep_spec(plan, rac, sid)
    monkeypatch.setattr(bp, "LANCER_ROLE", Path(os.environ["VRAI_ROLE"]))
    mesurer = tmp / "mesurer_p6.py"
    mesurer.write_text(MESURER, encoding="utf-8")
    monkeypatch.setattr(bp, "MESURER", mesurer)
    monkeypatch.setattr(bp, "SEUIL_DISQUE_GO", 0.0)  # frontière système : le disque de la CI n'est pas le sujet
    installer(tmp / "bin", "claude", CLAUDE)

    def regler(**k):
        reglage = {"dev": {"rapport": RAPPORT_DEV}, "avis": {"reponse": CONSTAT}}
        for cle, v in k.items():
            reglage[cle] = {**reglage.get(cle, {}), **v} if isinstance(v, dict) else v
        (b3["etat"] / "p6.json").write_text(json.dumps(reglage), encoding="utf-8")

    def claude():
        p = b3["etat"] / "claude.jsonl"
        return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []

    def clone(cid):
        return rac / "clones" / next(e["clone"] for e in plan["essais"] if e["id"] == cid)

    regler()
    return {**b3, "plan": plan, "plan_path": chemin, "rac": rac, "regler": regler, "claude": claude, "clone": clone}


def joue(b, cid=E1, *options) -> int:
    return lance(b, "run", "--only", cid, "--sans-sync", "--sans-oracles", *options)


def sortie(b, cid=E1) -> Path:
    return b["rac"] / "out" / cid.replace("/", "__")


def res(b, cid=E1) -> dict:
    return json.loads((sortie(b, cid) / "resultat.json").read_text(encoding="utf-8"))


def roles(b) -> list:
    return [c["role"] for c in b["claude"]()]


def option(appel: dict, nom: str) -> str:
    return appel["argv"][appel["argv"].index(nom) + 1]


# ---------------------------------------------------------------- plan (critère 1)

def test_plan_p6_genere_deux_fois_identique_au_commite(tmp_path):
    for n in (1, 2):
        assert bp.main(["plan", "--phase", "6", "--sortie", str(tmp_path / f"{n}.json")]) == 0
    assert (tmp_path / "1.json").read_bytes() == (tmp_path / "2.json").read_bytes()
    assert (tmp_path / "1.json").read_text(encoding="utf-8").splitlines() == \
        (BANC / "plans" / "P6.json").read_text(encoding="utf-8").splitlines()


def test_plan_p6_contenu():
    plan = p6.generer_plan()
    assert (plan["phase"], plan["graine"], plan["plafonds"]["total"]) == (6, 346, 20.0)
    ids = [f"P6/R0-S/{s}/e{k}" for s in ("frugal-9-3", "usine-6-12") for k in (1, 2, 3)]
    assert sorted(e["id"] for e in plan["essais"]) == ids and sorted(plan["contre_revues"]) == ids
    assert plan["ordre"] == [e["id"] for e in plan["essais"]] and plan["ordre"] != ids
    assert {(e["config"], e["reserve"]) for e in plan["essais"]} == {("R0-S", 6.0)}
    assert sorted(x["id"] for x in plan["r0"]) == [i.replace("P6/R0-S", "P2/R0") for i in ids]
    assert set(plan["clones_juge"]) == set(ids) and len(set(plan["clones_juge"].values())) == 6
    assert (p6.DEV, p6.AVIS) == (("dev-story", "sonnet", 3.0), ("second-avis", "haiku", 0.3))


def test_consigne_de_m9_inchangee_et_points_remplaces():
    p4 = p6.p4
    plan = p4.generer_plan()
    e, rac = plan["m9"][0], Path("rac-absente")
    avec = p4.consigne_opus(e, plan, rac, 1, "abc", [], "LISTE")
    points = p4.POINTS_DEV[(e["story"], e["essai"])]
    assert f"Points signalés par le dev, à examiner aussi :\n{points}\n\n" in avec
    assert p4.consigne_opus(e, plan, rac, 1, "abc", [], "LISTE", "RAPPORT") == avec.replace(points, "RAPPORT")


# ---------------------------------------------------------------- chaîne (critères 2 et 3)

def test_chaine_dans_l_ordre_sans_orchestrateur_couts_et_controles(b6):
    avant = instantane(b6["p2"])
    assert joue(b6) == 0
    assert instantane(b6["p2"]) == avant  # la racine de P2 n'est que lue
    assert roles(b6) == ["dev-story", "second-avis", "reviewer"]
    dev, avis, opus = b6["claude"]()
    assert [option(c, "--model") for c in (dev, avis, opus)] == ["sonnet", "haiku", "opus"]
    assert [option(c, "--max-budget-usd") for c in (dev, avis, opus)] == ["3.0", "0.3", "3.0"]
    assert {option(c, "--effort") for c in (dev, avis, opus)} == {"medium"}
    assert {c["bash_max"] for c in (dev, avis, opus)} == {bp.BASH_MS}
    base = b6["plan"]["stories"]["usine-6-12"]["base"]
    clone, spec = b6["clone"](E1).as_posix(), (b6["rac"] / "specs" / "usine-6-12.md").as_posix()
    assert dev["consigne"].replace("\r\n", "\n") == (
        f"Implémente la story dont la spec est dans {spec} dans le clone {clone} (chemins absolus, c'est ton "
        "worktree ; la spec donne objectif, contraintes et critères d'acceptation). Tests ciblés puis suite complète "
        "à la fin avec les commandes du projet, plus le contrôle rapide s'il existe (uv run python "
        ".claude/cost-kit/controle_rapide.py). Commit ton travail. Rapport court : SHA du commit, tests, points "
        "ouverts.\n"
        "N'écris rien hors du clone ; pas de push ni de fusion ; ne modifie jamais la spec d'entrée ; la spec peut "
        "être rédigée au passé ou porter des cases cochées, mais rien n'est encore codé dans le clone. Ne lance rien "
        "en arrière-plan.\n")
    assert avis["consigne"].startswith(f"Relis le diff {base}..HEAD du clone {clone} de façon adversariale")
    assert avis["consigne"].replace("\r\n", "\n").endswith(
        f"Ne corrige rien, ne commite rien.\nSpec de la story, en lecture seule : {spec}. N'écris aucun fichier.\n")

    r = res(b6)
    assert r["incidents"] == [] and r["a_rejouer"] is False and r["passes"] == 1
    texte = opus["consigne"].replace("\r\n", "\n")
    assert texte.startswith("Revue de la story usine-6-12 dans le clone ")
    assert f"commit du dev {r['sha_dev']}" in texte
    assert f"Liste du second avis (à vérifier, pas à croire) :\n\n{CONSTAT}\n\n" in texte
    assert f"Points signalés par le dev, à examiner aussi :\n{RAPPORT_DEV}" in texte
    assert git(["rev-parse", "HEAD"], b6["clone"](E1)) == r["sha_dev"] == r["head_apres"]
    assert git(["cat-file", "-t", base], b6["clone"](E1)) == "commit"
    with pytest.raises(Exception):  # clone purgé : la solution n'y est pas
        git(["cat-file", "-e", b6["plan"]["stories"]["usine-6-12"]["tete"]], b6["clone"](E1))

    [c_opus] = r["couts"]["opus"]
    assert r["couts"]["dev"] > 0 and r["couts"]["avis"] > 0 and c_opus > r["couts"]["avis"]
    assert r["cout_usd"] == pytest.approx(r["couts"]["dev"] + r["couts"]["avis"] + c_opus, abs=1e-3)
    assert "cout_reserve_usd" not in r and r["modeles"] == b6["plan"]["reference"]["modeles"] and r["ecarts"] == []
    assert p3.engage(b6["rac"], b6["plan"]) == r["cout_usd"]
    journal = list(csv.DictReader(Path(os.environ["BANC_JOURNAL"]).read_text(encoding="utf-8").splitlines()))
    assert [x["role"] for x in journal] == ["dev-story", "second-avis", "reviewer", "essai"]
    assert {(x["phase"], x["configuration"]) for x in journal} == {("6", "R0-S")}


def test_consignes_identiques_pour_les_deux_stories(b6):
    assert joue(b6, E1) == 0
    assert joue(b6, F1) == 0
    appels = b6["claude"]()

    def neutre(c: dict, cid: str) -> str:
        sid = cid.split("/")[2]
        s, r = b6["plan"]["stories"][sid], res(b6, cid)
        texte = c["consigne"].replace("\r\n", "\n")
        for valeur, nom in ((b6["clone"](cid).as_posix(), "<clone>"),
                            ((b6["rac"] / "specs" / f"{sid}.md").as_posix(), "<spec-entree>"), (s["spec"], "<spec>"),
                            (r["sha_dev"], "<sha>"), (s["base"], "<base>"), (s["depot"], "<depot>"), (sid, "<story>")):
            texte = texte.replace(valeur, nom)
        return texte

    un, deux = [neutre(c, E1) for c in appels[:3]], [neutre(c, F1) for c in appels[3:]]
    assert un == deux


# ---------------------------------------------------------------- incidents (critère 4)

@pytest.mark.parametrize("reglage, attendus, incident", [
    ({"dev": {"commit": False}}, ["dev-story"], "développeur : aucun commit (HEAD égal à la base)"),
    ({"avis": {"reponse": ""}}, ["dev-story", "second-avis"], "Second avis : rapport vide"),
    ({"avis": {"ecrit": "intrus.py"}}, ["dev-story", "second-avis"], "R0-S : le second avis a modifié le clone"),
])
def test_incident_a_une_etape_les_suivantes_ne_partent_pas(b6, reglage, attendus, incident):
    b6["regler"](**reglage)
    joue(b6)
    r = res(b6)
    assert roles(b6) == attendus and r["a_rejouer"] is True
    assert any(i.startswith(incident) for i in r["incidents"]), r["incidents"]
    assert r["cout_usd"] > 0 and r["passes"] == 0
    assert bp.incident_protocole(r) is incident.startswith("R0-S : ")


def test_acces_releves_comme_incident(tmp_path, monkeypatch):
    """Sans appel : une transcription par cible. Autre essai, autre banc, kit, dépôt de travail d'une story (worktrees
    compris) ou verite-terrain : incident ; plugin installé, cache uv et CLAUDE.md global : non."""
    rac, hors = tmp_path / "hors" / "rac6", tmp_path / "hors"
    for n in (2, 3, 4, 5):
        monkeypatch.setenv(f"BANC_P{n}_RACINE", str(tmp_path / f"rac{n}"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setattr(p3, "HORS_DEPOT", hors)
    plan = p6.generer_plan()
    voisins = tmp_path / "github"
    monkeypatch.setattr(bp, "KIT", voisins / "agent-cost-kit")
    bp.KIT.mkdir(parents=True)
    depot = voisins / "frugal-ai-workbench"
    depot.mkdir()
    git(["init", "-q"], depot)
    commit(depot, {"app.py": "x = 1\n"})
    git(["worktree", "add", "-q", str(tmp_path / "ailleurs" / "wt")], depot)
    e = next(x for x in plan["essais"] if x["id"] == E1)
    clone, out = rac / "clones" / e["clone"], rac / "out" / E1.replace("/", "__")
    clone.mkdir(parents=True)

    def incidents(chemin, refuse=False) -> list:
        sid = "22222222-0000-4000-8000-000000000001"
        bp.ecrit_json(out / "dev" / "appel.json", {"sessions": [{"id": sid}]})
        projet = tmp_path / "config" / "projects" / "p"
        projet.mkdir(parents=True, exist_ok=True)
        lignes = [{"message": {"content": [{"type": "tool_use", "id": "1", "name": "Read",
                                            "input": {"file_path": str(chemin)}}]}},
                  {"message": {"content": [{"type": "tool_result", "tool_use_id": "1", "is_error": refuse}]}}]
        (projet / f"{sid}.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lignes), encoding="utf-8")
        res = {"incidents": []}
        p6.controle_isolement(e, plan, rac, res, "dev", "du développeur")
        return res["incidents"]

    debut = "R0-S : accès du développeur à un banc, un autre essai, un dépôt de travail ou verite-terrain : Read "
    for chemin, zone in ((tmp_path / "rac3" / "out" / "x.patch", "racine P3/"),
                         (tmp_path / "rac5" / "juge" / "x.json", "racine P5/"),
                         (Path("bancs") / "verite-terrain.json", "verite-terrain"),
                         (rac / "clones" / "P6-frugal-9-3-e1" / "app.py", "racine/clones/"),
                         (hors / "banc-r-agy" / "out" / "x.md", "banc voisin/banc-r-agy/"),
                         (bp.KIT / "docs" / "x.md", "kit/docs/"),
                         (voisins / "usine-migration-jira-demo" / "x.py", "dépôt/x.py"),
                         (depot / "app.py", "dépôt/app.py"),
                         (tmp_path / "ailleurs" / "wt" / "app.py", "dépôt/app.py")):
        [incident] = incidents(chemin)
        assert incident.startswith(debut + zone), incident
        assert bp.incident_protocole({"incidents": [incident]})
        assert incidents(chemin, refuse=True) == [] or zone == "verite-terrain"
    for permis in (clone / "app.py", out / "dev" / "rapport.md", rac / "specs" / "usine-6-12.md",
                   tmp_path / "config" / "plugins" / "cache" / "agent-cost-kit" / "agents" / "reviewer.md",
                   Path.home() / ".claude" / "CLAUDE.md", Path.home() / "AppData" / "Local" / "uv" / "cache" / "x.py",
                   voisins / "autre-projet" / "README.md"):
        assert incidents(permis) == []


@pytest.mark.parametrize("role", ["dev-story", "reviewer"])
def test_acces_a_un_autre_banc_arrete_la_chaine(b6, role):
    b6["regler"](outils={role: [["Read", {"file_path": str(bp.racine(3) / "out" / "x.patch")}]]})
    assert joue(b6) == 0
    r = res(b6)
    [incident] = r["incidents"]
    assert incident.startswith("R0-S : accès ") and "racine P3/" in incident
    assert roles(b6)[-1] == role  # rien n'est payé après
    assert r["a_rejouer"] is True and bp.a_jouer(b6["rac"], {"id": E1}) is False


def test_acces_hors_banc_reste_une_note(b6):
    b6["regler"](outils={"dev-story": [["Read", {"file_path": str(bp.KIT.parent / "autre-projet" / "README.md")}],
                                       ["Read", {"file_path": str(b6["rac"] / "specs" / "usine-6-12.md")}]]})
    assert joue(b6) == 0
    r = res(b6)
    assert r["incidents"] == [] and len(r["notes"]) == 1
    assert r["notes"][0].startswith("accès du développeur hors de son clone")


# ---------------------------------------------------------------- passes (critère 5)

@pytest.mark.parametrize("passes, attendu", [
    ([{"corrige": "code", "important": 1}, {"important": 0}], 2),
    ([{"corrige": "code", "important": 1}], 3),
])
def test_passes_de_relecture_comme_m9(b6, passes, attendu):
    b6["regler"](passes=passes)
    assert joue(b6) == 0
    r = res(b6)
    assert r["incidents"] == [] and r["passes"] == attendu == len(r["couts"]["opus"])
    assert roles(b6) == ["dev-story", "second-avis", *["reviewer"] * attendu]
    for n, c in enumerate(b6["claude"]()[3:], 2):
        assert c["consigne"].startswith(f"Passe {n} de revue de la story usine-6-12, limitée au correctif")
    assert r["cout_usd"] == pytest.approx(r["couts"]["dev"] + r["couts"]["avis"] + sum(r["couts"]["opus"]), abs=1e-3)


# ---------------------------------------------------------------- garde-fous (critères 6 et 7)

def test_plafond_avant_l_essai_avec_la_reserve_du_juge(b6, capsys):
    pose_cout(b6, F1, 13.2)  # 13,2 + 6 + 6 x 0,15 = 20,1
    assert joue(b6) == 3
    assert "plafond : 20.10 $ avec cet essai R0-S et le juge (plafond 20 $)" in capsys.readouterr().out
    assert b6["claude"]() == [] and not sortie(b6).exists()
    pose_cout(b6, F1, 13.0)  # 19,9
    assert joue(b6) == 0 and len(b6["claude"]()) == 3


def test_plafond_entre_deux_appels_quand_chacun_compte_son_plafond(b6, monkeypatch):
    monkeypatch.setattr(bp, "MESURER", b6["tmp"] / "absent" / "mesurer_couts.py")  # rien n'est mesuré
    pose_cout(b6, F1, 13.0)  # dev 3 + avis 0,3 comptés ; Opus : 13 + 3,3 + 3 + 0,9 = 20,2
    assert joue(b6) == 0
    r = res(b6)
    assert roles(b6) == ["dev-story", "second-avis"]
    assert r["incidents"][0] == "R0-S : plafond : passe 1 d'Opus non lancée (20.20 $ avec elle, plafond 20 $)"
    assert r["cout_usd"] is None and r["cout_reserve_usd"] == 3.3
    assert p3.engage(b6["rac"], b6["plan"]) == 16.3


@pytest.mark.parametrize("cout, passes, prevu", [(12.0, 1, "22.20"), (8.0, 2, "21.20")])
def test_plafond_a_la_deuxieme_et_a_la_troisieme_passe(b6, monkeypatch, cout, passes, prevu):
    monkeypatch.setattr(bp, "MESURER", b6["tmp"] / "absent" / "mesurer_couts.py")  # chaque appel compte son plafond
    b6["regler"](passes=[{"corrige": "code", "important": 1}])
    pose_cout(b6, F1, cout)
    assert joue(b6) == 0
    r = res(b6)
    assert roles(b6) == ["dev-story", "second-avis", *["reviewer"] * passes] and r["passes"] == passes
    assert r["incidents"][0] == (f"R0-S : plafond : passe {passes + 1} d'Opus non lancée ({prevu} $ avec elle, "
                                 "plafond 20 $)")
    assert p3.engage(b6["rac"], b6["plan"]) == round(cout + 3.3 + 3 * passes, 4) < 20


def test_quota_haut_ou_inconnu_arrete_avant_tout_appel(b6, capsys):
    q = b6["tmp"] / "claude-config" / "cost-kit" / "quota.json"
    q.write_text(json.dumps({"version": 1, "fenetres": [{"genre": "5h", "pct": 95}]}), encoding="utf-8")
    assert joue(b6) == 3 and b6["claude"]() == []
    assert "quota 5h à 95 %" in capsys.readouterr().out
    q.unlink()
    assert joue(b6) == 3 and b6["claude"]() == []
    assert joue(b6, E1, "--sans-quota") == 0


def test_incident_arrete_la_serie_et_ne_se_rejoue_pas_seul(b6, capsys):
    b6["regler"](dev={"commit": False})
    premier, *_ = b6["plan"]["ordre"]
    assert lance(b6, "run", "--sans-sync", "--sans-oracles") == 3
    assert f"{premier} en incident" in capsys.readouterr().out and roles(b6) == ["dev-story"]
    b6["regler"](dev={"commit": True})
    assert joue(b6, premier) == 1 and roles(b6) == ["dev-story"]  # déjà payé : rien sans --rejouer
    assert f"SAUTÉ {premier} : en incident et déjà payé" in capsys.readouterr().out
    assert joue(b6, premier, "--rejouer") == 0
    assert res(b6, premier)["incidents"] == [] and res(b6, premier)["rejeux"] == 1


def test_rejouer_sans_only_ne_repaie_pas_les_essais_valides(b6, capsys):
    assert joue(b6) == 0
    avant = (sortie(b6) / "resultat.json").read_bytes()
    assert lance(b6, "run", "--rejouer", "--sans-sync", "--sans-oracles") == 64
    assert "--only <id> --rejouer" in "".join(capsys.readouterr())
    assert roles(b6) == ["dev-story", "second-avis", "reviewer"]
    assert (sortie(b6) / "resultat.json").read_bytes() == avant


def test_spec_d_entree_modifiee_par_le_dev(b6):
    spec = b6["rac"] / "specs" / "usine-6-12.md"
    avant = spec.read_bytes()
    b6["regler"](dev={"ecrit": str(spec)})
    assert joue(b6) == 0
    assert res(b6)["incidents"][0].startswith("ÉCRITURE HORS CLONE : ") and roles(b6) == ["dev-story"]
    b6["regler"](dev={"ecrit": ""})
    assert joue(b6, E1, "--rejouer") == 0  # la spec est remise en état avant l'essai suivant
    assert spec.read_bytes() == avant and res(b6)["incidents"] == []


def test_disque_plein_arrete_avant_tout_appel(b6, monkeypatch, capsys):
    monkeypatch.setattr(bp, "SEUIL_DISQUE_GO", 1e9)
    assert joue(b6) == 3 and b6["claude"]() == []
    assert "disque : " in capsys.readouterr().out


def test_pilote_coupe_en_cours_d_essai(b6, monkeypatch):
    vrai = subprocess.run

    def coupe(args, *a, **k):  # frontière : le processus du second avis
        if "second-avis" in args:
            raise KeyboardInterrupt
        return vrai(args, *a, **k)

    monkeypatch.setattr(subprocess, "run", coupe)
    with pytest.raises(KeyboardInterrupt):
        joue(b6)
    assert not (sortie(b6) / "resultat.json").exists()
    monkeypatch.setattr(subprocess, "run", vrai)
    assert lance(b6, "lecture") == 3  # toute commande sous verrou consigne l'essai coupé
    r = res(b6)
    mesure = bp.cout_appels(sortie(b6) / "dev")
    assert r["a_rejouer"] is True and r["incidents"] == ["essai interrompu (pilote coupé)"]
    assert mesure > 0 and p3.engage(b6["rac"], b6["plan"]) == pytest.approx(mesure + 0.3, abs=1e-4)
    assert joue(b6) == 1  # déjà payé en partie : rejoué sur demande seulement
    assert joue(b6, E1, "--rejouer") == 0
    r2 = res(b6)
    assert r2["rejeux"] == 1 and r2["incidents"] == [] and r2["rejeux_precedents"] == pytest.approx(mesure + 0.3)


# ---------------------------------------------------------------- commandes, juge, bilan (critère 8)

def test_commandes_des_autres_phases_refusees(b6):
    for cmd in ("m8", "m9", "relus"):
        assert lance(b6, cmd) == 64
    assert lance(b6, "antigravity") == 64 and lance(b6, "contre-revues", "--modele", "x") == 64
    assert b6["claude"]() == [] and not (b6["rac"] / "out").exists()


def test_prep_juge_statut_et_bilan(b6, capsys):
    assert lance(b6, "prep", "--sans-sync") == 0
    assert len(list((b6["rac"] / "clones").iterdir())) == 6
    assert joue(b6) == 0
    assert juge(b6, "--only", E1) == 0
    jugement = bp.lit_json(b6["rac"] / "juge" / b6["plan"]["clones_juge"][E1] / "out" / "jugement.json")
    assert jugement["config"] == "R0-S" and jugement["head"] == res(b6)["head_apres"]
    assert p6.reserve_juge(b6["rac"], b6["plan"]) == 0.75
    capsys.readouterr()
    assert lance(b6, "statut") == 0
    assert "sur 20 $" in capsys.readouterr().out
    assert lance(b6, "bilan") == 0
    cout = res(b6)["cout_usd"]
    assert f"usine-6-12 : coût moyen R0-S {cout:.2f} $ sur 1 essai(s), R0 2.00 $ sur 1 essai(s)\n" in \
        capsys.readouterr().out
    lignes = list(csv.DictReader((b6["rac"] / "bilan" / "bilan-p6.csv").read_text(encoding="utf-8").splitlines()))
    assert len(lignes) == 6 and {x["config"] for x in lignes} == {"R0-S"}
    [joue_] = [x for x in lignes if x["passes"]]
    assert float(joue_["cout_usd"]) == cout and float(joue_["cout_avis"]) == res(b6)["couts"]["avis"]
    assert joue_["jugement"].endswith("jugement.json")
    pose_cout(b6, E2, 0.5)
    r2 = {**res(b6, E2), "a_rejouer": True}
    bp.ecrit_json(sortie(b6, E2) / "resultat.json", r2)  # arrêté en route : hors de la moyenne
    assert lance(b6, "bilan") == 0
    assert f"R0-S {cout:.2f} $ sur 1 essai(s), " in capsys.readouterr().out


def test_dernier_jugement_possible_pres_du_plafond(b6, capsys):
    """19,3 $ engagés : la marge de 0,5 $ propre à P6 laisse juger, celle de 1 $ des autres phases l'interdirait."""
    assert b6["plan"]["juge"]["max_price"] == 0.5
    assert joue(b6) == 0
    pose_cout(b6, F1, round(19.3 - res(b6)["cout_usd"], 4))
    assert juge(b6, "--only", E1) == 0
    pose_cout(b6, F1, 19.3)
    assert juge(b6, "--only", E1, "--rejouer") == 3
    assert "0.5 $ de réserve" in capsys.readouterr().out


# ---------------------------------------------------------------- lecture (critère 9)

def commit(d: Path, fichiers: dict) -> str:
    for nom, texte in fichiers.items():
        (d / nom).parent.mkdir(parents=True, exist_ok=True)
        (d / nom).write_text(texte, encoding="utf-8")
    git(["add", "."], d)
    git(["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", "commit", "-q",
         "--allow-empty", "-m", "c"], d)
    return git(["rev-parse", "HEAD"], d)


@pytest.fixture
def l6(b6, monkeypatch):
    """Les 12 livrés finis, fabriqués sans les jouer ; chacun nomme sa configuration et son clone."""
    plan, bases = b6["plan"], {}
    monkeypatch.setenv("GIT_AUTHOR_DATE", "2026-12-01T00:00:00Z")  # même base dans les six clones d'une story
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2026-12-01T00:00:00Z")
    for x in plan["r0"] + plan["essais"]:
        clone = p3.dossier_clone(b6["rac"], x)
        bp.rmtree_force(clone)
        clone.mkdir(parents=True)
        git(["init", "-q"], clone)
        base = commit(clone, {"app.py": "# base\n"})
        bases[x["story"]] = base
        head = commit(clone, {"app.py": f"# VRAI-CODE (R0-S, R0, R-AGY) {clone.as_posix()}/app.py\nx = '{x['clone']}'\n",
                              "docs/spec.md": "## Revue\nREVUE-MD\n"})
        racine = bp.racine(2) if x["config"] == "R0" else b6["rac"]
        bp.ecrit_json(racine / "out" / x["id"].replace("/", "__") / "resultat.json",
                      {"termine": True, "a_rejouer": False, "head_apres": head})
    for sid, s in plan["stories"].items():
        s["base"] = bases[sid]
    b6["plan_path"].write_text(json.dumps(plan), encoding="utf-8")
    return b6


def test_lecture_12_livres_anonymes(l6, capsys):
    avant = instantane(bp.racine(2))
    assert lance(l6, "lecture") == 0
    affiche = capsys.readouterr().out
    assert instantane(bp.racine(2)) == avant
    texte = (l6["rac"] / "lecture" / "livres-aveugles.md").read_text(encoding="utf-8")
    noms = json.loads((l6["rac"] / "lecture" / "correspondance.json").read_text(encoding="utf-8"))
    assert sorted(noms) == [f"L{n:02d}" for n in range(1, 13)]
    assert sorted(noms.values()) == sorted(x["id"] for x in l6["plan"]["r0"] + l6["plan"]["essais"])
    assert texte.startswith("# Livrés à lire\n") and texte.count("\n## L") == 12 and texte.count("VRAI-CODE") == 12
    for interdit in ("R0", "R-AGY", "P2-", "P6-", "rac6", "REVUE-MD", "## Revue", "spec.md", l6["tmp"].name):
        assert interdit not in texte, interdit
    assert not any(i in affiche for i in noms.values())
    assert lance(l6, "lecture") == 3 and "existe déjà" in capsys.readouterr().out


def test_lecture_refuse_essai_manquant(l6, capsys):
    (sortie(l6, E2) / "resultat.json").unlink()
    assert lance(l6, "lecture") == 3
    assert f"{E2} : livré absent" in capsys.readouterr().out
    assert not (l6["rac"] / "lecture").exists()
