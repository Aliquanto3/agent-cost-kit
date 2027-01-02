"""Générateur multi-cible (Claude Code -> Antigravity, Mistral Vibe) pour agent-cost-kit.

La racine du dépôt reste la source canonique (format Claude Code, rétrocompatible).
Ce script génère de façon déterministe le plugin natif Antigravity sous ``plugins/antigravity/``
à partir des agents, commandes, skills, tarifs et règles du dépôt, et les skills du plugin Vibe
sous ``vibe/skills/`` (depuis ``skills/`` ou les gabarits ``sources/vibe/skills/<nom>.md``), et les
TOML d'agents Vibe sous ``vibe-agents/`` (depuis ``agents/*.md``).
Modifier la source, jamais la copie générée.

Usage :
    uv run --no-project python scripts/generer_cibles.py                    # génère plugins/antigravity/, vibe/skills/ et vibe-agents/
    uv run --no-project python scripts/generer_cibles.py --verifier         # échoue si une des trois cibles diverge (CI)
    uv run --no-project python scripts/generer_cibles.py --installer-local  # aperçu de l'installation dans ~/.gemini/config/plugins/agent-cost-kit/
    uv run --no-project python scripts/generer_cibles.py --installer-local --appliquer  # écrit, avec sauvegarde de l'existant
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import stat
import sys
from datetime import date
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
CIBLE_AG = RACINE / "plugins" / "antigravity"
TARIFS_SRC = RACINE / "plugins" / "couts-session" / "donnees" / "tarifs.json"
PLUGIN_CLAUDE = RACINE / ".claude-plugin" / "plugin.json"

# Contrat des agents Antigravity : outils natifs explicites, anti-imbrication physique
# (aucun outil invoke_subagent / define_subagent / run_workflow / swarm).
AGENTS_AG: dict[str, dict] = {
    "dev-story": {
        "description": (
            "Implémente une story ou un correctif bien cadré dans un worktree, avec tests et commit, sans fusionner. "
            "Lancer avec Model='Gemini Helium (Medium)' (défaut mesuré : 0,27–0,77 $ en R-AGY/A1) ou Model='inherit' pour une story transverse à risque."
        ),
        "tools": ["read_file", "edit_file", "write_file", "run_command", "manage_task"],
    },
    "second-avis": {
        "description": (
            "Relecture adversariale en lecture seule d'un diff de story. "
            "Lancer avec Model='Gemini Helium (Medium)' (mesuré à 0,20–0,29 $ en R-AGY/A1, actif par défaut dans story_chain.py). "
            "Ne corrige rien."
        ),
        "tools": ["read_file", "run_command"],
    },
    "reviewer": {
        "description": (
            "Relit un commit ou un diff de story, corrige les constats Important réels et consigne la revue. "
            "En chaîne optimale (A1), lancé sous Claude Opus via story_chain.py (lancer_role.py --harnais claude) ; "
            "en natif 100 % Antigravity (R-AGY), Model='inherit' sur Neon Medium (stories simples) ou Carbon Medium / Claude Opus 5.5 (stories à risque, quota tiers serré) ; "
            "jamais 'pro', qui bascule sur Hydrogen xhigh."
        ),
        "tools": ["read_file", "edit_file", "write_file", "run_command", "manage_task"],
    },
    "lookup": {
        "description": (
            "Recherche ou lecture en lecture seule (définition d'un symbole, résumé d'un log, extraction d'un document). "
            "Lancer avec Model='flash_lite' pour économiser le contexte ; jamais pour coder ou trancher une décision."
        ),
        "tools": ["read_file", "run_command"],
    },
}

# Puce POSIX de dev-story : la source Claude Code renvoie à docs/pieges-posix.md via ${CLAUDE_PLUGIN_ROOT} ;
# les cibles Vibe et Antigravity ne garantissent pas ce chemin installé, elles gardent la liste en ligne.
PUCE_POSIX_COURTE = "- Si la story touche des chemins, un venv, des sous-processus, des fichiers projetés en mémoire (mmap) ou des comparaisons de flottants, et que la CI tourne aussi sous Linux ou macOS, applique `${CLAUDE_PLUGIN_ROOT}/docs/pieges-posix.md` avant de pousser, vérification WSL comprise (introuvable : signale-le et vérifie au moins `resolve()` d'un venv, `realpath` de macOS, mmap d'un fichier remplacé, bits de matmul) ; sans WSL, signale-le dans ton rapport."
PUCE_POSIX_COMPLETE = "- Si la story touche des chemins, un venv, des sous-processus, des fichiers projetés en mémoire (mmap) ou des comparaisons de flottants, et que la CI tourne aussi sous Linux ou macOS, passe cette liste avant de pousser : un `.venv/bin/python` POSIX peut être un lien vers l'interpréteur de base (`resolve()` perd le venv) ; `realpath` de macOS réécrit `/home`, `/tmp` ou `/var` (`/System/Volumes/Data/…`, `/private/…`) : comparer des chemins résolus des deux côtés ; sous Linux, remplacer un fichier encore projeté en mémoire laisse l'ancien contenu visible à qui le tient (fermer ou recharger d'abord) ; deux formes de matmul ne donnent pas les mêmes bits (BLAS) : référence calculée avec la même forme, ou tolérance écrite dans la spec. Si WSL a une distribution (`wsl -l -q` en liste une), lance les tests ciblés sous WSL avant le push, dans un clone à part côté Linux (`wsl -- git clone /mnt/c/<chemin du worktree> ~/posix-check && cd ~/posix-check && uv run pytest <tests>`), jamais sur le worktree Windows (`uv` y réécrirait le `.venv`) ; sans WSL, signale-le dans ton rapport."

# Clause des hooks de dev-story : propre à Claude Code (`.claude/settings*.json`, `SubagentStop`).
# Vibe et Antigravity n'ont pas ces hooks (celui de Vibe, post_agent, ne fait pas reprendre l'agent) :
# la clause est retirée de leurs cibles, l'agent lance toujours le contrôle (moins de tokens relus).
CLAUSE_HOOK_CLAUDE = (
    ", sauf si un hook `PostToolUse` ou `SubagentStop` de `.claude/settings.json` ou "
    "`.claude/settings.local.json` l'appelle déjà (un hook `Stop` seul ne compte pas). Dans le doute, lance-le."
)
SANS_CLAUSE_HOOK = (CLAUSE_HOOK_CLAUDE, ".")

# Lecture des consignes du projet (0.37.0) : les agents Claude Code portent `omitClaudeMd: true` (la clé
# est dans le frontmatter, que la génération ne recopie pas) et lisent eux-mêmes le CLAUDE.md du projet.
# Vibe et Antigravity chargent `AGENTS.md` nativement : la ligne est retirée de leurs cibles.
LIGNES_CONSIGNES_PROJET = {
    "dev-story": "- Au début, lis le `CLAUDE.md` du dépôt (ou `.claude/CLAUDE.md`, à défaut `AGENTS.md`), `CLAUDE.local.md` s'il existe, et les fichiers qu'ils importent par `@chemin` : commandes de test, lint et contrôle rapide, conventions. Avant de modifier un sous-dossier, lis aussi son `CLAUDE.md` s'il en a un. Tu ne reçois pas les `CLAUDE.md` en contexte.\n",
    "reviewer": "- Au début, lis le `CLAUDE.md` du dépôt (ou `.claude/CLAUDE.md`, à défaut `AGENTS.md`), `CLAUDE.local.md` s'il existe, et les fichiers qu'ils importent par `@chemin` : commandes, conventions, règles à faire respecter ; une fois le diff lu, lis aussi le `CLAUDE.md` des sous-dossiers qu'il touche. Tu ne reçois pas les `CLAUDE.md` en contexte.\n",
    "second-avis": "- Lis le `CLAUDE.md` du dépôt (ou `.claude/CLAUDE.md`, à défaut `AGENTS.md`), `CLAUDE.local.md` s'il existe, et les fichiers qu'ils importent par `@chemin`, en lecture seule, pour juger le diff contre les règles du projet. Tu ne reçois pas les `CLAUDE.md` en contexte.\n",
    "lookup": "\nSi la question porte sur les conventions ou commandes du projet, lis son `CLAUDE.md` (ou `AGENTS.md`) et les fichiers qu'il importe par `@chemin` : tu ne le reçois pas en contexte.\n",
}
SANS_LIGNE_CONSIGNES = {nom: (ligne, "") for nom, ligne in LIGNES_CONSIGNES_PROJET.items()}
SANS_LIGNE_CONSIGNES["dev-story-fort"] = SANS_LIGNE_CONSIGNES["dev-story"]

REMPLACEMENTS_CORPS_AGENT = (
    (PUCE_POSIX_COURTE, PUCE_POSIX_COMPLETE),
    SANS_CLAUSE_HOOK,
    ("(`CLAUDE.md` ou `AGENTS.md`)", "(`AGENTS.md` ou `CLAUDE.md`)"),
    ("Tu n'as pas l'outil `Skill` : si une consigne du projet impose une skill, applique sa méthode à la main ou signale-le dans ton rapport.",
     "N'invoque aucun sous-agent ni workflow : applique les méthodes demandées directement ou signale-le dans ton rapport."),
    (" : au-delà, le prix de Haiku est multiplié par 5.", " pour garder le contexte et le coût maîtrisés."),
    ("(second-avis, puis reviewer)", "(second-avis en Helium Medium, puis reviewer Opus en A1 ou Neon/Carbon en R-AGY)"),
)

REMPLACEMENTS_SKILL = (
    # Variante entre backticks d'abord : sinon la variante nue ci-dessous laisse des backticks imbriqués.
    ("`/agent-cost-kit:audit-derive`", "le skill `audit-derive`"),
    ("/agent-cost-kit:audit-derive", "le skill `audit-derive`"),
    ("/agent-cost-kit:orienter", "le skill `orienter`"),
    ("`agent-cost-kit:lookup` (Haiku)", "`lookup` (`Model=\"flash_lite\"`)"),
    ("`dev-story` (Sonnet) → `second-avis` (Haiku) → `reviewer` (Opus), sans fiche de spec.",
     "`dev-story` (`Gemini Helium (Medium)`) → `second-avis` (`Gemini Helium (Medium)`) → `reviewer` (Opus via `story_chain.py` / `claude`, ou `inherit` en 100 % Antigravity), sans fiche de spec."),
    ("`dev-story` (Sonnet ; Opus seulement pour un contrat transverse critique ou un risque élevé)",
     "`dev-story` (`Gemini Helium (Medium)` ; `inherit` seulement pour un contrat transverse critique ou un risque élevé)"),
    ("→ `second-avis` → `reviewer`.", "→ `second-avis` (`Gemini Helium (Medium)`) → `reviewer` (Opus en A1 ou `inherit` en R-AGY)."),
    ("`${CLAUDE_PLUGIN_ROOT}/modeles/REVIEW.md`", "`modeles/REVIEW.md` (ou `$PLUGIN_ROOT/modeles/REVIEW.md`)"),
    ("`.claude/cost-kit/`", "`.agents/cost-kit/` ou `.claude/cost-kit/`"),
    ("sinon `Glob` et `Grep`", "sinon `run_command` / `read_file`"),
    ("avec `Grep` et `Glob`", "avec `run_command` (`git grep`) et `read_file`"),
    ("(hors Claude Code)", ""),
    ("À invoquer avec /agent-cost-kit:orienter.", "Point d'entrée voie légère sur Antigravity."),
    ("ou avec /agent-cost-kit:audit-derive.", ""),
)


# --- Cible Mistral Vibe : skills du plugin natif vibe/skills/<nom>/SKILL.md ---------------------
# Dans vibe/, seul skills/ est généré : plugin.json, hooks/, OUTILS.md et ai.mistral.vibe/ restent écrits
# à la main. Les TOML d'agents (vibe-agents/) forment la troisième cible, plus bas.
CIBLE_VIBE = RACINE / "vibe" / "skills"
SOURCES_VIBE = RACINE / "sources" / "vibe" / "skills"

# Nom du skill -> source. Mode « adapte » : skills/<nom>/SKILL.md (source Claude Code) passé par
# REMPLACEMENTS_SKILL_VIBE, avec l'étape 0 insérée après le paragraphe d'introduction si
# « etape_0 » est vrai. Mode « gabarit » : sources/vibe/skills/<nom>.md, avec les marqueurs
# {{ETAPE_0}} et {{ARGUMENTS:<commande>}}. « commande » est la commande Vibe du skill (/<commande>) :
# un marqueur {{ARGUMENTS:…}} qui en nomme une autre fait échouer la génération.
SKILLS_VIBE: dict[str, dict] = {
    "audit-derive": {"mode": "adapte", "commande": "audit-derive", "etape_0": False},
    "avancement-run": {"mode": "gabarit", "commande": "avancement-run"},
    "bilan-tokens": {"mode": "adapte", "commande": "bilan-tokens", "etape_0": True},
    "cost-kit-install-vibe": {"mode": "gabarit", "commande": "cost-kit-install-vibe"},
    "file-prs": {"mode": "gabarit", "commande": "file-prs"},
    "menage-run": {"mode": "gabarit", "commande": "menage-run"},
    "mesurer-couts": {"mode": "gabarit", "commande": "mesurer-couts"},
    "orienter": {"mode": "adapte", "commande": "orienter", "etape_0": True},
    "relancer-run": {"mode": "gabarit", "commande": "relancer-run"},
}

# Table propre à Vibe (REMPLACEMENTS_SKILL reste celle d'Antigravity). Chaque paire doit servir au
# moins une fois sur l'ensemble des skills adaptés : une source reformulée fait échouer la génération
# au lieu de laisser passer une mention Claude Code dans la copie Vibe.
REMPLACEMENTS_SKILL_VIBE = (
    ("À invoquer avec /agent-cost-kit:orienter.", "À invoquer avec /orienter."),
    ("ou avec /agent-cost-kit:audit-derive.", "ou avec /audit-derive."),
    ("`/agent-cost-kit:audit-derive`", "`/audit-derive`"),
    ("Via `agent-cost-kit:lookup` (Haiku) s'il est disponible, sinon `Glob` et `Grep`",
     "Via l'agent `lookup` s'il est disponible, sinon par le shell (`rg`/`grep` via `bash`)"),
    ("**Collecte déléguée à `agent-cost-kit:lookup` (Haiku).**", "**Collecte déléguée à l'agent `lookup`.**"),
    ("Si `lookup` n'est pas disponible (hors Claude Code), fais la même recherche ciblée avec `Grep` et `Glob`.",
     "Si `lookup` n'est pas disponible, fais la même recherche ciblée par le shell (`rg`/`grep` via `bash`)."),
    ("`dev-story` (Sonnet) → `second-avis` (Haiku) → `reviewer` (Opus), sans fiche de spec.",
     "`dev-story` → `second-avis` → `reviewer`, sans fiche de spec."),
    ("`dev-story` (Sonnet ; Opus seulement pour un contrat transverse critique ou un risque élevé) → `second-avis`",
     "`dev-story` → `second-avis`"),
    ("`${CLAUDE_PLUGIN_ROOT}/modeles/REVIEW.md`", "`<depot>/modeles/REVIEW.md`"),
    # bilan-tokens : --vibe AJOUTE les sessions Vibe au bilan de Claude Code (~/.claude/projects reste lu
    # s'il existe) : bilan mensuel tous outils du poste, dit dans la description et l'étape 1.
    ('"${CLAUDE_PLUGIN_ROOT}/scripts/bilan_tokens.py" --mois AAAA-MM',
     '"<depot>/scripts/bilan_tokens.py" --vibe --mois AAAA-MM'),
    ('"${CLAUDE_PLUGIN_ROOT}/scripts/bilan_tokens.py" --fusionner', '"<depot>/scripts/bilan_tokens.py" --fusionner'),
    ("Refait le bilan mensuel des tokens Claude Code (", "Refait le bilan mensuel des tokens Mistral Vibe et Claude Code ("),
    ("   `--methode` : `impactia` par défaut",
     ("   `--vibe` ajoute les sessions Vibe au bilan de Claude Code (compté lui aussi si `~/.claude/projects` existe) : "
      "le bilan couvre tous les outils du poste.\n\n   `--methode` : `impactia` par défaut")),
    ("l'exemple de `docs/bilan-tokens.md`", "l'exemple de `<depot>/docs/bilan-tokens.md`"),
    ("(`plugins/couts-session/donnees/tarifs-openai.json`", "(`<depot>/plugins/couts-session/donnees/tarifs-openai.json`"),
    ("Détail : `docs/mesurer-couts.md`.", "Détail : `<depot>/docs/mesurer-couts.md`."),
    ("mets à jour `skills/bilan-tokens/i18n/en.json`", "mets à jour `<depot>/skills/bilan-tokens/i18n/en.json`"),
)

FRAGMENT_ETAPE_0_VIBE = (
    "0. **Chemin du dépôt.** Le dépôt agent-cost-kit se résout ainsi : la variable `AGENT_COST_KIT_HOME` si elle est "
    "posée, sinon la clé `depot` de `chemins.toml` à la racine de ce plugin, `~/.vibe/plugins/agent-cost-kit/` (dossier "
    "qui contient `plugin.json`, `ai.mistral.vibe/`, `skills/`). Pour savoir si la variable est posée, lis-la par le "
    "shell : `echo \"$AGENT_COST_KIT_HOME\"` (Git Bash ; `$env:AGENT_COST_KIT_HOME` sous PowerShell), commande sans "
    "écriture et seule commande shell de cette étape ; sortie vide : variable non posée. `chemins.toml` se lit avec "
    "l'outil de lecture de fichier (`read_file`), jamais par une commande shell (`cat`, `Get-Content`, `type`) : "
    "l'approbation intelligente la refuse (« couldn't tell whether this command writes … »). Jamais non plus de liste "
    "ni de lecture de `~/.vibe/logs` par le shell. Fichier absent et variable non posée : arrête-toi et renvoie vers "
    "`scripts/installer_vibe.py` du dépôt du kit (jamais de chemin codé en dur, jamais de repli silencieux)."
)

MARQUEUR_VIBE = re.compile(r"\{\{(.*?)\}\}")


def fragment_arguments_vibe(commande: str) -> str:
    """Paragraphe `<arguments>` d'un skill Vibe : Vibe ne substitue pas `$ARGUMENTS` dans une skill."""
    return (
        f"`<arguments>` : le texte tapé par l'utilisateur après `/{commande}` (rien s'il n'a rien tapé). "
        "Vibe ne substitue aucune variable dans une skill : n'écris jamais `$ARGUMENTS` ni `<arguments>` tel quel "
        "dans la commande, le shell remplacerait `$ARGUMENTS` par une chaîne vide et ferait tomber les options "
        "de l'utilisateur sans le dire."
    )


def _entete_vibe(nom: str, description: str) -> str:
    if "\n" in description or not description:
        raise RuntimeError(f"skill Vibe {nom} : la description doit tenir sur une ligne non vide")
    return f"---\nname: {nom}\ndescription: {description}\nuser-invocable: true\n---\n\n"


def _generer_skill_vibe_adapte(nom: str, conf: dict, utilises: set[int]) -> str:
    chemin = f"skills/{nom}/SKILL.md"
    champs, corps = _separer_frontmatter((RACINE / chemin).read_text(encoding="utf-8"))
    desc = champs.get("description", "").strip()
    for i, (ancien, nouveau) in enumerate(REMPLACEMENTS_SKILL_VIBE):
        if ancien in desc or ancien in corps:
            utilises.add(i)
            desc = desc.replace(ancien, nouveau)
            corps = corps.replace(ancien, nouveau)
    # Même garde que les gabarits : Vibe ne substitue ni `$ARGUMENTS` ni un marqueur {{…}}.
    if "$ARGUMENTS" in desc or "$ARGUMENTS" in corps:
        raise RuntimeError(f"{chemin} : `$ARGUMENTS` interdit dans un skill Vibe (Vibe ne le substitue pas)")
    marqueur = MARQUEUR_VIBE.search(desc) or MARQUEUR_VIBE.search(corps)
    if marqueur:
        raise RuntimeError(f"{chemin} : marqueur {marqueur.group(0)} non pris en charge en mode « adapte »")
    if conf.get("etape_0"):
        intro, sep, suite = corps.partition("\n\n")
        if not sep:
            raise RuntimeError(f"{chemin} : pas de paragraphe d'introduction avant lequel placer l'étape 0")
        corps = f"{intro}\n\n{FRAGMENT_ETAPE_0_VIBE}\n\n{suite}"
    return _entete_vibe(nom, desc) + corps


def _generer_skill_vibe_gabarit(nom: str, conf: dict) -> str:
    chemin = SOURCES_VIBE / f"{nom}.md"
    rel = chemin.relative_to(RACINE).as_posix() if chemin.is_relative_to(RACINE) else str(chemin)
    brut = chemin.read_text(encoding="utf-8").replace("\r\n", "\n")
    if "$ARGUMENTS" in brut:
        raise RuntimeError(
            f"{rel} : `$ARGUMENTS` interdit dans un gabarit Vibe (Vibe ne le substitue pas) ; "
            f"utiliser {{{{ARGUMENTS:{conf['commande']}}}}}"
        )
    champs, corps = _separer_frontmatter(brut)
    if champs.get("name", "").strip() != nom:
        raise RuntimeError(f"{rel} : `name` de l'en-tête différent de {nom!r}")

    def remplacer(m: re.Match) -> str:
        marqueur = m.group(1)
        if marqueur == "ETAPE_0":
            return FRAGMENT_ETAPE_0_VIBE
        if marqueur == f"ARGUMENTS:{conf['commande']}":
            return fragment_arguments_vibe(conf["commande"])
        raise RuntimeError(f"{rel} : marqueur inconnu {m.group(0)}")

    desc = champs.get("description", "").strip()
    if MARQUEUR_VIBE.search(desc):
        raise RuntimeError(f"{rel} : marqueur interdit dans la description")
    return _entete_vibe(nom, desc) + MARQUEUR_VIBE.sub(remplacer, corps)


def fichiers_vibe() -> dict[str, str]:
    """Retourne le dictionnaire {chemin_relatif_posix: contenu_utf8} complet de ``vibe/skills/``."""
    sortie: dict[str, str] = {}
    utilises: set[int] = set()
    for nom, conf in sorted(SKILLS_VIBE.items()):
        if conf["mode"] == "adapte":
            sortie[f"{nom}/SKILL.md"] = _generer_skill_vibe_adapte(nom, conf, utilises)
        elif conf["mode"] == "gabarit":
            sortie[f"{nom}/SKILL.md"] = _generer_skill_vibe_gabarit(nom, conf)
        else:
            raise RuntimeError(f"SKILLS_VIBE[{nom!r}] : mode inconnu {conf['mode']!r}")
    inutiles = [REMPLACEMENTS_SKILL_VIBE[i][0] for i in range(len(REMPLACEMENTS_SKILL_VIBE)) if i not in utilises]
    if inutiles:
        raise RuntimeError(
            "REMPLACEMENTS_SKILL_VIBE : formulation absente des sources skills/ (source reformulée ?) : "
            + " | ".join(inutiles)
        )
    return sortie


def _separer_frontmatter(texte: str) -> tuple[dict[str, str], str]:
    texte = texte.replace("\r\n", "\n")
    if not texte.startswith("---\n"):
        return {}, texte
    entete, corps = texte[4:].split("\n---\n", 1)
    champs = dict(re.findall(r"^([\w-]+):\s*(.+)$", entete, re.MULTILINE))
    return champs, corps.strip() + "\n"


def _appliquer(texte: str, paires: tuple[tuple[str, str], ...]) -> str:
    for ancien, nouveau in paires:
        texte = texte.replace(ancien, nouveau)
    return texte


def _generer_plugin_json() -> str:
    claude = json.loads(PLUGIN_CLAUDE.read_text(encoding="utf-8"))
    manifest = {
        "name": "agent-cost-kit",
        "displayName": "Agent Cost Kit",
        "version": claude["version"],
        "description": (
            "Développement par agents à coût maîtrisé sur Antigravity : 4 sous-agents sans imbrication "
            "(dev-story, second-avis, reviewer, lookup), voie légère (REVIEW.md, orienter, audit-derive), "
            "workflow de story sans surcoût d'orchestration et mesure locale des coûts."
        ),
        "author": claude.get("author", {"name": "Anaël Yahi"}),
        "repository": "https://github.com/Aliquanto3/agent-cost-kit",
        "suggestedPrompts": [
            "Oriente-moi sur ce dépôt (voie légère, fiche courte ou audit de dérive)",
            "Mesure le coût réel de mes sessions Antigravity sur ce projet",
            "Lance le workflow de story dev-story -> second-avis -> reviewer (chaîne A1) sur la story courante",
        ],
    }
    return json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"


def _generer_agent(nom: str) -> str:
    src = (RACINE / "agents" / f"{nom}.md").read_text(encoding="utf-8")
    _, corps = _separer_frontmatter(src)
    if nom == "dev-story" and SANS_CLAUSE_HOOK[0] not in corps:
        raise RuntimeError(f"agent Antigravity {nom} : clause des hooks absente (source reformulée ?)")
    if SANS_LIGNE_CONSIGNES[nom][0] not in corps:
        raise RuntimeError(f"agent Antigravity {nom} : ligne de lecture des consignes absente (source reformulée ?)")
    corps = corps.replace(*SANS_LIGNE_CONSIGNES[nom])
    corps = _appliquer(corps, REMPLACEMENTS_CORPS_AGENT)
    conf = AGENTS_AG[nom]
    outils = "\n".join(f"  - {t}" for t in conf["tools"])
    return (
        "---\n"
        f"name: {nom}\n"
        f"description: {conf['description']}\n"
        "subagent: true\n"
        "mainAgent: false\n"
        "tools:\n"
        f"{outils}\n"
        "---\n\n"
        f"{corps}"
    )


def _generer_skill_adapte(nom: str) -> str:
    src = (RACINE / "skills" / nom / "SKILL.md").read_text(encoding="utf-8")
    champs, corps = _separer_frontmatter(src)
    desc = _appliquer(champs["description"].strip().strip('"'), REMPLACEMENTS_SKILL).strip()
    corps = _appliquer(corps, REMPLACEMENTS_SKILL)
    return f"---\nname: {nom}\ndescription: >-\n  {desc}\n---\n\n{corps}"


# bilan-tokens (Antigravity) : source skills/bilan-tokens/SKILL.md ; --antigravity AJOUTE les sessions
# Antigravity au bilan de Claude Code (~/.claude/projects reste lu s'il existe). Le plugin n'embarque pas
# docs/ : renvoi au dépôt. Chaque paire doit trouver sa formulation, sinon la génération échoue.
DEPOT_KIT = "https://github.com/Aliquanto3/agent-cost-kit"
REMPLACEMENTS_BILAN_AG = (
    ('"${CLAUDE_PLUGIN_ROOT}/scripts/bilan_tokens.py" --mois AAAA-MM',
     '"$PLUGIN_ROOT/scripts/bilan_tokens.py" --antigravity --mois AAAA-MM'),
    ('"${CLAUDE_PLUGIN_ROOT}/scripts/bilan_tokens.py" --fusionner', '"$PLUGIN_ROOT/scripts/bilan_tokens.py" --fusionner'),
    ("Refait le bilan mensuel des tokens Claude Code (", "Refait le bilan mensuel des tokens Antigravity et Claude Code ("),
    ("   `--methode` : `impactia` par défaut",
     ("   `--antigravity` ajoute les sessions Antigravity au bilan de Claude Code (compté lui aussi si `~/.claude/projects` "
      "existe) : le bilan couvre tous les outils du poste.\n\n   `--methode` : `impactia` par défaut")),
    ("l'exemple de `docs/bilan-tokens.md`", f"l'exemple de `docs/bilan-tokens.md` du dépôt du kit ({DEPOT_KIT})"),
    ("(`plugins/couts-session/donnees/tarifs-openai.json`", "(`$PLUGIN_ROOT/donnees/tarifs-openai.json`"),
    ("Détail : `docs/mesurer-couts.md`.", f"Détail : `docs/mesurer-couts.md` du dépôt du kit ({DEPOT_KIT})."),
    ("mets à jour `skills/bilan-tokens/i18n/en.json`", "mets à jour `$PLUGIN_ROOT/skills/bilan-tokens/i18n/en.json`"),
)


def _generer_skill_bilan_tokens_antigravity() -> str:
    src = (RACINE / "skills" / "bilan-tokens" / "SKILL.md").read_text(encoding="utf-8").replace("\r\n", "\n")
    champs, corps = _separer_frontmatter(src)
    desc = champs["description"].strip().strip('"')
    for ancien, nouveau in REMPLACEMENTS_BILAN_AG:
        if ancien not in corps and ancien not in desc:
            raise RuntimeError(f"skills/bilan-tokens/SKILL.md : formulation absente (source reformulée ?) : {ancien}")
        desc, corps = desc.replace(ancien, nouveau), corps.replace(ancien, nouveau)
    return f"---\nname: bilan-tokens\ndescription: >-\n  {desc}\n---\n\n{corps}"


def _generer_skill_depuis_commande(nom: str, script: str, extra_args: str) -> str:
    src = (RACINE / "commands" / f"{nom}.md").read_text(encoding="utf-8")
    champs, corps = _separer_frontmatter(src)
    desc = champs["description"].strip().strip('"').replace("Claude Code", "Antigravity et Claude Code")
    corps = corps.replace("${CLAUDE_PLUGIN_ROOT}/scripts/", "$PLUGIN_ROOT/scripts/")
    # La commande source cite le chemin du script entre guillemets : le motif accepte la quote
    # fermante et les deux formes « --projet . $ARGUMENTS » / « . $ARGUMENTS ». Toute dérive de
    # formulation de la source fait échouer la génération : un remplacement muet produirait un
    # skill sans ses arguments, que --verifier validerait ensuite tel quel.
    motif = re.compile(rf'(scripts/{re.escape(script)}"?)\s+(?:--projet\s+\.\s+)?(?:\.\s+)?\$ARGUMENTS')
    corps, n = motif.subn(lambda m: f"{m.group(1)} {extra_args}".strip(), corps)
    if n == 0:
        raise RuntimeError(
            f"commands/{nom}.md : aucune invocation de scripts/{script} suivie de $ARGUMENTS — "
            "ajuster la source ou le générateur (scripts/generer_cibles.py)"
        )
    corps = corps.replace("$ARGUMENTS", "")
    corps = corps.replace("dans l'interface de Claude Code", "dans l'interface")
    return f"---\nname: {nom}\ndescription: >-\n  {desc}\n---\n\n{corps}"


# Skills Antigravity générés depuis les gabarits Vibe (source unique : sources/vibe/skills/<nom>.md),
# sans toucher à la génération Vibe. Chaque paire doit servir : un gabarit reformulé fait échouer.
SKILLS_AG_DEPUIS_GABARIT_VIBE = ("file-prs", "menage-run")
_ARGUMENTS_AG = "`<arguments>` : le texte donné par l'utilisateur avec sa demande (rien s'il n'a rien donné)."
REMPLACEMENTS_GABARIT_AG = (
    ("{{ETAPE_0}}\n\n", ""),
    ('"<depot>/scripts/', '"$PLUGIN_ROOT/scripts/'),
    ("À invoquer avec /file-prs 104 105 106.", "À invoquer avec le skill file-prs et les numéros de PR (104 105 106)."),
    ("À invoquer avec /menage-run.", "À invoquer avec le skill menage-run."),
    ("{{ARGUMENTS:file-prs}}", _ARGUMENTS_AG),
    ("{{ARGUMENTS:menage-run}}", _ARGUMENTS_AG),
)


def _generer_skill_ag_depuis_gabarit_vibe(nom: str, utilises: set[int]) -> str:
    chemin = f"sources/vibe/skills/{nom}.md"
    brut = (RACINE / chemin).read_text(encoding="utf-8").replace("\r\n", "\n")
    champs, corps = _separer_frontmatter(brut)
    desc = champs["description"].strip()
    for i, (ancien, nouveau) in enumerate(REMPLACEMENTS_GABARIT_AG):
        if ancien in desc or ancien in corps:
            utilises.add(i)
            desc = desc.replace(ancien, nouveau)
            corps = corps.replace(ancien, nouveau)
    for reste in ("{{", "<depot>", "$ARGUMENTS", "${CLAUDE_PLUGIN_ROOT}", "/agent-cost-kit:"):
        if reste in desc or reste in corps:
            raise RuntimeError(f"{chemin} : {reste!r} subsiste après adaptation Antigravity")
    return f"---\nname: {nom}\ndescription: >-\n  {desc}\n---\n\n{corps}"


def _generer_skill_story_workflow() -> str:
    return (
        "---\n"
        "name: story-workflow\n"
        "description: >-\n"
        "  Enchaîne une story complète (dev-story Helium Medium -> second-avis Helium Medium -> reviewer Opus via claude en mode A1, ou natif Antigravity en mode R-AGY) via run_workflow en Python "
        "(0 token d'orchestration LLM, un seul réveil de la session principale). À utiliser dès qu'une story "
        "est cadrée et prête à être développée dans un worktree hors dépôt.\n"
        "---\n\n"
        "# Enchaînement de story via `run_workflow`\n\n"
        "Exécute la chaîne optimisée **A1** (`dev-story` Gemini Helium Medium → `second-avis` Gemini Helium Medium → `reviewer` Claude Opus via `scripts/lancer_role.py --harnais claude`), ou le mode **100 % Antigravity (`R-AGY`)** (`reviewer_harnais: \"antigravity\"`), sans faire grossir le contexte de la session principale.\n\n"
        "## Prérequis\n\n"
        "1. Crée (ou vérifie) un worktree Git **hors du dépôt** (ex. `../wt-<story>`) sur une branche dédiée : "
        "sous Windows, un dossier `_worktrees/` non suivi à l'intérieur du dépôt casse les modes `workspace=\"branch\"` et `\"share\"`.\n"
        "2. Vérifie que `REVIEW.md` existe si le projet est brownfield.\n\n"
        "## Lancement\n\n"
        "Appelle `run_workflow` avec `ScriptPath` pointant sur `workflows/story_chain.py` du plugin et `Args` :\n\n"
        "```json\n"
        "{\n"
        "  \"story\": \"Objectif, contraintes, critères Given/When/Then et fichiers concernés\",\n"
        "  \"worktree\": \"C:/chemin/absolu/vers/wt-story-1-1\",\n"
        "  \"base_branch\": \"master\",\n"
        "  \"dev_model\": \"Gemini Helium (Medium)\",\n"
        "  \"avec_second_avis\": true,\n"
        "  \"second_avis_model\": \"Gemini Helium (Medium)\",\n"
        "  \"reviewer_harnais\": \"auto\",\n"
        "  \"reviewer_model\": \"inherit\",\n"
        "  \"max_passes\": 3\n"
        "}\n"
        "```\n\n"
        "- `worktree`, `base_branch` et `story_id` sont validés **avant** `dev-story`. Si `story_id` est omis, il est déduit du nom du dossier `worktree` (pour satisfaire la règle de `lancer_role.py` : `[A-Za-z0-9._-]+` présent dans le nom du worktree).\n"
        "- `dev_model` et `second_avis_model` valent `\"Gemini Helium (Medium)\"` par défaut (mesurés en `R-AGY`/`A1` : 0,27–0,77 $ en dev et 0,20–0,29 $ en second avis, 4× moins cher que `flash`).\n"
        "- `avec_second_avis` (booléen JSON strict : une chaîne est refusée) vaut `true` par défaut.\n"
        "- `reviewer_harnais` vaut `\"auto\"` par défaut : si la CLI `claude` est sur le `PATH`, la revue tourne sur **Claude Opus (`medium`)** via `scripts/lancer_role.py --harnais claude --max-price 3.0` (chaîne **A1**, utilise le quota Claude ; `Q = 6` vs `13` en `R-AGY` ; relu en phase 7, derrière la chaîne tout Claude `R0` : 15 défauts contre 8) ; sinon repli explicite sur Antigravity (`R-AGY`). Passe `\"antigravity\"` pour éviter d'utiliser le quota Claude, ou `\"claude\"` pour l'exiger sans repli.\n"
        "- `max_passes` vaut `3` par défaut (borné entre 1 et 3) ; les passes 2 et 3 ne relisent que le diff du correctif précédent. Si la dernière passe corrige encore du code ou si le compte `IMPORTANT_CORRIGES`/`IMPORTANT_RESTANTS` est illisible, le workflow signale explicitement qu'un arbitrage est requis.\n"
        "- `reviewer_model` (utilisé quand le relecteur tourne sous Antigravity) vaut `\"inherit\"` (Neon Medium pour les stories simples ; Carbon Medium ou une session Claude Opus 5.5 pour les stories à risque, en surveillant le quota tiers Google AI Pro). `\"pro\"` est refusé (`ValueError`) car il bascule sur Hydrogen `xhigh`.\n"
        "- Options avancées du mode `claude` : `reviewer_claude_model` (défaut `\"opus\"`), `reviewer_claude_effort` (défaut `\"medium\"`), `reviewer_claude_max_price` (défaut `3.0`), `reviewer_time_limit` (défaut `1800` s), `story_id` (optionnel, déduit du nom du worktree sinon).\n"
        "- Intègre ensuite la branche validée dans la session principale après avoir vérifié le rapport retourné.\n"
    )


def _generer_rules_agents_md() -> str:
    return (
        "# Agent Cost Kit — règles Antigravity (voie légère + maîtrise des coûts)\n\n"
        "## Voie légère et contre-revue\n"
        "- **Lire `REVIEW.md` en priorité** : si `REVIEW.md` existe à la racine du dépôt, le lire avant toute analyse, spec ou revue de code et vérifier chacun de ses points.\n"
        "- **Aiguillage sobre** : petit besoin clair (<= 3 fichiers, ni à risque ni transverse) -> `dev-story` direct ; besoin moyen, à risque ou multi-couches -> fiche courte (40 à 60 lignes dans la conversation, pas de `.md` jetable) puis `dev-story` -> `second-avis` -> `reviewer` (via `story-workflow` / chaîne `A1`) ; démarrage flou -> skill `orienter` ; contrôle doc <-> code -> skill `audit-derive`.\n"
        "- **Contre-revue froide** : vérifier les points d'accroche partagés, la concurrence/verrous, les tests exclus de la boucle rapide (`@pytest.mark.slow`, E2E) et l'hygiène des tests (pas de mocks de modules internes, pas d'oracle qui recalcule la formule du code). Séparer `Important`, `Nit` et `Pre-existing` avec preuves (`chemin:ligne`).\n\n"
        "## Routage des modèles, paliers et coûts (Antigravity — bancs 2026-12, niveau indicatif)\n"
        "- **Chaîne hybride optimale `A1` (recommandée par défaut dès que `claude` CLI est disponible)** : orchestration Python `story_chain.py` (0 token LLM) + `dev-story` en **`Model=\"Gemini Helium (Medium)\"`** (0,27–0,77 $) + `second-avis` en **`Model=\"Gemini Helium (Medium)\"`** (0,20–0,29 $, actif par défaut) + `reviewer` sur **Claude Opus (`medium`)** via `scripts/lancer_role.py --harnais claude --max-price 3.0` (`reviewer_harnais=\"auto\"`, utilise le quota Claude ; 3 passes max, passes 2–3 limitées au diff du correctif précédent). Mesuré à **2,42–2,59 $** (+46 % / +26 % vs `R-AGY`, surcoût accepté par Anaël ; 68–92 % de `R0`, dont 0,54–0,90 $ Gemini et 1,70–1,89 $ Claude ; `R0` sans orchestrateur calculé à 2,09–3,10 $, à confirmer par `R0-S`) pour **6 défauts cumulés** contre 13 en 100 % Antigravity (`R-AGY`) et 11 en tout-Claude (`R0`), en évitant de payer Neon avant Opus (`A1` bat `A2` de -0,18 à -0,78 $/story et en propreté).\n"
        "- **Chaîne 100 % Antigravity `R-AGY` (évite le quota Claude : `reviewer_harnais=\"antigravity\"`, ou repli automatique sans CLI `claude`)** : `dev-story` et `second-avis` en **`Model=\"Gemini Helium (Medium)\"`**, `reviewer` en **`Model=\"inherit\"`**. Coût très bas (**1,66–2,06 $**, 54–63 % de `R0`), mais Neon Medium laisse passer des défauts `medium+` structurels (ex. `tool_choice`, proxy, `aria-live`), qu'une passe Neon supplémentaire (`A3`) ne rattrape pas (+2 contre +9 pour Opus en `A2`). Pour une story à risque sans `claude` CLI : **Carbon Medium** (2,00–2,98 $/revue ; observation d'un essai : 3 revues ont vidé le quota 5 h Google AI Pro) ou session principale **Claude Opus 5.5 (Medium)** dans Antigravity (`Model=\"inherit\"`, non mesuré en `A1` et **bucket tiers `Claude and GPT models` beaucoup plus serré** que Claude Max).\n"
        "- **Recherche (`lookup`)** : `Model=\"flash_lite\"` (médiane 0,0057 $/question, `bancs/README.md` §3).\n"
        "- **Ne pas utiliser `Model=\"pro\"`** pour la revue : il bascule sur Hydrogen en `xhigh` au lieu d'utiliser le modèle principal et multiplie les tokens de réflexion (`story_chain.py` le refuse explicitement).\n"
        "- **Ne pas changer de modèle en cours de session** : un changement de modèle invalide 100 % du cache de la conversation.\n"
        "- **Pas d'imbrication** : un sous-agent ne lance jamais de sous-agent (verrouillé par ses `tools:`).\n"
        "- **Orchestration de story et parallélisme** : préférer `run_workflow` (skill `story-workflow`) à des `invoke_subagent` échelonnés qui réveillent et relisent tout le contexte parent à chaque retour.\n"
        "- **Worktrees sous Windows** : toujours créer les worktrees Git **hors du dépôt** (un dossier `_worktrees/` non suivi dans le dépôt casse `workspace=\"branch\"` et `\"share\"`).\n"
        "- **Contexte court** : lire des extraits ciblés, déléguer les recherches/résumés de logs à `lookup`, sorties de tests courtes (`pytest -q --tb=short`), couper la session entre cadrage et implémentation.\n"
        "- **Mesure** : utiliser le skill `mesurer-couts` (`mesurer_couts.py --antigravity --projet .`) pour suivre le coût réel par arbre, rôle et niveau d'effort.\n"
    )


def _generer_hook_cout_live() -> str:
    return '''"""Hook PostInvocation Antigravity : affiche le coût live de la session sans envoyer de tokens au modèle.

Lit ``transcriptPath`` fourni sur stdin, calcule le coût estimé à partir de ``donnees/tarifs.json``
embarqué dans le plugin, et renvoie un bloc ``metadata.user_markdown`` (``systemMessage: ""``).
Échoue toujours ouvert (JSON vide) en cas d'erreur afin de ne jamais bloquer un tour.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

VIDE = "{}"
TARIFS_PATH = Path(__file__).resolve().parent.parent / "donnees" / "tarifs.json"
EFFORT_RE = re.compile(r"-(low|medium|high|xhigh|max)$", re.IGNORECASE)


def _charger_prix() -> tuple[dict, dict]:
    try:
        data = json.loads(TARIFS_PATH.read_text(encoding="utf-8"))
        return data["prix"]["modeles"], data["prix"]["familles"]
    except Exception:
        return {}, {}


def _tarif(modele: str, modeles: dict, familles: dict) -> dict | None:
    candidats = [k for k in modeles if modele.startswith(k) and not modele[len(k) : len(k) + 1].isdigit()]
    if candidats:
        return modeles[max(candidats, key=len)]
    bas = modele.lower()
    for fam, t in familles.items():
        if fam in bas:
            return t
    return None


def _calculer(chemin: Path, modeles: dict, familles: dict) -> dict | None:
    if not chemin.is_file():
        return None
    appels = 0
    pic = 0
    cout = 0.0
    non_chiffre = False
    dernier_modele = ""
    for ligne in chemin.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        if not ligne.strip():
            continue
        try:
            obj = json.loads(ligne)
        except ValueError:
            continue
        if not isinstance(obj, dict) or obj.get("type") not in ("PLANNER_RESPONSE", "CHECKPOINT"):
            continue
        entree = int(obj.get("input_tokens") or 0)
        lu = int(obj.get("cache_read_tokens") or 0)
        sortie = int(obj.get("output_tokens") or 0)
        if entree + lu + sortie <= 0:
            continue
        appels += 1
        pic = max(pic, entree + lu)
        modele = str(obj.get("model") or dernier_modele or "")
        if modele:
            dernier_modele = modele
        t = _tarif(modele, modeles, familles) if modele else None
        if t is None:
            non_chiffre = True
        else:
            cout += (entree * t["entree"] + lu * t["lecture"] + sortie * t["sortie"]) / 1_000_000
    if appels == 0:
        return None
    m_eff = EFFORT_RE.search(dernier_modele)
    effort = m_eff.group(1).lower() if m_eff else None
    return {
        "appels": appels,
        "pic": pic,
        "cout": cout,
        "non_chiffre": non_chiffre,
        "modele": dernier_modele,
        "effort": effort,
    }


def main() -> int:
    try:
        return _main()
    except Exception:
        sys.stdout.write(VIDE)
        return 0


def _main() -> int:
    try:
        brut = sys.stdin.read()
        payload = json.loads(brut) if brut.strip() else {}
    except Exception:
        sys.stdout.write(VIDE)
        return 0

    conv_id = payload.get("conversationId") or ""
    root_id = payload.get("rootConversationId") or ""
    # Afficher uniquement sur la conversation principale (pas sur chaque sous-agent).
    if root_id and conv_id and root_id != conv_id:
        sys.stdout.write(VIDE)
        return 0
    # Sur PreInvocation, uniquement au début du tour (invocationNum == 0).
    if payload.get("hookEventName") == "PreInvocation" and int(payload.get("invocationNum") or 0) != 0:
        sys.stdout.write(VIDE)
        return 0

    transcript = Path(payload.get("transcriptPath") or "")
    if not transcript.is_file() and transcript.name == "transcript_full.jsonl":
        alt = transcript.with_name("transcript.jsonl")
        if alt.is_file():
            transcript = alt

    modeles, familles = _charger_prix()
    stats = _calculer(transcript, modeles, familles)
    if not stats:
        sys.stdout.write(VIDE)
        return 0

    # Anti-doublon par nombre d'appels dans le répertoire scratch de la conversation.
    art_dir = payload.get("artifactDirectoryPath")
    etat_path = Path(art_dir) / "scratch" / ".cost_kit_live.json" if art_dir else None
    if etat_path is not None:
        try:
            precedent = json.loads(etat_path.read_text(encoding="utf-8")) if etat_path.is_file() else {}
            if precedent.get("appels") == stats["appels"]:
                sys.stdout.write(VIDE)
                return 0
            etat_path.parent.mkdir(parents=True, exist_ok=True)
            etat_path.write_text(json.dumps({"appels": stats["appels"]}), encoding="utf-8")
        except Exception:
            pass

    prix_txt = f"{stats['cout']:.2f} $" + ("+" if stats["non_chiffre"] else "")
    modele_txt = stats["modele"] or "?"
    ligne = f"`cost-kit` · {stats['appels']} appels · pic {stats['pic'] / 1000:.0f} k · {prix_txt} · `{modele_txt}`"
    out = {
        "injectSteps": [
            {
                "systemMessage": {
                    "systemMessage": "",
                    "metadata": {"user_markdown": ligne},
                }
            }
        ]
    }
    # ensure_ascii=True : garantit un JSON ASCII/UTF-8 valide quel que soit l'encodage console Windows (cp1252/cp850).
    sys.stdout.write(json.dumps(out, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


def _generer_workflow_story_chain() -> str:
    return '''"""Workflow Antigravity (run_workflow) : chaîne A1 (dev-story Helium -> second-avis Helium -> reviewer Opus via claude) ou R-AGY (100 % Antigravity).

Orchestration en Python pur (0 token LLM de coordination, un seul réveil du parent).
Args attendus :
  - story (str, requis) : objectif, contraintes, critères d'acceptation
  - worktree (str, requis) : chemin absolu d'un worktree Git HORS dépôt (validé avant dev-story)
  - base_branch (str, optionnel, défaut "master") : branche ou commit de base du diff (validé avant dev-story)
  - dev_model (str, optionnel, défaut "Gemini Helium (Medium)") : modèle de dev-story ("Gemini Helium (Medium)", "flash" ou "inherit")
  - avec_second_avis (bool JSON, optionnel, défaut True) : active la passe second-avis (Helium Medium) ; une chaîne est refusée
  - second_avis_model (str, optionnel, défaut "Gemini Helium (Medium)") : modèle de second-avis si activé
  - reviewer_harnais (str, optionnel, défaut "auto") : "auto" (claude Opus si présent sur PATH, utilise le quota Claude ; sinon repli explicite antigravity), "claude" (exige claude CLI, chaîne A1), ou "antigravity" (100 % Antigravity, évite le quota Claude)
  - reviewer_model (str, optionnel, défaut "inherit") : modèle de reviewer sous Antigravity (jamais "pro")
  - reviewer_claude_model (str, optionnel, défaut "opus") : modèle passé à lancer_role.py --harnais claude
  - reviewer_claude_effort (str, optionnel, défaut "medium") : effort passé à lancer_role.py --harnais claude
  - reviewer_claude_max_price (float, optionnel, défaut 3.0) : plafond indicatif --max-price par passe Claude
  - reviewer_time_limit (int, optionnel, défaut 1800) : délai max en secondes par passe de reviewer Claude (>= 60)
  - story_id (str, optionnel) : identifiant [A-Za-z0-9._-]+ figurant dans le nom du worktree ; si absent, déduit du nom du worktree avant dev-story
  - max_passes (int, optionnel, défaut 3, borné entre 1 et 3) : passes max de reviewer (passes 2 et 3 limitées au diff du correctif précédent)
"""

import asyncio
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

story = args["story"]
worktree = args["worktree"]
base_branch = args.get("base_branch", "master")
dev_model = args.get("dev_model", "Gemini Helium (Medium)")
avec_second_avis = args.get("avec_second_avis", True)
if not isinstance(avec_second_avis, bool):
    raise ValueError("avec_second_avis doit être un booléen JSON (true ou false), pas une chaîne")
second_avis_model = args.get("second_avis_model", "Gemini Helium (Medium)")
reviewer_harnais = args.get("reviewer_harnais", "auto")
if reviewer_harnais not in ("auto", "claude", "antigravity"):
    raise ValueError(f"reviewer_harnais invalide ({reviewer_harnais!r}) : attendu 'auto', 'claude' ou 'antigravity'")
reviewer_model = args.get("reviewer_model", "inherit")
if reviewer_model == "pro":
    raise ValueError("reviewer_model='pro' est interdit sous Antigravity (bascule sur Hydrogen xhigh)")
reviewer_claude_model = args.get("reviewer_claude_model", "opus")
reviewer_claude_effort = args.get("reviewer_claude_effort", "medium")
reviewer_claude_max_price = float(args.get("reviewer_claude_max_price", 3.0))
if reviewer_claude_max_price <= 0:
    raise ValueError("reviewer_claude_max_price doit être strictement positif")
reviewer_time_limit = max(60, int(args.get("reviewer_time_limit", 1800)))
# Borné des deux côtés : max_passes=0 ne doit pas sauter la revue en journalisant « aucun Important restant ».
max_passes = max(1, min(int(args.get("max_passes", 3)), 3))

_claude_dispo = shutil.which("claude") is not None
if reviewer_harnais == "claude":
    if not _claude_dispo:
        raise RuntimeError("reviewer_harnais='claude' demandé mais la CLI 'claude' est introuvable sur PATH")
    harnais_effectif = "claude"
elif reviewer_harnais == "auto":
    harnais_effectif = "claude" if _claude_dispo else "antigravity"
else:
    harnais_effectif = "antigravity"


def _resoudre_lancer_role() -> Path:
    explicite = args.get("lancer_role_script")
    if explicite:
        p = Path(explicite)
        if p.is_file():
            return p
        raise FileNotFoundError(f"lancer_role_script introuvable : {p}")
    candidats = []
    if "__file__" in globals():
        candidats.append(Path(__file__).resolve().parent.parent / "scripts" / "lancer_role.py")
    candidats.append(Path.home() / ".gemini" / "config" / "plugins" / "agent-cost-kit" / "scripts" / "lancer_role.py")
    for w in globals().get("WORKSPACES", ()):
        candidats.append(Path(w) / "scripts" / "lancer_role.py")
    for c in candidats:
        if c.is_file():
            return c
    raise FileNotFoundError("scripts/lancer_role.py introuvable (plugin Antigravity ou dépôt agent-cost-kit)")


def _git_stdout(wt: str, *cmd: str) -> str:
    r = subprocess.run(["git", "-C", wt, *cmd], capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(cmd)} a échoué dans {wt} : {r.stderr.strip()}")
    return r.stdout.strip()


def _lire_entier(texte: str, cle: str):
    m = re.search(rf"(?:^|[\\r\\n])\\s*(?:[-*]\\s+)?[*_`]*{cle}[*_`]*\\s*[:=]\\s*[*_`]*\\s*(\\d+)", texte, re.IGNORECASE)
    return int(m.group(1)) if m else None


def _lire_booleen(texte: str, cle: str):
    m = re.search(
        rf"(?:^|[\\r\\n])\\s*(?:[-*]\\s+)?[*_`]*{cle}[*_`]*\\s*[:=]\\s*[*_`]*\\s*(oui|non|yes|no|true|false)\\b",
        texte,
        re.IGNORECASE,
    )
    if not m:
        return None
    return m.group(1).lower() in ("oui", "yes", "true")


# Validation préalable (avant dev-story et second-avis) : worktree Git réel, base_branch, story_id et lancer_role.
_wt_path = Path(worktree).resolve()
if not _wt_path.is_dir():
    raise ValueError(f"worktree introuvable ou non répertoire : {_wt_path}")
try:
    _base_sha = _git_stdout(str(_wt_path), "rev-parse", "--verify", "--quiet", f"{base_branch}^{{commit}}")
except RuntimeError as _err:
    raise ValueError(f"worktree Git ou base_branch invalide ({base_branch!r} dans {_wt_path}) : {_err}") from _err

_wt_name = _wt_path.name
_story_id_brut = args.get("story_id")
if _story_id_brut is None or not str(_story_id_brut).strip():
    if re.fullmatch(r"[A-Za-z0-9._-]+", _wt_name):
        story_id = _wt_name
    else:
        _segments = re.findall(r"[A-Za-z0-9._-]+", _wt_name)
        if not _segments:
            raise ValueError(f"Impossible de déduire story_id depuis le nom du worktree ({_wt_name!r}) : fournir story_id")
        story_id = max(_segments, key=len)
else:
    story_id = str(_story_id_brut).strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]+", story_id) or story_id not in _wt_name:
        raise ValueError(
            f"story_id invalide ({story_id!r}) : doit respecter [A-Za-z0-9._-]+ et figurer dans le nom du worktree ({_wt_name!r})"
        )

_lancer_role = _resoudre_lancer_role() if harnais_effectif == "claude" else None

schema_dev = {
    "type": "object",
    "properties": {
        "statut": {"type": "string", "enum": ["ok", "bloque"]},
        "sha": {"type": "string"},
        "tests": {"type": "string"},
        "reports": {"type": "string"},
        "fichiers": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["statut", "sha", "tests", "fichiers"],
}

schema_avis = {
    "type": "object",
    "properties": {
        "base_retard": {"type": "string"},
        "constats": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["constats"],
}

schema_revue = {
    "type": "object",
    "properties": {
        "important_corriges": {"type": "integer"},
        "important_restants": {"type": "integer"},
        "restants_precedents_leves": {"type": "boolean"},
        "sha_final": {"type": "string"},
        "resume": {"type": "string"},
    },
    "required": ["important_corriges", "important_restants", "sha_final", "resume"],
}

phase("1. Développement (dev-story)")
dev = await agent(
    f"Worktree absolu : {_wt_path}\\nBranche de base : {base_branch}\\n\\nStory :\\n{story}",
    schema=schema_dev,
    role="dev-story",
    type_name="dev-story",
    workspace="inherit",
    model=dev_model,
)
log("dev-story:", dev)

if dev["statut"] != "ok":
    log("Arrêt : dev-story bloqué.")
else:
    liste_avis = "(non exécuté : avec_second_avis=false)"
    if avec_second_avis:
        phase("2. Second avis (lecture seule)")
        avis = await agent(
            f"Worktree : {_wt_path}\\nDiff à relire : git diff {base_branch}..HEAD (commit {dev['sha']}).\\n"
            f"Story :\\n{story}",
            schema=schema_avis,
            role="second-avis",
            type_name="second-avis",
            workspace="inherit",
            model=second_avis_model,
        )
        log("second-avis:", avis)
        liste_avis = "\\n".join(f"- {c}" for c in avis.get("constats") or []) or "(aucun constat)"

    if harnais_effectif == "claude":
        phase(f"3. Revue et corrections (reviewer Claude {reviewer_claude_model}, chaîne A1)")
        log(
            f"reviewer_harnais={reviewer_harnais} -> claude "
            f"({reviewer_claude_model}/{reviewer_claude_effort}, max_price={reviewer_claude_max_price}$, story_id={story_id}, chaîne A1)"
        )
        sha_final = _git_stdout(str(_wt_path), "rev-parse", "HEAD")
        diff_ref = _base_sha
        rapport_precedent = ""
        restants_en_suspens = 0
        motifs_non_concluants: list[str] = []
        dernier_correctif_non_reverifie = False
        passe_finale = 0
        with tempfile.TemporaryDirectory(prefix="cost-kit-rev-") as tmp_dir:
            tmp_path = Path(tmp_dir)
            for passe in range(1, max_passes + 1):
                passe_finale = passe
                head_avant = _git_stdout(str(_wt_path), "rev-parse", "HEAD")
                consigne_path = tmp_path / f"consigne-p{passe}.md"
                rapport_path = tmp_path / f"rapport-p{passe}.md"
                exiger_statut_restants = restants_en_suspens > 0
                if passe == 1:
                    bloc_diff = (
                        f"Passe 1/{max_passes}. Worktree : {_wt_path}. Branche de base : {base_branch} ({_base_sha}).\\n"
                        f"Diff à relire : git diff {_base_sha}..HEAD.\\n"
                        f"Story :\\n{story}\\n\\nConstats du second avis :\\n{liste_avis}\\n\\n"
                    )
                else:
                    bloc_diff = (
                        f"Passe {passe}/{max_passes} (vérification du correctif de la passe {passe - 1} uniquement).\\n"
                        f"Worktree : {_wt_path}. Branche de base : {base_branch} ({_base_sha}).\\n"
                        f"Diff à relire : git diff {diff_ref}..HEAD (correctif précédent uniquement, ne rouvre pas toute la story).\\n"
                        f"Rapport de la passe {passe - 1} :\\n{rapport_precedent or '(vide)'}\\n\\n"
                    )
                    if exiger_statut_restants:
                        bloc_diff += (
                            f"La passe précédente laissait {restants_en_suspens} constat(s) Important restant(s). "
                            "Statue explicitement sur chacun d'eux dans ton rapport et ajoute la ligne exacte :\\n"
                            "RESTANTS_PRECEDENTS_LEVES: oui (uniquement si tous sont résolus ou écartés avec preuve) ou non\\n\\n"
                        )
                    bloc_diff += f"Story :\\n{story}\\n\\n"
                consigne_path.write_text(
                    bloc_diff
                    + f"Écris ton rapport final (4 lignes au plus) dans le fichier : {rapport_path}\\n"
                    + "Termine ce rapport par ces deux lignes exactes :\\n"
                    + "IMPORTANT_CORRIGES: <entier>\\n"
                    + "IMPORTANT_RESTANTS: <entier>\\n"
                    + ("RESTANTS_PRECEDENTS_LEVES: <oui|non>\\n" if exiger_statut_restants else ""),
                    encoding="utf-8",
                )
                cmd = [
                    sys.executable,
                    str(_lancer_role),
                    "--harnais", "claude",
                    "--role", "reviewer",
                    "--story", story_id,
                    "--worktree", str(_wt_path),
                    "--base", _base_sha,
                    "--consigne", str(consigne_path),
                    "--rapport", str(rapport_path),
                    "--time-limit", str(reviewer_time_limit),
                    "--max-price", str(reviewer_claude_max_price),
                    "--modele", reviewer_claude_model,
                    "--effort", reviewer_claude_effort,
                ]
                proc = await asyncio.create_subprocess_exec(
                    *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
                )
                stdout_b, stderr_b = await proc.communicate()
                if proc.returncode != 0:
                    err_txt = (stderr_b.decode("utf-8", "replace") or stdout_b.decode("utf-8", "replace")).strip()
                    raise RuntimeError(f"reviewer claude passe {passe} en échec (code {proc.returncode}) : {err_txt[:400]}")
                rapport_txt = rapport_path.read_text(encoding="utf-8", errors="replace").strip() if rapport_path.is_file() else ""
                sha_final = _git_stdout(str(_wt_path), "rev-parse", "HEAD")
                modifie = sha_final != head_avant
                corriges = _lire_entier(rapport_txt, "IMPORTANT_CORRIGES")
                restants = _lire_entier(rapport_txt, "IMPORTANT_RESTANTS")
                leves = _lire_booleen(rapport_txt, "RESTANTS_PRECEDENTS_LEVES") if exiger_statut_restants else None
                if corriges is None or restants is None:
                    motifs_non_concluants.append("IMPORTANT_CORRIGES ou IMPORTANT_RESTANTS illisible")
                elif corriges > 0 and not modifie:
                    motifs_non_concluants.append("IMPORTANT_CORRIGES > 0 sans nouveau commit")
                if exiger_statut_restants:
                    if leves is True and restants is not None:
                        restants_en_suspens = restants
                    else:
                        restants_en_suspens = max(restants_en_suspens, restants or 0)
                elif restants is not None:
                    restants_en_suspens = restants
                log(
                    f"reviewer passe {passe} (claude):",
                    {
                        "important_corriges": corriges,
                        "important_restants": restants,
                        "restants_en_suspens": restants_en_suspens,
                        "sha_final": sha_final,
                        "modifie": modifie,
                        "resume": rapport_txt,
                    },
                )
                rapport_precedent = rapport_txt
                if not modifie or corriges == 0:
                    break
                if passe == max_passes:
                    dernier_correctif_non_reverifie = True
                    break
                diff_ref = head_avant
        if motifs_non_concluants:
            details = "; ".join(dict.fromkeys(motifs_non_concluants))
            log(
                f"Revue non concluante, arbitrage requis ({details}) : "
                "ne pas intégrer la branche. SHA final :",
                sha_final,
            )
        elif restants_en_suspens:
            log(
                f"Chaîne terminée avec {restants_en_suspens} constat(s) Important restant(s) non levé(s) : "
                "arbitrage requis, ne pas intégrer la branche. SHA final :",
                sha_final,
            )
        elif dernier_correctif_non_reverifie:
            log(
                f"Attention : la dernière passe (passe {passe_finale}/{max_passes}) a encore corrigé du code qui "
                "n'a pas été revérifié ; arbitrage requis avant intégration. SHA final :",
                sha_final,
            )
        else:
            log("Chaîne terminée, aucun Important restant. SHA final :", sha_final)
    else:
        phase("3. Revue et corrections (reviewer Antigravity, chaîne R-AGY)")
        if reviewer_harnais == "auto":
            log("reviewer_harnais=auto -> antigravity (CLI 'claude' absente sur PATH, repli R-AGY)")
        revue = None
        diff_ref = _base_sha
        rapport_precedent = ""
        restants_en_suspens = 0
        motifs_non_concluants_ag: list[str] = []
        dernier_correctif_non_reverifie = False
        passe_finale = 0
        for passe in range(1, max_passes + 1):
            passe_finale = passe
            head_avant = _git_stdout(str(_wt_path), "rev-parse", "HEAD")
            exiger_statut_restants = restants_en_suspens > 0
            if passe == 1:
                prompt_rev = (
                    f"Passe 1/{max_passes}. Worktree : {_wt_path}. Branche de base : {base_branch} ({_base_sha}).\\n"
                    f"Diff à relire : git diff {_base_sha}..HEAD.\\n"
                    f"Story :\\n{story}\\n\\nConstats du second avis :\\n{liste_avis}"
                )
            else:
                prompt_rev = (
                    f"Passe {passe}/{max_passes} (vérification du correctif de la passe {passe - 1} uniquement).\\n"
                    f"Worktree : {_wt_path}. Diff à relire : git diff {diff_ref}..HEAD.\\n"
                    f"Rapport de la passe {passe - 1} :\\n{rapport_precedent or '(vide)'}\\n"
                )
                if exiger_statut_restants:
                    prompt_rev += (
                        f"La passe précédente laissait {restants_en_suspens} constat(s) Important restant(s) : "
                        "statue sur chacun d'eux et mets restants_precedents_leves=true uniquement s'ils sont tous levés.\\n"
                    )
                prompt_rev += f"Story :\\n{story}"
            revue = await agent(
                prompt_rev,
                schema=schema_revue,
                role=f"reviewer passe {passe}",
                type_name="reviewer",
                workspace="inherit",
                model=reviewer_model,
            )
            head_apres = _git_stdout(str(_wt_path), "rev-parse", "HEAD")
            modifie = head_apres != head_avant
            corriges = revue["important_corriges"]
            restants = revue["important_restants"]
            leves = revue.get("restants_precedents_leves") is True if exiger_statut_restants else None
            if corriges > 0 and not modifie:
                motifs_non_concluants_ag.append("important_corriges > 0 sans nouveau commit")
            if exiger_statut_restants:
                if leves is True:
                    restants_en_suspens = restants
                else:
                    restants_en_suspens = max(restants_en_suspens, restants)
            else:
                restants_en_suspens = restants
            log(f"reviewer passe {passe}:", revue)
            rapport_precedent = revue.get("resume") or ""
            # Même règle qu'avec Claude : si du code a été commité pour corriger un Important,
            # relancer une passe sur ce correctif (jusqu'à max_passes) ou signaler qu'il n'a pas été revérifié.
            if not modifie or corriges == 0:
                break
            if passe == max_passes:
                dernier_correctif_non_reverifie = True
                break
            diff_ref = head_avant
        sha_final = revue["sha_final"] if revue else dev["sha"]
        if motifs_non_concluants_ag:
            details = "; ".join(dict.fromkeys(motifs_non_concluants_ag))
            log(
                f"Revue non concluante, arbitrage requis ({details}) : "
                "ne pas intégrer la branche. SHA final :",
                sha_final,
            )
        elif restants_en_suspens:
            log(
                f"Chaîne terminée avec {restants_en_suspens} constat(s) Important restant(s) non levé(s) : "
                "arbitrage requis, ne pas intégrer la branche. SHA final :",
                sha_final,
            )
        elif dernier_correctif_non_reverifie:
            log(
                f"Attention : la dernière passe (passe {passe_finale}/{max_passes}) a encore corrigé du code qui "
                "n'a pas été revérifié ; arbitrage requis avant intégration. SHA final :",
                sha_final,
            )
        else:
            log("Chaîne terminée, aucun Important restant. SHA final :", sha_final)
'''


def fichiers_antigravity() -> dict[str, str]:
    """Retourne le dictionnaire {chemin_relatif_posix: contenu_utf8} complet de ``plugins/antigravity/``."""
    sortie: dict[str, str] = {
        "plugin.json": _generer_plugin_json(),
        # hooks.json non activé dans Antigravity 2.0 : metadata.user_markdown est ignoré en fail-open ;
        # cout_live.py reste disponible pour statusLine (CLI agy) ou usage ponctuel.
        "hooks/cout_live.py": _generer_hook_cout_live(),
        "rules/AGENTS.md": _generer_rules_agents_md(),
        "donnees/tarifs.json": TARIFS_SRC.read_text(encoding="utf-8").replace("\r\n", "\n"),
        # Données embarquées aussi par mesure_codex.py / mesure_opencode.py copiés ci-dessous :
        # hors dépôt, leur repli lit <plugin>/donnees/ (voir le repli de GRILLE / FICHIER_IMPACT).
        "donnees/tarifs-openai.json": (RACINE / "plugins" / "couts-session" / "donnees" / "tarifs-openai.json")
        .read_text(encoding="utf-8")
        .replace("\r\n", "\n"),
        "donnees/impact-opencode.json": (RACINE / "plugins" / "couts-session" / "donnees" / "impact-opencode.json")
        .read_text(encoding="utf-8")
        .replace("\r\n", "\n"),
        "modeles/REVIEW.md": (RACINE / "modeles" / "REVIEW.md").read_text(encoding="utf-8").replace("\r\n", "\n"),
        "workflows/story_chain.py": _generer_workflow_story_chain(),
        "skills/story-workflow/SKILL.md": _generer_skill_story_workflow(),
        "skills/mesurer-couts/SKILL.md": _generer_skill_depuis_commande(
            "mesurer-couts", "mesurer_couts.py", "--antigravity --projet ."
        ),
        "skills/avancement-run/SKILL.md": _generer_skill_depuis_commande("avancement-run", "avancement_run.py", "."),
    }
    for nom in AGENTS_AG:
        sortie[f"agents/{nom}.md"] = _generer_agent(nom)
    for nom in ("orienter", "audit-derive"):
        sortie[f"skills/{nom}/SKILL.md"] = _generer_skill_adapte(nom)
    utilises_ag: set[int] = set()
    for nom in SKILLS_AG_DEPUIS_GABARIT_VIBE:
        sortie[f"skills/{nom}/SKILL.md"] = _generer_skill_ag_depuis_gabarit_vibe(nom, utilises_ag)
    inutiles = [REMPLACEMENTS_GABARIT_AG[i][0] for i in range(len(REMPLACEMENTS_GABARIT_AG)) if i not in utilises_ag]
    if inutiles:
        raise RuntimeError("REMPLACEMENTS_GABARIT_AG : formulation absente des gabarits Vibe : " + " | ".join(inutiles))
    # bilan_tokens.py résout gabarit.html et i18n/ en ../skills/bilan-tokens/ de son dossier : même disposition.
    sortie["skills/bilan-tokens/SKILL.md"] = _generer_skill_bilan_tokens_antigravity()
    for rel in ("gabarit.html", "i18n/en.json", "i18n/de.json"):
        sortie[f"skills/bilan-tokens/{rel}"] = (
            (RACINE / "skills" / "bilan-tokens" / rel).read_text(encoding="utf-8").replace("\r\n", "\n")
        )
    for script in (
        "mesurer_couts.py", "stats_kit.py", "retention.py", "contexte_fixe.py", "comparer_sessions.py", "mesure_opencode.py", "mesure_codex.py", "mesure_copilot.py", "mesure_kilo.py", "avancement_run.py",
        "bilan_tokens.py", "bilan_detail.py", "bilan_i18n.py",
        "file_prs.py", "menage_run.py", "lancer_role.py",
    ):
        sortie[f"scripts/{script}"] = (RACINE / "scripts" / script).read_text(encoding="utf-8").replace("\r\n", "\n")
    return sortie


def generer(cible: Path = CIBLE_AG) -> list[str]:
    attendus = fichiers_antigravity()
    ecrits: list[str] = []
    for rel, contenu in sorted(attendus.items()):
        dest = cible / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        actuel = dest.read_text(encoding="utf-8").replace("\r\n", "\n") if dest.is_file() else None
        if actuel != contenu:
            dest.write_text(contenu, encoding="utf-8", newline="\n")
            ecrits.append(rel)
    # Retire d'éventuels fichiers orphelins dans la cible générée.
    if cible.is_dir():
        for p in sorted(cible.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts:
                rel = p.relative_to(cible).as_posix()
                if rel not in attendus:
                    p.unlink()
                    ecrits.append(f"-{rel}")
    return ecrits


def verifier(cible: Path = CIBLE_AG) -> list[str]:
    attendus = fichiers_antigravity()
    ecarts: list[str] = []
    for rel, contenu in sorted(attendus.items()):
        dest = cible / rel
        if not dest.is_file():
            ecarts.append(f"absent : {rel}")
            continue
        actuel = dest.read_text(encoding="utf-8").replace("\r\n", "\n")
        if actuel != contenu:
            ecarts.append(f"différent : {rel}")
    if cible.is_dir():
        for p in sorted(cible.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts:
                rel = p.relative_to(cible).as_posix()
                if rel not in attendus:
                    ecarts.append(f"inattendu : {rel}")
    return ecarts


def _fichiers_presents(cible: Path) -> list[Path]:
    if not cible.is_dir():
        return []
    return [p for p in sorted(cible.rglob("*")) if p.is_file() and "__pycache__" not in p.parts]


def generer_vibe(cible: Path = CIBLE_VIBE) -> list[str]:
    """Écrit ``vibe/skills/`` ; ne touche à rien hors de ``cible`` (plugin.json, hooks/, OUTILS.md restent)."""
    attendus = fichiers_vibe()
    ecrits: list[str] = []
    for rel, contenu in sorted(attendus.items()):
        dest = cible / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        actuel = dest.read_text(encoding="utf-8").replace("\r\n", "\n") if dest.is_file() else None
        if actuel != contenu:
            dest.write_text(contenu, encoding="utf-8", newline="\n")
            ecrits.append(rel)
    for p in _fichiers_presents(cible):
        rel = p.relative_to(cible).as_posix()
        if rel not in attendus:
            p.unlink()
            ecrits.append(f"-{rel}")
    # Dossiers de skill devenus vides (skill retiré de SKILLS_VIBE) : Vibe les listerait encore.
    if cible.is_dir():
        for d in sorted((p for p in cible.rglob("*") if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
            if not any(d.iterdir()):
                d.rmdir()
                ecrits.append(f"-{d.relative_to(cible).as_posix()}/")
    return ecrits


def verifier_vibe(cible: Path = CIBLE_VIBE) -> list[str]:
    """Écarts de ``vibe/skills/`` sous la forme ``vibe/skills/<rel> (différent|absent|inattendu)``."""
    attendus = fichiers_vibe()
    ecarts: list[str] = []
    for rel, contenu in sorted(attendus.items()):
        dest = cible / rel
        if not dest.is_file():
            ecarts.append(f"vibe/skills/{rel} (absent)")
        elif dest.read_text(encoding="utf-8").replace("\r\n", "\n") != contenu:
            ecarts.append(f"vibe/skills/{rel} (différent)")
    for p in _fichiers_presents(cible):
        rel = p.relative_to(cible).as_posix()
        if rel not in attendus:
            ecarts.append(f"vibe/skills/{rel} (inattendu)")
    if cible.is_dir():
        for d in sorted(p for p in cible.iterdir() if p.is_dir() and p.name != "__pycache__"):
            if d.name not in SKILLS_VIBE and not _fichiers_presents(d):
                ecarts.append(f"vibe/skills/{d.name}/ (inattendu)")
    return ecarts


# --- Cible Mistral Vibe : agents TOML vibe-agents/<nom>.toml (miroir ~/.vibe/agents/) ---------------
# Corps d'instructions : agents/<source>.md passé par REMPLACEMENTS_AGENTS_VIBE (traductions de
# vibe/OUTILS.md). Un TOML Vibe n'a ni `model` ni `tools` : alias, outils et délais de shell viennent
# de la table AGENTS_VIBE ; « source » nomme l'agent dont le corps est repris (dev-story-fort).
CIBLE_VIBE_AGENTS = RACINE / "vibe-agents"

AGENTS_VIBE: dict[str, dict] = {
    "dev-story": {
        "alias": "cost-kit-dev",
        "outils": ["read_file", "edit", "write_file", "bash", "git_bash"],
        "delais_shell": True,
        "description": (
            "Implémente une story ou un correctif bien cadré dans un worktree, avec tests et commit, sans "
            "fusionner. À utiliser par l'orchestrateur pour le code courant ; pour une story transverse multi-"
            "couches ou à risque, monter l'effort de l'alias `cost-kit-dev` dans `config.toml` avant le spawn "
            "(grille du kit)."
        ),
    },
    "dev-story-fort": {
        "source": "dev-story",
        "alias": "cost-kit-dev-fort",
        "outils": ["read_file", "edit", "write_file", "bash", "git_bash"],
        "delais_shell": True,
        "description": (
            "Implémente une story transverse multi-couches ou à risque dans un worktree, avec tests et commit, "
            "sans fusionner. Même consigne que dev-story, sur l'alias cost-kit-dev-fort (mistral-large-4-0, "
            "thinking high) : à utiliser quand relever l'effort de cost-kit-dev toucherait les dev-story déjà "
            "lancés en run parallèle."
        ),
    },
    "second-avis": {
        "alias": "cost-kit-avis",
        "outils": ["read_file", "bash", "git_bash"],
        "delais_shell": False,
        "description": (
            "Relecture adversariale en lecture seule d'un diff de story, sur un modèle nano, pour quelques "
            "centimes. À lancer par l'orchestrateur après dev-story et avant reviewer, à qui l'on transmet sa "
            "liste. Il trouve des défauts que les autres relecteurs manquent (dépendance absente en CI, "
            "branchement oublié). Ne corrige rien, ne décide pas seul."
        ),
    },
    "reviewer": {
        "alias": "cost-kit-review",
        "outils": ["read_file", "edit", "write_file", "bash", "git_bash"],
        "delais_shell": True,
        "description": (
            "Relit un commit ou un diff de story, corrige les constats Important (medium ou high) réels et "
            "consigne la revue. À utiliser par l'orchestrateur après dev-story et second-avis, une passe par "
            "story par défaut, relancée seulement après correction d'un constat Important, 3 passes au plus au "
            "total, en lui transmettant la liste du second avis. Modèle et effort sont ceux de l'alias `cost-kit-"
            "review` (grille du kit)."
        ),
    },
    "lookup": {
        "alias": "cost-kit-lookup",
        "outils": ["read_file", "bash", "git_bash"],
        "delais_shell": False,
        "description": (
            "Recherche ou lecture en lecture seule (où est défini un symbole, résumé d'un log ou d'une sortie de "
            "tests, extraction d'une information d'un document du dépôt). À utiliser pour économiser le contexte "
            "de l'orchestrateur ; jamais pour écrire du code, une spec ou une synthèse qui fonde une décision."
        ),
    },
}

# Une paire doit servir dans la source de son agent : une source reformulée fait échouer la génération
# (RuntimeError qui nomme l'agent) au lieu de laisser passer une mention Claude Code dans le TOML.
_SANS_SKILL = ("Tu n'as pas l'outil `Skill`", "Tu ne charges aucune skill")
_SANS_PRIX_HAIKU = ("le prix de Haiku est multiplié par 5", "la lecture coûte cher sans besoin")
REMPLACEMENTS_AGENTS_VIBE: dict[str, tuple[tuple[str, str], ...]] = {
    "dev-story": (_SANS_SKILL, (PUCE_POSIX_COURTE, PUCE_POSIX_COMPLETE), SANS_CLAUSE_HOOK, SANS_LIGNE_CONSIGNES["dev-story"]),
    "dev-story-fort": (_SANS_SKILL, (PUCE_POSIX_COURTE, PUCE_POSIX_COMPLETE), SANS_CLAUSE_HOOK, SANS_LIGNE_CONSIGNES["dev-story"]),
    "reviewer": (
        _SANS_SKILL,
        SANS_LIGNE_CONSIGNES["reviewer"],
        ("outil lancé avec le délai maximal (600000 ms)",
         "appelé avec le délai maximal disponible (600 s, réglé dans ce fichier)"),
    ),
    "second-avis": (_SANS_PRIX_HAIKU, SANS_LIGNE_CONSIGNES["second-avis"]),
    "lookup": (_SANS_PRIX_HAIKU, SANS_LIGNE_CONSIGNES["lookup"]),
}


def _generer_agent_vibe(nom: str) -> str:
    conf = AGENTS_VIBE[nom]
    chemin = f"agents/{conf.get('source', nom)}.md"
    brut = (RACINE / chemin).read_text(encoding="utf-8").replace("\r\n", "\n")
    _, corps = _separer_frontmatter(brut)
    for ancien, nouveau in REMPLACEMENTS_AGENTS_VIBE.get(nom, ()):
        if ancien not in corps:
            raise RuntimeError(
                f"agent Vibe {nom} ({chemin}) : formulation absente (source reformulée ?) : {ancien}"
            )
        corps = corps.replace(ancien, nouveau)
    if "'''" in corps:
        raise RuntimeError(f"agent Vibe {nom} ({chemin}) : ''' interdit dans le corps (chaîne littérale TOML)")
    outils = ", ".join(json.dumps(t) for t in conf["outils"])
    toml = (
        f"description = {json.dumps(conf['description'], ensure_ascii=False)}\n"
        'agent_type = "subagent"\n'
        f"active_model = {json.dumps(conf['alias'])}\n"
        f"enabled_tools = [{outils}]\n"
        'disabled_skills = ["*"]\n'
        "\n"
        f"instructions = '''\n{corps}'''\n"
    )
    if conf["delais_shell"]:
        # default_timeout est obligatoire dès que max_timeout_seconds est posé (rejet au spawn sans lui).
        for shell in ("bash", "git_bash"):
            toml += f"\n[tools.{shell}]\ndefault_timeout = 120.0\nmax_timeout_seconds = 600.0\n"
    return toml


def fichiers_vibe_agents() -> dict[str, str]:
    """Retourne {<nom>.toml: contenu_utf8} complet de ``vibe-agents/``."""
    return {f"{nom}.toml": _generer_agent_vibe(nom) for nom in sorted(AGENTS_VIBE)}


def _tomls_presents(cible: Path) -> list[Path]:
    return sorted(cible.glob("*.toml")) if cible.is_dir() else []


def generer_vibe_agents(cible: Path = CIBLE_VIBE_AGENTS) -> list[str]:
    """Écrit ``vibe-agents/*.toml`` en LF ; retire les TOML orphelins."""
    attendus = fichiers_vibe_agents()
    ecrits: list[str] = []
    cible.mkdir(parents=True, exist_ok=True)
    for rel, contenu in sorted(attendus.items()):
        dest = cible / rel
        actuel = dest.read_text(encoding="utf-8").replace("\r\n", "\n") if dest.is_file() else None
        if actuel != contenu:
            dest.write_text(contenu, encoding="utf-8", newline="\n")
            ecrits.append(rel)
    for p in _tomls_presents(cible):
        if p.name not in attendus:
            p.unlink()
            ecrits.append(f"-{p.name}")
    return ecrits


def verifier_vibe_agents(cible: Path = CIBLE_VIBE_AGENTS) -> list[str]:
    """Écarts de ``vibe-agents/`` sous la forme ``vibe-agents/<nom>.toml (différent|absent|inattendu)``."""
    attendus = fichiers_vibe_agents()
    ecarts: list[str] = []
    for rel, contenu in sorted(attendus.items()):
        dest = cible / rel
        if not dest.is_file():
            ecarts.append(f"vibe-agents/{rel} (absent)")
        elif dest.read_text(encoding="utf-8").replace("\r\n", "\n") != contenu:
            ecarts.append(f"vibe-agents/{rel} (différent)")
    for p in _tomls_presents(cible):
        if p.name not in attendus:
            ecarts.append(f"vibe-agents/{p.name} (inattendu)")
    return ecarts


def _parcourir(
    racine: Path, interdits: tuple[str, ...] = ()
) -> tuple[dict[str, Path], list[str], list[str]]:
    """Fichiers de racine, sous-liens et jonctions suivis comme le fait la sauvegarde (copytree) :
    rglob ne les suit pas de la même façon selon l'OS et la version de Python. Un lien vers un
    dossier déjà ouvert plus haut sur son chemin ou vers l'un de ses parents (boucle, que copytree suivrait sans
    fin) n'est pas parcouru : il est rendu dans la seconde liste. Un lien, même cassé, dont la cible
    réelle recouvre l'un des chemins réels de interdits n'est pas parcouru non plus : il est rendu
    dans la troisième liste."""
    arbre: dict[str, Path] = {}
    boucles: list[str] = []
    refus: list[str] = []
    if not racine.is_dir():
        return arbre, boucles, refus

    def parcourir(dossier: Path, ouverts: frozenset[str]) -> None:
        for p in sorted(dossier.iterdir()):
            if p.name == "__pycache__":
                continue
            reel = os.path.normcase(os.path.realpath(p)) if p.is_dir() else ""
            if reel and any(o == reel or o.startswith(reel.rstrip(os.sep) + os.sep) for o in ouverts):
                boucles.append(p.relative_to(racine).as_posix())
            elif interdits and est_lien(p) and any(_chevauche(_reel_large(p), i) for i in interdits):
                refus.append(p.relative_to(racine).as_posix())
            elif reel:
                parcourir(p, ouverts | {reel})
            elif p.is_file() and p.suffix != ".pyc":
                arbre[p.relative_to(racine).as_posix()] = p

    parcourir(racine, frozenset({os.path.normcase(os.path.realpath(racine))}))
    return arbre, boucles, refus


def _reel_large(chemin: Path) -> str:
    """realpath, y compris pour un lien cassé : la partie existante de la cible est résolue à son
    tour (nom court 8.3 de Windows, lien en amont), pour pouvoir la comparer à un autre realpath."""
    reel = Path(os.path.realpath(chemin))
    reste: list[str] = []
    while not reel.exists() and reel.parent != reel:
        reste.insert(0, reel.name)
        reel = reel.parent
    return os.path.join(os.path.realpath(reel), *reste)


def _arbre(racine: Path) -> dict[str, Path]:
    return _parcourir(racine)[0]


def plan_installation(dest: Path, source: Path = CIBLE_AG) -> dict[str, list[str]]:
    """Ce qu'une installation créerait, remplacerait ou supprimerait dans dest (rien n'est écrit)."""
    voulus, presents = _arbre(source), _arbre(dest)
    return {
        "créé": sorted(set(voulus) - set(presents)),
        "remplacé": sorted(r for r in set(voulus) & set(presents) if voulus[r].read_bytes() != presents[r].read_bytes()),
        "supprimé": sorted(set(presents) - set(voulus)),
    }


def est_lien(chemin: Path) -> bool:
    """Lien symbolique ou jonction Windows, même cassé (sans Path.is_junction, absent de Python 3.11)."""
    if os.path.islink(chemin):
        return True
    if os.name != "nt":
        return False
    try:
        st = os.lstat(chemin)
    except OSError:
        return False
    return getattr(st, "st_reparse_tag", 0) == stat.IO_REPARSE_TAG_MOUNT_POINT


def cible_lien(chemin: Path) -> str:
    """Cible déclarée d'un lien ou d'une jonction (sans le préfixe Windows \\\\?\\)."""
    try:
        cible = os.readlink(chemin)
    except OSError:
        return "?"
    return cible[4:] if cible.startswith("\\\\?\\") else cible


def _chevauche(a: str, b: str) -> bool:
    a, b = os.path.normcase(a), os.path.normcase(b)
    return a == b or b.startswith(a.rstrip(os.sep) + os.sep) or a.startswith(b.rstrip(os.sep) + os.sep)


def installer_local(
    dest: Path, source: Path = CIBLE_AG, appliquer: bool = False, jour: str | None = None
) -> tuple[dict[str, list[str]], Path | None]:
    """Aperçu par défaut ; avec appliquer, sauvegarde datée de dest existant (hors du dossier des
    plugins, pour qu'elle ne soit jamais chargée comme plugin) avant de le remplacer.
    Rend (plan, dossier de sauvegarde ou None). Installation déjà conforme : rien n'est touché.
    La nouvelle version est d'abord copiée à côté de la sauvegarde : un échec de copie laisse dest
    intact. Échec après la sauvegarde : InstallationEchouee, dont le message donne la sauvegarde.
    dest lien ou jonction non conforme : la sauvegarde copie le contenu pointé, puis le lien seul est
    retiré (jamais rmtree à travers lui) et remplacé par un vrai dossier ; la cible reste intacte."""
    plan = plan_installation(dest, source)
    if not any(plan.values()):
        return plan, None
    lien = est_lien(dest)
    base = dest.parent.parent / "avant-cost-kit"
    if lien and dest.exists():
        pointe = os.path.realpath(dest)
        parent_reel = os.path.normcase(os.path.realpath(dest.parent))
        ancetre = os.path.normcase(pointe)
        if (
            _chevauche(pointe, os.path.realpath(source))
            or _chevauche(pointe, os.path.realpath(base))
            or parent_reel == ancetre
            or parent_reel.startswith(ancetre.rstrip(os.sep) + os.sep)
        ):
            raise InstallationEchouee(
                f"{dest} est un lien vers {pointe}, qui recouvre la source {source}, la sauvegarde"
                f" {base} ou un dossier parent de {dest} : refus, rien n'est écrit"
            )
    boucles, vers_base = _parcourir(dest, (os.path.realpath(base),))[1:] if dest.exists() else ([], [])
    if boucles:
        raise InstallationEchouee(
            f"{dest} contient une boucle ({', '.join(boucles)}) : un lien vers un dossier qui le contient"
            f" ({dest} lui-même, un dossier de son propre chemin dans {dest} ou un dossier parent de {dest}) ;"
            " la sauvegarde le recopierait sans fin ; refus, rien n'est écrit"
        )
    if vers_base:
        raise InstallationEchouee(
            f"{dest} contient un lien vers la sauvegarde {base} ({', '.join(vers_base)}) : la sauvegarde"
            " recopierait ce dossier dans lui-même ; refus, rien n'est écrit"
        )
    if not appliquer:
        return plan, None
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    if lien and not dest.exists():
        os.unlink(dest)  # lien cassé : rien à sauvegarder, on retire le lien seul
    if not os.path.lexists(dest):
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(source, dest, ignore=ignore)
        return plan, None
    jour = jour or date.today().strftime("%Y%m%d")
    sauvegarde, n = base / f"{dest.name}-{jour}", 1
    while sauvegarde.exists():
        n += 1
        sauvegarde = base / f"{dest.name}-{jour}-{n}"
    attente = base / f".{dest.name}-en-cours"
    base.mkdir(parents=True, exist_ok=True)
    if attente.exists():
        shutil.rmtree(attente)
    try:
        shutil.copytree(source, attente, ignore=ignore)
        shutil.copytree(dest, sauvegarde)
    except BaseException:
        # Rien n'a encore touché dest : on retire les copies partielles et on laisse remonter.
        shutil.rmtree(attente, ignore_errors=True)
        shutil.rmtree(sauvegarde, ignore_errors=True)
        raise
    chemins = f"dest incomplet : {dest} ; l'ancienne installation est sauvegardée dans {sauvegarde}" \
        f" et la nouvelle version copiée dans {attente}"
    try:
        if lien:
            os.unlink(dest)  # retire le lien ou la jonction, jamais son contenu
        else:
            shutil.rmtree(dest)
        try:
            attente.replace(dest)
        except OSError:
            if os.path.lexists(dest):  # sinon shutil.move emboîterait attente dans dest
                raise InstallationEchouee(f"{dest} existe encore après son retrait ; {chemins}") from None
            try:
                shutil.move(attente, dest)
            except (OSError, shutil.Error) as exc:
                if not _conforme(dest, source):
                    raise
                print(
                    f"Avertissement : {dest} est conforme, mais le dossier en attente {attente} n'a pas pu"
                    f" être retiré ({exc}) ; à supprimer à la main",
                    file=sys.stderr,
                )
    except KeyboardInterrupt:
        print(f"Installation interrompue ; {chemins}", file=sys.stderr)
        raise
    except (OSError, shutil.Error) as exc:
        raise InstallationEchouee(f"installation interrompue ({exc}) ; {chemins}") from exc
    return plan, sauvegarde


def _conforme(dest: Path, source: Path) -> bool:
    return dest.is_dir() and not est_lien(dest) and not any(plan_installation(dest, source).values())


class InstallationEchouee(RuntimeError):
    """Refus avant toute écriture (lien qui recouvre la source), ou échec après la sauvegarde :
    dest peut alors être incomplet, la sauvegarde est intacte."""


def main(argv: list[str] | None = None) -> int:
    for flux in (sys.stdout, sys.stderr):
        if hasattr(flux, "reconfigure"):
            flux.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(
        description="Génère ou vérifie les cibles Antigravity (plugins/antigravity/) et Vibe (vibe/skills/, vibe-agents/) "
        "depuis la source canonique."
    )
    ap.add_argument(
        "--verifier", action="store_true", help="vérifie la synchronisation des trois cibles sans rien écrire (CI)"
    )
    ap.add_argument(
        "--installer-local",
        nargs="?",
        const=str(Path.home() / ".gemini" / "config" / "plugins" / "agent-cost-kit"),
        default=None,
        metavar="DOSSIER",
        help="aperçu de l'installation du plugin généré dans ~/.gemini/config/plugins/agent-cost-kit (ou DOSSIER)",
    )
    ap.add_argument("--appliquer", action="store_true", help="avec --installer-local : écrit, après sauvegarde de l'existant")
    args = ap.parse_args(argv)
    if args.appliquer and not args.installer_local:
        ap.error("--appliquer ne s'utilise qu'avec --installer-local")
    if args.verifier:
        # verifier() rend « état : rel » (format conservé) ; réécrit ici comme ceux de Vibe : « cible/rel (état) ».
        ecarts = [
            f"plugins/antigravity/{rel} ({etat})" for etat, _, rel in (e.partition(" : ") for e in verifier(CIBLE_AG))
        ]
        ecarts += verifier_vibe(CIBLE_VIBE)
        ecarts += verifier_vibe_agents(CIBLE_VIBE_AGENTS)
        if ecarts:
            print("Cibles générées désynchronisées (relancer scripts/generer_cibles.py) :", file=sys.stderr)
            for e in ecarts:
                print(f"  - {e}", file=sys.stderr)
            return 1
        print(
            f"Cibles conformes : Antigravity ({len(fichiers_antigravity())} fichiers), "
            f"Vibe ({len(fichiers_vibe())} skills, {len(fichiers_vibe_agents())} agents)."
        )
        return 0
    if args.installer_local:
        dest = Path(args.installer_local).expanduser()
        ecarts = verifier(CIBLE_AG)
        if ecarts:
            print(
                f"{CIBLE_AG} n'est pas à jour de la source ({len(ecarts)} écart(s)) : relancer "
                "scripts/generer_cibles.py avant d'installer.",
                file=sys.stderr,
            )
            if args.appliquer:
                return 1
        lien = cible_lien(dest) if est_lien(dest) else None
        try:
            plan, sauvegarde = installer_local(dest, CIBLE_AG, appliquer=args.appliquer)
        except InstallationEchouee as exc:
            print(f"Échec : {exc}", file=sys.stderr)
            return 1
        print(f"{dest} :")
        if not any(plan.values()):
            print("  déjà conforme")
        for etat, rels in plan.items():
            for rel in rels:
                print(f"  {etat} : {rel}")
        if lien and any(plan.values()):
            if args.appliquer:
                print(f"{dest} était un lien vers {lien} ; lien retiré, cible intacte")
            else:
                print(f"{dest} est un lien vers {lien} : il sera retiré (cible intacte) et remplacé par un vrai dossier")
        if not args.appliquer:
            print("Aperçu seulement : rien n'est écrit. Relancer avec --appliquer.")
            return 0
        if sauvegarde:
            print(f"Sauvegarde : {sauvegarde}")
        if any(plan.values()):
            print(f"Plugin Antigravity installé : {dest}")
        return 0
    ecrits = generer(CIBLE_AG)
    print(f"Génération Antigravity terminée ({len(ecrits)} fichier(s) mis à jour dans {CIBLE_AG}).")
    ecrits_vibe = generer_vibe(CIBLE_VIBE)
    print(f"Génération Vibe terminée ({len(ecrits_vibe)} fichier(s) mis à jour dans {CIBLE_VIBE}).")
    ecrits_agents = generer_vibe_agents(CIBLE_VIBE_AGENTS)
    print(f"Génération des agents Vibe terminée ({len(ecrits_agents)} fichier(s) mis à jour dans {CIBLE_VIBE_AGENTS}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
