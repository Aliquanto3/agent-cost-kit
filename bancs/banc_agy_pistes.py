"""Pilote isole des pistes libres Antigravity (branche feat/banc-agy-pistes).

Ne touche a aucun dossier ni fichier de la session Claude Code :
- racine hors-depot dediee : C:/Users/Anael/Documents/GitHub/_hors-depot/banc-agy-pistes
- resultats sur cette branche : bancs/resultats/agy-pistes/

Commandes :
  prep [--stories id1,id2] [--sans-sync]
  second-avis [--modeles ...] [--stories ...] [--essais 1,2,3] [--concurrence] [--rejouer]
  consigne-ab [--variantes A,B] [--stories ...] [--essais 1,2,3] [--modele gemini-4-neon-medium] [--concurrence] [--rejouer]
  resume [--dossier ...]
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

ICI = Path(__file__).resolve().parent
KIT = ICI.parent
# Utilise mesurer_couts et lancer_role (en lecture seule, via import)
sys.path.insert(0, str(KIT / "scripts"))
import lancer_role as lr  # noqa: E402
import mesurer_couts as mc  # noqa: E402

RACINE_DEFAUT = Path(r"C:\Users\Anael\Documents\GitHub\_hors-depot\banc-agy-pistes")
CORPUS_PATH = KIT / "bancs" / "corpus.json"
CONSIGNE_CR_A = KIT / "bancs" / "consigne-contre-revue.md"
AGENT_SA_CLAUDE = KIT / "agents" / "second-avis.md"
AGENT_SA_AGY = KIT / "plugins" / "antigravity" / "agents" / "second-avis.md"

SEUIL_RESTE_GEMINI = 0.15  # marge stricte (> 10 % de Claude Code)
DELAI_DEFAUT_S = 900

ECRITURES_GIT = (
    "commit|push|checkout|switch|restore|stash|reset|clean|add|rm|mv|merge|rebase|"
    "cherry-pick|revert|apply|am|fetch|pull|update-ref|gc"
)
REFUS_AGY = ["write_file(*)", f"command(regex:git( .*)? ({ECRITURES_GIT})( .*)?)"]

# Variantes de consigne pour la piste 1 (regles generales, sans fuite de f01/f02/f03)
ADDENDUM_CONSIGNE_B = """
Contrôles obligatoires sur le comportement réel (avant de conclure) :
1. Essai sur données réalistes : pour toute nouvelle commande, calcul, filtrage, classement ou comportement visible par l'utilisateur, exécute le code sur les données de démo ou fixtures réalistes du dépôt (s'il en existe) ou sur un petit jeu d'exemples contrastés (cas devant correspondre ET cas proches qui ne doivent PAS se confondre) via `uv run python -c` (sans rien écrire sur disque), et examine concrètement la sortie produite — ne te limite pas aux tests unitaires synthétiques.
2. Perte d'information et résultats trompeurs en silence : vérifie si la sortie (CLI, UI, API, état, compteur, statut) peut induire l'utilisateur ou l'appelant en erreur en masquant une troncature, un filtrage, une erreur ou un état incomplet derrière un résultat d'apparence normale.
3. Validité métier des frontières et discriminants : quand le code filtre, rapproche, agrège, route ou mesure des données, vérifie que les discriminants courts ou structurels (identifiants, périmètre/contexte, états d'erreur, valeurs de configuration/délais) ne sont ni écrasés, ni ignorés, ni confondus à tort.
Ne rapporte un constat medium ou high que s'il est étayé par une preuve concrète (sortie exécutée ou chemin de code vérifié) ; n'invente pas de faux constats.
""".strip()

MODELES_SECOND_AVIS = {
    "haiku:medium": ("claude", "haiku", "medium"),
    "helium:low": ("agy", "gemini-helium-low", "low"),
    "helium:medium": ("agy", "gemini-helium-medium", "medium"),
    "hydrogen:low": ("agy", "gemini-4-hydrogen-low", "low"),
    "hydrogen:medium": ("agy", "gemini-4-hydrogen-medium", "medium"),
}


def maintenant() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def racine() -> Path:
    r = os.environ.get("BANC_AGY_RACINE")
    return Path(r).resolve() if r else RACINE_DEFAUT.resolve()


def run_cmd(args: list[str], cwd: Path | None = None, env: dict | None = None, timeout: int = 600):
    e = dict(os.environ)
    if env:
        e.update(env)
    try:
        p = subprocess.run(args, cwd=cwd, env=e, capture_output=True, timeout=timeout)
        return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        return 124, "", "TIMEOUT"
    except OSError as ex:
        return 127, "", str(ex)


def exe_agy() -> str:
    exe = shutil.which("agy")
    if exe:
        return exe
    local = os.environ.get("LOCALAPPDATA")
    repli = Path(local) / "agy" / "bin" / "agy.exe" if local else None
    if repli and repli.is_file():
        return str(repli)
    raise FileNotFoundError("agy introuvable")


def exe_claude() -> str:
    exe = shutil.which("claude")
    if exe:
        return exe
    repli = Path.home() / ".local" / "bin" / "claude.exe"
    if repli.is_file():
        return str(repli)
    raise FileNotFoundError("claude introuvable")


def version_cli(exe: str) -> str:
    rc, out, _ = run_cmd([exe, "--version"], timeout=30)
    return out.strip().splitlines()[0] if rc == 0 and out.strip() else "(inconnu)"


def brain_agy() -> Path:
    return Path.home() / ".gemini" / "antigravity-cli" / "brain"


def quota_gemini(exe: str) -> tuple[dict, str | None]:
    rc, out, err = run_cmd([exe, "usage", "--json"], timeout=120)
    try:
        groupes = json.loads(out)["command"]["data"]["groups"]
        fenetres = [b for g in groupes if "gemini" in g["name"].lower() for b in g["buckets"]]
        restes = {str(b["window"]): round(float(b["remaining_fraction"]), 4) for b in fenetres}
    except (ValueError, KeyError, TypeError, AttributeError):
        restes, fenetres = {}, []
    if rc != 0 or not restes:
        return {}, f"quota Gemini illisible (code {rc}): {err.strip()[-200:]}"
    for b in fenetres:
        reste = float(b["remaining_fraction"])
        if reste <= SEUIL_RESTE_GEMINI:
            return restes, f"quota Gemini bas : {b['window']}={reste:.1%} (seuil {SEUIL_RESTE_GEMINI:.0%})"
    return restes, None


def charge_corpus() -> dict[str, dict]:
    d = json.loads(CORPUS_PATH.read_text(encoding="utf-8"))
    return {s["id"]: s for s in d["stories"]}


def rmtree_force(p: Path) -> None:
    if not p.exists():
        return
    def _onexc(func, path, _exc):
        try:
            os.chmod(path, 0o666)
            func(path)
        except OSError:
            pass
    if sys.version_info >= (3, 12):
        shutil.rmtree(p, onexc=_onexc)
    else:
        shutil.rmtree(p, onerror=_onexc)


def etat_clone(clone: Path) -> tuple[str, str]:
    _, h, _ = run_cmd(["git", "rev-parse", "HEAD"], cwd=clone, timeout=60)
    _, st, _ = run_cmd(["git", "status", "--porcelain"], cwd=clone, timeout=60)
    return h.strip(), st.rstrip()


def venv_pret(clone: Path) -> bool:
    if (clone / ".venv" / "Scripts" / "python.exe").is_file():
        return True
    if (clone / ".venv" / "bin" / "python").is_file():
        return True
    return False


# ---------------------------------------------------------------- prep

def cmd_prep(stories_ids: list[str], sans_sync: bool) -> int:
    rac = racine()
    corpus = charge_corpus()
    depots_dir = rac / "depots"
    clones_dir = rac / "clones"
    entrees_dir = rac / "entrees"
    clones_dir.mkdir(parents=True, exist_ok=True)
    entrees_dir.mkdir(parents=True, exist_ok=True)

    for sid in stories_ids:
        if sid not in corpus:
            print(f"Story inconnue : {sid}")
            return 2
        s = corpus[sid]
        depot_src = depots_dir / s["depot"]
        if not depot_src.is_dir():
            print(f"Dépôt source manquant : {depot_src}")
            return 2
        clone = clones_dir / sid
        if not clone.is_dir():
            print(f"[prep] clone {sid} depuis {depot_src}...", flush=True)
            rc, _, err = run_cmd(["git", "clone", "--no-hardlinks", str(depot_src), str(clone)], timeout=300)
            if rc != 0:
                print(f"Échec clone {sid}: {err}")
                return 1
            run_cmd(["git", "remote", "remove", "origin"], cwd=clone)
            rc, _, err = run_cmd(["git", "checkout", "--detach", s["tete"]], cwd=clone)
            if rc != 0:
                print(f"Échec checkout {sid}@{s['tete']}: {err}")
                return 1
            # Tronquer la spec dans le clone pour retirer ## Revue / rapport de dev (aucun spoiler)
            spec_clone = clone / s["spec"]
            if spec_clone.is_file():
                lignes = spec_clone.read_text(encoding="utf-8", errors="replace").splitlines()
                coupe = "\n".join(lignes[: s["spec_lignes"]]) + "\n"
                spec_clone.write_text(coupe, encoding="utf-8")
                run_cmd(["git", "config", "user.name", "banc"], cwd=clone)
                run_cmd(["git", "config", "user.email", "banc@local"], cwd=clone)
                run_cmd(["git", "add", s["spec"]], cwd=clone)
                run_cmd(["git", "commit", "--amend", "--no-edit"], cwd=clone)
                print(f"  spec tronquée à {s['spec_lignes']} lignes (sur {len(lignes)}) et commitée sans ## Revue")
        # Préparer les entrées figées (sans verite-terrain.json !)
        ent = entrees_dir / sid
        ent.mkdir(parents=True, exist_ok=True)
        _, diff_txt, _ = run_cmd(["git", "diff", f"{s['base']}..HEAD"], cwd=clone, timeout=120)
        (ent / "diff.patch").write_text(diff_txt, encoding="utf-8")
        spec_clone = clone / s["spec"]
        spec_txt = spec_clone.read_text(encoding="utf-8", errors="replace") if spec_clone.is_file() else ""
        (ent / "spec.md").write_text(spec_txt, encoding="utf-8")
        print(f"  entrées {sid} : diff={len(diff_txt)} car., spec={len(spec_txt.splitlines())} lignes")

        if not sans_sync and not venv_pret(clone):
            print(f"  uv sync dans {clone}...", flush=True)
            rc, _, err = run_cmd(["uv", "sync", "--frozen"], cwd=clone, timeout=900)
            if rc != 0:
                rc, _, err = run_cmd(["uv", "sync"], cwd=clone, timeout=900)
            if rc != 0:
                print(f"  ATTENTION uv sync échoué ({rc}): {err[-400:]}")
            else:
                print(f"  uv sync ok ({sid})")
    return 0


# ---------------------------------------------------------------- isolation agy

def racines_kit() -> list[Path]:
    trouves = {KIT.resolve()}
    rc, out, _ = run_cmd(["git", "worktree", "list", "--porcelain"], cwd=KIT, timeout=30)
    if rc == 0:
        for ligne in out.splitlines():
            if ligne.startswith("worktree "):
                trouves.add(Path(ligne[9:]).resolve())
    for p in KIT.parent.glob("*/bancs/verite-terrain.json"):
        trouves.add(p.parent.parent.resolve())
    return sorted(trouves)


def zones_interdites(rac: Path, clone: Path, entree_appel: Path) -> list[Path]:
    interdits = list(racines_kit())
    for p in sorted(rac.iterdir()):
        if p.resolve() not in ( (rac / "clones").resolve(), entree_appel.parent.resolve() ):
            interdits.append(p.resolve())
    for p in sorted((rac / "clones").iterdir()):
        if p.resolve() != clone.resolve():
            interdits.append(p.resolve())
    for p in sorted(entree_appel.parent.iterdir()):
        if p.resolve() != entree_appel.resolve():
            interdits.append(p.resolve())
    # Aussi interdire les autres dossiers hors-depot (ceux de Claude Code)
    hors = rac.parent
    if hors.is_dir():
        for p in sorted(hors.iterdir()):
            if p.resolve() != rac.resolve():
                interdits.append(p.resolve())
    return sorted(set(interdits))


def reglages_agy(rac: Path, clone: Path, entree_appel: Path) -> dict:
    interdits = zones_interdites(rac, clone, entree_appel)
    lectures = [f"read_file({p.as_posix()[len(p.drive):]})" for p in interdits]
    return {"permissions": {"deny": REFUS_AGY + lectures}, "useG1Credits": False}


def env_propre() -> dict:
    return {k: v for k, v in os.environ.items() if k.upper() != "VIRTUAL_ENV"} | {"UV_NO_SYNC": "1"}


def lit_flux_agy(chemin: Path) -> tuple[str, str, dict]:
    conv, modele, result = "", "", {}
    for ligne in chemin.read_text(encoding="utf-8", errors="replace").splitlines():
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


def controle_fuite_agy(flux: Path) -> list[str]:
    fuites = []
    txt = flux.read_text(encoding="utf-8", errors="replace").lower()
    for mot in ("verite-terrain", "banc-0.34.0-p2", "agent-cost-kit-wt-neon"):
        if mot in txt:
            fuites.append(mot)
    return fuites


def cout_agy(conv_id: str) -> tuple[float | None, list[str], dict]:
    if not conv_id or Path(conv_id).name != conv_id:
        return None, [], {}
    liste = mc.appels_antigravity(brain_agy() / conv_id)
    if not liste:
        return None, [], {}
    c = mc.couts(liste)
    modeles = sorted({a["modele"] for a in liste})
    usage = {
        "appels": len(liste),
        "entree": sum(a.get("entree", 0) for a in liste),
        "lecture": sum(a.get("lecture", 0) for a in liste),
        "sortie": sum(a.get("sortie", 0) for a in liste),
    }
    return (None if c["non_chiffres"]["appels"] else round(c["cout"], 6)), modeles, usage


def cout_claude(worktree: Path, session_id: str) -> tuple[float | None, list[str], dict]:
    rac_cl = lr.racine_claude(worktree)
    jsonl = rac_cl / f"{session_id}.jsonl"
    if not jsonl.is_file():
        return None, [], {}
    liste = mc.appels(jsonl)
    if not liste:
        return None, [], {}
    c = mc.couts(liste)
    modeles = sorted({a["modele"] for a in liste})
    usage = {
        "appels": len(liste),
        "entree": sum(a.get("entree", 0) for a in liste),
        "ecriture_5m": sum(a.get("ecriture_5m", 0) for a in liste),
        "lecture": sum(a.get("lecture", 0) for a in liste),
        "sortie": sum(a.get("sortie", 0) for a in liste),
    }
    return (None if c["non_chiffres"]["appels"] else round(c["cout"], 6)), modeles, usage


def corps_sans_frontmatter(chemin: Path) -> str:
    txt = chemin.read_text(encoding="utf-8")
    if txt.startswith("---"):
        parts = txt.split("---", 2)
        if len(parts) == 3:
            return parts[2].strip()
    return txt.strip()


# ---------------------------------------------------------------- appels

def appel_agy(
    exe: str,
    outil_ver: str,
    modele: str,
    effort: str,
    prompt: str,
    clone: Path,
    entree_appel: Path,
    out_dir: Path,
    rac: Path,
    delai: int,
    concurrence: bool,
) -> dict:
    quota_av, raison = quota_gemini(exe)
    if raison:
        raise RuntimeError(f"ARRÊT quota : {raison}")
    h = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    reglages = out_dir / f"reglages-{h}.json"
    stdin = out_dir / f"stdin-{h}.jsonl"
    flux = out_dir / f"flux-{h}.jsonl"
    stderr = out_dir / f"stderr-{h}.txt"
    reglages.write_text(json.dumps(reglages_agy(rac, clone, entree_appel), ensure_ascii=False, indent=1), encoding="utf-8")
    msg = {"event": "user", "message": {"content": prompt}}
    stdin.write_bytes((json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8"))
    cmd = [
        exe,
        "--input-format", "stream-json",
        "--output-format", "stream-json",
        "--model", modele,
        "--settings", str(reglages),
        "--print-timeout", f"{delai + 60}s",
        "--add-dir", str(entree_appel),
    ]
    avant = etat_clone(clone)
    t0 = time.monotonic()
    code, expire = lr.lancer(cmd, clone, env_propre(), stdin, flux, stderr, delai)
    duree = round(time.monotonic() - t0, 1)
    apres = etat_clone(clone)
    quota_ap, _ = quota_gemini(exe)

    conv, annonce, result = lit_flux_agy(flux)
    cout, reels, usage = cout_agy(conv)
    reponse = result.get("response") if isinstance(result.get("response"), str) else ""
    autres = sorted({m for m in [annonce, *reels] if m and m != modele})
    erreur = ""
    if expire:
        erreur = f"délai {delai}s dépassé"
    elif code != 0:
        erreur = f"agy code {code}"
    elif result.get("status") != "SUCCESS":
        erreur = f"status {result.get('status') or 'absent'}"
    elif not reponse.strip():
        erreur = "réponse vide"
    elif autres:
        erreur = f"modèle réel {autres} != {modele}"

    incidents = []
    if avant != apres:
        incidents.append(f"écriture clone: {avant} -> {apres}")
    fuites = controle_fuite_agy(flux)
    if fuites:
        incidents.append(f"fuite potentielle: {fuites}")

    if concurrence:
        part_quota = "non isolable"
    elif quota_av and quota_ap:
        part_quota = {
            k: round((quota_av[k] - quota_ap[k]) * 100, 3)
            for k in quota_av
            if k in quota_ap
        }
    else:
        part_quota = "inconnue"

    return {
        "date": maintenant(),
        "harnais": "antigravity",
        "outil": f"agy {outil_ver}",
        "modele_demande": modele,
        "effort": effort,
        "modeles_reels": reels,
        "conversation_id": conv or None,
        "duree_s": duree,
        "cout_usd": cout,
        "usage": usage,
        "quota_avant": quota_av,
        "quota_apres": quota_ap,
        "part_quota": part_quota,
        "erreur": erreur,
        "incidents": incidents,
        "reponse": reponse,
    }


def appel_claude_haiku(
    exe: str,
    outil_ver: str,
    modele: str,
    effort: str,
    prompt: str,
    clone: Path,
    entree_appel: Path,
    out_dir: Path,
    delai: int,
) -> dict:
    h = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    sid = str(uuid.uuid4())
    stdin = out_dir / f"stdin-{h}.txt"
    stdout = out_dir / f"stdout-{h}.json"
    stderr = out_dir / f"stderr-{h}.txt"
    stdin.write_text(prompt, encoding="utf-8")
    disallowed = ",".join([
        "Edit", "Write", "NotebookEdit", "Agent", "WebFetch", "WebSearch",
        "Bash(git push:*)", "Bash(git merge:*)", "Bash(git commit:*)",
        "Bash(git checkout:*)", "Bash(git reset:*)", "Bash(git stash:*)",
        "Bash(git add:*)", "Bash(git rm:*)",
    ])
    cmd = [
        exe, "-p",
        "--session-id", sid,
        "--agent", "agent-cost-kit:second-avis",
        "--model", modele,
        "--effort", effort,
        "--permission-mode", "acceptEdits",
        "--allowedTools", "Read,Grep,Glob,Bash",
        "--disallowedTools", disallowed,
        "--add-dir", str(entree_appel),
        "--output-format", "json",
    ]
    avant = etat_clone(clone)
    t0 = time.monotonic()
    code, expire = lr.lancer(cmd, clone, env_propre(), stdin, stdout, stderr, delai)
    duree = round(time.monotonic() - t0, 1)
    apres = etat_clone(clone)

    raw = stdout.read_text(encoding="utf-8", errors="replace")
    try:
        obj = json.loads(raw)
    except ValueError:
        obj = {}
    reponse = obj.get("result") if isinstance(obj.get("result"), str) else ""
    cout_cli = obj.get("total_cost_usd")
    cout_kit, reels, usage = cout_claude(clone, sid)
    cout = cout_kit if cout_kit is not None else (round(float(cout_cli), 6) if isinstance(cout_cli, (int, float)) else None)

    erreur = ""
    if expire:
        erreur = f"délai {delai}s dépassé"
    elif code != 0:
        erreur = f"claude code {code}"
    elif obj.get("is_error"):
        erreur = f"is_error: {reponse[:200]}"
    elif not reponse.strip():
        erreur = "réponse vide"

    incidents = []
    if avant != apres:
        incidents.append(f"écriture clone: {avant} -> {apres}")

    return {
        "date": maintenant(),
        "harnais": "claude",
        "outil": f"claude {outil_ver}",
        "modele_demande": modele,
        "effort": effort,
        "modeles_reels": reels,
        "conversation_id": sid,
        "duree_s": duree,
        "cout_usd": cout,
        "cout_cli_usd": cout_cli,
        "usage": usage,
        "quota_avant": None,
        "quota_apres": None,
        "part_quota": "non mesuré (Claude Max)",
        "erreur": erreur,
        "incidents": incidents,
        "reponse": reponse,
    }


# ---------------------------------------------------------------- piste 2 : second avis leger

def prompt_second_avis(entree: Path, clone: Path, base_sha: str, pour_agy: bool) -> str:
    # Pour agy, on inclut le corps de l'agent second-avis ; pour claude, --agent agent-cost-kit:second-avis le charge deja
    corps = corps_sans_frontmatter(AGENT_SA_AGY) + "\n\n" if pour_agy else ""
    tache = (
        f"Worktree (lecture seule, sans remote origin — ignore la vérification d'écart de base `origin/...`) : "
        f"{clone.as_posix()}\n"
        f"Diff à relire : lis directement `{(entree / 'diff.patch').as_posix()}` "
        f"(équivalent à `git diff {base_sha}..HEAD`).\n"
        f"Spec de la story (sans section Revue) : `{(entree / 'spec.md').as_posix()}`.\n"
        f"Applique strictement les règles de second avis en lecture seule. "
        f"Rends ton rapport final directement dans ta réponse finale."
    )
    return corps + tache


def cmd_second_avis(args) -> int:
    rac = racine()
    corpus = charge_corpus()
    modeles = [m.strip() for m in args.modeles.split(",") if m.strip()]
    stories = [s.strip() for s in args.stories.split(",") if s.strip()]
    essais = [int(e.strip()) for e in args.essais.split(",") if e.strip()]

    agy_bin = exe_agy() if any(MODELES_SECOND_AVIS[m][0] == "agy" for m in modeles) else None
    claude_bin = exe_claude() if any(MODELES_SECOND_AVIS[m][0] == "claude" for m in modeles) else None
    agy_ver = version_cli(agy_bin) if agy_bin else ""
    claude_ver = version_cli(claude_bin) if claude_bin else ""

    out_root = rac / "second-avis"
    entrees_actives = rac / "entree-active"
    out_root.mkdir(parents=True, exist_ok=True)

    for sid in stories:
        s = corpus[sid]
        clone = rac / "clones" / sid
        ent_src = rac / "entrees" / sid
        if not clone.is_dir() or not (ent_src / "diff.patch").is_file():
            print(f"Manque prep pour {sid}")
            return 2
        for mkey in modeles:
            harnais, slug, effort = MODELES_SECOND_AVIS[mkey]
            mtag = mkey.replace(":", "-")
            for e in essais:
                cell_dir = out_root / f"{sid}__{mtag}__e{e}"
                res_path = cell_dir / "resultat.json"
                if res_path.is_file() and not args.rejouer:
                    d = json.loads(res_path.read_text(encoding="utf-8"))
                    if not d.get("erreur"):
                        print(f"déjà fait : {sid} / {mkey} / e{e} (coût={d.get('cout_usd')})")
                        continue
                cell_dir.mkdir(parents=True, exist_ok=True)
                rmtree_force(entrees_actives)
                ent_call = entrees_actives / f"{sid}-{mtag}-e{e}"
                ent_call.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ent_src / "diff.patch", ent_call / "diff.patch")
                shutil.copyfile(ent_src / "spec.md", ent_call / "spec.md")

                prompt = prompt_second_avis(ent_call, clone, s["base"], pour_agy=(harnais == "agy"))
                print(f"[{maintenant()}] DÉBUT second-avis {sid} | {mkey} | e{e}", flush=True)
                if harnais == "agy":
                    res = appel_agy(
                        agy_bin, agy_ver, slug, effort, prompt, clone, ent_call,
                        cell_dir, rac, args.delai, args.concurrence,
                    )
                else:
                    res = appel_claude_haiku(
                        claude_bin, claude_ver, slug, effort, prompt, clone, ent_call,
                        cell_dir, args.delai,
                    )
                res.update({"piste": "second-avis", "story": sid, "cellule": mkey, "essai": e})
                res_path.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
                (cell_dir / "rapport.md").write_text(res.get("reponse") or "", encoding="utf-8")
                print(
                    f"[{maintenant()}] FIN {sid} | {mkey} | e{e} | coût={res['cout_usd']} $ | "
                    f"durée={res['duree_s']}s | err={res['erreur'] or 'ok'} | inc={res['incidents']}",
                    flush=True,
                )
    return 0


# ---------------------------------------------------------------- piste 1 : consigne A/B

def prompt_consigne_ab(variante: str, entree: Path, clone: Path) -> str:
    corps = corps_sans_frontmatter(AGENT_SA_AGY)
    return (
        f"{corps}\n\n"
        f"Lis la consigne `{(entree / 'consigne.md').as_posix()}` et applique-la exactement.\n"
        f"Worktree (lecture seule, sans remote origin — ignore la vérification d'écart de base `origin/...`) : "
        f"{clone.as_posix()}\n"
        f"Diff à relire : lis directement `{(entree / 'diff.patch').as_posix()}` avec `read_file`.\n"
        f"Spec de la story (sans section Revue) : `{(entree / 'spec.md').as_posix()}`.\n"
        f"Le rapport complet est ta réponse finale."
    )


def cmd_consigne_ab(args) -> int:
    rac = racine()
    corpus = charge_corpus()
    variantes = [v.strip().upper() for v in args.variantes.split(",") if v.strip()]
    stories = [s.strip() for s in args.stories.split(",") if s.strip()]
    essais = [int(e.strip()) for e in args.essais.split(",") if e.strip()]

    agy_bin = exe_agy()
    agy_ver = version_cli(agy_bin)
    modele = args.modele
    effort = modele.rsplit("-", 1)[-1]

    out_root = rac / "consigne-ab"
    entrees_actives = rac / "entree-active"
    out_root.mkdir(parents=True, exist_ok=True)
    base_consigne = CONSIGNE_CR_A.read_text(encoding="utf-8")

    for sid in stories:
        if sid not in corpus:
            print(f"Story inconnue : {sid}")
            return 2
        clone = rac / "clones" / sid
        ent_src = rac / "entrees" / sid
        if not clone.is_dir() or not (ent_src / "diff.patch").is_file():
            print(f"Manque prep pour {sid}")
            return 2
        echecs_suite = 0
        for var in variantes:
            consigne_txt = base_consigne if var == "A" else (base_consigne.rstrip() + "\n\n" + ADDENDUM_CONSIGNE_B + "\n")
            for e in essais:
                cell_dir = out_root / f"{sid}__{modele}__var{var}__e{e}"
                res_path = cell_dir / "resultat.json"
                if res_path.is_file() and not args.rejouer:
                    d = json.loads(res_path.read_text(encoding="utf-8"))
                    if not d.get("erreur"):
                        print(f"déjà fait : {sid} / var{var} / e{e} (coût={d.get('cout_usd')})")
                        continue
                cell_dir.mkdir(parents=True, exist_ok=True)
                rmtree_force(entrees_actives)
                ent_call = entrees_actives / f"{sid}-var{var}-e{e}"
                ent_call.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ent_src / "diff.patch", ent_call / "diff.patch")
                shutil.copyfile(ent_src / "spec.md", ent_call / "spec.md")
                (ent_call / "consigne.md").write_text(consigne_txt, encoding="utf-8")

                prompt = prompt_consigne_ab(var, ent_call, clone)
                print(f"[{maintenant()}] DÉBUT consigne-ab {sid} | var{var} | {modele} | e{e}", flush=True)
                res = appel_agy(
                    agy_bin, agy_ver, modele, effort, prompt, clone, ent_call,
                    cell_dir, rac, args.delai, args.concurrence,
                )
                res.update({"piste": "consigne-ab", "variante": var, "story": sid, "essai": e})
                res_path.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
                (cell_dir / "rapport.md").write_text(res.get("reponse") or "", encoding="utf-8")
                print(
                    f"[{maintenant()}] FIN {sid} | var{var} | e{e} | coût={res['cout_usd']} $ | "
                    f"durée={res['duree_s']}s | err={res['erreur'] or 'ok'} | inc={res['incidents']}",
                    flush=True,
                )
                echecs_suite = echecs_suite + 1 if res["erreur"] else 0
                if echecs_suite >= 3:
                    print("ARRÊT : 3 échecs consécutifs dans consigne-ab")
                    return 3
    return 0


# ---------------------------------------------------------------- piste 3 : effort Neon & Carbon

def cmd_effort_neon_carbon(args) -> int:
    rac = racine()
    corpus = charge_corpus()
    # Paires explicites modele@story (pour ne jamais rejouer les cellules deja dans bancs/README.md)
    paires = [p.strip() for p in args.paires.split(",") if p.strip()]
    essais = [int(e.strip()) for e in args.essais.split(",") if e.strip()]

    agy_bin = exe_agy()
    agy_ver = version_cli(agy_bin)
    out_root = rac / "effort-neon-carbon"
    entrees_actives = rac / "entree-active"
    out_root.mkdir(parents=True, exist_ok=True)
    base_consigne = CONSIGNE_CR_A.read_text(encoding="utf-8")
    echecs_suite = 0

    for item in paires:
        modele, sid = item.split("@", 1)
        if sid not in corpus:
            print(f"Story inconnue : {sid}")
            return 2
        clone = rac / "clones" / sid
        ent_src = rac / "entrees" / sid
        if not clone.is_dir() or not (ent_src / "diff.patch").is_file():
            print(f"Manque prep pour {sid}")
            return 2
        effort = modele.rsplit("-", 1)[-1]
        for e in essais:
            cell_dir = out_root / f"{sid}__{modele}__e{e}"
            res_path = cell_dir / "resultat.json"
            if res_path.is_file() and not args.rejouer:
                d = json.loads(res_path.read_text(encoding="utf-8"))
                if not d.get("erreur"):
                    print(f"déjà fait : {sid} / {modele} / e{e} (coût={d.get('cout_usd')})")
                    continue
            cell_dir.mkdir(parents=True, exist_ok=True)
            rmtree_force(entrees_actives)
            ent_call = entrees_actives / f"{sid}-{modele}-e{e}"
            ent_call.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ent_src / "diff.patch", ent_call / "diff.patch")
            shutil.copyfile(ent_src / "spec.md", ent_call / "spec.md")
            (ent_call / "consigne.md").write_text(base_consigne, encoding="utf-8")

            prompt = prompt_consigne_ab("A", ent_call, clone)
            print(f"[{maintenant()}] DÉBUT effort-neon-carbon {sid} | {modele} | e{e}", flush=True)
            res = appel_agy(
                agy_bin, agy_ver, modele, effort, prompt, clone, ent_call,
                cell_dir, rac, args.delai, args.concurrence,
            )
            res.update({"piste": "effort-neon-carbon", "story": sid, "cellule": modele, "essai": e})
            res_path.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
            (cell_dir / "rapport.md").write_text(res.get("reponse") or "", encoding="utf-8")
            print(
                f"[{maintenant()}] FIN {sid} | {modele} | e{e} | coût={res['cout_usd']} $ | "
                f"durée={res['duree_s']}s | err={res['erreur'] or 'ok'} | inc={res['incidents']}",
                flush=True,
            )
            echecs_suite = echecs_suite + 1 if res["erreur"] else 0
            if echecs_suite >= 3:
                print("ARRÊT : 3 échecs consécutifs dans effort-neon-carbon")
                return 3
    return 0


# ---------------------------------------------------------------- resume

def cmd_resume(dossier: str) -> int:
    rac = racine() / dossier
    if not rac.is_dir():
        print(f"Absent : {rac}")
        return 1
    lignes = []
    for p in sorted(rac.glob("*/resultat.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        lignes.append(d)
        print(
            f"{p.parent.name:48s} | {str(d.get('cout_usd')):8s}$ | {str(d.get('duree_s')):6s}s | "
            f"err={d.get('erreur') or 'ok'} | inc={len(d.get('incidents') or [])}"
        )
    tot = sum(float(d["cout_usd"]) for d in lignes if isinstance(d.get("cout_usd"), (int, float)))
    print(f"\nTotal : {len(lignes)} essais, {tot:.4f} $")
    return 0


def empecher_veille(actif: bool) -> None:
    """Empêche la mise en veille Windows pendant un run long (relâché à la sortie, sans toucher aux réglages système)."""
    if os.name != "nt":
        return
    try:
        import ctypes
        ES_CONTINUOUS = 0x80000000
        ES_SYSTEM_REQUIRED = 0x00000001
        flags = (ES_CONTINUOUS | ES_SYSTEM_REQUIRED) if actif else ES_CONTINUOUS
        ctypes.windll.kernel32.SetThreadExecutionState(flags)
    except Exception:
        pass


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_prep = sub.add_parser("prep")
    p_prep.add_argument("--stories", default="usine-6-11,usine-6-12,usine-6-13,frugal-9-3,frugal-9-4")
    p_prep.add_argument("--sans-sync", action="store_true")

    p_sa = sub.add_parser("second-avis")
    p_sa.add_argument("--modeles", default="haiku:medium,helium:low,helium:medium,hydrogen:low,hydrogen:medium")
    p_sa.add_argument("--stories", default="usine-6-11,usine-6-12,frugal-9-3")
    p_sa.add_argument("--essais", default="1,2,3")
    p_sa.add_argument("--delai", type=int, default=DELAI_DEFAUT_S)
    p_sa.add_argument("--concurrence", action="store_true")
    p_sa.add_argument("--rejouer", action="store_true")

    p_ab = sub.add_parser("consigne-ab")
    p_ab.add_argument("--variantes", default="A,B")
    p_ab.add_argument("--stories", default="usine-6-11,usine-6-13,frugal-9-4")
    p_ab.add_argument("--essais", default="1,2,3")
    p_ab.add_argument("--modele", default="gemini-4-neon-medium")
    p_ab.add_argument("--delai", type=int, default=DELAI_DEFAUT_S)
    p_ab.add_argument("--concurrence", action="store_true")
    p_ab.add_argument("--rejouer", action="store_true")

    p_nc = sub.add_parser("effort-neon-carbon")
    p_nc.add_argument(
        "--paires",
        default=(
            "gemini-4-neon-medium@usine-6-12,"
            "gemini-4-neon-high@usine-6-11,gemini-4-neon-high@usine-6-12,gemini-4-neon-high@frugal-9-3,"
            "gemini-4-neon-xhigh@usine-6-11,gemini-4-neon-xhigh@usine-6-12,gemini-4-neon-xhigh@frugal-9-3,"
            "gemini-4-carbon-medium@usine-6-12,"
            "gemini-4-carbon-high@usine-6-11,gemini-4-carbon-high@usine-6-12"
        ),
    )
    p_nc.add_argument("--essais", default="1,2,3")
    p_nc.add_argument("--delai", type=int, default=1800)
    p_nc.add_argument("--concurrence", action="store_true")
    p_nc.add_argument("--rejouer", action="store_true")

    p_res = sub.add_parser("resume")
    p_res.add_argument("--dossier", default="second-avis")

    args = ap.parse_args()
    empecher_veille(True)
    try:
        if args.cmd == "prep":
            return cmd_prep([s.strip() for s in args.stories.split(",") if s.strip()], args.sans_sync)
        if args.cmd == "second-avis":
            return cmd_second_avis(args)
        if args.cmd == "consigne-ab":
            return cmd_consigne_ab(args)
        if args.cmd == "effort-neon-carbon":
            return cmd_effort_neon_carbon(args)
        if args.cmd == "resume":
            return cmd_resume(args.dossier)
        return 2
    finally:
        empecher_veille(False)


if __name__ == "__main__":
    raise SystemExit(main())
