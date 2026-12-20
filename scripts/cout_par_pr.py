#!/usr/bin/env python3
"""Coût des agents par PR fusionnée, abandonnée, en cours ou sans PR.

Lit ``agents.csv`` et ``branches.csv`` d'un dossier de mesures (sortie de ``mesurer_couts.py``), regroupe les
agents par branche git, puis rattache chaque branche à sa PR par un seul ``gh pr list`` (``--hors-ligne FICHIER``
pour un JSON enregistré, sans réseau). Écrit ``cout_par_pr.md`` et ``cout_par_pr.json`` dans le dossier.

    python cout_par_pr.py [DOSSIER] [--repo PROPRIETAIRE/DEPOT] [--hors-ligne prs.json]

Sans ``--repo``, ``gh`` prend le dépôt du dossier courant : lancer depuis le projet mesuré.

Codes de sortie : 0 succès ; 1 fichier de mesures absent ; 2 JSON de PR illisible ou ``gh`` en échec.
Bibliothèque standard seulement.
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

LIMITE_PR = 1000
BRANCHES_PRINCIPALES = ("master", "main")
CHAMPS_GH = "number,headRefName,state,mergedAt,createdAt,title"
TOP = 5
ETATS = ("fusionné", "abandonné", "en cours")


def etat_pr(pr: dict) -> str:
    """Catégorie d'une PR : fusionnée (``mergedAt`` ou état MERGED), fermée sans fusion, ouverte."""
    etat = str(pr.get("state", "")).upper()
    if pr.get("mergedAt") or etat == "MERGED":
        return "fusionné"
    if etat == "CLOSED":
        return "abandonné"
    return "en cours"


def lire_csv(chemin: Path) -> list[dict]:
    with chemin.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def commande_gh(repo: str | None) -> list[str]:
    """Arguments de l'unique ``gh pr list``."""
    commande = ["gh", "pr", "list", "--state", "all", "--limit", str(LIMITE_PR), "--json", CHAMPS_GH]
    return commande + ["--repo", repo] if repo else commande


def charger_prs(hors_ligne: Path | None, repo: str | None = None) -> list[dict]:
    """Liste des PR : fichier JSON enregistré, ou un seul ``gh pr list``."""
    if hors_ligne is not None:
        texte = hors_ligne.read_text(encoding="utf-8")
    else:
        try:
            resultat = subprocess.run(
                commande_gh(repo), capture_output=True, text=True, encoding="utf-8", check=False,
            )
        except FileNotFoundError:
            raise ValueError("`gh` introuvable : l'installer, ou passer --hors-ligne FICHIER") from None
        if resultat.returncode != 0:
            raise ValueError(f"`gh pr list` a échoué : {resultat.stderr.strip()}")
        texte = resultat.stdout
    donnees = json.loads(texte)
    if not isinstance(donnees, list):
        raise ValueError("le JSON de PR doit être une liste")
    prs = [p for p in donnees if isinstance(p, dict)]
    for p in prs:
        try:
            p["number"] = int(p["number"])
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"PR sans numéro entier : {p!r:.120}") from None
    return prs


def choisir_pr(candidates: list[dict], jour: str) -> dict:
    """PR d'un agent parmi celles de sa branche.

    La plus récente dont la date de création précède le premier appel (``jour``, AAAA-MM-JJ). Si aucune ne le
    précède (travail fait avant l'ouverture de la première PR), la plus ancienne.
    """
    avant = [p for p in candidates if str(p.get("createdAt", ""))[:10] <= jour]
    if avant:
        return max(avant, key=lambda p: str(p.get("createdAt", "")))
    return min(candidates, key=lambda p: str(p.get("createdAt", "")))


def calculer(agents: list[dict], branches: list[dict], prs: list[dict]) -> dict:
    """Agrège coûts et comptes ; renvoie la structure écrite en JSON."""
    branche_de = {(b["session"], b["agent"]): (b.get("branche") or "") for b in branches}
    par_branche_pr: dict[str, list[dict]] = defaultdict(list)
    for p in prs:
        par_branche_pr[str(p.get("headRefName", ""))].append(p)

    par_pr: dict[int, dict] = {}
    sans_pr: dict[str, dict] = {}
    principale = {"agents": 0, "cout_usd": 0.0}
    sans_branche = {"agents": 0, "cout_usd": 0.0}
    for a in agents:
        cout = float(a.get("cout_usd") or 0)
        branche = branche_de.get((a["session"], a["agent"]), "")
        if str(a.get("type", "")) == "MAIN" or branche in BRANCHES_PRINCIPALES:
            # Session principale : orchestration, quelle que soit sa branche.
            principale["agents"] += 1
            principale["cout_usd"] += cout
        elif not branche:
            sans_branche["agents"] += 1
            sans_branche["cout_usd"] += cout
        elif branche in par_branche_pr:
            pr = choisir_pr(par_branche_pr[branche], str(a.get("jour", "")))
            ligne = par_pr.setdefault(
                int(pr["number"]),
                {"numero": int(pr["number"]), "titre": str(pr.get("title", "")), "branche": branche,
                 "etat": etat_pr(pr), "cout_usd": 0.0, "agents": 0, "passes_revue": 0},
            )
            ligne["cout_usd"] += cout
            ligne["agents"] += 1
            if str(a.get("type", "")).lower().endswith("reviewer"):
                ligne["passes_revue"] += 1
        else:
            ligne = sans_pr.setdefault(branche, {"branche": branche, "cout_usd": 0.0, "agents": 0})
            ligne["cout_usd"] += cout
            ligne["agents"] += 1

    synthese = {}
    for etat in ETATS:
        lignes = [p for p in par_pr.values() if p["etat"] == etat]
        synthese[etat] = {
            "prs": len(lignes),
            "agents": sum(p["agents"] for p in lignes),
            "cout_usd": round(sum(p["cout_usd"] for p in lignes), 4),
        }
    synthese["sans PR"] = {
        "branches": len(sans_pr),
        "agents": sum(b["agents"] for b in sans_pr.values()),
        "cout_usd": round(sum(b["cout_usd"] for b in sans_pr.values()), 4),
    }
    fusionne, abandonne = synthese["fusionné"]["cout_usd"], synthese["abandonné"]["cout_usd"]
    part = abandonne / (fusionne + abandonne) if fusionne + abandonne else None
    for p in par_pr.values():
        p["cout_usd"] = round(p["cout_usd"], 4)
    for b in sans_pr.values():
        b["cout_usd"] = round(b["cout_usd"], 4)
    return {
        "synthese": synthese,
        "part_abandonnee": None if part is None else round(part, 4),
        "orchestration_hors_story": {"agents": principale["agents"], "cout_usd": round(principale["cout_usd"], 4)},
        "sans_branche": {"agents": sans_branche["agents"], "cout_usd": round(sans_branche["cout_usd"], 4)},
        "prs": sorted(par_pr.values(), key=lambda p: -p["cout_usd"]),
        "branches_sans_pr": sorted(sans_pr.values(), key=lambda b: -b["cout_usd"]),
        "limite_atteinte": len(prs) >= LIMITE_PR,
        "prs_connues": len(prs),
    }


def rapport(res: dict) -> str:
    """Rapport Markdown."""
    s = res["synthese"]
    haut = ["# Coût par PR", ""]
    if res["limite_atteinte"]:
        haut += [
            (f"> Limite de {LIMITE_PR} PR atteinte : les PR plus anciennes manquent peut-être, leurs branches "
            "apparaissent dans « sans PR »."),
            "",
        ]
    haut += ["## Synthèse", "", "| Catégorie | PR | Agents | Coût ($) |", "|---|---:|---:|---:|"]
    for etat in ETATS:
        haut.append(f"| {etat} | {s[etat]['prs']} | {s[etat]['agents']} | {s[etat]['cout_usd']:.2f} |")
    haut.append(f"| sans PR | {s['sans PR']['branches']} branches | {s['sans PR']['agents']} | {s['sans PR']['cout_usd']:.2f} |")
    o = res["orchestration_hors_story"]
    haut += [
        "",
        (f"Orchestration et hors story (sessions principales et branche principale, hors des catégories ci-dessus) : {o['agents']} agents, "
        f"{o['cout_usd']:.2f} $."),
        f"Sans branche : {res['sans_branche']['agents']} agents, {res['sans_branche']['cout_usd']:.2f} $.",
        "",
    ]
    if res["part_abandonnee"] is None:
        haut.append("Part abandonnée : non calculable (aucune PR fusionnée ni abandonnée).")
    else:
        haut.append(
            f"Part abandonnée : {res['part_abandonnee']:.1%} "
            f"(abandonné / (fusionné + abandonné) = {s['abandonné']['cout_usd']:.2f} / "
            f"{s['fusionné']['cout_usd'] + s['abandonné']['cout_usd']:.2f} $)."
        )
    haut.append("")
    for etat in ETATS:
        lignes = [p for p in res["prs"] if p["etat"] == etat][:TOP]
        if not lignes:
            continue
        haut += [f"## Les {TOP} PR les plus chères : {etat}", "", "| PR | Titre | Coût ($) | Agents | Passes de revue |",
                 "|---:|---|---:|---:|---:|"]
        for p in lignes:
            titre = p["titre"].replace("|", "\\|")
            haut.append(f"| #{p['numero']} | {titre} | {p['cout_usd']:.2f} | {p['agents']} | {p['passes_revue']} |")
        haut.append("")
    if res["branches_sans_pr"]:
        haut += ["## Branches sans PR", "", "| Branche | Coût ($) | Agents |", "|---|---:|---:|"]
        for b in res["branches_sans_pr"][:TOP]:
            haut.append(f"| {b['branche']} | {b['cout_usd']:.2f} | {b['agents']} |")
        haut.append("")
    return "\n".join(haut)


def main(argv: list[str] | None = None) -> int:
    analyseur = argparse.ArgumentParser(description="Coût des agents par PR fusionnée ou abandonnée.")
    analyseur.add_argument("dossier", nargs="?", type=Path, default=Path("mesures-couts"),
                           help="dossier de mesures contenant agents.csv et branches.csv (défaut : ./mesures-couts)")
    analyseur.add_argument("--hors-ligne", type=Path, metavar="FICHIER",
                           help="JSON de PR enregistré (même forme que la sortie de `gh pr list --json`), sans appel à gh")
    analyseur.add_argument("--repo", metavar="PROPRIETAIRE/DEPOT",
                           help="dépôt GitHub des PR (défaut : celui du dossier courant, selon gh)")
    options = analyseur.parse_args(argv)
    for nom in ("agents.csv", "branches.csv"):
        if not (options.dossier / nom).is_file():
            print(f"{nom} absent de {options.dossier} : lancer d'abord mesurer_couts.py", file=sys.stderr)
            return 1
    try:
        prs = charger_prs(options.hors_ligne, options.repo)
    except (OSError, ValueError) as erreur:
        print(f"PR illisibles : {erreur}", file=sys.stderr)
        return 2
    res = calculer(lire_csv(options.dossier / "agents.csv"), lire_csv(options.dossier / "branches.csv"), prs)
    texte = rapport(res)
    (options.dossier / "cout_par_pr.md").write_text(texte + "\n", encoding="utf-8")
    (options.dossier / "cout_par_pr.json").write_text(
        json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(texte)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
