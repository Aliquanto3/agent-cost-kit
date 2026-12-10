"""``mesurer_couts.py --codex`` : agents.csv et resume.md par projet, coût en équivalent tarifs API, sessions synthétiques."""

from __future__ import annotations

import csv
import json
import sys
from argparse import Namespace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import bilan_tokens as bt
import mesurer_couts as mc

USAGE = {"input_tokens": 1000, "cached_input_tokens": 200, "cache_write_input_tokens": 0, "output_tokens": 300,
         "total_tokens": 1300}


def session(dossier: Path, nom: str, cwd: str, modele: str, ids: tuple[str, ...], extra: list[str] | None = None) -> None:
    lignes = [json.dumps({"timestamp": "2026-12-05T09:00:00Z", "type": "session_meta",
                          "payload": {"id": nom, "cwd": cwd, "cli_version": "0.174.0"}})]
    for i, rid in enumerate(ids):
        lignes.append(json.dumps({"timestamp": f"2026-12-05T10:0{i}:00Z", "type": "token_usage_record",
                                  "payload": {"model": modele, "response_id": rid, "session_id": nom, "usage": USAGE}}))
    lignes += extra or []
    (dossier / f"rollout-{nom}.jsonl").write_text("\n".join(lignes) + "\n", encoding="utf-8")


@pytest.fixture
def monde(tmp_path):
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    projet_a, projet_b = tmp_path / "ProjA", tmp_path / "ProjB"
    session(sessions, "aaaaaaaa-1", str(projet_a), "gpt-6-luna", ("a1", "a2"))
    session(sessions, "bbbbbbbb-2", str(projet_b), "gpt-6-luna", ("b1",))
    session(sessions, "cccccccc-3", str(projet_a), "gpt-x-test", ("c1",))
    return sessions, projet_a, projet_b


def lancer(monkeypatch, tmp_path, *args) -> int:
    monkeypatch.setattr(sys, "argv", ["mesurer_couts.py", "--out", str(tmp_path / "out"), *map(str, args)])
    return mc.main()


def csv_lignes(tmp_path) -> list[dict]:
    with (tmp_path / "out" / "agents.csv").open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_filtre_projet_garde_seulement_ses_sessions(monde, tmp_path, monkeypatch):
    sessions, projet_a, projet_b = monde
    assert lancer(monkeypatch, tmp_path, "--codex", sessions, "--projet", projet_b) == 0
    assert [(l["session"], l["modele"], l["appels"]) for l in csv_lignes(tmp_path)] == [("bbbbbbbb", "gpt-6-luna", "1")]
    assert lancer(monkeypatch, tmp_path, "--codex", sessions, "--projet", projet_a) == 0
    assert sorted(l["session"] for l in csv_lignes(tmp_path)) == ["aaaaaaaa", "cccccccc"]


@pytest.mark.parametrize("ecriture", [lambda p: str(p).upper(), lambda p: str(p).lower().replace("\\", "/") + "/",
                                      lambda p: str(p).replace("/", "\\") + "\\"])
def test_normalisation_casse_barres_et_slash_final(tmp_path, monkeypatch, ecriture):
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    projet = tmp_path / "Mon Projet"
    session(sessions, "dddddddd-4", ecriture(projet), "gpt-6-luna", ("d1",))
    assert lancer(monkeypatch, tmp_path, "--codex", sessions, "--projet", projet) == 0
    assert [l["session"] for l in csv_lignes(tmp_path)] == ["dddddddd"]


def test_projet_sans_session_codex_rend_1(monde, tmp_path, monkeypatch, capsys):
    sessions, _, _ = monde
    assert lancer(monkeypatch, tmp_path, "--codex", sessions, "--projet", tmp_path / "Autre") == 1
    assert "Aucun agent retenu" in capsys.readouterr().err


def test_cout_egal_a_celui_de_bilan_tokens(monde, tmp_path, monkeypatch):
    sessions, projet_a, _ = monde
    options = Namespace(mois="2026-12", dossier=None, racine=[tmp_path / "pas-de-claude"], machine="pc",
                        out=tmp_path / "bilan", mix=mc.MIX_DEFAUT, methode=mc.METHODE_DEFAUT, codex=str(sessions),
                        langues="fr")
    assert bt.commande_collecte(options) == 0
    bilan = json.loads((tmp_path / "bilan" / "2026-12-pc.json").read_text(encoding="utf-8"))
    luna = next(m for m in bilan["modeles"] if m["modele"] == "gpt-6-luna")
    attendu_a = sum(luna["cout"].values()) * 2 / 3  # 2 appels identiques sur 3 chez gpt-6-luna (A : 2, B : 1)
    assert sum(luna["cout"].values()) > 0
    assert lancer(monkeypatch, tmp_path, "--codex", sessions, "--projet", projet_a) == 0
    luna_a = next(l for l in csv_lignes(tmp_path) if l["modele"] == "gpt-6-luna")
    assert float(luna_a["cout_usd"]) == pytest.approx(attendu_a, abs=1e-6)


def test_modele_non_mappe_sans_cout_exclu_du_total(monde, tmp_path, monkeypatch, capsys):
    sessions, projet_a, _ = monde
    assert lancer(monkeypatch, tmp_path, "--codex", sessions, "--projet", projet_a) == 0
    lignes = csv_lignes(tmp_path)
    inconnu = next(l for l in lignes if l["modele"] == "gpt-x-test")
    connu = next(l for l in lignes if l["modele"] == "gpt-6-luna")
    assert inconnu["cout_usd"] == "" and connu["cout_usd"] != ""
    resume = (tmp_path / "out" / "resume.md").read_text(encoding="utf-8")
    assert f"**Total : {float(connu['cout_usd']):.4f} $" in resume
    assert "Modèles sans coût, exclus des totaux : `gpt-x-test` (modele absent de tarifs-openai.json)" in resume
    assert "équivalent aux tarifs API OpenAI publics" in resume and "Impact environnemental : indispo." in resume
    console = capsys.readouterr().out
    assert "Sans coût" in console and "gpt-x-test" in console and "Impact environnemental : indispo." in console
    assert "Opus" not in resume


def test_ligne_mal_formee_ignoree_et_comptee(tmp_path, monkeypatch, capsys):
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    projet = tmp_path / "P"
    session(sessions, "eeeeeeee-5", str(projet), "gpt-6-luna", ("e1",), extra=["{pas du json", "[1, 2]"])
    assert lancer(monkeypatch, tmp_path, "--codex", sessions, "--projet", projet) == 0
    assert [l["appels"] for l in csv_lignes(tmp_path)] == ["1"]
    assert "Lignes de journal illisibles ignorées : 2." in (tmp_path / "out" / "resume.md").read_text(encoding="utf-8")
    assert "illisibles ignorées : 2" in capsys.readouterr().out


def test_dossier_absent(tmp_path, monkeypatch, capsys):
    assert lancer(monkeypatch, tmp_path, "--codex", tmp_path / "rien") == 1
    assert "Aucun dossier de sessions Codex" in capsys.readouterr().err


def test_codex_sans_valeur_suit_codex_home(monde, tmp_path, monkeypatch):
    sessions, projet_a, _ = monde
    monkeypatch.setenv("CODEX_HOME", str(sessions.parent))
    assert lancer(monkeypatch, tmp_path, "--codex", "--projet", projet_a) == 0
    assert len(csv_lignes(tmp_path)) == 2


@pytest.mark.parametrize("autre", [["--opencode", "x.db"], ["--vibe", "v"], ["--antigravity", "a"]])
def test_codex_exclusif_des_autres_sources(tmp_path, monkeypatch, capsys, autre):
    with pytest.raises(SystemExit) as sortie:
        lancer(monkeypatch, tmp_path, "--codex", tmp_path, *autre)
    assert sortie.value.code == 2
    assert "--codex se lance seul (pas avec --vibe, --antigravity ni --opencode)" in capsys.readouterr().err


def test_opencode_refuse_codex_dans_son_message(tmp_path, monkeypatch, capsys):
    with pytest.raises(SystemExit) as sortie:
        lancer(monkeypatch, tmp_path, "--opencode", tmp_path / "x.db", "--vibe", tmp_path)
    assert sortie.value.code == 2
    assert "--opencode se lance seul (pas avec --vibe, --antigravity ni --codex)" in capsys.readouterr().err


def test_collecter_sans_avec_cwd_n_ajoute_pas_de_cle(monde):
    sessions, projet_a, _ = monde
    appels, _ = mc.mcx.collecter(sessions)
    assert appels and all("cwd" not in a for a in appels)
    avec, _ = mc.mcx.collecter(sessions, avec_cwd=True)
    assert {a["cwd"] for a in avec if a["session"] == "aaaaaaaa-1"} == {str(projet_a)}


def test_cwd_suit_le_fichier_si_le_record_a_un_autre_identifiant(tmp_path, monkeypatch):
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    projet = tmp_path / "P"
    lignes = [json.dumps({"timestamp": "2026-12-05T09:00:00Z", "type": "session_meta", "payload": {"id": "ffffffff-6", "cwd": str(projet)}}),
              json.dumps({"timestamp": "2026-12-05T10:00:00Z", "type": "token_usage_record",
                          "payload": {"model": "gpt-6-luna", "response_id": "f1", "thread_id": "99999999-fil", "usage": USAGE}})]
    (sessions / "rollout-f.jsonl").write_text("\n".join(lignes) + "\n", encoding="utf-8")
    assert lancer(monkeypatch, tmp_path, "--codex", sessions, "--projet", projet) == 0
    assert [l["session"] for l in csv_lignes(tmp_path)] == ["99999999"]


def test_categories_absentes_raison_exacte_et_session_sans_cwd_signalee(tmp_path, monkeypatch, capsys):
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    projet = tmp_path / "P"
    incomplet = {k: v for k, v in USAGE.items() if k != "cached_input_tokens"}
    lignes = [json.dumps({"timestamp": "2026-12-05T09:00:00Z", "type": "session_meta", "payload": {"id": "gggggggg-7", "cwd": str(projet)}}),
              json.dumps({"timestamp": "2026-12-05T10:00:00Z", "type": "token_usage_record",
                          "payload": {"model": "gpt-6-luna", "response_id": "g1", "session_id": "gggggggg-7", "usage": incomplet}})]
    (sessions / "rollout-g.jsonl").write_text("\n".join(lignes) + "\n", encoding="utf-8")
    sans_cwd = [json.dumps({"timestamp": "2026-12-05T09:00:00Z", "type": "session_meta", "payload": {"id": "hhhhhhhh-8"}}),
                json.dumps({"timestamp": "2026-12-05T10:00:00Z", "type": "token_usage_record",
                            "payload": {"model": "gpt-6-luna", "response_id": "h1", "session_id": "hhhhhhhh-8", "usage": USAGE}})]
    (sessions / "rollout-h.jsonl").write_text("\n".join(sans_cwd) + "\n", encoding="utf-8")
    assert lancer(monkeypatch, tmp_path, "--codex", sessions, "--projet", projet) == 0
    assert [l["cout_usd"] for l in csv_lignes(tmp_path)] == [""]
    resume = (tmp_path / "out" / "resume.md").read_text(encoding="utf-8")
    assert "categories de tokens absentes" in resume and "absent de" not in resume
    assert "sans dossier de travail (`cwd`), jamais retenues : 1." in resume
    assert "jamais retenues : 1" in capsys.readouterr().err
