"""Sessions Antigravity dans mesurer_couts.py et bilan_tokens.py : lecture, CHECKPOINT, tarifs Gemini 4, couverture."""

from __future__ import annotations

import json
import sys
from argparse import Namespace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import bilan_tokens as bt
import mesurer_couts as mc


def conv_antigravity(racine: Path, conv_id: str, etapes: list[dict]) -> Path:
    """Crée une conversation Antigravity synthétique sous ``<racine>/<conv_id>/.system_generated/logs/transcript.jsonl``."""
    logs = racine / conv_id / ".system_generated" / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    chemin = logs / "transcript.jsonl"
    chemin.write_text("\n".join(json.dumps(e) for e in etapes) + "\n", encoding="utf-8")
    return chemin


@pytest.fixture(autouse=True)
def _sans_gabarit_perso(monkeypatch):
    monkeypatch.delenv(bt.ENV_GABARIT, raising=False)


def test_appels_antigravity_semantique_et_checkpoint(tmp_path):
    racine = tmp_path / "brain"
    (racine / "tempmediaStorage").mkdir(parents=True)  # dossier technique sans transcript.jsonl
    conv_antigravity(
        racine,
        "11111111-aaaa-bbbb-cccc-222222222222",
        [
            {"step_index": 0, "type": "USER_INPUT", "created_at": "2026-12-08T10:00:00Z", "content": "bonjour"},
            {
                "step_index": 1,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-12-08T10:00:01Z",
                "model": "gemini-4-neon-xhigh",
                "input_tokens": 10_000,
                "cache_read_tokens": 0,
                "output_tokens": 500,
                "content": "x" * 5000,  # ne doit PAS déclencher la réestimation car/2,2
            },
            {
                "step_index": 2,
                "type": "GENERIC",
                "created_at": "2026-12-08T10:00:02Z",
                "content": "sortie d'outil",
            },
            {
                "step_index": 3,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-12-08T10:00:05Z",
                "model": "gemini-4-neon-high",
                "input_tokens": 4_000,
                "cache_read_tokens": 10_000,
                "output_tokens": 300,
            },
            {
                "step_index": 4,
                "type": "CHECKPOINT",
                "created_at": "2026-12-08T10:00:10Z",
                "input_tokens": 2_000,
                "cache_read_tokens": 14_000,
                "output_tokens": 200,
            },
        ],
    )
    agents = list(mc.agents_antigravity(racine))
    assert len(agents) == 1
    session, ident, chemin, meta, liste = agents[0]
    assert session == "11111111-aaaa-bbbb-cccc-222222222222"
    assert ident == "MAIN"
    assert meta["agentType"] == "MAIN"
    assert "Antigravity" in meta["description"] and "bonjour" not in meta["description"]
    assert len(liste) == 3

    a1, a2, a3 = liste
    assert (a1["entree"], a1["lu"], a1["ecrit_5m"], a1["ecrit_1h"]) == (10_000, 0, 0, 0)
    assert (a1["sortie_declaree"], a1["sortie"]) == (500, 500)  # pas de réestimation par caractères
    assert a1["modele"] == "gemini-4-neon-xhigh" and a1["fam"] == "gemini-4-neon"
    assert a2["modele"] == "gemini-4-neon-high" and (a2["entree"], a2["lu"]) == (4_000, 10_000)
    # Le CHECKPOINT sans champ model hérite du dernier modèle vu dans la conversation.
    assert a3["modele"] == "gemini-4-neon-high" and (a3["entree"], a3["lu"], a3["sortie"]) == (2_000, 14_000, 200)


def test_checkpoint_avant_tout_modele_et_seul(tmp_path):
    racine = tmp_path / "brain"
    conv_antigravity(
        racine,
        "conv-avant",
        [
            {"step_index": 0, "type": "CHECKPOINT", "created_at": "2026-12-08T10:00:00Z", "input_tokens": 100, "cache_read_tokens": 0, "output_tokens": 20},
            {"step_index": 1, "type": "PLANNER_RESPONSE", "created_at": "2026-12-08T10:00:05Z", "model": "gemini-4-carbon", "input_tokens": 200, "cache_read_tokens": 0, "output_tokens": 50},
        ],
    )
    conv_antigravity(
        racine,
        "conv-seul",
        [
            {"step_index": 0, "type": "CHECKPOINT", "created_at": "2026-12-08T10:01:00Z", "input_tokens": 100, "cache_read_tokens": 0, "output_tokens": 20},
        ],
    )
    par_session = {s: liste for s, _, _, _, liste in mc.agents_antigravity(racine)}
    assert par_session["conv-avant"][0]["modele"] == "gemini-4-carbon"
    assert par_session["conv-seul"][0]["modele"] == "antigravity-checkpoint"


def test_tarifs_gemini_4_et_cout_exact(tmp_path):
    t_neon = mc.prix("gemini-4-neon-xhigh")
    assert (t_neon["entree"], t_neon["lecture"], t_neon["sortie"]) == (3.0, 0.15, 15.0)
    assert t_neon["ecriture_cache"] == {"5m": 1.0, "1h": 1.0}
    assert mc.prix("gemini-4-hydrogen")["entree"] == 1.5
    assert mc.prix("gemini-4-carbon")["sortie"] == 20.0
    assert mc.prix("gemini-4-argon")["lecture"] == 0.2
    # Option sobre : pas de repli tarifaire silencieux sur un futur modèle inconnu.
    assert mc.prix("gemini-5-preview-secret", strict=False) is None

    racine = tmp_path / "brain"
    conv_antigravity(
        racine,
        "conv-cout",
        [
            {
                "step_index": 1,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-12-08T10:00:00Z",
                "model": "gemini-4-neon-xhigh",
                "input_tokens": 1_000_000,
                "cache_read_tokens": 2_000_000,
                "output_tokens": 100_000,
            }
        ],
    )
    liste = list(mc.agents_antigravity(racine))[0][4]
    c = mc.couts(liste)
    # 1M * 3,00 $ + 2M * 0,15 $ + 0,1M * 15,00 $ = 3,00 + 0,30 + 1,50 = 4,80 $
    assert c["cout"] == pytest.approx(4.80, rel=1e-9)
    assert c["non_chiffres"]["tokens"] == 0


def test_option_sobre_modele_antigravity_inconnu(tmp_path):
    racine = tmp_path / "brain"
    conv_antigravity(
        racine,
        "conv-mixte",
        [
            {
                "step_index": 1,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-12-08T10:00:00Z",
                "model": "gemini-4-neon-xhigh",
                "input_tokens": 100_000,
                "cache_read_tokens": 200_000,
                "output_tokens": 10_000,
            },
            {
                "step_index": 2,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-12-08T10:01:00Z",
                "model": "gemini-5-secret-preview",
                "input_tokens": 50_000,
                "cache_read_tokens": 100_000,
                "output_tokens": 5_000,
            },
        ],
    )
    out = tmp_path / "out"
    options = Namespace(
        mois="2026-12",
        dossier=None,
        racine=[tmp_path / "claude-absent"],
        antigravity=racine,
        machine="pc-ag",
        out=out,
        mix=mc.MIX_DEFAUT,
        methode=mc.METHODE_DEFAUT,
        langues="fr,en,de",
    )
    assert bt.commande_collecte(options) == 0

    bilan = json.loads((out / "2026-12-pc-ag.json").read_text(encoding="utf-8"))
    assert bilan["sources"] == ["antigravity"]
    par_nom = {m["modele"]: m for m in bilan["modeles"]}
    assert "prix_connu" not in par_nom["gemini-4-neon-xhigh"]
    assert par_nom["gemini-5-secret-preview"]["prix_connu"] is False
    assert par_nom["gemini-5-secret-preview"]["impact_connu"] is False
    assert "gemini-4-neon-xhigh" in bilan["prix"]
    assert "gemini-5-secret-preview" not in bilan["prix"]
    assert bilan["couverture"]["prix_inconnu"] == {
        "appels": 1,
        "entree": 50_000,
        "lu": 100_000,
        "sortie": 5_000,
        "tokens": 155_000,
        "modeles": ["gemini-5-secret-preview"],
    }
    assert bilan["couverture"]["impact_non_estime"] == bilan["couverture"]["prix_inconnu"]

    html_fr = (out / "2026-12-pc-ag.html").read_text(encoding="utf-8")
    assert "Claude Code" not in html_fr
    assert "Antigravity" in html_fr
    assert "~/.gemini/antigravity/brain" in html_fr
    assert "Tarif public absent pour" in html_fr
    assert "Impact non estimé pour" in html_fr

    html_en = (out / "2026-12-pc-ag.en.html").read_text(encoding="utf-8")
    assert "No public pricing for" in html_en
    assert "Environmental impact not estimated for" in html_en


def test_fusion_preserve_couverture_et_sources_antigravity(tmp_path):
    racine = tmp_path / "brain"
    conv_antigravity(
        racine,
        "conv-1",
        [
            {
                "step_index": 1,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-12-08T10:00:00Z",
                "model": "gemini-5-secret-preview",
                "input_tokens": 10_000,
                "cache_read_tokens": 0,
                "output_tokens": 1_000,
            }
        ],
    )
    out1, out2, out_f = tmp_path / "o1", tmp_path / "o2", tmp_path / "of"
    for machine, out in (("pc1", out1), ("pc2", out2)):
        assert bt.commande_collecte(
            Namespace(
                mois="2026-12",
                dossier=None,
                racine=[tmp_path / "vide"],
                antigravity=racine,
                machine=machine,
                out=out,
                mix=mc.MIX_DEFAUT,
                methode=mc.METHODE_DEFAUT,
                langues="fr",
            )
        ) == 0
    assert bt.commande_fusion(
        Namespace(fusionner=[str(out1 / "2026-12-pc1.json"), str(out2 / "2026-12-pc2.json")], out=out_f, langues="fr")
    ) == 0
    consolide = json.loads((out_f / "2026-12-consolide.json").read_text(encoding="utf-8"))
    assert consolide["sources"] == ["antigravity"]
    assert consolide["couverture"]["impact_non_estime"]["tokens"] == 22_000
    assert consolide["couverture"]["prix_inconnu"]["tokens"] == 22_000


def test_mesurer_couts_cli_antigravity_seul(tmp_path, monkeypatch, capsys):
    racine = tmp_path / "brain"
    conv_antigravity(
        racine,
        "conv-cli",
        [
            {
                "step_index": 1,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-12-08T10:00:00Z",
                "model": "gemini-4-neon-xhigh",
                "input_tokens": 100_000,
                "cache_read_tokens": 500_000,
                "output_tokens": 10_000,
            },
            {
                "step_index": 2,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-12-08T10:01:00Z",
                "model": "modele-futur-sans-tarif",
                "input_tokens": 20_000,
                "cache_read_tokens": 0,
                "output_tokens": 2_000,
            },
        ],
    )
    out = tmp_path / "mesures"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "mesurer_couts.py",
            "--racine",
            str(tmp_path / "claude-absent"),
            "--antigravity",
            str(racine),
            "--out",
            str(out),
        ],
    )
    assert mc.main() == 0
    sortie = capsys.readouterr().out
    assert "Coût non chiffré (tarif public absent) : 22,000 tokens" in sortie
    assert "Impact non estimé (absent d'EcoLogits) : 22,000 tokens" in sortie
    resume_txt = (out / "resume.md").read_text(encoding="utf-8")
    assert "modele-futur-sans-tarif" in resume_txt
    assert (out / "agents.csv").exists()
