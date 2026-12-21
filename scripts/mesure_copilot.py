"""Usage GitHub Copilot CLI pour ``bilan_tokens.py --copilot`` : lecture des journaux, normalisation, coût, statuts.

Format **observé sur Copilot CLI 1.0.129** (deux sessions, noms de champs et compteurs seulement), confronté à celui
lu chez ccusage et splitrail : les compteurs d'un reçu sont imbriqués dans ``data.usage`` (à plat dans ``data`` chez
ccusage et splitrail, forme encore acceptée) ; ``session.usage_checkpoint`` ne porte que ``totalNanoAiu`` et
``totalPremiumRequests``, sans ``modelMetrics`` ; ``session.start`` n'a pas de modèle (``copilotVersion`` seulement) et
``session.model_change`` peut valoir ``auto``. Le cumul de ``session.shutdown`` égale la somme des reçus.

Source : ``<COPILOT_HOME ou ~/.copilot>/session-state/<session>/events.jsonl``, des ``.jsonl`` posés directement dans
``session-state/``, et ``history-session-state/``. Chaque ligne : ``{"type", "id", "timestamp", "data"}``.

- **Appels** : un événement ``session.usage_record`` = un appel. ``data.usage`` : ``model``, ``inputTokens``, ``outputTokens``,
  ``cacheReadTokens``, ``cacheWriteTokens``, ``reasoningTokens``, ``accounting.{sourceSessionId, sequence}``,
  ``copilotUsage.totalNanoAiu``. Dédoublonnage sur tous les fichiers par (``sourceSessionId``, ``sequence``), à défaut
  par (fichier, ``id`` de l'événement).
- **Repli** pour une session sans aucun reçu : ``session.shutdown`` et ``session.usage_checkpoint`` portent des cumuls par
  modèle dans ``data.modelMetrics.<modèle>.usage``. Le premier cumul compte tel quel, puis chaque cumul moins le précédent ;
  une baisse donne l'anomalie ``cumul_en_baisse`` et rien n'est compté. Dès qu'une session a des reçus, ses cumuls sont
  ignorés.
- **Normalisation** (format commun du kit) : ``inputTokens`` contient le cache, donc ``entree = input - cacheRead -
  cacheWrite`` (borné à 0, anomalie ``entree_negative``), ``lu = cacheRead``, ``ecrit_5m = cacheWrite``, ``sortie =
  outputTokens`` (raisonnement compris).
- **Modèle** : suffixes ``-1m`` et ``-internal`` retirés ; pour les seuls ``claude-*``, points remplacés par des tirets
  (``claude-opus-4.6-1m`` -> ``claude-opus-4-6``). Absent d'un reçu : modèle de ``session.start`` ou du dernier
  ``session.model_change`` qui le précède (``auto`` ne compte pas), sinon ``inconnu``.
- **Coût** : équivalent aux tarifs API publics, jamais le montant facturé par Copilot. ``claude-*`` par ``tarifs.json``
  (préfixe d'identifiant, sinon repli par famille opus / sonnet / haiku, comme pour Claude Code), ``gpt-*`` par ``tarifs-openai.json`` (mappage exact) ; sinon ``null`` (jamais 0), listé dans
  ``modeles_sans_cout``. ``credits_aiu`` (somme de ``totalNanoAiu`` / 10^9) est affiché à part, sans conversion en dollars
  (aucune doc officielle de GitHub vérifiée ; ccusage annonce 1 AIU = 0,01 $, non vérifié). Impact ``null``.

Confidentialité : seuls les compteurs, le modèle, les horodatages et les identifiants (en mémoire, pour le
dédoublonnage) sont lus ; aucun texte n'est lu ni recopié. Stdlib seulement.
"""

from __future__ import annotations

import math
import os
from collections import Counter
from pathlib import Path

import mesure_codex as mcx
import mesurer_couts as mc

SOURCE = "copilot"
LIBELLE_COUT = "équivalent aux tarifs API publics, pas le montant facturé par l'abonnement GitHub Copilot"
RAISON_IMPACT = "modèle hébergé par GitHub, paramètres inconnus"
MODELE_INCONNU = mcx.MODELE_INCONNU
GRILLE_CLAUDE = Path(mc.TARIFS_JSON).name
TYPES_CUMUL = ("session.shutdown", "session.usage_checkpoint")
CHAMPS = {"inputTokens": "input", "outputTokens": "output", "cacheReadTokens": "cached",
          "cacheWriteTokens": "cache_write", "reasoningTokens": "reasoning"}
CLES_MODELE = ("model", "selectedModel", "newModel")
MODELES_ROUTES = ("auto",)  # choix de routage de la CLI, pas un modèle : jamais repris comme modèle par défaut
PORTEE_COMPTEURS = mcx.PORTEE_COMPTEURS


def repertoire_defaut() -> tuple[Path, str]:
    """``$COPILOT_HOME`` si la variable est définie, sinon ``~/.copilot`` ; avec le type de répertoire."""
    maison = os.environ.get("COPILOT_HOME")
    if maison:
        return Path(maison).expanduser(), "COPILOT_HOME"
    return Path.home() / ".copilot", "defaut"


def modele_normalise(valeur) -> str | None:
    """Identifiant du modèle sans ``-1m`` ni ``-internal`` ; points -> tirets pour les seuls ``claude-*``."""
    ident = mcx._identifiant(valeur)
    if ident is None:
        return None
    ident = ident.lower()
    ancien = None
    while ancien != ident:  # suffixes empilés possibles (-1m-internal)
        ancien = ident
        for suffixe in ("-1m", "-internal"):
            if ident.endswith(suffixe):
                ident = ident[: -len(suffixe)]
    if ident.startswith("claude-"):
        ident = ident.replace(".", "-")
    return ident or None


def _compteur(valeur, anomalies: Counter) -> int | None:
    """Entier >= 0 : un nombre, une chaîne numérique ou un non-entier (arrondi) sont tolérés ; ``None`` si absent."""
    if valeur is None:
        return None
    if isinstance(valeur, str):
        try:
            valeur = float(valeur.strip())
        except ValueError:
            anomalies["valeur_invalide"] += 1
            return None
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or (isinstance(valeur, float) and not math.isfinite(valeur)):
        anomalies["valeur_invalide"] += 1
        return None
    if valeur < 0 or valeur > mcx.MAX_TOKENS:
        anomalies["valeur_invalide"] += 1
        return None
    return int(round(valeur))


def lire_usage(bloc, anomalies: Counter, caches_a_zero: bool = True) -> tuple[dict, bool]:
    """Catégories au format de ``mesure_codex.normaliser`` ; input ou output absent = incomplet. Les caches absents valent 0
    dans un reçu ; dans un cumul (``caches_a_zero`` faux), ``None`` : ``_deltas`` reprend alors le cumul précédent."""
    usage = {"total": None}
    invalide = False
    for champ, nom in CHAMPS.items():
        brut = bloc.get(champ) if isinstance(bloc, dict) else None
        avant = anomalies["valeur_invalide"]
        v = _compteur(brut, anomalies)
        if anomalies["valeur_invalide"] != avant:
            invalide = True
        usage[nom] = v if v is not None or nom in ("input", "output") or not caches_a_zero else 0
    return usage, invalide


def _cle(valeur) -> str | None:
    if isinstance(valeur, bool):
        return None
    if isinstance(valeur, (int, float)) and math.isfinite(valeur):
        return str(int(valeur)) if valeur == int(valeur) else str(valeur)
    return valeur if isinstance(valeur, str) and valeur else None


def _modele_de(data: dict) -> str | None:
    for cle in CLES_MODELE:
        m = modele_normalise(data.get(cle))
        if m and m not in MODELES_ROUTES:
            return m
    return None


def _nano(data: dict, anomalies: Counter) -> int:
    usage = data.get("copilotUsage")
    if not isinstance(usage, dict):
        return 0
    return _compteur(usage.get("totalNanoAiu"), anomalies) or 0


def lire_session(chemin: Path, anomalies: Counter) -> dict:
    """Reçus, cumuls et version de la CLI d'un journal, sans aucun texte."""
    dossier = chemin.parent.name if chemin.name == "events.jsonl" else chemin.stem
    session = dossier or chemin.stem
    modele_courant = None
    records: list[dict] = []
    cumuls: list[dict] = []
    versions: set[str] = set()
    for ligne in mcx._lignes(chemin, anomalies):
        genre = ligne.get("type")
        data = ligne.get("data")
        if not isinstance(data, dict):
            data = {}
        if genre in ("session.start", "session.model_change"):
            modele_courant = _modele_de(data) or modele_courant
            version = mcx._identifiant(data.get("copilotVersion"))
            if version:
                versions.add(version)
            continue
        if genre != "session.usage_record" and genre not in TYPES_CUMUL:
            continue
        ts = mcx.horodatage(ligne.get("timestamp"))
        if ts is None:
            anomalies["horodatage_invalide"] += 1
            continue
        if genre == "session.usage_record":
            recu = data.get("usage") if isinstance(data.get("usage"), dict) else data  # CLI 1.0.129 : data.usage
            usage, invalide = lire_usage(recu, anomalies)
            compta = recu.get("accounting") if isinstance(recu.get("accounting"), dict) else {}
            source, sequence = _cle(compta.get("sourceSessionId")), _cle(compta.get("sequence"))
            ident = _cle(ligne.get("id"))
            if source is not None and sequence is not None:
                cle = ("compta", source, sequence)
            elif ident is not None:
                cle = ("evenement", str(chemin), ident)
            else:
                cle = ("ligne", str(chemin), len(records))
            records.append({"ts": ts, "modele": _modele_de(recu) or modele_courant or MODELE_INCONNU, "usage": usage,
                            "invalide": invalide, "session": session, "cle": cle, "nano": _nano(recu, anomalies)})
        else:
            metriques = data.get("modelMetrics")
            if metriques is None and genre == "session.usage_checkpoint":
                continue  # CLI 1.0.129 : un checkpoint ne porte que totalNanoAiu, sans cumul par modèle
            if not isinstance(metriques, dict):
                anomalies["usage_absent"] += 1
                continue
            for nom, metrique in metriques.items():
                bloc = metrique.get("usage") if isinstance(metrique, dict) else None
                modele = modele_normalise(nom)
                if not isinstance(bloc, dict) or modele is None:
                    anomalies["usage_absent"] += 1
                    continue
                usage, invalide = lire_usage(bloc, anomalies, caches_a_zero=False)
                cumuls.append({"ts": ts, "modele": modele, "usage": usage, "invalide": invalide})
    return {"session": session, "records": records, "cumuls": cumuls, "versions": versions}


def normaliser(usage: dict, invalide: bool, ts: str, modele: str, session: str, nano: int, anomalies: Counter) -> dict:
    appel = mcx.normaliser(usage, invalide, ts, modele, session, anomalies)
    appel["nano_aiu"] = nano
    return appel


def _deltas(evenements: list[dict], session: str, anomalies: Counter) -> list[dict]:
    """Appels déduits des cumuls d'une session sans reçus, par modèle."""
    appels: list[dict] = []
    par_modele_: dict[str, list[dict]] = {}
    for ev in evenements:
        par_modele_.setdefault(ev["modele"], []).append(ev)
    for modele, liste in par_modele_.items():
        base = {nom: 0 for nom in CHAMPS.values()}
        for ev in sorted(liste, key=lambda e: e["ts"]):
            u = ev["usage"]
            courant = {nom: (u[nom] if u[nom] is not None else base[nom]) for nom in base}
            if any(courant[nom] < base[nom] for nom in base):
                anomalies["cumul_en_baisse"] += 1
                base = courant
                continue
            delta = {nom: courant[nom] - base[nom] for nom in base}
            base = courant
            if not any(delta.values()):
                continue  # même cumul réémis (checkpoint puis shutdown) : rien de nouveau
            delta["total"] = None
            incomplet = ev["invalide"] or u["input"] is None or u["output"] is None
            appels.append(normaliser(delta, incomplet, ev["ts"], modele, session, 0, anomalies))
    return appels


def _chemins(racine: Path, anomalies: Counter) -> list[Path]:
    dossiers = [d for d in (racine / "session-state", racine / "history-session-state") if d.is_dir()]
    if not dossiers:
        dossiers = [racine]  # le dossier désigné est déjà un dossier d'événements
    try:
        return sorted({c for d in dossiers for c in d.rglob("*.jsonl")})
    except OSError:
        anomalies["dossier_illisible"] += 1
        return []


def collecter(racine: Path) -> tuple[list[dict], dict]:
    """Appels Copilot des ``*.jsonl`` de ``racine``, dédoublonnés, en ordre chronologique, et infos de lecture."""
    anomalies: Counter = Counter()
    sessions = [lire_session(c, anomalies) for c in _chemins(racine, anomalies)]
    doublons = 0
    appels: list[dict] = []
    vus: set = set()
    for r in sorted((r for s in sessions for r in s["records"]), key=lambda r: r["ts"]):
        if r["cle"] in vus:
            doublons += 1
            continue
        vus.add(r["cle"])
        appels.append(normaliser(r["usage"], r["invalide"], r["ts"], r["modele"], r["session"], r["nano"], anomalies))
    avec_recus = {s["session"] for s in sessions if s["records"]}
    cumuls: dict[str, list[dict]] = {}
    for s in sessions:
        if s["session"] not in avec_recus:
            cumuls.setdefault(s["session"], []).extend(s["cumuls"])
    for session, evenements in cumuls.items():
        uniques = {(e["modele"], e["ts"], tuple(sorted(e["usage"].items(), key=str))): e for e in evenements}
        doublons += len(evenements) - len(uniques)  # même cumul recopié dans un autre fichier
        appels.extend(_deltas(list(uniques.values()), session, anomalies))
    appels.sort(key=lambda a: a["ts"])
    versions = sorted({v for s in sessions for v in s["versions"]})
    return appels, {"doublons_ignores": doublons, "anomalies": dict(sorted(anomalies.items())), "versions_cli": versions}


def credits_aiu(appels: list[dict]) -> float:
    return round(sum(a["nano_aiu"] for a in appels) / 1e9, 6)


def entete(appels_retenus: list[dict], infos: dict, repertoire_type: str) -> dict:
    """Bloc ``copilot`` du bilan : compteurs de la période, sans chemin ni identifiant de session."""
    return {
        "repertoire_type": repertoire_type,
        "sessions": len({a["session"] for a in appels_retenus}),
        "appels": len(appels_retenus),
        "tokens_non_ventiles": 0,
        "credits_aiu": credits_aiu(appels_retenus),
        "doublons_ignores": infos["doublons_ignores"],
        "anomalies": infos["anomalies"],
        "versions_cli": infos["versions_cli"],
        "note": f"Coût Copilot : {LIBELLE_COUT}. Crédits AIU à part, non convertis en dollars. Impact non calculé. {PORTEE_COMPTEURS}",
    }


# --- Coût et blocs ---
def _tarif_et_cout(modele: str, ventiles: list[dict], grille_openai: dict) -> tuple[dict | None, dict | None, float | None, dict | None]:
    """(tarif, parts du coût, coût sans cache, description de la grille) ; tout ``None`` si le modèle n'a pas de tarif."""
    parts = dict.fromkeys(mcx.POSTES, 0.0)
    sans_cache = 0.0
    if modele.startswith("claude-"):
        tarif = mc.prix(modele, strict=False)
        if tarif is None:
            return None, None, None, None
        for a in ventiles:
            p = mc.tarif_appel({**a, "ecrit_1h": 0}, strict_prix=False)
            parts["entree"] += a["entree"] * p["entree"] / 1e6
            parts["ecriture"] += a["ecrit_5m"] * p["ecriture_5m"] / 1e6
            parts["lecture"] += a["lu"] * p["lecture"] / 1e6
            parts["sortie"] += a["sortie"] * p["sortie"] / 1e6
            sans_cache += (a["entree"] + a["ecrit_5m"] + a["lu"]) * p["entree"] / 1e6
        grille = {"grille": GRILLE_CLAUDE, "verifie_le": None, "source": None, "unite": "USD par million de tokens",
                  "categories": list(mcx.POSTES), "prix": tarif}
        return tarif, parts, sans_cache, grille
    tarif = grille_openai["modeles"].get(modele) if modele.startswith("gpt-") else None
    if tarif is None:
        return None, None, None, None
    for a in ventiles:
        p, s = mcx.cout_appel(a, tarif)
        for poste in mcx.POSTES:
            parts[poste] += p[poste]
        sans_cache += s
    return tarif, parts, sans_cache, mcx._tarif(tarif, grille_openai)


def par_modele(appels_retenus: list[dict], methode: str, grille_openai: dict | None = None) -> list[dict]:
    """Un bloc par modèle, dans l'ordre d'apparition ; coût ``null`` si non calculable, impact toujours ``null``."""
    grille_openai = grille_openai if grille_openai is not None else mcx.lire_grille()
    groupes: dict[str, list[dict]] = {}
    for a in appels_retenus:
        groupes.setdefault(a["modele"], []).append(a)
    blocs = []
    for modele, liste in groupes.items():
        incomplets = sum(1 for a in liste if not a["complet"])
        tarif, parts, sans_cache, description = _tarif_et_cout(modele, liste, grille_openai)
        raisons = []
        if tarif is None:
            raisons.append("modele sans tarif API public connu")
        if incomplets:
            raisons.append("appels aux categories de tokens absentes ou invalides")
        cout = None
        if not raisons:
            cout = {k: round(v, 6) for k, v in parts.items()}
            sans_cache = round(sans_cache, 6)
        else:
            sans_cache = None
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
            "raisonnement": sum(a["raisonnement"] for a in liste),
            "tokens_non_ventiles": 0,
            "credits_aiu": credits_aiu(liste),
            "cout": cout,
            "cout_sans_cache": sans_cache,
            "impact": None,
            "statut": mcx.statut(cout, raisons),
            "tarif": description,
            "note": f"Coût {LIBELLE_COUT}.",
        })
    return blocs


def lignes_console(modeles: list[dict], entete_copilot: dict | None = None) -> list[str]:
    """Mentions à afficher sous le tableau quand le bilan contient des blocs ou un en-tête Copilot."""
    copilot = [m for m in modeles if m.get("source") == SOURCE]
    if not copilot and not entete_copilot:
        return []
    lignes = [f"Copilot : coût {LIBELLE_COUT} ; impact non calculé ({RAISON_IMPACT})."]
    sans_cout = [m["modele"] for m in copilot if m["cout"] is None]
    if sans_cout:
        lignes.append(f"Copilot : coût indisponible pour {', '.join(sans_cout)} (exclu des totaux).")
    aiu = sum(m.get("credits_aiu", 0) for m in copilot)
    if aiu:
        lignes.append(f"Copilot : {aiu:,.2f} crédits AIU consommés (non convertis en dollars).".replace(",", " "))
    return lignes


