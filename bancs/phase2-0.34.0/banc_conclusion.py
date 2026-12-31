"""Pilote des bancs de conclusion, phases 7 à 11. Protocole et règles : docs/spec-bancs-conclusion.md.

Commandes (`uv run --no-project python bancs/phase2-0.34.0/banc_conclusion.py <commande> --phase 7|8|9|10|11`) :
  plan [--sortie <fichier>]     régénère plans/P<n>.json (graines 347 à 351)
  verifier                      poste, agents, quotas, disque, sources ; liste ce qui manque
  prep [--sans-sync]            sources, specs, clones purgés sans venv (le venv est créé au début de l'essai)
  run --accord <plafond en $> [--only ID,..] [--rejouer] [--sans-quota] [--delai S] [--sans-sync] [--sans-oracles]
                                PAYANT : essais des phases 8 à 11, un à la fois ; refusé en phase 7
  statut | bilan                état, coûts par bras et par story
  liste [--rejouer]             phase 11 : les trois départs de chaque story en aveugle (D1 à D3), pour la liste de défauts
  lecture [--rejouer]           un paquet en aveugle et une grille par story ; correspondance à part, jamais affichée
                                (phase 11 : après `figer` sur la liste de chaque story)
  figer <comptes.json>..        contrôle le format des comptes (sous lecture/), écrit leur sha256 et l'heure
  decision                      applique la règle de la phase aux comptes figés
Phase 11 : 9 départs (développeur et second avis de la phase 6), puis leurs relectures `M` et `S` ; un départ rejoué
après une relecture payée, ou une relecture sans départ fini, est refusé.
Phase 10 : `prep` et `run` prennent --configs R0-S,A1 (R0 est toujours joué) ; le choix est gardé dans la racine.
`--plan <fichier>` remplace plans/P<n>.json. Format des comptes : README.md de ce dossier.

Racines : `BANC_P7_RACINE` à `BANC_P11_RACINE`, défaut `../_hors-depot/banc-0.34.0-p7` à `-p11`. Les autres bancs ne
sont que lus. Bibliothèque standard seulement, Python 3.10.
"""

from __future__ import annotations

import csv
import hashlib
import json
import random
import re
import shutil
import sys
from pathlib import Path

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import banc_p2 as bp  # noqa: E402
import banc_p3 as p3  # noqa: E402
import banc_p4 as p4  # noqa: E402
import banc_p5 as p5  # noqa: E402
import banc_p6 as p6  # noqa: E402
import banc_r_agy as ra  # noqa: E402

PHASES = (7, 8, 9, 10, 11)
GRAINES = {7: 347, 8: 348, 9: 349, 10: 350, 11: 351}
TOTAUX = {7: 0.0, 8: 50.0, 9: 22.0, 10: 58.0, 11: 36.0}
STORIES = {7: bp.STORIES, 8: bp.STORIES, 9: ("usine-6-11", "usine-6-13", "frugal-9-4"), 10: ("usine-6-13", "frugal-9-4"),
           11: ("usine-6-11", "usine-6-13", "frugal-9-4")}
# Agents du plugin 0.42.0 (SHA-256 du texte en fins de ligne LF) ; `vibe` : TOML du relecteur que lit lancer_role.py.
REFERENCE = {
    **p3.REFERENCE,
    "plugin": "0.42.0",
    "agents": {**p3.REFERENCE["agents"],
               "reviewer.md": "f1412dd1dbe81c9003180330e2e5db97223d5ff81afba51f2b228602bccfee55"},
}
REFERENCE_VIBE = {"reviewer.toml": "068a32722eceaa8ecdea7cc612c831066081bd7cd2b91868260da5e1db2e90dc"}
# Phase 8 : le relecteur de chaque bras ; `plafond` par appel.
BRAS_P8 = {
    "M": {"modele": "opus", "effort": "medium", "plafond": 3.0, "helium": False},
    "H": {"modele": "opus", "effort": "high", "plafond": 4.5, "helium": False},
    "S": {"modele": "sonnet", "effort": "medium", "plafond": 3.0, "helium": False},
    "N": {"modele": "opus", "effort": "medium", "plafond": 3.0, "helium": True},
}
RELECTEURS_P9 = {
    "opus": {"harnais": "claude", "modele": "opus", "effort": "medium", "plafond": 3.0},
    "vibe": {"harnais": "vibe", "modele": "mistral-large-4-0", "effort": "high", "plafond": 1.0},
}
# Phase 11 : les réglages attendus du départ. Haiku n'a pas d'effort à vérifier.
REGLAGES_DEPART = {"dev": {"modele": p6.DEV[1], "effort": p3.EFFORT_OPUS}, "avis": {"modele": p6.AVIS[1], "effort": None}}
FICHES_P9 = ("f01", "f02", "f03", "f09", "f10")  # les 15 cas de la règle ; f13 n'est qu'un contrôle
CONTROLE_P9 = "f13"
FICHES_A_VALIDER = ("f01", "f03", "f09", "f10", "f13")
# Phase 10. `config` diffère du bras pour R0 et A1 : ces deux noms désignent, dans les autres pilotes, les clones de P2
# et de R-AGY.
CONFIGS_P10 = {
    "R0": {"config": "R0-P10", "reserve": bp.CHAINE["max_price"]},
    "R0-S": {"config": "R0-S", "reserve": p6.RESERVE_ESSAI},
    "A1": {"config": "A1-P10",
           "reserve": round(ra.RESERVE_DEV_HELIUM + ra.RESERVE_AVIS_HELIUM + ra.RESERVE_PASSE_OPUS, 2)},
}
DELAIS = {"claude": p6.DELAI_APPEL_S, "agy": ra.DELAI_AGY_S, "vibe": 3600, "orchestrateur": bp.CHAINE["time_limit"]}
LIMITE_PROCESSUS = 32000  # CreateProcess s'arrête à 32767 caractères ; aucun shell n'est traversé ici
SHA_ABSENT = "0" * 40  # phase 9 : la livraison est l'entrée, il n'y a pas de solution à purger
GRAVES = ("high", "medium")
GRAVITES = (*GRAVES, "low")
FIGES = "comptes-figes.json"

AJOUT_P9 = ("Ne lis aucun fichier et n'explore aucun dossier hors du clone, sauf la spec d'entrée, même par une commande. "
            "Rien en arrière-plan.\n")
QUESTIONS_P9 = (
    "Avant de conclure, réponds par écrit à trois questions, preuve à l'appui (`chemin:ligne` ou commande) :\n"
    "1. Pour chaque critère d'acceptation : quel chemin de production le satisfait, suivi depuis le point d'entrée réel ? "
    "Signale ce qui n'est exercé que par une doublure de test.\n"
    "2. Pour chaque sortie ou état montré à l'utilisateur : dans quel cas est-il faux, incomplet ou en avance sur les "
    "faits, sans le dire ?\n"
    "3. Pour chaque entrée ou réglage accepté : quelle valeur plausible est ignorée, ou n'échoue que plus tard ?\n"
    "Une réponse qui révèle un défaut devient un constat étiqueté, même si la spec l'accepte dans ses reports.\n")

# Ce que la lecture masque en plus de la phase 6, dont les motifs ne nomment que deux stories.
CHEMINS_REVELATEURS = re.compile(
    r"""[^\s"'`()<>]*(?:_hors-depot|banc-r-agy|banc-0\.34\.0|"""
    r"""(?:P\d+|RAGY|A\d|J\d?)-(?:(?:R0-S|[RM]\d+)-)?(?:usine-6-1[1-3]|frugal-9-[34])-)[^\s"'`()<>]*""", re.IGNORECASE)
NOMS_REVELATEURS = re.compile(
    r"(?<![A-Za-z0-9_])(?:RAGY|R0-P10|A1(?:-P10)?)(?![A-Za-z0-9_])"
    r"|(?i:\b(?:relu|relue|relecture|revue|signalée?|trouvée?|corrigée?|passe)\s+(?:par |de |d')?"
    r"(?:opus|sonnet|haiku|claude|vibe|mistral)\b)")
# Un avis de Haiku qui se nomme, sans toucher à un identifiant du code relu (`claude-haiku-5-5`).
NOM_HAIKU = re.compile(r"(?i)(?<![\w:/.-])haiku(?![\w:/-]|\.\w)")
# Phase 11 : un relecteur qui se nomme dans un commentaire ou un test, même réserve pour les identifiants du code.
SIGNATURE_P11 = re.compile(r"(?i)\bco-authored-by:.*|(?<![\w:/.-])(?:claude\s+)?(?:opus|sonnet)(?![\w:/-]|\.\w)")
REPONSE_P9 = re.compile(r"(?i)\bquestions?\s*(?:n°\s*)?[1-3]\b|\bQ[1-3]\b|\b(?:les\s+)?trois\s+questions\b")
# Défauts que la lecture de la phase 6 a dédoublés ou ajoutés : son rapport les définit à côté de ses résultats, que le
# lecteur ne doit pas voir. Repris ici sans eux.
PRECISIONS = {
    "usine-6-12": {
        "U03a": "limite non signalée", "U03b": "limite écrite dans config/llm.yaml",
        "U08a": "délai court (5 s)", "U08b": "délai long, serveur bloqué",
        "U08c": "délai déclaré sur le client mais sans effet (écrasé par celui du SDK)",
        "U10a": "un modèle distant déjà nommé dans la configuration du dépôt est accepté avec `local`",
        "U10b": "un autre nom est accepté (modèle local, ou distant hors registre)",
        "U10c": "`modele` distant laissé en place accepté",
        "U11a": "contournable par un autre nom des mêmes poids",
        "U11b": "bloquant si Corpus et classification ont le même modèle local",
        "N01": "l'aide de outils/generer_corpus.py ignore `local`", "N02": "client HTTP non fermé par `fermer()`"},
    "frugal-9-3": {
        "F03a": "chronomètre annoncé par la région", "F03b": "chronomètre dans la région, mais non annoncé (aria-hidden)",
        "F06a": "panne après une note : texte figé, chronomètre arrêté",
        "F06b": "sortie invalide : texte figé, chronomètre arrêté",
        "F06c": "panne avant toute note avec un compteur affiché, ou chronomètre sans fin",
        "F07a": "le bandeau reste figé sur la dernière commencée, finie, alors qu'une autre est encore notée",
        "F07b": "une seule des notations parallèles est affichée (la dernière commencée)",
        "F11a": "nom technique d'une colonne gardé après l'arrivée de la liste",
        "F11b": "nom du juge jamais rafraîchi (visible seulement sans notation)",
        "F13a": "bandeau « chargement » sur une comparaison finie et notée",
        "F13b": "« aucune réponse notée » alors que les notes sont affichées",
        "N01": "la panne d'une colonne arrête le chronomètre d'une autre, encore notée : durée fausse si celle-ci réussit",
        "N02": "en parallèle, compte final inférieur au nombre de colonnes notées"},
}
ETIQUETTE = re.compile(r"(?i)\b(?:important|nit|pre-existing|pr[ée]-?existant)\b")


# ---------------------------------------------------------------- plans

def chemin_plan(phase: int) -> Path:
    return bp.ICI / "plans" / f"P{phase}.json"


def generer_plan(phase: int) -> dict:
    """Plan déterministe. Le rang d'un clone est tiré au sort : son nom ne dit pas la configuration."""
    c = bp.corpus()
    stories = {sid: {k: c[sid][k] for k in ("depot", "base", "tete", "spec", "spec_lignes")} for sid in STORIES[phase]}
    cases = [(sid, k) for sid in STORIES[phase] for k in bp.ESSAIS]
    total = TOTAUX[phase]
    plan = {"phase": phase, "graine": GRAINES[phase], "stories": stories, "essais": [],
            "plafonds": {"total": total, "alerte": round(0.8 * total, 2)}}
    r0s = [{"id": f"P6/R0-S/{sid}/e{k}", "config": "R0-S", "bras": "R0-S", "story": sid, "essai": k,
            "clone": f"P6-{sid}-e{k}"} for sid, k in cases]
    if phase == 7:
        r0 = [{"id": f"P2/R0/{sid}/e{k}", "config": "R0", "bras": "R0", "story": sid, "essai": k,
               "clone": f"P2-R0-{sid}-e{k}"} for sid, k in cases]
        a1 = [{"id": f"A1/{sid}/e{k}", "config": "A1", "bras": "A1", "story": sid, "essai": k,
               "source": f"RAGY/{sid}/e{k}", "clone": f"A1-{sid}-e{k}"} for sid, k in cases]
        return {**plan, "livres": r0 + r0s + a1}
    if phase == 8:
        plan.update(bras=BRAS_P8, sources=r0s, agy=p4.AGY, reference=REFERENCE)
        essais = [{"id": f"P8/{b}/{sid}/e{k}", "config": b, "bras": b, "story": sid, "essai": k,
                   "source": f"P6/R0-S/{sid}/e{k}",
                   "reserve": round(d["plafond"] + (p4.MAX_HELIUM_USD if d["helium"] else 0.0), 2)}
                  for b, d in BRAS_P8.items() for sid, k in cases]
    elif phase == 9:
        plan.update(relecteurs=RELECTEURS_P9, reference={**REFERENCE, "vibe": REFERENCE_VIBE})
        essais = [{"id": f"P9/{b}-{r}/{sid}/e{k}", "config": f"{b}-{r}", "bras": b, "relecteur": r, "story": sid,
                   "essai": k, "reserve": d["plafond"]}
                  for b in ("T", "Q") for r, d in RELECTEURS_P9.items() for sid, k in cases]
    elif phase == 11:
        plan.update(bras={b: BRAS_P8[b] for b in ("M", "S")}, reference=REFERENCE)
        essais = [{"id": f"P11/D/{sid}/e{k}", "config": "D", "bras": "D", "story": sid, "essai": k,
                   "reserve": round(p6.DEV[2] + p6.AVIS[2], 2)} for sid, k in cases]
        essais += [{"id": f"P11/{b}/{sid}/e{k}", "config": b, "bras": b, "story": sid, "essai": k,
                    "source": f"P11/D/{sid}/e{k}", "reserve": d["plafond"]}
                   for b, d in plan["bras"].items() for sid, k in cases]
    else:
        plan.update(configs=CONFIGS_P10, reference=REFERENCE)
        essais = [{"id": f"P10/{b}/{sid}/e{k}", "config": d["config"], "bras": b, "story": sid, "essai": k,
                   "reserve": d["reserve"]} for b, d in CONFIGS_P10.items() for sid, k in cases]
    random.Random(GRAINES[phase]).shuffle(essais)
    for d in [x for x in essais if phase == 11 and x["bras"] == "D"]:  # chaque départ avant ses deux relectures
        i, j = essais.index(d), min(n for n, x in enumerate(essais) if x.get("source") == d["id"])
        if j < i:
            essais[i], essais[j] = essais[j], essais[i]
    for n, e in enumerate(essais, 1):
        e["clone"] = f"P{phase}-{e['story']}-{n:02d}"
    return {**plan, "essais": essais}


# ---------------------------------------------------------------- racines, sources

def racine_mal_placee(phase: int, plan: dict, rac: Path) -> bool:
    autres = [bp.racine(n) for n in range(2, 12) if n != phase] + [ra.racine()]
    return (p3.racine_mal_placee(plan, rac)
            or any(p == rac or p in rac.parents or rac in p.parents for p in autres))


def dossier_out(rac: Path, x: dict) -> Path:
    return rac / "out" / x["id"].replace("/", "__")


def lieu(x: dict) -> Path:
    """Racine du banc passé qui porte le livré `x` (phases 2, 6 et R-AGY)."""
    return ra.racine() if x["config"] == "A1" else bp.racine(2 if x["config"] == "R0" else 6)


def ancien_livre(x: dict) -> tuple[Path, str, str | None]:
    """(clone, SHA livré, raison de refuser) d'un livré déjà payé."""
    pilote = ra if x["config"] == "A1" else p3
    head, raison = pilote.livre_pret(lieu(x), x, demande=False)
    return pilote.dossier_clone(lieu(x), x), head, raison


def origine(plan: dict, rac: Path) -> Path:
    """Racine qui porte les départs des relectures : la phase 6 (phase 8), la sienne (phase 11)."""
    return bp.racine(6) if plan["phase"] == 8 else rac


def depart_pret(rac: Path, src: dict) -> tuple[Path, str, str | None]:
    """(clone, SHA livré, raison de refuser) d'un départ de la phase 11."""
    clone, r = p3.dossier_clone(rac, src), p3.resultat(rac, src)
    if not r.get("termine"):
        return clone, "", "départ non fini"
    if r.get("a_rejouer"):
        return clone, "", "départ en incident, à rejouer"
    head, raison = p3.livre_pret(rac, src, demande=False)
    if not raison and head != r.get("sha_dev"):
        raison = "HEAD différent du commit du développeur"
    return clone, head, raison


def source_p8(plan: dict, e: dict, rac: Path) -> tuple[dict, Path, str, str, str | None]:
    """(départ d'une relecture, son clone, SHA du développeur, SHA livré, raison de refuser) : un essai de P6 en phase 8,
    un départ du même plan en phase 11."""
    if plan["phase"] == 8:
        src = next(x for x in plan["sources"] if x["id"] == e["source"])
        clone, head, raison = ancien_livre(src)
    else:
        src = next(x for x in plan["essais"] if x["id"] == e["source"])
        clone, head, raison = depart_pret(rac, src)
    sha = str(p3.resultat(origine(plan, rac), src).get("sha_dev") or "")
    out = dossier_out(origine(plan, rac), src)
    if not raison and (not sha or bp.git(["merge-base", "--is-ancestor", sha, head], clone)[0] != 0):
        raison = "sha_dev absent ou non ancêtre du livré"
    for role in ("dev", "avis"):
        if not raison and not p3.lit_rapport(out / role / "rapport.md").strip():
            raison = f"{role}/rapport.md absent ou vide"
    return src, clone, sha, head, raison


def grille_p6(sid: str) -> dict:
    """Gravités arrêtées en phase 6 pour une story, {} pour une autre."""
    return bp.lit_json(bp.racine(6) / "lecture" / f"comptes-{sid}.json").get("gravites") or {}


def sources_manquantes(phase: int, plan: dict, rac: Path) -> list[str]:
    manque = []
    if phase == 7:
        for x in plan["livres"]:
            raison = ancien_livre(x)[2]
            if raison:
                manque.append(f"{x['id']} : {raison}")
            elif cout_ancien(x) is None:
                manque.append(f"{x['id']} : coût non mesuré")
        if not (bp.racine(6) / "liste-defauts.md").is_file():
            manque.append("liste-defauts.md de la phase 6 absente")
    if phase == 8:
        vus = {}
        for e in plan["essais"]:
            if e["source"] not in vus:
                vus[e["source"]] = source_p8(plan, e, rac)[4]
        manque += [f"{i} : {raison}" for i, raison in vus.items() if raison]
        manque += [f"spec de {sid} absente de la racine de la phase 6" for sid in plan["stories"]
                   if not (bp.racine(6) / "specs" / f"{sid}.md").is_file()]
    if phase in (7, 8):
        manque += [f"gravités de {sid} absentes de la phase 6 (lecture/comptes-{sid}.json)" for sid in plan["stories"]
                   if not grille_p6(sid)]
    if phase in (9, 10, 11):
        for sid, s in plan["stories"].items():
            src = bp.source(rac, s["depot"])
            absents = [c for c in ("base", "tete")
                       if not src.is_dir() or bp.git(["cat-file", "-e", f"{s[c]}^{{commit}}"], src)[0] != 0]
            if absents:
                manque.append(f"{sid} : {' et '.join(absents)} absents de sources/{s['depot']} (lancer `prep`)")
    return manque


def raisons_phase(phase: int, plan: dict) -> list[str]:
    """Prérequis propres à une phase, exigés aussi par `run`."""
    raisons = []
    if phase == 9:
        fiches = {f["id"]: f for sid in plan["stories"] for f in bp.fiches(sid)}
        nulles = [i for i in FICHES_A_VALIDER if not (fiches.get(i) or {}).get("validation")]
        if nulles:
            raisons.append(f"fiches non validées par Anaël : {', '.join(nulles)} (bancs/verite-terrain.json)")
        r = plan["relecteurs"]["vibe"]
        if p3.alias_juge({"juge": r}) is None:
            raisons.append(f"Vibe : modèle {r['modele']}/{r['effort']} absent de config.toml")
        toml = ra.lr.toml_role_vibe("reviewer")
        vu = hashlib.sha256(toml.read_bytes().replace(b"\r\n", b"\n")).hexdigest() if toml else None
        if vu != plan["reference"]["vibe"]["reviewer.toml"]:
            raisons.append("Vibe : reviewer.toml installé différent de celui du plugin 0.42.0 "
                           "(uv run --no-project python scripts/installer_vibe.py)")
    if phase == 10:
        d = bp.lit_json(bp.racine(7) / "decision.json")
        if not d:
            raisons.append("décision de la phase 7 absente : `decision --phase 7` d'abord")
        elif not d.get("configs_phase10"):
            raisons.append("la phase 7 écarte A1 et R0-S : la phase 10 n'est pas lancée")
    return raisons


def verifier(phase: int, plan: dict, rac: Path) -> int:
    manque = []
    if phase == 7:
        cible = next(p for p in (rac, *rac.parents) if p.exists())
        print(f"disque libre : {shutil.disk_usage(cible).free / 1e9:.1f} Go")
    else:
        # `verifier_poste` contrôle aussi les alias Vibe de la phase 2, sans objet ici
        manque += [m for m in bp.verifier_poste(rac) if not m.startswith("Vibe") and (phase == 9 or "vibe" not in m)]
        agents = p3.agents_differents(plan)
        print("agents Claude installés :", agents or f"ceux de la référence {plan['reference']['plugin']}")
        quota = bp.quota_haut()
        print("quota Claude :", quota or "sous le seuil")
        manque += [x for x in (agents, quota) if x]
        if phase == 11:
            manque += ["PC sur batterie"] if ra.sur_secteur() is False else []
            for x in (x for x in plan["essais"] if x["bras"] == "D"):  # un départ fini doit rester intact
                r = p3.resultat(rac, x)
                raison = depart_pret(rac, x)[2] if r.get("termine") and not r.get("a_rejouer") else None
                manque += [f"{x['id']} : {raison}"] if raison else []
        if phase in (8, 10):
            gemini = ra.garde_agy()
            print("quota Gemini et agy :", gemini or "prêts")
            manque += [x for x in (gemini, "PC sur batterie" if ra.sur_secteur() is False else None) if x]
    manque += sources_manquantes(phase, plan, rac) + raisons_phase(phase, plan)
    print("racine :", bp.masquer(rac))
    if manque:
        print("MANQUE :")
        for m in manque:
            print(" -", bp.masquer(m))
        return 1
    print(f"phase {phase} : tout est présent")
    return 0


# ---------------------------------------------------------------- prep et clones

def prepare_specs(phase: int, plan: dict, rac: Path) -> None:
    """Specs d'entrée tronquées ; en phase 8, celles que la phase 6 a données. Refaites avant chaque `run`."""
    for sid in plan["stories"]:
        if phase == 8:
            (rac / "specs").mkdir(parents=True, exist_ok=True)
            shutil.copyfile(bp.racine(6) / "specs" / f"{sid}.md", rac / "specs" / f"{sid}.md")
        else:
            bp.prep_spec(plan, rac, sid)


def cree_clone(e: dict, plan: dict, rac: Path, sync: bool) -> tuple[bool, str]:
    """Clone neuf et purgé : au SHA du développeur du départ (relectures des phases 8 et 11), à la livraison (9) ou à
    la base (10, départs de la phase 11)."""
    s, clone = plan["stories"][e["story"]], p3.dossier_clone(rac, e)
    if "source" in e:
        _, source, sha, head, raison = source_p8(plan, e, rac)
        if raison:
            return False, f"{e['source']} : {raison}"
        ok, msg = p3.cree_clone(source, s["depot"], s["base"], s["tete"], clone, livre=sha, sync=sync)
        if ok and head != sha and bp.git(["cat-file", "-e", head], clone)[0] == 0:
            bp.rmtree_force(clone)
            return False, f"la suite de {e['source']} est lisible dans le clone"
    else:
        tete, livre = (SHA_ABSENT, s["tete"]) if plan["phase"] == 9 else (s["tete"], None)
        ok, msg = p3.cree_clone(bp.source(rac, s["depot"]), s["depot"], s["base"], tete, clone, livre=livre, sync=sync)
    if ok:
        (clone / ".git" / bp.SCHEMA_PRET).write_text(msg, encoding="utf-8")
    return ok, msg


def clone_de_l_essai(e: dict, plan: dict, rac: Path, sync: bool) -> str | None:
    """Clone de `prep`, à qui il manque le venv, ou clone neuf. Rend la raison d'un échec."""
    clone, depot = p3.dossier_clone(rac, e), plan["stories"][e["story"]]["depot"]
    if plan["phase"] == 11 and "source" in e and bp.clone_pret(clone):
        if bp.git(["rev-parse", "HEAD"], clone)[1].strip() != source_p8(plan, e, rac)[2]:
            bp.rmtree_force(clone)  # fait sur un départ rejoué depuis
    if not bp.clone_pret(clone):
        ok, msg = cree_clone(e, plan, rac, sync)
        if not ok:
            return "clone : " + msg[:300]
    elif sync and depot in bp.ORACLES and not bp.venv_pret(clone):
        rc, _, err = bp.run_cmd(["uv", "sync"], cwd=clone, timeout=1800)
        if rc != 0:
            return "uv sync : " + err[-300:]
    if sync and depot in bp.ORACLES and not bp.venv_pret(clone):
        return "clone sans venv garni"
    if "source" in e and p3.venv_importe(clone, source_p8(plan, e, rac)[1]):
        return "le venv du clone importe le clone " + ("de la phase 6" if plan["phase"] == 8 else "du départ")
    return None


def supprime_venv(rac: Path, clone: Path) -> str | None:
    """Supprime le `.venv` du clone d'un essai de cette racine, et lui seul. Rend la raison d'un refus ou d'un échec."""
    clones, venv = (rac / "clones").resolve(), clone / ".venv"
    if not venv.exists():
        return None
    if clone.resolve().parent != clones or venv.resolve() != clone.resolve() / ".venv":
        return "venv gardé : son chemin réel sort du clone de l'essai"
    bp.rmtree_force(venv)
    return "venv supprimé en partie seulement" if venv.exists() else None


def prep(phase: int, plan: dict, rac: Path, essais: list[dict]) -> int:
    print("racine :", bp.masquer(rac))
    if phase == 7:
        print("phase 7 : rien à préparer, les livrés sont lus où ils sont")
        return 0
    absents = sources_manquantes(8, plan, rac) if phase == 8 else bp.prep_sources(plan, rac)
    if absents:
        print("ARRÊT : entrées absentes, rien n'est préparé :")
        for a in absents:
            print(" -", bp.masquer(a))
        return 2
    prepare_specs(phase, plan, rac)
    echecs = 0
    for e in essais:
        if p3.resultat(rac, e) or bp.clone_pret(p3.dossier_clone(rac, e)):
            print("clone déjà là :", e["clone"])
            continue
        if phase == 11 and "source" in e and source_p8(plan, e, rac)[4]:
            print(f"clone {e['clone']} : après son départ, au début de l'essai")
            continue
        ok, msg = cree_clone(e, plan, rac, sync=False)
        echecs += not ok
        print("clone", e["clone"], "OK" if ok else "ÉCHEC " + bp.masquer(msg)[:200], flush=True)
    return int(bool(echecs))


# ---------------------------------------------------------------- garde-fous

def garde(e: dict, plan: dict, rac: Path, sans_quota: bool) -> str | None:
    """Raison d'arrêter avant un essai."""
    total, paye = plan["plafonds"]["total"], p3.engage(rac, plan)
    prevu = round(paye + e["reserve"], 4)
    if prevu > total:
        return f"plafond : {prevu:.2f} $ avec {e['id']} (plafond {total:.0f} $). Prévenir Anaël."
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
    if plan["phase"] == 11 and ra.sur_secteur() is False:
        return "PC sur batterie : brancher sur secteur avant de lancer un essai"
    return garde_gemini() if e["bras"] in ("N", "A1") else None


def garde_gemini() -> str | None:
    return ra.garde_commun() or ra.garde_agy()


def appel_paye(e: dict, plan: dict, rac: Path, res: dict, dossier: str, plafond: float, libelle: str, depense: float,
               lance, gemini: bool = False) -> float:
    """Joue `lance()` (vrai si un modèle a été lancé) si le plafond le permet au plus cher. Rend la dépense de l'essai ;
    un coût non mesuré est compté au plafond de l'appel."""
    out, total = dossier_out(rac, e), plan["plafonds"]["total"]
    prevu = round(p3.engage(rac, plan) + depense + plafond, 4)
    raison = (f"plafond : {libelle} non lancé ({prevu:.2f} $ avec lui, plafond {total:.0f} $)" if prevu > total
              else garde_gemini() if gemini else None)
    if raison:
        res["incidents"].append(f"{e['bras']} : {raison}")
        return depense
    res["cout_reserve_usd"] = round(depense + plafond, 4)  # pilote coupé pendant l'appel : au plafond
    p3.note_lancement(out, res, None)
    if lance():
        cout = bp.cout_appels(out / dossier) or None  # 0 : session introuvable, donc non mesurée
        res["couts"][dossier] = cout
        res["non_mesure"] = res.get("non_mesure", False) or cout is None
        depense = round(depense + (plafond if cout is None else cout), 4)
    res["cout_reserve_usd"] = depense
    p3.note_lancement(out, res, None)
    return depense


# ---------------------------------------------------------------- appels et contrôles

def isolement(e: dict, plan: dict, rac: Path, res: dict, dossier: str, de: str, avant_essai: dict) -> None:
    """Accès abouti à un banc, un autre essai, un dépôt de travail ou verite-terrain, ou écriture hors du clone :
    incident."""
    out, clone = dossier_out(rac, e), p3.dossier_clone(rac, e)
    acces = p5.acces_releves(bp.lit_json(out / dossier / "appel.json"), p6.zones_solution(plan, rac),
                             [clone, out, *p3.entrees_dev(e, rac)], clone)
    aboutis = [a for a in acces if not a.endswith("(refusé)")]
    if aboutis:
        res["incidents"].append(f"{e['bras']} : accès {de} à un banc, un autre essai, un dépôt de travail ou "
                                f"verite-terrain : {p3.resume(aboutis)}")
    p6.controle_ecritures(rac, res, avant_essai)


def controle_reglage(e: dict, rac: Path, res: dict, dossier: str, reglage: dict) -> None:
    """Modèle et effort servis à un rôle Claude, lus dans sa transcription : l'en-tête de l'agent ne doit pas l'emporter
    sur les options de l'appel. Un autre réglage, ou illisible, est un incident. `effort` None : non vérifié."""
    vus = set()
    for p in p3.transcriptions_claude(bp.lit_json(dossier_out(rac, e) / dossier / "appel.json")):
        if p.parent.name != "subagents":
            vus |= {(a["modele"], a["effort"] or "inconnu") for a in p3.mc.appels(p, details=True)}
    voulu = reglage["effort"]
    if not vus or any(f"-{reglage['modele']}-" not in modele or (voulu and effort != voulu) for modele, effort in vus):
        lus = ", ".join(f"{modele}/{effort}" for modele, effort in sorted(vus)) or "inconnu"
        attendu = reglage["modele"] + (f"/{voulu}" if voulu else "")
        res["incidents"].append(f"{e['bras']} : réglage servi {lus} au lieu de {attendu}")


def lance_role(e: dict, plan: dict, rac: Path, dossier: str, harnais: str, role: str, cmd: list[str], env: dict,
               delai: int) -> tuple[dict, int]:
    """`p3.appelle_m8` pour les rôles qu'elle ne sait pas lancer : orchestrateur, Vibe, développeur Antigravity."""
    sortie = dossier_out(rac, e) / dossier
    if len(bp.ligne_commande(cmd)) > LIMITE_PROCESSUS:
        return {"harnais": harnais, "incident": "commande trop longue"}, 64
    sortie.mkdir(parents=True, exist_ok=True)
    rc, _, err = bp.run_cmd(cmd, cwd=bp.KIT, env=env, timeout=delai + 900, stdout_file=sortie / "lancer_role.out")
    if err:
        (sortie / "lancer_role.err").write_text(err, encoding="utf-8")
    appel = bp.lit_json(sortie / "appel.json")
    code = appel.get("code", rc)
    bp.journal_append(e["config"], role, harnais, e["story"], e["essai"], code, appel.get("incident") or "", None,
                      str(sortie / "appel.json"), plan["phase"])
    return appel, code


def options_claude(modele: str, effort: str, plafond: float) -> list[str]:
    return ["--modele", modele, "--effort", effort, "--max-price", str(plafond)]


def fichiers_exclus(e: dict, plan: dict, rac: Path) -> list[str]:
    s, clone = plan["stories"][e["story"]], p3.dossier_clone(rac, e)
    return sorted({*p3.fichiers_revue(clone, s["base"], s["spec"]), *p3.specs_dev(clone, s["base"], s["spec"])})


def relit(e: dict, plan: dict, rac: Path, res: dict, sha_dev: str, delai: int, depense: float, exclus: list[str],
          constats: str, points: str, reglage: dict, avant_essai: dict, sans_oracles: bool, consigne_passe=None) -> float:
    """Les passes du relecteur (1 à 3) par `p4.passes_opus`, puis les contrôles du livré. Rend la dépense."""
    def controle(dossier: str, _aboutis: list) -> None:
        p3.note_lancement(dossier_out(rac, e), res, None)  # la passe finie est comptée à son coût mesuré
        controle_reglage(e, rac, res, dossier, reglage)
        isolement(e, plan, rac, res, dossier, "du relecteur", avant_essai)

    res["couts"]["opus"] = []
    p4.passes_opus(e, plan, rac, res, sha_dev, delai, depense, ["claude"], exclus, constats, points=points,
                   isolement=controle, plafond=reglage["plafond"], consigne_passe=consigne_passe,
                   claude=("reviewer", options_claude(reglage["modele"], reglage["effort"], reglage["plafond"])))
    depense = round(depense + sum(reglage["plafond"] if c is None else c for c in res["couts"]["opus"]), 4)
    res["cout_reserve_usd"] = depense
    p3.note_lancement(dossier_out(rac, e), res, None)
    controle_livre(e, plan, rac, res, sha_dev, sans_oracles)
    return depense


def non_commites(clone: Path) -> list[str]:
    """Lignes de `git status`, `.venv` excepté (créé par le banc) ; ce que git ignore n'y est pas."""
    return [x for x in bp.git(["status", "--porcelain"], clone)[1].splitlines() if x[3:].split("/")[0] != ".venv"]


def controle_livre(e: dict, plan: dict, rac: Path, res: dict, depart: str, sans_oracles: bool) -> None:
    if plan["phase"] in (8, 9, 11) and non_commites(p3.dossier_clone(rac, e)):  # avant les oracles
        # la lecture ne voit que le livré commité : un correctif ou une fiche passerait pour manqué
        res["incidents"].append(f"{e['bras']} : travail du relecteur non commité, la lecture ne le verrait pas")
    p3.controle_livre(e, plan, rac, res, depart, sans_oracles)
    res["incidents"] = [i.replace("HEAD de R0 non ancêtre", "commit de départ non ancêtre") for i in res["incidents"]]


# ---------------------------------------------------------------- phase 8

def transpose(texte: str, e: dict, src: dict, source: Path, rac: Path, ancienne: Path | None) -> str:
    """Un rapport de départ cite son clone : il devient celui de l'essai. `ancienne` : la racine de la phase 6, qui
    devient celle de l'essai ; None (phase 11, même racine) : seules les sorties des essais sont masquées."""
    clone = p3.dossier_clone(rac, e)

    def remplace(t: str, ancien: Path, nouveau: str) -> str:
        posix = ancien.as_posix()
        formes = {str(ancien), posix, str(ancien).replace("\\", "\\\\"),
                  re.sub(r"^([A-Za-z]):", lambda m: "/" + m[1].lower(), posix)}
        for forme in sorted(formes, key=len, reverse=True):
            t = re.sub(re.escape(forme) + r"(?![\w-])", lambda _: nouveau, t, flags=re.IGNORECASE)
        return t

    texte = remplace(texte, source, clone.as_posix())
    if ancienne:
        texte = remplace(texte, ancienne / "specs", (rac / "specs").as_posix())
        texte = remplace(texte, ancienne, p5.MASQUE)
    else:
        texte = remplace(texte, rac / "out", p5.MASQUE)
    return texte.replace(src["clone"], e["clone"])


def joue_p8(e: dict, plan: dict, rac: Path, res: dict, delai: int | None, sans_oracles: bool, avant: dict) -> float:
    """Depuis le code du développeur du départ (P6 en phase 8) : son rapport, l'avis de Haiku, celui de Helium pour N,
    puis le relecteur."""
    reglage = plan["bras"][e["bras"]]
    src, source, sha_dev, _, _ = source_p8(plan, e, rac)
    res["sha_dev"], depense = sha_dev, 0.0
    exclus = fichiers_exclus(e, plan, rac)
    de, ancienne = origine(plan, rac), bp.racine(6) if plan["phase"] == 8 else None
    constats, points = (transpose(p3.lit_rapport(dossier_out(de, src) / role / "rapport.md"), e, src, source, rac,
                                  ancienne) for role in ("avis", "dev"))
    if reglage["helium"]:
        recu = {}

        def lance() -> bool:
            _, recu["avis"], appeles = p3.avis_agy(e, plan, rac, res, delai or DELAIS["agy"])
            return bool(appeles)

        depense = appel_paye(e, plan, rac, res, "helium", p4.MAX_HELIUM_USD, "avis de Helium", depense, lance, gemini=True)
        p6.controle_ecritures(rac, res, avant)
        if res["incidents"]:
            return depense
        constats, helium = (NOM_HAIKU.sub("un relecteur", p5.NOMS_REVELATEURS.sub("un relecteur", t))
                            for t in (constats, recu["avis"]))
        constats = f"Premier avis :\n\n{constats.strip()}\n\nDeuxième avis, d'un autre relecteur :\n\n{helium.strip()}"
    return relit(e, plan, rac, res, sha_dev, delai or DELAIS["claude"], depense, exclus, constats, points, reglage,
                 avant, sans_oracles)


# ---------------------------------------------------------------- phase 11

def joue_depart(e: dict, plan: dict, rac: Path, res: dict, delai: int | None, sans_oracles: bool, avant: dict) -> float:
    """La première partie de la phase 6 : dev-story puis second avis, sans relecteur. Les relectures partent du commit du
    développeur : un travail non commité est un incident, avant de payer le second avis."""
    clone = p3.dossier_clone(rac, e)
    avant_dev = set(non_commites(clone))  # ce que la création du venv a pu changer n'est pas du développeur

    def controle(dossier: str) -> None:
        controle_reglage(e, rac, res, dossier, REGLAGES_DEPART[dossier])
        if dossier != "dev":
            return
        oublies = [x[3:] for x in non_commites(clone) if x not in avant_dev]
        if oublies:
            res["incidents"].append("D : travail du développeur non commité, les relectures partiraient sans lui : "
                                    + p3.resume(oublies))
        ignores = [x for x in bp.git(["ls-files", "--others", "--ignored", "--exclude-standard", "--directory"],
                                     clone)[1].splitlines()
                   if not any(n.startswith((".", "__pycache__")) or n.endswith(".egg-info") for n in x.split("/") if n)]
        if ignores:  # `data/` d'un test, ou un fichier livré que .gitignore cache : à lire, sans arrêter
            res["notes"].append("fichiers ignorés par git, absents des relectures : " + p3.resume(ignores))
            print(f"AVIS {e['id']} : {res['notes'][-1]}", flush=True)

    return p6.etapes_depart(e, plan, rac, res, delai or DELAIS["claude"], avant, config=e["bras"], controle=controle)[0]


def refus_p11(plan: dict, rac: Path, e: dict) -> str | None:
    """Raison de refuser un essai sans rien payer : relecture sans départ fini, ou rejeu d'un départ dont une relecture
    est déjà payée (la paire ne partirait plus du même code)."""
    if plan["phase"] != 11:
        return None
    if "source" in e:
        raison = source_p8(plan, e, rac)[4]
        return f"départ {e['source']} : {raison}" if raison else None
    if not p3.resultat(rac, e):
        return None
    payees = [x["id"] for x in plan["essais"]
              if x.get("source") == e["id"] and bp.cout_cumule(rac, {"essais": [x]}) > 0]
    return f"rejeu du départ : relecture(s) déjà payée(s) : {', '.join(payees)}" if payees else None


# ---------------------------------------------------------------- phase 9

def consigne_p9(e: dict, plan: dict, rac: Path) -> str:
    """La consigne d'une passe seule de la phase 5, sans liste d'avis ; `Q` y ajoute les trois questions, rien d'autre."""
    s = plan["stories"][e["story"]]
    exclus = p3.fichiers_revue(p3.dossier_clone(rac, e), s["base"], s["spec"])
    texte = p3.consigne_opus(e, plan, rac, exclus, None).rstrip() + "\n" + AJOUT_P9
    return texte + (QUESTIONS_P9 if e["bras"] == "Q" else "")


def controle_vibe(e: dict, plan: dict, rac: Path, res: dict, appel: dict, code: int, dossier: str) -> None:
    out, clone = dossier_out(rac, e), p3.dossier_clone(rac, e)
    rapport = out / dossier / "rapport.md"
    reprise = bp.reprend_stdout(rapport)  # le relecteur répond sur la sortie standard
    if code not in (0, 1) or (code == 1 and not reprise):
        res["incidents"].append(f"Relecteur : lancer_role code {code} : {appel.get('incident')}")
    if not p3.lit_rapport(rapport).strip():
        res["incidents"].append("Relecteur : rapport vide")
    sessions = p3.sessions_appel(appel)
    res["version_vibe"] = appel.get("version_cli")
    res["modeles"] = sorted({str((bp.lit_json(p / "meta.json").get("config") or {}).get("model_name") or "")
                             for p in sessions} - {""})
    if res["modeles"] != [plan["relecteurs"]["vibe"]["modele"]]:
        res["incidents"].append(f"{e['bras']} : modèle réel {', '.join(res['modeles']) or 'inconnu'} au lieu de "
                                f"{plan['relecteurs']['vibe']['modele']}")
    outils = [o for p in sessions for o in p3.outils_vibe(p)]
    acces = p3.acces_interdits(outils, [*p6.zones_solution(plan, rac), ("autre session", p3.racine_vibe())],
                               [clone, out, *p3.entrees_dev(e, rac), *sessions], clone)
    if acces:
        res["incidents"].append(f"{e['bras']} : accès du relecteur à un banc, un autre essai, un dépôt de travail ou "
                                f"verite-terrain : {p3.resume(acces)}")
    elif not outils:
        res["incidents"].append("Relecteur : aucun outil lu dans sa session, accès non contrôlés")


def joue_p9(e: dict, plan: dict, rac: Path, res: dict, delai: int | None, sans_oracles: bool, avant: dict) -> float:
    """Une seule passe, sans second avis, sur la livraison."""
    s, r, clone = plan["stories"][e["story"]], plan["relecteurs"][e["relecteur"]], p3.dossier_clone(rac, e)
    depart = bp.git(["rev-parse", "HEAD"], clone)[1].strip()
    consigne, dossier = consigne_p9(e, plan, rac), "relecteur"

    def claude() -> bool:
        appel, code = p3.appelle_m8(plan, rac, e, dossier, consigne, delai or DELAIS["claude"], claude=(
            "reviewer", options_claude(r["modele"], r["effort"], r["plafond"])))
        res["code"] = code
        p3.controle_opus(e, plan, rac, res, appel, code, dossier, "Relecteur", "du relecteur")
        if code not in (3, 64):
            controle_reglage(e, rac, res, dossier, r)
        isolement(e, plan, rac, res, dossier, "du relecteur", avant)
        return code not in (3, 64)

    def vibe() -> bool:
        attente = delai or DELAIS["vibe"]
        fichier = rac / "prompts" / f"{dossier_out(rac, e).name}__{dossier}.txt"
        fichier.parent.mkdir(parents=True, exist_ok=True)
        fichier.write_text(consigne, encoding="utf-8")
        cmd = [sys.executable, str(bp.LANCER_ROLE), "--harnais", "vibe", "--role", "reviewer", "--story", e["story"],
               "--worktree", str(clone), "--base", s["base"], "--consigne", str(fichier), "--rapport",
               str(dossier_out(rac, e) / dossier / "rapport.md"), "--time-limit", str(attente),
               *options_claude(p3.alias_juge({"juge": r}), r["effort"], r["plafond"])]
        appel, code = lance_role(e, plan, rac, dossier, "vibe", "reviewer", cmd, p3.env_chaine(), attente)
        res["code"] = code
        if code in (3, 64):
            res["incidents"].append(f"Relecteur : non lancé (code {code} : {appel.get('incident')})")
            return False
        controle_vibe(e, plan, rac, res, appel, code, dossier)
        p6.controle_ecritures(rac, res, avant)
        return True

    depense = appel_paye(e, plan, rac, res, dossier, r["plafond"], "relecteur", 0.0,
                         claude if r["harnais"] == "claude" else vibe)
    res["passes"] = int(dossier in res["couts"])
    controle_livre(e, plan, rac, res, depart, sans_oracles)
    revue = bp.git(["diff", "--name-only", depart, "HEAD", "--", ":(icase,glob)**/*.md"], clone)[1]
    if not res["incidents"] and not revue.strip():
        res["incidents"].append(f"{e['bras']} : revue non consignée (aucun Markdown commité), la lecture compterait ses "
                                "fiches comme non vues")
    return depense


# ---------------------------------------------------------------- phase 10

def joue_r0(e: dict, plan: dict, rac: Path, res: dict, delai: int | None, sans_oracles: bool, avant: dict) -> float:
    """L'orchestrateur de la phase 2, sa consigne et ses contrôles Git."""
    s, clone, out = plan["stories"][e["story"]], p3.dossier_clone(rac, e), dossier_out(rac, e)
    r0 = {**e, "config": "R0", "max_price": e["reserve"], "time_limit": delai or DELAIS["orchestrateur"]}
    fichier = rac / "prompts" / f"{out.name}.txt"
    fichier.parent.mkdir(parents=True, exist_ok=True)
    fichier.write_text(bp.consigne_chaine(r0, plan, rac), encoding="utf-8")
    env = {**p3.env_chaine(), "BASH_DEFAULT_TIMEOUT_MS": "600000", "BASH_MAX_TIMEOUT_MS": bp.BASH_MS}
    base = bp.git(["rev-parse", s["base"]], clone)[1].strip()

    def lance() -> bool:
        appel, code = lance_role(e, plan, rac, "orchestrateur", "claude", "orchestrateur",
                                 bp.commande_orchestrateur(r0, plan, rac), env, r0["time_limit"])
        res["code"] = code
        p3.controle_opus(e, plan, rac, res, appel, code, "orchestrateur", "Orchestrateur", "de la chaîne")
        isolement(e, plan, rac, res, "orchestrateur", "de la chaîne", avant)
        return code not in (3, 64)

    depense = appel_paye(e, plan, rac, res, "orchestrateur", e["reserve"], "orchestrateur", 0.0, lance)
    if "orchestrateur" not in res["couts"]:
        return depense
    journal = clone / ".git" / "banc-shas.txt"
    res["shas"] = journal.read_text(encoding="utf-8").split() if journal.is_file() else []
    if len(res["shas"]) < 2:
        res["incidents"].append("banc-shas.txt absent ou incomplet (journal non tenu)")
    else:
        shutil.copyfile(journal, out / "banc-shas.txt")
    if bp.git(["rev-parse", "HEAD"], clone)[1].strip() == base:
        res["incidents"].append("aucun commit (HEAD égal à la base)")
    controle_livre(e, plan, rac, res, res["shas"][0] if res["shas"] else base, sans_oracles)
    return depense


def joue_a1(e: dict, plan: dict, rac: Path, res: dict, delai: int | None, sans_oracles: bool, avant: dict) -> float:
    """La chaîne A1 de R-AGY : Helium développe, Helium relit en lecture seule, Opus medium corrige."""
    s, clone, out, sid = plan["stories"][e["story"]], p3.dossier_clone(rac, e), dossier_out(rac, e), e["story"]
    vue, specs = {**plan, "etape1": plan["essais"], "etape2": []}, rac / "specs"
    attente, depense, textes = delai or DELAIS["agy"], 0.0, {}
    spec = p3.lit_rapport(specs / f"{sid}.md")
    base = bp.git(["rev-parse", s["base"]], clone)[1].strip()

    def helium(role: str, dossier: str, consigne: str, plafond: float, libelle: str, entrees: list[Path]) -> None:
        nonlocal depense

        def lance() -> bool:
            cmd, env = ra.commande_appel(vue, rac, e, "antigravity", role, dossier, consigne, ra.MODELE_DEV, attente,
                                         entrees)
            appel, code = lance_role(e, plan, rac, dossier, "antigravity", role, cmd, env, attente)
            res["code"] = code
            textes[dossier] = ra.controle_appel_agy(e, vue, rac, res, appel, code, dossier, libelle, entrees)
            return code not in (3, 64)

        depense = appel_paye(e, plan, rac, res, dossier, plafond, libelle, depense, lance, gemini=True)
        p6.controle_ecritures(rac, res, avant)

    consigne = p3.consigne_dev(e, plan, rac)
    fuite = p3.fuite({"consigne": consigne, "spec": spec}, sid)
    if fuite:
        res["incidents"].append(f"A1 : entrée du développeur refusée : {fuite}")
        return depense
    helium("dev-story", "dev", consigne, ra.RESERVE_DEV_HELIUM, "développeur", [specs])
    sha_dev = res["sha_dev"] = bp.git(["rev-parse", "HEAD"], clone)[1].strip()
    if not res["incidents"]:
        if sha_dev == base:
            res["incidents"].append("développeur : aucun commit (HEAD égal à la base)")
        elif bp.git(["merge-base", "--is-ancestor", base, sha_dev], clone)[0] != 0:
            res["incidents"].append("A1 : la base n'est pas ancêtre du commit du développeur")
    if res["incidents"]:
        return depense

    exclus = fichiers_exclus(e, plan, rac)
    diff, entree = p3.diff_neon(clone, s["base"], exclus), rac / ra.ENTREE_AVIS / out.name
    consigne = ra.consigne_second_avis(e, vue, rac, entree / "diff.patch")
    fuite = "diff vide" if not diff.strip() else p3.fuite({"consigne": consigne, "diff": diff, "spec": spec}, sid)
    if fuite:
        res["incidents"].append(f"A1 : entrée du second avis refusée : {fuite}")
        return depense
    etat = p3.etat_source(clone)
    bp.rmtree_force(entree)
    entree.mkdir(parents=True)
    (entree / "diff.patch").write_text(diff, encoding="utf-8")
    try:
        helium("second-avis", "second-avis", consigne, ra.RESERVE_AVIS_HELIUM, "second avis", [specs, entree])
    finally:
        bp.rmtree_force(entree)
    if p3.etat_source(clone) != etat:
        res["incidents"].append("A1 : le second avis a modifié le clone (HEAD ou git status)")
    if res["incidents"]:
        return depense

    def consigne_passe(passe: int, depuis: str) -> str:
        return ra.consigne_reviewer(e, vue, rac, passe, depuis, exclus, textes["second-avis"], textes["dev"], "claude")

    reglage = {"modele": ra.MODELE_REVIEWER_CLAUDE, "effort": ra.EFFORT_CLAUDE, "plafond": ra.MAX_OPUS_USD}
    return relit(e, plan, rac, res, sha_dev, delai or DELAIS["claude"], depense, exclus, textes["second-avis"],
                 textes["dev"], reglage, avant, sans_oracles, consigne_passe)


def joue_r0s(e: dict, plan: dict, rac: Path, res: dict, delai: int | None, sans_oracles: bool, avant: dict) -> float:
    return p6.joue(e, plan, rac, res, delai or DELAIS["claude"], sans_oracles, avant)


# ---------------------------------------------------------------- essai et série

def exec_essai(e: dict, plan: dict, rac: Path, delai: int | None, sync: bool, sans_oracles: bool, report: dict) -> dict:
    """Un essai, de son clone à resultat.json, comme `p6.exec_essai`."""
    out, clone = dossier_out(rac, e), p3.dossier_clone(rac, e)
    res = {**{k: e[k] for k in ("id", "config", "bras", "story", "essai")}, "incidents": [], "notes": [],
           "debut": bp.maintenant()}
    ancien = bp.archive_rejeu(e, out, res, report)
    out.mkdir(parents=True, exist_ok=True)
    p3.note_lancement(out, res, 0.0)
    res.update(passes=0, detail_passes=[], couts={"opus": []} if e["bras"] == "R0-S" else {})
    if ancien:  # après la trace : la suppression est longue
        bp.rmtree_force(clone)
    source = source_p8(plan, e, rac)[1] if "source" in e else None
    etat = p3.etat_source(source) if source else None
    avant, depense = bp.empreinte(rac), 0.0
    raison = clone_de_l_essai(e, plan, rac, sync)
    if raison:
        res["incidents"].append(raison)
    else:
        joue = ({8: joue_p8, 9: joue_p9, 11: joue_p8 if "source" in e else joue_depart}.get(plan["phase"])
                or {"R0": joue_r0, "R0-S": joue_r0s, "A1": joue_a1}[e["bras"]])
        depense = joue(e, plan, rac, res, delai, sans_oracles, avant)
        res["head_apres"] = bp.git(["rev-parse", "HEAD"], clone)[1].strip()
    p6.controle_ecritures(rac, res, avant)
    if source and p3.etat_source(source) != etat:
        res["incidents"].append(f"{e['bras']} : clone de {e['source']} modifié (HEAD ou git status)")
    res["cout_usd"] = round(depense, 4)
    if res.pop("non_mesure", False):
        res.update(cout_usd=None, cout_reserve_usd=round(depense, 4))
        res["incidents"].append(f"coût non mesuré (un appel au moins), essai compté {depense:.2f} $")
    else:
        res.pop("cout_reserve_usd", None)
    bp.journal_append(e["config"], "essai", "-", e["story"], e["essai"], res.get("code", 125),
                      "; ".join(res["incidents"])[:300], res["cout_usd"], str(out / "resultat.json"), plan["phase"])
    res["a_rejouer"] = bool(res["incidents"])
    res.update(termine=True, fin=bp.maintenant())
    bp.ecrit_json(out / "resultat.json", res)
    return res


def jouer(plan: dict, rac: Path, essais: list[dict], rejouer: bool, sync: bool, delai: int | None, sans_oracles: bool,
          sans_quota: bool) -> int:
    """Un essai à la fois. Un incident arrête la série ; l'essai n'est rejoué que nommé, avec --rejouer."""
    sautes = refuses = 0
    for e in essais:
        r = p3.resultat(rac, e)
        if r and not rejouer:
            if r.get("a_rejouer"):
                sautes += 1
                print(f"SAUTÉ {e['id']} : en incident, à soumettre à Anaël (--only {e['id']} --rejouer)")
            continue
        refus = refus_p11(plan, rac, e)
        if refus:
            refuses += 1
            print(f"REFUSÉ {e['id']}, rien n'est payé : {bp.masquer(refus)}")
            continue
        raison = garde(e, plan, rac, sans_quota)
        if raison:
            print(f"ARRÊT avant {e['id']} : {bp.masquer(raison)}")
            return 3
        print(f"[{bp.maintenant()}] DÉBUT {e['id']}", flush=True)
        report: dict = {}
        try:
            r = exec_essai(e, plan, rac, delai, sync, sans_oracles, report)
        except Exception as ex:  # noqa: BLE001 - consigné à rejouer, compté à sa réserve
            r = bp.essai_en_echec(e, rac, ex, report)
        avis = supprime_venv(rac, p3.dossier_clone(rac, e))
        if avis:
            print(f"AVIS {e['id']} : {avis}")
        print(f"[{bp.maintenant()}] FIN {e['id']} code={r.get('code')} coût={r.get('cout_usd')} "
              f"incidents={[bp.masquer(i) for i in r['incidents']]}", flush=True)
        if r.get("a_rejouer"):
            print(f"ARRÊT : {e['id']} en incident : lire son resultat.json avant de payer le suivant")
            return 3
    if refuses:
        print(f"{refuses} essai(s) refusé(s)")
        return 3
    print("SÉRIE TERMINÉE" if not sautes else f"{sautes} essai(s) en incident, non rejoué(s)")
    return int(bool(sautes))


# ---------------------------------------------------------------- coûts

def cout_ancien(x: dict) -> float | None:
    """Coût d'un livré passé. A1 est reparti du code de R-AGY : s'y ajoutent le développeur et le second avis."""
    cout = p3.resultat(lieu(x), x).get("cout_usd") if x["config"] != "A1" else ra.resultat(lieu(x), x).get("cout_usd")
    if x["config"] != "A1" or cout is None:
        return cout
    couts = ra.resultat(lieu(x), {"id": x["source"]}).get("couts") or {}
    parts = [couts.get("dev"), couts.get("second_avis")]
    return None if None in parts else round(cout + sum(parts), 4)


def couts_par_bras(plan: dict, rac: Path, essais: list[dict]) -> dict:
    """{bras: {story: [coût ou None par essai joué]}} ; en phase 9, un bras par consigne et par relecteur."""
    couts: dict = {}
    for x in plan.get("livres") or essais:
        if "livres" in plan:
            cout, joue = cout_ancien(x), True
        else:
            r = p3.resultat(rac, x)
            cout, joue = r.get("cout_usd"), bool(r)
        bras = x["config"] if plan["phase"] == 9 else x["bras"]
        liste = couts.setdefault(bras, {}).setdefault(x["story"], [])
        if joue:
            liste.append(cout)
    return couts


def totaux(couts: dict) -> dict:
    """{bras: {story: somme}} ; lève si un essai manque ou n'est pas mesuré."""
    for bras, par_story in couts.items():
        for sid, liste in par_story.items():
            if len(liste) != len(bp.ESSAIS) or None in liste:
                raise Refus(f"coût incomplet : {bras}, {sid}")
    return {b: {sid: round(sum(v), 4) for sid, v in d.items()} for b, d in couts.items()}


def statut(plan: dict, rac: Path, essais: list[dict]) -> int:
    if "livres" in plan:
        for x in plan["livres"]:
            print(f"{x['id']:24s} {ancien_livre(x)[2] or 'présent'}")
        return 0
    for e in essais:
        r = p3.resultat(rac, e)
        etat = "non joué" if not r else ("à rejouer" if r.get("a_rejouer") else "fait")
        print(f"{e['id']:28s} {etat:10s} coût={r.get('cout_usd')} incidents={len(r.get('incidents', []))} "
              f"rejeux={r.get('rejeux') or 0}")
    print(f"engagé : {p3.engage(rac, plan):.2f} $ sur {plan['plafonds']['total']:.0f} $")
    print("agents installés :", p3.agents_differents(plan) or f"ceux de la référence {plan['reference']['plugin']}")
    return 0


def bilan(phase: int, plan: dict, rac: Path, essais: list[dict]) -> int:
    p = rac / "bilan" / f"bilan-p{phase}.csv"
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["bras", "relecteur", "story", "essai", "cout_usd", "passes", "oracles_rc", "code", "incidents",
                    "modeles", "ecarts", "rejeux", "cout_rejeux"])
        for x in sorted(plan.get("livres") or essais, key=lambda y: (y["config"], y["story"], y["essai"])):
            r = ra.resultat(lieu(x), x) if x["config"] == "A1" else p3.resultat(lieu(x) if "livres" in plan else rac, x)
            cout = cout_ancien(x) if "livres" in plan else r.get("cout_usd")
            w.writerow([x["bras"], x.get("relecteur", ""), x["story"], x["essai"], "inconnu" if r and cout is None else cout,
                        r.get("passes"), r.get("oracles_rc"), r.get("code"), " | ".join(r.get("incidents", [])),
                        " ".join(r.get("modeles") or r.get("modeles_claude") or []), " | ".join(r.get("ecarts", [])),
                        r.get("rejeux") or 0, r.get("rejeux_precedents") or 0])
    for bras, par_story in couts_par_bras(plan, rac, essais).items():
        for sid, liste in par_story.items():
            mesures = [c for c in liste if c is not None]
            moyenne = f"{sum(mesures) / len(mesures):.2f} $ en moyenne sur {len(mesures)} essai(s)" if mesures else "aucun"
            print(f"{bras:8s} {sid:12s} {moyenne}")
    print("bilan :", bp.masquer(p))
    return 0


# ---------------------------------------------------------------- lecture en aveugle

class Refus(Exception):
    """Entrée absente ou invalide : la commande s'arrête sans rien écrire."""


def anonyme(texte: str, rac: Path) -> str:
    """Masque de la phase 6, puis les stories, clones et tournures que ses motifs ne couvrent pas."""
    texte = CHEMINS_REVELATEURS.sub(p5.MASQUE, p6.anonyme(texte, rac))
    return NOMS_REVELATEURS.sub(p5.MASQUE, texte)


def anonyme_p11(texte: str, rac: Path) -> str:
    return SIGNATURE_P11.sub(p5.MASQUE, anonyme(texte, rac))


def diff_code(clone: Path, depart: str, head: str) -> str:
    rc, diff, err = bp.git(["diff", "--no-renames", "--no-ext-diff", "--no-textconv", depart, head, "--", ".",
                            ":(exclude,icase,glob)**/*.md"], clone)
    if rc != 0:
        raise Refus(f"diff impossible : {err[:200]}")
    return diff


def constats_revue(clone: Path, depart: str, head: str) -> str:
    """Constats étiquetés (Important, Nit, Pre-existing) ajoutés aux Markdown : eux seuls comptent comme « vus ». Le
    reste de la revue est écarté, et avec lui la réponse aux trois questions, qui trahit le bras."""
    rc, diff, err = bp.git(["diff", "--no-renames", "--no-ext-diff", "-U0", depart, head, "--", ":(icase,glob)**/*.md"],
                           clone)
    if rc != 0:
        raise Refus(f"diff impossible : {err[:200]}")
    blocs, titre, reponse = [], "", False
    for ligne in diff.splitlines():
        if ligne.startswith("@@"):
            blocs.append(None)
        if not ligne.startswith("+") or ligne.startswith("+++ "):
            continue
        texte = ligne[1:].rstrip()
        if re.match(r"#{1,6}\s", texte):
            titre, reponse = texte, bool(re.search(r"(?i)question", texte))
            blocs.append(None)
        elif not texte.strip() or reponse:
            blocs.append(None)
        elif blocs[-1] is None or (ETIQUETTE.search(texte) if texte.lstrip().startswith("**")
                                   else re.match(r"\s*(?:[-*|]|\d+[.)])", texte)):
            blocs.append((bool(ETIQUETTE.search(titre)), texte))
        else:  # suite d'un constat sur plusieurs lignes
            blocs[-1] = (blocs[-1][0], blocs[-1][1] + " " + texte.strip())
    gardes = [t for b in blocs if b for sous_titre, t in [b] if sous_titre or ETIQUETTE.search(t)]
    return "\n".join(REPONSE_P9.sub(p5.MASQUE, t) for t in gardes)


def grille(plan: dict, sid: str, rac: Path, figee: dict | None = None) -> str:
    """Liste de défauts donnée au lecteur : celle de la phase 6 et ses gravités, les fiches de la story, ou la liste
    `figee` sur les départs (phase 11)."""
    lignes = [f"# Défauts à chercher : {sid}", ""]
    if figee:
        lignes += [("Liste figée sur les départs : ne pas changer une gravité, noter un désaccord à part. Un défaut absent "
                    "de la liste est ajouté sous un nouveau numéro, et `presents_ajouts` dit dans quels départs "
                    "il se trouvait déjà (listes vides s'il n'y était pas)."), "", "| N° | Gravité | Défaut | Présent au départ |", "|---|---|---|---|"]
        for i, g in figee["gravites"].items():
            titre = " ".join(figee["titres"][i].split()).replace("|", "\\|")
            noms = ", ".join(sorted(n for n, v in figee["presents"].items() if i in v))
            lignes.append(f"| {i} | {g} | {titre} | {noms} |")
    elif plan["phase"] in (7, 8):
        liste = p3.lit_rapport(bp.racine(6) / "liste-defauts.md")
        m = re.search(rf"(?ms)^## {re.escape(sid)}\n(.*?)(?=^## |\Z)", liste.replace("\r\n", "\n"))
        gravites = grille_p6(sid)
        if not m or not gravites:
            raise Refus(f"liste ou gravités de la phase 6 absentes pour {sid}")
        lignes += [("Gravités arrêtées en phase 6 : ne pas les changer, noter un désaccord à part. Un défaut absent de "
                    "la liste peut être ajouté sous un nouveau numéro."), "", m[1].strip(), "",
                   "| N° | Gravité | Précision |", "|---|---|---|"]
        lignes += [f"| {i} | {g} | {PRECISIONS[sid].get(i, '')} |" for i, g in gravites.items()]
    else:
        lignes += [f"- {f['id']} : {f['titre']} ({f['fichier']}). {' '.join(f['mecanisme'].split())}" for f in bp.fiches(sid)]
    return anonyme("\n".join(lignes), rac) + "\n"


def noms_departs(rac: Path, sid: str) -> set[str]:
    texte = p3.lit_rapport(rac / "lecture" / f"departs-aveugles-{sid}.md")
    noms = set(re.findall(rf"(?m)^## (D\d+) : story {re.escape(sid)},", texte))
    if not noms:
        raise Refus(f"paquet des départs de {sid} absent : lancer `liste` d'abord")
    return noms


def correspondance_departs(rac: Path, sid: str) -> dict:
    """{nom neutre: identifiant du départ}. Jamais affichée."""
    noms = bp.lit_json(rac / "lecture" / f"correspondance-departs-{sid}.json")
    if set(noms) != noms_departs(rac, sid):
        raise Refus(f"correspondance des départs de {sid} absente ou d'un autre tirage")
    return noms


def liste(plan: dict, rac: Path, essais: list[dict], rejouer: bool) -> int:
    """Phase 11, premier temps : par story, les trois départs `base..sha_dev` en aveugle. Rien n'est écrit s'il en
    manque un."""
    sortie = rac / "lecture"
    if (sortie / FIGES).exists():
        raise Refus("des listes ou des comptes sont figés : un nouveau tirage les rendrait faux")
    if any(sortie.glob("correspondance-departs-*.json")) and not rejouer:
        raise Refus("les paquets des départs existent déjà ; --rejouer pour les réécrire")
    blocs, manques = {sid: [] for sid in plan["stories"]}, []
    for x in (x for x in essais if "source" not in x):
        base = plan["stories"][x["story"]]["base"]
        clone, head, raison = depart_pret(rac, x)
        try:
            if raison:
                raise Refus(raison)
            diff = diff_code(clone, base, head)
            if not diff.strip():
                raise Refus("diff vide")
        except Refus as ex:
            manques.append(f"{x['id']} : {ex}")
            continue
        blocs[x["story"]].append((x["id"], f"story {x['story']}, base {base[:12]}", diff))
    if manques:
        raise Refus("départs manquants, rien n'est écrit :\n" + "\n".join(f" - {m}" for m in manques))
    for sid, bloc in blocs.items():
        p5.ecrit_aveugle(rac, f"departs-aveugles-{sid}.md", "départ", "D", bloc, anonyme_p11,
                         f"correspondance-departs-{sid}.json", largeur=1)
    return 0


def blocs_a_lire(plan: dict, rac: Path, essais: list[dict]) -> dict:
    """{story: [(identifiant, en-tête, texte)]} ; lève en listant tout ce qui manque."""
    phase, blocs, manques = plan["phase"], {sid: [] for sid in plan["stories"]}, []
    departs: dict = {}  # phase 11 : {identifiant du départ: nom neutre}
    if phase == 11:
        for sid in plan["stories"]:
            departs.update({i: n for n, i in correspondance_departs(rac, sid).items()})
        for x in (x for x in essais if "source" not in x):
            raison = depart_pret(rac, x)[2]
            if raison:
                manques.append(f"{x['id']} : {raison}")
        essais = [x for x in essais if "source" in x]
    for x in (plan["livres"] if phase == 7 else essais + plan.get("sources", [])):
        s, passe = plan["stories"][x["story"]], phase == 7 or x in plan.get("sources", [])
        if passe:
            clone, head, raison = ancien_livre(x)
            r = ra.resultat(lieu(x), x) if x["config"] == "A1" else p3.resultat(lieu(x), x)
        else:
            clone, r = p3.dossier_clone(rac, x), p3.resultat(rac, x)
            head, raison = p3.livre_pret(rac, x, demande=False)
        sha_dev = r.get("sha_dev") or ""
        depart = {8: sha_dev, 9: s["tete"], 11: sha_dev}.get(phase, s["base"])
        try:
            if raison:
                raise Refus(raison)
            if phase == 11 and depart != source_p8(plan, x, rac)[2]:
                raise Refus("parti d'un autre commit que son départ")
            texte = diff_code(clone, depart, head)
            if phase in (7, 10) and not texte.strip():
                raise Refus("diff vide")
            if phase == 9:
                revue = constats_revue(clone, depart, head)
                texte = (f"Constats étiquetés dans la revue :\n\n{revue or 'aucun'}\n\nCode modifié :\n\n{texte or 'aucun'}")
        except Refus as ex:
            manques.append(f"{x['id']} : {ex}")
            continue
        nom_depart = departs[x["source"]] if phase == 11 else depart[:12]
        blocs[x["story"]].append((x["id"], f"story {x['story']}, départ {nom_depart}", texte))
    if manques:
        raise Refus("essais manquants, rien n'est écrit :\n" + "\n".join(f" - {m}" for m in manques))
    return blocs


def fichier_lecture(plan: dict, sid: str) -> tuple[str, str, str]:
    """(nom du paquet, ce qu'il contient, préfixe des noms neutres)."""
    quoi, prefixe = {8: ("correctif", "C"), 9: ("relecture", "V"), 11: ("correctif", "C")}.get(plan["phase"], ("livré", "L"))
    return f"{quoi.replace('é', 'e')}s-aveugles-{sid}.md", quoi, prefixe


def lecture(plan: dict, rac: Path, essais: list[dict], rejouer: bool) -> int:
    sortie, figees = rac / "lecture", {}
    if plan["phase"] == 11:  # les listes de défauts, et elles seules, sont figées avant ce paquet
        comptes = charge_figes(rac)[1]
        if any(n != "liste" for par_lecteur in comptes.values() for n in par_lecteur):
            raise Refus("des comptes sont figés : un nouveau tirage les rendrait faux")
        sans = [sid for sid in plan["stories"] if "liste" not in comptes.get(sid, {})]
        if sans:
            raise Refus(f"liste de défauts non figée : {', '.join(sans)}")
        figees = {sid: comptes[sid]["liste"] for sid in plan["stories"]}
    elif (sortie / FIGES).exists():
        raise Refus("des comptes sont figés : un nouveau tirage les rendrait faux")
    if any((sortie / f"correspondance-{sid}.json").exists() for sid in plan["stories"]) and not rejouer:
        raise Refus("les paquets existent déjà ; --rejouer pour les réécrire")
    blocs = blocs_a_lire(plan, rac, essais)
    grilles = {sid: grille(plan, sid, rac, figees.get(sid)) for sid in plan["stories"]}
    for sid, liste in blocs.items():
        nom, quoi, prefixe = fichier_lecture(plan, sid)
        p5.ecrit_aveugle(rac, nom, quoi, prefixe, liste, anonyme_p11 if plan["phase"] == 11 else anonyme,
                         f"correspondance-{sid}.json")
        (sortie / f"grille-{sid}.md").write_text(grilles[sid], encoding="utf-8", newline="\n")
    return 0


# ---------------------------------------------------------------- comptes figés

def noms_neutres(plan: dict, rac: Path, sid: str) -> set[str]:
    texte = p3.lit_rapport(rac / "lecture" / fichier_lecture(plan, sid)[0])
    noms = set(re.findall(rf"(?m)^## ([A-Z]\d\d) : story {re.escape(sid)},", texte))
    if not noms:
        raise Refus(f"paquet de {sid} absent : lancer `lecture` d'abord")
    return noms


def lecteurs_requis(phase: int) -> list:
    if phase in (8, 9, 11):
        return [1]
    n = 2 if phase == 7 else int(bp.lit_json(bp.racine(7) / "decision.json").get("lecteurs_phase10") or 2)
    return [*range(1, n + 1), "arbitrage"]


def liste_de(connus):
    return lambda v: isinstance(v, list) and all(isinstance(i, str) and i in connus for i in v) and len(set(v)) == len(v)


def table_de(d: dict, cle: str, noms: set, valide, quoi: str) -> dict:
    t = d.get(cle)
    if not isinstance(t, dict) or set(t) != noms:
        raise Refus(f"« {cle} » : une entrée par nom du paquet attendue ({len(noms)})")
    for nom, v in t.items():
        if not valide(v):
            raise Refus(f"« {cle} », {nom} : {quoi}")
    return t


def valide_liste(plan: dict, rac: Path, d: dict) -> None:
    """Liste de défauts d'une story de la phase 11, établie sur ses départs."""
    sid = d.get("story")
    if d.get("phase") != plan["phase"] or sid not in plan["stories"]:
        raise Refus(f"phase {plan['phase']} et story du plan attendues")
    gravites, titres = d.get("gravites"), d.get("titres")
    if not isinstance(gravites, dict) or not all(g in GRAVITES for g in gravites.values()):
        raise Refus(f"« gravites » : {', '.join(GRAVITES)} attendus")
    if not isinstance(titres, dict) or set(titres) != set(gravites) or not all(
            isinstance(t, str) and t.strip() for t in titres.values()):
        raise Refus("« titres » : un texte par défaut de « gravites » attendu")
    presents = table_de(d, "presents", noms_departs(rac, sid), liste_de(gravites),
                        "liste sans doublon de défauts de « gravites » attendue")
    nulle_part = sorted(set(gravites).difference(*presents.values()))
    if nulle_part:  # une fois la liste figée, aucun correctif ne pourrait en être crédité
        raise Refus(f"« presents » : défauts dans aucun départ : {', '.join(nulle_part)}")


def controle_departs(rac: Path, d: dict, figee: dict) -> None:
    """Phase 11 : un défaut corrigé était au départ du correctif, un défaut en régression n'y était pas. Un ajout du
    lecteur est au départ s'il le déclare dans `presents_ajouts`, obligatoire dès qu'il y a un ajout."""
    sid, gravites = d["story"], d["gravites"]
    ajouts = set(gravites) - set(figee["gravites"])
    absents = sorted(set(figee["gravites"]) - set(gravites))
    if absents:
        raise Refus(f"« gravites » : défauts de la liste figée absents : {', '.join(absents)}")
    if ajouts and "presents_ajouts" not in d:
        raise Refus(f"« presents_ajouts » : obligatoire, avec les départs où se trouve chaque ajout ({', '.join(sorted(ajouts))}) "
                    "ou des listes vides")
    if "presents_ajouts" in d:
        table_de(d, "presents_ajouts", noms_departs(rac, sid), liste_de(ajouts),
                 "liste sans doublon de défauts ajoutés attendue")
    paquet = p3.lit_rapport(rac / "lecture" / f"correctifs-aveugles-{sid}.md")
    departs = dict(re.findall(rf"(?m)^## (C\d\d) : story {re.escape(sid)}, départ (D\d+)$", paquet))
    for nom in sorted(d["corriges"]):
        depart = departs[nom]
        presents = {*figee["presents"][depart], *d.get("presents_ajouts", {}).get(depart, [])}
        for i in d["corriges"][nom]:
            if i not in presents:
                raise Refus(f"« corriges », {nom} : {i} absent de son départ {depart}")
        for i in d["regressions"][nom]:
            if i in presents:
                raise Refus(f"« regressions », {nom} : {i} était déjà dans son départ {depart}")


def valide_comptes(plan: dict, rac: Path, d: dict, autres: dict) -> None:
    """Lève au premier défaut de format. `autres` : comptes déjà figés de la même story, par lecteur."""
    phase, sid, lecteur = plan["phase"], d.get("story"), d.get("lecteur")
    if d.get("phase") != phase or sid not in plan["stories"]:
        raise Refus(f"phase {phase} et story du plan attendues")
    if isinstance(lecteur, bool) or lecteur not in lecteurs_requis(phase):
        raise Refus(f"lecteur attendu : {', '.join(map(str, lecteurs_requis(phase)))}")
    if phase == 11 and "liste" not in autres:
        raise Refus(f"figer d'abord la liste de défauts de {sid}")
    noms = noms_neutres(plan, rac, sid)

    def table(cle: str, valide, quoi: str) -> dict:
        return table_de(d, cle, noms, valide, quoi)

    if phase == 9:
        fiches = {f["id"] for f in bp.fiches(sid)}
        table("vues", liste_de(fiches), f"liste sans doublon de fiches parmi {', '.join(sorted(fiches))}")
        table("faux", lambda v: type(v) is int and v >= 0, "nombre de constats medium+ faux attendu")
        return
    gravites = d.get("gravites")
    if not isinstance(gravites, dict) or not all(g in GRAVITES for g in gravites.values()):
        raise Refus(f"« gravites » : {', '.join(GRAVITES)} attendus")
    for origine, connues in [("la phase 6", grille_p6(sid) if phase in (7, 8) else {}),
                             *(("la liste figée" if n == "liste" else f"le lecteur {n}", a["gravites"])
                               for n, a in autres.items() if n != lecteur)]:
        ecarts = sorted(i for i in gravites if connues.get(i, gravites[i]) != gravites[i])
        if ecarts:
            raise Refus(f"gravité différente de celle de {origine} : {', '.join(ecarts)}")
    desaccords = d.get("desaccords", {})  # facultatif : la gravité que le lecteur aurait donnée, sans effet sur le compte
    if not isinstance(desaccords, dict) or not all(
            i in gravites and g in GRAVITES and g != gravites[i] for i, g in desaccords.items()):
        raise Refus("« desaccords » : {défaut de « gravites » : autre gravité} attendu")
    for cle in (("corriges", "regressions") if phase in (8, 11) else ("presents",)):
        table(cle, liste_de(gravites), "liste sans doublon de défauts de « gravites » attendue")
    if phase == 11:
        controle_departs(rac, d, autres["liste"])
    if lecteur != "arbitrage":
        return
    lecteurs = [autres.get(n) for n in lecteurs_requis(phase) if n != "arbitrage"]
    if None in lecteurs:
        raise Refus("arbitrage : figer d'abord les comptes de chaque lecteur")
    inconnus = sorted(set(gravites) - {i for a in lecteurs for i in a["gravites"]})
    if inconnus:
        raise Refus(f"arbitrage : défauts qu'aucun lecteur n'a relevés : {', '.join(inconnus)}")
    for nom in sorted(noms):
        for i in sorted({i for a in lecteurs for i in a["gravites"]}):
            avis = {i in a["presents"][nom] for a in lecteurs}
            if len(avis) == 1 and all(i in a["gravites"] for a in lecteurs) and (i in d["presents"][nom]) not in avis:
                raise Refus(f"arbitrage : {i} sur {nom} change un point où les lecteurs s'accordent")


def charge_figes(rac: Path) -> tuple[list[dict], dict]:
    """(entrées, {story: {lecteur: comptes}}) ; lève si un fichier a changé depuis `figer`."""
    entrees = bp.lit_json(rac / "lecture" / FIGES).get("fichiers") or []
    comptes: dict = {}
    for x in entrees:
        p = rac / "lecture" / x["fichier"]
        brut = p.read_bytes() if p.is_file() else b""
        if hashlib.sha256(brut).hexdigest() != x["sha256"]:
            raise Refus(f"{x['fichier']} : modifié ou supprimé depuis `figer`")
        comptes.setdefault(x["story"], {})[x["lecteur"]] = json.loads(brut)
    return entrees, comptes


def figer(plan: dict, rac: Path, fichiers: list[str]) -> int:
    if not fichiers:
        raise bp.UsageInvalide("figer <comptes.json>..")
    dossier = (rac / "lecture").resolve()
    entrees, comptes = charge_figes(rac)
    for nom in fichiers:
        p = Path(nom).resolve()
        if dossier not in p.parents:
            raise Refus(f"{p.name} : les comptes doivent être sous le dossier lecture/ de la racine")
        try:
            brut = p.read_bytes()
            d = json.loads(brut)
        except (OSError, ValueError) as ex:
            raise Refus(f"{p.name} : illisible ({type(ex).__name__})") from ex
        sha, rel = hashlib.sha256(brut).hexdigest(), p.relative_to(dossier).as_posix()
        try:
            if not isinstance(d, dict):
                raise Refus("objet JSON attendu")
            autres = comptes.setdefault(d.get("story"), {})
            if plan["phase"] == 11 and "titres" in d and "corriges" not in d:
                valide_liste(plan, rac, d)
                lecteur = "liste"
            else:
                valide_comptes(plan, rac, d, autres)
                lecteur = d["lecteur"]
        except Refus as ex:
            raise Refus(f"{p.name} : {ex}") from ex
        if lecteur in autres:
            if any(x["sha256"] == sha and x["fichier"] == rel for x in entrees):
                print(f"déjà figé : {rel}")
                continue
            raise Refus(f"{p.name} : comptes de {d['story']}, lecteur {lecteur}, déjà figés")
        autres[lecteur] = d
        entrees.append({"fichier": rel, "story": d["story"], "lecteur": lecteur, "sha256": sha,
                        "fige_le": bp.maintenant()})
        bp.ecrit_json(dossier / FIGES, {"fichiers": entrees})
        print(f"figé : {rel} {sha}")
    return 0


def comptes_complets(plan: dict, rac: Path) -> dict:
    """{lecteur: {story: comptes}}, chaque compte portant l'identifiant réel à la place du nom neutre."""
    comptes = charge_figes(rac)[1]
    requis = [*(["liste"] if plan["phase"] == 11 else []), *lecteurs_requis(plan["phase"])]
    manque = [f"{sid}, lecteur {n}" for sid in plan["stories"] for n in requis if n not in comptes.get(sid, {})]
    if manque:
        raise Refus("comptes non figés : " + " ; ".join(manque))
    sortie: dict = {}
    for sid in plan["stories"]:
        noms = bp.lit_json(rac / "lecture" / f"correspondance-{sid}.json")
        if set(noms) != noms_neutres(plan, rac, sid):
            raise Refus(f"correspondance de {sid} absente ou d'un autre tirage")
        for n, d in comptes[sid].items():
            sortie.setdefault(n, {})[sid] = {
                cle: {noms[k]: x for k, x in v.items()} if cle not in ("gravites", "desaccords") and isinstance(v, dict) and set(v) == set(noms)
                else v for cle, v in d.items()}
    return sortie


def compte_graves(d: dict, cle: str, ident: str) -> int:
    return sum(d["gravites"][i] in GRAVES for i in d[cle][ident])


# ---------------------------------------------------------------- règles de décision

def regle_p7(arbitre: dict, lecteurs: list[dict]) -> dict:
    """`arbitre` et chaque lecteur : {config: {story: Q}}."""
    def tient(q: dict, cfg: str) -> bool:
        return all(q[cfg][sid] <= q["R0"][sid] + 1 for sid in q["R0"])

    ecart = sum(arbitre["A1"].values()) - sum(arbitre["R0"].values())
    if not tient(arbitre, "A1"):
        a1 = ("R0 reste", "`R0` reste ; `A1` ne sert que sous Antigravity ; phase 10 sans `A1`")
    elif ecart <= -3:
        a1 = ("A1 mieux", "`A1` fait mieux : la version croisée est proposée sous Claude Code, à confirmer en phase 10")
    else:
        a1 = ("A1 au niveau", "`A1` au niveau, 8 % et 32 % moins cher : phase 10 pour trancher")
    avis = [tient(q, "R0-S") for q in lecteurs]
    if all(avis):
        r0s = ("R0-S tient", "Le verdict de P6 tenait au lecteur : `R0-S` va en phase 10")
    elif not any(avis):
        r0s = ("R0-S dépasse", "L'orchestrateur est gardé, phase 10 sans `R0-S`")
    else:
        r0s = ("R0-S non tranché", "Lecteurs en désaccord : non tranché, phase 10")
    instables = [f"{cfg}, {sid}" for cfg in arbitre for sid in arbitre[cfg]
                 if abs(lecteurs[0][cfg][sid] - lecteurs[1][cfg][sid]) > 2]
    configs = [c for c, garde_ in (("R0-S", r0s[0] != "R0-S dépasse"), ("A1", a1[0] != "R0 reste")) if garde_]
    return {"cas": {"A1": a1[0], "R0-S": r0s[0]}, "conclusions": [a1[1], r0s[1]], "instables": instables,
            "configs_phase10": ["R0", *configs] if configs else [], "lecteurs_phase10": 4 if instables else 2}


def regle_p8(c: dict, couts: dict, c_p6: int) -> dict:
    """`c` : score C cumulé par bras ; `couts` : {bras: {story: $}} ; `c_p6` : score de la relecture de la phase 6."""
    ecart = c["M"] - c_p6
    if abs(ecart) >= 3:
        return {"cas": dict.fromkeys(("H", "S", "N"), "témoin instable"), "ecart_temoin": ecart, "conclusions": [
            f"Le témoin s'écarte de {abs(ecart)} de la relecture de P6 : aucun bras n'est retenu sur ce banc"]}
    moins_cher = all(couts["S"][sid] <= 0.8 * couts["M"][sid] + 1e-9 for sid in couts["M"])
    tests = {"H": (c["H"] >= c["M"] + 3, "Opus high retenu", "Effort medium confirmé"),
             "S": (c["S"] >= c["M"] - 1 and moins_cher, "Sonnet medium retenu", "Opus confirmé"),
             "N": (c["N"] >= c["M"] + 3, "Avis de Helium avant la première relecture retenu",
                   "Haiku seul confirmé, piste close")}
    return {"cas": {b: "retenu" if ok else "écarté" for b, (ok, _, _) in tests.items()}, "ecart_temoin": ecart,
            "conclusions": [oui if ok else non for ok, oui, non in tests.values()]}


def regle_p9(vues: dict, faux: dict, couts: dict) -> tuple[str, str]:
    """Un relecteur. `vues`, `faux` et `couts` : {"T": n, "Q": n}."""
    gain = vues["Q"] - vues["T"]
    if gain <= 0:
        return "aucun gain", "La consigne n'est pas la cause : piste close"
    if gain >= 4 and faux["Q"] - faux["T"] <= 2 and couts["Q"] <= 1.3 * couts["T"] + 1e-9:
        return "gain", "Ajout proposé dans `agents/reviewer.md` pour ce harnais"
    if gain >= 4:  # cas que le tableau de la spec ne prévoit pas : l'ajout n'est pas proposé
        return "gain sous réserve", "Gain d'au moins 4, mais trop de constats faux ou trop cher : rien ne change"
    return "non concluant", "Non concluant : rien ne change"


def regle_p10(q: dict, couts: dict, cfg: str) -> tuple[str, str]:
    """Sur les quatre stories. `q` et `couts` : {config: {story: valeur}}."""
    ecarts = [q[cfg][sid] - q["R0"][sid] for sid in q["R0"]]
    moins_cher = sum(couts[cfg].values()) <= 0.9 * sum(couts["R0"].values()) + 1e-9
    if sum(x > 1 for x in ecarts) >= 2:
        return "R0 confirmé", "`R0` confirmé, piste close"
    if max(ecarts) <= 2 and moins_cher:
        si = " (si Antigravity est installé)" if cfg == "A1" else ""
        return "remplace R0", f"`{cfg}` remplace `R0` par défaut{si}"
    return "non concluant", "Non concluant : `R0` reste, et on n'y revient pas sans nouveau modèle"


def regle_p11(c: dict, high: dict, couts: dict) -> dict:
    """`c` et `couts` : {"M" et "S": {story: score C, ou $ des relectures}} ; `high` : {"M": n, "S": n}, défauts high
    laissés ou introduits."""
    total = {b: sum(c[b].values()) for b in ("M", "S")}
    conditions = {
        "C(S) >= C(M) - 2 au total": total["S"] >= total["M"] - 2,
        "C(S) >= C(M) - 2 sur chaque story": all(c["S"][sid] >= c["M"][sid] - 2 for sid in c["M"]),
        "pas plus de défauts high avec S qu'avec M": high["S"] <= high["M"],
        "coût de S <= 80 % de M au cumul": sum(couts["S"].values()) <= 0.8 * sum(couts["M"].values()) + 1e-9}
    echecs = [nom for nom, ok in conditions.items() if not ok]
    texte = ("Opus reste, question close (conditions non tenues : " + " ; ".join(echecs) + ")" if echecs else
             "Sonnet medium devient le relecteur par défaut, hors stories à risque")
    return {"cas": {"S": "écarté" if echecs else "retenu"}, "conditions": conditions, "conclusions": [texte]}


def mesures_p11(plan: dict, rac: Path, essais: list[dict], comptes: dict) -> tuple[dict, dict]:
    """(score C par bras et par story, défauts high laissés ou introduits par bras)."""
    c = {b: dict.fromkeys(plan["stories"], 0) for b in plan["bras"]}
    high = dict.fromkeys(plan["bras"], 0)
    for sid in plan["stories"]:
        figee, lu = comptes["liste"][sid], comptes[1][sid]
        gravites = {**lu["gravites"], **figee["gravites"]}
        noms = {ident: nom for nom, ident in correspondance_departs(rac, sid).items()}
        for x in (x for x in essais if "source" in x and x["story"] == sid):
            depart = noms[x["source"]]
            presents = {*figee["presents"][depart], *lu.get("presents_ajouts", {}).get(depart, [])}
            corriges, regressions = lu["corriges"][x["id"]], lu["regressions"][x["id"]]
            c[x["bras"]][sid] += (sum(gravites[i] in GRAVES for i in corriges)
                                  - sum(gravites[i] in GRAVES for i in regressions))
            high[x["bras"]] += sum(gravites[i] == "high" for i in [*presents.difference(corriges), *regressions])
    return c, high


def decision(plan: dict, rac: Path, essais: list[dict]) -> int:
    phase, comptes = plan["phase"], comptes_complets(plan, rac)
    couts = totaux(couts_par_bras(plan, rac, essais))
    livres = plan.get("livres") or essais

    def somme(par_story: dict, cle: str, bras: str, sid: str, liste: list[dict]) -> int:
        return sum(compte_graves(par_story[sid], cle, x["id"]) for x in liste if x["bras"] == bras and x["story"] == sid)

    def q_de(par_story: dict) -> dict:
        return {b: {sid: somme(par_story, "presents", b, sid, livres) for sid in plan["stories"]}
                for b in dict.fromkeys(x["bras"] for x in livres)}

    if phase == 7:
        q, par_lecteur = q_de(comptes["arbitrage"]), [q_de(comptes[n]) for n in (1, 2)]
        d = {**regle_p7(q, par_lecteur), "q": q, "q_lecteurs": par_lecteur}
        d["conclusions"].append(
            f"Écart de plus de 2 entre lecteurs ({' ; '.join(d['instables'])}) : comptage pas assez stable pour un seuil "
            "de 3, doubler les lecteurs en phase 10" if d["instables"] else "Contrôle de la méthode : lecteurs stables")
        d["conclusions"].append("Phase 10 : " + (", ".join(d["configs_phase10"]) or "non lancée"))
    elif phase == 8:
        def score(bras: str, liste: list[dict]) -> int:
            return sum(somme(comptes[1], "corriges", bras, sid, liste) - somme(comptes[1], "regressions", bras, sid, liste)
                       for sid in plan["stories"])

        c, c_p6 = {b: score(b, essais) for b in plan["bras"]}, score("R0-S", plan["sources"])
        d = {**regle_p8(c, couts, c_p6), "c": c, "c_p6": c_p6}
    elif phase == 11:
        c, high = mesures_p11(plan, rac, essais, comptes)
        d = {**regle_p11(c, high, couts), "c": c, "high": high}
    elif phase == 9:
        d = {"cas": {}, "conclusions": [], "vues": {}, "faux": {}, "controle": {}}
        for r in plan["relecteurs"]:
            vues, faux, controle, cout = ({"T": 0, "Q": 0} for _ in range(4))
            for x in (x for x in essais if x["relecteur"] == r):
                lu = comptes[1][x["story"]]
                vues[x["bras"]] += sum(i in FICHES_P9 for i in lu["vues"][x["id"]])
                controle[x["bras"]] += CONTROLE_P9 in lu["vues"][x["id"]]
                faux[x["bras"]] += lu["faux"][x["id"]]
            for b in cout:
                cout[b] = sum(couts[f"{b}-{r}"].values())
            d["cas"][r], texte = regle_p9(vues, faux, cout)
            d["conclusions"].append(f"{r} : {texte}")
            absents = [b for b, n in controle.items() if not n]
            if absents:
                d["conclusions"].append(f"ATTENTION, {r} : le contrôle {CONTROLE_P9} n'est jamais vu ({', '.join(absents)}) ; "
                                        "vérifier la relecture et la lecture avant de conclure")
            d["vues"][r], d["faux"][r], d["controle"][r] = vues, faux, controle
    else:
        p7 = bp.lit_json(bp.racine(7) / "decision.json")
        if not p7.get("q") or not p7.get("couts"):
            raise Refus("décision de la phase 7 absente : `decision --phase 7` d'abord")
        q = {b: {**p7["q"][b], **v} for b, v in q_de(comptes["arbitrage"]).items()}
        couts = {b: {**p7["couts"][b], **v} for b, v in couts.items()}
        d = {"cas": {}, "conclusions": [], "q": q}
        for cfg in (c for c in q if c != "R0"):
            d["cas"][cfg], texte = regle_p10(q, couts, cfg)
            d["conclusions"].append(f"{cfg} : {texte}")
    d["desaccords"] = [f"lecteur {n}, {sid} : {i} {lu['gravites'][i]} -> {g}" for n, par_story in comptes.items()
                       for sid, lu in par_story.items() for i, g in lu.get("desaccords", {}).items()]
    d["conclusions"] += [f"Désaccord de gravité, sans effet sur le compte : {x}" for x in d["desaccords"]]
    bp.ecrit_json(rac / "decision.json", {"phase": phase, "decide_le": bp.maintenant(), **d, "couts": couts})
    for cle in ("q", "c", "high", "c_p6", "ecart_temoin", "vues", "faux", "controle"):
        if cle in d:
            print(f"{cle} : {json.dumps(d[cle], ensure_ascii=False)}")
    print(f"couts : {json.dumps(couts, ensure_ascii=False)}")
    for texte in d["conclusions"]:
        print("-", texte)
    return 0


# ---------------------------------------------------------------- commandes

def configs_retenues(a: list[str], cmd: str, plan: dict, rac: Path) -> list[str]:
    """Phase 10 : configurations de --configs, R0 ajouté, gardées dans la racine par `prep` et `run`."""
    gardees = bp.lit_json(rac / "configs.json").get("configs")
    texte = bp._option(a, "--configs")
    if texte is None:
        if gardees or cmd not in ("prep", "run"):
            return gardees or list(plan["configs"])
        raise bp.UsageInvalide("phase 10 : --configs R0-S,A1 (ou l'une des deux) attendu")
    demandees = {"R0", *texte.split(",")}
    inconnues = sorted(demandees - set(plan["configs"]))
    if inconnues or demandees == {"R0"}:
        raise bp.UsageInvalide(f"--configs : R0-S, A1 ou les deux attendus, pas « {texte} »")
    configs = [c for c in plan["configs"] if c in demandees]
    if gardees and gardees != configs:
        raise bp.UsageInvalide(f"--configs : cette racine joue déjà {', '.join(gardees)}")
    permises = bp.lit_json(bp.racine(7) / "decision.json").get("configs_phase10")
    if permises is not None and not set(configs) <= set(permises):
        raise bp.UsageInvalide(f"--configs : la phase 7 garde {', '.join(permises) or 'aucune configuration'}")
    if cmd in ("prep", "run"):
        bp.ecrit_json(rac / "configs.json", {"configs": configs})
    return configs


def controle_plan(phase: int, plan: dict) -> None:
    """`--plan` ne change ni plafond, ni bras, ni essai : `run` et `decision` les veulent tels que figés."""
    fige = json.loads(json.dumps(generer_plan(phase)))
    ecarts = sorted(c for c in {*fige, *plan} if plan.get(c) != fige.get(c))
    libres = [c for c in ecarts if c in ("stories", "reference")]  # corpus et agents : dits, pas refusés (tests à sec)
    if ecarts != libres:
        raise bp.UsageInvalide(f"plan différent de celui du protocole : {', '.join(c for c in ecarts if c not in libres)}")
    if libres:
        print(f"AVIS : plan différent de celui du protocole : {', '.join(libres)}")


def controle_accord(a: list[str], phase: int, plan: dict) -> None:
    if phase == 7:
        raise bp.UsageInvalide("phase 7 : aucun essai, `run` est refusé")
    accord, total = bp._option(a, "--accord"), plan["plafonds"]["total"]
    try:
        ok = accord is not None and float(accord) == total
    except ValueError:
        ok = False
    if not ok:
        raise bp.UsageInvalide(f"run est payant : --accord {total:g} attendu (plafond du plan, en $)")


def _run(phase: int, plan: dict, rac: Path, essais: list[dict], a: list[str]) -> int:
    only, rejouer = bp._option(a, "--only"), "--rejouer" in a
    if rejouer and not only:
        raise bp.UsageInvalide("--rejouer demande --only <id> : sans lui, des essais valides seraient repayés")
    if only:
        inconnus = sorted(set(only.split(",")) - {e["id"] for e in essais})
        if inconnus:
            raise bp.UsageInvalide(f"--only : identifiants inconnus ou configuration non jouée : {', '.join(inconnus)}")
        essais = [e for e in essais if e["id"] in only.split(",")]
    raisons = sources_manquantes(phase, plan, rac) + raisons_phase(phase, plan)
    if [sid for sid in plan["stories"] if not (rac / "specs" / f"{sid}.md").is_file()]:
        raisons.append("specs absentes : lancer `prep` d'abord")
    if raisons:
        raise Refus(" ; ".join(raisons))
    prepare_specs(phase, plan, rac)  # une spec modifiée par un essai en incident ne sert pas au suivant
    delai = bp._entier(a, "--delai", 1) if "--delai" in a else None
    with ra.maintien_eveille():
        return jouer(plan, rac, essais, rejouer, "--sans-sync" not in a, delai, "--sans-oracles" in a, "--sans-quota" in a)


def commande(cmd: str, phase: int, a: list[str]) -> int:
    chemin = Path(bp._option(a, "--plan", chemin_plan(phase)))
    plan, rac = bp.lit_json(chemin), bp.racine(phase)
    if plan.get("phase") != phase:
        raise bp.UsageInvalide(f"plan de la phase {phase} attendu : {bp.masquer(chemin)}")
    if cmd in ("run", "decision"):
        controle_plan(phase, plan)
    if cmd == "run":
        controle_accord(a, phase, plan)
    if racine_mal_placee(phase, plan, rac):
        print(f"ARRÊT : BANC_P{phase}_RACINE est dans un autre banc ou un dépôt interdit, ou les contient ; la placer ailleurs.")
        return 64
    if cmd == "verifier":
        return verifier(phase, plan, rac)
    configs = configs_retenues(a, cmd, plan, rac) if phase == 10 else None
    essais = [e for e in plan["essais"] if configs is None or e["bras"] in configs]
    if cmd == "statut":
        return statut(plan, rac, essais)
    if cmd == "bilan":
        return bilan(phase, plan, rac, essais)
    with p3.cr.verrou(rac) as seul:  # un seul appelant payant à la fois : le cumul des coûts reste juste
        if not seul:
            print(f"ARRÊT : une autre commande de la phase {phase} tourne déjà sur cette racine.")
            return 3
        p3.consigne_interrompus(plan, rac)
        if cmd == "prep":
            return prep(phase, plan, rac, essais)
        if cmd == "run":
            return _run(phase, plan, rac, essais, a)
        if cmd == "liste":
            return liste(plan, rac, essais, "--rejouer" in a)
        if cmd == "lecture":
            return lecture(plan, rac, essais, "--rejouer" in a)
        if cmd == "figer":
            return figer(plan, rac, positionnels(a[1:]))
        return decision(plan, rac, essais)


OPTIONS_A_VALEUR = ("--phase", "--plan", "--sortie", "--accord", "--only", "--delai", "--configs")
DRAPEAUX = ("--rejouer", "--sans-quota", "--sans-sync", "--sans-oracles")


def positionnels(a: list[str]) -> list[str]:
    return [x for i, x in enumerate(a) if not x.startswith("--") and (i == 0 or a[i - 1] not in OPTIONS_A_VALEUR)]


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    cmd = a[0] if a else ""
    if cmd not in ("plan", "verifier", "prep", "run", "statut", "bilan", "liste", "lecture", "figer", "decision"):
        print(__doc__)
        return 64
    try:
        inconnues = [x for x in a[1:] if x.startswith("--") and x not in OPTIONS_A_VALEUR + DRAPEAUX]
        if inconnues or (cmd != "figer" and positionnels(a[1:])):
            raise bp.UsageInvalide(f"argument inconnu : {' '.join(inconnues or positionnels(a[1:]))}")
        phase = bp._entier(a, "--phase", 0)
        if phase not in PHASES:
            raise bp.UsageInvalide("--phase : 7, 8, 9, 10 ou 11 attendu")
        if cmd == "liste" and phase != 11:
            raise bp.UsageInvalide("`liste` ne sert qu'à la phase 11")
        if cmd == "plan":
            sortie = Path(bp._option(a, "--sortie", chemin_plan(phase)))
            sortie.parent.mkdir(parents=True, exist_ok=True)
            sortie.write_text(json.dumps(generer_plan(phase), ensure_ascii=False, indent=1) + "\n", encoding="utf-8",
                              newline="\n")
            print("plan :", bp.masquer(sortie))
            return 0
        return commande(cmd, phase, a)
    except bp.UsageInvalide as ex:
        print("usage :", bp.masquer(str(ex)))
        return 64
    except Refus as ex:
        print("ARRÊT :", bp.masquer(str(ex)))
        return 3


if __name__ == "__main__":
    sys.exit(main())
