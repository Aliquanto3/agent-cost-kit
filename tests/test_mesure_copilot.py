"""Mesure Copilot (``scripts/mesure_copilot.py``) et son branchement dans ``bilan_tokens.py --copilot``.

Fixtures écrites à la main dans ``tests/fixtures/copilot`` : forme observée sur Copilot CLI 1.0.129 (compteurs d'un reçu
dans ``data.usage``, checkpoint sans ``modelMetrics``) pour ``sess-a`` et ``history-session-state`` ; forme à plat de
ccusage et splitrail pour ``sess-b`` et ``sess-c``. Aucun texte de conversation.
"""

from __future__ import annotations

import json
import sys
from argparse import Namespace
from datetime import datetime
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


class HeureFigee(datetime):
    """La page porte ``genere_le`` à la seconde : sans heure figée, deux collectes à cheval sur une seconde diffèrent."""

    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 26, 11, 28, 43, tzinfo=tz)


def test_bilan_sans_copilot_inchange_a_l_octet(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(bt, "datetime", HeureFigee)
    # Comparé à la sortie d'avant la story pendant la revue (JSON et pages identiques, ``genere_le`` excepté) ; ici,
    # option absente et ``--copilot`` non donné rendent les mêmes octets, console comprise.
    a = options(tmp_path, machine="m", out=tmp_path / "a", copilot=None, codex=str(CODEX))
    b = options(tmp_path, machine="m", out=tmp_path / "b", codex=str(CODEX))
    del b.copilot  # option absente de l'espace de noms, comme avant la story
    assert bt.commande_collecte(a) == 0
    console_a = capsys.readouterr().out.replace(str(tmp_path / "a"), "")
    assert bt.commande_collecte(b) == 0
    assert capsys.readouterr().out.replace(str(tmp_path / "b"), "") == console_a
    assert "Copilot" not in console_a
    for page in (tmp_path / "a").glob("*.html"):
        assert page.read_bytes() == (tmp_path / "b" / page.name).read_bytes()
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


def test_recu_avant_tout_modele_est_inconnu_et_auto_ignore(tmp_path):
    sans = {"type": "session.usage_record", "id": "x", "timestamp": "2026-12-01T09:00:00Z",
            "data": {"usage": {"inputTokens": 1, "outputTokens": 1}}}
    ecrire(tmp_path, "s/events.jsonl", [sans,
                                         {"type": "session.model_change", "id": "m", "timestamp": "2026-12-01T09:01:00Z", "data": {"newModel": "auto"}},
                                         {**sans, "id": "y", "timestamp": "2026-12-01T09:02:00Z"},
                                         {"type": "session.model_change", "id": "n", "timestamp": "2026-12-01T09:03:00Z", "data": {"newModel": "gpt-6-luna"}}])
    appels, _ = mcp.collecter(tmp_path)
    assert [a["modele"] for a in appels] == ["inconnu", "inconnu"]  # ni « auto » ni un modèle choisi après coup


def test_format_observe_cli_1_0_129(tmp_path):
    # Forme relevée sur deux vraies sessions (compteurs inventés) : reçus dans data.usage, checkpoint sans modelMetrics.
    def recu_129(seq, entree, lu, sortie, raisonnement, nano):
        return {"type": "session.usage_record", "id": f"r{seq}", "timestamp": f"2026-12-21T07:12:0{seq}.000Z", "parentId": "p",
                "data": {"apiCallIdFromUsageId": True, "usage": {
                    "accounting": {"sourceSessionId": "src", "sequence": seq}, "model": "mai-code-2-flash",
                    "copilotUsage": {"totalNanoAiu": nano}, "cost": 1.0, "duration": 1700, "inputTokens": entree,
                    "outputTokens": sortie, "cacheReadTokens": lu, "cacheWriteTokens": 0, "reasoningTokens": raisonnement}}}
    ecrire(tmp_path, "session-state/s/events.jsonl", [
        {"type": "session.start", "id": "d", "timestamp": "2026-12-21T07:12:00.000Z", "parentId": None,
         "data": {"version": 1, "copilotVersion": "1.0.129"}},
        {"type": "session.model_change", "id": "c", "timestamp": "2026-12-21T07:12:00.500Z", "data": {"newModel": "auto"}},
        recu_129(1, 1000, 800, 30, 10, 20_000_000), recu_129(2, 1200, 1000, 20, 0, 30_000_000),
        {"type": "session.usage_checkpoint", "id": "k", "timestamp": "2026-12-21T07:12:03.000Z",
         "data": {"totalNanoAiu": 50_000_000, "totalPremiumRequests": 1}},
        {"type": "session.shutdown", "id": "z", "timestamp": "2026-12-21T07:12:04.000Z",
         "data": {"modelMetrics": {"mai-code-2-flash": {"usage": {"inputTokens": 2200, "outputTokens": 50,
                                                                    "cacheReadTokens": 1800, "cacheWriteTokens": 0}}}}}])
    appels, infos = mcp.collecter(tmp_path)
    assert [(a["modele"], a["entree"], a["lu"], a["sortie"], a["raisonnement"]) for a in appels] == [
        ("mai-code-2-flash", 200, 800, 30, 10), ("mai-code-2-flash", 200, 1000, 20, 0)]
    assert infos == {"doublons_ignores": 0, "anomalies": {}, "versions_cli": ["1.0.129"]}
    assert mcp.credits_aiu(appels) == 0.05


def test_cumul_sans_cache_reprend_le_cache_precedent(tmp_path):
    ecrire(tmp_path, "s/events.jsonl", [
        shutdown("2026-12-01T10:00:00Z", "gpt-6-luna", inputTokens=1000, outputTokens=10, cacheReadTokens=600),
        shutdown("2026-12-01T11:00:00Z", "gpt-6-luna", inputTokens=1200, outputTokens=20),
        shutdown("2026-12-01T12:00:00Z", "gpt-6-luna", inputTokens=1500, outputTokens=30, cacheReadTokens=700)])
    appels, infos = mcp.collecter(tmp_path)
    assert [(a["entree"], a["lu"], a["sortie"]) for a in appels] == [(400, 600, 10), (200, 0, 10), (200, 100, 10)]
    assert infos["anomalies"] == {}


def test_page_d_un_bilan_copilot_seul_ne_dit_pas_claude_code(tmp_path):
    assert bt.commande_collecte(options(tmp_path)) == 0
    page = (tmp_path / "pc-copilot" / "2026-12-pc-copilot.html").read_text(encoding="utf-8")
    assert "GitHub Copilot CLI" in page and "~/.copilot/session-state" in page
    assert "Claude Code" not in page and "~/.claude/projects" not in page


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
    assert bilan["copilot"]["versions_cli"] == ["1.0.129"]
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


def test_dossier_absent_avec_autre_source_ecarte_copilot(tmp_path, capsys):
    # Revue 3.6 : Copilot absent n'arrête plus le bilan quand une autre source est demandée (règle d'OpenCode).
    o = options(tmp_path, copilot=str(tmp_path / "rien"), codex=str(CODEX))
    assert bt.commande_collecte(o) == 0
    err = capsys.readouterr().err
    assert "Aucun dossier de sessions Copilot" in err and "écartée(s)" in err
    bilan = bilan_json(o.out)
    assert bilan["sources"] == ["codex"] and "copilot" not in bilan
