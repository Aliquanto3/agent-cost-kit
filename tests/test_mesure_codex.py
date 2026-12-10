"""Mesure Codex (``scripts/mesure_codex.py``) et son branchement dans ``bilan_tokens.py --codex``.

Fixtures synthétiques : ``tests/fixtures/codex/sessions`` (schéma observé de Codex CLI 0.174.0-alpha, textes
remplacés par des sentinelles ``SENTINELLE_*`` qui ne doivent jamais ressortir).
"""

from __future__ import annotations

import json
import shutil
import sys
from argparse import Namespace
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import bilan_tokens as bt
import mesure_codex as mcx
import mesurer_couts as mc

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "codex" / "sessions"
SENTINELLES = ("SENTINELLE", "C:/Users", "git.example")
LIBELLES = {
    "fr": "équivalent aux tarifs API OpenAI publics, pas le montant facturé par l'abonnement Codex",
    "en": "not the amount billed by the Codex subscription",
    "de": "nicht der vom Codex-Abonnement berechnete Betrag",
}


@pytest.fixture(autouse=True)
def _sans_gabarit_de_remplacement(monkeypatch):
    monkeypatch.delenv(bt.ENV_GABARIT, raising=False)


def options(tmp_path, codex=str(FIXTURES), machine="pc-codex", **autres) -> Namespace:
    """Collecte Codex seule : la racine Claude Code n'existe pas."""
    base = {"mois": "2026-12", "dossier": None, "racine": [tmp_path / "pas-de-claude"], "machine": machine,
            "out": tmp_path / machine, "mix": mc.MIX_DEFAUT, "methode": mc.METHODE_DEFAUT, "codex": codex, "langues": "fr,en,de"}
    base.update(autres)
    return Namespace(**base)


def bilan_json(dossier: Path, nom: str) -> dict:
    return json.loads((dossier / nom).read_text(encoding="utf-8"))


def bloc(bilan: dict, modele: str) -> dict:
    return next(m for m in bilan["modeles"] if m["modele"] == modele)


# --- Lecture, dédoublonnage, cumuls ---
def test_collecte_dedoublonne_records_et_ignore_token_count_repetes():
    appels, infos = mcx.collecter(FIXTURES)
    records = [a for a in appels if a["session"].startswith("sess-a")]
    # resp-1..4 une seule fois chacun, malgré resp-2 recopié dans la reprise et les token_count réémis.
    assert [a["ts"] for a in records] == ["2026-11-30T23:59:59.000Z", "2026-12-01T00:00:00.000Z",
                                          "2026-12-01T10:00:00.000Z", "2026-12-02T08:00:00.000Z"]
    # 1 record recopié + 1 cumul répété (session B)
    assert infos["doublons_ignores"] == 2
    assert infos["anomalies"] == {"cumul_en_baisse": 1, "ligne_illisible": 1}
    assert infos["versions_cli"] == ["0.150.0", "0.174.0-alpha.17"]


def test_cumuls_deltas_baisse_et_total_seul():
    appels, _ = mcx.collecter(FIXTURES)
    b = [a for a in appels if a["session"].startswith("sess-b")]
    assert [(a["entree"], a["lu"], a["sortie"], a["raisonnement"], a["non_ventiles"]) for a in b] == [
        (1000, 0, 100, 0, 0),   # premier cumul
        (0, 500, 50, 10, 0),    # +500 d'input dont 500 en cache
        (400, 100, 50, 0, 0),   # après la baisse : delta depuis la nouvelle base (200 -> 700)
        (0, 0, 0, 0, 130),      # total seul : non ventilé
    ]
    c = [a for a in appels if a["session"].startswith("sess-c")]
    assert [a["non_ventiles"] for a in c] == [5000, 3000]
    assert {a["modele"] for a in c} == {mcx.MODELE_INCONNU}


def test_valeurs_invalides_champs_absents_et_inconnus(tmp_path):
    def rec(rid, usage, ts="2026-12-05T10:00:00Z"):
        return json.dumps({"timestamp": ts, "type": "token_usage_record", "inconnu": 1,
                           "payload": {"model": "gpt-6-luna", "response_id": rid, "session_id": "s", "usage": usage}})

    complet = {"input_tokens": 100, "cached_input_tokens": 0, "cache_write_input_tokens": 0, "output_tokens": 10}
    lignes = [
        rec("ok", {**complet, "nouveau_champ": 7}),
        rec("negatif", {**complet, "output_tokens": -5}),
        rec("texte", {**complet, "input_tokens": "beaucoup"}),
        rec("sans-cache-write", {"input_tokens": 100, "cached_input_tokens": 0, "output_tokens": 10}),
        rec("incoherent", {**complet, "cached_input_tokens": 150}),
        rec("sans-usage", None),
        rec("sans-date", complet, ts="pas une date"),
        json.dumps({"type": "event_msg", "payload": {"type": "token_count", "info": None}}),
        json.dumps(["pas", "un", "objet"]),
    ]
    (tmp_path / "s.jsonl").write_text("\n".join(lignes) + "\n{tronqu", encoding="utf-8")
    appels, infos = mcx.collecter(tmp_path)
    assert infos["anomalies"] == {"entree_negative": 1, "horodatage_invalide": 1, "ligne_illisible": 2,
                                  "usage_absent": 1, "valeur_invalide": 2}
    assert [a["complet"] for a in appels] == [True, False, False, False, True]
    blocs = mcx.par_modele(appels, "impactia")
    assert len(blocs) == 1 and blocs[0]["appels"] == 5 and blocs[0]["appels_incomplets"] == 3
    assert blocs[0]["cout"] is None and blocs[0]["cout_sans_cache"] is None
    assert blocs[0]["statut"]["cout"] == "indisponible"
    assert "appels aux categories de tokens absentes ou invalides" in blocs[0]["statut"]["raisons"]
    # input 100 < cached 150 : entrée bornée à 0, le cache reste compté.
    assert (appels[-1]["entree"], appels[-1]["lu"]) == (0, 150)


def test_modele_du_turn_context_si_le_record_n_en_a_pas(tmp_path):
    lignes = [
        {"timestamp": "2026-12-05T09:00:00Z", "type": "turn_context", "payload": {"model": "gpt-6-luna"}},
        {"timestamp": "2026-12-05T09:00:01Z", "type": "token_usage_record",
         "payload": {"response_id": "r", "usage": {"input_tokens": 1, "cached_input_tokens": 0,
                                                    "cache_write_input_tokens": 0, "output_tokens": 1}}},
    ]
    (tmp_path / "rollout-x.jsonl").write_text("\n".join(json.dumps(l) for l in lignes), encoding="utf-8")
    appels, _ = mcx.collecter(tmp_path)
    assert [(a["modele"], a["session"]) for a in appels] == [("gpt-6-luna", "rollout-x")]


def test_horodatage_normalise_en_utc():
    assert mcx.horodatage("2026-12-01T01:30:00+02:00") == "2026-11-30T23:30:00.000Z"
    assert mcx.horodatage("2026-12-01T00:00:00.1234567Z") == "2026-12-01T00:00:00.123Z"
    assert mcx.horodatage("2026-12-01") == "2026-12-01T00:00:00.000Z"
    assert mcx.horodatage("hier") is None and mcx.horodatage(None) is None
    # Hors plage une fois ramené en UTC : illisible, pas d'OverflowError qui ferait tomber tout le bilan.
    assert mcx.horodatage("0001-01-01T00:00:00+01:00") is None
    assert mcx.horodatage("9999-12-31T23:59:59-01:00") is None


def _rec(rid, usage, ts="2026-12-05T10:00:00Z", session="s"):
    return {"timestamp": ts, "type": "token_usage_record",
            "payload": {"model": "gpt-6-luna", "response_id": rid, "session_id": session, "usage": usage}}


COMPLET = {"input_tokens": 100, "cached_input_tokens": 0, "cache_write_input_tokens": 0, "output_tokens": 10,
           "total_tokens": 110}


def test_journaux_hostiles_comptes_sans_faire_tomber_le_bilan(tmp_path):
    lignes = [json.dumps(_rec("ok", COMPLET)),
              json.dumps(_rec("hors-plage", COMPLET, ts="0001-01-01T00:00:00+01:00")),
              json.dumps(_rec("enorme", {**COMPLET, "input_tokens": 10**400})),
              "[" * 100000]
    # BOM en tête : la première ligne reste lisible.
    (tmp_path / "s.jsonl").write_text("\n".join(lignes), encoding="utf-8-sig")
    appels, infos = mcx.collecter(tmp_path)
    assert infos["anomalies"] == {"horodatage_invalide": 1, "ligne_illisible": 1, "valeur_invalide": 1}
    assert [a["complet"] for a in appels] == [True, False]
    blocs = mcx.par_modele(appels, "impactia")  # pas d'« int too large to convert to float »
    assert blocs[0]["cout"] is None and blocs[0]["appels_incomplets"] == 1


def test_session_coupee_records_d_un_fichier_sans_token_count(tmp_path):
    # Fichier 1 : records sans token_count ; fichier 2 : records et cumul couvrant les deux fichiers.
    meta = json.dumps({"timestamp": "2026-12-05T09:00:00Z", "type": "session_meta", "payload": {"id": "s"}})
    cumul = {"timestamp": "2026-12-05T12:00:00Z", "type": "event_msg",
             "payload": {"type": "token_count", "info": {"total_token_usage": {**COMPLET, "total_tokens": 220}}}}
    (tmp_path / "a.jsonl").write_text("\n".join([meta, json.dumps(_rec("r1", COMPLET))]), encoding="utf-8")
    (tmp_path / "b.jsonl").write_text("\n".join([meta, json.dumps(_rec("r2", COMPLET, ts="2026-12-05T11:00:00Z")),
                                                 json.dumps(cumul)]), encoding="utf-8")
    _, infos = mcx.collecter(tmp_path)
    assert "records_manquants" not in infos["anomalies"]


def test_premier_cumul_a_zero_n_est_pas_une_repetition(tmp_path):
    def cumul(ts, total):
        return json.dumps({"timestamp": ts, "type": "event_msg", "payload": {"type": "token_count", "info": {
            "total_token_usage": {"input_tokens": total, "cached_input_tokens": 0, "output_tokens": 0,
                                  "total_tokens": total}}}})
    (tmp_path / "s.jsonl").write_text("\n".join([cumul("2026-12-05T09:00:00Z", 0), cumul("2026-12-05T09:01:00Z", 50),
                                                 cumul("2026-12-05T09:02:00Z", 50)]), encoding="utf-8")
    _, infos = mcx.collecter(tmp_path)
    assert infos["doublons_ignores"] == 1


# --- Coût ---
def test_cout_appel_long_contexte_au_dela_de_272k():
    tarif = mcx.lire_grille()["modeles"]["gpt-6-luna"]
    base = {"entree": 200_000, "ecrit_5m": 0, "lu": 72_000, "sortie": 1000}
    # 272 000 tokens d'entrée pile : tarif normal.
    parts, sans_cache = mcx.cout_appel({**base, "contexte": 272_000}, tarif)
    assert parts == pytest.approx({"entree": 0.02, "ecriture": 0.0, "lecture": 0.00072, "sortie": 0.0005})
    assert sans_cache == pytest.approx(0.0272)
    # Un token de plus : entrée et cache x 2, sortie x 1,5 pour toute la requête.
    parts, sans_cache = mcx.cout_appel({**base, "lu": 72_001, "contexte": 272_001}, tarif)
    assert parts == pytest.approx({"entree": 0.04, "ecriture": 0.0, "lecture": 0.00144002, "sortie": 0.00075})
    assert sans_cache == pytest.approx(0.0544002)


def test_grille_openai_datee_sourcee_et_mappage_exact():
    grille = mcx.lire_grille()
    assert grille["verifie_le"] == "2026-12-10" and grille["source"].startswith("https://developers.openai.com/")
    assert set(grille["modeles"]) == {"gpt-6-luna"}
    assert grille["modeles"]["gpt-6-luna"]["ecriture_cache"] == pytest.approx(1.25 * grille["modeles"]["gpt-6-luna"]["entree"])
    appel = mcx.normaliser({"input": 10, "cached": 0, "cache_write": 0, "output": 1, "reasoning": 0, "total": 11},
                           False, "2026-12-05T00:00:00.000Z", "gpt-6-luna-mini", "s", Counter())
    # Un nom voisin n'hérite pas du tarif.
    assert mcx.par_modele([appel], "ecologits")[0]["cout"] is None


# --- Bilan mensuel ---
NON_VENTILES = 8130  # non ventilés de la période : 5000 + 3000 sans modèle connu, 130 de gpt-6-luna
def test_bilan_codex_deux_modeles_cout_et_impact(tmp_path, capsys):
    assert bt.commande_collecte(options(tmp_path)) == 0
    bilan = bilan_json(tmp_path / "pc-codex", "2026-12-pc-codex.json")
    assert bilan["sources"] == ["codex"]
    # Les tokens seulement non ventilés (modèle « inconnu ») ne font pas de ligne de modèle : en-tête codex seulement.
    assert [m["modele"] for m in bilan["modeles"]] == ["gpt-6-luna", "gpt-x-test"]
    luna = bloc(bilan, "gpt-6-luna")
    assert (luna["appels"], luna["entree"], luna["lu"], luna["ecrit_5m"], luna["sortie"], luna["raisonnement"],
            luna["tokens_non_ventiles"]) == (5, 201_700, 102_100, 200, 1500, 110, 130)
    # Calcul à la main (USD par Mtok : 0,10 / 0,01 / 0,125 / 0,50) :
    # resp-2 (300 000 > 272 000, x2 et x1,5) : 200 000 x 0,2 + 100 000 x 0,02 + 1000 x 0,75
    # resp-4 : 300 x 0,1 + 200 x 0,125 + 1500 x 0,01 + 300 x 0,5 ; cumuls B : 1000/100, 0/500/50, 400/100/50.
    attendu = {
        "entree": (200_000 * 0.2 + 300 * 0.1 + 1000 * 0.1 + 400 * 0.1) / 1e6,
        "ecriture": 200 * 0.125 / 1e6,
        "lecture": (100_000 * 0.02 + 1500 * 0.01 + 500 * 0.01 + 100 * 0.01) / 1e6,
        "sortie": (1000 * 0.75 + 300 * 0.5 + 100 * 0.5 + 50 * 0.5 + 50 * 0.5) / 1e6,
    }
    assert luna["cout"] == pytest.approx(attendu, abs=1e-9)
    assert luna["cout_sans_cache"] == pytest.approx((300_000 * 0.2 + 2000 * 0.1 + 1000 * 0.1 + 500 * 0.1 + 500 * 0.1) / 1e6)
    assert luna["statut"] == {"tokens": "observe", "cout": "calcule", "impact": "indisponible",
                              "raisons": ["tokens non ventiles exclus du cout et de l'impact",
                                          f"impact : parametres du modele inconnus pour {mc.METHODE_DEFAUT}"]}
    assert luna["tarif"]["grille"] == "tarifs-openai.json" and luna["tarif"]["verifie_le"] == "2026-12-10"
    test = bloc(bilan, "gpt-x-test")
    assert test["cout"] is None and test["cout_sans_cache"] is None and test["tarif"] is None
    assert test["statut"]["raisons"][0] == "modele absent de tarifs-openai.json"
    assert all(m["impact"] is None and m["statut"]["impact"] == "indisponible" for m in bilan["modeles"])
    assert bilan["prix"] == {}
    assert bilan["cout_partiel"] is True and bilan["modeles_sans_cout"] == ["gpt-x-test"]
    assert bilan["impact_partiel"] is True and bilan["modeles_sans_impact"] == ["gpt-6-luna", "gpt-x-test"]
    assert bilan["codex"] == {"repertoire_type": "option", "sessions": 3, "appels": 6, "tokens_non_ventiles": NON_VENTILES, "doublons_ignores": 2,
                              "anomalies": {"cumul_en_baisse": 1, "ligne_illisible": 1},
                              "versions_cli": ["0.150.0", "0.174.0-alpha.17"],
                              "note": f"Coût Codex : {mcx.LIBELLE_COUT}. Impact non calculé. {mcx.PORTEE_COMPTEURS}"}
    assert (bilan["premier_appel"], bilan["dernier_appel"]) == ("2026-12-01T00:00:00.000Z", "2026-12-04T10:02:00.000Z")
    sortie = capsys.readouterr().out
    assert "indispo." in sortie and LIBELLES["fr"] in sortie and "gpt-x-test" in sortie


@pytest.mark.parametrize("periode,attendus", [
    ({"mois": "2026-11"}, ["2026-11-30T23:59:59.000Z"]),
    ({"mois": None, "du": "2026-11-30", "au": "2026-11-30"}, ["2026-11-30T23:59:59.000Z"]),
    ({"mois": None, "du": "2026-12-01", "au": "2026-12-01"}, ["2026-12-01T00:00:00.000Z", "2026-12-01T10:00:00.000Z"]),
])
def test_bornes_de_periode(tmp_path, periode, attendus):
    assert bt.commande_collecte(options(tmp_path, **periode)) == 0
    (chemin,) = (tmp_path / "pc-codex").glob("*.json")
    bilan = json.loads(chemin.read_text(encoding="utf-8"))
    assert sum(m["appels"] for m in bilan["modeles"]) == len(attendus)
    assert (bilan["premier_appel"], bilan["dernier_appel"]) == (attendus[0], attendus[-1])


def test_aucune_fuite_de_contenu(tmp_path, capsys):
    assert bt.commande_collecte(options(tmp_path)) == 0
    textes = [capsys.readouterr().out] + [f.read_text(encoding="utf-8") for f in (tmp_path / "pc-codex").iterdir()]
    assert len(textes) == 5  # console, JSON, trois pages
    for texte in textes:
        for sentinelle in SENTINELLES + (str(FIXTURES), "resp-", "sess-"):
            assert sentinelle not in texte


def test_pages_html_portent_le_libelle_et_l_etiquette(tmp_path):
    assert bt.commande_collecte(options(tmp_path)) == 0
    dossier = tmp_path / "pc-codex"
    for langue, nom in (("fr", "2026-12-pc-codex.html"), ("en", "2026-12-pc-codex.en.html"), ("de", "2026-12-pc-codex.de.html")):
        page = (dossier / nom).read_text(encoding="utf-8")
        assert LIBELLES[langue] in page
        assert "Claude Code" not in page and "~/.codex/sessions" in page
    fr = (dossier / "2026-12-pc-codex.html").read_text(encoding="utf-8")
    assert "Bilan Codex" in fr and 'const INDISPO="indisponible"' in fr
    assert 'const INDISPO="unavailable"' in (dossier / "2026-12-pc-codex.en.html").read_text(encoding="utf-8")
    assert 'const INDISPO="nicht verfügbar"' in (dossier / "2026-12-pc-codex.de.html").read_text(encoding="utf-8")


def test_etiquette_combinee_et_page_sans_codex_inchangee():
    gabarit = bt.lire_gabarit()
    sans = bt.page_html({"sources": ["claude-code"], "modeles": []}, "fr", None, gabarit)
    assert "Claude Code + Codex" not in sans and "~/.codex" not in sans
    mixte = bt.page_html({"sources": ["claude-code", "vibe", "codex"], "modeles": []}, "fr", None, gabarit)
    assert "Bilan Claude Code + Mistral Vibe + Codex" in mixte
    assert ("(<code>~/.claude/projects</code> + <code>~/.vibe/logs/session/unified</code> + <code>~/.codex/sessions</code>)"
            in mixte)
    assert "<code>CLAUDE.md</code>" in mixte and "AGENTS.md" not in mixte
    seul = bt.page_html({"sources": ["codex"], "modeles": []}, "fr", None, gabarit)
    assert "<code>AGENTS.md</code>" in seul and "CLAUDE.md" not in seul and "~/.claude/projects" not in seul
    vibe = bt.page_html({"sources": ["claude-code", "vibe"], "modeles": []}, "fr", None, gabarit)
    assert "Claude Code + Mistral Vibe" in vibe and "Codex +" not in vibe


def test_repertoire_par_defaut_suit_codex_home(tmp_path, monkeypatch):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "maison-codex"))
    assert bt.repertoire_codex("") == (tmp_path / "maison-codex" / "sessions", "CODEX_HOME")
    monkeypatch.delenv("CODEX_HOME")
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path / "moi"))
    assert bt.repertoire_codex("") == (tmp_path / "moi" / ".codex" / "sessions", "defaut")
    assert bt.repertoire_codex(None) == (None, None)
    assert bt.repertoire_codex("ailleurs") == (Path("ailleurs"), "option")


def test_option_codex_sans_valeur_lit_codex_home(tmp_path, monkeypatch):
    maison = tmp_path / "maison"
    shutil.copytree(FIXTURES, maison / "sessions")
    monkeypatch.setenv("CODEX_HOME", str(maison))
    monkeypatch.setattr(sys, "argv", ["bilan_tokens.py", "--codex", "--mois", "2026-12", "--machine", "pc",
                                      "--racine", str(tmp_path / "rien"), "--out", str(tmp_path / "out"), "--langues", "fr"])
    assert bt.main() == 0
    bilan = bilan_json(tmp_path / "out", "2026-12-pc.json")
    assert bilan["codex"]["repertoire_type"] == "CODEX_HOME" and bilan["codex"]["appels"] == 6


def test_dossier_absent_ou_sans_usage(tmp_path, capsys):
    assert bt.commande_collecte(options(tmp_path, codex=str(tmp_path / "absent"))) == 1
    assert "Aucun dossier de sessions Codex" in capsys.readouterr().err
    vide = tmp_path / "vide"
    vide.mkdir()
    (vide / "rollout.jsonl").write_text(json.dumps({"type": "response_item", "payload": {"text": "SENTINELLE"}}) + "\n", encoding="utf-8")
    assert bt.commande_collecte(options(tmp_path, codex=str(vide))) == 1
    err = capsys.readouterr().err
    assert "Aucun usage Codex reconnaissable" in err and "Aucun appel pour 2026-12" in err


def test_codex_et_claude_code_ensemble(tmp_path):
    racine = tmp_path / "projects"
    (racine / "C--depot").mkdir(parents=True)
    ligne = {"timestamp": "2026-12-06T10:00:00Z", "message": {"role": "assistant", "id": "m1", "model": "claude-sonnet-5-5",
             "content": [{"type": "text", "text": "x" * 220}],
             "usage": {"input_tokens": 100, "output_tokens": 100, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}}}
    (racine / "C--depot" / "s.jsonl").write_text(json.dumps(ligne) + "\n", encoding="utf-8")
    assert bt.commande_collecte(options(tmp_path, racine=[racine])) == 0
    bilan = bilan_json(tmp_path / "pc-codex", "2026-12-pc-codex.json")
    assert bilan["sources"] == ["claude-code", "codex"]
    claude = bloc(bilan, "claude-sonnet-5-5")
    assert "source" not in claude and claude["cout"]["sortie"] > 0
    assert list(bilan["prix"]) == ["claude-sonnet-5-5"]
    assert bilan["modeles_sans_impact"] == ["gpt-6-luna", "gpt-x-test"]


# --- Fusion ---
def test_fusion_codex_deux_machines_et_claude_seul(tmp_path):
    for machine in ("pc1", "pc2"):
        assert bt.commande_collecte(options(tmp_path, machine=machine, langues="fr")) == 0
    racine = tmp_path / "projects"
    (racine / "C--depot").mkdir(parents=True)
    ligne = {"timestamp": "2026-12-06T10:00:00Z", "message": {"role": "assistant", "id": "m1", "model": "claude-sonnet-5-5",
             "content": [{"type": "text", "text": "x" * 220}],
             "usage": {"input_tokens": 100, "output_tokens": 100, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}}}
    (racine / "C--depot" / "s.jsonl").write_text(json.dumps(ligne) + "\n", encoding="utf-8")
    assert bt.commande_collecte(options(tmp_path, machine="pc3", racine=[racine], codex=None, langues="fr")) == 0
    j = [str(tmp_path / m / f"2026-12-{m}.json") for m in ("pc1", "pc2", "pc3")]
    assert bt.commande_fusion(Namespace(fusionner=j, out=tmp_path / "fusion", langues="fr")) == 0
    seul = bilan_json(tmp_path / "pc1", "2026-12-pc1.json")
    consolide = bilan_json(tmp_path / "fusion", "2026-12-consolide.json")
    assert consolide["sources"] == ["claude-code", "codex"]
    luna, luna_seul = bloc(consolide, "gpt-6-luna"), bloc(seul, "gpt-6-luna")
    for champ in ("appels", "entree", "lu", "ecrit_5m", "sortie", "raisonnement", "tokens_non_ventiles"):
        assert luna[champ] == 2 * luna_seul[champ]
    assert luna["cout"] == pytest.approx({k: 2 * v for k, v in luna_seul["cout"].items()})
    assert bloc(consolide, "gpt-x-test")["cout"] is None and bloc(consolide, "gpt-x-test")["statut"]["cout"] == "indisponible"
    assert bloc(consolide, "claude-sonnet-5-5")["appels"] == 1
    assert consolide["codex"]["sessions"] == 6 and consolide["codex"]["appels"] == 12
    assert consolide["codex"]["anomalies"] == {"cumul_en_baisse": 2, "ligne_illisible": 2}
    assert consolide["modeles_sans_cout"] == ["gpt-x-test"]
    assert consolide["codex"]["tokens_non_ventiles"] == 2 * seul["codex"]["tokens_non_ventiles"] == 2 * NON_VENTILES
    pc1, pc3 = consolide["par_machine"][0], consolide["par_machine"][2]
    assert pc1["cout_partiel"] is True and pc1["modeles_sans_cout"] == ["gpt-x-test"]
    assert sum(pc1["cout"].values()) == pytest.approx(sum(luna_seul["cout"].values()))
    assert pc1["impact"] is None  # aucun bloc de pc1 n'a d'impact : pas de somme à 0
    assert "cout_partiel" not in pc3 and pc3["impact"] is not None
    with pytest.raises(SystemExit, match="Machine présente plusieurs fois"):
        bt.commande_fusion(Namespace(fusionner=[j[0], j[0]], out=tmp_path / "ko"))


def test_sommer_blocs_codex_null_l_emporte():
    calcule = {"modele": "gpt-6-luna", "source": "codex", **dict.fromkeys(mcx.CHAMPS_SOMMES, 1),
               "cout": {p: 0.5 for p in mcx.POSTES}, "cout_sans_cache": 1.0, "impact": None,
               "statut": mcx.statut({}, ["a"]), "tarif": {"grille": "tarifs-openai.json"}}
    indispo = {**calcule, "cout": None, "cout_sans_cache": None, "statut": mcx.statut(None, ["b"]), "tarif": None}
    (somme,) = mcx.sommer_blocs([[calcule], [indispo]])
    assert somme["appels"] == 2 and somme["cout"] is None and somme["cout_sans_cache"] is None
    assert somme["statut"] == {"tokens": "observe", "cout": "indisponible", "impact": "indisponible", "raisons": ["a", "b"]}
    assert somme["tarif"] == {"grille": "tarifs-openai.json"}
    (deux,) = mcx.sommer_blocs([[calcule], [calcule]])
    assert deux["cout"] == {p: 1.0 for p in mcx.POSTES} and deux["cout_sans_cache"] == 2.0
    assert calcule["appels"] == 1  # les blocs d'entrée ne sont pas modifiés


# --- Revue passe 1 ---
def _record(rid, session, usage, ts="2026-12-05T10:00:00Z"):
    return json.dumps({"timestamp": ts, "type": "token_usage_record",
                       "payload": {"model": "gpt-6-luna", "response_id": rid, "session_id": session, "usage": usage}})


def _cumul(total, ts):
    return json.dumps({"timestamp": ts, "type": "event_msg",
                       "payload": {"type": "token_count", "info": {"total_token_usage": total}}})


USAGE = {"input_tokens": 100, "cached_input_tokens": 0, "cache_write_input_tokens": 0, "output_tokens": 10,
         "total_tokens": 110}


def test_infini_et_nan_sont_des_anomalies_pas_des_exceptions(tmp_path):
    lignes = ['{"timestamp": "2026-12-05T10:00:00Z", "type": "token_usage_record", "payload": {"model": "gpt-6-luna",'
              f' "response_id": "r{i}", "session_id": "s", "usage": {{"input_tokens": {v}, "output_tokens": 1}}}}}}'
              for i, v in enumerate(("Infinity", "NaN", "-Infinity"))]
    (tmp_path / "s.jsonl").write_text("\n".join(lignes), encoding="utf-8")
    appels, infos = mcx.collecter(tmp_path)
    assert infos["anomalies"]["valeur_invalide"] == 3
    assert [a["complet"] for a in appels] == [False, False, False]
    assert mcx.par_modele(appels, "impactia")[0]["cout"] is None


def test_meme_response_id_sous_deux_sessions_compte_une_fois(tmp_path):
    (tmp_path / "a.jsonl").write_text(_record("resp-x", "sess-1", USAGE), encoding="utf-8")
    (tmp_path / "b.jsonl").write_text(_record("resp-x", "sess-fork", USAGE), encoding="utf-8")
    appels, infos = mcx.collecter(tmp_path)
    assert len(appels) == 1 and infos["doublons_ignores"] == 1


def test_cumul_superieur_aux_records_signale_des_records_manquants(tmp_path):
    lignes = [_record("r1", "s", USAGE, "2026-12-05T10:00:00Z"), _cumul({"total_tokens": 110}, "2026-12-05T10:00:01Z"),
              _cumul({"total_tokens": 110}, "2026-12-05T10:00:02Z")]  # token_count réémis : normal
    (tmp_path / "ok.jsonl").write_text("\n".join(lignes), encoding="utf-8")
    assert "records_manquants" not in mcx.collecter(tmp_path)[1]["anomalies"]
    lignes = [_record("r2", "t", USAGE, "2026-12-05T11:00:00Z"), _cumul({"total_tokens": 500}, "2026-12-05T11:00:05Z")]
    (tmp_path / "trou.jsonl").write_text("\n".join(lignes), encoding="utf-8")
    appels, infos = mcx.collecter(tmp_path)
    assert infos["anomalies"]["records_manquants"] == 1
    assert sum(a["entree"] + a["sortie"] for a in appels) == 220  # rien d'ajouté depuis le cumul


def test_cumul_sans_total_mais_ventile_reste_compte(tmp_path):
    sans_total = {k: v for k, v in USAGE.items() if k != "total_tokens"}
    lignes = [_cumul(sans_total, "2026-12-05T10:00:00Z"),
              _cumul({**sans_total, "input_tokens": 300, "output_tokens": 30}, "2026-12-05T10:01:00Z")]
    (tmp_path / "old.jsonl").write_text("\n".join(lignes), encoding="utf-8")
    appels, infos = mcx.collecter(tmp_path)
    assert [(a["entree"], a["sortie"]) for a in appels] == [(100, 10), (200, 20)]
    assert "cumul_sans_total" not in infos["anomalies"]


def test_fichier_illisible_compte_en_anomalie(tmp_path, monkeypatch):
    (tmp_path / "a.jsonl").write_text(_record("r", "s", USAGE), encoding="utf-8")
    (tmp_path / "b.jsonl").write_text(_record("r2", "s", USAGE), encoding="utf-8")
    ouvrir = Path.open

    def refuser(self, *args, **kwargs):
        if self.name == "b.jsonl":
            raise PermissionError("verrou")
        return ouvrir(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", refuser)
    appels, infos = mcx.collecter(tmp_path)
    assert len(appels) == 1 and infos["anomalies"] == {"fichier_illisible": 1}


def _meta(session):
    return json.dumps({"timestamp": "2026-12-05T09:00:00Z", "type": "session_meta", "payload": {"id": session}})


def test_records_manquants_regroupe_les_reprises_par_session(tmp_path):
    (tmp_path / "a.jsonl").write_text("\n".join([_meta("S"), _record("r1", "S", USAGE, "2026-12-05T10:00:00Z"),
                                                 _cumul({"total_tokens": 110}, "2026-12-05T10:00:01Z")]), encoding="utf-8")
    # Reprise qui recopie r1 : 220 = r1 + r2, pas d'anomalie ni de double compte.
    (tmp_path / "b.jsonl").write_text("\n".join([_meta("S"), _record("r1", "S", USAGE, "2026-12-05T10:00:00Z"),
                                                 _record("r2", "S", USAGE, "2026-12-05T11:00:00Z"),
                                                 _cumul({"total_tokens": 220}, "2026-12-05T11:00:01Z")]), encoding="utf-8")
    appels, infos = mcx.collecter(tmp_path)
    assert len(appels) == 2 and "records_manquants" not in infos["anomalies"]
    # Reprise sans aucun record dont le cumul dépasse les records de la session : signalée.
    (tmp_path / "c.jsonl").write_text("\n".join([_meta("S"), _cumul({"total_tokens": 900}, "2026-12-05T12:00:00Z")]),
                                     encoding="utf-8")
    appels, infos = mcx.collecter(tmp_path)
    assert len(appels) == 2 and infos["anomalies"]["records_manquants"] == 1


def test_entier_demesure_ne_fait_pas_tomber_le_bilan(tmp_path):
    ligne = ('{"timestamp": "2026-12-05T10:00:00Z", "type": "token_usage_record", "payload": {"model": "gpt-6-luna",'
             ' "response_id": "r", "usage": {"input_tokens": ' + "9" * 400 + ', "output_tokens": 1}}}')
    (tmp_path / "s.jsonl").write_text(ligne, encoding="utf-8")
    appels, _ = mcx.collecter(tmp_path)
    assert len(appels) == 1 and not appels[0]["complet"]


def test_periode_seulement_non_ventilee_ne_fait_pas_de_bilan(tmp_path, capsys):
    jour = tmp_path / "sessions" / "2026" / "11" / "01"
    jour.mkdir(parents=True)
    cumul = {"input_tokens": 0, "cached_input_tokens": 0, "cache_write_input_tokens": 0, "output_tokens": 0,
             "reasoning_output_tokens": 0, "total_tokens": 3000}
    lignes = [{"timestamp": "2026-11-01T10:00:00Z", "type": "session_meta", "payload": {"id": "a"}},
              {"timestamp": "2026-11-01T10:01:00Z", "type": "event_msg",
               "payload": {"type": "token_count", "info": {"total_token_usage": cumul}}}]
    (jour / "rollout-a.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lignes), encoding="utf-8")
    assert bt.commande_collecte(options(tmp_path, codex=str(tmp_path / "sessions"), mois="2026-11")) == 1
    assert "3 000 tokens Codex non ventilés seulement" in capsys.readouterr().err
    assert not (tmp_path / "pc-codex").exists()
