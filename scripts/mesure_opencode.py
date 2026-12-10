"""Usage OpenCode pour ``mesurer_couts.py`` / ``bilan_tokens.py`` : lecture de la base SQLite, normalisation (story 1).

Source : ``$OPENCODE_DB`` ou ``~/.local/share/opencode/opencode.db`` (OpenCode 2.4.5, schéma interne non public).

- **Lecture seule** : URI ``file:...?mode=ro``, ``PRAGMA query_only=1``, ``busy_timeout``. Jamais ``immutable=1``.
- **Tables lues** : ``session_v2``, ``session_message`` et la clé ``models-dev:v4:catalog`` de ``kv``, par requêtes à
  colonnes nommées. Aucune autre table (``account``, ``credential``...). Du JSON ``data`` d'un message ne sont gardés
  que ``tokens``, ``cost``, ``model``, ``agent`` et ``time`` ; aucun texte. Le catalogue n'est décodé qu'à la demande,
  une fois par exécution (``catalogue``).
- **Sélection par la colonne ``type``** : un appel par message ``assistant`` (``ventilation: appel``), une ligne par
  message ``compaction`` (``ventilation: compaction``), puis une ligne ``ventilation: reste`` par session = agrégats
  ``session_v2`` moins (assistant + compaction), bornée à zéro par compteur (``reste_negatif``). ``type`` inconnu :
  anomalie ``type_inconnu``. Si le reste d'un parent couvre les agrégats de ses enfants, ils en sont retirés
  (``parent_agrege``). Un message créé avant la session (fork) n'est pas compté (``message_fork_ignore``), ni comme
  appel ni dans le reste quand les agrégats l'incluent (si fork et enfants n'y tiennent pas ensemble, seul le plus
  gros est retiré). Le reste n'est pas un appel (``appels: 0``).
- **Normalisation** (format commun de ``mesure_codex``) : ``tokens.input`` EXCLUT déjà le cache, donc ``entree = input``,
  ``lu = cache.read``, ``ecrit_5m = cache.write`` (TTL inconnu : ``ttl_inconnu``), ``sortie = output + reasoning``,
  ``sortie_declaree = output``, ``raisonnement`` gardé à part (sous-ensemble de ``sortie``). ``cout`` : ``data.cost`` tel
  quel, ``cout_source = "opencode"``.
- **Robustesse** : JSON non-objet, illisible ou trop imbriqué, compteur texte, négatif ou au-delà de ``MAX_TOKENS``,
  horodatage hors plage : message ignoré et compté ``message_illisible``.

Stdlib seulement.
"""

from __future__ import annotations

import functools
import json
import math
import os
import re
import sqlite3
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import mesure_codex as mcx

UTC = timezone.utc  # noqa: UP017 - datetime.UTC n'existe qu'à partir de Python 3.11
SOURCE = "opencode"
VERSION_ATTENDUE = "2.4.5"
CLE_CATALOGUE = "models-dev:v4:catalog"
MODELE_INCONNU = "inconnu"
MAX_TOKENS = 2**53
BUSY_TIMEOUT_MS = 5000
TYPES_APPEL = ("assistant", "compaction")
TYPES_IGNORES = ("user", "idle", "synthetic")  # connus, sans tokens : ni compté ni anomalie
COMPTEURS = ("entree", "sortie_declaree", "raisonnement", "lu", "ecrit_5m")
# Colonne de session_v2 -> compteur normalisé
COLONNES_TOKENS = {"tokens_input": "entree", "tokens_output": "sortie_declaree", "tokens_reasoning": "raisonnement",
                   "tokens_cache_read": "lu", "tokens_cache_write": "ecrit_5m"}
REQUIS = {
    "session_v2": ("id", "parent_id", "directory", "cost", "agent", "model", "time_created", "time_updated",
                   *COLONNES_TOKENS),
    "session_message": ("id", "session_id", "type", "seq", "time_created", "data"),
}
_IDENTIFIANT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/+-]{0,119}$")


class ErreurOpenCode(RuntimeError):
    """Base absente, illisible ou de schéma inattendu ; le message dit quoi et pour quelle version d'OpenCode."""


def base_defaut() -> Path:
    env = os.environ.get("OPENCODE_DB")
    return Path(env).expanduser() if env else Path.home() / ".local" / "share" / "opencode" / "opencode.db"


# --- Ouverture et schéma ---
def ouvrir(base: Path | str) -> sqlite3.Connection:
    """Connexion en lecture seule (jamais de création ni d'écriture)."""
    chemin = Path(base).expanduser()
    if not chemin.is_file():
        raise ErreurOpenCode(f"base OpenCode introuvable : {chemin.name} (OpenCode {VERSION_ATTENDUE} attendu)")
    try:
        con = sqlite3.connect(chemin.resolve().as_uri() + "?mode=ro", uri=True, timeout=BUSY_TIMEOUT_MS / 1000)
        con.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
        con.execute("PRAGMA query_only=1")
    except sqlite3.Error as e:
        raise ErreurOpenCode(f"base OpenCode illisible ({type(e).__name__}), OpenCode {VERSION_ATTENDUE} attendu") from None
    return con


def verifier_schema(con: sqlite3.Connection) -> None:
    """Lève ``ErreurOpenCode`` qui nomme la table (ou la colonne) manquante et la version d'OpenCode attendue."""
    try:
        for table, colonnes in REQUIS.items():
            presentes = {ligne[1] for ligne in con.execute(f"PRAGMA table_info({table})")}
            if not presentes:
                raise ErreurOpenCode(f"table {table} absente de la base OpenCode (schéma attendu : OpenCode {VERSION_ATTENDUE})")
            manquantes = [c for c in colonnes if c not in presentes]
            if manquantes:
                raise ErreurOpenCode(f"colonne(s) {', '.join(manquantes)} absente(s) de la table {table} "
                                     f"(schéma attendu : OpenCode {VERSION_ATTENDUE})")
    except sqlite3.Error as e:
        raise ErreurOpenCode(f"base OpenCode illisible ({type(e).__name__}), OpenCode {VERSION_ATTENDUE} attendu") from None


# --- Valeurs ---
def _identifiant(valeur) -> str | None:
    return valeur if isinstance(valeur, str) and _IDENTIFIANT.match(valeur) else None


def _compteur(valeur) -> int | None:
    """Entier >= 0 et <= MAX_TOKENS, sinon ``None`` (texte, booléen, négatif, non entier, non fini, trop grand)."""
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)):
        return None
    if isinstance(valeur, float) and not math.isfinite(valeur):
        return None
    if valeur < 0 or valeur > MAX_TOKENS or valeur != int(valeur):
        return None
    return int(valeur)


def _fini(valeur) -> bool:
    """Nombre (hors booléen) fini et convertible en flottant : un entier JSON géant (10**400) ne lève pas."""
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)):
        return False
    try:
        return math.isfinite(valeur)
    except OverflowError:
        return False


def _cout(valeur) -> float | None:
    if not _fini(valeur) or valeur < 0:
        return None
    return float(valeur)


def horodatage_ms(valeur) -> str | None:
    """Époque en millisecondes -> ISO UTC ``AAAA-MM-JJTHH:MM:SS.mmmZ``, ``None`` si absente ou hors plage."""
    if not _fini(valeur):
        return None
    try:
        instant = datetime.fromtimestamp(valeur / 1000, UTC)
    except (ValueError, OverflowError, OSError):
        return None
    return instant.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _modele(valeur) -> tuple[str, str | None]:
    """(modèle, fournisseur) d'un ``model`` objet ``{providerID, id}`` ou d'une chaîne (éventuellement du JSON)."""
    if isinstance(valeur, str) and valeur.lstrip().startswith("{"):
        try:
            valeur = json.loads(valeur)
        except (ValueError, RecursionError):
            valeur = None
    if isinstance(valeur, dict):
        return _identifiant(valeur.get("id")) or MODELE_INCONNU, _identifiant(valeur.get("providerID"))
    ident = _identifiant(valeur)
    if ident and "/" in ident:
        fournisseur, _, nom = ident.partition("/")
        return nom, fournisseur
    return ident or MODELE_INCONNU, None


def _normaliser_dossier(valeur) -> str:
    return str(valeur or "").replace("\\", "/").rstrip("/").casefold()


def _extraire(texte, anomalies: Counter) -> dict | None:
    """Ne garde de ``data`` que tokens, cost, model, agent, time. ``None`` (et ``message_illisible``) si inutilisable."""
    try:
        data = json.loads(texte)
    except (ValueError, TypeError, RecursionError):
        anomalies["message_illisible"] += 1
        return None
    if not isinstance(data, dict):
        anomalies["message_illisible"] += 1
        return None
    tokens = data.get("tokens")
    if not isinstance(tokens, dict):
        anomalies["usage_absent"] += 1
        return None
    cache = tokens.get("cache")
    cache = cache if isinstance(cache, dict) else {}
    brut = {"entree": tokens.get("input"), "sortie_declaree": tokens.get("output"),
            "raisonnement": tokens.get("reasoning"), "lu": cache.get("read"), "ecrit_5m": cache.get("write")}
    valeurs = {}
    for nom, v in brut.items():
        if v is None:
            valeurs[nom] = 0
            continue
        c = _compteur(v)
        if c is None:
            anomalies["message_illisible"] += 1
            return None
        valeurs[nom] = c
    cout = data.get("cost")
    temps = data.get("time") if isinstance(data.get("time"), dict) else {}
    modele, fournisseur = _modele(data.get("model"))
    agent = data.get("agent")
    return {**valeurs, "cout": _cout(cout) if cout is not None else None, "modele": modele, "provider": fournisseur,
            "agent": _identifiant(agent), "temps": {k: temps.get(k) for k in ("created", "firstToken", "completed")}}


def _duree(a, b) -> float | None:
    if not _fini(a) or not _fini(b):
        return None
    try:
        d = (b - a) / 1000
    except OverflowError:
        return None
    return d if math.isfinite(d) and d >= 0 else None


def _appel(session: dict, ventilation: str, ts: str, valeurs: dict, **extra) -> dict:
    sortie = valeurs["sortie_declaree"] + valeurs["raisonnement"]
    return {
        "source": SOURCE, "session": session["id"], "projet": session["projet"], "agent": valeurs.get("agent") or session["agent"],
        "modele": valeurs["modele"], "provider": valeurs.get("provider"), "ts": ts, "ventilation": ventilation,
        "appels": 0 if ventilation == "reste" else 1,  # le reste n'est pas un appel (convention non_ventiles de Codex)
        "entree": valeurs["entree"], "ecrit_5m": valeurs["ecrit_5m"], "ecrit_1h": 0, "lu": valeurs["lu"],
        "sortie_declaree": valeurs["sortie_declaree"], "sortie": sortie, "raisonnement": valeurs["raisonnement"],
        "ttl_inconnu": valeurs["ecrit_5m"] > 0, "cout": valeurs["cout"], "cout_source": SOURCE, "duree_s": None,
        "ttft_s": None, **extra,
    }


# --- Lecture ---
def _lire_tables(con: sqlite3.Connection) -> tuple[list[tuple], list[tuple]]:
    sessions = con.execute(
        "SELECT id, parent_id, directory, cost, agent, model, time_created, time_updated, tokens_input, tokens_output, "
        "tokens_reasoning, tokens_cache_read, tokens_cache_write FROM session_v2 ORDER BY time_created, id").fetchall()
    messages = con.execute(  # data n'est lu que pour les types qui portent des tokens : jamais le texte d'un user
        "SELECT id, session_id, type, time_created, CASE WHEN type IN ('assistant', 'compaction') THEN data END "
        "FROM session_message ORDER BY session_id, seq, id").fetchall()
    return sessions, messages


def _session(ligne: tuple, anomalies: Counter) -> dict | None:
    (ident, parent, dossier, cout, agent, modele, cree, maj, *tokens) = ligne
    agregats = [_compteur(t) for t in tokens]
    ts_maj = horodatage_ms(maj)
    cree_ms = cree if isinstance(cree, (int, float)) and not isinstance(cree, bool) else None
    if (not isinstance(ident, str) or None in agregats or _cout(cout) is None or ts_maj is None or cree_ms is None):
        anomalies["session_illisible"] += 1
        return None
    mod, fournisseur = _modele(modele)
    return {"id": ident, "parent": parent if isinstance(parent, str) else None, "projet": dossier if isinstance(dossier, str) else "",
            "agent": _identifiant(agent), "modele": mod, "provider": fournisseur, "cree_ms": cree_ms, "ts_maj": ts_maj,
            "agregats": dict(zip(COMPTEURS_SESSION, agregats)), "cout": _cout(cout), "appels": []}


COMPTEURS_SESSION = tuple(COLONNES_TOKENS.values())


def lire_sessions(base: Path | str, depuis: str | None = None, jusqu_a: str | None = None, projet: str | None = None) -> tuple[list[dict], dict]:
    """Sessions de la base avec leurs lignes d'appel normalisées (``session["appels"]``), et les infos de lecture.

    ``depuis`` / ``jusqu_a`` : bornes ISO UTC (inclusive, exclusive) sur l'horodatage des lignes ; ``projet`` : dossier
    de la session (casse, barres et slash final ignorés). Les anomalies portent sur toute la base lue.
    """
    anomalies: Counter = Counter()
    con = ouvrir(base)
    try:
        verifier_schema(con)
        try:
            lignes_sessions, lignes_messages = _lire_tables(con)
        except sqlite3.Error as e:
            raise ErreurOpenCode(f"lecture de la base OpenCode impossible ({type(e).__name__}), OpenCode {VERSION_ATTENDUE} attendu") from None
    finally:
        con.close()
    sessions = {s["id"]: s for s in (_session(ligne, anomalies) for ligne in lignes_sessions) if s}
    sommes: dict[str, dict[str, float]] = {sid: {**dict.fromkeys(COMPTEURS_SESSION, 0), "cout": 0.0} for sid in sessions}
    forks: dict[str, dict[str, float]] = {sid: {**dict.fromkeys(COMPTEURS_SESSION, 0), "cout": 0.0} for sid in sessions}
    vus: set = set()
    for mid, sid, genre, cree, data in lignes_messages:
        session = sessions.get(sid)
        if session is None or mid in vus:
            continue
        vus.add(mid)
        if genre in TYPES_IGNORES:
            continue
        if genre not in TYPES_APPEL:
            anomalies["type_inconnu"] += 1
            continue
        ts = horodatage_ms(cree)
        if ts is None:
            anomalies["message_illisible"] += 1
            continue
        if cree < session["cree_ms"]:
            anomalies["message_fork_ignore"] += 1
            herite = _extraire(data, Counter())  # ses anomalies éventuelles ne sont pas recomptées
            if herite is not None:  # retiré du reste si les agrégats l'incluent (voir _ajouter_restes)
                for nom in COMPTEURS_SESSION:
                    forks[sid][nom] += herite[nom]
                forks[sid]["cout"] += herite["cout"] or 0.0
            continue
        valeurs = _extraire(data, anomalies)
        if valeurs is None:
            continue
        t = valeurs["temps"]
        ligne = _appel(session, "appel" if genre == "assistant" else "compaction", ts, valeurs,
                       duree_s=_duree(t["created"], t["completed"]), ttft_s=_duree(t["created"], t["firstToken"]))
        session["appels"].append(ligne)
        for nom in COMPTEURS_SESSION:
            sommes[sid][nom] += valeurs[nom]
        sommes[sid]["cout"] += valeurs["cout"] or 0.0
    _ajouter_restes(sessions, sommes, anomalies, forks)
    retenues = []
    cible = _normaliser_dossier(projet) if projet else None
    for s in sessions.values():
        if cible is not None and _normaliser_dossier(s["projet"]) != cible:
            continue
        s["appels"] = [a for a in s["appels"] if (depuis is None or a["ts"] >= depuis) and (jusqu_a is None or a["ts"] < jusqu_a)]
        if s["appels"]:
            retenues.append(s)
    return retenues, {"anomalies": dict(sorted(anomalies.items())), "version_attendue": VERSION_ATTENDUE}


def _couvre(reste: dict, part: dict) -> bool:
    """``part`` non nul et contenu dans ``reste`` sur chaque compteur et le coût (tolérance flottante sur le coût)."""
    return any(part.values()) and all(reste[nom] >= part[nom] - (1e-9 if nom == "cout" else 0) for nom in reste)


def _moins(reste: dict, part: dict) -> dict:
    return {nom: max(0 if nom != "cout" else 0.0, reste[nom] - part[nom]) for nom in reste}


def _ajouter_restes(sessions: dict, sommes: dict, anomalies: Counter, forks: dict | None = None) -> None:
    """Ligne ``reste`` par session : agrégats - (assistant + compaction), borné à 0 ; enfants retirés d'un parent qui les agrège.

    Les messages hérités d'un fork sont retirés du reste quand il les couvre (agrégats qui les incluent) : comptés dans
    la session d'origine, ils ne le sont jamais une seconde fois.
    """
    enfants: dict[str, list[dict]] = {}
    for s in sessions.values():
        if s["parent"] in sessions:
            enfants.setdefault(s["parent"], []).append(s)
    for sid, s in sessions.items():
        reste = {nom: s["agregats"][nom] - sommes[sid][nom] for nom in COMPTEURS_SESSION}
        reste["cout"] = s["cout"] - sommes[sid]["cout"]
        if any(v < 0 for nom, v in reste.items() if nom != "cout") or reste["cout"] < -1e-9:
            anomalies["reste_negatif"] += 1
        reste = {nom: max(0 if nom != "cout" else 0.0, v) for nom, v in reste.items()}
        herite = (forks or {}).get(sid) or {}
        kids = enfants.get(sid, [])
        cumul = {nom: sum(k["agregats"][nom] for k in kids) for nom in COMPTEURS_SESSION}
        cumul["cout"] = sum(k["cout"] for k in kids)
        retirer_fork, retirer_enfants = _couvre(reste, herite), bool(kids) and _couvre(reste, cumul)
        if retirer_fork and retirer_enfants and not _couvre(reste, {nom: herite[nom] + cumul[nom] for nom in cumul}):
            # chacun tient seul dans le reste, pas les deux : on retire le plus gros, celui qui laisse le plus petit
            # résidu (sinon un fork non agrégé bloquerait parent_agrege, et inversement)
            if sum(herite[nom] for nom in COMPTEURS_SESSION) > sum(cumul[nom] for nom in COMPTEURS_SESSION):
                retirer_enfants = False
            else:
                retirer_fork = False
        if retirer_fork:
            reste = _moins(reste, herite)
        if retirer_enfants:
            anomalies["parent_agrege"] += 1
            reste = _moins(reste, cumul)
        if any(v for v in reste.values()):
            valeurs = {**{nom: reste[nom] for nom in COMPTEURS_SESSION}, "cout": reste["cout"], "modele": s["modele"],
                       "provider": s["provider"], "agent": s["agent"]}
            s["appels"].append(_appel(s, "reste", s["ts_maj"], valeurs))


def appels(session: dict) -> list[dict]:
    """Lignes d'appel d'une session : appels, compactions, puis le reste éventuel."""
    return list(session["appels"])


def collecter(base: Path | str, depuis: str | None = None, jusqu_a: str | None = None, projet: str | None = None) -> tuple[list[dict], dict]:
    """Toutes les lignes retenues, en ordre chronologique, et les infos de lecture."""
    sessions, infos = lire_sessions(base, depuis, jusqu_a, projet)
    lignes = sorted((a for s in sessions for a in s["appels"]), key=lambda a: a["ts"])
    return lignes, infos


# --- Catalogue (à la demande) ---
@functools.lru_cache(maxsize=4)
def _decoder_catalogue(chemin: str) -> dict:
    con = ouvrir(chemin)
    try:
        ligne = con.execute("SELECT value FROM kv WHERE key = ?", (CLE_CATALOGUE,)).fetchone()
    except sqlite3.Error as e:
        raise ErreurOpenCode(f"table kv illisible ({type(e).__name__}), OpenCode {VERSION_ATTENDUE} attendu") from None
    finally:
        con.close()
    if ligne is None:
        raise ErreurOpenCode(f"catalogue {CLE_CATALOGUE} absent de la table kv (OpenCode {VERSION_ATTENDUE} attendu)")
    try:
        enveloppe = json.loads(ligne[0])
        corps = enveloppe["body"]
        return json.loads(corps) if isinstance(corps, str) else corps
    except (ValueError, KeyError, TypeError, RecursionError):
        raise ErreurOpenCode(f"catalogue {CLE_CATALOGUE} illisible (OpenCode {VERSION_ATTENDUE} attendu)") from None


def catalogue(base: Path | str) -> dict:
    """Catalogue models.dev v4 de la base, décodé au plus une fois par exécution et seulement si on l'appelle."""
    return _decoder_catalogue(str(Path(base).expanduser().resolve()))


# --- Prix, recalcul de contrôle et blocs par modèle (story 2) ---
TOLERANCE_COUT = 1e-9
ETATS_PRIX = ("connu", "absent", "gratuit")
LIBELLE_COUT = "lu depuis OpenCode (coût stocké par message), recalcul de contrôle sur le catalogue models.dev"


def _prix(valeur) -> float | None:
    return float(valeur) if _fini(valeur) and valeur >= 0 else None


def _prix_ecriture(cache) -> float | None:
    """Prix d'écriture d'un bloc ``cache`` : ``write``, à défaut ``explicit.write`` (comme OpenCode 2.4.5).

    Objet par TTL : ``5m`` s'il existe (convention de la spec, OpenCode ne ventile pas le TTL), sinon la première valeur
    dans l'ordre du catalogue, celle que retient OpenCode (``{"30m", "12h"}`` -> ``30m``). ``None`` si aucun prix.
    """
    if not isinstance(cache, dict):
        return None
    explicite = cache.get("explicit")
    for valeur in (cache.get("write"), explicite.get("write") if isinstance(explicite, dict) else None):
        if isinstance(valeur, dict):
            valeur = valeur["5m"] if "5m" in valeur else next(iter(valeur.values()), None)
        if valeur is not None:
            return _prix(valeur)
    return None


def _surcharges(cote: dict) -> list[dict]:
    ov = cote.get("overrides")
    return [o for o in ov if isinstance(o, dict)] if isinstance(ov, list) else []


def _seuil_contexte(ov: dict) -> float | None:
    """Seuil d'une surcharge dont ``when`` n'a que ``context`` : ``gt``, sinon ``gte`` ; ``None`` pour les autres
    conditions (``service_tier``, ``batch``, horaires...). OpenCode 2.4.5 lit ``gte`` comme ``gt`` (contexte > seuil)."""
    quand = ov.get("when")
    ctx = quand.get("context") if isinstance(quand, dict) and len(quand) == 1 else None
    seuil = (ctx["gt"] if ctx.get("gt") is not None else ctx.get("gte")) if isinstance(ctx, dict) else None
    return float(seuil) if _fini(seuil) else None


def tarif_modele(cat: dict, provider: str | None, modele: str, contexte: int = 0) -> dict | None:
    """Prix en $/Mtok du modèle chez ce fournisseur (``entree``, ``sortie``, ``lecture``, ``ecriture``), ou ``None`` si absent.

    Absent = fournisseur ou modèle inconnu du catalogue, pas de bloc ``cost.text``, unité autre que le token, prix
    d'entrée ou de sortie manquant. Un cache sans prix compte pour 0. Palier : comme la fonction de coût d'OpenCode
    2.4.5, les seuils de contexte des deux côtés forment les paliers ; on retient le plus haut seuil strictement dépassé
    par le contexte, et chaque côté y prend ses surcharges (son prix de base s'il n'en a pas à ce seuil). Le prix
    ``reasoning`` du catalogue n'est pas lu (OpenCode facture le raisonnement au prix de sortie).
    """
    fournisseur = cat.get(provider) if isinstance(provider, str) and isinstance(cat, dict) else None
    modeles = fournisseur.get("models") if isinstance(fournisseur, dict) else None
    fiche = modeles.get(modele) if isinstance(modeles, dict) else None
    cout = fiche.get("cost") if isinstance(fiche, dict) else None
    texte = cout.get("text") if isinstance(cout, dict) else None
    if not isinstance(texte, dict) or not isinstance(texte.get("input"), dict) or not isinstance(texte.get("output"), dict):
        return None
    entree, sortie = texte["input"], texte["output"]
    if entree.get("unit") not in (None, "token") or sortie.get("unit") not in (None, "token"):
        return None
    seuils = [s for cote in (entree, sortie) for o in _surcharges(cote) if (s := _seuil_contexte(o)) is not None]
    palier = max((s for s in seuils if contexte > s), default=None)
    cache = entree.get("cache") if isinstance(entree.get("cache"), dict) else {}
    brut = {"entree": entree.get("price"), "sortie": sortie.get("price"), "lecture": cache.get("read"),
            "ecriture": _prix_ecriture(cache)}
    if palier is not None:
        for o in _surcharges(entree):
            if _seuil_contexte(o) == palier:
                c = o.get("cache") if isinstance(o.get("cache"), dict) else {}
                brut["entree"] = o["price"] if o.get("price") is not None else brut["entree"]
                brut["lecture"] = c["read"] if c.get("read") is not None else brut["lecture"]
                ecriture = _prix_ecriture(c)
                brut["ecriture"] = ecriture if ecriture is not None else brut["ecriture"]
        for o in _surcharges(sortie):
            if _seuil_contexte(o) == palier and o.get("price") is not None:
                brut["sortie"] = o["price"]
    p_entree, p_sortie = _prix(brut["entree"]), _prix(brut["sortie"])
    if p_entree is None or p_sortie is None:
        return None
    return {"entree": p_entree, "sortie": p_sortie, "lecture": _prix(brut["lecture"]) or 0.0,
            "ecriture": brut["ecriture"] or 0.0}


def cout_recalcule(ligne: dict, tarif: dict) -> tuple[dict, float]:
    """Parts du coût d'une ligne (USD) et son coût d'entrée sans cache : ``sortie = output + reasoning``, une seule fois."""
    ecrit = ligne["ecrit_5m"] + ligne["ecrit_1h"]
    parts = {"entree": ligne["entree"] * tarif["entree"] / 1e6, "ecriture": ecrit * tarif["ecriture"] / 1e6,
             "lecture": ligne["lu"] * tarif["lecture"] / 1e6, "sortie": ligne["sortie"] * tarif["sortie"] / 1e6}
    return parts, (ligne["entree"] + ecrit + ligne["lu"]) * tarif["entree"] / 1e6


def chiffrer(lignes: list[dict], base: Path | str, anomalies: Counter | None = None) -> Counter:
    """Annote chaque ligne : ``etat_prix`` (connu, absent, gratuit), ``cout`` (``None`` si absent), ``cout_recalcule``,
    ``parts``, ``cout_sans_cache``, ``gratuit``, ``ecart_cout``. Le coût stocké fait foi, le recalcul le contrôle.

    Prix absent : ``cout`` ``None``, jamais 0 (un 0 stocké ne prouve pas la gratuité). Le catalogue n'est décodé que s'il
    y a des lignes, une fois par exécution ; illisible ou absent, tous les prix sont absents (``catalogue_indisponible``).
    """
    anomalies = anomalies if anomalies is not None else Counter()
    if not lignes:
        return anomalies
    try:
        cat = catalogue(base)
    except ErreurOpenCode:
        cat = {}
        anomalies["catalogue_indisponible"] += 1
    for a in lignes:
        a.setdefault("cout_stocke", a["cout"])  # le coût lu dans la base, avant tout recalcul
        contexte = a["entree"] + a["ecrit_5m"] + a["ecrit_1h"] + a["lu"]
        tarif = tarif_modele(cat, a["provider"], a["modele"], contexte)
        a.update(parts=None, cout_recalcule=None, cout_sans_cache=None, gratuit=False, ecart_cout=False)
        if tarif is None:
            a["etat_prix"], a["cout"] = "absent", None
            if a["cout_stocke"]:
                anomalies["cout_stocke_ignore"] += 1  # coût stocké > 0 pour un prix absent du catalogue : pas dans les totaux
            continue
        parts, sans_cache = cout_recalcule(a, tarif)
        recalcule = sum(parts.values())
        a.update(parts=parts, cout_sans_cache=sans_cache, cout_recalcule=recalcule)
        a["gratuit"] = not any(tarif.values())
        a["etat_prix"] = "gratuit" if a["gratuit"] else "connu"
        if a["cout_stocke"] is None:
            a["cout"], a["cout_source"] = recalcule, "recalcul"
        else:
            a["cout"] = a["cout_stocke"]
            a["ecart_cout"] = abs(a["cout_stocke"] - recalcule) > TOLERANCE_COUT
            if a["ecart_cout"]:
                anomalies["ecart_cout"] += 1
    return anomalies


def _cle_bloc(a: dict) -> str:
    return f"{a['provider']}/{a['modele']}" if a["provider"] else a["modele"]


def _parts_retenues(a: dict) -> tuple[dict, float]:
    """Parts par poste (et coût d'entrée sans cache) d'une ligne chiffrée, de somme égale à son coût retenu ``a["cout"]``.

    Le coût stocké (ou, à défaut, le recalcul) est réparti selon les proportions du recalcul. Recalcul nul mais coût
    retenu positif (le modèle est gratuit au catalogue depuis l'appel) : tout le coût va au poste ``sortie``."""
    parts, evite = a["parts"], a["cout_sans_cache"]
    total = sum(parts.values())
    if total > 0:
        k = a["cout"] / total
        return {p: v * k for p, v in parts.items()}, evite * k
    if a["cout"]:
        return {**dict.fromkeys(mcx.POSTES, 0.0), "sortie": a["cout"]}, evite
    return dict(parts), evite


def par_modele(lignes: list[dict]) -> list[dict]:
    """Un bloc par ``fournisseur/modèle`` (ordre d'apparition), convention Codex : ``cout`` ``None`` si le prix est absent
    (exclu des totaux), sinon parts dont la somme est le coût retenu (stocké, sinon recalcul : ``_parts_retenues``) ; ``impact`` toujours ``None`` (story 4a). Lignes déjà passées par ``chiffrer``."""
    groupes: dict[str, list[dict]] = {}
    for a in lignes:
        groupes.setdefault(_cle_bloc(a), []).append(a)
    blocs = []
    for cle, liste in groupes.items():
        absent = any(a["etat_prix"] == "absent" for a in liste)
        gratuit = not absent and all(a["gratuit"] for a in liste)
        cout = sans_cache = None
        raisons = []
        if absent:
            raisons.append(f"prix absent du catalogue OpenCode pour {cle}")
        else:
            # Décision 4 : le coût stocké fait foi. Les parts du recalcul sont mises à l'échelle ligne par ligne pour que
            # leur somme égale le coût retenu (celui de ``mesurer_couts --opencode`` et de ``resume.md``).
            cout = dict.fromkeys(mcx.POSTES, 0.0)
            sans_cache = 0.0
            for a in liste:
                parts, evite = _parts_retenues(a)
                for p in mcx.POSTES:
                    cout[p] += parts[p]
                sans_cache += evite
            cout = {p: round(v, 6) for p, v in cout.items()}
            sans_cache = round(sans_cache, 6)
        if gratuit:
            raisons.append("modele gratuit (prix declares a zero dans le catalogue)")
        ecarts = sum(1 for a in liste if a["ecart_cout"])
        if ecarts:
            raisons.append(f"{ecarts} ligne(s) dont le cout stocke s'ecarte du recalcul")
        raisons.append("impact : non calcule pour OpenCode")
        blocs.append({
            "modele": cle, "source": SOURCE, "appels": sum(a["appels"] for a in liste), "appels_incomplets": 0,
            "entree": sum(a["entree"] for a in liste), "ecrit_5m": sum(a["ecrit_5m"] for a in liste), "ecrit_1h": 0,
            "lu": sum(a["lu"] for a in liste), "sortie_declaree": sum(a["sortie_declaree"] for a in liste),
            "sortie": sum(a["sortie"] for a in liste), "raisonnement": sum(a["raisonnement"] for a in liste),
            "tokens_non_ventiles": 0, "cout": cout, "cout_sans_cache": sans_cache, "impact": None, "gratuit": gratuit,
            "cout_stocke": None if absent else round(sum(a["cout_stocke"] or 0.0 for a in liste), 6),
            "cout_retenu": None if absent else round(sum(a["cout"] for a in liste), 6),  # stocké, sinon recalcul
            "ecart_cout": ecarts, "ttl_inconnu": any(a["ttl_inconnu"] for a in liste),
            "statut": mcx.statut(cout, raisons), "tarif": None, "note": f"Coût {LIBELLE_COUT}.",
        })
    return blocs


# --- Bilan mensuel (bilan_tokens.py --opencode) ---
def entete(lignes: list[dict], infos: dict, repertoire_type: str) -> dict:
    """Bloc ``opencode`` du bilan : compteurs de la période, sans chemin ni identifiant de session ; mêmes clés que
    l'en-tête Codex pour que ``mcx.fusionner_entetes`` le fusionne."""
    return {
        "repertoire_type": repertoire_type,
        "sessions": len({a["session"] for a in lignes}),
        "appels": sum(a["appels"] for a in lignes),
        "tokens_non_ventiles": 0,
        "doublons_ignores": 0,
        "anomalies": dict(sorted(infos.get("anomalies", {}).items())),
        "versions_cli": [],
        "note": f"Coût OpenCode : {LIBELLE_COUT}. Impact non calculé.",
    }


def lignes_console(modeles: list[dict], en_tete: dict | None = None) -> list[str]:
    """Mentions à afficher sous le tableau quand le bilan contient des blocs ou un en-tête OpenCode."""
    blocs = [m for m in modeles if m.get("source") == SOURCE]
    if not blocs and not en_tete:
        return []
    lignes = [f"OpenCode : coût {LIBELLE_COUT} ; impact non calculé (indisponible pour OpenCode)."]
    sans_cout = [m["modele"] for m in blocs if m["cout"] is None]
    if sans_cout:
        lignes.append(f"OpenCode : coût indisponible pour {', '.join(sans_cout)} (exclu des totaux).")
    anomalies = (en_tete or {}).get("anomalies") or {}
    if anomalies:
        lignes.append("OpenCode : anomalies de lecture : " + ", ".join(f"{k} ({v})" for k, v in sorted(anomalies.items())) + ".")
    return lignes
