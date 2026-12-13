"""``mesurer_couts.py --agent <nom>`` (story 1.1) : filtre par type d'agent, sorties agents.csv/arbres.csv/resume.md.

Fixture : deux arbres dans de fausses transcriptions Claude Code — story1 (``dev-story`` racine,
``reviewer`` enfant) et story2 (``lookup`` seul). La non-régression sans ``--agent`` se compare à une
référence figée (`fixtures/mesurer-agent/sans-agent/`), générée depuis ``origin/master`` (avant la
story) sur cette même fixture.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import mesurer_couts as mc
from test_bilan_tokens import ligne

DEPOT = Path("C:/depot/projetA") if sys.platform == "win32" else Path("/depot/projetA")


def transcriptions(tmp_path: Path) -> Path:
    """Racine ~/.claude/projects factice : deux sessions, trois sous-agents (deux arbres)."""
    racine = tmp_path / "projects"
    dossier = mc.dossier_transcriptions(DEPOT, racine)
    (dossier / "story1" / "subagents").mkdir(parents=True)
    (dossier / "story2" / "subagents").mkdir(parents=True)

    (dossier / "story1.jsonl").write_text(
        ligne("2026-10-01T10:00:00Z", "m-s1-1", "claude-opus-5-5",
              input_tokens=1000, cache_read_input_tokens=2000, output_tokens=100) + "\n",
        encoding="utf-8",
    )
    (dossier / "story2.jsonl").write_text(
        ligne("2026-10-02T10:00:00Z", "m-s2-1", "claude-opus-5-5",
              input_tokens=800, cache_read_input_tokens=1500, output_tokens=60) + "\n",
        encoding="utf-8",
    )

    def sous_agent(session: str, fichier: str, meta: dict, lignes: list[str]) -> None:
        (dossier / session / "subagents" / fichier).with_suffix(".jsonl").write_text(
            "\n".join(lignes) + "\n", encoding="utf-8"
        )
        (dossier / session / "subagents" / fichier).with_suffix(".meta.json").write_text(
            json.dumps(meta), encoding="utf-8"
        )

    sous_agent(
        "story1", "agent-aaaadev1",
        {"agentType": "dev-story", "description": "story 1 dev", "spawnDepth": 1},
        [
            ligne("2026-10-01T10:05:00Z", "m-dev-1", "claude-sonnet-5-5",
                  input_tokens=3000, cache_creation_input_tokens=500, cache_read_input_tokens=8000, output_tokens=120),
            ligne("2026-10-01T10:20:00Z", "m-dev-2", "claude-sonnet-5-5",
                  input_tokens=1500, cache_read_input_tokens=11000, output_tokens=200),
        ],
    )
    sous_agent(
        "story1", "agent-aaaarvwr",
        {"agentType": "reviewer", "description": "story 1 review", "spawnDepth": 2, "parentAgentId": "aaaadev1"},
        [
            ligne("2026-10-01T10:30:00Z", "m-rev-1", "claude-opus-5-5",
                  input_tokens=2000, cache_read_input_tokens=20000, output_tokens=90),
        ],
    )
    sous_agent(
        "story2", "agent-aaaalook",
        {"agentType": "lookup", "description": "story 2 lookup", "spawnDepth": 1},
        [
            ligne("2026-10-02T10:05:00Z", "m-look-1", "claude-haiku-5-5",
                  input_tokens=500, cache_read_input_tokens=3000, output_tokens=40),
        ],
    )
    return racine


def lancer(monkeypatch, racine: Path, out: Path, *extra: str) -> int:
    monkeypatch.setattr(
        sys, "argv",
        ["mesurer_couts.py", "--projet", str(DEPOT), "--racine", str(racine), "--out", str(out), *extra],
    )
    return mc.main()


def lignes_csv(chemin: Path) -> tuple[list[str], list[dict]]:
    texte = chemin.read_text(encoding="utf-8")
    lignes_texte = texte.splitlines()
    with chemin.open(encoding="utf-8", newline="") as f:
        return lignes_texte, list(csv.DictReader(f))


@pytest.fixture
def racine(tmp_path, monkeypatch):
    racine = transcriptions(tmp_path)
    out_ref = tmp_path / "out-ref"
    assert lancer(monkeypatch, racine, out_ref) == 0
    return racine, out_ref


def test_sans_agent_tous_les_agents_et_deux_arbres(racine):
    _, out_ref = racine
    _, agents = lignes_csv(out_ref / "agents.csv")
    assert sorted(l["type"] for l in agents) == ["MAIN", "MAIN", "dev-story", "lookup", "reviewer"]
    _, arbres = lignes_csv(out_ref / "arbres.csv")
    assert len(arbres) == 2
    # Chaque arbre coûte la somme de tous ses membres.
    par_racine = {a["racine"]: float(a["cout_usd"]) for a in arbres}
    couts = {l["agent"]: float(l["cout_usd"]) for l in agents}
    assert par_racine["aaaadev1"] == pytest.approx(couts["aaaadev1"] + couts["aaaarvwr"], abs=1e-3)
    assert par_racine["aaaalook"] == pytest.approx(couts["aaaalook"], abs=1e-3)
    resume = (out_ref / "resume.md").read_text(encoding="utf-8")
    assert "par story" not in resume


def test_agent_dev_story(racine, tmp_path, monkeypatch):
    racine, out_ref = racine
    out = tmp_path / "out-agent"
    assert lancer(monkeypatch, racine, out, "--agent", "dev-story") == 0
    entetes_ref, _ = lignes_csv(out_ref / "agents.csv")
    entetes, agents = lignes_csv(out / "agents.csv")
    assert entetes[0] == entetes_ref[0]  # même en-tête que sans --agent
    assert len(agents) == 1 and agents[0]["type"] == "dev-story"
    _, arbres = lignes_csv(out / "arbres.csv")
    assert len(arbres) == 1
    # cout_usd de l'arbre = coût du seul agent retenu (dev-story), pas dev-story + reviewer.
    assert float(arbres[0]["cout_usd"]) == pytest.approx(float(agents[0]["cout_usd"]), abs=1e-3)
    resume = (out / "resume.md").read_text(encoding="utf-8")
    assert "## Agent `dev-story` par story" in resume
    assert "| Arbres | Coût médian | Coût P90 | Appels médians |" in resume
    assert "| 1 |" in resume  # un seul arbre retenu


def test_agent_insensible_a_la_casse(racine, tmp_path, monkeypatch):
    racine, _ = racine
    out1, out2 = tmp_path / "out-1", tmp_path / "out-2"
    assert lancer(monkeypatch, racine, out1, "--agent", "dev-story") == 0
    assert lancer(monkeypatch, racine, out2, "--agent", "DEV-Story") == 0
    assert (out1 / "agents.csv").read_bytes() == (out2 / "agents.csv").read_bytes()
    assert (out1 / "arbres.csv").read_bytes() == (out2 / "arbres.csv").read_bytes()


def test_agent_inconnu_sortie_propre_code_zero(racine, tmp_path, monkeypatch):
    racine, out_ref = racine
    out = tmp_path / "out-inconnu"
    assert lancer(monkeypatch, racine, out, "--agent", "inconnu") == 0
    entetes_ref, _ = lignes_csv(out_ref / "agents.csv")
    texte = (out / "agents.csv").read_text(encoding="utf-8")
    assert texte.splitlines() == entetes_ref[:1]  # en-tête seul
    assert not (out / "arbres.csv").exists()
    resume = (out / "resume.md").read_text(encoding="utf-8")
    assert "aucun agent de type `inconnu`" in resume.lower()


def test_agent_cumulable_avec_filtre(racine, tmp_path, monkeypatch):
    racine, _ = racine
    out = tmp_path / "out-cumul"
    # --filtre exclut la description du dev-story : les deux filtres s'appliquent, aucun agent retenu.
    assert lancer(monkeypatch, racine, out, "--agent", "dev-story", "--filtre", "zzz") == 0
    _, agents = lignes_csv(out / "agents.csv")
    assert agents == []
    # --filtre qui laisse passer le dev-story : un seul agent retenu.
    out2 = tmp_path / "out-cumul2"
    assert lancer(monkeypatch, racine, out2, "--agent", "dev-story", "--filtre", "story 1 dev") == 0
    _, agents2 = lignes_csv(out2 / "agents.csv")
    assert [l["type"] for l in agents2] == ["dev-story"]


REFERENCE_SANS_AGENT = Path(__file__).parent / "fixtures" / "mesurer-agent" / "sans-agent"


def _octets(chemin: Path) -> bytes:
    # Octet près, nez de ligne normalisés : `write_text` suit os.linesep (CRLF Windows, LF Linux), le csv non.
    return chemin.read_bytes().replace(b"\r\n", b"\n")


def test_sans_agent_sorties_identiques_a_avant_la_story(racine, tmp_path, monkeypatch):
    # Critère 3 : sans --agent, les trois sorties sont identiques à l'octet près à celles d'avant la
    # story — référence figée, générée depuis origin/master sur cette même fixture (et non deux
    # exécutions du code de la story, qui ne prouveraient pas la non-régression).
    racine, _ = racine
    out = tmp_path / "out-sans-agent"
    assert lancer(monkeypatch, racine, out) == 0
    for nom in ("agents.csv", "arbres.csv", "resume.md"):
        assert _octets(out / nom) == _octets(REFERENCE_SANS_AGENT / nom), nom


def test_agent_part_racine_vide_quand_la_racine_est_ecartee(racine, tmp_path, monkeypatch):
    # Revue, medium : avec --agent, la racine de l'arbre peut être écartée des membres (dev-story ici).
    # Sa part du coût des seuls agents retenus n'a alors aucun sens et dépasserait 100 %.
    racine, _ = racine
    dossier = mc.dossier_transcriptions(DEPOT, racine)
    (dossier / "story1" / "subagents" / "agent-aaaarvw2.jsonl").write_text(
        ligne("2026-10-01T10:45:00Z", "m-rev-2", "claude-opus-5-5",
              input_tokens=1500, cache_read_input_tokens=15000, output_tokens=70) + "\n",
        encoding="utf-8",
    )
    (dossier / "story1" / "subagents" / "agent-aaaarvw2.meta.json").write_text(
        json.dumps({"agentType": "reviewer", "description": "story 1 review 2", "spawnDepth": 2,
                    "parentAgentId": "aaaadev1"}),
        encoding="utf-8",
    )
    out = tmp_path / "out-deux-revues"
    assert lancer(monkeypatch, racine, out, "--agent", "reviewer") == 0
    _, arbres = lignes_csv(out / "arbres.csv")
    assert len(arbres) == 1 and arbres[0]["agents"] == "2"  # deux reviewers retenus, dev-story écarté
    assert arbres[0]["part_racine"] == ""

    # Sans --agent, la racine est membre de l'arbre : la part reste calculée et vaut au plus 100 %.
    out_tous = tmp_path / "out-tous"
    assert lancer(monkeypatch, racine, out_tous) == 0
    _, arbres_tous = lignes_csv(out_tous / "arbres.csv")
    part = next(a["part_racine"] for a in arbres_tous if a["racine"] == "aaaadev1")
    assert 0 < float(part) <= 1


def test_agent_refuse_avec_codex_et_opencode(tmp_path, monkeypatch):
    # Revue, medium : sans ce refus, --agent rendait une sortie non filtrée (main_codex/main_opencode
    # ignorent l'option) au lieu d'échouer.
    for source in ("--codex", "--opencode"):
        monkeypatch.setattr(sys, "argv", ["mesurer_couts.py", "--projet", str(DEPOT), source, str(tmp_path),
                                          "--agent", "dev-story"])
        with pytest.raises(SystemExit) as erreur:
            mc.main()
        assert erreur.value.code == 2
