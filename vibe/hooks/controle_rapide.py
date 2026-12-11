"""Hook post_agent du plugin natif : contrôle rapide du projet courant (filet de sécurité).

Vibe appelle ce résolveur après le tour d'un agent (voir `ai.mistral.vibe/hooks.toml`) ; il
lit le JSON de l'événement sur stdin (champ `cwd` = dossier de travail de la session,
`agent_name` = config_name du sous-agent) et :

- ne fait rien pour `second-avis` et `lookup` (lecture seule ; le match du hook les écarte
  déjà, cette liste est la défense en profondeur) ;
- si `<cwd>/.claude/cost-kit/controle_rapide.py` existe : l'exécute en premier plan
  (`uv run --no-project python <chemin>`, repli sur l'interpréteur courant si `uv` est
  absent), cwd = `<cwd>`, délai de 60 s, et renvoie sa sortie ;
- sinon : une seule ligne qui renvoie à la skill cost-kit-install-vibe (installation du
  contrôle rapide dans `.claude/cost-kit/`), rien d'autre.

Un hook post_agent ne doit ni bloquer ni provoquer de reprise : code de sortie 0 toujours,
même si le contrôle échoue. Stdout suit le contrat de réponse des hooks de Vibe 3.2.3 : vide,
ou un objet JSON ; un texte libre y est traité en échec du hook (la note affichée devient
« stdout did not match the hook response schema », la sortie du contrôle est perdue). Le
résolveur écrit donc un seul objet `{"system_message": ...}` (note d'interface, jamais de
`decision`, donc jamais de reprise du tour). Le chemin du contrôle est résolu depuis le dossier de travail
de la session, jamais depuis le dossier du plugin.

Entrée et sortie en UTF-8 (`reconfigure` de stdin et stdout, comme `scripts/controle_rapide.py`) :
sous Windows la console est en cp1252 par défaut, et un caractère hors cp1252 dans l'événement
ou dans la sortie du contrôle ne doit ni lever d'exception ni changer le code de sortie.

Bibliothèque standard seulement, Python 3.11+. Structure testable sans sous-processus :
décision (`decider`) et exécution (`main(..., executeur=...)`) séparées.

Usage : exécutable seul, `... python hooks/controle_rapide.py < evenement.json`
(test : `main(texte_stdin, environ=None, executeur=None) -> int`).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

DELAI_CONTROLE = 60  # secondes, délai du contrôle rapide du projet
CONTROLE = Path(".claude") / "cost-kit" / "controle_rapide.py"  # même emplacement que côté Claude Code
AGENTS_LECTURE_SEULE = {"second-avis", "lookup"}
PREFIXE_PLUGIN = "agent-cost-kit:"

MESSAGE_INSTALL = (
    "agent-cost-kit : pas de contrôle rapide dans ce projet (absence de "
    ".claude/cost-kit/controle_rapide.py) — voir la skill cost-kit-install-vibe pour l'installer."
)


def agent_lecture_seule(agent_name: object) -> bool:
    """Vrai si l'agent est en lecture seule (second-avis, lookup), préfixe plugin toléré."""
    if not isinstance(agent_name, str):
        return False
    return agent_name.removeprefix(PREFIXE_PLUGIN) in AGENTS_LECTURE_SEULE


def decider(donnees: dict) -> str:
    """Décision du hook : 'ignorer', 'controler' ou 'signaler'."""
    if agent_lecture_seule(donnees.get("agent_name")):
        return "ignorer"
    cwd = donnees.get("cwd")
    if isinstance(cwd, str) and cwd and (Path(cwd) / CONTROLE).is_file():
        return "controler"
    return "signaler"


def commande_controle(chemin: Path, environ: dict) -> list[str]:
    """`uv run --no-project python <chemin>`, repli sur l'interpréteur courant si `uv` est absent."""
    chemin_path = environ.get("PATH") or ""
    if chemin_path and shutil.which("uv", path=chemin_path):
        return ["uv", "run", "--no-project", "python", str(chemin)]
    return [sys.executable, str(chemin)]


def _executer(commande: list[str], cwd: str, delai: int) -> tuple[int, str]:
    """Exécution réelle en premier plan ; renvoie (code, sortie). Ne lève jamais."""
    try:
        resultat = subprocess.run(  # noqa: PLW1510
            commande,
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=delai,
        )
    except subprocess.TimeoutExpired:
        return 124, f"agent-cost-kit : contrôle rapide arrêté après {delai} s (délai dépassé).\n"
    except OSError as erreur:
        return 1, f"agent-cost-kit : lancement du contrôle rapide impossible : {erreur}\n"
    return resultat.returncode, (resultat.stdout or "") + (resultat.stderr or "")


MAX_NOTE = 20_000  # caractères ; Vibe coupe stdout à 1 Mo, un JSON coupé serait rejeté


def repondre(texte: str) -> str:
    """Réponse du hook au format de Vibe : un objet JSON d'une ligne, note d'interface seule.
    Une sortie trop longue garde son début et sa fin (erreurs de lint en tête, résumé des
    tests en fin) pour rester lisible et sous la limite de stdout de Vibe."""
    texte = texte.rstrip()
    if len(texte) > MAX_NOTE:
        moitie = MAX_NOTE // 2
        coupe = len(texte) - 2 * moitie
        texte = f"{texte[:moitie]}\n[… {coupe} caractères coupés …]\n{texte[-moitie:]}"
    return json.dumps({"system_message": texte}, ensure_ascii=False) + "\n"


def _utf8(flux, errors: str | None = None) -> None:
    """Reconfigure un flux en UTF-8 (console Windows en cp1252 par défaut)."""
    try:
        if errors is None:
            flux.reconfigure(encoding="utf-8")
        else:
            flux.reconfigure(encoding="utf-8", errors=errors)
    except (AttributeError, ValueError):  # flux sans reconfigure (capture de test, flux détaché)
        pass


def main(texte_stdin: str, environ: dict | None = None, executeur=None) -> int:
    """Lit l'événement JSON sur stdin, applique la décision. Code de sortie toujours 0."""
    _utf8(sys.stdout)  # la sortie du contrôle peut contenir hors cp1252 : jamais d'exception
    environ = os.environ if environ is None else environ
    try:
        donnees = json.loads(texte_stdin) if texte_stdin.strip() else {}
    except json.JSONDecodeError:
        donnees = {}
    if not isinstance(donnees, dict):
        donnees = {}
    decision = decider(donnees)
    if decision == "ignorer":
        return 0
    cwd = donnees.get("cwd")
    cwd = cwd if isinstance(cwd, str) else ""
    if decision == "controler":
        chemin = Path(cwd) / CONTROLE
        if executeur is None:
            executeur = _executer
        code, sortie = executeur(commande_controle(chemin, environ), cwd, DELAI_CONTROLE)
        if code != 0:  # la note s'affiche avec une coche : l'échec doit se lire dans le texte
            sortie = f"agent-cost-kit : contrôle rapide en échec (code {code}).\n" + (sortie or "")
        if sortie and sortie.strip():  # sortie blanche = stdout vide (pas de note vide)
            sys.stdout.write(repondre(sortie))
        return 0  # un hook post_agent ne doit ni bloquer ni provoquer de reprise
    sys.stdout.write(repondre(MESSAGE_INSTALL))
    return 0


if __name__ == "__main__":
    # L'événement arrive en UTF-8, même sous une console cp1252 ; un flux corrompu est lu
    # avec remplacement (événement illisible = JSON invalide = décision « signaler », rc 0).
    _utf8(sys.stdin, errors="replace")
    raise SystemExit(main(sys.stdin.read()))
