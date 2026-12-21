"""Rétention des transcriptions de Claude Code (bibliothèque standard seulement, Python 3.10).

Par défaut, Claude Code supprime les transcriptions de plus de 30 jours (``cleanupPeriodDays``).
Les bilans qui relisent un historique plus long (``--comparer``, ``--avant-apres``, bilan mensuel)
en perdent le début sans rien dire.

API :

``periode(claude_dir) -> (jours, source)``
    Lit ``cleanupPeriodDays`` dans ``<claude_dir>/settings.json``. Entier >= 1 (booléen exclu ; ``365.0``
    compte comme ``365``, JSON ne distingue pas les deux pour Claude Code) : ``(n, "reglage")``. Clé ou fichier absent : ``(30, "defaut")``. Toute autre valeur, ou un fichier
    illisible : ``(30, "invalide")``.
``horizon(jours, maintenant) -> date``
    Date la plus ancienne encore conservée (``maintenant`` : ``date`` ou ``datetime``).
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path

DEFAUT = 30
CIBLE = 180  # relève proposée par l'installeur
MARGE_JOURS = 5  # avertir quand la plus vieille transcription approche de la limite


def periode(claude_dir: Path) -> tuple[int, str]:
    chemin = Path(claude_dir) / "settings.json"
    if not chemin.is_file():
        return DEFAUT, "defaut"
    try:
        reglages = json.loads(chemin.read_text(encoding="utf-8-sig") or "{}")
    except (OSError, ValueError):
        return DEFAUT, "invalide"
    if not isinstance(reglages, dict):
        return DEFAUT, "invalide"
    if "cleanupPeriodDays" not in reglages:
        return DEFAUT, "defaut"
    jours = jours_valides(reglages["cleanupPeriodDays"])
    return (jours, "reglage") if jours is not None else (DEFAUT, "invalide")


def jours_valides(valeur) -> int | None:
    """Nombre de jours si ``valeur`` est un entier >= 1 (``365.0`` admis, booléen exclu), sinon ``None``."""
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)):
        return None
    if isinstance(valeur, float) and not valeur.is_integer():
        return None
    return int(valeur) if valeur >= 1 else None


def horizon(jours: int, maintenant: date | datetime) -> date:
    jour = maintenant.date() if isinstance(maintenant, datetime) else maintenant
    return jour - timedelta(days=jours)


def avertissement_ancienne(jours: int, jour_perte: date) -> str:
    return (
        f"Claude Code supprime les transcriptions de plus de {jours} jours (cleanupPeriodDays) : "
        f"les mesures d'avant le {jour_perte:%d/%m} disparaîtront. "
        "`/cost-kit-install` propose de relever ce délai."
    )


def avertissement_periode(jours: int, debut: date, limite: date) -> str:
    return (
        f"Période incomplète : elle commence le {debut:%d/%m/%Y}, avant le {limite:%d/%m/%Y}, "
        f"limite de conservation des transcriptions ({jours} jours, cleanupPeriodDays) ; "
        "les jours plus anciens ont pu être supprimés. `/cost-kit-install` propose de relever ce délai."
    )


def taille_dossier(dossier: Path) -> int:
    """Somme des tailles des fichiers sous ``dossier`` (0 s'il n'existe pas)."""
    total = 0
    for fichier in Path(dossier).rglob("*"):
        try:
            if fichier.is_file():
                total += fichier.stat().st_size
        except OSError:
            continue
    return total


def plus_vieille(dossier: Path) -> float | None:
    """Date de modification (epoch) de la plus vieille transcription ``*.jsonl`` sous ``dossier``."""
    dates = []
    for fichier in Path(dossier).rglob("*.jsonl"):
        try:
            dates.append(fichier.stat().st_mtime)
        except OSError:
            continue
    return min(dates) if dates else None
