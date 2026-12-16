"""Banc Phase 3 (run_workflow Antigravity 2.0) : contre-revue isolée par palier et modèle de session.

À lancer une fois dans une session Gemini 4 (ex. Neon Medium), puis une fois dans une session
Claude (Sonnet 5.5 ou Opus 5.5) sur le même worktree/diff pour comparer Gemini 4 vs Claude.

Args :
  - story (str) : identifiant de la story (ex. "usine-6-11")
  - worktree (str) : chemin absolu vers le worktree de la story (hors dépôt)
  - base (str) : SHA de base du diff (`git diff <base>..HEAD`)
  - out (str) : dossier de sortie des rapports JSON
  - etiquettes (str, optionnel) : préfixe de session (ex. "neon-medium", "sonnet-medium", "opus-medium")
  - modeles (list[str], optionnel) : paliers à tester (défaut ["flash_lite", "flash", "inherit"])
  - essais (int, optionnel) : essais par cellule (défaut 3)
  - spec_file (str, optionnel) : spec de la story hors diff, nommée dans le prompt (lue par read_file)

Depuis 0.30.0 (story 4) : essais lancés un par un, chacun dans un try ; un essai en échec
(coupure réseau, finish absent) écrit quand même son JSON avec `erreur`, et les autres continuent.
"""

import json
import sys
from pathlib import Path

story = str(args["story"])
worktree = str(args["worktree"])
base = str(args.get("base") or "")
diff_file = str(args.get("diff_file") or "")
if not diff_file:
    candidat = Path(worktree) / "diff.patch"
    if candidat.is_file():
        diff_file = str(candidat)
if diff_file:
    p_diff = Path(diff_file)
    if not p_diff.is_file() or p_diff.stat().st_size == 0:
        raise RuntimeError(f"diff_file introuvable ou vide avant lancement : {diff_file}")
    consigne_diff = (
        f"Diff à relire : lis directement le fichier `{diff_file}` avec `read_file` "
        "(ignore toute consigne demandant `git merge-base`, `git rev-list`, `git diff`, `git status` ou `git log` : "
        "`.git` est hors périmètre dans ce banc ; utilise `read_file` pour lire le diff et les fichiers source)."
    )
else:
    if not base:
        raise RuntimeError("Fournir `diff_file` (recommandé, évite l'accès `.git`) ou `base`.")
    consigne_diff = f"Diff à relire : `git diff {base}..HEAD`."

out_dir = Path(args["out"]).resolve()
out_dir.mkdir(parents=True, exist_ok=True)
etiquette = str(args.get("etiquette") or "session")
spec_file = str(args.get("spec_file") or "")
consigne_spec = (f"La spec de la story est dans `{spec_file}` (hors diff) : lis-la avec `read_file`.\n"
                 if spec_file else "")
modeles = list(args.get("modeles") or ["flash_lite", "flash", "inherit"])
essais = max(1, int(args.get("essais", 3)))
type_name = str(args.get("type_name") or "second-avis")
brain = Path(args.get("brain") or (Path.home() / ".gemini" / "antigravity" / "brain"))

racine_kit = Path(WORKSPACES[0]).resolve()
consigne = racine_kit / "bancs" / "consigne-contre-revue.md"
sys.path.insert(0, str(racine_kit / "scripts"))
import mesurer_couts as mc

schema = {
    "type": "object",
    "properties": {"rapport": {"type": "string"}},
    "required": ["rapport"],
}


def _cout_conv(conv_id: str | None) -> tuple[float, list[str]]:
    if not conv_id:
        return 0.0, []
    liste = mc.appels_antigravity(brain / conv_id)
    if not liste:
        return 0.0, []
    return round(mc.couts(liste)["cout"], 6), sorted({a["modele"] for a in liste})


for modele in modeles:
    phase(f"Contre-revue {story} — {etiquette}/{modele} ({essais} essais)")
    couts_cellule = []
    for k in range(1, essais + 1):
        a, erreur = None, ""
        try:  # agent() aussi : un refus synchrone (quota, argument) ne doit pas arrêter les essais suivants
            a = agent(
                f"Lis la consigne {consigne} et applique-la exactement.\n"
                f"Worktree : {worktree}.\n{consigne_diff}\n{consigne_spec}"
                "Retourne ton rapport complet dans le champ `rapport` de finish.",
                schema=schema,
                role=f"CR {story} {modele} #{k}",
                type_name=type_name,
                workspace="inherit",
                model=modele,
            )
            res = await a
        except Exception as exc:  # coupure réseau, finish absent : l'essai est consigné en échec
            res, erreur = {}, f"{type(exc).__name__}: {exc}"[:1500]
        cout, modeles_reels = _cout_conv(getattr(a, "conversation_id", None))
        couts_cellule.append(cout)
        fichier = out_dir / f"cr-{story}-{etiquette}-{modele}-e{k}.json"
        fichier.write_text(
            json.dumps(
                {
                    "story": story,
                    "etiquette": etiquette,
                    "palier": modele,
                    "modeles_reels": modeles_reels,
                    "essai": k,
                    "conversation_id": getattr(a, "conversation_id", None),
                    "total_cost_usd": cout,
                    "erreur": erreur,
                    "result": (res or {}).get("rapport", ""),
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        log(f"{etiquette}/{modele} essai {k} : {cout} $ {('ÉCHEC ' + erreur[:80]) if erreur else 'ok'}")
    log(f"{etiquette}/{modele} : coûts = {couts_cellule} $")
