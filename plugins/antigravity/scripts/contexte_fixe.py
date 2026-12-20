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
"""

from __future__ import annotations

import argparse
import json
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
    options = analyseur.parse_args()
    if options.jours < 1:
        analyseur.error("--jours doit valoir au moins 1")
    projet = options.projet or Path.cwd()
    fin = instant(options.fin) if options.fin else datetime.now(UTC)
    if fin.tzinfo is None:
        fin = fin.replace(tzinfo=UTC)
    if not dossier_transcriptions(projet, options.racine).is_dir():
        print(f"Aucune transcription sous {dossier_transcriptions(projet, options.racine)}", file=sys.stderr)
        return 1
    resultat = analyser(projet, options.racine, options.session, options.jours, fin)
    donnees, markdown = construire(resultat, projet.resolve().name)
    options.out.mkdir(parents=True, exist_ok=True)
    (options.out / "contexte-fixe.md").write_text(markdown, encoding="utf-8")
    (options.out / "contexte-fixe.json").write_text(json.dumps(donnees, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
