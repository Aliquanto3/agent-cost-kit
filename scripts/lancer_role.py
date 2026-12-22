"""Seul point d'entrée d'un appel d'un harnais vers un autre : lance un rôle du kit sans interaction.

Usage :
  uv run --no-project python scripts/lancer_role.py --harnais {claude,vibe,antigravity,copilot}
      --role {orchestrateur,dev-story,second-avis,reviewer,lookup} --story <id> --worktree <chemin>
      --base <sha> --consigne <fichier> --rapport <fichier> --time-limit <s>
      [--max-price <$>] [--modele <id>] [--effort <niveau>]

Écrit `appel.json` à côté de `--rapport`, même en cas d'échec. Codes : 0 ok, 1 rapport_vide,
2 commits_absents, 3 harnais_absent, 4 ecriture_inattendue, 5 rc_harnais, 64 usage, 124 delai.
Bibliothèque standard seulement, Python 3.10. Mode d'emploi : docs/multi-harnais.md.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

try:
    import tomllib
except ImportError:  # Python 3.10
    tomllib = None

KIT = Path(__file__).resolve().parent.parent
FORMAT = 1
HARNAIS = ("claude", "vibe", "antigravity", "copilot")
SANS_LANCEMENT = ("antigravity", "copilot")  # pas de lancement sans interaction prouvé (phase 0)
ROLES = ("orchestrateur", "dev-story", "second-avis", "reviewer", "lookup")
ROLES_COMMIT = ("dev-story", "reviewer")
ROLES_LECTURE = ("second-avis", "lookup")
PLUGIN_CLAUDE = "agent-cost-kit"  # agents du plugin : --agent agent-cost-kit:<role>
OUTILS_CLAUDE_LECTURE = ("Read", "Grep", "Glob", "Bash")
OUTILS_CLAUDE_ECRITURE = OUTILS_CLAUDE_LECTURE + ("Edit", "Write")
INTERDITS_CLAUDE = ("Bash(git push:*)", "Bash(git merge:*)", "Bash(gh pr merge:*)")
MARGE_VIBE_S = 15  # Vibe tient --time-limit lui-même et écrit son export : le script coupe un peu après
GRACE_S = 5
DELAI_VERSION_S = 15
STORY_RE = re.compile(r"[A-Za-z0-9._-]+")
SECRET_RE = re.compile(r"key|token|secret", re.IGNORECASE)

CODES = {
    "usage": 64,
    "harnais_absent": 3,
    "delai": 124,
    "rc_harnais": 5,
    "rapport_vide": 1,
    "commits_absents": 2,
    "ecriture_inattendue": 4,
}
PRIORITE = tuple(CODES)  # 64 > 3 > 124 > 5 > 1 > 2/4


class ErreurUsage(Exception):
    pass


class Parseur(argparse.ArgumentParser):
    def error(self, message):  # sortie 64, pas 2 (2 = commits_absents)
        raise ErreurUsage(message)


def parseur() -> Parseur:
    ap = Parseur(description="Lance un rôle du kit sous un harnais, sans interaction (docs/multi-harnais.md).")
    ap.add_argument("--harnais", required=True, choices=HARNAIS)
    ap.add_argument("--role", required=True, choices=ROLES)
    ap.add_argument("--story", required=True)
    ap.add_argument("--worktree", required=True)
    ap.add_argument("--base", required=True)
    ap.add_argument("--consigne", required=True)
    ap.add_argument("--rapport", required=True)
    ap.add_argument("--time-limit", required=True, type=int)
    ap.add_argument("--max-price", type=float)
    ap.add_argument("--modele")
    ap.add_argument("--effort")
    return ap


def maintenant() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def git(args: list[str], cwd: Path) -> tuple[int, str]:
    try:
        p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except OSError:
        return 1, ""
    return p.returncode, p.stdout


def empreinte(chemin: Path) -> str | None:
    """SHA-256 du contenu d'un fichier, lu par blocs ; None s'il est absent, illisible ou non régulier.

    Un lien symbolique est haché sur sa cible (comme Git), sans la suivre : un lien vers /dev/zero
    ou vers un dossier ne bloque pas le script."""
    try:
        st = os.lstat(chemin)
        h = hashlib.sha256()
        if stat.S_ISLNK(st.st_mode):
            h.update(os.fsencode(os.readlink(chemin)))
        elif stat.S_ISREG(st.st_mode):
            with open(chemin, "rb") as f:
                for bloc in iter(lambda: f.read(1 << 20), b""):
                    h.update(bloc)
        else:
            return None
        return h.hexdigest()
    except OSError:
        return None


def statut(top: Path, exclus: set[str], contenu: bool = True) -> list[str]:
    """Entrées de `git status --porcelain -z`, fichiers non suivis compris, hors fichiers du script.

    Chaque entrée porte l'empreinte du contenu du fichier : réécrire un fichier déjà modifié ou
    déjà non suivi change donc le statut, même si sa ligne porcelain reste la même. Sans `contenu`
    (rôles qui commitent), pas d'empreinte : seule la propreté de l'arbre est notée."""
    _, sortie = git(["status", "--porcelain", "-z", "--untracked-files=all"], top)
    jetons = sortie.split("\0")
    entrees, i = [], 0
    while i < len(jetons):
        j = jetons[i]
        i += 1
        if len(j) < 4:
            continue
        if "R" in j[:2] or "C" in j[:2]:
            i += 1  # chemin d'origine du renommage
        if j[3:] not in exclus:
            entrees.append(f"{j}\0{empreinte(top / j[3:])}" if contenu else j)
    return sorted(entrees)


def relatifs(top: Path, chemins: list[Path]) -> set[str]:
    rel = set()
    for c in chemins:
        try:
            rel.add(c.resolve().relative_to(top).as_posix())
        except ValueError:
            pass
    return rel


# ---------------------------------------------------------------- désignation des rôles

def entete_agent(role: str) -> dict:
    """`model` et `effort` de l'en-tête de agents/<role>.md du kit."""
    chemin = KIT / "agents" / f"{role}.md"
    vals: dict = {}
    try:
        lignes = chemin.read_text(encoding="utf-8").splitlines()
    except OSError:
        return vals
    if not lignes or lignes[0].strip() != "---":
        return vals
    for ligne in lignes[1:]:
        if ligne.strip() == "---":
            break
        cle, _, val = ligne.partition(":")
        if cle.strip() in ("model", "effort"):
            vals[cle.strip()] = val.strip()
    return vals


def lire_toml(texte: str) -> dict:
    """tomllib si présent ; sinon lecture minimale des clés utiles (fichiers générés par le kit)."""
    if tomllib is not None:
        return tomllib.loads(texte)
    d: dict = {}
    m = re.search(r"^active_model\s*=\s*\"([^\"]*)\"", texte, re.MULTILINE)
    if m:
        d["active_model"] = m.group(1)
    m = re.search(r"^enabled_tools\s*=\s*\[([^\]]*)\]", texte, re.MULTILINE)
    if m:
        d["enabled_tools"] = re.findall(r"\"([^\"]*)\"", m.group(1))
    m = re.search(r"^instructions\s*=\s*'''\n?(.*?)'''", texte, re.MULTILINE | re.DOTALL)
    if m:
        d["instructions"] = m.group(1)
    modeles = []
    for segment in re.split(r"^\[\[models\]\]\s*$", texte, flags=re.MULTILINE)[1:]:
        segment = re.split(r"^\[", segment, maxsplit=1, flags=re.MULTILINE)[0]
        entree = dict(re.findall(r"^(\w+)\s*=\s*\"([^\"]*)\"", segment, re.MULTILINE))
        modeles.append(entree)
    if modeles:
        d["models"] = modeles
    return d


def vibe_home() -> Path:
    return Path(os.environ.get("VIBE_HOME") or Path.home() / ".vibe")


def toml_role_vibe(role: str) -> Path | None:
    for c in (vibe_home() / "agents" / f"{role}.toml", KIT / "vibe-agents" / f"{role}.toml"):
        if c.is_file():
            return c
    return None


def config_vibe() -> dict:
    try:
        return lire_toml((vibe_home() / "config.toml").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def effort_alias(config: dict, alias: str | None) -> str | None:
    for m in config.get("models") or []:
        if isinstance(m, dict) and m.get("alias") == alias:
            return m.get("thinking")
    return None


# ---------------------------------------------------------------- sessions

def racine_claude(worktree: Path) -> Path:
    config = os.environ.get("CLAUDE_CONFIG_DIR")
    base = Path(config) if config else Path.home() / ".claude"
    return base / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(worktree.resolve()))


def racine_vibe() -> Path:
    return vibe_home() / "logs" / "session" / "unified"


def objet(valeur) -> dict:
    return valeur if isinstance(valeur, dict) else {}


def lire_objet_json(chemin: Path) -> dict:
    try:
        return objet(json.loads(chemin.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return {}


def parents_vibe(dossier: Path, meta: dict) -> set[str]:
    """Liens de parenté de meta.json et, pour une fille qui n'en a pas, de listing-summary.json."""
    entree = objet(lire_objet_json(dossier / "listing-summary.json").get("entry"))
    liens = [meta.get(c) for c in ("parent_session_id", "spawned_by_session_id", "started_by_session_id")]
    liens += [objet(entree.get("identity")).get("parent_session_id"), objet(entree.get("session")).get("parentSessionId")]
    return {x for x in liens if isinstance(x, str)}


def dans_worktree(meta: dict, worktree: Path) -> bool:
    """Session ouverte dans le worktree ou un sous-dossier, hors dépôt imbriqué (`.claude/worktrees/x`)."""
    cwd, extraction = objet(meta.get("environment")).get("working_directory"), meta.get("checkout_root")
    if not isinstance(cwd, str) or not cwd:
        return False
    try:
        top, dossier = worktree.resolve(), Path(cwd).resolve()
        if not dossier.is_relative_to(top):  # sous-dossier admis, pas `wt-2`
            return False
        if isinstance(extraction, str) and extraction:  # noté par Vibe : vaut encore si le worktree est supprimé
            racine = Path(extraction).resolve()
            if racine != top and racine.is_relative_to(top):
                return False
        while dossier != top:
            if (dossier / ".git").exists():
                return False
            dossier = dossier.parent
        return True
    except (OSError, ValueError):
        return False


def sessions(harnais: str, worktree: Path, sid: str, t0: float) -> list[dict]:
    if harnais == "claude":
        racine = racine_claude(worktree)
        attendu = racine / f"{sid}.jsonl"
    else:
        racine = racine_vibe()
        attendu = racine / sid
    liste = [{"id": sid, "chemin": str(attendu) if attendu.exists() else None}]
    candidats: dict[str, Path] = {}
    try:
        entrees = sorted(racine.iterdir())
    except OSError:
        return liste
    for e in entrees:
        try:
            recent = e.stat().st_mtime >= t0 - 1
        except OSError:
            continue
        if not recent:
            continue
        if harnais == "claude" and e.is_file() and e.suffix == ".jsonl":
            ident = e.stem
        elif e.is_dir() and (harnais != "claude" or any(e.glob("subagents/agent-*.jsonl"))):  # ni memory
            ident = e.name
        else:
            continue
        if ident != sid:
            candidats.setdefault(ident, e)
    retenues = set(candidats)
    if harnais != "claude":  # racine Vibe commune à tous les projets : worktree de l'appel ou descendance
        metas = {i: lire_objet_json(e / "meta.json") for i, e in candidats.items()}
        parents = {i: parents_vibe(candidats[i], m) for i, m in metas.items()}
        retenues = {sid} | {i for i, m in metas.items() if dans_worktree(m, worktree)}
        while filles := {i for i, p in parents.items() if i not in retenues and p & retenues}:
            retenues |= filles
    return liste + [{"id": i, "chemin": str(e)} for i, e in candidats.items() if i in retenues]


# ---------------------------------------------------------------- commande

def masquer(args: list[str]) -> list[str]:
    """Valeurs d'options key/token/secret masquées, home remplacé par ~."""
    home = str(Path.home())
    sortie, masquer_suivant = [], False
    for a in args:
        if masquer_suivant:
            sortie.append("***")
            masquer_suivant = False
            continue
        if a.startswith("--") and SECRET_RE.search(a.split("=", 1)[0]):
            if "=" in a:
                sortie.append(a.split("=", 1)[0] + "=***")
            else:
                sortie.append(a)
                masquer_suivant = True
            continue
        sortie.append(a.replace(home, "~") if home and home in a else a)
    return sortie


def commande_claude(a, sid: str) -> tuple[list[str], str | None, str | None]:
    outils = OUTILS_CLAUDE_LECTURE if a.role in ROLES_LECTURE else OUTILS_CLAUDE_ECRITURE
    args = ["-p", "--session-id", sid, "--permission-mode", "acceptEdits",
            "--allowedTools", ",".join(outils), "--disallowedTools", ",".join(INTERDITS_CLAUDE)]
    entete = {} if a.role == "orchestrateur" else entete_agent(a.role)
    if a.role != "orchestrateur":
        args += ["--agent", f"{PLUGIN_CLAUDE}:{a.role}"]
    if a.modele:
        args += ["--model", a.modele]
    if a.effort:
        args += ["--effort", a.effort]
    if a.max_price is not None:
        args += ["--max-budget-usd", str(a.max_price)]  # pas un plafond garanti
    return args, a.modele or entete.get("model"), a.effort or entete.get("effort")


def commande_vibe(a, sid: str, consigne: Path, instructions: Path) -> tuple[list[str], str | None, str | None]:
    args = ["-p", "--trust", "--auto-approve", "--max-price", str(a.max_price),
            "--time-limit", str(a.time_limit), "--prompt-file", str(consigne), "--session-id", sid]
    config = config_vibe()
    if a.role == "orchestrateur":
        alias = config.get("active_model")
        if a.modele:
            args += ["--model", a.modele]
    else:
        chemin = toml_role_vibe(a.role)
        if chemin is None:
            raise ErreurUsage(f"TOML du rôle {a.role} introuvable (VIBE_HOME/agents, vibe-agents du kit)")
        try:
            role = lire_toml(chemin.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:  # TOMLDecodeError et UnicodeDecodeError sont des ValueError
            raise ErreurUsage(f"TOML du rôle {a.role} illisible ({chemin}) : {e}") from e
        alias = role.get("active_model")
        if not a.modele and not (isinstance(alias, str) and alias):
            raise ErreurUsage(f"TOML du rôle {a.role} sans active_model ({chemin}) et --modele absent")
        consignes, outils = role.get("instructions") or "", role.get("enabled_tools") or []
        if not isinstance(consignes, str) or not (isinstance(outils, list) and all(isinstance(o, str) for o in outils)):
            raise ErreurUsage(f"TOML du rôle {a.role} invalide ({chemin}) : instructions ou enabled_tools mal typés")
        instructions.write_text(consignes, encoding="utf-8")
        args += ["--system-prompt-file", str(instructions)]
        for outil in outils:
            args += ["--enabled-tools", outil]
        args += ["--model", a.modele or alias]
    if a.effort:
        args += ["--thinking", a.effort]
    modele = a.modele or alias
    return args, modele, a.effort or effort_alias(config, alias)


def version_cli(exe: str) -> str | None:
    try:
        p = subprocess.run([exe, "--version"], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=DELAI_VERSION_S, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    lignes = [x.strip() for x in p.stdout.splitlines() if x.strip()]
    return lignes[0] if p.returncode == 0 and lignes else None


# ---------------------------------------------------------------- lancement

def tuer_arbre(proc: subprocess.Popen) -> None:
    """Tue le harnais et ses descendants (hors petit-enfant détaché : setsid, DETACHED_PROCESS)."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
    else:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except OSError:
            pass
        try:
            proc.wait(timeout=GRACE_S)
        except subprocess.TimeoutExpired:
            pass
        try:
            os.killpg(proc.pid, signal.SIGKILL)  # restes du groupe, même si le meneur est sorti
        except OSError:
            pass
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        pass


def lancer(cmd: list[str], cwd: Path, env: dict, stdin_chemin: Path | None, out: Path, err: Path,
           delai_s: float) -> tuple[int | None, bool]:
    kw: dict = {}
    if os.name == "nt":
        kw["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    with open(out, "wb") as fo, open(err, "wb") as fe:
        fi = open(stdin_chemin, "rb") if stdin_chemin else None
        try:
            proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=fi or subprocess.DEVNULL,
                                    stdout=fo, stderr=fe, **kw)
            try:
                return proc.wait(timeout=delai_s), False
            except subprocess.TimeoutExpired:
                tuer_arbre(proc)
                return None, True
        finally:
            if fi:
                fi.close()


def ecrire_appel(chemin: Path, donnees: dict) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    tmp = chemin.with_name(chemin.name + ".tmp")
    tmp.write_text(json.dumps(donnees, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, chemin)


def rapport_depuis_argv(argv: list[str]) -> Path | None:
    for i, x in enumerate(argv):
        if x == "--rapport" and i + 1 < len(argv):
            return Path(argv[i + 1])
        if x.startswith("--rapport="):
            return Path(x.split("=", 1)[1])
    return None


def manifeste_vide() -> dict:
    return {k: None for k in ("format", "harnais", "role", "story", "worktree", "base", "rapport", "modele",
                              "effort", "version_cli", "commande", "debut", "fin", "duree_s", "code_harnais",
                              "code", "incident")} | {"format": FORMAT, "incidents": [], "arbre_sale": False,
                                                      "sessions": []}


def conclure(m: dict, incidents: list[str], chemin_appel: Path | None) -> int:
    incidents = [i for i in PRIORITE if i in incidents]
    m["incidents"] = incidents
    m["incident"] = incidents[0] if incidents else None
    m["code"] = CODES[incidents[0]] if incidents else 0
    if m["code"] in (3, 64, 124):
        m["code_harnais"] = None
    if chemin_appel is not None:
        ecrire_appel(chemin_appel, m)
    print(f"code {m['code']}" + (f" ({m['incident']})" if m["incident"] else "")
          + (f" ; {chemin_appel}" if chemin_appel else ""))
    return m["code"]


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    m = manifeste_vide()
    m["debut"] = maintenant()
    m0 = time.monotonic()
    ap = parseur()
    try:
        a = ap.parse_args(argv)
    except ErreurUsage as e:
        rapport = rapport_depuis_argv(argv)
        print(f"{ap.prog}: erreur : {e}", file=sys.stderr)
        m["fin"] = maintenant()
        m["duree_s"] = round(time.monotonic() - m0, 3)
        return conclure(m, ["usage"], rapport.resolve().parent / "appel.json" if rapport else None)

    rapport = Path(a.rapport).resolve()
    worktree = Path(a.worktree).resolve()
    consigne = Path(a.consigne).resolve()
    chemin_appel = rapport.parent / "appel.json"
    m.update(harnais=a.harnais, role=a.role, story=a.story, worktree=str(worktree), rapport=str(rapport),
             modele=a.modele, effort=a.effort)

    def etat_rapport() -> tuple[int, int] | None:
        try:
            st = rapport.stat()
        except OSError:
            return None
        return st.st_mtime_ns, st.st_size

    def fin(incidents: list[str]) -> int:
        m["fin"] = maintenant()
        m["duree_s"] = round(time.monotonic() - m0, 3)
        return conclure(m, incidents, chemin_appel)

    erreurs = []
    rc_top, top_txt = git(["rev-parse", "--show-toplevel"], worktree) if worktree.is_dir() else (1, "")
    if rc_top != 0:
        erreurs.append(f"--worktree n'est pas un dépôt git : {worktree}")
    else:
        rc_base, sha = git(["rev-parse", "--verify", "--quiet", f"{a.base}^{{commit}}"], worktree)
        if rc_base != 0:
            erreurs.append(f"--base introuvable : {a.base}")
        else:
            m["base"] = sha.strip()
    if not STORY_RE.fullmatch(a.story) or a.story not in worktree.name:
        erreurs.append("--story hors [A-Za-z0-9._-]+ ou absente du nom du worktree")
    if a.time_limit <= 0:
        erreurs.append("--time-limit doit être positif")
    if not consigne.is_file():
        erreurs.append(f"--consigne introuvable : {consigne}")
    if a.harnais == "vibe" and a.max_price is None:
        erreurs.append("--max-price est obligatoire sous Vibe")
    if erreurs:
        for e in erreurs:
            print(f"erreur : {e}", file=sys.stderr)
        return fin(["usage"])

    if a.harnais in SANS_LANCEMENT:
        print(f"{a.harnais} : pas de lancement sans interaction connu (docs/multi-harnais.md)", file=sys.stderr)
        return fin(["harnais_absent"])
    exe = shutil.which(a.harnais)
    if exe is None:
        print(f"CLI {a.harnais} introuvable dans le PATH", file=sys.stderr)
        return fin(["harnais_absent"])

    rapport.parent.mkdir(parents=True, exist_ok=True)
    out = rapport.with_name(rapport.name + ".stdout.txt")
    err = rapport.with_name(rapport.name + ".stderr.txt")
    instructions = rapport.with_name(rapport.name + ".instructions.md")
    rapport_avant = etat_rapport()  # un rapport préexistant que le harnais n'a pas réécrit compte comme vide
    sid = str(uuid.uuid4())
    try:
        if a.harnais == "claude":
            args, modele, effort = commande_claude(a, sid)
        else:
            args, modele, effort = commande_vibe(a, sid, consigne, instructions)
    except ErreurUsage as e:
        print(f"erreur : {e}", file=sys.stderr)
        return fin(["usage"])
    m.update(modele=modele, effort=effort, commande=[a.harnais, *masquer(args)])
    m["version_cli"] = version_cli(exe)

    top = Path(top_txt.strip()).resolve()
    exclus = relatifs(top, [rapport, chemin_appel, out, err, instructions,
                            chemin_appel.with_name(chemin_appel.name + ".tmp")])
    _, head_avant = git(["rev-parse", "HEAD"], top)
    avant = statut(top, exclus, contenu=a.role in ROLES_LECTURE)
    m["arbre_sale"] = bool(avant)
    m["sessions"] = [{"id": sid, "chemin": None}]

    env = dict(os.environ, COST_KIT_STORY=a.story, COST_KIT_ROLE=a.role)
    delai_s = a.time_limit + (MARGE_VIBE_S if a.harnais == "vibe" else 0)
    t0 = time.time()
    try:
        rc, delai = lancer([exe, *args], worktree, env, consigne if a.harnais == "claude" else None, out, err, delai_s)
    except OSError as e:
        print(f"lancement de {a.harnais} impossible : {e}", file=sys.stderr)
        return fin(["harnais_absent"])
    if a.harnais == "vibe" and rc == 3 and time.time() - t0 >= a.time_limit:
        delai = True  # Vibe sort en 3 quand il atteint --time-limit
    m["code_harnais"] = rc

    incidents = []
    if delai:
        incidents.append("delai")
    elif rc != 0:
        incidents.append("rc_harnais")
    try:
        vide = not rapport.read_bytes().strip()
    except OSError:
        vide = True
    if rapport_avant is not None and etat_rapport() == rapport_avant:
        vide = True
    if vide and a.role in ROLES_LECTURE and not incidents:
        # Rôle en lecture seule : le rapport est sur la sortie standard, on la recopie (harnais sorti en 0, sans délai).
        try:
            contenu = out.read_bytes()
            if contenu.strip():
                rapport.write_bytes(contenu)
                vide = False
        except OSError:
            pass
    if vide:
        incidents.append("rapport_vide")
    _, head_apres = git(["rev-parse", "HEAD"], top)
    if a.role in ROLES_COMMIT:
        _, compte = git(["rev-list", "--count", f"HEAD..{m['base']}"], top)
        if head_apres.strip() == m["base"] or compte.strip() != "0":
            incidents.append("commits_absents")
    if a.role in ROLES_LECTURE and (head_apres != head_avant or statut(top, exclus) != avant):
        incidents.append("ecriture_inattendue")
    m["sessions"] = sessions(a.harnais, worktree, sid, t0)
    return fin(incidents)


if __name__ == "__main__":
    sys.exit(main())
