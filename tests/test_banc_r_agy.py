"""Tests à sec du banc R-AGY (étape 1) et A1–A4 (étape 2) : bancs/phase2-0.34.0/banc_r_agy.py.

Aucun appel payant : `agy`, `claude` et `vibe` sont de faux exécutables ; `scripts/lancer_role.py`
et `scripts/mesurer_couts.py` sont les vrais scripts du dépôt.
"""

import csv
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from test_banc_m8 import MESURER
from test_banc_p2 import BANC, banc, bp, git, sans_vrai_agy  # noqa: F401 - fixtures partagées
from test_banc_p3 import (  # noqa: F401
    R0,
    b3,
    installer,
    instantane,
    p3,
)
from test_banc_p4 import b4, transcription  # noqa: F401

if str(BANC) not in sys.path:
    sys.path.insert(0, str(BANC))
import banc_r_agy as br  # noqa: E402

RAGY_U1 = "RAGY/usine-6-12/e1"
A1_U1 = "A1/usine-6-12/e1"
A2_U1 = "A2/usine-6-12/e1"
A3_U1 = "A3/usine-6-12/e1"
A4_U1 = "A4/usine-6-12/e1"
USINE = "usine-6-12"

# Faux exécutable `agy` multi-rôle (dev-story, second-avis, reviewer) + `usage --json`.
FAUX_AGY_R = r'''
import json, os, subprocess, sys, uuid
from pathlib import Path

if "--version" in sys.argv:
    print("1.6.4")
    sys.exit(0)
etat = Path(os.environ["FAUX_RAGY_ETAT"])
cfg = json.loads((etat / "reglage.json").read_text(encoding="utf-8"))
if sys.argv[1:3] == ["usage", "--json"]:
    print(json.dumps({"command": {"data": {"groups": [{"name": "Gemini Models", "buckets": [
        {"window": "5h", "remaining_fraction": cfg.get("reste_gemini", 0.85)}]}]}}}))
    sys.exit(0)
if etat.resolve().parent not in Path.cwd().resolve().parents:
    sys.exit("faux harnais lancé hors du dossier de test : rien n'est écrit")

def arg(nom):
    return sys.argv[sys.argv.index(nom) + 1]

role = os.environ.get("COST_KIT_ROLE", "?")
modele = arg("--model")
reglages = json.loads(Path(arg("--settings")).read_text(encoding="utf-8"))
message = json.loads(sys.stdin.buffer.read())["message"]["content"]
journal = etat / "agy.jsonl"
n_total = len(journal.read_text(encoding="utf-8").splitlines()) if journal.exists() else 0

def g(*a):
    return subprocess.run(["git", *a], capture_output=True, check=True).stdout.decode("utf-8", "replace")

rec = {"role": role, "modele": modele, "cwd": os.getcwd(), "consigne": message, "reglages": reglages}
if role == "second-avis":
    diff_f = next((m.rstrip(").,;") for m in message.split() if m.endswith("diff.patch")), None)
    if diff_f and Path(diff_f).is_file():
        rec["diff"] = Path(diff_f).read_text(encoding="utf-8")
    objets = g("cat-file", "--batch-all-objects", "--batch-check=%(objectname)").split()
    rec["clone_objets"] = "".join(g("cat-file", "-p", o) for o in objets)

with open(journal, "a", encoding="utf-8") as f:
    f.write(json.dumps(rec) + "\n")

def commiter(nom_f, contenu, msg):
    Path(nom_f).write_text(contenu, encoding="utf-8")
    for a in (["add", "."], ["-c", "user.name=t", "-c", "user.email=t@example.invalid",
                             "-c", "commit.gpgsign=false", "commit", "-q", "-m", msg]):
        subprocess.run(["git", *a], check=True, stdout=subprocess.DEVNULL)

reponse = "ok"
outils_role = cfg.get("outils_agy", {}).get(role, [])
if role == "dev-story":
    if cfg.get("dev_commite", True):
        commiter("dev_helium.py", "VAL = 42\n", "feat: dev helium")
    reponse = cfg.get("reponse_dev", "SHA OK, tests verts, point ouvert: verifier borne")
elif role == "second-avis":
    reponse = cfg.get("reponse_avis", "medium | dev_helium.py:1 | CONSTAT-HELIUM | preuve | certain")
elif role == "reviewer":
    rev_idx_f = etat / "agy_rev_idx.txt"
    idx = int(rev_idx_f.read_text()) if rev_idx_f.exists() else 0
    rev_idx_f.write_text(str(idx + 1))
    passes = cfg.get("passes_neon") or [{"corrige": "code", "important": 0}]
    p = passes[min(idx, len(passes) - 1)]
    if p.get("corrige") == "code":
        commiter(f"fix_neon_{uuid.uuid4().hex[:8]}.py", f"FIX = {idx}\n", f"fix: neon passe {idx + 1}")
    elif p.get("corrige") == "md":
        commiter(f"revue_neon_{uuid.uuid4().hex[:8]}.md", "## Revue\n### Passe\n", f"docs: revue neon {idx + 1}")
    reponse = "Rapport revue Neon\n"
    if p.get("important") is not None:
        reponse += f"Important : {p['important']}\n"

conv = str(uuid.uuid4())
logs = Path(os.environ["AGY_BRAIN"], conv, ".system_generated", "logs")
logs.mkdir(parents=True, exist_ok=True)
(logs / "transcript.jsonl").write_text(json.dumps({
    "step_index": 1, "type": "PLANNER_RESPONSE", "status": "DONE", "created_at": "2026-12-26T10:00:00Z",
    "model": modele, "input_tokens": 100000, "cache_read_tokens": 200000, "output_tokens": 10000
}) + "\n", encoding="utf-8")

print(json.dumps({"event": "init", "conversation_id": conv, "init": {"model": modele}}))
tous_outils = [["view_file", {"AbsolutePath": str(Path.cwd() / "README.md")}]] + outils_role
for i, (nom, parametres) in enumerate(tous_outils):
    print(json.dumps({"event": "step_update", "step_update": {
        "step_index": i, "state": "DONE", "step_type": "tool",
        "tool_name": nom, "tool_info": {"name": nom, "parameters": parametres},
    }}))
print(json.dumps({"event": "result", "result": {
    "conversation_id": conv, "status": "SUCCESS", "response": reponse,
}}))
'''

FAUX_CLAUDE_R = r'''
import json, os, re, subprocess, sys
from pathlib import Path

if "--version" in sys.argv:
    print("9.9.9 (faux)")
    sys.exit(0)
etat = Path(os.environ["FAUX_RAGY_ETAT"])
cfg = json.loads((etat / "reglage.json").read_text(encoding="utf-8"))
consigne = sys.stdin.buffer.read().decode("utf-8")
journal = etat / "claude.jsonl"
n = len(journal.read_text(encoding="utf-8").splitlines()) if journal.exists() else 0
with open(journal, "a", encoding="utf-8") as f:
    f.write(json.dumps({"argv": sys.argv[1:], "consigne": consigne, "cwd": os.getcwd()}) + "\n")

passes = cfg.get("passes_opus") or [{"important": 0}]
p = passes[min(n, len(passes) - 1)]
if p.get("corrige") == "code":
    Path(f"fix_opus_{n}.py").write_text(f"OPUS = {n}\n", encoding="utf-8")
    for a in (["add", "."], ["-c", "user.name=t", "-c", "user.email=t@example.invalid",
                             "-c", "commit.gpgsign=false", "commit", "-q", "-m", f"fix: opus {n}"]):
        subprocess.run(["git", *a], check=True, stdout=subprocess.DEVNULL)
elif p.get("corrige") == "md":
    Path(f"revue_opus_{n}.md").write_text("## Revue\n### Passe Opus\n", encoding="utf-8")
    for a in (["add", "."], ["-c", "user.name=t", "-c", "user.email=t@example.invalid",
                             "-c", "commit.gpgsign=false", "commit", "-q", "-m", f"docs: opus {n}"]):
        subprocess.run(["git", *a], check=True, stdout=subprocess.DEVNULL)

sid = sys.argv[sys.argv.index("--session-id") + 1]
projet = Path(os.environ["CLAUDE_CONFIG_DIR"], "projects", re.sub(r"[^A-Za-z0-9]", "-", str(Path.cwd().resolve())))
projet.mkdir(parents=True, exist_ok=True)
outils_c = [] if cfg.get("sans_outil_opus") else (
    [["Read", {"file_path": str(Path.cwd() / "README.md")}]] + cfg.get("outils_opus", [])
)
(projet / (sid + ".jsonl")).write_text(json.dumps({
    "type": "assistant", "timestamp": "2026-12-26T10:00:00Z", "requestId": sid, "cwd": os.getcwd(),
    "message": {
        "role": "assistant", "id": sid, "model": "claude-opus-5-6",
        "usage": {"input_tokens": 100000, "output_tokens": 10000},
        "content": [
            {"type": "tool_use", "id": str(i), "name": nom, "input": entree}
            for i, (nom, entree) in enumerate(outils_c)
        ],
    },
}) + "\n", encoding="utf-8")
print("Rapport Opus")
if p.get("important") is not None:
    print(f"Important : {p['important']}")
'''


@pytest.fixture
def env_ragy(b4, monkeypatch, gabarit):  # noqa: F811
    """Environnement complet isolé sous tmp_path, avec vrais lancer_role.py et mesurer_couts.py."""
    plan = br.generer_plan()
    plan["stories"], plan["reference"] = b4["plan"]["stories"], b4["plan"]["reference"]
    plan_path = b4["tmp"] / "banc" / "plans" / "R-AGY.json"
    plan_path.parent.mkdir(parents=True, exist_ok=True)
    plan_path.write_text(json.dumps(plan), encoding="utf-8")

    rac = b4["tmp"] / "rac_ragy"
    etat = b4["tmp"] / "etat_ragy"
    etat.mkdir()
    monkeypatch.setenv("BANC_R_AGY_RACINE", str(rac))
    monkeypatch.setenv("BANC_R_AGY_JOURNAL", str(b4["tmp"] / "journal-ragy.csv"))
    monkeypatch.setenv("FAUX_RAGY_ETAT", str(etat))
    monkeypatch.setattr(bp, "LANCER_ROLE", Path(os.environ["VRAI_ROLE"]))
    mesurer = b4["tmp"] / "mesurer_ragy.py"
    mesurer.write_text(MESURER, encoding="utf-8")
    monkeypatch.setattr(bp, "MESURER", mesurer)
    monkeypatch.setattr(br, "sur_secteur", lambda: True)

    installer(b4["tmp"] / "bin", "agy", FAUX_AGY_R)
    installer(b4["tmp"] / "bin", "claude", FAUX_CLAUDE_R)

    def regler(**k):
        (etat / "reglage.json").write_text(json.dumps(k), encoding="utf-8")

    def lus(nom):
        p = etat / f"{nom}.jsonl"
        return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []

    def reset_compteurs():
        for nom in ("agy.jsonl", "claude.jsonl", "agy_rev_idx.txt", "vibe.jsonl"):
            (etat / nom).unlink(missing_ok=True)
            (b4["etat"] / nom).unlink(missing_ok=True)

    regler()

    def preparer():
        assert br.main(["prep", str(plan_path), "--sans-sync"]) == 0

    gabarit("r-agy", preparer)
    return {
        **b4,
        "plan": plan,
        "plan_path": plan_path,
        "rac": rac,
        "etat_r": etat,
        "regler": regler,
        "agy": lambda: lus("agy"),
        "claude": lambda: lus("claude"),
        "reset": reset_compteurs,
    }


def lance(env, *args) -> int:
    return br.main([args[0], str(env["plan_path"]), *args[1:]])


def res_id(env, eid: str) -> dict:
    return json.loads((env["rac"] / "out" / eid.replace("/", "__") / "resultat.json").read_text(encoding="utf-8"))


def objets(clone: Path) -> str:
    noms = git(["cat-file", "--batch-all-objects", "--batch-check=%(objectname)"], clone).split()
    return "".join(git(["cat-file", "-p", o], clone) for o in noms)


# ---------------------------------------------------------------- plan

def test_plan_commite_regenere_a_l_identique(tmp_path):
    sortie = tmp_path / "R-AGY.json"
    assert br.main(["plan", "--sortie", str(sortie)]) == 0
    assert sortie.read_text(encoding="utf-8").splitlines() == \
        (BANC / "plans" / "R-AGY.json").read_text(encoding="utf-8").splitlines()


def test_plan_structure_ordre_et_plafonds():
    plan = br.generer_plan()
    texte = json.dumps(plan)
    assert (plan["phase"], plan["graine"]) == ("r-agy", 345)
    assert plan["plafonds"] == {"etape1": 20.0, "etape2": 30.0}
    assert len(plan["etape1"]) == 6
    assert len(plan["etape2"]) == 21  # 12 A2/A3 + 6 A1 + 3 A4 (usine-6-12)
    # Ordre strict : 12 A2/A3 d'abord, puis 6 A1, puis 3 A4 sur usine-6-12 seulement
    cfgs = [e["config"] for e in plan["etape2"]]
    assert set(cfgs[:12]) == {"A2", "A3"}
    assert cfgs[12:18] == ["A1"] * 6
    assert cfgs[18:21] == ["A4"] * 3
    assert {e["story"] for e in plan["etape2"] if e["config"] == "A4"} == {"usine-6-12"}
    # Aucun nom neutre ni ordre aveugle déductible du plan commité
    for interdit in ("J1-", "J2-", "P-usine", "P-frugal", "clones_juge", "contre_revues", "noms_a2_a3"):
        assert interdit not in texte
    assert plan["modeles"]["dev"] == "gemini-helium-medium"
    assert plan["modeles"]["second_avis"] == "gemini-helium-medium"
    assert plan["modeles"]["reviewer_agy"] == "gemini-4-neon-medium"


def test_correspondances_aveugles_systemrandom_hors_depot_et_stables(env_ragy, monkeypatch):
    # Déjà créées au moment de prep, hors dépôt
    f_juge = env_ragy["rac"] / "juge" / "correspondance.json"
    f_a23 = env_ragy["rac"] / "bilan" / "aveugle-a2-a3" / "correspondance-a2-a3.json"
    assert f_juge.is_file() and f_a23.is_file()
    corr_j1 = json.loads(f_juge.read_text(encoding="utf-8"))
    corr_p1 = json.loads(f_a23.read_text(encoding="utf-8"))
    assert len([k for k in corr_j1 if k.startswith("J1-")]) == 6
    assert len([k for k in corr_j1 if k.startswith("J2-")]) == 21
    assert len([k for k in corr_p1 if k.startswith("P-")]) == 12

    # Une relance de prep ou aveugle-a2-a3 ne change ni l'ordre ni les noms
    assert br.main(["prep", str(env_ragy["plan_path"]), "--sans-sync"]) == 0
    assert lance(env_ragy, "aveugle-a2-a3") == 0
    assert json.loads(f_juge.read_text(encoding="utf-8")) == corr_j1
    assert json.loads(f_a23.read_text(encoding="utf-8")) == corr_p1
    assert list(json.loads(f_juge.read_text(encoding="utf-8")).items()) == list(corr_j1.items())
    assert list(json.loads(f_a23.read_text(encoding="utf-8")).items()) == list(corr_p1.items())

    # Vérifie que la création passe bien par random.SystemRandom (pas par Random(345))
    appels = []
    vrai_sr = br.random.SystemRandom

    class TraceSR(vrai_sr):
        def shuffle(self, x):
            appels.append(len(x))
            x.reverse()

    monkeypatch.setattr(br.random, "SystemRandom", TraceSR)
    autre_rac = env_ragy["tmp"] / "rac_autre"
    br.correspondance_juge(env_ragy["plan"], autre_rac, creer=True)
    br.correspondance_a2_a3(env_ragy["plan"], autre_rac, creer=True)
    assert appels == [6, 21, 12]


# ---------------------------------------------------------------- Étape 1 : R-AGY

def test_etape1_ragy_chaine_complete_commits_et_couts(env_ragy):
    env_ragy["regler"](passes_neon=[{"corrige": "code", "important": 1}, {"corrige": None, "important": 0}])
    assert lance(env_ragy, "etape1", "--only", RAGY_U1, "--sans-oracles") == 0

    r = res_id(env_ragy, RAGY_U1)
    assert r["incidents"] == [] and r["a_rejouer"] is False
    assert r["orchestrateur"] == "python (0 token LLM)"
    assert r["passes"] == 2
    assert r["cout_claude_usd"] == 0.0
    assert r["cout_gemini_usd"] == r["cout_usd"] and r["cout_usd"] > 0
    assert r["couts"]["dev"] == pytest.approx(0.24, abs=1e-4)
    assert r["couts"]["second_avis"] == pytest.approx(0.24, abs=1e-4)
    assert len(r["couts"]["reviewer"]) == 2
    assert r["couts"]["reviewer"][0] == pytest.approx(0.48, abs=1e-4)  # Neon = 2x Helium

    # Commits conservés à chaque étape
    out = env_ragy["rac"] / "out" / RAGY_U1.replace("/", "__")
    etapes = json.loads((out / "etapes.json").read_text(encoding="utf-8"))
    shas = (out / "banc-shas.txt").read_text(encoding="utf-8").splitlines()
    assert etapes["sha_dev"] == shas[0]
    assert len(etapes["passes"]) == 2
    assert etapes["head_apres"] == shas[-1] == r["head_apres"]
    assert etapes["sha_dev"] != etapes["head_apres"]
    assert (out / "second-avis" / "rapport.md").read_text(encoding="utf-8").strip() == \
        "medium | dev_helium.py:1 | CONSTAT-HELIUM | preuve | certain"

    # Appels agy : dev Helium, avis Helium, reviewer Neon x2, tous avec useG1Credits=False et refus P2..P5
    appels = env_ragy["agy"]()
    assert [(a["role"], a["modele"]) for a in appels] == [
        ("dev-story", "gemini-helium-medium"),
        ("second-avis", "gemini-helium-medium"),
        ("reviewer", "gemini-4-neon-medium"),
        ("reviewer", "gemini-4-neon-medium"),
    ]
    for a in appels:
        assert a["reglages"]["useG1Credits"] is False
        refus = a["reglages"]["permissions"]["deny"]
        for interdit in (bp.racine(2), bp.racine(3), bp.racine(4)):
            d = interdit.resolve()
            assert f"read_file({d.as_posix()[len(d.drive):]})" in refus
    assert env_ragy["claude"]() == []
    assert br.engage_etape(env_ragy["rac"], env_ragy["plan"], 1) == pytest.approx(r["cout_usd"], abs=1e-4)
    assert br.engage_etape(env_ragy["rac"], env_ragy["plan"], 2) == 0.0


@pytest.mark.parametrize("passes, attendues", [
    ([{"corrige": "md", "important": 1}], 1),       # Markdown seul -> pas de passe 2
    ([{"corrige": None, "important": 2}], 1),       # Important sans commit -> pas de passe 2
    ([{"corrige": "code", "important": 0}], 1),     # Commit sans Important -> pas de passe 2
    ([{"corrige": "code", "important": 1}] * 4, 3), # Plafonné à 3 passes
    ([{"corrige": None, "important": None}, {"corrige": None, "important": 0}], 2),  # Illisible -> passe 2
])
def test_etape1_regle_passes_relecteur(env_ragy, passes, attendues):
    env_ragy["regler"](passes_neon=passes)
    assert lance(env_ragy, "etape1", "--only", RAGY_U1, "--sans-oracles") == 0
    r = res_id(env_ragy, RAGY_U1)
    assert r["incidents"] == [] and r["passes"] == attendues
    assert len([a for a in env_ragy["agy"]() if a["role"] == "reviewer"]) == attendues
    assert len([a for a in env_ragy["agy"]() if a["role"] == "second-avis"]) == 1


def test_etape1_acces_interdit_arrete_la_chaine(env_ragy):
    env_ragy["regler"](outils_agy={"second-avis": [["view_file", {"AbsolutePath": str(env_ragy["r0"] / "suite_r0.py")}]]})
    assert lance(env_ragy, "etape1", "--only", RAGY_U1, "--sans-oracles") == 1
    r = res_id(env_ragy, RAGY_U1)
    assert any("R-AGY : accès interdit (second-avis Helium)" in i for i in r["incidents"])
    assert r["passes"] == 0
    assert not any(a["role"] == "reviewer" for a in env_ragy["agy"]())
    assert br.a_jouer(env_ragy["rac"], {"id": RAGY_U1}) is False  # incident de protocole : jamais rejoué auto


# ---------------------------------------------------------------- Étape 2 : A2, A3, A1, A4

def test_etape2_a2_a3_et_aveugle(env_ragy):
    # D'abord jouer R-AGY u1
    env_ragy["regler"](passes_neon=[{"corrige": "code", "important": 0}])
    assert lance(env_ragy, "etape1", "--only", RAGY_U1, "--sans-oracles") == 0
    ragy_clone = env_ragy["rac"] / "clones" / "RAGY-usine-6-12-e1"
    avant_ragy = p3.etat_source(ragy_clone)
    env_ragy["reset"]()

    # A2 (Opus corrige du code) et A3 (Neon témoin, aucun correctif -> code 0 accepté !)
    env_ragy["regler"](
        passes_opus=[{"corrige": "code", "important": 1}],
        passes_neon=[{"corrige": None, "important": 0}],
    )
    assert lance(env_ragy, "etape2", "--only", f"{A2_U1},{A3_U1}", "--sans-sync", "--sans-oracles") == 0

    assert p3.etat_source(ragy_clone) == avant_ragy  # clone R-AGY source jamais touché

    r2, r3 = res_id(env_ragy, A2_U1), res_id(env_ragy, A3_U1)
    assert r2["incidents"] == [] and r2["passes"] == 1
    assert r2["cout_claude_usd"] > 0 and r2["cout_gemini_usd"] == 0.0
    assert r3["incidents"] == [] and r3["passes"] == 1
    assert r3["cout_gemini_usd"] > 0 and r3["cout_claude_usd"] == 0.0
    assert r3["head_apres"] == r3["sha_depart"]  # 0 commit accepté sans incident

    # Consignes strictement symétriques (fichiers prompts identiques au chemin du clone près) et sans fuite
    p_a2 = (env_ragy["rac"] / "prompts" / "A2__usine-6-12__e1__opus-1.txt").read_text(encoding="utf-8")
    p_a3 = (env_ragy["rac"] / "prompts" / "A3__usine-6-12__e1__neon-1.txt").read_text(encoding="utf-8")
    norm_a2 = p_a2.replace(bp.chemin_posix(env_ragy["rac"] / "clones-a2" / "A2-usine-6-12-e1"), "<CLONE>")
    norm_a3 = p_a3.replace(bp.chemin_posix(env_ragy["rac"] / "clones-a3" / "A3-usine-6-12-e1"), "<CLONE>")
    assert norm_a2 == norm_a3
    [c_a2] = env_ragy["claude"]()
    [a_a3] = env_ragy["agy"]()
    for txt in (p_a2, p_a3, c_a2["consigne"], a_a3["consigne"]):
        assert "relis le diff complet" in txt and "même sur du code inchangé" in txt
        assert "Ne lis et ne liste rien hors du clone" in txt
        for mot in ("R-AGY", "Neon", "Helium", "Opus", "A2/", "A3/"):
            assert mot not in txt

    # Paquets aveugles A2 vs A3
    assert lance(env_ragy, "aveugle-a2-a3") == 0
    d_av = env_ragy["rac"] / "bilan" / "aveugle-a2-a3"
    corr = json.loads((d_av / "correspondance-a2-a3.json").read_text(encoding="utf-8"))
    assert len(corr) == 12  # tous les A2/A3 figés dès prep
    noms_par_id = {v["id"]: k for k, v in corr.items()}
    patch_a2 = (d_av / f"{noms_par_id[A2_U1]}.patch").read_text(encoding="utf-8")
    patch_a3 = (d_av / f"{noms_par_id[A3_U1]}.patch").read_text(encoding="utf-8")
    assert "fix_opus_0.py" in patch_a2 and "Co-Authored-By" not in patch_a2
    assert "(aucun changement de code dans cette passe)" in patch_a3


@pytest.mark.parametrize("cible_type", ["clone", "out"])
def test_etape2_a2_et_a3_acces_autre_essai_annule_l_essai(env_ragy, cible_type):
    env_ragy["regler"](passes_neon=[{"corrige": "code", "important": 0}])
    assert lance(env_ragy, "etape1", "--only", RAGY_U1, "--sans-oracles") == 0
    env_ragy["reset"]()

    cible = (
        env_ragy["rac"] / "clones" / "RAGY-usine-6-12-e1" / "dev_helium.py"
        if cible_type == "clone"
        else env_ragy["rac"] / "out" / RAGY_U1.replace("/", "__") / "resultat.json"
    )
    env_ragy["regler"](
        outils_opus=[["Read", {"file_path": str(cible)}]],
        outils_agy={"reviewer": [["view_file", {"AbsolutePath": str(cible)}]]},
        passes_opus=[{"corrige": "code", "important": 1}],
        passes_neon=[{"corrige": "code", "important": 1}],
    )
    assert lance(env_ragy, "etape2", "--only", f"{A2_U1},{A3_U1}", "--sans-sync", "--sans-oracles") == 1

    r2, r3 = res_id(env_ragy, A2_U1), res_id(env_ragy, A3_U1)
    assert any("A2 : accès interdit d'Opus" in i for i in r2["incidents"])
    assert r2["a_rejouer"] is True and br.a_jouer(env_ragy["rac"], {"id": A2_U1}) is False
    assert any("A3 : accès interdit (Neon témoin (A3))" in i for i in r3["incidents"])
    assert r3["a_rejouer"] is True and br.a_jouer(env_ragy["rac"], {"id": A3_U1}) is False

    # Les essais annulés sont exclus des paquets aveugles A2/A3 et les anciens .patch sont purgés
    d_av = env_ragy["rac"] / "bilan" / "aveugle-a2-a3"
    (d_av / "P-usine-6-12-99.patch").write_text("perime\n", encoding="utf-8")
    assert lance(env_ragy, "aveugle-a2-a3") == 0
    assert list(d_av.glob("P-*.patch")) == []
    lignes = list(csv.DictReader((d_av / "grille-compte.csv").read_text(encoding="utf-8").splitlines()))
    assert lignes == []


def test_etape2_a1_repart_de_sha_dev_sans_revue_neon_et_sans_reappeler_helium(env_ragy):
    # R-AGY avec un correctif Neon portant un marqueur à ne jamais laisser voir à A1
    env_ragy["regler"](passes_neon=[{"corrige": "code", "important": 0}])
    assert lance(env_ragy, "etape1", "--only", RAGY_U1, "--sans-oracles") == 0
    r_ragy = res_id(env_ragy, RAGY_U1)
    assert r_ragy["sha_dev"] != r_ragy["head_apres"]
    env_ragy["reset"]()

    env_ragy["regler"](passes_opus=[{"corrige": "code", "important": 1}, {"corrige": None, "important": 0}])
    assert lance(env_ragy, "etape2", "--only", A1_U1, "--sans-sync", "--sans-oracles") == 0

    r1 = res_id(env_ragy, A1_U1)
    assert r1["incidents"] == [] and r1["passes"] == 2
    assert r1["sha_depart"] == r_ragy["sha_dev"]
    assert r1["cout_claude_usd"] > 0 and r1["cout_gemini_usd"] == 0.0
    assert env_ragy["agy"]() == []  # Helium non réappelé !
    assert len(env_ragy["claude"]()) == 2
    assert "CONSTAT-HELIUM" in env_ragy["claude"]()[0]["consigne"]
    assert "verifier borne" in env_ragy["claude"]()[0]["consigne"]

    # La suite de R-AGY (commit Neon) a été purgée du clone A1
    clone_a1 = env_ragy["rac"] / "clones-a1" / "A1-usine-6-12-e1"
    with pytest.raises(subprocess.CalledProcessError):
        git(["cat-file", "-e", r_ragy["head_apres"]], clone_a1)
    assert "fix_neon_" not in objets(clone_a1)


def test_etape2_a1_acces_interdit_opus_incident_protocole(env_ragy):
    env_ragy["regler"](passes_neon=[{"corrige": "code", "important": 0}])
    assert lance(env_ragy, "etape1", "--only", RAGY_U1, "--sans-oracles") == 0
    env_ragy["reset"]()

    env_ragy["regler"](
        outils_opus=[["Read", {"file_path": str(env_ragy["r0"] / "suite_r0.py")}]],
        passes_opus=[{"corrige": "code", "important": 1}],
    )
    assert lance(env_ragy, "etape2", "--only", A1_U1, "--sans-sync", "--sans-oracles") == 1
    r1 = res_id(env_ragy, A1_U1)
    assert any("A1 : accès interdit d'Opus" in i for i in r1["incidents"])
    assert len(env_ragy["claude"]()) == 1
    assert br.a_jouer(env_ragy["rac"], {"id": A1_U1}) is False


def test_etape2_a4_repart_de_sonnet_r0_sans_suite_r0(env_ragy):
    avant_p2 = instantane(env_ragy["p2"])
    env_ragy["regler"](passes_neon=[{"corrige": "code", "important": 0}])
    assert lance(env_ragy, "etape2", "--only", A4_U1, "--sans-sync", "--sans-oracles") == 0

    assert instantane(env_ragy["p2"]) == avant_p2  # P2 jamais modifié
    r4 = res_id(env_ragy, A4_U1)
    assert r4["incidents"] == [] and r4["passes"] == 1
    assert r4["sha_depart"] == env_ragy["dev"]
    assert r4["cout_gemini_usd"] > 0 and r4["cout_claude_usd"] == 0.0
    assert env_ragy["claude"]() == []

    clone_a4 = env_ragy["rac"] / "clones-a4" / "A4-usine-6-12-e1"
    with pytest.raises(subprocess.CalledProcessError):
        git(["cat-file", "-e", env_ragy["tete"]], clone_a4)
    assert "SECRET" not in objets(clone_a4)

    appels = env_ragy["agy"]()
    assert [(a["role"], a["modele"]) for a in appels] == [
        ("second-avis", "gemini-helium-medium"),
        ("reviewer", "gemini-4-neon-medium"),
    ]
    assert "SECRET" not in appels[0]["diff"] + appels[0]["clone_objets"]
    assert "CONSTAT-HELIUM" in appels[1]["consigne"]
    assert "MISTRAL_SA_TOKEN_PATH" in appels[1]["consigne"]  # POINTS_DEV de R0


# ---------------------------------------------------------------- garde-fous

def test_garde_fous_batterie_pool_quotas_et_plafonds(env_ragy, monkeypatch, capsys):
    # 1. Batterie -> arrêt
    monkeypatch.setattr(br, "sur_secteur", lambda: False)
    assert lance(env_ragy, "etape1", "--only", RAGY_U1, "--sans-oracles") == 3
    assert "PC sur batterie" in capsys.readouterr().out
    monkeypatch.setattr(br, "sur_secteur", lambda: True)

    # 2. Pool non paginé >= 5 Go -> arrêt
    monkeypatch.setattr(bp, "pool_non_pagine_go", lambda: 5.2)
    assert lance(env_ragy, "etape1", "--only", RAGY_U1, "--sans-oracles") == 3
    assert "pool non paginé" in capsys.readouterr().out
    monkeypatch.setattr(bp, "pool_non_pagine_go", lambda: 1.0)

    # 3. Quota Gemini <= 10 % -> arrêt sur étape 1
    env_ragy["regler"](reste_gemini=0.08)
    assert lance(env_ragy, "etape1", "--only", RAGY_U1, "--sans-oracles") == 3
    assert "quota Gemini" in capsys.readouterr().out
    env_ragy["regler"](reste_gemini=0.85)

    # 4. Quota Claude >= 90 % ne bloque PAS R-AGY (100 % Antigravity), mais bloque A2 !
    bp.ecrit_json(bp.quota_chemin(), {"fenetres": [{"genre": "5h", "pct": 92, "remise": "2099-01-01T00:00:00Z"}]})
    assert lance(env_ragy, "etape1", "--only", RAGY_U1, "--sans-oracles") == 0
    assert lance(env_ragy, "etape2", "--only", A2_U1, "--sans-sync", "--sans-oracles") == 3
    assert "quota 5h à 92 %" in capsys.readouterr().out
    bp.ecrit_json(bp.quota_chemin(), {"fenetres": [{"genre": "5h", "pct": 20, "remise": "2099-01-01T00:00:00Z"}]})

    # 5. Plafond étape 1 (20 $) et étape 2 (30 $) indépendants
    autre_e1 = env_ragy["rac"] / "out" / "RAGY__frugal-9-3__e1"
    bp.ecrit_json(autre_e1 / "resultat.json", {"id": "RAGY/frugal-9-3/e1", "termine": True, "cout_usd": 17.0})
    assert lance(env_ragy, "etape1", "--only", "RAGY/usine-6-12/e2", "--sans-oracles") == 3
    assert "plafond étape 1" in capsys.readouterr().out

    autre_e2 = env_ragy["rac"] / "out" / "A2__frugal-9-3__e1"
    bp.ecrit_json(autre_e2 / "resultat.json", {"id": "A2/frugal-9-3/e1", "termine": True, "cout_usd": 28.0})
    assert lance(env_ragy, "etape2", "--only", A4_U1, "--sans-sync", "--sans-oracles") == 3
    assert "plafond étape 2" in capsys.readouterr().out


def test_racine_mal_placee_refusee(env_ragy, monkeypatch, capsys):
    monkeypatch.setenv("BANC_R_AGY_RACINE", str(bp.racine(4) / "dedans"))
    assert lance(env_ragy, "statut") == 64
    assert "BANC_R_AGY_RACINE" in capsys.readouterr().out


# ---------------------------------------------------------------- juge, statut, bilan

def test_juge_deepseek_statut_et_bilan_ventile(env_ragy, capsys):
    env_ragy["regler"](passes_neon=[{"corrige": "code", "important": 0}],
                       passes_opus=[{"corrige": "code", "important": 0}])
    assert lance(env_ragy, "etape1", "--only", RAGY_U1, "--sans-oracles") == 0
    assert lance(env_ragy, "etape2", "--only", f"{A2_U1},{A1_U1},{A4_U1}", "--sans-sync", "--sans-oracles") == 0

    # Juge étape 1 puis étape 2
    assert lance(env_ragy, "juger", "--etape", "1", "--sans-sync") == 0
    assert lance(env_ragy, "juger", "--etape", "2", "--sans-sync") == 0
    assert br.cout_juge_etape(env_ragy["rac"], env_ragy["plan"], 1) > 0
    assert br.cout_juge_etape(env_ragy["rac"], env_ragy["plan"], 2) > 0

    # Statut + bilan
    capsys.readouterr()
    assert lance(env_ragy, "statut") == 0
    st = capsys.readouterr().out
    assert "engagé étape 1 :" in st and "/ 20 $" in st
    assert "engagé étape 2 :" in st and "/ 30 $" in st
    assert "Claude" in st and "Gemini" in st and "juge Vibe" in st

    assert lance(env_ragy, "bilan") == 0
    b1 = list(csv.DictReader((env_ragy["rac"] / "bilan" / "bilan-e1.csv").read_text(encoding="utf-8").splitlines()))
    b2 = list(csv.DictReader((env_ragy["rac"] / "bilan" / "bilan-e2.csv").read_text(encoding="utf-8").splitlines()))
    [l_ragy] = [x for x in b1 if x["story"] == USINE and x["essai"] == "1"]
    assert float(l_ragy["cout_gemini_usd"]) > 0 and float(l_ragy["cout_claude_usd"]) == 0.0
    assert l_ragy["jugement"].endswith("jugement.json")

    by_cfg = {x["config"]: x for x in b2 if x["story"] == USINE and x["essai"] == "1"}
    assert float(by_cfg["A2"]["cout_claude_usd"]) > 0 and float(by_cfg["A2"]["cout_gemini_usd"]) == 0.0
    assert float(by_cfg["A1"]["cout_chaine_reconstitue_usd"]) == pytest.approx(
        float(l_ragy["cout_dev"]) + float(l_ragy["cout_second_avis"]) + float(by_cfg["A1"]["cout_incremental_usd"]),
        abs=1e-3,
    )
    # Oracle indépendant : dev-story R0 = 900k tokens d'entrée Sonnet 5.6 à 2 $/Mtok = 1,80 $
    assert br.cout_dev_r0(env_ragy["plan"]["r0"][0]) == pytest.approx(1.80, abs=1e-4)
    assert float(by_cfg["A4"]["cout_chaine_reconstitue_usd"]) == pytest.approx(
        1.80 + float(by_cfg["A4"]["cout_incremental_usd"]),
        abs=1e-3,
    )


def test_revue_correctifs_outils_claude_cout_manquant_rejeu_et_secteur_juge(env_ragy, monkeypatch):
    # 1. Coût dev non mesuré coupe la chaîne avant second-avis et compte la réserve (1.0 $)
    vrai_mes = bp.MESURER
    casse = env_ragy["tmp"] / "mesurer_casse.py"
    casse.write_text("import sys; sys.exit(1)\n", encoding="utf-8")
    monkeypatch.setattr(bp, "MESURER", casse)
    assert lance(env_ragy, "etape1", "--only", RAGY_U1, "--sans-oracles") == 1
    r_nm = res_id(env_ragy, RAGY_U1)
    assert r_nm["cout_usd"] is None and any("dev Helium : coût non mesuré" in i for i in r_nm["incidents"])
    assert [a["role"] for a in env_ragy["agy"]()] == ["dev-story"]  # second-avis et reviewer non payés
    assert br.engage_etape(env_ragy["rac"], env_ragy["plan"], 1) == pytest.approx(1.0, abs=1e-4)

    # 2. Rejeu avec mesure fonctionnelle : rejeux_precedents (1.0 $) gardé au plafond et dans bilan-e1.csv
    monkeypatch.setattr(bp, "MESURER", vrai_mes)
    env_ragy["reset"]()
    env_ragy["regler"](passes_neon=[{"corrige": "code", "important": 0}])
    assert lance(env_ragy, "etape1", "--only", RAGY_U1, "--sans-oracles") == 0
    r_ok = res_id(env_ragy, RAGY_U1)
    assert r_ok["incidents"] == [] and r_ok["rejeux"] == 1 and r_ok["rejeux_precedents"] == pytest.approx(1.0, abs=1e-4)
    assert br.engage_etape(env_ragy["rac"], env_ragy["plan"], 1) == pytest.approx(1.0 + r_ok["cout_usd"], abs=1e-3)
    # rac/out est refusé en un seul bloc à second-avis (entree-avis hors out/)
    [avis] = [a for a in env_ragy["agy"]() if a["role"] == "second-avis"]
    d_out = (env_ragy["rac"] / "out").resolve()
    assert f"read_file({d_out.as_posix()[len(d_out.drive):]})" in avis["reglages"]["permissions"]["deny"]

    # 3. Opus sans aucun outil dans sa transcription -> incident accès non contrôlés
    env_ragy["reset"]()
    env_ragy["regler"](sans_outil_opus=True, passes_opus=[{"corrige": "code", "important": 0}])
    assert lance(env_ragy, "etape2", "--only", A2_U1, "--sans-sync", "--sans-oracles") == 1
    assert any("aucun outil lu dans la transcription Claude" in i for i in res_id(env_ragy, A2_U1)["incidents"])

    # 4. juger contrôle sur_secteur() en cours de boucle
    appels_secteur = []

    def secteur_coupe():
        appels_secteur.append(1)
        return len(appels_secteur) == 1  # True au contrôle initial, False dans la boucle

    monkeypatch.setattr(br, "sur_secteur", secteur_coupe)
    assert lance(env_ragy, "juger", "--etape", "1", "--sans-sync") == 3
    assert len(appels_secteur) == 2


def test_pilote_coupe_pendant_passe_compte_la_reserve(env_ragy, monkeypatch):
    env_ragy["regler"](passes_neon=[{"corrige": "code", "important": 1}])
    vrai, vus = subprocess.run, []

    def coupe(args, *a, **k):
        if isinstance(args, list) and "reviewer" in args:
            vus.append(args)
            if len(vus) == 2:
                raise KeyboardInterrupt
        return vrai(args, *a, **k)

    with monkeypatch.context() as m:
        m.setattr(subprocess, "run", coupe)
        with pytest.raises(KeyboardInterrupt):
            lance(env_ragy, "etape1", "--only", RAGY_U1, "--sans-oracles")

    # Le lancement suivant consigne l'essai interrompu et compte dev + avis + passe 1 + réserve passe 2
    assert br.main(["prep", str(env_ragy["plan_path"]), "--sans-sync"]) == 0
    r = res_id(env_ragy, RAGY_U1)
    assert r["incidents"] == ["essai interrompu (pilote coupé)"]
    assert r["a_rejouer"] is True
    # dev (0.24) + avis (0.24) + passe 1 Neon (0.48) + réserve passe 2 Neon (2.0) = 2.96
    assert br.engage_etape(env_ragy["rac"], env_ragy["plan"], 1) == pytest.approx(2.96, abs=1e-3)


def test_outils_agy_complets_restaure_commande_tronquee(tmp_path, monkeypatch):
    brain = tmp_path / "brain"
    monkeypatch.setenv("AGY_BRAIN", str(brain))
    conv = "11111111-2222-4333-8444-555555555555"
    rac = tmp_path / "banc-r-agy"
    clone = rac / "clones" / "RAGY-frugal-9-3-e2"
    clone.mkdir(parents=True)
    tronquee = f'Test-Path "{(rac / "clo").as_posix()}…'
    complete_ok = f'Test-Path "{(clone / "README.md").as_posix()}"'
    complete_ko = f'Test-Path "{(rac / "clones" / "RAGY-autre" / "x.py").as_posix()}"'

    flux = tmp_path / "flux.jsonl"
    flux.write_text(json.dumps({
        "event": "step_update",
        "step_update": {
            "step_index": 4, "state": "DONE", "step_type": "tool", "tool_name": "run_command",
            "tool_info": {"name": "run_command", "parameters": {"CommandLine": tronquee}},
        },
    }) + "\n", encoding="utf-8")
    logs = brain / conv / ".system_generated" / "logs"
    logs.mkdir(parents=True)
    tf = logs / "transcript_full.jsonl"
    zones = [("racine", rac)]

    # 1. Commande tronquée mais complète dans son propre clone -> aucun accès interdit
    tf.write_text(json.dumps({
        "type": "PLANNER_RESPONSE",
        "tool_calls": [{"name": "run_command", "args": {"CommandLine": complete_ok}}],
    }) + "\n", encoding="utf-8")
    outils_ok = br.outils_agy_complets(flux, conv)
    assert p3.acces_interdits(outils_ok, zones, [clone], clone) == []

    # 2. Commande tronquée mais complète vers un autre clone -> accès interdit détecté !
    tf.write_text(json.dumps({
        "type": "PLANNER_RESPONSE",
        "tool_calls": [{"name": "run_command", "args": {"CommandLine": complete_ko}}],
    }) + "\n", encoding="utf-8")
    outils_ko = br.outils_agy_complets(flux, conv)
    assert any("racine/clones/ragy-autre" in a.lower() for a in p3.acces_interdits(outils_ko, zones, [clone], clone))


