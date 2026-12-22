"""Relanceur d'un run autonome : nouvelle session `claude -p` seulement au-delà d'un seuil de contexte.

Usage : uv run --no-project python -I scripts/relancer_run.py [--projet DOSSIER] [--seuil 130000] [--a-sec] ...

Stdlib seulement ; réutilise ``mesurer_couts`` (lecture des transcriptions). Expérimental : docs/relancer-run.md.
Codes de sortie : 0 FINI, 1 usage, 2 ATTENTE_HUMAINE, 3 BLOQUE / ligne absente / limite atteinte, 4 erreur de la CLI.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

UTC = timezone.utc  # noqa: UP017 - datetime.UTC n'existe qu'à partir de Python 3.11

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mesurer_couts as mc

ETAT_DEFAUT = "_bmad-output/implementation-artifacts/run-autonome.md"
ENV_RACINE = "AGENT_COST_KIT_RACINE_TRANSCRIPTIONS"  # surcharge de ~/.claude/projects (tests)
MAX_DIVERGENCES = 2  # tours de suite servis par un autre modèle avant l'arrêt
CODES = {"FINI": 0, "ATTENTE_HUMAINE": 2, "BLOQUE": 3}
# Tolère la mise en forme Markdown courante (puce, citation, gras, code), « ETAT : » et « ETAT: FINI. » : un
# CONTINUER mal reconnu arrêterait le run (code 3), un FINI mal reconnu laisserait gagner une ligne antérieure.
MOTIF_ETAT = re.compile(
    r"^[\s>*_`#-]*[EÉ]TAT\s*:\s*[*_`]*\s*(CONTINUER|FINI|ATTENTE_HUMAINE|BLOQUE)(?![A-Za-z0-9_])[\s*_`.,;:—–-]*(.*)$",
    re.IGNORECASE,
)

REGLE_ARRET = (
    "Tu es lancé par scripts/relancer_run.py : ne t'arrête qu'en fin de vague, aucun agent en cours. "
    "Les agents d'une vague partent dans un même message (appels parallèles et bloquants), jamais en "
    "arrière-plan : en `claude -p`, une notification d'agent arrivée après la fin du tour est perdue."
)
FORMAT_ETAT = "ETAT: CONTINUER|FINI|ATTENTE_HUMAINE|BLOQUE — <raison courte>"
PROMPT_REPRISE = (
    "Relis le fichier d'état du run en entier ({etat}), en particulier la section `## Brief`. "
    "Reprends le run là où le journal s'arrête ; les règles du fichier d'état restent inchangées. "
    f"{REGLE_ARRET} Arrête-toi aussi dès qu'une décision revient à l'utilisateur. "
    "Avant de t'arrêter : réécris `## Brief`, journalise, commite l'état comme d'habitude (PR `chore/etat-run`), "
    f"puis termine par une seule ligne `{FORMAT_ETAT}`."
)
PROMPT_SUITE = f"Continue avec la vague suivante, mêmes règles d'arrêt, même ligne ETAT finale ({FORMAT_ETAT})."


def lire_etat(texte: str) -> tuple[str | None, str]:
    """Dernière ligne « ETAT: … » du résultat : (état, raison), ou (None, '') si absente."""
    trouve: tuple[str | None, str] = (None, "")
    for ligne in texte.splitlines():
        m = MOTIF_ETAT.match(ligne)
        if m:
            trouve = (m.group(1).upper(), m.group(2).strip().strip("*_` ").strip())
    return trouve


def commande(args, session: str, reprise: bool) -> list[str]:
    claude = args.claude
    base = [sys.executable, claude] if claude.lower().endswith(".py") else [claude]
    return [
        *base, "-p", "--model", args.modele, "--effort", args.effort, "--output-format", "json",
        "--max-budget-usd", str(args.budget_tour), "--permission-mode", args.permission_mode,
        "--resume" if reprise else "--session-id", session,
    ]


def pic_du_tour(dossier: Path, session: str, debut: datetime) -> int:
    """Pic de contexte de la session principale sur les seuls appels postérieurs à ``debut``."""
    chemin = dossier / f"{session}.jsonl"
    if not chemin.is_file():
        print(f"Avertissement : transcription introuvable ({chemin}) ; pic inconnu, compté 0 (pas de relance).", file=sys.stderr)
        return 0
    try:
        pics = [a["entree"] + a["lu"] + a["ecrit_5m"] + a["ecrit_1h"] for a in mc.appels(chemin) if mc.instant(a["ts"]) >= debut]
    except (OSError, ValueError) as e:
        print(f"Avertissement : transcription illisible ({chemin}) : {e} ; pic compté 0.", file=sys.stderr)
        return 0
    return max(pics, default=0)


def modele_servi(dossier: Path, session: str, debut: datetime) -> str | None:
    """Dernier ``message.model`` de la session principale depuis ``debut`` ; ``None`` si introuvable.

    ``<synthetic>`` (message écrit par Claude Code, sans appel) et lignes ``isSidechain`` (sous-agents) ignorés.
    """
    servi = None
    try:
        lignes = (dossier / f"{session}.jsonl").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:  # déjà signalé par pic_du_tour
        return None
    for ligne in lignes:
        try:
            entree = json.loads(ligne)
            message = entree.get("message") or {}
            modele = message.get("model")
            if (message.get("role") == "assistant" and entree.get("isSidechain") is not True
                    and isinstance(modele, str) and modele and modele != "<synthetic>"
                    and mc.instant(entree["timestamp"]) >= debut):
                servi = modele
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
    return servi


def modele_diverge(demande: str, servi: str | None) -> bool | None:
    """Vrai si ``servi`` n'est pas le modèle demandé (``[1m]``, date, ``-0`` et ``-latest`` ignorés).

    Un alias (``opus``) ne compare que la famille. ``None``, pas de décision : modèle introuvable, alias sans famille
    fixe (``default``, ``opusplan``) ou identifiant d'un autre fournisseur (``us.anthropic.claude-...``).
    """
    def nu(modele: str) -> str:
        return re.sub(r"-(0|latest)$", "", mc._modele_nu(modele.strip().lower()))

    voulu, obtenu = nu(demande), nu(servi or "")
    if not re.fullmatch(r"claude-[a-z0-9-]+", obtenu):
        return None
    if voulu and voulu == mc.famille(voulu):
        return mc.famille(obtenu) != voulu
    return voulu != obtenu if re.fullmatch(r"claude-[a-z0-9-]+", voulu) else None


def racine_par_defaut() -> Path:
    """AGENT_COST_KIT_RACINE_TRANSCRIPTIONS, sinon $CLAUDE_CONFIG_DIR/projects, sinon ~/.claude/projects."""
    if os.environ.get(ENV_RACINE):
        return Path(os.environ[ENV_RACINE])
    config = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(config) if config else Path.home() / ".claude") / "projects"


def principal(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Relanceur d'un run autonome : nouvelle session au-delà d'un seuil de contexte.")
    ap.add_argument("--projet", type=Path, default=Path("."))
    ap.add_argument("--etat", type=Path, default=Path(ETAT_DEFAUT), help="fichier d'état (relatif au projet)")
    ap.add_argument("--seuil", type=int, default=130_000, help="pic de contexte (tokens) au-delà duquel on ouvre une nouvelle session")
    ap.add_argument("--max-sessions", type=int, default=12)
    ap.add_argument("--max-tours", type=int, default=40)
    ap.add_argument("--modele", default="claude-opus-5-6", help="identifiant complet (Opus 5.6 demande Claude Code 2.1.354)")
    ap.add_argument("--effort", default="medium")
    ap.add_argument("--budget-tour", type=float, default=10.0, help="$ par tour (--max-budget-usd)")
    ap.add_argument("--permission-mode", default="acceptEdits")
    ap.add_argument("--claude", default=shutil.which("claude"), help="exécutable ; un .py est lancé par l'interpréteur courant (tests)")
    # Racine des transcriptions : sinon variable d'environnement AGENT_COST_KIT_RACINE_TRANSCRIPTIONS, sinon ~/.claude/projects.
    ap.add_argument("--racine", type=Path, default=None, help=argparse.SUPPRESS)
    ap.add_argument("--a-sec", action="store_true", help="affiche les commandes et la décision, n'appelle rien")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    projet = args.projet.resolve()
    etat = args.etat if args.etat.is_absolute() else projet / args.etat
    if not etat.is_file():
        print(f"Fichier d'état introuvable : {etat} (créez-le depuis modeles/run-autonome.md ou passez --etat).", file=sys.stderr)
        return 1
    if not args.a_sec and not args.claude:
        print("Exécutable `claude` introuvable : passez --claude.", file=sys.stderr)
        return 1
    args.claude = args.claude or "claude"
    racine = args.racine or racine_par_defaut()
    dossier = mc.dossier_transcriptions(projet, racine)
    prompt_reprise = PROMPT_REPRISE.format(etat=etat)

    if args.a_sec:
        session = str(uuid.uuid4())
        for titre, reprise, prompt in (("Nouvelle session", False, prompt_reprise), ("Reprise", True, PROMPT_SUITE)):
            print(f"{titre} : {' '.join(commande(args, session, reprise))}\n  prompt : {prompt}")
        print(f"Décision simulée : résultat « ETAT: CONTINUER », pic < {args.seuil} -> reprise ; pic >= {args.seuil} -> nouvelle session.")
        print("A sec : rien n'a été exécuté.")
        return 0

    journal = etat.parent / "relancer-run.jsonl"
    session = None
    cumul_session = 0.0
    pic_precedent = 0
    divergences, diverge = 0, False  # tours de suite servis par un autre modèle que --modele ; dernier tour concerné
    sessions = tours = relances = 0
    cout = 0.0
    final, raison, code = "BLOQUE", "", 3
    while True:
        nouvelle = session is None or pic_precedent >= args.seuil or diverge
        if tours >= args.max_tours:
            final, raison, code = "BLOQUE", f"--max-tours atteint ({args.max_tours})", 3
            break
        if nouvelle and sessions >= args.max_sessions:
            final, raison, code = "BLOQUE", f"--max-sessions atteint ({args.max_sessions})", 3
            break
        if nouvelle:
            if session is not None:
                relances += 1
            session, cumul_session = str(uuid.uuid4()), 0.0
            sessions += 1
        tours += 1
        debut = datetime.now(UTC)
        debut_local = datetime.now().astimezone().isoformat(timespec="seconds")
        try:
            proc = subprocess.run(  # aucun délai d'expiration : un tour peut durer des heures
                commande(args, session, not nouvelle),
                input=prompt_reprise if nouvelle else PROMPT_SUITE,
                capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=projet, check=False,
            )
        except OSError as e:  # exécutable disparu, droits : erreur de la CLI (code 4), tour journalisé
            proc = subprocess.CompletedProcess([], -1, "", f"lancement de claude impossible : {e}")
        sortie: dict = {}
        try:
            lu = json.loads(proc.stdout)
            sortie = lu if isinstance(lu, dict) else {}
        except ValueError:
            pass
        # total_cost_usd : supposé cumulé par session en --resume (à vérifier, docs/relancer-run.md). Absent (erreur
        # sans JSON) : coût inconnu, delta 0, cumul inchangé. En baisse : la CLI n'a compté que cet appel.
        try:
            cumule = float(sortie["total_cost_usd"])
        except (KeyError, TypeError, ValueError):
            cumule = None
        if cumule is None:
            cumule, delta = cumul_session, 0.0
        else:
            delta = cumule - cumul_session if cumule >= cumul_session else cumule
        cumul_session, cout = cumule, cout + delta
        pic_precedent = pic_du_tour(dossier, session, debut)
        erreur = proc.returncode != 0 or not sortie or bool(sortie.get("is_error")) or str(sortie.get("subtype", "")).startswith("error")
        if erreur:
            etat_lu, raison_lue = "ERREUR", str(sortie.get("result") or proc.stderr or "sortie illisible").strip()[:300]
        else:
            etat_lu, raison_lue = lire_etat(str(sortie.get("result") or ""))
            if etat_lu is None:
                etat_lu, raison_lue = "ABSENT", "ligne « ETAT: … » absente du résultat"
        servi = modele_servi(dossier, session, debut)
        alerte = ""
        diverge = modele_diverge(args.modele, servi)
        if diverge:
            divergences += 1
            alerte = f"modèle servi {servi} au lieu de {args.modele}"
            if etat_lu == "CONTINUER" and divergences >= MAX_DIVERGENCES:
                alerte += f" ; {divergences} tours de suite, arrêt du relanceur"
            elif etat_lu == "CONTINUER" and sessions < args.max_sessions and tours < args.max_tours:
                alerte += " ; nouvelle session au tour suivant"
            print(f"Alerte : {alerte}.", flush=True)
        elif diverge is False:  # None (modèle introuvable ou non reconnu) : pas de décision, le compte reste tel quel
            divergences = 0
        ligne = {
            "debut": debut_local, "fin": datetime.now().astimezone().isoformat(timespec="seconds"),
            "session": session, "mode": "nouvelle" if nouvelle else "reprise", "pic": pic_precedent,
            "cout_usd": cumule, "cout_delta_usd": round(delta, 6), "etat": etat_lu, "raison": raison_lue, "code": proc.returncode,
        }
        if alerte:
            ligne |= {"modele_servi": servi, "alerte": alerte}
        with journal.open("a", encoding="utf-8") as f:
            f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
        if etat_lu == "CONTINUER" and diverge and divergences >= MAX_DIVERGENCES:
            final, code = "BLOQUE", 3
            raison = (
                f"{divergences} tours de suite servis par un autre modèle que {args.modele} (dernier : {servi}) ; décision "
                "attendue : relancer avec --modele sur le modèle voulu, ou chercher la cause de la bascule"
            )
            break
        if etat_lu == "CONTINUER":
            continue
        final, raison = etat_lu, raison_lue
        code = 4 if etat_lu == "ERREUR" else CODES.get(etat_lu, 3)
        break

    print(f"Sessions : {sessions} ; tours : {tours} ; relances : {relances} ; coût : {cout:.2f} $")
    print(f"État final : {final}" + (f" — {raison}" if raison else "") + f" (code {code})")
    return code


if __name__ == "__main__":
    sys.exit(principal())
