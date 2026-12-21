"""Mesure Copilot (``scripts/mesure_copilot.py``) et son branchement dans ``bilan_tokens.py --copilot``.

Fixtures écrites à la main dans ``tests/fixtures/copilot`` : format lu chez ccusage et splitrail, non observé sur une
vraie CLI (aucun journal ``.jsonl`` sur le poste de développement). Aucun texte de conversation.
"""

from __future__ import annotations

import json
import sys
from argparse import Namespace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import bilan_tokens as bt
import mesure_copilot as mcp
import mesurer_couts as mc

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "copilot"
CODEX = Path(__file__).resolve().parent / "fixtures" / "codex" / "sessions"


@pytest.fixture(autouse=True)
def _sans_gabarit_de_remplacement(monkeypatch):
    monkeypatch.delenv(bt.ENV_GABARIT, raising=False)


def ecrire(dossier: Path, nom: str, lignes: list) -> Path:
    chemin = dossier / nom
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text("\n".join(l if isinstance(l, str) else json.dumps(l) for l in lignes) + "\n", encoding="utf-8")
    return chemin


def recu(seq, ts="2026-12-01T09:00:00Z", source="s", **data) -> dict:
    return {"type": "session.usage_record", "id": f"e{seq}", "timestamp": ts,
            "data": {"model": "claude-sonnet-4.6", "inputTokens": 0, "outputTokens": 0,
                     "accounting": {"sourceSessionId": source, "sequence": seq}, **data}}


def shutdown(ts, modele, **usage) -> dict:
    return {"type": "session.shutdown", "id": f"sd-{ts}", "timestamp": ts,
            "data": {"modelMetrics": {modele: {"usage": usage}}}}


def options(tmp_path, copilot=str(FIXTURES), machine="pc-copilot", **autres) -> Namespace:
    base = {"mois": "2026-12", "dossier": None, "racine": [tmp_path / "pas-de-claude"], "machine": machine,
            "out": tmp_path / machine, "mix": mc.MIX_DEFAUT, "methode": mc.METHODE_DEFAUT, "copilot": copilot, "langues": "fr"}
    base.update(autres)
    return Namespace(**base)


def bilan_json(dossier: Path) -> dict:
    return json.loads(next(dossier.glob("*.json")).read_text(encoding="utf-8"))


def bloc(bilan: dict, modele: str) -> dict:
    return next(m for m in bilan["modeles"] if m["modele"] == modele)


# --- Critères de la fiche ---
def test_trois_recus_et_shutdown_ignore():
    appels, infos = mcp.collecter(FIXTURES / "session-state" / "sess-a")
    assert len(appels) == 3  # le shutdown (99 999 tokens) n'ajoute rien
    assert sum(a["entree"] + a["lu"] + a["ecrit_5m"] + a["sortie"] for a in appels) == 300 + 600 + 100 + 200 + 2000 + 300 + 500 + 100
    assert infos["anomalies"] == {}


def test_deux_shutdowns_cumules_donnent_deux_appels(tmp_path):
    ecrire(tmp_path, "sess/events.jsonl", [
        shutdown("2026-12-01T10:00:00Z", "gpt-6-luna", inputTokens=1000, outputTokens=100),
        shutdown("2026-12-01T11:00:00Z", "gpt-6-luna", inputTokens=1500, outputTokens=250)])
    appels, infos = mcp.collecter(tmp_path)
    assert [(a["entree"], a["sortie"]) for a in appels] == [(1000, 100), (500, 150)]
    assert infos["anomalies"] == {}


def test_meme_recu_dans_deux_fichiers_compte_une_fois():
    appels, infos = mcp.collecter(FIXTURES)
    sonnet = [a for a in appels if a["modele"] == "claude-sonnet-4-6"]
    assert len(sonnet) == 3
    assert infos["doublons_ignores"] == 1


def test_normalisation_entree_lu_ecrit(tmp_path):
    ecrire(tmp_path, "s/events.jsonl", [recu(1, inputTokens=1000, outputTokens=40, cacheReadTokens=600,
                                            cacheWriteTokens=100, reasoningTokens=15)])
    (a,), _ = mcp.collecter(tmp_path)
    assert (a["entree"], a["lu"], a["ecrit_5m"], a["sortie"], a["raisonnement"]) == (300, 600, 100, 40, 15)


def test_entree_negative_bornee_a_zero_avec_anomalie(tmp_path):
    ecrire(tmp_path, "s/events.jsonl", [recu(1, inputTokens=100, outputTokens=1, cacheReadTokens=150)])
    (a,), infos = mcp.collecter(tmp_path)
    assert a["entree"] == 0 and a["lu"] == 150
    assert infos["anomalies"] == {"entree_negative": 1}


def test_cout_du_modele_claude_normalise_valeur_en_dur():
    appels, _ = mcp.collecter(FIXTURES / "session-state" / "sess-a")
    (b,) = mcp.par_modele(appels, mc.METHODE_DEFAUT)
    assert b["modele"] == "claude-sonnet-4-6"  # claude-sonnet-4.6-1m
    # Tarif sonnet 4.6 : 3 / 15 $ par Mtok, lecture 0,3, écriture 3,75 ; 2 800 entrée, 100 écrits, 600 lus, 600 sortie.
    assert b["cout"] == {"entree": 0.0084, "ecriture": 0.000375, "lecture": 0.00018, "sortie": 0.009}
    assert b["cout_sans_cache"] == round(3500 * 3 / 1e6, 6)
    assert b["impact"] is None
    assert b["statut"]["cout"] == "calcule" and b["statut"]["impact"] == "indisponible"
    assert any("modèle hébergé par GitHub, paramètres inconnus" in r for r in b["statut"]["raisons"])
    assert b["credits_aiu"] == 3.5


def test_modele_gpt_par_tarifs_openai_exact():
    appels, _ = mcp.collecter(FIXTURES / "session-state" / "sess-b")
    (b,) = mcp.par_modele(appels, mc.METHODE_DEFAUT)
    assert b["modele"] == "gpt-6-luna"
    assert b["cout"] == {"entree": 0.00011, "ecriture": 0.0, "lecture": 4e-06, "sortie": 0.000125}
    assert b["credits_aiu"] == 0.0


def test_modele_inconnu_cout_null_liste_et_exclu_des_totaux(tmp_path):
    out = tmp_path / "bilan"
    assert bt.commande_collecte(options(tmp_path)) == 0
    bilan = bilan_json(out.parent / "pc-copilot")
    inconnu = bloc(bilan, "mystery-model")
    assert inconnu["cout"] is None and inconnu["cout_sans_cache"] is None
    assert inconnu["statut"]["cout"] == "indisponible"
    assert bilan["cout_partiel"] is True and bilan["modeles_sans_cout"] == ["mystery-model"]
    assert bilan["impact_partiel"] is True
    totaux = bt.totaux_machine(bilan["modeles"])
    assert totaux["cout"]["entree"] == pytest.approx(0.0084 + 0.00011)  # le modèle inconnu n'y est pas


def test_ligne_non_json_comptee_et_lecture_continue():
    appels, infos = mcp.collecter(FIXTURES / "session-state" / "sess-c")
    assert infos["anomalies"] == {"ligne_illisible": 1}
    assert [a["modele"] for a in appels] == ["mystery-model"]


def test_bilan_sans_copilot_inchange_a_l_octet(tmp_path):
    a = options(tmp_path, machine="a", copilot=None, codex=str(CODEX))
    b = options(tmp_path, machine="b", codex=str(CODEX))
    del b.copilot  # option absente de l'espace de noms, comme avant la story
    assert bt.commande_collecte(a) == 0 and bt.commande_collecte(b) == 0
    ja, jb = bilan_json(tmp_path / "a"), bilan_json(tmp_path / "b")
    for j in (ja, jb):
        j.pop("genere_le"), j.pop("machine")
    assert ja == jb
    assert "copilot" not in ja and "copilot" not in ja["sources"]
    assert all(m.get("source") != "copilot" and "credits_aiu" not in m for m in ja["modeles"])


# --- Détails du format ---
def test_valeurs_tolerees_chaine_et_non_entier():
    appels, _ = mcp.collecter(FIXTURES / "session-state" / "sess-a")
    dernier = appels[2]  # inputTokens "500", outputTokens 100.4, modèle absent : celui de session.start
    assert (dernier["entree"], dernier["sortie"], dernier["modele"]) == (500, 100, "claude-sonnet-4-6")


def test_valeur_invalide_rend_l_appel_incomplet(tmp_path):
    ecrire(tmp_path, "s/events.jsonl", [recu(1, inputTokens="abc", outputTokens=5)])
    (a,), infos = mcp.collecter(tmp_path)
    assert a["complet"] is False
    assert infos["anomalies"] == {"valeur_invalide": 1}
    (b,) = mcp.par_modele([a], mc.METHODE_DEFAUT)
    assert b["cout"] is None and b["appels_incomplets"] == 1


@pytest.mark.parametrize(("brut", "attendu"), [
    ("claude-opus-4.6-1m", "claude-opus-4-6"), ("gpt-5.2-internal", "gpt-5.2"), ("claude-sonnet-4.6-1m-internal", "claude-sonnet-4-6"),
    ("gpt-5.1", "gpt-5.1"), (None, None), (3, None)])
def test_modele_normalise(brut, attendu):
    assert mcp.modele_normalise(brut) == attendu


def test_modele_absent_sans_session_start_est_inconnu_et_model_change_prime(tmp_path):
    sans = {"type": "session.usage_record", "id": "x", "timestamp": "2026-12-01T09:00:00Z",
            "data": {"inputTokens": 1, "outputTokens": 1}}
    ecrire(tmp_path, "a/events.jsonl", [sans])
    ecrire(tmp_path, "b/events.jsonl", [{"type": "session.start", "id": "s", "timestamp": "2026-12-01T08:00:00Z", "data": {"model": "gpt-6-luna"}},
                                         {"type": "session.model_change", "id": "m", "timestamp": "2026-12-01T08:30:00Z", "data": {"newModel": "claude-opus-4.6"}},
                                         {**sans, "id": "y"}])
    appels, _ = mcp.collecter(tmp_path)
    assert sorted(a["modele"] for a in appels) == ["claude-opus-4-6", "inconnu"]


def test_cumul_en_baisse_ne_compte_rien(tmp_path):
    ecrire(tmp_path, "s/events.jsonl", [
        shutdown("2026-12-01T10:00:00Z", "gpt-6-luna", inputTokens=1000, outputTokens=100),
        shutdown("2026-12-01T11:00:00Z", "gpt-6-luna", inputTokens=400, outputTokens=50),
        shutdown("2026-12-01T12:00:00Z", "gpt-6-luna", inputTokens=500, outputTokens=60)])
    appels, infos = mcp.collecter(tmp_path)
    assert [(a["entree"], a["sortie"]) for a in appels] == [(1000, 100), (100, 10)]  # la baisse sert de nouvelle base
    assert infos["anomalies"] == {"cumul_en_baisse": 1}


def test_recu_sans_compta_dedoublonne_par_id_dans_le_fichier(tmp_path):
    ligne = {"type": "session.usage_record", "id": "dup", "timestamp": "2026-12-01T09:00:00Z",
             "data": {"model": "gpt-6-luna", "inputTokens": 10, "outputTokens": 1}}
    ecrire(tmp_path, "s/events.jsonl", [ligne, ligne])
    appels, infos = mcp.collecter(tmp_path)
    assert len(appels) == 1 and infos["doublons_ignores"] == 1


def test_repertoire_defaut(monkeypatch, tmp_path):
    monkeypatch.setenv("COPILOT_HOME", str(tmp_path))
    assert mcp.repertoire_defaut() == (tmp_path, "COPILOT_HOME")
    monkeypatch.delenv("COPILOT_HOME")
    assert mcp.repertoire_defaut() == (Path.home() / ".copilot", "defaut")


# --- Bilan ---
def test_bilan_copilot_entete_credits_et_sources(tmp_path, capsys):
    assert bt.commande_collecte(options(tmp_path)) == 0
    bilan = bilan_json(tmp_path / "pc-copilot")
    assert bilan["sources"] == ["copilot"]
    assert bilan["copilot"]["credits_aiu"] == 3.5
    assert (bilan["copilot"]["sessions"], bilan["copilot"]["appels"], bilan["copilot"]["doublons_ignores"]) == (3, 6, 1)
    assert bilan["copilot"]["anomalies"] == {"ligne_illisible": 1}
    assert all(m["source"] == "copilot" and m["impact"] is None for m in bilan["modeles"])
    sortie = capsys.readouterr().out
    assert "Copilot : 3.50 crédits AIU" in sortie and "coût indisponible pour mystery-model" in sortie


def test_fusion_somme_les_credits_aiu(tmp_path):
    for machine in ("pc1", "pc2"):
        assert bt.commande_collecte(options(tmp_path, machine=machine)) == 0
    sortie = tmp_path / "fusion"
    chemins = [str(next((tmp_path / m).glob("*.json"))) for m in ("pc1", "pc2")]
    assert bt.commande_fusion(Namespace(fusionner=chemins, out=sortie, config=None, langues="fr")) == 0
    consolide = json.loads(next(sortie.glob("*-consolide.json")).read_text(encoding="utf-8"))
    assert consolide["copilot"]["credits_aiu"] == 7.0
    assert bloc(consolide, "claude-sonnet-4-6")["credits_aiu"] == 7.0
    assert bloc(consolide, "claude-sonnet-4-6")["appels"] == 6
    assert consolide["modeles_sans_cout"] == ["mystery-model"]


def test_dossier_absent_arrete(tmp_path, capsys):
    assert bt.commande_collecte(options(tmp_path, copilot=str(tmp_path / "rien"))) == 1
    assert "Aucun dossier de sessions Copilot" in capsys.readouterr().err
