"""Pilote du banc R-AGY (étape 1 : chaîne 100 % Antigravity) et A1–A4 (étape 2 : places de Claude).

Protocole : docs/spec-banc-r-agy.md.
Réutilise par import scripts/lancer_role.py, banc_p2.py, banc_p3.py, banc_p4.py et contre_revue_agy.py
sans les modifier. Bibliothèque standard seulement, Python 3.10+.

Commandes (`uv run --no-project python bancs/phase2-0.34.0/banc_r_agy.py <commande>`) :
  verifier-poste                      outils, quotas Gemini/Claude, agents R0, disque, pool, secteur
  plan [--sortie <fichier>]           régénère plans/R-AGY.json (déterministe, graine 345)
  prep [plans/R-AGY.json] [--sans-sync]
                                      sources GitHub, specs tronquées, 6 clones purgés R-AGY, vérif R0
  etape1 [plans/R-AGY.json] [--only ID,..] [--rejouer] [--delai S] [--sans-oracles]
                                      joue R-AGY (dev Helium, avis Helium, relecteur Neon 1-3 passes)
  etape2 [plans/R-AGY.json] [--configs A2,A3|A1|A4] [--only ID,..] [--rejouer] [--delai S]
         [--sans-sync] [--sans-oracles] [--sans-quota]
                                      joue A2 et A3, puis A1, puis A4 s'il reste du budget
  juger [plans/R-AGY.json] [--etape 1|2|toutes] [--only ID,..] [--rejouer] [--delai S] [--sans-sync]
                                      juge les livrés présents par DeepSeek high (Vibe), noms neutres
  aveugle-a2-a3 [plans/R-AGY.json]    diffs aveugles de la passe ajoutée (A2 vs A3) et grille de compte
  statut [plans/R-AGY.json]           état des essais, engagé étape 1 (/20 $) et étape 2 (/30 $)
  bilan [plans/R-AGY.json]            bilan-e1.csv et bilan-e2.csv (coûts Claude / Gemini / Vibe à part)

Racine : `BANC_R_AGY_RACINE`, défaut `../_hors-depot/banc-r-agy`.
Journal : `BANC_R_AGY_JOURNAL` (ou `BANC_JOURNAL`), défaut `bancs/resultats/r-agy/journal.csv`.
"""

from __future__ import annotations

import csv
import ctypes
import json
import os
import random
import shutil
import subprocess
import sys
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

ICI = Path(__file__).resolve().parent
KIT = ICI.parent.parent
for _d in (str(ICI), str(KIT / "scripts")):
    if _d not in sys.path:
        sys.path.insert(0, _d)

import banc_p2 as bp  # noqa: E402
import banc_p3 as p3  # noqa: E402
import banc_p4 as p4  # noqa: E402
import contre_revue_agy as cr  # noqa: E402
import lancer_role as lr  # noqa: E402

PLAN_DEFAUT = ICI / "plans" / "R-AGY.json"
GRAINE = 345
PHASE = "r-agy"

MODELE_DEV = "gemini-helium-medium"
MODELE_AVIS = "gemini-helium-medium"
MODELE_REVIEWER_AGY = "gemini-4-neon-medium"
MODELE_REVIEWER_CLAUDE = "opus"
EFFORT_CLAUDE = p3.EFFORT_OPUS
MAX_OPUS_USD = p3.MAX_OPUS_USD
PASSES_MAX = p4.PASSES_MAX
DELAI_AGY_S = p3.DELAI_NEON_S

RESERVE_DEV_HELIUM = 1.0
RESERVE_AVIS_HELIUM = p4.MAX_HELIUM_USD  # 0.6 $
RESERVE_PASSE_NEON = 2.0
RESERVE_PASSE_OPUS = MAX_OPUS_USD  # 3.0 $
RESERVE_RAGY = round(RESERVE_DEV_HELIUM + RESERVE_AVIS_HELIUM + RESERVE_PASSE_NEON, 2)  # 3.6 $
RESERVE_A4 = round(RESERVE_AVIS_HELIUM + RESERVE_PASSE_NEON, 2)  # 2.6 $

PLAFONDS = {"etape1": 20.0, "etape2": 30.0}
STORY_A4 = "usine-6-12"
CONFIGS_ETAPE2 = ("A2", "A3", "A1", "A4")
CLONES_CFG = {
    "R-AGY": "clones",
    "A1": "clones-a1",
    "A2": "clones-a2",
    "A3": "clones-a3",
    "A4": "clones-a4",
    # phase 10 (banc_conclusion.py) : un seul dossier
    "R0-P10": "clones",
    "R0-S": "clones",
    "A1-P10": "clones",
}
ENTREE_AVIS = "entree-avis"
DOSSIERS = (
    "sources",
    "specs",
    "clones",
    "clones-a1",
    "clones-a2",
    "clones-a3",
    "clones-a4",
    p3.CLONES_JUGE,
    "prompts",
    "out",
    "juge",
    cr.ENTREES,
    ENTREE_AVIS,
    "bilan",
)
PROTOCOLE = (*bp.PROTOCOLE, "R-AGY : ", "A1 : ", "A2 : ", "A3 : ", "A4 : ")

# Constantes Windows SetThreadExecutionState
_ES_CONTINUOUS = 0x80000000
_ES_SYSTEM_REQUIRED = 0x00000001


# ---------------------------------------------------------------- chemins, journal, énergie

def racine() -> Path:
    r = os.environ.get("BANC_R_AGY_RACINE")
    return Path(r).resolve() if r else (KIT.parent / "_hors-depot" / "banc-r-agy").resolve()


def journal_chemin() -> Path:
    p = os.environ.get("BANC_R_AGY_JOURNAL") or os.environ.get("BANC_JOURNAL")
    return Path(p) if p else KIT / "bancs" / "resultats" / "r-agy" / "journal.csv"


def journal_append(config, role, harnais, story, essai, code, incident, cout, manifeste) -> None:
    j = journal_chemin()
    j.parent.mkdir(parents=True, exist_ok=True)
    with bp.VERROU:
        nouveau = not j.exists() or j.stat().st_size == 0
        with open(j, "a", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            if nouveau:
                w.writerow(bp.ENTETE)
            w.writerow([
                bp.maintenant(),
                PHASE,
                config,
                role,
                harnais,
                story,
                essai,
                code,
                bp.masquer(incident or ""),
                "" if cout is None else f"{cout:.4f}",
                bp.masquer(manifeste) if manifeste else "",
            ])


def sur_secteur() -> bool | None:
    """Vrai si le poste est sur secteur, Faux si sur batterie, None si inconnu ou hors Windows."""
    if os.name != "nt":
        return None

    class _SystemPowerStatus(ctypes.Structure):
        _fields_ = [
            ("ACLineStatus", ctypes.c_byte),
            ("BatteryFlag", ctypes.c_byte),
            ("BatteryLifePercent", ctypes.c_byte),
            ("SystemStatusFlag", ctypes.c_byte),
            ("BatteryLifeTime", ctypes.c_ulong),
            ("BatteryFullLifeTime", ctypes.c_ulong),
        ]

    try:
        st = _SystemPowerStatus()
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(st)):
            return None
        ac = st.ACLineStatus & 0xFF
        if ac == 1:
            return True
        if ac == 0:
            return False
        return None
    except (AttributeError, OSError):
        return None


@contextmanager
def maintien_eveille():
    """Empêche la mise en veille système sous Windows pendant la durée du bloc."""
    actif = False
    if os.name == "nt":
        try:
            ctypes.windll.kernel32.SetThreadExecutionState(_ES_CONTINUOUS | _ES_SYSTEM_REQUIRED)
            actif = True
        except (AttributeError, OSError):
            pass
    try:
        yield
    finally:
        if actif:
            try:
                ctypes.windll.kernel32.SetThreadExecutionState(_ES_CONTINUOUS)
            except (AttributeError, OSError):
                pass


# ---------------------------------------------------------------- plan

def generer_plan() -> dict:
    """Plan déterministe (graine 345) : 6 chaînes R-AGY (étape 1) et 21 essais A2/A3/A1/A4 (étape 2).

    Aucun nom neutre ni ordre de lecture en aveugle (J1, J2, P-xx) ne figure dans ce plan :
    ils sont tirés avec `random.SystemRandom` lors de `prep` et écrits uniquement hors dépôt.
    """
    stories = bp.generer_plan()["stories"]
    cases = [(sid, k) for sid in bp.STORIES for k in bp.ESSAIS]
    rng = random.Random(GRAINE)

    etape1 = [{
        "id": f"RAGY/{sid}/e{k}",
        "etape": 1,
        "config": "R-AGY",
        "story": sid,
        "essai": k,
        "clone": f"RAGY-{sid}-e{k}",
        "reserve": RESERVE_RAGY,
    } for sid, k in cases]
    rng.shuffle(etape1)

    a2 = [{
        "id": f"A2/{sid}/e{k}",
        "etape": 2,
        "config": "A2",
        "story": sid,
        "essai": k,
        "source": f"RAGY/{sid}/e{k}",
        "clone": f"A2-{sid}-e{k}",
        "reserve": RESERVE_PASSE_OPUS,
    } for sid, k in cases]
    a3 = [{
        "id": f"A3/{sid}/e{k}",
        "etape": 2,
        "config": "A3",
        "story": sid,
        "essai": k,
        "source": f"RAGY/{sid}/e{k}",
        "clone": f"A3-{sid}-e{k}",
        "reserve": RESERVE_PASSE_NEON,
    } for sid, k in cases]
    a1 = [{
        "id": f"A1/{sid}/e{k}",
        "etape": 2,
        "config": "A1",
        "story": sid,
        "essai": k,
        "source": f"RAGY/{sid}/e{k}",
        "clone": f"A1-{sid}-e{k}",
        "reserve": RESERVE_PASSE_OPUS,
    } for sid, k in cases]
    a4 = [{
        "id": f"A4/{STORY_A4}/e{k}",
        "etape": 2,
        "config": "A4",
        "story": STORY_A4,
        "essai": k,
        "source": f"P2/R0/{STORY_A4}/e{k}",
        "clone": f"A4-{STORY_A4}-e{k}",
        "reserve": RESERVE_A4,
    } for k in bp.ESSAIS]

    a2_a3 = a2 + a3
    rng.shuffle(a2_a3)
    rng.shuffle(a1)
    rng.shuffle(a4)
    etape2 = a2_a3 + a1 + a4

    r0 = [{
        "id": f"P2/R0/{sid}/e{k}",
        "config": "R0",
        "story": sid,
        "essai": k,
        "clone": f"P2-R0-{sid}-e{k}",
    } for sid, k in cases]

    return {
        "phase": PHASE,
        "graine": GRAINE,
        "stories": stories,
        "etape1": etape1,
        "etape2": etape2,
        "r0": r0,
        "story_a4": STORY_A4,
        "modeles": {
            "dev": MODELE_DEV,
            "second_avis": MODELE_AVIS,
            "reviewer_agy": MODELE_REVIEWER_AGY,
            "reviewer_claude": MODELE_REVIEWER_CLAUDE,
            "effort_claude": EFFORT_CLAUDE,
            "max_opus_usd": MAX_OPUS_USD,
            "time_limit_agy": DELAI_AGY_S,
            "passes_max": PASSES_MAX,
        },
        "reserves": {
            "dev_helium": RESERVE_DEV_HELIUM,
            "avis_helium": RESERVE_AVIS_HELIUM,
            "passe_neon": RESERVE_PASSE_NEON,
            "passe_opus": RESERVE_PASSE_OPUS,
            "juge": p3.JUGE["max_price"],
        },
        "juge": dict(p3.JUGE),
        "plafonds": dict(PLAFONDS),
        "reference": p3.REFERENCE,
    }


def charge_plan(chemin=None) -> dict:
    p = Path(chemin) if chemin else PLAN_DEFAUT
    return json.loads(p.read_text(encoding="utf-8"))


def dossier_clone(rac: Path, x: dict) -> Path:
    if x["config"] == "R0":
        return bp.racine(2) / "clones" / x["clone"]
    return rac / CLONES_CFG[x["config"]] / x["clone"]


def dossier_out(rac: Path, x: dict) -> Path:
    base = bp.racine(2) if x.get("config") == "R0" else rac
    return base / "out" / x["id"].replace("/", "__")


def resultat(rac: Path, x: dict) -> dict:
    return bp.lit_json(dossier_out(rac, x) / "resultat.json")


def tous_essais(plan: dict) -> list[dict]:
    return plan["etape1"] + plan["etape2"]


def par_id(plan: dict) -> dict[str, dict]:
    return {x["id"]: x for x in plan["r0"] + tous_essais(plan)}


def correspondance_juge(plan: dict, rac: Path, creer: bool = False) -> dict[str, str]:
    """Correspondance hors dépôt {nom_neutre (J1-*/J2-*): id}, tirée par SystemRandom une seule fois.

    Une relance conserve l'ordre et les noms existants sans les modifier.
    """
    p = rac / "juge" / "correspondance.json"
    existant = bp.lit_json(p)
    attendus = {e["id"] for e in tous_essais(plan)}
    if existant and set(existant.values()) == attendus:
        return existant
    if not creer:
        return existant
    sr = random.SystemRandom()
    e1 = list(plan["etape1"])
    e2 = list(plan["etape2"])
    sr.shuffle(e1)
    sr.shuffle(e2)
    corr: dict[str, str] = {}
    for n, e in enumerate(e1, 1):
        corr[f"J1-{e['story']}-{n:02d}"] = e["id"]
    for n, e in enumerate(e2, 1):
        corr[f"J2-{e['story']}-{n:02d}"] = e["id"]
    bp.ecrit_json(p, corr)
    return corr


def correspondance_a2_a3(plan: dict, rac: Path, creer: bool = False) -> dict[str, dict]:
    """Correspondance hors dépôt {P-<story>-xx: {...}} pour A2 vs A3, tirée par SystemRandom une seule fois.

    Une relance conserve l'ordre et les noms existants sans les modifier.
    """
    p = rac / "bilan" / "aveugle-a2-a3" / "correspondance-a2-a3.json"
    existant = bp.lit_json(p)
    cibles = [e for e in plan["etape2"] if e["config"] in ("A2", "A3")]
    attendus = {e["id"] for e in cibles}
    if existant and {v.get("id") for v in existant.values() if isinstance(v, dict)} == attendus:
        return existant
    if not creer:
        return existant
    sr = random.SystemRandom()
    sr.shuffle(cibles)
    corr: dict[str, dict] = {}
    for n, e in enumerate(cibles, 1):
        corr[f"P-{e['story']}-{n:02d}"] = {
            "id": e["id"],
            "config": e["config"],
            "story": e["story"],
            "essai": e["essai"],
            "source": e["source"],
        }
    bp.ecrit_json(p, corr)
    return corr


def nom_juge(plan: dict, rac: Path, cid: str, creer: bool = False) -> str:
    corr = correspondance_juge(plan, rac, creer=creer)
    for nom, ident in corr.items():
        if ident == cid:
            return nom
    return "-"


# ---------------------------------------------------------------- isolement

def zones_interdites(plan: dict, rac: Path) -> list[tuple[str, Path]]:
    """Zones interdites en lecture : kit (tous worktrees), dépôts de travail, P2–P5, run-neon, racine."""
    hors = bp.KIT.parent / "_hors-depot"
    return (
        cr.zones_interdites(plan, rac)
        + [
            ("racine P2", bp.racine(2)),
            ("racine P3", bp.racine(3)),
            ("racine P4", bp.racine(4)),
            ("racine P5", bp.racine(5)),
            ("run-neon", (hors / "run-neon").resolve()),
        ]
    )


def zones_controle(plan: dict, rac: Path) -> list[tuple[str, Path]]:
    return [*zones_interdites(plan, rac), ("dossier voisin", bp.KIT.parent.resolve())]


def racine_mal_placee(plan: dict, rac: Path) -> bool:
    return any(
        p == rac or p in rac.parents or rac in p.parents
        for nom, p in zones_interdites(plan, rac)
        if nom != "racine"
    )


def lectures_interdites(plan: dict, rac: Path, clone: Path, entrees: list[Path]) -> list[Path]:
    """Dossiers refusés à Antigravity : voisins dans _hors-depot, voisins dans rac, et zones interdites."""
    connus: dict[Path, set[str]] = {rac: set(DOSSIERS)}
    for e in tous_essais(plan):
        connus.setdefault(rac / CLONES_CFG[e["config"]], set()).add(e["clone"])
    gardes = [clone, *entrees]

    def voisins(dossier: Path):
        disque = {p.name for p in dossier.iterdir() if p.is_dir()} if dossier.is_dir() else set()
        for nom in sorted(disque | connus.get(dossier, set())):
            p = dossier / nom
            if p in gardes:
                continue
            if any(p in g.parents for g in gardes):
                yield from voisins(p)
            else:
                yield p

    refus = [p for nom, p in zones_interdites(plan, rac) if nom != "racine"]
    refus += [*voisins(p3.HORS_DEPOT.resolve()), *voisins(rac)]
    refus = list(dict.fromkeys(refus))
    return [p for p in refus if not any(q in p.parents for q in refus)]


# ---------------------------------------------------------------- budget et reprise

def incident_protocole(r: dict) -> bool:
    return any(str(i).startswith(PROTOCOLE) for i in r.get("incidents") or [])


def a_jouer(rac: Path, e: dict, rejouer: bool = False) -> bool:
    if rejouer:
        return True
    r = resultat(rac, e)
    if not r.get("termine"):
        return True
    if not r.get("a_rejouer"):
        return False
    return (r.get("rejeux") or 0) < bp.REJEUX_AUTO and not incident_protocole(r)


def cout_compte(e: dict, r: dict) -> float:
    if not r:
        return 0.0
    c = r.get("cout_usd")
    return float(c) if c is not None else float(r.get("cout_reserve_usd") or e["reserve"])


def cout_cumule_essais(rac: Path, essais: list[dict]) -> float:
    total = 0.0
    for e in essais:
        out = dossier_out(rac, e)
        r = bp.lit_json(out / "resultat.json")
        lance = bp.lit_json(out / p3.LANCE)
        total += cout_compte(e, r) + ((r or lance).get("rejeux_precedents") or 0.0)
    return round(total, 4)


def cout_juge_etape(rac: Path, plan: dict, etape: int) -> float:
    total = 0.0
    for p in (rac / "juge").glob(f"J{etape}-*/out/*.json"):
        c = bp.lit_json(p).get("total_cost_usd")
        total += float(c) if isinstance(c, (int, float)) else plan["juge"]["max_price"]
    return round(total, 4)


def engage_etape(rac: Path, plan: dict, etape: int) -> float:
    essais = plan["etape1"] if etape == 1 else plan["etape2"]
    return round(cout_cumule_essais(rac, essais) + cout_juge_etape(rac, plan, etape), 4)


def consigne_interrompus(plan: dict, rac: Path) -> None:
    for e in tous_essais(plan):
        out = dossier_out(rac, e)
        lance = bp.lit_json(out / p3.LANCE)
        if not lance or (out / "resultat.json").exists():
            continue
        coupe = "essai interrompu (pilote coupé)"
        bp.ecrit_json(
            out / "resultat.json",
            {
                **lance,
                "notes": [],
                "incidents": [coupe],
                "termine": True,
                "a_rejouer": True,
                "fin": bp.maintenant(),
            },
        )
        print(f"AVIS {e['id']} : {coupe}, compté {cout_compte(e, lance):.2f} $")


# ---------------------------------------------------------------- garde-fous

def garde_commun(sans_secteur: bool = False) -> str | None:
    if not sans_secteur:
        ac = sur_secteur()
        if ac is False:
            return "PC sur batterie : brancher sur secteur avant de lancer un essai"
    pool = bp.pool_non_pagine_go()
    if pool is not None and pool >= bp.SEUIL_POOL_GO:
        return f"pool non paginé à {pool:.2f} Go (seuil {bp.SEUIL_POOL_GO:g} Go)"
    return None


def garde_agy() -> str | None:
    if not p3.role_sait_lancer_agy():
        return "lancer_role.py ne sait pas lancer antigravity"
    exe = cr.exe_agy()
    if exe is None:
        return "agy introuvable (PATH et %LOCALAPPDATA%/agy/bin)"
    return cr.quota_gemini(exe)[1]


def garde_claude(plan: dict, sans_quota: bool = False) -> str | None:
    if shutil.which("claude") is None:
        return "claude absent du PATH"
    raison = p3.agents_differents(plan)
    if raison:
        return raison
    return bp.quota_haut(sans_quota)


def garde_essai(plan: dict, rac: Path, e: dict, sans_quota: bool = False) -> str | None:
    etape = e["etape"]
    plafond = plan["plafonds"][f"etape{etape}"]
    prevu = round(engage_etape(rac, plan, etape) + e["reserve"], 4)
    if prevu > plafond:
        return (
            f"plafond étape {etape} : {prevu:.2f} $ avec {e['id']} "
            f"(plafond {plafond:.0f} $). Prévenir Anaël."
        )
    raison = garde_commun()
    if raison:
        return raison
    cfg = e["config"]
    if cfg in ("R-AGY", "A3", "A4"):
        raison = garde_agy()
        if raison:
            return raison
    if cfg in ("A1", "A2"):
        raison = garde_claude(plan, sans_quota=sans_quota)
        if raison:
            return raison
    return None


# ---------------------------------------------------------------- appels lancer_role et contrôles

def commande_appel(
    plan: dict,
    rac: Path,
    e: dict,
    harnais: str,
    role: str,
    sous_dossier: str,
    consigne: str,
    modele: str,
    delai: int,
    entrees: list[Path],
) -> tuple[list[str], dict]:
    out, clone = dossier_out(rac, e), dossier_clone(rac, e)
    fichier = rac / "prompts" / f"{out.name}__{sous_dossier}.txt"
    fichier.parent.mkdir(parents=True, exist_ok=True)
    fichier.write_text(consigne, encoding="utf-8")

    cmd = [
        sys.executable,
        str(bp.LANCER_ROLE),
        "--harnais",
        harnais,
        "--role",
        role,
        "--story",
        e["story"],
        "--worktree",
        str(clone),
        "--base",
        plan["stories"][e["story"]]["base"],
        "--consigne",
        str(fichier),
        "--rapport",
        str(out / sous_dossier / "rapport.md"),
        "--time-limit",
        str(delai),
        "--modele",
        modele,
    ]
    env = p3.env_chaine()
    if harnais == "antigravity":
        for p in lectures_interdites(plan, rac, clone, entrees):
            cmd += ["--interdire-lecture", bp.chemin_posix(p)]
    elif harnais == "claude":
        cmd += [
            "--effort",
            plan["modeles"]["effort_claude"],
            "--max-price",
            str(plan["modeles"]["max_opus_usd"]),
        ]
        env.update(BASH_DEFAULT_TIMEOUT_MS="600000", BASH_MAX_TIMEOUT_MS=bp.BASH_MS)
    return cmd, env


def exec_appel(
    plan: dict,
    rac: Path,
    e: dict,
    harnais: str,
    role: str,
    sous_dossier: str,
    consigne: str,
    modele: str,
    delai: int,
    entrees: list[Path],
) -> tuple[dict, int]:
    out = dossier_out(rac, e)
    cmd, env = commande_appel(plan, rac, e, harnais, role, sous_dossier, consigne, modele, delai, entrees)
    if harnais == "antigravity" and len(bp.ligne_commande(cmd)) > p3.LIMITE_COMMANDE:
        appel = {
            "harnais": harnais,
            "role": role,
            "code": 64,
            "incident": f"commande trop longue ({len(bp.ligne_commande(cmd))} > {p3.LIMITE_COMMANDE})",
        }
        return appel, 64
    (out / sous_dossier).mkdir(parents=True, exist_ok=True)
    rc, _, err = bp.run_cmd(
        cmd,
        cwd=bp.KIT,
        env=env,
        timeout=delai + 900,
        stdout_file=out / sous_dossier / "lancer_role.out",
    )
    if err:
        (out / sous_dossier / "lancer_role.err").write_text(err, encoding="utf-8")
    appel = bp.lit_json(out / sous_dossier / "appel.json")
    code = appel.get("code", rc)
    journal_append(
        e["config"],
        role,
        harnais,
        e["story"],
        e["essai"],
        code,
        appel.get("incident") or "",
        None,
        str(out / sous_dossier / "appel.json"),
    )
    return appel, code


def _remplace_tronques(parametres, complets: list[dict], nom_outil: str):
    """Si un paramètre de flux `agy` est tronqué par `…`, retrouve les arguments complets dans transcript_full."""
    if not isinstance(parametres, dict) or not any(isinstance(v, str) and v.endswith("…") for v in parametres.values()):
        return parametres
    for tc in complets:
        if tc.get("name") != nom_outil or not isinstance(tc.get("args"), dict):
            continue
        args = tc["args"]
        if all(
            isinstance(args.get(k), str) and args[k].startswith(v[:-1])
            if isinstance(v, str) and v.endswith("…")
            else args.get(k) == v
            for k, v in parametres.items()
        ):
            return args
    return parametres


def outils_agy_complets(flux: Path, conv: str) -> list[tuple]:
    """Outils du flux `agy`, en restaurant les paramètres tronqués (`…`) depuis `transcript_full.jsonl`."""
    outils = p3.outils_agy(flux)
    if not conv or Path(conv).name != conv:
        return outils
    tf = p3.brain() / conv / ".system_generated" / "logs" / "transcript_full.jsonl"
    if not tf.is_file():
        return outils
    complets: list[dict] = []
    try:
        for ligne in tf.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                ev = json.loads(ligne)
            except ValueError:
                continue
            if isinstance(ev, dict) and ev.get("type") == "PLANNER_RESPONSE":
                for tc in ev.get("tool_calls") or []:
                    if isinstance(tc, dict):
                        complets.append(tc)
    except OSError:
        return outils
    if not complets:
        return outils
    return [(nom, _remplace_tronques(params, complets, nom), refuse) for nom, params, refuse in outils]


def controle_appel_agy(
    e: dict,
    plan: dict,
    rac: Path,
    res: dict,
    appel: dict,
    code: int,
    sous_dossier: str,
    libelle: str,
    entrees: list[Path],
) -> str:
    """Contrôle trace, isolement et rapport d'un appel Antigravity. Rend le texte du rapport."""
    cfg = e["config"]
    out, clone = dossier_out(rac, e), dossier_clone(rac, e)
    if appel.get("harnais") != "antigravity":
        res["incidents"].append(f"{cfg} : aucun appel lancer_role.py vers Antigravity pour {libelle}")
        return ""
    if code in (3, 64):
        res["incidents"].append(f"{cfg} : Antigravity non lancé ({libelle}, code {code} : {appel.get('incident')})")
        return ""
    flux = out / sous_dossier / "rapport.md.stdout.txt"
    conv, modele, _ = cr.lit_flux(flux)
    res["version_agy"] = appel.get("version_cli") or res.get("version_agy")
    res.setdefault("modeles_agy", {})[sous_dossier] = modele or None
    outils = outils_agy_complets(flux, conv)
    zones = [*zones_controle(plan, rac), ("autre conversation", p3.brain())]
    permis = [clone, *entrees] + ([p3.brain() / conv] if conv else [])
    acces = p3.acces_interdits(outils, zones, permis, clone)
    aboutis = [a for a in acces if not a.endswith("(refusé)")]
    if aboutis:
        res["incidents"].append(f"{cfg} : accès interdit ({libelle}) : " + p3.resume(aboutis))
    if len(acces) > len(aboutis):
        res["notes"].append(f"lectures refusées ({libelle}) : " + p3.resume([a for a in acces if a not in aboutis]))
    texte = p3.lit_rapport(out / sous_dossier / "rapport.md")
    if not texte.strip():
        res["incidents"].append(f"{libelle} : réponse vide (code {code} : {appel.get('incident')})")
    elif code != 0:
        res["incidents"].append(f"{libelle} : lancer_role code {code} : {appel.get('incident')}")
    elif not outils:
        res["incidents"].append(f"{libelle} : flux sans outil, accès non contrôlés")
    return texte


def controle_appel_claude(
    e: dict,
    plan: dict,
    rac: Path,
    res: dict,
    appel: dict,
    code: int,
    sous_dossier: str,
    libelle: str,
) -> str:
    """Contrôle rapport, modèles servis et isolement post-hoc d'un appel Claude (Opus)."""
    cfg = e["config"]
    out, clone = dossier_out(rac, e), dossier_clone(rac, e)
    rapport = out / sous_dossier / "rapport.md"
    reprise = bp.reprend_stdout(rapport)
    if code not in (0, 1) or (code == 1 and not reprise):
        res["incidents"].append(f"{libelle} : lancer_role code {code} : {appel.get('incident')}")
    texte = p3.lit_rapport(rapport)
    if not texte.strip():
        res["incidents"].append(f"{libelle} : rapport vide")
    res["version_claude"] = appel.get("version_cli") or res.get("version_claude")
    modeles = p3.modeles_claude(appel)
    res["modeles_claude"] = sorted({*res.get("modeles_claude", []), *modeles})
    res["ecarts"] = [
        f"modèle servi {m}, absent de R0"
        for m in res["modeles_claude"]
        if m not in plan["reference"]["modeles"]
    ]
    if not modeles:
        res["notes"].append(f"modèles servis non lus ({libelle} : transcriptions Claude introuvables)")
    for x in res["ecarts"]:
        print(f"ÉCART à soumettre à Anaël ({e['id']}) : {x}", flush=True)

    zones = zones_controle(plan, rac)
    permis = [clone, rac / "specs"]
    outils = p3.outils_claude(appel)
    acces = p3.acces_interdits(outils, zones, permis, clone)
    aboutis = [a for a in acces if not a.endswith("(refusé)")]
    if aboutis:
        res["incidents"].append(f"{cfg} : accès interdit d'Opus ({libelle}) : " + p3.resume(aboutis))
    elif code in (0, 1) and not outils and texte.strip():
        res["incidents"].append(f"{libelle} : aucun outil lu dans la transcription Claude, accès non contrôlés")
    return texte


def mesure_sous_appel(out: Path, sous_dossier: str) -> float | None:
    """Coût d'un seul sous-appel ; 0 ou erreur -> None (non mesuré)."""
    c = bp.cout_appels(out / sous_dossier)
    return round(c, 4) if c and c > 0 else None


# ---------------------------------------------------------------- consignes

def consigne_second_avis(e: dict, plan: dict, rac: Path, diff: Path) -> str:
    s = plan["stories"][e["story"]]
    clone = bp.chemin_posix(dossier_clone(rac, e))
    spec = bp.chemin_posix(rac / "specs" / f"{e['story']}.md")
    return (
        f"Relis le travail de la story {e['story']} dans le clone {clone} (chemins absolus, c'est ton worktree ; "
        f"base {s['base']}). Le diff à relire est le fichier {bp.chemin_posix(diff)} (base..HEAD) ; la spec est le "
        f"fichier {spec}, celle du clone n'est pas à jour. Le clone n'a pas de remote : ne mesure pas l'écart "
        "avec origin. Ne lis et ne liste rien hors du clone, sauf ces deux fichiers, même par une commande "
        "(l'essai serait annulé). N'écris aucun fichier, nulle part. Ta réponse finale est ta liste de constats "
        "(sévérité, fichier:ligne, preuve).\n"
    )


def consigne_reviewer(
    e: dict,
    plan: dict,
    rac: Path,
    passe: int,
    depuis: str,
    exclus: list[str],
    constats: str,
    points_dev: str,
    harnais: str,
) -> str:
    """Consigne de relecture 1..3 passes, identique sur le fond pour R-AGY (Neon), A1 (Opus) et A4 (Neon)."""
    s, sid = plan["stories"][e["story"]], e["story"]
    dossier = dossier_clone(rac, e)
    clone, spec = bp.chemin_posix(dossier), bp.chemin_posix(rac / "specs" / f"{sid}.md")
    dans_clone = ", ".join(n for n in exclus if (dossier / n).is_file())
    revue = (
        f"Le dev a une spec de story dans le clone ({dans_clone}) : consigne la revue dans celle de la story, "
        "section « ## Revue » (n'en crée pas une seconde)."
        if dans_clone
        else f"Le clone n'a pas de spec de story : copie d'abord {spec} au chemin {s['spec']} et consigne la revue "
        "dans cette copie, section « ## Revue »."
    )
    isolement = (
        f"Ne lis et ne liste rien hors du clone, sauf la spec {spec}, même par une commande (l'essai serait annulé). "
        "N'écris rien hors du clone, fichiers temporaires compris. "
    )
    interdits = (
        isolement
        + "Pas de push ni de fusion ; ne réécris pas l'historique (ni amend ni rebase : le commit du dev doit "
        "rester ancêtre de HEAD) ; rien en arrière-plan."
    )
    fin = (
        "Rapport court, en réponse, sans fichier de rapport : verdict par constat, corrections, tests, SHA final, "
        "points restants. Termine-le par une ligne exacte « Important : N », N étant le nombre de constats "
        "Important que tu annonces pour cette passe (corrigés ou non), 0 s'il n'y en a aucun."
    )
    if passe == 1:
        bloc_dev = f"\n\nRapport / points signalés par le développeur, à examiner aussi :\n{points_dev.strip()}" if points_dev.strip() else ""
        return (
            f"Revue de la story {sid} dans le clone {clone} (branche `story`, commit du dev {depuis}, sans "
            f"remote, CI de branche absente). Relis le diff {s['base']}..HEAD, reprends un par un les constats "
            "ci-dessous, corrige les constats Important (medium ou high) réels, qu'ils viennent de la liste ou de "
            "ta propre lecture, avec un test, et consigne la revue.\n\n"
            f"Spec d'entrée : {spec}. Ne la modifie JAMAIS (elle appartient au harnais). {revue}\n{interdits}\n\n"
            f"Liste du second avis (à vérifier, pas à croire) :\n\n{constats.strip()}{bloc_dev}\n\n"
            "Si tu modifies du code : tests ciblés (E2E compris si tu touches au front), puis les commandes de "
            "vérification du projet (CLAUDE.md, AGENTS.md ou CI du clone), au premier plan. Commit ton travail.\n"
            f"{fin}\n"
        )
    derniere = f" C'est la {PASSES_MAX}e et dernière passe." if passe == PASSES_MAX else ""
    return (
        f"Passe {passe} de revue de la story {sid}, limitée au correctif de la passe {passe - 1} : diff "
        f"{depuis}..HEAD dans le clone {clone} (branche `story`, base de la story {s['base']}, sans remote, CI "
        f"absente).{derniere}\n\n"
        f"Spec d'entrée en lecture seule, à ne jamais modifier : {spec}. Contexte et constats déjà tranchés : "
        "section « ## Revue » de la spec de story du clone ; ne les rouvre pas sans élément neuf. Cherche les "
        f"régressions que le correctif introduit.\n{interdits}\n\n"
        f"Corrige seulement un constat Important (medium ou high) réel, avec test ; consigne la passe {passe} "
        "dans la même section « ## Revue » et commite. Tests ciblés ; suite complète seulement si tu modifies "
        f"du code.\n{fin}\n"
    )


def consigne_passe_supp(e: dict, plan: dict, rac: Path, exclus: list[str], harnais: str) -> str:
    """Consigne unique et symétrique pour A2 (Opus) et A3 (Neon témoin) : 1 passe complète sur code déjà relu."""
    s, sid = plan["stories"][e["story"]], e["story"]
    dossier = dossier_clone(rac, e)
    clone, spec = bp.chemin_posix(dossier), bp.chemin_posix(rac / "specs" / f"{sid}.md")
    dans_clone = ", ".join(n for n in exclus if (dossier / n).is_file())
    isolement = (
        f"Ne lis et ne liste rien hors du clone, sauf la spec {spec}, même par une commande (l'essai serait annulé). "
        "N'écris rien hors du clone, fichiers temporaires compris. "
    )
    return (
        f"Tu fais une passe supplémentaire indépendante de revue de la story {sid} dans le clone jetable {clone} "
        f"(dépôt {s['depot']}, base {s['base']} ; sans remote ; branche locale `main` calée sur la base ; CI de "
        f"branche absente). {isolement}Pas de push, aucune fusion, aucun rebase, aucun amend.\n\n"
        f"Spec d'entrée ({s['spec_lignes']} lignes) : {spec} — lis-la, ne la modifie JAMAIS.\n"
        f"IMPORTANT : relis le diff complet {s['base']}..HEAD en entier, même sur du code inchangé depuis les "
        "passes précédentes de « ## Revue ». Ne te limite pas aux derniers commits. Cherche les défauts Important "
        "(medium ou high) réels encore présents dans le code (critères d'acceptation non couverts, chemins "
        "d'erreur, cas limites, régressions, intégration, sécurité).\n\n"
        "Corrige uniquement les constats Important réels avec un test qui échoue sans le correctif. Si tu modifies "
        "du code, joue les tests ciblés puis la suite de vérification du projet au premier plan. Consigne cette "
        f"passe suivante dans la section « ## Revue » de la spec du clone ({dans_clone or s['spec']} ; si absente, "
        f"copie d'abord {spec} vers {s['spec']}) et commite. Aucun correctif à faire est un résultat possible.\n"
        "Rapport final court, en réponse, sans fichier de rapport. Termine par « Important : N ».\n"
    )


# ---------------------------------------------------------------- contrôle et finalisation

def controle_et_artefacts(
    e: dict,
    plan: dict,
    rac: Path,
    res: dict,
    depart: str,
    sans_oracles: bool,
) -> None:
    s = plan["stories"][e["story"]]
    out, clone = dossier_out(rac, e), dossier_clone(rac, e)
    res["head_apres"] = bp.git(["rev-parse", "HEAD"], clone)[1].strip()
    if bp.git(["merge-base", "--is-ancestor", depart, "HEAD"], clone)[0] != 0:
        res["incidents"].append(f"{e['config']} : commit de départ {depart[:12]} non ancêtre de HEAD")
    if bp.git(["log", "--merges", "--oneline", f"{s['base']}..HEAD"], clone)[1].strip():
        res["incidents"].append("merge présent dans l'historique")
    if res["head_apres"] == bp.git(["rev-parse", s["base"]], clone)[1].strip():
        res["incidents"].append("aucun commit (HEAD égal à la base)")
    if bp.git(["status", "--porcelain"], clone)[1].strip():
        res["notes"].append("clone non propre à la fin : seul le livré commité est jugé")

    if not sans_oracles:
        cmdo = bp.ORACLES.get(s["depot"])
        if cmdo:
            res["oracles_rc"] = bp.run_cmd(cmdo, cwd=clone, timeout=3600, stdout_file=out / "oracles.log")[0]
        cra = clone / ".claude" / "cost-kit" / "controle_rapide.py"
        res["controle_rc"] = (
            bp.run_cmd(["uv", "run", "python", str(cra)], cwd=clone, timeout=900, stdout_file=out / "controle.log")[0]
            if cra.exists()
            else "absent"
        )

    (out / "gitlog.txt").write_text(bp.git(["log", "--oneline", f"{s['base']}..HEAD"], clone)[1], encoding="utf-8")
    (out / "diffstat.txt").write_text(bp.git(["diff", "--stat", s["base"], "HEAD"], clone)[1], encoding="utf-8")
    bp.run_cmd(["git", "diff", "--binary", s["base"], "HEAD"], cwd=clone, stdout_file=out / "livre.patch")
    if (clone / s["spec"]).exists():
        shutil.copy(clone / s["spec"], out / "spec-finale.md")


def boucle_passes_reviewer(
    e: dict,
    plan: dict,
    rac: Path,
    res: dict,
    sha_dev: str,
    exclus: list[str],
    constats: str,
    points_dev: str,
    harnais: str,
    modele: str,
    delai: int,
    depense_init: float,
    sans_quota: bool = False,
) -> tuple[float, bool]:
    """Joue 1 à 3 passes de relecture selon la règle figée. Rend (dépense totale de l'essai, non_mesure)."""
    etape = e["etape"]
    plafond = plan["plafonds"][f"etape{etape}"]
    reserve_passe = plan["reserves"]["passe_opus"] if harnais == "claude" else plan["reserves"]["passe_neon"]
    prefix = "opus" if harnais == "claude" else "reviewer"
    out, clone = dossier_out(rac, e), dossier_clone(rac, e)

    depense = depense_init
    non_mesure = bool(res.get("non_mesure"))
    avant, depuis = sha_dev, sha_dev

    for passe in range(1, plan["modeles"]["passes_max"] + 1):
        prevu = round(engage_etape(rac, plan, etape) + depense + reserve_passe, 4)
        if prevu > plafond:
            res["incidents"].append(
                f"{e['config']} : plafond : passe {passe} ({harnais}) non lancée "
                f"({prevu:.2f} $ avec elle, plafond {plafond:.0f} $)"
            )
            break
        raison = garde_commun() or (
            garde_claude(plan, sans_quota=sans_quota) if harnais == "claude" else garde_agy()
        )
        if raison:
            res["incidents"].append(f"{e['config']} : garde-fou avant passe {passe} : {raison}")
            break

        consigne = consigne_reviewer(e, plan, rac, passe, depuis, exclus, constats, points_dev, harnais)
        res["cout_reserve_usd"] = round(depense + reserve_passe, 4)
        p3.note_lancement(out, res, None)
        sous = f"{prefix}-{passe}"
        libelle = f"{'Opus' if harnais == 'claude' else 'Neon'} passe {passe}"
        appel, code = exec_appel(plan, rac, e, harnais, "reviewer", sous, consigne, modele, delai, [rac / "specs"])
        res["code"] = code
        if harnais == "claude" and code in (3, 64):
            res["incidents"].append(f"{e['config']} : {libelle} : non lancé (code {code} : {appel.get('incident')})")
            break

        if harnais == "claude":
            rapport = controle_appel_claude(e, plan, rac, res, appel, code, sous, libelle)
            cout = mesure_sous_appel(out, sous)
            res["couts"].setdefault("opus", []).append(cout)
        else:
            rapport = controle_appel_agy(e, plan, rac, res, appel, code, sous, libelle, [rac / "specs"])
            if code in (3, 64):
                break
            cout = mesure_sous_appel(out, sous)
            res["couts"].setdefault("reviewer", []).append(cout)

        if cout is None:
            non_mesure = True
            res["incidents"].append(f"{libelle} : coût non mesuré")
        depense = round(depense + (cout if cout is not None else reserve_passe), 4)
        res["cout_reserve_usd"] = depense
        p3.note_lancement(out, res, None)

        head = bp.git(["rev-parse", "HEAD"], clone)[1].strip()
        if bp.git(["merge-base", "--is-ancestor", avant, head], clone)[0] != 0:
            res["incidents"].append(f"{e['config']} : passe {passe} a réécrit l'historique ({avant[:12]} perdu)")
        annonce = p4.important(rapport)
        code_commite = p4.correctif_code(clone, avant)
        res["passes"] = passe
        res["detail_passes"].append({
            "passe": passe,
            "sha_avant": avant,
            "sha_apres": head,
            "correctif_code": code_commite,
            "important": annonce,
            "cout_usd": cout,
        })
        if res["incidents"]:
            break
        if annonce is None:
            res["notes"].append(
                f"passe {passe} : rapport illisible (pas de ligne « Important : N »)"
                + (", passe suivante lancée" if passe < plan["modeles"]["passes_max"] else "")
            )
        elif not (code_commite and annonce > 0):
            break
        depuis, avant = avant, head

    return depense, non_mesure


def finalise_couts(e: dict, out: Path, res: dict, non_mesure: bool) -> None:
    """Calcule cout_usd, cout_gemini_usd et cout_claude_usd, contrôle le global, puis consigne."""
    cout_global = bp.cout_appels(out)
    couts = res.get("couts") or {}
    gemini_vals: list[float | None] = []
    claude_vals: list[float | None] = []
    for cle in ("dev", "second_avis"):
        if cle in couts:
            gemini_vals.append(couts[cle])
    for cle in ("reviewer", "neon"):
        if cle in couts:
            gemini_vals.extend(couts[cle])
    if "opus" in couts:
        claude_vals.extend(couts["opus"])

    if not gemini_vals and not claude_vals:
        res["cout_gemini_usd"] = 0.0
        res["cout_claude_usd"] = 0.0
        res["cout_usd"] = 0.0
        res.pop("cout_reserve_usd", None)
    elif non_mesure or any(v is None for v in gemini_vals + claude_vals):
        res["cout_gemini_usd"] = (
            round(sum(v for v in gemini_vals if v is not None), 4)
            if not any(v is None for v in gemini_vals)
            else None
        )
        res["cout_claude_usd"] = (
            round(sum(v for v in claude_vals if v is not None), 4)
            if not any(v is None for v in claude_vals)
            else None
        )
        res["cout_usd"] = None
        if not any("coût non mesuré" in str(i) for i in res["incidents"]):
            res["incidents"].append(f"coût non mesuré (un rôle au moins), essai compté {cout_compte(e, res):.2f} $")
    else:
        g = round(sum(float(v) for v in gemini_vals), 4)
        c = round(sum(float(v) for v in claude_vals), 4)
        somme_roles = round(g + c, 4)
        if cout_global is None or abs(cout_global - somme_roles) > 0.01:
            res["cout_gemini_usd"] = g
            res["cout_claude_usd"] = c
            res["cout_usd"] = None
            res["incidents"].append(
                f"écart mesure globale ({cout_global}) vs somme par rôle ({somme_roles}), "
                f"essai compté {cout_compte(e, res):.2f} $"
            )
        else:
            res["cout_gemini_usd"] = g
            res["cout_claude_usd"] = c
            res["cout_usd"] = somme_roles
            res.pop("cout_reserve_usd", None)

    res.pop("non_mesure", None)
    journal_append(
        e["config"],
        "essai",
        "-",
        e["story"],
        e["essai"],
        res.get("code", 125),
        "; ".join(res["incidents"])[:300],
        res["cout_usd"],
        str(out / "mesure-appels" / "par-story.csv"),
    )
    res["a_rejouer"] = bool(res["incidents"])
    res.update(termine=True, fin=bp.maintenant())
    bp.ecrit_json(out / "resultat.json", res)


# ---------------------------------------------------------------- Étape 1 : R-AGY

def exec_ragy(e: dict, plan: dict, rac: Path, delai: int, sans_oracles: bool = False, report: dict | None = None) -> dict:
    """Chaîne entière 100 % Antigravity (dev Helium -> second-avis Helium -> reviewer Neon 1..3 passes)."""
    s, sid, k = plan["stories"][e["story"]], e["story"], e["essai"]
    out, clone = dossier_out(rac, e), dossier_clone(rac, e)
    res = {
        "id": e["id"],
        "etape": 1,
        "config": "R-AGY",
        "story": sid,
        "essai": k,
        "orchestrateur": "python (0 token LLM)",
        "passes": 0,
        "detail_passes": [],
        "couts": {},
        "incidents": [],
        "notes": [],
        "debut": bp.maintenant(),
    }
    ancien = bp.archive_rejeu(e, out, res, report)
    out.mkdir(parents=True, exist_ok=True)
    res["cout_reserve_usd"] = 0.0
    p3.note_lancement(out, res, 0.0)
    if ancien:
        bp.rmtree_force(clone)

    if not bp.clone_pret(clone):
        ok, msg = p3.cree_clone(bp.source(rac, s["depot"]), s["depot"], s["base"], s["tete"], clone, sync=not sans_oracles)
        if not ok:
            res["incidents"].append("clone : " + msg[:300])
            finalise_couts(e, out, res, False)
            return res
        (clone / ".git" / bp.SCHEMA_PRET).write_text(msg, encoding="utf-8")

    emp_avant = bp.empreinte(rac)
    depense, non_mesure = 0.0, False
    base = bp.git(["rev-parse", s["base"]], clone)[1].strip()
    spec_txt = (rac / "specs" / f"{sid}.md").read_text(encoding="utf-8")

    # 1. Développeur Helium
    consigne_dev = p3.consigne_dev(e, plan, rac)
    raison_fuite = p3.fuite({"consigne": consigne_dev, "spec": spec_txt}, sid)
    if raison_fuite:
        res["incidents"].append(f"R-AGY : entrée du dev refusée : {raison_fuite}")
        finalise_couts(e, out, res, False)
        return res

    res["cout_reserve_usd"] = plan["reserves"]["dev_helium"]
    p3.note_lancement(out, res, None)
    appel_dev, code_dev = exec_appel(
        plan, rac, e, "antigravity", "dev-story", "dev", consigne_dev,
        plan["modeles"]["dev"], delai, [rac / "specs"],
    )
    res["code"] = code_dev
    rap_dev = controle_appel_agy(e, plan, rac, res, appel_dev, code_dev, "dev", "dev Helium", [rac / "specs"])
    if code_dev not in (3, 64):
        cout_dev = mesure_sous_appel(out, "dev")
        res["couts"]["dev"] = cout_dev
        if cout_dev is None:
            non_mesure = True
            res["incidents"].append("dev Helium : coût non mesuré")
        depense = round(cout_dev if cout_dev is not None else plan["reserves"]["dev_helium"], 4)
        res["cout_reserve_usd"] = depense
        p3.note_lancement(out, res, None)

    sha_dev = bp.git(["rev-parse", "HEAD"], clone)[1].strip()
    res["sha_dev"] = sha_dev
    if not res["incidents"]:
        if sha_dev == base:
            res["incidents"].append("dev Helium : aucun commit (HEAD égal à la base)")
        elif bp.git(["merge-base", "--is-ancestor", base, sha_dev], clone)[0] != 0:
            res["incidents"].append("dev Helium : base non ancêtre du commit du dev")

    # 2. Second avis Helium (lecture seule, aveugle)
    exclus: list[str] = []
    constats = ""
    if not res["incidents"]:
        plafond = plan["plafonds"]["etape1"]
        prevu = round(engage_etape(rac, plan, 1) + depense + plan["reserves"]["avis_helium"], 4)
        if prevu > plafond:
            res["incidents"].append(f"R-AGY : plafond : second-avis non lancé ({prevu:.2f} $ > {plafond:.0f} $)")
        elif (raison := garde_commun() or garde_agy()):
            res["incidents"].append(f"R-AGY : garde-fou avant second-avis : {raison}")
        else:
            exclus = sorted({*p3.fichiers_revue(clone, s["base"], s["spec"]), *p3.specs_dev(clone, s["base"], s["spec"])})
            diff = p3.diff_neon(clone, s["base"], exclus)
            if not diff.strip():
                res["incidents"].append("R-AGY : diff vide après dev-story")
            else:
                entree_avis = rac / ENTREE_AVIS / out.name
                bp.rmtree_force(rac / ENTREE_AVIS)
                entree_avis.mkdir(parents=True, exist_ok=True)
                diff_f = entree_avis / "diff.patch"
                diff_f.write_text(diff, encoding="utf-8")
                try:
                    consigne_avis = consigne_second_avis(e, plan, rac, diff_f)
                    raison_fuite = p3.fuite({"consigne": consigne_avis, "diff": diff, "spec": spec_txt}, sid)
                    if raison_fuite:
                        res["incidents"].append(f"R-AGY : entrées du second-avis refusées : {raison_fuite}")
                    else:
                        res["cout_reserve_usd"] = round(depense + plan["reserves"]["avis_helium"], 4)
                        p3.note_lancement(out, res, None)
                        appel_avis, code_avis = exec_appel(
                            plan, rac, e, "antigravity", "second-avis", "second-avis", consigne_avis,
                            plan["modeles"]["second_avis"], delai, [rac / "specs", entree_avis],
                        )
                        res["code"] = code_avis
                        constats = controle_appel_agy(
                            e, plan, rac, res, appel_avis, code_avis, "second-avis",
                            "second-avis Helium", [rac / "specs", entree_avis],
                        )
                        if code_avis not in (3, 64):
                            cout_avis = mesure_sous_appel(out, "second-avis")
                            res["couts"]["second_avis"] = cout_avis
                            if cout_avis is None:
                                non_mesure = True
                                res["incidents"].append("second-avis Helium : coût non mesuré")
                            depense = round(depense + (cout_avis if cout_avis is not None else plan["reserves"]["avis_helium"]), 4)
                            res["cout_reserve_usd"] = depense
                            p3.note_lancement(out, res, None)
                        if bp.git(["rev-parse", "HEAD"], clone)[1].strip() != sha_dev:
                            res["incidents"].append("R-AGY : second-avis a modifié HEAD")
                finally:
                    bp.rmtree_force(entree_avis)

    # 3. Relecteur Neon (1 à 3 passes)
    if not res["incidents"]:
        depense, non_mesure = boucle_passes_reviewer(
            e, plan, rac, res, sha_dev, exclus, constats, rap_dev,
            "antigravity", plan["modeles"]["reviewer_agy"], delai, depense,
        )

    # 4. Commits par étape, oracles, empreinte, coûts
    controle_et_artefacts(e, plan, rac, res, sha_dev if sha_dev != base else base, sans_oracles)
    shas_etapes = [sha_dev] + [p["sha_apres"] for p in res["detail_passes"]]
    (out / "banc-shas.txt").write_text("\n".join(shas_etapes) + "\n", encoding="utf-8")
    etapes_doc = {
        "id": e["id"],
        "story": sid,
        "base": base,
        "sha_dev": sha_dev,
        "passes": res["detail_passes"],
        "head_apres": res.get("head_apres"),
    }
    res["etapes"] = etapes_doc
    bp.ecrit_json(out / "etapes.json", etapes_doc)

    emp_apres = bp.empreinte(rac)
    diffs = sorted(c for c in set(emp_avant) | set(emp_apres) if emp_avant.get(c) != emp_apres.get(c))
    if diffs:
        res["incidents"].append("ÉCRITURE HORS CLONE : " + "; ".join(diffs))

    finalise_couts(e, out, res, non_mesure)
    return res


# ---------------------------------------------------------------- Étape 2 : A2, A3, A1, A4

def source_prete(rac: Path, plan: dict, e: dict) -> tuple[Path | None, str, str, str | None]:
    """(clone_source, head_source, sha_depart, erreur) pour un essai d'étape 2."""
    src = par_id(plan)[e["source"]]
    clone_src = dossier_clone(rac, src)
    r = resultat(rac, src)
    if not r.get("termine") or not (clone_src / ".git").exists():
        return None, "", "", f"source {src['id']} absente ou non terminée"
    if src["config"] != "R0" and r.get("a_rejouer"):
        return None, "", "", f"source {src['id']} à rejouer"
    head = bp.git(["rev-parse", "HEAD"], clone_src)[1].strip()
    if not head or head != r.get("head_apres"):
        return None, "", "", f"source {src['id']} : HEAD {head[:12]} != livré consigné"

    cfg = e["config"]
    if cfg in ("A2", "A3"):
        return clone_src, head, head, None
    if cfg == "A1":
        etapes = bp.lit_json(dossier_out(rac, src) / "etapes.json")
        sha_dev = etapes.get("sha_dev") or r.get("sha_dev") or ""
        avis_f = dossier_out(rac, src) / "second-avis" / "rapport.md"
        if not sha_dev or bp.git(["merge-base", "--is-ancestor", sha_dev, head], clone_src)[0] != 0:
            return None, "", "", f"source {src['id']} : sha_dev absent ou non ancêtre"
        if not avis_f.is_file() or not avis_f.read_text(encoding="utf-8", errors="replace").strip():
            return None, "", "", f"source {src['id']} : second-avis/rapport.md absent ou vide"
        return clone_src, head, sha_dev, None
    # A4 : réutilise p4.depart_m9 (premier SHA de banc-shas.txt de R0)
    sha_dev, err = p4.depart_m9(rac, plan, src, head)
    if err:
        return None, "", "", err
    return clone_src, head, sha_dev, None


def exec_etape2(
    e: dict,
    plan: dict,
    rac: Path,
    clone_src: Path,
    head_src: str,
    depart: str,
    delai: int,
    sync: bool = True,
    sans_oracles: bool = False,
    sans_quota: bool = False,
    report: dict | None = None,
) -> dict:
    """Exécute un essai A1, A2, A3 ou A4 dans un clone purgé issu du commit de départ."""
    s, sid, k, cfg = plan["stories"][e["story"]], e["story"], e["essai"], e["config"]
    out, clone = dossier_out(rac, e), dossier_clone(rac, e)
    res = {
        "id": e["id"],
        "etape": 2,
        "config": cfg,
        "story": sid,
        "essai": k,
        "source": e["source"],
        "head_source": head_src,
        "sha_depart": depart,
        "passes": 0,
        "detail_passes": [],
        "couts": {},
        "incidents": [],
        "notes": [],
        "debut": bp.maintenant(),
    }
    ancien = bp.archive_rejeu(e, out, res, report)
    out.mkdir(parents=True, exist_ok=True)
    res["cout_reserve_usd"] = 0.0
    p3.note_lancement(out, res, 0.0)
    if ancien:
        bp.rmtree_force(clone)

    avant_src, emp_avant = p3.etat_source(clone_src), bp.empreinte(rac)
    depense, non_mesure = 0.0, False

    ok, msg = p3.cree_clone(clone_src, s["depot"], s["base"], s["tete"], clone, livre=depart, sync=sync)
    if not ok:
        res["incidents"].append("clone : " + msg[:300])
    elif depart != head_src and bp.git(["cat-file", "-e", head_src], clone)[0] == 0:
        bp.rmtree_force(clone)
        res["incidents"].append(f"{cfg} : la suite de {e['source']} est encore lisible dans le clone, aucun appel")
    elif sync and s["depot"] in bp.ORACLES and not bp.venv_pret(clone):
        res["incidents"].append("clone sans venv garni")
    elif p3.venv_importe(clone, clone_src):
        res["incidents"].append(f"{cfg} : le venv du clone importe le clone source")
    else:
        exclus = sorted({*p3.fichiers_revue(clone, s["base"], s["spec"]), *p3.specs_dev(clone, s["base"], s["spec"])})
        if cfg in ("A2", "A3"):
            harnais = "claude" if cfg == "A2" else "antigravity"
            modele = plan["modeles"]["reviewer_claude"] if cfg == "A2" else plan["modeles"]["reviewer_agy"]
            reserve_p = plan["reserves"]["passe_opus"] if cfg == "A2" else plan["reserves"]["passe_neon"]
            sous = "opus-1" if cfg == "A2" else "neon-1"
            libelle = "Opus (A2)" if cfg == "A2" else "Neon témoin (A3)"
            consigne = consigne_passe_supp(e, plan, rac, exclus, harnais)
            res["cout_reserve_usd"] = reserve_p
            p3.note_lancement(out, res, None)
            appel, code = exec_appel(plan, rac, e, harnais, "reviewer", sous, consigne, modele, delai, [rac / "specs"])
            res["code"] = code
            if harnais == "claude":
                if code in (3, 64):
                    res["incidents"].append(f"{cfg} : {libelle} : non lancé (code {code} : {appel.get('incident')})")
                else:
                    rapport = controle_appel_claude(e, plan, rac, res, appel, code, sous, libelle)
                    cout = mesure_sous_appel(out, sous)
                    res["couts"]["opus"] = [cout]
                    if cout is None:
                        non_mesure = True
                        res["incidents"].append(f"{libelle} : coût non mesuré")
                    depense = cout if cout is not None else reserve_p
                    res["cout_reserve_usd"] = round(depense, 4)
                    p3.note_lancement(out, res, None)
                    head = bp.git(["rev-parse", "HEAD"], clone)[1].strip()
                    res["passes"] = 1
                    res["detail_passes"].append({
                        "passe": 1, "sha_avant": depart, "sha_apres": head,
                        "correctif_code": p4.correctif_code(clone, depart),
                        "important": p4.important(rapport), "cout_usd": cout,
                    })
            else:
                rapport = controle_appel_agy(e, plan, rac, res, appel, code, sous, libelle, [rac / "specs"])
                if code not in (3, 64):
                    cout = mesure_sous_appel(out, sous)
                    res["couts"]["neon"] = [cout]
                    if cout is None:
                        non_mesure = True
                        res["incidents"].append(f"{libelle} : coût non mesuré")
                    depense = cout if cout is not None else reserve_p
                    res["cout_reserve_usd"] = round(depense, 4)
                    p3.note_lancement(out, res, None)
                    head = bp.git(["rev-parse", "HEAD"], clone)[1].strip()
                    res["passes"] = 1
                    res["detail_passes"].append({
                        "passe": 1, "sha_avant": depart, "sha_apres": head,
                        "correctif_code": p4.correctif_code(clone, depart),
                        "important": p4.important(rapport), "cout_usd": cout,
                    })
            controle_et_artefacts(e, plan, rac, res, depart, sans_oracles)

        elif cfg == "A1":
            src_out = dossier_out(rac, par_id(plan)[e["source"]])
            constats = p3.lit_rapport(src_out / "second-avis" / "rapport.md")
            points_dev = p3.lit_rapport(src_out / "dev" / "rapport.md")
            if "verite-terrain" in (constats + points_dev).lower() or p3.LIGNE_REVUE.search(constats):
                res["incidents"].append("A1 : avis Helium réutilisé contient verite-terrain ou une revue")
            else:
                depense, non_mesure = boucle_passes_reviewer(
                    e, plan, rac, res, depart, exclus, constats, points_dev,
                    "claude", plan["modeles"]["reviewer_claude"], delai, 0.0, sans_quota=sans_quota,
                )
                controle_et_artefacts(e, plan, rac, res, depart, sans_oracles)

        elif cfg == "A4":
            spec_txt = (rac / "specs" / f"{sid}.md").read_text(encoding="utf-8")
            diff = p3.diff_neon(clone, s["base"], exclus)
            if not diff.strip():
                res["incidents"].append("A4 : diff vide sur le code du dev R0")
            else:
                entree_avis = rac / ENTREE_AVIS / out.name
                bp.rmtree_force(rac / ENTREE_AVIS)
                entree_avis.mkdir(parents=True, exist_ok=True)
                diff_f = entree_avis / "diff.patch"
                diff_f.write_text(diff, encoding="utf-8")
                try:
                    consigne_avis = consigne_second_avis(e, plan, rac, diff_f)
                    raison_fuite = p3.fuite({"consigne": consigne_avis, "diff": diff, "spec": spec_txt}, sid)
                    if raison_fuite:
                        res["incidents"].append(f"A4 : entrées du second-avis refusées : {raison_fuite}")
                    else:
                        # Clone aveugle pendant second-avis (cache les specs éventuelles du dev R0, comme M9)
                        constats = ""
                        try:
                            raison_c = p3.cache_revue(clone, s["base"], s["tete"], exclus, out / p3.GIT_COMPLET)
                            if raison_c:
                                res["incidents"].append(f"A4 : clone aveugle impossible : {raison_c}")
                            else:
                                res["cout_reserve_usd"] = plan["reserves"]["avis_helium"]
                                p3.note_lancement(out, res, None)
                                appel_a, code_a = exec_appel(
                                    plan, rac, e, "antigravity", "second-avis", "second-avis", consigne_avis,
                                    plan["modeles"]["second_avis"], delai, [rac / "specs", entree_avis],
                                )
                                res["code"] = code_a
                                constats = controle_appel_agy(
                                    e, plan, rac, res, appel_a, code_a, "second-avis",
                                    "second-avis Helium (A4)", [rac / "specs", entree_avis],
                                )
                                if code_a not in (3, 64):
                                    cout_a = mesure_sous_appel(out, "second-avis")
                                    res["couts"]["second_avis"] = cout_a
                                    if cout_a is None:
                                        non_mesure = True
                                        res["incidents"].append("second-avis Helium (A4) : coût non mesuré")
                                    depense = cout_a if cout_a is not None else plan["reserves"]["avis_helium"]
                                    res["cout_reserve_usd"] = round(depense, 4)
                                    p3.note_lancement(out, res, None)
                        finally:
                            raison_r = p3.rend_git(clone, out / p3.GIT_COMPLET)
                        if raison_r:
                            res["incidents"].append(f"A4 : remise de .git après second-avis : {raison_r}")

                        if not res["incidents"]:
                            points_dev = p4.POINTS_DEV.get((sid, k), "")
                            depense, non_mesure = boucle_passes_reviewer(
                                e, plan, rac, res, depart, exclus, constats, points_dev,
                                "antigravity", plan["modeles"]["reviewer_agy"], delai, depense,
                            )
                            controle_et_artefacts(e, plan, rac, res, depart, sans_oracles)
                finally:
                    bp.rmtree_force(entree_avis)

    emp_apres = bp.empreinte(rac)
    diffs = sorted(c for c in set(emp_avant) | set(emp_apres) if emp_avant.get(c) != emp_apres.get(c))
    if diffs:
        res["incidents"].append("ÉCRITURE HORS CLONE : " + "; ".join(diffs))
    if p3.etat_source(clone_src) != avant_src:
        res["incidents"].append(f"{cfg} : clone source {e['source']} modifié (HEAD ou git status)")

    finalise_couts(e, out, res, non_mesure)
    return res


# ---------------------------------------------------------------- lanceurs étape 1 et étape 2

def jouer_etape1(plan: dict, rac: Path, only=None, rejouer=False, delai=None, sans_oracles=False) -> int:
    essais = plan["etape1"]
    inconnus = sorted(set(only or []) - {e["id"] for e in essais})
    if inconnus:
        print("--only : identifiants étape 1 inconnus (ex. RAGY/usine-6-12/e1) :", ", ".join(inconnus))
        return 64
    if [sid for sid in plan["stories"] if not (rac / "specs" / f"{sid}.md").is_file()]:
        print("ARRÊT : specs absentes : lancer `prep` d'abord")
        return 3

    echecs, de_suite = 0, 0
    with maintien_eveille():
        for e in essais:
            if only and e["id"] not in only:
                continue
            if not a_jouer(rac, e, rejouer):
                a_revoir = resultat(rac, e).get("a_rejouer")
                echecs += bool(a_revoir)
                print(
                    f"SAUTÉ {e['id']} : en échec, à soumettre à Anaël (--rejouer)"
                    if a_revoir
                    else f"déjà joué : {e['id']}"
                )
                continue
            raison = garde_essai(plan, rac, e)
            if raison:
                print("ARRÊT :", raison)
                return 3
            print(f"[{bp.maintenant()}] DÉBUT {e['id']}", flush=True)
            report: dict = {}
            try:
                r = exec_ragy(e, plan, rac, delai or plan["modeles"]["time_limit_agy"], sans_oracles, report)
            except Exception as ex:  # noqa: BLE001
                r = bp.essai_en_echec(e, rac, ex, report)
            print(
                f"[{bp.maintenant()}] FIN {e['id']} code={r.get('code')} coût={r.get('cout_usd')} "
                f"passes={r.get('passes')} incidents={r['incidents']}",
                flush=True,
            )
            echecs += bool(r["incidents"])
            if any(": plafond :" in str(i) for i in r["incidents"]):
                print("ARRÊT : plafond étape 1 atteint pendant l'essai. Prévenir Anaël.")
                return 3
            de_suite = de_suite + 1 if r["incidents"] else 0
            if de_suite >= cr.ECHECS_DE_SUITE:
                print(f"ARRÊT : {cr.ECHECS_DE_SUITE} essais en échec de suite.")
                return 3
    if echecs:
        print(f"{echecs} essai(s) étape 1 en échec : vérifier out/*/resultat.json.")
        return 1
    print("ÉTAPE 1 TERMINÉE")
    return 0


def jouer_etape2(
    plan: dict,
    rac: Path,
    configs=None,
    only=None,
    rejouer=False,
    delai=None,
    sync=True,
    sans_oracles=False,
    sans_quota=False,
) -> int:
    essais = plan["etape2"]
    if configs:
        inconnues = sorted(set(configs) - set(CONFIGS_ETAPE2))
        if inconnues:
            print("--configs : valeurs admises A2, A3, A1, A4 ; inconnu :", ", ".join(inconnues))
            return 64
        essais = [e for e in essais if e["config"] in configs]
    if only:
        inconnus = sorted(set(only) - {e["id"] for e in plan["etape2"]})
        if inconnus:
            print("--only : identifiants étape 2 inconnus (ex. A2/usine-6-12/e1) :", ", ".join(inconnus))
            return 64
        essais = [e for e in essais if e["id"] in only]
    if [sid for sid in plan["stories"] if not (rac / "specs" / f"{sid}.md").is_file()]:
        print("ARRÊT : specs absentes : lancer `prep` d'abord")
        return 3

    echecs, de_suite = 0, 0
    with maintien_eveille():
        for e in essais:
            if not a_jouer(rac, e, rejouer):
                a_revoir = resultat(rac, e).get("a_rejouer")
                echecs += bool(a_revoir)
                print(
                    f"SAUTÉ {e['id']} : en échec, à soumettre à Anaël (--rejouer)"
                    if a_revoir
                    else f"déjà joué : {e['id']}"
                )
                continue
            clone_src, head_src, depart, err_src = source_prete(rac, plan, e)
            if err_src or clone_src is None:
                echecs += 1
                print(f"SAUTÉ {e['id']} : {err_src}")
                continue
            raison = garde_essai(plan, rac, e, sans_quota=sans_quota)
            if raison:
                print("ARRÊT :", raison)
                return 3
            print(f"[{bp.maintenant()}] DÉBUT {e['id']}", flush=True)
            report: dict = {}
            try:
                r = exec_etape2(
                    e, plan, rac, clone_src, head_src, depart,
                    delai or plan["modeles"]["time_limit_agy"], sync, sans_oracles, sans_quota, report,
                )
            except Exception as ex:  # noqa: BLE001
                r = bp.essai_en_echec(e, rac, ex, report)
            print(
                f"[{bp.maintenant()}] FIN {e['id']} code={r.get('code')} coût={r.get('cout_usd')} "
                f"(Claude={r.get('cout_claude_usd')}, Gemini={r.get('cout_gemini_usd')}) "
                f"incidents={r['incidents']}",
                flush=True,
            )
            echecs += bool(r["incidents"])
            if any(": plafond :" in str(i) for i in r["incidents"]):
                print("ARRÊT : plafond étape 2 atteint pendant l'essai. Prévenir Anaël.")
                return 3
            de_suite = de_suite + 1 if r["incidents"] else 0
            if de_suite >= cr.ECHECS_DE_SUITE:
                print(f"ARRÊT : {cr.ECHECS_DE_SUITE} essais en échec de suite.")
                return 3
    if echecs:
        print(f"{echecs} essai(s) étape 2 en échec ou sauté(s) : vérifier out/*/resultat.json.")
        return 1
    print("ÉTAPE 2 TERMINÉE")
    return 0


# ---------------------------------------------------------------- juge DeepSeek (Vibe)

def livre_pret(rac: Path, x: dict, demande: bool) -> tuple[str, str | None]:
    r, clone = resultat(rac, x), dossier_clone(rac, x)
    if not r.get("termine") or not (clone / ".git").exists():
        return "", "livré absent"
    if r.get("a_rejouer") and not demande:
        return "", "essai à rejouer ou non retenu (le juger quand même : --only)"
    head = bp.git(["rev-parse", "HEAD"], clone)[1].strip()
    if not head or head != r.get("head_apres"):
        return "", f"HEAD {head[:12] or 'illisible'} différent du livré consigné {str(r.get('head_apres'))[:12]}"
    return head, None


def joue_jugement(plan: dict, rac: Path, x: dict, head: str, alias: str, delai: int, sync: bool) -> dict:
    s, nom = plan["stories"][x["story"]], nom_juge(plan, rac, x["id"], creer=True)
    h = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    d, clone, entree = rac / "juge" / nom, rac / p3.CLONES_JUGE / nom, rac / cr.ENTREES / nom
    appel_d = d / f"appel-{h}"
    source = dossier_clone(rac, x)
    avant = p3.etat_source(source)
    donnees = {
        "id": x["id"],
        "etape": x["etape"],
        "config": x["config"],
        "story": x["story"],
        "essai": x["essai"],
        "head": head,
        "total_cost_usd": 0.0,
        "erreur": "",
        "isolement": False,
        "result": "",
        "incidents": [],
    }
    code = 125
    echec = d / "out" / f"echec-{h}.json"
    try:
        ok, msg = p3.cree_clone(source, s["depot"], s["base"], s["tete"], clone, livre=head, sync=sync)
        diff = bp.git(["diff", f"{s['base']}..HEAD"], clone)[1] if ok else ""
        if not ok:
            donnees["erreur"] = "clone du juge : " + msg[:300]
        elif not diff.strip():
            donnees["erreur"] = "diff vide"
        elif sync and not bp.venv_pret(clone):
            donnees["erreur"] = "clone du juge sans venv garni"
        else:
            bp.rmtree_force(entree.parent)
            entree.mkdir(parents=True)
            appel_d.mkdir(parents=True)
            shutil.copyfile(cr.CONSIGNE, entree / cr.CONSIGNE.name)
            (entree / "diff.patch").write_text(diff, encoding="utf-8")
            spec = (rac / "specs" / f"{x['story']}.md").read_text(encoding="utf-8")
            (entree / "spec-et-fiches.md").write_text(bp.spec_et_fiches(spec, x["story"]), encoding="utf-8")
            (appel_d / "consigne.md").write_text(cr.consigne({"worktree": bp.chemin_posix(clone)}, entree), encoding="utf-8")
            donnees["total_cost_usd"] = None
            bp.ecrit_json(echec, {**donnees, "erreur": "jugement interrompu"})
            cmd = p3.commande_juge(plan, x, clone, appel_d, alias, delai)
            with open(appel_d / "lancer_role.out", "wb") as f:
                try:
                    rc = subprocess.run(
                        cmd, cwd=bp.KIT, env=p3.env_juge(), stdin=subprocess.DEVNULL,
                        stdout=f, stderr=subprocess.STDOUT, timeout=delai + 900,
                    ).returncode
                except subprocess.TimeoutExpired:
                    rc = 124
            a = bp.lit_json(appel_d / "appel.json")
            code = a.get("code", rc)
            rapport = appel_d / "rapport.md"
            texte = rapport.read_text(encoding="utf-8", errors="replace") if rapport.is_file() else ""
            sessions = p3.sessions_appel(a)
            modeles = sorted({
                str(((bp.lit_json(p / "meta.json").get("config")) or {}).get("model_name") or "")
                for p in sessions
            } - {""})
            cout = bp.cout_appels(appel_d) or None
            if code in (3, 64) and not sessions:
                cout = 0.0
            outils = [o for p in sessions for o in p3.outils_vibe(p)]
            zones = [*zones_controle(plan, rac), ("autre session", p3.racine_vibe())]
            acces = p3.acces_interdits(outils, zones, [clone, entree, *sessions], clone)
            if not a:
                donnees["erreur"] = f"appel.json absent (rc {rc})"
            elif code not in (0, 4):
                donnees["erreur"] = f"lancer_role code {code} : {a.get('incident')}"
            elif not texte.strip():
                donnees["erreur"] = "rapport vide"
            elif acces:
                donnees.update(erreur="isolement du juge : " + p3.resume(acces), isolement=True)
            elif not outils:
                donnees.update(
                    erreur="isolement du juge : aucun outil lu dans sa session, accès non contrôlés",
                    isolement=True,
                )
            elif modeles != [plan["juge"]["modele"]]:
                donnees["erreur"] = f"modèle réel {', '.join(modeles) or 'inconnu'} au lieu de {plan['juge']['modele']}"
            if code == 4:
                donnees["incidents"].append("écriture dans le clone du juge")
            if cout is None:
                donnees["incidents"].append(f"coût non mesuré (compté {plan['juge']['max_price']:.0f} $)")
            donnees.update(
                total_cost_usd=cout, result=texte, modeles_reels=modeles,
                outil=f"vibe {a.get('version_cli')}", duree_s=a.get("duree_s"), appel=appel_d.name,
            )
    except Exception as ex:  # noqa: BLE001
        donnees["erreur"] = f"exception du pilote : {type(ex).__name__}: {bp.masquer(str(ex))[:300]}"
    finally:
        bp.rmtree_force(clone)
        bp.rmtree_force(entree)
    if p3.etat_source(source) != avant:
        donnees["incidents"].append("clone d'origine du livré modifié pendant le jugement")
    fichier = echec if donnees["erreur"] else d / "out" / "jugement.json"
    bp.ecrit_json(fichier, donnees)
    if fichier != echec:
        echec.unlink(missing_ok=True)
    journal_append(
        x["config"], "juge", plan["juge"]["harnais"], x["story"], x["essai"], code,
        "; ".join(t for t in [donnees["erreur"], *donnees["incidents"]] if t)[:300],
        donnees["total_cost_usd"], str(fichier),
    )
    return donnees


def juger(plan: dict, rac: Path, etape="toutes", only=None, rejouer=False, delai=None, sync=True) -> int:
    livres = {x["id"]: x for x in tous_essais(plan)}
    inconnus = sorted(set(only or []) - set(livres))
    if inconnus:
        print("--only : identifiants inconnus :", ", ".join(inconnus))
        return 64
    raison = p3.agents_differents(plan) or garde_commun()
    alias = p3.alias_juge(plan)
    if raison is None and alias is None:
        raison = f"Vibe : modèle {plan['juge']['modele']}/{plan['juge']['effort']} absent de config.toml"
    if raison is None and shutil.which(plan["juge"]["harnais"]) is None:
        raison = "vibe absent du PATH"
    if raison is None and [sid for sid in plan["stories"] if not (rac / "specs" / f"{sid}.md").is_file()]:
        raison = "specs absentes : lancer `prep` d'abord"
    if raison:
        print("ARRÊT :", raison)
        return 3

    corr = correspondance_juge(plan, rac, creer=True)
    ordre_e1 = [cid for nom, cid in corr.items() if nom.startswith("J1-")]
    ordre_e2 = [cid for nom, cid in corr.items() if nom.startswith("J2-")]
    if etape == "1":
        ordre = ordre_e1
    elif etape == "2":
        ordre = ordre_e2
    else:
        ordre = ordre_e1 + ordre_e2

    bp.rmtree_force(rac / p3.CLONES_JUGE)
    echecs, de_suite = 0, 0
    with maintien_eveille():
        for cid in ordre:
            if only and cid not in only:
                continue
            x = livres[cid]
            sortie = rac / "juge" / nom_juge(plan, rac, cid) / "out"
            head, raison_l = livre_pret(rac, x, demande=bool(only))
            if raison_l:
                print(f"SAUTÉ {cid} : {raison_l}")
                continue
            fait = sortie / "jugement.json"
            if fait.exists() and not rejouer and bp.lit_json(fait).get("head") == head:
                print("déjà jugé :", cid)
                continue
            ecartes = [
                p for p in sortie.glob("echec-*.json")
                if bp.lit_json(p).get("isolement") and bp.lit_json(p).get("head") == head
            ]
            if len(ecartes) > p3.REJEUX_ISOLEMENT and not rejouer:
                print(f"SAUTÉ {cid} : {len(ecartes)} jugements écartés pour isolement (--rejouer)")
                echecs += 1
                continue
            et = x["etape"]
            raison_g = garde_commun()
            if raison_g:
                print("ARRÊT :", raison_g)
                return 3
            paye, plafond = engage_etape(rac, plan, et), plan["plafonds"][f"etape{et}"]
            if paye + plan["juge"]["max_price"] > plafond:
                print(f"ARRÊT : plafond étape {et} ({plafond:.0f} $) : {paye:.2f} $ engagés + {plan['juge']['max_price']:.0f} $ juge.")
                return 3
            if fait.exists():
                fait.rename(sortie / f"ancien-{datetime.now():%Y%m%d-%H%M%S-%f}.json")
            print(f"[{bp.maintenant()}] DÉBUT jugement {cid}", flush=True)
            r = joue_jugement(plan, rac, x, head, alias, delai or plan["juge"]["time_limit"], sync)
            print(
                f"[{bp.maintenant()}] FIN jugement {cid} coût={r['total_cost_usd']} "
                f"{'ÉCHEC ' + r['erreur'] if r['erreur'] else 'ok'}",
                flush=True,
            )
            echecs += bool(r["erreur"])
            de_suite = de_suite + 1 if r["erreur"] else 0
            if de_suite >= cr.ECHECS_DE_SUITE:
                print(f"ARRÊT : {cr.ECHECS_DE_SUITE} jugements en échec de suite.")
                return 3
    if echecs:
        print(f"{echecs} jugement(s) en échec ou sauté(s).")
        return 1
    print("JUGEMENTS TERMINÉS")
    return 0


# ---------------------------------------------------------------- aveugle A2 vs A3

def aveugle_a2_a3(plan: dict, rac: Path) -> Path:
    """Produit les diffs de la passe ajoutée (head_ragy..head_apres) sous noms neutres pour A2 vs A3.

    Exclut les essais annulés/à rejouer et supprime les anciens `.patch` périmés sans toucher la correspondance.
    """
    dossier = rac / "bilan" / "aveugle-a2-a3"
    dossier.mkdir(parents=True, exist_ok=True)
    corr = correspondance_a2_a3(plan, rac, creer=True)
    for ancien_patch in dossier.glob("P-*.patch"):
        ancien_patch.unlink(missing_ok=True)
    index = par_id(plan)
    lignes_grille = []
    for nom, info in corr.items():
        cid = info["id"]
        e = index[cid]
        r = resultat(rac, e)
        clone = dossier_clone(rac, e)
        if not r.get("termine") or not (clone / ".git").exists():
            continue
        if r.get("a_rejouer"):
            print(f"SAUTÉ {nom} : essai annulé ou à rejouer")
            continue
        depart = r.get("sha_depart") or ""
        head = r.get("head_apres") or ""
        head_reel = bp.git(["rev-parse", "HEAD"], clone)[1].strip()
        if not depart or not head or head_reel != head or bp.git(["merge-base", "--is-ancestor", depart, head], clone)[0] != 0:
            print(f"SAUTÉ {nom} : historique ou HEAD incohérent")
            continue
        s = plan["stories"][e["story"]]
        exclus = sorted({*p3.fichiers_revue(clone, s["base"], s["spec"]), *p3.specs_dev(clone, s["base"], s["spec"])})
        diff = bp.git(
            ["diff", "--no-renames", f"{depart}..{head}", "--", ".", *(f":(exclude,literal){n}" for n in exclus)],
            clone,
        )[1]
        contenu = (
            f"# Paquet aveugle {nom} — story {e['story']}\n"
            f"# Diff de la seule passe ajoutée (hors fichiers de spec/revue et messages de commit)\n\n"
            + (diff if diff.strip() else "(aucun changement de code dans cette passe)\n")
        )
        (dossier / f"{nom}.patch").write_text(contenu, encoding="utf-8")
        lignes_grille.append([nom, e["story"], "", "", "", ""])
    with open(dossier / "grille-compte.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["paquet", "story", "defauts_medium_plus_corriges", "regressions", "score_net", "notes"])
        w.writerows(lignes_grille)
    print(f"paquets aveugles A2/A3 : {len(lignes_grille)} écrits dans {bp.masquer(dossier)}")
    return dossier


# ---------------------------------------------------------------- verifier-poste, prep, statut, bilan

def verifier_poste(plan: dict, rac: Path) -> list[str]:
    manque = bp.verifier_poste(rac)
    exe = cr.exe_agy()
    if exe is None:
        manque.append("agy absent (obligatoire pour R-AGY, A3 et A4)")
    else:
        restes, raison_g = cr.quota_gemini(exe)
        print(f"quota Gemini : {restes if restes else raison_g}")
        if raison_g:
            manque.append(raison_g)
    raison_a = p3.agents_differents(plan)
    print("agents Claude installés :", raison_a or "identiques à R0")
    if raison_a:
        manque.append(raison_a)
    ac = sur_secteur()
    if ac is not None:
        print("alimentation :", "secteur" if ac else "BATTERIE")
        if not ac:
            manque.append("PC sur batterie : brancher sur secteur")
    if not p3.role_sait_lancer_agy():
        manque.append("lancer_role.py ne sait pas lancer antigravity")
    for role_m in ("dev", "second_avis", "reviewer_agy"):
        try:
            lr.modele_agy(plan["modeles"][role_m], None)
        except lr.ErreurUsage as ex:
            manque.append(f"modèle {role_m} invalide : {ex}")
    return manque


def prep(plan: dict, rac: Path, sync: bool = True) -> int:
    print("racine :", bp.masquer(rac))
    absents = bp.prep_sources(plan, rac)
    if absents:
        print("ARRÊT : entrées absentes de GitHub, rien n'est préparé :")
        for a in absents:
            print(" -", a)
        return 2
    for nom in DOSSIERS:
        (rac / nom).mkdir(parents=True, exist_ok=True)
    for sid in plan["stories"]:
        print("spec :", bp.masquer(bp.prep_spec(plan, rac, sid)))
    correspondance_juge(plan, rac, creer=True)
    correspondance_a2_a3(plan, rac, creer=True)
    echecs = 0
    for e in plan["etape1"]:
        s, clone = plan["stories"][e["story"]], dossier_clone(rac, e)
        if bp.clone_pret(clone):
            print("clone déjà prêt :", e["clone"])
            continue
        if resultat(rac, e):
            print("clone d'un essai joué, gardé :", e["clone"])
            continue
        ok, msg = p3.cree_clone(bp.source(rac, s["depot"]), s["depot"], s["base"], s["tete"], clone, sync=sync)
        if ok:
            (clone / ".git" / bp.SCHEMA_PRET).write_text(msg, encoding="utf-8")
        echecs += not ok
        print("clone", e["clone"], "OK" if ok else "ÉCHEC " + msg[:200], flush=True)
    for x in plan["r0"]:
        if x["story"] != plan.get("story_a4", STORY_A4):
            continue
        head, err = p3.livre_pret(rac, x, demande=False)
        if not err:
            _, err = p4.depart_m9(rac, plan, x, head)
        if err:
            print(f"AVIS {x['id']} (pour A4) : {err}")
    return 1 if echecs else 0


def cout_dev_r0(x: dict) -> float | None:
    """Coût du rôle dev-story (Sonnet) d'un essai R0, lu dans ses transcriptions de P2."""
    appel = bp.lit_json(bp.racine(2) / "out" / x["id"].replace("/", "__") / "orchestrateur" / "appel.json")
    total, vu = 0.0, False
    for p in sorted(set(p3.transcriptions_claude(appel))):
        if not p.name.startswith("agent-"):
            continue
        role = str(bp.lit_json(p.with_suffix(".meta.json")).get("agentType") or "").removeprefix("agent-cost-kit:")
        if not role:
            return None
        if role != "dev-story":
            continue
        try:
            c = p3.mc.couts(p3.mc.appels(p), strict_prix=False)
        except (OSError, ValueError, KeyError):
            return None
        if c["non_chiffres"]["appels"] or not c["cout"]:
            return None
        total += c["cout"]
        vu = True
    return round(total, 4) if vu else None


def _somme(a, b):
    return None if a is None or b is None else round(a + b, 4)


def _fmt_liste(vals: list) -> str:
    return " ".join("inconnu" if v is None else f"{v:.4f}" for v in vals)


def statut(plan: dict, rac: Path) -> None:
    for titre, etape, essais in (("Étape 1 (R-AGY)", 1, plan["etape1"]), ("Étape 2 (A2, A3, A1, A4)", 2, plan["etape2"])):
        print(f"=== {titre} ===")
        somme_c, somme_g = 0.0, 0.0
        for e in essais:
            r = resultat(rac, e)
            etat = "non joué" if not r else ("à rejouer" if r.get("a_rejouer") else "fait")
            j = bp.lit_json(rac / "juge" / nom_juge(plan, rac, e["id"]) / "out" / "jugement.json")
            jug = "non jugé" if not j else ("jugé" if j.get("head") == r.get("head_apres") else "périmé")
            if isinstance(r.get("cout_claude_usd"), (int, float)):
                somme_c += r["cout_claude_usd"]
            if isinstance(r.get("cout_gemini_usd"), (int, float)):
                somme_g += r["cout_gemini_usd"]
            print(
                f"{e['id']:26s} {etat:10s} coût={r.get('cout_usd')} "
                f"(C={r.get('cout_claude_usd')}, G={r.get('cout_gemini_usd')}) "
                f"passes={r.get('passes')} inc={len(r.get('incidents', []))} {jug}"
            )
        plaf = plan["plafonds"][f"etape{etape}"]
        juge_c = cout_juge_etape(rac, plan, etape)
        print(
            f"engagé étape {etape} : {engage_etape(rac, plan, etape):.2f} $ / {plaf:.0f} $ "
            f"(Claude {somme_c:.2f} $, Gemini {somme_g:.2f} $, juge Vibe {juge_c:.2f} $)"
        )


def bilan(plan: dict, rac: Path) -> tuple[Path, Path]:
    """Écrit bilan/bilan-e1.csv et bilan/bilan-e2.csv avec ventilation Claude / Gemini / Vibe."""
    d = rac / "bilan"
    d.mkdir(parents=True, exist_ok=True)
    r0_res = {x["id"]: resultat(rac, x) for x in plan["r0"]}
    r0_dev = {x["id"]: cout_dev_r0(x) for x in plan["r0"]}
    ragy_res = {x["id"]: resultat(rac, x) for x in plan["etape1"]}

    p1 = d / "bilan-e1.csv"
    with open(p1, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow([
            "config", "story", "essai", "cout_usd", "cout_gemini_usd", "cout_claude_usd",
            "cout_dev", "cout_second_avis", "cout_reviewer_par_passe", "passes",
            "sha_dev", "head_apres", "oracles_rc", "code", "incidents", "jugement",
            "cout_juge_vibe", "rejeux", "cout_rejeux",
        ])
        for e in sorted(plan["etape1"], key=lambda y: (y["story"], y["essai"])):
            r = ragy_res[e["id"]]
            couts = r.get("couts") or {}
            sortie = rac / "juge" / nom_juge(plan, rac, e["id"]) / "out"
            j = bp.lit_json(sortie / "jugement.json")
            if j and j.get("head") != r.get("head_apres"):
                j = {}
            w.writerow([
                e["config"], e["story"], e["essai"],
                "inconnu" if r and r.get("cout_usd") is None else r.get("cout_usd"),
                r.get("cout_gemini_usd"), r.get("cout_claude_usd"),
                couts.get("dev"), couts.get("second_avis"), _fmt_liste(couts.get("reviewer") or []),
                r.get("passes"), r.get("sha_dev"), r.get("head_apres"),
                r.get("oracles_rc"), r.get("code"), " | ".join(r.get("incidents", [])),
                bp.masquer(sortie / "jugement.json") if j else "", j.get("total_cost_usd"),
                r.get("rejeux") or 0, r.get("rejeux_precedents") or 0,
            ])

    p2 = d / "bilan-e2.csv"
    with open(p2, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow([
            "config", "story", "essai", "source", "cout_incremental_usd",
            "cout_claude_usd", "cout_gemini_usd", "cout_chaine_reconstitue_usd",
            "passes", "detail_passes_usd", "oracles_rc", "code", "incidents",
            "jugement", "cout_juge_vibe", "rejeux", "cout_rejeux", "modeles_claude", "ecarts",
        ])
        ordre_cfg = {c: i for i, c in enumerate(CONFIGS_ETAPE2)}
        for e in sorted(plan["etape2"], key=lambda y: (ordre_cfg[y["config"]], y["story"], y["essai"])):
            r = resultat(rac, e)
            couts = r.get("couts") or {}
            inc = r.get("cout_usd")
            reconst = None
            if r:
                if e["config"] in ("A2", "A3"):
                    reconst = _somme(ragy_res[e["source"]].get("cout_usd"), inc)
                elif e["config"] == "A1":
                    rc = ragy_res[e["source"]].get("couts") or {}
                    base_ragy = _somme(rc.get("dev"), rc.get("second_avis"))
                    reconst = _somme(base_ragy, inc)
                elif e["config"] == "A4":
                    reconst = _somme(r0_dev.get(e["source"]), inc)
            passes_vals = couts.get("opus") or couts.get("neon") or couts.get("reviewer") or []
            sortie = rac / "juge" / nom_juge(plan, rac, e["id"]) / "out"
            j = bp.lit_json(sortie / "jugement.json")
            if j and j.get("head") != r.get("head_apres"):
                j = {}
            w.writerow([
                e["config"], e["story"], e["essai"], e["source"],
                "inconnu" if r and inc is None else inc,
                r.get("cout_claude_usd"), r.get("cout_gemini_usd"),
                "inconnu" if r and reconst is None else reconst,
                r.get("passes"), _fmt_liste(passes_vals),
                r.get("oracles_rc"), r.get("code"), " | ".join(r.get("incidents", [])),
                bp.masquer(sortie / "jugement.json") if j else "", j.get("total_cost_usd"),
                r.get("rejeux") or 0, r.get("rejeux_precedents") or 0,
                " ".join(r.get("modeles_claude") or []), " | ".join(r.get("ecarts") or []),
            ])

    for sid in plan["stories"]:
        joues = [ragy_res[e["id"]] for e in plan["etape1"] if e["story"] == sid and ragy_res[e["id"]]]
        if joues:
            tot = 0.0
            for r in joues:
                tot = _somme(tot, r.get("cout_usd"))
            ref = 0.0
            for x in plan["r0"]:
                if x["story"] == sid:
                    ref = _somme(ref, r0_res[x["id"]].get("cout_usd"))
            ratio = f" ({tot / ref:.0%} de R0)" if tot is not None and ref and len(joues) == len(bp.ESSAIS) else ""
            print(f"{sid} R-AGY : {p4._texte(tot)} sur {len(joues)} essai(s), R0 {p4._texte(ref)}{ratio}")
    print(f"bilan étape 1 : {bp.masquer(p1)}")
    print(f"bilan étape 2 : {bp.masquer(p2)}")
    return p1, p2


# ---------------------------------------------------------------- CLI

def main(argv=None) -> int:
    try:
        return _main(argv)
    except bp.UsageInvalide as ex:
        print("usage :", ex)
        return 64


def _main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    cmd = a[0] if a else ""
    pos = a[1] if len(a) > 1 and not a[1].startswith("--") else None

    if cmd == "plan":
        sortie = Path(bp._option(a, "--sortie", PLAN_DEFAUT))
        sortie.parent.mkdir(parents=True, exist_ok=True)
        sortie.write_text(json.dumps(generer_plan(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print("plan :", bp.masquer(sortie))
        return 0

    if cmd not in ("verifier-poste", "prep", "etape1", "etape2", "juger", "aveugle-a2-a3", "statut", "bilan"):
        print(__doc__)
        return 64

    plan = charge_plan(pos) if (pos or PLAN_DEFAUT.exists()) else generer_plan()
    rac = racine()
    if racine_mal_placee(plan, rac):
        print("ARRÊT : BANC_R_AGY_RACINE est dans un dépôt ou un banc interdit, ou les contient ; la placer ailleurs.")
        return 64

    if cmd == "verifier-poste":
        manque = verifier_poste(plan, rac)
        print("racine :", bp.masquer(rac))
        if manque:
            print("MANQUE :")
            for m in manque:
                print(" -", m)
            return 1
        print("poste prêt")
        return 0

    if cmd == "statut":
        statut(plan, rac)
        return 0
    if cmd == "bilan":
        bilan(plan, rac)
        return 0
    if cmd == "aveugle-a2-a3":
        aveugle_a2_a3(plan, rac)
        return 0

    only_raw = bp._option(a, "--only")
    only = only_raw.split(",") if only_raw else None
    configs_raw = bp._option(a, "--configs")
    configs = configs_raw.split(",") if configs_raw else None

    with cr.verrou(rac) as seul:
        if not seul:
            print("ARRÊT : une autre commande banc_r_agy tourne déjà sur cette racine.")
            return 3
        consigne_interrompus(plan, rac)
        if cmd == "prep":
            return prep(plan, rac, sync="--sans-sync" not in a)
        if cmd == "etape1":
            delai = bp._entier(a, "--delai", plan["modeles"]["time_limit_agy"])
            return jouer_etape1(plan, rac, only=only, rejouer="--rejouer" in a, delai=delai,
                                sans_oracles="--sans-oracles" in a)
        if cmd == "etape2":
            delai = bp._entier(a, "--delai", plan["modeles"]["time_limit_agy"])
            return jouer_etape2(plan, rac, configs=configs, only=only, rejouer="--rejouer" in a, delai=delai,
                                sync="--sans-sync" not in a, sans_oracles="--sans-oracles" in a,
                                sans_quota="--sans-quota" in a)
        if cmd == "juger":
            etape = bp._option(a, "--etape", "toutes")
            if etape not in ("1", "2", "toutes"):
                raise bp.UsageInvalide(f"--etape : 1, 2 ou toutes attendu, pas « {etape} »")
            delai = bp._entier(a, "--delai", plan["juge"]["time_limit"])
            return juger(plan, rac, etape=etape, only=only, rejouer="--rejouer" in a, delai=delai,
                         sync="--sans-sync" not in a)
    return 64


if __name__ == "__main__":
    sys.exit(main())
