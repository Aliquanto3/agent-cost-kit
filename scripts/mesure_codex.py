"""Usage Codex (OpenAI) pour ``bilan_tokens.py --codex`` : lecture des journaux, normalisation, coût, statuts.

Source : ``<CODEX_HOME ou ~/.codex>/sessions/AAAA/MM/JJ/rollout-*.jsonl`` (format interne de Codex CLI, observé sur
0.174.0-alpha). Chaque ligne : ``{"timestamp", "type", "payload"}``.

- **Appels** : une ligne ``token_usage_record`` = un appel ; ``payload.usage`` est le delta de cet appel. Clé de
  dédoublonnage sur tous les fichiers : ``response_id`` seul, unique (un fil repris ou dupliqué ne compte qu'une
  fois), à défaut ``(session_id ou thread_id, horodatage, usage)``. Les ``token_count`` d'une telle session sont ignorés
  (ils sont parfois réémis : sommer ``last_token_usage`` compterait deux fois).
- **Repli** pour une session sans aucun ``token_usage_record`` : deltas successifs de
  ``token_count.info.total_token_usage`` (cumulatif). Total identique = répétition ignorée ; cumul en baisse
  (reprise, compaction) = nouvelle base, rien de compté, anomalie ``cumul_en_baisse``. Un delta dont input et
  output sont nuls mais ``total_tokens`` positif va dans ``tokens_non_ventiles`` (ni tarifé ni compté en impact) :
  dans le bloc du modèle s'il a aussi des appels ventilés, sinon seulement dans l'en-tête ``codex`` (pas de ligne
  de modèle à zéro, ``inconnu`` le plus souvent, pour des sessions anciennes sans détail par catégorie).
- **Normalisation** (format commun de ``mesurer_couts.appels_vibe``) : ``input_tokens`` contient le cache, donc
  ``entree = input - cached - cache_write`` (borné à 0, anomalie ``entree_negative``), ``lu = cached``,
  ``ecrit_5m = cache_write`` (hypothèse : sous-ensemble de l'input, toujours 0 observé), ``sortie = output``
  (raisonnement compris, ``raisonnement`` gardé à part pour l'affichage).
- **Coût** : équivalent aux tarifs API OpenAI publics (``tarifs-openai.json``, mappage exact), par appel (le long
  contexte s'applique par requête). Modèle non mappé, ou appel aux catégories absentes ou invalides : coût du bloc
  ``null``, jamais 0 ni un tarif voisin. ``mesurer_couts.prix`` n'est jamais appelé pour Codex.
- **Impact** : ``null`` (aucune méthode du kit n'a de paramètres pour ces modèles OpenAI).

Confidentialité : seuls les compteurs, le modèle, l'horodatage, les identifiants de réponse et de session (en mémoire,
pour le dédoublonnage) et la version de la CLI sont lus ; aucun texte (prompt, réponse, sortie d'outil, ``git``,
instructions) n'est copié. Le ``cwd`` de ``session_meta`` est lu en mémoire ; il n'est joint aux appels qu'à la demande
(``collecter(avec_cwd=True)``, filtre ``--projet`` de ``mesurer_couts.py --codex``) et n'est écrit nulle part. Stdlib seulement.
"""

from __future__ import annotations

import json
import math
import os
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

UTC = timezone.utc  # noqa: UP017 - datetime.UTC n'existe qu'à partir de Python 3.11
SOURCE = "codex"
LIBELLE_COUT = "équivalent aux tarifs API OpenAI publics, pas le montant facturé par l'abonnement Codex"
# Ordre : à côté du module (roue installée, `uvx`), puis le dépôt, puis le donnees/ embarqué du plugin
# (script aussi copié dans plugins/antigravity/scripts/).
_CANDIDATS_GRILLE = (
    Path(__file__).resolve().parent / "tarifs-openai.json",
    Path(__file__).resolve().parent.parent / "plugins" / "couts-session" / "donnees" / "tarifs-openai.json",
    Path(__file__).resolve().parent.parent / "donnees" / "tarifs-openai.json",
)
GRILLE = next((c for c in _CANDIDATS_GRILLE if c.is_file()), _CANDIDATS_GRILLE[1])
MODELE_INCONNU = "inconnu"
PORTEE_COMPTEURS = ("doublons_ignores, anomalies et versions_cli portent sur tous les journaux lus, pas seulement la "
                    "période ; sessions et appels, sur la période.")
# Champ du bloc d'usage Codex -> nom court ; les autres champs sont ignorés.
CATEGORIES = {
    "input_tokens": "input",
    "cached_input_tokens": "cached",
    "cache_write_input_tokens": "cache_write",
    "output_tokens": "output",
    "reasoning_output_tokens": "reasoning",
    "total_tokens": "total",
}
REQUISES = ("input", "cached", "cache_write", "output")  # catégories nécessaires au coût d'un appel
POSTES = ("entree", "ecriture", "lecture", "sortie")
CHAMPS_SOMMES = ("appels", "appels_incomplets", "entree", "ecrit_5m", "ecrit_1h", "lu", "sortie_declaree", "sortie",
                 "raisonnement", "tokens_non_ventiles")
SOURCES_BLOCS = (SOURCE, "opencode", "copilot", "kilo")  # sources dont les blocs passent par ``sommer_blocs`` (Codex, OpenCode, Copilot, Kilo)
CHAMPS_OPTIONNELS = ("cout_stocke", "cout_retenu", "ecart_cout", "appels_duree_mesuree", "credits_aiu")  # blocs OpenCode (et ``credits_aiu`` de Copilot)
MAX_TOKENS = 2**53  # au-delà, valeur invalide (pas un compteur réel, et le coût en flottant déborderait)
_IDENTIFIANT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/+-]{0,79}$")  # modèle ou version : rien qui ressemble à du texte


def repertoire_defaut() -> tuple[Path, str]:
    """``$CODEX_HOME/sessions`` si la variable est définie, sinon ``~/.codex/sessions`` ; avec le type de répertoire."""
    maison = os.environ.get("CODEX_HOME")
    if maison:
        return Path(maison).expanduser() / "sessions", "CODEX_HOME"
    return Path.home() / ".codex" / "sessions", "defaut"


def lire_grille(chemin: Path = GRILLE) -> dict:
    return json.loads(chemin.read_text(encoding="utf-8"))


# --- Lecture ---
def _identifiant(valeur) -> str | None:
    return valeur if isinstance(valeur, str) and _IDENTIFIANT.match(valeur) else None


def _cle(valeur) -> str | None:
    """Identifiant opaque (session, réponse) gardé en mémoire pour le dédoublonnage, jamais écrit."""
    return valeur if isinstance(valeur, str) and valeur else None


def horodatage(valeur) -> str | None:
    """Horodatage ISO normalisé en UTC (``AAAA-MM-JJTHH:MM:SS.mmmZ``), ``None`` s'il est illisible."""
    if not isinstance(valeur, str):
        return None
    texte = re.sub(r"\.(\d+)", lambda m: "." + (m.group(1) + "000000")[:6], valeur.strip().replace("Z", "+00:00"))
    try:
        instant = datetime.fromisoformat(texte)
        if instant.tzinfo is None:
            instant = instant.replace(tzinfo=UTC)
        return instant.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    except (ValueError, OverflowError):  # OverflowError : 0001-01-01 ou 9999-12-31 décalé hors plage en UTC
        return None


def lire_usage(bloc, anomalies: Counter) -> tuple[dict, bool]:
    """Catégories connues du bloc (entier >= 0, ``None`` si absente ou invalide) et ``True`` si une valeur est invalide."""
    valeurs: dict[str, int | None] = {}
    invalide = False
    for champ, nom in CATEGORIES.items():
        v = bloc.get(champ)
        if v is None:
            valeurs[nom] = None
        elif isinstance(v, bool) or not isinstance(v, (int, float)) or (isinstance(v, float) and not math.isfinite(v)) or v < 0 or v > MAX_TOKENS or v != int(v):
            anomalies["valeur_invalide"] += 1
            valeurs[nom] = None
            invalide = True
        else:
            valeurs[nom] = int(v)
    return valeurs, invalide


def _lignes(chemin: Path, anomalies: Counter):
    try:
        flux = chemin.open(encoding="utf-8-sig", errors="replace")  # -sig : un BOM ne rend pas la 1re ligne illisible
    except OSError:  # fichier illisible (droits, verrou) : compté, le bilan continue
        anomalies["fichier_illisible"] += 1
        return
    with flux:
        try:
            for brut in flux:
                if not brut.strip():
                    continue
                try:
                    objet = json.loads(brut)
                except (ValueError, RecursionError):  # ligne tronquée (session interrompue), corrompue ou trop imbriquée
                    anomalies["ligne_illisible"] += 1
                    continue
                if isinstance(objet, dict):
                    yield objet
                else:
                    anomalies["ligne_illisible"] += 1
        except OSError:  # erreur de lecture en cours de fichier : lignes déjà lues gardées, fichier compté illisible
            anomalies["fichier_illisible"] += 1


def lire_session(chemin: Path, anomalies: Counter) -> dict:
    """Appels (``token_usage_record``) et cumuls (``token_count``) d'un journal, sans aucun texte."""
    session = cli = cwd = None
    modele_courant = None
    records: list[dict] = []
    cumuls: list[dict] = []
    for ligne in _lignes(chemin, anomalies):
        genre = ligne.get("type")
        payload = ligne.get("payload")
        if not isinstance(payload, dict):
            payload = {}
        if genre == "session_meta":
            session = session or _cle(payload.get("session_id")) or _cle(payload.get("id"))
            cli = _identifiant(payload.get("cli_version")) or cli
            cwd = cwd or _cle(payload.get("cwd"))
        elif genre == "turn_context":
            modele_courant = _identifiant(payload.get("model")) or modele_courant
        elif genre == "token_usage_record" or (genre == "event_msg" and payload.get("type") == "token_count"):
            est_record = genre == "token_usage_record"
            if est_record:
                bloc = payload.get("usage")
            else:
                info = payload.get("info")
                bloc = info.get("total_token_usage") if isinstance(info, dict) else None
                if info is None:
                    continue  # token_count sans info (début de session) : rien à compter
            ts = horodatage(ligne.get("timestamp"))
            if ts is None:
                anomalies["horodatage_invalide"] += 1
                continue
            if not isinstance(bloc, dict):
                anomalies["usage_absent"] += 1
                continue
            usage, invalide = lire_usage(bloc, anomalies)
            entree = {"ts": ts, "modele": modele_courant, "usage": usage, "invalide": invalide}
            if est_record:
                entree["modele"] = _identifiant(payload.get("model")) or modele_courant
                entree["session"] = _cle(payload.get("session_id")) or _cle(payload.get("thread_id"))
                entree["reponse"] = _cle(payload.get("response_id"))
                records.append(entree)
            else:
                cumuls.append(entree)
    session = session or chemin.stem
    for entree in records + cumuls:  # modèle : celui de l'appel, sinon le dernier turn_context de la session
        entree["modele"] = entree["modele"] or modele_courant or MODELE_INCONNU
    for entree in records:
        entree["session"] = entree["session"] or session
    totaux = [c["usage"]["total"] for c in sorted(cumuls, key=lambda c: c["ts"]) if c["usage"]["total"] is not None]
    return {"session": session, "cli": cli, "cwd": cwd, "records": records, "cumuls": cumuls,
            "dernier_cumul": totaux[-1] if totaux else None}


def normaliser(usage: dict, invalide: bool, ts: str, modele: str, session: str, anomalies: Counter) -> dict:
    """Appel au format commun du kit, plus ``raisonnement``, ``contexte`` (input, cache compris) et ``complet``."""
    entree_brute, lu, ecrit = usage["input"], usage["cached"] or 0, usage["cache_write"] or 0
    entree = 0
    if entree_brute is not None:
        entree = entree_brute - lu - ecrit
        if entree < 0:
            anomalies["entree_negative"] += 1
            entree = 0
    sortie = usage["output"] or 0
    return {
        "ts": ts, "modele": modele, "session": session,
        "entree": entree, "ecrit_5m": ecrit, "ecrit_1h": 0, "lu": lu, "sortie_declaree": sortie, "sortie": sortie,
        "raisonnement": usage["reasoning"] or 0, "non_ventiles": 0, "contexte": entree_brute or 0,
        "complet": not invalide and all(usage[c] is not None for c in REQUISES),
    }


def _deltas(evenements: list[dict], session: str, anomalies: Counter) -> tuple[list[dict], int]:
    """Appels déduits des cumuls ``total_token_usage`` d'une session sans ``token_usage_record``."""
    appels: list[dict] = []
    repetitions = 0
    premier = True  # un premier cumul à 0 n'est pas une répétition
    base = {nom: 0 for nom in CATEGORIES.values()}
    for ev in sorted(evenements, key=lambda e: e["ts"]):
        u = dict(ev["usage"])
        if u["total"] is None and u["input"] is not None and u["output"] is not None:
            u["total"] = u["input"] + u["output"]  # total = input + output (vérifié sur les journaux)
        if u["total"] is None:
            anomalies["cumul_sans_total"] += 1
            continue
        if u["total"] == base["total"]:
            repetitions += 0 if premier else 1
            premier = False
            continue
        premier = False
        courant = {nom: (u[nom] if u[nom] is not None else base[nom]) for nom in base}
        if any(courant[nom] < base[nom] for nom in base):
            anomalies["cumul_en_baisse"] += 1
            base = courant
            continue
        delta = {nom: courant[nom] - base[nom] for nom in base}
        base = courant
        if not delta["input"] and not delta["output"]:
            appel = normaliser({nom: 0 for nom in base}, False, ev["ts"], ev["modele"], session, anomalies)
            appel["non_ventiles"] = delta["total"]
            appels.append(appel)
            continue
        incomplet = ev["invalide"] or any(u[c] is None for c in REQUISES)
        appels.append(normaliser(delta, incomplet, ev["ts"], ev["modele"], session, anomalies))
    return appels, repetitions


def _cle_record(r: dict) -> tuple:
    """Un ``response_id`` OpenAI est unique : il suffit (même réponse sous deux sessions d'un fil dupliqué)."""
    return ("reponse", r["reponse"]) if r["reponse"] else (r["session"], r["ts"], tuple(sorted(r["usage"].items())))


def collecter(racine: Path, avec_cwd: bool = False) -> tuple[list[dict], dict]:
    """Appels Codex de tous les ``*.jsonl`` sous ``racine``, dédoublonnés, en ordre chronologique, et infos de lecture.

    ``avec_cwd`` (``mesurer_couts.py --codex``, filtre ``--projet``) ajoute à chaque appel la clé ``cwd`` (dossier de travail
    de sa session, ``None`` si inconnu) ; sans lui, les appels sont inchangés. Le ``cwd`` n'est jamais écrit dans une sortie."""
    anomalies: Counter = Counter()
    try:
        chemins = sorted(racine.rglob("*.jsonl"))
    except OSError:
        anomalies["dossier_illisible"] += 1
        chemins = []
    sessions = [lire_session(chemin, anomalies) for chemin in chemins]
    versions = sorted({s["cli"] for s in sessions if s["cli"]})
    doublons = 0
    appels: list[dict] = []
    vus: set = set()
    records = sorted((r for s in sessions for r in s["records"]), key=lambda r: r["ts"])
    for r in records:
        cle = _cle_record(r)
        if cle in vus:
            doublons += 1
            continue
        vus.add(cle)
        appels.append(normaliser(r["usage"], r["invalide"], r["ts"], r["modele"], r["session"], anomalies))
    avec_records = {s["session"] for s in sessions if s["records"]} | {r["session"] for r in records}
    # Contrôle : le dernier cumul token_count d'une session à records ne doit pas dépasser la somme de ses records
    # (un token_count réémis est normal ; un cumul plus grand signale des records absents). Rien n'est ajouté.
    par_session: dict[str, dict] = {}
    dernier: dict[str, int] = {}
    for s in sessions:  # par session du journal (session_meta, sinon nom du fichier), reprises comprises
        if s["session"] not in avec_records:
            continue  # une reprise sans records d'une session à records est contrôlée aussi
        if s["dernier_cumul"] is not None:
            dernier[s["session"]] = max(dernier.get(s["session"], 0), s["dernier_cumul"])
        for r in s["records"]:  # records d'un fichier sans token_count compris (session coupée en deux fichiers)
            u = r["usage"]
            total = u["total"] if u["total"] is not None else (u["input"] or 0) + (u["output"] or 0)
            par_session.setdefault(s["session"], {})[_cle_record(r)] = total
    for session, cumul in dernier.items():
        if cumul > sum(par_session.get(session, {}).values()):
            anomalies["records_manquants"] += 1
    cumuls: dict[str, list[dict]] = {}
    for s in sessions:
        if s["session"] not in avec_records:
            cumuls.setdefault(s["session"], []).extend(s["cumuls"])
    for session, evenements in cumuls.items():
        # Une session reprise dans un autre fichier réécrit parfois les mêmes cumuls : un seul exemplaire.
        uniques = {(e["ts"], tuple(sorted(e["usage"].items()))): e for e in evenements}
        doublons += len(evenements) - len(uniques)
        deduits, repetitions = _deltas(list(uniques.values()), session, anomalies)
        appels.extend(deduits)
        doublons += repetitions
    appels.sort(key=lambda a: a["ts"])
    if avec_cwd:
        dossiers = {s["session"]: s["cwd"] for s in sessions if s["cwd"]}
        for s in sessions:  # identifiant d'un record différent de celui de session_meta : cwd de son fichier
            if s["cwd"]:
                for r in s["records"]:
                    dossiers.setdefault(r["session"], s["cwd"])
        for a in appels:
            a["cwd"] = dossiers.get(a["session"])
    return appels, {"doublons_ignores": doublons, "anomalies": dict(sorted(anomalies.items())), "versions_cli": versions}


def entete(appels_retenus: list[dict], infos: dict, repertoire_type: str) -> dict:
    """Bloc ``codex`` du bilan : compteurs de la période, sans chemin ni identifiant de session ou de compte."""
    return {
        "repertoire_type": repertoire_type,
        "sessions": len({a["session"] for a in appels_retenus}),
        "appels": sum(1 for a in appels_retenus if not a["non_ventiles"]),
        "tokens_non_ventiles": sum(a["non_ventiles"] for a in appels_retenus),
        "doublons_ignores": infos["doublons_ignores"],
        "anomalies": infos["anomalies"],
        "versions_cli": infos["versions_cli"],
        "note": f"Coût Codex : {LIBELLE_COUT}. Impact non calculé. {PORTEE_COMPTEURS}",
    }


# --- Coût et blocs ---
def cout_appel(appel: dict, tarif: dict) -> tuple[dict, float]:
    """Parts du coût d'un appel (USD) et son coût d'input sans cache, majorations de long contexte comprises."""
    f_entree = f_sortie = 1.0
    long = tarif.get("long_contexte")
    if long and appel["contexte"] > long["seuil_tokens_entree"]:
        f_entree, f_sortie = long["facteur_entree"], long["facteur_sortie"]
    parts = {
        "entree": appel["entree"] * tarif["entree"] * f_entree / 1e6,
        "ecriture": appel["ecrit_5m"] * tarif["ecriture_cache"] * f_entree / 1e6,
        "lecture": appel["lu"] * tarif["entree_cache"] * f_entree / 1e6,
        "sortie": appel["sortie"] * tarif["sortie"] * f_sortie / 1e6,
    }
    sans_cache = (appel["entree"] + appel["ecrit_5m"] + appel["lu"]) * tarif["entree"] * f_entree / 1e6
    return parts, sans_cache


ETATS_IMPACT = {"profil": "calcule", "proxy": "proxy", "local": "calcule"}  # qualité d'un impact estimé (OpenCode) -> état du statut


def statut(cout: dict | None, raisons: list[str], qualite_impact: str | None = None) -> dict:
    return {"tokens": "observe", "cout": "calcule" if cout is not None else "indisponible",
            "impact": ETATS_IMPACT.get(qualite_impact, "indisponible"), "raisons": raisons}


def par_modele(appels_retenus: list[dict], methode: str, grille: dict | None = None) -> list[dict]:
    """Un bloc par modèle Codex, dans l'ordre d'apparition ; coût ``null`` si non calculable, impact toujours ``null``."""
    grille = grille if grille is not None else lire_grille()
    groupes: dict[str, list[dict]] = {}
    for a in appels_retenus:
        groupes.setdefault(a["modele"], []).append(a)
    blocs = []
    for modele, liste in groupes.items():
        ventiles = [a for a in liste if not a["non_ventiles"]]
        if not ventiles:
            continue  # seulement des tokens non ventilés : comptés dans l'en-tête ``codex``, pas de ligne de modèle
        incomplets = sum(1 for a in ventiles if not a["complet"])
        tarif = grille["modeles"].get(modele)
        raisons = []
        if tarif is None:
            raisons.append(f"modele absent de {GRILLE.name}")
        if incomplets:
            raisons.append("appels aux categories de tokens absentes ou invalides")
        cout = sans_cache = None
        if not raisons:
            parts = dict.fromkeys(POSTES, 0.0)
            sans_cache = 0.0
            for a in ventiles:
                p, s = cout_appel(a, tarif)
                for poste in POSTES:
                    parts[poste] += p[poste]
                sans_cache += s
            cout = {k: round(v, 6) for k, v in parts.items()}
            sans_cache = round(sans_cache, 6)
        non_ventiles = sum(a["non_ventiles"] for a in liste)
        if non_ventiles:
            raisons.append("tokens non ventiles exclus du cout et de l'impact")
        raisons.append(f"impact : parametres du modele inconnus pour {methode}")
        blocs.append({
            "modele": modele,
            "source": SOURCE,
            "appels": len(ventiles),
            "appels_incomplets": incomplets,
            "entree": sum(a["entree"] for a in ventiles),
            "ecrit_5m": sum(a["ecrit_5m"] for a in ventiles),
            "ecrit_1h": 0,
            "lu": sum(a["lu"] for a in ventiles),
            "sortie_declaree": sum(a["sortie_declaree"] for a in ventiles),
            "sortie": sum(a["sortie"] for a in ventiles),
            "raisonnement": sum(a["raisonnement"] for a in ventiles),
            "tokens_non_ventiles": non_ventiles,
            "cout": cout,
            "cout_sans_cache": sans_cache,
            "impact": None,
            "statut": statut(cout, raisons),
            "tarif": _tarif(tarif, grille) if tarif is not None else None,
            "note": f"Coût {LIBELLE_COUT}.",
        })
    return blocs


def _tarif(tarif: dict, grille: dict) -> dict:
    return {"grille": GRILLE.name, "verifie_le": grille.get("verifie_le"), "source": grille.get("source"),
            "unite": grille.get("unite"), "categories": list(POSTES), "prix": tarif}


# --- Fusion et totaux ---
def sommer_blocs(blocs: list[list[dict]]) -> list[dict]:
    """Somme les blocs Codex et OpenCode de plusieurs machines par source et modèle ; un coût ``null`` d'un côté rend
    la somme ``null``."""
    fusion: dict[tuple[str, str], dict] = {}
    for liste in blocs:
        for m in liste:
            if m.get("source") not in SOURCES_BLOCS:
                continue
            cle = (m["source"], m["modele"])
            if cle not in fusion:
                fusion[cle] = json.loads(json.dumps(m))
                continue
            dest = fusion[cle]
            for champ in CHAMPS_SOMMES:
                dest[champ] = dest.get(champ, 0) + m.get(champ, 0)
            for champ in CHAMPS_OPTIONNELS:
                if champ in m or champ in dest:  # ``null`` (prix absent) compte pour 0 : la somme reste un indicateur
                    dest[champ] = round((dest.get(champ) or 0) + (m.get(champ) or 0), 6)
            if dest["cout"] is None or m["cout"] is None:
                dest["cout"] = dest["cout_sans_cache"] = None
            else:
                dest["cout"] = {p: round(dest["cout"][p] + m["cout"][p], 6) for p in POSTES}
                dest["cout_sans_cache"] = round(dest["cout_sans_cache"] + m["cout_sans_cache"], 6)
            if "gratuit" in dest or "gratuit" in m:
                dest["gratuit"] = dest["cout"] is not None and bool(dest.get("gratuit")) and bool(m.get("gratuit"))
            if "ttl_inconnu" in dest or "ttl_inconnu" in m:
                dest["ttl_inconnu"] = bool(dest.get("ttl_inconnu")) or bool(m.get("ttl_inconnu"))
            if dest.get("impact") is not None and m.get("impact") is not None:  # OpenCode : impacts sommés ; Codex : toujours None
                dest["impact"] = {g: [dest["impact"][g][0] + m["impact"][g][0], dest["impact"][g][1] + m["impact"][g][1]]
                                  for g in dest["impact"]}
                dest["qualite"] = "proxy" if "proxy" in (dest.get("qualite"), m.get("qualite")) else dest.get("qualite")
            else:  # un côté sans impact : la somme n'en a pas (Codex : toujours ici)
                dest["impact"] = None
                dest.pop("hypotheses", None)
                if "qualite" in dest:
                    dest["qualite"] = "non_estime"
                    dest["impact_cle"] = None
            raisons = dest["statut"]["raisons"] + [r for r in m["statut"]["raisons"] if r not in dest["statut"]["raisons"]]
            dest["statut"] = statut(dest["cout"], raisons, dest.get("qualite") if dest["impact"] is not None else None)
            dest["tarif"] = dest["tarif"] or m["tarif"]
    return list(fusion.values())


def fusionner_entetes(entetes: list[dict]) -> dict:
    types = {e.get("repertoire_type") for e in entetes}
    anomalies: Counter = Counter()
    for e in entetes:
        anomalies.update(e.get("anomalies", {}))
    return {
        "repertoire_type": types.pop() if len(types) == 1 else "mixte",
        "sessions": sum(e.get("sessions", 0) for e in entetes),
        "appels": sum(e.get("appels", 0) for e in entetes),
        "tokens_non_ventiles": sum(e.get("tokens_non_ventiles", 0) for e in entetes),
        "doublons_ignores": sum(e.get("doublons_ignores", 0) for e in entetes),
        "anomalies": dict(sorted(anomalies.items())),
        "versions_cli": sorted({v for e in entetes for v in e.get("versions_cli", [])}),
        "note": entetes[0].get("note", f"Coût Codex : {LIBELLE_COUT}. Impact non calculé. {PORTEE_COMPTEURS}"),
    }


def marques_partielles(modeles: list[dict]) -> dict:
    """``cout_partiel`` / ``impact_partiel`` et la liste des modèles exclus des totaux (rien si aucun ``null``)."""
    sans_cout = [m["modele"] for m in modeles if m.get("cout") is None]
    sans_impact = [m["modele"] for m in modeles if m.get("impact") is None]
    marques: dict = {}
    if sans_cout:
        marques.update(cout_partiel=True, modeles_sans_cout=sans_cout)
    if sans_impact:
        marques.update(impact_partiel=True, modeles_sans_impact=sans_impact)
    return marques


# --- Sorties ---
SOURCES_PAGE = (("claude-code", "Claude Code", "~/.claude/projects"), ("vibe", "Mistral Vibe", "~/.vibe/logs/session/unified"),
                ("antigravity", "Antigravity", "~/.gemini/antigravity/brain"), (SOURCE, "Codex", "~/.codex/sessions"),
                ("copilot", "GitHub Copilot CLI", "~/.copilot/session-state"),
                ("kilo", "Kilo Code", "~/.config/Code/User/globalStorage/kilocode.kilo-code/tasks"),
                ("opencode", "OpenCode", "~/.local/share/opencode/opencode.db"))


def lignes_console(modeles: list[dict], entete_codex: dict | None = None) -> list[str]:
    """Mentions à afficher sous le tableau quand le bilan contient des blocs ou un en-tête Codex."""
    codex = [m for m in modeles if m.get("source") == SOURCE]
    if not codex and not entete_codex:
        return []
    lignes = [f"Codex : coût {LIBELLE_COUT} ; impact non calculé (paramètres des modèles inconnus)."]
    sans_cout = [m["modele"] for m in codex if m["cout"] is None]
    if sans_cout:
        lignes.append(f"Codex : coût indisponible pour {', '.join(sans_cout)} (exclu des totaux).")
    non_ventiles = (entete_codex or {}).get("tokens_non_ventiles", 0)
    if non_ventiles:
        nombre = f"{non_ventiles:,}".replace(",", " ")
        lignes.append(f"Codex : {nombre} tokens non ventilés (total sans détail par catégorie, "
                      "sessions anciennes), exclus du coût et de l'impact.")
    return lignes
