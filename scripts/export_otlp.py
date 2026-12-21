"""Export OTLP/HTTP JSON des mesures de ``mesurer_couts.py`` (bibliothèque standard, Python 3.10).

Script du dépôt seulement (hors paquet ``uvx``). Lit ``<mesures>/agents.csv`` (et ``branches.csv`` s'il
existe) et envoie à un collecteur OpenTelemetry :

- ``agent_cost_kit.agent.cost`` (USD, Gauge, ``asDouble``) ;
- ``agent_cost_kit.token.usage`` (``{token}``, Sum CUMULATIVE monotone, ``asInt``), un point par type
  (``cache_write_5m``, ``cache_write_1h``, ``cache_read``, ``output``), début = 00:00 UTC du jour ;
- ``agent_cost_kit.agent.cache_expirations`` (Gauge, ``asInt``).

Garde-fous : aucune destination par défaut (``--endpoint`` ou ``AGENT_COST_KIT_OTLP_ENDPOINT`` ; les
``OTEL_EXPORTER_OTLP_*`` ne sont pas lues), HTTPS sauf boucle locale, aucun proxy, aucune redirection,
``description`` et chemins jamais envoyés, noms pseudonymisés par HMAC-SHA-256 d'un sel local sauf
``--avec-noms``.

Codes : 0 succès ; 1 mesures absentes ou illisibles ; 2 configuration refusée ; 3 échec HTTP.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import hmac
import http.client
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mesurer_couts as mc  # noqa: E402  (ENTETES_AGENTS, clés de tarifs.json)

TAILLE_LOT = 1000
DELAI_S = 10
HOTES_LOCAUX = {"localhost", "127.0.0.1", "::1"}
INT64_MAX = 2**63 - 1
TAILLE_REPONSE_MAX = 1 << 20
NOM_ENTETE = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+")  # token de la RFC 9110
TYPES_TOKENS = (
    ("cache_write_5m", "ecrit_5m"),
    ("cache_write_1h", "ecrit_1h"),
    ("cache_read", "lu"),
    ("output", "sortie_estimee"),
)
TYPES_CONNUS = {
    "dev-story", "second-avis", "reviewer", "lookup",
    "general-purpose", "Explore", "Plan", "statusline-setup", "claude-code-guide",
    "MAIN",
}
PREFIXE_KIT = "agent-cost-kit:"
METRIQUE_COUT = "agent_cost_kit.agent.cost"
METRIQUE_TOKENS = "agent_cost_kit.token.usage"
METRIQUE_EXPIRATIONS = "agent_cost_kit.agent.cache_expirations"


class Refus(Exception):
    """Erreur qui donne un code de sortie et un message (sans secret)."""

    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


# --- Destination et en-têtes -------------------------------------------------------------------------


def verifier_destination(url: str) -> str:
    """URL finale de ``POST`` (``/v1/metrics`` ajouté si absent), ou ``Refus`` code 2."""
    url = url.strip()
    try:
        parties = urllib.parse.urlsplit(url)
        port = parties.port
    except ValueError:
        raise Refus(2, "destination refusée : URL invalide.") from None
    schema = parties.scheme.lower()
    hote = (parties.hostname or "").lower()
    if schema not in ("http", "https") or not hote:
        raise Refus(2, "destination refusée : schéma http(s) et hôte exigés.")
    if "@" in parties.netloc:
        raise Refus(2, "destination refusée : identifiants dans l'URL interdits (utiliser AGENT_COST_KIT_OTLP_HEADERS).")
    if parties.query or parties.fragment or "?" in url or "#" in url:
        raise Refus(2, "destination refusée : paramètres (?) et fragment (#) interdits.")
    if schema == "http" and hote not in HOTES_LOCAUX:
        raise Refus(2, "destination refusée : HTTPS exigé (http seulement vers localhost, 127.0.0.1 ou [::1]).")
    chemin = parties.path.rstrip("/")
    if any(not 33 <= ord(c) <= 126 for c in chemin):
        raise Refus(2, "destination refusée : chemin avec espace, caractère de contrôle ou non ASCII (l'encoder en %XX).")
    if not chemin.endswith("/v1/metrics"):
        chemin += "/v1/metrics"
    netloc = f"[{hote}]" if ":" in hote else hote
    if port is not None:
        netloc += f":{port}"
    return urllib.parse.urlunsplit((schema, netloc, chemin, "", ""))


def origine(url: str) -> str:
    """Schéma, hôte et port seulement : ce qui peut s'afficher."""
    parties = urllib.parse.urlsplit(url)
    hote = parties.hostname or ""
    if ":" in hote:
        hote = f"[{hote}]"
    port = parties.port or (443 if parties.scheme == "https" else 80)
    return f"{parties.scheme}://{hote}:{port}"


def lire_entetes(brut: str) -> dict[str, str]:
    """``k=v,k2=v2`` coupé au premier ``=``, décodé en pourcentage. Valeurs jamais affichées."""
    entetes: dict[str, str] = {}
    for rang, paire in enumerate(brut.split(","), 1):
        if not paire.strip():
            continue
        cle, egal, valeur = paire.partition("=")
        cle = urllib.parse.unquote(cle.strip())
        if not egal or not cle:
            raise Refus(2, f"AGENT_COST_KIT_OTLP_HEADERS : paire n° {rang} mal formée (attendu clé=valeur).")
        valeur = urllib.parse.unquote(valeur.strip())
        # Validés ici, sinon http.client lève une ValueError dont le message contient la valeur (le jeton).
        if not NOM_ENTETE.fullmatch(cle):
            raise Refus(2, f"AGENT_COST_KIT_OTLP_HEADERS : nom d'en-tête invalide (paire n° {rang}).")
        if any(c != "\t" and (ord(c) < 32 or ord(c) == 127 or ord(c) > 255) for c in valeur):
            raise Refus(2, f"AGENT_COST_KIT_OTLP_HEADERS : valeur de la paire n° {rang} refusée "
                           "(caractère de contrôle ou hors Latin-1).")
        entetes[cle] = valeur
    return entetes


# --- Pseudonymisation --------------------------------------------------------------------------------


def accueil() -> Path:
    for var in ("USERPROFILE", "HOME"):
        if os.environ.get(var):
            return Path(os.environ[var])
    return Path.home()


def lire_sel() -> tuple[bytes, str]:
    """Sel de 32 octets de ``~/.claude/cost-kit/sel-otlp`` : ``(sel, "sel créé" | "sel existant")``."""
    chemin = accueil() / ".claude" / "cost-kit" / "sel-otlp"
    try:
        chemin.parent.mkdir(parents=True, exist_ok=True)
        sel = os.urandom(32)
        # O_EXCL : deux exports simultanés ne peuvent pas écrire deux sels ; 0600 en POSIX (ignoré sous
        # Windows, où le profil protège le fichier par ses ACL).
        with open(chemin, "xb", opener=lambda p, f: os.open(p, f, 0o600)) as fichier:
            fichier.write(sel)
        return sel, "sel créé"
    except FileExistsError:
        pass
    except OSError as erreur:
        raise Refus(2, f"sel local impossible à créer ({type(erreur).__name__}).") from None
    for _ in range(20):  # un autre export peut être en train de l'écrire
        try:
            sel = chemin.read_bytes()
        except OSError as erreur:
            raise Refus(2, f"sel local illisible ({type(erreur).__name__}).") from None
        if len(sel) == 32:
            return sel, "sel existant"
        time.sleep(0.1)
    raise Refus(2, "sel local invalide (32 octets attendus) : supprimer ~/.claude/cost-kit/sel-otlp.")


class Masque:
    def __init__(self, sel: bytes | None):
        self.sel = sel  # None : --avec-noms

    def nom(self, valeur: str) -> str:
        if self.sel is None or valeur == "":
            return valeur
        return hmac.new(self.sel, valeur.encode("utf-8"), hashlib.sha256).hexdigest()[:12]

    def type_agent(self, valeur: str) -> str:
        nu = valeur[len(PREFIXE_KIT):] if valeur.startswith(PREFIXE_KIT) else valeur
        return valeur if nu in TYPES_CONNUS else self.nom(valeur)

    def modele(self, valeur: str) -> str:
        parties = valeur.split("+")
        return valeur if all(p in modeles_connus() for p in parties) else self.nom(valeur)


_MODELES: set[str] | None = None


def modeles_connus() -> set[str]:
    global _MODELES
    if _MODELES is None:
        connus = set(mc.PRIX_MODELES) | set(mc.PRIX_FAMILLES)
        try:
            openai = json.loads((RACINE / "plugins" / "couts-session" / "donnees" / "tarifs-openai.json")
                                .read_text(encoding="utf-8"))
            connus |= set(openai.get("modeles", {}))
        except (OSError, ValueError):
            pass
        _MODELES = connus
    return _MODELES


# --- Charge utile ------------------------------------------------------------------------------------


def lire_mesures(dossier: Path) -> tuple[list[dict], dict[tuple[str, str], str] | None]:
    chemin = dossier / "agents.csv"
    if not chemin.is_file():
        # Nom du dossier seulement : jamais de chemin complet sur stderr.
        raise Refus(1, f"mesures absentes : pas d'agents.csv dans le dossier « {dossier.name} ».")
    try:
        with chemin.open(encoding="utf-8-sig", newline="") as f:
            lecteur = csv.DictReader(f)
            manquantes = [c for c in mc.ENTETES_AGENTS if c not in (lecteur.fieldnames or [])]
            if manquantes:
                raise Refus(1, "agents.csv refusé (export --codex, --opencode ou autre format ?) : colonnes manquantes : "
                            + ", ".join(manquantes) + ".")
            # Ligne courte : DictReader met None dans les colonnes absentes ; on les tient pour vides.
            lignes = [{c: (l.get(c) or "") for c in mc.ENTETES_AGENTS} for l in lecteur]
        branches = None
        chemin_b = dossier / "branches.csv"
        if chemin_b.is_file():
            with chemin_b.open(encoding="utf-8-sig", newline="") as f:
                branches = {(l.get("session") or "", l.get("agent") or ""): l.get("branche") or ""
                            for l in csv.DictReader(f)}
    except (OSError, UnicodeDecodeError, csv.Error) as erreur:
        raise Refus(1, f"mesures illisibles ({type(erreur).__name__}).") from None
    return lignes, branches


def entier(texte: str) -> int | None:
    """Entier de 0 à 2**63 - 1 (``asInt`` int64, compteurs positifs), sinon ``None``."""
    try:
        n = int(str(texte).strip())
    except ValueError:
        try:
            valeur = float(str(texte).strip())
        except ValueError:
            return None
        if not math.isfinite(valeur) or not valeur.is_integer():
            return None
        n = int(valeur)
    return n if 0 <= n <= INT64_MAX else None


def debut_jour_ns(jour: str) -> int | None:
    try:
        d = datetime.strptime(jour.strip(), "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    return int(d.timestamp()) * 1_000_000_000


def attribut(cle: str, valeur: str) -> dict:
    return {"key": cle, "value": {"stringValue": valeur}}


def points(lignes: list[dict], branches, projet: str, masque: Masque, maintenant_ns: int) -> list[tuple[str, dict]]:
    """``(métrique, point)`` dans l'ordre des lignes : coût, 4 types de tokens, expirations."""
    sortie: list[tuple[str, dict]] = []
    t = str(maintenant_ns)
    for l in lignes:
        attrs = [
            attribut("agent_cost_kit.session", masque.nom(l["session"])),
            attribut("agent_cost_kit.agent", masque.nom(l["agent"])),
            attribut("agent_cost_kit.parent", masque.nom(l["parent"])),
            attribut("agent_cost_kit.agent_type", masque.type_agent(l["type"])),
            # Le jour ne part que s'il est une date AAAA-MM-JJ : jamais un texte libre en clair.
            attribut("agent_cost_kit.day", l["jour"].strip() if debut_jour_ns(l["jour"]) is not None else ""),
        ]
        if branches is not None:
            attrs.append(attribut("agent_cost_kit.branch", masque.nom(branches.get((l["session"], l["agent"]), ""))))
        attrs += [
            attribut("agent_cost_kit.project", masque.nom(projet)),
            attribut("gen_ai.request.model", masque.modele(l["modele"])),
        ]
        cout = l["cout_usd"].strip()
        try:
            valeur_cout = float(cout) if cout else None
        except ValueError:
            valeur_cout = None
        if valeur_cout is not None and math.isfinite(valeur_cout):  # NaN, inf : JSON invalide
            sortie.append((METRIQUE_COUT, {"attributes": attrs, "timeUnixNano": t, "asDouble": valeur_cout}))
        debut = debut_jour_ns(l["jour"])
        for type_token, colonne in TYPES_TOKENS:
            n = entier(l[colonne])
            if n is None or debut is None:
                continue
            sortie.append((METRIQUE_TOKENS, {
                "attributes": attrs + [attribut("agent_cost_kit.token.type", type_token)],
                "startTimeUnixNano": str(debut), "timeUnixNano": t, "asInt": str(n),
            }))
        n = entier(l["expirations"])
        if n is not None:
            sortie.append((METRIQUE_EXPIRATIONS, {"attributes": attrs, "timeUnixNano": t, "asInt": str(n)}))
    return sortie


def charge(lot: list[tuple[str, dict]], version: str) -> dict:
    par_metrique: dict[str, list[dict]] = {}
    for nom, point in lot:
        par_metrique.setdefault(nom, []).append(point)
    metriques = []
    if METRIQUE_COUT in par_metrique:
        metriques.append({"name": METRIQUE_COUT, "unit": "USD", "gauge": {"dataPoints": par_metrique[METRIQUE_COUT]}})
    if METRIQUE_TOKENS in par_metrique:
        metriques.append({"name": METRIQUE_TOKENS, "unit": "{token}", "sum": {
            "aggregationTemporality": 2, "isMonotonic": True, "dataPoints": par_metrique[METRIQUE_TOKENS]}})
    if METRIQUE_EXPIRATIONS in par_metrique:
        metriques.append({"name": METRIQUE_EXPIRATIONS, "unit": "{expiration}",
                          "gauge": {"dataPoints": par_metrique[METRIQUE_EXPIRATIONS]}})
    return {"resourceMetrics": [{
        "resource": {"attributes": [attribut("service.name", "agent-cost-kit"), attribut("service.version", version)]},
        "scopeMetrics": [{"scope": {"name": "agent-cost-kit.export_otlp", "version": version}, "metrics": metriques}],
    }]}


def version_kit() -> str:
    try:
        return str(json.loads((RACINE / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"])
    except (OSError, ValueError, KeyError, TypeError):
        return "inconnue"


# --- Envoi -------------------------------------------------------------------------------------------


class SansRedirection(urllib.request.HTTPRedirectHandler):
    """Aucune redirection suivie : le 3xx remonte en ``HTTPError`` (les en-têtes ne partent pas ailleurs)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def ouvreur() -> urllib.request.OpenerDirector:
    # ProxyHandler({}) : ni variables *_PROXY ni proxy système, la destination est celle qu'on a donnée.
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), SansRedirection())


def points_rejetes(corps: bytes) -> int:
    """``partialSuccess.rejectedDataPoints`` de la réponse OTLP (0 si absent ou illisible)."""
    try:
        n = json.loads(corps.decode("utf-8"))["partialSuccess"]["rejectedDataPoints"]
        return max(int(n), 0)
    except (ValueError, KeyError, TypeError, AttributeError):
        return 0


def envoyer(url: str, entetes: dict[str, str], lots: list[bytes]) -> int:
    """Envoie les lots ; rend le nombre de points rejetés par le collecteur (succès partiel)."""
    dest = origine(url)
    rejetes = 0
    opener = ouvreur()
    for rang, corps in enumerate(lots):
        requete = urllib.request.Request(url, data=corps, method="POST")
        for cle, valeur in entetes.items():
            requete.add_header(cle, valeur)
        requete.add_header("Content-Type", "application/json")
        partis = f" ({rang} lot(s) sur {len(lots)} déjà envoyé(s) ; rejouer l'export est sans danger)" if rang else ""
        try:
            with opener.open(requete, timeout=DELAI_S) as reponse:
                rejetes += points_rejetes(reponse.read(TAILLE_REPONSE_MAX))
        except urllib.error.HTTPError as erreur:
            erreur.close()
            nature = "redirection refusée" if 300 <= erreur.code < 400 else "échec HTTP"
            raise Refus(3, f"{nature} : statut {erreur.code} de {dest}{partis}.") from None
        except (urllib.error.URLError, OSError, http.client.HTTPException) as erreur:
            cause = getattr(erreur, "reason", erreur)
            raise Refus(3, f"échec de connexion à {dest} ({type(cause).__name__}){partis}.") from None
    return rejetes


# --- Entrée ------------------------------------------------------------------------------------------


def analyser(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Exporte les mesures de mesurer_couts.py vers un collecteur OTLP/HTTP (JSON).")
    p.add_argument("mesures", nargs="?", default="mesures", type=Path, help="dossier de mesures (agents.csv)")
    p.add_argument("--endpoint", help="URL du collecteur (sinon AGENT_COST_KIT_OTLP_ENDPOINT ; aucune par défaut)")
    p.add_argument("--apercu", type=Path, metavar="FICHIER", help="écrit la charge utile et n'envoie rien")
    p.add_argument("--avec-noms", action="store_true", help="envoie session, agent, branche, projet, type et modèle en clair")
    p.add_argument("--projet-nom", help="nom du projet (défaut : dossier parent des mesures)")
    return p.parse_args(argv)


def principal(options: argparse.Namespace) -> int:
    brut = options.endpoint or os.environ.get("AGENT_COST_KIT_OTLP_ENDPOINT", "")
    url = verifier_destination(brut) if brut.strip() else None
    if url is None and options.apercu is None:
        raise Refus(2, "aucune destination : --endpoint ou AGENT_COST_KIT_OTLP_ENDPOINT "
                    "(les variables OTEL_EXPORTER_OTLP_* ne sont pas lues).")
    entetes = lire_entetes(os.environ.get("AGENT_COST_KIT_OTLP_HEADERS", ""))
    lignes, branches = lire_mesures(options.mesures)
    projet = options.projet_nom or options.mesures.resolve().parent.name
    if options.avec_noms:
        masque, etat = Masque(None), "noms en clair (--avec-noms), sel non utilisé"
    else:
        sel, etat_sel = lire_sel()
        masque, etat = Masque(sel), f"noms pseudonymisés, {etat_sel}"
    tous = points(lignes, branches, projet, masque, time.time_ns())
    version = version_kit()
    if options.apercu is not None:
        try:
            options.apercu.write_text(json.dumps(charge(tous, version), ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError as erreur:
            raise Refus(2, f"aperçu impossible à écrire dans « {options.apercu.name} » ({type(erreur).__name__}).") from None
        print(f"Aperçu écrit ({len(tous)} points, rien envoyé) ; {etat}.", file=sys.stderr)
        return 0
    lots = [json.dumps(charge(tous[i:i + TAILLE_LOT], version)).encode("utf-8")
            for i in range(0, len(tous), TAILLE_LOT)]
    print(f"Destination : {origine(url)} ; {len(tous)} points en {len(lots)} lot(s) ; {etat}.", file=sys.stderr)
    rejetes = envoyer(url, entetes, lots)
    print(f"Export terminé : {len(lots)} lot(s) envoyé(s).", file=sys.stderr)
    if rejetes:
        print(f"Attention : le collecteur a rejeté {rejetes} point(s) sur {len(tous)} (succès partiel OTLP).",
              file=sys.stderr)
    return 0


def main(argv: list[str] | None = None) -> int:
    try:
        return principal(analyser(argv))
    except Refus as refus:
        print(f"export_otlp : {refus}", file=sys.stderr)
        return refus.code


if __name__ == "__main__":
    sys.exit(main())
