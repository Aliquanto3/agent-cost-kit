"""Avancement d'un run autonome BMAD : état par epic, vague et story, rythme, estimation de fin.

Sources, en lecture seule, dans le projet :
- ``_bmad-output/implementation-artifacts/sprint-status.yaml`` : statuts (``development_status``) ;
- ``_bmad-output/implementation-artifacts/run-autonome.md`` : périmètre, tables de vagues
  (``| Vague | Stories en parallèle | Après |``) et section « Journal » ;
- ``git log`` : heures de repli pour les lignes du journal sans heure.

Convention du journal : ``- AAAA-MM-JJ HH:MM · story · étape · résultat · commit``. Les lignes sans heure
sont datées, dans l'ordre : par la ligne de commit « suivi du run … (story X fusionnée) » (fusions), par l'heure
du commit cité dans la dernière colonne, puis par interpolation entre les lignes voisines datées.

Python 3.10+, aucune dépendance (le sous-ensemble YAML de ``sprint-status.yaml`` est lu à la main).

Usage : python avancement_run.py [projet] [--json] [--detail] [--stories] [--etat dossier] [--maintenant "AAAA-MM-JJ HH:MM"]
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import subprocess
import sys
import textwrap
from datetime import datetime, timedelta
from pathlib import Path

DOSSIER = Path("_bmad-output") / "implementation-artifacts"
# Identifiant de story « 17.5 » ou à suffixe lettre « 17.5b » ; ni « v0.3.0 » ni « 17.5bis » ne sont des identifiants.
# Run hors epics : « C1 », « O4a », « E1b » (hors « v14 », « #12 », « a1b2c3d »).
ID_NUM = re.compile(r"(?<![\w.])\d+\.\d+[a-z]?(?!\w|\.\d)")
# Palier : « P1.0 », « P1.9b » (préfixe lettres, numéro, point, numéro), prioritaire sur « P1 ».
ID = re.compile(ID_NUM.pattern + r"|(?<![\w.#/-])[A-Z]{1,3}\d+\.\d+[a-z]?(?!\w|\.\d)"
                r"|(?<![\w.#/-])[A-Z]{1,3}\d+[a-z]?(?!\w|\.\d)")
HORS_EPIC = -1  # epic des stories hors epics (l'Epic 0 existe)
FENETRE_SUIVI_H = 12.0  # lignes du journal « récentes » pour le contrôle de suivi incomplet
FENETRE_H = 3.0

# Barème : dernière étape journalisée -> étape en cours, pourcentage.
BAREME = [
    ("dev lancé", "dev en cours", 30),
    ("dev fini", "second-avis en cours", 60),
    ("second-avis fini", "review en cours", 75),
    ("review finie", "fusion en cours", 90),
    ("PR ouverte", "fusion en attente", 93),
    ("fusion faite", "CI de main", 95),
    ("CI rouge", "correctif CI", 85),
]
POURCENT = {"dev lancé": 30, "dev fini": 60, "second-avis fini": 75, "review finie": 90,
            "PR ouverte": 93, "fusion faite": 95, "CI rouge": 85}
ETAPE = {k: e for k, e, _ in BAREME}


# ----------------------------------------------------------------------------- lecture

def _git_worktrees(projet: Path) -> list[tuple[Path, str]]:
    """(dossier, branche) de chaque worktree de ``git worktree list --porcelain`` ; vide sans git, en erreur ou au-delà de 5 s (repli sur la racine, dans le budget de 30 s du panneau)."""
    try:
        r = subprocess.run(["git", "-C", str(projet), "worktree", "list", "--porcelain"],
                           capture_output=True, text=True, encoding="utf-8", timeout=5, check=False)
    except (OSError, subprocess.SubprocessError):
        return []
    if r.returncode != 0:
        return []
    sortie, chemin, branche = [], None, ""
    for ligne in r.stdout.splitlines() + [""]:
        if ligne.startswith("worktree "):
            chemin, branche = Path(ligne[9:]), ""
        elif ligne.startswith("branch refs/heads/"):
            branche = ligne[len("branch refs/heads/"):]
        elif not ligne.strip() and chemin is not None:
            sortie.append((chemin, branche))
            chemin = None
    return sortie


def _etat_complet(dossier: Path) -> bool:
    return (dossier / "run-autonome.md").is_file() and (dossier / "sprint-status.yaml").is_file()


def dossier_etat(projet: Path, force: Path | None = None) -> Path:
    """Dossier des fichiers d'état du run (source unique du script, du panneau et de ``/avancement-run``).

    ``force`` (option ``--etat``) : racine d'un projet ou d'un worktree, ou directement le dossier
    ``_bmad-output/implementation-artifacts``. Sinon : la racine du projet et chaque worktree sur une branche
    ``chore/etat-run…`` sont candidats s'ils ont ``run-autonome.md`` et ``sprint-status.yaml`` ; on retient le
    ``run-autonome.md`` le plus récemment modifié (à égalité, la racine). Sans git ou en erreur git : la racine."""
    if force is not None:
        force = force.resolve()
        return force if (force / "run-autonome.md").exists() else force / DOSSIER
    racine = projet / DOSSIER
    meilleur, t_max = racine, None
    if _etat_complet(racine):
        t_max = (racine / "run-autonome.md").stat().st_mtime
    for chemin, branche in _git_worktrees(projet):
        if not branche.startswith("chore/etat-run"):
            continue
        cand = chemin / DOSSIER
        if cand.resolve() == racine.resolve() or not _etat_complet(cand):
            continue
        t = (cand / "run-autonome.md").stat().st_mtime
        if t_max is None or t > t_max:
            meilleur, t_max = cand, t
    return meilleur


def lire_statuts(chemin: Path) -> dict[str, str]:
    """Sous-ensemble YAML : clés plates sous ``development_status:``."""
    statuts: dict[str, str] = {}
    dedans = False
    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        brut = ligne.split("#", 1)[0].rstrip()
        if not brut.strip():
            continue
        if not ligne.startswith((" ", "\t")):
            dedans = brut.strip() == "development_status:"
            continue
        if dedans and ":" in brut:
            cle, _, val = brut.strip().partition(":")
            statuts[cle.strip().strip("\"'")] = val.strip().strip("\"'")
    return statuts


def lire_maj(chemin: Path) -> datetime | None:
    """``last_updated`` de sprint-status.yaml, ``MM-DD-YYYY HH:MM`` ou ``YYYY-MM-DD HH:MM`` (None si absent ou illisible)."""
    texte = chemin.read_text(encoding="utf-8")
    m = re.search(r"^last_updated:\s*[\"']?(\d\d)-(\d\d)-(\d{4})[ T](\d\d:\d\d)", texte, re.MULTILINE)
    iso = re.search(r"^last_updated:\s*[\"']?(\d{4}-\d\d-\d\d)[ T](\d\d:\d\d)", texte, re.MULTILINE)
    try:
        if m:
            return datetime.strptime(f"{m[3]}-{m[1]}-{m[2]} {m[4]}", "%Y-%m-%d %H:%M")
        if iso:
            return datetime.strptime(f"{iso[1]} {iso[2]}", "%Y-%m-%d %H:%M")
    except ValueError:
        pass
    return None


def ids_statut(statuts: dict[str, str]) -> dict[str, str]:
    """Clés ``N-M-slug`` -> statut par identifiant ``N.M`` (``c1-slug`` -> ``C1`` hors epics)."""
    sortie = {}
    for cle, val in statuts.items():
        m = re.match(r"(\d+)-(\d+)([a-z]?)-", cle)
        if m:
            sortie[f"{m[1]}.{m[2]}{m[3]}"] = val
        elif m := re.match(r"([A-Za-z]{1,3})(\d+)-(\d+)([a-z]?)-", cle):
            sortie[f"{m[1].upper()}{m[2]}.{m[3]}{m[4]}"] = val
        elif m := re.match(r"([A-Za-z]{1,3})(\d+)([a-z]?)-", cle):
            sortie[f"{m[1].upper()}{m[2]}{m[3]}"] = val
    return sortie


def est_numerique(sid: str) -> bool:
    return bool(ID_NUM.fullmatch(sid))


def ids_perimetre(texte: str) -> list[str]:
    """Stories d'une cellule « Stories C1 à C9, O1, O4a (sauf C2) » (plages de même préfixe développées)."""
    exclus = {i for n in re.findall(r"\(([^)]*)\)", texte) for s in re.findall(r"\bsauf\b(.*)", n) for i in ID.findall(s)}
    texte = re.sub(r"\([^)]*\)", " ", texte)  # les autres notes entre parenthèses ne sont pas des stories
    mot = re.search(r"\bStories?\b", texte)
    if mot:
        texte = texte[mot.end():]
    ids = set(ID.findall(texte))
    for m in re.finditer(r"\b(\d+)\.(\d+)\s+à\s+\1\.(\d+)\b", texte):
        ids |= {f"{m[1]}.{n}" for n in range(int(m[2]), int(m[3]) + 1)}
    # plage pointée à préfixe : « P1.0 à P1.9 » (même préfixe et même palier)
    for m in re.finditer(r"(?<![\w.#/-])([A-Z]{1,3})(\d+)\.(\d+)\s+à\s+\1(\d+)\.(\d+)(?!\w|\.\d)", texte):
        if m[2] == m[4]:
            ids |= {f"{m[1]}{m[2]}.{n}" for n in range(int(m[3]), int(m[5]) + 1)}
        else:
            print(f"avertissement : plage « {m[0]} » non développée (paliers différents), extrémités seules",
                  file=sys.stderr)
    # plage alphanumérique : « C1 à C9 » ; avec suffixe, seule « O4a à O4c » (même numéro) est développée
    for m in re.finditer(r"(?<![\w.#/-])([A-Z]{1,3})(\d+)([a-z]?)\s+à\s+\1(\d+)([a-z]?)(?!\w)", texte):
        pre, n1, s1, n2, s2 = m[1], int(m[2]), m[3], int(m[4]), m[5]
        if not s1 and not s2:
            ids |= {f"{pre}{n}" for n in range(n1, n2 + 1)}
        elif n1 == n2 and s1 and s2 and s1 <= s2:
            ids |= {f"{pre}{n1}{chr(c)}" for c in range(ord(s1), ord(s2) + 1)}
        else:
            print(f"avertissement : plage « {m[0]} » non développée (suffixes), extrémités seules", file=sys.stderr)
    return sorted(ids - exclus, key=cle_id)


def rattacher(sid: str, connus: set[str]) -> str:
    """« E12.3 » inconnu, mais « E12 » story connue : sous-numéro d'une story à préfixe, ramené à la story."""
    m = re.fullmatch(r"([A-Z]{1,3}\d+)\.\d+[a-z]?", sid)
    return m[1] if m and sid not in connus and m[1] in connus else sid


def ids_deps(texte: str, connus: set[str]) -> set[str]:
    """Dépendances d'une cellule : numériques telles quelles, alphanumériques seulement si ce sont des stories du run."""
    return {j for i in ID.findall(texte) if est_numerique(j := rattacher(i, connus)) or j in connus}


def cellules(ligne: str) -> list[str]:
    return [c.strip() for c in ligne.strip().strip("|").split("|")]


def plage_epics(texte: str) -> set[int]:
    m = re.search(r"Epics?\s+(\d+)\s+à\s+(\d+)", texte)
    return set(range(int(m[1]), int(m[2]) + 1)) if m else set()


def lire_plan(texte: str) -> dict:
    """Vagues, dépendances, types, pivots, parallélisme et epics hors run."""
    lignes = texte.splitlines()
    plan = {"vagues": {}, "ordre": [], "sprint": {}, "deps": {}, "pivot": set(), "type": {},
            "parallelisme": 3, "hors_run": set(), "sprint_titres": {}, "sprints_story": {}, "titres": {},
            "perimetre": [], "multi_vagues": {}, "rejetees": []}
    m = re.search(r"Au plus\s+(\d+)\s+stories", texte)
    if m:
        plan["parallelisme"] = int(m[1])
    sprint = ""
    lignes_vagues: list[tuple[str, str, list[str], str]] = []  # (sprint, nom brut, stories, cellule « Après »)
    brief = False  # section `## Brief` (relanceur) : texte libre, un tableau de vagues y serait un doublon du plan
    for ligne in lignes:
        if ligne.startswith("#"):
            m = re.search(r"Sprint\s+(\d+)", ligne)
            if m or not ligne.startswith("###"):  # un sous-titre (« ### Vagues ») ne quitte pas le sprint en cours
                sprint = m[0] if m else ""
            mt = re.match(r"#+\s*(Sprint\s+\d+)\s*(?:[—–:-])\s*(\S.*)$", ligne)
            if mt:
                titre = re.sub(r"\s*\(epics?\s+\d+[^)]*\)\s*$", "", mt[2], flags=re.IGNORECASE).strip()
                plan["sprint_titres"].setdefault(mt[1], titre)  # deux titres pour un sprint : le premier compte
            if not ligne.startswith("###"):  # un sous-titre du Brief ne le referme pas
                brief = ligne.strip("# ").lower().startswith("brief")
            continue
        if brief or not ligne.startswith("|"):
            # liste de titres sous la table des vagues : « - C1 : titre », ou en gras « - **P1.0 ★** titre » ou « - **C1 :** titre »
            # (sans gras, le « : » reste exigé : « - W3 garde la règle » est de la prose)
            m = None if brief else re.match(r"-\s+(?:\*\*([A-Z]{1,3}\d+(?:\.\d+)?[a-z]?)\s*★?\s*:?\s*\*\*\s*:?"
                                            r"|([A-Z]{1,3}\d+(?:\.\d+)?[a-z]?)\s*★?\s*:)\s*(.+)", ligne)
            if m:
                plan["titres"].setdefault(m[1] or m[2], m[3].strip())  # le premier compte (prose en gras plus bas)
            continue
        c = cellules(ligne)
        if len(c) >= 2 and "Dans le run" in c[0] and re.search(r"\bStories?\b", c[1]):
            plan["perimetre"] = ids_perimetre(c[1])
        if len(c) >= 2 and "Hors run" in c[0]:
            plan["hors_run"] = plage_epics(c[1]) or set(ids_perimetre(c[1])) or plan["hors_run"]  # « C5 à C7 » aussi
        if len(c) >= 3 and re.fullmatch(r"[VW]\d+[a-z]?", c[0]):
            ids = []
            for part in c[1].split("·"):
                m = ID.search(part)
                if not m:
                    brut = part.strip()
                    # un morceau fait seulement de « ★ », d'une note entre parenthèses ou de ponctuation n'est pas un id
                    if (re.sub(r"\([^)]*\)|[★\W_]", "", brut) and brut not in plan["rejetees"]):
                        plan["rejetees"].append(brut)
                    continue
                sid = m[0]
                ids.append((sid, part))
            lignes_vagues.append((sprint, c[0], ids, c[2]))
    # Noms de vague : bruts s'ils sont uniques dans le fichier ; sinon qualifiés par le sprint (« Sprint 2 · V0 »),
    # avec un suffixe d'occurrence « (2) » si le sprint ne suffit pas à distinguer deux vagues.
    noms_bruts = [n for _, n, _, _ in lignes_vagues]
    qualifier = len(set(noms_bruts)) < len(noms_bruts)
    vus_noms: dict[str, int] = {}
    vagues_de: dict[str, list[str]] = {}
    bruts: dict[str, str] = {}
    for sprint_v, nom, ids, cellule in lignes_vagues:
        vague = f"{sprint_v} · {nom}" if qualifier and sprint_v else nom
        vus_noms[vague] = vus_noms.get(vague, 0) + 1
        if vus_noms[vague] > 1:
            vague = f"{vague} ({vus_noms[vague]})"
        propres = []
        for sid, part in ids:
            plan["sprints_story"].setdefault(sid, {})[sprint_v] = True  # dict ordonné : sérialisable en JSON
            if vague not in vagues_de.setdefault(sid, []):
                vagues_de[sid].append(vague)
            elif sid in propres:  # répétée dans la même vague
                continue
            if len(vagues_de[sid]) > 1:  # déjà comptée dans une vague précédente : on garde la première
                continue
            propres.append(sid)
            if "★" in part:
                plan["pivot"].add(sid)
            t = re.search(r"\((mixte|humaine)\)", part)
            plan["type"][sid] = t[1] if t else "dev"
            plan["sprint"][sid] = sprint_v
        plan["vagues"][vague] = propres
        plan["ordre"].append(vague)
        bruts[vague] = cellule
    plan["multi_vagues"] = {sid: vs for sid, vs in vagues_de.items() if len(vs) > 1}
    tous = [s for v in plan["ordre"] for s in plan["vagues"][v]]
    reste = [s for s in plan["perimetre"] if s not in tous]
    if reste:  # stories du périmètre absentes des vagues : une vague « — » sans dépendance
        plan["vagues"]["—"], bruts["—"] = reste, ""
        plan["ordre"].append("—")
        for sid in reste:
            plan["type"][sid], plan["sprint"][sid] = "dev", ""
        tous += reste
    connus = set(tous)
    for vague in plan["ordre"]:
        cellule, ids = bruts[vague], plan["vagues"][vague]
        epics = plage_epics(cellule)
        if epics:
            for sid in ids:
                plan["deps"][sid] = {s for s in tous if est_numerique(s) and int(s.split(".")[0]) in epics and s != sid}
        elif "←" in cellule:
            for seg in cellule.split(";"):
                if "←" in seg:
                    gauche, _, droite = seg.partition("←")
                    cible = ID.search(gauche)
                    if cible:
                        plan["deps"][cible[0]] = ids_deps(droite, connus)
        else:
            for sid in ids:  # « fusionnées avant 3.6 » : ce qui suit « avant » n'est pas une dépendance
                plan["deps"][sid] = ids_deps(re.split(r"\bavant\b", cellule)[0], connus)
    for sid in tous:
        plan["deps"].setdefault(sid, set())
    return plan


def lire_journal(texte: str) -> list[dict]:
    dedans = False
    evts = []
    for num_ligne, ligne in enumerate(texte.splitlines(), 1):
        if ligne.startswith("#"):
            dedans = ligne.strip("# ").lower().startswith("journal")
            continue
        if not dedans or not ligne.startswith("- "):
            continue
        p = ligne[2:].split(" · ")
        if len(p) < 4:
            continue
        m = re.match(r"(\d{4}-\d\d-\d\d)(?:[ T](\d\d:\d\d))?", p[0].strip())
        if not m:
            continue
        commit = p[-1].strip("` ") if len(p) >= 5 else ""
        resultat = " · ".join(p[3:-1] if len(p) >= 5 else p[3:]).strip()
        etape = normaliser_etape(p[2])
        if etape == "fusion" and not vraie_fusion(p[2], resultat):
            etape = "mise à jour"  # « fusion master », « fusion 6.3 et master », « refusée » : branche mise à jour
        pr = re.search(r"\bPR\s+(#\d+\s+)?ouverte", resultat, re.IGNORECASE)
        num = re.search(r"#(\d+)", resultat)
        evts.append({
            "date": m[1], "heure": m[2], "stories": ID.findall(p[1]),
            "etape": etape, "brut": p[2].strip(), "resultat": resultat,
            "commit": commit if re.fullmatch(r"[0-9a-f]{7,40}", commit) else "",
            "t": None, "source": "", "ligne": num_ligne,
            # PR ouverte : étape `PR`, ou « PR #n ouverte » dans le résultat d'une autre étape (contrôles, CI)
            "pr_ouverte": etape == "pr" or (etape not in ("fusion", "mise à jour") and bool(pr)),
            "num_pr": num[1] if num and etape in ("pr", "fusion") else (pr[1].strip("# ") if pr and pr[1] else ""),
        })
    return evts


def vraie_fusion(brut: str, resultat: str) -> bool:
    """Fusion de la PR de la story : étape ``fusion`` seule (hors « refusée ») ou « PR #n fusionnée »."""
    if re.search(r"\bPR\s+#\d+\s+fusionnée", resultat, re.IGNORECASE):
        return True
    return brut.strip().lower() == "fusion" and not resultat.lower().startswith("refus")


def normaliser_etape(brut: str) -> str:
    e = brut.strip().lower()
    if re.match(r"pr(?![a-zà-ÿ])", e):
        return "pr"
    if e.startswith(("ménage", "menage")):
        return "ménage"  # étape de clôture, colonne story « run » : aucune story
    if e.startswith(("clôture", "cloture")):
        return "clôture"  # story terminée sans PR (poussée sur main, close sans fusion) : vaut une fusion
    for cle in ("second-avis", "review", "fusion", "ci", "blocked", "attente humaine", "report",
                "décision", "dev"):
        if e.startswith(cle):
            return cle
    return e


def heures_commit_lignes(projet: Path, fichier: Path) -> dict[int, datetime]:
    """Ligne -> heure du commit qui l'a écrite (un seul ``git blame``) ; lignes non commitées absentes."""
    try:
        r = subprocess.run(["git", "-C", str(projet), "blame", "--line-porcelain", "--", str(fichier)],
                           capture_output=True, text=True, encoding="utf-8", timeout=60, check=False)
    except (OSError, subprocess.SubprocessError):
        return {}
    sortie, ligne, sha = {}, 0, ""
    for brut in r.stdout.splitlines() if r.returncode == 0 else []:
        m = re.match(r"([0-9a-f]{40}) \d+ (\d+)", brut)
        if m:
            sha, ligne = m[1], int(m[2])
        elif brut.startswith("committer-time ") and sha.strip("0"):
            sortie[ligne] = datetime.fromtimestamp(int(brut.split()[1]))
    return sortie


def lignes_apres_commit(projet: Path, fichier: Path, evts: list[dict]) -> dict[int, datetime]:
    """Lignes du journal dont l'heure explicite dépasse celle du commit qui les a ajoutées (heure estimée)."""
    heures = heures_commit_lignes(projet, fichier) if any(e["heure"] for e in evts) else {}
    sortie = {}
    for e in evts:
        c = heures.get(e["ligne"])
        if e["heure"] and c and e["t"] and e["t"] > c + timedelta(minutes=1):
            sortie[e["ligne"]] = c
    return sortie


def commits_git(projet: Path) -> list[tuple[str, datetime, str]]:
    try:
        r = subprocess.run(
            ["git", "-C", str(projet), "log", "--all", "--date=format-local:%Y-%m-%d %H:%M",
             "--format=%H|%ad|%s"], capture_output=True, text=True, encoding="utf-8", timeout=60, check=False)
    except (OSError, subprocess.SubprocessError):
        return []
    sortie = []
    for ligne in r.stdout.splitlines():
        h, _, reste = ligne.partition("|")
        d, _, sujet = reste.partition("|")
        try:
            sortie.append((h, datetime.strptime(d, "%Y-%m-%d %H:%M"), sujet))
        except ValueError:
            continue
    return sortie


# ----------------------------------------------------------------------------- horodatage

def dater(evts: list[dict], commits: list[tuple[str, datetime, str]], repli: datetime | None,
          connus: set[str] | None = None) -> None:
    """Renseigne ``t`` et ``source`` : journal > suivi du run > commit cité > interpolation > mtime."""
    suivi: dict[str, datetime] = {}
    for _, d, sujet in commits:
        if "suivi du run" in sujet and "fusionn" in sujet:
            for sid in (rattacher(i, connus or set()) for i in ID.findall(sujet)):
                suivi[sid] = min(d, suivi.get(sid, d))  # le plus ancien (le suivi initial)
    par_hash = {h: d for h, d, _ in commits}
    for e in evts:
        if e["heure"]:
            e["t"], e["source"] = datetime.strptime(f"{e['date']} {e['heure']}", "%Y-%m-%d %H:%M"), "journal"
            continue
        if e["etape"] == "fusion" and e["stories"] and all(s in suivi for s in e["stories"]):
            e["t"], e["source"] = max(suivi[s] for s in e["stories"]), "suivi"
            continue
        if e["commit"]:
            for h, d in par_hash.items():
                if h.startswith(e["commit"]):
                    e["t"], e["source"] = d, "commit"
                    break
    # Un repli n'est retenu que s'il garde l'ordre du journal, borné par la prochaine heure explicite.
    suffixe = [None] * (len(evts) + 1)
    for i in range(len(evts) - 1, -1, -1):
        suffixe[i] = evts[i]["t"] if evts[i]["source"] == "journal" else suffixe[i + 1]
    maxi = None
    for i, e in enumerate(evts):
        if e["t"] is not None:
            if e["source"] != "journal" and ((maxi and e["t"] < maxi) or (suffixe[i] and e["t"] > suffixe[i])):
                e["t"], e["source"] = None, ""
            else:
                maxi = max(maxi, e["t"]) if maxi else e["t"]
    ancres = [i for i, e in enumerate(evts) if e["t"] is not None]
    if not ancres and evts and repli:
        evts[-1]["t"], evts[-1]["source"] = repli, "mtime"
        ancres = [len(evts) - 1]
    for i, e in enumerate(evts):
        if e["t"] is not None or not ancres:
            continue
        avant = [a for a in ancres if a < i]
        apres = [a for a in ancres if a > i]
        if avant and apres:
            a, b = evts[avant[-1]]["t"], evts[apres[0]]["t"]
            e["t"] = a + (b - a) * (i - avant[-1]) / (apres[0] - avant[-1])
        else:
            e["t"] = evts[(avant or apres)[-1 if avant else 0]]["t"]
        e["source"] = "interpolé"


# ----------------------------------------------------------------------------- analyse

def etape_story(evts: list[dict]) -> tuple[str, str, int] | None:
    """Dernière étape connue d'une story (jalon, étape en cours, %), None si rien ou non lancée."""
    jalon, avant_rouge = None, None
    for e in evts:
        et, r = e["etape"], e["resultat"].lower()
        lance = r.startswith("lanc")  # « second-avis · lancé », « review · lancée » : étape en cours, pas finie
        if et == "dev":
            jalon = "dev lancé" if "lanc" in r else ("dev fini" if "fini" in r else jalon)
        elif et == "second-avis":
            jalon = "dev fini" if lance else "second-avis fini"
        elif et == "review":
            jalon = "second-avis fini" if lance else "review finie"
        elif et in TERMINE:
            jalon = "fusion faite"
        elif et == "ci" and "rouge" in r:
            avant_rouge = jalon if jalon != "CI rouge" else avant_rouge
            jalon = "CI rouge"
        elif et == "ci":  # CI verte : CI de main après la fusion, sinon CI de la branche (le jalon d'avant)
            jalon = jalon if jalon == "fusion faite" else (avant_rouge if jalon == "CI rouge" else jalon)
        elif et == "report" and "non lancé" in r:
            jalon = None
        if e.get("pr_ouverte", et == "pr") and jalon != "fusion faite":
            jalon = "PR ouverte"
    return (jalon, ETAPE[jalon], POURCENT[jalon]) if jalon else None


# Sortie explicite du run : « reportée après le run », « report au prochain run », « hors run », « retirée du run ».
# « reportée en V3 », « report : attend 1.4 » ou « vérifier l'écran après le run » ne sortent pas la story du run.
RE_HORS_RUN = re.compile(
    r"\breport\w*\s+(?:(?:à|au|en)\s+)?(?:apr[èe]s\s+(?:la\s+fin\s+(?:du\s+)?|le\s+)?run|prochain\s+run"
    r"|hors\s+(?:du\s+)?run)\b"
    r"|\bhors[- ](?:du\s+)?run\b|\b(?:sortie?s?|retir[ée]e?s?)\s+du\s+run\b", re.IGNORECASE)
RE_NEGATION = re.compile(r"\b(?:non|pas|jamais|ni)\s+(?:\w+\s+)?$", re.IGNORECASE)
RE_ANAEL = re.compile(r"\b(pr[ée]venir|demander|avertir|attend|pour)\b[^|;]{0,40}\bAna[ëe]l\b"
                      r"|\bAna[ëe]l\b[^|;]{0,20}\b(doit|décide|valide)\b", re.IGNORECASE)


def sort_du_run(texte: str) -> bool:
    """Le texte d'un `report` ou d'une `décision` dit explicitement que la story sort du run (sans négation)."""
    return any(not RE_NEGATION.search(texte[max(0, m.start() - 20):m.start()]) for m in RE_HORS_RUN.finditer(texte))


def suite_pour_anael(texte: str) -> str:
    """Le morceau du texte qui demande quelque chose à Anaël (« prévenir Anaël quand … »), tronqué, sinon ''."""
    for morceau in re.split(r"[;|]", texte):
        if RE_ANAEL.search(morceau):
            return court(morceau.strip(" .,"), 90)
    return ""


TERMINE = ("fusion", "clôture")  # étapes qui terminent une story


def hors_run(s: dict) -> bool:
    """Story sortie de l'estimation : reportée hors du run, ou en attente (en chaîne) d'une story reportée."""
    return "reportée" in s["drapeaux"] or "bloquée par une reportée" in s["drapeaux"]


def analyser(projet: Path, maintenant: datetime, dossier: Path | None = None) -> dict:
    dossier = dossier or projet / DOSSIER
    fichier_plan, fichier_statut = dossier / "run-autonome.md", dossier / "sprint-status.yaml"
    texte = fichier_plan.read_text(encoding="utf-8")
    plan = lire_plan(texte)
    statuts_bruts = lire_statuts(fichier_statut)
    vagues_ids = {x for v in plan["vagues"].values() for x in v}
    # « c1-2-slug » lu C1.2 ; si le plan ne connaît que C1, c'est C1 (slug commençant par un chiffre)
    statuts = {rattacher(k, vagues_ids): v for k, v in ids_statut(statuts_bruts).items()}
    maj = lire_maj(fichier_statut)
    evts = lire_journal(texte)
    connus = {x for v in plan["vagues"].values() for x in v} | set(statuts)
    for e in evts:
        e["stories"] = [rattacher(x, connus) for x in e["stories"]]
    repli = datetime.fromtimestamp(fichier_plan.stat().st_mtime)
    dater(evts, commits_git(projet), repli, connus)

    par_story = par_story_evts(evts)
    futures_commit = lignes_apres_commit(dossier, fichier_plan, evts)  # git du dépôt ou worktree qui contient le fichier

    stories = {}
    for vague in plan["ordre"]:
        for sid in plan["vagues"][vague]:
            st = statuts.get(sid, "backlog")
            hist = par_story.get(sid, [])
            info = etape_story(hist)
            dernier = hist[-1] if hist else None
            # la dernière étape fait foi : une `fusion` (ou `clôture`) suivie d'un `dev · lancé` est une reprise
            i_fin = max((i for i, e in enumerate(hist) if e["etape"] in TERMINE), default=None)
            rouverte = i_fin is not None and any(e["etape"] == "dev" and "lanc" in e["resultat"].lower()
                                                 for e in hist[i_fin + 1:])
            fusionnee = i_fin is not None and not rouverte
            if sid not in statuts:  # absente de sprint-status (hors epics surtout) : suivie depuis le journal seul
                if fusionnee:
                    st = "done"
                elif info:  # `blocked` ou `attente humaine` seuls : reste « à faire », comme en epics
                    st = "in-progress"
            etat = "fait" if st == "done" else ("en cours" if st in ("in-progress", "review") else "à faire")
            attend_fusion = sans_fusion = False
            if etat == "fait" and rouverte:
                etat = "en cours"
            elif etat == "fait" and hist and not fusionnee:
                en_vol = (dernier["etape"] == "blocked" or (info and info[0] in ("PR ouverte", "CI rouge"))
                          or (dernier["etape"] in ("dev", "second-avis", "review") and "lanc" in dernier["resultat"].lower()))
                if en_vol:  # bloquée, PR ouverte, CI rouge ou étape lancée en dernier : pas terminée
                    etat, attend_fusion = "en cours", True
                else:
                    sans_fusion = True  # repli : `done` sans `fusion` ni `clôture` au journal, compte terminée
            retard = False
            if maj and dernier and dernier["t"] and dernier["t"] > maj and info:
                # le journal, plus récent que sprint-status, prime quand il contredit le statut
                if info[0] == "fusion faite" and etat != "fait":
                    etat, retard, attend_fusion = "fait", True, False
                elif info[0] != "fusion faite" and st in ("backlog", "ready-for-dev"):
                    # (un `done` sans fusion n'est pas un retard : finalize.sh le pose avant la PR)
                    etat, retard = "en cours", True
            pct = 100 if etat == "fait" else 0
            etape = ""
            if etat == "en cours":
                if attend_fusion and not info:
                    info = ("review finie", "revue faite", 90)
                elif attend_fusion and info[0] == "review finie":
                    info = (info[0], "revue faite", info[2])
                _, etape, pct = info or ("", "dev en cours" if st == "in-progress" else "review en cours",
                                         30 if st == "in-progress" else 75)
            lance = next((e["t"] for e in reversed(hist) if e["etape"] == "dev" and "lanc" in e["resultat"].lower()), None)
            fini = next((e["t"] for e in reversed(hist) if e["etape"] in TERMINE), None)
            if fini is None and etat == "fait":
                fini = next((e["t"] for e in reversed(hist) if e["etape"] == "ci"), None)
            drapeaux = []
            if dernier and dernier["etape"] == "blocked" and etat != "fait":
                drapeaux.append("bloquée")
            if etat != "fait" and any(e["etape"] == "attente humaine" for e in hist[-1:]):
                drapeaux.append("attente humaine")
            if etat != "fait" and dernier and (dernier["etape"] in ("décision", "report")):
                if etat == "à faire":
                    drapeaux.append("retenue")  # une décision sur une story pas lancée la retient (5.7 reportée)
                if sort_du_run(dernier["resultat"]):
                    drapeaux.append("reportée")  # reportée hors du run (même après un dev lancé) : ni reste, ni débit, ni fin
            if etat != "fait" and info and info[0] == "PR ouverte":
                drapeaux.append("PR ouverte")
            if etat != "fait" and attend_fusion:
                drapeaux.append("fusion attendue")
            if retard:
                drapeaux.append("journal en avance")
            if etat == "fait" and any(re.search(r"en attente d'Anaël|attente humaine", e["resultat"]) for e in hist):
                drapeaux.append("vérification humaine due")
            if etat != "fait" and (rouverte or any(re.search(r"\brepris(e|es)?\b", e["resultat"]) for e in hist
                                                   if e["etape"] not in ("décision", "report"))):  # décision : pas une reprise
                drapeaux.append("reprise")
            if sans_fusion:
                drapeaux.append("sans fusion journalisée")
            if etat != "fait" and any(e["etape"] in ("report", "décision") and re.search(r"\bcoupée?\b", e["resultat"])
                                      for e in hist):
                drapeaux.append("coupée")
            if info and info[0] == "CI rouge" and etat != "fait":
                drapeaux.append("CI rouge")
            raison, suite = "", ""
            if "retenue" in drapeaux or "reportée" in drapeaux:
                raison = (("report" if dernier["etape"] == "report" else "décision") + " du journal"
                          + (" (reportée après le run)" if "reportée" in drapeaux else ""))
            if "reportée" in drapeaux:
                suite = suite_pour_anael(dernier["resultat"])
            stories[sid] = {"vague": vague, "epic": int(sid.split(".")[0]) if est_numerique(sid) else HORS_EPIC, "statut": st, "etat": etat,
                            "pct": pct, "etape": etape, "type": plan["type"].get(sid, "dev"),
                            "pivot": sid in plan["pivot"], "deps": sorted(plan["deps"][sid], key=cle_id), "raison": raison,
                            "suite": suite, "prise": bool(dernier) and dernier["etape"] == "décision",
                            "lance": lance, "fini": fini if etat == "fait" else None, "drapeaux": drapeaux}
    # une story pas lancée qui dépend (en chaîne) d'une story reportée ne finira pas dans le run
    change = True
    while change:
        change = False
        for s in stories.values():
            if s["etat"] != "à faire" or hors_run(s):
                continue
            cause = next((d for d in s["deps"] if d in stories and hors_run(stories[d])), None)
            if cause:
                origine = stories[cause].get("origine", cause)
                s["drapeaux"].append("bloquée par une reportée")
                s["origine"], s["raison"] = origine, f"bloquée par {origine} reportée"
                change = True
    for sid, s in stories.items():
        manque = [d for d in s["deps"] if stories.get(d, {}).get("etat") != "fait"]
        s["eligible"] = (s["etat"] == "à faire" and not manque and s["type"] != "humaine"
                         and "retenue" not in s["drapeaux"]
                         and "attente humaine" not in s["drapeaux"])
        s["attend"] = manque
    decisions = [e["resultat"] for e in evts if "pour anaël" in e["brut"].lower()]
    ouvertes = decisions_ouvertes(evts, stories, connus)
    rythme = rythme_observe(stories, maintenant, evts)
    estimation = estimer(stories, plan["parallelisme"], rythme, maintenant)
    sources = {}
    for e in evts:
        sources[e["source"] or "inconnue"] = sources.get(e["source"] or "inconnue", 0) + 1
    noms = lire_titres(projet, statuts_bruts, plan, dossier)
    for sid in stories:
        if not est_numerique(sid):
            noms["stories"].setdefault(sid, plan["titres"].get(sid, sid))
    manquants = hors_suivi(evts, plan, statuts, maintenant)
    meteo_ = meteo(stories, estimation, manquants, plan["rejetees"])
    menage = next((e for e in reversed(evts) if e["etape"] == "ménage"), None)
    ailleurs = None
    if dossier.resolve() != (projet / DOSSIER).resolve():
        base = dossier.parent.parent if dossier.parts[-2:] == DOSSIER.parts else dossier
        ailleurs = base.name
    return {"projet": projet.name, "maintenant": maintenant, "plan": plan, "stories": stories,
            "dossier_etat": dossier.resolve().as_posix(), "etat_modifie": repli, "etat_ailleurs": ailleurs,
            "etat_affiche": affiche_chemin(dossier, projet) if ailleurs else None,
            "menage": {"t": menage["t"], "resultat": menage["resultat"]} if menage else None,
            "noms": noms, "meteo": meteo_, "hors_suivi": manquants,
            "ecarts": [k for k, s in stories.items() if "journal en avance" in s["drapeaux"]],
            "maj_lisible": maj is not None,
            "futures": [{"t": e["t"], "stories": e["stories"], "etape": e["brut"],
                         "commit_t": futures_commit.get(e["ligne"])} for e in evts
                        if e["source"] == "journal" and e["t"] and (e["t"] > maintenant or e["ligne"] in futures_commit)],
            "rythme": rythme, "estimation": estimation, "decisions": decisions,
            "decisions_ouvertes": ouvertes, "sources_heures": sources,
            "hors_run": sorted(plan["hors_run"], key=str) if any(isinstance(x, str) for x in plan["hors_run"])
            else sorted(plan["hors_run"])}


def decisions_ouvertes(evts: list[dict], stories: dict, connus: set[str]) -> list[dict]:
    """Questions « pour Anaël » du journal encore sans réponse (mod ``suivi-run``).

    Une question porte sur la story de sa colonne, sinon sur le premier identifiant cité dans son texte, sinon
    sur le run (``run``). Elle est close quand sa story est terminée, ou quand une étape ``décision`` plus loin
    au journal (sans « pour Anaël ») cite sa story ; une question sur le run, par toute ``décision`` plus loin."""
    reponses = [(i, set(e["stories"]) | {rattacher(x, connus) for x in ID.findall(e["resultat"])} | {"run"})
                for i, e in enumerate(evts) if e["etape"] == "décision" and "pour anaël" not in e["brut"].lower()]
    sortie = []
    for i, e in enumerate(evts):
        if "pour anaël" not in e["brut"].lower():
            continue
        m = ID.search(e["resultat"])
        sid = e["stories"][0] if e["stories"] else (rattacher(m[0], connus) if m else "run")
        if stories.get(sid, {}).get("etat") == "fait" or any(j > i and sid in ids for j, ids in reponses):
            continue
        sortie.append({"id": sid, "texte": e["resultat"]})
    return sortie


def hors_suivi(evts: list[dict], plan: dict, statuts: dict[str, str], maintenant: datetime) -> list[str]:
    """Identifiants cités par des lignes récentes du journal, absents du périmètre et de sprint-status.

    « Récentes » : postérieures à la dernière ligne sur une story du plan, ou dans les ``FENETRE_SUIVI_H`` dernières
    heures. Les epics déclarés « Hors run » sont ignorés."""
    connus = {s for v in plan["vagues"].values() for s in v}
    dans = [e["t"] for e in evts if e["t"] and any(s in connus for s in e["stories"])]
    seuil = min(max(dans), maintenant - timedelta(hours=FENETRE_SUIVI_H)) if dans else maintenant - timedelta(hours=FENETRE_SUIVI_H)
    trouves = {s for e in evts if e["t"] and e["t"] >= seuil for s in e["stories"]
               if s not in connus and s not in statuts and s not in plan["hors_run"]
               and not (est_numerique(s) and int(s.split(".")[0]) in plan["hors_run"])}
    return sorted(trouves, key=cle_id)


def cle_id(sid: str) -> tuple[int, int, str, str, int, str]:
    if est_numerique(sid):
        a, b = sid.split(".")
        n, lettre = re.fullmatch(r"(\d+)([a-z]?)", b).groups()
        return int(a), int(n), lettre, "", 0, ""
    m = re.fullmatch(r"([A-Z]+)(\d+)(?:\.(\d+))?([a-z]?)", sid)
    return (10**6, 0, "", m[1], int(m[2]) * 10**4 + int(m[3] or 0), m[4]) if m else (10**6, 0, "", sid, 0, "")


def rythme_observe(stories: dict, maintenant: datetime, evts: list[dict]) -> dict:
    fusions = sorted(s["fini"] for s in stories.values() if s["fini"])
    durees = [(s["fini"] - s["lance"]).total_seconds() / 60 for s in stories.values()
              if s["fini"] and s["lance"] and s["fini"] >= s["lance"]]
    debut = min((e["t"] for e in evts if e["etape"] == "dev" and e["t"]), default=None)
    fenetre = FENETRE_H
    if debut:
        fenetre = max(0.25, min(FENETRE_H, (maintenant - debut).total_seconds() / 3600))
    recent = [t for t in fusions if t >= maintenant - timedelta(hours=fenetre)]
    p75 = None
    if durees:
        p75 = statistics.quantiles(durees, n=4)[2] if len(durees) >= 4 else max(durees)
    pr_fus = []
    for hist in par_story_evts(evts).values():
        fus = next((e for e in hist if e["etape"] == "fusion" and e["t"]), None)  # vraie fusion (lire_journal)
        if not fus:
            continue
        pr = [e for e in hist if e.get("pr_ouverte") and e["t"] and e["t"] <= fus["t"]]
        meme = [e for e in pr if fus.get("num_pr") and e.get("num_pr") == fus["num_pr"]]
        if pr:  # ouverture de la PR fusionnée (même numéro), sinon la première ouverture
            pr_fus.append((fus["t"] - (meme or pr)[0]["t"]).total_seconds() / 60)
    return {"pr_fusion_mediane_min": statistics.median(pr_fus) if pr_fus else None,
            "pr_fusion_echantillon": len(pr_fus), "fusionnees": len(fusions), "fenetre_h": round(fenetre, 2), "dans_fenetre": len(recent),
            "par_heure": len(recent) / fenetre, "echantillon": len(durees),
            "mediane_min": statistics.median(durees) if durees else None, "p75_min": p75}


def par_story_evts(evts: list[dict]) -> dict[str, list[dict]]:
    sortie: dict[str, list[dict]] = {}
    for e in evts:
        for s in e["stories"]:
            sortie.setdefault(s, []).append(e)
    return sortie


def chemin_critique(stories: dict) -> tuple[float, list[str]]:
    """Plus long chemin (en stories restantes) dans le graphe des dépendances non terminées."""
    poids = {s: (0 if v["etat"] == "fait" or v["type"] == "humaine" or hors_run(v) else 1 - v["pct"] / 100)
             for s, v in stories.items()}
    memo: dict[str, tuple[float, list[str]]] = {}

    def f(s: str, pile: frozenset = frozenset()) -> tuple[float, list[str]]:
        if s in memo:
            return memo[s]
        meilleur = (0.0, [])
        for d in stories[s]["deps"]:
            if d in stories and d not in pile and stories[d]["etat"] != "fait":
                c = f(d, pile | {s})
                if c[0] > meilleur[0] or (c[0] == meilleur[0] and len(c[1]) > len(meilleur[1])):
                    meilleur = c
        memo[s] = (meilleur[0] + poids[s], meilleur[1] + ([s] if poids[s] else []))
        return memo[s]

    tous = [f(s) for s, v in stories.items() if v["etat"] != "fait"]
    return max(tous, default=(0.0, []), key=lambda c: c[0])


def estimer(stories: dict, parallelisme: int, rythme: dict, maintenant: datetime) -> dict:
    reste = [s for s in stories.values() if s["etat"] != "fait" and s["type"] != "humaine" and "coupée" not in s["drapeaux"]
            and not hors_run(s)]
    effort = sum(1 - s["pct"] / 100 for s in reste)
    longueur, chemin = chemin_critique(stories)
    med, p75 = rythme["mediane_min"], rythme["p75_min"]
    if not reste:
        return {"reste": 0, "effort": 0.0, "fin": {"optimiste": maintenant, "centrale": maintenant, "pessimiste": maintenant}}
    if not med:
        return {"reste": len(reste), "effort": effort, "fin": None, "chemin": chemin, "longueur": longueur}
    p75 = max(p75 or med, med)
    # (a) débit : plafonné par le parallélisme du plan ; pessimiste = débit observé s'il est plus bas.
    r_max, r_max_p = parallelisme / med, parallelisme / p75
    r_obs = rythme["par_heure"] / 60
    a_opt = effort / r_max
    a_pess = effort / (min(r_obs, r_max_p) if r_obs > 0 else r_max_p / 2)
    # (b) chemin critique x durée par story.
    b_opt, b_pess = longueur * med, longueur * p75
    opt, pess = max(a_opt, b_opt), max(a_pess, b_pess)
    bornant = "chemin critique" if b_opt >= a_opt else "débit"
    attente = sum(1 for s in stories.values() if "PR ouverte" in s["drapeaux"])
    serie = attente * rythme["pr_fusion_mediane_min"] if attente and rythme.get("pr_fusion_mediane_min") else 0
    if serie > opt:  # les fusions se font en série : les PR ouvertes bornent la fin
        bornant = "fusions en série"
    opt, pess = max(opt, serie), max(pess, serie)
    horloge = lambda m: maintenant + timedelta(minutes=m)
    return {"reste": len(reste), "effort": effort, "chemin": chemin, "longueur": longueur,
            "debit": {"optimiste_min": a_opt, "pessimiste_min": a_pess},
            "critique": {"optimiste_min": b_opt, "pessimiste_min": b_pess},
            "fin": {"optimiste": horloge(opt), "centrale": horloge((opt + pess) / 2), "pessimiste": horloge(pess)},
            "bornant": bornant}


# ----------------------------------------------------------------------------- rapport

def fmt_t(t: datetime | None) -> str:
    return t.strftime("%Y-%m-%d %H:%M") if t else "?"


def fmt_d(minutes: float | None) -> str:
    if minutes is None:
        return "?"
    h, m = divmod(round(minutes), 60)
    return f"{h} h {m:02d}" if h else f"{m} min"


def code(sid: str, s: dict) -> str:
    marque = "★" if s["pivot"] else ""
    if s["etat"] == "fait":
        return f"{sid}{marque} ✓"
    if s["etat"] == "en cours":
        return f"{sid}{marque} ▶{s['pct']}%"
    return f"{sid}{marque} ·" + (" (reportée, hors estimation)" if "reportée" in s["drapeaux"]
                                 else f" ({s['raison']}, hors estimation)" if hors_run(s)
                                 else " (retenue)" if "retenue" in s["drapeaux"] else "")


def agregat(liste: list[dict]) -> tuple[int, int, int, float]:
    f = sum(1 for s in liste if s["etat"] == "fait")
    c = sum(1 for s in liste if s["etat"] == "en cours")
    pct = sum(s["pct"] for s in liste) / len(liste) if liste else 0
    return f, c, len(liste) - f - c, pct


def rapport_detail(a: dict) -> str:
    S, plan = a["stories"], a["plan"]
    L = ["## Détails de l'estimation", ""]
    f, c, r, pct = agregat(list(S.values()))
    L += [(f"**{f} terminées, {c} en cours, {r} à faire sur {len(S)} stories ({pct:.0f} %).** "
          f"Créneaux de développement : {sum(1 for x in S.values() if x['etat'] == 'en cours' and x['pct'] <= 30)}"
          f"/{plan['parallelisme']} occupés (les stories en second-avis ou en review n'en occupent pas)."), ""]
    if a["hors_run"]:
        L += [(f"Hors périmètre : {'epics' if all(isinstance(x, int) for x in a['hors_run']) else 'epics et stories'} "
              f"{', '.join(map(str, a['hors_run']))}."), ""]
    L += ["Barème d'un en-cours (dernière étape journalisée) : "
          + " ; ".join(f"{j} -> {e} {p} %" for j, e, p in BAREME) + ".", ""]
    L += ["### Par vague", "", "| Vague | Stories | Avancement |", "|---|---|---|"]
    for v in plan["ordre"]:
        liste = [S[s] for s in plan["vagues"][v]]
        L.append(f"| {v} | {' · '.join(code(s, S[s]) for s in plan['vagues'][v])} | {agregat(liste)[3]:.0f} % |")
    L += ["", "✓ terminée · ▶n % en cours · · à faire · ★ pivot", ""]
    en_cours = [(sid, s) for sid, s in S.items() if s["etat"] == "en cours"]
    L += ["### En cours", ""]
    if not en_cours:
        L.append("Aucune.")
    for sid, s in en_cours:
        depuis = f", lancée {fmt_t(s['lance'])}" if s["lance"] else ""
        L.append(f"- {sid} ({s['vague']}) : {s['etape']}, ~{s['pct']} %{depuis}")
    ry, es = a["rythme"], a["estimation"]
    L += ["", "### Rythme", "",
          (f"- {ry['fusionnees']} stories fusionnées ; {ry['dans_fenetre']} dans les {ry['fenetre_h']:g} dernières heures "
          f"({ry['par_heure']:.1f} par heure) ;"),
          (f"- durée « dev lancé -> fusion » : médiane {fmt_d(ry['mediane_min'])}, 75e centile {fmt_d(ry['p75_min'])} "
          f"({ry['echantillon']} stories mesurées).")]
    if ry.get("pr_fusion_mediane_min") is not None:
        L.append(f"- durée « PR ouverte -> fusion » : médiane {fmt_d(ry['pr_fusion_mediane_min'])} "
                 f"({ry['pr_fusion_echantillon']} PR mesurées) ; les fusions sont en série.")
    L += ["", "### Calcul de la fin", ""]
    if not S and plan.get("rejetees"):
        L.append("Aucune story reconnue dans les vagues : rien à estimer.")
    elif es["reste"] == 0 and (a.get("hors_suivi") or plan.get("rejetees")):
        L.append("Développements du périmètre terminés, mais le suivi est incomplet.")
    elif es["reste"] == 0:
        L.append("Tout est terminé.")
    elif not es["fin"]:
        L.append(f"Reste {es['reste']} stories ; pas assez de stories terminées pour estimer une durée.")
    else:
        fin = es["fin"]
        L += [f"- **Centrale : {fmt_t(fin['centrale'])}** ; optimiste {fmt_t(fin['optimiste'])}, pessimiste {fmt_t(fin['pessimiste'])}.",
              f"- Reste {es['reste']} stories (~{es['effort']:.1f} en équivalent story) ; contrainte dominante : {es['bornant']}.",
              f"- Débit à {plan['parallelisme']} en parallèle : {fmt_d(es['debit']['optimiste_min'])} à {fmt_d(es['debit']['pessimiste_min'])}.",
              (f"- Chemin critique ({es['longueur']:.1f} stories) : {' -> '.join(es['chemin'])} : "
              f"{fmt_d(es['critique']['optimiste_min'])} à {fmt_d(es['critique']['pessimiste_min'])}.")]
    L += [("- Non compté : étapes humaines (stories `mixte`/`humaine`, vérifications sur poste réel, accord pour couper "
          "une story), limites d'usage, ressources à activer (Ollama, GPU), CI rouges et reprises Opus, pauses.")]
    L += ["", "### Alertes", ""]
    bloq = [sid for sid, s in S.items() if "bloquée" in s["drapeaux"]]
    att = [sid for sid, s in S.items() if "attente humaine" in s["drapeaux"]]
    ret = [sid for sid, s in S.items() if "retenue" in s["drapeaux"]]
    rep_ = [sid for sid, s in S.items() if "reportée" in s["drapeaux"]]
    rep_dep = [f"{sid} ({s['raison']})" for sid, s in S.items() if "bloquée par une reportée" in s["drapeaux"]]
    verif = [sid for sid, s in S.items() if "vérification humaine due" in s["drapeaux"]]
    elig = [sid for sid, s in S.items() if s["eligible"]]
    mixtes = [sid for sid, s in S.items() if s["type"] != "dev" and s["etat"] != "fait" and not hors_run(s)]
    libres = plan["parallelisme"] - sum(1 for _, x in en_cours if x["pct"] <= 30)
    L.append(f"- Bloquées : {', '.join(bloq) or 'aucune'}.")
    L.append(f"- En attente humaine : {', '.join(att) or 'aucune'}"
             + (f" ; étapes humaines à venir (mixtes) : {', '.join(mixtes)}" if mixtes else "") + ".")
    L.append(f"- Éligibles non lancées (dépendances terminées) : {', '.join(elig) or 'aucune'}"
             + (" -> créneau libre" if elig and libres > 0 else
                (" (créneaux pleins)" if elig else "")) + ".")
    pr_ouv = [sid for sid, s in S.items() if "PR ouverte" in s["drapeaux"]]
    att_fus = [sid for sid, s in S.items() if "fusion attendue" in s["drapeaux"] or "PR ouverte" in s["drapeaux"]]
    if att_fus:
        L.append(f"- Développées mais pas fusionnées : {', '.join(att_fus)}"
                 + (f" (PR ouvertes : {', '.join(pr_ouv)})" if pr_ouv else "") + ".")
    if a.get("menage"):
        L.append(f"- Ménage de clôture fait le {fmt_t(a['menage']['t'])}.")
    if a["ecarts"]:
        L.append(f"- sprint-status en retard sur le journal : {', '.join(a['ecarts'])}.")
    for sid, vs in plan["multi_vagues"].items():
        L.append(f"- {sid} figure dans plusieurs vagues ({', '.join(vs)}) : comptée une fois.")
    if not a.get("maj_lisible", True):
        L.append("- `last_updated` de sprint-status.yaml absent ou illisible : le journal ne prime pas sur les statuts.")
    for fu in a["futures"]:
        quand = f"après le commit qui l'ajoute ({fmt_t(fu['commit_t'])})" if fu.get("commit_t") else "après maintenant"
        L.append(f"- Heure future au journal (estimée à tort ?) : {fmt_t(fu['t'])}, {quand} · "
                 f"{', '.join(fu['stories']) or 'run'} · {fu['etape']}.")
    if ret:
        L.append(f"- Retenues par le journal (report) : {', '.join(ret)}"
                 + (f" ; reportées hors estimation : {', '.join(rep_)}" if rep_ else "") + ".")
    if rep_dep:
        L.append(f"- Hors estimation, en attente d'une story reportée : {', '.join(rep_dep)}.")
    for sid in rep_:
        if S[sid]["suite"]:
            L.append(f"- À faire ensuite pour {sid} (reportée) : {S[sid]['suite']}.")
    if verif:
        L.append(f"- Terminées mais avec une vérification humaine citée au journal : {', '.join(verif)}.")
    if a["decisions"]:
        L.append(f"- Décisions pour Anaël notées au journal ({len(a['decisions'])}, résolues ou non ?) : "
                 + " | ".join(d[:90] for d in a["decisions"]) + ".")
    src = a["sources_heures"]
    L += ["", f"Heures du journal : {src.get('journal', 0)} explicites, {src.get('suivi', 0) + src.get('commit', 0)} "
          f"reprises de git, {src.get('interpolé', 0)} interpolées, {src.get('mtime', 0)} sur date de fichier"
          + (" : durées approximatives." if src.get("interpolé") else ".")]
    return "\n".join(L) + "\n"


# ----------------------------------------------------------------------------- synthèse

def affiche_chemin(dossier: Path, projet: Path) -> str:
    """Chemin du dossier d'état relatif au projet s'il est dedans, absolu sinon (slashes)."""
    try:
        return dossier.resolve().relative_to(projet.resolve()).as_posix()
    except ValueError:
        return dossier.resolve().as_posix()


def lire_titres(projet: Path, statuts_bruts: dict[str, str], plan: dict | None = None,
                dossier: Path | None = None) -> dict:
    """Titres des epics et des stories depuis epics.md ; à défaut, le slug des clés de sprint-status."""
    epics: dict[int, str] = {}
    stories: dict[str, str] = {}
    vagues_ids = {x for v in (plan or {}).get("vagues", {}).values() for x in v}
    for cle in statuts_bruts:
        m = re.match(r"(\d+)-(\d+)([a-z]?)-(.+)", cle)
        if m:
            stories[f"{m[1]}.{m[2]}{m[3]}"] = m[4].replace("-", " ")
        elif (m := re.match(r"([A-Za-z]{1,3})(\d+)-(\d+)([a-z]?)-(.+)", cle)) \
                and rattacher(sid := f"{m[1].upper()}{m[2]}.{m[3]}{m[4]}", vagues_ids) == sid:
            stories[sid] = m[5].replace("-", " ")
        elif m := re.match(r"([A-Za-z]{1,3})(\d+)([a-z]?)-(.+)", cle):
            stories[f"{m[1].upper()}{m[2]}{m[3]}"] = m[4].replace("-", " ")
    dossier = dossier or projet / DOSSIER
    fichier = dossier.parent / "planning-artifacts" / "epics.md"  # à côté de l'état retenu, sinon à la racine
    if not fichier.exists():
        fichier = projet / "_bmad-output" / "planning-artifacts" / "epics.md"
    if fichier.exists():
        for ligne in fichier.read_text(encoding="utf-8").splitlines():
            m = re.match(r"##\s+Epic\s+(\d+)\s*[:—–-]\s*(.+)", ligne)
            if m:
                epics[int(m[1])] = m[2].strip()
            m = re.match(r"###\s+Story\s+(\d+\.\d+[a-z]?)\s*[:—–-]\s*(.+)", ligne)
            if m:
                stories[m[1]] = m[2].strip()
    plan_md = dossier / "run-autonome.md"
    if plan_md.exists():  # titre du run « Run … : sujet (epic 17) » : repli quand epics.md ne décrit pas l'epic
        h1 = next((l for l in plan_md.read_text(encoding="utf-8").splitlines() if l.startswith("# ")), "")
        m = re.search(r"\s*\(?\bepic\s+(\d+)\)?\s*$", h1, re.IGNORECASE)
        if m and " : " in h1 and not epics.get(int(m[1])):
            epics[int(m[1])] = h1[:m.start()].split(" : ", 1)[1].strip()
    if plan:  # dernier repli : titre du sprint qui ne contient que les stories d'un seul epic, toutes
        tous: dict[int, set[str]] = {}
        par_sprint: dict[str, set[int]] = {}
        for sid, sps_ in plan.get("sprints_story", {}).items():  # une story listée dans deux sprints compte deux fois
            if not est_numerique(sid):  # story hors epics : pas d'epic à nommer
                continue
            e = int(sid.split(".")[0])
            for sp in sps_:
                tous.setdefault(e, set()).add(sp)
                par_sprint.setdefault(sp, set()).add(e)
        for e, sps in tous.items():
            sp = next(iter(sps))
            titre = plan.get("sprint_titres", {}).get(sp)
            if len(sps) == 1 and par_sprint[sp] == {e} and titre and not epics.get(e):
                epics[e] = titre
    return {"epics": epics, "stories": stories}


def court(texte: str, n: int) -> str:
    if len(texte) <= n:
        return texte
    return texte[:n].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"


BARRE_PLEIN, BARRE_VIDE = "█", "░"  # blocs pleins, sans contour : lisibles en clair comme en sombre


def barre(pct: float, n: int = 10) -> str:
    plein = min(n, int(pct / 100 * n + 0.5))
    return BARRE_PLEIN * plein + BARRE_VIDE * (n - plein)


def emoji_story(s: dict) -> str:
    d = s["drapeaux"]
    if s["etat"] == "fait":
        return "✅"
    if "coupée" in d:
        return "✂️"
    if "bloquée" in d:
        return "⛔"
    if "attente humaine" in d:
        return "👤"
    if s["etat"] == "à faire":
        return "⏳"
    if s["pct"] <= 30:
        return "🛠️"
    return "🔍" if s["pct"] <= 60 else "🧪"


def meteo(stories: dict, estimation: dict, hors_suivi: list[str] | None = None,
          rejetees: list[str] | None = None) -> dict:
    """Règles : rouge si une story est bloquée ou si une attente humaine est sur le chemin critique ;
    jaune si un contrôle automatique est rouge, si une story a été reprise ou si le journal cite des stories absentes
    du périmètre et de sprint-status (suivi incomplet) ; sinon vert."""
    chemin = set(estimation.get("chemin") or [])
    rouge = [f"story {k} bloquée" for k, s in stories.items() if "bloquée" in s["drapeaux"]]
    rouge += [f"story {k} en attente humaine sur le chemin critique" for k, s in stories.items()
              if "attente humaine" in s["drapeaux"] and k in chemin]
    jaune = [f"contrôle automatique rouge sur {k}" for k, s in stories.items() if "CI rouge" in s["drapeaux"]]
    jaune += [f"story {k} reprise" for k, s in stories.items() if "reprise" in s["drapeaux"]]
    if hors_suivi:
        jaune.append("suivi incomplet : journal hors périmètre")
    if rejetees:
        jaune.append(f"suivi incomplet : identifiants non reconnus ({', '.join(rejetees)})")
    if rouge:
        return {"emoji": "🔴", "mot": "bloqué", "raisons": rouge + jaune}
    if jaune:
        return {"emoji": "🟡", "mot": "vigilance", "raisons": jaune}
    return {"emoji": "🟢", "mot": "dans les temps", "raisons": []}


def statut_epic(liste: list[dict]) -> str:
    if all(s["etat"] == "fait" for s in liste):
        return "✅"
    if any("bloquée" in s["drapeaux"] for s in liste):
        return "⛔"
    if any("attente humaine" in s["drapeaux"] for s in liste):
        return "👤"
    if any(s["etat"] != "à faire" for s in liste):
        return "🔄"
    return "⏳"


def puces(a: dict) -> list[str]:
    S, N, es = a["stories"], a["noms"], a["estimation"]
    fait = [k for k, s in S.items() if s["etat"] == "fait"]
    out = []
    epics_finis = [ep for ep in sorted({s["epic"] for s in S.values()} - {HORS_EPIC})
                   if all(s["etat"] == "fait" for s in S.values() if s["epic"] == ep)]
    fm = f"{len(fait)} stories sur {len(S)} sont livrées"
    if epics_finis:
        fm += " ; terminé : " + ", ".join(f"epic {e}" + (f" ({court(N['epics'][e], 40)})" if N["epics"].get(e) else "")
                                         for e in epics_finis)
    fm += "."
    pr_att = [k for k, s in S.items() if "PR ouverte" in s["drapeaux"] or "fusion attendue" in s["drapeaux"]]
    if pr_att:
        fm += f" {len(pr_att)} en attente de fusion (PR ouverte ou revue faite) : {', '.join(pr_att)}."
    if S:  # sans story reconnue, « 0 stories sur 0 » n'apprend rien
        out.append(fm)
    sans = [k for k, s in S.items() if "sans fusion journalisée" in s["drapeaux"]]
    if sans:
        pl = "s" if len(sans) > 1 else ""
        out.append(f"{', '.join(sans)} terminée{pl} sans fusion journalisée (`done` dans sprint-status) : ajouter au "
                   "journal une ligne `fusion` ou `clôture`.")
    if a.get("hors_suivi"):
        out.append(f"le journal cite {', '.join(a['hors_suivi'])} hors du périmètre et de sprint-status : "
                   "périmètre ou sprint-status à mettre à jour.")
    if a["plan"].get("rejetees"):
        out.append(f"les vagues citent {', '.join(a['plan']['rejetees'])}, non reconnu(s) par le suivi : écrire les "
                   "identifiants au format `N.M` (`4.1`) ou à préfixe (`C1`).")
    cours = [(k, s) for k, s in S.items() if s["etat"] == "en cours"]
    if cours:
        rel = [k for k, s in cours if s["pct"] > 30]
        dev = [k for k, s in cours if s["pct"] <= 30]
        morceaux = [f"{', '.join(rel)} en relecture" if rel else "", f"{', '.join(dev)} en développement" if dev else ""]
        out.append(f"{len(cours)} stories avancent en ce moment : " + ", ".join(m for m in morceaux if m) + ".")
    att = []
    bloq = [k for k, s in S.items() if "bloquée" in s["drapeaux"]]
    if bloq:
        att.append("bloquée(s) : " + ", ".join(bloq))
    ret = [k for k, s in S.items() if "retenue" in s["drapeaux"]]
    if ret:
        att.append("; ".join(f"{k} retenue par {S[k]['raison']}" for k in ret))
    rep_dep = [k for k, s in S.items() if "bloquée par une reportée" in s["drapeaux"]]
    if rep_dep:
        att.append("; ".join(f"{k} {S[k]['raison']} (hors estimation)" for k in rep_dep))
    elig = [k for k, s in S.items() if s["eligible"]]
    if elig:
        att.append(f"prête mais pas lancée : {', '.join(elig)}")
    att += [r for r in a["meteo"]["raisons"] if not r.startswith("suivi incomplet")]
    n_pr = sum(1 for s in S.values() if "PR ouverte" in s["drapeaux"])
    if n_pr > 3:
        att.append(f"goulot CI / fusion : {n_pr} PR attendent")
    if a["ecarts"]:
        att.append(f"sprint-status en retard sur le journal pour {', '.join(a['ecarts'])}")
    if a["plan"]["multi_vagues"]:
        mv = a["plan"]["multi_vagues"]
        att.append(f"{', '.join(mv)} listée{'s' if len(mv) > 1 else ''} dans plusieurs vagues "
                   f"(comptée{'s' if len(mv) > 1 else ''} une fois)")
    futures = sorted({s for fu in a["futures"] for s in fu["stories"]}, key=cle_id)
    if a["futures"]:
        att.append("heure future au journal" + (f" pour {', '.join(futures)}" if futures else ""))
    out.append("Points d'attention : " + ("; ".join(att) if att else "rien de bloquant" if S else "aucune story suivie")
               + ".")
    dec = [court(d, 110) for d in a["decisions"]]
    verif = [k for k, s in S.items() if "vérification humaine due" in s["drapeaux"]]
    mixtes = [k for k, s in S.items() if s["type"] != "dev" and s["etat"] != "fait" and not hors_run(s)]
    parts = []
    if dec:
        parts.append("décision à prendre : " + " | ".join(dec))
    for k, s in S.items():
        if "reportée" in s["drapeaux"]:
            parts.append(f"{k} reportée après le run ({'décision prise' if s['prise'] else 'report du journal'})"
                         + (f", à faire ensuite : {s['suite']}" if s["suite"] else ""))
    if verif:
        parts.append(f"vérification sur poste réel pour {', '.join(verif)}")
    if mixtes:
        parts.append(f"étapes humaines à venir pour {', '.join(mixtes)}")
    out.append("Attendu d'Anaël : " + ("; ".join(parts) if parts else "rien pour l'instant") + ".")
    if a.get("menage"):
        out.append(f"Ménage de clôture fait le {fmt_t(a['menage']['t'])} : {a['menage']['resultat'] or 'sans détail'}.")
    elif es["reste"] == 0 and not a["hors_suivi"] and not a["plan"].get("rejetees"):
        out.append("Ménage de clôture à faire : `menage_run.py` (commande ou skill `menage-run`) en simulation, puis `--appliquer`.")
    src = a["sources_heures"]
    if es.get("fin") and src.get("interpolé", 0) * 2 > sum(src.values()):
        out.append("L'heure de fin est approximative : la plupart des lignes du journal n'ont pas d'heure "
                   "(ajouter AAAA-MM-JJ HH:MM à chaque ligne l'affine).")
    return out[:7]


def rapport(a: dict, detail: bool = False, stories: bool = False) -> str:
    S, plan, N, es = a["stories"], a["plan"], a["noms"], a["estimation"]
    f, c, r, pct = agregat(list(S.values()))
    m = a["meteo"]
    L = [f"# {a['projet']} : avancement du run au {fmt_t(a['maintenant'])}", "",
         f"**{barre(pct)} {pct:.0f} %** · {f} / {len(S)} stories terminées ({c} en cours, {r} à faire)", ""]
    if a.get("etat_ailleurs"):
        L[1:1] = ["", f"État lu dans `{a['etat_affiche']}` (modifié {heure_courte(a['etat_modifie'], a['maintenant'])})."]
    if not S and a["plan"].get("rejetees"):
        L.append("**Aucune story reconnue dans les vagues (voir ci-dessous).**")
    elif es["reste"] == 0 and (a["hors_suivi"] or a["plan"].get("rejetees")):
        L.append("**Développements du périmètre terminés, mais le suivi est incomplet (voir ci-dessous).**")
    elif es["reste"] == 0:
        L.append("**Tous les développements prévus sont terminés.**")
    elif es.get("fin"):
        fin = es["fin"]
        L.append(f"**Fin estimée : {fmt_t(fin['centrale'])}** (entre {fmt_t(fin['optimiste'])} et {fmt_t(fin['pessimiste'])})")
    else:
        L.append("**Fin estimée : indisponible** (pas assez de stories terminées pour mesurer un rythme)")
    L += ["", f"**Météo : {m['emoji']} {m['mot']}**", "",
          "Hors estimation : étapes humaines, limites d'usage, reprises en cas d'échec, pauses.", "",
          "## Ce qu'il faut savoir", ""]
    L += [textwrap.fill(f"- {p}", width=118, subsequent_indent="  ") for p in puces(a)]
    epics = sorted({s["epic"] for s in S.values()})
    consolide = len(epics) > 1  # sinon aucun niveau de consolidation : le détail par story tient lieu de tableau
    if consolide:
        L += ["", "## Par epic", "", "| Epic | Nom | Avancement | ✅ | 🔄 | ⏳ | |",
              "|---|---|---|---|---|---|---|"]
        for ep in epics:
            liste = [s for s in S.values() if s["epic"] == ep]
            fe, ce, re_, pe = agregat(liste)
            nom = court(N["epics"].get(ep, "Hors epic" if ep == HORS_EPIC else ""), 38).replace("|", r"\|")
            L.append(f"| {'—' if ep == HORS_EPIC else ep} | {nom} | {barre(pe)} {pe:.0f} % | {fe} | {ce} | {re_} "
                     f"| {statut_epic(liste)} |")
    if stories or not consolide:
        L += ["", "## Détail par story", "", "| Story | Titre | État | % | |", "|---|---|---|---|---|"]
        for v in plan["ordre"]:
            for sid in plan["vagues"][v]:
                s = S[sid]
                L.append(f"| {sid} | {court(N['stories'].get(sid, ''), 52)} | {emoji_story(s)} | {s['pct']} % | "
                         f"{'★' if s['pivot'] else ''} |")
    L += ["", textwrap.fill("✅ terminé · 🧪 en relecture · 🔍 second avis · 🛠️ développement · 🔄 en cours · "
                            "⏳ à faire · ⛔ bloqué · 👤 attente humaine · ✂️ coupée · ★ story pivot", width=110), ""]
    L += [textwrap.fill("Météo : 🔴 si une story est bloquée ou si une attente humaine est sur le chemin critique ; "
                        "🟡 si un contrôle automatique est rouge, si une story est reprise ou si le suivi est incomplet ; sinon 🟢.", width=110), ""]
    if detail:
        L += [rapport_detail(a)]
    else:
        L += [textwrap.fill("Détails de l'estimation (rythme, chemin critique, vagues, heures interpolées) : option `--detail`."
                            + ("" if stories or not consolide else " Tableau par story : option `--stories`."), width=110)]
    return "\n".join(L).rstrip("\n") + "\n"

def heure_courte(t: datetime, maintenant: datetime) -> str:
    """« 04:40 » le jour même, « 19/10 04:40 » un autre jour."""
    return t.strftime("%H:%M") if t.date() == maintenant.date() else t.strftime("%d/%m %H:%M")


def synthese(a: dict) -> dict:
    """Vue prête à afficher (mod ``suivi-run``) : mêmes chiffres que ``rapport``, sans mise en page."""
    S, N, es, now = a["stories"], a["noms"], a["estimation"], a["maintenant"]
    f, c, r, pct = agregat(list(S.values()))
    fin = es.get("fin")
    rejetees = a["plan"].get("rejetees")
    if not S and rejetees:
        fin_texte = "suivi incomplet"
    elif es["reste"] == 0:
        fin_texte = "terminé, suivi incomplet" if a["hors_suivi"] or rejetees else "terminé"
    elif fin:
        fin_texte = (f"{heure_courte(fin['centrale'], now)} ({heure_courte(fin['optimiste'], now)}"
                     f" – {heure_courte(fin['pessimiste'], now)})")
    else:
        fin_texte = "indisponible"
    epics = []
    for ep in sorted({s["epic"] for s in S.values()}):
        liste = [s for s in S.values() if s["epic"] == ep]
        fe, ce, re_, pe = agregat(liste)
        epics.append({"id": ep, "nom": court(N["epics"].get(ep, "Hors epic" if ep == HORS_EPIC else ""), 38),
                      "pct": int(f"{pe:.0f}"), "faites": fe, "en_cours": ce, "a_faire": re_,
                      "statut": statut_epic(liste)})
    actives = [{"id": k, "pivot": s["pivot"], "etape": s["etape"], "pct": s["pct"], "emoji": emoji_story(s)}
               for k, s in S.items() if s["etat"] == "en cours"]
    a_agir = [{"id": k, "motif": "bloquée"} for k, s in S.items() if "bloquée" in s["drapeaux"]]
    a_agir += [{"id": k, "motif": "attend Anaël"} for k, s in S.items()
               if "attente humaine" in s["drapeaux"] and "bloquée" not in s["drapeaux"]]
    a_agir += [{"id": d["id"], "motif": "attend une décision : " + court(d["texte"], 80)}
               for d in a["decisions_ouvertes"]]
    return {"projet": a["projet"], "maintenant": fmt_t(now), "pct": int(f"{pct:.0f}"), "faites": f, "total": len(S),
            "en_cours": c, "a_faire": r, "reste": es["reste"], "meteo": a["meteo"],
            "fin": {k: fmt_t(fin[k]) for k in ("centrale", "optimiste", "pessimiste")} if fin else None,
            "fin_texte": fin_texte, "puces": puces(a), "epics": epics, "actives": actives, "a_agir": a_agir,
            "dossier_etat": a["dossier_etat"], "etat_modifie": fmt_t(a["etat_modifie"]),
            "etat_ailleurs": a["etat_ailleurs"]}


def serialisable(o):
    if isinstance(o, datetime):
        return o.strftime("%Y-%m-%d %H:%M")
    if isinstance(o, set):
        return sorted(o, key=lambda x: cle_id(x) if isinstance(x, str) else (x, 0))
    raise TypeError(type(o))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("projet", nargs="?", default=".", help="racine du projet (défaut : répertoire courant)")
    ap.add_argument("--json", action="store_true", help="sortie JSON au lieu du Markdown")
    ap.add_argument("--detail", action="store_true", help="ajoute les détails de l'estimation (rythme, vagues, sources)")
    ap.add_argument("--stories", action="store_true", help="ajoute le tableau par story (déjà présent sans niveau de consolidation)")
    ap.add_argument("--maintenant", help="heure de référence « AAAA-MM-JJ HH:MM » (tests)")
    ap.add_argument("--etat", help="impose le dossier d'état : racine d'un projet ou d'un worktree, ou directement "
                    "_bmad-output/implementation-artifacts (défaut : le plus récent entre la racine et les worktrees chore/etat-run*)")
    args = ap.parse_args(argv)
    projet = Path(args.projet).resolve()
    etat = dossier_etat(projet, Path(args.etat) if args.etat else None)
    if not (etat / "run-autonome.md").exists() or not (etat / "sprint-status.yaml").exists():
        print(f"Introuvable : {etat} doit contenir run-autonome.md et sprint-status.yaml.", file=sys.stderr)
        return 2
    now = datetime.strptime(args.maintenant, "%Y-%m-%d %H:%M") if args.maintenant else datetime.now().replace(second=0, microsecond=0)
    a = analyser(projet, now, etat)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if args.json:
        try:
            vue = synthese(a)
        except Exception as e:  # noqa: BLE001  la synthèse (mod suivi-run) ne casse jamais le JSON existant
            vue = {"erreur": f"{type(e).__name__}: {e}"}
        print(json.dumps({**a, "synthese": vue}, default=serialisable, ensure_ascii=False, indent=1))
    else:
        print(rapport(a, args.detail, args.stories), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
