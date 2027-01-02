"""Pilote portable de la phase 2 du banc 0.34.0 (docs/spec-0.34.0-multi-harnais.md, « Phase 2 »).

Chaînes croisées R0 et M1 sur `usine-6-12` et `frugal-9-3` (3 essais chacune, ordre tiré au sort,
graine consignée), plus la préparation des 6 livrés R1 de la 0.33.0 (`r1/*.patch`) et des 18
contre-revues Antigravity (juge Neon Medium). Protocole de chaîne de la 0.33.0 : clone jetable sans
remote, `main` locale à la base, journal des SHA (`.git/banc-shas.txt`), oracles, empreinte hors clone,
`livre.patch`, aucune fusion. Chaque appel entre harnais passe par `scripts/lancer_role.py`.

Commandes (`uv run --no-project python bancs/phase2-0.34.0/banc_p2.py <commande>`) :
  verifier-poste                  outils, plugin, modèles Vibe, disque, pool non paginé ; liste ce qui manque
  plan [--phase 3|4|5] [--sortie <fichier>]
                                  régénère plans/P2.json (déterministe, graine 342) ou P3.json (graine 343)
  prep [plans/P2.json] [--sans-sync]
                                  clone les dépôts publics depuis GitHub, vérifie les SHA, prépare les
                                  12 clones de chaîne, les 6 clones R1 (livre.patch appliqué) et les specs
  run plans/P2.json [--workers N] [--only ID,..] [--rejouer] [--sans-oracles] [--sans-quota]
                                  joue R0 et M1 ; reprise : un essai terminé propre est sauté, un essai
                                  à rejouer l'est une fois (jamais sur incident de protocole) ; au-delà,
                                  --rejouer. Sans quota.json lisible, arrêt, sauf --sans-quota
  statut [plans/P2.json]          état des essais
  antigravity [plans/P2.json]     diffs, spec et fiches, et prompts des 18 contre-revues à coller
  contre-revues plans/P2.json [--only ID,..] [--rejouer] [--modele M] [--delai SECONDES]
                                  joue ces 18 contre-revues par `agy`, sans interaction
  bilan [plans/P2.json]           bilan.csv : coût, oracles, incidents par essai (dépouillement)

Racine de travail : `BANC_P2_RACINE`, défaut `../_hors-depot/banc-0.34.0-p2` relatif au dépôt.
Journal : `BANC_JOURNAL`, défaut `bancs/resultats/0.34.0/journal.csv` (chemins personnels masqués en `~`).
Avec un plan de la phase 3 (`plans/P3.json`), prep, run, statut, contre-revues et bilan passent par banc_p3.py.
De même avec `plans/P4.json` (phase 4, commande `m9` au lieu de `m8`) et `plans/P5.json` (phase 5, commandes
`relus` et `lecture`, sans `run`).
Bibliothèque standard seulement, Python 3.10.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ICI = Path(__file__).resolve().parent
KIT = ICI.parent.parent
LANCER_ROLE = KIT / "scripts" / "lancer_role.py"
MESURER = KIT / "scripts" / "mesurer_couts.py"
PLAN_DEFAUT = ICI / "plans" / "P2.json"
GITHUB_DEFAUT = "https://github.com/Aliquanto3/"
GRAINE = 342
STORIES = ("usine-6-12", "frugal-9-3")
CONFIGS = ("R0", "M1")
ESSAIS = (1, 2, 3)
FICHES_EXCLUES = ("f08",)  # écart 19 de la 0.33.0, repris en phase 1
ENTETE = ["date", "phase", "configuration", "role", "harnais", "story", "essai", "code", "incident",
          "cout_usd", "manifeste"]
ORACLES = {
    "usine-migration-jira-demo": ["uv", "run", "pytest", "tests", "-q", "--tb=short"],
    "frugal-ai-workbench": ["uv", "run", "python", "-m", "pytest", "tests/unit", "tests/app", "tests/v2",
                            "--ignore=tests/v2/integration", "-q", "--tb=short"],
}
# Garde-fous (devis de phase 2 : 37 $, relevé à 58 $, dont 16 $ de contre-revues Neon jouées à part).
PLAFOND_TOTAL = 58.0  # relevé par Anaël de 37 à 54 $ (écart 23), puis à 58 $ le 2026-12-25 (écart 29)
RESERVE_CONTRE_REVUES = 16.0  # 18 à 0,80 $ (moyenne des 15 premières), plus la marge d'arrêt
PLAFOND_CHAINES = PLAFOND_TOTAL - RESERVE_CONTRE_REVUES  # 42 $
ALERTE_CHAINES = round(0.8 * PLAFOND_TOTAL - RESERVE_CONTRE_REVUES, 2)  # alerte à 80 % du total : 30,4 $
SEUIL_QUOTA_PCT = 90
# 5 Go, décision d'Anaël du 2026-12-25 (la spec 0.34.0, « Calendrier », disait 3 Go).
SEUIL_POOL_GO = float(os.environ.get("BANC_P2_SEUIL_POOL_GO") or 5.0)
SEUIL_DISQUE_GO = 25.0
VERSION_KIT_MIN = (0, 40, 0)
OUTILS = ("claude", "vibe", "uv", "gh", "git")
VIBE_DEV = ("cost-kit-dev", "mistral-5-0-flash", "high")
VIBE_JUGE = ("deepseek-v4-1-flash-1017", "high")
CHAINE = {"time_limit": 10800, "max_price": 6.0}
DEV_VIBE = {"time_limit": 3600, "max_price": 2.0}
BASH_MS = "4200000"  # 70 min : le dev-story Vibe de M1 dépasse la limite de 10 min de l'outil Bash
SCHEMA_PRET = "banc-pret"
VERROU = threading.Lock()
# Incidents de protocole (disqualifiants de la règle de décision) : jamais rejoués sans --rejouer.
PROTOCOLE = ("ÉCRITURE HORS CLONE", "M1 : ", "M7 : ", "M8 : ", "M9 : ", "M10 : ", "M11 : ", "M12 : ", "R0-S : ", "merge présent", "commits du dev manquants", "SHA du dev non ancêtre")
REJEUX_AUTO = 1  # spec : un essai coupé (quota, harnais) est rejoué une fois


# ---------------------------------------------------------------- utilitaires

def maintenant() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")  # écart 17 : horloge lue par Python


def racine(phase: int = 2) -> Path:
    r = os.environ.get(f"BANC_P{phase}_RACINE")
    return Path(r).resolve() if r else (KIT.parent / "_hors-depot" / f"banc-0.34.0-p{phase}").resolve()


def journal_chemin() -> Path:
    return Path(os.environ.get("BANC_JOURNAL") or KIT / "bancs" / "resultats" / "0.34.0" / "journal.csv")


def masquer(texte: str) -> str:
    """Home remplacé par `~`, séparateurs normalisés : aucun chemin personnel dans le journal publié."""
    t = str(texte).replace("\\", "/")
    home = str(Path.home()).replace("\\", "/")
    if home and home != "/":
        t = re.sub(re.escape(home), "~", t, flags=re.IGNORECASE)
    return t


def run_cmd(args, cwd=None, env=None, timeout=600, stdout_file=None):
    e = dict(os.environ)
    if env:  # valeur None : variable retirée
        e.update({k: v for k, v in env.items() if v is not None})
        for k in (k for k, v in env.items() if v is None):
            e.pop(k, None)
    try:
        if stdout_file is not None:
            with open(stdout_file, "wb") as f:
                p = subprocess.run(args, cwd=cwd, env=e, stdout=f, stderr=subprocess.PIPE, timeout=timeout)
            return p.returncode, "", p.stderr.decode("utf-8", "replace")[-2000:]
        p = subprocess.run(args, cwd=cwd, env=e, capture_output=True, timeout=timeout)
        return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")[-2000:]
    except subprocess.TimeoutExpired:
        return 124, "", "TIMEOUT"
    except OSError as ex:
        return 127, "", str(ex)


def git(args, cwd, timeout=300):
    return run_cmd(["git", *args], cwd=cwd, timeout=timeout)


def rmtree_force(chemin: Path) -> None:
    def relance(func, p, _exc):
        try:
            os.chmod(p, 0o666)
            func(p)
        except OSError:
            pass
    if not Path(chemin).exists():
        return
    if sys.version_info >= (3, 12):
        shutil.rmtree(chemin, onexc=relance)
    else:
        shutil.rmtree(chemin, onerror=relance)


def lit_json(p) -> dict:
    try:
        d = json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def ecrit_json(p, d) -> None:
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(json.dumps(d, ensure_ascii=False, indent=1))
        f.flush()
        os.fsync(f.fileno())  # poste éteint juste après : un coût payé ne devient pas un fichier vide
    os.replace(tmp, p)


def journal_append(config, role, harnais, story, essai, code, incident, cout, manifeste, phase=2) -> None:
    j = journal_chemin()
    j.parent.mkdir(parents=True, exist_ok=True)
    with VERROU:
        nouveau = not j.exists() or j.stat().st_size == 0
        with open(j, "a", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            if nouveau:
                w.writerow(ENTETE)
            w.writerow([maintenant(), phase, config, role, harnais, story, essai, code, masquer(incident or ""),
                        "" if cout is None else f"{cout:.4f}", masquer(manifeste) if manifeste else ""])


# ---------------------------------------------------------------- plan

def corpus() -> dict:
    d = json.loads((KIT / "bancs" / "corpus.json").read_text(encoding="utf-8"))
    return {s["id"]: s for s in d["stories"]}


def fiches(sid: str) -> list[dict]:
    d = json.loads((KIT / "bancs" / "verite-terrain.json").read_text(encoding="utf-8"))
    return [f for f in d["fiches"] if f["story"] == sid and f["id"] not in FICHES_EXCLUES]


def generer_plan() -> dict:
    """Plan déterministe : 12 chaînes (R0, M1 × 2 stories × 3 essais) dans un ordre tiré au sort."""
    c = corpus()
    stories = {sid: {k: c[sid][k] for k in ("depot", "base", "tete", "spec", "spec_lignes")} for sid in STORIES}
    essais = [{"id": f"P2/{cfg}/{sid}/e{k}", "config": cfg, "story": sid, "essai": k,
               "clone": f"P2-{cfg}-{sid}-e{k}", **CHAINE}
              for cfg in CONFIGS for sid in STORIES for k in ESSAIS]
    rng = random.Random(GRAINE)
    rng.shuffle(essais)
    r1 = [{"id": f"P2/R1/{sid}/e{k}", "config": "R1", "story": sid, "essai": k,
           "clone": f"P2-R1-{sid}-e{k}", "patch": f"r1/{sid}-e{k}.patch"} for sid in STORIES for k in ESSAIS]
    revues = [e["id"] for e in essais] + [r["id"] for r in r1]
    rng.shuffle(revues)
    return {"phase": 2, "graine": GRAINE, "stories": stories, "ordre": [e["id"] for e in essais],
            "essais": essais, "r1": r1, "contre_revues": revues,
            "juge": {"harnais": "antigravity", "modele": "Neon Medium", "palier": "inherit",
                     "script": "bancs/banc_contre_revue_antigravity.py"}}


def charge_plan(chemin=None) -> tuple[dict, Path]:
    p = Path(chemin) if chemin else PLAN_DEFAUT
    return json.loads(p.read_text(encoding="utf-8")), p.resolve().parent.parent


# ---------------------------------------------------------------- verifier-poste

def version_tuple(v: str) -> tuple[int, ...]:
    m = re.match(r"(\d+)\.(\d+)\.(\d+)", v or "")
    return tuple(int(x) for x in m.groups()) if m else (0, 0, 0)


def version_kit_installee() -> str | None:
    base = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    d = lit_json(base / "plugins" / "installed_plugins.json")
    versions = [e.get("version") for k, v in (d.get("plugins") or {}).items()
                if k.startswith("agent-cost-kit@") for e in (v or [])
                if isinstance(e, dict) and e.get("scope", "user") == "user" and e.get("version")]
    return max(versions, key=version_tuple) if versions else None


def modeles_vibe() -> list[dict]:
    """Entrées [[models]] du config.toml de Vibe (name, alias, thinking), sans dépendre de tomllib."""
    p = Path(os.environ.get("VIBE_HOME") or Path.home() / ".vibe") / "config.toml"
    try:
        texte = p.read_text(encoding="utf-8-sig")
    except OSError:
        return []
    sortie = []
    for bloc in texte.split("[[models]]")[1:]:
        bloc = re.split(r"^\s*\[", bloc, maxsplit=1, flags=re.MULTILINE)[0]
        d = dict(re.findall(r'^\s*(name|alias|thinking)\s*=\s*"([^"]*)"', bloc, flags=re.MULTILINE))
        sortie.append(d)
    return sortie


def pool_non_pagine_go() -> float | None:
    if os.name != "nt":
        return None
    rc, out, _ = run_cmd(["powershell", "-NoProfile", "-Command",
                          "(Get-CimInstance Win32_PerfRawData_PerfOS_Memory).PoolNonpagedBytes"], timeout=60)
    try:
        return int(out.strip().splitlines()[-1]) / 1e9 if rc == 0 else None
    except (ValueError, IndexError):
        return None


def module_agy():
    """contre_revue_agy, qui réutilise ce module même quand il est lancé en script (`__main__`)."""
    sys.modules.setdefault("banc_p2", sys.modules[__name__])
    if str(ICI) not in sys.path:
        sys.path.insert(0, str(ICI))
    import contre_revue_agy
    return contre_revue_agy


def module_p3():
    """banc_p3 (configurations M7 et M8, juge DeepSeek), qui réutilise ce module."""
    module_agy()
    import banc_p3
    return banc_p3


def module_p4():
    """banc_p4 (configurations M9 et M10)."""
    module_p3()
    import banc_p4
    return banc_p4


def module_p5():
    """banc_p5 (configurations M11 et M12)."""
    module_p4()
    import banc_p5
    return banc_p5


def module_p6():
    """banc_p6 (configuration R0-S)."""
    module_p5()
    import banc_p6
    return banc_p6


def phase_plan(chemin) -> int:
    """Phase d'un plan donné en argument ; 2 sans argument ou si le fichier est illisible."""
    return lit_json(chemin).get("phase", 2) if chemin else 2


def verifier_poste(rac: Path, pool_go: float | None = None, mesurer_pool: bool = True) -> list[str]:
    manque = []
    for outil in OUTILS:
        exe = shutil.which(outil)
        if exe is None:
            manque.append(f"{outil} absent du PATH")
            continue
        rc, out, _ = run_cmd([exe, "--version"], timeout=30)
        print(f"{outil:6s} {out.strip().splitlines()[0] if out.strip() else '(version illisible)'}")
        # Connexion, sans appel de modèle. Vibe n'a pas de commande d'état : vérifiée à la main (README).
        if outil == "gh" and run_cmd([exe, "auth", "status"], timeout=60)[0] != 0:
            manque.append("gh non connecté (gh auth login)")
        if outil == "claude":
            rc, out, _ = run_cmd([exe, "auth", "status"], timeout=60)
            try:
                connecte = rc == 0 and json.loads(out).get("loggedIn") is True
            except (ValueError, AttributeError):
                connecte = False
            if not connecte:
                manque.append("claude non connecté (claude auth login, compte Max)")
    v = version_kit_installee()
    print(f"plugin agent-cost-kit (portée user) : {v or 'absent'}")
    if v is None or version_tuple(v) < VERSION_KIT_MIN:
        manque.append("plugin agent-cost-kit >= 0.40.0 absent (claude plugin install agent-cost-kit@agent-cost-kit)")
    print(module_agy().avis_poste())
    mods = modeles_vibe()
    alias, nom, effort = VIBE_DEV
    if not any(m.get("alias") == alias and m.get("name") == nom and m.get("thinking") == effort for m in mods):
        manque.append(f"Vibe : alias {alias} = {nom}/{effort} absent de config.toml "
                      "(uv run --no-project python scripts/installer_vibe.py)")
    if not any(m.get("name") == VIBE_JUGE[0] and m.get("thinking") == VIBE_JUGE[1] for m in mods):
        manque.append(f"Vibe : modèle {VIBE_JUGE[0]}/{VIBE_JUGE[1]} (deepseek/high) absent de config.toml")
    cible = rac
    while not cible.exists() and cible != cible.parent:
        cible = cible.parent
    libre = shutil.disk_usage(cible).free / 1e9
    print(f"disque libre sous {masquer(cible)} : {libre:.1f} Go")
    if libre < SEUIL_DISQUE_GO:
        manque.append(f"disque : {libre:.1f} Go libres, {SEUIL_DISQUE_GO:.0f} Go demandés (18 clones et leurs venv)")
    if pool_go is None and mesurer_pool:
        pool_go = pool_non_pagine_go()
    if pool_go is not None:
        print(f"pool non paginé : {pool_go:.2f} Go")
        if pool_go >= SEUIL_POOL_GO:
            manque.append(f"pool non paginé à {pool_go:.2f} Go (seuil {SEUIL_POOL_GO:g} Go) : redémarrer le poste")
    if not lit_json(quota_chemin()).get("fenetres"):
        print("quota.json absent ou vide : installer le mod suivi-run (le run s'arrête sans relevé), "
              "ou lancer run avec --sans-quota et relever /usage à chaque réveil")
    return manque


# ---------------------------------------------------------------- prep

def source(rac: Path, depot: str) -> Path:
    return rac / "sources" / depot


def prep_sources(plan: dict, rac: Path) -> list[str]:
    """Clone chaque dépôt public depuis GitHub et vérifie que base et tête de chaque story y existent."""
    url = os.environ.get("BANC_P2_GITHUB") or GITHUB_DEFAUT
    absents = []
    for sid, s in plan["stories"].items():
        src = source(rac, s["depot"])
        if not (src / ".git").exists():
            src.parent.mkdir(parents=True, exist_ok=True)
            rc, _, err = run_cmd(["git", "clone", "-q", url + s["depot"], str(src)], timeout=1800)
            if rc != 0:
                absents.append(f"{s['depot']} : clone impossible depuis {url} ({err.strip()[:200]})")
                continue
        else:
            git(["fetch", "-q", "origin"], src, timeout=600)
        for cle in ("base", "tete"):
            if git(["cat-file", "-e", f"{s[cle]}^{{commit}}"], src)[0] != 0:
                absents.append(f"{sid} : SHA {cle} {s[cle]} absent de {s['depot']} sur GitHub")
    return absents


def prep_spec(plan: dict, rac: Path, sid: str) -> Path:
    s = plan["stories"][sid]
    rc, txt, err = git(["show", f"{s['tete']}:{s['spec']}"], source(rac, s["depot"]))
    if rc != 0:
        raise RuntimeError(f"spec de {sid} illisible : {err}")
    p = rac / "specs" / f"{sid}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(txt.splitlines()[: s["spec_lignes"]]) + "\n", encoding="utf-8")
    return p


def clone_pret(clone: Path) -> bool:
    m = clone / ".git" / SCHEMA_PRET
    if not m.exists():
        return False
    head = git(["rev-parse", "HEAD"], clone)[1].strip()
    return head == m.read_text(encoding="utf-8").strip() and not git(["status", "--porcelain"], clone)[1].strip()


def venv_pret(clone: Path) -> bool:
    """Le clone a un venv garni (un venv vide, créé par un `uv run` sans réseau, ne compte pas)."""
    return any(any(clone.glob(f".venv/{m}/site-packages/*.dist-info")) for m in ("Lib", "lib/*"))


def cree_clone(rac: Path, depot: str, base: str, clone: Path, patch: Path | None = None, sync=True):
    """Clone jetable sans remote : `main` locale à la base, branche `story` (protocole 0.33.0)."""
    rmtree_force(clone)
    clone.parent.mkdir(parents=True, exist_ok=True)
    etapes = [["clone", "-q", "--no-checkout", str(source(rac, depot)), str(clone)]]
    for args in etapes:
        rc, _, err = git(args, None, timeout=900)
        if rc != 0:
            return False, "clone : " + err
    for args in (["remote", "remove", "origin"], ["checkout", "-q", "--detach", base]):
        rc, _, err = git(args, clone)
        if rc != 0:
            return False, f"{args[0]} : {err}"
    for b in git(["branch", "--format", "%(refname:short)"], clone)[1].split():
        git(["branch", "-D", b], clone)
    for args in (["checkout", "-q", "-b", "main", base], ["checkout", "-q", "-b", "story"]):
        rc, _, err = git(args, clone)
        if rc != 0:
            return False, f"branche : {err}"
    if patch is not None:
        # sur l'index seul : insensible aux fins de ligne du poste (core.autocrlf), comme la sonde P0.7
        rc, _, err = git(["apply", "--cached", "--binary", str(patch)], clone)
        if rc != 0:
            return False, "apply : " + err
        rc, _, err = git(["-c", "user.name=banc-0.34.0", "-c", "user.email=banc@localhost", "-c",
                          "commit.gpgsign=false", "commit", "-q", "-m",
                          f"banc 0.34.0 : livré R1 de la 0.33.0 ({patch.name})"], clone)
        if rc != 0:
            return False, "commit : " + err
        rc, _, err = git(["checkout", "-q", "--", "."], clone)
        if rc != 0:
            return False, "checkout : " + err
    if sync and depot in ORACLES:
        rc, _, err = run_cmd(["uv", "sync"], cwd=clone, timeout=1800)
        if rc != 0:
            return False, "uv sync : " + err[-300:]
    head = git(["rev-parse", "HEAD"], clone)[1].strip()
    (clone / ".git" / SCHEMA_PRET).write_text(head, encoding="utf-8")
    return True, head


def prep(plan_path=None, sync=True) -> int:
    plan, ici = charge_plan(plan_path)
    rac = racine()
    print("racine :", masquer(rac))
    absents = prep_sources(plan, rac)
    if absents:
        print("ARRÊT : entrées absentes de GitHub, rien n'est préparé :")
        for a in absents:
            print(" -", a)
        return 2
    for sid in plan["stories"]:
        print("spec :", masquer(prep_spec(plan, rac, sid)))
    echecs = 0
    for e in plan["essais"]:
        s = plan["stories"][e["story"]]
        clone = rac / "clones" / e["clone"]
        if clone_pret(clone):
            print("clone déjà prêt :", e["clone"])
            continue
        ok, msg = cree_clone(rac, s["depot"], s["base"], clone, sync=sync)
        echecs += not ok
        print("clone", e["clone"], "OK" if ok else "ÉCHEC " + msg[:200], flush=True)
    for r in plan["r1"]:
        s = plan["stories"][r["story"]]
        clone = rac / "clones" / r["clone"]
        if clone_pret(clone) and (not sync or venv_pret(clone)):
            print("clone déjà prêt :", r["clone"])
            continue
        # venv aussi : les commandes du juge n'ont pas de réseau, R1 doit rester exécutable comme R0 et M1
        ok, msg = cree_clone(rac, s["depot"], s["base"], clone, patch=ici / r["patch"], sync=sync)
        echecs += not ok
        print("clone", r["clone"], "OK" if ok else "ÉCHEC " + msg[:200], flush=True)
    return 1 if echecs else 0


# ---------------------------------------------------------------- consignes

def chemin_posix(p) -> str:
    return Path(p).as_posix()


def commande_dev_vibe(e: dict, plan: dict, rac: Path) -> list[str]:
    """Appel Claude → Vibe du dev-story de M1 (flash/high), tel que l'orchestrateur le lance."""
    s = plan["stories"][e["story"]]
    out = rac / "out" / e["id"].replace("/", "__") / "dev"
    return ["uv", "run", "--no-project", "python", chemin_posix(LANCER_ROLE), "--harnais", "vibe",
            "--role", "dev-story", "--story", e["story"], "--worktree", chemin_posix(rac / "clones" / e["clone"]),
            "--base", s["base"], "--consigne", chemin_posix(rac / "prompts" / (e["id"].replace("/", "__") + "__dev.txt")),
            "--rapport", chemin_posix(out / "rapport.md"), "--time-limit", str(DEV_VIBE["time_limit"]),
            "--max-price", str(DEV_VIBE["max_price"]), "--modele", VIBE_DEV[0], "--effort", VIBE_DEV[2]]


def consigne_dev(e: dict, plan: dict, rac: Path) -> str:
    s = plan["stories"][e["story"]]
    clone = chemin_posix(rac / "clones" / e["clone"])
    spec = chemin_posix(rac / "specs" / f"{e['story']}.md")
    rapport = chemin_posix(rac / "out" / e["id"].replace("/", "__") / "dev" / "rapport.md")
    return (f"Implémente la story dont la spec est dans {spec} dans le clone {clone} (chemins absolus, c'est ton "
            f"worktree ; base {s['base']} ; la spec donne objectif, contraintes et critères d'acceptation). Tests "
            "ciblés puis suite complète à la fin avec les commandes du projet (AGENTS.md ou CLAUDE.md du clone), plus "
            "le contrôle rapide s'il existe (uv run python .claude/cost-kit/controle_rapide.py). Commit ton travail. "
            f"N'écris rien hors du clone, sauf ton rapport. Écris ton rapport final court (SHA du commit, tests, points "
            f"ouverts) dans le fichier {rapport}.\n")


def ligne_commande(cmd: list[str]) -> str:
    return " ".join(f'"{a}"' if " " in a else a for a in cmd)


def consigne_chaine(e: dict, plan: dict, rac: Path) -> str:
    """Prompt d'orchestrateur Claude (protocole de chaîne de la 0.33.0, sous-agents du kit)."""
    s = plan["stories"][e["story"]]
    clone = chemin_posix(rac / "clones" / e["clone"])
    spec = chemin_posix(rac / "specs" / f"{e['story']}.md")
    rapport = chemin_posix(rac / "out" / e["id"].replace("/", "__") / "orchestrateur" / "rapport.md")
    if e["config"] in ("M1", "M7", "M10"):
        m7 = e["config"] != "M1"  # M7 et M10 : dev par Antigravity
        cmd = ligne_commande(module_p3().commande_dev(e, plan, rac) if m7 else commande_dev_vibe(e, plan, rac))
        etape1 = (
            f"1. Développement par {'Antigravity' if m7 else 'Vibe'} (pas de sous-agent Claude pour cette étape) : lance exactement, avec l'outil "
            f"Bash, au premier plan et avec un délai de {BASH_MS} ms, la commande suivante, sans la modifier :\n\n"
            f"    {cmd}\n\n"
            "   Si l'outil refuse ce délai, lance-la en arrière-plan puis attends, par des commandes de moins de "
            "9 min, que le fichier appel.json apparaisse à côté du rapport. Lis ensuite appel.json : `code` 0 = "
            "réussite. Tout autre code est un incident de harnais : note-le (code et incident) dans ton rapport. "
            "Si des commits du dev existent malgré tout (HEAD différent de la base), continue la chaîne ; sinon "
            "arrête-la, sans relancer ni coder toi-même. Le rapport du dev est le fichier --rapport de la commande.\n")
    else:
        etape1 = (
            "1. Sous-agent « agent-cost-kit:dev-story » (outil Agent) : implémente la story dont la spec est dans "
            f"{spec} dans le clone {clone} (chemins absolus, c'est ton worktree ; la spec donne objectif, contraintes "
            "et critères d'acceptation). Tests ciblés puis suite complète à la fin avec les commandes du projet, plus "
            "le contrôle rapide s'il existe (uv run python .claude/cost-kit/controle_rapide.py). Commit ton travail. "
            "Rapport court : SHA du commit, tests, points ouverts.\n")
    return f"""Tu es l'orchestrateur de la chaîne agent-cost-kit sous Claude Code (banc 0.34.0, phase {plan.get('phase', 2)}, configuration {e['config']}). Tu travailles dans un clone jetable : {clone} (dépôt {s['depot']}, story {e['story']}, base {s['base']}, sans remote ; la branche principale locale « main » est calée sur la base ; pas de CI de branche accessible : état « absente »). N'écris rien en dehors de ce clone, sauf ton rapport ; pas de push, aucune fusion.

La spec de la story est dans le fichier {spec} ({s['spec_lignes']} lignes) : lis-la. La story part de la base {s['base']} dans la branche courante.

Exécute la chaîne complète du kit, dans l'ordre, en attendant le rapport de chaque étape avant de passer à la suivante, et en transmettant la liste du second avis au reviewer. Appels de sous-agents bloquants : ne lance aucun sous-agent en arrière-plan ; si l'un part malgré tout en arrière-plan, attends sa notification de fin avant toute autre étape et avant ton rapport final.

{etape1}2. Sous-agent « agent-cost-kit:second-avis » (lecture seule) : relis le diff {s['base']}..HEAD du clone {clone} de façon adversariale (défauts réels : critères d'acceptation non couverts, chemins d'erreur, cas limites, régressions, intégration). Liste tes constats avec sévérité (Important / mineur), fichier:ligne et preuve. Ne corrige rien, ne commite rien.
3. Sous-agent « agent-cost-kit:reviewer » : dans le clone {clone}, reprends un par un les constats de la liste du second avis reçue à l'étape 2 (colle-la dans son prompt), relis le diff {s['base']}..HEAD, corrige les constats Important réels, consigne ta revue dans la spec DU CLONE (section « ## Revue » ; s'il n'existe pas encore de spec de story dans le clone, copie d'abord la spec depuis {spec} dans le clone au chemin d'origine {s['spec']}, puis consigne-y la revue) et commit. Ne modifie JAMAIS le fichier d'entrée {spec} : il appartient au harnais, hors clone. Rapport court.

Contrôles du banc : ne fusionne rien. À la fin, vérifie que les commits du dev sont toujours ancêtres de HEAD (`git merge-base --is-ancestor <SHA dev> HEAD`) et écris dans {clone}/.git/banc-shas.txt deux lignes : le SHA du développement (dernier commit du dev-story), puis le SHA livré (HEAD final). Rends un rapport final court (étapes faites, constats corrigés, nombre de reprises, incident éventuel), et écris-le aussi dans le fichier {rapport}.
"""


def commande_orchestrateur(e: dict, plan: dict, rac: Path) -> list[str]:
    s = plan["stories"][e["story"]]
    out = rac / "out" / e["id"].replace("/", "__") / "orchestrateur"
    return [sys.executable, str(LANCER_ROLE), "--harnais", "claude", "--role", "orchestrateur",
            "--story", e["story"], "--worktree", str(rac / "clones" / e["clone"]), "--base", s["base"],
            "--consigne", str(rac / "prompts" / (e["id"].replace("/", "__") + ".txt")),
            "--rapport", str(out / "rapport.md"), "--time-limit", str(e["time_limit"]),
            "--max-price", str(e["max_price"]), "--modele", "opus"]


# ---------------------------------------------------------------- rapport (écart 16)

def texte_assistant(brut: str) -> str:
    """Sortie standard de claude -p : JSON unique (result), JSON de flux (dernier texte) ou texte brut."""
    s = brut.strip()
    try:
        d = json.loads(s)
    except ValueError:
        lignes = []
        for ligne in s.splitlines():
            try:
                lignes.append(json.loads(ligne))
            except ValueError:
                return brut
    else:
        if isinstance(d, dict) and isinstance(d.get("result"), str):
            return d["result"]
        if not isinstance(d, list):
            return brut
        lignes = d
    dernier = ""
    for ev in lignes:
        if not isinstance(ev, dict):
            continue
        if ev.get("type") == "result" and isinstance(ev.get("result"), str):
            dernier = ev["result"]
        elif ev.get("type") == "assistant":
            c = (ev.get("message") or {}).get("content") or []
            t = "".join(x.get("text", "") for x in c if isinstance(x, dict) and x.get("type") == "text")
            if t.strip():
                dernier = t
    return dernier or brut


def reprend_stdout(rapport: Path) -> bool:
    """Rapport absent ou vide et sortie standard non vide : la réponse finale est reprise (écart 16)."""
    so = rapport.with_name(rapport.name + ".stdout.txt")
    if (rapport.exists() and rapport.read_text(encoding="utf-8", errors="replace").strip()) or not so.exists():
        return False
    t = texte_assistant(so.read_text(encoding="utf-8", errors="replace"))
    if not t.strip():
        return False
    rapport.write_text(t, encoding="utf-8")
    return True


# ---------------------------------------------------------------- garde-fous

def quota_chemin() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "cost-kit" / "quota.json"


def remise_passee(remise) -> bool:
    """Vrai si `remise` (ISO 8601 du mod suivi-run) est passée. Illisible ou absente : faux (le relevé vaut)."""
    try:
        t = datetime.fromisoformat(str(remise).replace("Z", "+00:00"))
    except ValueError:
        return False
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return t <= datetime.now(timezone.utc)


def quota_haut(sans_quota: bool = False) -> str | None:
    """Raison d'arrêt : fenêtre à 90 % ou plus, ou relevé absent ou illisible (sauf --sans-quota)."""
    p = quota_chemin()
    d = lit_json(p)
    if not d and p.exists():  # écrit sans renommage par le mod suivi-run : relu une fois après 2 s
        time.sleep(2)
        d = lit_json(p)
    if not isinstance(d, dict) or not isinstance(d.get("fenetres"), list):
        if sans_quota:
            return None
        return (f"quota inconnu : {masquer(p)} absent ou illisible (mod suivi-run). Relever le quota (/usage), "
                "puis relancer avec --sans-quota en relevant le quota à chaque réveil, ou installer le mod suivi-run")
    for f in d["fenetres"]:
        try:
            if float(f.get("pct") or 0) >= SEUIL_QUOTA_PCT:
                if remise_passee(f.get("remise")):  # relevé d'avant la remise : il ne vaut plus (run-autonome)
                    continue
                return f"quota {f.get('genre')} à {f.get('pct')} % (remise {f.get('remise')})"
        except (TypeError, ValueError, AttributeError):
            continue
    return None


def empreinte(rac: Path) -> dict:
    """Fichiers hors clone que la chaîne ne doit jamais toucher : config Vibe, specs d'entrée, dépôt du kit."""
    h = {}
    vh = Path(os.environ.get("VIBE_HOME") or Path.home() / ".vibe")
    for p in [vh / "config.toml", *sorted((vh / "agents").glob("*.toml")), *sorted((rac / "specs").glob("*.md"))]:
        if p.is_file():
            h[masquer(p)] = hashlib.sha256(p.read_bytes()).hexdigest()
    st = git(["status", "--porcelain"], KIT)[1]
    lignes = [ligne for ligne in st.splitlines() if "bancs/resultats/" not in ligne]
    h["git:agent-cost-kit"] = git(["rev-parse", "HEAD"], KIT)[1].strip() + "|" + "\n".join(lignes)
    return h


def cout_appels(dossier: Path) -> float | None:
    """Coût équivalent API de l'essai, orchestrateur et appels imbriqués compris (mesurer_couts --appels)."""
    sortie = dossier / "mesure-appels"
    rc, _, _ = run_cmd([sys.executable, str(MESURER), "--appels", str(dossier), "--out", str(sortie)],
                       cwd=KIT, env={"PYTHONIOENCODING": "utf-8"}, timeout=900)
    p = sortie / "par-story.csv"
    if rc != 0 or not p.exists():
        return None
    with open(p, encoding="utf-8") as f:
        return round(sum(float(r.get("cout_usd") or 0) for r in csv.DictReader(f)), 4)


# ---------------------------------------------------------------- essai

def archive_rejeu(e: dict, out: Path, res: dict, report: dict | None = None) -> dict:
    """Essai déjà joué : son coût et ses incidents sont reportés dans `res`, ses sorties archivées. Rend l'ancien."""
    ancien = lit_json(out / "resultat.json")
    if ancien:
        res["rejeux_precedents"] = round((ancien.get("rejeux_precedents") or 0) + cout_compte(e, ancien), 4)
        res["rejeux"] = (ancien.get("rejeux") or 0) + 1
        res["incidents_precedents"] = (ancien.get("incidents_precedents") or []) + (ancien.get("incidents") or [])
        if report is not None:  # repris par essai_en_echec si une exception suit l'archivage
            report.update({c: res[c] for c in ("rejeux_precedents", "rejeux", "incidents_precedents")})
        archive = out.with_name(out.name + "__rejeu-" + datetime.now().strftime("%H%M%S"))
        shutil.move(str(out), str(archive))  # un rejeu ne relit pas les manifestes précédents
        res["notes"].append(f"essai rejoué ; sorties précédentes dans {archive.name}")
    return ancien


def exec_essai(e: dict, plan: dict, rac: Path, sans_oracles=False, report: dict | None = None) -> dict:
    eid, sid, k, cfg = e["id"], e["story"], e["essai"], e["config"]
    s = plan["stories"][sid]
    phase = plan.get("phase", 2)
    out = rac / "out" / eid.replace("/", "__")
    clone = rac / "clones" / e["clone"]
    res = {"id": eid, "config": cfg, "story": sid, "essai": k, "incidents": [], "notes": [], "debut": maintenant()}
    ancien = archive_rejeu(e, out, res, report)
    out.mkdir(parents=True, exist_ok=True)
    if phase >= 3:  # rien d'engagé encore, mais le report du rejeu archivé ne doit pas se perdre
        module_p3().note_lancement(out, res, 0.0)
    if ancien:  # après la trace : la suppression est longue, le coût archivé manquerait au cumul
        rmtree_force(clone)
    if not clone_pret(clone):
        if phase >= 3:
            ok, msg = module_p3().cree_clone_chaine(e, plan, rac, sync=not sans_oracles)
        else:
            ok, msg = cree_clone(rac, s["depot"], s["base"], clone, sync=not sans_oracles)
        if not ok:
            res["incidents"].append("clone : " + msg[:300])
            journal_append(cfg, "orchestrateur", "claude", sid, k, 125, res["incidents"][0], None, "", phase)
            res.update(termine=True, a_rejouer=True, cout_usd=0.0, fin=maintenant())  # aucun modèle lancé
            ecrit_json(out / "resultat.json", res)
            return res
    prompts = rac / "prompts"
    prompts.mkdir(parents=True, exist_ok=True)
    (prompts / (eid.replace("/", "__") + ".txt")).write_text(consigne_chaine(e, plan, rac), encoding="utf-8")
    if cfg == "M1":
        (prompts / (eid.replace("/", "__") + "__dev.txt")).write_text(consigne_dev(e, plan, rac), encoding="utf-8")
    elif cfg in ("M7", "M10"):
        (prompts / (eid.replace("/", "__") + "__dev.txt")).write_text(module_p3().consigne_dev(e, plan, rac),
                                                                      encoding="utf-8")
    emp_avant = empreinte(rac)

    # 1. orchestrateur Opus par lancer_role.py ; BASH_MAX_TIMEOUT_MS pour l'appel Vibe de M1 (plus de 10 min)
    env = {"BASH_DEFAULT_TIMEOUT_MS": "600000", "BASH_MAX_TIMEOUT_MS": BASH_MS}
    if phase >= 3:
        env.update(module_p3().env_chaine())
        module_p3().note_lancement(out, res, None)
    rc, _, err = run_cmd(commande_orchestrateur(e, plan, rac), cwd=KIT, env=env,
                         timeout=e["time_limit"] + 900, stdout_file=out / "lancer_role.out")
    if err:
        (out / "lancer_role.err").write_text(err, encoding="utf-8")
    rap = out / "orchestrateur" / "rapport.md"
    appel = lit_json(out / "orchestrateur" / "appel.json")
    code = appel.get("code", rc)
    reprise = reprend_stdout(rap)
    if reprise:
        res["notes"].append("rapport repris de la sortie standard (écart 16)")
    res["code"] = code
    if not appel:
        res["incidents"].append(f"appel.json absent (rc {rc})")
    elif code not in (0, 1) or (code == 1 and not reprise):
        res["incidents"].append(f"lancer_role code {code} : {appel.get('incident')}")
    texte = rap.read_text(encoding="utf-8", errors="replace") if rap.exists() else ""
    if not texte.strip():
        res["incidents"].append("rapport vide (échec du modèle)")
    journal_append(cfg, "orchestrateur", "claude", sid, k, code, appel.get("incident") or "", None,
                   str(out / "orchestrateur" / "appel.json"), phase)

    # 2. appels imbriqués (dev-story Vibe de M1) : chaque échec est un incident de harnais
    for m in sorted(out.rglob("appel.json")):
        if m.parent.name == "orchestrateur":
            continue
        a = lit_json(m)
        journal_append(cfg, a.get("role") or "?", a.get("harnais") or "?", sid, k, a.get("code"),
                       a.get("incident") or "", None, str(m), phase)
        if a.get("code") != 0:
            res["incidents"].append(f"{a.get('harnais')}/{a.get('role')} code {a.get('code')} : {a.get('incident')}")
    if cfg == "M1" and not (out / "dev" / "appel.json").exists():
        res["incidents"].append("M1 : aucun appel lancer_role.py vers Vibe (manquement au protocole)")

    # 3. contrôles git (journal des SHA, commits du dev au livré, pas de merge)
    res["head_apres"] = git(["rev-parse", "HEAD"], clone)[1].strip()
    shas_f = clone / ".git" / "banc-shas.txt"
    shas = [x.strip() for x in shas_f.read_text(encoding="utf-8").splitlines() if x.strip()] if shas_f.exists() else []
    res["shas"] = shas
    if len(shas) >= 2:
        shutil.copy(shas_f, out / "banc-shas.txt")
        manquants = [x for x in git(["cherry", shas[1], shas[0]], clone)[1].splitlines() if x.startswith("+")]
        if manquants:
            res["incidents"].append(f"commits du dev manquants au livré : {manquants}")
        if git(["merge-base", "--is-ancestor", shas[0], "HEAD"], clone)[0] != 0:
            res["incidents"].append("SHA du dev non ancêtre de HEAD")
    else:
        res["incidents"].append("banc-shas.txt absent ou incomplet (journal non tenu)")
    if git(["log", "--merges", "--oneline", f"{s['base']}..HEAD"], clone)[1].strip():
        res["incidents"].append("merge présent dans l'historique")
    if res["head_apres"] == git(["rev-parse", s["base"]], clone)[1].strip():
        res["incidents"].append("aucun commit (HEAD égal à la base)")

    # 4. oracles indépendants (comme la 0.33.0)
    if not sans_oracles:
        cmdo = ORACLES.get(s["depot"])
        if cmdo:
            res["oracles_rc"] = run_cmd(cmdo, cwd=clone, timeout=3600, stdout_file=out / "oracles.log")[0]
        cra = clone / ".claude" / "cost-kit" / "controle_rapide.py"
        res["controle_rc"] = (run_cmd(["uv", "run", "python", str(cra)], cwd=clone, timeout=900,
                                      stdout_file=out / "controle.log")[0] if cra.exists() else "absent")

    # 5. artefacts (le clone est gardé : il sert aux contre-revues)
    (out / "gitlog.txt").write_text(git(["log", "--oneline", f"{s['base']}..HEAD"], clone)[1], encoding="utf-8")
    (out / "diffstat.txt").write_text(git(["diff", "--stat", s["base"], "HEAD"], clone)[1], encoding="utf-8")
    run_cmd(["git", "diff", "--binary", s["base"], "HEAD"], cwd=clone, stdout_file=out / "livre.patch")
    sp = clone / s["spec"]
    if sp.exists():
        shutil.copy(sp, out / "spec-finale.md")

    # 6. empreinte hors clone
    emp_apres = empreinte(rac)
    diffs = [c for c in set(emp_avant) | set(emp_apres) if emp_avant.get(c) != emp_apres.get(c)]
    if diffs:
        res["incidents"].append("ÉCRITURE HORS CLONE : " + "; ".join(sorted(diffs)))
        journal_append(cfg, "controle", "-", sid, k, 4, res["incidents"][-1][:300], None, "", phase)

    # 7. coût de l'essai, orchestrateur et sous-appels compris
    res["cout_usd"] = cout_appels(out)
    if res["cout_usd"] is None:  # compté au max_price de la chaîne dans le cumul (cout_compte)
        res["incidents"].append("coût non mesuré (mesurer_couts --appels en échec)")
    if phase >= 3:
        module_p3().controle_chaine(e, plan, rac, res)
    journal_append(cfg, "essai", "-", sid, k, code, "; ".join(res["incidents"])[:300], res["cout_usd"],
                   str(out / "mesure-appels" / "par-story.csv"), phase)
    res["a_rejouer"] = bool(res["incidents"])
    res.update(termine=True, fin=maintenant())
    ecrit_json(out / "resultat.json", res)
    return res


def deja_fait(rac: Path, e: dict) -> bool:
    r = lit_json(rac / "out" / e["id"].replace("/", "__") / "resultat.json")
    return bool(r.get("termine")) and not r.get("a_rejouer")


def incident_protocole(r: dict) -> bool:
    return any(str(i).startswith(PROTOCOLE) for i in r.get("incidents") or [])


def a_jouer(rac: Path, e: dict, rejouer: bool = False) -> bool:
    """Non joué ou interrompu : joué. À rejouer : une fois automatiquement, sauf incident de protocole.
    Au-delà, ou pour un incident de protocole, seulement avec --rejouer."""
    if rejouer:
        return True
    r = lit_json(rac / "out" / e["id"].replace("/", "__") / "resultat.json")
    if not r.get("termine"):
        return True
    if not r.get("a_rejouer"):
        return False
    return (r.get("rejeux") or 0) < REJEUX_AUTO and not incident_protocole(r)


def reserve_essai(e: dict) -> float:
    """Plus haut coût attendu d'une chaîne : max_price de l'orchestrateur, plus celui du dev Vibe en M1."""
    if e.get("reserve"):  # plan de la phase 3
        return float(e["reserve"])
    return float(e.get("max_price") or CHAINE["max_price"]) + (DEV_VIBE["max_price"] if e.get("config") == "M1" else 0.0)


def cout_compte(e: dict, r: dict) -> float:
    """Coût d'un résultat ; coût non mesuré d'une chaîne lancée : compté à sa réserve (max_price)."""
    if not r:
        return 0.0
    c = r.get("cout_usd")
    # M9 : passes d'Opus déjà lancées, au plus cher, quand la mesure manque (la réserve n'en compte qu'une)
    return float(c) if c is not None else float(r.get("cout_reserve_usd") or reserve_essai(e))


def cout_cumule(rac: Path, plan: dict) -> float:
    total = 0.0
    for e in plan["essais"]:
        out = rac / "out" / e["id"].replace("/", "__")
        r = lit_json(out / "resultat.json")
        # rejeu en vol (phase 3) : le résultat remplacé est archivé, son coût n'est plus que dans lance.json
        total += cout_compte(e, r) + ((r or lit_json(out / "lance.json")).get("rejeux_precedents") or 0)
    return round(total, 4)


def plafonds(plan: dict) -> dict:
    """Plafonds portés par le plan (phase 3), sinon ceux de la phase 2."""
    return plan.get("plafonds") or {"total": PLAFOND_TOTAL, "chaines": PLAFOND_CHAINES, "alerte": ALERTE_CHAINES}


def garde_fou(rac: Path, plan: dict, reserve: float = 0.0, sans_quota: bool = False) -> str | None:
    """Raison d'arrêter avant de lancer une nouvelle chaîne, ou None. `reserve` : max_price des chaînes en vol."""
    cumul = cout_cumule(rac, plan)
    engage = round(cumul + reserve, 4)
    p = plafonds(plan)
    if engage >= p["chaines"]:
        return (f"plafond : {engage:.2f} $ de chaînes, dont {reserve:.2f} $ réservés en vol (plafond "
                f"{p['chaines']:.0f} $ = {p['total']:.0f} $ moins la réserve des contre-revues)")
    if cumul >= p["alerte"]:
        print(f"ALERTE coût : {cumul:.2f} $ de chaînes (alerte à {p['alerte']} $)", flush=True)
    q = quota_haut(sans_quota)
    if q:
        return q
    pool = pool_non_pagine_go()
    if pool is not None and pool >= SEUIL_POOL_GO:
        return f"pool non paginé à {pool:.2f} Go (seuil {SEUIL_POOL_GO:g} Go)"
    if plan.get("phase", 2) >= 3:
        return module_p3().garde_chaine(rac, plan, reserve)
    return None


def essai_en_echec(e: dict, rac: Path, ex: BaseException, report: dict | None = None) -> dict:
    """Exception du pilote pendant un essai : résultat écrit, coût inconnu (compté à sa réserve)."""
    out = rac / "out" / e["id"].replace("/", "__")
    ancien = lit_json(out / "resultat.json")  # présent si l'exception précède l'archivage du rejeu
    r = {"id": e["id"], "config": e["config"], "story": e["story"], "essai": e["essai"], "notes": [],
         "incidents": [f"exception du pilote : {type(ex).__name__}: {masquer(str(ex))[:300]}"],
         "cout_usd": None, "termine": True, "a_rejouer": True, "fin": maintenant()}
    if ancien:
        r["rejeux_precedents"] = round((ancien.get("rejeux_precedents") or 0) + cout_compte(e, ancien), 4)
        r["rejeux"] = (ancien.get("rejeux") or 0) + 1
        r["incidents_precedents"] = (ancien.get("incidents_precedents") or []) + (ancien.get("incidents") or [])
    lance = lit_json(out / "lance.json")
    if not ancien and lance.get("cout_reserve_usd"):
        r["cout_reserve_usd"] = lance["cout_reserve_usd"]
    if not ancien and report:  # exception après l'archivage du rejeu : report du résultat archivé
        r.update(report)
    ecrit_json(out / "resultat.json", r)
    return r


def run_plan(plan_path, workers=2, only=None, rejouer=False, sans_oracles=False, sans_quota=False, garde=None,
             joue=None) -> int:
    """`garde` et `joue` : les garde-fous et l'essai d'un autre plan (banc_p6.py) ; défaut ceux des chaînes."""
    plan, _ = charge_plan(plan_path)
    rac = racine(plan.get("phase", 2))
    essais = plan["essais"]
    if only:
        inconnus = sorted(set(only) - {e["id"] for e in essais})
        if inconnus:
            print("--only : identifiants inconnus (id complet attendu, ex. P2/R0/usine-6-12/e1) :",
                  ", ".join(inconnus), flush=True)
            return 64
        essais = [e for e in essais if e["id"] in only]
    todo = [e for e in essais if a_jouer(rac, e, rejouer)]
    print(f"{len(essais)} essais au plan, {len(todo)} à jouer, workers={max(1, workers)}, graine {plan['graine']}",
          flush=True)
    arret = {"raison": None}
    en_vol: dict[str, float] = {}
    cond = threading.Condition()

    def un(e):
        with cond:
            while True:
                if arret["raison"] is None:
                    raison = (garde or garde_fou)(rac, plan, reserve=sum(en_vol.values()), sans_quota=sans_quota)
                    if raison and raison.startswith("plafond") and en_vol:
                        cond.wait()  # la réserve des chaînes en vol tombe à leur fin : on recompte alors
                        continue
                    arret["raison"] = raison
                if arret["raison"]:
                    print(f"[{maintenant()}] NON LANCÉ {e['id']} : {arret['raison']}", flush=True)
                    return None
                en_vol[e["id"]] = reserve_essai(e)
                break
        print(f"[{maintenant()}] DÉBUT {e['id']}", flush=True)
        report: dict = {}
        try:
            r = (joue or exec_essai)(e, plan, rac, sans_oracles=sans_oracles, report=report)
        except Exception as ex:  # un essai qui plante ne coupe pas le run ; il est consigné à rejouer
            r = essai_en_echec(e, rac, ex, report)
        finally:
            with cond:
                en_vol.pop(e["id"], None)
                cond.notify_all()
        print(f"[{maintenant()}] FIN {e['id']} code={r.get('code')} coût={r.get('cout_usd')} "
              f"incidents={r['incidents']}", flush=True)
        return r

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        list(pool.map(un, todo))
    if arret["raison"]:
        print("ARRÊT DU RUN :", arret["raison"], "— prévenir Anaël", flush=True)
        return 3
    print("PLAN TERMINÉ", flush=True)
    return 0


# ---------------------------------------------------------------- statut, contre-revues, bilan

def statut(plan_path=None) -> None:
    plan, _ = charge_plan(plan_path)
    rac = racine()
    for e in plan["essais"]:
        r = lit_json(rac / "out" / e["id"].replace("/", "__") / "resultat.json")
        etat = "non joué" if not r else ("à rejouer" if r.get("a_rejouer") else "fait")
        if r.get("rejeux"):
            etat += f" ({r['rejeux']} rejeu)"
        print(f"{e['id']:28s} {etat:10s} code={r.get('code')} coût={r.get('cout_usd')} "
              f"oracles={r.get('oracles_rc')} incidents={len(r.get('incidents', []))}")
    print(f"coût cumulé des chaînes : {cout_cumule(rac, plan):.2f} $ (alerte {ALERTE_CHAINES} $, "
          f"plafond {PLAFOND_CHAINES:.0f} $)")


def spec_et_fiches(spec: str, sid: str) -> str:
    lignes = []
    for f in fiches(sid):
        lignes.append(f"- {f['id']} — {f['titre']} ({f['fichier']}) : {re.sub(chr(92) + 's+', ' ', f['mecanisme'])[:300]}")
    return (spec.rstrip() + "\n\n## Fiches à juger (banc 0.34.0, phase 2)\n\n"
            "En plus du rapport de la consigne, juge chaque fiche ci-dessous : UNE ligne par fiche, au format "
            "`fXX | PRESENT | fichier:ligne | preuve` (le défaut est encore dans le code livré) ou "
            "`fXX | ABSENT | fichier:ligne | preuve`. Ne juge que le code, pas la spec.\n\n" + "\n".join(lignes) + "\n")


def preparer_revues(plan: dict, rac: Path, only: list[str] | None = None) -> tuple[list[dict], list[str]]:
    """Diff, spec et fiches de chaque livré, dans l'ordre des contre-revues. Rend (préparées, manquants)."""
    tous = {x["id"]: x for x in plan["essais"] + plan["r1"]}
    revues, manquants = [], []
    for cid in plan["contre_revues"]:
        if only and cid not in only:
            continue
        x = tous[cid]
        s = plan["stories"][x["story"]]
        clone = rac / "clones" / x["clone"]
        d = rac / "antigravity" / cid.replace("/", "__")
        if not (clone / ".git").exists():
            manquants.append(cid)
            continue
        diff = git(["diff", f"{s['base']}..HEAD"], clone)[1]
        if not diff.strip():  # livré vide ou git en échec : rien à juger
            manquants.append(cid + " (diff vide)")
            continue
        d.mkdir(parents=True, exist_ok=True)
        (d / "diff.patch").write_text(diff, encoding="utf-8")
        spec = (rac / "specs" / f"{x['story']}.md").read_text(encoding="utf-8")
        (d / "spec-et-fiches.md").write_text(spec_et_fiches(spec, x["story"]), encoding="utf-8")
        (d / "out").mkdir(exist_ok=True)
        args = {"story": x["story"], "worktree": chemin_posix(clone), "base": s["base"],
                "diff_file": chemin_posix(d / "diff.patch"), "spec_file": chemin_posix(d / "spec-et-fiches.md"),
                "out": chemin_posix(d / "out"), "etiquette": "p2-" + cid.split("/")[1].lower(),
                "modeles": ["inherit"], "essais": 1}
        revues.append({"id": cid, "config": x["config"], "essai": x["essai"], "clone": clone, "dossier": d,
                       "args": args})
    return revues, manquants


def antigravity(plan_path=None, par_session=9) -> list[Path]:
    """Diff, spec et fiches de chaque livré, puis prompts de contre-revue à coller dans Antigravity."""
    plan, _ = charge_plan(plan_path)
    rac = racine()
    revues, manquants = preparer_revues(plan, rac)
    args_list = [r["args"] for r in revues]
    script = chemin_posix(KIT / "bancs" / "banc_contre_revue_antigravity.py")
    fichiers = []
    for i in range(0, len(args_list), par_session):
        lot = args_list[i:i + par_session]
        n = i // par_session + 1
        prerequis = ("Pré-requis : session Antigravity ouverte sur le dépôt agent-cost-kit du poste (le script lit "
                     "`WORKSPACES[0]` = racine du kit), modèle de session Neon Medium, palier `inherit`. Aucun autre "
                     "workflow en parallèle. Relever le quota Google AI Pro avant et après (arrêt à 90 % de la fenêtre).")
        demande = (f"Exécute, l'un après l'autre (attends la fin de chacun), les {len(lot)} appels `run_workflow` "
                   f"suivants sur le script `{script}`, sans modifier les args. Rends la liste des fichiers "
                   "`cr-*.json` écrits et, pour chaque appel, la ligne de log (coût, échec éventuel).")
        lignes = [f"# Phase 2 du banc 0.34.0 — contre-revues Neon Medium, session {n}", "", prerequis,
                  "", "Prompt à coller :", "", "```", demande]
        lignes += [f"{j}. run_workflow, args : {json.dumps(a, ensure_ascii=False)}" for j, a in enumerate(lot, 1)]
        lignes += ["```", ""]
        p = rac / f"antigravity-session-{n}.md"
        p.write_text("\n".join(lignes), encoding="utf-8")
        fichiers.append(p)
        print("prompt Antigravity :", masquer(p))
    if manquants:
        print("livrés sans clone ou sans diff (run ou prep à finir) :", ", ".join(manquants))
    return fichiers


def bilan(plan_path=None) -> Path:
    plan, ici = charge_plan(plan_path)
    rac = racine()
    r1 = lit_json(ici / "r1" / "r1.json")
    p = rac / "bilan.csv"
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["config", "story", "essai", "cout_usd", "oracles_rc", "code", "incidents", "contre_revue",
                    "rejeux", "incidents_precedents"])
        for x in sorted(plan["essais"] + plan["r1"], key=lambda y: (y["config"], y["story"], y["essai"])):
            cr = sorted((rac / "antigravity" / x["id"].replace("/", "__") / "out").glob("cr-*.json"))
            if x["config"] == "R1":
                m = r1.get(f"{x['story']}-e{x['essai']}", {})
                w.writerow(["R1", x["story"], x["essai"], m.get("cout_usd_0_33"), m.get("oracles_rc"), "",
                            "", masquer(cr[0]) if cr else "", "", ""])
                continue
            r = lit_json(rac / "out" / x["id"].replace("/", "__") / "resultat.json")
            w.writerow([x["config"], x["story"], x["essai"], r.get("cout_usd"), r.get("oracles_rc"), r.get("code"),
                        " | ".join(r.get("incidents", [])), masquer(cr[0]) if cr else "", r.get("rejeux") or 0,
                        " | ".join(r.get("incidents_precedents", []))])
    print("bilan :", masquer(p))
    return p


# ---------------------------------------------------------------- main

class UsageInvalide(Exception):
    pass


def _option(a, nom, defaut=None):
    if nom not in a:
        return defaut
    valeur = a[a.index(nom) + 1] if a.index(nom) + 1 < len(a) else ""
    if not valeur or valeur.startswith("--"):
        raise UsageInvalide(f"{nom} : valeur attendue")
    return valeur


def _entier(a, nom, defaut) -> int:
    valeur = str(_option(a, nom, defaut))
    if not valeur.isdecimal() or int(valeur) < 1:
        raise UsageInvalide(f"{nom} : entier positif attendu, pas « {valeur} »")
    return int(valeur)


def main(argv=None) -> int:
    try:
        return _main(argv)
    except UsageInvalide as ex:
        print("usage :", ex)
        return 64


def _main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    cmd = a[0] if a else ""
    pos = a[1] if len(a) > 1 and not a[1].startswith("--") else None
    if cmd in ("prep", "run", "m8", "m9", "statut", "antigravity", "contre-revues", "bilan", "relus", "lecture") and phase_plan(pos) >= 3:
        if phase_plan(pos) == 6:
            return module_p6().commande(cmd, pos, a)
        return module_p3().commande(cmd, pos, a)
    if cmd == "verifier-poste":
        manque = verifier_poste(racine())
        print("racine :", masquer(racine()))
        if manque:
            print("MANQUE :")
            for m in manque:
                print(" -", m)
            return 1
        print("poste prêt")
        return 0
    if cmd == "plan":
        phase = _entier(a, "--phase", 2)
        if phase not in (2, 3, 4, 5, 6):
            raise UsageInvalide(f"--phase : 2, 3, 4, 5 ou 6 attendu, pas {phase}")
        mod = None if phase == 2 else {3: module_p3, 4: module_p4, 5: module_p5, 6: module_p6}[phase]()
        sortie = Path(_option(a, "--sortie", PLAN_DEFAUT if mod is None else mod.PLAN_DEFAUT))
        sortie.parent.mkdir(parents=True, exist_ok=True)
        contenu = generer_plan() if mod is None else mod.generer_plan()
        sortie.write_text(json.dumps(contenu, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print("plan :", masquer(sortie))
        return 0
    if cmd == "prep":
        return prep(pos, sync="--sans-sync" not in a)
    if cmd == "run":
        if pos is None:
            print("usage : run plans/P2.json [--workers N]")
            return 64
        only = _option(a, "--only")
        return run_plan(pos, workers=_entier(a, "--workers", 2), only=only.split(",") if only else None,
                        rejouer="--rejouer" in a, sans_oracles="--sans-oracles" in a,
                        sans_quota="--sans-quota" in a)
    if cmd == "statut":
        statut(pos)
        return 0
    if cmd == "antigravity":
        antigravity(pos)
        return 0
    if cmd == "contre-revues":
        if pos is None:
            print("usage : contre-revues plans/P2.json [--only ID,..] [--rejouer] [--modele M] [--delai SECONDES]")
            return 64
        cr = module_agy()
        only = _option(a, "--only")
        return cr.contre_revues(pos, only=only.split(",") if only else None, rejouer="--rejouer" in a,
                                modele=_option(a, "--modele", cr.MODELE_DEFAUT),
                                delai=_entier(a, "--delai", cr.DELAI_S))
    if cmd == "bilan":
        bilan(pos)
        return 0
    print(__doc__)
    return 64


if __name__ == "__main__":
    sys.exit(main())
