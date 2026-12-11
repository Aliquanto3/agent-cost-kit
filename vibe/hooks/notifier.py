"""Hook notification du plugin natif : journal des arrêts réservés et alerte visuelle.

Vibe appelle ce script pour les notifications filtrées par `ai.mistral.vibe/hooks.toml`
(hook `type = "notification"`, match `re:approval_requested|question_asked|turn_failed`) ;
il lit le JSON de l'événement sur stdin (`hook_event_name`, `notification_type`, `message`,
`agent_name`, `cwd`, `session_id`) et :

- ignore tout événement qui n'est pas une notification pertinente (défense en profondeur
  derrière le match du hook : `turn_completed` et les noms inconnus ne produisent rien —
  le tour terminé sans encombre est déjà couvert par le journal du run, pas de bruit) ;
- écrit UNE ligne JSONL horodatée (UTC ISO 8601 : champs `ts`, `notification_type`,
  `agent_name`, `message`, `cwd`, `session_id`) dans `PLUGIN_DATA/notifications.jsonl`,
  `PLUGIN_DATA` étant fournie par Vibe dans l'environnement du hook. Si elle manque, repli
  documenté sur `<dossier temporaire>/agent-cost-kit/notifications/` (via
  `tempfile.gettempdir()`) : jamais d'écriture dans le dossier du plugin ni dans le dépôt ;
- sous Windows seulement (`OS=Windows_NT`), tente une notification visuelle par
  `powershell` (best effort : délai court, toute exception avalée, jamais d'échec du hook) ;
  sur les autres OS, rien.

Un hook notification ne doit ni bloquer ni faire échouer la session : code de sortie 0
toujours, même sur un JSON corrompu ou vide, et sortie stdout vide (Vibe l'ignore).

Entrée en UTF-8 (`reconfigure` de stdin avec remplacement, comme
`hooks/controle_rapide.py`) : sous Windows la console est en cp1252 par défaut.

Bibliothèque standard seulement, Python 3.11+ (`timezone.utc`, pas `datetime.UTC`, comme le
reste du kit). Structure testable sans sous-processus :
filtrage (`est_pertinent`), rendu de la ligne (`rendre_ligne`), envoi visuel
(`envoyer_visuel`) et écriture (`main(..., notificateur=...)`) séparés.

Usage : exécutable seul, `... python hooks/notifier.py < evenement.json`
(test : `main(texte_stdin, environ=None, notificateur=None) -> int`).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

NOM_FICHIER = "notifications.jsonl"
TYPES_PERTINENTS = {"approval_requested", "question_asked", "turn_failed"}
DELAI_VISUEL = 5  # secondes, délai court de la notification visuelle best effort
TITRE_VISUEL = "agent-cost-kit (Vibe)"


def _texte(valeur: object) -> str:
    """Coercition en texte d'un champ de l'événement (absent → chaîne vide)."""

    if valeur is None:

        return ""

    return valeur if isinstance(valeur, str) else str(valeur)


def est_pertinent(donnees: object) -> bool:
    """Vrai si l'événement est une notification pertinente (arrêt réservé)."""

    if not isinstance(donnees, dict):

        return False

    if donnees.get("hook_event_name") != "notification":

        return False

    return donnees.get("notification_type") in TYPES_PERTINENTS


def rendre_ligne(donnees: dict, ts: str | None = None) -> str:
    """Une ligne JSONL horodatée (UTC ISO 8601) pour l'événement, champs attendus."""

    if ts is None:

        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")  # noqa: UP017

    ligne = {
        "ts": ts,
        "notification_type": _texte(donnees.get("notification_type")),
        "agent_name": _texte(donnees.get("agent_name")),
        "message": _texte(donnees.get("message")),
        "cwd": _texte(donnees.get("cwd")),
        "session_id": _texte(donnees.get("session_id")),
    }
    return json.dumps(ligne, ensure_ascii=False) + "\n"


def dossier_donnees(environ: dict) -> Path:
    """Dossier des données du plugin : `PLUGIN_DATA` fournie par Vibe, sinon repli
    documenté sur le dossier temporaire (`<tempdir>/agent-cost-kit/notifications/`) —
    jamais le dossier du plugin ni le dépôt."""

    plugin_data = environ.get("PLUGIN_DATA")

    if plugin_data:

        return Path(plugin_data)

    return Path(tempfile.gettempdir()) / "agent-cost-kit" / "notifications"


def est_windows(environ: dict) -> bool:
    """Vrai sous Windows (`OS=Windows_NT`), seul OS avec notification visuelle."""

    return environ.get("OS") == "Windows_NT"


def envoyer_visuel(titre: str, message: str, delai: int = DELAI_VISUEL) -> None:
    """Notification visuelle Windows par `powershell` (boîte de message). Best effort :
    délai court et toute exception avalée — jamais d'échec du hook."""

    try:

        script = (
            "Add-Type -AssemblyName System.Windows.Forms; "
            "[System.Windows.Forms.MessageBox]::Show('"
            + message.replace("'", "''")
            + "', '"
            + titre.replace("'", "''")
            + "')"
        )
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            timeout=delai,
            capture_output=True,
            check=False,
        )
    except Exception:  # noqa: BLE001,S110  # best effort : toute exception avalée

        pass


def _utf8(flux, errors: str | None = None) -> None:
    """Reconfigure un flux en UTF-8 (console Windows en cp1252 par défaut)."""

    try:

        if errors is None:

            flux.reconfigure(encoding="utf-8")

        else:

            flux.reconfigure(encoding="utf-8", errors=errors)

    except (AttributeError, ValueError):  # flux sans reconfigure (capture de test, flux détaché)

        pass


def main(texte_stdin: str, environ: dict | None = None, notificateur=None) -> int:
    """Lit l'événement JSON sur stdin, journalise la notification pertinente.
    Code de sortie toujours 0, sortie stdout vide."""

    environ = os.environ if environ is None else environ
    try:

        donnees = json.loads(texte_stdin) if texte_stdin.strip() else {}
    except json.JSONDecodeError:

        donnees = {}
    if not est_pertinent(donnees):

        return 0
    try:

        chemin = dossier_donnees(environ) / NOM_FICHIER
        chemin.parent.mkdir(parents=True, exist_ok=True)
        with chemin.open("a", encoding="utf-8") as f:

            f.write(rendre_ligne(donnees))
    except OSError:

        return 0  # un hook notification ne fait jamais échouer la session
    if est_windows(environ):

        if notificateur is None:

            notificateur = envoyer_visuel
        try:

            notificateur(TITRE_VISUEL, _texte(donnees.get("message")) or _texte(donnees.get("notification_type")))
        except Exception:  # noqa: BLE001,S110  # best effort : jamais d'échec du hook

            pass
    return 0


if __name__ == "__main__":

    # L'événement arrive en UTF-8, même sous une console cp1252 ; un flux corrompu est lu
    # avec remplacement (événement illisible = JSON invalide = ignoré, rc 0).
    _utf8(sys.stdin, errors="replace")
    raise SystemExit(main(sys.stdin.read()))
