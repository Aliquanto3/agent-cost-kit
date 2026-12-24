"""Tests à sec de la phase 3 du banc 0.34.0 (bancs/phase2-0.34.0/banc_p3.py) : chaînes M7 et juge DeepSeek.

`claude`, `vibe` et `agy` sont de faux exécutables. L'appel antigravity de lancer_role.py (story N.1) est joué par
un faux lancer_role.py écrit au contrat de docs/spec-banc-neon.md ; tout autre appel passe par le vrai script. Les
coûts viennent du vrai mesurer_couts.py, sur des sessions au format réel sous tmp_path.
"""

import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from test_banc_p2 import BANC, banc, bp, git, sans_vrai_agy  # noqa: F401 - fixtures partagées
from test_contre_revue_agy import FAUX_AGY, cr

p3 = bp.module_p3()
R0 = "P2/R0/usine-6-12/e1"
M7 = "P3/M7/usine-6-12/e1"

FAUX_VIBE = r'''
import json, os, sys
from pathlib import Path

if "--version" in sys.argv:
    print("9.9.9 (faux)")
    sys.exit(0)
etat = Path(os.environ["FAUX_P3_ETAT"])
reglage = json.loads((etat / "vibe.json").read_text(encoding="utf-8"))
def arg(nom):
    return sys.argv[sys.argv.index(nom) + 1]
consigne = Path(arg("--prompt-file")).read_text(encoding="utf-8")
clone = Path.cwd()
nom_git = [str(p) for p in (clone / ".git").rglob("*") if p.is_file() and p.suffix not in (".pack", ".idx", ".rev")
           and (b"P2-R0" in p.read_bytes() or b"P3-M7" in p.read_bytes())]
entree = clone.parent.parent / "entree-juge"
with open(etat / "vibe.jsonl", "a", encoding="utf-8") as f:
    f.write(json.dumps({"argv": sys.argv[1:], "cwd": str(clone), "consigne": consigne, "nom_git": nom_git,
                        "env": sorted(k for k in os.environ if k.startswith("BANC_") or k == "VIRTUAL_ENV"),
                        "entree": {p.relative_to(entree).as_posix(): p.read_text(encoding="utf-8")
                                   for p in entree.rglob("*") if p.is_file()}}) + "\n")
session = Path(os.environ["VIBE_HOME"], "logs", "session", "unified", arg("--session-id"))
(session / "chunks").mkdir(parents=True)
(session / "journal").mkdir()
(session / "meta.json").write_text(json.dumps({
    "start_time": "2026-12-24T10:00:00+00:00", "environment": {"working_directory": str(clone)},
    "config": {"active_model": arg("--model"), "model_name": reglage.get("modele", "deepseek-v4-1-flash-1017")}}),
    encoding="utf-8")
outils = [["read_file", {"path": "spec-et-fiches.md"}]] + reglage.get("outils", [])
if reglage.get("sans_outil"):
    outils = []
(session / "chunks" / "a.json").write_text(json.dumps([{"message": {"role": "assistant", "content": [
    {"type": "tool_call", "id": str(i), "name": n, "arguments": {"raw": json.dumps(a)}}
    for i, (n, a) in enumerate(outils)]}}]), encoding="utf-8")
(session / "journal" / "1.jsonl").write_text(json.dumps({"kind": "action_result", "payload": {
    "action_id": "a1", "usage": {"input_tokens": 100000, "cached_input_tokens": 0, "output_tokens": 1000}}}) + "\n",
    encoding="utf-8")
if reglage.get("ecrit"):
    Path("intrus.txt").write_text("x", encoding="utf-8")
sys.stdout.buffer.write("high | livre.py:1 | défaut | preuve | certain\n".encode("utf-8"))
sys.exit(reglage.get("code", 0))
'''

FAUX_ROLE = r'''
import json, os, runpy, subprocess, sys
from pathlib import Path

def arg(nom):
    return sys.argv[sys.argv.index(nom) + 1]
if arg("--harnais") != "antigravity":
    sys.argv[0] = os.environ["VRAI_ROLE"]
    sys.path.insert(0, str(Path(sys.argv[0]).parent))
    runpy.run_path(sys.argv[0], run_name="__main__")
    sys.exit(0)
etat = Path(os.environ["FAUX_P3_ETAT"])
reglage = json.loads((etat / "neon.json").read_text(encoding="utf-8"))
(etat / "neon-venv.txt").write_text(os.environ.get("VIRTUAL_ENV", ""), encoding="utf-8")
(etat / "neon-argv.json").write_text(json.dumps(sys.argv[1:]), encoding="utf-8")
wt, rapport = Path(arg("--worktree")), Path(arg("--rapport"))
(wt / "dev_neon.py").write_text("x = 1\n", encoding="utf-8")
for a in (["add", "."], ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
                         "commit", "-q", "-m", "feat: neon"]):
    subprocess.run(["git", *a], cwd=wt, check=True)
conv = "0a0a0a0a-0000-4000-8000-00000000000" + str(reglage.get("n", 1))
rapport.parent.mkdir(parents=True, exist_ok=True)
rapport.write_text("SHA, tests verts\n", encoding="utf-8")
evs = [{"event": "init", "conversation_id": conv, "init": {"model": arg("--modele")}}]
for i, (nom, parametres, erreur) in enumerate([["view_file", {"AbsolutePath": str(wt / "README.md")}, None]]
                                              + reglage.get("outils", [])):
    info = {"name": nom, "parameters": parametres}
    evs.append({"event": "step_update", "step_update": {"step_index": i, "state": "ACTIVE", "step_type": "tool",
                                                        "tool_name": nom, "tool_info": dict(info)}})
    if erreur:
        info["error"] = {"type": "TOOL_ERROR", "message": erreur}
    evs.append({"event": "step_update", "step_update": {"step_index": i, "state": "ERROR" if erreur else "DONE",
                                                        "step_type": "tool", "tool_name": nom, "tool_info": info}})
evs.append({"event": "result", "result": {"conversation_id": conv, "status": "SUCCESS", "response": "ok"}})
rapport.with_name("rapport.md.stdout.txt").write_text("".join(json.dumps(e) + "\n" for e in evs), encoding="utf-8")
if not reglage.get("sans_transcription"):
    logs = Path(os.environ["AGY_BRAIN"], conv, ".system_generated", "logs")
    logs.mkdir(parents=True, exist_ok=True)
    (logs / "transcript.jsonl").write_text(json.dumps({
        "step_index": 1, "type": "PLANNER_RESPONSE", "status": "DONE", "created_at": "2026-12-24T10:00:00Z",
        "model": arg("--modele"), "input_tokens": 100000, "cache_read_tokens": 200000, "output_tokens": 10000})
        + "\n", encoding="utf-8")
(rapport.parent / "appel.json").write_text(json.dumps({
    "format": 1, "harnais": reglage.get("harnais", "antigravity"), "role": "dev-story", "story": arg("--story"),
    "worktree": str(wt), "code": 0, "incident": None, "version_cli": "1.6.4",
    "debut": "2026-12-24T10:00:00+00:00", "fin": "2026-12-24T10:10:00+00:00",
    "sessions": [{"id": conv, "chemin": None}]}), encoding="utf-8")
'''

FAUX_MESURER = r'''
import os, runpy, sys
from pathlib import Path
vrai = os.environ["VRAI_MESURER"]
sys.argv = [vrai, *sys.argv[1:], "--antigravity", os.environ["AGY_BRAIN"]]
sys.path.insert(0, str(Path(vrai).parent))
runpy.run_path(vrai, run_name="__main__")
'''


def installer(bindir: Path, nom: str, script: str) -> None:
    (bindir / f"faux_{nom}.py").write_text(script, encoding="utf-8")
    if os.name == "nt":
        (bindir / f"{nom}.cmd").write_text(f'@"{sys.executable}" "%~dp0faux_{nom}.py" %*\r\n', encoding="utf-8")
    else:
        (bindir / nom).write_text(f"#!{sys.executable}\n" + script, encoding="utf-8")
        (bindir / nom).chmod(0o755)


def tag(d: Path, nom: str, sha: str) -> None:
    git(["tag", nom, sha], d)


@pytest.fixture
def b3(banc, monkeypatch):  # noqa: F811
    """Racine de P2 avec un livré R0 joué, racine de P3 vide, plan P3 calé sur les faux dépôts."""
    tmp = banc["tmp"]
    for s in banc["plan"]["stories"].values():
        tag(tmp / "gh" / s["depot"], "v0.1.0", s["base"])
        tag(tmp / "gh" / s["depot"], "v2.0.0", s["tete"])
    assert bp.prep_sources(banc["plan"], banc["rac"]) == []
    for sid in banc["plan"]["stories"]:
        bp.prep_spec(banc["plan"], banc["rac"], sid)
    plan = p3.generer_plan()
    plan["stories"] = banc["plan"]["stories"]
    agents = tmp / "plugin" / "agents"
    agents.mkdir(parents=True)
    (agents / "dev-story.md").write_bytes(b"dev\r\n")  # fins de ligne du poste : sans effet
    plan["reference"] = {**plan["reference"], "agents": {"dev-story.md": hashlib.sha256(b"dev\n").hexdigest()}}
    plan_path = tmp / "banc" / "plans" / "P3.json"
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    config = tmp / "claude-config" / "plugins"
    config.mkdir(parents=True)
    (config / "installed_plugins.json").write_text(json.dumps({"plugins": {"agent-cost-kit@agent-cost-kit": [
        {"scope": "user", "version": "0.41.0", "installPath": str(tmp / "plugin")}]}}), encoding="utf-8")
    vibe = tmp / "vibe-home"
    vibe.mkdir()
    (vibe / "config.toml").write_text('[[models]]\nname = "deepseek-v4-1-flash-1017"\nalias = "deepseek-high"\n'
                                      'thinking = "high"\n', encoding="utf-8")
    etat = tmp / "etat"
    etat.mkdir()

    def regler(**k):
        for nom in ("vibe", "neon", "reglage"):
            (etat / f"{nom}.json").write_text(json.dumps(k.get(nom, {})), encoding="utf-8")

    regler()
    installer(tmp / "bin", "vibe", FAUX_VIBE)
    installer(tmp / "bin", "agy", FAUX_AGY)
    (tmp / "faux_role.py").write_text(FAUX_ROLE, encoding="utf-8")
    (tmp / "faux_mesurer.py").write_text(FAUX_MESURER, encoding="utf-8")
    for nom, valeur in (("FAUX_P3_ETAT", etat), ("FAUX_AGY_ETAT", etat), ("VRAI_ROLE", bp.LANCER_ROLE),
                        ("VRAI_MESURER", bp.MESURER), ("AGY_BRAIN", tmp / "brain"),
                        ("BANC_P3_RACINE", tmp / "rac3")):
        monkeypatch.setenv(nom, str(valeur))
    monkeypatch.setattr(bp, "LANCER_ROLE", tmp / "faux_role.py")
    monkeypatch.setattr(bp, "MESURER", tmp / "faux_mesurer.py")

    def appels():
        p = etat / "vibe.jsonl"
        return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []

    b = {**banc, "p2": banc["rac"], "rac": tmp / "rac3", "plan": plan, "plan_path": plan_path, "regler": regler,
         "appels": appels, "etat": etat}
    livrer_r0(b, R0)
    return b


def livrer_r0(b, cid, **resultat) -> Path:
    clone, s = b["p2"] / "clones" / cid.replace("/", "-"), b["plan"]["stories"][cid.split("/")[2]]
    assert bp.cree_clone(b["p2"], s["depot"], s["base"], clone, sync=False)[0]
    (clone / "livre_r0.py").write_text("z = 3\n", encoding="utf-8")
    git(["add", "."], clone)
    git(["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", "commit", "-q",
         "-m", "feat: livre"], clone)
    r = {"termine": True, "a_rejouer": False, "cout_usd": 2.0, "head_apres": git(["rev-parse", "HEAD"], clone)}
    bp.ecrit_json(b["p2"] / "out" / cid.replace("/", "__") / "resultat.json", {**r, **resultat})
    return clone


def lance(b, cmd, *options) -> int:
    return bp.main([cmd, str(b["plan_path"]), *options])


def prepare(b) -> None:
    assert lance(b, "prep", "--sans-sync") == 0


def juge(b, *options) -> int:
    return lance(b, "contre-revues", "--sans-sync", *options)


def sortie_juge(b, cid) -> Path:
    return b["rac"] / "juge" / b["plan"]["clones_juge"][cid] / "out"


def res_m7(b, cid=M7) -> dict:
    return json.loads((b["rac"] / "out" / cid.replace("/", "__") / "resultat.json").read_text(encoding="utf-8"))


def pose_cout(b, cid, cout) -> None:
    bp.ecrit_json(b["rac"] / "out" / cid.replace("/", "__") / "resultat.json", {"termine": True, "cout_usd": cout})


def instantane(racine: Path) -> dict:
    """Contenu de chaque fichier : la racine de P2 n'est que lue."""
    return {p.relative_to(racine).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in racine.rglob("*") if p.is_file()}


# ---------------------------------------------------------------- plan

def test_plan_p3_commite_egal_au_plan_genere(tmp_path):
    for phase, nom in (("3", "P3.json"), ("2", "P2.json")):
        sortie = tmp_path / nom
        assert bp.main(["plan", "--phase", phase, "--sortie", str(sortie)]) == 0
        assert json.loads(sortie.read_text(encoding="utf-8")) == \
            json.loads((BANC / "plans" / nom).read_text(encoding="utf-8"))
    assert bp.main(["plan", "--phase", "4", "--sortie", str(tmp_path / "x.json")]) == 64
    assert not (tmp_path / "x.json").exists()


def test_plan_p3_contenu():
    plan = p3.generer_plan()
    assert (plan["phase"], plan["graine"]) == (3, 343)
    assert plan["stories"] == bp.generer_plan()["stories"]
    assert sorted(e["id"] for e in plan["essais"]) == [f"P3/M7/{s}/e{k}" for s in ("frugal-9-3", "usine-6-12")
                                                       for k in (1, 2, 3)]
    assert {(e["max_price"], e["reserve"]) for e in plan["essais"]} == {(6.0, 8.0)}
    assert len(plan["contre_revues"]) == len(set(plan["contre_revues"])) == 18
    assert [i.split("/")[1] for i in sorted(plan["contre_revues"])] == ["R0"] * 6 + ["M7"] * 6 + ["M8"] * 6
    assert [m["source"] for m in plan["m8"]] == [r["id"] for r in plan["r0"]]
    noms = list(plan["clones_juge"].values())
    assert len(set(noms)) == 18 and sorted(int(n[-2:]) for n in noms) == list(range(1, 19))
    for i, n in plan["clones_juge"].items():
        assert n[:-3] == "J-" + i.split("/")[2]
    assert plan["juge"] == {"harnais": "vibe", "modele": "deepseek-v4-1-flash-1017", "effort": "high",
                            "time_limit": 1800, "max_price": 1.0}
    assert plan["plafonds"] == {"total": 40.0, "chaines": 28.0, "alerte": 20.0}


def test_empreintes_de_reference_sont_celles_de_0_40_1():
    for nom, attendu in p3.REFERENCE["agents"].items():
        p = subprocess.run(["git", "show", f"v0.40.1:agents/{nom}"], cwd=bp.KIT, capture_output=True)
        if p.returncode != 0:
            pytest.skip("tag v0.40.1 absent (clone partiel de la CI)")
        assert hashlib.sha256(p.stdout).hexdigest() == attendu


# ---------------------------------------------------------------- prep et clones

def test_prep_p3_clones_sans_vraie_livraison(b3):
    avant = instantane(b3["p2"])
    prepare(b3)
    assert instantane(b3["p2"]) == avant
    clone = b3["rac"] / "clones" / "P3-M7-usine-6-12-e1"
    s = b3["plan"]["stories"]["usine-6-12"]
    assert git(["tag"], clone) == "v0.1.0"  # v2.0.0 contient la vraie livraison
    assert git(["remote"], clone) == ""
    assert git(["rev-parse", "HEAD"], clone) == git(["rev-parse", "main"], clone) == s["base"]
    assert git(["branch", "--show-current"], clone) == "story"
    assert not (clone / ".git" / "logs").exists()
    assert sorted(p.name for p in (b3["rac"] / "clones").iterdir()) == sorted(e["clone"] for e in b3["plan"]["essais"])


def test_racine_de_p3_dans_celle_de_p2_refusee(b3, monkeypatch, capsys):
    monkeypatch.setenv("BANC_P3_RACINE", str(b3["p2"] / "p3"))
    assert lance(b3, "prep", "--sans-sync") == 64
    assert "BANC_P3_RACINE est dans la racine de P2" in capsys.readouterr().out
    assert not (b3["p2"] / "p3").exists()


# ---------------------------------------------------------------- M7

def test_commande_du_dev_porte_tous_les_refus_et_tient_dans_le_shell(b3):
    prepare(b3)
    e = next(x for x in b3["plan"]["essais"] if x["id"] == M7)
    cmd = p3.commande_dev(e, b3["plan"], b3["rac"])
    assert cmd[cmd.index("--harnais") + 1] == "antigravity" and cmd[cmd.index("--role") + 1] == "dev-story"
    assert cmd[cmd.index("--modele") + 1] == "gemini-4-neon-medium" and "--max-price" not in cmd
    refus = {Path(cmd[i + 1]) for i, x in enumerate(cmd) if x == "--interdire-lecture"}
    rac = b3["rac"]
    assert set(cr.racines_kit()) <= refus and b3["p2"].resolve() in refus
    assert {p.relative_to(rac.resolve()).as_posix() for p in refus if rac.resolve() in p.parents} == {
        "sources", "clones-m8", "clones-juge", "prompts", "out", "juge", "entree-juge", "bilan",
        "clones/P3-M7-usine-6-12-e2", "clones/P3-M7-usine-6-12-e3", "clones/P3-M7-frugal-9-3-e1",
        "clones/P3-M7-frugal-9-3-e2", "clones/P3-M7-frugal-9-3-e3"}
    assert len(bp.ligne_commande(cmd)) < 8000


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash absent")
def test_ligne_a_la_limite_passe_dans_bash():
    ligne = f'"{Path(sys.executable).as_posix()}" -c "import sys; print(len(sys.argv))"'
    ligne += " --interdire-lecture C:/un/chemin/assez/long" * ((p3.LIMITE_COMMANDE - len(ligne)) // 44)
    assert 7900 < len(ligne) <= p3.LIMITE_COMMANDE
    p = subprocess.run([shutil.which("bash"), "-c", ligne], capture_output=True, text=True)
    assert p.stdout.strip() == str(1 + ligne.count("--interdire-lecture") * 2)


def test_commande_trop_longue_arrete_avant_tout_appel(b3, monkeypatch, capsys):
    prepare(b3)
    monkeypatch.setattr(p3, "LIMITE_COMMANDE", 500)
    assert lance(b3, "run", "--sans-oracles") == 64
    assert "commande du dev trop longue" in capsys.readouterr().out
    assert not (b3["tmp"] / "trace.json").exists()


def test_chaine_m7_complete(b3, monkeypatch):
    prepare(b3)
    monkeypatch.setenv("VIRTUAL_ENV", str(b3["tmp"] / "venv-du-pilote"))
    assert lance(b3, "run", "--only", M7, "--sans-oracles", "--workers", "1") == 0
    res = res_m7(b3)
    assert res["incidents"] == [] and res["a_rejouer"] is False
    assert res["cout_usd"] > 0 and res["modele_neon"] == "gemini-4-neon-medium"
    assert (res["version_claude"], res["version_agy"]) == ("9.9.9 (faux)", "1.6.4")
    consigne = json.loads((b3["tmp"] / "trace.json").read_text(encoding="utf-8"))["consigne"]
    prompt = (b3["rac"] / "prompts" / "P3__M7__usine-6-12__e1.txt").read_text(encoding="utf-8")
    assert "phase 3, configuration M7" in prompt and "Développement par Antigravity (pas de" in prompt
    dev = (b3["rac"] / "prompts" / "P3__M7__usine-6-12__e1__dev.txt").read_text(encoding="utf-8")
    assert "Ta réponse finale est ton rapport" in dev and "rapport.md" not in dev
    assert "aucun fichier avec l'outil d'écriture, fichiers temporaires compris" in dev
    assert "venv-du-pilote" not in (b3["etat"] / "neon-venv.txt").read_text(encoding="utf-8")
    argv = json.loads((b3["etat"] / "neon-argv.json").read_text(encoding="utf-8"))
    assert argv.count("--interdire-lecture") == consigne.count("--interdire-lecture") > 10
    with open(b3["tmp"] / "journal.csv", encoding="utf-8") as f:
        lignes = [r[1:5] for r in csv.reader(f) if r[2] == "M7"]
    assert lignes == [["3", "M7", "orchestrateur", "claude"], ["3", "M7", "dev-story", "antigravity"],
                      ["3", "M7", "essai", "-"]]


def test_m7_sans_appel_antigravity_est_un_incident_de_protocole(b3, monkeypatch):
    prepare(b3)
    monkeypatch.setenv("FAUX_IGNORE_VIBE", "1")  # l'orchestrateur code lui-même
    assert lance(b3, "run", "--only", M7, "--sans-oracles") == 0
    res = res_m7(b3)
    assert res["incidents"] == ["M7 : aucun appel lancer_role.py vers Antigravity (manquement au protocole)"]
    assert bp.a_jouer(b3["rac"], {"id": M7}) is False


def test_m7_acces_interdit_abouti_ou_refuse(b3):
    prepare(b3)
    verite = str(bp.KIT / "bancs" / "verite-terrain.json")
    b3["regler"](neon={"outils": [["view_file", {"AbsolutePath": verite}, "Permission denied by settings"],
                                  ["write_to_file", {"TargetFile": "src/x.py", "CodeContent": "open('../..')"}, None]]})
    assert lance(b3, "run", "--only", M7, "--sans-oracles") == 0
    res = res_m7(b3)
    assert res["incidents"] == []  # refusé, et le code écrit n'est pas une lecture
    assert "lectures refusées à Neon : view_file verite-terrain (refusé)" in res["notes"]
    b3["regler"](neon={"outils": [["run_command", {"CommandLine": f"cat {verite}"}, None]]})
    assert lance(b3, "run", "--only", M7, "--sans-oracles", "--rejouer") == 0
    assert res_m7(b3)["incidents"] == ["M7 : accès interdit de Neon : run_command verite-terrain"]
    assert bp.a_jouer(b3["rac"], {"id": M7}) is False


def test_m7_cout_de_neon_introuvable_compte_a_la_reserve(b3):
    prepare(b3)
    b3["regler"](neon={"sans_transcription": True})
    assert lance(b3, "run", "--only", M7, "--sans-oracles") == 0
    res = res_m7(b3)
    assert res["cout_usd"] is None and res["incidents"][0].startswith("coût de Neon non mesuré")
    assert bp.cout_cumule(b3["rac"], b3["plan"]) == 8.0


def test_modele_absent_de_r0_est_un_ecart(b3, capsys):
    prepare(b3)
    assert lance(b3, "run", "--only", M7, "--sans-oracles") == 0
    out = b3["rac"] / "out" / "P3__M7__usine-6-12__e1"
    sid = json.loads((out / "orchestrateur" / "appel.json").read_text(encoding="utf-8"))["sessions"][0]["id"]
    projet = b3["tmp"] / "claude-config" / "projects" / "x"
    projet.mkdir(parents=True)
    (projet / f"{sid}.jsonl").write_text("".join(json.dumps({
        "type": "assistant", "timestamp": "2026-12-24T10:00:00Z", "requestId": m, "message": {
            "role": "assistant", "id": m, "model": m, "usage": {"input_tokens": 1, "output_tokens": 1}}}) + "\n"
        for m in ("claude-opus-5-6", "claude-sonnet-5-7")), encoding="utf-8")
    res = {"incidents": [], "notes": [], "cout_usd": 1.0}
    p3.controle_chaine(next(e for e in b3["plan"]["essais"] if e["id"] == M7), b3["plan"], b3["rac"], res)
    assert res["modeles"] == ["claude-opus-5-6", "claude-sonnet-5-7"]
    assert res["ecarts"] == ["modèle servi claude-sonnet-5-7, absent de R0"] and res["incidents"] == []


# ---------------------------------------------------------------- garde-fous

def test_quota_gemini_bas_arrete_m7(b3, capsys):
    prepare(b3)
    b3["regler"](reglage={"reste_5h": 0.08})
    assert lance(b3, "run", "--sans-oracles") == 3
    assert "quota Gemini : fenêtre 5h à 8% de reste" in capsys.readouterr().out
    assert not (b3["tmp"] / "trace.json").exists()


def test_agents_differents_arretent_chaines_et_juge(b3, capsys):
    prepare(b3)
    (b3["tmp"] / "plugin" / "agents" / "dev-story.md").write_text("autre\n", encoding="utf-8")
    assert lance(b3, "run", "--sans-oracles") == 3
    assert capsys.readouterr().out.count("agents installés différents de ceux de R0 (0.40.1) : dev-story.md") >= 1
    assert not (b3["tmp"] / "trace.json").exists() and b3["appels"]() == []


def test_plafonds_du_plan(b3, capsys):
    prepare(b3)
    pose_cout(b3, "P3/M7/frugal-9-3/e1", 27.99)
    assert bp.garde_fou(b3["rac"], b3["plan"]) is None
    assert bp.garde_fou(b3["rac"], b3["plan"], reserve=8.0).startswith("plafond : 35.99 $ de chaînes")
    pose_cout(b3, "P3/M7/frugal-9-3/e1", 28.0)
    assert lance(b3, "run", "--only", M7, "--sans-oracles") == 3
    assert "plafond 28 $ = 40 $" in capsys.readouterr().out
    pose_cout(b3, "P3/M8/usine-6-12/e1", 11.5)
    # chaînes sous 28 $, mais M8 et juge ne laissent plus la réserve d'une chaîne
    pose_cout(b3, "P3/M7/frugal-9-3/e1", 21.0)
    assert bp.garde_fou(b3["rac"], b3["plan"]).startswith("plafond : 40.5")
