"""Contexte fixe des agents Claude Code et capacités chargées sans usage observé.

Lit les mêmes transcriptions que ``mesurer_couts.py`` (``~/.claude/projects/<projet encodé>/``) et dit,
par type d'agent et sur une période :

- combien de tokens sont relus à chaque appel avant tout travail, par source : prompt système
  (``prompt_snapshot``), ``CLAUDE.md`` et consignes (``instructions``), liste des skills
  (``skill_listing``), consignes des serveurs MCP (``mcp_instructions_delta``), noms d'outils différés
  (``deferred_tools_delta``), et un reste estimé (schémas d'outils, consigne de l'agent : tout ce que
  la transcription n'enregistre pas) ;
- ce que ce contexte coûte (équivalent API, prix de ``mesurer_couts.tarif_appel``) ;
- les skills jamais invoqués et les serveurs MCP sans appel d'outil, au plus 10 candidats classés par gain
  estimé sur 30 jours. Le rapport dit « aucun usage observé » et ne modifie aucun réglage.

Les schémas JSON des outils ne sont pas dans les transcriptions : seule la différence entre la taille exacte
du prompt du premier appel et les parties mesurées donne le reste. Une transcription sans entrée
``attachment`` (versions anciennes) donne « indisponible » (``null`` en JSON), jamais zéro.

Conversion caractères -> tokens : par différence quand un attachement connu arrive seul entre deux appels
consécutifs (ratio médian des cas de la période), sinon fourchette de 2,2 à 4,0 caractères par token
(décision du run du 2026-12-20 : 2,4 mesuré sur 30 cas, surtout des listes de skills en français).

Usage :
    uv run --no-project python scripts/contexte_fixe.py --projet C:/chemin/du/depot --jours 30 --out mesures-couts/

Sorties : contexte-fixe.md et contexte-fixe.json dans --out. Aucun contenu de transcription n'est recopié :
seulement des noms de skills, de serveurs MCP et d'agents.

Outils des sous-agents (audit réversible) :
    --proposer               outils de la liste ``tools:`` sans usage observé sur au moins 10 exécutions
                             (sorties outils-agents.md et outils-agents.json dans --out) ;
    --appliquer AGENT [--oui]  retire ces outils de la ligne ``tools:`` d'un agent de projet ou d'utilisateur
                             (aperçu par défaut ; sauvegarde et journal dans .claude/cost-kit/sauvegardes/) ;
    --annuler AGENT [--forcer] restaure l'état d'origine ;
    --accueil DOSSIER        dossier personnel (défaut : ~), pour ~/.claude/agents/ et les plugins.
Codes : 0 succès, 1 aucune transcription, 2 refus (raison sur stderr).
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import re
import statistics
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mesurer_couts import (  # noqa: E402
    agents_du_projet,
    appels,
    dedoublonner,
    dossier_transcriptions,
    instant,
    tarif_appel,
)

UTC = timezone.utc  # noqa: UP017 - datetime.UTC n'existe qu'à partir de Python 3.11
CAR_PAR_TOKEN_MIN = 2.2  # fourchette sans calibration : 2,2 à 4,0 caractères par token (décision du run du 2026-12-20)
CAR_PAR_TOKEN_MAX = 4.0
JOURS_DEFAUT = 30
MAX_CANDIDATS = 10
CALIBRATION_RESULTATS_MAX = 0.1  # un cas de calibration est écarté si les résultats d'outil et attachements inconnus de l'intervalle pèsent plus de 10 % de l'attachement
SOURCES = ("prompt", "instructions", "skills", "mcp", "outils")
LIBELLES = {
    "prompt": "Prompt système",
    "instructions": "CLAUDE.md et consignes",
    "skills": "Liste des skills",
    "mcp": "Consignes MCP",
    "outils": "Noms d'outils différés",
}
ATTACHEMENT_SOURCE = {
    "prompt_snapshot": "prompt",
    "instructions": "instructions",
    "skill_listing": "skills",
    "mcp_instructions_delta": "mcp",
    "deferred_tools_delta": "outils",
}
CALIBRABLES = ("skill_listing", "deferred_tools_delta")


def normaliser_serveur(nom: str) -> str:
    """Nom de serveur tel qu'il apparaît dans ``mcp__<serveur>__<outil>`` (caractères hors [A-Za-z0-9_-] -> ``_``)."""
    return re.sub(r"[^A-Za-z0-9_-]", "_", nom)


def serveur_de(outil: str, connus: set[str]) -> str | None:
    """Serveur MCP d'un outil ``mcp__<serveur>__<outil>`` : le plus long serveur connu qui le préfixe ; à défaut,
    coupe au dernier ``__`` (un nom de serveur peut contenir ``__``, un nom d'outil rarement)."""
    if not outil.startswith("mcp__"):
        return None
    reste = outil[len("mcp__"):]
    candidats = [s for s in connus if reste.startswith(normaliser_serveur(s) + "__")]
    if candidats:
        return max(candidats, key=len)
    if "__" not in reste:
        return None
    return reste.rsplit("__", 1)[0]


def _lignes_skills(contenu: str) -> dict[str, int]:
    """{nom du skill: caractères de sa ligne (continuations comprises, saut de ligne compris)}."""
    poids: dict[str, int] = {}
    courant = None
    for ligne in contenu.split("\n"):
        m = re.match(r"- ([^:\s]+)", ligne)
        if m:
            courant = m.group(1)
            poids[courant] = len(ligne) + 1
        elif courant is not None:
            poids[courant] += len(ligne) + 1
    return poids


class Etat:
    """État cumulé du contexte fixe d'un agent, au fil de ses attachements."""

    def __init__(self) -> None:
        self.prompt: int | None = None
        self.instructions: dict[str, int] | None = None
        self.skills: dict[str, int] | None = None
        self.mcp: dict[str, int] | None = None
        self.outils: dict[str, int] | None = None

    def copie(self) -> dict:
        return {
            "prompt": self.prompt,
            "instructions": None if self.instructions is None else dict(self.instructions),
            "skills": None if self.skills is None else dict(self.skills),
            "mcp": None if self.mcp is None else dict(self.mcp),
            "outils": None if self.outils is None else dict(self.outils),
        }

    def appliquer(self, a: dict) -> int | None:
        """Applique un attachement ; renvoie ses caractères s'il est de type connu, sinon ``None``."""
        t = a.get("type")
        if t == "prompt_snapshot":
            sp = a.get("systemPrompt")
            if isinstance(sp, list):
                self.prompt = sum(len(x) if isinstance(x, str) else len(json.dumps(x)) for x in sp)
            else:
                self.prompt = len(str(sp or ""))
            return self.prompt
        if t == "instructions":
            if self.instructions is None:
                self.instructions = {}
            total = 0
            fichiers = a.get("files")
            for i, f in enumerate(fichiers if isinstance(fichiers, list) else []):
                if not isinstance(f, dict):
                    continue
                n = len(str(f.get("content") or ""))
                self.instructions[str(f.get("path") or i)] = n
                total += n
            return total
        if t == "skill_listing":
            if self.skills is None or a.get("isInitial"):
                self.skills = {}
            poids = _lignes_skills(str(a.get("content") or ""))
            for nom in a.get("names") or list(poids):
                self.skills[nom] = poids.get(nom, len(nom) + 3)
            for nom in a.get("removedNames") or []:
                self.skills.pop(nom, None)
            return len(str(a.get("content") or ""))
        if t == "mcp_instructions_delta":
            if self.mcp is None:
                self.mcp = {}
            noms = a.get("addedNames") or []
            blocs = a.get("addedBlocks") or a.get("addedServerInstructions") or []
            total = 0
            for i, nom in enumerate(noms):
                n = len(str(blocs[i])) if i < len(blocs) else 0
                self.mcp[nom] = n
                total += n
            for nom in a.get("removedNames") or []:
                self.mcp.pop(nom, None)
            return total
        if t == "deferred_tools_delta":
            if self.outils is None:
                self.outils = {}
            noms = a.get("addedNames") or []
            lignes = a.get("addedLines") or noms
            total = 0
            for i, nom in enumerate(noms):
                n = len(str(lignes[i] if i < len(lignes) else nom)) + 1
                self.outils[nom] = n
                total += n
            for nom in a.get("removedNames") or []:
                self.outils.pop(nom, None)
            return total
        return None


def lire_transcription(chemin: Path) -> dict:
    """Parcourt une transcription : état du contexte fixe à chaque appel, usages et cas de calibration.

    ``etats`` : {message.id: état au moment du premier enregistrement de l'appel} ;
    ``skills_invoques`` : noms invoqués (outil ``Skill`` ou commande ``/nom``) ; ``outils_appeles`` : noms des
    ``tool_use`` ; ``calibration`` : [(caractères, id appel précédent, id appel suivant, caractères des
    résultats d'outil et attachements inconnus de l'intervalle)] pour les attachements ``skill_listing`` et ``deferred_tools_delta`` arrivés
    seuls (sans autre attachement connu ni message de l'utilisateur) entre deux appels consécutifs.
    """
    etat = Etat()
    etats: dict[str, dict] = {}
    invoques: set[str] = set()
    outils: set[str] = set()
    calibration: list[tuple[int, str, str, int]] = []
    vus_attachement: set[str] = set()
    precedent: str | None = None
    entre: list[tuple[str, int]] = []  # attachements connus depuis le dernier appel : (type, caractères)
    caracteres_resultats = 0  # caractères des résultats d'outil et attachements inconnus depuis le dernier appel
    messages_utilisateur = 0  # messages de l'utilisateur (hors résultats d'outil) depuis le dernier appel
    instantane: dict | None = None
    sale = True
    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        try:
            e = json.loads(ligne)
        except ValueError:
            continue
        if not isinstance(e, dict):
            continue
        if e.get("type") == "attachment" and isinstance(e.get("attachment"), dict):
            a = e["attachment"]
            car = etat.appliquer(a)
            if car is not None:
                vus_attachement.add(a["type"])
                sale = True
                entre.append((str(a["type"]), car))
            else:
                # Attachement inconnu (date_change, rappel…) : il peut peser dans le prompt sans être mesuré ;
                # compté comme bruit du cas de calibration, au même titre qu'un résultat d'outil.
                caracteres_resultats += len(json.dumps(a, ensure_ascii=False))
            continue
        message = e.get("message")
        if not isinstance(message, dict):
            message = {}
        if message.get("role") == "assistant" and message.get("id"):
            for bloc in message.get("content") or []:
                if isinstance(bloc, dict) and bloc.get("type") == "tool_use":
                    nom = str(bloc.get("name"))
                    outils.add(nom)
                    saisie = bloc.get("input") if isinstance(bloc.get("input"), dict) else {}
                    if nom == "Skill" and saisie.get("skill"):
                        invoques.add(str(saisie["skill"]).lstrip("/"))
            mid = message["id"]
            if mid not in etats:
                if sale or instantane is None:
                    instantane, sale = etat.copie(), False
                etats[mid] = instantane
                if precedent is not None and entre and messages_utilisateur == 0 and all(t in CALIBRABLES for t, _ in entre):
                    calibration.append((sum(c for _, c in entre), precedent, mid, caracteres_resultats))
                entre, caracteres_resultats, messages_utilisateur = [], 0, 0
            precedent = mid
            continue
        if e.get("type") == "user":
            contenu = message.get("content")
            texte = contenu if isinstance(contenu, str) else " ".join(
                str(b.get("text", "")) for b in contenu or [] if isinstance(b, dict) and b.get("type") == "text"
            )
            for nom in re.findall(r"<command-name>/?([^<\s]+)</command-name>", texte):
                invoques.add(nom)
            if isinstance(contenu, list):
                for bloc in contenu:
                    if isinstance(bloc, dict) and bloc.get("type") == "tool_result":
                        corps = bloc.get("content")
                        caracteres_resultats += len(corps) if isinstance(corps, str) else len(json.dumps(corps))
            if isinstance(contenu, str) or any(isinstance(b, dict) and b.get("type") != "tool_result" for b in contenu or []):
                messages_utilisateur += 1
    return {"etats": etats, "skills_invoques": invoques, "outils_appeles": outils,
            "calibration": calibration, "attachements": vus_attachement}


def _somme(d: dict[str, int] | None) -> int | None:
    return None if d is None else sum(d.values())


def _chars_source(etat: dict, source: str) -> int | None:
    if source == "prompt":
        return etat["prompt"]
    return _somme(etat[source])


def serveurs_de_etat(etat: dict) -> dict[str, int]:
    """{serveur: caractères} : son bloc de consignes plus les lignes de ses outils différés."""
    connus = set(etat["mcp"] or {})
    poids: dict[str, int] = {nom: n for nom, n in (etat["mcp"] or {}).items()}
    for outil, n in (etat["outils"] or {}).items():
        s = serveur_de(outil, connus)
        if s is not None:
            poids[s] = poids.get(s, 0) + n
    return poids


def ratio_calibre(cas: list[float]) -> float | None:
    return statistics.median(cas) if cas else None


def analyser(projet: Path, racine: Path, sessions: list[str] | None, jours: int, fin: datetime) -> dict:
    dossier = dossier_transcriptions(projet, racine)
    debut = fin - timedelta(days=jours)
    bruts = []
    lecture: dict[tuple[str, str], dict] = {}
    if dossier.is_dir():
        for session, ident, chemin, meta in agents_du_projet(dossier, sessions):
            liste = appels(chemin)
            if liste:
                bruts.append((session, ident, chemin, meta, liste))
                lecture[(session, ident)] = lire_transcription(chemin)
    retenus, _ = dedoublonner(bruts)

    # Calibration : hausse du prompt entre deux appels consécutifs, hors sortie du premier.
    cas_ratio: list[float] = []
    for session, ident, _, _, _, tous in retenus:
        par_id = {a["id"]: a for a in tous}
        for car, avant, apres, resultats in lecture[(session, ident)]["calibration"]:
            a, b = par_id.get(avant), par_id.get(apres)
            if not a or not b or car <= 0 or resultats > CALIBRATION_RESULTATS_MAX * car:
                continue
            delta = (b["entree"] + b["ecrit_5m"] + b["ecrit_1h"] + b["lu"]) - (a["entree"] + a["ecrit_5m"] + a["ecrit_1h"] + a["lu"]) - a["sortie"]
            if delta > 0:
                cas_ratio.append(car / delta)
    ratio = ratio_calibre(cas_ratio)
    bas, haut = (ratio, ratio) if ratio else (CAR_PAR_TOKEN_MAX, CAR_PAR_TOKEN_MIN)  # tokens = car / ratio : bas = ratio haut

    def tokens(car: float) -> tuple[float, float, float]:
        return car / bas, car / haut, car / (ratio or (bas + haut) / 2)  # min, max, milieu

    # Une passe par appel de la période.
    groupes: dict[str, dict] = {}
    capacites: dict[tuple[str, str], dict] = {}
    sessions_usage: dict[str, dict] = defaultdict(lambda: {"skills": set(), "outils": set()})
    for session, ident, _, meta, gardes, tous in retenus:
        lu = lecture[(session, ident)]
        sessions_usage[session]["skills"] |= lu["skills_invoques"]
        sessions_usage[session]["outils"] |= lu["outils_appeles"]
        type_agent = str(meta.get("agentType", "")) or "inconnu"
        g = groupes.setdefault(type_agent, {"agents": 0, "appels": 0, "disponibles": set(), "car": defaultdict(float),
                                            "appels_source": defaultdict(int), "cout": defaultdict(float),
                                            "reste_min": 0.0, "reste_max": 0.0, "appels_reste": 0, "cout_total": 0.0,
                                            "agents_mesures": 0})
        g["agents"] += 1
        g["disponibles"] |= {ATTACHEMENT_SOURCE[t] for t in lu["attachements"]}
        premier = tous[0]
        e0 = lu["etats"].get(premier["id"])
        if e0 is None or not lu["attachements"]:
            g["appels"] += sum(1 for a in gardes if debut <= instant(a["ts"]) <= fin)
            continue
        g["agents_mesures"] += 1
        p0 = premier["entree"] + premier["ecrit_5m"] + premier["ecrit_1h"] + premier["lu"]
        parts0 = [tokens(_chars_source(e0, s) or 0) for s in SOURCES]
        reste_min = p0 - sum(p[1] for p in parts0)
        reste_max = p0 - sum(p[0] for p in parts0)
        mid0 = sum(p[2] for p in parts0)
        reste_mid = p0 - mid0
        for a in gardes:
            if not (debut <= instant(a["ts"]) <= fin):
                continue
            e = lu["etats"].get(a["id"])
            if e is None:
                continue
            tarif = tarif_appel(a)
            ecrit = a["ecrit_5m"] + a["ecrit_1h"]
            parts = {s: tokens(_chars_source(e, s)) if _chars_source(e, s) is not None else None for s in SOURCES}
            mid_i = sum(p[2] for p in parts.values() if p)
            fixe = max(0.0, p0 + (mid_i - mid0))  # exactement p0 tant que l'état ne change pas
            reecrit = ecrit >= fixe
            prix_tok = (tarif["ecriture_1h"] if a["ecrit_1h"] > 0 else tarif["ecriture_5m"]) if reecrit else tarif["lecture"]
            prix_tok /= 1e6
            g["appels"] += 1
            g["appels_reste"] += 1
            g["reste_min"] += reste_min
            g["reste_max"] += reste_max
            g["cout"]["reste"] += max(0.0, reste_mid) * prix_tok  # jamais de coût négatif
            g["cout_total"] += fixe * prix_tok
            for s in SOURCES:
                if parts[s] is not None:
                    g["car"][s] += _chars_source(e, s)
                    g["appels_source"][s] += 1
                    g["cout"][s] += parts[s][2] * prix_tok
            # Capacités chargées, par appel : poids en tokens et prix du token fixe de cet appel.
            for nom, car in (e["skills"] or {}).items():
                c = capacites.setdefault(("skill", nom), {"sessions": set(), "gain": 0.0, "poids": 0})
                c["sessions"].add(session)
                c["gain"] += tokens(car)[2] * prix_tok
                c["poids"] = max(c["poids"], round(tokens(car)[2]))
            for nom, car in serveurs_de_etat(e).items():
                c = capacites.setdefault(("mcp", nom), {"sessions": set(), "gain": 0.0, "poids": 0})
                c["sessions"].add(session)
                c["gain"] += tokens(car)[2] * prix_tok
                c["poids"] = max(c["poids"], round(tokens(car)[2]))
    # Capacités sans usage observé : aucun usage dans aucune session lue (session et sous-agents), qu'elle l'ait chargée ou non.
    candidats = []
    connus_par_session: dict[str, set[str]] = defaultdict(set)
    verifiables: set[str] = set()  # serveurs dont au moins un nom d'outil différé est rattaché
    for session, ident, _, _, _, _ in retenus:
        for e in lecture[(session, ident)]["etats"].values():
            declares = set(e["mcp"] or {})
            connus_par_session[session] |= declares
            for outil in e["outils"] or {}:
                s = serveur_de(outil, declares)
                if s is not None:
                    connus_par_session[session].add(s)
                    verifiables.add(s)
    for (genre, nom), c in capacites.items():
        if genre == "mcp" and nom not in verifiables:
            continue  # aucun outil rattaché : l'usage ne peut pas être vérifié, on ne cite rien
        employe = False
        for session, usage in sessions_usage.items():
            if genre == "skill":
                court = nom.split(":")[-1]
                employe |= any(u == nom or u.split(":")[-1] == court for u in usage["skills"])
            else:
                employe |= any(serveur_de(o, connus_par_session[session]) == nom for o in usage["outils"])
        if employe:
            continue
        candidats.append({
            "genre": genre,
            "nom": nom,
            "poids_tokens": c["poids"],
            "sessions": len(c["sessions"]),
            "gain_30j_usd": c["gain"] * 30 / jours,
        })
    candidats.sort(key=lambda c: (-c["gain_30j_usd"], c["genre"], c["nom"]))
    return {"groupes": groupes, "candidats": candidats[:MAX_CANDIDATS], "n_candidats": len(candidats),
            "ratio": ratio, "cas_calibration": len(cas_ratio), "jours": jours, "bornes": (bas, haut)}


def _fmt_tokens(bas: float, haut: float) -> str:
    if round(bas) == round(haut):
        return f"{round(bas):,}".replace(",", " ")
    return f"{round(bas):,}-{round(haut):,}".replace(",", " ")


def construire(resultat: dict, projet_nom: str) -> tuple[dict, str]:
    """Sortie JSON (clés figées) et Markdown."""
    bas, haut = resultat["bornes"]
    calibre = resultat["ratio"] is not None
    agents_json = []
    md = [f"# Contexte fixe des agents : {projet_nom}", ""]
    if calibre:
        md.append(f"Conversion : {resultat['ratio']:.2f} caractères par token, calibrée par différence sur "
                  f"{resultat['cas_calibration']} cas de la période.")
    else:
        md.append(f"Conversion : fourchette de {CAR_PAR_TOKEN_MIN:.1f} à {CAR_PAR_TOKEN_MAX:.1f} caractères par token "
                  "(aucun cas de calibration dans la période).")
    md += [
        (f"Période : {resultat['jours']} derniers jours. Coût en équivalent API ; la part fixe est payée au prix d'écriture du cache "
        "quand l'appel a réécrit le cache sur elle, au prix de lecture sinon."),
        "",
    ]
    if not resultat["groupes"]:
        md.append("Aucune transcription retenue.")
    for type_agent in sorted(resultat["groupes"]):
        g = resultat["groupes"][type_agent]
        sources_json: dict[str, dict | None] = {}
        lignes = []
        for s in SOURCES:
            n = g["appels_source"][s]
            if s not in g["disponibles"] or n == 0:
                sources_json[s] = None
                lignes.append(f"| {LIBELLES[s]} | indisponible | indisponible |")
                continue
            car = g["car"][s] / n
            tmin, tmax = car / bas, car / haut
            sources_json[s] = {"caracteres": round(car), "tokens_min": round(tmin), "tokens_max": round(tmax),
                               "cout_usd": round(g["cout"][s], 6)}
            lignes.append(f"| {LIBELLES[s]} | {_fmt_tokens(tmin, tmax)} | {g['cout'][s]:.4f} $ |")
        mesure = g["appels_reste"] > 0
        if mesure:
            rmin, rmax = g["reste_min"] / g["appels_reste"], g["reste_max"] / g["appels_reste"]
            rmax = max(0.0, rmax)  # jamais un nombre négatif : au pire « ≤ 0 »
            if rmin < 0:
                reste_json = {"tokens_min": None, "tokens_max": round(rmax), "estime": True, "cout_usd": round(g["cout"]["reste"], 6)}
                reste_txt = f"≤ {_fmt_tokens(rmax, rmax)} (estimé)"
            else:
                reste_json = {"tokens_min": round(rmin), "tokens_max": round(rmax), "estime": True, "cout_usd": round(g["cout"]["reste"], 6)}
                reste_txt = f"{_fmt_tokens(rmin, rmax)} (estimé)"
            lignes.append(f"| Reste (schémas d'outils, consigne de l'agent) | {reste_txt} | {g['cout']['reste']:.4f} $ |")
        else:
            reste_json = None
            lignes.append("| Reste (schémas d'outils, consigne de l'agent) | indisponible | indisponible |")
        cout = round(g["cout_total"], 6) if mesure else None
        agents_json.append({"type": type_agent, "agents": g["agents"], "appels": g["appels"], "sources": sources_json,
                            "reste": reste_json, "cout_usd": cout})
        md += [f"## {type_agent}", "",
               f"{g['agents']} agent(s), {g['appels']} appel(s) dans la période. "
               + (f"Contexte fixe : {cout:.4f} $." if cout is not None else "Contexte fixe : indisponible."),
               "", "| Source | Tokens relus par appel | Coût |", "|---|---|---|", *lignes, ""]
    md += ["## Capacités chargées sans usage observé", ""]
    if resultat["candidats"]:
        md += [
            (f"Aucun usage observé dans les sessions de la période (au plus {MAX_CANDIDATS}, par gain estimé sur 30 jours). "
            "Ce rapport ne juge pas de l'intérêt d'une capacité et ne modifie aucun réglage."),
            "",
            "| Capacité | Genre | Poids (tokens) | Sessions | Gain estimé sur 30 jours |",
            "|---|---|---|---|---|",
        ]
        for c in resultat["candidats"]:
            genre = "skill" if c["genre"] == "skill" else "serveur MCP"
            md.append(f"| `{c['nom']}` | {genre} | {c['poids_tokens']} | {c['sessions']} | {c['gain_30j_usd']:.4f} $ |")
    else:
        md.append("Aucun usage manquant observé : aucune capacité chargée sans usage dans la période.")
    donnees = {
        "jours": resultat["jours"],
        "conversion": {"car_par_token_min": CAR_PAR_TOKEN_MIN if not calibre else resultat["ratio"],
                       "car_par_token_max": CAR_PAR_TOKEN_MAX if not calibre else resultat["ratio"],
                       "cas_calibration": resultat["cas_calibration"]},
        "agents": agents_json,
        "sans_usage_observe": [
            {"genre": c["genre"], "nom": c["nom"], "poids_tokens": c["poids_tokens"], "sessions": c["sessions"],
             "gain_30j_usd": round(c["gain_30j_usd"], 6)}
            for c in resultat["candidats"]
        ],
    }
    return donnees, "\n".join(md) + "\n"


# --- Outils des sous-agents : proposer, appliquer, annuler -----------------------------------------------------

MIN_EXECUTIONS = 10
OUTIL_TOUJOURS_GARDE = "Read"
# Taille du schéma d'un outil intégré, en tokens (bas, haut). NON MESURÉ : les transcriptions n'enregistrent pas les
# schémas d'outils. Ordre de grandeur fixé au lot 0.36.0 (décision de l'orchestrateur, 2026-12-20) d'après la longueur
# relative des descriptions des outils intégrés de Claude Code : courtes (Glob, LSP), longues (Bash et PowerShell,
# qui portent les consignes git et PR ; TodoWrite). Sert seulement à une fourchette de gain marquée « estimation ».
TAILLE_SCHEMA_TOKENS: dict[str, tuple[int, int]] = {
    "Read": (300, 800),
    "Write": (200, 500),
    "Edit": (300, 700),
    "MultiEdit": (400, 900),
    "NotebookEdit": (200, 500),
    "Grep": (400, 900),
    "Glob": (150, 400),
    "LSP": (300, 800),
    "Bash": (1500, 4000),
    "PowerShell": (1500, 4000),
    "WebFetch": (200, 600),
    "WebSearch": (200, 600),
    "TodoWrite": (1000, 2500),
    "Task": (500, 1500),
    "Agent": (500, 1500),
}
TAILLE_SCHEMA_DEFAUT = (100, 1000)  # outil absent de la table (MCP, outil récent)
SOURCE_TAILLES = ("ordre de grandeur non mesuré de la taille des schémas d'outils (table TAILLE_SCHEMA_TOKENS de "
                  "scripts/contexte_fixe.py), multiplié par les appels de l'agent au prix de lecture du cache")
PLUGIN_KIT = "agent-cost-kit"
URL_ISSUES_KIT = "https://github.com/Aliquanto3/agent-cost-kit/issues"
BOM = b"\xef\xbb\xbf"
_NOM_OUTIL = re.compile(r"[A-Za-z0-9_.:*-]+")


class Refus(Exception):
    """Action refusée (code de sortie 2) ; le message donne la raison."""


def _sans_guillemets(texte: str) -> str:
    t = texte.strip()
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "'\"":
        return t[1:-1].strip()
    return t


def _nom_base(entree: str) -> str:
    """``Bash(git:*)`` -> ``Bash``."""
    return _sans_guillemets(entree).split("(", 1)[0].strip()


def lire_definition(contenu: bytes) -> dict:
    """Front matter d'un fichier d'agent, lu en octets.

    Retourne ``name``, ``outils`` (noms de la liste ``tools:``, ``None`` sans ligne ``tools:``), ``format`` (raison si
    la ligne ne peut pas être réécrite, sinon ``None``), ``corps`` (consigne après le front matter) et ``edition`` :
    (début, fin) en octets de la partie à réécrire, morceaux bruts et noms, quand le format est pris en charge.
    """
    res: dict = {"name": None, "outils": None, "format": None, "corps": "", "edition": None, "ligne": None}
    bom = BOM if contenu.startswith(BOM) else b""
    lignes = contenu[len(bom):].splitlines(keepends=True)
    fin = None
    if lignes and lignes[0].rstrip() == b"---":
        fin = next((i for i in range(1, len(lignes)) if lignes[i].rstrip() == b"---"), None)
    try:
        texte = contenu[len(bom):].decode("utf-8")
    except UnicodeDecodeError:
        res["format"] = "front matter illisible"
        return res
    if fin is None:
        res["format"] = "front matter illisible"
        res["corps"] = texte
        return res
    res["corps"] = b"".join(lignes[fin + 1:]).decode("utf-8")
    positions = [len(bom)]
    for ligne in lignes:
        positions.append(positions[-1] + len(ligne))
    lignes_tools = []
    for i in range(1, fin):
        ligne = lignes[i]
        if ligne.startswith(b"name:"):
            res["name"] = _sans_guillemets(ligne[5:].decode("utf-8"))
        elif ligne.startswith(b"tools:"):
            lignes_tools.append(i)
    if not lignes_tools:
        return res
    if len(lignes_tools) > 1:
        res["outils"] = []
        res["format"] = "plusieurs lignes tools:"
        return res
    i = lignes_tools[0]
    brut = lignes[i]
    corps_ligne = brut.rstrip(b"\r\n")
    res["ligne"] = corps_ligne.decode("utf-8")
    valeur = corps_ligne[len(b"tools:"):].decode("utf-8")
    tete = len(valeur) - len(valeur.lstrip(" \t"))
    queue = len(valeur) - len(valeur.rstrip(" \t"))
    v = valeur.strip(" \t")
    if not v:
        bloc = []
        for j in range(i + 1, fin):
            m = re.match(r"[ \t]*-[ \t]*(.+?)[ \t]*$", lignes[j].rstrip(b"\r\n").decode("utf-8"))
            if not m:
                break
            bloc.append(_nom_base(m.group(1)))
        res["outils"] = bloc
        res["format"] = "liste en bloc" if bloc else "valeur vide"
        return res
    crochets = v.startswith("[") and v.endswith("]")
    interieur = v[1:-1] if crochets else v
    morceaux = re.split(r",(?![^(]*\))", interieur)
    res["outils"] = [_nom_base(m) for m in morceaux if m.strip()]
    if "(" in interieur:
        res["format"] = "entrée avec parenthèses"
        return res
    noms = [_sans_guillemets(m) for m in morceaux]
    if (v.startswith("[") != v.endswith("]")) or not all(_NOM_OUTIL.fullmatch(n) for n in noms):
        res["format"] = "format non pris en charge"
        return res
    debut = positions[i] + len(b"tools:") + tete + (1 if crochets else 0)
    fin_octet = positions[i] + len(corps_ligne) - queue - (1 if crochets else 0)
    res["edition"] = (debut, fin_octet, morceaux, noms)
    return res


def reecrire(contenu: bytes, definition: dict, retirer: set[str]) -> bytes:
    """Contenu avec la valeur de ``tools:`` privée de ``retirer`` ; tout le reste identique à l'octet."""
    debut, fin, morceaux, noms = definition["edition"]
    gardes = [k for k, n in enumerate(noms) if n not in retirer]
    if not gardes:
        raise Refus("la liste tools: deviendrait vide")
    nouveaux = [morceaux[k] for k in gardes]

    def tete(t: str) -> str:
        return t[: len(t) - len(t.lstrip())]

    def queue(t: str) -> str:
        return t[len(t.rstrip()):]

    nouveaux[0] = tete(morceaux[0]) + nouveaux[0].lstrip()
    nouveaux[-1] = nouveaux[-1].rstrip() + queue(morceaux[-1])
    return contenu[:debut] + ",".join(nouveaux).encode("utf-8") + contenu[fin:]


def cite_dans(corps: str, outil: str) -> bool:
    """L'outil est nommé dans la consigne de l'agent, en mot entier ; un joker (``mcp__ctx__*``) l'est si l'un des
    noms qu'il couvre y figure."""
    if "*" in outil:
        return any(fnmatch.fnmatchcase(mot, outil) for mot in re.findall(r"[A-Za-z0-9_.:-]+", corps))
    return re.search(rf"(?<![A-Za-z0-9_]){re.escape(outil)}(?![A-Za-z0-9_])", corps) is not None


def _agents_dans(dossier: Path) -> dict[str, Path]:
    """{name: fichier} des ``*.md`` d'un dossier d'agents (premier fichier par ordre de nom)."""
    trouves: dict[str, Path] = {}
    if dossier.is_dir():
        for fichier in sorted(dossier.glob("*.md")):
            try:
                nom = lire_definition(fichier.read_bytes())["name"]
            except OSError:
                continue
            if nom and nom not in trouves:
                trouves[nom] = fichier
    return trouves


def trouver_agent(ident: str, projet: Path, accueil: Path) -> dict:
    """Origine d'un agent : projet (prioritaire), utilisateur, plugin (``<plugin>:<agent>``) ou introuvable."""
    for origine, base in (("projet", projet), ("utilisateur", accueil)):
        chemin = _agents_dans(base / ".claude" / "agents").get(ident)
        if chemin is not None:
            return {"origine": origine, "chemin": chemin, "base": base}
    if ":" in ident:
        plugin, _, court = ident.rpartition(":")
        dossier = accueil / ".claude" / "plugins"
        candidats = sorted(dossier.rglob(f"agents/{court}.md")) if dossier.is_dir() else []
        du_plugin = [c for c in candidats if plugin in c.parts]
        choisi = (du_plugin or candidats or [None])[-1]
        return {"origine": "plugin", "chemin": choisi, "base": accueil if choisi else None}
    return {"origine": "introuvable", "chemin": None, "base": None}


def _affichage(lieu: dict) -> str | None:
    """Chemin affiché sans dossier personnel : relatif au projet, ou ``~/…``."""
    if lieu["chemin"] is None:
        return None
    relatif = lieu["chemin"].relative_to(lieu["base"]).as_posix()
    return relatif if lieu["origine"] == "projet" else "~/" + relatif


def _employe(outil: str, appeles: set[str]) -> bool:
    return outil in appeles or any(fnmatch.fnmatchcase(a, outil) for a in appeles)


def _gain(retires: list[str], prix_lecture: float, jours: int) -> tuple[float, float] | None:
    if not retires or prix_lecture <= 0:
        return None
    bas = sum(TAILLE_SCHEMA_TOKENS.get(o, TAILLE_SCHEMA_DEFAUT)[0] for o in retires)
    haut = sum(TAILLE_SCHEMA_TOKENS.get(o, TAILLE_SCHEMA_DEFAUT)[1] for o in retires)
    return bas * prix_lecture * 30 / jours, haut * prix_lecture * 30 / jours


def proposer_agent(ident: str, usage: dict, projet: Path, accueil: Path, jours: int) -> dict:
    """Proposition pour un type d'agent : outils sans usage observé, liste resserrée, gain estimé."""
    lieu = trouver_agent(ident, projet, accueil)
    appeles = usage["outils"]
    p = {"agent": ident, "origine": lieu["origine"], "fichier": _affichage(lieu), "executions": usage["executions"],
         "appels": usage["appels"], "outils_declares": None, "outils_appeles": sorted(appeles), "proposes_au_retrait": [],
         "gardes_cites": [], "liste_resserree": None, "gain_30j_usd": None, "statut": "", "format": None}
    if lieu["origine"] == "introuvable":
        p["statut"] = "introuvable"
        return p
    definition = lire_definition(lieu["chemin"].read_bytes()) if lieu["chemin"] else None
    outils = definition["outils"] if definition else None
    p["outils_declares"] = outils
    if definition and definition["format"]:
        p["format"] = definition["format"]
    if usage["executions"] < MIN_EXECUTIONS:
        p["statut"] = "n_insuffisant"
        return p
    if lieu["origine"] == "plugin" and not outils:
        # Définition absente, ou sans tools: (tous les outils hérités) : la base est inconnue.
        p["liste_resserree"] = sorted(appeles | {OUTIL_TOUJOURS_GARDE})
        p["statut"] = "plugin_sans_base"
        return p
    if outils is None:
        p["statut"] = "sans_tools"
        return p
    corps = definition["corps"]
    candidats = [o for o in outils if o != OUTIL_TOUJOURS_GARDE and not _employe(o, appeles)]
    p["gardes_cites"] = [o for o in candidats if cite_dans(corps, o)]
    p["proposes_au_retrait"] = [o for o in candidats if o not in p["gardes_cites"]]
    p["liste_resserree"] = [o for o in outils if o not in p["proposes_au_retrait"]]
    p["gain_30j_usd"] = _gain(p["proposes_au_retrait"], usage["prix_lecture"], jours)
    p["statut"] = "propose" if p["proposes_au_retrait"] else "rien_a_retirer"
    return p


def analyser_outils(projet: Path, racine: Path, sessions: list[str] | None, jours: int, fin: datetime,
                    accueil: Path) -> dict:
    """Exécutions, appels et outils appelés de chaque type de sous-agent sur la période, puis propositions."""
    dossier = dossier_transcriptions(projet, racine)
    debut = fin - timedelta(days=jours)
    bruts = []
    if dossier.is_dir():
        for session, ident, chemin, meta in agents_du_projet(dossier, sessions):
            if ident == "MAIN":
                continue
            liste = appels(chemin, details=True)
            if liste:
                bruts.append((session, ident, chemin, meta, liste))
    retenus, _ = dedoublonner(bruts)
    usages: dict[str, dict] = {}
    sans_meta = 0
    for _, _, _, meta, gardes, _ in retenus:
        dans = [a for a in gardes if debut <= instant(a["ts"]) <= fin]
        if not dans:
            continue
        type_agent = str(meta.get("agentType") or "")
        if not type_agent:
            sans_meta += 1
            continue
        u = usages.setdefault(type_agent, {"executions": 0, "appels": 0, "outils": set(), "prix_lecture": 0.0})
        u["executions"] += 1
        u["appels"] += len(dans)
        for a in dans:
            u["outils"] |= {nom for nom, _ in a["outils"]}
            tarif = tarif_appel(a, strict_prix=False)
            if tarif is not None:
                u["prix_lecture"] += tarif["lecture"] / 1e6
    agents = [proposer_agent(ident, usages[ident], projet, accueil, jours) for ident in sorted(usages)]
    return {"jours": jours, "agents": agents, "sans_meta": sans_meta}


def _liste(noms: list[str] | None) -> str:
    return ", ".join(f"`{n}`" for n in noms) if noms else "aucun"


def _fmt_gain(gain) -> str:
    if not gain:
        return "indisponible"
    return f"{gain[0]:.4f}-{gain[1]:.4f} $ (estimation)"


def construire_outils(resultat: dict, projet_nom: str) -> tuple[dict, str]:
    """Sorties JSON et Markdown de ``--proposer``."""
    md = [
        f"# Outils des sous-agents : {projet_nom}", "",
        (f"Période : {resultat['jours']} derniers jours. Un outil de la liste `tools:` est proposé au retrait quand l'agent "
         f"ne l'a jamais appelé sur au moins {MIN_EXECUTIONS} exécutions : aucun usage observé, ce qui ne dit pas qu'il ne "
         f"sert jamais. `{OUTIL_TOUJOURS_GARDE}` n'est jamais proposé ; un outil nommé dans la consigne de l'agent est gardé."),
        f"Gain estimé sur 30 jours : estimation, {SOURCE_TAILLES}.", "",
    ]
    if not resultat["agents"]:
        md.append("Aucun sous-agent observé dans la période.")
    else:
        md += ["| Agent | Origine | Exécutions | Aucun usage observé (proposé au retrait) | Gain estimé sur 30 jours |",
               "|---|---|---|---|---|"]
        for p in resultat["agents"]:
            md.append(f"| `{p['agent']}` | {p['origine']} | {p['executions']} | {_liste(p['proposes_au_retrait'])} "
                      f"| {_fmt_gain(p['gain_30j_usd'])} |")
    for p in resultat["agents"]:
        md += ["", f"## `{p['agent']}`", ""]
        if p["fichier"]:
            md.append(f"- Fichier : `{p['fichier']}`")
        statut = p["statut"]
        if statut == "introuvable":
            md.append("- Définition introuvable (ni `.claude/agents/` du projet, ni `~/.claude/agents/`, ni plugin) : rien de proposé.")
            continue
        if statut == "n_insuffisant":
            md.append(f"- Pas assez d'exécutions, n = {p['executions']} : rien de proposé.")
            continue
        if statut == "sans_tools":
            md.append("- Pas de ligne `tools:` : l'agent hérite de tous les outils. Fichier non modifié.")
            continue
        if p["gardes_cites"]:
            md.append(f"- Sans usage observé mais nommés dans la consigne, gardés : {_liste(p['gardes_cites'])}")
        if statut == "rien_a_retirer":
            md.append("- Aucun outil sans usage observé à retirer.")
        if p["liste_resserree"] is not None and statut != "rien_a_retirer":
            md.append(f"- Liste `tools:` resserrée : `{', '.join(p['liste_resserree'])}`")
        if p["origine"] == "plugin":
            if statut == "plugin_sans_base":
                md.append("- Définition du plugin introuvable sous `~/.claude/plugins/` (ou sans `tools:`) : liste "
                          "d'origine inconnue, la liste resserrée est celle des outils appelés plus `Read`.")
            md.append(f"- Agent de plugin : proposition seule, jamais d'écriture. Une copie dans `.claude/agents/` "
                      f"créerait un agent distinct et ne remplacerait pas `{p['agent']}`.")
            if p["agent"].rpartition(":")[0] == PLUGIN_KIT:
                md.append(f"- Agent du kit : proposer ce resserrement par une issue ({URL_ISSUES_KIT}).")
        elif p["format"]:
            md.append(f"- Format non pris en charge ({p['format']}) : proposition seule, `--appliquer` refuse.")
        elif statut == "propose":
            md.append(f"- Appliquer : `--appliquer {p['agent']}` (aperçu), puis `--oui` pour écrire ; `--annuler {p['agent']}` "
                      "restaure l'état d'origine.")
    if resultat["sans_meta"]:
        md += ["", f"{resultat['sans_meta']} exécution(s) sans `.meta.json` : type d'agent inconnu (introuvable), rien de proposé."]
    agents_json = []
    for p in resultat["agents"]:
        q = dict(p)
        q["gain_30j_usd"] = ({"min": round(p["gain_30j_usd"][0], 6), "max": round(p["gain_30j_usd"][1], 6), "estimation": True}
                             if p["gain_30j_usd"] else None)
        agents_json.append(q)
    donnees = {
        "jours": resultat["jours"],
        "min_executions": MIN_EXECUTIONS,
        "estimation_gain": {"methode": SOURCE_TAILLES, "mesure": False,
                            "tailles_schema_tokens": {k: list(v) for k, v in TAILLE_SCHEMA_TOKENS.items()},
                            "taille_defaut_tokens": list(TAILLE_SCHEMA_DEFAUT)},
        "agents": agents_json,
        "sans_meta_json": resultat["sans_meta"],
    }
    return donnees, "\n".join(md) + "\n"


def ecrire_atomique(chemin: Path, donnees: bytes) -> None:
    """Écrit dans un temporaire du même dossier puis ``os.replace`` (REVIEW.md §4)."""
    chemin.parent.mkdir(parents=True, exist_ok=True)
    temporaire = chemin.with_name(f".{chemin.name}.{os.getpid()}.tmp")
    try:
        with open(temporaire, "wb") as f:
            f.write(donnees)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporaire, chemin)
    except BaseException:
        temporaire.unlink(missing_ok=True)
        raise


def creer_sauvegarde(dossier: Path, ident: str, contenu: bytes, quand: datetime) -> Path:
    """``<agent>-AAAAMMJJ-HHMMSS[-N].md`` créé en exclusif : jamais une sauvegarde existante écrasée."""
    dossier.mkdir(parents=True, exist_ok=True)
    racine_nom = f"{re.sub(r'[^A-Za-z0-9_.-]', '_', ident)}-{quand:%Y%m%d-%H%M%S}"
    for n in range(1000):
        chemin = dossier / (racine_nom + (f"-{n}" if n else "") + ".md")
        try:
            with open(chemin, "xb") as f:
                f.write(contenu)
        except FileExistsError:
            continue
        return chemin
    raise Refus(f"trop de sauvegardes nommées {racine_nom} dans {dossier.name}/")


def _dossier_sauvegardes(base: Path) -> Path:
    return base / ".claude" / "cost-kit" / "sauvegardes"


def lire_journal(dossier: Path) -> dict:
    """Journal des agents resserrés ; ``{"agents": {}}`` s'il n'existe pas. Illisible : refus."""
    chemin = dossier / "journal.json"
    if not chemin.exists():
        return {"version": 1, "agents": {}}
    try:
        journal = json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Refus(f"journal illisible ({chemin.name}) : rien n'est modifié") from e
    if not isinstance(journal, dict) or not isinstance(journal.get("agents"), dict):
        raise Refus(f"journal illisible ({chemin.name}) : rien n'est modifié")
    return journal


def _ecrire_journal(dossier: Path, journal: dict) -> None:
    ecrire_atomique(dossier / "journal.json", (json.dumps(journal, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def _empreinte(donnees: bytes) -> str:
    return hashlib.sha256(donnees).hexdigest()


def _cible(chemin: Path) -> Path:
    """Fichier réellement écrit : la cible d'un lien symbolique, pour ne jamais remplacer le lien par une copie."""
    return chemin.resolve() if chemin.is_symlink() else chemin


def appliquer(ident: str, projet: Path, racine: Path, sessions: list[str] | None, jours: int, fin: datetime,
              accueil: Path, oui: bool) -> int:
    """Retire de la ligne ``tools:`` les outils proposés ; aperçu sans ``oui``. Lève ``Refus`` (code 2)."""
    lieu = trouver_agent(ident, projet, accueil)
    if lieu["origine"] == "plugin":
        raise Refus(f"{ident} est un agent de plugin : proposition seule (--proposer). Une copie dans .claude/agents/ "
                    "créerait un agent distinct et ne le remplacerait pas.")
    if lieu["origine"] == "introuvable":
        raise Refus(f"{ident} introuvable : aucun .claude/agents/*.md du projet ni de l'utilisateur ne porte ce name:")
    chemin, base = lieu["chemin"], lieu["base"]
    dossier = _dossier_sauvegardes(base)
    journal = lire_journal(dossier)
    cle = chemin.relative_to(base).as_posix()
    if cle in journal["agents"]:
        raise Refus(f"{ident} est déjà resserré par cet outil : lancer --annuler {ident} d'abord")
    contenu = chemin.read_bytes()
    definition = lire_definition(contenu)
    if definition["outils"] is None and not definition["format"]:
        raise Refus(f"{ident} n'a pas de ligne tools: (il hérite de tous les outils) : fichier non modifié")
    if definition["format"]:
        raise Refus(f"format de tools: non pris en charge ({definition['format']}) : proposition seule")
    resultat = analyser_outils(projet, racine, sessions, jours, fin, accueil)
    p = next((a for a in resultat["agents"] if a["agent"] == ident), None)
    n = p["executions"] if p else 0
    if n < MIN_EXECUTIONS:
        raise Refus(f"pas assez d'exécutions de {ident}, n = {n} (au moins {MIN_EXECUTIONS})")
    retirer = p["proposes_au_retrait"]
    if not retirer:
        raise Refus(f"{ident} : aucun outil sans usage observé à retirer")
    nouveau = reecrire(contenu, definition, set(retirer))
    nouvelle_ligne = lire_definition(nouveau)["ligne"]
    print(f"{_affichage(lieu)} : retrait de {', '.join(retirer)} (aucun usage observé sur {n} exécutions ; "
          f"gain estimé sur 30 jours : {_fmt_gain(p['gain_30j_usd'])})")
    print(f"- {definition['ligne']}")
    print(f"+ {nouvelle_ligne}")
    if not oui:
        print("Aperçu seulement : rien n'est écrit. Relancer avec --oui pour écrire.")
        return 0
    if chemin.read_bytes() != contenu:
        raise Refus(f"{_affichage(lieu)} a changé pendant l'analyse : rien n'est écrit, relancer --appliquer")
    sauvegarde = creer_sauvegarde(dossier, ident, contenu, datetime.now())
    empreinte = _empreinte(nouveau)
    journal["agents"][cle] = {"agent": ident, "sauvegarde": sauvegarde.name, "empreinte": empreinte,
                              "retires": retirer, "applique_le": datetime.now(UTC).isoformat(timespec="seconds")}
    _ecrire_journal(dossier, journal)
    try:
        ecrire_atomique(_cible(chemin), nouveau)
    except BaseException:
        # Fichier d'agent inchangé : l'entrée de journal ne doit pas le déclarer resserré.
        del journal["agents"][cle]
        _ecrire_journal(dossier, journal)
        raise
    print(f"Écrit. Sauvegarde de l'état d'origine : {sauvegarde.name} ; pour revenir : --annuler {ident}")
    return 0


def annuler(ident: str, projet: Path, accueil: Path, forcer: bool) -> int:
    """Restaure l'état d'origine d'un agent resserré et retire son entrée du journal. Lève ``Refus`` (code 2)."""
    trouve = None
    for base in (projet, accueil):
        dossier = _dossier_sauvegardes(base)
        if not (dossier / "journal.json").exists():
            continue
        journal = lire_journal(dossier)
        cle = next((k for k, e in journal["agents"].items() if isinstance(e, dict) and e.get("agent") == ident), None)
        if cle is not None:
            trouve = (base, dossier, journal, cle)
            break
    if trouve is None:
        raise Refus(f"rien à annuler pour {ident} : aucune entrée au journal")
    base, dossier, journal, cle = trouve
    entree = journal["agents"][cle]
    nom_sauvegarde = str(entree.get("sauvegarde") or "")
    chemin = base / cle
    # Chemin normalisé sans suivre les liens : un fichier d'agent lié (dotfiles) reste accepté, une entrée qui sort
    # de .claude/agents/ (``..``, chemin absolu) est refusée.
    if (nom_sauvegarde in ("", ".", "..") or Path(nom_sauvegarde).name != nom_sauvegarde
            or Path(os.path.normpath(chemin)).parent != Path(os.path.normpath(base / ".claude" / "agents"))
            or not isinstance(entree.get("empreinte"), str)):
        raise Refus(f"journal illisible (entrée de {ident}) : rien n'est modifié")
    sauvegarde = dossier / nom_sauvegarde
    if not sauvegarde.is_file():
        raise Refus(f"sauvegarde d'origine introuvable ({nom_sauvegarde}) : rien n'est modifié. Pour lever le blocage, "
                    f"retirer à la main l'entrée {cle} de {dossier.name}/journal.json")
    original = sauvegarde.read_bytes()
    if chemin.exists():
        actuel = chemin.read_bytes()
        if _empreinte(actuel) != entree["empreinte"]:
            if not forcer:
                raise Refus(f"{cle} a été modifié depuis l'application : rien n'est touché. --forcer restaure l'original "
                            "après avoir sauvegardé la version modifiée.")
            copie = creer_sauvegarde(dossier, ident, actuel, datetime.now())
            print(f"Version modifiée sauvegardée : {copie.name}")
    elif not forcer:
        raise Refus(f"{cle} a disparu depuis l'application : --forcer le restaure dans son état d'origine")
    ecrire_atomique(_cible(chemin), original)
    del journal["agents"][cle]
    _ecrire_journal(dossier, journal)
    print(f"{cle} restauré dans son état d'origine (sauvegarde gardée : {nom_sauvegarde}).")
    return 0


def main() -> int:
    for flux in (sys.stdout, sys.stderr):
        flux.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    analyseur = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    analyseur.add_argument("--projet", type=Path, default=None, help="dossier du dépôt (défaut : dossier courant)")
    analyseur.add_argument("--racine", type=Path, default=Path.home() / ".claude" / "projects")
    analyseur.add_argument("--session", nargs="*", help="préfixes des sessions à retenir (défaut : toutes)")
    analyseur.add_argument("--jours", type=int, default=JOURS_DEFAUT, help="période en jours, jusqu'à maintenant (défaut : 30)")
    analyseur.add_argument("--fin", default=None, help="fin de la période, ISO 8601 (défaut : maintenant ; sert aux tests)")
    analyseur.add_argument("--out", type=Path, default=Path("mesures-couts"))
    actions = analyseur.add_mutually_exclusive_group()
    actions.add_argument("--proposer", action="store_true", help="outils des sous-agents sans usage observé (rapport seul)")
    actions.add_argument("--appliquer", metavar="AGENT", help="resserre la ligne tools: d'un agent de projet ou d'utilisateur (aperçu)")
    actions.add_argument("--annuler", metavar="AGENT", help="restaure l'état d'origine d'un agent resserré")
    analyseur.add_argument("--oui", action="store_true", help="avec --appliquer : écrit le fichier")
    analyseur.add_argument("--forcer", action="store_true", help="avec --annuler : restaure même si le fichier a changé")
    analyseur.add_argument("--accueil", type=Path, default=None, help="dossier personnel (défaut : ~)")
    options = analyseur.parse_args()
    if options.jours < 1:
        analyseur.error("--jours doit valoir au moins 1")
    projet = options.projet or Path.cwd()
    accueil = options.accueil or Path.home()
    fin = instant(options.fin) if options.fin else datetime.now(UTC)
    if fin.tzinfo is None:
        fin = fin.replace(tzinfo=UTC)
    try:
        if options.annuler:
            return annuler(options.annuler, projet, accueil, options.forcer)
        if not dossier_transcriptions(projet, options.racine).is_dir():
            print(f"Aucune transcription sous {dossier_transcriptions(projet, options.racine)}", file=sys.stderr)
            return 1
        if options.appliquer:
            return appliquer(options.appliquer, projet, options.racine, options.session, options.jours, fin, accueil,
                             options.oui)
    except Refus as e:
        print(f"Refus : {e}", file=sys.stderr)
        return 2
    except OSError as e:
        print(f"Erreur d'accès au fichier : {e}", file=sys.stderr)
        return 2
    if options.proposer:
        donnees, markdown = construire_outils(
            analyser_outils(projet, options.racine, options.session, options.jours, fin, accueil), projet.resolve().name)
        options.out.mkdir(parents=True, exist_ok=True)
        (options.out / "outils-agents.md").write_text(markdown, encoding="utf-8")
        (options.out / "outils-agents.json").write_text(json.dumps(donnees, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(markdown)
        return 0
    resultat = analyser(projet, options.racine, options.session, options.jours, fin)
    donnees, markdown = construire(resultat, projet.resolve().name)
    options.out.mkdir(parents=True, exist_ok=True)
    (options.out / "contexte-fixe.md").write_text(markdown, encoding="utf-8")
    (options.out / "contexte-fixe.json").write_text(json.dumps(donnees, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
