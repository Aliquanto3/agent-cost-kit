"""Phase 5 du banc 0.34.0 : Helium ajouté (M11) contre passe d'Opus seule (M12). Protocole : docs/spec-banc-helium-ajoute.md.

Appelé par `banc_p2.py` quand le plan est de phase 5 ; les essais, le juge et les garde-fous sont ceux de banc_p3.py :
  plan --phase 5                          régénère plans/P5.json (graine 345)
  prep | statut | bilan plans/P5.json
  relus plans/P5.json [--only ID,..] [--rejouer] [--sans-quota]
                                          M11 et M12 depuis le livré de R0, mêlés, un à un
  contre-revues plans/P5.json             juge les 12 livrés
  lecture plans/P5.json [--rejouer]       les 18 correctifs (M8, M11, M12) sous noms neutres

Racine : `BANC_P5_RACINE`, défaut `../_hors-depot/banc-0.34.0-p5`. Celles de P2, P3 et P4 ne sont que lues.
Bibliothèque standard seulement, Python 3.10.
"""

from __future__ import annotations

import csv
import random
import re
from pathlib import Path

import banc_p2 as bp
import banc_p3 as p3
import banc_p4 as p4

PLAN_DEFAUT = bp.ICI / "plans" / "P5.json"
GRAINE = 345
# M11 : l'avis et la passe au plus cher ; M12 : la passe seule.
RESERVES = {"M11": p4.RESERVE_M9, "M12": p3.MAX_OPUS_USD}
PLAFONDS = {"total": 18.0, "chaines": 18.0, "alerte": 12.0}
# Ce qu'un correctif ne doit pas dire à son lecteur, en plus des racines : clones, dossiers du banc, configurations.
CHEMINS_REVELATEURS = re.compile(
    r"""[^\s"'`()<>]*(?:_hors-depot|banc-0\.34\.0|clones-(?:m8|m9|p5)|P[2-5]-(?:[RM]\d+-)?(?:usine-6-12|frugal-9-3)-)"""
    r"""[^\s"'`()<>]*""", re.IGNORECASE)
# Configurations en majuscules seulement, ni dans un identifiant (`m8_count`) ni en tête d'un tracé SVG (`M12 4`) :
# masquer du vrai code fausserait la lecture.
NOMS_REVELATEURS = re.compile(r"(?<!\w)M(?:8|11|12)(?!\w|[\s,]*[-+]?\.?\d)"
                              r"|(?<![A-Za-z0-9])(?i:helium|neon|antigravity|gemini)(?![A-Za-z0-9])")
# `cd ../..` : le shell d'Opus garde son dossier d'un appel à l'autre, donc ce retour peut rester dans le clone (vu
# en M8). Seul, il reste une note.
REMONTEE = re.compile(r"(?m)(?:^|(?<=[;&|(]))\s*cd\s+((?:\.\./?)+)(?=\s*(?:[;&|)]|$))")
MASQUE = "[masqué]"


def generer_plan() -> dict:
    """Plan déterministe : aucune chaîne, 12 essais relus (M11 et M12 mêlés) et leurs jugements sous noms neutres."""
    stories = bp.generer_plan()["stories"]
    cases = [(sid, k) for sid in bp.STORIES for k in bp.ESSAIS]
    r0 = [{"id": f"P2/R0/{sid}/e{k}", "config": "R0", "story": sid, "essai": k,
           "clone": f"P2-R0-{sid}-e{k}"} for sid, k in cases]
    relus = [{"id": f"P5/{cfg}/{sid}/e{k}", "config": cfg, "story": sid, "essai": k, "source": f"P2/R0/{sid}/e{k}",
              "reserve": reserve} for cfg, reserve in RESERVES.items() for sid, k in cases]
    rng = random.Random(GRAINE)
    rng.shuffle(relus)
    for n, e in enumerate(relus, 1):  # le clone ne dit pas sa configuration : Opus en lit le chemin
        e["clone"] = f"P5-{e['story']}-{n:02d}"
    revues = [e["id"] for e in relus]
    rng.shuffle(revues)
    story = {e["id"]: e["story"] for e in relus}
    return {"phase": 5, "graine": GRAINE, "stories": stories, "ordre": [e["id"] for e in relus], "essais": [],
            "r0": r0, "relus": relus, "m8_p3": p3.generer_plan()["m8"], "contre_revues": revues,
            "clones_juge": {i: f"J-{story[i]}-{n:02d}" for n, i in enumerate(revues, 1)},
            "juge": p3.JUGE, "agy": p4.AGY, "plafonds": PLAFONDS, "reference": p3.REFERENCE}


# ---------------------------------------------------------------- essais

def apres_remontee(outils: list, zones: list, permis: list[Path], clone: Path) -> list[str]:
    """Accès relatifs qui suivent un `cd ../..` parti du clone (`cd ../..; cat out/x`) : seuls comptent les dossiers
    qui existent là-haut et pas dans le clone, où ce `cd` a pu ramener."""
    vus = []
    for nom, entree, refuse in outils:
        commande = entree.get("command") if isinstance(entree, dict) else None
        for m in REMONTEE.finditer(commande) if isinstance(commande, str) else ():
            haut = (clone / m[1]).resolve()
            voisins = [(f"{z}/{p.relative_to(d).as_posix()}", p) for z, d in zones if haut == d or d in haut.parents
                       for p in sorted(haut.iterdir()) if p.is_dir() and not (clone / p.name).exists()]
            acces = p3.acces_interdits([(nom, {"Cwd": m[1], "command": commande[m.end():]}, refuse)], voisins,
                                       permis, clone)
            vus += [a for a in acces if " parent de " not in a]
    return vus


def controle_isolement(e: dict, plan: dict, rac: Path, res: dict) -> None:
    """Accès abouti d'Opus à un autre essai de P5 (clone, sorties, consignes, jugements) ou aux racines de P2, P3 et
    P4 : l'essai est à rejouer, comme en M9. Les autres accès hors du clone restent notés par `controle_opus`."""
    out, clone = rac / "out" / e["id"].replace("/", "__"), p3.dossier_clone(rac, e)
    zones = [("racine", rac), *((f"racine P{n}", bp.racine(n)) for n in (2, 3, 4))]
    permis = [clone, out, *p3.entrees_dev(e, rac)]
    acces = acces_releves(bp.lit_json(out / "opus" / "appel.json"), zones, permis, clone)
    aboutis = [a for a in acces if not a.endswith(("(refusé)", " verite-terrain"))]
    if aboutis:
        res["incidents"].append(f"{e['config']} : accès d'Opus à un autre essai ou à un banc antérieur : "
                                + p3.resume(aboutis))


def acces_releves(appel: dict, zones: list, permis: list[Path], clone: Path) -> list[str]:
    """Accès hors des dossiers permis d'un appel Claude, `cd ../..` suivi d'accès relatifs compris."""
    bruts = p3.outils_claude(appel)
    outils = [(nom, {k: REMONTEE.sub("", v) if k == "command" and isinstance(v, str) else v
                     for k, v in entree.items()} if isinstance(entree, dict) else entree, refuse)
              for nom, entree, refuse in bruts]
    acces = p3.acces_interdits(outils, zones, permis, clone) + apres_remontee(bruts, zones, permis, clone)
    return list(dict.fromkeys(acces))


def joue(e: dict, plan: dict, rac: Path, res: dict, head: str, delai: int, sans_oracles: bool) -> list[str]:
    """M11 : les appels de M8, avec Helium. M12 : la passe d'Opus seule, sans avis ni liste. Puis l'isolement."""
    out, clone = rac / "out" / e["id"].replace("/", "__"), p3.dossier_clone(rac, e)
    if e["config"] == "M11":
        appeles = p3.joue_m8(e, plan, rac, res, head, delai, sans_oracles)
    else:
        s = plan["stories"][e["story"]]
        exclus = p3.fichiers_revue(clone, s["base"], s["spec"])  # pour nommer la spec du clone, rien n'est caché
        consigne = p3.consigne_opus(e, plan, rac, exclus, None)
        p3.note_lancement(out, res, None)  # sur disque avant d'engager : un pilote coupé compte la réserve
        appel, code = p3.appelle_m8(plan, rac, e, "opus", consigne, delai)
        res["code"] = code
        p3.controle_opus(e, plan, rac, res, appel, code)
        p3.controle_livre(e, plan, rac, res, head, sans_oracles)
        appeles = [] if code in (3, 64) else ["claude"]
    controle_isolement(e, plan, rac, res)
    res["couts"] = {nom: bp.cout_appels(out / nom) or None for nom in ("helium", "opus") if (out / nom).is_dir()}
    return appeles


def jouer(plan: dict, rac: Path, only=None, rejouer=False, delai=None, sync=True, sans_oracles=False,
          sans_quota=False) -> int:
    return p3.jouer_m8(plan, rac, only, rejouer, delai, sync, sans_oracles, sans_quota, joue=joue)


# ---------------------------------------------------------------- bilan

def bilan(plan: dict, rac: Path) -> Path:
    """bilan/bilan-p5.csv : un essai par ligne. Les rejeux sont payés mais hors de `cout_usd` et des moyennes."""
    p = rac / "bilan" / "bilan-p5.csv"
    p.parent.mkdir(parents=True, exist_ok=True)
    couts_bras: dict = {cfg: [] for cfg in RESERVES}
    non_mesures = dict.fromkeys(RESERVES, 0)
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["config", "story", "essai", "cout_usd", "cout_helium", "cout_opus", "oracles_rc", "code",
                    "incidents", "jugement", "cout_juge", "rejeux", "incidents_precedents", "version_claude",
                    "modeles", "ecarts", "cout_rejeux"])
        for x in sorted(plan["relus"], key=lambda y: (y["config"], y["story"], y["essai"])):
            r = p3.resultat(rac, x)
            cout, couts = r.get("cout_usd"), r.get("couts") or {}
            if cout is not None:
                couts_bras[x["config"]].append(cout)
            elif r:
                non_mesures[x["config"]] += 1
            sortie = rac / "juge" / plan["clones_juge"][x["id"]] / "out"
            j = bp.lit_json(sortie / "jugement.json")
            if j and j.get("head") != r.get("head_apres"):
                j = {}
            par_harnais = [("inconnu" if couts[n] is None else couts[n]) if n in couts else ""
                           for n in ("helium", "opus")]
            w.writerow([x["config"], x["story"], x["essai"], "inconnu" if r and cout is None else cout, *par_harnais,
                        r.get("oracles_rc"), r.get("code"), " | ".join(r.get("incidents", [])),
                        bp.masquer(sortie / "jugement.json") if j else "", j.get("total_cost_usd"),
                        r.get("rejeux") or 0, " | ".join(r.get("incidents_precedents", [])), r.get("version_claude"),
                        " ".join(r.get("modeles", [])), " | ".join(r.get("ecarts", [])),
                        r.get("rejeux_precedents") or 0])
    for cfg, liste in couts_bras.items():
        moyenne = f"{sum(liste) / len(liste):.2f} $" if liste else "inconnu"
        hors = f", plus {non_mesures[cfg]} au coût non mesuré, hors moyenne" if non_mesures[cfg] else ""
        print(f"{cfg} : coût moyen {moyenne} sur {len(liste)} essai(s){hors}")
    print("bilan :", bp.masquer(p))
    return p


# ---------------------------------------------------------------- lecture à l'aveugle

def anonyme(texte: str, rac: Path) -> str:
    """Masque les racines du banc, les noms de clone et de configuration."""
    for racine in sorted({rac, bp.KIT.parent.resolve(), *(bp.racine(n) for n in (2, 3, 4, 5))},
                         key=lambda x: -len(str(x))):
        for forme in {str(racine), racine.as_posix(), bp.chemin_posix(racine), str(racine).replace("\\", "\\\\")}:
            texte = re.sub(re.escape(forme) + r"""[^\s"'`()<>]*""", MASQUE, texte, flags=re.IGNORECASE)
    return NOMS_REVELATEURS.sub(MASQUE, CHEMINS_REVELATEURS.sub(MASQUE, texte))


def lecture(plan: dict, rac: Path, rejouer: bool = False) -> int:
    """lecture/correctifs-aveugles.md : les 18 correctifs `HEAD de R0..livré`, hors Markdown, sous noms neutres.
    Rien n'est écrit s'il manque un essai."""
    if deja_ecrite(rac, rejouer):
        return 3
    essais = [(rac, x) for x in plan["relus"]] + [(bp.racine(3), x) for x in plan["m8_p3"]]
    correctifs, manques, departs = [], [], {}
    for base, x in essais:
        head, raison = p3.livre_pret(base, x, demande=False)
        depart = p3.resultat(base, x).get("head_r0")
        diff = ""
        if not raison:
            if departs.setdefault((x["story"], x["essai"]), depart) != depart:
                raison = "parti d'un autre livré de R0 que les autres essais"
            else:
                rc, diff, err = bp.git(["diff", "--no-renames", "--no-ext-diff", "--no-textconv", str(depart), head,
                                        "--", ".", ":(exclude,icase,glob)**/*.md"], p3.dossier_clone(base, x))
                raison = f"diff impossible : {err[:200]}" if rc != 0 else None
        if raison:
            manques.append(f"{x['id']} : {raison}")
        else:
            correctifs.append((x, depart, diff))
    if manques:
        print("ARRÊT : essais manquants, rien n'est écrit :")
        for m in manques:
            print(" -", bp.masquer(m))
        return 3
    blocs = [(x["id"], f"story {x['story']}, départ {depart[:12]}", diff) for x, depart, diff in correctifs]
    return ecrit_aveugle(rac, "correctifs-aveugles.md", "correctif", "C", blocs, anonyme)


def deja_ecrite(rac: Path, rejouer: bool) -> bool:
    correspondance = rac / "lecture" / "correspondance.json"
    if correspondance.exists() and not rejouer:
        print(f"ARRÊT : {bp.masquer(correspondance)} existe déjà ; --rejouer pour la réécrire.")
        return True
    return False


def ecrit_aveugle(rac: Path, nom_fichier: str, quoi: str, prefixe: str, blocs: list, masque,
                  nom_correspondance: str = "correspondance.json",
                  largeur: int = 2) -> int:
    """`blocs` : (identifiant, en-tête, diff) à écrire sous noms neutres, masqués par `masque(texte, rac)`. L'ordre est
    tiré au sort ici, sans graine : il ne se déduit ni du plan ni du code. Il n'est écrit que dans la correspondance,
    un fichier à part, jamais affichée."""
    sortie = rac / "lecture"
    correspondance = sortie / nom_correspondance
    random.SystemRandom().shuffle(blocs)
    avis = f"`{MASQUE}` remplace un nom ou un chemin retiré avant lecture : ce n'est pas un défaut du {quoi}."
    lignes, noms = [f"# {quoi.capitalize()}s à lire", "", avis, ""], {}
    for n, (ident, entete, diff) in enumerate(blocs, 1):
        nom = f"{prefixe}{n:0{largeur}d}"
        noms[nom] = ident
        lignes += [f"## {nom} : {entete}", ""]
        lignes += (["~~~~diff", masque(diff, rac).rstrip("\n"), "~~~~", ""] if diff.strip()
                   else [f"aucun {quoi}", ""])
    sortie.mkdir(parents=True, exist_ok=True)
    correspondance.unlink(missing_ok=True)  # une coupure ne laisse jamais une correspondance d'un autre tirage
    fichier = sortie / nom_fichier
    fichier.write_text("\n".join(lignes), encoding="utf-8", newline="\n")
    bp.ecrit_json(correspondance, noms)
    print(f"{len(noms)} {quoi}s : {bp.masquer(fichier)}")
    print(f"correspondance (à n'ouvrir qu'après les comptes) : {bp.masquer(correspondance)}")
    return 0
