"""Banc Phase 3 (run_workflow Antigravity 2.0) : fiabilité et coût de l'agent lookup par palier.

Préparation (dans un terminal) :
    uv run --no-project python bancs/lookup.py questions --depot . --src scripts --out ../bancs-lookup-ag

Exécution (dans une nouvelle conversation Antigravity 2.0 où agent-cost-kit est chargé) :
    run_workflow(
        ScriptPath="<chemin>/bancs/banc_lookup_antigravity.py",
        Args={"out": "<chemin>/bancs-lookup-ag", "modeles": ["flash_lite", "flash", "inherit"]},
        Description="Banc lookup Antigravity (flash_lite vs flash vs inherit)",
    )

Notation (dans un terminal) :
    uv run --no-project python bancs/lookup.py noter --out ../bancs-lookup-ag --modeles flash_lite flash inherit
"""

import json
import sys
from pathlib import Path

out_dir = Path(args["out"]).resolve()
modeles = list(args.get("modeles") or ["flash_lite", "flash", "inherit"])
type_name = str(args.get("type_name") or "lookup")
lot = max(1, int(args.get("lot", 5)))
brain = Path(args.get("brain") or (Path.home() / ".gemini" / "antigravity" / "brain"))

racine_kit = Path(WORKSPACES[0]).resolve()
sys.path.insert(0, str(racine_kit / "scripts"))
import mesurer_couts as mc

questions = json.loads((out_dir / "questions.json").read_text(encoding="utf-8"))
schema = {
    "type": "object",
    "properties": {"reponse": {"type": "string"}},
    "required": ["reponse"],
}


def _cout_conv(conv_id: str | None) -> float:
    if not conv_id:
        return 0.0
    liste = mc.appels_antigravity(brain / conv_id)
    return round(mc.couts(liste)["cout"], 6) if liste else 0.0


for modele in modeles:
    phase(f"Lookup — {modele} ({len(questions)} questions)")
    total_cout = 0.0
    for debut in range(0, len(questions), lot):
        tranche = list(enumerate(questions[debut : debut + lot], start=debut))
        agents = [
            (
                idx,
                agent(
                    f"Question #{idx} : {q['q']}\nRéponds dans le champ `reponse` de finish (10 lignes max, références chemin:ligne).",
                    schema=schema,
                    role=f"lookup q{idx} ({modele})",
                    type_name=type_name,
                    workspace="inherit",
                    model=modele,
                ),
            )
            for idx, q in tranche
        ]
        resultats = await parallel(agents, lambda item: item[1])
        for (idx, a), res in zip(agents, resultats):
            cout = _cout_conv(a.conversation_id)
            total_cout += cout
            (out_dir / f"r{idx}-{modele}.json").write_text(
                json.dumps(
                    {
                        "result": res.get("reponse", ""),
                        "conversation_id": a.conversation_id,
                        "total_cost_usd": cout,
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
    log(f"{modele} terminé : {len(questions)} réponses, coût total {total_cout:.4f} $")
