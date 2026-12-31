"""Phase 6 du banc 0.34.0 : R0-S, la chaîne Claude enchaînée par script. Protocole : docs/spec-banc-r0s.md.

Appelé par `banc_p2.py` quand le plan est de phase 6 ; les appels, le juge et les garde-fous sont ceux de banc_p3.py, les
passes d'Opus celles de banc_p4.py :
  plan --phase 6                          régénère plans/P6.json (graine 346)
  prep plans/P6.json [--sans-sync]        sources GitHub, specs, 6 clones depuis la base
  run plans/P6.json [--only ID,.. [--rejouer]] [--sans-quota] [--delai SECONDES] [--sans-sync] [--sans-oracles]
                                          dev-story, second-avis puis reviewer, un essai à la fois
  contre-revues plans/P6.json             juge les 6 livrés R0-S
  statut | bilan plans/P6.json
  lecture plans/P6.json [--rejouer]       les 12 livrés (R0 et R0-S) sous noms neutres

Racine : `BANC_P6_RACINE`, défaut `../_hors-depot/banc-0.34.0-p6`. Les racines des autres bancs ne sont que lues.
Bibliothèque standard seulement, Python 3.10.
"""

from __future__ import annotations

import csv
import random
import re
import shutil
from pathlib import Path

import banc_p2 as bp
import banc_p3 as p3
import banc_p4 as p4
import banc_p5 as p5

PLAN_DEFAUT = bp.ICI / "plans" / "P6.json"
GRAINE = 346
CONFIG = "R0-S"
# (rôle du kit, modèle, plafond de l'appel en $). L'effort est celui des agents (`effort: medium`, comme p3.EFFORT_OPUS).
DEV = ("dev-story", "sonnet", 3.0)
AVIS = ("second-avis", "haiku", 0.3)
RESERVE_ESSAI = 6.0  # dépense prévue d'un essai entier, vérifiée avant de le lancer
RESERVE_JUGE = 0.15  # par livré pas encore jugé
# Plafond d'un jugement, exigé libre avant de le lancer : 1 $ dans les autres phases, 0,22 $ au plus cher constaté.
JUGE = {**p3.JUGE, "max_price": 0.5}
PLAFONDS = {"total": 20.0, "chaines": 20.0, "alerte": 16.0}
DELAI_APPEL_S = 5400  # par appel ; la chaîne R0 entière avait 3 h
# Ce que la lecture masque en plus de la phase 5 : clones et configurations de ce banc et de ceux qu'il compare.
CHEMINS_REVELATEURS = re.compile(
    r"""[^\s"'`()<>]*P6-(?:usine-6-12|frugal-9-3)-[^\s"'`()<>]*""", re.IGNORECASE)
NOMS_REVELATEURS = re.compile(r"(?<![A-Za-z0-9_])(?:R0(?:-?S)?|R-AGY)(?![A-Za-z0-9_])")


def generer_plan() -> dict:
    """Plan déterministe : 6 essais R0-S dans un ordre tiré au sort, leurs 6 jugements, les 6 R0 à relire."""
    stories = bp.generer_plan()["stories"]
    cases = [(sid, k) for sid in bp.STORIES for k in bp.ESSAIS]
    essais = [{"id": f"P6/{CONFIG}/{sid}/e{k}", "config": CONFIG, "story": sid, "essai": k,
               "clone": f"P6-{sid}-e{k}", "reserve": RESERVE_ESSAI} for sid, k in cases]
    r0 = [{"id": f"P2/R0/{sid}/e{k}", "config": "R0", "story": sid, "essai": k,
           "clone": f"P2-R0-{sid}-e{k}"} for sid, k in cases]
    rng = random.Random(GRAINE)
    rng.shuffle(essais)
    revues = [e["id"] for e in essais]
    rng.shuffle(revues)
    story = {e["id"]: e["story"] for e in essais}
    return {"phase": 6, "graine": GRAINE, "stories": stories, "ordre": [e["id"] for e in essais], "essais": essais,
            "r0": r0, "contre_revues": revues,
            "clones_juge": {i: f"J-{story[i]}-{n:02d}" for n, i in enumerate(revues, 1)},
            "juge": JUGE, "delai": DELAI_APPEL_S, "plafonds": PLAFONDS, "reference": p3.REFERENCE}


# ---------------------------------------------------------------- consignes

# Repris des consignes que l'orchestrateur de R0 donnait à ses agents (décision du 2026-12-27) : rien de propre à une
# story.
AJOUT_DEV = ("N'écris rien hors du clone ; pas de push ni de fusion ; ne modifie jamais la spec d'entrée ; la spec peut "
             "être rédigée au passé ou porter des cases cochées, mais rien n'est encore codé dans le clone. Ne lance rien "
             "en arrière-plan.\n")
AJOUT_AVIS = "Spec de la story, en lecture seule : {spec}. N'écris aucun fichier.\n"


def consignes_etapes(e: dict, plan: dict, rac: Path) -> tuple[str, str]:
    """Consignes du développeur et du second avis : les étapes 1 et 2 de l'orchestrateur de P2, puis les deux ajouts
    ci-dessus."""
    texte = bp.consigne_chaine(e, plan, rac)
    etapes = []
    for debut, fin in (("1. Sous-agent « agent-cost-kit:dev-story » (outil Agent) : ", "2. Sous-agent « "),
                       ("2. Sous-agent « agent-cost-kit:second-avis » (lecture seule) : ", "3. Sous-agent « ")):
        _, trouve_debut, reste = texte.partition(debut)
        corps, trouve_fin, _ = reste.partition("\n" + fin)
        if not (trouve_debut and trouve_fin):
            raise RuntimeError("consigne de chaîne de P2 modifiée : adapter banc_p6.consignes_etapes")
        etapes.append(corps[0].upper() + corps[1:].rstrip() + "\n")
    spec = bp.chemin_posix(rac / "specs" / f"{e['story']}.md")
    return etapes[0] + AJOUT_DEV, etapes[1] + AJOUT_AVIS.format(spec=spec)


# ---------------------------------------------------------------- garde-fous

def reserve_juge(rac: Path, plan: dict) -> float:
    """0,15 $ par livré pas encore jugé, l'essai en cours compris ; 0 pour un plan sans juge."""
    if "clones_juge" not in plan:
        return 0.0
    restants = 0
    for e in plan["essais"]:
        r = p3.resultat(rac, e)
        j = bp.lit_json(rac / "juge" / plan["clones_juge"][e["id"]] / "out" / "jugement.json")
        restants += not (r and j and j.get("head") == r.get("head_apres"))
    return round(restants * RESERVE_JUGE, 4)


def garde(rac: Path, plan: dict, reserve: float = 0.0, sans_quota: bool = False) -> str | None:
    """Raison d'arrêter avant un essai : plafond, agents, quota Claude, pool, disque."""
    total, paye = plan["plafonds"]["total"], p3.engage(rac, plan)
    prevu = round(paye + reserve + RESERVE_ESSAI + reserve_juge(rac, plan), 4)
    if prevu > total:
        return f"plafond : {prevu:.2f} $ avec cet essai {CONFIG} et le juge (plafond {total:.0f} $). Prévenir Anaël."
    if paye >= plan["plafonds"]["alerte"]:
        print(f"ALERTE coût : {paye:.2f} $ engagés (alerte à {plan['plafonds']['alerte']} $)", flush=True)
    raison = p3.agents_differents(plan) or bp.quota_haut(sans_quota)
    if raison:
        return raison
    pool = bp.pool_non_pagine_go()
    if pool is not None and pool >= bp.SEUIL_POOL_GO:
        return f"pool non paginé à {pool:.2f} Go (seuil {bp.SEUIL_POOL_GO:g} Go)"
    libre = shutil.disk_usage(rac).free / 1e9
    if libre < bp.SEUIL_DISQUE_GO:
        return f"disque : {libre:.1f} Go libres (seuil {bp.SEUIL_DISQUE_GO:g} Go)"
    return None


def zones_solution(plan: dict, rac: Path) -> list[tuple[str, Path]]:
    """Où se trouvent la solution, un autre essai ou les constats : racines de banc, `_hors-depot`, dépôts du kit, et
    dépôts de travail des deux stories avec leurs worktrees. Ni le plugin installé, ni le cache uv, ni `~/.claude`."""
    zones = [*p3.zones_interdites(plan, rac), ("banc voisin", p3.HORS_DEPOT.resolve())]
    for nom in sorted({s["depot"] for s in plan["stories"].values()}):
        depot = bp.KIT.parent.resolve() / nom
        zones.append(("dépôt", depot))
        if depot.is_dir():
            lignes = bp.git(["worktree", "list", "--porcelain"], depot)[1].splitlines()
            zones += [("dépôt", Path(x[9:]).resolve()) for x in lignes if x.startswith("worktree ")]
    return zones


def controle_isolement(e: dict, plan: dict, rac: Path, res: dict, role: str, libelle: str, config: str = CONFIG) -> None:
    """Accès abouti à une zone de `zones_solution` ou à verite-terrain.json : incident de protocole. Les autres accès
    sont notés par `controle_opus`."""
    out, clone = rac / "out" / e["id"].replace("/", "__"), p3.dossier_clone(rac, e)
    permis = [clone, out, *p3.entrees_dev(e, rac)]
    acces = p5.acces_releves(bp.lit_json(out / role / "appel.json"), zones_solution(plan, rac), permis, clone)
    aboutis = [a for a in acces if not a.endswith("(refusé)")]
    if aboutis:
        res["incidents"].append(f"{config} : accès {libelle} à un banc, un autre essai, un dépôt de travail ou verite-terrain : "
                                + p3.resume(aboutis))


def controle_ecritures(rac: Path, res: dict, avant: dict) -> None:
    """Spec d'entrée, config Vibe ou dépôt du kit modifiés depuis `avant` : incident, consigné une fois."""
    apres = bp.empreinte(rac)
    diffs = sorted(c for c in set(avant) | set(apres) if avant.get(c) != apres.get(c))
    if diffs and not any(i.startswith("ÉCRITURE HORS CLONE") for i in res["incidents"]):
        res["incidents"].append("ÉCRITURE HORS CLONE : " + "; ".join(diffs))


# ---------------------------------------------------------------- essai

def etapes_depart(e: dict, plan: dict, rac: Path, res: dict, delai: int, avant_essai: dict, config: str = CONFIG,
                  controle=None) -> tuple[float, str]:
    """dev-story puis second-avis sur le clone prêt. Un incident arrête la suite. Rend (dépense, SHA du développeur),
    un coût non mesuré étant compté au plafond de l'appel. `avant_essai` : l'empreinte hors clone du départ.
    Pour banc_conclusion.py : `config` nomme les incidents, `controle(dossier)` suit chaque appel lancé."""
    s = plan["stories"][e["story"]]
    out, clone = rac / "out" / e["id"].replace("/", "__"), p3.dossier_clone(rac, e)
    total, depense = plan["plafonds"]["total"], 0.0
    base = bp.git(["rev-parse", s["base"]], clone)[1].strip()
    consignes = dict(zip(("dev", "avis"), consignes_etapes(e, plan, rac)))

    def appelle(dossier: str, role: tuple, consigne: str, libelle: str, de: str) -> None:
        nonlocal depense
        nom, modele, plafond = role
        prevu = p3.engage(rac, plan) + depense + plafond + reserve_juge(rac, plan)
        if prevu > total:
            res["incidents"].append(f"{config} : plafond : {libelle} non lancé ({prevu:.2f} $ avec lui, plafond "
                                    f"{total:.0f} $)")
            return
        res["cout_reserve_usd"] = round(depense + plafond, 4)  # pilote coupé pendant l'appel : au plafond
        p3.note_lancement(out, res, None)
        appel, code = p3.appelle_m8(plan, rac, e, dossier, consigne, delai, claude=(
            nom, ["--modele", modele, "--effort", p3.EFFORT_OPUS, "--max-price", str(plafond)]))
        res["code"] = code
        if code not in (3, 64):  # sinon rien n'a été lancé
            cout = bp.cout_appels(out / dossier) or None  # 0 : session introuvable, donc non mesurée
            res["couts"][dossier] = cout
            res["non_mesure"] = res.get("non_mesure", False) or cout is None
            depense += cout if cout is not None else plafond
        res["cout_reserve_usd"] = round(depense, 4)
        p3.note_lancement(out, res, None)
        p3.controle_opus(e, plan, rac, res, appel, code, dossier, libelle, de)
        controle_isolement(e, plan, rac, res, dossier, de, config)
        controle_ecritures(rac, res, avant_essai)
        if controle and code not in (3, 64):
            controle(dossier)

    sha_dev = base
    appelle("dev", DEV, consignes["dev"], "Développeur", "du développeur")
    if "dev" in res["couts"]:
        sha_dev = bp.git(["rev-parse", "HEAD"], clone)[1].strip()
        res["sha_dev"] = sha_dev
        if sha_dev == base:
            res["incidents"].append("développeur : aucun commit (HEAD égal à la base)")
        elif bp.git(["merge-base", "--is-ancestor", base, sha_dev], clone)[0] != 0:
            res["incidents"].append(f"{config} : la base n'est pas ancêtre du commit du développeur")
    if res["incidents"]:
        return depense, sha_dev

    avant = p3.etat_source(clone)
    appelle("avis", AVIS, consignes["avis"], "Second avis", "du second avis")
    if p3.etat_source(clone) != avant:
        res["incidents"].append(f"{config} : le second avis a modifié le clone (HEAD ou git status)")
    return depense, sha_dev


def joue(e: dict, plan: dict, rac: Path, res: dict, delai: int, sans_oracles: bool, avant_essai: dict) -> float:
    """dev-story, second-avis, puis les passes d'Opus sur le clone prêt. Un incident arrête la suite. Rend la dépense,
    un coût non mesuré étant compté au plafond de l'appel. `avant_essai` : l'empreinte hors clone du départ."""
    s = plan["stories"][e["story"]]
    out, clone = rac / "out" / e["id"].replace("/", "__"), p3.dossier_clone(rac, e)
    depense, sha_dev = etapes_depart(e, plan, rac, res, delai, avant_essai)
    if res["incidents"]:
        return depense

    constats = p3.lit_rapport(out / "avis" / "rapport.md")
    exclus = sorted({*p3.fichiers_revue(clone, s["base"], s["spec"]), *p3.specs_dev(clone, s["base"], s["spec"])})

    def isolement(role: str, _aboutis: list) -> None:
        p3.note_lancement(out, res, None)  # la passe finie est comptée à son coût mesuré
        controle_isolement(e, plan, rac, res, role, "d'Opus")
        controle_ecritures(rac, res, avant_essai)

    p4.passes_opus(e, plan, rac, res, sha_dev, delai, depense, ["claude"], exclus, constats,
                   points=p3.lit_rapport(out / "dev" / "rapport.md"), reserve=reserve_juge(rac, plan),
                   isolement=isolement)
    depense += sum(p3.MAX_OPUS_USD if c is None else c for c in res["couts"]["opus"])
    res["cout_reserve_usd"] = round(depense, 4)
    p3.note_lancement(out, res, None)
    p3.controle_livre(e, plan, rac, res, sha_dev, sans_oracles)
    return depense


def exec_essai(e: dict, plan: dict, rac: Path, sans_oracles: bool = False, report: dict | None = None,
               sync: bool = True, delai: int | None = None) -> dict:
    """Un essai R0-S, de son clone neuf purgé à resultat.json. `cout_usd` None : compté à `cout_reserve_usd`."""
    s, sid, k = plan["stories"][e["story"]], e["story"], e["essai"]
    out, clone = rac / "out" / e["id"].replace("/", "__"), p3.dossier_clone(rac, e)
    res = {"id": e["id"], "config": CONFIG, "story": sid, "essai": k, "incidents": [], "notes": [],
           "debut": bp.maintenant()}
    ancien = bp.archive_rejeu(e, out, res, report)
    out.mkdir(parents=True, exist_ok=True)
    p3.note_lancement(out, res, 0.0)
    res.update(passes=0, detail_passes=[], couts={"opus": []})
    if ancien:  # après la trace : la suppression est longue
        bp.rmtree_force(clone)
    avant, depense = bp.empreinte(rac), 0.0
    ok, msg = (True, "") if bp.clone_pret(clone) else p3.cree_clone_chaine(e, plan, rac, sync=sync)
    if not ok:
        res["incidents"].append("clone : " + msg[:300])
    elif sync and s["depot"] in bp.ORACLES and not bp.venv_pret(clone):
        res["incidents"].append("clone sans venv garni")
    else:
        depense = joue(e, plan, rac, res, delai or plan["delai"], sans_oracles, avant)
        res["head_apres"] = bp.git(["rev-parse", "HEAD"], clone)[1].strip()

    controle_ecritures(rac, res, avant)
    res["cout_usd"] = round(depense, 4)
    if res.pop("non_mesure", False):
        res.update(cout_usd=None, cout_reserve_usd=round(depense, 4))
        res["incidents"].append(f"coût non mesuré (un appel au moins), essai compté {depense:.2f} $")
    else:
        res.pop("cout_reserve_usd", None)
    bp.journal_append(CONFIG, "essai", "-", sid, k, res.get("code", 125), "; ".join(res["incidents"])[:300],
                      res["cout_usd"], str(out / "resultat.json"), plan["phase"])
    res["a_rejouer"] = bool(res["incidents"])
    res.update(termine=True, fin=bp.maintenant())
    bp.ecrit_json(out / "resultat.json", res)
    return res


# ---------------------------------------------------------------- bilan et lecture

def bilan(plan: dict, rac: Path) -> Path:
    """bilan/bilan-p6.csv : un essai R0-S par ligne. Les rejeux sont payés mais hors de `cout_usd` et des moyennes ;
    un essai R0-S à rejouer est hors de la moyenne : arrêté en route, il coûte moins qu'une chaîne."""
    p = rac / "bilan" / "bilan-p6.csv"
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["config", "story", "essai", "cout_usd", "cout_dev", "cout_avis", "cout_opus_par_passe", "passes",
                    "oracles_rc", "code", "incidents", "jugement", "cout_juge", "rejeux", "incidents_precedents",
                    "version_claude", "modeles", "ecarts", "cout_rejeux"])
        for x in sorted(plan["essais"], key=lambda y: (y["story"], y["essai"])):
            r = p3.resultat(rac, x)
            cout, couts = r.get("cout_usd"), r.get("couts") or {}
            sortie = rac / "juge" / plan["clones_juge"][x["id"]] / "out"
            j = bp.lit_json(sortie / "jugement.json")
            if j and j.get("head") != r.get("head_apres"):
                j = {}
            roles = [("inconnu" if couts[n] is None else couts[n]) if n in couts else "" for n in ("dev", "avis")]
            w.writerow([x["config"], x["story"], x["essai"], "inconnu" if r and cout is None else cout, *roles,
                        " ".join("inconnu" if c is None else str(c) for c in couts.get("opus", [])), r.get("passes"),
                        r.get("oracles_rc"), r.get("code"), " | ".join(r.get("incidents", [])),
                        bp.masquer(sortie / "jugement.json") if j else "", j.get("total_cost_usd"),
                        r.get("rejeux") or 0, " | ".join(r.get("incidents_precedents", [])), r.get("version_claude"),
                        " ".join(r.get("modeles", [])), " | ".join(r.get("ecarts", [])),
                        r.get("rejeux_precedents") or 0])
    for sid in plan["stories"]:
        moyennes = {}
        for cfg, essais in ((CONFIG, plan["essais"]), ("R0", plan["r0"])):
            joues = [p3.resultat(rac, x) for x in essais if x["story"] == sid]
            # R0 est pris tel quel : frugal-9-3 e2 est gardé malgré `a_rejouer` (écart 25)
            couts = [r.get("cout_usd") for r in joues if cfg == "R0" or not r.get("a_rejouer")]
            moyennes[cfg] = [c for c in couts if c is not None]
        textes = [f"{cfg} {sum(v) / len(v):.2f} $ sur {len(v)} essai(s)" if v else f"{cfg} inconnu"
                  for cfg, v in moyennes.items()]
        nous, ref = moyennes[CONFIG], moyennes["R0"]
        complet = len(nous) == len(ref) == len(bp.ESSAIS) and sum(ref)
        ratio = f", soit {sum(nous) / sum(ref):.0%} de R0" if complet else ""
        print(f"{sid} : coût moyen {', '.join(textes)}{ratio}")
    print("bilan :", bp.masquer(p))
    return p


def anonyme(texte: str, rac: Path) -> str:
    return NOMS_REVELATEURS.sub(p5.MASQUE, CHEMINS_REVELATEURS.sub(p5.MASQUE, p5.anonyme(texte, rac)))


def lecture(plan: dict, rac: Path, rejouer: bool = False) -> int:
    """lecture/livres-aveugles.md : les 12 livrés `base..livré`, hors Markdown (donc sans section Revue), sous noms
    neutres. Rien n'est écrit s'il manque un essai."""
    if p5.deja_ecrite(rac, rejouer):
        return 3
    blocs, manques = [], []
    for x in plan["r0"] + plan["essais"]:
        base = plan["stories"][x["story"]]["base"]
        head, raison = p3.livre_pret(rac, x, demande=False)
        diff = ""
        if not raison:
            rc, diff, err = bp.git(["diff", "--no-renames", "--no-ext-diff", "--no-textconv", base, head,
                                    "--", ".", ":(exclude,icase,glob)**/*.md"], p3.dossier_clone(rac, x))
            raison = f"diff impossible : {err[:200]}" if rc != 0 else None
        if raison:
            manques.append(f"{x['id']} : {raison}")
        else:
            blocs.append((x["id"], f"story {x['story']}, base {base[:12]}", diff))
    if manques:
        print("ARRÊT : essais manquants, rien n'est écrit :")
        for m in manques:
            print(" -", bp.masquer(m))
        return 3
    return p5.ecrit_aveugle(rac, "livres-aveugles.md", "livré", "L", blocs, anonyme)


# ---------------------------------------------------------------- commandes

def jouer(plan: dict, chemin, rac: Path, only: list[str] | None, rejouer: bool, sync: bool, delai: int,
          sans_oracles: bool, sans_quota: bool) -> int:
    """`run` : le budget ne couvre pas un second essai imprévu. Un essai en incident arrête la série, et un essai déjà
    payé n'est rejoué qu'avec --rejouer ; celui dont rien n'a été lancé (clone en échec) l'est une fois."""
    payes, lances = [], []
    for e in plan["essais"]:
        r = p3.resultat(rac, e)
        if r.get("a_rejouer") and bp.cout_compte(e, r) > 0 and not rejouer and (not only or e["id"] in only):
            payes.append(e["id"])
            print(f"SAUTÉ {e['id']} : en incident et déjà payé, à soumettre à Anaël (--only {e['id']} --rejouer)")
    if payes:
        only = [i for i in only or plan["ordre"] if i not in payes]
        if not only:
            return 1

    def essai(e: dict, *a, **k) -> dict:
        lances.append(e)
        return exec_essai(e, *a, sync=sync, delai=delai, **k)

    def garde_serie(rac: Path, plan: dict, **k) -> str | None:
        if lances and p3.resultat(rac, lances[-1]).get("a_rejouer"):
            return f"{lances[-1]['id']} en incident : lire son resultat.json avant de payer le suivant"
        return garde(rac, plan, **k)

    code = bp.run_plan(chemin, workers=1, only=only, rejouer=rejouer, sans_oracles=sans_oracles,
                       sans_quota=sans_quota, garde=garde_serie, joue=essai)
    return code or int(bool(payes))


def commande(cmd: str, chemin, a: list[str]) -> int:
    """Commandes de banc_p2.py sur un plan de la phase 6."""
    plan, _ = bp.charge_plan(chemin)
    rac = bp.racine(plan["phase"])
    if cmd in ("m8", "m9", "relus"):
        print(f"usage : ce plan se joue par `run`, pas `{cmd}`")
        return 64
    if cmd == "antigravity" or "--modele" in a:
        raise bp.UsageInvalide("phase 6 : le juge est celui du plan (Vibe), et aucun appel ne passe par Antigravity")
    if p3.racine_mal_placee(plan, rac):
        print("ARRÊT : BANC_P6_RACINE est dans la racine d'un banc antérieur ou dans un dépôt interdit, ou les "
              "contient ; la placer ailleurs.")
        return 64
    if cmd == "statut":
        p3.statut(plan, rac)
        return 0
    if cmd == "bilan":
        bilan(plan, rac)
        return 0
    only = bp._option(a, "--only")
    only = only.split(",") if only else None
    if cmd == "run" and "--rejouer" in a and not only:
        raise bp.UsageInvalide("phase 6 : --rejouer sans --only repaierait aussi les essais valides ; "
                               "nommer l'essai (--only <id> --rejouer)")
    sync = "--sans-sync" not in a
    with p3.cr.verrou(rac) as seul:  # un seul appelant payant à la fois : le cumul des coûts reste juste
        if not seul:
            print("ARRÊT : une autre commande de la phase 6 tourne déjà sur cette racine.")
            return 3
        p3.consigne_interrompus(plan, rac)
        if cmd == "prep":
            return p3.prep(plan, rac, sync=sync)
        if cmd in ("run", "contre-revues"):  # une spec modifiée par un essai en incident ne sert pas au suivant
            for sid in plan["stories"]:
                if (rac / "specs" / f"{sid}.md").is_file():
                    bp.prep_spec(plan, rac, sid)
        if cmd == "contre-revues":
            delai = bp._entier(a, "--delai", plan["juge"]["time_limit"])
            return p3.juger(plan, rac, only, "--rejouer" in a, delai, sync=sync)
        if cmd == "lecture":
            return lecture(plan, rac, "--rejouer" in a)
        if [sid for sid in plan["stories"] if not (rac / "specs" / f"{sid}.md").is_file()]:
            print("ARRÊT : specs absentes : lancer `prep` d'abord")
            return 3
        return jouer(plan, chemin, rac, only, "--rejouer" in a, sync, bp._entier(a, "--delai", plan["delai"]),
                     "--sans-oracles" in a, "--sans-quota" in a)
