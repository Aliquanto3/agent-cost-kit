"""``branches.csv`` de ``mesurer_couts.py`` et ``cout_par_pr.py`` (story 2.6).

Fixtures : faux sous-agents dont le coût vient d'un seul appel Opus 5.5 (50 000 tokens de sortie = 1 $), chacun sur
une branche donnée par ``gitBranch``. Les PR sont un JSON enregistré (``--hors-ligne``), sans appel à ``gh``.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import cout_par_pr as cpp
import mesurer_couts as mc
from test_bilan_tokens import ligne

DEPOT = Path("C:/depot/projetC") if sys.platform == "win32" else Path("/depot/projetC")
JOUR = "2026-12-10"
SANS_CHAMP = object()


def entree(ts: str, mid: str, cout: float, branche) -> str:
    texte = ligne(ts, mid, "claude-opus-5-5", texte="x", input_tokens=0, cache_read_input_tokens=0,
                  output_tokens=round(cout * 50000))
    if branche is SANS_CHAMP:
        return texte
    obj = json.loads(texte)
    obj["gitBranch"] = branche
    return json.dumps(obj)


def faux_projet(tmp_path: Path, agents: list[tuple[str, float, object]]) -> Path:
    """agents : (type, coût en $, gitBranch ou SANS_CHAMP). Une session par agent. Rend la racine `projects`."""
    racine = tmp_path / "projects"
    dossier = mc.dossier_transcriptions(DEPOT, racine)
    for i, (type_agent, cout, branche) in enumerate(agents):
        session = f"sess{i:04d}"
        sous = dossier / session / "subagents"
        sous.mkdir(parents=True)
        (dossier / f"{session}.jsonl").write_text(
            entree(f"{JOUR}T11:55:00Z", f"m-{i}-0", 0, "master") + "\n", encoding="utf-8"
        )
        fichier = sous / f"agent-ag{i:06d}"
        fichier.with_suffix(".jsonl").write_text(
            entree(f"{JOUR}T12:00:00Z", f"m-{i}-1", cout, branche) + "\n", encoding="utf-8"
        )
        fichier.with_suffix(".meta.json").write_text(
            json.dumps({"agentType": type_agent, "description": f"a{i}", "spawnDepth": 1}), encoding="utf-8"
        )
    return racine


def mesurer(racine: Path, out: Path) -> None:
    assert mc.main(["--projet", str(DEPOT), "--racine", str(racine), "--out", str(out)]) == 0


def pr(numero: int, branche: str, etat: str, merge: bool = False, cree: str = "2026-12-09T08:00:00Z") -> dict:
    return {"number": numero, "headRefName": branche, "state": etat, "createdAt": cree,
            "mergedAt": "2026-12-11T08:00:00Z" if merge else None, "title": f"Story {numero}"}


def test_branches_csv_et_sans_branche(tmp_path):
    racine = faux_projet(tmp_path, [
        ("dev-story", 1.0, "feat/a"),
        ("dev-story", 1.0, SANS_CHAMP),
        ("dev-story", 1.0, "HEAD"),
    ])
    out = tmp_path / "out"
    mesurer(racine, out)
    with (out / "branches.csv").open(encoding="utf-8", newline="") as f:
        lignes = list(csv.DictReader(f))
    assert list(lignes[0]) == ["session", "agent", "branche"]
    assert sorted(l["branche"] for l in lignes) == ["", "", "feat/a", "master", "master", "master"]
    # agents.csv, lui, garde ses colonnes d'origine (sortie figée).
    with (out / "agents.csv").open(encoding="utf-8", newline="") as f:
        assert next(csv.reader(f)) == mc.ENTETES_AGENTS
    prs = tmp_path / "prs.json"
    prs.write_text("[]", encoding="utf-8")
    assert cpp.main([str(out), "--hors-ligne", str(prs)]) == 0
    res = json.loads((out / "cout_par_pr.json").read_text(encoding="utf-8"))
    assert res["sans_branche"] == {"agents": 2, "cout_usd": 2.0}
    assert res["synthese"]["sans PR"]["branches"] == 1
    assert res["synthese"]["sans PR"]["cout_usd"] == 1.0


def test_trois_branches_et_part_abandonnee(tmp_path):
    racine = faux_projet(tmp_path, [
        ("dev-story", 3.0, "feat/fusionnee"),
        ("reviewer", 1.0, "feat/fusionnee"),
        ("dev-story", 1.25, "feat/abandonnee"),
        ("dev-story", 2.0, "feat/sans-pr"),
    ])
    out = tmp_path / "out"
    mesurer(racine, out)
    prs = tmp_path / "prs.json"
    prs.write_text(json.dumps([
        pr(1, "feat/fusionnee", "MERGED", merge=True),
        pr(2, "feat/abandonnee", "CLOSED"),
        pr(3, "feat/autre", "OPEN"),
    ]), encoding="utf-8")
    assert cpp.main([str(out), "--hors-ligne", str(prs)]) == 0
    res = json.loads((out / "cout_par_pr.json").read_text(encoding="utf-8"))
    s = res["synthese"]
    assert s["fusionné"] == {"prs": 1, "agents": 2, "cout_usd": 4.0}
    assert s["abandonné"] == {"prs": 1, "agents": 1, "cout_usd": 1.25}
    assert s["en cours"] == {"prs": 0, "agents": 0, "cout_usd": 0.0}
    assert (s["sans PR"]["branches"], s["sans PR"]["cout_usd"]) == (1, 2.0)
    assert res["part_abandonnee"] == round(1.25 / 5.25, 4) == 0.2381
    fusionnee = next(p for p in res["prs"] if p["numero"] == 1)
    assert (fusionnee["etat"], fusionnee["agents"], fusionnee["passes_revue"]) == ("fusionné", 2, 1)
    md = (out / "cout_par_pr.md").read_text(encoding="utf-8")
    assert "Part abandonnée : 23.8 % (abandonné / (fusionné + abandonné) = 1.25 / 5.25 $)." in md.replace("23.8%", "23.8 %")
    assert "| #1 | Story 1 | 4.00 | 2 | 1 |" in md
    assert "Limite de" not in md


def test_branche_principale_hors_fusionne_et_abandonne(tmp_path):
    racine = faux_projet(tmp_path, [
        ("dev-story", 4.0, "master"),
        ("dev-story", 6.0, "main"),
        ("dev-story", 1.0, "feat/a"),
    ])
    out = tmp_path / "out"
    mesurer(racine, out)
    prs = tmp_path / "prs.json"
    # Même si une PR portait master comme branche source, elle ne compte pas.
    prs.write_text(json.dumps([pr(1, "feat/a", "MERGED", merge=True), pr(9, "master", "CLOSED")]), encoding="utf-8")
    assert cpp.main([str(out), "--hors-ligne", str(prs)]) == 0
    res = json.loads((out / "cout_par_pr.json").read_text(encoding="utf-8"))
    assert res["synthese"]["fusionné"]["cout_usd"] == 1.0
    assert res["synthese"]["abandonné"]["cout_usd"] == 0.0
    assert res["part_abandonnee"] == 0.0
    # 4 $ + 6 $, plus les trois sessions principales (coût nul) sur master.
    assert res["orchestration_hors_story"] == {"agents": 5, "cout_usd": 10.0}


def test_limite_de_mille_pr_signalee(tmp_path):
    racine = faux_projet(tmp_path, [("dev-story", 1.0, "feat/a")])
    out = tmp_path / "out"
    mesurer(racine, out)
    prs = tmp_path / "prs.json"
    prs.write_text(json.dumps([pr(n, f"feat/x{n}", "MERGED", merge=True) for n in range(1, 1001)]), encoding="utf-8")
    assert cpp.main([str(out), "--hors-ligne", str(prs)]) == 0
    assert json.loads((out / "cout_par_pr.json").read_text(encoding="utf-8"))["limite_atteinte"] is True
    assert "Limite de 1000 PR atteinte" in (out / "cout_par_pr.md").read_text(encoding="utf-8")
    prs.write_text(json.dumps([pr(n, f"feat/x{n}", "MERGED", merge=True) for n in range(1, 1000)]), encoding="utf-8")
    assert cpp.main([str(out), "--hors-ligne", str(prs)]) == 0
    assert json.loads((out / "cout_par_pr.json").read_text(encoding="utf-8"))["limite_atteinte"] is False


def test_branche_reutilisee_par_deux_pr():
    anciennes = pr(1, "feat/a", "CLOSED", cree="2026-12-01T08:00:00Z")
    recente = pr(2, "feat/a", "MERGED", merge=True, cree="2026-12-08T08:00:00Z")
    assert cpp.choisir_pr([anciennes, recente], "2026-12-10")["number"] == 2
    assert cpp.choisir_pr([anciennes, recente], "2026-12-05")["number"] == 1
    # Aucune PR n'existait au premier appel : la plus ancienne.
    assert cpp.choisir_pr([anciennes, recente], "2026-11-20")["number"] == 1


def test_fichiers_absents_et_json_invalide(tmp_path, capsys):
    assert cpp.main([str(tmp_path)]) == 1
    assert "agents.csv absent" in capsys.readouterr().err
    (tmp_path / "agents.csv").write_text("session,agent\n", encoding="utf-8")
    (tmp_path / "branches.csv").write_text("session,agent,branche\n", encoding="utf-8")
    faux = tmp_path / "faux.json"
    faux.write_text("{}", encoding="utf-8")
    assert cpp.main([str(tmp_path), "--hors-ligne", str(faux)]) == 2
    assert "PR illisibles" in capsys.readouterr().err


def test_session_principale_hors_pr_quelle_que_soit_sa_branche():
    # Revue passe 1 : la session principale sur une branche de story ne doit pas gonfler sa PR.
    agents = [
        {"session": "s1", "agent": "MAIN", "type": "MAIN", "jour": JOUR, "cout_usd": "50"},
        {"session": "s1", "agent": "ag1", "type": "dev-story", "jour": JOUR, "cout_usd": "2"},
    ]
    branches = [{"session": "s1", "agent": "MAIN", "branche": "feat/a"},
                {"session": "s1", "agent": "ag1", "branche": "feat/a"}]
    res = cpp.calculer(agents, branches, [pr(1, "feat/a", "MERGED", merge=True)])
    assert res["synthese"]["fusionné"] == {"prs": 1, "agents": 1, "cout_usd": 2.0}
    assert res["orchestration_hors_story"] == {"agents": 1, "cout_usd": 50.0}


def test_appel_gh_unique_et_depot_explicite(monkeypatch, tmp_path):
    appels = []

    class Resultat:
        returncode, stdout, stderr = 0, json.dumps([pr(3, "feat/a", "OPEN")]), ""

    def faux_run(commande, **kwargs):
        appels.append(commande)
        return Resultat()

    monkeypatch.setattr(cpp.subprocess, "run", faux_run)
    assert cpp.charger_prs(None, "proprio/depot")[0]["number"] == 3
    assert cpp.charger_prs(None)[0]["number"] == 3
    assert appels == [
        ["gh", "pr", "list", "--state", "all", "--limit", "1000", "--json",
         "number,headRefName,state,mergedAt,createdAt,title", "--repo", "proprio/depot"],
        ["gh", "pr", "list", "--state", "all", "--limit", "1000", "--json",
         "number,headRefName,state,mergedAt,createdAt,title"],
    ]


def test_gh_absent_et_numero_invalide(monkeypatch, tmp_path, capsys):
    (tmp_path / "agents.csv").write_text("session,agent\n", encoding="utf-8")
    (tmp_path / "branches.csv").write_text("session,agent,branche\n", encoding="utf-8")

    def absent(commande, **kwargs):
        raise FileNotFoundError(2, "introuvable")

    monkeypatch.setattr(cpp.subprocess, "run", absent)
    assert cpp.main([str(tmp_path)]) == 2
    assert "`gh` introuvable" in capsys.readouterr().err
    faux = tmp_path / "prs.json"
    faux.write_text(json.dumps([{"number": "abc", "headRefName": "feat/a"}]), encoding="utf-8")
    assert cpp.main([str(tmp_path), "--hors-ligne", str(faux)]) == 2
    assert "PR sans numéro entier" in capsys.readouterr().err
