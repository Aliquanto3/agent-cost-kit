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
import posixpath
import re
import shutil
import sys
import time
from contextlib import contextmanager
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
# `git( .*)? ` : couvre aussi `git -C x commit` et `git -c k=v commit` (vérifié sur agy 1.6.1)
REFUS = ["write_file(*)", f"command(regex:git( .*)? ({ECRITURES_GIT})( .*)?)"]
ENTREES = "entree-juge"  # hors de antigravity/ : un refus l'emporte toujours sur une autorisation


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


def evenements(chemin: Path):
    """Événements JSON du flux ; lignes illisibles ignorées."""
    try:
        lignes = chemin.read_text(encoding="utf-8", errors="replace").split("\n")
    except OSError:
        lignes = []
    for ligne in lignes:
        try:
            ev = json.loads(ligne)
        except ValueError:
            continue
        if isinstance(ev, dict):
            yield ev


def lit_flux(chemin: Path) -> tuple[str, str, dict]:
    """conversation_id, modèle annoncé par `init`, et contenu de l'événement `result` ({} s'il manque)."""
    conv, modele, result = "", "", {}
    for ev in evenements(chemin):
        if ev.get("event") == "init":
            conv = str(ev.get("conversation_id") or conv)
            modele = str((ev.get("init") or {}).get("model") or "")
        elif ev.get("event") == "result" and isinstance(ev.get("result"), dict):
            result = ev["result"]
            conv = str(result.get("conversation_id") or conv)
    return conv, modele, result


# ---------------------------------------------------------------- isolement du juge

def racines_kit() -> list[Path]:
    """Ce dépôt, ses autres worktrees et les clones voisins : tous contiennent verite-terrain.json."""
    trouves = {bp.KIT.resolve()}
    for ligne in bp.git(["worktree", "list", "--porcelain"], bp.KIT)[1].splitlines():
        if ligne.startswith("worktree "):
            trouves.add(Path(ligne[9:]).resolve())
    trouves |= {p.parent.parent.resolve() for p in bp.KIT.parent.glob("*/bancs/verite-terrain.json")}
    return sorted(trouves)


def zones_interdites(plan: dict, rac: Path) -> list[tuple[str, Path]]:
    """(nom, dossier) que le juge n'a pas à lire. Dans la racine, seuls son clone et son entrée sont permis."""
    depots = sorted({s["depot"] for s in plan["stories"].values()})  # clones de travail : ils ont les correctifs
    return ([("racine", rac)] + [("kit", p) for p in racines_kit()]
            + [("dépôt", p.resolve()) for p in (bp.KIT.parent / d for d in depots) if p.is_dir()])


def reglages_juge(zones: list[tuple[str, Path]], rac: Path, clone: Path) -> dict:
    """Réglages d'appel : écritures refusées, lecture refusée hors du clone jugé et de son entrée."""
    refuses = [p for nom, p in zones if nom != "racine"]
    refuses += [p for p in sorted(rac.iterdir()) if p.name not in ("clones", ENTREES)]
    refuses += [p for p in sorted((rac / "clones").iterdir()) if p != clone]
    # forme vérifiée sur agy 1.6.1 : sans lettre de lecteur, barres obliques
    lectures = [f"read_file({p.as_posix()[len(p.drive):]})" for p in refuses]
    return {"permissions": {"deny": REFUS + lectures}, "useG1Credits": False}  # jamais de crédits payants


def _norme(chemin) -> str:
    """Forme comparable : barres obliques, sans lecteur ni casse sous Windows (`C:\\x`, `/c/x`, `file:///C:/x`)."""
    t = re.sub(r"/{2,}", "/", str(chemin).replace("\\", "/"))
    t = re.sub(r"^file:(?=/)", "", t)
    if os.name == "nt":
        t = re.sub(r"^/?[a-z]:(?=/)|^/[a-z](?=/)", "", t.lower())
    return t


def _textes(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, (dict, list)):
        for y in x.values() if isinstance(x, dict) else x:
            yield from _textes(y)


def _dans(chemin: str, dossier: str) -> bool:
    return chemin == dossier or chemin.startswith(dossier + "/")


def _sort_pour_rien(c: str, ici: str, clone: Path) -> bool:
    """Chemin relatif qui ne quitte le clone que parce que le `cd` d'avant est ignoré (`cd src && cat ../tests/x`) :
    son premier dossier hors du clone n'existe pas. Un joker est toujours gardé."""
    tete, reste = clone, ici
    while reste != "/" and not _dans(c, reste):
        tete, reste = tete.parent, posixpath.dirname(reste)
    premier = c[len(reste):].strip("/").split("/")[0]
    return bool(premier) and not re.search(r"[*?\[{]", premier) and not (tete / premier).exists()


def acces_interdit(texte: str, zones: list[tuple[str, Path]], permis: list[Path], clone: Path,
                   cwd: str = "") -> str | None:
    """Premier accès interdit cité dans un paramètre d'outil, sans chemin personnel ; None sinon."""
    if "verite-terrain" in texte.lower():
        return "verite-terrain"
    ici, ok = _norme(clone), [_norme(p) for p in permis]
    depuis = posixpath.normpath(posixpath.join(ici, _norme(cwd)))  # répertoire de la commande, défaut le clone
    interdits = [(nom, _norme(p)) for nom, p in zones]
    # la valeur entière, puis ses morceaux entre guillemets (chemins à espaces), puis ses mots
    for m in [texte, *re.split(r"[\"'`]", texte), *re.split(r"[\s\"'`()\[\],;|<>=]+", texte)]:
        m = m.strip()
        if "/" not in m and "\\" not in m and ".." not in m:
            continue
        if re.match(r"~[/\\]", m):
            m = str(Path.home()) + m[1:]
        n = _norme(m)
        c = posixpath.normpath(posixpath.join(depuis, n))
        if any(_dans(c, p) for p in ok) or (not n.startswith("/") and _dans(depuis, ici)
                                            and _sort_pour_rien(c, ici, clone)):
            continue
        for nom, z in interdits:
            if _dans(c, z):
                return nom + c[len(z):]
            if c.count("/") >= 2 and z.startswith(c + "/"):  # recherche lancée d'un dossier parent
                return f"parent de {nom}"
    return None


def controle_outils(flux: Path, zones: list[tuple[str, Path]], permis: list[Path], clone: Path) -> list[str]:
    """Accès interdits cités par les outils du juge (`uv run python -c` échappe aux refus : contrôle après coup)."""
    vus: dict = {}
    for ev in evenements(flux):
        s = ev.get("step_update")
        if ev.get("event") != "step_update" or not isinstance(s, dict) or s.get("step_type") != "tool":
            continue
        info = s.get("tool_info") if isinstance(s.get("tool_info"), dict) else {}
        parametres = info.get("parameters")
        cwd = parametres.get("Cwd") if isinstance(parametres, dict) else None
        for texte in _textes(parametres):
            acces = acces_interdit(texte, zones, permis, clone, cwd if isinstance(cwd, str) else "")
            if acces:
                # un même pas est émis ACTIVE puis DONE ou ERROR : le dernier état l'emporte
                refuse = "Permission denied" in json.dumps(info.get("error") or "")
                vus[(s.get("step_index"), acces)] = f"{s.get('tool_name')} {acces}{' (refusé)' if refuse else ''}"
    return list(dict.fromkeys(vus.values()))


@contextmanager
def verrou(rac: Path):
    """Vrai si ce processus est seul à jouer les contre-revues de cette racine. Libéré par l'OS à sa mort."""
    rac.mkdir(parents=True, exist_ok=True)
    with open(rac / "contre-revues.lock", "a+b") as f:
        try:
            if os.name == "nt":
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            seul = True
        except OSError:
            seul = False
        yield seul


# ---------------------------------------------------------------- une contre-revue

def env_juge() -> dict:
    """Les commandes du juge n'ont pas de réseau (agy 1.6.2) : `uv run` doit prendre le venv du clone tel quel.
    VIRTUAL_ENV, que `uv run` règle sur le venv du kit, désignerait un dépôt interdit."""
    return {k: v for k, v in os.environ.items() if k.upper() != "VIRTUAL_ENV"} | {"UV_NO_SYNC": "1"}


def joue(exe: str, outil: str, r: dict, modele: str, delai: int, quota_avant: dict, zones: list, rac: Path) -> dict:
    """Un appel `agy` sur une contre-revue préparée. Écrit cr-*.json, ou echec-*.json en cas d'échec."""
    d, clone, args = r["dossier"], r["clone"], r["args"]
    h = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    # seul dossier montré au juge ; vidé à chaque appel, il ne contient jamais l'entrée d'une autre contre-revue
    entree = rac / ENTREES / d.name
    bp.rmtree_force(entree.parent)
    entree.mkdir(parents=True, exist_ok=True)
    for source in (CONSIGNE, d / "diff.patch", d / "spec-et-fiches.md"):
        shutil.copyfile(source, entree / source.name)
    reglages, stdin = d / f"reglages-{h}.json", d / f"stdin-{h}.jsonl"
    flux, stderr = d / f"flux-{h}.jsonl", d / f"stderr-{h}.txt"
    bp.ecrit_json(reglages, reglages_juge(zones, rac, clone))
    message = {"event": "user", "message": {"content": consigne(args, entree)}}
    stdin.write_bytes((json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8"))
    cmd = [exe, "--input-format", "stream-json", "--output-format", "stream-json", "--model", modele,
           "--settings", str(reglages), "--print-timeout", f"{delai + 60}s",  # notre délai tombe le premier
           "--add-dir", str(entree)]
    env = env_juge()
    avant = etat_clone(clone)
    t0 = time.monotonic()
    try:
        code, expire = lr.lancer(cmd, clone, env, stdin, flux, stderr, delai)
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
    permis = [clone, entree] + ([brain() / conv] if conv else [])
    acces = controle_outils(flux, [*zones, ("autre conversation", brain())], permis, clone)
    if acces:
        incidents.append("isolement du juge : " + ", ".join(acces[:5])
                         + (f" et {len(acces) - 5} autre(s)" if len(acces) > 5 else ""))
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
    if not modele.startswith("gemini-"):
        print(f"--modele {modele} : modèle Gemini attendu, le garde-fou de quota ne lit que ce groupe.")
        return 64
    zones = zones_interdites(plan, rac)
    if any(p == rac or p in rac.parents for nom, p in zones if nom != "racine"):
        print("ARRÊT : BANC_P2_RACINE est dans un dépôt interdit au juge ; la placer ailleurs.")
        return 64
    exe = exe_agy()
    if exe is None:
        print("ARRÊT : agy introuvable (PATH et %LOCALAPPDATA%/agy/bin). Repli manuel : commande `antigravity`.")
        return 3
    with verrou(rac) as seul:
        if not seul:
            print("ARRÊT : une autre commande `contre-revues` tourne déjà sur cette racine.")
            return 3
        return joue_tout(plan, rac, exe, zones, only, rejouer, modele, delai)


def joue_tout(plan, rac, exe, zones, only, rejouer, modele, delai) -> int:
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
        if not bp.venv_pret(r["clone"]):  # payer une revue qui ne peut rien exécuter fausserait la comparaison
            print(f"SAUTÉE {r['id']} : clone sans venv garni. R1 : relancer `prep` (sans --sans-sync) ; "
                  "chaîne : `uv sync` dans le clone.")
            echecs += 1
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
        res = joue(exe, outil, r, modele, delai, quota, zones, rac)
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
        print(f"{echecs} échec(s) ou revue(s) sautée(s) : relancer la même commande pour les rejouer.")
        return 1
    print("CONTRE-REVUES TERMINÉES")
    return 0
