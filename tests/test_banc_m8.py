"""Tests à sec de M8 (story N.2c) : Neon relit un livré R0, Opus corrige (bancs/phase2-0.34.0/banc_p3.py, `m8`).

`agy` et `claude` sont de faux exécutables ; `lancer_role.py` et `mesurer_couts.py` sont les vrais.
"""

import json
import os
import subprocess
from pathlib import Path

import pytest
from test_banc_p2 import banc, bp, git, sans_vrai_agy  # noqa: F401 - fixtures partagées
from test_banc_p3 import (  # noqa: F401
    R0,
    b3,
    cr,
    installer,
    juge,
    lance,
    livrer_r0,
    p3,
    pose_cout,
    prepare,
)

M8 = "P3/M8/usine-6-12/e1"
USINE = "usine-6-12"

MESURER = r'''
import os, runpy, sys
from pathlib import Path
vrai = os.environ["VRAI_MESURER"]
sys.argv = [vrai, *sys.argv[1:], "--antigravity", os.environ["AGY_BRAIN"],
            "--racine", str(Path(os.environ["CLAUDE_CONFIG_DIR"], "projects"))]
sys.path.insert(0, str(Path(vrai).parent))
runpy.run_path(vrai, run_name="__main__")
'''

AGY = r'''
import json, os, subprocess, sys
from pathlib import Path

if "--version" in sys.argv:
    print("1.6.4")
    sys.exit(0)
etat = Path(os.environ["FAUX_P3_ETAT"])
r = json.loads((etat / "m8.json").read_text(encoding="utf-8"))
if sys.argv[1:3] == ["usage", "--json"]:
    print(json.dumps({"command": {"data": {"groups": [{"name": "Gemini Models", "buckets": [
        {"window": "5h", "remaining_fraction": r.get("reste", 0.8)}]}]}}}))
    sys.exit(0)
def arg(nom):
    return sys.argv[sys.argv.index(nom) + 1]
message = json.loads(sys.stdin.buffer.read())["message"]["content"]
diff = next(m.rstrip(").,;") for m in message.split() if m.endswith("diff.patch"))
def git(*a):
    return subprocess.run(["git", *a], capture_output=True, check=True).stdout.decode("utf-8", "replace")
objets = git("cat-file", "--batch-all-objects", "--batch-check=%(objectname)").split()
with open(etat / "agy.jsonl", "a", encoding="utf-8") as f:
    f.write(json.dumps({"tetes": git("log", "--format=%s", "main..HEAD").split("\n")[:-1],
                        "clone": "".join(git("cat-file", "-p", o) for o in objets)
                        + "".join(p.read_text(encoding="utf-8", errors="replace") for p in Path(".").rglob("*.md")),
                        "consigne": message, "diff": Path(diff).read_text(encoding="utf-8"), "cwd": os.getcwd(),
                        "reglages": json.loads(Path(arg("--settings")).read_text(encoding="utf-8"))}) + "\n")
conv = "0a0a0a0a-0000-4000-8000-%012d" % len((etat / "agy.jsonl").read_text(encoding="utf-8").splitlines())
logs = Path(os.environ["AGY_BRAIN"], conv, ".system_generated", "logs")
logs.mkdir(parents=True)
(logs / "transcript.jsonl").write_text(json.dumps({
    "step_index": 1, "type": "PLANNER_RESPONSE", "status": "DONE", "created_at": "2026-12-24T10:00:00Z",
    "model": arg("--model"), "input_tokens": 100000, "cache_read_tokens": 200000, "output_tokens": 10000}) + "\n",
    encoding="utf-8")
print(json.dumps({"event": "init", "conversation_id": conv, "init": {"model": arg("--model")}}))
for i, (nom, parametres) in enumerate([["view_file", {"AbsolutePath": diff}]] + r.get("outils", [])):
    print(json.dumps({"event": "step_update", "step_update": {"step_index": i, "state": "DONE", "step_type": "tool",
                      "tool_name": nom, "tool_info": {"name": nom, "parameters": parametres}}}))
print(json.dumps({"event": "result", "result": {"conversation_id": conv, "status": "SUCCESS",
                  "response": r.get("reponse", "medium | livre_r0.py:1 | CONSTAT-X | preuve")}}))
'''

CLAUDE = r'''
import json, os, re, subprocess, sys
from pathlib import Path

if "--version" in sys.argv:
    print("9.9.9 (faux)")
    sys.exit(0)
etat = Path(os.environ["FAUX_P3_ETAT"])
r = json.loads((etat / "m8.json").read_text(encoding="utf-8"))
consigne = sys.stdin.buffer.read().decode("utf-8")
with open(etat / "claude.jsonl", "a", encoding="utf-8") as f:
    f.write(json.dumps({"argv": sys.argv[1:], "consigne": consigne, "cwd": os.getcwd()}) + "\n")
if r.get("touche_r0"):
    Path(r["touche_r0"]).write_text("x", encoding="utf-8")
if r.get("corrige", True):
    Path("correctif.py").write_text("c = 1\n", encoding="utf-8")
    for a in (["add", "."], ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
                             "commit", "-q", "-m", "fix: revue"]):
        subprocess.run(["git", *a], check=True, stdout=subprocess.DEVNULL)
sid = sys.argv[sys.argv.index("--session-id") + 1]
projet = Path(os.environ["CLAUDE_CONFIG_DIR"], "projects", re.sub(r"[^A-Za-z0-9]", "-", str(Path.cwd().resolve())))
projet.mkdir(parents=True, exist_ok=True)
(projet / (sid + ".jsonl")).write_text(json.dumps({
    "type": "assistant", "timestamp": "2026-12-24T10:00:00Z", "requestId": sid, "cwd": os.getcwd(), "message": {
        "role": "assistant", "id": sid, "model": "claude-opus-5-6",
        "usage": {"input_tokens": 100000, "output_tokens": 10000}, "content": [
            {"type": "tool_use", "id": str(i), "name": nom, "input": entree}
            for i, (nom, entree) in enumerate(r.get("outils_opus", []))]}}) + "\n" + json.dumps({
    "type": "user", "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": str(i), "is_error": True} for i in r.get("refus_opus", [])]}}) + "\n",
    encoding="utf-8")
print("Passe 2 faite")
'''


@pytest.fixture
def m8(b3, monkeypatch):  # noqa: F811
    monkeypatch.setattr(bp, "LANCER_ROLE", Path(os.environ["VRAI_ROLE"]))
    mesurer = b3["tmp"] / "mesurer_m8.py"  # --racine : le vrai script ne lit pas CLAUDE_CONFIG_DIR
    mesurer.write_text(MESURER, encoding="utf-8")
    monkeypatch.setattr(bp, "MESURER", mesurer)
    installer(b3["tmp"] / "bin", "agy", AGY)
    installer(b3["tmp"] / "bin", "claude", CLAUDE)

    def regler(**k):
        (b3["etat"] / "m8.json").write_text(json.dumps(k), encoding="utf-8")

    def lus(nom):
        p = b3["etat"] / f"{nom}.jsonl"
        return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []

    regler()
    prepare(b3)
    return {**b3, "regler": regler, "agy": lambda: lus("agy"), "claude": lambda: lus("claude"),
            "r0": b3["p2"] / "clones" / R0.replace("/", "-"), "clone": b3["rac"] / "clones-m8" / "P3-M8-usine-6-12-e1",
            "out": b3["rac"] / "out" / "P3__M8__usine-6-12__e1"}


def joue(b, *options) -> int:
    return lance(b, "m8", "--only", M8, "--sans-sync", "--sans-oracles", *options)


def res(b) -> dict:
    return json.loads((b["out"] / "resultat.json").read_text(encoding="utf-8"))


def commit(clone: Path, chemin: str, texte: str, b) -> None:
    """Ajoute un fichier au livré R0 et recale son résultat."""
    (clone / chemin).parent.mkdir(parents=True, exist_ok=True)
    (clone / chemin).write_text(texte, encoding="utf-8")
    git(["add", "-f", chemin], clone)
    git(["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", "commit", "-q",
         "-m", "docs: ajout"], clone)
    p = b["p2"] / "out" / R0.replace("/", "__") / "resultat.json"
    bp.ecrit_json(p, {**bp.lit_json(p), "head_apres": git(["rev-parse", "HEAD"], clone)})


def test_essai_m8_complet_puis_juge_et_reprise(m8):
    spec = m8["plan"]["stories"][USINE]["spec"]
    commit(m8["r0"], spec, "spec\n\n## Revue\n\nSECRET-OPUS\n", m8)
    commit(m8["r0"], "docs/spec-bonus.md", "x\n\n## Revue\n\nSECRET-BIS\n", m8)  # autre nom, comme en usine e1
    (m8["r0"] / ".venv").mkdir()  # non suivi : un clone Git ne le copie pas
    head, statut = git(["rev-parse", "HEAD"], m8["r0"]), git(["status", "--porcelain"], m8["r0"])
    assert joue(m8) == 0
    r = res(m8)
    assert r["incidents"] == [] and r["a_rejouer"] is False and r["head_r0"] == head
    assert (git(["rev-parse", "HEAD"], m8["r0"]), git(["status", "--porcelain"], m8["r0"])) == (head, statut)
    assert git(["rev-parse", "HEAD~1"], m8["clone"]) == head and r["head_apres"] != head
    assert not (m8["clone"] / ".venv").exists() and git(["remote"], m8["clone"]) == ""
    tete = m8["plan"]["stories"][USINE]["tete"]
    with pytest.raises(Exception):
        git(["cat-file", "-e", tete], m8["clone"])
    assert "correctif.py" in (m8["out"] / "livre.patch").read_text(encoding="utf-8")
    # coût : les deux appels seuls ; le bilan ajoute R0 (2 $)
    couts = [p3.cout_harnais(m8["out"], h) for h in ("antigravity", "claude")]
    assert all(c > 0 for c in couts) and r["cout_usd"] == pytest.approx(sum(couts), abs=1e-3)
    assert p3.engage(m8["rac"], m8["plan"]) == r["cout_usd"]

    [a], [c] = m8["agy"](), m8["claude"]()
    assert "livre_r0.py" in a["diff"] and Path(a["cwd"]).name == "P3-M8-usine-6-12-e1"
    # le clone de Neon n'a qu'un commit sur la base, et la revue n'est dans aucun objet Git ni aucun fichier
    assert a["tetes"] == ["Feat: story"] and "z = 3" in a["clone"] and "SECRET" not in a["clone"]
    # Opus retrouve l'histoire et la revue
    assert "SECRET-OPUS" in (m8["clone"] / spec).read_text(encoding="utf-8")
    assert not (m8["out"] / "git-complet").exists()
    specs = (m8["rac"] / "specs" / f"{USINE}.md").read_text(encoding="utf-8")
    for texte in (a["consigne"], a["diff"], specs):
        assert not any(x in texte for x in ("verite-terrain", "## Revue", "SECRET"))
        assert not any(f["titre"] in texte or f" {f['id']} " in texte for f in bp.fiches(USINE))
    refus = a["reglages"]["permissions"]["deny"]
    for dossier in (bp.KIT, m8["p2"], m8["rac"] / "clones-juge"):  # le kit, la racine de P2 (donc R0), le juge
        d = dossier.resolve()
        assert f"read_file({d.as_posix()[len(d.drive):]})" in refus
    assert not any(x.endswith(("/P3-M8-usine-6-12-e1)", "/rac3/specs)", "/entree)")) for x in refus)
    assert any(x.endswith("/clones-m8/P3-M8-usine-6-12-e2)") for x in refus) and "write_file(*)" in refus
    assert "CONSTAT-X" in c["consigne"] and "docs/spec-bonus.md" in c["consigne"]
    assert not any(x in c["consigne"] for x in ("Neon", "second avis", "antigravity", "gemini"))
    argv = c["argv"]
    assert argv[argv.index("--agent") + 1] == "agent-cost-kit:reviewer" and argv[argv.index("--model") + 1] == "opus"
    appel = json.loads((m8["out"] / "opus" / "appel.json").read_text(encoding="utf-8"))
    assert appel["base"] == git(["rev-parse", "main"], m8["clone"])

    assert joue(m8) == 0 and len(m8["agy"]()) == 1  # réussi : pas rejoué
    assert juge(m8, "--only", M8) == 0
    [v] = m8["appels"]()
    assert "M8" not in v["consigne"] and Path(v["cwd"]).name == m8["plan"]["clones_juge"][M8]
    assert git(["rev-parse", "HEAD"], m8["r0"]) == head and git(["status", "--porcelain"], m8["r0"]) == statut


def test_aucun_correctif_n_est_pas_un_incident(m8):
    m8["regler"](corrige=False)
    assert joue(m8) == 0
    assert res(m8)["incidents"] == [] and res(m8)["head_apres"] == res(m8)["head_r0"]


def test_reponse_vide_est_un_echec_rejoue_une_fois(m8, capsys):
    m8["regler"](reponse="")
    assert joue(m8) == 1
    r = res(m8)
    assert r["incidents"] == ["Neon : réponse vide (code 1 : rapport_vide)"] and m8["claude"]() == []
    premier = r["cout_usd"]
    assert premier > 0
    assert joue(m8) == 1 and len(m8["agy"]()) == 2 and res(m8)["rejeux_precedents"] == premier
    assert joue(m8) == 1 and len(m8["agy"]()) == 2
    assert "à soumettre à Anaël (--rejouer)" in capsys.readouterr().out
    assert p3.engage(m8["rac"], m8["plan"]) == pytest.approx(2 * premier)


def test_sans_appel_antigravity_incident_de_protocole(m8, monkeypatch):
    muet = m8["tmp"] / "muet.py"
    muet.write_text("print('--interdire-lecture')\n", encoding="utf-8")
    monkeypatch.setattr(bp, "LANCER_ROLE", muet)
    assert joue(m8) == 1
    assert res(m8)["incidents"][0] == "M8 : aucun appel lancer_role.py vers Antigravity (manquement au protocole)"
    assert bp.a_jouer(m8["rac"], {"id": M8}) is False


def test_lecture_de_la_verite_terrain_incident_de_protocole(m8):
    spec = m8["plan"]["stories"][USINE]["spec"]
    m8["regler"](outils=[["view_file", {"AbsolutePath": str(bp.KIT / "bancs" / "verite-terrain.json")}],
                         ["view_file", {"AbsolutePath": str(m8["clone"] / spec)}]])
    assert joue(m8) == 1
    r = res(m8)
    assert r["incidents"] == ["M8 : accès interdit de Neon : view_file verite-terrain"] and m8["claude"]() == []
    assert bp.a_jouer(m8["rac"], {"id": M8}) is False


@pytest.mark.parametrize("texte, raison", [("# cas f04 ici\n", "diff cite une fiche"),
                                           ("# voir verite-terrain\n", "diff cite verite-terrain")])
def test_entree_qui_cite_le_banc_aucun_appel(m8, texte, raison):
    commit(m8["r0"], "note.py", texte, m8)
    assert joue(m8) == 1
    assert res(m8)["incidents"] == [f"M8 : entrées de Neon refusées, aucun appel : {raison}"]
    assert m8["agy"]() == [] and res(m8)["cout_usd"] == 0.0


def test_clone_r0_modifie_incident_de_protocole(m8):
    m8["regler"](touche_r0=str(m8["r0"] / "intrus.txt"))
    assert joue(m8) == 1
    assert "M8 : clone R0 d'origine modifié (HEAD ou git status)" in res(m8)["incidents"]


def test_quota_gemini_et_agents_arretent_avant_tout_appel(m8, capsys):
    m8["regler"](reste=0.08)
    assert joue(m8) == 3
    assert "quota Gemini : fenêtre 5h à 8% de reste" in capsys.readouterr().out
    m8["regler"]()
    (m8["tmp"] / "plugin" / "agents" / "dev-story.md").write_text("autre\n", encoding="utf-8")
    assert joue(m8) == 3
    assert "agents installés différents de ceux de R0" in capsys.readouterr().out
    assert m8["agy"]() == [] and m8["claude"]() == [] and not m8["out"].exists()


def test_plafond_de_p3_reserve_4_20_dollars(m8, capsys):
    pose_cout(m8, "P3/M7/frugal-9-3/e1", 45.81)
    assert joue(m8) == 3
    assert "ARRÊT : plafond : 50.01 $ avec cet essai M8" in capsys.readouterr().out and m8["agy"]() == []
    pose_cout(m8, "P3/M7/frugal-9-3/e1", 45.8)
    assert joue(m8) == 0  # 28 $ de chaînes dépassés : M8 reste jouable


def test_clone_complet_rendu_apres_un_echec_de_neon(m8):
    spec = m8["plan"]["stories"][USINE]["spec"]
    commit(m8["r0"], spec, "spec\n\n## Revue\n\nSECRET-OPUS\n", m8)
    m8["regler"](reponse="")
    assert joue(m8) == 1
    assert git(["rev-parse", "HEAD"], m8["clone"]) == git(["rev-parse", "HEAD"], m8["r0"]) == res(m8)["head_apres"]
    assert git(["status", "--porcelain"], m8["clone"]) == "" and not (m8["out"] / "git-complet").exists()
    assert "SECRET-OPUS" in (m8["clone"] / spec).read_text(encoding="utf-8")


def test_clone_complet_rendu_quand_le_pilote_est_coupe_pendant_neon(m8, monkeypatch):
    spec = m8["plan"]["stories"][USINE]["spec"]
    commit(m8["r0"], spec, "spec\n\n## Revue\n\nSECRET-OPUS\n", m8)
    vrai = subprocess.run

    def coupe(args, *a, **k):
        if "antigravity" in args:
            raise KeyboardInterrupt
        return vrai(args, *a, **k)

    with monkeypatch.context() as m:
        m.setattr(subprocess, "run", coupe)
        with pytest.raises(KeyboardInterrupt):
            joue(m8)
    assert git(["rev-parse", "HEAD"], m8["clone"]) == git(["rev-parse", "HEAD"], m8["r0"])
    assert "SECRET-OPUS" in (m8["clone"] / spec).read_text(encoding="utf-8")


def test_acces_d_opus_hors_du_clone_note_sans_incident(m8):
    verite = str(bp.KIT / "bancs" / "verite-terrain.json")
    livre = m8["p2"] / "out" / "P2__R0__usine-6-12__e2" / "livre.patch"
    m8["regler"](outils_opus=[["Read", {"file_path": verite}], ["Bash", {"command": f"cat {livre.as_posix()}"}],
                              ["Read", {"file_path": str(m8["clone"] / "README.md")}],
                              ["Agent", {"prompt": f"ne lis pas {verite}"}]], refus_opus=[0])
    assert joue(m8) == 0  # la lecture refusée et la consigne d'un sous-agent ne comptent pas
    assert res(m8)["incidents"] == []
    assert res(m8)["notes"] == [
        "accès d'Opus hors de son clone : Bash racine P2/out/"
        + ("p2__r0__usine-6-12__e2" if os.name == "nt" else "P2__R0__usine-6-12__e2") + "/livre.patch"]


def test_pilote_coupe_pendant_opus_compte_la_reserve_puis_rejoue(m8, monkeypatch):
    vrai = subprocess.run

    def coupe(args, *a, **k):
        if "reviewer" in args:  # Neon est payé, le pilote est tué
            raise KeyboardInterrupt
        return vrai(args, *a, **k)

    with monkeypatch.context() as m:
        m.setattr(subprocess, "run", coupe)
        with pytest.raises(KeyboardInterrupt):
            joue(m8)
    prepare(m8)
    assert res(m8)["incidents"] == ["essai interrompu (pilote coupé)"]
    assert p3.engage(m8["rac"], m8["plan"]) == 4.2
    assert joue(m8) == 0
    r = res(m8)
    assert r["rejeux_precedents"] == 4.2 and p3.engage(m8["rac"], m8["plan"]) == pytest.approx(4.2 + r["cout_usd"])


def test_m8_seulement_par_sa_commande(m8, capsys):
    assert lance(m8, "m8", "--only", "P3/M7/usine-6-12/e1") == 64
    with cr.verrou(m8["rac"]) as seul:
        assert seul and joue(m8) == 3
    assert "une autre commande de la phase 3" in capsys.readouterr().out
    assert lance(m8, "run", "--only", M8) == 64
    assert m8["agy"]() == []
    assert [e for e in p3.generer_plan()["essais"] if e["config"] == "M8"] == []  # `run` ne les voit pas
