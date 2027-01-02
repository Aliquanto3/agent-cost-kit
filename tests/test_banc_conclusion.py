"""Tests à sec des bancs de conclusion (phases 7 à 11, bancs/phase2-0.34.0/banc_conclusion.py).

`claude`, `vibe` et `agy` sont de faux exécutables sous le vrai lancer_role.py ; aucun modèle réel. Les critères
d'acceptation cités sont ceux de docs/spec-bancs-conclusion.md.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import test_banc_p6
from test_banc_p2 import BANC, banc, bp, git, sans_vrai_agy  # noqa: F401 - fixtures partagées
from test_banc_p3 import FAUX_VIBE, b3, installer, instantane, p3  # noqa: F401
from test_banc_p6 import CONSTAT, RAPPORT_DEV, b6, commit, option, p6  # noqa: F401
from test_banc_r_agy import FAUX_AGY_R

M1, N1, H1, S1 = (f"P8/{b}/usine-6-12/e1" for b in "MNHS")
import banc_conclusion as bc  # noqa: E402 - chemin posé par test_banc_p2

ra = bc.ra
SPEC = (BANC.parent.parent / "docs" / "spec-bancs-conclusion.md").read_text(encoding="utf-8")

ANCIENS = {"P2": "4cfb2dfe7e90bb42", "P3": "bed722dfb7f5018f", "P4": "51d2beffb620dbde", "P5": "af63b9d76b698a99", "P6": "18d7d78f41b43e95", "R-AGY": "9fc75d588bc39400"}

# Le faux claude de la phase 6, plus l'orchestrateur de la phase 2 et un venv factice.
CLAUDE = test_banc_p6.CLAUDE.replace(
    'role = arg("--agent").split(":")[1]', 'role = arg("--agent").split(":")[1] if "--agent" in sys.argv else "orchestrateur"'
).replace("sortie = []\n", '''sortie = []
if r.get("venv"):
    Path(".venv").mkdir(exist_ok=True)
    Path(".venv", "x").write_text("x", encoding="utf-8")
''', 1).replace('''else:
    n = sum(''', '''elif role == "orchestrateur":
    def tete():
        return subprocess.run(["git", "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout
    commite("app_dev.py", "feat: dev")
    dev = tete()
    commite("revue.py", "fix: revue")
    if not r.get("sans_journal"):
        Path(".git", "banc-shas.txt").write_text(dev + tete(), encoding="utf-8")
    sortie = ["RAPPORT-FINAL"]
else:
    n = sum(''', 1)
assert CLAUDE.count("orchestrateur") == 2
# `verifier` appelle `claude auth status` depuis le dépôt du kit : sans ceci, le faux y commiterait comme un orchestrateur.
CLAUDE = CLAUDE.replace('if "--version" in sys.argv:', 'if sys.argv[1:3] == ["auth", "status"]:\n    sys.exit(0)\nif "--version" in sys.argv:', 1)
assert '"auth"' in CLAUDE
CLAUDE = CLAUDE.replace('[arg("--model")]', '[r.get("modele_servi") or arg("--model")]').replace(
    '"requestId": sid,', '"requestId": sid, "effort": r.get("effort_servi") or ("--effort" in sys.argv and arg("--effort")),')
CLAUDE = CLAUDE.replace('    if p.get("corrige"):', '''    if p.get("ecrit"):
        Path(p["ecrit"]).write_text("x", encoding="utf-8")
    if p.get("corrige"):''')
CLAUDE = CLAUDE.replace('''    sortie = [d.get("rapport", "")]
''', '''    for nom, texte in d.get("apres", {}).items():  # écrit après le commit
        Path(nom).parent.mkdir(exist_ok=True)
        Path(nom).write_text(texte, encoding="utf-8")
    sortie = [d.get("rapport", "")]
''', 1)
assert '"apres"' in CLAUDE
assert CLAUDE.count("_servi") == 2 and CLAUDE.count('p["ecrit"]') == 1
VIBE = FAUX_VIBE.replace("if reglage.get(\"ecrit\"):", '''if reglage.get("commite"):
    import subprocess
    Path(reglage["commite"]).write_text("v = 1\\n", encoding="utf-8")
    for a in (["add", "."], ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
                             "commit", "-q", "-m", "fix: vibe"]):
        subprocess.run(["git", *a], check=True, stdout=subprocess.DEVNULL)
if reglage.get("ecrit"):''', 1)


@pytest.fixture
def c(b6, monkeypatch):  # noqa: F811
    """Racines 7 à 11 et R-AGY vides, faux harnais, plans calés sur les deux faux dépôts."""
    tmp, etat = b6["tmp"], b6["etat"]
    for n in (7, 8, 9, 10, 11):
        monkeypatch.setenv(f"BANC_P{n}_RACINE", str(tmp / f"rac{n}"))
    monkeypatch.setenv("BANC_R_AGY_RACINE", str(tmp / "rac_ragy"))
    monkeypatch.setenv("FAUX_RAGY_ETAT", str(etat))
    monkeypatch.setattr(ra, "sur_secteur", lambda: True)  # frontière système : l'alimentation du poste
    for nom, script in (("claude", CLAUDE), ("agy", FAUX_AGY_R), ("vibe", VIBE)):
        installer(tmp / "bin", nom, script)
    with open(tmp / "vibe-home" / "config.toml", "a", encoding="utf-8") as f:
        f.write('[[models]]\nname = "mistral-large-4-0"\nalias = "relecteur-large"\nthinking = "high"\n')
    toml = ra.lr.toml_role_vibe("reviewer").read_bytes().replace(b"\r\n", b"\n")
    par_depot = {s["depot"]: s for s in b6["plan"]["stories"].values()}
    plans = {}
    for n in bc.PHASES:
        plan = bc.generer_plan(n)
        plan["stories"] = {sid: par_depot[s["depot"]] for sid, s in plan["stories"].items()}
        if n != 7:
            plan["reference"] = {**b6["plan"]["reference"], "vibe": {"reviewer.toml": hashlib.sha256(toml).hexdigest()}}
        plans[n] = plan
        (tmp / "banc" / "plans" / f"P{n}.json").write_text(json.dumps(plan), encoding="utf-8")

    def regler_agy(**k):
        (etat / "reglage.json").write_text(json.dumps(k), encoding="utf-8")

    def lus(nom):
        p = etat / f"{nom}.jsonl"
        return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []

    regler_agy()
    (etat / "vibe.json").write_text(json.dumps({"modele": "mistral-large-4-0", "commite": "revue.md"}),
                                    encoding="utf-8")
    return {**b6, "plans": plans, "regler_agy": regler_agy, "agy": lambda: lus("agy"), "vibe": lambda: lus("vibe")}


def lance(c, cmd, phase, *options) -> int:
    return bc.main([cmd, "--phase", str(phase), "--plan", str(c["tmp"] / "banc" / "plans" / f"P{phase}.json"),
                    *map(str, options)])


ACCORDS = {8: "50", 9: "22", 10: "58", 11: "36"}


def run(c, phase, ident, *options) -> int:
    return lance(c, "run", phase, "--accord", ACCORDS[phase], "--only", ident, "--sans-sync", "--sans-oracles", *options)


def essai(c, ident) -> dict:
    return next(e for p in c["plans"].values() for e in p["essais"] if e["id"] == ident)


def rac(phase) -> Path:
    return bp.racine(phase)


def out(phase, ident) -> Path:
    return rac(phase) / "out" / ident.replace("/", "__")


def res(phase, ident) -> dict:
    return json.loads((out(phase, ident) / "resultat.json").read_text(encoding="utf-8"))


def clone(c, phase, ident) -> Path:
    return rac(phase) / "clones" / essai(c, ident)["clone"]


def pose(phase, ident, cout) -> None:
    bp.ecrit_json(out(phase, ident) / "resultat.json", {"termine": True, "cout_usd": cout})


def objets(d: Path) -> str:
    noms = git(["cat-file", "--batch-all-objects", "--batch-check=%(objectname)"], d).split()
    return "".join(git(["cat-file", "-p", o], d) for o in noms)


def livrer(c, racine: Path, x: dict, dossier: Path, depart: str, *commits: dict, **resultat) -> list[str]:
    """Livré fabriqué sans modèle : un clone du faux dépôt et ses commits. Rend leurs SHA."""
    s = c["plans"][7]["stories"].get(x["story"]) or c["plans"][9]["stories"][x["story"]]
    dossier.parent.mkdir(parents=True, exist_ok=True)
    modele = c["tmp"] / "modeles" / f"{s['depot']}-{depart}"
    if not modele.exists():
        git(["clone", "-q", "--template=", str(c["tmp"] / "gh" / s["depot"]), str(modele)], c["tmp"])
        git(["checkout", "-q", "-B", "story", s[depart]], modele)
        git(["remote", "remove", "origin"], modele)
    shutil.copytree(modele, dossier)
    shas = [commit(dossier, fichiers) for fichiers in commits]
    bp.ecrit_json(racine / "out" / x["id"].replace("/", "__") / "resultat.json", {
        "termine": True, "a_rejouer": False, "cout_usd": 1.0, "couts": {}, "head_apres": git(["rev-parse", "HEAD"], dossier),
        **resultat})
    return shas


GRAVITES = {"U01": "medium", "U02": "low", "U03a": "medium", "U07": "high"}


def livrer_p6(c) -> None:
    for x in c["plans"][8]["sources"]:
        d = rac(6) / "clones" / x["clone"]
        dev, _ = livrer(c, rac(6), x, d, "base", {"dev.py": "d = 1\n"}, {"suite.py": f"# {d.as_posix()} R0-S\ns = 2\n"})
        r = {**bp.lit_json(rac(6) / "out" / x["id"].replace("/", "__") / "resultat.json"), "sha_dev": dev}
        bp.ecrit_json(rac(6) / "out" / x["id"].replace("/", "__") / "resultat.json", r)
        for role, texte in (("dev", f"{RAPPORT_DEV}, code dans {d}, voir {x['clone']}"), ("avis", CONSTAT)):
            p = rac(6) / "out" / x["id"].replace("/", "__") / role / "rapport.md"
            p.parent.mkdir(parents=True)
            p.write_text(texte, encoding="utf-8")
    listes = "# Défauts (banc R0-S)\n"
    for sid in bp.STORIES:
        bp.ecrit_json(rac(6) / "lecture" / f"comptes-{sid}.json", {"gravites": GRAVITES, "presents": {"L02": ["U01"]}})
        listes += f"\n## {sid}\n\n- U01 : défaut de {sid}.\n"
    (rac(6) / "liste-defauts.md").write_text(listes + "\n## Ajouts du juge\n\nSECRET-JUGE\n", encoding="utf-8")


def livrer_p7(c) -> None:
    """Les 18 livrés des phases 2, 6 et R-AGY ; chacun nomme sa configuration, son clone et son modèle."""
    livrer_p6(c)
    shutil.rmtree(rac(2) / "clones", onerror=lambda f, p, _: (os.chmod(p, 0o666), f(p)))
    shutil.rmtree(rac(2) / "out")
    for x in c["plans"][7]["livres"]:
        if x["config"] == "R0-S":
            continue
        a1 = x["config"] == "A1"
        racine = rac(2) if not a1 else ra.racine()
        d = racine / ("clones-a1" if a1 else "clones") / x["clone"]
        livrer(c, racine, x, d, "base", {
            "app.py": f"# VRAI-CODE {d} ({x['config']}, RAGY, R-AGY) relu par Opus, avis de Helium\nx = '{x['clone']}'\n",
            "docs/n.md": "## Revue\nREVUE-MD\n"})
        if a1:
            bp.ecrit_json(ra.racine() / "out" / x["source"].replace("/", "__") / "resultat.json",
                          {"couts": {"dev": 0.4, "second_avis": 0.2}})


@pytest.fixture
def c8(c, gabarit):
    gabarit("conclusion-p6", lambda: livrer_p6(c))
    assert lance(c, "prep", 8, "--sans-sync") == 0
    return c


@pytest.fixture
def c7(c, gabarit):
    gabarit("conclusion-p7", lambda: livrer_p7(c))
    return c


# ---------------------------------------------------------------- plans (critère 1)

@pytest.mark.parametrize("phase", bc.PHASES)
def test_plans_regeneres_a_l_identique(phase, tmp_path):
    for n in (1, 2):
        assert bc.main(["plan", "--phase", str(phase), "--sortie", str(tmp_path / f"{n}.json")]) == 0
    assert (tmp_path / "1.json").read_bytes() == (tmp_path / "2.json").read_bytes()
    assert (tmp_path / "1.json").read_text(encoding="utf-8").splitlines() == \
        (BANC / "plans" / f"P{phase}.json").read_text(encoding="utf-8").splitlines()


def test_plans_anciens_inchanges():
    """SHA-256 des plans au départ de ces bancs, en fins de ligne LF."""
    vus = {n: hashlib.sha256((BANC / "plans" / f"{n}.json").read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:16]
           for n in ("P2", "P3", "P4", "P5", "P6", "R-AGY")}
    assert vus == ANCIENS


def test_contenu_des_plans():
    plans = {n: bc.generer_plan(n) for n in bc.PHASES}
    assert {n: (p["graine"], p["plafonds"]["total"], len(p["essais"])) for n, p in plans.items()} == {
        7: (347, 0.0, 0), 8: (348, 50.0, 24), 9: (349, 22.0, 36), 10: (350, 58.0, 18), 11: (351, 36.0, 27)}
    assert len(plans[7]["livres"]) == 18
    assert {n: list(p["stories"]) for n, p in plans.items()} == {
        7: ["usine-6-12", "frugal-9-3"], 8: ["usine-6-12", "frugal-9-3"], 9: ["usine-6-11", "usine-6-13", "frugal-9-4"],
        10: ["usine-6-13", "frugal-9-4"], 11: ["usine-6-11", "usine-6-13", "frugal-9-4"]}
    for n in (8, 9, 10, 11):
        assert plans[n]["reference"]["plugin"] == "0.42.0"
        assert plans[n]["reference"]["agents"]["reviewer.md"].startswith("f1412dd1dbe8")
        clones = [e["clone"] for e in plans[n]["essais"]]
        assert len(set(clones)) == len(clones)
        assert all(re.fullmatch(rf"P{n}-{e['story']}-\d\d", e["clone"]) for e in plans[n]["essais"])
    assert {b: (d["modele"], d["effort"], d["plafond"]) for b, d in plans[8]["bras"].items()} == {
        "M": ("opus", "medium", 3.0), "H": ("opus", "high", 4.5), "S": ("sonnet", "medium", 3.0), "N": ("opus", "medium", 3.0)}
    assert {e["bras"]: e["reserve"] for e in plans[10]["essais"]} == {"R0": 6.0, "R0-S": 6.0, "A1": 4.6}
    assert plans[9]["relecteurs"]["vibe"]["modele"] == "mistral-large-4-0"


# ---------------------------------------------------------------- lecture de la phase 7 (critère 2)

def paquet(phase, sid) -> str:
    [p] = (rac(phase) / "lecture").glob(f"*-aveugles-{sid}.md")
    return p.read_text(encoding="utf-8")


def correspondance(phase, sid) -> dict:
    return json.loads((rac(phase) / "lecture" / f"correspondance-{sid}.json").read_text(encoding="utf-8"))


def test_lecture_p7_deux_paquets_anonymes_racines_intactes(c7, capsys):
    racines = [rac(2), rac(6), ra.racine()]
    avant = [instantane(r) for r in racines]
    assert lance(c7, "lecture", 7) == 0
    affiche = capsys.readouterr().out
    assert [instantane(r) for r in racines] == avant
    for sid in bp.STORIES:
        texte, noms = paquet(7, sid), correspondance(7, sid)
        assert sorted(noms) == [f"L{n:02d}" for n in range(1, 10)] and texte.count("\n## L") == 9
        assert sorted(noms.values()) == sorted(x["id"] for x in c7["plans"][7]["livres"] if x["story"] == sid)
        assert texte.count("VRAI-CODE") == 6
        for interdit in ("R0", "R-AGY", "RAGY", "A1", "P2-", "P6-", "rac2", "rac6", "Opus", "Helium", "REVUE-MD", "n.md",
                         c7["tmp"].name):
            assert interdit not in texte, interdit
        assert not any(i in affiche for i in noms.values())
        grille = (rac(7) / "lecture" / f"grille-{sid}.md").read_text(encoding="utf-8")
        assert f"- U01 : défaut de {sid}." in grille and "| U07 | high |" in grille
        assert "SECRET-JUGE" not in grille and "R0-S" not in grille
    assert lance(c7, "lecture", 7) == 3 and "existent déjà" in capsys.readouterr().out
    assert lance(c7, "lecture", 7, "--rejouer") == 0


def test_lecture_p7_refuse_s_il_manque_un_livre(c7, capsys):
    (ra.racine() / "out" / "A1__frugal-9-3__e2" / "resultat.json").unlink()
    assert lance(c7, "verifier", 7) == 1
    assert "A1/frugal-9-3/e2 : livré absent" in capsys.readouterr().out
    assert lance(c7, "lecture", 7) == 3
    assert "A1/frugal-9-3/e2 : livré absent" in capsys.readouterr().out
    assert not (rac(7) / "lecture").exists()


def test_cout_de_a1_avec_developpeur_et_second_avis(c7, capsys):
    assert lance(c7, "verifier", 7) == 0
    assert lance(c7, "bilan", 7) == 0
    sortie = capsys.readouterr().out
    assert re.search(r"A1 +usine-6-12 +1\.60 \$ en moyenne sur 3", sortie)  # 1 + 0,4 + 0,2
    assert re.search(r"R0 +usine-6-12 +1\.00 \$ en moyenne sur 3", sortie)


# ---------------------------------------------------------------- phase 8 (critère 3)

def neutre(texte: str, *paires) -> str:
    texte = texte.replace("\r\n", "\n")
    for valeur, nom in paires:
        texte = texte.replace(str(valeur), nom)
    return texte


def test_p8_meme_consigne_que_p6_et_depart_au_sha_du_developpeur(c):
    livrer_p6(c)
    p6_id = "P6/R0-S/usine-6-12/e1"  # rejoué pour de vrai par le pilote de la phase 6
    source = rac(6) / "clones" / "P6-usine-6-12-e1"
    bp.rmtree_force(source)
    shutil.rmtree(rac(6) / "out" / p6_id.replace("/", "__"))
    c["regler"](dev={"rapport": f"{RAPPORT_DEV} dans {source.as_posix()}/app.py"}, passes=[{"corrige": "code", "important": 0}])
    assert test_banc_p6.joue(c) == 0
    r6 = res(6, p6_id)
    assert r6["incidents"] == [] and r6["head_apres"] != r6["sha_dev"]
    assert lance(c, "prep", 8, "--sans-sync") == 0
    avant = instantane(rac(6))
    for ident in (M1, H1, S1):
        assert run(c, 8, ident) == 0
        assert res(8, ident)["incidents"] == [] and res(8, ident)["sha_dev"] == r6["sha_dev"]
    assert instantane(rac(6)) == avant
    appels = c["claude"]()[-4:]
    reference = neutre(appels[0]["consigne"], (source.as_posix(), "<clone>"), ((rac(6) / "specs").as_posix(), "<specs>"))
    assert "POINT-OUVERT-7" in reference and "CONSTAT-Y" in reference
    for ident, appel, reglage in zip((M1, H1, S1), appels[1:], (("opus", "medium", "3.0"), ("opus", "high", "4.5"),
                                                              ("sonnet", "medium", "3.0"))):
        assert neutre(appel["consigne"], (clone(c, 8, ident).as_posix(), "<clone>"),
                      ((rac(8) / "specs").as_posix(), "<specs>")) == reference
        assert tuple(option(appel, o) for o in ("--model", "--effort", "--max-budget-usd")) == reglage
        assert "suite de l'essai source" not in appel["consigne"] and "P6-" not in appel["consigne"]
        assert git(["merge-base", "story", r6["sha_dev"]], clone(c, 8, ident)) == r6["sha_dev"]
        with pytest.raises(Exception):  # la suite de l'essai source n'y est pas
            git(["cat-file", "-e", r6["head_apres"]], clone(c, 8, ident))


def test_p8_n_transmet_les_deux_avis_sans_nommer_leurs_modeles(c8):
    c8["regler_agy"](reponse_avis="medium | dev.py:1 | CONSTAT-H, Helium (Gemini) | preuve")
    assert run(c8, 8, N1) == 0
    r = res(8, N1)
    assert r["incidents"] == [] and r["couts"]["helium"] > 0 and len(r["couts"]["opus"]) == 1
    assert r["cout_usd"] == pytest.approx(r["couts"]["helium"] + r["couts"]["opus"][0], abs=1e-3)
    [avis], [opus] = c8["agy"](), c8["claude"]()
    assert avis["role"] == "second-avis" and avis["modele"] == "gemini-helium-medium"
    assert "dev.py" in avis["diff"] and "suite.py" not in avis["clone_objets"]
    assert CONSTAT in opus["consigne"] and "CONSTAT-H" in opus["consigne"]
    assert not re.search(r"(?i)haiku|helium|gemini|antigravity", opus["consigne"])


def test_p8_n_masque_aussi_l_avis_de_haiku_sans_toucher_au_code_cite(c8):
    p = rac(6) / "out" / "P6__R0-S__usine-6-12__e1" / "avis" / "rapport.md"
    p.write_text("Avis de Haiku : `local:claude-haiku-5-5` accepté", encoding="utf-8")
    assert run(c8, 8, N1) == 0
    [opus] = c8["claude"]()
    assert "Avis de un relecteur : `local:claude-haiku-5-5` accepté" in opus["consigne"]


@pytest.mark.parametrize("ident, servi, vu", [
    (H1, {"effort_servi": "medium"}, "claude-opus-5-6/medium au lieu de opus/high"),    # l'en-tête de l'agent l'emporte
    (S1, {"modele_servi": "opus"}, "claude-opus-5-6/medium au lieu de sonnet/medium"),
    (M1, {"modele_servi": "sonnet"}, "claude-sonnet-5-6/medium au lieu de opus/medium"),
])
def test_p8_reglage_servi_different_de_celui_du_bras(c8, ident, servi, vu):
    c8["regler"](**servi)
    assert run(c8, 8, ident) == 3
    assert res(8, ident)["incidents"] == [f"{ident.split('/')[1]} : réglage servi {vu}"]


def test_p8_correctif_non_commite_est_un_incident(c8):
    c8["regler"](passes=[{"important": 1, "ecrit": "fix.py"}])
    assert run(c8, 8, M1) == 3
    assert res(8, M1)["incidents"] == ["M : travail du relecteur non commité, la lecture ne le verrait pas"]


def test_pilote_coupe_pendant_un_appel_compte_a_son_plafond(c8, monkeypatch, capsys):
    """Coupure au lancement du processus du relecteur, avis de Helium déjà payé, puis pendant le rejeu."""
    vrai, plan = bp.run_cmd, c8["plans"][8]

    def coupe(cmd, *a, **k):
        if "reviewer" in cmd:
            raise KeyboardInterrupt
        return vrai(cmd, *a, **k)

    engages = []
    for options in ((), ("--rejouer",)):
        monkeypatch.setattr(bp, "run_cmd", coupe)  # frontière externe : le processus du harnais
        with pytest.raises(KeyboardInterrupt):
            run(c8, 8, N1, *options)
        monkeypatch.setattr(bp, "run_cmd", vrai)
        assert run(c8, 8, N1) == 1 and "pilote coupé" in capsys.readouterr().out  # repris, pas rejoué
        engages.append(p3.engage(rac(8), plan))
    assert c8["claude"]() == [] and len(c8["agy"]()) == 2
    assert 3.0 < engages[0] < 3.6 and engages[1] == pytest.approx(2 * engages[0], abs=1e-3)


def test_p8_points_du_developpeur_transposes(c8):
    assert run(c8, 8, M1) == 0
    [opus] = c8["claude"]()
    assert f"code dans {clone(c8, 8, M1).as_posix()}, voir {essai(c8, M1)['clone']}" in opus["consigne"]


def test_p8_refuse_une_source_absente(c8, capsys):
    (rac(6) / "out" / "P6__R0-S__frugal-9-3__e3" / "avis" / "rapport.md").unlink()
    assert run(c8, 8, M1) == 3 and c8["claude"]() == []
    assert "P6/R0-S/frugal-9-3/e3 : avis/rapport.md absent ou vide" in capsys.readouterr().out


# ---------------------------------------------------------------- phase 9 (critère 4)

@pytest.fixture
def c9(c, monkeypatch):
    """Dépôt du kit factice dont les fiches sont validées ; les vraies attendent Anaël."""
    kit = c["tmp"] / "github" / "agent-cost-kit"
    (kit / "bancs").mkdir(parents=True)
    fiches = json.loads((bp.KIT / "bancs" / "verite-terrain.json").read_text(encoding="utf-8"))
    for f in fiches["fiches"]:
        f["validation"] = "confirmé"
    (kit / "bancs" / "verite-terrain.json").write_text(json.dumps(fiches), encoding="utf-8")
    shutil.copyfile(bp.KIT / "bancs" / "corpus.json", kit / "bancs" / "corpus.json")
    git(["init", "-q"], kit)
    commit(kit, {"README.md": "kit\n"})
    monkeypatch.setattr(bp, "KIT", kit)
    assert lance(c, "prep", 9, "--sans-sync") == 0
    c["regler"](passes=[{"corrige": "md", "important": 0}])
    return c


def test_p9_consignes_identiques_au_texte_fige_pres(c9):
    ids = [f"P9/{cfg}/usine-6-11/e1" for cfg in ("T-opus", "Q-opus", "T-vibe", "Q-vibe")]
    for i in ids:
        assert run(c9, 9, i) == 0
        assert res(9, i)["incidents"] == [] and res(9, i)["passes"] == 1 and res(9, i)["cout_usd"] > 0
    textes = [neutre(a["consigne"], (clone(c9, 9, i).as_posix(), "<clone>"))
              for a, i in zip(c9["claude"]() + c9["vibe"](), ids)]
    fige = "\n".join(x[2:] for x in SPEC.split("Texte ajouté, figé :\n\n")[1].split("\n\n**Matière.**")[0].splitlines())
    assert textes[1] == textes[0] + fige + "\n"
    assert textes[2:] == textes[:2]
    assert "Liste" not in textes[0] and "Relève tes constats sur tout ce diff" in textes[0]
    s = c9["plans"][9]["stories"]["usine-6-11"]
    assert git(["rev-parse", "HEAD~1"], clone(c9, 9, ids[0])) == s["tete"] == \
        git(["rev-parse", "HEAD~1"], clone(c9, 9, ids[2]))  # la revue commitée part de la livraison
    [t, _] = c9["vibe"]()
    assert [t["argv"][t["argv"].index(o) + 1] for o in ("--model", "--thinking", "--max-price")] == \
        ["relecteur-large", "high", "1.0"]
    assert option(c9["claude"]()[0], "--model") == "opus" and option(c9["claude"]()[0], "--effort") == "medium"


def test_p9_modele_vibe_inattendu_et_acces_interdit(c9):
    etat = c9["etat"] / "vibe.json"
    etat.write_text(json.dumps({"modele": "autre", "commite": "revue.md"}), encoding="utf-8")
    assert run(c9, 9, "P9/T-vibe/usine-6-11/e1") == 3
    assert res(9, "P9/T-vibe/usine-6-11/e1")["incidents"] == ["T : modèle réel autre au lieu de mistral-large-4-0"]
    etat.write_text(json.dumps({"modele": "mistral-large-4-0", "outils": [
        ["read_file", {"path": str(bp.KIT / "bancs" / "verite-terrain.json")}]]}), encoding="utf-8")
    assert run(c9, 9, "P9/T-vibe/usine-6-11/e2") == 3
    [incident] = res(9, "P9/T-vibe/usine-6-11/e2")["incidents"]
    assert incident.startswith("T : accès du relecteur à un banc") and "verite-terrain" in incident


@pytest.mark.parametrize("claude, vibe, attendu", [
    ([{"important": 1}], {}, "revue non consignée"),                                        # constats dans le rapport seul
    ([{"important": 1, "corrige": "code"}], {"commite": "fix.py"}, "revue non consignée"),  # code commité, pas la revue
    ([{"important": 1, "ecrit": "revue.md"}], {"ecrit": True}, "non commité"),
])
def test_p9_relecture_que_la_lecture_ne_verrait_pas(c9, claude, vibe, attendu):
    c9["regler"](passes=claude)
    (c9["etat"] / "vibe.json").write_text(json.dumps({"modele": "mistral-large-4-0", **vibe}), encoding="utf-8")
    for ident in ("P9/Q-opus/usine-6-11/e1", "P9/Q-vibe/usine-6-11/e1"):
        assert run(c9, 9, ident) == 3
        [incident] = res(9, ident)["incidents"]
        assert attendu in incident


def test_p9_refuse_des_fiches_non_validees(c, capsys):
    assert lance(c, "prep", 9, "--sans-sync") == 0
    fiches = {f["id"]: f for f in json.loads((bp.KIT / "bancs" / "verite-terrain.json").read_text(encoding="utf-8"))["fiches"]}
    if all(fiches[i]["validation"] for i in bc.FICHES_A_VALIDER):
        pytest.skip("fiches validées depuis")
    assert run(c, 9, "P9/T-opus/usine-6-11/e1") == 3 and c["claude"]() == []
    assert "fiches non validées par Anaël" in capsys.readouterr().out


def test_p9_lecture_sans_la_reponse_aux_questions(c9):
    plan = c9["plans"][9]
    revue = ("## Revue\n\n### Passe 1\n\n- **Important**, medium : CONSTAT-UN, voir question 2,\n  suite du constat\n"
             "- remarque SANS-ETIQUETTE\n\n### Réponses aux trois questions\n\n1. REPONSE important\n")
    for e in plan["essais"]:
        bp.rmtree_force(rac(9) / "clones" / e["clone"])
        fait = [{"docs/revue.md": revue, "fix.py": "f = 1\n"}] if e["bras"] == "Q" else []
        livrer(c9, rac(9), e, rac(9) / "clones" / e["clone"], "tete", *fait)
    assert lance(c9, "lecture", 9) == 0
    for sid in plan["stories"]:
        texte = paquet(9, sid)
        assert texte.count("\n## V") == 12 and texte.count("CONSTAT-UN") == 6 == texte.count("fix.py b/fix.py")
        assert "CONSTAT-UN, voir [masqué], suite du constat" in texte
        for interdit in ("REPONSE", "SANS-ETIQUETTE", "question", "T-opus", "Q-vibe", "P9-"):
            assert interdit not in texte, interdit
    assert "- f13 : " in (rac(9) / "lecture" / "grille-frugal-9-4.md").read_text(encoding="utf-8")


# ---------------------------------------------------------------- phase 10 (critère 5)

def decision_p7(configs=("R0", "R0-S", "A1"), **k) -> None:
    bp.ecrit_json(rac(7) / "decision.json", {"phase": 7, "configs_phase10": list(configs), "lecteurs_phase10": 2, **k})


R0_U, R0S_U, A1_U = (f"P10/{b}/usine-6-13/e1" for b in ("R0", "R0-S", "A1"))


@pytest.fixture
def c10(c):
    decision_p7()
    assert lance(c, "prep", 10, "--sans-sync", "--configs", "R0-S,A1") == 0
    return c


def test_p10_les_trois_chaines_et_leurs_clones_purges(c10):
    tete = c10["plans"][10]["stories"]["usine-6-13"]["tete"]
    for i in (R0_U, R0S_U, A1_U):
        d = clone(c10, 10, i)
        with pytest.raises(Exception):
            git(["cat-file", "-e", tete], d)
        assert "y = 2" not in objets(d) and git(["remote"], d) == ""
        assert run(c10, 10, i) == 0, res(10, i)["incidents"]
        assert res(10, i)["incidents"] == [] and res(10, i)["cout_usd"] > 0
    r0, dev, avis, opus, relecteur = c10["claude"]()
    assert [x["role"] for x in (r0, dev, avis, opus, relecteur)] == \
        ["orchestrateur", "dev-story", "second-avis", "reviewer", "reviewer"]
    assert "phase 10, configuration R0)" in r0["consigne"] and option(r0, "--max-budget-usd") == "6.0"
    assert [option(x, "--model") for x in (dev, avis, opus, relecteur)] == ["sonnet", "haiku", "opus", "opus"]
    assert res(10, R0_U)["shas"][0] != res(10, R0_U)["head_apres"] == res(10, R0_U)["shas"][1]
    a_dev, a_avis = c10["agy"]()
    assert [(x["role"], x["modele"]) for x in (a_dev, a_avis)] == \
        [("dev-story", "gemini-helium-medium"), ("second-avis", "gemini-helium-medium")]
    assert "CONSTAT-HELIUM" in relecteur["consigne"] and "verifier borne" in relecteur["consigne"]
    assert option(relecteur, "--effort") == "medium"
    couts = res(10, A1_U)["couts"]
    assert res(10, A1_U)["cout_usd"] == pytest.approx(couts["dev"] + couts["second-avis"] + couts["opus"][0], abs=1e-3)
    assert a_dev["cwd"] == str(clone(c10, 10, A1_U)) and not (rac(10) / "clones-a1").exists()


def test_p10_acces_a_une_fiche_ou_a_une_source_est_un_incident(c10):
    for ident, role, cible in ((R0_U, "orchestrateur", bp.KIT / "bancs" / "verite-terrain.json"),
                               (R0S_U, "dev-story", rac(10) / "sources" / "x.py"),
                               (A1_U, "reviewer", rac(2) / "out" / "x.patch")):
        c10["regler"](outils={role: [["Read", {"file_path": str(cible)}]]})
        assert run(c10, 10, ident) == 3
        [incident] = res(10, ident)["incidents"]
        assert incident.startswith(ident.split("/")[1] + " : accès "), incident


def test_p10_journal_des_sha_exige_pour_r0(c10):
    c10["regler"](sans_journal=True)
    assert run(c10, 10, R0_U) == 3
    assert res(10, R0_U)["incidents"] == ["banc-shas.txt absent ou incomplet (journal non tenu)"]


def test_p10_configs(c, capsys):
    assert lance(c, "prep", 10, "--sans-sync") == 64
    for texte in ("R0", "A2", "R0-S,X"):
        assert lance(c, "prep", 10, "--sans-sync", "--configs", texte) == 64
    decision_p7(("R0", "A1"))
    assert lance(c, "prep", 10, "--sans-sync", "--configs", "R0-S") == 64  # écartée en phase 7
    assert "la phase 7 garde R0, A1" in capsys.readouterr().out
    assert lance(c, "prep", 10, "--sans-sync", "--configs", "A1") == 0
    assert bp.lit_json(rac(10) / "configs.json") == {"configs": ["R0", "A1"]}
    noms = {e["clone"]: e["bras"] for e in c["plans"][10]["essais"]}
    assert sorted(noms[p.name] for p in (rac(10) / "clones").iterdir()) == ["A1"] * 6 + ["R0"] * 6
    assert run(c, 10, R0S_U) == 64 and run(c, 10, R0_U, "--configs", "R0-S,A1") == 64
    assert c["claude"]() == []


def test_p10_non_lancee_sans_la_phase_7_ou_si_elle_ecarte_tout(c, capsys):
    assert lance(c, "prep", 10, "--sans-sync", "--configs", "A1") == 0
    assert run(c, 10, R0_U) == 3 and "décision de la phase 7 absente" in capsys.readouterr().out
    decision_p7(())
    assert run(c, 10, R0_U) == 3 and "la phase 10 n'est pas lancée" in capsys.readouterr().out
    assert c["claude"]() == []


# ---------------------------------------------------------------- plafond, accord (critères 6 et 7)

def test_plafond_avant_un_essai(c8, capsys):
    pose(8, "P8/S/frugal-9-3/e3", 47.1)
    assert run(c8, 8, M1) == 3  # 47,1 + 3
    assert "plafond : 50.10 $ avec P8/M/usine-6-12/e1 (plafond 50 $)" in capsys.readouterr().out
    assert run(c8, 8, N1) == 3 and c8["claude"]() == [] == c8["agy"]()
    pose(8, "P8/S/frugal-9-3/e3", 47.0)
    assert run(c8, 8, M1) == 0  # 50 pile


@pytest.mark.parametrize("ident, engage, appels, manque", [
    (M1, 45.0, ["reviewer"], "passe 2 d'Opus non lancée (51.00 $"),
    (H1, 45.0, ["reviewer"], "passe 2 d'Opus non lancée (54.00 $"),
    (N1, 44.0, ["reviewer"], "passe 2 d'Opus non lancée (50.60 $"),
])
def test_plafond_entre_deux_appels_chacun_a_son_maximum(c8, monkeypatch, ident, engage, appels, manque):
    monkeypatch.setattr(bp, "MESURER", c8["tmp"] / "absent" / "mesurer.py")  # rien n'est mesuré : chacun au plafond
    c8["regler"](passes=[{"corrige": "code", "important": 1}])
    pose(8, "P8/S/frugal-9-3/e3", engage)
    assert run(c8, 8, ident) == 3
    r = res(8, ident)
    assert [x["role"] for x in c8["claude"]()] == appels and manque in r["incidents"][0]
    assert r["cout_usd"] is None
    assert p3.engage(rac(8), c8["plans"][8]) == round(engage + r["cout_reserve_usd"], 4) <= 50


def test_plafond_entre_le_developpeur_et_le_second_avis_de_a1(c10, monkeypatch):
    monkeypatch.setattr(bp, "MESURER", c10["tmp"] / "absent" / "mesurer.py")
    pose(10, "P10/R0/frugal-9-4/e3", 53.4)  # 53,4 + 4,6 = 58
    assert run(c10, 10, A1_U) == 3
    r = res(10, A1_U)
    assert [x["role"] for x in c10["agy"]()] == ["dev-story", "second-avis"]
    assert r["cout_reserve_usd"] == 4.6 and r["cout_usd"] is None
    assert p3.engage(rac(10), c10["plans"][10]) == 58.0


def test_quota_gemini_bas_arrete_avant_l_appel(c8, capsys):
    c8["regler_agy"](reste_gemini=0.05)
    assert run(c8, 8, N1) == 3 and c8["agy"]() == [] == c8["claude"]()
    assert "quota Gemini" in capsys.readouterr().out
    assert run(c8, 8, M1) == 0  # M n'appelle pas Gemini


def test_agents_et_quota_claude(c8, capsys):
    agent = c8["tmp"] / "plugin" / "agents" / "dev-story.md"
    vrai = agent.read_bytes()
    agent.write_bytes(b"autre")
    assert run(c8, 8, M1) == 3 and "agents installés différents" in capsys.readouterr().out
    agent.write_bytes(vrai)
    q = c8["tmp"] / "claude-config" / "cost-kit" / "quota.json"
    q.write_text(json.dumps({"fenetres": [{"genre": "5h", "pct": 95}]}), encoding="utf-8")
    assert run(c8, 8, M1) == 3 and "quota 5h à 95 %" in capsys.readouterr().out
    assert c8["claude"]() == []


def test_run_exige_l_accord_exact_et_refuse_la_phase_7(c8, capsys):
    for accord in ([], ["--accord", "41"], ["--accord", "quarante"], ["--accord", "nan"]):
        assert lance(c8, "run", 8, "--only", M1, "--sans-sync", "--sans-oracles", *accord) == 64
    assert "--accord 50 attendu" in capsys.readouterr().out
    assert lance(c8, "run", 7, "--accord", "0") == 64
    assert "phase 7 : aucun essai" in capsys.readouterr().out
    assert c8["claude"]() == [] == c8["agy"]() and not (rac(8) / "out").exists()


def test_plan_modifie_refuse_par_run_et_decision(c8, capsys):
    p = c8["tmp"] / "banc" / "plans" / "P8.json"
    plan = json.loads(p.read_text(encoding="utf-8"))
    for cle, valeur, accord in (("plafonds", {"total": 90.0, "alerte": 72.0}, "90"), ("essais", plan["essais"][:3], "50"),
                                ("bras", {**plan["bras"], "H": plan["bras"]["M"]}, "50")):
        p.write_text(json.dumps({**plan, cle: valeur}), encoding="utf-8")
        assert lance(c8, "run", 8, "--accord", accord, "--sans-sync", "--sans-oracles") == 64
        assert lance(c8, "decision", 8) == 64
        assert capsys.readouterr().out.count(f"plan différent de celui du protocole : {cle}\n") == 2
    assert c8["claude"]() == [] == c8["agy"]()


def test_usages_invalides(c, capsys):
    assert bc.main([]) == 64 and bc.main(["lecture"]) == 64 and bc.main(["lecture", "--phase", "6"]) == 64
    assert lance(c, "lecture", 7, "--rejour") == 64
    assert "argument inconnu : --rejour" in capsys.readouterr().out


def test_racine_dans_un_autre_banc_refusee(c, monkeypatch, capsys):
    monkeypatch.setenv("BANC_P8_RACINE", str(ra.racine() / "x"))
    assert lance(c, "statut", 8) == 64 and "BANC_P8_RACINE" in capsys.readouterr().out


# ---------------------------------------------------------------- venv, incidents (critères 8 et 9)

def test_venv_de_l_essai_supprime_et_lui_seul(c8):
    voisin = clone(c8, 8, H1) / ".venv" / "x"
    ancien = rac(6) / "clones" / "P6-usine-6-12-e1" / ".venv" / "x"
    for p in (voisin, ancien):
        p.parent.mkdir()
        p.write_text("x", encoding="utf-8")
    c8["regler"](venv=True)
    assert run(c8, 8, M1) == 0
    d = clone(c8, 8, M1)
    assert not (d / ".venv").exists() and (d / ".git").is_dir() and (d / "dev.py").is_file()
    assert (out(8, M1) / "livre.patch").stat().st_size > 0 and res(8, M1)["termine"] is True
    assert voisin.is_file() and ancien.is_file()


def test_venv_hors_de_la_racine_jamais_supprime(tmp_path):
    dehors = tmp_path / "autre" / "clone"
    (dehors / ".venv").mkdir(parents=True)
    (tmp_path / "rac" / "clones").mkdir(parents=True)
    assert "sort du clone" in bc.supprime_venv(tmp_path / "rac", dehors)
    assert (dehors / ".venv").is_dir()
    d = tmp_path / "rac" / "clones" / "c"
    d.mkdir()
    assert bc.supprime_venv(tmp_path / "rac", d) is None
    try:
        (d / ".venv").symlink_to(dehors / ".venv", target_is_directory=True)
    except OSError:
        pytest.skip("liens symboliques refusés sur ce poste")
    assert "sort du clone" in bc.supprime_venv(tmp_path / "rac", d)
    assert (dehors / ".venv").is_dir()


def test_incident_arrete_la_serie_et_ne_se_rejoue_que_nomme(c8, capsys):
    c8["regler"](outils={"reviewer": [["Read", {"file_path": str(rac(6) / "out" / "x.md")}]]})
    sans_helium = [e["id"] for e in c8["plans"][8]["essais"] if e["bras"] != "N"]
    premier, second = sans_helium[:2]
    serie = ("--only", ",".join(sans_helium[:2]))
    base = ["run", 8, "--accord", 50, "--sans-sync", "--sans-oracles"]
    assert lance(c8, *base, *serie) == 3
    assert f"{premier} en incident" in capsys.readouterr().out
    assert len(c8["claude"]()) == 1 and not out(8, second).exists()
    c8["regler"](outils={})
    assert run(c8, 8, premier) == 1 and len(c8["claude"]()) == 1
    assert f"--only {premier} --rejouer" in capsys.readouterr().out
    assert lance(c8, *base, "--rejouer") == 64
    assert run(c8, 8, premier, "--rejouer") == 0
    r = res(8, premier)
    assert r["incidents"] == [] and r["rejeux"] == 1 and r["rejeux_precedents"] > 0
    assert p3.engage(rac(8), c8["plans"][8]) == pytest.approx(r["cout_usd"] + r["rejeux_precedents"], abs=1e-4)


def test_essai_reussi_jamais_repaye(c8):
    assert run(c8, 8, M1) == 0 and run(c8, 8, M1) == 0
    assert len(c8["claude"]()) == 1


# ---------------------------------------------------------------- comptes figés et décision (critère 10)

def ecrit_comptes(phase, sid, lecteur, **k) -> Path:
    p = rac(phase) / "lecture" / f"comptes-{sid}-{lecteur}.json"
    p.write_text(json.dumps({"phase": phase, "story": sid, "lecteur": lecteur, **k}), encoding="utf-8")
    return p


def presents(phase, sid, q) -> dict:
    """{nom neutre: défauts} où chaque configuration a `q[config]` défauts medium, tous sur son essai 1."""
    d = {}
    for nom, ident in correspondance(phase, sid).items():
        bras = next(x["bras"] for x in c_livres(phase) if x["id"] == ident)
        d[nom] = [f"X{i:02d}" for i in range(q[bras])] if ident.endswith("e1") else ["U02"]
    return d


def c_livres(phase) -> list:
    plan = bc.generer_plan(phase)
    return plan.get("livres") or plan["essais"]


GRAV_X = {"U02": "low", **{f"X{i:02d}": "medium" for i in range(12)}}


def fige_story(c, phase, sid, un, deux, arbitre) -> None:
    for lecteur, q in ((1, un), (2, deux), ("arbitrage", arbitre)):
        p = ecrit_comptes(phase, sid, lecteur, gravites=GRAV_X, presents=presents(phase, sid, q),
                          **({"desaccords": {"X01": "low"}} if lecteur == 1 else {}))
        assert lance(c, "figer", phase, p) == 0


def test_decision_p7_de_bout_en_bout(c7, capsys):
    assert lance(c7, "lecture", 7) == 0
    assert lance(c7, "decision", 7) == 3 and "comptes non figés" in capsys.readouterr().out
    u, f = bp.STORIES
    fige_story(c7, 7, u, {"R0": 4, "R0-S": 5, "A1": 2}, {"R0": 4, "R0-S": 6, "A1": 2}, {"R0": 4, "R0-S": 5, "A1": 2})
    fige_story(c7, 7, f, {"R0": 3, "R0-S": 3, "A1": 2}, {"R0": 3, "R0-S": 3, "A1": 5}, {"R0": 3, "R0-S": 3, "A1": 2})
    avant = capsys.readouterr().out
    assert not any(x["id"] in avant for x in c7["plans"][7]["livres"])
    assert lance(c7, "decision", 7) == 0
    d = bp.lit_json(rac(7) / "decision.json")
    assert d["q"] == {"R0": {u: 4, f: 3}, "R0-S": {u: 5, f: 3}, "A1": {u: 2, f: 2}}
    assert d["cas"] == {"A1": "A1 mieux", "R0-S": "R0-S non tranché"}
    assert d["desaccords"] == [f"lecteur 1, {sid} : X01 medium -> low" for sid in (u, f)]  # sans effet sur q
    assert d["instables"] == ["A1, frugal-9-3"] and d["lecteurs_phase10"] == 4  # 2 contre 5
    assert d["configs_phase10"] == ["R0", "R0-S", "A1"] and d["couts"]["A1"][u] == 4.8
    assert "doubler les lecteurs en phase 10" in capsys.readouterr().out
    # un nouveau tirage est refusé, un fichier modifié aussi
    assert lance(c7, "lecture", 7, "--rejouer") == 3
    p = rac(7) / "lecture" / f"comptes-{u}-1.json"
    p.write_text(p.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    capsys.readouterr()
    assert lance(c7, "decision", 7) == 3
    assert f"comptes-{u}-1.json : modifié ou supprimé depuis `figer`" in capsys.readouterr().out


def test_figer_refuse_un_format_invalide(c7, capsys):
    assert lance(c7, "lecture", 7) == 0
    sid = "usine-6-12"
    bons = {"gravites": GRAV_X, "presents": presents(7, sid, {"R0": 1, "R0-S": 1, "A1": 1})}

    def refuse(message, lecteur=1, **k):
        capsys.readouterr()
        assert lance(c7, "figer", 7, ecrit_comptes(7, sid, lecteur, **{**bons, **k})) == 3
        assert message in capsys.readouterr().out

    refuse("lecteur attendu : 1, 2, arbitrage", lecteur=3)
    refuse("une entrée par nom du paquet attendue (9)", presents={"L01": []})
    refuse("gravité différente de celle de la phase 6 : U01", gravites={**GRAV_X, "U01": "low"})
    refuse("high, medium, low attendus", gravites={"U02": "grave"})
    for faux in ({"U02": "low"}, {"INCONNU": "high"}, {"U02": "grave"}, ["U02"]):
        refuse("« desaccords »", desaccords=faux)
    refuse("liste sans doublon", presents={**bons["presents"], "L01": ["INCONNU"]})
    refuse("liste sans doublon", presents={**bons["presents"], "L01": ["U02", "U02"]})
    refuse("figer d'abord les comptes de chaque lecteur", lecteur="arbitrage")
    assert not (rac(7) / "lecture" / bc.FIGES).exists()
    for n in (1, 2):
        assert lance(c7, "figer", 7, ecrit_comptes(7, sid, n, **bons)) == 0
    refuse("change un point où les lecteurs s'accordent", lecteur="arbitrage",
           presents=presents(7, sid, {"R0": 2, "R0-S": 1, "A1": 1}))
    refuse("défauts qu'aucun lecteur n'a relevés : Z01", lecteur="arbitrage", gravites={**GRAV_X, "Z01": "low"})
    ailleurs = c7["tmp"] / "comptes.json"
    ailleurs.write_text("{}", encoding="utf-8")
    assert lance(c7, "figer", 7, ailleurs) == 3 and "sous le dossier lecture/" in capsys.readouterr().out


U, F = bp.STORIES


@pytest.mark.parametrize("a1, cas", [
    ((4, 2), "A1 mieux"),         # 6 contre 9 : gain de 3
    ((6, 0), "A1 mieux"),         # +1 sur une story, permis
    ((4, 3), "A1 au niveau"),     # gain de 2
    ((6, 5), "A1 au niveau"),     # +1 et +1
    ((7, 0), "R0 reste"),         # +2 sur une story, malgré un gain de 2
])
def test_regle_p7_a1(a1, cas):
    q = {"R0": {U: 5, F: 4}, "R0-S": {U: 5, F: 4}, "A1": dict(zip((U, F), a1))}
    d = bc.regle_p7(q, [q, q])
    assert d["cas"]["A1"] == cas and d["instables"] == [] and d["lecteurs_phase10"] == 2
    assert d["configs_phase10"] == (["R0", "R0-S"] if cas == "R0 reste" else ["R0", "R0-S", "A1"])


@pytest.mark.parametrize("un, deux, cas, configs", [
    ((3, 3), (3, 3), "R0-S tient", ["R0", "R0-S"]),
    ((4, 2), (2, 4), "R0-S dépasse", []),       # chacun dépasse, sur des stories différentes : phase 10 non lancée
    ((3, 3), (4, 3), "R0-S non tranché", ["R0", "R0-S"]),
])
def test_regle_p7_r0s(un, deux, cas, configs):
    def q(v):
        return {"R0": {U: 2, F: 2}, "R0-S": dict(zip((U, F), v)), "A1": {U: 4, F: 2}}

    d = bc.regle_p7(q(un), [q(un), q(deux)])
    assert d["cas"] == {"A1": "R0 reste", "R0-S": cas} and d["configs_phase10"] == configs


@pytest.mark.parametrize("ecart, stable", [(2, True), (3, False)])
def test_controle_de_methode_p7(ecart, stable):
    q = {cfg: {U: 5, F: 5} for cfg in ("R0", "R0-S", "A1")}
    autre = {**q, "R0": {U: 5, F: 5 - ecart}}
    d = bc.regle_p7(q, [q, autre])
    assert (d["instables"], d["lecteurs_phase10"]) == (([], 2) if stable else (["R0, frugal-9-3"], 4))


COUTS_P8 = {"M": {U: 3.0, F: 4.0}, "S": {U: 2.4, F: 3.2}}


@pytest.mark.parametrize("scores, couts, cas", [
    ({"H": 13, "S": 9, "N": 13}, COUTS_P8, {"H": "retenu", "S": "retenu", "N": "retenu"}),
    ({"H": 12, "S": 8, "N": 12}, COUTS_P8, {"H": "écarté", "S": "écarté", "N": "écarté"}),
    ({"H": 10, "S": 10, "N": 10}, {**COUTS_P8, "S": {U: 1.0, F: 3.21}}, {"H": "écarté", "S": "écarté", "N": "écarté"}),
])
def test_regle_p8(scores, couts, cas):
    assert bc.regle_p8({"M": 10, **scores}, couts, 10)["cas"] == cas


@pytest.mark.parametrize("c_p6, retenu", [(8, True), (12, True), (7, False), (13, False)])
def test_regle_p8_temoin_a_3_de_p6(c_p6, retenu):
    d = bc.regle_p8({"M": 10, "H": 20, "S": 20, "N": 20}, COUTS_P8, c_p6)
    assert (d["cas"]["H"] == "retenu") is retenu
    if not retenu:
        assert d["conclusions"] == ["Le témoin s'écarte de 3 de la relecture de P6 : aucun bras n'est retenu sur ce banc"]


@pytest.mark.parametrize("vues_q, faux_q, cout_q, cas", [
    (7, 3, 1.3, "gain"), (6, 1, 1.0, "non concluant"), (4, 1, 1.0, "non concluant"), (3, 1, 1.0, "aucun gain"),
    (2, 1, 1.0, "aucun gain"), (7, 4, 1.0, "gain sous réserve"), (7, 1, 1.31, "gain sous réserve"),
])
def test_regle_p9(vues_q, faux_q, cout_q, cas):
    assert bc.regle_p9({"T": 3, "Q": vues_q}, {"T": 1, "Q": faux_q}, {"T": 1.0, "Q": cout_q})[0] == cas


@pytest.mark.parametrize("ecarts, cout, cas", [
    ((1, 1, 1, 2), 9.0, "remplace R0"),
    ((0, 0, 0, 0), 9.01, "non concluant"),    # plus de 90 % du coût
    ((0, 0, 0, 3), 5.0, "non concluant"),     # au-delà de + 2
    ((0, 0, 2, 2), 5.0, "R0 confirmé"),
    ((-3, -3, 2, 3), 5.0, "R0 confirmé"),
])
def test_regle_p10(ecarts, cout, cas):
    stories = ("a", "b", "c", "d")
    q = {"R0": dict.fromkeys(stories, 3), "A1": {s: 3 + e for s, e in zip(stories, ecarts)}}
    couts = {"R0": dict.fromkeys(stories, 2.5), "A1": {"a": cout, "b": 0.0, "c": 0.0, "d": 0.0}}
    assert bc.regle_p10(q, couts, "A1")[0] == cas


def test_decision_p8_de_bout_en_bout(c8, capsys):
    plan = c8["plans"][8]
    dev = {x["id"]: bp.lit_json(rac(6) / "out" / x["id"].replace("/", "__") / "resultat.json")["sha_dev"]
           for x in plan["sources"]}
    for e in plan["essais"]:
        d = rac(8) / "clones" / e["clone"]
        commit(d, {"fix.py": "f = 1\n"})
        bp.ecrit_json(out(8, e["id"]) / "resultat.json", {
            "termine": True, "a_rejouer": False, "cout_usd": {"S": 0.8, "H": 1.5}.get(e["bras"], 1.0),
            "sha_dev": dev[e["source"]], "head_apres": git(["rev-parse", "HEAD"], d)})
    assert lance(c8, "lecture", 8) == 0
    corriges = {"M": 2, "H": 4, "S": 2, "N": 2, "R0-S": 1}  # par story, sur l'essai 1
    for sid in plan["stories"]:
        texte = paquet(8, sid)
        assert texte.count("\n## C") == 15 and "d = 1" not in texte  # le code du développeur n'est pas dans le diff
        table, regressions = {}, {}
        for nom, ident in correspondance(8, sid).items():
            bras, premier = ident.split("/")[1], ident.endswith("e1")
            table[nom] = [f"X{i:02d}" for i in range(corriges[bras])] + ["U02"] if premier else []
            regressions[nom] = ["X11"] if premier and bras == "N" else []
        p = ecrit_comptes(8, sid, 1, gravites=GRAV_X, corriges=table, regressions=regressions)
        assert lance(c8, "figer", 8, p) == 0
    assert lance(c8, "decision", 8) == 0
    d = bp.lit_json(rac(8) / "decision.json")
    assert d["c"] == {"M": 4, "H": 8, "S": 4, "N": 2} and d["c_p6"] == 2 and d["ecart_temoin"] == 2
    assert d["cas"] == {"H": "retenu", "S": "retenu", "N": "écarté"}
    assert "Haiku seul confirmé, piste close" in capsys.readouterr().out


def test_decision_p9_de_bout_en_bout(c9, capsys):
    plan = c9["plans"][9]
    for e in plan["essais"]:
        bp.rmtree_force(rac(9) / "clones" / e["clone"])
        livrer(c9, rac(9), e, rac(9) / "clones" / e["clone"], "tete", cout_usd=0.5)
    assert lance(c9, "lecture", 9) == 0
    vues = {"usine-6-11": ["f01", "f02"], "usine-6-13": ["f09"], "frugal-9-4": []}
    for sid in plan["stories"]:
        table = {}
        for nom, ident in correspondance(9, sid).items():
            cfg = ident.split("/")[1]
            table[nom] = (vues[sid] if cfg == "Q-opus" else []) + (["f13"] if sid == "frugal-9-4" and cfg != "T-vibe" else [])
        p = ecrit_comptes(9, sid, 1, vues=table, faux=dict.fromkeys(table, 0))
        assert lance(c9, "figer", 9, p) == 0
    assert lance(c9, "decision", 9) == 0
    d = bp.lit_json(rac(9) / "decision.json")
    assert d["vues"] == {"opus": {"T": 0, "Q": 9}, "vibe": {"T": 0, "Q": 0}}  # f13 ne compte pas
    assert d["controle"] == {"opus": {"T": 3, "Q": 3}, "vibe": {"T": 0, "Q": 3}}
    assert d["cas"] == {"opus": "gain", "vibe": "aucun gain"}
    sortie = capsys.readouterr().out
    assert "opus : Ajout proposé dans `agents/reviewer.md` pour ce harnais" in sortie
    assert "ATTENTION, vibe : le contrôle f13 n'est jamais vu (T)" in sortie and "ATTENTION, opus" not in sortie


def test_decision_p10_sur_quatre_stories(c, capsys):
    decision_p7(("R0", "A1"), q={"R0": {U: 4, F: 3}, "R0-S": {U: 9, F: 9}, "A1": {U: 2, F: 3}},
                couts={"R0": {U: 9.0, F: 9.0}, "R0-S": {U: 9.0, F: 9.0}, "A1": {U: 7.0, F: 7.0}})
    assert lance(c, "prep", 10, "--sans-sync", "--configs", "A1") == 0
    for e in c["plans"][10]["essais"]:
        if e["bras"] == "R0-S":
            continue
        d = rac(10) / "clones" / e["clone"]
        commit(d, {"app.py": "a = 1\n"})
        bp.ecrit_json(out(10, e["id"]) / "resultat.json", {
            "termine": True, "a_rejouer": False, "cout_usd": 3.0 if e["bras"] == "R0" else 2.0,
            "head_apres": git(["rev-parse", "HEAD"], d)})
    assert lance(c, "lecture", 10) == 0
    for sid in c["plans"][10]["stories"]:
        assert paquet(10, sid).count("\n## L") == 6
        q = {"R0": 2, "A1": 3 if sid == "usine-6-13" else 4}
        fige_story(c, 10, sid, q, q, q)
    assert lance(c, "decision", 10) == 0
    d = bp.lit_json(rac(10) / "decision.json")
    assert d["q"]["A1"] == {U: 2, F: 3, "usine-6-13": 3, "frugal-9-4": 4}
    assert d["couts"]["R0"] == {U: 9.0, F: 9.0, "usine-6-13": 9.0, "frugal-9-4": 9.0}
    assert d["cas"] == {"A1": "remplace R0"}  # +1, 0, -2, +2 ; 26 $ contre 36
    assert "`A1` remplace `R0` par défaut (si Antigravity est installé)" in capsys.readouterr().out


# ---------------------------------------------------------------- phase 11

SIDS = ("usine-6-11", "usine-6-13", "frugal-9-4")
D1, M11, S11 = (f"P11/{b}/usine-6-11/e1" for b in "DMS")


@pytest.fixture
def c11(c):
    assert lance(c, "prep", 11, "--sans-sync") == 0
    c["regler"](passes=[{"corrige": "code", "important": 0}])
    return c


def lisible(sha, d) -> bool:
    try:
        git(["cat-file", "-e", sha], d)
    except Exception:
        return False
    return True


def test_p11_plan():
    plan = bc.generer_plan(11)
    essais = plan["essais"]
    assert [e["id"] for e in essais if e["bras"] == "D"].__len__() == 9
    assert sorted(e["id"] for e in essais) == sorted(
        f"P11/{b}/{sid}/e{k}" for b in "DMS" for sid in SIDS for k in (1, 2, 3))
    rang = {e["id"]: n for n, e in enumerate(essais)}
    for e in essais:
        if e["bras"] == "D":
            assert "source" not in e and e["reserve"] == 3.3
        else:
            assert e["source"] == e["id"].replace(f"/{e['bras']}/", "/D/") and e["reserve"] == 3.0
            assert rang[e["source"]] < rang[e["id"]]
    assert [e["id"] for e in essais] != sorted(e["id"] for e in essais)
    assert [e["clone"] for e in essais] == [f"P11-{e['story']}-{n:02d}" for n, e in enumerate(essais, 1)]
    assert {b: (d["modele"], d["effort"], d["plafond"]) for b, d in plan["bras"].items()} == {
        "M": ("opus", "medium", 3.0), "S": ("sonnet", "medium", 3.0)}
    assert plan["plafonds"] == {"total": 36.0, "alerte": 28.8} and plan["reference"] == bc.REFERENCE


def test_p11_prep_ne_clone_que_les_departs_et_commandes_de_lecture_seule(c11, capsys):
    departs = sorted(e["clone"] for e in c11["plans"][11]["essais"] if e["bras"] == "D")
    assert sorted(p.name for p in (rac(11) / "clones").iterdir()) == departs
    tete = c11["plans"][11]["stories"]["usine-6-11"]["tete"]
    assert not lisible(tete, clone(c11, 11, D1))  # la livraison réelle est purgée
    capsys.readouterr()
    assert lance(c11, "statut", 11) == 0 and lance(c11, "bilan", 11) == 0
    sortie = capsys.readouterr().out
    assert f"{D1}" in sortie and "engagé : 0.00 $ sur 36 $" in sortie
    avant = git(["rev-parse", "HEAD"], bp.KIT)
    assert lance(c11, "verifier", 11) in (0, 1)
    assert "départ" not in capsys.readouterr().out
    assert c11["claude"]() == [] and git(["rev-parse", "HEAD"], bp.KIT) == avant  # ni rôle lancé, ni commit dans le kit


def test_p11_depart_puis_deux_relectures_au_meme_commit(c11, monkeypatch):
    assert run(c11, 11, D1) == 0
    d = res(11, D1)
    assert d["incidents"] == [] and set(d["couts"]) == {"dev", "avis"} and d["head_apres"] == d["sha_dev"]
    assert d["cout_usd"] == pytest.approx(d["couts"]["dev"] + d["couts"]["avis"], abs=1e-3)
    appels = c11["claude"]()
    assert [(a["role"], option(a, "--model"), option(a, "--effort"), option(a, "--max-budget-usd")) for a in appels] == [
        ("dev-story", "sonnet", "medium", "3.0"), ("second-avis", "haiku", "medium", "0.3")]
    for ident, heure in ((M11, "12:00:00"), (S11, "12:00:01")):
        # Dans la même seconde, les deux faux correctifs donneraient le même commit, donc le même sha.
        monkeypatch.setenv("GIT_COMMITTER_DATE", f"2027-01-01T{heure}+0000")
        assert run(c11, 11, ident) == 0
        r = res(11, ident)
        assert r["incidents"] == [] and r["sha_dev"] == d["sha_dev"] and r["passes"] == 1
        assert git(["merge-base", "story", d["sha_dev"]], clone(c11, 11, ident)) == d["sha_dev"]
        assert git(["rev-parse", "HEAD~1"], clone(c11, 11, ident)) == d["sha_dev"]
        assert not lisible(c11["plans"][11]["stories"]["usine-6-11"]["tete"], clone(c11, 11, ident))
    assert res(11, M11)["head_apres"] != res(11, S11)["head_apres"]
    assert not lisible(res(11, M11)["head_apres"], clone(c11, 11, S11))  # rien de l'autre bras
    m, s = c11["claude"]()[2:]
    textes = [neutre(a["consigne"], (clone(c11, 11, i).as_posix(), "<clone>")) for a, i in ((m, M11), (s, S11))]
    assert textes[0] == textes[1]
    assert CONSTAT in textes[0] and "POINT-OUVERT-7" in textes[0] and f"commit du dev {d['sha_dev']}" in textes[0]
    assert [(option(a, "--model"), option(a, "--effort")) for a in (m, s)] == [("opus", "medium"), ("sonnet", "medium")]


def test_p11_rapport_du_depart_transpose_vers_le_clone_de_la_relecture(c11):
    depart = clone(c11, 11, D1).as_posix()
    autre = (rac(11) / "out").as_posix()
    c11["regler"](dev={"rapport": f"code dans {depart}/a.py ; voir {autre}/P11__D__x/dev ; POINT-OUVERT-7"})
    assert run(c11, 11, D1) == 0 and run(c11, 11, M11) == 0
    texte = c11["claude"]()[-1]["consigne"]
    assert f"code dans {clone(c11, 11, M11).as_posix()}/a.py" in texte
    assert depart not in texte and autre not in texte


def test_p11_relecture_sans_depart_refusee_sans_rien_payer(c11, capsys):
    assert run(c11, 11, M11) == 3 and c11["claude"]() == []
    assert f"REFUSÉ {M11}, rien n'est payé : départ {D1} : départ non fini" in capsys.readouterr().out
    assert not out(11, M11).exists()


def test_p11_depart_en_incident_bloque_ses_relectures(c11, capsys):
    c11["regler"](dev={"commit": False})
    assert run(c11, 11, D1) == 3
    assert res(11, D1)["incidents"] == ["développeur : aucun commit (HEAD égal à la base)"]
    assert [a["role"] for a in c11["claude"]()] == ["dev-story"]
    assert run(c11, 11, S11) == 3
    assert f"départ {D1} : départ en incident, à rejouer" in capsys.readouterr().out
    assert len(c11["claude"]()) == 1


@pytest.mark.parametrize("servi, attendu", [
    ({"modele_servi": "opus"}, "D : réglage servi claude-opus-5-6/medium au lieu de sonnet/medium"),
    ({"effort_servi": "high"}, "D : réglage servi claude-sonnet-5-6/high au lieu de sonnet/medium"),
])
def test_p11_reglage_servi_au_depart(c11, servi, attendu):
    c11["regler"](**servi)
    assert run(c11, 11, D1) == 3
    assert res(11, D1)["incidents"] == [attendu] and len(c11["claude"]()) == 1


def test_p11_depart_rejoue_refuse_apres_une_relecture_payee(c11, capsys):
    assert run(c11, 11, D1) == 0
    ancien = res(11, D1)["sha_dev"]
    bp.rmtree_force(clone(c11, 11, M11))
    assert bc.cree_clone(essai(c11, M11), c11["plans"][11], rac(11), False)[0]  # clone fait, rien de payé
    c11["regler"](dev={"ecrit": "autre.py"})
    assert run(c11, 11, D1, "--rejouer") == 0
    nouveau = res(11, D1)["sha_dev"]
    assert nouveau != ancien
    assert run(c11, 11, M11) == 0 and res(11, M11)["sha_dev"] == nouveau  # le clone périmé a été refait
    assert git(["rev-parse", "HEAD"], clone(c11, 11, M11)) == nouveau
    avant = len(c11["claude"]())
    capsys.readouterr()
    assert run(c11, 11, D1, "--rejouer") == 3 and len(c11["claude"]()) == avant
    assert f"rejeu du départ : relecture(s) déjà payée(s) : {M11}" in capsys.readouterr().out
    assert res(11, D1)["sha_dev"] == nouveau


def test_p11_relecteur_qui_lit_les_sorties_d_un_autre_essai(c11):
    assert run(c11, 11, D1) == 0
    c11["regler"](outils={"reviewer": [["Read", {"file_path": str(out(11, D1) / "dev" / "rapport.md")}]]})
    assert run(c11, 11, M11) == 3
    [incident] = res(11, M11)["incidents"]
    assert incident.startswith("M : accès du relecteur à un banc, un autre essai")


def test_p11_plafond_avant_un_essai_et_entre_deux_appels(c11, monkeypatch, capsys):
    pose(11, "P11/S/frugal-9-4/e3", 32.8)
    assert run(c11, 11, D1) == 3 and c11["claude"]() == []
    assert f"plafond : 36.10 $ avec {D1} (plafond 36 $)" in capsys.readouterr().out
    pose(11, "P11/S/frugal-9-4/e3", 0.0)
    assert run(c11, 11, D1) == 0
    monkeypatch.setattr(bp, "MESURER", c11["tmp"] / "absent" / "mesurer.py")  # rien n'est mesuré : chacun au plafond
    c11["regler"](passes=[{"corrige": "code", "important": 1}])
    deja = p3.engage(rac(11), c11["plans"][11])
    pose(11, "P11/S/frugal-9-4/e3", round(33.0 - deja, 4))
    assert run(c11, 11, M11) == 3
    r = res(11, M11)
    assert "passe 2 d'Opus non lancée (39.00 $" in r["incidents"][0] and r["cout_reserve_usd"] == 3.0
    assert p3.engage(rac(11), c11["plans"][11]) == 36.0
    assert [a["role"] for a in c11["claude"]()].count("reviewer") == 1


def test_p11_pilote_coupe_pendant_un_depart(c11, monkeypatch, capsys):
    vrai = subprocess.run

    def coupe(cmd, *a, **k):
        if "second-avis" in cmd:
            raise KeyboardInterrupt
        return vrai(cmd, *a, **k)

    monkeypatch.setattr(subprocess, "run", coupe)  # frontière externe : le processus du harnais
    with pytest.raises(KeyboardInterrupt):
        run(c11, 11, D1)
    monkeypatch.setattr(subprocess, "run", vrai)
    (out(11, D1) / "resultat.json").write_bytes(b"\0" * 64)  # ce que laisse un poste éteint pendant l'écriture
    (clone(c11, 11, D1) / "reste.py").write_text("x", encoding="utf-8")
    assert run(c11, 11, M11) == 3
    sortie = capsys.readouterr().out
    assert "pilote coupé" in sortie and f"départ {D1} : départ en incident" in sortie
    assert 0.3 < p3.engage(rac(11), c11["plans"][11]) <= 3.3
    assert [a["role"] for a in c11["claude"]()] == ["dev-story"]
    deja = p3.engage(rac(11), c11["plans"][11])
    assert run(c11, 11, D1, "--rejouer") == 0
    d = res(11, D1)
    assert not (clone(c11, 11, D1) / "reste.py").exists() and d["rejeux"] == 1  # clone neuf
    assert p3.engage(rac(11), c11["plans"][11]) == pytest.approx(deja + d["cout_usd"], abs=1e-3)


def test_p11_pilote_coupe_pendant_une_relecture(c11, monkeypatch):
    assert run(c11, 11, D1) == 0
    depart, vrai = p3.engage(rac(11), c11["plans"][11]), subprocess.run

    def coupe(cmd, *a, **k):
        if "reviewer" in cmd:
            (clone(c11, 11, S11) / "reste.py").write_text("x", encoding="utf-8")
            raise KeyboardInterrupt
        return vrai(cmd, *a, **k)

    monkeypatch.setattr(subprocess, "run", coupe)  # frontière externe : le processus du harnais
    with pytest.raises(KeyboardInterrupt):
        run(c11, 11, S11)
    monkeypatch.setattr(subprocess, "run", vrai)
    assert run(c11, 11, D1, "--rejouer") == 3  # la relecture coupée est comptée payée : son départ ne bouge plus
    assert p3.engage(rac(11), c11["plans"][11]) == pytest.approx(depart + 3.0, abs=1e-3)
    assert run(c11, 11, S11, "--rejouer") == 0
    r = res(11, S11)
    assert r["sha_dev"] == res(11, D1)["sha_dev"] and r["rejeux_precedents"] == 3.0
    assert not (clone(c11, 11, S11) / "reste.py").exists()


def test_p11_travail_du_developpeur_non_commite(c11):
    """Incident avant le second avis ; ce que git ignore n'est qu'une note."""
    c11["regler"](dev={"apres": {"oubli.py": "x", ".gitignore": "cache_x/\n__pycache__/\n", "cache_x/f": "x",
                                 "__pycache__/f": "x"}})
    assert run(c11, 11, D1) == 3
    r = res(11, D1)
    [incident] = r["incidents"]
    assert incident == ("D : travail du développeur non commité, les relectures partiraient sans lui : "
                        ".gitignore, oubli.py")
    assert "fichiers ignorés par git, absents des relectures : cache_x/" in r["notes"]
    assert [a["role"] for a in c11["claude"]()] == ["dev-story"]
    assert run(c11, 11, M11) == 3 and len(c11["claude"]()) == 1


def test_faux_claude_refuse_d_ecrire_hors_du_dossier_de_test(c):
    """Lancé dans un dépôt hors de `tmp`, le faux s'arrête avant d'écrire : le dépôt du kit ne reçoit ni fichier ni commit."""
    avant = bp.empreinte(rac(11))
    faux = [sys.executable, str(c["tmp"] / "bin" / "faux_claude.py")]
    if os.name != "nt":
        faux = [str(c["tmp"] / "bin" / "claude")]
    p = subprocess.run([*faux, "--model", "opus"], cwd=bp.KIT, capture_output=True, stdin=subprocess.DEVNULL)
    assert p.returncode == 1 and b"hors du dossier de test" in p.stderr
    assert bp.empreinte(rac(11)) == avant and c["claude"]() == []


def test_p11_masque_une_signature_pas_un_identifiant():
    texte = ("+# Corrigé par Sonnet 5.6\n+# Opus : borne\n+Co-Authored-By: Claude Opus 5.6 <x@example.invalid>\n"
             "+m = 'claude-sonnet-5-5'\n+sonnet_id = opus.x\n")
    assert bc.anonyme_p11(texte, rac(11)) == ("+# [masqué] 5.6\n+# [masqué] : borne\n+[masqué]\n"
                                             "+m = 'claude-sonnet-5-5'\n+sonnet_id = opus.x\n")


def test_p11_sur_batterie_rien_n_est_lance(c11, monkeypatch, capsys):
    monkeypatch.setattr(ra, "sur_secteur", lambda: False)
    assert run(c11, 11, D1) == 3 and c11["claude"]() == []
    assert "PC sur batterie" in capsys.readouterr().out


def fabrique_p11(c) -> None:
    """9 départs et 18 relectures sans modèle : chaque relecture est la copie de son départ, plus un commit."""
    plan = c["plans"][11]
    for e in sorted(plan["essais"], key=lambda x: "source" in x):
        d = rac(11) / "clones" / e["clone"]
        bp.rmtree_force(d)
        if "source" not in e:
            sha, = livrer(c, rac(11), e, d, "base", {"dev.py": f"d = '{e['story']}-{e['essai']}'\n"}, cout_usd=0.9)
        else:
            source = rac(11) / "clones" / essai(c, e["source"])["clone"]
            sha = git(["rev-parse", "HEAD"], source)
            shutil.copytree(source, d)
            commit(d, {"fix.py": "f = 1\n"})
        bp.ecrit_json(out(11, e["id"]) / "resultat.json", {
            "termine": True, "a_rejouer": False, "cout_usd": {"D": 0.9, "M": 1.0, "S": 0.7}[e["bras"]], "sha_dev": sha,
            "head_apres": git(["rev-parse", "HEAD"], d)})


LISTE = {"gravites": {"H01": "high", "M01": "medium", "L01": "low"},
         "titres": {"H01": "titre haut", "M01": "titre | moyen", "L01": "titre bas"},
         "presents": {"D1": ["H01", "M01"], "D2": ["M01", "L01"], "D3": []}}


def ecrit_liste(sid, **k) -> Path:
    p = rac(11) / "lecture" / f"liste-{sid}.json"
    p.write_text(json.dumps({"phase": 11, "story": sid, **LISTE, **k}), encoding="utf-8")
    return p


def departs_des_correctifs(sid) -> dict:
    """{nom du correctif: (bras, nom neutre de son départ)}, lu dans le paquet et la correspondance."""
    noms = dict(re.findall(rf"(?m)^## (C\d\d) : story {sid}, départ (D\d)$", paquet_p11(sid)))
    return {n: (ident.split("/")[1], noms[n]) for n, ident in correspondance(11, sid).items()}


def paquet_p11(sid) -> str:
    return (rac(11) / "lecture" / f"correctifs-aveugles-{sid}.md").read_text(encoding="utf-8")


def test_p11_liste_puis_lecture_en_deux_temps(c11, capsys):
    fabrique_p11(c11)
    assert lance(c11, "lecture", 11) == 3
    assert "liste de défauts non figée : usine-6-11, usine-6-13, frugal-9-4" in capsys.readouterr().out
    assert lance(c11, "liste", 11) == 0
    affiche = capsys.readouterr().out
    assert not any(e["id"] in affiche for e in c11["plans"][11]["essais"])
    for sid in SIDS:
        texte = (rac(11) / "lecture" / f"departs-aveugles-{sid}.md").read_text(encoding="utf-8")
        noms = json.loads((rac(11) / "lecture" / f"correspondance-departs-{sid}.json").read_text(encoding="utf-8"))
        assert sorted(noms) == ["D1", "D2", "D3"]
        assert sorted(noms.values()) == [f"P11/D/{sid}/e{k}" for k in (1, 2, 3)]
        assert texte.count("\n## D") == 3 and "f = 1" not in texte and "P11" not in texte
    assert lance(c11, "liste", 11) == 3 and "existent déjà" in capsys.readouterr().out

    def refuse(message, **k):
        capsys.readouterr()
        assert lance(c11, "figer", 11, ecrit_liste("usine-6-11", **k)) == 3
        assert message in capsys.readouterr().out

    refuse("« titres » : un texte par défaut", titres={"H01": "x"})
    refuse("« presents » : une entrée par nom du paquet attendue (3)", presents={"D1": []})
    refuse("liste sans doublon", presents={**LISTE["presents"], "D3": ["Z99"]})
    refuse("défauts dans aucun départ : L01", presents={**LISTE["presents"], "D2": ["M01"]})
    refuse("high, medium, low attendus", gravites={**LISTE["gravites"], "H01": "grave"})
    for sid in SIDS[:2]:
        assert lance(c11, "figer", 11, ecrit_liste(sid)) == 0
    assert lance(c11, "lecture", 11) == 3 and "liste de défauts non figée : frugal-9-4" in capsys.readouterr().out
    assert lance(c11, "liste", 11, "--rejouer") == 3 and "sont figés" in capsys.readouterr().out
    assert lance(c11, "figer", 11, ecrit_liste("frugal-9-4")) == 0

    (out(11, "P11/S/frugal-9-4/e2") / "resultat.json").rename(rac(11) / "cote.json")
    assert lance(c11, "lecture", 11) == 3 and "P11/S/frugal-9-4/e2 : livré absent" in capsys.readouterr().out
    assert not list((rac(11) / "lecture").glob("correctifs-*"))
    (rac(11) / "cote.json").rename(out(11, "P11/S/frugal-9-4/e2") / "resultat.json")
    assert lance(c11, "lecture", 11) == 0
    affiche = capsys.readouterr().out
    assert not any(e["id"] in affiche for e in c11["plans"][11]["essais"])
    for sid in SIDS:
        texte = paquet_p11(sid)
        assert texte.count("\n## C") == 6 and texte.count("f = 1") == 6 and "d = '" not in texte
        noms = json.loads((rac(11) / "lecture" / f"correspondance-departs-{sid}.json").read_text(encoding="utf-8"))
        inverse = {i: n for n, i in noms.items()}
        for nom, ident in correspondance(11, sid).items():
            assert f"## {nom} : story {sid}, départ {inverse[ident.replace('/M/', '/D/').replace('/S/', '/D/')]}\n" in texte
        grille = (rac(11) / "lecture" / f"grille-{sid}.md").read_text(encoding="utf-8")
        assert "| H01 | high | titre haut | D1 |" in grille and "| M01 | medium | titre \\| moyen | D1, D2 |" in grille


def test_p11_comptes_incoherents(c11, capsys):
    fabrique_p11(c11)
    assert lance(c11, "liste", 11) == 0
    for sid in SIDS:
        assert lance(c11, "figer", 11, ecrit_liste(sid)) == 0
    assert lance(c11, "lecture", 11) == 0
    sid = "usine-6-11"
    noms = departs_des_correctifs(sid)
    vide = {n: [] for n in noms}
    d1, d3 = (next(n for n, (_, d) in noms.items() if d == x) for x in ("D1", "D3"))
    gravites = {**LISTE["gravites"], "A01": "high"}

    aucun = {"D1": [], "D2": [], "D3": []}

    def refuse(message, **k):
        capsys.readouterr()
        base = {"gravites": gravites, "corriges": vide, "regressions": vide, "presents_ajouts": aucun}
        assert lance(c11, "figer", 11, ecrit_comptes(11, sid, 1, **{**base, **k})) == 3
        assert message in capsys.readouterr().out

    refuse("gravité différente de celle de la liste figée : H01", gravites={**gravites, "H01": "medium"})
    refuse(f"« corriges », {d3} : H01 absent de son départ D3", corriges={**vide, d3: ["H01"]})
    refuse(f"« regressions », {d1} : H01 était déjà dans son départ D1", regressions={**vide, d1: ["H01"]})
    refuse("défauts de la liste figée absents : L01, M01", gravites={"H01": "high", "A01": "high"})
    refuse(f"« regressions », {d3} : A01 était déjà dans son départ D3", regressions={**vide, d3: ["A01"]},
           presents_ajouts={**aucun, "D3": ["A01"]})
    sans = ecrit_comptes(11, sid, 1, gravites=gravites, corriges=vide, regressions={**vide, d3: ["A01"]})
    assert lance(c11, "figer", 11, sans) == 3
    assert "« presents_ajouts » : obligatoire, avec les départs où se trouve chaque ajout (A01)" in capsys.readouterr().out
    refuse(f"« corriges », {d3} : A01 absent de son départ D3", corriges={**vide, d3: ["A01"]}, presents_ajouts=aucun)
    refuse("défauts ajoutés attendue", presents_ajouts={**aucun, "D1": ["H01"]})
    refuse("« presents_ajouts » : une entrée par nom du paquet", presents_ajouts={"D1": []})
    capsys.readouterr()
    deux = ecrit_comptes(11, sid, 2, gravites=gravites, corriges=vide, regressions=vide)
    assert lance(c11, "figer", 11, deux) == 3 and "lecteur attendu : 1" in capsys.readouterr().out
    assert lance(c11, "decision", 11) == 3 and "comptes non figés" in capsys.readouterr().out
    # une variante grave corrigée, remplacée par une plus légère : un corrigé et une régression, compte légitime
    assert lance(c11, "figer", 11, ecrit_comptes(11, sid, 1, gravites={**gravites, "A01": "medium"}, presents_ajouts=aucun,
                                                 corriges={**vide, d1: ["H01"]}, regressions={**vide, d1: ["A01"]})) == 0


def test_decision_p11_de_bout_en_bout(c11, capsys):
    fabrique_p11(c11)
    assert lance(c11, "liste", 11) == 0
    for sid in SIDS:
        assert lance(c11, "figer", 11, ecrit_liste(sid)) == 0
    assert lance(c11, "lecture", 11) == 0
    u11, u13, f = SIDS
    for sid in SIDS:
        corriges, regressions = {}, {}
        for nom, (bras, depart) in departs_des_correctifs(sid).items():
            corriges[nom], regressions[nom] = list(LISTE["presents"][depart]), []
            if sid == u11 and bras == "S" and depart == "D1":
                corriges[nom] = ["M01"]  # S laisse le high
            if sid == u13 and bras == "M" and depart == "D3":
                corriges[nom] = ["A01"]  # ajout présent au départ, que S laisse
            if sid == f and bras == "S" and depart == "D3":
                regressions[nom] = ["A01"]
        k = {"gravites": {**LISTE["gravites"], **({"A01": "high"} if sid != u11 else {})},
             "corriges": corriges, "regressions": regressions}
        if sid != u11:
            k["presents_ajouts"] = {"D1": [], "D2": [], "D3": ["A01"] if sid == u13 else []}
        assert lance(c11, "figer", 11, ecrit_comptes(11, sid, 1, **k)) == 0
    assert lance(c11, "lecture", 11, "--rejouer") == 3 and "comptes sont figés" in capsys.readouterr().out
    assert lance(c11, "decision", 11) == 0
    d = bp.lit_json(rac(11) / "decision.json")
    assert d["c"] == {"M": {u11: 3, u13: 4, f: 3}, "S": {u11: 2, u13: 3, f: 2}}
    assert d["high"] == {"M": 0, "S": 3}
    assert d["couts"]["M"][u11] == 3.0 and d["couts"]["S"][u11] == 2.1
    assert d["cas"] == {"S": "écarté"}
    attendu = ("Opus reste, question close (conditions non tenues : C(S) >= C(M) - 2 au total ; "
               "pas plus de défauts high avec S qu'avec M)")
    assert d["conclusions"] == [attendu]
    assert "Opus reste" in capsys.readouterr().out


def test_liste_refusee_hors_phase_11(c, capsys):
    assert lance(c, "liste", 8) == 64 and "phase 11" in capsys.readouterr().out


@pytest.mark.parametrize("s, high, cout, echecs", [
    ((3, 5, 5), 1, 0.8, []),                                               # tout à la limite
    ((4, 4, 4), 1, 0.8, ["C(S) >= C(M) - 2 au total"]),                    # 12 contre 15
    ((2, 6, 6), 1, 0.8, ["C(S) >= C(M) - 2 sur chaque story"]),
    ((3, 5, 5), 2, 0.8, ["pas plus de défauts high avec S qu'avec M"]),
    ((3, 5, 5), 1, 0.801, ["coût de S <= 80 % de M au cumul"]),
])
def test_regle_p11(s, high, cout, echecs):
    stories = ("a", "b", "c")
    c = {"M": dict.fromkeys(stories, 5), "S": dict(zip(stories, s))}
    couts = {"M": dict.fromkeys(stories, 1.0), "S": dict.fromkeys(stories, cout)}
    d = bc.regle_p11(c, {"M": 1, "S": high}, couts)
    assert [n for n, ok in d["conditions"].items() if not ok] == echecs
    assert d["cas"] == {"S": "écarté" if echecs else "retenu"}
    assert d["conclusions"][0].startswith("Opus reste, question close" if echecs else
                                          "Sonnet medium devient le relecteur par défaut, hors stories à risque")
