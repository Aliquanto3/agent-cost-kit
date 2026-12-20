"""Partie Vibe du kit, une fois par PC : alias de rôle, consignes globales, plugin natif.

Python 3.11+ (tomllib en lecture ; la bibliothèque standard n'écrit pas de TOML :
config.toml est édité par blocs entre marqueurs, le reste du fichier est préservé
tel quel). Sans option : aperçu, rien n'est écrit. Avec --appliquer : sauvegarde
.avant-cost-kit-AAAAMMJJ de chaque fichier modifié, puis écriture.

- cinq alias [[models]] (cost-kit-dev, cost-kit-review, cost-kit-avis,
  cost-kit-lookup, cost-kit-dev-fort) entre marqueurs dans ~/.vibe/config.toml ;
  quand Vibe a réécrit le fichier et perdu les marqueurs, les entrées [[models]]
  de la grille sont reconnues comme celles du kit et replacées entre marqueurs ;
  refus d'écrire un alias dont le modèle est absent du catalogue connu du kit
  (MODELES_CONNUS) plutôt qu'un repli silencieux ;
- default_approval_policy = "accept-edits" et utility_models (titre,
  smart_approve, prompt_suggestion -> cost-kit-lookup) posés seulement s'ils
  sont absents ; une valeur déjà posée et différente est signalée, jamais écrasée ;
- consignes de coût dans ~/.vibe/AGENTS.md entre marqueurs : remplacent le
  portage manuel « Coût de développement (porté d'agent-cost-kit) », le contenu
  personnel hors marqueurs est conservé ;
- copie de vibe/ vers ~/.vibe/plugins/agent-cost-kit/ + chemins.toml (clé depot,
  la variable AGENT_COST_KIT_HOME posée l'emporte) ; une installation au format
  Claude Code du kit est signalée avec sa proposition de retrait, jamais
  supprimée par le script ;
- miroite les cinq TOML d'agents de vibe-agents/ dans ~/.vibe/agents/ (sauvegardés,
  idempotents) : seul mode de livraison, Vibe 3.2.3 refuse les agents du plugin
  natif au chargement (format extra="forbid", sans délais de shell ni
  disabled_skills — constat du 2026-12-12) ; le plugin ne contient plus d'agents ;
- signale sans les modifier les réglages contraires (modèle par défaut hors
  grille, bypass_tool_permissions, default_approval_policy ou utility_models
  déjà posés à une autre valeur).

Usage : uv run --no-project python scripts/installer_vibe.py [--appliquer] [--vibe-dir CHEMIN]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tomllib
from datetime import date
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent

# Modèles du catalogue connus du kit (relevés le 2026-12-10, spec 0.28.0 ; ids Mistral 5
# confirmés au catalogue Vibe le 2026-12-17, spec 0.32.0).
MODELES_CONNUS = {
    "mistral-large-4-0",
    "mistral-5-0-flash",
    "mistral-5-0-nano",
    "zai-glm-5-3",
    "zai-glm-5-3-flash",
    "deepseek-v4-1-flash-1017",
}

# Grille : un alias par couple modèle×effort, `thinking` se règle sur l'entrée [[models]],
# pas sur l'agent. Pas de medium sur les flash ni sur nano. `cost-kit-dev` (flash/high) et
# `cost-kit-avis` (nano/high) confirmés en chaîne par la phase 2 du banc 0.33.0 (2026-12-20,
# docs/spec-0.33.0.md) ; les trois autres alias gardent la grille provisoire de la 0.28.0.
GRILLE = [
    ("cost-kit-dev", "mistral-5-0-flash", "high"),
    ("cost-kit-review", "mistral-large-4-0", "high"),
    ("cost-kit-avis", "mistral-5-0-nano", "high"),
    ("cost-kit-lookup", "zai-glm-5-3-flash", "low"),
    ("cost-kit-dev-fort", "mistral-large-4-0", "high"),
]

# Modèle principal (orchestrateur) recommandé : deepseek/high, titulaire gardé par le banc 0.33.0 (R5)
# et joué dans toutes les chaînes de la phase 2. Pas d'alias posé : active_model reste au choix de
# l'utilisateur, l'installeur ne fait que le signaler s'il sort de la grille et de ce modèle.
ORCHESTRATEUR = "deepseek-v4-1-flash-1017"

DEBUT_MODELES, FIN_MODELES ="# agent-cost-kit:debut", "# agent-cost-kit:fin"
DEBUT_CONSIGNES, FIN_CONSIGNES = "<!-- agent-cost-kit:debut -->", "<!-- agent-cost-kit:fin -->"
TITRE_PORTAGE = "## Coût de développement (porté d'agent-cost-kit)"  # portage manuel remplacé par le bloc marqué
FIN_PORTAGE = re.compile(r"#{1,2}[ \t]")  # titre Markdown de niveau 1 ou 2
# En-tête de table TOML ([t], [[t]], [a."b"]), commentaire final permis ; un tableau ([1, 2],) n'en est pas un.
ENTETE_TABLE = re.compile(r"\s*\[\[?\s*[A-Za-z0-9_\-.\"' ]+?\s*\]\]?\s*(#.*)?$")
MODELE_CONSIGNES = RACINE / "modeles" / "VIBE.global.md"
NOM_PLUGIN = "agent-cost-kit"
AGENTS = ["dev-story", "dev-story-fort", "second-avis", "reviewer", "lookup"]
SOURCE_AGENTS = RACINE / "vibe-agents"
# Vibe 3.2.3 refuse les agents du plugin natif au chargement du plugin (constat du 2026-12-12,
# sources installées du CLI : vibe/core/plugins/_native.py, _PluginAgentDocument ligne 371 et
# _PluginAgentToolConfig ligne 356, toutes deux extra="forbid" — pas de default_timeout /
# max_timeout_seconds (délai de 600 s du shell), pas de disabled_skills, description plafonnée à
# 300 caractères) : seuls les agents de ~/.vibe/agents/ se chargent. Le miroir des cinq TOML de
# vibe-agents/ (sauvegardés, idempotents) est donc le seul mode de livraison des agents du kit.
# Retour en arrière quand le format des agents de plugin admettra les délais de shell et
# disabled_skills.
UTILITAIRES = {"title": "cost-kit-lookup", "smart_approve": "cost-kit-lookup", "prompt_suggestion": "cost-kit-lookup"}
POLITIQUE = "accept-edits"


def lire_texte(chemin: Path) -> str:
    """Lit un fichier texte sans traduire les fins de ligne (newline="" : CRLF conservé)."""
    with open(chemin, encoding="utf-8-sig", newline="") as flux:
        return flux.read()


def ecrire_texte(chemin: Path, contenu: str) -> None:
    """Écrit un fichier texte sans traduire les fins de ligne (newline="" : LF conservé)."""
    with open(chemin, "w", encoding="utf-8", newline="") as flux:
        flux.write(contenu)


def fin_de_ligne(texte: str) -> str:
    """Fin de ligne du fichier cible : CRLF s'il en contient, sinon LF ; les lignes insérées l'utilisent."""
    return "\r\n" if "\r\n" in texte else "\n"


def bloc_modeles(eol: str = "\n") -> str:
    lignes = [
        DEBUT_MODELES,
        "# Alias de rôle du kit, écrits par scripts/installer_vibe.py : une mise à jour du kit remplace ce bloc.",
    ]
    for alias, modele, effort in GRILLE:
        lignes += ["[[models]]", f'name = "{modele}"', 'provider = "mistral"', f'alias = "{alias}"', f'thinking = "{effort}"', ""]
    return eol.join(lignes).rstrip() + eol + FIN_MODELES


def bloc_consignes(eol: str = "\n") -> str:
    contenu = lire_texte(MODELE_CONSIGNES).strip()
    return eol.join([DEBUT_CONSIGNES, *contenu.splitlines(), FIN_CONSIGNES])


def span_portage(texte: str) -> tuple[int, int] | None:
    """Portion du portage manuel : de son titre au prochain titre de niveau 1 ou 2, ou au prochain
    marqueur du kit (exclusifs) : un « # Mes notes » qui suit n'est jamais emporté."""
    lignes = texte.splitlines(keepends=True)
    debut = next((i for i, l in enumerate(lignes) if l.startswith(TITRE_PORTAGE)), None)
    if debut is None:
        return None
    fin = next(
        (i for i in range(debut + 1, len(lignes)) if FIN_PORTAGE.match(lignes[i]) or lignes[i].startswith("<!-- agent-cost-kit:")),
        len(lignes),
    )
    return sum(map(len, lignes[:debut])), sum(map(len, lignes[:fin]))


def avec_bloc_consignes(texte: str, bloc: str, eol: str = "\n") -> str:
    """Insère le bloc entre ses marqueurs, remplace le portage manuel, sinon l'ajoute à la fin."""
    debuts, fins = texte.count(DEBUT_CONSIGNES), texte.count(FIN_CONSIGNES)
    if debuts or fins:
        if debuts != 1 or fins != 1 or texte.index(DEBUT_CONSIGNES) > texte.index(FIN_CONSIGNES):
            raise ValueError("marqueurs du kit incohérents (absents, dupliqués ou dans le désordre) : corriger à la main")
        avant, reste = texte.split(DEBUT_CONSIGNES, 1)
        texte = avant + bloc + reste.split(FIN_CONSIGNES, 1)[1]
        span = span_portage(texte)  # marqueurs déjà posés : un portage manuel restant est en trop
        return texte if span is None else texte[: span[0]] + texte[span[1] :]
    span = span_portage(texte)
    if span is not None:
        debut, fin = span
        return texte[:debut] + bloc + (eol + eol if fin < len(texte) else eol) + texte[fin:]
    return (texte.rstrip() + eol + eol if texte.strip() else "") + bloc + eol


def avec_bloc_modeles(texte: str, bloc: str, eol: str = "\n") -> str:
    """Place le bloc [[models]] entre ses marqueurs (l'ajouter en fin de fichier reste légal : un
    header rouvre toujours la portée)."""
    debuts, fins = texte.count(DEBUT_MODELES), texte.count(FIN_MODELES)
    if debuts == fins == 0:
        return (texte.rstrip() + eol + eol if texte.strip() else "") + bloc + eol
    if debuts != 1 or fins != 1 or texte.index(DEBUT_MODELES) > texte.index(FIN_MODELES):
        raise ValueError("marqueurs du kit incohérents (absents, dupliqués ou dans le désordre) : corriger à la main")
    avant, reste = texte.split(DEBUT_MODELES, 1)
    return avant + bloc + reste.split(FIN_MODELES, 1)[1]


def sans_bloc_modeles(texte: str) -> str:
    if texte.count(DEBUT_MODELES) != 1 or texte.count(FIN_MODELES) != 1:
        return texte
    avant, reste = texte.split(DEBUT_MODELES, 1)
    return avant + reste.split(FIN_MODELES, 1)[1]


ENTETE_MODELES = re.compile(r"\s*\[\[\s*models\s*\]\]\s*(#.*)?")
ALIAS_DANS_SEGMENT = re.compile(r"^\s*alias\s*=\s*[\"']([^\"']+)[\"']", re.MULTILINE)


def segments_modeles(texte: str) -> list[tuple[int, int, str | None]]:
    """Chaque entrée [[models]] va de sa ligne d'en-tête jusqu'à l'en-tête de table suivant
    ([ ou [[) ou la fin du fichier : liste de (début, fin, alias) en positions d'octets."""
    lignes = texte.splitlines(keepends=True)
    offsets = [0]
    for ligne in lignes:
        offsets.append(offsets[-1] + len(ligne))
    entetes = [i for i, ligne in enumerate(lignes) if ENTETE_TABLE.match(ligne)]
    debut_modeles = [i for i, ligne in enumerate(lignes) if ENTETE_MODELES.fullmatch(ligne.rstrip("\r\n"))]
    segments = []
    for i in debut_modeles:
        suivants = [k for k in entetes if k > i]
        fin = min(suivants) if suivants else len(lignes)
        # Les lignes vides et les commentaires situés entre la dernière clé de l'entrée et l'en-tête
        # suivant (ou la fin du fichier) appartiennent à la suite du fichier : le segment retiré
        # s'arrête avant elles, elles restent dans le texte.
        while fin > i + 1 and (not lignes[fin - 1].strip() or lignes[fin - 1].lstrip().startswith("#")):
            fin -= 1
        trouve = ALIAS_DANS_SEGMENT.search("".join(lignes[i:fin]))
        segments.append((offsets[i], offsets[fin], trouve.group(1) if trouve else None))
    return segments


def sans_entrees_modeles_kit(texte: str) -> tuple[str, list[str]]:
    """Repères absents (config réécrite par Vibe, constat du 2026-12-11) : les entrées [[models]]
    portant un alias de la GRILLE sont reconnues comme celles du kit ; leurs segments sont retirés
    du texte (le reste est préservé à l'octet près) et rendus avec les alias retirés. Lève ValueError
    si une entrée du kit ne se délimite pas proprement (table en ligne, texte découpé illisible)."""
    alias_grille = {alias for alias, _, _ in GRILLE}
    a_retirer = [s for s in segments_modeles(texte) if s[2] in alias_grille]
    definis = {e.get("alias") for e in tomllib.loads(texte).get("models", [])} & alias_grille
    trouves = {s[2] for s in a_retirer}
    if definis - trouves:
        raise ValueError(
            f"entrée du kit qu'on ne sait pas délimiter ({', '.join(sorted(definis - trouves))}) : "
            "table en ligne ou segment illisible, à corriger à la main"
        )
    morceaux, curseur = [], 0
    for debut, fin, _ in a_retirer:
        morceaux.append(texte[curseur:debut])
        curseur = fin
    morceaux.append(texte[curseur:])
    nettoye = "".join(morceaux)
    try:
        relu = tomllib.loads(nettoye)
    except tomllib.TOMLDecodeError as erreur:
        raise ValueError(f"le texte découpé ne se relit pas en TOML ({erreur}), à corriger à la main") from erreur
    if {e.get("alias") for e in relu.get("models", [])} & alias_grille:
        raise ValueError("un alias du kit subsiste après la découpe, à corriger à la main")
    return nettoye, [s[2] for s in a_retirer]


def premier_header(texte: str) -> int | None:
    """Position d'insertion d'une clé de premier niveau : avant le premier header de table."""
    lignes = texte.splitlines(keepends=True)
    for i, ligne in enumerate(lignes):
        if ENTETE_TABLE.match(ligne):
            return sum(map(len, lignes[:i]))
    return None


def est_entete(ligne: str, table: str) -> bool:
    """« [table] », espaces et commentaire final permis."""
    return re.fullmatch(rf"\s*\[\s*{re.escape(table)}\s*\]\s*(#.*)?", ligne.rstrip("\r\n")) is not None


def a_header_table(texte: str, table: str) -> bool:
    return any(est_entete(ligne, table) for ligne in texte.splitlines())


def placer_cle_niveau_un(texte: str, cle: str, valeur: str, eol: str = "\n") -> str:
    bout = f'{cle} = "{valeur}"{eol}'
    position = premier_header(texte)
    if position is None:
        return texte + bout if (not texte or texte.endswith("\n")) else texte + eol + bout
    return texte[:position] + bout + texte[position:]


def placer_cle_table(texte: str, table: str, cle: str, valeur: str, eol: str = "\n") -> str:
    """Ajoute une clé à une table [existante] ; crée la table en fin de fichier sinon."""
    lignes = texte.splitlines(keepends=True)
    for i, ligne in enumerate(lignes):
        if est_entete(ligne, table):
            position = sum(map(len, lignes[: i + 1]))
            return texte[:position] + f'{cle} = "{valeur}"{eol}' + texte[position:]
    bloc = f"{eol}[{table}]{eol}{cle} = \"{valeur}\"{eol}"
    return texte + (bloc if (not texte or texte.endswith("\n")) else eol + bloc)


def contenu_chemins() -> str:
    depot = os.environ.get("AGENT_COST_KIT_HOME") or str(RACINE)
    if "'" not in depot:
        return (
            "# Chemins du kit, écrit par scripts/installer_vibe.py (la variable AGENT_COST_KIT_HOME posée l'emporte).\n"
            f"depot = '{depot}'\n"
        )
    return (
        "# Chemins du kit, écrit par scripts/installer_vibe.py (la variable AGENT_COST_KIT_HOME posée l'emporte).\n"
        f'depot = "{depot.replace(chr(92), chr(92) * 2)}"\n'
    )


# Artefacts d'exécution Python : ni copiés dans le plugin installé (copytree les filtre),
# ni comparés dans etat_plugin() — sinon un .pyc, dont le nom dépend de l'interpréteur,
# rendrait le plugin « à copier » à chaque passage.
DOSSIERS_EXCLUS = {"__pycache__"}


def fichiers(racine: Path) -> dict[str, Path]:
    return {
        p.relative_to(racine).as_posix(): p
        for p in racine.rglob("*")
        if p.is_file() and p.suffix != ".pyc" and not DOSSIERS_EXCLUS.intersection(p.relative_to(racine).parts)
    }


def collisions_format_claude(vibe_dir: Path) -> list[Path]:
    """Dossiers de plugins au format Claude Code portant le nom du kit (collision de skills)."""
    trouve = []
    plugins = vibe_dir / "plugins"
    if not plugins.is_dir():
        return trouve
    for enfant in sorted(plugins.iterdir()):
        marqueur = enfant / ".claude-plugin" / "plugin.json"
        if not marqueur.is_file():
            continue
        try:
            nom = json.loads(marqueur.read_text(encoding="utf-8-sig")).get("name")
        except (OSError, json.JSONDecodeError):
            nom = None
        if nom == NOM_PLUGIN or enfant.name == NOM_PLUGIN:
            trouve.append(enfant)
    return trouve


def etat_plugin(vibe_dir: Path) -> tuple[str, list[Path]]:
    """('a jour' | 'a copier' | 'collision' | 'inattendu'), dossiers au format Claude Code détectés."""
    source = RACINE / "vibe"
    dest = vibe_dir / "plugins" / NOM_PLUGIN
    collisions = collisions_format_claude(vibe_dir)
    if dest in collisions:
        return "collision", collisions
    if dest.exists() and not (dest / "plugin.json").is_file():
        return "inattendu", collisions
    if not dest.exists():
        return "a copier", collisions
    attendu = fichiers(source)
    present = {r: p for r, p in fichiers(dest).items() if r != "chemins.toml"}
    if set(present) == set(attendu) and all(p.read_bytes() == attendu[r].read_bytes() for r, p in present.items()):
        if (dest / "chemins.toml").exists() and (dest / "chemins.toml").read_text(encoding="utf-8") == contenu_chemins():
            return "a jour", collisions
    return "a copier", collisions


def sauvegarder(chemin: Path, suffixe: str) -> Path:
    """Copie datée de chemin ; une sauvegarde du jour déjà présente n'est jamais écrasée (-2, -3…)."""
    cible, n = chemin.with_name(chemin.name + suffixe), 1
    while cible.exists():
        n += 1
        cible = chemin.with_name(f"{chemin.name}{suffixe}-{n}")
    shutil.copy2(chemin, cible)
    return cible


def miroir_agents(vibe_dir: Path) -> dict[Path, Path]:
    """Cibles du miroir des TOML d'agents dans le dossier utilisateur : cible -> fichier source."""
    dossier = vibe_dir / "agents"
    return {dossier / f"{nom}.toml": SOURCE_AGENTS / f"{nom}.toml" for nom in AGENTS}


def alertes(donnees: dict) -> list[str]:
    messages = []
    if donnees.get("bypass_tool_permissions") is True:
        messages.append("bypass_tool_permissions = true : tout passe sans approbation ; le kit ne le pose jamais.")
    actif = donnees.get("active_model")
    if actif:
        # active_model peut nommer un alias de [[models]] : on juge le modèle qu'il désigne.
        alias = {e.get("alias"): e.get("name") for e in donnees.get("models", []) if isinstance(e, dict)}
        modele = alias.get(actif) or actif
        admis = {m for _, m, _ in GRILLE} | {ORCHESTRATEUR}
        if modele not in admis:
            designe = f" (alias de {modele!r})" if modele != actif else ""
            messages.append(
                f"active_model = {actif!r}{designe} : hors de la grille du kit ; modèle principal recommandé "
                f"{ORCHESTRATEUR} (thinking high), sinon un modèle de la grille ({', '.join(sorted(admis - {ORCHESTRATEUR}))})."
            )
    if donnees.get("default_approval_policy") not in (None, POLITIQUE):
        messages.append(
            f"default_approval_policy = {donnees.get('default_approval_policy')!r} (le kit pose {POLITIQUE!r}) : "
            "valeur déjà posée, conservée telle quelle."
        )
    for cle, valeur in UTILITAIRES.items():
        actuel = donnees.get("utility_models", {}).get(cle)
        if actuel is not None and actuel != valeur:
            messages.append(f"utility_models.{cle} = {actuel!r} (le kit pose {valeur!r}) : valeur déjà posée, conservée.")
    return messages


def main(argv: list[str] | None = None) -> int:
    for flux in (sys.stdout, sys.stderr):
        reconfigurer = getattr(flux, "reconfigure", None)
        if reconfigurer is not None:
            reconfigurer(encoding="utf-8")  # type: ignore[union-attr]
    analyseur = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    analyseur.add_argument("--appliquer", action="store_true", help="écrire les changements (sinon simple aperçu)")
    analyseur.add_argument(
        "--vibe-dir", default=os.environ.get("VIBE_HOME") or "~/.vibe", help="dossier racine de Vibe (VIBE_HOME par défaut)"
    )
    options = analyseur.parse_args(argv)
    vibe_dir = Path(options.vibe_dir).expanduser()

    for _, modele, _ in GRILLE:
        if modele not in MODELES_CONNUS:
            print(
                f"Erreur : le modèle {modele!r} est absent du catalogue connu du kit ({', '.join(sorted(MODELES_CONNUS))}). "
                "Rien n'est écrit : mettre à jour le kit plutôt que de replier l'alias sur un autre modèle."
            )
            return 1

    chemin_config = vibe_dir / "config.toml"
    # Lecture/écriture sans traduction des fins de ligne : le reste du fichier est préservé à l'octet
    # près, fins de ligne comprises ; les lignes insérées prennent la fin de ligne du fichier cible.
    texte_config = lire_texte(chemin_config) if chemin_config.exists() else ""
    eol = fin_de_ligne(texte_config)
    try:
        donnees = tomllib.loads(texte_config) if texte_config.strip() else {}
    except tomllib.TOMLDecodeError as erreur:
        print(f"Erreur : {chemin_config} n'est pas un TOML valide ({erreur}). Rien n'est écrit.")
        return 1
    alias_grille = {alias for alias, _, _ in GRILLE}
    if texte_config.count(DEBUT_MODELES) == 1 and texte_config.count(FIN_MODELES) == 1:
        definis_hors_bloc = tomllib.loads(sans_bloc_modeles(texte_config)) if texte_config.strip() else {}
        conflits = {e.get("alias") for e in definis_hors_bloc.get("models", [])} & alias_grille
        if conflits:
            print(
                f"Erreur : {', '.join(sorted(conflits))} déjà défini hors du bloc du kit dans {chemin_config} : "
                "deux entrées [[models]] de même alias rendent le choix ambigu. Le retirer à la main, rien n'est écrit."
            )
            return 1
    comptes: dict[str, int] = {}
    for entree in donnees.get("models", []):
        if entree.get("alias") in alias_grille:
            comptes[entree["alias"]] = comptes.get(entree["alias"], 0) + 1
    doublons = sorted(alias for alias, nb in comptes.items() if nb > 1)
    if doublons:
        print(
            f"Erreur : {', '.join(doublons)} défini deux fois dans {chemin_config} "
            "(deux entrées [[models]] de même alias rendent le choix ambigu). Rien n'est écrit."
        )
        return 1
    reparation = None
    if not texte_config.count(DEBUT_MODELES) and not texte_config.count(FIN_MODELES) and comptes:
        # Vibe a réécrit config.toml et perdu les repères : les entrées [[models]] de la GRILLE
        # sont reconnues comme celles du kit, retirées du texte, puis le bloc est réécrit entre repères.
        try:
            texte_config, retires = sans_entrees_modeles_kit(texte_config)
        except ValueError as erreur:
            print(f"Erreur : {erreur}. Rien n'est écrit.")
            return 1
        reparation = (
            f"repères du kit absents (config réécrite par Vibe) : {len(retires)} alias du kit replacés entre repères"
        )

    chemin_consignes = vibe_dir / "AGENTS.md"
    texte_consignes = lire_texte(chemin_consignes) if chemin_consignes.exists() else ""
    eol_consignes = fin_de_ligne(texte_consignes)
    changements: list[str] = []
    if reparation:
        changements.append(reparation)
    try:
        nouveau_consignes = avec_bloc_consignes(texte_consignes, bloc_consignes(eol_consignes), eol_consignes)
        nouveau_config = texte_config
        if "default_approval_policy" not in donnees:
            nouveau_config = placer_cle_niveau_un(nouveau_config, "default_approval_policy", POLITIQUE, eol)
            changements.append(f'default_approval_policy : posé "{POLITIQUE}"')
        utilitaires = donnees.get("utility_models", {})
        for cle, valeur in UTILITAIRES.items():
            if cle in utilitaires:
                continue
            if "utility_models" in donnees and not a_header_table(texte_config, "utility_models"):
                # table déjà posée en forme inline : jamais la réécrire
                changements.append(f"utility_models.{cle} : absent d'une table inline utility_models : à régler à la main")
                continue
            nouveau_config = placer_cle_table(nouveau_config, "utility_models", cle, valeur, eol)
            changements.append(f"utility_models.{cle} : posé {valeur!r}")
        actuels = {e.get("alias"): e for e in donnees.get("models", [])}
        for alias, modele, effort in GRILLE:
            entree = actuels.get(alias)
            if entree is None:
                changements.append(f"[[models]] : + {alias} ({modele}, thinking {effort})")
            elif entree.get("name") != modele or entree.get("thinking") != effort:
                changements.append(
                    f"[[models]] : ~ {alias} ({entree.get('name')}, thinking {entree.get('thinking')}) "
                    f"-> ({modele}, thinking {effort})"
                )
        nouveau_config = avec_bloc_modeles(nouveau_config, bloc_modeles(eol), eol)
    except ValueError as erreur:
        print(f"Erreur : {erreur}. Rien n'est écrit.")
        return 1

    try:
        verifie = tomllib.loads(nouveau_config)
    except tomllib.TOMLDecodeError as erreur:
        print(f"Erreur : config.toml composé invalide ({erreur}). Rien n'est écrit : signaler ce défaut au kit.")
        return 1
    ecrits = {e.get("alias"): e for e in verifie.get("models", [])}
    for alias, modele, effort in GRILLE:
        e = ecrits.get(alias)
        if not e or e.get("name") != modele or e.get("thinking") != effort:
            print(f"Erreur interne : l'alias {alias} n'a pas atterri comme prévu. Rien n'est écrit : signaler ce défaut au kit.")
            return 1

    etat, collisions = etat_plugin(vibe_dir)
    plugin = vibe_dir / "plugins" / NOM_PLUGIN
    miroir = miroir_agents(vibe_dir)
    agents_a_ecrire = [
        cible for cible, source in miroir.items() if not cible.exists() or cible.read_bytes() != source.read_bytes()
    ]

    print(f"{chemin_config} :")
    for ligne in changements or ["déjà conforme"]:
        print(f"  {ligne}")
    remplace_portage = span_portage(texte_consignes) is not None
    etat_consignes = "bloc du kit à jour" if nouveau_consignes == texte_consignes else "bloc du kit à écrire"
    if remplace_portage and nouveau_consignes != texte_consignes:
        etat_consignes += " (remplace le portage manuel)"
    print(f"{chemin_consignes} : {etat_consignes}")
    if etat == "a jour":
        print(f"{plugin} : déjà conforme")
    elif etat == "a copier":
        nb = len(fichiers(RACINE / "vibe"))
        print(f"{plugin} : {nb} fichiers à copier + chemins.toml")
    elif etat == "collision":
        print(
            f"Attention : {plugin} porte le marqueur Claude Code (.claude-plugin/) : c'est l'installation au format "
            "Claude Code du kit ; Vibe n'y charge que des skills, jamais les agents, et ses skills entrent en "
            "collision avec le plugin natif. Le plugin natif n'est PAS copié."
        )
        print(f"  Proposition (à faire toi-même, le script ne supprime rien) : rm -rf '{plugin}' puis relancer --appliquer.")
    else:
        print(f"Attention : {plugin} existe sans plugin.json du kit : contenu inattendu, la copie est sautée.")
    if miroir:
        dossier_agents = vibe_dir / "agents"
        if agents_a_ecrire:
            print(
                f"{dossier_agents} : {len(agents_a_ecrire)} TOML d'agents à miroiter "
                f"({', '.join(sorted(cible.stem for cible in agents_a_ecrire))})"
            )
            print(
                "  (Vibe 3.2.3 refuse les agents de plugin au chargement, "
                "le dossier utilisateur est le seul mode de livraison)"
            )
        else:
            print(f"{dossier_agents} : miroir des {len(miroir)} agents déjà conforme")
    for autre in collisions:
        if autre != plugin:
            print(f"Attention : {autre} : installation au format Claude Code du kit : à retirer (collision de skills).")
    for message in alertes(donnees):
        print(f"Attention : {message}")
    if not changements and nouveau_consignes == texte_consignes and etat == "a jour" and not agents_a_ecrire:
        print("Rien à faire.")
    if not options.appliquer:
        print("Aperçu seulement : rien n'est écrit. Relancer avec --appliquer.")
        return 0

    suffixe = f".avant-cost-kit-{date.today():%Y%m%d}"
    for chemin, contenu, avant in (
        (chemin_config, nouveau_config, texte_config),
        (chemin_consignes, nouveau_consignes, texte_consignes),
    ):
        if contenu == avant:
            continue
        if chemin.exists():
            sauvegarder(chemin, suffixe)
        chemin.parent.mkdir(parents=True, exist_ok=True)
        ecrire_texte(chemin, contenu)
        print(f"Écrit : {chemin}")
    if etat == "a copier":
        source = RACINE / "vibe"
        plugin.parent.mkdir(parents=True, exist_ok=True)
        if plugin.exists():
            shutil.rmtree(plugin)
        # Même filtre que fichiers() : un __pycache__/ ou un .pyc laissé par une exécution
        # locale ne part jamais dans ~/.vibe/plugins/ (constat du 2026-12-11).
        shutil.copytree(source, plugin, ignore=shutil.ignore_patterns(*DOSSIERS_EXCLUS, "*.pyc"))
        (plugin / "chemins.toml").write_text(contenu_chemins(), encoding="utf-8")
        print(f"Écrit : {plugin} (plugin natif + chemins.toml)")
    for cible in agents_a_ecrire:
        if cible.exists():
            sauvegarder(cible, suffixe)
        cible.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(miroir[cible], cible)
        print(f"Écrit : {cible} (agent du kit, miroir du dossier utilisateur)")
    print("Redémarrer Vibe : les alias, consignes et le plugin ne se chargent qu'au démarrage d'une session.")
    print(
        "Vérifier au démarrage qu'aucun avertissement de configuration n'apparaît "
        "(VIBE_STRICT_CONFIG=1 pour un contrôle strict, `vibe config schema` pour la liste des clés reconnues)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
