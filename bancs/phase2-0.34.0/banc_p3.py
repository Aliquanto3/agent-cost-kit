"""Phase 3 du banc 0.34.0 : Neon développeur (M7), Neon second relecteur (M8), juge DeepSeek.

Protocole : docs/spec-banc-neon.md, story N.2. Appelé par `banc_p2.py` quand le plan est de phase 3 :
  plan --phase 3                          régénère plans/P3.json (graine 343)
  prep plans/P3.json [--sans-sync]        sources GitHub, specs, 6 clones M7
  run plans/P3.json [mêmes options qu'en phase 2]     joue les 6 chaînes M7
  statut plans/P3.json
M8 (lot N.2c) a sa place dans le plan, le cumul des coûts, le juge et le bilan ; rien ici ne le joue.

Racine : `BANC_P3_RACINE`, défaut `../_hors-depot/banc-0.34.0-p3`. Celle de P2 (`BANC_P2_RACINE`) n'est que lue.
Transcriptions d'agy : `AGY_BRAIN`, comme `lancer_role.py`. Bibliothèque standard seulement, Python 3.10.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import random
import re
from pathlib import Path

import banc_p2 as bp
import contre_revue_agy as cr

mc = cr.mc
PLAN_DEFAUT = bp.ICI / "plans" / "P3.json"
GRAINE = 343
MODELE_NEON = "gemini-4-neon-medium"
CHAINE = {**bp.CHAINE, "reserve": 8.0}  # 6 $ d'orchestrateur, 2 $ de Neon (que --max-price ne plafonne pas)
RESERVE_M8 = 3.0  # Neon (0,66 $ en P2) et une revue Opus ; à revoir par N.2c
PLAFONDS = {"total": 40.0, "chaines": 28.0, "alerte": 20.0}  # 12 $ réservés à M8 et au juge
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
DOSSIERS = ("sources", "specs", "clones", CLONES_M8, CLONES_JUGE, "prompts", "out", "juge", cr.ENTREES, "bilan")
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


def dossier_clone(rac: Path, x: dict) -> Path:
    if x["config"] == "R0":
        return bp.racine(2) / "clones" / x["clone"]
    return rac / (CLONES_M8 if x["config"] == "M8" else "clones") / x["clone"]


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
    """Dépense de la phase 3 : chaînes M7, M8 et juge, échecs et rejeux compris ; R0 déjà payé exclu."""
    return round(bp.cout_cumule(rac, plan) + bp.cout_cumule(rac, {"essais": plan["m8"]}) + cout_juge(rac, plan), 4)


def garde_chaine(rac: Path, plan: dict, en_vol: float) -> str | None:
    """Garde-fous propres à M7, après ceux de la phase 2 (plafond des chaînes, quota Claude, pool)."""
    total, prevu = plan["plafonds"]["total"], engage(rac, plan) + en_vol + CHAINE["reserve"]
    if prevu > total:
        return f"plafond : {prevu:.2f} $ avec cette chaîne, M8 et juge compris (plafond {total:.0f} $)"
    raison = agents_differents(plan)
    if raison:
        return raison
    exe = cr.exe_agy()
    if exe is None:
        return "agy introuvable (PATH et %LOCALAPPDATA%/agy/bin)"
    return cr.quota_gemini(exe)[1]


# ---------------------------------------------------------------- isolement

def brain() -> Path:
    b = os.environ.get("AGY_BRAIN")
    return Path(b) if b else Path.home() / ".gemini" / "antigravity-cli" / "brain"


def zones_interdites(plan: dict, rac: Path) -> list[tuple[str, Path]]:
    """Racines de P3 et de P2, dépôts du kit et clones de travail des deux projets."""
    return cr.zones_interdites(plan, rac) + [("racine P2", bp.racine(2))]


def racine_mal_placee(plan: dict, rac: Path) -> bool:
    return any(p == rac or p in rac.parents or rac in p.parents
               for nom, p in zones_interdites(plan, rac) if nom != "racine")


def lectures_interdites(plan: dict, rac: Path, clone: Path, entrees: list[Path]) -> list[Path]:
    """Dossiers à refuser à Neon. Un refus l'emporte sur une autorisation : dans la racine de P3, les voisins de
    son clone et de ses entrées sont refusés un par un, y compris ceux qui seront créés pendant son travail."""
    connus = {rac: set(DOSSIERS), rac / "clones": {e["clone"] for e in plan["essais"]}}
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

    return [p for nom, p in zones_interdites(plan, rac) if nom != "racine"] + list(voisins(rac))


def outils_agy(flux: Path):
    """(outil, paramètres, refusé) de chaque pas d'un flux agy ; le dernier état d'un pas l'emporte."""
    pas = {}
    for ev in cr.evenements(flux):
        s = ev.get("step_update")
        if ev.get("event") != "step_update" or not isinstance(s, dict) or s.get("step_type") != "tool":
            continue
        info = s.get("tool_info") if isinstance(s.get("tool_info"), dict) else {}
        refuse = "Permission denied" in json.dumps(info.get("error") or "")
        ancien = pas.get(s.get("step_index"))
        parametres = info.get("parameters") or (ancien[1] if ancien else None)
        pas[s.get("step_index")] = (str(s.get("tool_name")), parametres, refuse)
    return list(pas.values())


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

def cree_clone(source: Path, depot: str, base: str, tete: str, clone: Path, livre: str | None = None,
               sync: bool = True) -> tuple[bool, str]:
    """`git clone --no-hardlinks` sans remote : `main` à la base, `story` à la base ou au SHA livré, sans les tags
    qui contiennent la vraie livraison ni le journal Git (il nomme la source), puis `uv sync` (jamais une copie)."""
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
    if bp.git(["cat-file", "-e", f"{tete}^{{commit}}"], clone)[0] == 0:
        for tag in bp.git(["tag", "--contains", tete], clone)[1].split():
            bp.git(["tag", "-d", tag], clone)
        rc, reste, err = bp.git(["tag", "--contains", tete], clone)
        if rc != 0 or reste.strip():
            return False, f"tags de la vraie livraison encore présents : {reste.strip() or err}"
    bp.rmtree_force(clone / ".git" / "logs")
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
        return "", "livré absent" + (" (M8 : lot N.2c)" if x["config"] == "M8" else "")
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
           "--time-limit", str(plan["neon"]["time_limit"]), "--modele", plan["neon"]["modele"]]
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
    return (debut + "N'écris rien hors du clone : aucun fichier avec l'outil d'écriture, fichiers temporaires compris "
            "(un seul refus arrête tout l'appel). Ta réponse finale est ton rapport, court (SHA du commit, tests, "
            "points ouverts).\n")


def modeles_claude(appel: dict) -> list[str]:
    """Modèles réellement servis, lus dans les transcriptions de l'orchestrateur et de ses sous-agents."""
    projets = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"
    vus = set()
    for s in appel.get("sessions") or []:
        sid = s.get("id") if isinstance(s, dict) else None
        if not isinstance(sid, str) or Path(sid).name != sid:
            continue
        for p in [*projets.glob(f"*/{sid}.jsonl"), *projets.glob(f"*/{sid}/subagents/agent-*.jsonl")]:
            try:
                vus |= {str(a["modele"]) for a in mc.appels(p) if a.get("modele")}
            except (OSError, ValueError):
                continue
    return sorted(vus)


def cout_neon(out: Path) -> float:
    try:
        with open(out / "mesure-appels" / "par-story.csv", encoding="utf-8") as f:
            return sum(float(r.get("cout_usd") or 0) for r in csv.DictReader(f) if r.get("harnais") == "antigravity")
    except OSError:
        return 0.0


def controle_chaine(e: dict, plan: dict, rac: Path, res: dict) -> None:
    """Contrôles propres à M7, après la mesure du coût : protocole, isolement de Neon, modèles servis."""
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
        res["incidents"].append("M7 : aucun appel lancer_role.py vers Antigravity (manquement au protocole)")
        return
    flux = out / "dev" / "rapport.md.stdout.txt"
    conv, modele, _ = cr.lit_flux(flux)
    res["version_agy"], res["modele_neon"] = dev.get("version_cli"), modele or None
    outils = outils_agy(flux)
    zones = [*zones_interdites(plan, rac), ("autre conversation", brain())]
    permis = [clone, *entrees_dev(e, rac)] + ([brain() / conv] if conv else [])
    acces = acces_interdits(outils, zones, permis, clone)
    aboutis = [a for a in acces if not a.endswith("(refusé)")]
    if aboutis:
        res["incidents"].append("M7 : accès interdit de Neon : " + resume(aboutis))
    if len(acces) > len(aboutis):
        res["notes"].append("lectures refusées à Neon : " + resume([a for a in acces if a not in aboutis]))
    if dev.get("code") == 0 and not outils:
        res["incidents"].append("flux de Neon sans outil : accès non contrôlés")
    if dev.get("code") not in (3, 64) and res.get("cout_usd") is not None and not cout_neon(out):
        res["cout_usd"] = None  # compté à la réserve de la chaîne
        res["incidents"].append("coût de Neon non mesuré (mesurer_couts --appels ne trouve pas sa conversation)")


# ---------------------------------------------------------------- prep, statut, bilan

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
    for avis in [agents_differents(plan), *commandes_trop_longues(plan, rac)]:
        if avis:
            print("AVIS :", avis)
    return 1 if echecs else 0


def statut(plan: dict, rac: Path) -> None:
    for x in plan["r0"] + plan["essais"] + plan["m8"]:
        r = resultat(rac, x)
        etat = "non joué" if not r else ("à rejouer" if r.get("a_rejouer") else "fait")
        j = bp.lit_json(rac / "juge" / plan["clones_juge"][x["id"]] / "out" / "jugement.json")
        jugement = "non jugé" if not j else ("jugé" if j.get("head") == r.get("head_apres") else "jugement périmé")
        print(f"{x['id']:28s} {etat:10s} coût={r.get('cout_usd')} incidents={len(r.get('incidents', []))} {jugement}")
    p = plan["plafonds"]
    print(f"engagé : {engage(rac, plan):.2f} $ sur {p['total']:.0f} $, dont {bp.cout_cumule(rac, plan):.2f} $ de "
          f"chaînes M7 (plafond {p['chaines']:.0f} $) et {cout_juge(rac, plan):.2f} $ de juge")
    print("agents installés :", agents_differents(plan) or "identiques à ceux de R0")


# ---------------------------------------------------------------- commandes

def commande(cmd: str, chemin, a: list[str]) -> int:
    """Commandes de banc_p2.py sur un plan de la phase 3."""
    plan, _ = bp.charge_plan(chemin)
    rac = bp.racine(3)
    if cmd == "antigravity" or "--modele" in a:
        raise bp.UsageInvalide("phase 3 : le juge est celui du plan (Vibe) ; Neon ne juge pas un code qu'il a écrit "
                               "ou relu")
    if racine_mal_placee(plan, rac):
        print("ARRÊT : BANC_P3_RACINE est dans la racine de P2 ou dans un dépôt interdit, ou les contient ; "
              "la placer ailleurs.")
        return 64
    if cmd == "statut":
        statut(plan, rac)
        return 0
    if cmd in ("contre-revues", "bilan"):
        print(f"{cmd} : pas encore disponible en phase 3 (lot N.2b)")
        return 64
    only = bp._option(a, "--only")
    only = only.split(",") if only else None
    workers = bp._entier(a, "--workers", 2)
    with cr.verrou(rac) as seul:  # un seul appelant payant à la fois : le cumul des coûts reste juste
        if not seul:
            print("ARRÊT : une autre commande de la phase 3 tourne déjà sur cette racine.")
            return 3
        if cmd == "prep":
            return prep(plan, rac, sync="--sans-sync" not in a)
        if only and set(only) & {x["id"] for x in plan["m8"]}:
            print("M8 : pas encore jouable (lot N.2c de docs/spec-banc-neon.md)")
            return 64
        trop = commandes_trop_longues(plan, rac)
        if trop:
            print("ARRÊT : commande du dev trop longue pour le shell :", " ; ".join(trop))
            return 64
        return bp.run_plan(chemin, workers=workers, only=only, rejouer="--rejouer" in a,
                           sans_oracles="--sans-oracles" in a, sans_quota="--sans-quota" in a)
