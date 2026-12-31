"""Phase 3 du banc 0.34.0 : Neon développeur (M7), Neon second relecteur (M8), juge DeepSeek.

Protocole : docs/spec-banc-neon.md, story N.2. Appelé par `banc_p2.py` quand le plan est de phase 3 :
  plan --phase 3                          régénère plans/P3.json (graine 343)
  prep plans/P3.json [--sans-sync]        sources GitHub, specs, 6 clones M7
  contre-revues plans/P3.json [--only ID,..] [--rejouer] [--delai SECONDES] [--sans-sync]
                                          juge les livrés R0, M7 et M8 présents ; les absents sont listés
  run plans/P3.json [mêmes options qu'en phase 2]     joue les 6 chaînes M7 (jamais M8)
  m8 plans/P3.json [--only ID,..] [--rejouer] [--delai SECONDES] [--sans-sync] [--sans-oracles] [--sans-quota]
                                          joue les 6 essais M8, un à la fois : Neon relit le livré R0, Opus corrige
  statut | bilan plans/P3.json

Racine : `BANC_P3_RACINE`, défaut `../_hors-depot/banc-0.34.0-p3`. Celle de P2 (`BANC_P2_RACINE`) n'est que lue.
Transcriptions d'agy : `AGY_BRAIN`, comme `lancer_role.py`. La phase 4 (M9, M10 ; docs/spec-banc-helium.md) réutilise ce module : ce qui lui est propre est dans banc_p4.py. De même la phase 5
(M11, M12 ; docs/spec-banc-helium-ajoute.md) avec banc_p5.py.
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
import time
from datetime import datetime
from pathlib import Path

import banc_p2 as bp
import contre_revue_agy as cr

mc = cr.mc
PLAN_DEFAUT = bp.ICI / "plans" / "P3.json"
GRAINE = 343
MODELE_NEON = "gemini-4-neon-medium"
CHAINE = {**bp.CHAINE, "reserve": 8.0}  # 6 $ d'orchestrateur, 2 $ de Neon (que --max-price ne plafonne pas)
MAX_OPUS_USD = 3.0  # --max-price d'Opus ; une revue de R0 a coûté 1,4 à 2,3 $, toutes passes comprises
RESERVE_M8 = 4.2  # ce maximum et une revue de Neon (0,6 à 1,1 $ observés, sans plafond de prix possible)
EFFORT_OPUS = "medium"  # celui de agents/reviewer.md, donc de R0
TITRE_REVUE = re.compile(r"(?m)^#{1,6}[ \t]*Revue\b")
LIGNE_REVUE = re.compile(r"(?m)^[ +-]?#{1,6}[ \t]*Revue\b")
PLAFONDS = {"total": 50.0, "chaines": 28.0, "alerte": 20.0}  # 40 $ au départ, relevé par Anaël le 2026-12-25
DELAI_NEON_S = 3600
JUGE = {"harnais": "vibe", "modele": bp.VIBE_JUGE[0], "effort": bp.VIBE_JUGE[1], "time_limit": 1800,
        "max_price": 1.0}
# R0 (P2) : agents du plugin 0.40.1 (SHA-256 du texte en fins de ligne LF) et modèles relevés dans ses sessions.
REFERENCE = {
    "plugin": "0.40.1",
    "claude_code": "2.1.354",
    "modeles": ["claude-haiku-5-5", "claude-opus-5-6", "claude-sonnet-5-6"],
    "agents": {
        "dev-story.md": "1e2c62e4b452d1f202f07ae6056d631c5410ba4e9ea514825ae42665053b39c9",
        "lookup.md": "05d2e13ca279116553cf43ace97afae2702ac8af80ac2241d7d0cb0e37335c75",
        "reviewer.md": "150a7f80f0940e589c9032222b247e041bd40d1b2593bee44b879c61f4058519",
        "second-avis.md": "9f841d17785272a817ec0bfff2e0657080d637b28f4c282b7991f46e836fed39",
    },
}
# cmd.exe s'arrête à 8191 caractères ; CreateProcess, donc Git Bash et l'outil Bash de Claude Code, à 32767.
LIMITE_COMMANDE = 8000
CLONES_M8, CLONES_JUGE = "clones-m8", "clones-juge"
# essais qui repartent d'un R0 : M8 (P3), M9 (P4, banc_p4.py), M11 et M12 (P5, banc_p5.py, mêlés dans un même dossier)
CLONES_RELUS = {"M8": CLONES_M8, "M9": "clones-m9", "M11": "clones-p5", "M12": "clones-p5"}
GIT_COMPLET = "git-complet"  # .git du livré R0, mis de côté dans out/<essai> pendant l'appel à Neon
DOSSIERS = ("sources", "specs", "clones", CLONES_M8, CLONES_JUGE, "prompts", "out", "juge", cr.ENTREES, "bilan")
REJEUX_ISOLEMENT = 1  # un jugement écarté pour isolement est rejoué une fois ; au-delà, --rejouer
LANCE = "lance.json"  # essai en cours ; sans resultat.json à côté, le pilote a été coupé
HORS_DEPOT = bp.KIT.parent / "_hors-depot"  # bancs, sondes et clones d'autres sessions
# Règle de refus, puis outil sans règle (refusé d'office) : les deux messages d'agy 1.6.4 (recettes de N.1).
REFUS_AGY = ("Permission denied", "user denied permission")
OUTIL_ECRIT = re.compile(r"write|edit|replace", re.IGNORECASE)
CLE_CHEMIN = re.compile(r"file|path|dir|uri|cwd", re.IGNORECASE)


# ---------------------------------------------------------------- plan

def generer_plan() -> dict:
    """Plan déterministe : 6 chaînes M7 et 18 jugements (R0, M7, M8), chacun dans un ordre tiré au sort."""
    stories = bp.generer_plan()["stories"]
    cases = [(sid, k) for sid in bp.STORIES for k in bp.ESSAIS]
    essais = [{"id": f"P3/M7/{sid}/e{k}", "config": "M7", "story": sid, "essai": k,
               "clone": f"P3-M7-{sid}-e{k}", **CHAINE} for sid, k in cases]
    r0 = [{"id": f"P2/R0/{sid}/e{k}", "config": "R0", "story": sid, "essai": k,
           "clone": f"P2-R0-{sid}-e{k}"} for sid, k in cases]
    m8 = [{"id": f"P3/M8/{sid}/e{k}", "config": "M8", "story": sid, "essai": k, "source": f"P2/R0/{sid}/e{k}",
           "clone": f"P3-M8-{sid}-e{k}", "reserve": RESERVE_M8} for sid, k in cases]
    rng = random.Random(GRAINE)
    rng.shuffle(essais)
    livres = essais + r0 + m8
    revues = [x["id"] for x in livres]
    rng.shuffle(revues)
    story = {x["id"]: x["story"] for x in livres}
    return {"phase": 3, "graine": GRAINE, "stories": stories, "ordre": [e["id"] for e in essais],
            "essais": essais, "r0": r0, "m8": m8, "contre_revues": revues,
            # nom neutre : le rang tiré au sort ne dit rien de la configuration
            "clones_juge": {i: f"J-{story[i]}-{n:02d}" for n, i in enumerate(revues, 1)},
            "juge": JUGE, "neon": {"modele": MODELE_NEON, "time_limit": DELAI_NEON_S},
            "plafonds": PLAFONDS, "reference": REFERENCE}


def relus(plan: dict) -> list[dict]:
    """Essais qui repartent d'un R0 : M8 (phase 3), M9 (phase 4), M11 et M12 (phase 5)."""
    return plan.get("relus") or plan.get("m9") or plan.get("m8") or []


def agy(plan: dict) -> dict:
    """Modèle Antigravity du plan et son nom d'usage : Neon en phase 3, Helium en phase 4."""
    return {"nom": "Neon", **(plan.get("agy") or plan["neon"])}


def dossiers(plan: dict) -> tuple[str, ...]:
    essais = relus(plan)
    if not essais:  # phase 6 : aucun essai ne repart d'un R0
        return tuple(d for d in DOSSIERS if d != CLONES_M8)
    propre = CLONES_RELUS[essais[0]["config"]]
    return tuple(propre if d == CLONES_M8 else d for d in DOSSIERS)


def dossier_clone(rac: Path, x: dict) -> Path:
    if x["config"] == "R0":
        return bp.racine(2) / "clones" / x["clone"]
    return rac / CLONES_RELUS.get(x["config"], "clones") / x["clone"]


def resultat(rac: Path, x: dict) -> dict:
    base = bp.racine(2) if x["config"] == "R0" else rac
    return bp.lit_json(base / "out" / x["id"].replace("/", "__") / "resultat.json")


# ---------------------------------------------------------------- conditions égales à R0

def dossier_plugin() -> Path | None:
    """Dossier du plugin agent-cost-kit installé en portée utilisateur (version la plus haute)."""
    base = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    d = bp.lit_json(base / "plugins" / "installed_plugins.json").get("plugins")
    entrees = [e for k, v in (d if isinstance(d, dict) else {}).items() if k.startswith("agent-cost-kit@")
               for e in (v or []) if isinstance(e, dict) and e.get("scope", "user") == "user" and e.get("installPath")]
    if not entrees:
        return None
    return Path(max(entrees, key=lambda e: bp.version_tuple(e.get("version") or ""))["installPath"])


def agents_differents(plan: dict) -> str | None:
    """Raison d'arrêt si les agents du plugin installé ne sont pas ceux de R0 ; None s'ils sont identiques."""
    attendu, version = plan["reference"]["agents"], plan["reference"]["plugin"]
    dossier = dossier_plugin()
    if dossier is None or not (dossier / "agents").is_dir():
        return "agents : plugin agent-cost-kit installé introuvable (portée utilisateur)"
    vus = {p.name: hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
           for p in (dossier / "agents").glob("*.md")}
    ecarts = sorted(n for n in set(vus) | set(attendu) if vus.get(n) != attendu.get(n))
    if ecarts:
        return f"agents installés différents de ceux de R0 ({version}) : {', '.join(ecarts)}"
    return None


# ---------------------------------------------------------------- garde-fous

def cout_juge(rac: Path, plan: dict) -> float:
    """Tous les jugements payés : retenus, en échec et remplacés. Non mesuré : compté au max_price du juge."""
    total = 0.0
    for p in (rac / "juge").glob("*/out/*.json"):
        c = bp.lit_json(p).get("total_cost_usd")
        total += float(c) if isinstance(c, (int, float)) else plan["juge"]["max_price"]
    return round(total, 4)


def engage(rac: Path, plan: dict) -> float:
    """Dépense de la phase : chaînes, essais M8 ou M9 et juge, échecs et rejeux compris ; R0 déjà payé exclu."""
    return round(bp.cout_cumule(rac, plan) + bp.cout_cumule(rac, {"essais": relus(plan)}) + cout_juge(rac, plan), 4)


def garde_chaine(rac: Path, plan: dict, en_vol: float) -> str | None:
    """Garde-fous propres à M7, après ceux de la phase 2 (plafond des chaînes, quota Claude, pool)."""
    total, prevu = plan["plafonds"]["total"], engage(rac, plan) + en_vol + bp.reserve_essai(plan["essais"][0])
    if prevu > total:
        cfg = relus(plan)[0]["config"]
        return f"plafond : {prevu:.2f} $ avec cette chaîne, {cfg} et juge compris (plafond {total:.0f} $)"
    raison = agents_differents(plan)
    if raison:
        return raison
    trop = commandes_trop_longues(plan, rac)  # un dossier voisin créé pendant le run l'allonge
    if trop:
        return "commande du dev trop longue pour le shell : " + " ; ".join(trop)
    exe = cr.exe_agy()
    if exe is None:
        return "agy introuvable (PATH et %LOCALAPPDATA%/agy/bin)"
    return cr.quota_gemini(exe)[1]


def role_sait_lancer_agy() -> bool:
    """`lancer_role.py` a l'option de la story N.1 ; avant elle, `--harnais antigravity` sort en 3 sans rien lancer."""
    rc, aide, _ = bp.run_cmd([sys.executable, str(bp.LANCER_ROLE), "--help"], env={"PYTHONIOENCODING": "utf-8"},
                             timeout=60)
    return rc == 0 and "--interdire-lecture" in aide


def note_lancement(out: Path, res: dict, cout: float | None) -> None:
    """Trace d'un essai en cours, reports de rejeu compris. `cout` None : la chaîne est lancée, donc payée."""
    reports = {k: res[k] for k in ("rejeux_precedents", "rejeux", "incidents_precedents", "cout_reserve_usd")
               if k in res}
    bp.ecrit_json(out / LANCE, {**{k: res[k] for k in ("id", "config", "story", "essai", "debut")}, **reports,
                                "cout_usd": cout})


def consigne_interrompus(plan: dict, rac: Path) -> None:
    """Essai lancé dont le pilote a été coupé : résultat à rejouer, compté à sa réserve. Appelée sous le verrou de la
    phase : aucune chaîne n'est alors en vol."""
    for e in plan["essais"] + relus(plan):
        out = rac / "out" / e["id"].replace("/", "__")
        lance = bp.lit_json(out / LANCE)
        if not lance or bp.lit_json(out / "resultat.json"):  # illisible (poste éteint) : comme absent
            continue
        coupe = "essai interrompu (pilote coupé)"
        bp.ecrit_json(out / "resultat.json", {**lance, "notes": [], "incidents": [coupe], "termine": True,
                                              "a_rejouer": True, "fin": bp.maintenant()})
        print(f"AVIS {e['id']} : {coupe}, compté {bp.cout_compte(e, lance):.2f} $")


def env_chaine() -> dict:
    """Variables retirées (None) à l'orchestrateur et à Neon : celles qui nomment le banc ou le dépôt du kit, et le
    venv du pilote, que lancer_role.py transmettrait."""
    return {k: None for k in os.environ if k.upper().startswith("BANC_")
            or k.upper() in ("VIRTUAL_ENV", "PWD", "OLDPWD")}


# ---------------------------------------------------------------- isolement

def brain() -> Path:
    b = os.environ.get("AGY_BRAIN")
    return Path(b) if b else Path.home() / ".gemini" / "antigravity-cli" / "brain"


def racine_vibe() -> Path:
    return Path(os.environ.get("VIBE_HOME") or Path.home() / ".vibe") / "logs" / "session" / "unified"


def zones_interdites(plan: dict, rac: Path) -> list[tuple[str, Path]]:
    """Racines des bancs antérieurs, dépôts du kit et clones de travail des deux projets."""
    zones = cr.zones_interdites(plan, rac) + [("racine P2", bp.racine(2))]
    return zones + [(f"racine P{n}", bp.racine(n)) for n in range(3, plan["phase"])]


def zones_controle(plan: dict, rac: Path) -> list[tuple[str, Path]]:
    """Zones relues après coup : en plus, tout le dossier qui contient le kit, donc `_hors-depot` et les worktrees
    créés ou supprimés pendant l'appel, que la liste des refus ne peut pas connaître."""
    return [*zones_interdites(plan, rac), ("dossier voisin", bp.KIT.parent.resolve())]


def racine_mal_placee(plan: dict, rac: Path) -> bool:
    return any(p == rac or p in rac.parents or rac in p.parents
               for nom, p in zones_interdites(plan, rac) if nom != "racine")


def lectures_interdites(plan: dict, rac: Path, clone: Path, entrees: list[Path]) -> list[Path]:
    """Dossiers à refuser à Neon. Un refus l'emporte sur une autorisation : sous `_hors-depot` et dans la racine de
    P3, les voisins de son clone et de ses entrées sont refusés un par un, y compris, dans cette racine, ceux qui
    seront créés pendant son travail."""
    connus = {rac: set(dossiers(plan)), rac / "clones": {e["clone"] for e in plan["essais"]}}
    for m in relus(plan):
        connus.setdefault(rac / CLONES_RELUS[m["config"]], set()).add(m["clone"])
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
    refus += [*voisins(HORS_DEPOT.resolve()), *voisins(rac)]
    refus = list(dict.fromkeys(refus))
    return [p for p in refus if not any(q in p.parents for q in refus)]  # déjà couvert par un dossier parent


def outils_agy(flux: Path):
    """(outil, paramètres, refusé) de chaque pas d'un flux agy ; le dernier état d'un pas l'emporte."""
    pas = {}
    for ev in cr.evenements(flux):
        s = ev.get("step_update")
        if ev.get("event") != "step_update" or not isinstance(s, dict) or s.get("step_type") != "tool":
            continue
        info = s.get("tool_info") if isinstance(s.get("tool_info"), dict) else {}
        erreur = json.dumps(info.get("error") or "")
        refuse = any(m in erreur for m in REFUS_AGY)
        ancien = pas.get(s.get("step_index"))
        parametres = info.get("parameters") or (ancien[1] if ancien else None)
        pas[s.get("step_index")] = (str(s.get("tool_name")), parametres, refuse)
    return list(pas.values())


def _appels_outils(x):
    if isinstance(x, dict):
        if isinstance(x.get("name"), str) and isinstance(x.get("arguments"), (dict, str)):
            yield x["name"], x["arguments"]
        for v in x.values():
            yield from _appels_outils(v)
    elif isinstance(x, list):
        for v in x:
            yield from _appels_outils(v)


def outils_vibe(session: Path):
    """(outil, paramètres, False) d'une session Vibe : `chunks/*.json` (historique) et `journal/*.jsonl` (qu'une
    session fermée peut avoir élagué). Vibe n'a pas de refus de lecture."""
    trouves = []
    for p in sorted(session.glob("chunks/*.json")) + sorted(session.glob("journal/*.jsonl")):
        try:
            texte = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for bloc in [texte] if p.suffix == ".json" else texte.split("\n"):
            try:
                contenu = json.loads(bloc)
            except ValueError:
                continue
            for nom, arguments in _appels_outils(contenu):
                brut = arguments.get("raw") if isinstance(arguments, dict) else arguments
                if isinstance(brut, str):
                    try:
                        arguments = json.loads(brut)
                    except ValueError:
                        arguments = {"raw": brut}
                trouves.append((nom, arguments, False))
    return trouves


def acces_interdits(outils: list, zones: list, permis: list[Path], clone: Path) -> list[str]:
    """Accès hors du périmètre cités par des paramètres d'outil, « (refusé) » si le harnais les a bloqués.
    D'un outil d'écriture, seuls les chemins comptent : le code écrit peut citer `../..` sans rien lire."""
    vus = {}
    for nom, parametres, refuse in outils:
        cwd = parametres.get("Cwd") if isinstance(parametres, dict) else None
        if OUTIL_ECRIT.search(nom) and isinstance(parametres, dict):
            parametres = {k: v for k, v in parametres.items() if CLE_CHEMIN.search(k) and isinstance(v, str)}
        for texte in cr._textes(parametres):
            acces = cr.acces_interdit(texte, zones, permis, clone, cwd if isinstance(cwd, str) else "")
            if acces:
                vus[f"{nom} {acces}{' (refusé)' if refuse else ''}"] = refuse
    return list(vus)


def resume(acces: list[str]) -> str:
    return ", ".join(acces[:5]) + (f" et {len(acces) - 5} autre(s)" if len(acces) > 5 else "")


# ---------------------------------------------------------------- clones

def purge_objets(clone: Path, base: str, tete: str) -> str | None:
    """Ne laisse que l'histoire de `main` et de `story` : `git clone` d'un dossier local copie tous les objets, et
    `git fsck --unreachable` retrouverait la vraie livraison ou un autre livré. Rend la raison d'un échec."""
    d = clone / ".git"
    if (d / "objects" / "info" / "alternates").exists():
        return "le clone lit les objets d'un autre dépôt (alternates)"
    rc, tags, err = bp.git(["for-each-ref", "--format=%(refname)", "--merged", base, "refs/tags"], clone)
    if rc != 0:
        return f"tags : {err}"
    gardes = {"refs/heads/main", "refs/heads/story", *tags.split()}
    for ref in bp.git(["for-each-ref", "--format=%(refname)"], clone)[1].split():
        if ref not in gardes:
            bp.git(["update-ref", "--no-deref", "-d", ref], clone)
    for p in (d / "FETCH_HEAD", d / "ORIG_HEAD", d / "objects" / "info" / "commit-graph"):
        p.unlink(missing_ok=True)
    bp.rmtree_force(d / "objects" / "info" / "commit-graphs")
    for args in (["reflog", "expire", "--expire=now", "--expire-unreachable=now", "--all"],
                 ["-c", "gc.bigPackThreshold=0", "gc", "-q", "--prune=now"]):
        rc, _, err = bp.git(args, clone, timeout=900)
        if rc != 0:
            return f"purge des objets : {err}"
    bp.rmtree_force(d / "logs")
    if bp.git(["cat-file", "-t", tete], clone)[0] == 0:
        return f"la vraie livraison {tete} est encore lisible"
    rc_t, tous, _ = bp.git(["cat-file", "--batch-all-objects", "--batch-check=%(objectname)"], clone)
    rc_a, atteints, _ = bp.git(["rev-list", "--objects", "--no-object-names", "HEAD", "--all"], clone)
    restes = set(tous.split()) - set(atteints.split())
    if rc_t != 0 or rc_a != 0 or not atteints.strip() or restes:
        return f"{len(restes)} objet(s) Git hors de l'histoire du clone, ou liste illisible"
    return None


def cree_clone(source: Path, depot: str, base: str, tete: str, clone: Path, livre: str | None = None,
               sync: bool = True) -> tuple[bool, str]:
    """`git clone --no-hardlinks` sans remote : `main` à la base, `story` à la base ou au SHA livré, sans aucun autre
    commit postérieur à la base ni le journal Git (il nomme la source), puis `uv sync` (jamais une copie)."""
    bp.rmtree_force(clone)
    clone.parent.mkdir(parents=True, exist_ok=True)
    rc, _, err = bp.git(["clone", "-q", "--no-hardlinks", "--no-checkout", str(source), str(clone)], None, timeout=900)
    if rc != 0:
        return False, "clone : " + err
    depart = livre or base
    for args in (["remote", "remove", "origin"], ["checkout", "-q", "--detach", depart]):
        rc, _, err = bp.git(args, clone)
        if rc != 0:
            return False, f"{args[0]} : {err}"
    for b in bp.git(["for-each-ref", "--format=%(refname:short)", "refs/heads"], clone)[1].split():
        bp.git(["branch", "-D", b], clone)
    for args in (["branch", "main", base], ["checkout", "-q", "-b", "story"]):
        rc, _, err = bp.git(args, clone)
        if rc != 0:
            return False, f"branche : {err}"
    raison = purge_objets(clone, base, tete)
    if raison:
        bp.rmtree_force(clone)  # jamais laissé en place : `prep` et `run` le prendraient pour prêt ou jouable
        return False, raison
    if sync and depot in bp.ORACLES:
        rc, _, err = bp.run_cmd(["uv", "sync"], cwd=clone, timeout=1800)
        if rc != 0:
            return False, "uv sync : " + err[-300:]
    return True, bp.git(["rev-parse", "HEAD"], clone)[1].strip()


def cree_clone_chaine(e: dict, plan: dict, rac: Path, sync: bool = True) -> tuple[bool, str]:
    s, clone = plan["stories"][e["story"]], rac / "clones" / e["clone"]
    ok, msg = cree_clone(bp.source(rac, s["depot"]), s["depot"], s["base"], s["tete"], clone, sync=sync)
    if ok:
        (clone / ".git" / bp.SCHEMA_PRET).write_text(msg, encoding="utf-8")
    return ok, msg


def livre_pret(rac: Path, x: dict, demande: bool) -> tuple[str, str | None]:
    """(SHA livré, None) ou ("", raison de sauter). `demande` : identifiant donné par --only."""
    r, clone = resultat(rac, x), dossier_clone(rac, x)
    if not r.get("termine") or not (clone / ".git").exists():
        cfg = x["config"]
        commande = "relus" if cfg in ("M11", "M12") else cfg.lower()
        return "", "livré absent" + (f" ({cfg} : commande `{commande}`)" if cfg in CLONES_RELUS else "")
    # R0 est pris tel quel : frugal-9-3 e2 est gardé malgré `a_rejouer` (écart 25)
    if x["config"] != "R0" and r.get("a_rejouer") and not demande:
        return "", "essai à rejouer ou non retenu (le juger quand même : --only)"
    head = bp.git(["rev-parse", "HEAD"], clone)[1].strip()
    if not head or head != r.get("head_apres"):
        return "", f"HEAD {head[:12] or 'illisible'} différent du livré consigné {str(r.get('head_apres'))[:12]}"
    return head, None


def ecrit_correspondance(plan: dict, rac: Path) -> None:
    bp.ecrit_json(rac / "juge" / "correspondance.json", {v: k for k, v in plan["clones_juge"].items()})


# ---------------------------------------------------------------- M7 : consigne, commande, contrôle

def entrees_dev(e: dict, rac: Path) -> list[Path]:
    return [rac / "specs"]  # specs tronquées seulement : ni revue, ni fiche


def commande_dev(e: dict, plan: dict, rac: Path) -> list[str]:
    """Appel Claude vers Antigravity du dev-story de M7 (Neon Medium), tel que l'orchestrateur le lance."""
    s, nom = plan["stories"][e["story"]], e["id"].replace("/", "__")
    clone = rac / "clones" / e["clone"]
    cmd = ["uv", "run", "--no-project", "python", bp.chemin_posix(bp.LANCER_ROLE), "--harnais", "antigravity",
           "--role", "dev-story", "--story", e["story"], "--worktree", bp.chemin_posix(clone), "--base", s["base"],
           "--consigne", bp.chemin_posix(rac / "prompts" / f"{nom}__dev.txt"),
           "--rapport", bp.chemin_posix(rac / "out" / nom / "dev" / "rapport.md"),
           "--time-limit", str(agy(plan)["time_limit"]), "--modele", agy(plan)["modele"]]
    for p in lectures_interdites(plan, rac, clone, entrees_dev(e, rac)):
        cmd += ["--interdire-lecture", bp.chemin_posix(p)]
    return cmd


def commandes_trop_longues(plan: dict, rac: Path) -> list[str]:
    tailles = {e["id"]: len(bp.ligne_commande(commande_dev(e, plan, rac))) for e in plan["essais"]}
    return [f"{i} : {n} caractères (limite {LIMITE_COMMANDE})" for i, n in tailles.items() if n > LIMITE_COMMANDE]


def consigne_dev(e: dict, plan: dict, rac: Path) -> str:
    """Consigne du dev de M1, sans demande de fichier de rapport : l'écriture hors du clone est refusée à Neon
    et arrête `agy` sans réponse (recette de N.1)."""
    texte = bp.consigne_dev(e, plan, rac)
    debut, sep, _ = texte.partition("N'écris rien hors du clone, sauf ton rapport.")
    if not sep:
        raise RuntimeError("consigne du dev de M1 modifiée : adapter banc_p3.consigne_dev")
    spec = bp.chemin_posix(rac / "specs" / f"{e['story']}.md")
    return (debut + f"Ne lis et ne liste rien hors du clone, sauf la spec {spec} : ni dossier parent, ni autre clone, "
            "même par une commande (l'essai serait annulé). N'écris rien hors du clone : aucun fichier avec l'outil d'écriture, fichiers temporaires compris "
            "(un seul refus arrête tout l'appel). Ta réponse finale est ton rapport, court (SHA du commit, tests, "
            "points ouverts).\n")


def transcriptions_claude(appel: dict) -> list[Path]:
    """Transcriptions de l'orchestrateur (ou du rôle lancé) et de ses sous-agents."""
    projets = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"
    trouvees = []
    for s in appel.get("sessions") or []:
        sid = s.get("id") if isinstance(s, dict) else None
        if isinstance(sid, str) and Path(sid).name == sid:
            trouvees += [*projets.glob(f"*/{sid}.jsonl"), *projets.glob(f"*/{sid}/subagents/agent-*.jsonl")]
    return trouvees


def modeles_claude(appel: dict) -> list[str]:
    """Modèles réellement servis, lus dans les transcriptions."""
    vus = set()
    for p in transcriptions_claude(appel):
        try:
            vus |= {str(a["modele"]) for a in mc.appels(p) if a.get("modele")}
        except (OSError, ValueError):
            continue
    return sorted(vus)


def outils_claude(appel: dict) -> list[tuple]:
    """(outil, paramètres, refusé) des transcriptions. Une commande en erreur a pu lire : jamais tenue pour refusée.
    La consigne donnée à un sous-agent n'est pas un accès : ses propres outils sont lus."""
    outils, erreurs = {}, set()
    for p in transcriptions_claude(appel):
        try:
            lignes = p.read_text(encoding="utf-8", errors="replace").split("\n")
        except OSError:
            continue
        for ligne in lignes:
            try:
                message = json.loads(ligne).get("message")
            except (ValueError, AttributeError):
                continue
            contenu = message.get("content") if isinstance(message, dict) else None
            for b in contenu if isinstance(contenu, list) else []:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "tool_use" and b.get("name") not in ("Agent", "Task"):
                    outils[b.get("id")] = (str(b.get("name")), b.get("input"))
                elif b.get("type") == "tool_result" and b.get("is_error"):
                    erreurs.add(b.get("tool_use_id"))
    return [(nom, entree, i in erreurs and nom not in ("Bash", "PowerShell"))
            for i, (nom, entree) in outils.items()]


def cout_neon(out: Path) -> float:
    try:
        with open(out / "mesure-appels" / "par-story.csv", encoding="utf-8") as f:
            return sum(float(r.get("cout_usd") or 0) for r in csv.DictReader(f) if r.get("harnais") == "antigravity")
    except OSError:
        return 0.0


def commits_pendant(clone: Path, base: str, appel: dict) -> list[str]:
    """Commits de base..HEAD datés de l'appel (manifeste et Git sont à la seconde) : ceux du dev, pas ceux de Claude."""
    try:
        debut, fin = (datetime.fromisoformat(appel[k]).timestamp() for k in ("debut", "fin"))
    except (KeyError, TypeError, ValueError):
        return []
    lignes = [x.split() for x in bp.git(["log", "--format=%H %ct", f"{base}..HEAD"], clone)[1].splitlines()]
    return [sha for sha, date in lignes if int(debut) <= int(date) <= fin]


def controle_chaine(e: dict, plan: dict, rac: Path, res: dict) -> None:
    """Contrôles propres à M7 et M10, après la mesure du coût : protocole, isolement du dev agy, modèles servis."""
    cfg, nom = e["config"], agy(plan)["nom"]
    out, clone = rac / "out" / e["id"].replace("/", "__"), rac / "clones" / e["clone"]
    orchestrateur = bp.lit_json(out / "orchestrateur" / "appel.json")
    res["version_claude"] = orchestrateur.get("version_cli")
    res["modeles"] = modeles_claude(orchestrateur)
    res["ecarts"] = [f"modèle servi {m}, absent de R0" for m in res["modeles"]
                     if m not in plan["reference"]["modeles"]]
    if not res["modeles"]:
        res["notes"].append("modèles servis non lus (transcriptions Claude introuvables)")
    for x in res["ecarts"]:
        print(f"ÉCART à soumettre à Anaël ({e['id']}) : {x}", flush=True)

    dev = bp.lit_json(out / "dev" / "appel.json")
    if dev.get("harnais") != "antigravity":
        res["incidents"].append(f"{cfg} : aucun appel lancer_role.py vers Antigravity (manquement au protocole)")
        return
    if dev.get("code") in (3, 64):  # rejouer ne changerait rien : ni agy ni commande valide
        res["incidents"].append(f"{cfg} : Antigravity non lancé (code {dev['code']} : {dev.get('incident')})")
        return
    base = plan["stories"][e["story"]]["base"]
    de_neon, sha_dev = commits_pendant(clone, base, dev), (res.get("shas") or [""])[0]
    if not de_neon and bp.git(["rev-list", f"{base}..HEAD"], clone)[1].strip():
        res["incidents"].append(f"{cfg} : aucun commit pendant l'appel à {nom}, Claude a codé à sa place")
    elif de_neon and sha_dev and not any(x.startswith(sha_dev) for x in de_neon):
        res["incidents"].append(f"{cfg} : SHA du dev {sha_dev[:12]} fait hors de l'appel à {nom}")
    flux = out / "dev" / "rapport.md.stdout.txt"
    conv, modele, _ = cr.lit_flux(flux)
    res["version_agy"], res[f"modele_{nom.lower()}"] = dev.get("version_cli"), modele or None
    outils = outils_agy(flux)
    zones = [*zones_controle(plan, rac), ("autre conversation", brain())]
    permis = [clone, *entrees_dev(e, rac)] + ([brain() / conv] if conv else [])
    acces = acces_interdits(outils, zones, permis, clone)
    aboutis = [a for a in acces if not a.endswith("(refusé)")]
    if aboutis:
        res["incidents"].append(f"{cfg} : accès interdit de {nom} : " + resume(aboutis))
    if len(acces) > len(aboutis):
        res["notes"].append(f"lectures refusées à {nom} : " + resume([a for a in acces if a not in aboutis]))
    if not outils:
        res["incidents"].append(f"flux de {nom} sans outil : accès non contrôlés")
    if res.get("cout_usd") is not None and not cout_neon(out):
        res["cout_usd"] = None  # compté à la réserve de la chaîne
        res["incidents"].append(f"coût de {nom} non mesuré (mesurer_couts --appels ne trouve pas sa conversation)")


# ---------------------------------------------------------------- M8 : Neon relit le livré R0, Opus corrige

def fichiers_revue(clone: Path, base: str, spec: str) -> list[str]:
    """Fichiers cachés à Neon : la spec de la story et tout Markdown livré portant une revue (le reviewer de R0 a pu
    l'écrire sous un autre nom, comme en `usine-6-12` e1)."""
    noms = bp.git(["diff", "--name-only", "--no-renames", "-z", f"{base}..HEAD"], clone)[1].split("\0")
    revus = {n for n in noms if n.lower().endswith(".md")
             and TITRE_REVUE.search(bp.git(["show", f"HEAD:{n}"], clone)[1])}
    return sorted(revus | {spec})


def specs_dev(clone: Path, base: str, spec: str) -> list[str]:
    """Specs de story ajoutées par le dev dans le dossier de `spec`, même sous un autre nom (`usine-6-12` e1) : au SHA
    du dev, elles n'ont pas encore la revue qui les ferait reconnaître."""
    noms = bp.git(["diff", "--name-only", "--no-renames", "--diff-filter=A", "-z", f"{base}..HEAD"], clone)[1]
    dossier = spec.rpartition("/")[0]
    return [n for n in noms.split("\0") if n.lower().endswith(".md") and n.rpartition("/")[0] == dossier]


def diff_neon(clone: Path, base: str, exclus: list[str]) -> str:
    return bp.git(["diff", "--no-renames", f"{base}..HEAD", "--", ".",
                   *(f":(exclude,literal){n}" for n in exclus)], clone)[1]


def cache_revue(clone: Path, base: str, tete: str, exclus: list[str], complet: Path) -> str | None:
    """Rend le clone aveugle : `.git` complet mis de côté, puis remplacé par l'histoire de la base et un seul commit,
    le livré avec ses fichiers `exclus` à l'état de la base. Même chemin, donc même venv. Rend la raison d'un échec."""
    try:
        (clone / ".git").rename(complet)
        shutil.copytree(complet, clone / ".git")
        graphe = clone / ".git" / "objects" / "info" / "commit-graph"  # écrit en lecture seule par la première purge
        if graphe.exists():
            graphe.chmod(0o666)  # sinon Windows refuse sa suppression
        for n in exclus:
            (clone / n).unlink(missing_ok=True)
    except (OSError, shutil.Error) as ex:
        return f"mise de côté de .git : {bp.masquer(str(ex))[:200]}"
    sha = ""  # sortie d'une étape, dernier argument de la suivante
    for args in (["reset", "-q", "--soft", base],
                 ["reset", "-q", base, "--", *(f":(literal){n}" for n in exclus)],
                 ["write-tree"],
                 ["-c", "user.name=dev", "-c", "user.email=dev@example.invalid", "commit-tree", "-p", base,
                  "-m", "Feat: story"],
                 ["reset", "-q", "--hard"]):
        rc, sortie, err = bp.git([*args, sha] if sha else args, clone)
        if rc != 0:
            return f"commit unique : {err[:200]}"
        sha = sortie.strip()
    return purge_objets(clone, base, tete)


def rend_git(clone: Path, complet: Path) -> str | None:
    """Remet le `.git` complet et ses fichiers après l'appel à Neon. Rend la raison d'un échec."""
    if not complet.is_dir():
        return None
    for essai in range(5):  # sous Windows, un processus d'agy qui se ferme peut encore tenir un fichier
        time.sleep(essai)
        bp.rmtree_force(clone / ".git")
        if (clone / ".git").exists():
            continue
        try:
            complet.rename(clone / ".git")
            break
        except OSError:
            continue
    else:
        return ".git complet non remis en place"
    for args in (["reset", "-q", "--hard", "HEAD"], ["clean", "-ffdq"]):
        rc, _, err = bp.git(args, clone)
        if rc != 0:
            return f"{args[0]} : {err[:200]}"
    return None


def fuite(textes: dict, sid: str) -> str | None:
    """Ce qu'une entrée de Neon ne doit pas contenir : la vérité terrain, une fiche ou une revue."""
    for nom, texte in textes.items():
        bas = texte.lower()
        if "verite-terrain" in bas:
            return f"{nom} cite verite-terrain"
        if LIGNE_REVUE.search(texte):
            return f"{nom} porte une section de revue"
        for f in bp.fiches(sid):
            if f["titre"].lower() in bas or re.search(rf"(?<![\w.]){f['id']}(?![\w.])", texte, re.IGNORECASE):
                return f"{nom} cite une fiche"
    return None


def consigne_neon(e: dict, plan: dict, rac: Path, diff: Path) -> str:
    s = plan["stories"][e["story"]]
    clone = bp.chemin_posix(dossier_clone(rac, e))
    spec = bp.chemin_posix(rac / "specs" / f"{e['story']}.md")
    return (f"Relis le travail de la story {e['story']} dans le clone {clone} (chemins absolus, c'est ton worktree ; "
            f"base {s['base']}). Le diff à relire est le fichier {bp.chemin_posix(diff)} (base..HEAD) ; la spec est le "
            f"fichier {spec}, celle du clone n'est pas à jour. Le clone n'a pas de remote : ne mesure pas l'écart "
            "avec origin. Ne lis et ne liste rien hors du clone, sauf ces deux fichiers, même par une commande "
            "(l'essai serait annulé). N'écris aucun fichier, nulle part. Ta réponse finale est ta liste de constats "
            "(sévérité, fichier:ligne, preuve).\n")


def consigne_opus(e: dict, plan: dict, rac: Path, exclus: list[str], constats: str | None) -> str:
    """`constats` None (M12) : la même consigne sans la liste ; la phrase qui demande de la reprendre devient celle
    d'une relecture complète, sinon la règle des passes suivantes du reviewer la limiterait à un diff vide."""
    s = plan["stories"][e["story"]]
    clone = bp.chemin_posix(dossier_clone(rac, e))
    spec = bp.chemin_posix(rac / "specs" / f"{e['story']}.md")
    dans_clone = [n for n in exclus if (dossier_clone(rac, e) / n).is_file()]
    reprise = ("Relève tes constats sur tout ce diff, même sur du code inchangé depuis la passe précédente : vérifie "
               "chacun, corrige")
    liste = "\n"
    if constats is not None:
        # M11 : la relecture complète de M12, plus la liste ; M8 et M9 : la liste seule, consigne inchangée
        reprise = ("Reprends un par un les constats de la liste ci-dessous"
                   + (" et relève aussi les tiens sur tout ce diff" if plan["phase"] == 5 else "")
                   + ", même sur du code inchangé depuis la passe précédente : vérifie chacun, corrige")
        liste = f"\n\nListe des constats :\n\n{constats.strip()}\n"
    # phase 5 : les clones des deux bras sont voisins ; phases 3 et 4 : consigne inchangée
    isole = (" Ne lis aucun fichier et n'explore aucun dossier hors du clone, sauf la spec ci-dessous, même par une "
             "commande." if plan["phase"] == 5 else "")
    return (f"Tu relis la story {e['story']} dans le clone jetable {clone} (dépôt {s['depot']}, base {s['base']} ; "
            "sans remote ; la branche locale « main » est calée sur la base ; pas de CI de branche : état "
            "« absente »). N'écris rien hors du clone ; pas de push, aucune fusion, aucun rebase."
            f"{isole}\n\n"
            f"La spec de la story est dans le fichier {spec} ({s['spec_lignes']} lignes) : lis-la, sans jamais la "
            f"modifier. Relis le diff {s['base']}..HEAD. C'est la passe suivante de la section « ## Revue » de la "
            f"spec de story du clone ({', '.join(dans_clone) or s['spec']} ; si le clone n'en a pas, copie d'abord "
            f"{spec} au chemin {s['spec']}).\n\n"
            f"{reprise} les constats Important réels, consigne la passe et commite. Aucun "
            "correctif à faire est un résultat possible. Rapport final court, en réponse, sans fichier de rapport."
            f"{liste}")


def appelle_m8(plan: dict, rac: Path, e: dict, role: str, consigne: str, delai: int,
               claude: tuple[str, list[str]] | None = None) -> tuple[dict, int]:
    """Un appel lancer_role.py de M8 ou M9, sorties dans out/<essai>/<role> : `opus` ou `opus-N` (reviewer, claude),
    sinon l'avis Antigravity (second-avis), `neon` ou `helium`. `claude` (banc_p6.py) : (rôle du kit, options) d'un
    appel Claude, `role` ne nommant alors que son dossier."""
    out, clone = rac / "out" / e["id"].replace("/", "__"), dossier_clone(rac, e)
    fichier = rac / "prompts" / f"{out.name}__{role}.txt"
    fichier.parent.mkdir(parents=True, exist_ok=True)
    fichier.write_text(consigne, encoding="utf-8")
    if claude is None and role.startswith("opus"):
        claude = ("reviewer", ["--modele", "opus", "--effort", EFFORT_OPUS, "--max-price", str(MAX_OPUS_USD)])
    harnais, nom = ("claude", claude[0]) if claude else ("antigravity", "second-avis")
    cmd = [sys.executable, str(bp.LANCER_ROLE), "--harnais", harnais, "--role", nom, "--story", e["story"],
           "--worktree", str(clone), "--base", plan["stories"][e["story"]]["base"], "--consigne", str(fichier),
           "--rapport", str(out / role / "rapport.md"), "--time-limit", str(delai)]
    env = env_chaine()
    if not claude:
        cmd += ["--modele", agy(plan)["modele"]]
        for p in lectures_interdites(plan, rac, clone, [*entrees_dev(e, rac), out / "entree"]):
            cmd += ["--interdire-lecture", bp.chemin_posix(p)]
    else:
        cmd += claude[1]
        env.update(BASH_DEFAULT_TIMEOUT_MS="600000", BASH_MAX_TIMEOUT_MS=bp.BASH_MS)
    (out / role).mkdir(parents=True, exist_ok=True)
    rc, _, err = bp.run_cmd(cmd, cwd=bp.KIT, env=env, timeout=delai + 900,
                            stdout_file=out / role / "lancer_role.out")
    if err:
        (out / role / "lancer_role.err").write_text(err, encoding="utf-8")
    appel = bp.lit_json(out / role / "appel.json")
    code = appel.get("code", rc)
    bp.journal_append(e["config"], nom, harnais, e["story"], e["essai"], code, appel.get("incident") or "", None,
                      str(out / role / "appel.json"), plan["phase"])
    return appel, code


def lit_rapport(p: Path) -> str:
    return p.read_text(encoding="utf-8", errors="replace") if p.is_file() else ""


def controle_neon(e: dict, plan: dict, rac: Path, res: dict, appel: dict, code: int) -> str:
    """Contrôle la trace et l'isolement de l'avis Antigravity (Neon en M8, Helium en M9). Rend sa liste de constats ;
    tout défaut est un incident."""
    cfg, nom = e["config"], agy(plan)["nom"]
    out, clone = rac / "out" / e["id"].replace("/", "__"), dossier_clone(rac, e)
    if appel.get("harnais") != "antigravity":
        res["incidents"].append(f"{cfg} : aucun appel lancer_role.py vers Antigravity (manquement au protocole)")
        return ""
    if code in (3, 64):  # rejouer ne changerait rien : ni agy ni commande valide
        res["incidents"].append(f"{cfg} : Antigravity non lancé (code {code} : {appel.get('incident')})")
        return ""
    flux = out / nom.lower() / "rapport.md.stdout.txt"
    conv, modele, _ = cr.lit_flux(flux)
    res["version_agy"], res[f"modele_{nom.lower()}"] = appel.get("version_cli"), modele or None
    outils = outils_agy(flux)
    zones = [*zones_controle(plan, rac), ("autre conversation", brain())]
    permis = [clone, *entrees_dev(e, rac), out / "entree"] + ([brain() / conv] if conv else [])
    acces = acces_interdits(outils, zones, permis, clone)
    aboutis = [a for a in acces if not a.endswith("(refusé)")]
    if aboutis:
        res["incidents"].append(f"{cfg} : accès interdit de {nom} : " + resume(aboutis))
    if len(acces) > len(aboutis):
        res["notes"].append(f"lectures refusées à {nom} : " + resume([a for a in acces if a not in aboutis]))
    texte = lit_rapport(out / nom.lower() / "rapport.md")
    if not texte.strip():  # réponse vide d'agy, même en SUCCESS : un échec, pas un avis vide
        res["incidents"].append(f"{nom} : réponse vide (code {code} : {appel.get('incident')})")
    elif code != 0:
        res["incidents"].append(f"{nom} : lancer_role code {code} : {appel.get('incident')}")
    elif not outils:
        res["incidents"].append(f"flux de {nom} sans outil : accès non contrôlés")
    return texte


def venv_importe(clone: Path, source: Path) -> bool:
    cible = cr._norme(source.resolve())
    return any(cible in cr._norme(p.read_text(encoding="utf-8", errors="replace"))
               for m in ("Lib", "lib/*") for p in clone.glob(f".venv/{m}/site-packages/*.pth"))


def avis_agy(e: dict, plan: dict, rac: Path, res: dict, delai: int) -> tuple[list[str], str, list[str]]:
    """Clone rendu aveugle, avis Antigravity, contrôles, clone rendu. Rend (fichiers cachés, constats, harnais
    appelés). Tout défaut est un incident : Opus n'est alors pas payé."""
    s, cfg, nom = plan["stories"][e["story"]], e["config"], agy(plan)["nom"]
    out, clone = rac / "out" / e["id"].replace("/", "__"), dossier_clone(rac, e)
    exclus = fichiers_revue(clone, s["base"], s["spec"])
    if cfg == "M9":
        exclus = sorted({*exclus, *specs_dev(clone, s["base"], s["spec"])})
    diff = diff_neon(clone, s["base"], exclus)
    if not diff.strip():
        res["incidents"].append("diff vide")
        return exclus, "", []
    (out / "entree").mkdir(parents=True, exist_ok=True)
    (out / "entree" / "diff.patch").write_text(diff, encoding="utf-8")
    consigne = consigne_neon(e, plan, rac, out / "entree" / "diff.patch")
    raison = fuite({"consigne": consigne, "diff": diff,
                    "spec": (rac / "specs" / f"{e['story']}.md").read_text(encoding="utf-8")}, e["story"])
    if raison:
        res["incidents"].append(f"{cfg} : entrées de {nom} refusées, aucun appel : {raison}")
        return exclus, "", []
    appeles, constats = [], ""
    try:
        raison = cache_revue(clone, s["base"], s["tete"], exclus, out / GIT_COMPLET)
        if raison:
            res["incidents"].append(f"clone de {nom}, aucun appel : {raison}")
        else:
            note_lancement(out, res, None)  # sur disque avant d'engager : un pilote coupé compte la réserve
            appel, code = appelle_m8(plan, rac, e, nom.lower(), consigne, delai)
            res["code"] = code
            constats = controle_neon(e, plan, rac, res, appel, code)
            appeles = [] if code in (3, 64) else ["antigravity"]
    finally:
        raison = rend_git(clone, out / GIT_COMPLET)
    if raison:
        res["incidents"].append(f"clone après {nom} : {raison}")
    return exclus, constats, appeles


def controle_opus(e: dict, plan: dict, rac: Path, res: dict, appel: dict, code: int, role: str = "opus",
                  libelle: str = "Opus", de: str = "d'Opus") -> list[str]:
    """Rapport, modèles servis et accès d'un appel d'Opus (en phase 6, de tout rôle Claude). Rend les accès aboutis hors de son clone."""
    out, clone = rac / "out" / e["id"].replace("/", "__"), dossier_clone(rac, e)
    rapport = out / role / "rapport.md"
    reprise = bp.reprend_stdout(rapport)  # le reviewer répond sur la sortie standard
    if code not in (0, 1) or (code == 1 and not reprise):
        res["incidents"].append(f"{libelle} : lancer_role code {code} : {appel.get('incident')}")
    if not lit_rapport(rapport).strip():
        res["incidents"].append(f"{libelle} : rapport vide")
    res["version_claude"] = appel.get("version_cli")
    modeles = modeles_claude(appel)
    res["modeles"] = sorted({*res.get("modeles", []), *modeles})
    res["ecarts"] = [f"modèle servi {m}, absent de R0" for m in res["modeles"]
                     if m not in plan["reference"]["modeles"]]
    if not modeles:
        res["notes"].append("modèles servis non lus (transcriptions Claude introuvables)")
    # R0 n'était ni isolé ni relu : un accès est noté, à lire avec le résultat, sans annuler l'essai
    acces = acces_interdits(outils_claude(appel), zones_controle(plan, rac), [clone, *entrees_dev(e, rac)], clone)
    aboutis = [a for a in acces if not a.endswith("(refusé)")]
    if aboutis:
        res["notes"].append(f"accès {de} hors de son clone : " + resume(aboutis))
        print(f"AVIS {e['id']} : {res['notes'][-1]}", flush=True)
    for x in res["ecarts"]:
        print(f"ÉCART à soumettre à Anaël ({e['id']}) : {x}", flush=True)
    return aboutis


def controle_livre(e: dict, plan: dict, rac: Path, res: dict, depart: str, sans_oracles: bool) -> None:
    """Contrôles Git, oracles et artefacts du livré d'un essai parti de R0."""
    s = plan["stories"][e["story"]]
    out, clone = rac / "out" / e["id"].replace("/", "__"), dossier_clone(rac, e)
    if bp.git(["merge-base", "--is-ancestor", depart, "HEAD"], clone)[0] != 0:
        quoi = {"M9": "SHA du dev de R0", "R0-S": "SHA du dev"}.get(e["config"], "HEAD de R0")
        res["incidents"].append(f"{e['config']} : {quoi} non ancêtre du livré")
    if bp.git(["log", "--merges", "--oneline", f"{s['base']}..HEAD"], clone)[1].strip():
        res["incidents"].append("merge présent dans l'historique")
    if bp.git(["status", "--porcelain"], clone)[1].strip():
        res["notes"].append("clone non propre après Opus : seul le livré commité est jugé")
    if not sans_oracles:
        cmdo = bp.ORACLES.get(s["depot"])
        if cmdo:
            res["oracles_rc"] = bp.run_cmd(cmdo, cwd=clone, timeout=3600, stdout_file=out / "oracles.log")[0]
        cra = clone / ".claude" / "cost-kit" / "controle_rapide.py"
        res["controle_rc"] = (bp.run_cmd(["uv", "run", "python", str(cra)], cwd=clone, timeout=900,
                                         stdout_file=out / "controle.log")[0] if cra.exists() else "absent")
    (out / "gitlog.txt").write_text(bp.git(["log", "--oneline", f"{s['base']}..HEAD"], clone)[1], encoding="utf-8")
    (out / "diffstat.txt").write_text(bp.git(["diff", "--stat", s["base"], "HEAD"], clone)[1], encoding="utf-8")
    bp.run_cmd(["git", "diff", "--binary", s["base"], "HEAD"], cwd=clone, stdout_file=out / "livre.patch")
    if (clone / s["spec"]).exists():
        shutil.copy(clone / s["spec"], out / "spec-finale.md")


def joue_m8(e: dict, plan: dict, rac: Path, res: dict, head: str, delai: int, sans_oracles: bool) -> list[str]:
    """Les deux appels et les contrôles, sur le clone prêt. Rend les harnais effectivement appelés."""
    exclus, constats, appeles = avis_agy(e, plan, rac, res, delai)
    if res["incidents"]:  # essai non retenu ou avis absent : Opus n'est pas payé
        return appeles
    appel, code = appelle_m8(plan, rac, e, "opus", consigne_opus(e, plan, rac, exclus, constats), delai)
    res["code"] = code
    controle_opus(e, plan, rac, res, appel, code)
    controle_livre(e, plan, rac, res, head, sans_oracles)
    return appeles if code in (3, 64) else [*appeles, "claude"]


def cout_harnais(out: Path, harnais: str) -> float:
    try:
        with open(out / "mesure-appels" / "par-story.csv", encoding="utf-8") as f:
            return sum(float(r.get("cout_usd") or 0) for r in csv.DictReader(f) if r.get("harnais") == harnais)
    except OSError:
        return 0.0


def exec_m8(e: dict, plan: dict, rac: Path, head: str, delai: int, sync: bool = True, sans_oracles: bool = False,
            report: dict | None = None, joue=None, depart: str | None = None) -> dict:
    """Un essai M8 ou M9. `head` : livré de R0 ; `depart` : commit d'où repart l'essai (M9 : SHA du dev de R0) ;
    `joue` : les appels (défaut : ceux de M8). `cout_usd` : ces appels seuls, R0 déjà payé exclu ; None : compté à la
    réserve."""
    s, sid, k, cfg = plan["stories"][e["story"]], e["story"], e["essai"], e["config"]
    out, clone = rac / "out" / e["id"].replace("/", "__"), dossier_clone(rac, e)
    depart, joue = depart or head, joue or joue_m8
    source = dossier_clone(rac, next(x for x in plan["r0"] if x["id"] == e["source"]))
    res = {"id": e["id"], "config": cfg, "story": sid, "essai": k, "source": e["source"], "head_r0": head,
           "incidents": [], "notes": [], "debut": bp.maintenant()}
    if cfg == "M9":
        res["sha_dev"] = depart
    ancien = bp.archive_rejeu(e, out, res, report)
    out.mkdir(parents=True, exist_ok=True)
    note_lancement(out, res, 0.0)
    if ancien:  # après la trace : la suppression est longue
        bp.rmtree_force(clone)
    avant, emp_avant = etat_source(source), bp.empreinte(rac)
    appeles: list[str] = []
    ok, msg = cree_clone(source, s["depot"], s["base"], s["tete"], clone, livre=depart, sync=sync)
    if not ok:
        res["incidents"].append("clone : " + msg[:300])
    elif depart != head and bp.git(["cat-file", "-e", head], clone)[0] == 0:
        bp.rmtree_force(clone)
        res["incidents"].append(f"{cfg} : la suite de R0 est lisible dans le clone, aucun appel")
    elif sync and s["depot"] in bp.ORACLES and not bp.venv_pret(clone):
        res["incidents"].append("clone sans venv garni")
    elif venv_importe(clone, source):
        res["incidents"].append(f"le venv du clone {cfg} importe le clone R0")
    else:
        appeles = joue(e, plan, rac, res, depart, delai, sans_oracles)
        res["head_apres"] = bp.git(["rev-parse", "HEAD"], clone)[1].strip()

    emp_apres = bp.empreinte(rac)
    diffs = sorted(c for c in set(emp_avant) | set(emp_apres) if emp_avant.get(c) != emp_apres.get(c))
    if diffs:
        res["incidents"].append("ÉCRITURE HORS CLONE : " + "; ".join(diffs))
    if etat_source(source) != avant:
        res["incidents"].append(f"{cfg} : clone R0 d'origine modifié (HEAD ou git status)")
    res["cout_usd"] = bp.cout_appels(out) if appeles else 0.0
    for h in appeles:
        if res["cout_usd"] is None or not cout_harnais(out, h):
            res["cout_usd"] = None
            res["incidents"].append(f"coût non mesuré ({h}), essai compté {bp.cout_compte(e, res):.2f} $")
            break
    if res.pop("non_mesure", False):  # M9 : une passe au moins sans coût lu, la somme serait trop basse
        res["cout_usd"] = None
        res["incidents"].append(f"coût non mesuré (une passe), essai compté {res['cout_reserve_usd']:.2f} $")
    if res["cout_usd"] is not None:
        res.pop("cout_reserve_usd", None)
    bp.journal_append(cfg, "essai", "-", sid, k, res.get("code", 125), "; ".join(res["incidents"])[:300],
                      res["cout_usd"], str(out / "mesure-appels" / "par-story.csv"), plan["phase"])
    res["a_rejouer"] = bool(res["incidents"])
    res.update(termine=True, fin=bp.maintenant())
    bp.ecrit_json(out / "resultat.json", res)
    return res


def garde_m8(plan: dict, rac: Path, e: dict, sans_quota: bool) -> str | None:
    """Garde-fous avant chaque essai parti de R0, donc avant son premier appel."""
    total, prevu = plan["plafonds"]["total"], engage(rac, plan) + bp.reserve_essai(e)
    if prevu > total:
        return f"plafond : {prevu:.2f} $ avec cet essai {e['config']} (plafond {total:.0f} $). Prévenir Anaël."
    raison = agents_differents(plan) or bp.quota_haut(sans_quota)
    if raison:
        return raison
    pool = bp.pool_non_pagine_go()
    if pool is not None and pool >= bp.SEUIL_POOL_GO:
        return f"pool non paginé à {pool:.2f} Go (seuil {bp.SEUIL_POOL_GO:g} Go)"
    if e["config"] == "M12":  # aucun appel Antigravity : ni agy ni quota Gemini à demander
        return None
    if plan["phase"] == 5 and not role_sait_lancer_agy():
        return "lancer_role.py ne sait pas lancer antigravity (story N.1 absente)"
    exe = cr.exe_agy()
    if exe is None:
        return "agy introuvable (PATH et %LOCALAPPDATA%/agy/bin)"
    return cr.quota_gemini(exe)[1]


def jouer_m8(plan: dict, rac: Path, only=None, rejouer=False, delai=None, sync=True, sans_oracles=False,
             sans_quota=False, joue=None, depart=None) -> int:
    """Essais M8, ou ceux d'un autre plan avec `joue` et `depart` (banc_p4.py, banc_p5.py), un à la fois."""
    essais, phase = relus(plan), plan["phase"]
    cfg = "/".join(sorted({e["config"] for e in essais}))
    inconnus = sorted(set(only or []) - {e["id"] for e in essais})
    if inconnus:
        print(f"--only : identifiants {cfg} inconnus (id complet attendu, ex. P{phase}/{essais[0]['config']}/usine-6-12/e1) :",
              ", ".join(inconnus))
        return 64
    if phase != 5 and not role_sait_lancer_agy():  # phase 5 : testé par essai (garde_m8), M12 n'en a pas besoin
        print("ARRÊT : lancer_role.py ne sait pas lancer antigravity (story N.1 absente).")
        return 3
    if [sid for sid in plan["stories"] if not (rac / "specs" / f"{sid}.md").is_file()]:
        print("ARRÊT : specs absentes : lancer `prep` d'abord")
        return 3
    echecs, de_suite = 0, 0
    for e in essais:
        if only and e["id"] not in only:
            continue
        if not bp.a_jouer(rac, e, rejouer):
            a_revoir = resultat(rac, e).get("a_rejouer")
            echecs += bool(a_revoir)
            print(f"SAUTÉ {e['id']} : en échec, à soumettre à Anaël (--rejouer)" if a_revoir
                  else f"déjà joué : {e['id']}")
            continue
        source = next(x for x in plan["r0"] if x["id"] == e["source"])
        head, raison = livre_pret(rac, source, demande=False)
        sha = None
        if not raison and depart:
            sha, raison = depart(rac, plan, source, head)
        if raison:
            echecs += 1
            print(f"SAUTÉ {e['id']} : R0 : {raison}")
            continue
        raison = garde_m8(plan, rac, e, sans_quota)
        if raison:
            print("ARRÊT :", raison)
            return 3
        print(f"[{bp.maintenant()}] DÉBUT {e['id']}", flush=True)
        report: dict = {}
        try:
            r = exec_m8(e, plan, rac, head, delai or agy(plan)["time_limit"], sync, sans_oracles, report, joue, sha)
        except Exception as ex:  # noqa: BLE001 - consigné à rejouer, compté à sa réserve
            r = bp.essai_en_echec(e, rac, ex, report)
        print(f"[{bp.maintenant()}] FIN {e['id']} code={r.get('code')} coût={r.get('cout_usd')} "
              f"incidents={r['incidents']}", flush=True)
        echecs += bool(r["incidents"])
        if any(": plafond : " in str(i) for i in r["incidents"]):
            print("ARRÊT : plafond atteint pendant l'essai. Prévenir Anaël.")
            return 3
        de_suite = de_suite + 1 if r["incidents"] else 0
        if de_suite >= cr.ECHECS_DE_SUITE:
            print(f"ARRÊT : {cr.ECHECS_DE_SUITE} essais en échec de suite. Lire out/P{phase}__{e['config']}__*/resultat.json.")
            return 3
    if echecs:
        print(f"{echecs} essai(s) {cfg} en échec ou sauté(s) : la même commande rejoue une fois un échec technique.")
        return 1
    print(f"{cfg} TERMINÉ")
    return 0


# ---------------------------------------------------------------- juge

def alias_juge(plan: dict) -> str | None:
    """Alias Vibe du modèle du juge à l'effort du plan : `--model` de Vibe prend un alias, comme en M1."""
    j = plan["juge"]
    return next((m.get("alias") or m.get("name") for m in bp.modeles_vibe()
                 if m.get("name") == j["modele"] and m.get("thinking") == j["effort"]), None)


def env_juge() -> dict:
    """Sans variable qui nomme le banc ou le dépôt du kit ; `uv run` prend le venv du clone tel quel."""
    return {k: v for k, v in cr.env_juge().items()
            if not k.upper().startswith("BANC_") and k.upper() not in ("PWD", "OLDPWD")}


def commande_juge(plan: dict, x: dict, clone: Path, appel: Path, alias: str, delai: int) -> list[str]:
    j, s = plan["juge"], plan["stories"][x["story"]]
    return [sys.executable, str(bp.LANCER_ROLE), "--harnais", j["harnais"], "--role", "second-avis",
            "--story", x["story"], "--worktree", str(clone), "--base", s["base"],
            "--consigne", str(appel / "consigne.md"), "--rapport", str(appel / "rapport.md"),
            "--time-limit", str(delai), "--max-price", str(j["max_price"]), "--modele", alias, "--effort", j["effort"]]


def etat_source(clone: Path) -> tuple[str, str]:
    """HEAD et statut, sans que `git status` ne réécrive l'index du clone lu."""
    return (bp.git(["rev-parse", "HEAD"], clone)[1].strip(),
            bp.git(["--no-optional-locks", "status", "--porcelain"], clone)[1].rstrip())


def sessions_appel(appel: dict) -> list[Path]:
    ids = [s["id"] for s in appel.get("sessions") or [] if isinstance(s, dict) and isinstance(s.get("id"), str)]
    return [racine_vibe() / i for i in ids if Path(i).name == i and (racine_vibe() / i).is_dir()]


def joue_jugement(plan: dict, rac: Path, x: dict, head: str, alias: str, delai: int, sync: bool) -> dict:
    """Un livré jugé dans un clone jetable. Écrit out/jugement.json, ou out/echec-*.json."""
    s, nom = plan["stories"][x["story"]], plan["clones_juge"][x["id"]]
    h = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    d, clone, entree = rac / "juge" / nom, rac / CLONES_JUGE / nom, rac / cr.ENTREES / nom
    appel_d = d / f"appel-{h}"
    source = dossier_clone(rac, x)
    avant = etat_source(source)
    donnees = {"id": x["id"], "config": x["config"], "story": x["story"], "essai": x["essai"], "head": head,
               "total_cost_usd": 0.0, "erreur": "", "isolement": False, "result": "", "incidents": []}
    code = 125
    echec = d / "out" / f"echec-{h}.json"
    try:
        ok, msg = cree_clone(source, s["depot"], s["base"], s["tete"], clone, livre=head, sync=sync)
        diff = bp.git(["diff", f"{s['base']}..HEAD"], clone)[1] if ok else ""
        if not ok:
            donnees["erreur"] = "clone du juge : " + msg[:300]
        elif not diff.strip():
            donnees["erreur"] = "diff vide"
        elif sync and not bp.venv_pret(clone):
            donnees["erreur"] = "clone du juge sans venv garni"
        else:
            # seul dossier donné au juge ; vidé à chaque appel
            bp.rmtree_force(entree.parent)
            entree.mkdir(parents=True)
            appel_d.mkdir(parents=True)
            shutil.copyfile(cr.CONSIGNE, entree / cr.CONSIGNE.name)
            (entree / "diff.patch").write_text(diff, encoding="utf-8")
            spec = (rac / "specs" / f"{x['story']}.md").read_text(encoding="utf-8")
            (entree / "spec-et-fiches.md").write_text(bp.spec_et_fiches(spec, x["story"]), encoding="utf-8")
            (appel_d / "consigne.md").write_text(cr.consigne({"worktree": bp.chemin_posix(clone)}, entree),
                                                 encoding="utf-8")
            donnees["total_cost_usd"] = None  # payé dès le lancement : écrit avant, au cas où le pilote serait coupé
            bp.ecrit_json(echec, {**donnees, "erreur": "jugement interrompu"})
            code = appelle_juge(plan, rac, x, clone, entree, appel_d, alias, delai, donnees)
    except Exception as ex:  # noqa: BLE001 - consigné comme un échec, avec son coût
        donnees["erreur"] = f"exception du pilote : {type(ex).__name__}: {bp.masquer(str(ex))[:300]}"
    finally:
        bp.rmtree_force(clone)
        bp.rmtree_force(entree)
    if etat_source(source) != avant:
        donnees["incidents"].append("clone d'origine du livré modifié pendant le jugement")
    fichier = echec if donnees["erreur"] else d / "out" / "jugement.json"
    bp.ecrit_json(fichier, donnees)
    if fichier != echec:
        echec.unlink(missing_ok=True)
    bp.journal_append(x["config"], "juge", plan["juge"]["harnais"], x["story"], x["essai"], code,
                      "; ".join(t for t in [donnees["erreur"], *donnees["incidents"]] if t)[:300],
                      donnees["total_cost_usd"], str(fichier), plan["phase"])
    return donnees


def appelle_juge(plan, rac, x, clone, entree, appel_d, alias, delai, donnees) -> int:
    cmd = commande_juge(plan, x, clone, appel_d, alias, delai)
    with open(appel_d / "lancer_role.out", "wb") as f:
        try:
            rc = subprocess.run(cmd, cwd=bp.KIT, env=env_juge(), stdin=subprocess.DEVNULL, stdout=f,
                                stderr=subprocess.STDOUT, timeout=delai + 900).returncode
        except subprocess.TimeoutExpired:
            rc = 124
    a = bp.lit_json(appel_d / "appel.json")
    code = a.get("code", rc)
    rapport = appel_d / "rapport.md"
    texte = rapport.read_text(encoding="utf-8", errors="replace") if rapport.is_file() else ""
    sessions = sessions_appel(a)
    modeles = sorted({str(((bp.lit_json(p / "meta.json").get("config")) or {}).get("model_name") or "")
                      for p in sessions} - {""})
    cout = bp.cout_appels(appel_d) or None  # 0 : session non trouvée, donc non mesurée
    if code in (3, 64) and not sessions:
        cout = 0.0  # rien n'a été lancé
    outils = [o for p in sessions for o in outils_vibe(p)]
    zones = [*zones_controle(plan, rac), ("autre session", racine_vibe())]
    acces = acces_interdits(outils, zones, [clone, entree, *sessions], clone)
    if not a:
        donnees["erreur"] = f"appel.json absent (rc {rc})"
    elif code not in (0, 4):  # 4 : écriture dans le clone jetable, sans effet sur le livré
        donnees["erreur"] = f"lancer_role code {code} : {a.get('incident')}"
    elif not texte.strip():
        donnees["erreur"] = "rapport vide"
    elif acces:
        donnees.update(erreur="isolement du juge : " + resume(acces), isolement=True)
    elif not outils:  # il doit au moins lire la consigne : session absente ou de format inconnu
        donnees.update(erreur="isolement du juge : aucun outil lu dans sa session, accès non contrôlés", isolement=True)
    elif modeles != [plan["juge"]["modele"]]:
        donnees["erreur"] = f"modèle réel {', '.join(modeles) or 'inconnu'} au lieu de {plan['juge']['modele']}"
    if code == 4:
        donnees["incidents"].append("écriture dans le clone du juge")
    if cout is None:
        donnees["incidents"].append(f"coût non mesuré (compté {plan['juge']['max_price']:g} $)")
    donnees.update(total_cost_usd=cout, result=texte, modeles_reels=modeles, outil=f"vibe {a.get('version_cli')}",
                   duree_s=a.get("duree_s"), appel=appel_d.name)
    return code


def juger(plan: dict, rac: Path, only=None, rejouer=False, delai=None, sync=True) -> int:
    """Juge les livrés présents, dans l'ordre du plan. Ne dépend ni d'agy, ni d'une chaîne M7 jouée."""
    livres = {x["id"]: x for x in plan["r0"] + plan["essais"] + relus(plan)}
    inconnus = sorted(set(only or []) - set(livres))
    if inconnus:
        print("--only : identifiants inconnus (id complet attendu, ex. P2/R0/usine-6-12/e1) :", ", ".join(inconnus))
        return 64
    raison = agents_differents(plan)
    alias = alias_juge(plan)
    if raison is None and alias is None:
        raison = f"Vibe : modèle {plan['juge']['modele']}/{plan['juge']['effort']} absent de config.toml"
    if raison is None and shutil.which(plan["juge"]["harnais"]) is None:
        raison = "vibe absent du PATH"
    if raison is None and [sid for sid in plan["stories"] if not (rac / "specs" / f"{sid}.md").is_file()]:
        raison = "specs absentes : lancer `prep` d'abord"
    if raison:
        print("ARRÊT :", raison)
        return 3
    ecrit_correspondance(plan, rac)
    bp.rmtree_force(rac / CLONES_JUGE)  # restes d'un jugement coupé
    echecs, de_suite = 0, 0
    for cid in plan["contre_revues"]:
        if only and cid not in only:
            continue
        x, sortie = livres[cid], rac / "juge" / plan["clones_juge"][cid] / "out"
        head, raison = livre_pret(rac, x, demande=bool(only))
        if raison:
            print(f"SAUTÉ {cid} : {raison}")
            continue
        fait = sortie / "jugement.json"
        if fait.exists() and not rejouer and bp.lit_json(fait).get("head") == head:
            print("déjà jugé :", cid)
            continue
        ecartes = [p for p in sortie.glob("echec-*.json")
                   if bp.lit_json(p).get("isolement") and bp.lit_json(p).get("head") == head]
        if len(ecartes) > REJEUX_ISOLEMENT and not rejouer:
            print(f"SAUTÉ {cid} : {len(ecartes)} jugements écartés pour isolement ; à soumettre à Anaël (--rejouer)")
            echecs += 1
            continue
        paye, total = engage(rac, plan), plan["plafonds"]["total"]
        if paye + plan["juge"]["max_price"] > total:
            print(f"ARRÊT : plafond {total:.0f} $ : {paye:.2f} $ engagés et {plan['juge']['max_price']:g} $ de "
                  "réserve. Prévenir Anaël.")
            return 3
        if fait.exists():  # son coût reste au cumul
            fait.rename(sortie / f"ancien-{datetime.now():%Y%m%d-%H%M%S-%f}.json")
        print(f"[{bp.maintenant()}] DÉBUT jugement {cid}", flush=True)
        r = joue_jugement(plan, rac, x, head, alias, delai or plan["juge"]["time_limit"], sync)
        print(f"[{bp.maintenant()}] FIN jugement {cid} coût={r['total_cost_usd']} "
              f"{'ÉCHEC ' + r['erreur'] if r['erreur'] else 'ok'}", flush=True)
        for i in r["incidents"]:
            print("  INCIDENT :", i)
        echecs += bool(r["erreur"])
        de_suite = de_suite + 1 if r["erreur"] else 0
        if de_suite >= cr.ECHECS_DE_SUITE:
            print(f"ARRÊT : {cr.ECHECS_DE_SUITE} échecs de suite. Lire juge/*/out/echec-*.json.")
            return 3
    if echecs:
        print(f"{echecs} jugement(s) en échec ou sauté(s) : relancer la même commande pour les rejouer.")
        return 1
    print("JUGEMENTS TERMINÉS")
    return 0


# ---------------------------------------------------------------- prep, statut, bilan

def prep(plan: dict, rac: Path, sync: bool = True) -> int:
    print("racine :", bp.masquer(rac))
    absents = bp.prep_sources(plan, rac)
    if absents:
        print("ARRÊT : entrées absentes de GitHub, rien n'est préparé :")
        for a in absents:
            print(" -", a)
        return 2
    for nom in dossiers(plan):
        (rac / nom).mkdir(parents=True, exist_ok=True)
    for sid in plan["stories"]:
        print("spec :", bp.masquer(bp.prep_spec(plan, rac, sid)))
    ecrit_correspondance(plan, rac)
    echecs = 0
    for e in plan["essais"]:
        if bp.clone_pret(rac / "clones" / e["clone"]):
            print("clone déjà prêt :", e["clone"])
            continue
        if resultat(rac, e):  # chaîne jouée : son clone porte le livré à juger
            print("clone d'un essai joué, gardé :", e["clone"])
            continue
        ok, msg = cree_clone_chaine(e, plan, rac, sync=sync)
        echecs += not ok
        print("clone", e["clone"], "OK" if ok else "ÉCHEC " + msg[:200], flush=True)
    for x in plan["r0"]:
        raison = livre_pret(rac, x, demande=False)[1]
        if raison:
            print(f"AVIS {x['id']} : {raison}")
    agy_au_plan = "neon" in plan or "agy" in plan  # phase 6 : aucun dev Antigravity, pas de commande à mesurer
    for avis in [agents_differents(plan), *(commandes_trop_longues(plan, rac) if agy_au_plan else [])]:
        if avis:
            print("AVIS :", avis)
    return 1 if echecs else 0


def statut(plan: dict, rac: Path) -> None:
    for x in [x for x in plan["r0"] if x["id"] in plan["clones_juge"]] + plan["essais"] + relus(plan):
        r = resultat(rac, x)
        etat = "non joué" if not r else ("à rejouer" if r.get("a_rejouer") else "fait")
        j = bp.lit_json(rac / "juge" / plan["clones_juge"][x["id"]] / "out" / "jugement.json")
        jugement = "non jugé" if not j else ("jugé" if j.get("head") == r.get("head_apres") else "jugement périmé")
        print(f"{x['id']:28s} {etat:10s} coût={r.get('cout_usd')} incidents={len(r.get('incidents', []))} {jugement}")
    p = plan["plafonds"]
    part = (f"{bp.cout_cumule(rac, plan):.2f} $ de chaînes {plan['essais'][0]['config']} (plafond "
            f"{p['chaines']:.0f} $)" if plan["essais"]
            else f"{bp.cout_cumule(rac, {'essais': relus(plan)}):.2f} $ d'essais")
    print(f"engagé : {engage(rac, plan):.2f} $ sur {p['total']:.0f} $, dont {part} et {cout_juge(rac, plan):.2f} $ de juge")
    print("agents installés :", agents_differents(plan) or "identiques à ceux de R0")


def bilan(plan: dict, rac: Path) -> Path:
    """bilan/bilan-p3.csv : un livré par ligne. Coût de M8 : celui de R0 plus ses deux appels. Les rejeux sont payés
    mais hors de `cout_usd` : leur coût a sa colonne et sa ligne."""
    p = rac / "bilan" / "bilan-p3.csv"
    p.parent.mkdir(parents=True, exist_ok=True)
    r0 = {x["id"]: resultat(rac, x).get("cout_usd") for x in plan["r0"]}
    couts: dict = {}
    non_mesures: dict = {}
    rejeux: dict = {}
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["config", "story", "essai", "cout_usd", "oracles_rc", "code", "incidents", "jugement", "cout_juge",
                    "rejeux", "incidents_precedents", "version_claude", "modeles", "ecarts", "cout_rejeux"])
        for x in plan["r0"] + sorted(plan["essais"], key=lambda y: (y["story"], y["essai"])) + plan["m8"]:
            r, sortie = resultat(rac, x), rac / "juge" / plan["clones_juge"][x["id"]] / "out"
            cout, cle = r.get("cout_usd"), (x["story"], x["config"])
            rejeux[cle] = rejeux.get(cle, 0) + (r.get("rejeux_precedents") or 0)
            if x["config"] == "M8" and cout is not None:
                cout = None if r0[x["source"]] is None else round(cout + r0[x["source"]], 4)
            if cout is not None:
                couts.setdefault((x["story"], x["config"]), []).append(cout)
            elif r:
                non_mesures[x["story"], x["config"]] = non_mesures.get((x["story"], x["config"]), 0) + 1
            j = bp.lit_json(sortie / "jugement.json")
            if j and j.get("head") != r.get("head_apres"):
                j = {}
            w.writerow([x["config"], x["story"], x["essai"], cout, r.get("oracles_rc"), r.get("code"),
                        " | ".join(r.get("incidents", [])), bp.masquer(sortie / "jugement.json") if j else "",
                        j.get("total_cost_usd"), r.get("rejeux") or 0, " | ".join(r.get("incidents_precedents", [])),
                        r.get("version_claude"), " ".join(r.get("modeles", [])), " | ".join(r.get("ecarts", [])),
                        r.get("rejeux_precedents") or 0])
    for sid in plan["stories"]:
        for cfg in ("R0", "M7", "M8"):
            liste = couts.get((sid, cfg), [])
            ligne = f"{sid} {cfg} : {sum(liste):.2f} $ sur {len(liste)} essai(s)"
            reference = couts.get((sid, "R0"), [])
            if cfg != "R0" and len(liste) == len(reference) == len(bp.ESSAIS) and sum(reference):
                ligne += f", {sum(liste) / sum(reference):.0%} de R0"
            if (sid, cfg) in non_mesures:
                ligne += f", plus {non_mesures[sid, cfg]} essai(s) au coût non mesuré, hors total"
            if rejeux.get((sid, cfg)):
                ligne += f", plus {rejeux[sid, cfg]:.2f} $ d'essais rejoués, hors total"
            print(ligne)
    print("bilan :", bp.masquer(p))
    return p


# ---------------------------------------------------------------- commandes

def commande(cmd: str, chemin, a: list[str]) -> int:
    """Commandes de banc_p2.py sur un plan de la phase 3, 4 ou 5."""
    plan, _ = bp.charge_plan(chemin)
    phase = plan["phase"]
    if phase == 5 and cmd in ("run", "m8", "m9"):
        print(f"usage : ce plan se joue par `relus`, pas `{cmd}`")
        return 64
    if phase != 5 and cmd in ("relus", "lecture"):
        print(f"usage : `{cmd}` ne vaut que pour un plan de la phase 5")
        return 64
    rac, relue = bp.racine(phase), relus(plan)[0]["config"]
    chaine = plan["essais"][0]["config"] if plan["essais"] else None  # phase 5 : aucune chaîne
    if cmd == "antigravity" or "--modele" in a:
        raise bp.UsageInvalide(f"phase {phase} : le juge est celui du plan (Vibe) ; {agy(plan)['nom']} ne juge pas un "
                               "code qu'il a écrit ou relu")
    if cmd in ("m8", "m9") and cmd != relue.lower():
        print(f"usage : ce plan se joue par `{relue.lower()}`, pas `{cmd}`")
        return 64
    if racine_mal_placee(plan, rac):
        anciennes = ", ".join(f"de P{n}" for n in range(2, phase))
        print(f"ARRÊT : BANC_P{phase}_RACINE est dans la racine {anciennes} ou dans un dépôt interdit, ou les "
              "contient ; la placer ailleurs.")
        return 64
    if phase >= 4:
        import banc_p4
    if phase == 5:
        import banc_p5
    if cmd == "statut":
        statut(plan, rac)
        return 0
    if cmd == "bilan":
        ecrit = banc_p5.bilan if phase == 5 else banc_p4.bilan if phase == 4 else bilan
        ecrit(plan, rac)
        return 0
    only = bp._option(a, "--only")
    only = only.split(",") if only else None
    delai = bp._entier(a, "--delai", plan["juge"]["time_limit"])
    workers = bp._entier(a, "--workers", 2)
    with cr.verrou(rac) as seul:  # un seul appelant payant à la fois : le cumul des coûts reste juste
        if not seul:
            print(f"ARRÊT : une autre commande de la phase {phase} tourne déjà sur cette racine.")
            return 3
        consigne_interrompus(plan, rac)
        if cmd == "prep":
            return prep(plan, rac, sync="--sans-sync" not in a)
        if cmd == "contre-revues":
            return juger(plan, rac, only, "--rejouer" in a, delai, sync="--sans-sync" not in a)
        if cmd == "lecture":
            return banc_p5.lecture(plan, rac, "--rejouer" in a)
        if cmd in ("m8", "m9", "relus"):
            joueur = banc_p5.jouer if cmd == "relus" else banc_p4.jouer_m9 if cmd == "m9" else jouer_m8
            return joueur(
                plan, rac, only, "--rejouer" in a, bp._entier(a, "--delai", agy(plan)["time_limit"]),
                sync="--sans-sync" not in a, sans_oracles="--sans-oracles" in a, sans_quota="--sans-quota" in a)
        if only and set(only) & {x["id"] for x in relus(plan)}:
            print(f"{relue} : `run` ne joue que {chaine} ; lancer la commande `{relue.lower()} plans/P{phase}.json`")
            return 64
        if not role_sait_lancer_agy():
            print("ARRÊT : lancer_role.py ne sait pas lancer antigravity (story N.1 absente).")
            return 3
        trop = commandes_trop_longues(plan, rac)
        if trop:
            print("ARRÊT : commande du dev trop longue pour le shell :", " ; ".join(trop))
            return 64
        if phase == 4 and not only:  # décision figée : frugal-9-3 en M10 ne part pas sans l'accord d'Anaël
            only = [e["id"] for e in plan["essais"] if e["story"] == banc_p4.STORY_M10]
            print(f"M10 : seuls les essais {banc_p4.STORY_M10} partent ; les autres se demandent par --only")
        return bp.run_plan(chemin, workers=workers, only=only, rejouer="--rejouer" in a,
                           sans_oracles="--sans-oracles" in a, sans_quota="--sans-quota" in a)
