"""Comparaison de deux à quatre sessions Claude Code côte à côte : d'où vient l'écart de coût.

Lit les mêmes transcriptions que ``mesurer_couts.py`` (``~/.claude/projects/<projet encodé>/``), sous-agents
inclus, et réutilise ses fonctions (``appels``, ``dedoublonner``, ``tarif_appel``) : aucun prix n'est recalculé ici.

Par session : modèles, nombre d'appels, pic de contexte, indicateur « pic x appels » (en millions de tokens),
tokens et coût par type (entrée, écriture 5 min, écriture 1 h, lecture, sortie), durée active, nombre et coût des
sous-agents (une sous-ligne par sous-agent), outils les plus appelés. Le verdict nomme la session la moins chère
et la plus rapide, puis décompose l'écart de coût entre la moins chère et chacune des autres par type de token.

La durée active additionne les écarts entre appels consécutifs (tous agents confondus) d'au plus 5 minutes :
une pause plus longue (le cache a expiré) n'est pas du temps de travail. Une durée nulle (un seul appel, ou
aucun écart de 5 minutes au plus) est « non mesurable » et ne compte pas pour le verdict « plus rapide ». Le pic de contexte est le plus haut
contexte (entrée + écriture + lecture) d'un appel de n'importe quel agent de la session ; « pic x appels » le
multiplie par le nombre total d'appels.

Usage :
    uv run --no-project python scripts/comparer_sessions.py --projet C:/chemin/du/depot \\
        --session 1a2b3c4d --session 5e6f7a8b --out mesures-couts/

Sorties : comparer-sessions.md et comparer-sessions.json dans --out. Aucun contenu de transcription n'est
recopié : seulement des identifiants de session, des modèles, des noms d'outils et de types d'agent.
Un préfixe inconnu, ambigu (plusieurs sessions) ou dont la session n'a aucun appel reconnu est nommé sur la sortie
d'erreur et écarté ; un préfixe qui retombe sur une session déjà retenue est dédoublonné (avec un message).
Code de sortie : 0 si au moins deux sessions sont comparées, 2 sinon, 1 sans transcription.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mesurer_couts import (  # noqa: E402
    TTL_S,
    agents_du_projet,
    appels,
    dedoublonner,
    dossier_transcriptions,
    instant,
    tarif_appel,
)

TYPES = ("entree", "ecriture_5m", "ecriture_1h", "lecture", "sortie")
LIBELLES = {
    "entree": "Entrée",
    "ecriture_5m": "Écriture 5 min",
    "ecriture_1h": "Écriture 1 h",
    "lecture": "Lecture",
    "sortie": "Sortie",
}
CHAMP_TOKENS = {"entree": "entree", "ecriture_5m": "ecrit_5m", "ecriture_1h": "ecrit_1h", "lecture": "lu", "sortie": "sortie"}
PAUSE_MAX_S = TTL_S["5m"]
MAX_OUTILS = 5
MIN_SESSIONS, MAX_SESSIONS = 2, 4
LIGNE_FIXE = "Compare l'effort, pas la qualité : pour la qualité, voir les bancs (`bancs/README.md`)."


def resoudre(dossier: Path, prefixes: list[str]) -> tuple[list[str], list[str], list[str], list[str]]:
    """(sessions retenues dans l'ordre des préfixes, préfixes inconnus, ambigus, en double)."""
    existantes = sorted(p.stem for p in dossier.glob("*.jsonl")) if dossier.is_dir() else []
    retenues: list[str] = []
    inconnus: list[str] = []
    ambigus: list[str] = []
    doubles: list[str] = []
    for prefixe in prefixes:
        trouvees = [s for s in existantes if s.startswith(prefixe)] if prefixe else []
        if not trouvees:
            inconnus.append(prefixe)
        elif len(trouvees) > 1:
            ambigus.append(prefixe)
        elif trouvees[0] in retenues:
            doubles.append(prefixe)
        else:
            retenues.append(trouvees[0])
    return retenues, inconnus, ambigus, doubles


def duree_active(horodatages: list[str]) -> float:
    """Somme des écarts d'au plus ``PAUSE_MAX_S`` entre appels consécutifs, en secondes."""
    instants = sorted(instant(t) for t in horodatages)
    total = 0.0
    for avant, apres in zip(instants, instants[1:]):
        ecart = (apres - avant).total_seconds()
        if ecart <= PAUSE_MAX_S:
            total += ecart
    return total


def cout_appels(liste: list[dict]) -> tuple[dict[str, int], dict[str, float]]:
    """(tokens par type, coût en $ par type) d'une liste d'appels, aux prix de ``tarif_appel``."""
    tokens = dict.fromkeys(TYPES, 0)
    cout = dict.fromkeys(TYPES, 0.0)
    for a in liste:
        tarif = tarif_appel(a)
        for t in TYPES:
            n = a[CHAMP_TOKENS[t]]
            tokens[t] += n
            cout[t] += n * tarif[t] / 1e6
    return tokens, cout


def analyser(dossier: Path, sessions: list[str]) -> list[dict]:
    bruts = []
    for session, ident, chemin, meta in agents_du_projet(dossier, sessions):
        liste = appels(chemin, details=True)
        if liste:
            bruts.append((session, ident, chemin, meta, liste))
    retenus, _ = dedoublonner(bruts)
    resultat = []
    for session in sessions:
        agents = [r for r in retenus if r[0] == session]
        tous = [a for r in agents for a in r[4]]
        tokens, cout = cout_appels(tous)
        pic = max((a["entree"] + a["ecrit_5m"] + a["ecrit_1h"] + a["lu"] for a in tous), default=0)
        sous_agents = []
        for _, ident, _, meta, gardes, _ in agents:
            if ident == "MAIN":
                continue
            c = sum(cout_appels(gardes)[1].values())
            sous_agents.append({"agent": ident[:8], "type": str(meta.get("agentType", "")) or "inconnu",
                                "appels": len(gardes), "cout_usd": c})
        sous_agents.sort(key=lambda s: (-s["cout_usd"], s["agent"]))
        outils = Counter(nom for a in tous for nom, _ in a["outils"])
        resultat.append({
            "session": session,
            "modeles": sorted({a["modele"] for a in tous}),
            "appels": len(tous),
            "pic_contexte": pic,
            "pic_x_appels_millions": pic * len(tous) / 1e6,
            "tokens": tokens,
            "couts": cout,
            "cout_usd": sum(cout.values()),
            "duree_active_s": duree_active([a["ts"] for a in tous]),
            "sous_agents": sous_agents,
            "outils": sorted(outils.items(), key=lambda x: (-x[1], x[0]))[:MAX_OUTILS],
        })
    return resultat


def verdict(sessions: list[dict]) -> dict:
    """Moins chère(s) au micro-dollar près, plus rapide(s) parmi les durées mesurables (> 0), écarts par type.

    Les écarts par type sont triés par valeur absolue décroissante (signe gardé) ; ``part`` est la part de chaque
    type dans la somme des écarts absolus, donc entre 0 et 100 %, même quand des types se compensent.
    """
    moins = round(min(s["cout_usd"] for s in sessions), 6)
    moins_cheres = [s["session"] for s in sessions if round(s["cout_usd"], 6) == moins]
    moins_chere = next(s for s in sessions if s["session"] == moins_cheres[0])
    mesurables = [s for s in sessions if s["duree_active_s"] > 0]
    plus_court = min((s["duree_active_s"] for s in mesurables), default=None)
    rapides = [s["session"] for s in mesurables if s["duree_active_s"] == plus_court]
    ecarts = []
    for s in sessions:
        if s is moins_chere:
            continue
        par_type = sorted(
            ({"type": t, "ecart_usd": s["couts"][t] - moins_chere["couts"][t]} for t in TYPES),
            key=lambda x: (-abs(x["ecart_usd"]), TYPES.index(x["type"])),
        )
        somme_abs = sum(abs(x["ecart_usd"]) for x in par_type)
        for x in par_type:
            x["part"] = abs(x["ecart_usd"]) / somme_abs if somme_abs > 0 else 0.0
        ecarts.append({"session": s["session"], "ecart_usd": s["cout_usd"] - moins_chere["cout_usd"], "par_type": par_type})
    return {"moins_chere": moins_chere["session"], "moins_cheres": moins_cheres, "plus_rapide": rapides, "ecarts": ecarts}


def _n(valeur: int) -> str:
    return f"{valeur:,}".replace(",", " ")


def _duree(secondes: float) -> str:
    if secondes <= 0:
        return "non mesurable"
    minutes, reste = divmod(round(secondes), 60)
    return f"{minutes} min {reste:02d} s"


def _egalite(court: dict[str, str], liste: list[str]) -> str:
    if not liste:
        return "non mesurable."
    if len(liste) == 1:
        return f"`{court[liste[0]]}`."
    return " et ".join(f"`{court[x]}`" for x in liste) + " (égalité)."


def construire(sessions: list[dict], v: dict, inconnus: list[str], projet_nom: str,
               ambigus: list[str] | None = None, sans_appel: list[str] | None = None) -> tuple[dict, str]:
    ambigus = ambigus or []
    sans_appel = sans_appel or []
    noms = [s["session"][:8] for s in sessions]
    court = {s["session"]: s["session"][:8] for s in sessions}
    md = [f"# Comparaison de sessions : {projet_nom}", ""]
    if inconnus:
        md += ["Préfixes inconnus, non comparés : " + ", ".join(f"`{p}`" for p in inconnus) + ".", ""]
    if ambigus:
        md += ["Préfixes ambigus (plusieurs sessions), non comparés : " + ", ".join(f"`{p}`" for p in ambigus) + ".", ""]
    if sans_appel:
        md += ["Sessions sans appel reconnu, non comparées : " + ", ".join(f"`{p[:8]}`" for p in sans_appel) + ".", ""]
    md += [
        "Coûts en équivalent API, sous-agents inclus.", "",
        "| | " + " | ".join(f"`{n}`" for n in noms) + " |",
        "|---|" + "---|" * len(sessions),
        "| Modèles | " + " | ".join(", ".join(s["modeles"]) for s in sessions) + " |",
        "| Appels | " + " | ".join(str(s["appels"]) for s in sessions) + " |",
        "| Pic de contexte | " + " | ".join(_n(s["pic_contexte"]) + " tokens" for s in sessions) + " |",
        "| Pic × appels | " + " | ".join(f"{s['pic_x_appels_millions']:.3f} M" for s in sessions) + " |",
    ]
    for t in TYPES:
        md.append(f"| {LIBELLES[t]} | " + " | ".join(f"{_n(s['tokens'][t])} · {s['couts'][t]:.4f} $" for s in sessions) + " |")
    md += [
        "| **Coût total** | " + " | ".join(f"**{s['cout_usd']:.4f} $**" for s in sessions) + " |",
        "| Durée active | " + " | ".join(_duree(s["duree_active_s"]) for s in sessions) + " |",
        "| Sous-agents | " + " | ".join(
            f"{len(s['sous_agents'])} · {sum(x['cout_usd'] for x in s['sous_agents']):.4f} $" for s in sessions) + " |",
        "", "## Sous-agents", "",
    ]
    if any(s["sous_agents"] for s in sessions):
        for s in sessions:
            if not s["sous_agents"]:
                continue
            md.append(f"- `{court[s['session']]}` : {len(s['sous_agents'])} sous-agent(s), "
                      f"{sum(x['cout_usd'] for x in s['sous_agents']):.4f} $")
            for x in s["sous_agents"]:
                md.append(f"  - {x['type']} (`{x['agent']}`) : {x['appels']} appel(s), {x['cout_usd']:.4f} $")
    else:
        md.append("Aucun sous-agent.")
    md += ["", "## Outils les plus appelés", ""]
    for s in sessions:
        liste = ", ".join(f"{nom} ({n})" for nom, n in s["outils"]) or "aucun"
        md.append(f"- `{court[s['session']]}` : {liste}")
    md += [
        "", "## Verdict", "",
        "- Moins chère : " + _egalite(court, v["moins_cheres"]),
        "- Plus rapide : " + _egalite(court, v["plus_rapide"]),
    ]
    for e in v["ecarts"]:
        titre = (f"Écart de `{court[e['session']]}` avec la moins chère : {e['ecart_usd']:.4f} $, "
                 "par type de token, le plus gros d'abord :")
        md += ["", titre, ""]
        for x in e["par_type"]:
            part = f" ({x['part'] * 100:.0f} %)" if x["part"] > 0 else ""
            md.append(f"- {LIBELLES[x['type']]} : {x['ecart_usd']:.4f} ${part}")
    md += ["", LIGNE_FIXE]
    donnees = {
        "sessions": [
            {
                "session": s["session"],
                "modeles": s["modeles"],
                "appels": s["appels"],
                "pic_contexte": s["pic_contexte"],
                "pic_x_appels_millions": round(s["pic_x_appels_millions"], 6),
                "types": {t: {"tokens": s["tokens"][t], "cout_usd": round(s["couts"][t], 6)} for t in TYPES},
                "cout_usd": round(s["cout_usd"], 6),
                "duree_active_s": round(s["duree_active_s"], 1),
                "sous_agents": {
                    "nombre": len(s["sous_agents"]),
                    "cout_usd": round(sum(x["cout_usd"] for x in s["sous_agents"]), 6),
                    "detail": [{**x, "cout_usd": round(x["cout_usd"], 6)} for x in s["sous_agents"]],
                },
                "outils": [{"nom": nom, "appels": n} for nom, n in s["outils"]],
            }
            for s in sessions
        ],
        "verdict": {
            "moins_chere": v["moins_chere"],
            "moins_cheres": v["moins_cheres"],
            "plus_rapide": v["plus_rapide"],
            "ecarts": [
                {"session": e["session"], "ecart_usd": round(e["ecart_usd"], 6),
                 "par_type": [{"type": x["type"], "ecart_usd": round(x["ecart_usd"], 6), "part": round(x["part"], 6)}
                              for x in e["par_type"]]}
                for e in v["ecarts"]
            ],
        },
        "prefixes_inconnus": inconnus,
        "prefixes_ambigus": ambigus,
        "sessions_sans_appel": sans_appel,
        "avertissement": LIGNE_FIXE,
    }
    return donnees, "\n".join(md) + "\n"


def main() -> int:
    for flux in (sys.stdout, sys.stderr):
        flux.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    analyseur = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    analyseur.add_argument("--projet", type=Path, default=None, help="dossier du dépôt (défaut : dossier courant)")
    analyseur.add_argument("--racine", type=Path, default=Path.home() / ".claude" / "projects")
    analyseur.add_argument("--session", action="append", default=[], help="préfixe d'une session, 2 à 4 fois")
    analyseur.add_argument("--out", type=Path, default=Path("mesures-couts"))
    options = analyseur.parse_args()
    if not MIN_SESSIONS <= len(options.session) <= MAX_SESSIONS:
        analyseur.error(f"--session se répète de {MIN_SESSIONS} à {MAX_SESSIONS} fois")
    projet = options.projet or Path.cwd()
    dossier = dossier_transcriptions(projet, options.racine)
    if not dossier.is_dir():
        print(f"Aucune transcription sous {dossier}", file=sys.stderr)
        return 1
    sessions, inconnus, ambigus, doubles = resoudre(dossier, options.session)
    if inconnus:
        print("Préfixe(s) de session inconnu(s) : " + ", ".join(inconnus), file=sys.stderr)
    if ambigus:
        print("Préfixe(s) de session ambigu(s) (plusieurs sessions correspondent) : " + ", ".join(ambigus), file=sys.stderr)
    if doubles:
        print("Préfixe(s) en double, session déjà retenue : " + ", ".join(doubles), file=sys.stderr)
    resultat = analyser(dossier, sessions) if len(sessions) >= MIN_SESSIONS else []
    sans_appel = [s["session"] for s in resultat if s["appels"] == 0]
    if sans_appel:
        print("Session(s) sans appel reconnu : " + ", ".join(sans_appel), file=sys.stderr)
    resultat = [s for s in resultat if s["appels"] > 0]
    if len(resultat) < MIN_SESSIONS:
        print(f"Rien n'est comparé : il faut au moins {MIN_SESSIONS} sessions distinctes.", file=sys.stderr)
        return 2
    donnees, markdown = construire(resultat, verdict(resultat), inconnus, projet.resolve().name, ambigus, sans_appel)
    options.out.mkdir(parents=True, exist_ok=True)
    (options.out / "comparer-sessions.md").write_text(markdown, encoding="utf-8")
    (options.out / "comparer-sessions.json").write_text(json.dumps(donnees, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
