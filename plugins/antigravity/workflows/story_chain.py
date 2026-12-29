"""Workflow Antigravity (run_workflow) : chaîne A1 (dev-story Helium -> second-avis Helium -> reviewer Opus via claude) ou R-AGY (100 % Antigravity).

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
    m = re.search(rf"(?:^|[\r\n])\s*(?:[-*]\s+)?[*_`]*{cle}[*_`]*\s*[:=]\s*[*_`]*\s*(\d+)", texte, re.IGNORECASE)
    return int(m.group(1)) if m else None


def _lire_booleen(texte: str, cle: str):
    m = re.search(
        rf"(?:^|[\r\n])\s*(?:[-*]\s+)?[*_`]*{cle}[*_`]*\s*[:=]\s*[*_`]*\s*(oui|non|yes|no|true|false)\b",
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
    f"Worktree absolu : {_wt_path}\nBranche de base : {base_branch}\n\nStory :\n{story}",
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
            f"Worktree : {_wt_path}\nDiff à relire : git diff {base_branch}..HEAD (commit {dev['sha']}).\n"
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
                        f"Passe 1/{max_passes}. Worktree : {_wt_path}. Branche de base : {base_branch} ({_base_sha}).\n"
                        f"Diff à relire : git diff {_base_sha}..HEAD.\n"
                        f"Story :\n{story}\n\nConstats du second avis :\n{liste_avis}\n\n"
                    )
                else:
                    bloc_diff = (
                        f"Passe {passe}/{max_passes} (vérification du correctif de la passe {passe - 1} uniquement).\n"
                        f"Worktree : {_wt_path}. Branche de base : {base_branch} ({_base_sha}).\n"
                        f"Diff à relire : git diff {diff_ref}..HEAD (correctif précédent uniquement, ne rouvre pas toute la story).\n"
                        f"Rapport de la passe {passe - 1} :\n{rapport_precedent or '(vide)'}\n\n"
                    )
                    if exiger_statut_restants:
                        bloc_diff += (
                            f"La passe précédente laissait {restants_en_suspens} constat(s) Important restant(s). "
                            "Statue explicitement sur chacun d'eux dans ton rapport et ajoute la ligne exacte :\n"
                            "RESTANTS_PRECEDENTS_LEVES: oui (uniquement si tous sont résolus ou écartés avec preuve) ou non\n\n"
                        )
                    bloc_diff += f"Story :\n{story}\n\n"
                consigne_path.write_text(
                    bloc_diff
                    + f"Écris ton rapport final (4 lignes au plus) dans le fichier : {rapport_path}\n"
                    + "Termine ce rapport par ces deux lignes exactes :\n"
                    + "IMPORTANT_CORRIGES: <entier>\n"
                    + "IMPORTANT_RESTANTS: <entier>\n"
                    + ("RESTANTS_PRECEDENTS_LEVES: <oui|non>\n" if exiger_statut_restants else ""),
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
                    f"Passe 1/{max_passes}. Worktree : {_wt_path}. Branche de base : {base_branch} ({_base_sha}).\n"
                    f"Diff à relire : git diff {_base_sha}..HEAD.\n"
                    f"Story :\n{story}\n\nConstats du second avis :\n{liste_avis}"
                )
            else:
                prompt_rev = (
                    f"Passe {passe}/{max_passes} (vérification du correctif de la passe {passe - 1} uniquement).\n"
                    f"Worktree : {_wt_path}. Diff à relire : git diff {diff_ref}..HEAD.\n"
                    f"Rapport de la passe {passe - 1} :\n{rapport_precedent or '(vide)'}\n"
                )
                if exiger_statut_restants:
                    prompt_rev += (
                        f"La passe précédente laissait {restants_en_suspens} constat(s) Important restant(s) : "
                        "statue sur chacun d'eux et mets restants_precedents_leves=true uniquement s'ils sont tous levés.\n"
                    )
                prompt_rev += f"Story :\n{story}"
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
