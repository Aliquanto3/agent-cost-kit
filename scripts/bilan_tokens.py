"""Bilan mensuel des tokens Claude Code (tous projets ou un dossier donné), par modèle.

Réutilise ``mesurer_couts.py`` (appels, couts, impact_appels, prix, MIX_DEFAUT, GRANDEURS,
ECRITURE, dossier_transcriptions) : ce script ne redéfinit aucune table de prix ni aucun
coefficient d'impact. ``--methode`` (défaut ``impactia``, expérimental, entrée comptée ; ``ecologits`` :
sortie seule) est écrite dans le JSON (champ ``methode``) ; la fusion refuse des méthodes différentes.
Un bilan sans champ ``methode`` (avant 0.9.0) a été calculé en ``ecologits``.

Deux modes :

- **Collecte** (défaut) : parcourt récursivement ``~/.claude/projects`` (ou ``--racine``), plus
  éventuellement les sessions **Mistral Vibe** (``--vibe``, voir ``mesurer_couts.agents_vibe``) et
  **Antigravity** (``--antigravity``, voir ``mesurer_couts.agents_antigravity``),
  éventuellement limité aux dossiers de projet dont le nom encodé commence par celui de
  ``--dossier`` (même encodage que ``mesurer_couts.dossier_transcriptions`` : un dossier
  encode son chemin absolu en remplaçant tout caractère hors ``[A-Za-z0-9]`` par ``-``, donc
  un sous-dossier du chemin donné a toujours ce préfixe). Lit tous les ``*.jsonl`` (sessions
  principales et sous-agents), dédoublonne par ``message.id`` sur l'ensemble des fichiers (la
  première occurrence chronologique est gardée), écarte les messages synthétiques
  (``id == "<synthetic>"``, injectés par Claude Code, sans coût réel), garde les appels dont
  l'horodatage (UTC, tel qu'écrit par Claude Code) commence par ``--mois`` (``AAAA-MM``, défaut :
  mois UTC courant), puis agrège par modèle.
- **Codex** (``--codex [dossier]``, défaut ``$CODEX_HOME/sessions`` ou ``~/.codex/sessions``) : voir
  ``mesure_codex.py`` (blocs ``"source": "codex"``, coût en équivalent API OpenAI ou ``null``, impact ``null``).
  ``--detail`` ne couvre pas les appels Codex.
- **Copilot** (``--copilot [dossier]``, défaut ``$COPILOT_HOME`` ou ``~/.copilot``) : voir ``mesure_copilot.py`` (blocs
  ``"source": "copilot"``, coût en équivalent API ou ``null``, ``credits_aiu`` à part, impact ``null``). ``--detail`` ne couvre
  pas les appels Copilot.
- **Kilo Code** (``--kilo [dossier]``, sans valeur : tous les forks VS Code trouvés) : voir ``mesure_kilo.py`` (blocs
  ``"source": "kilo"``, coût rapporté par Kilo ou équivalent API, ou ``null``, impact ``null``, en-tête ``kilo`` avec les forks
  trouvés). ``--detail`` ne couvre pas les appels Kilo.
- **OpenCode** (``--opencode [base]``, défaut ``$OPENCODE_DB`` ou ``~/.local/share/opencode/opencode.db``) : voir
  ``mesure_opencode.py`` (blocs ``"source": "opencode"``, coût stocké par OpenCode ou ``null``, impact paramétrique des modèles hébergés
  avec ``qualite`` profil / proxy / local / non_estime, ou ``null``). Les
  blocs sont des blocs de type Codex (``--detail`` ne les couvre pas non plus). Mois en UTC ; un mois sans session
  OpenCode laisse le bilan identique à celui sans l'option ; une base absente ou d'un schéma inconnu arrête un
  bilan OpenCode seul, et est signalée puis écartée d'un bilan mixte.
- **Fusion** (``--fusionner a.json b.json ...`` ou ``--fusionner <dossier> [--mois AAAA-MM]``) : combine plusieurs bilans ``<mois>-<machine>.json``
  du même mois, un par machine, en un ``<mois>-consolide.json`` + ``.html``. Chaque bilan porte une clé
  ``sessions`` (identifiant de session → blocs de tokens par modèle, mêmes champs que ``modeles``) : à la
  fusion, une session présente dans plusieurs bilans n'est comptée qu'une fois (la première machine dans
  l'ordre des arguments), et la sortie signale le nombre de sessions en double et les machines concernées.
  Ce que la copie écartée porte en plus est signalé aussi : modèles absents de la copie retenue, et, à
  modèles identiques, appels et tokens en plus (session poursuivie sur l'autre PC).
  Un bilan sans ``sessions`` (bilan antérieur) ou avec une clé ``sessions`` vide est fusionné tel quel
  (somme de ``modeles``), avec un avertissement « dédoublonnage impossible ».

Options de période et de portée : ``--du/--au`` (jours UTC inclus, même mois, exclusif avec ``--mois``) ;
``--racine`` répétable (un appel par ``message.id`` sur l'ensemble) ; ``--detail`` et ``--config`` ajoutent le champ
``detail`` (projet, étape, rôle, recommandations : voir ``bilan_detail.py``). ``--fusionner`` refuse des périodes
différentes et fusionne ``detail`` quand tous les bilans en ont un.

Écrit aussi la page HTML (``skills/bilan-tokens/gabarit.html``) à côté du JSON. Aucun contenu de
transcription n'est recopié : seuls des totaux par modèle.

Usage :
    python bilan_tokens.py --mois 2026-10 --dossier C:/chemin/du/depot
    python bilan_tokens.py --fusionner mesures/pc1.json mesures/pc2.json --out mesures/
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import sys
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bilan_detail as bd
import bilan_i18n as i18n
import mesure_codex as mcx
import mesure_copilot as mcp
import mesure_kilo as mk
import mesure_opencode as mo
import mesurer_couts as mc
import retention

UTC = timezone.utc  # noqa: UP017 - datetime.UTC n'existe qu'à partir de Python 3.11
SCHEMA = 1
GABARIT = Path(__file__).resolve().parent.parent / "skills" / "bilan-tokens" / "gabarit.html"
ENV_GABARIT = "AGENT_COST_KIT_GABARIT_BILAN"  # chemin d'un gabarit de remplacement (page à votre propre charte)
PLACEHOLDER = "const BILAN=/*__BILAN__*/null;"
RACINE_DEFAUT = Path.home() / ".claude" / "projects"


def mois_courant() -> str:
    return datetime.now(UTC).strftime("%Y-%m")


def projets_retenus(racine: Path, dossier: Path | None) -> list[Path]:
    """Dossiers de projet sous ``racine`` dont le nom encode le chemin donné, lui ou un sous-dossier."""
    if not racine.is_dir():
        return []
    if dossier is None:
        return [d for d in racine.iterdir() if d.is_dir()]
    prefixe = mc.dossier_transcriptions(dossier, racine).name
    # Le dossier lui-même ou un sous-dossier (séparateur encodé en « - ») : pas un frère comme GitHub2.
    return [d for d in racine.iterdir() if d.is_dir() and (d.name == prefixe or d.name.startswith(prefixe + "-"))]


def liste_racines(options) -> list[Path]:
    """Racines de transcriptions : ``--racine`` répétée (ou une seule valeur), sinon ``~/.claude/projects``."""
    racines = getattr(options, "racine", None)
    if isinstance(racines, Path):
        return [racines]
    return list(racines or [RACINE_DEFAUT])


def verifier_periode(du: str | None, au: str | None) -> None:
    """``--du`` et ``--au`` vont ensemble, sont des dates valides, dans l'ordre et dans le même mois."""
    if du is None and au is None:
        return
    if du is None or au is None:
        sys.exit("--du et --au vont ensemble.")
    for nom, valeur in (("--du", du), ("--au", au)):
        try:
            datetime.strptime(valeur, "%Y-%m-%d")
        except ValueError:
            sys.exit(f"{nom} {valeur!r} : date AAAA-MM-JJ attendue.")
    if du > au:
        sys.exit(f"--du {du} après --au {au}.")
    if du[:7] != au[:7]:
        sys.exit(f"--du {du} et --au {au} doivent être dans le même mois (pas de période à cheval sur deux mois).")


def dans_periode(ts: str, mois: str, du: str | None = None, au: str | None = None) -> bool:
    """Horodatage UTC dans la période ``du``..``au`` (jours inclus) ou, sans elle, dans le mois."""
    return du <= ts[:10] <= au if du and au else ts[:7] == mois


def session_de_fichier(chemin: Path) -> str:
    """Identifiant de session d'un ``*.jsonl`` : le nom du fichier, ou du dossier parent pour un sous-agent."""
    if chemin.parent.name == "subagents":
        return chemin.parent.parent.name
    return chemin.stem


def collecter_bruts(
    projets: list[Path], detail: bool = False, fils: list[tuple[Path, list[dict]]] | None = None
) -> tuple[list[dict], dict[str, dict]]:
    """Appels des ``*.jsonl`` de ``projets`` (sous-agents compris), dédoublonnés par ``message.id``, et infos de fichiers.

    Chaque appel reçoit une clé ``session`` (identifiant repris tel quel dans la clé ``sessions`` du bilan) :
    la valeur lue dans le fichier si ``--detail`` la fournit, sinon (ou si elle est absente ou vide) le nom du
    fichier (ou du dossier parent d'un sous-agent). Un appel sans identifiant retombe donc dans la session de
    son fichier : ``sessions`` couvre tous les appels, et la fusion n'en perd aucun.
    """
    bruts: list[dict] = []
    infos: dict[str, dict] = {}
    for projet in sorted(projets):
        for chemin in sorted(projet.rglob("*.jsonl")):
            if detail:
                liste, infos[str(chemin)] = bd.lire_fichier(chemin)
            else:
                liste = mc.appels(chemin)
            if fils is not None:
                fils.append((chemin, liste))
            session = session_de_fichier(chemin)
            for a in liste:
                if not a.get("session"):
                    # ``--detail`` peut laisser ``session`` à None (pas de ``sessionId`` dans le fichier) :
                    # repli sur le nom du fichier, sinon l'appel serait hors de ``sessions`` et perdu à la fusion.
                    a["session"] = session
            bruts.extend(liste)
    bruts = [a for a in bruts if a["id"] != "<synthetic>"]
    bruts.sort(key=lambda a: mc.instant(a["ts"]))
    vus: dict[str, dict] = {}
    for a in bruts:
        vus.setdefault(a["id"], a)
    return list(vus.values()), infos


# Champs comparés pour signaler ce que la copie écartée d'une session commune porte en plus.
CHAMPS_ECART = (("appels", "appel(s)"), ("entree", "token(s) d'entrée"), ("sortie", "token(s) de sortie"),
                ("ecrit_5m", "token(s) de cache écrit 5 min"), ("ecrit_1h", "token(s) de cache écrit 1 h"),
                ("lu", "token(s) de cache lu"))


def retenir(appels_uniques: list[dict], mois: str, du: str | None = None, au: str | None = None) -> list[dict]:
    """Appels dans le mois ou dans ``du``..``au``, en ordre chronologique."""
    retenus = [a for a in appels_uniques if dans_periode(a["ts"], mois, du, au)]
    retenus.sort(key=lambda a: mc.instant(a["ts"]))
    return retenus


def collecter(projets: list[Path], mois: str, du: str | None = None, au: str | None = None) -> list[dict]:
    """Tous les appels de ``projets``, dédoublonnés et filtrés sur ``mois`` (ou sur ``du``..``au``)."""
    return retenir(collecter_bruts(projets)[0], mois, du, au)


def completer_pour_detail(appel: dict, session: str) -> dict:
    """Champs attendus par ``bilan_detail`` (--detail) pour un appel hors Claude Code : appel de session
    principale (``agent_type`` None), sans outil ni effort connus."""
    for cle, valeur in (("session", session), ("agent_type", None), ("effort", None), ("outils", [])):
        appel.setdefault(cle, valeur)
    return appel


def repertoire_codex(valeur: str | Path | None) -> tuple[Path | None, str | None]:
    """``--codex`` absent : (None, None) ; sans valeur : répertoire par défaut (``CODEX_HOME``) ; sinon le chemin donné."""
    if valeur is None:
        return None, None
    if valeur == "":
        return mcx.repertoire_defaut()
    return Path(valeur), "option"


def repertoire_copilot(valeur: str | Path | None) -> tuple[Path | None, str | None]:
    """``--copilot`` absent : (None, None) ; sans valeur : dossier par défaut (``COPILOT_HOME``) ; sinon le chemin donné."""
    if valeur is None:
        return None, None
    if valeur == "":
        return mcp.repertoire_defaut()
    return Path(valeur), "option"


def dossiers_kilo(valeur: str | Path | None) -> tuple[list[tuple[str, Path]] | None, str | None]:
    """``--kilo`` absent : (None, None) ; sans valeur : les dossiers ``tasks`` de tous les forks trouvés ; sinon le dossier donné."""
    if valeur is None:
        return None, None
    if valeur == "":
        return mk.decouvrir(), "defaut"
    return [("dossier", Path(valeur))], "option"


def base_opencode(valeur: str | Path | None) -> tuple[Path | None, str | None]:
    """``--opencode`` absent : (None, None) ; sans valeur : base par défaut (``OPENCODE_DB``) ; sinon le chemin donné."""
    if valeur is None:
        return None, None
    if valeur == "":
        return mo.base_defaut(), "defaut"
    return Path(valeur), "option"


def collecter_opencode(base: Path, mois: str, du: str | None, au: str | None) -> tuple[list[dict], dict]:
    """Lignes OpenCode du mois (UTC) ou de ``du``..``au``, chiffrées (coût stocké, recalcul de contrôle) et
    complétées des champs de session (``--detail`` ne les reprend pas) ; ``ErreurOpenCode`` si la base est absente, illisible ou d'un schéma inconnu."""
    lignes, infos = mo.collecter(base)
    retenues = [a for a in lignes if dans_periode(a["ts"], mois, du, au)]
    anomalies = Counter(infos["anomalies"])
    mo.chiffrer(retenues, base, anomalies)
    for a in retenues:
        completer_pour_detail(a, a["session"])
    return retenues, {**infos, "anomalies": dict(anomalies)}


def collecter_bruts_vibe(racine_vibe: Path) -> list[dict]:
    """Appels des sessions Mistral Vibe sous ``racine_vibe`` (une entrée par appel de journal)."""
    bruts: list[dict] = []
    for session, _ident, _chemin, _meta, liste in mc.agents_vibe(racine_vibe):
        bruts.extend(completer_pour_detail(a, session) for a in liste)
    bruts.sort(key=lambda a: mc.instant(a["ts"]))
    vus: dict[str, dict] = {}
    for a in bruts:
        vus.setdefault(a["id"], a)
    return list(vus.values())


def collecter_bruts_antigravity(racine_ag: Path) -> list[dict]:
    """Appels des conversations Antigravity sous ``racine_ag`` (une entrée par étape modèle)."""
    bruts: list[dict] = []
    for session, ident, _chemin, meta, liste in mc.agents_antigravity(racine_ag):
        agent_type = None if ident == "MAIN" else (meta.get("agentType") or "SUB")
        for a in liste:
            a.setdefault("agent_type", agent_type)
            bruts.append(completer_pour_detail(a, session))
    bruts.sort(key=lambda a: mc.instant(a["ts"]))
    vus: dict[str, dict] = {}
    for a in bruts:
        vus.setdefault(a["id"], a)
    return list(vus.values())


def par_modele(appels_retenus: list[dict], mix: str, methode: str = mc.METHODE_DEFAUT) -> list[dict]:
    """Un bloc par modèle (identifiant complet), dans l'ordre d'apparition."""
    ordre: list[str] = []
    groupes: dict[str, list[dict]] = {}
    for a in appels_retenus:
        groupes.setdefault(a["modele"], []).append(a)
        if a["modele"] not in ordre:
            ordre.append(a["modele"])
    resultat = []
    for modele in ordre:
        liste = sorted(groupes[modele], key=lambda a: mc.instant(a["ts"]))
        prix_connu = mc.prix(modele, strict=False) is not None
        impact_connu = mc.impact(modele, 0, mix, methode=methode) is not None
        c = mc.couts(liste)
        imp = mc.impact_appels(liste, mix, methode)
        entree = sum(a["entree"] for a in liste)
        ecrit_5m = sum(a["ecrit_5m"] for a in liste)
        ecrit_1h = sum(a["ecrit_1h"] for a in liste)
        lu = sum(a["lu"] for a in liste)
        # Sans cache : tout l'input au prix de base, avec les mêmes majorations que mc.couts
        # (long contexte, inférence US), appel par appel.
        sans_cache = mc.couts(
            [{**a, "entree": a["entree"] + a["ecrit_5m"] + a["ecrit_1h"] + a["lu"], "ecrit_5m": 0, "ecrit_1h": 0, "lu": 0} for a in liste]
        )["parts"]["entree"]
        cout = {k: round(v, 6) for k, v in c["parts"].items()} if prix_connu else None
        cout_sans_cache = round(sans_cache, 6) if prix_connu else None
        impact = {g: [imp[g]["min"], imp[g]["max"]] for g in mc.GRANDEURS} if impact_connu else None
        bloc = {
            "modele": modele,
            "appels": len(liste),
            "entree": entree,
            "ecrit_5m": ecrit_5m,
            "ecrit_1h": ecrit_1h,
            "lu": lu,
            "sortie_declaree": sum(a["sortie_declaree"] for a in liste),
            "sortie": sum(a["sortie"] for a in liste),
            "cout": cout,
            "cout_sans_cache": cout_sans_cache,
            "impact": impact,
        }
        if not prix_connu:
            bloc["prix_connu"] = False
        if not impact_connu:
            bloc["impact_connu"] = False
        resultat.append(bloc)
    return resultat


def par_session(appels_retenus: list[dict], mix: str, methode: str = mc.METHODE_DEFAUT) -> dict[str, list[dict]]:
    """Blocs par modèle (mêmes champs que ``modeles``) pour chaque session, identifiants triés.

    Écrit dans la clé ``sessions`` du JSON : un dossier de transcriptions synchronisé entre deux PC porte les
    mêmes identifiants de session, ce qui permet à la fusion de ne pas compter deux fois la même session.
    """
    groupes: dict[str, list[dict]] = {}
    for a in appels_retenus:
        session = a.get("session")
        if session:
            groupes.setdefault(str(session), []).append(a)
    return {sid: par_modele(groupes[sid], mix, methode) for sid in sorted(groupes)}


def couverture_modeles(modeles: list[dict]) -> dict | None:
    """Volumes de tokens et d'appels sans tarif public ou sans estimation EcoLogits ; ``None`` si 100 % couverts."""
    def vide() -> dict:
        return {"appels": 0, "entree": 0, "lu": 0, "sortie": 0, "tokens": 0, "modeles": []}

    prix_nc, imp_ne, imp_proxy = vide(), vide(), vide()
    for m in modeles:
        entree = m["entree"] + m["ecrit_5m"] + m["ecrit_1h"]
        lu = m["lu"]
        sortie = m["sortie"]
        opencode = m.get("source") == mo.SOURCE  # blocs OpenCode : prix absent = coût null ; impact null = non estimé (sans profil ni famille, ou local)
        if opencode and m["impact"] is not None and m.get("qualite") == "proxy":  # estimé par la famille : compté couvert, signalé
            for cle, v in (("appels", m["appels"]), ("entree", entree), ("lu", lu), ("sortie", sortie), ("tokens", entree + lu + sortie)):
                imp_proxy[cle] += v
            imp_proxy["modeles"].append(m["modele"])
        if m.get("prix_connu") is False or (opencode and m["cout"] is None):
            prix_nc["appels"] += m["appels"]
            prix_nc["entree"] += entree
            prix_nc["lu"] += lu
            prix_nc["sortie"] += sortie
            prix_nc["tokens"] += entree + lu + sortie
            prix_nc["modeles"].append(m["modele"])
        if m.get("impact_connu") is False or (opencode and m["impact"] is None):
            imp_ne["appels"] += m["appels"]
            imp_ne["entree"] += entree
            imp_ne["lu"] += lu
            imp_ne["sortie"] += sortie
            imp_ne["tokens"] += entree + lu + sortie
            imp_ne["modeles"].append(m["modele"])
    # Un bloc OpenCode fait seulement de lignes « reste » a des tokens et zéro appel : le critère est « appels ou tokens ».
    def present(v: dict) -> bool:
        return bool(v["appels"] or v["tokens"])

    if not any(present(v) for v in (prix_nc, imp_ne, imp_proxy)):
        return None
    return {
        **({"prix_inconnu": prix_nc} if present(prix_nc) else {}),
        **({"impact_non_estime": imp_ne} if present(imp_ne) else {}),
        **({"impact_proxy": imp_proxy} if present(imp_proxy) else {}),
    }


def table_prix(modeles: list[str]) -> dict:
    sortie = {}
    for m in modeles:
        tarif = mc.prix(m, strict=False)
        if tarif is None:
            continue
        ecriture = tarif.get("ecriture_cache", mc.ECRITURE)
        entree = {
            "entree": tarif["entree"],
            "ecriture_5m": tarif["entree"] * ecriture["5m"],
            "ecriture_1h": tarif["entree"] * ecriture["1h"],
            "lecture": tarif["lecture"],
            "sortie": tarif["sortie"],
        }
        if tarif.get("long_contexte"):
            entree["long_contexte"] = tarif["long_contexte"]
        sortie[m] = entree
    return sortie


def sommer_blocs(blocs: list[list[dict]]) -> list[dict]:
    """Somme plusieurs listes de blocs par modèle (une par machine) en une liste unique."""
    ordre: list[str] = []
    fusion: dict[str, dict] = {}
    for liste in blocs:
        for m in liste:
            if m.get("source") in mcx.SOURCES_BLOCS:
                continue
            if m["modele"] not in fusion:
                ordre.append(m["modele"])
                fusion[m["modele"]] = {
                    "modele": m["modele"],
                    "appels": 0,
                    "entree": 0,
                    "ecrit_5m": 0,
                    "ecrit_1h": 0,
                    "lu": 0,
                    "sortie_declaree": 0,
                    "sortie": 0,
                    "cout": None if m["cout"] is None else {"entree": 0.0, "ecriture": 0.0, "lecture": 0.0, "sortie": 0.0},
                    "cout_sans_cache": None if m["cout"] is None else 0.0,
                    "impact": None if m["impact"] is None else {g: [0.0, 0.0] for g in mc.GRANDEURS},
                }
            dest = fusion[m["modele"]]
            for champ in ("appels", "entree", "ecrit_5m", "ecrit_1h", "lu", "sortie_declaree", "sortie"):
                dest[champ] += m[champ]
            if dest["cout"] is None or m["cout"] is None:
                dest["cout"] = dest["cout_sans_cache"] = None
            else:
                for poste in dest["cout"]:
                    dest["cout"][poste] += m["cout"].get(poste, 0.0)
                dest["cout_sans_cache"] += m["cout_sans_cache"]
            if dest["impact"] is None or m["impact"] is None:
                dest["impact"] = None
            else:
                for g in mc.GRANDEURS:
                    dest["impact"][g][0] += m["impact"][g][0]
                    dest["impact"][g][1] += m["impact"][g][1]
            if m.get("prix_connu") is False:
                dest["prix_connu"] = False
            if m.get("impact_connu") is False:
                dest["impact_connu"] = False
    return [fusion[m] for m in ordre] + mcx.sommer_blocs(blocs)


def normaliser_inconnus(modeles: list[dict]) -> None:
    """Coût ou impact à ``None`` quand ``prix_connu`` / ``impact_connu`` vaut ``False``, sur place.

    Un bilan écrit avant que ces blocs portent ``null`` (développement de la 0.25.0) avait des zéros :
    les additionner donnerait un faux « 0 $ » dans le consolidé.
    """
    for m in modeles:
        if m.get("prix_connu") is False:
            m["cout"] = m["cout_sans_cache"] = None
        if m.get("impact_connu") is False:
            m["impact"] = None


def totaux_machine(modeles: list[dict]) -> dict:
    """Totaux toutes catégories confondues, pour la ligne d'une machine dans la vue consolidée."""
    t = {
        "appels": 0, "entree": 0, "ecrit_5m": 0, "ecrit_1h": 0, "lu": 0,
        "sortie_declaree": 0, "sortie": 0,
        "cout": {"entree": 0.0, "ecriture": 0.0, "lecture": 0.0, "sortie": 0.0},
        "cout_sans_cache": 0.0,
        "impact": {g: [0.0, 0.0] for g in mc.GRANDEURS},
    }
    for m in modeles:
        for champ in ("appels", "entree", "ecrit_5m", "ecrit_1h", "lu", "sortie_declaree", "sortie"):
            t[champ] += m[champ]
        if m["cout"] is not None:  # coût indisponible (Codex non tarifé) : exclu de la somme, signalé plus bas
            for poste in t["cout"]:
                t["cout"][poste] += m["cout"].get(poste, 0.0)
            t["cout_sans_cache"] += m["cout_sans_cache"]
        if m["impact"] is not None:
            for g in mc.GRANDEURS:
                t["impact"][g][0] += m["impact"][g][0]
                t["impact"][g][1] += m["impact"][g][1]
    t.update(mcx.marques_partielles(modeles))
    if t.get("cout_partiel") and len(t["modeles_sans_cout"]) == len(modeles):
        t["cout"] = t["cout_sans_cache"] = None
    if t.get("impact_partiel") and len(t["modeles_sans_impact"]) == len(modeles):
        t["impact"] = None
    return t


def chemin_gabarit() -> Path:
    """Gabarit du plugin, ou le fichier désigné par la variable d'environnement ``AGENT_COST_KIT_GABARIT_BILAN``.

    ``~`` est développé ; un chemin relatif se résout depuis le dossier courant.
    """
    voulu = os.environ.get(ENV_GABARIT)
    if not voulu:
        return GABARIT
    chemin = Path(voulu).expanduser().absolute()
    if chemin.is_dir():
        sys.exit(f"{ENV_GABARIT} : {chemin} est un dossier ; donner le chemin d'un fichier .html.")
    if not chemin.is_file():
        sys.exit(f"{ENV_GABARIT} : fichier introuvable : {chemin}")
    return chemin


def lire_gabarit() -> str:
    """Texte du gabarit, validé (UTF-8, point d'injection présent) ; à appeler avant d'écrire la moindre sortie."""
    source = chemin_gabarit()
    try:
        gabarit = source.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        sys.exit(f"Gabarit illisible : {source} n'est pas encodé en UTF-8.")
    except OSError as erreur:
        sys.exit(f"Gabarit illisible : {source} ({erreur})")
    if PLACEHOLDER not in gabarit:
        sys.exit(f"Gabarit sans point d'injection attendu ({PLACEHOLDER!r}) : {source}")
    return gabarit


def ecrire_html(bilan: dict, chemin: Path, langue: str = i18n.LANGUE_SOURCE, liens: dict[str, str] | None = None,
                gabarit: str | None = None) -> None:
    """Page du bilan dans ``langue`` ; ``liens`` {langue: nom de fichier} ajoute le sélecteur de langue."""
    chemin.write_text(page_html(bilan, langue, liens, gabarit), encoding="utf-8")


def page_html(bilan: dict, langue: str = i18n.LANGUE_SOURCE, liens: dict[str, str] | None = None,
              gabarit: str | None = None) -> str:
    """Texte de la page du bilan ; catalogue obsolète : arrêt avec le message qui cite le texte disparu."""
    if gabarit is None:
        gabarit = lire_gabarit()
    try:
        page = i18n.traduire_page(gabarit, langue, liens)
    except i18n.CatalogueObsolete as erreur:
        sys.exit(str(erreur))
    detail = bilan.get("detail")
    recos = bd.recommandations(detail["brut"], detail, langue) if detail and langue != i18n.LANGUE_SOURCE else None
    donnees = i18n.traduire_donnees(bilan, langue, recos)
    injection = json.dumps(donnees, ensure_ascii=False).replace("</", "<\\/")
    page = page.replace(PLACEHOLDER, f"const BILAN={injection};")
    # Étiquette de source : un bilan Vibe ou Antigravity (seul ou mixte) ne doit pas s'afficher « Claude Code ».
    sources = set(donnees.get("sources") or ["claude-code"])
    if sources != {"claude-code"}:
        catalogue = mcx.SOURCES_PAGE
        actives = [(nom, chemin) for cle, nom, chemin in catalogue if cle in sources]
        if actives:
            noms = [nom for nom, _ in actives]
            chemins = [chemin for _, chemin in actives]
            label = " + ".join(noms)
            if len(chemins) == 1:
                page = page.replace("~/.claude/projects", chemins[0])
            else:
                chemins_html = " + ".join(f"<code>{c}</code>" for c in chemins)
                page = page.replace("(<code>~/.claude/projects</code>)", f"({chemins_html})")
            if "claude-code" not in sources:
                page = page.replace("CLAUDE.md", "AGENTS.md")
            page = page.replace("Claude Code", label).replace("Claude-Code", label.replace(" ", "-"))
    return page


def noms_pages(base: str, langues: tuple[str, ...]) -> dict[str, str]:
    """``<base>.html`` pour le français, ``<base>.<langue>.html`` pour les autres."""
    return {l: f"{base}.html" if l == i18n.LANGUE_SOURCE else f"{base}.{l}.html" for l in langues}


def langues_demandees(valeur: str | None) -> tuple[str, ...]:
    """``fr,en,de`` -> ('fr', 'en', 'de') ; le français est toujours écrit, l'ordre suit ``i18n.LANGUES``."""
    demandees = {l.strip() for l in (valeur or ",".join(i18n.LANGUES)).split(",") if l.strip()}
    inconnues = demandees - set(i18n.LANGUES)
    if inconnues:
        sys.exit(f"Langue(s) inconnue(s) : {sorted(inconnues)} (possibles : {', '.join(i18n.LANGUES)}).")
    return tuple(l for l in i18n.LANGUES if l in demandees | {i18n.LANGUE_SOURCE})


def afficher_tableau(modeles: list[dict], titre: str, entete_codex: dict | None = None, entete_opencode: dict | None = None,
                     entete_copilot: dict | None = None, entete_kilo: dict | None = None) -> None:
    print(f"\n{titre}")
    print(f"{'modèle':28} {'input traité':>14} {'output':>10} {'coût $':>9} {'kgCO2e':>14}")
    for m in modeles:
        entree_tot = m["entree"] + m["ecrit_5m"] + m["ecrit_1h"] + m["lu"]
        cout_txt = (
            f"{'indispo.':>9}" if m["cout"] is None
            else f"{sum(m['cout'].values()):9.2f}" if m.get("prix_connu") is not False else f"{'N/A':>9}"
        )
        gwp = m["impact"]["gwp_gco2e"] if m["impact"] is not None else None
        if m["impact"] is None:
            gwp_txt = f"{'indispo.':>14}"
        elif m.get("impact_connu") is not False:
            gwp_txt = f"{mc.fourchette(gwp[0] / 1000, gwp[1] / 1000, 1):>14}"
        else:
            gwp_txt = f"{'N/A':>14}"
        print(f"{m['modele']:28} {entree_tot / 1e6:12.2f} M {m['sortie'] / 1e6:8.2f} M {cout_txt} {gwp_txt}")
    for modele, cle in mc.tarifs_anciens(m["modele"] for m in modeles if not m.get("source")):
        print(f"Tarif d'une version plus ancienne : {modele} au tarif de {cle} (compléter tarifs.json).")
    couv = couverture_modeles(modeles)
    if couv:
        total_tok = sum(m["entree"] + m["ecrit_5m"] + m["ecrit_1h"] + m["lu"] + m["sortie"] for m in modeles)
        if "prix_inconnu" in couv:
            p = couv["prix_inconnu"]
            part_p = f" ({p['tokens'] / total_tok:.1%})" if total_tok else ""
            print(f"Coût non chiffré (tarif public absent) : {p['tokens']:,} tokens{part_p} ({', '.join(p['modeles'])})")
        if "impact_non_estime" in couv:
            i = couv["impact_non_estime"]
            part_i = f" ({i['tokens'] / total_tok:.1%})" if total_tok else ""
            # Blocs OpenCode : ni profil ni famille (ou paramètre local invalide), pas seulement « absent d'EcoLogits ».
            opencode_ne = {m["modele"] for m in modeles if m.get("source") == mo.SOURCE} & set(i["modeles"])
            cause = ("sans profil ni famille, ou paramètre local invalide" if opencode_ne == set(i["modeles"])
                     else "absent d'EcoLogits, ou sans profil ni famille pour OpenCode" if opencode_ne else "absent d'EcoLogits")
            print(f"Impact non estimé ({cause}) : {i['tokens']:,} tokens{part_i} ({', '.join(i['modeles'])})")
        if "impact_proxy" in couv:
            x = couv["impact_proxy"]
            part_x = f" ({x['tokens'] / total_tok:.1%})" if total_tok else ""
            print(f"Impact estimé par proxy de famille (profil exact absent) : {x['tokens']:,} tokens{part_x} ({', '.join(x['modeles'])})")
    for ligne_codex in mcx.lignes_console(modeles, entete_codex):
        print(ligne_codex)
    for ligne_copilot in mcp.lignes_console(modeles, entete_copilot):
        print(ligne_copilot)
    for ligne_kilo in mk.lignes_console(modeles, entete_kilo):
        print(ligne_kilo)
    for ligne_opencode in mo.lignes_console(modeles, entete_opencode):
        print(ligne_opencode)


def compter_changements(fils: list[tuple[Path, list[dict]]], retenus: set[str]) -> int:
    """Changements de modèle dans un fil (voir ``mc.changements_modele``) dont le premier appel est retenu.

    Une session reprise recopie les réponses de l'ancienne : un changement est compté une fois (message.id).
    """
    return len({
        c["id"]
        for chemin, liste in fils
        for c in mc.changements_modele(chemin, liste, principal=chemin.parent.name != "subagents")
        if c["id"] in retenus
    })


def commande_collecte(options) -> int:
    du, au = getattr(options, "du", None), getattr(options, "au", None)
    detail = getattr(options, "detail", False)
    verifier_periode(du, au)
    mois = du[:7] if du else options.mois or mois_courant()
    libelle = f"{du} au {au}" if du else mois
    racines = liste_racines(options)
    projets = [p for racine in racines for p in projets_retenus(racine, options.dossier)]
    vibe = getattr(options, "vibe", None)
    antigravity = getattr(options, "antigravity", None)
    if vibe is not None and not vibe.is_dir():
        print(f"Aucun dossier de sessions Vibe sous {vibe}", file=sys.stderr)
        return 1
    if antigravity is not None and not antigravity.is_dir():
        print(f"Aucun dossier de sessions Antigravity sous {antigravity}", file=sys.stderr)
        return 1
    codex, codex_type = repertoire_codex(getattr(options, "codex", None))
    if codex is not None and not codex.is_dir():
        print(f"Aucun dossier de sessions Codex sous {codex}", file=sys.stderr)
        return 1
    # Copilot ou Kilo absent : avertissement et source écartée ; arrêt seulement si aucune autre source n'est demandée
    # (même règle qu'une base OpenCode illisible).
    absents: list[str] = []
    copilot, copilot_type = repertoire_copilot(getattr(options, "copilot", None))
    if copilot is not None and not copilot.is_dir():
        absents.append(f"Aucun dossier de sessions Copilot sous {copilot}")
        copilot = None
    kilo, kilo_type = dossiers_kilo(getattr(options, "kilo", None))
    if kilo is not None and not any(d.is_dir() for _, d in kilo):
        absents.append("Aucun dossier de tâches Kilo Code trouvé" + (f" sous {kilo[0][1]}" if kilo else ""))
        kilo = None
    opencode, opencode_type = base_opencode(getattr(options, "opencode", None))
    for message in absents:
        print(message, file=sys.stderr)
    if absents:
        if not projets and vibe is None and antigravity is None and codex is None and copilot is None and kilo is None and opencode is None:
            return 1  # seule(s) source(s) demandée(s) : rien à écrire
        print("Source(s) absente(s) écartée(s) du bilan ; les autres sources sont traitées.", file=sys.stderr)
    if not projets and vibe is None and antigravity is None and codex is None and copilot is None and kilo is None and opencode is None:
        print(f"Aucun dossier de transcriptions sous {', '.join(map(str, racines))}" + (f" pour {options.dossier}" if options.dossier else ""), file=sys.stderr)
        return 1
    fils: list[tuple[Path, list[dict]]] = []
    uniques_claude, infos = collecter_bruts(projets, detail, fils) if projets else ([], {})
    uniques = list(uniques_claude)
    bruts_vibe = collecter_bruts_vibe(vibe) if vibe is not None else []
    bruts_ag = collecter_bruts_antigravity(antigravity) if antigravity is not None else []
    if bruts_vibe or bruts_ag:
        uniques = uniques + bruts_vibe + bruts_ag
        uniques.sort(key=lambda a: mc.instant(a["ts"]))
        vus: dict[str, dict] = {}
        for a in uniques:
            vus.setdefault(a["id"], a)
        uniques = list(vus.values())
    retenus = retenir(uniques, mois, du, au)
    codex_retenus: list[dict] = []
    codex_infos: dict = {}
    if codex is not None:
        codex_appels, codex_infos = mcx.collecter(codex)
        codex_retenus = [a for a in codex_appels if dans_periode(a["ts"], mois, du, au)]
        if not codex_appels:
            print(f"Aucun usage Codex reconnaissable sous {codex} (token_usage_record ou token_count attendus).", file=sys.stderr)
    copilot_retenus: list[dict] = []
    copilot_infos: dict = {}
    if copilot is not None:
        copilot_appels, copilot_infos = mcp.collecter(copilot)
        copilot_retenus = [a for a in copilot_appels if dans_periode(a["ts"], mois, du, au)]
        if not copilot_appels:
            print(f"Aucun usage Copilot reconnaissable sous {copilot} (session.usage_record ou cumuls attendus).", file=sys.stderr)
    kilo_retenus: list[dict] = []
    kilo_infos: dict = {}
    if kilo is not None:
        kilo_appels, kilo_infos = mk.collecter(kilo)
        kilo_retenus = [a for a in kilo_appels if dans_periode(a["ts"], mois, du, au)]
        if not kilo_appels:
            print("Aucun appel Kilo Code reconnaissable (entrées api_req_started attendues).", file=sys.stderr)
    opencode_retenus: list[dict] = []
    opencode_infos: dict = {}
    if opencode is not None:
        try:
            opencode_retenus, opencode_infos = collecter_opencode(opencode, mois, du, au)
        except mo.ErreurOpenCode as erreur:
            print(f"OpenCode : {erreur}", file=sys.stderr)
            if not projets and vibe is None and antigravity is None and codex is None and copilot is None and kilo is None:
                return 1  # seule source demandée : rien à écrire
            print("OpenCode écarté du bilan ; les autres sources sont traitées.", file=sys.stderr)
            opencode = None
        else:
            if not opencode_retenus:
                print(f"Aucune session OpenCode pour {libelle}.", file=sys.stderr)
    if not retenus and not opencode_retenus and not copilot_retenus and not kilo_retenus and all(a["non_ventiles"] for a in codex_retenus):
        # Des tokens Codex non ventilés seuls ne font aucune ligne de modèle : pas de bilan vide.
        non_ventiles = sum(a["non_ventiles"] for a in codex_retenus)
        nombre = f"{non_ventiles:,}".replace(",", " ")
        suite = f" ({nombre} tokens Codex non ventilés seulement, sans détail par catégorie)" if non_ventiles else ""
        print(f"Aucun appel pour {libelle}{suite}.", file=sys.stderr)
        return 1
    ids_claude = {a["id"] for a in uniques_claude}
    ids_vibe = {a["id"] for a in bruts_vibe}
    ids_ag = {a["id"] for a in bruts_ag}
    sources = [
        nom
        for nom, present in (
            ("claude-code", any(a["id"] in ids_claude for a in retenus)),
            ("vibe", vibe is not None and any(a["id"] in ids_vibe for a in retenus)),
            ("antigravity", antigravity is not None and any(a["id"] in ids_ag for a in retenus)),
            (mcx.SOURCE, bool(codex_retenus)),
            (mcp.SOURCE, bool(copilot_retenus)),
            (mk.SOURCE, bool(kilo_retenus)),
            (mo.SOURCE, bool(opencode_retenus)),
        )
        if present
    ]
    modeles = par_modele(retenus, options.mix, options.methode)
    couverture = couverture_modeles(modeles)
    tous = sorted(retenus + codex_retenus + copilot_retenus + kilo_retenus + opencode_retenus, key=lambda a: mc.instant(a["ts"]))
    bilan = {
        "schema": SCHEMA,
        "machine": options.machine,
        "mois": mois,
        "sources": sources,
        **({"du": du, "au": au} if du else {}),
        "dossier": str(options.dossier.resolve()) if options.dossier else None,
        "genere_le": datetime.now(UTC).isoformat(timespec="seconds"),
        "premier_appel": tous[0]["ts"],
        "dernier_appel": tous[-1]["ts"],
        "mix": options.mix,
        "methode": options.methode,
        "modeles": modeles,
        "sessions": par_session(retenus, options.mix, options.methode),
        "prix": table_prix([m["modele"] for m in modeles]),
        **({"couverture": couverture} if couverture else {}),
    }
    if codex_retenus:
        modeles.extend(mcx.par_modele(codex_retenus, options.methode))
        bilan["codex"] = mcx.entete(codex_retenus, codex_infos, codex_type)
    if copilot_retenus:
        modeles.extend(mcp.par_modele(copilot_retenus, options.methode))
        bilan[mcp.SOURCE] = mcp.entete(copilot_retenus, copilot_infos, copilot_type)
    if kilo_retenus:
        modeles.extend(mk.par_modele(kilo_retenus, options.methode))
        bilan[mk.SOURCE] = mk.entete(kilo_retenus, kilo_infos, kilo_type)
    if opencode_retenus:
        modeles.extend(mo.par_modele(opencode_retenus, options.mix, options.methode, getattr(options, "mix_local", None)))
        bilan[mo.SOURCE] = mo.entete(opencode_retenus, opencode_infos, opencode_type)
        bilan["mix_local"] = getattr(options, "mix_local", None) or mo.MIX_LOCAL_DEFAUT
        couverture = couverture_modeles(modeles)
        if couverture:
            bilan["couverture"] = couverture
    bilan.update(mcx.marques_partielles(modeles))
    if detail:
        config = bd.charger_config(getattr(options, "config", None))
        bilan["detail"] = bd.construire(retenus, infos, config, options.mix, options.methode)
    jours_conserves, _ = retention.periode(racines[0].parent)
    try:
        debut = date.fromisoformat(du or f"{mois}-01")
    except ValueError:  # --mois mal formé : aucun appel retenu de toute façon
        debut = None
    limite = retention.horizon(jours_conserves, datetime.now(UTC))
    if debut is not None and debut < limite:
        print(retention.avertissement_periode(jours_conserves, debut, limite), file=sys.stderr)
        bilan["avertissements"] = ["periode_avant_horizon"]
    ecrire_bilan(bilan, options.out, f"{du}_{au}" if du else mois, options.machine,
                 langues_demandees(getattr(options, "langues", None)))
    afficher_tableau(modeles, f"Bilan {libelle} — {options.machine}", bilan.get(mcx.SOURCE), bilan.get(mo.SOURCE),
                     bilan.get(mcp.SOURCE), bilan.get(mk.SOURCE))
    changements = compter_changements(fils, {a["id"] for a in retenus})
    if changements:
        print(f"Changements de modèle dans un fil : {changements} (détail : mesurer_couts.py).")
    return 0


def ecrire_bilan(bilan: dict, out: Path, periode: str, suffixe: str, langues: tuple[str, ...] = i18n.LANGUES) -> None:
    """Écrit ``<periode>-<suffixe>.json``, ``.html`` (français) et ``.<langue>.html`` par autre langue dans ``out``."""
    gabarit = lire_gabarit()  # gabarit invalide : arrêt avant toute écriture (catalogue obsolète : plus bas, avant d'écrire aussi)
    if chemin_gabarit().resolve() != GABARIT.resolve() and langues != (i18n.LANGUE_SOURCE,):
        # Les catalogues de traduction suivent le gabarit du plugin, pas un gabarit personnalisé.
        print("Gabarit personnalisé : seule la page française est écrite (les catalogues suivent le gabarit du plugin).")
        langues = (i18n.LANGUE_SOURCE,)
    base = f"{periode}-{suffixe}"
    pages = noms_pages(base, langues)
    # Toutes les pages sont construites avant d'écrire : un catalogue obsolète arrête sans sortie partielle.
    textes = {nom: page_html(bilan, langue, pages if len(pages) > 1 else None, gabarit) for langue, nom in pages.items()}
    out.mkdir(parents=True, exist_ok=True)
    chemin_json = out / f"{base}.json"
    chemin_json.write_text(json.dumps(bilan, ensure_ascii=False, indent=2), encoding="utf-8")
    for nom, texte in textes.items():
        (out / nom).write_text(texte, encoding="utf-8")
    print(f"\nÉcrit : {chemin_json}" + "".join(f"\n        {out / nom}" for nom in pages.values()))


def charger_bilan(chemin: Path) -> dict:
    try:
        bilan = json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, ValueError) as erreur:
        sys.exit(f"{chemin} illisible : {erreur}")
    if bilan.get("schema") != SCHEMA:
        sys.exit(f"{chemin} : schema {bilan.get('schema')!r} inconnu (attendu {SCHEMA}).")
    return bilan


# <AAAA-MM>-<machine>.json ; les bilans de période (<du>_<au>-<machine>.json) n'en sont pas.
_BILAN_MENSUEL = re.compile(r"\d{4}-(?:0[1-9]|1[0-2])-(?!\d{2}_\d{4}-\d{2}-\d{2}-).+\.json")


def _est_bilan(chemin: Path) -> bool:
    try:
        bilan = json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(bilan, dict) and bilan.get("schema") == SCHEMA


def developper_fusion(entrees: list[str], mois: str | None = None) -> list[Path]:
    """Fichiers à fusionner : un dossier donne ses ``<mois>-*.json`` (hors ``*-consolide.json``) pour ``mois``,
    sinon pour l'unique mois présent ; plusieurs mois sans ``mois`` : code 2 avec la liste. Un fichier reste tel quel."""
    chemins: list[Path] = []
    for entree in entrees:
        dossier = Path(entree)
        if not dossier.is_dir():
            chemins.append(dossier)
            continue
        candidats = []
        for c in sorted(dossier.glob("*.json"), key=lambda p: p.name):
            if c.name.endswith("-consolide.json") or not _BILAN_MENSUEL.fullmatch(c.name):
                continue
            if not _est_bilan(c):
                print(f"{c} écarté : ce n'est pas un bilan {SCHEMA}.", file=sys.stderr)
                continue
            candidats.append(c)
        presents = sorted({c.name[:7] for c in candidats})
        choisi = mois or (presents[0] if len(presents) == 1 else None)
        if choisi is None:
            if presents:
                print(f"{dossier} contient plusieurs mois : {', '.join(presents)}. Précisez --mois.", file=sys.stderr)
            else:
                print(f"{dossier} ne contient aucun bilan <mois>-*.json à fusionner.", file=sys.stderr)
            raise SystemExit(2)
        retenus = [c for c in candidats if c.name.startswith(f"{choisi}-")]
        if not retenus:
            print(f"{dossier} : aucun bilan pour le mois {choisi} (mois présents : {', '.join(presents) or 'aucun'}).", file=sys.stderr)
            raise SystemExit(2)
        chemins.extend(retenus)
    return chemins


def commande_fusion(options) -> int:
    bilans = [charger_bilan(c) for c in developper_fusion(options.fusionner, getattr(options, "mois", None))]
    mois = {b["mois"] for b in bilans}
    if len(mois) > 1:
        sys.exit(f"Mois différents dans les bilans à fusionner : {sorted(mois)}.")
    periodes = {(b.get("du"), b.get("au")) for b in bilans}
    if len(periodes) > 1:
        sys.exit(f"Périodes différentes dans les bilans à fusionner : {sorted(periodes, key=str)}.")
    du, au = bilans[0].get("du"), bilans[0].get("au")
    machines = [b["machine"] for b in bilans]
    if len(set(machines)) != len(machines):
        sys.exit(f"Machine présente plusieurs fois : {machines}.")
    mixes = {b.get("mix", mc.MIX_DEFAUT) for b in bilans}
    if len(mixes) > 1:
        sys.exit(f"Mix électriques différents dans les bilans à fusionner : {sorted(mixes)}.")
    # Formule locale OpenCode : des blocs locaux calculés avec des mix ou des hypothèses différents se sommeraient sous
    # le libellé (et le mix) du premier ; refusé comme pour --mix. Un bilan sans bloc local ne contraint rien.
    hypotheses_locales = {json.dumps(m["hypotheses"], sort_keys=True) for b in bilans for m in b["modeles"]
                          if m.get("source") == mo.SOURCE and m.get("hypotheses")}
    if len(hypotheses_locales) > 1:
        sys.exit("Hypothèses locales OpenCode différentes dans les bilans à fusionner (mix local ou paramètres de la machine) : "
                 + " ; ".join(sorted(hypotheses_locales)) + ". Recalculez-les avec le même --mix-local et le même impact-opencode.json.")
    mixes_locaux = {json.loads(h)["mix_local"] for h in hypotheses_locales} or {b["mix_local"] for b in bilans if b.get("mix_local")}
    methodes = {b.get("methode", "ecologits") for b in bilans}
    if len(methodes) > 1:
        sys.exit(f"Méthodes d'impact différentes dans les bilans à fusionner : {sorted(methodes)}. Recalculez-les avec la même --methode.")
    dossiers = [b.get("dossier") for b in bilans]
    if None in dossiers and any(dossiers):
        sys.exit(f"Portées différentes : certains bilans couvrent tous les projets, d'autres un dossier ({dossiers}).")
    distincts = sorted({d for d in dossiers if d})
    mois_unique = next(iter(mois))
    vus: set[str] = set()
    premiere_machine: dict[str, str] = {}
    blocs_vus: dict[str, dict[str, dict]] = {}  # session → modèle → bloc de la copie retenue
    sessions_par_machine: list[set[str]] = []
    blocs_par_machine: list[list[dict]] = []
    for b in bilans:
        normaliser_inconnus(b["modeles"])
        sessions = b.get("sessions")
        if not sessions:
            # Clé absente (bilan antérieur) ou vide : aucun identifiant de session, on somme ``modeles`` tel quel.
            raison = "JSON sans clé sessions" if sessions is None else "clé sessions vide"
            print(f"Avertissement : dédoublonnage impossible pour {b['machine']} ({raison}).", file=sys.stderr)
            sessions_par_machine.append(set())
            blocs_par_machine.append(b["modeles"])
            continue
        for blocs in sessions.values():
            normaliser_inconnus(blocs)
        ids = set(sessions)
        sessions_par_machine.append(ids)
        # Une session déjà vue sur une machine précédente n'est comptée que sur la première (ordre des arguments) ;
        # ce que la copie écartée porte en plus est signalé, sinon la fusion perdrait des tokens en silence.
        for sid in ids & vus:
            blocs = {m["modele"]: m for m in sessions[sid]}
            divergence = sorted(set(blocs) - set(blocs_vus[sid]))
            if divergence:
                print(f"Avertissement : session {sid} déjà comptée sur {premiere_machine[sid]} ; "
                      f"modèles ignorés sur {b['machine']} : {', '.join(divergence)}.", file=sys.stderr)
            # Mêmes modèles, mais la copie écartée en a plus (session poursuivie sur l'autre PC) : appels ou tokens.
            perdus = {}
            for modele, bloc in blocs.items():
                if modele not in blocs_vus[sid]:
                    continue
                gardee = blocs_vus[sid][modele]
                ecarts = [f"{bloc.get(champ, 0) - gardee.get(champ, 0)} {libelle}" for champ, libelle in CHAMPS_ECART
                          if bloc.get(champ, 0) > gardee.get(champ, 0)]
                if ecarts:
                    perdus[modele] = ", ".join(ecarts)
            if perdus:
                detail = " ; ".join(f"{modele} : {ecart}" for modele, ecart in sorted(perdus.items()))
                print(f"Avertissement : session {sid} déjà comptée sur {premiere_machine[sid]} ; "
                      f"appels ou tokens ignorés sur {b['machine']} ({detail}) — relancer avec les bilans dans "
                      f"l'autre ordre si cette copie est la plus complète.", file=sys.stderr)
        contribution = [m for sid, blocs in sessions.items() if sid not in vus for m in blocs]
        for sid, blocs in sessions.items():
            if sid not in vus:
                premiere_machine[sid] = b["machine"]
                blocs_vus[sid] = {m["modele"]: m for m in blocs}
        vus |= ids
        # Blocs hors sessions (Codex, OpenCode) : ils passent à côté du dédoublonnage.
        contribution.extend(m for m in b["modeles"] if m.get("source") in mcx.SOURCES_BLOCS)
        blocs_par_machine.append(contribution)

    doublons = [sid for sid in vus if sum(sid in s for s in sessions_par_machine) > 1]
    if doublons:
        concernees = [b["machine"] for b, s in zip(bilans, sessions_par_machine)
                     if s and any(s & autre for autre in sessions_par_machine if autre is not s)]
        n = len(doublons)
        print(f"{n} session{'s' if n > 1 else ''} en double ({', '.join(concernees)})")

    modeles = sommer_blocs(blocs_par_machine)
    prix = {}
    for b in bilans:
        prix.update(b.get("prix", {}))
    couverture = couverture_modeles(modeles)
    consolide = {
        "schema": SCHEMA,
        "mois": mois_unique,
        "sources": sorted({s for b in bilans for s in b.get("sources", ["claude-code"])}),
        **({"du": du, "au": au} if du else {}),
        "genere_le": datetime.now(UTC).isoformat(timespec="seconds"),
        "premier_appel": min(b["premier_appel"] for b in bilans),
        "dernier_appel": max(b["dernier_appel"] for b in bilans),
        "dossier": " ; ".join(distincts) if distincts else None,
        "mix": mixes.pop(),
        "methode": methodes.pop(),
        **({"mix_local": next(iter(mixes_locaux))} if len(mixes_locaux) == 1 else {}),  # sans bloc local, mix différents : omis
        "machines": machines,
        "par_machine": [
            {"machine": b["machine"], **totaux_machine(b["modeles"])} for b in bilans
        ],
        "modeles": modeles,
        "prix": prix,
        **({"couverture": couverture} if couverture else {}),
    }
    if any(mcx.SOURCE in b for b in bilans):
        consolide[mcx.SOURCE] = mcx.fusionner_entetes([b[mcx.SOURCE] for b in bilans if mcx.SOURCE in b])
    if any(mcp.SOURCE in b for b in bilans):
        consolide[mcp.SOURCE] = mcx.fusionner_entetes([b[mcp.SOURCE] for b in bilans if mcp.SOURCE in b])
        consolide[mcp.SOURCE]["credits_aiu"] = round(sum(b[mcp.SOURCE].get("credits_aiu", 0) for b in bilans if mcp.SOURCE in b), 6)
    if any(mk.SOURCE in b for b in bilans):
        consolide[mk.SOURCE] = mcx.fusionner_entetes([b[mk.SOURCE] for b in bilans if mk.SOURCE in b])
        consolide[mk.SOURCE]["forks"] = sorted({f for b in bilans for f in b.get(mk.SOURCE, {}).get("forks", [])})
    if any(mo.SOURCE in b for b in bilans):
        consolide[mo.SOURCE] = mcx.fusionner_entetes([b[mo.SOURCE] for b in bilans if mo.SOURCE in b])
    consolide.update(mcx.marques_partielles(modeles))
    avertissements = sorted({a for b in bilans for a in b.get("avertissements", [])})
    if avertissements:  # clé absente si aucun bilan n'en porte (fixtures inchangées)
        consolide["avertissements"] = avertissements
    if all("detail" in b for b in bilans):
        config = bd.charger_config(getattr(options, "config", None))
        consolide["detail"] = bd.fusionner([b["detail"] for b in bilans], config, consolide["mix"], consolide["methode"])
    elif any("detail" in b for b in bilans):
        print("Avertissement : tous les bilans n'ont pas de détail (--detail), le consolidé n'en a pas.", file=sys.stderr)
    periode = f"{du}_{au}" if du else mois_unique
    ecrire_bilan(consolide, options.out, periode, "consolide", langues_demandees(getattr(options, "langues", None)))
    afficher_tableau(modeles, f"Bilan {du + ' au ' + au if du else mois_unique} — consolidé ({', '.join(machines)})",
                     consolide.get(mcx.SOURCE), consolide.get(mo.SOURCE), consolide.get(mcp.SOURCE), consolide.get(mk.SOURCE))
    return 0


def main() -> int:
    for flux in (sys.stdout, sys.stderr):
        flux.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    analyseur = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    analyseur.add_argument("--mois", help="AAAA-MM (défaut : mois UTC courant)")
    analyseur.add_argument("--dossier", type=Path, help="limite aux projets sous ce chemin (défaut : tous)")
    analyseur.add_argument("--du", metavar="AAAA-MM-JJ", help="premier jour (UTC, inclus), avec --au, dans le même mois ; exclusif avec --mois")
    analyseur.add_argument("--au", metavar="AAAA-MM-JJ", help="dernier jour (UTC, inclus)")
    analyseur.add_argument("--racine", type=Path, action="append", help="racine de transcriptions, répétable (défaut : ~/.claude/projects)")
    analyseur.add_argument("--vibe", type=Path, nargs="?", const=Path.home() / ".vibe" / "logs" / "session" / "unified", default=None,
                           help="ajoute les sessions Mistral Vibe sous ce dossier (défaut si --vibe sans valeur : ~/.vibe/logs/session/unified)")
    analyseur.add_argument("--antigravity", type=Path, nargs="?", const=Path.home() / ".gemini" / "antigravity" / "brain", default=None,
                           help="ajoute les sessions Antigravity sous ce dossier (défaut si --antigravity sans valeur : ~/.gemini/antigravity/brain)")
    analyseur.add_argument("--codex", nargs="?", const="", default=None, metavar="DOSSIER",
                           help="ajoute les sessions Codex sous ce dossier (défaut si --codex sans valeur : $CODEX_HOME/sessions, "
                                "sinon ~/.codex/sessions) ; coût en équivalent aux tarifs API OpenAI publics, impact non calculé")
    analyseur.add_argument("--copilot", nargs="?", const="", default=None, metavar="DOSSIER",
                           help="ajoute les sessions GitHub Copilot CLI de ce dossier (défaut si --copilot sans valeur : $COPILOT_HOME, "
                                "sinon ~/.copilot) ; coût en équivalent aux tarifs API publics, crédits AIU à part, impact non calculé")
    analyseur.add_argument("--kilo", nargs="?", const="", default=None, metavar="DOSSIER",
                           help="ajoute les tâches de l'extension Kilo Code de ce dossier tasks (défaut si --kilo sans valeur : tous les forks "
                                "VS Code trouvés) ; coût rapporté par Kilo, sinon équivalent aux tarifs API publics, impact non calculé")
    analyseur.add_argument("--opencode", nargs="?", const="", default=None, metavar="BASE",
                           help="ajoute les sessions OpenCode de cette base SQLite (défaut si --opencode sans valeur : $OPENCODE_DB, "
                                "sinon ~/.local/share/opencode/opencode.db) ; coût stocké par OpenCode, impact paramétrique des modèles hébergés et formule locale des modèles Ollama")
    analyseur.add_argument("--detail", action="store_true", help="ajoute le détail par projet, étape et rôle (JSON et sections 04 à 07)")
    analyseur.add_argument("--config", type=Path, default=bd.CONFIG_DEFAUT, help="config du détail (défaut : ~/.claude/cost-kit/bilan-config.json)")
    analyseur.add_argument("--machine", default=platform.node())
    analyseur.add_argument("--out", type=Path, default=Path.home() / ".claude" / "cost-kit" / "bilans")
    analyseur.add_argument("--mix", choices=sorted(mc.MIX), default=mc.MIX_DEFAUT)
    analyseur.add_argument("--mix-local", choices=sorted(mc.MIX), default=mo.MIX_LOCAL_DEFAUT,
                           help="mix électrique des appels OpenCode vers un modèle Ollama local (défaut : FRA) ; --mix garde son sens pour le reste")
    analyseur.add_argument("--methode", choices=mc.METHODES, default=mc.METHODE_DEFAUT,
                           help="méthode d'impact : impactia (défaut, entrée comptée, expérimental) ou ecologits (sortie seule)")
    analyseur.add_argument("--langues", default=",".join(i18n.LANGUES),
                           help="pages HTML à écrire, séparées par des virgules (défaut : fr,en,de ; le français est toujours écrit)")
    analyseur.add_argument("--fusionner", nargs="+", metavar="JSON_OU_DOSSIER",
                           help="fusionne ces bilans (une machine chacun) ou les <mois>-*.json d'un dossier (avec --mois si plusieurs mois) au lieu de collecter")
    options = analyseur.parse_args()
    if options.mois and (options.du or options.au):
        analyseur.error("--mois est exclusif avec --du/--au.")
    if options.fusionner:
        # La fusion relit des JSON déjà collectés : une option de collecte serait ignorée en silence.
        # --mois reste admis pour choisir le mois d'un dossier à fusionner.
        avec_dossier = any(Path(c).is_dir() for c in options.fusionner)
        noms = ("du", "au") if avec_dossier else ("mois", "du", "au")
        ignorees = [f"--{nom.replace('_', '-')}" for nom in (*noms, "dossier", "racine", "vibe", "antigravity", "codex", "copilot", "kilo", "opencode")
                    if getattr(options, nom) is not None]
        if ignorees:
            analyseur.error(f"--fusionner relit des bilans déjà collectés, option(s) de collecte refusée(s) : {', '.join(ignorees)}.")
        return commande_fusion(options)
    return commande_collecte(options)


if __name__ == "__main__":
    raise SystemExit(main())
