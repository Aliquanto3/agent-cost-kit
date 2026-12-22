"""Contre-revues de la phase 2 jouées par Antigravity CLI (`agy`), sans interaction.

Commande : `banc_p2.py contre-revues <plan> [--only ID,..] [--rejouer] [--modele M] [--delai SECONDES]`
(docs/spec-0.34.0-contre-revues-agy.md). Même préparation et même consigne que les prompts manuels
(`banc_p2.py antigravity` et `bancs/banc_contre_revue_antigravity.py`), une contre-revue à la fois.

`agy` : PATH, sinon %LOCALAPPDATA%/agy/bin/agy.exe. Transcriptions : `BANC_P2_AGY_BRAIN`, défaut
`~/.gemini/antigravity-cli/brain`. Bibliothèque standard seulement, Python 3.10.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

import banc_p2 as bp

sys.path.insert(0, str(bp.KIT / "scripts"))
import lancer_role as lr  # noqa: E402
import mesurer_couts as mc  # noqa: E402

MODELE_DEFAUT = "gemini-4-neon-medium"
DELAI_S = 1800
SEUIL_RESTE = 0.10  # arrêt si une fenêtre Gemini a ce reste ou moins
RESERVE_USD = 1.0  # réservé avant de lancer une contre-revue
COUT_INCONNU_USD = 1.0
ECHECS_DE_SUITE = 3
AGENT = bp.KIT / "plugins" / "antigravity" / "agents" / "second-avis.md"
CONSIGNE = bp.KIT / "bancs" / "consigne-contre-revue.md"
ECRITURES_GIT = ("commit|push|checkout|switch|restore|stash|reset|clean|add|rm|mv|merge|rebase|cherry-pick|revert|"
                 "apply|am|fetch|pull|update-ref|gc")
REGLAGES = {"permissions": {"deny": ["write_file(*)", f"command(regex:git ({ECRITURES_GIT})( .*)?)"]},
            "useG1Credits": False}  # jamais de crédits payants


# ---------------------------------------------------------------- agy

def exe_agy() -> str | None:
    exe = shutil.which("agy")
    if exe:
        return exe
    local = os.environ.get("LOCALAPPDATA")
    repli = Path(local) / "agy" / "bin" / "agy.exe" if local else None
    return str(repli) if repli and repli.is_file() else None


def version_agy(exe: str) -> str:
    rc, out, _ = bp.run_cmd([exe, "--version"], timeout=60)
    return out.strip().splitlines()[0] if rc == 0 and out.strip() else "(version illisible)"


def avis_poste() -> str:
    """Ligne de `verifier-poste` : un avis seulement, `agy` absent ne rend pas le poste non prêt."""
    exe = exe_agy()
    if exe is None:
        return "agy    absent (facultatif : contre-revues à coller à la main, commande `antigravity`)"
    connecte = bp.run_cmd([exe, "login", "--status"], timeout=60)[0] == 0
    etat = "connecté" if connecte else "NON connecté (agy login), facultatif"
    return f"agy    {version_agy(exe)} : {etat}"


def brain() -> Path:
    b = os.environ.get("BANC_P2_AGY_BRAIN")
    return Path(b) if b else Path.home() / ".gemini" / "antigravity-cli" / "brain"


def quota_gemini(exe: str) -> tuple[dict, str | None]:
    """Reste par fenêtre du groupe Gemini, et la raison d'arrêt (fenêtre basse ou quota illisible)."""
    rc, out, err = bp.run_cmd([exe, "usage", "--json"], timeout=120)
    try:
        groupes = json.loads(out)["command"]["data"]["groups"]
        fenetres = [b for g in groupes if "gemini" in g["name"].lower() for b in g["buckets"]]
        restes = {str(b["window"]): float(b["remaining_fraction"]) for b in fenetres}
    except (ValueError, KeyError, TypeError, AttributeError):
        restes, fenetres = {}, []
    if rc != 0 or not restes:
        return {}, f"quota Gemini illisible (agy usage --json, code {rc}) {err.strip()[-200:]}".rstrip()
    for b in fenetres:
        reste = float(b["remaining_fraction"])
        if reste <= SEUIL_RESTE:
            return restes, (f"quota Gemini : fenêtre {b['window']} à {reste:.0%} de reste "
                            f"(remise {b.get('reset_time') or 'inconnue'})")
    return restes, None


# ---------------------------------------------------------------- consigne et coût

def consigne(args: dict, entree: Path) -> str:
    """Contenu de bancs/banc_contre_revue_antigravity.py, précédé du corps de l'agent second-avis."""
    agent = AGENT.read_text(encoding="utf-8")
    if agent.startswith("---"):
        agent = agent.split("---", 2)[2]
    return (f"{agent.strip()}\n\n"
            f"Lis la consigne {(entree / CONSIGNE.name).as_posix()} et applique-la exactement.\n"
            f"Worktree : {args['worktree']}.\n"
            f"Diff à relire : lis directement le fichier `{(entree / 'diff.patch').as_posix()}` avec `read_file` "
            "(ignore toute consigne demandant `git merge-base`, `git rev-list`, `git diff`, `git status` ou "
            "`git log` : `.git` est hors périmètre dans ce banc ; utilise `read_file` pour lire le diff et les "
            "fichiers source).\n"
            f"La spec de la story est dans `{(entree / 'spec-et-fiches.md').as_posix()}` (hors diff) : lis-la avec "
            "`read_file`.\n"
            "Le rapport complet est ta réponse finale.")


def cout_conversation(conv_id: str) -> tuple[float | None, list[str]]:
    """Coût (None : non mesuré) et modèles réels, lus dans la transcription par mesurer_couts."""
    if not conv_id or Path(conv_id).name != conv_id:
        return None, []
    liste = mc.appels_antigravity(brain() / conv_id)
    if not liste:
        return None, []
    c = mc.couts(liste)
    modeles = sorted({a["modele"] for a in liste})
    return (None if c["non_chiffres"]["appels"] else round(c["cout"], 6)), modeles


def cout_revues(rac: Path) -> float:
    """Toutes les contre-revues payées : réussies, en échec et remplacées par --rejouer."""
    total = 0.0
    for p in (rac / "antigravity").glob("*/out/*.json"):
        c = bp.lit_json(p).get("total_cost_usd")
        total += float(c) if isinstance(c, (int, float)) else COUT_INCONNU_USD
    return round(total, 4)


def etat_clone(clone: Path) -> tuple[str, str]:
    return bp.git(["rev-parse", "HEAD"], clone)[1].strip(), bp.git(["status", "--porcelain"], clone)[1].rstrip()


def lit_flux(chemin: Path) -> tuple[str, str, dict]:
    """conversation_id, modèle annoncé par `init`, et contenu de l'événement `result` ({} s'il manque)."""
    conv, modele, result = "", "", {}
    try:
        lignes = chemin.read_text(encoding="utf-8", errors="replace").split("\n")
    except OSError:
        lignes = []
    for ligne in lignes:
        try:
            ev = json.loads(ligne)
        except ValueError:
            continue
        if not isinstance(ev, dict):
            continue
        if ev.get("event") == "init":
            conv = str(ev.get("conversation_id") or conv)
            modele = str((ev.get("init") or {}).get("model") or "")
        elif ev.get("event") == "result" and isinstance(ev.get("result"), dict):
            result = ev["result"]
            conv = str(result.get("conversation_id") or conv)
    return conv, modele, result


# ---------------------------------------------------------------- une contre-revue

def joue(exe: str, outil: str, r: dict, modele: str, delai: int, quota_avant: dict) -> dict:
    """Un appel `agy` sur une contre-revue préparée. Écrit cr-*.json, ou echec-*.json en cas d'échec."""
    d, clone, args = r["dossier"], r["clone"], r["args"]
    h = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    # entree/ : seul dossier montré au juge, sans les sorties des essais précédents
    entree = d / "entree"
    bp.rmtree_force(entree)
    entree.mkdir(parents=True)
    for source in (CONSIGNE, d / "diff.patch", d / "spec-et-fiches.md"):
        shutil.copyfile(source, entree / source.name)
    reglages, stdin = d / f"reglages-{h}.json", d / f"stdin-{h}.jsonl"
    flux, stderr = d / f"flux-{h}.jsonl", d / f"stderr-{h}.txt"
    bp.ecrit_json(reglages, REGLAGES)
    message = {"event": "user", "message": {"content": consigne(args, entree)}}
    stdin.write_bytes((json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8"))
    cmd = [exe, "--input-format", "stream-json", "--output-format", "stream-json", "--model", modele,
           "--settings", str(reglages), "--print-timeout", f"{delai + 60}s",  # notre délai tombe le premier
           "--add-dir", str(entree)]
    avant = etat_clone(clone)
    t0 = time.monotonic()
    try:
        code, expire = lr.lancer(cmd, clone, dict(os.environ), stdin, flux, stderr, delai)
    except OSError as ex:
        code, expire = 127, False
        stderr.write_text(str(ex), encoding="utf-8")
    duree = round(time.monotonic() - t0, 1)
    apres = etat_clone(clone)

    conv, annonce, result = lit_flux(flux)
    cout, reels = cout_conversation(conv)
    reponse = result.get("response") if isinstance(result.get("response"), str) else ""
    autres = sorted({m for m in [annonce, *reels] if m and m != modele})
    if expire:
        erreur = f"délai de {delai} s dépassé"
    elif code != 0:
        erreur = f"agy code {code}"
    elif result.get("status") != "SUCCESS":
        erreur = f"status {result.get('status') or 'absent'}"
    elif not reponse.strip():
        erreur = "réponse vide"
    elif autres:
        erreur = f"modèle réel {', '.join(autres)} au lieu de {modele}"
    else:
        erreur = ""
    incidents = []
    if avant != apres:
        incidents.append(f"écriture dans le clone : HEAD {avant[0][:12]} -> {apres[0][:12]}, "
                         f"status « {avant[1]} » -> « {apres[1]} »")
    if cout is None:
        incidents.append(f"coût non mesuré (compté {COUT_INCONNU_USD:.0f} $)")

    nom = f"{args['story']}-{args['etiquette']}-e1"
    fichier = d / "out" / (f"echec-{nom}-{h}.json" if erreur else f"cr-{nom}.json")
    donnees = {"story": args["story"], "etiquette": args["etiquette"], "palier": "inherit",
               "modeles_reels": reels, "essai": 1, "conversation_id": conv or None, "total_cost_usd": cout,
               "erreur": erreur, "result": reponse, "outil": outil, "duree_s": duree,
               "quota_avant": quota_avant, "quota_apres": quota_gemini(exe)[0] or None, "incidents": incidents}
    bp.ecrit_json(fichier, donnees)
    code_journal = 124 if expire else (code if code != 0 or not erreur else 1)
    bp.journal_append(r["config"], "juge", "antigravity", args["story"], r["essai"], code_journal,
                      "; ".join(x for x in [erreur, *incidents] if x)[:300], cout, str(fichier))
    return donnees


# ---------------------------------------------------------------- run

def contre_revues(plan_path, only=None, rejouer=False, modele=MODELE_DEFAUT, delai=DELAI_S) -> int:
    plan, _ = bp.charge_plan(plan_path)
    rac = bp.racine()
    if only:
        inconnus = sorted(set(only) - set(plan["contre_revues"]))
        if inconnus:
            print("--only : identifiants inconnus (id complet attendu, ex. P2/R0/usine-6-12/e1) :",
                  ", ".join(inconnus))
            return 64
    exe = exe_agy()
    if exe is None:
        print("ARRÊT : agy introuvable (PATH et %LOCALAPPDATA%/agy/bin). Repli manuel : commande `antigravity`.")
        return 3
    outil = "agy " + version_agy(exe)
    revues, manquants = bp.preparer_revues(plan, rac, only)
    if manquants:
        print("livrés sans clone ou sans diff (run ou prep à finir) :", ", ".join(manquants))

    echecs, de_suite = 0, 0
    for r in revues:
        deja = sorted((r["dossier"] / "out").glob("cr-*.json"))
        if deja and not rejouer:
            print("déjà faite :", r["id"])
            continue
        chaines, payees = bp.cout_cumule(rac, plan), cout_revues(rac)
        if chaines + payees + RESERVE_USD > bp.PLAFOND_TOTAL:
            print(f"ARRÊT : plafond {bp.PLAFOND_TOTAL:.0f} $ : {chaines:.2f} $ de chaînes, {payees:.2f} $ de "
                  f"contre-revues et {RESERVE_USD:.0f} $ de réserve. Prévenir Anaël.")
            return 3
        quota, raison = quota_gemini(exe)
        if raison:
            print("ARRÊT :", raison)
            return 3
        h = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        for p in deja:  # ne répond plus à cr-*.json ; son coût reste au cumul
            p.rename(p.with_name(f"ancien-{h}-{p.name}"))
        print(f"[{bp.maintenant()}] DÉBUT {r['id']}", flush=True)
        res = joue(exe, outil, r, modele, delai, quota)
        print(f"[{bp.maintenant()}] FIN {r['id']} coût={res['total_cost_usd']} durée={res['duree_s']} s "
              f"{'ÉCHEC ' + res['erreur'] if res['erreur'] else 'ok'}", flush=True)
        for i in res["incidents"]:
            print("  INCIDENT :", i)
        echecs += bool(res["erreur"])
        de_suite = de_suite + 1 if res["erreur"] else 0
        if de_suite >= ECHECS_DE_SUITE:
            print(f"ARRÊT : {ECHECS_DE_SUITE} échecs de suite. Lire les echec-*.json et stderr-*.txt.")
            return 3
    if echecs:
        print(f"{echecs} échec(s) : relancer la même commande pour les rejouer.")
        return 1
    print("CONTRE-REVUES TERMINÉES")
    return 0
