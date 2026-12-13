"""Workflow Antigravity (run_workflow) : chaîne dev-story -> reviewer (second-avis optionnel sous Antigravity, désactivé par défaut, provisoire).

Orchestration en Python pur (0 token LLM de coordination, un seul réveil du parent).
Args attendus :
  - story (str, requis) : objectif, contraintes, critères d'acceptation
  - worktree (str, requis) : chemin absolu d'un worktree Git HORS dépôt
  - base_branch (str, optionnel, défaut "master") : branche de base du diff
  - dev_model (str, optionnel, défaut "flash") : palier de dev-story ("flash" ou "inherit")
  - avec_second_avis (bool JSON, optionnel, défaut False) : active la passe second-avis (désactivée par défaut sous Antigravity, provisoire) ; une chaîne est refusée
  - second_avis_model (str, optionnel, défaut "flash") : palier de second-avis si activé
  - reviewer_model (str, optionnel, défaut "inherit") : palier de reviewer (jamais "pro")
  - max_passes (int, optionnel, défaut 2, borné entre 1 et 3) : passes max de reviewer
"""

story = args["story"]
worktree = args["worktree"]
base_branch = args.get("base_branch", "master")
dev_model = args.get("dev_model", "flash")
avec_second_avis = args.get("avec_second_avis", False)
if not isinstance(avec_second_avis, bool):
    raise ValueError("avec_second_avis doit être un booléen JSON (true ou false), pas une chaîne")
second_avis_model = args.get("second_avis_model", "flash")
reviewer_model = args.get("reviewer_model", "inherit")
# Borné des deux côtés : max_passes=0 ne doit pas sauter la revue en journalisant « aucun Important restant ».
max_passes = max(1, min(int(args.get("max_passes", 2)), 3))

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

    phase("3. Revue et corrections (reviewer)")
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
