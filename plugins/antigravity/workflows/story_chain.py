"""Workflow Antigravity (run_workflow) : chaîne A1 (dev-story Helium -> second-avis Helium -> reviewer Opus via claude) ou R-AGY (100 % Antigravity).

Orchestration en Python pur (0 token LLM de coordination, un seul réveil du parent).
Args attendus :
  - story (str, requis) : objectif, contraintes, critères d'acceptation
  - worktree (str, requis) : chemin absolu d'un worktree Git HORS dépôt
  - base_branch (str, optionnel, défaut "master") : branche de base du diff
  - dev_model (str, optionnel, défaut "Gemini Helium (Medium)") : modèle de dev-story ("Gemini Helium (Medium)", "flash" ou "inherit")
  - avec_second_avis (bool JSON, optionnel, défaut True) : active la passe second-avis (Helium Medium) ; une chaîne est refusée
  - second_avis_model (str, optionnel, défaut "Gemini Helium (Medium)") : modèle de second-avis si activé
  - reviewer_harnais (str, optionnel, défaut "auto") : "auto" (claude Opus si présent sur PATH, sinon repli explicite antigravity), "claude" (exige claude CLI, chaîne A1), ou "antigravity" (100 % Antigravity, chaîne R-AGY)
  - reviewer_model (str, optionnel, défaut "inherit") : modèle de reviewer sous Antigravity (jamais "pro")
  - reviewer_claude_model (str, optionnel, défaut "opus") : modèle passé à lancer_role.py --harnais claude
  - reviewer_claude_effort (str, optionnel, défaut "medium") : effort passé à lancer_role.py --harnais claude
  - reviewer_time_limit (int, optionnel, défaut 1800) : délai max en secondes par passe de reviewer Claude (>= 60)
  - story_id (str, optionnel, défaut "story") : identifiant court passé à lancer_role.py --story
  - max_passes (int, optionnel, défaut 2, borné entre 1 et 3) : passes max de reviewer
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
reviewer_time_limit = max(60, int(args.get("reviewer_time_limit", 1800)))
story_id = re.sub(r"[^A-Za-z0-9._-]+", "-", str(args.get("story_id", "story"))).strip("-") or "story"
# Borné des deux côtés : max_passes=0 ne doit pas sauter la revue en journalisant « aucun Important restant ».
max_passes = max(1, min(int(args.get("max_passes", 2)), 3))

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
    m = re.search(rf"{cle}\s*[:=]\s*(\d+)", texte, re.IGNORECASE)
    return int(m.group(1)) if m else None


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
        "sha_final": {"type": "string"},
        "resume": {"type": "string"},
    },
    "required": ["important_corriges", "important_restants", "sha_final", "resume"],
}

phase("1. Développement (dev-story)")
dev = await agent(
    f"Worktree absolu : {worktree}\nBranche de base : {base_branch}\n\nStory :\n{story}",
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
            f"Worktree : {worktree}\nDiff à relire : git diff {base_branch}..HEAD (commit {dev['sha']}).\n"
            f"Story :\n{story}",
            schema=schema_avis,
            role="second-avis",
            type_name="second-avis",
            workspace="inherit",
            model=second_avis_model,
        )
        log("second-avis:", avis)
        liste_avis = "\n".join(f"- {c}" for c in avis.get("constats") or []) or "(aucun constat)"

    if harnais_effectif == "claude":
        phase(f"3. Revue et corrections (reviewer Claude {reviewer_claude_model}, chaîne A1)")
        log(f"reviewer_harnais={reviewer_harnais} -> claude ({reviewer_claude_model}/{reviewer_claude_effort}, chaîne A1)")
        lancer_role = _resoudre_lancer_role()
        base_sha = _git_stdout(worktree, "rev-parse", base_branch)
        sha_final = _git_stdout(worktree, "rev-parse", "HEAD")
        restants_final = 0
        with tempfile.TemporaryDirectory(prefix="cost-kit-rev-") as tmp_dir:
            tmp_path = Path(tmp_dir)
            for passe in range(1, max_passes + 1):
                head_avant = _git_stdout(worktree, "rev-parse", "HEAD")
                consigne_path = tmp_path / f"consigne-p{passe}.md"
                rapport_path = tmp_path / f"rapport-p{passe}.md"
                consigne_path.write_text(
                    f"Passe {passe}/{max_passes}. Worktree : {worktree}. Branche de base : {base_branch} ({base_sha}).\n"
                    f"Story :\n{story}\n\nConstats du second avis :\n{liste_avis}\n\n"
                    f"Écris ton rapport final (4 lignes au plus) dans le fichier : {rapport_path}\n"
                    "Termine ce rapport par ces deux lignes exactes :\n"
                    "IMPORTANT_CORRIGES: <entier>\n"
                    "IMPORTANT_RESTANTS: <entier>\n",
                    encoding="utf-8",
                )
                cmd = [
                    sys.executable,
                    str(lancer_role),
                    "--harnais", "claude",
                    "--role", "reviewer",
                    "--story", story_id,
                    "--worktree", worktree,
                    "--base", base_sha,
                    "--consigne", str(consigne_path),
                    "--rapport", str(rapport_path),
                    "--time-limit", str(reviewer_time_limit),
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
                sha_final = _git_stdout(worktree, "rev-parse", "HEAD")
                modifie = sha_final != head_avant
                corriges = _lire_entier(rapport_txt, "IMPORTANT_CORRIGES")
                restants = _lire_entier(rapport_txt, "IMPORTANT_RESTANTS")
                if corriges is None:
                    corriges = 1 if modifie else 0
                restants_final = restants if restants is not None else 0
                log(
                    f"reviewer passe {passe} (claude):",
                    {"important_corriges": corriges, "important_restants": restants_final, "sha_final": sha_final, "resume": rapport_txt},
                )
                # En chaîne A1, une passe qui n'a rien commité ou corrigé 0 Important clôt la revue ;
                # un correctif commité déclenche la passe suivante (jusqu'à max_passes) pour le vérifier.
                if not modifie or corriges == 0:
                    break
        if restants_final:
            log(
                f"Chaîne terminée avec {restants_final} constat(s) Important restant(s) : arbitrage requis, "
                "ne pas intégrer la branche. SHA final :",
                sha_final,
            )
        else:
            log("Chaîne terminée, aucun Important restant. SHA final :", sha_final)
    else:
        phase("3. Revue et corrections (reviewer Antigravity, chaîne R-AGY)")
        if reviewer_harnais == "auto":
            log("reviewer_harnais=auto -> antigravity (CLI 'claude' absente sur PATH, repli R-AGY)")
        revue = None
        for passe in range(1, max_passes + 1):
            revue = await agent(
                f"Passe {passe}/{max_passes}. Worktree : {worktree}. Branche de base : {base_branch}.\n"
                f"Story :\n{story}\n\nConstats du second avis :\n{liste_avis}",
                schema=schema_revue,
                role=f"reviewer passe {passe}",
                type_name="reviewer",
                workspace="inherit",
                model=reviewer_model,
            )
            log(f"reviewer passe {passe}:", revue)
            # Nouvelle passe seulement après correction d'un Important et s'il en reste.
            if revue["important_corriges"] == 0 or revue["important_restants"] == 0:
                break
        restants = revue["important_restants"] if revue else 0
        if restants:
            log(
                f"Chaîne terminée avec {restants} constat(s) Important restant(s) : arbitrage requis, "
                "ne pas intégrer la branche. SHA final :",
                revue["sha_final"],
            )
        else:
            log("Chaîne terminée, aucun Important restant. SHA final :", revue["sha_final"] if revue else dev["sha"])
