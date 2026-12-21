"""Partie globale du kit, une fois par PC : réglages utilisateur et consignes de coût.

Sans option, affiche ce qui changerait et n'écrit rien. Avec --appliquer, sauvegarde les fichiers
modifiés (suffixe .avant-cost-kit-AAAAMMJJ), puis :
- fusionne REGLAGES dans ~/.claude/settings.json, sans toucher aux autres clés (proxy, plugins...) ;
  les listes (permissions.allow) gagnent les éléments manquants, sans perdre ceux de l'utilisateur ;
- insère ou remplace le bloc du kit entre ses marqueurs dans ~/.claude/CLAUDE.md, sans toucher
  au reste du fichier (les consignes personnelles se mettent hors des marqueurs).
Relève `cleanupPeriodDays` à 180 jours (Claude Code supprime sinon les transcriptions au bout de 30 jours) quand
la clé est absente ou plus basse : traitement à part de REGLAGES, qui ne baisse jamais une valeur plus haute.
Signale, sans les modifier, les réglages contraires au kit : effort par modèle, TTL d'une heure.

Usage : python installer_global.py [--appliquer] [--claude-dir CHEMIN]
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import retention  # noqa: E402

REGLAGES = {
    "syncClaudeAiSkills": False,
    "effortLevel": "medium",
    # L'alias `haiku` des agents du kit restait sur Haiku 4.5 (mesure du 2026-10-15) : à revoir à chaque sortie.
    "env": {"CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH": "1", "ANTHROPIC_DEFAULT_HAIKU_MODEL": "claude-haiku-5-5"},
    # Aucun effort par modèle : Fable 5.2 se lance en medium comme les autres (banc du 2026-11-10).
    # Le mode auto refusait ces commandes sans règle explicite : PR empilées jusqu'au matin (mesure du 2026-10-16).
    "permissions": {"allow": ["Bash(gh pr merge:*)", "Bash(gh pr edit:*)", "Bash(git push origin --delete:*)"]},
}
DEBUT, FIN = "<!-- agent-cost-kit:debut -->", "<!-- agent-cost-kit:fin -->"
MODELE = Path(__file__).resolve().parent.parent / "modeles" / "CLAUDE.global.md"


def fusionner(actuels: dict, cibles: dict, prefixe: str = "") -> list[str]:
    """Applique `cibles` sur `actuels` (en place) et rend la liste des changements."""
    changements = []
    for cle, valeur in cibles.items():
        if isinstance(valeur, dict):
            changements += fusionner(actuels.setdefault(cle, {}), valeur, f"{prefixe}{cle}.")
        elif isinstance(valeur, list):
            liste = actuels.setdefault(cle, [])
            for element in valeur:
                if element not in liste:
                    changements.append(f"{prefixe}{cle} : + {element!r}")
                    liste.append(element)
        elif actuels.get(cle) != valeur:
            changements.append(f"{prefixe}{cle} : {actuels.get(cle)!r} -> {valeur!r}")
            actuels[cle] = valeur
    return changements


def relever_retention(reglages: dict) -> tuple[list[str], list[str]]:
    """Propose `cleanupPeriodDays` = 180 (en place) si la clé manque ou est plus basse ; ne baisse jamais."""
    cible = retention.CIBLE
    actuel = reglages.get("cleanupPeriodDays")
    jours = retention.jours_valides(actuel)
    valide = jours is not None
    if valide and jours >= cible:
        return [], []
    if not valide and "cleanupPeriodDays" in reglages and _nombre(actuel) >= cible:
        # Illisible pour Claude Code (« 365 », 365.5) mais l'intention est un délai plus long : jamais de baisse.
        message = (f"cleanupPeriodDays = {actuel!r} est invalide (entier >= 1 attendu) : laissé tel quel, "
                   f"à corriger à la main (entier, au moins {cible}).")
        return [], [message]
    if "cleanupPeriodDays" not in reglages:
        ligne = f"cleanupPeriodDays : absent (défaut {retention.DEFAUT} jours) -> {cible}"
        messages = []
    elif valide:
        ligne = f"cleanupPeriodDays : {actuel!r} -> {cible}"
        messages = [f"cleanupPeriodDays : relève de {jours} à {cible} jours."]
    else:
        ligne = f"cleanupPeriodDays : {actuel!r} -> {cible}"
        messages = [f"cleanupPeriodDays = {actuel!r} est invalide (entier >= 1 attendu) : remplacé par {cible} jours."]
    reglages["cleanupPeriodDays"] = cible
    return [ligne], messages


def _nombre(valeur) -> float:
    """Valeur numérique de ``valeur`` (nombre ou chaîne de chiffres), ``-inf`` si illisible."""
    if isinstance(valeur, bool):
        return float("-inf")
    try:
        nombre = float(valeur)
    except (TypeError, ValueError):
        return float("-inf")
    return nombre if nombre == nombre else float("-inf")  # NaN : illisible


def taille_lisible(octets: int) -> str:
    for unite in ("o", "Ko", "Mo", "Go"):
        if octets < 1024 or unite == "Go":
            return f"{octets} {unite}" if unite == "o" else f"{octets:.1f} {unite}".replace(".", ",")
        octets /= 1024
    return ""


def alertes(reglages: dict) -> list[str]:
    messages = []
    for modele, conf in reglages.get("modelSettings", {}).items():
        effort = conf.get("effortLevel") if isinstance(conf, dict) else None
        if modele == "claude-fable-5-1":
            messages.append(
                "modelSettings.claude-fable-5-1 : règle posée par une version antérieure du kit, sans effet sur "
                "Fable 5.2 ; à retirer."
            )
        # Seuls les modèles des agents du kit : Fable, réservé au difficile, reste au choix de l'utilisateur.
        elif effort not in (None, "low", "medium") and any(m in modele for m in ("opus", "sonnet", "haiku")):
            messages.append(
                f"modelSettings.{modele}.effortLevel = {effort!r} prime sur effortLevel pour ce modèle "
                "(les agents du kit sont mesurés en medium)."
            )
    if reglages.get("subagentPromptCacheTtl") == "1h":
        messages.append(
            "subagentPromptCacheTtl = '1h' : rentable seulement à partir d'environ une expiration "
            "par agent ; vérifier avec /agent-cost-kit:mesurer-couts avant de le garder."
        )
    return messages


def avec_bloc(texte: str) -> str:
    bloc = f"{DEBUT}\n{MODELE.read_text(encoding='utf-8').strip()}\n{FIN}"
    debuts, fins = texte.count(DEBUT), texte.count(FIN)
    if debuts == fins == 0:
        return (texte.rstrip() + "\n\n" if texte.strip() else "") + bloc + "\n"
    if debuts != 1 or fins != 1 or texte.index(DEBUT) > texte.index(FIN):
        raise ValueError("marqueurs du kit incohérents (absents, dupliqués ou dans le désordre) : corriger à la main")
    avant, reste = texte.split(DEBUT, 1)
    return avant + bloc + reste.split(FIN, 1)[1]


def main() -> int:
    for flux in (sys.stdout, sys.stderr):
        flux.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    analyseur = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    analyseur.add_argument("--appliquer", action="store_true", help="écrire les changements (sinon simple aperçu)")
    analyseur.add_argument("--claude-dir", default="~/.claude", help="dossier de configuration de Claude Code")
    options = analyseur.parse_args()
    racine = Path(options.claude_dir).expanduser()

    chemin_reglages = racine / "settings.json"
    try:
        reglages = (
            json.loads(chemin_reglages.read_text(encoding="utf-8-sig") or "{}") if chemin_reglages.exists() else {}
        )
    except json.JSONDecodeError as erreur:
        print(f"Erreur : {chemin_reglages} n'est pas un JSON valide ({erreur}). Rien n'est écrit.")
        return 1
    chemin_consignes = racine / "CLAUDE.md"
    consignes = chemin_consignes.read_text(encoding="utf-8-sig") if chemin_consignes.exists() else ""
    if (
        not isinstance(reglages, dict)
        or not all(isinstance(reglages.get(c, {}), dict) for c in ("env", "modelSettings", "permissions"))
        or not isinstance(reglages.get("permissions", {}).get("allow", []), list)
    ):
        print(
            f"Erreur : {chemin_reglages} : le fichier, `env`, `modelSettings` et `permissions` doivent être des objets "
            "JSON, et `permissions.allow` une liste. Rien n'est écrit."
        )
        return 1
    try:
        nouvelles_consignes = avec_bloc(consignes)
    except ValueError as erreur:
        print(f"Erreur : {chemin_consignes} : {erreur}. Rien n'est écrit.")
        return 1
    changements = fusionner(reglages, REGLAGES)
    retention_changements, retention_alertes = relever_retention(reglages)
    changements += retention_changements

    print(f"{chemin_reglages} :")
    for ligne in changements or ["déjà conforme"]:
        print(f"  {ligne}")
    print(
        f"{chemin_consignes} : "
        + ("bloc du kit à jour" if nouvelles_consignes == consignes else "bloc du kit à écrire")
    )
    if retention_changements:
        taille = taille_lisible(retention.taille_dossier(racine / "projects"))
        print(
            f"  cleanupPeriodDays = {retention.CIBLE} : les transcriptions (code, sorties d'outils) restent "
            f"{retention.CIBLE} jours sur le disque au lieu de {retention.DEFAUT} par défaut ; "
            f"{racine / 'projects'} pèse aujourd'hui {taille}. Le kit ne baisse jamais ce réglage."
        )
    for message in retention_alertes + alertes(reglages):
        print(f"Attention : {message}")
    if not options.appliquer:
        print("Aperçu seulement : rien n'est écrit. Relancer avec --appliquer.")
        return 0

    suffixe = f".avant-cost-kit-{date.today():%Y%m%d}"
    ecritures = [
        (chemin_reglages, json.dumps(reglages, indent=2, ensure_ascii=False) + "\n", bool(changements)),
        (chemin_consignes, nouvelles_consignes, nouvelles_consignes != consignes),
    ]
    for chemin, contenu, modifie in ecritures:
        if not modifie:
            continue
        if chemin.exists():
            shutil.copy2(chemin, chemin.with_name(chemin.name + suffixe))
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_text(contenu, encoding="utf-8")
        print(f"Écrit : {chemin}")
    print("Redémarrer Claude Code pour charger les réglages.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
