"""Usage de l'extension Kilo Code pour ``bilan_tokens.py --kilo`` : lecture des tâches, normalisation, coût, statuts.

Format **lu chez splitrail (``kilo_code.rs``) et ccusage (adaptateur Cline), non observé** : aucun dossier de tâches de
l'extension n'existe sur le poste de développement, donc les critères ne valident que le format supposé. Que
``tokensIn`` exclue le cache (format Cline) n'est pas vérifié non plus.

Source : ``<base>/<fork>/User/globalStorage/kilocode.kilo-code/tasks/<uuid>/ui_messages.json``.

- ``<base>`` : ``%APPDATA%`` sous Windows, ``~/.config`` sous Linux, ``~/Library/Application Support`` sous macOS ; plus
  ``~/.vscode-server[-insiders]/data`` (``User/globalStorage`` y est directement sous ``data``).
- ``<fork>`` : ``Code``, ``Code - Insiders``, ``Cursor``, ``Windsurf``, ``VSCodium``, ``Positron``, ``Antigravity``.
- ``--kilo`` sans valeur parcourt toutes ces bases ; ``--kilo DOSSIER`` ne lit que ce dossier ``tasks``.

Le fichier est un tableau JSON. **Un appel** = une entrée ``{"type": "say", "say": "api_req_started", "ts": <ms>, "text":
"<JSON>"}``, dont le ``text`` porte ``tokensIn``, ``tokensOut``, ``cacheReads``, ``cacheWrites`` et ``cost``. Sont
ignorées, chacune comptée en anomalie : ``texte_vide`` (appel en attente de réponse), ``texte_illisible`` (non JSON),
``partiel`` (``partial: true``), ``compteurs_nuls`` et ``usage_missing`` (``usage_missing: true``, sur l'entrée ou dans
son ``text``).

- **Normalisation** : ``tokensIn`` ne contient pas le cache (supposé) : ``entree = tokensIn``, ``lu = cacheReads``,
  ``ecrit_5m = cacheWrites``, ``sortie = tokensOut``.
- **Modèle** : ``modelInfo.modelId`` du ``text`` (préfixe de fournisseur ``x/`` retiré, normalisé comme pour Copilot),
  sinon ``inconnu`` avec l'anomalie ``modele_absent``. ``api_conversation_history.json`` (texte des conversations, où
  splitrail va chercher le modèle) n'est **jamais ouvert** : le coût rapporté reste exact sans modèle, seuls
  l'équivalent API et la ventilation par modèle sont perdus.
- **Session** : l'``uuid`` du dossier de tâche. Dédoublonnage par (tâche, ``ts``, index de l'entrée).
- **Coût** : ``cost`` > 0 fait foi (statut « coût rapporté par Kilo ») ; sinon équivalent aux tarifs API publics si le
  modèle a un tarif (``claude-*`` par ``tarifs.json`` avec repli par famille, ``gpt-*`` par ``tarifs-openai.json``) ;
  sinon ``null`` (jamais 0), listé dans ``modeles_sans_cout``. Un bloc dont un appel n'a aucun coût est ``null``. Impact
  ``null`` (fournisseur inconnu).

Confidentialité : seuls les compteurs, le coût, le modèle, ``ts`` et l'``uuid`` de tâche sont lus ; le ``text`` n'est
analysé que pour ses champs numériques et ``modelInfo``. Aucun autre fichier du dossier de tâche n'est ouvert. Stdlib.
"""

from __future__ import annotations

import json
import math
import os
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import mesure_codex as mcx
import mesure_copilot as mcp

UTC = timezone.utc  # noqa: UP017 - datetime.UTC n'existe qu'à partir de Python 3.11
SOURCE = "kilo"
LIBELLE_COUT = "coût rapporté par Kilo quand il est positif, sinon équivalent aux tarifs API publics"
RAISON_IMPACT = "fournisseur inconnu"
MODELE_INCONNU = mcx.MODELE_INCONNU
EXTENSION = Path("User") / "globalStorage" / "kilocode.kilo-code" / "tasks"
FORKS = ("Code", "Code - Insiders", "Cursor", "Windsurf", "VSCodium", "Positron", "Antigravity")
FICHIER = "ui_messages.json"
COMPTEURS = (("tokensIn", "entree"), ("tokensOut", "sortie"), ("cacheReads", "lu"), ("cacheWrites", "ecrit_5m"))
PORTEE_COMPTEURS = ("doublons_ignores et anomalies portent sur tous les dossiers de tâches lus, pas seulement la "
                    "période du bilan ; format non observé (lu chez splitrail et ccusage).")


def bases(plateforme: str | None = None, home: Path | None = None, appdata: str | None = None) -> list[tuple[str, Path]]:
    """Dossiers ``tasks`` candidats (étiquette de fork, chemin), existants ou non, dans un ordre stable."""
    plateforme = plateforme or sys.platform
    home = home or Path.home()
    if plateforme.startswith("win"):
        appdata = appdata if appdata is not None else os.environ.get("APPDATA")
        racine = Path(appdata) if appdata else home / "AppData" / "Roaming"
    elif plateforme == "darwin":
        racine = home / "Library" / "Application Support"
    else:
        racine = home / ".config"
    candidats = [(fork, racine / fork / EXTENSION) for fork in FORKS]
    candidats += [("vscode-server", home / ".vscode-server" / "data" / EXTENSION),
                  ("vscode-server-insiders", home / ".vscode-server-insiders" / "data" / EXTENSION)]
    return candidats


def decouvrir(plateforme: str | None = None, home: Path | None = None, appdata: str | None = None) -> list[tuple[str, Path]]:
    """Les dossiers ``tasks`` qui existent, avec l'étiquette de leur fork."""
    return [(fork, chemin) for fork, chemin in bases(plateforme, home, appdata) if chemin.is_dir()]


def _horodatage_ms(valeur) -> str | None:
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or not math.isfinite(valeur) or valeur <= 0:
        return None
    try:
        instant = datetime.fromtimestamp(valeur / 1000, UTC)
    except (OverflowError, OSError, ValueError):
        return None
    return instant.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _cout(valeur) -> float | None:
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or not math.isfinite(valeur) or valeur < 0:
        return None
    return float(valeur)


def _modele(texte: dict) -> str | None:
    info = texte.get("modelInfo")
    brut = info.get("modelId") if isinstance(info, dict) else None
    if not isinstance(brut, str):
        return None
    return mcp.modele_normalise(brut.rsplit("/", 1)[-1])


def _entrees(chemin: Path, anomalies: Counter) -> list:
    try:
        contenu = json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError, RecursionError):
        anomalies["fichier_illisible"] += 1
        return []
    if not isinstance(contenu, list):
        anomalies["fichier_illisible"] += 1
        return []
    return contenu


def lire_tache(chemin: Path, anomalies: Counter) -> list[dict]:
    """Appels d'un ``ui_messages.json``, sans aucun texte ; la clé ``cle`` sert au dédoublonnage."""
    tache = chemin.parent.name
    appels: list[dict] = []
    for index, entree in enumerate(_entrees(chemin, anomalies)):
        if not isinstance(entree, dict) or entree.get("say") != "api_req_started":
            continue
        if entree.get("partial") is True:
            anomalies["partiel"] += 1
            continue
        brut = entree.get("text")
        if not isinstance(brut, str) or not brut.strip():
            anomalies["texte_vide"] += 1
            continue
        try:
            texte = json.loads(brut)
        except (ValueError, RecursionError):
            anomalies["texte_illisible"] += 1
            continue
        if not isinstance(texte, dict):
            anomalies["texte_illisible"] += 1
            continue
        if entree.get("usage_missing") is True or texte.get("usage_missing") is True:
            anomalies["usage_missing"] += 1
            continue
        valeurs: dict[str, int] = {}
        invalide = False
        for champ, nom in COMPTEURS:
            avant = anomalies["valeur_invalide"]
            v = mcp._compteur(texte.get(champ), anomalies)
            if anomalies["valeur_invalide"] != avant:
                invalide = True
            valeurs[nom] = v or 0
        if not any(valeurs.values()) and not invalide:
            anomalies["compteurs_nuls"] += 1
            continue
        ts = _horodatage_ms(entree.get("ts"))
        if ts is None:
            anomalies["horodatage_invalide"] += 1
            continue
        modele = _modele(texte)
        if modele is None:
            anomalies["modele_absent"] += 1
        cout = _cout(texte.get("cost"))
        appels.append({
            "ts": ts, "modele": modele or MODELE_INCONNU, "session": tache, **valeurs, "ecrit_1h": 0,
            "sortie_declaree": valeurs["sortie"], "raisonnement": 0, "non_ventiles": 0,
            "contexte": valeurs["entree"] + valeurs["lu"] + valeurs["ecrit_5m"], "complet": not invalide,
            "cout_rapporte": cout if cout else None,  # > 0 seulement : 0 ou absent = pas de coût rapporté
            "cle": (tache, entree.get("ts"), index),
        })
    return appels


def collecter(dossiers: list[tuple[str, Path]]) -> tuple[list[dict], dict]:
    """Appels de tous les ``tasks`` donnés, dédoublonnés, en ordre chronologique, et infos de lecture."""
    anomalies: Counter = Counter()
    appels: list[dict] = []
    vus: set = set()
    doublons = 0
    forks: list[str] = []
    for fork, racine in dossiers:
        try:
            fichiers = sorted(racine.glob(f"*/{FICHIER}"))
        except OSError:
            anomalies["dossier_illisible"] += 1
            continue
        if fichiers and fork not in forks:
            forks.append(fork)
        for fichier in fichiers:
            for a in lire_tache(fichier, anomalies):
                if a["cle"] in vus:
                    doublons += 1
                    continue
                vus.add(a["cle"])
                appels.append({**a, "fork": fork})
    appels.sort(key=lambda a: a["ts"])
    return appels, {"doublons_ignores": doublons, "anomalies": dict(sorted(anomalies.items())), "forks": forks}


def entete(appels_retenus: list[dict], infos: dict, repertoire_type: str) -> dict:
    """Bloc ``kilo`` du bilan : forks trouvés et compteurs de la période, sans chemin ni identifiant de tâche."""
    return {
        "repertoire_type": repertoire_type,
        "forks": infos["forks"],
        "sessions": len({a["session"] for a in appels_retenus}),
        "appels": len(appels_retenus),
        "tokens_non_ventiles": 0,
        "doublons_ignores": infos["doublons_ignores"],
        "anomalies": infos["anomalies"],
        "versions_cli": [],
        "note": f"Coût Kilo : {LIBELLE_COUT}. Impact non calculé. {PORTEE_COMPTEURS}",
    }


# --- Coût et blocs ---
def _cout_appel(a: dict, grille_openai: dict) -> tuple[dict, float, dict | None] | None:
    """(parts par poste, coût d'entrée sans cache, tarif) d'un appel, ou ``None`` sans coût rapporté ni tarif."""
    tarif, parts, sans_cache, description = mcp._tarif_et_cout(a["modele"], [a], grille_openai)
    rapporte = a["cout_rapporte"]
    if rapporte is None:
        return None if tarif is None else (parts, sans_cache, description)
    total = sum(parts.values()) if parts else 0.0
    if total > 0:  # réparti selon les proportions du recalcul, comme pour OpenCode
        k = rapporte / total
        return {p: v * k for p, v in parts.items()}, sans_cache * k, description
    # Sans recalcul, rien n'est attribué à l'input : coût sans cache 0. ``cout_sans_cache`` se compare au coût de l'input
    # seul (page, « ce que le cache rapporte ») : y mettre le coût rapporté le compterait tout entier en économie du cache.
    return {**dict.fromkeys(mcx.POSTES, 0.0), "sortie": rapporte}, 0.0, description


def par_modele(appels_retenus: list[dict], methode: str, grille_openai: dict | None = None) -> list[dict]:
    """Un bloc par modèle, dans l'ordre d'apparition ; coût ``null`` si un appel n'a ni coût rapporté ni tarif."""
    grille_openai = grille_openai if grille_openai is not None else mcx.lire_grille()
    groupes: dict[str, list[dict]] = {}
    for a in appels_retenus:
        groupes.setdefault(a["modele"], []).append(a)
    blocs = []
    for modele, liste in groupes.items():
        incomplets = sum(1 for a in liste if not a["complet"])
        calculs = [_cout_appel(a, grille_openai) for a in liste]
        rapportes = sum(1 for a in liste if a["cout_rapporte"] is not None)
        sans_cout = sum(1 for c in calculs if c is None)
        raisons = []
        if sans_cout:
            raisons.append(f"{sans_cout} appel(s) sans cout rapporte ni tarif API public connu")
        if incomplets:
            raisons.append("appels aux categories de tokens absentes ou invalides")
        cout = sans_cache = description = None
        if not raisons:
            parts = dict.fromkeys(mcx.POSTES, 0.0)
            sans_cache = 0.0
            for p, s, d in calculs:
                for poste in mcx.POSTES:
                    parts[poste] += p[poste]
                sans_cache += s
                description = description or d
            cout = {k: round(v, 6) for k, v in parts.items()}
            sans_cache = round(sans_cache, 6)
            if rapportes:
                raisons.append(f"cout rapporte par Kilo pour {rapportes} appel(s) sur {len(liste)}"
                               + ("" if rapportes == len(liste) else ", le reste en equivalent aux tarifs API publics"))
            else:
                raisons.append("cout en equivalent aux tarifs API publics (aucun cout rapporte par Kilo)")
        raisons.append(f"impact : {RAISON_IMPACT} pour {methode}")
        blocs.append({
            "modele": modele,
            "source": SOURCE,
            "appels": len(liste),
            "appels_incomplets": incomplets,
            "entree": sum(a["entree"] for a in liste),
            "ecrit_5m": sum(a["ecrit_5m"] for a in liste),
            "ecrit_1h": 0,
            "lu": sum(a["lu"] for a in liste),
            "sortie_declaree": sum(a["sortie_declaree"] for a in liste),
            "sortie": sum(a["sortie"] for a in liste),
            "raisonnement": 0,
            "tokens_non_ventiles": 0,
            "cout": cout,
            "cout_sans_cache": sans_cache,
            "impact": None,
            "statut": mcx.statut(cout, raisons),
            "tarif": description if rapportes < len(liste) else None,
            "note": f"Coût Kilo : {LIBELLE_COUT}.",
        })
    return blocs


def lignes_console(modeles: list[dict], entete_kilo: dict | None = None) -> list[str]:
    """Mentions à afficher sous le tableau quand le bilan contient des blocs ou un en-tête Kilo."""
    kilo = [m for m in modeles if m.get("source") == SOURCE]
    if not kilo and not entete_kilo:
        return []
    lignes = [f"Kilo : {LIBELLE_COUT} ; impact non calculé ({RAISON_IMPACT})."]
    sans_cout = [m["modele"] for m in kilo if m["cout"] is None]
    if sans_cout:
        lignes.append(f"Kilo : coût indisponible pour {', '.join(sans_cout)} (exclu des totaux).")
    forks = (entete_kilo or {}).get("forks")
    if forks:
        lignes.append(f"Kilo : forks trouvés : {', '.join(forks)}.")
    return lignes
