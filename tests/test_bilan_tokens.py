"""Tests de scripts/bilan_tokens.py sur des transcriptions jsonl synthétiques (tmp_path)."""

from __future__ import annotations

import json
import re
import sys
from argparse import Namespace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import bilan_tokens as bt
import mesurer_couts as mc


@pytest.fixture(autouse=True)
def _sans_gabarit_de_remplacement(monkeypatch):
    """Un gabarit personnel défini sur le poste ne doit pas changer le résultat des tests."""
    monkeypatch.delenv(bt.ENV_GABARIT, raising=False)


def ligne(ts: str, mid: str, modele: str, texte: str = "x" * 220, **usage) -> str:
    base_usage = {
        "input_tokens": 1000,
        "output_tokens": 50,
        "cache_creation_input_tokens": 0,
        "cache_read_input_tokens": 2000,
        "inference_geo": "global",
    }
    base_usage.update(usage)
    entree = {
        "timestamp": ts,
        "message": {
            "role": "assistant",
            "id": mid,
            "model": modele,
            "content": [{"type": "text", "text": texte}],
            "usage": base_usage,
        },
    }
    return json.dumps(entree)


@pytest.fixture()
def racine(tmp_path):
    racine = tmp_path / "projects"
    racine.mkdir()
    depot_a = Path("C:/depot/projetA") if sys.platform == "win32" else Path("/depot/projetA")
    dossier_a = mc.dossier_transcriptions(depot_a, racine)
    dossier_a.mkdir(parents=True)
    (dossier_a / "session1" / "subagents").mkdir(parents=True)

    lignes_session1 = [
        ligne("2026-10-01T10:00:00Z", "msg1", "claude-opus-5-5", input_tokens=1000, cache_creation_input_tokens=500, cache_read_input_tokens=2000, output_tokens=100),
        ligne("2026-10-02T10:00:00Z", "msgDUP", "claude-opus-5-5", input_tokens=200, cache_creation_input_tokens=0, cache_read_input_tokens=300, output_tokens=20),
        ligne("2026-10-01T11:00:00Z", "<synthetic>", "claude-opus-5-5", input_tokens=5, cache_creation_input_tokens=0, cache_read_input_tokens=0, output_tokens=5),
        ligne("2026-09-30T23:00:00Z", "msgSep", "claude-opus-5-5", input_tokens=10, cache_creation_input_tokens=0, cache_read_input_tokens=0, output_tokens=10),
    ]
    (dossier_a / "session1.jsonl").write_text("\n".join(lignes_session1) + "\n", encoding="utf-8")

    lignes_sous_agent = [
        ligne("2026-10-03T09:00:00Z", "msgSub1", "claude-sonnet-5-5", input_tokens=300, cache_creation_input_tokens=100, cache_read_input_tokens=500, output_tokens=30),
        # même id que dans session1.jsonl, mais horodaté plus tard : ne doit pas être recompté.
        ligne("2026-10-02T12:00:00Z", "msgDUP", "claude-opus-5-5", input_tokens=9999, cache_creation_input_tokens=9999, cache_read_input_tokens=9999, output_tokens=9999),
    ]
    (dossier_a / "session1" / "subagents" / "agent-aaa.jsonl").write_text("\n".join(lignes_sous_agent) + "\n", encoding="utf-8")

    depot_b = Path("C:/depot/projetB") if sys.platform == "win32" else Path("/depot/projetB")
    dossier_b = mc.dossier_transcriptions(depot_b, racine)
    dossier_b.mkdir(parents=True)
    (dossier_b / "session2.jsonl").write_text(
        ligne("2026-10-05T08:00:00Z", "msgB1", "claude-haiku-5-5", input_tokens=400, cache_creation_input_tokens=0, cache_read_input_tokens=0, output_tokens=40) + "\n",
        encoding="utf-8",
    )
    return racine, depot_a, depot_b


def test_projets_retenus_filtre_dossier(racine):
    racine_, depot_a, _depot_b = racine
    retenus = bt.projets_retenus(racine_, depot_a)
    assert len(retenus) == 1
    assert retenus[0].name.startswith(mc.dossier_transcriptions(depot_a, racine_).name)
    assert len(bt.projets_retenus(racine_, None)) == 2


def test_collecter_dedoublonne_filtre_mois_et_synthetic(racine):
    racine_, depot_a, _ = racine
    projets = bt.projets_retenus(racine_, depot_a)
    retenus = bt.collecter(projets, "2026-10")
    ids = {a["id"] for a in retenus}
    assert "<synthetic>" not in ids
    assert "msgSep" not in ids  # hors mois
    assert sum(1 for a in retenus if a["id"] == "msgDUP") == 1
    dup = next(a for a in retenus if a["id"] == "msgDUP")
    assert dup["entree"] == 200  # garde la première occurrence chronologique, pas la plus grosse
    assert {a["id"] for a in retenus} == {"msg1", "msgDUP", "msgSub1"}


def test_par_modele_agrege_et_cout_sans_cache(racine):
    racine_, depot_a, _ = racine
    retenus = bt.collecter(bt.projets_retenus(racine_, depot_a), "2026-10")
    modeles = bt.par_modele(retenus, mc.MIX_DEFAUT)
    noms = {m["modele"] for m in modeles}
    assert noms == {"claude-opus-5-5", "claude-sonnet-5-5"}
    opus = next(m for m in modeles if m["modele"] == "claude-opus-5-5")
    assert opus["appels"] == 2
    assert opus["entree"] == 1200
    tarif = mc.prix("claude-opus-5-5")
    assert opus["cout_sans_cache"] == pytest.approx((1200 + 500 + 2300) * tarif["entree"] / 1e6, rel=1e-6)
    for m in modeles:
        assert set(m["impact"]) == set(mc.GRANDEURS)


def test_commande_collecte_ecrit_json_et_html(racine, tmp_path):
    racine_, depot_a, _ = racine
    out = tmp_path / "out"
    options = Namespace(mois="2026-10", dossier=depot_a, racine=racine_, machine="pc-test", out=out, mix=mc.MIX_DEFAUT, methode=mc.METHODE_DEFAUT)
    assert bt.commande_collecte(options) == 0
    chemin_json = out / "2026-10-pc-test.json"
    chemin_html = out / "2026-10-pc-test.html"
    assert chemin_json.exists() and chemin_html.exists()
    bilan = json.loads(chemin_json.read_text(encoding="utf-8"))
    assert bilan["schema"] == 1
    assert bilan["machine"] == "pc-test"
    assert bilan["mois"] == "2026-10"
    assert bilan["premier_appel"] == "2026-10-01T10:00:00Z"
    assert bilan["dernier_appel"] == "2026-10-03T09:00:00Z"
    assert {m["modele"] for m in bilan["modeles"]} == {"claude-opus-5-5", "claude-sonnet-5-5"}
    assert "claude-opus-5-5" in bilan["prix"]
    assert bilan["methode"] == "impactia"

    html = chemin_html.read_text(encoding="utf-8")
    assert "__BILAN__" not in html
    assert "claude-opus-5-5" in html
    assert '"machine":"pc-test"' in html.replace(" ", "")
    for langue in ("en", "de"):
        traduite = (out / f"2026-10-pc-test.{langue}.html").read_text(encoding="utf-8")
        assert f'<html lang="{langue}">' in traduite and '"machine":"pc-test"' in traduite.replace(" ", "")
        for page in ("2026-10-pc-test.html", "2026-10-pc-test.en.html", "2026-10-pc-test.de.html"):
            assert f'href="{page}"' in traduite and f'href="{page}"' in html


def test_langues_limitees_au_francais(racine, tmp_path):
    racine_, depot_a, _ = racine
    out = tmp_path / "out"
    options = Namespace(mois="2026-10", dossier=depot_a, racine=racine_, machine="pc", out=out, mix=mc.MIX_DEFAUT,
                        methode=mc.METHODE_DEFAUT, langues="fr")
    assert bt.commande_collecte(options) == 0
    assert sorted(p.name for p in out.iterdir()) == ["2026-10-pc.html", "2026-10-pc.json"]
    assert 'class="lang"' not in (out / "2026-10-pc.html").read_text(encoding="utf-8")


def test_langues_demandees():
    assert bt.langues_demandees(None) == ("fr", "en", "de")
    assert bt.langues_demandees("de, en") == ("fr", "en", "de")
    assert bt.langues_demandees("en") == ("fr", "en")
    with pytest.raises(SystemExit):
        bt.langues_demandees("fr,it")


def test_fusion_somme_deux_machines(racine, tmp_path, capsys):
    """Deux machines sans session commune : les totaux sont la somme des deux, comme avant."""
    racine_, depot_a, depot_b = racine
    out1, out2, out_fusion = tmp_path / "pc1", tmp_path / "pc2", tmp_path / "fusion"
    bt.commande_collecte(Namespace(mois="2026-10", dossier=depot_a, racine=racine_, machine="pc1", out=out1, mix=mc.MIX_DEFAUT, methode=mc.METHODE_DEFAUT))
    bt.commande_collecte(Namespace(mois="2026-10", dossier=depot_b, racine=racine_, machine="pc2", out=out2, mix=mc.MIX_DEFAUT, methode=mc.METHODE_DEFAUT))
    j1, j2 = out1 / "2026-10-pc1.json", out2 / "2026-10-pc2.json"
    seul1, seul2 = json.loads(j1.read_text(encoding="utf-8")), json.loads(j2.read_text(encoding="utf-8"))
    assert set(seul1["sessions"]) == {"session1"} and set(seul2["sessions"]) == {"session2"}

    options = Namespace(fusionner=[str(j1), str(j2)], out=out_fusion)
    assert bt.commande_fusion(options) == 0
    assert "en double" not in capsys.readouterr().out
    chemin_json = out_fusion / "2026-10-consolide.json"
    chemin_html = out_fusion / "2026-10-consolide.html"
    assert chemin_json.exists() and chemin_html.exists()
    consolide = json.loads(chemin_json.read_text(encoding="utf-8"))
    assert consolide["machines"] == ["pc1", "pc2"]
    blocs1 = {m["modele"]: m for m in seul1["modeles"]}
    blocs2 = {m["modele"]: m for m in seul2["modeles"]}
    fusionnes = {m["modele"]: m for m in consolide["modeles"]}
    assert set(fusionnes) == set(blocs1) | set(blocs2)
    for nom in fusionnes:
        assert fusionnes[nom]["appels"] == blocs1.get(nom, {}).get("appels", 0) + blocs2.get(nom, {}).get("appels", 0)
        assert fusionnes[nom]["entree"] == blocs1.get(nom, {}).get("entree", 0) + blocs2.get(nom, {}).get("entree", 0)
    opus, opus_seul = fusionnes["claude-opus-5-5"], blocs1["claude-opus-5-5"]
    assert opus["appels"] == opus_seul["appels"]
    assert opus["cout"]["entree"] == pytest.approx(opus_seul["cout"]["entree"], rel=1e-9)
    assert len(consolide["par_machine"]) == 2

    html = chemin_html.read_text(encoding="utf-8")
    assert "__BILAN__" not in html
    assert '"machines":["pc1","pc2"]' in html.replace(" ", "")


def test_fusion_dossier_ignore_le_consolide(racine, tmp_path):
    """Un dossier donne ses ``<mois>-*.json`` ; le ``-consolide.json`` d'un run précédent est écarté."""
    racine_, depot_a, depot_b = racine
    synchro = tmp_path / "synchro"
    for machine, depot in (("pc1", depot_a), ("pc2", depot_b)):
        bt.commande_collecte(Namespace(mois="2026-10", dossier=depot, racine=racine_, machine=machine, out=synchro, mix=mc.MIX_DEFAUT, methode=mc.METHODE_DEFAUT))
    (synchro / "2026-10-consolide.json").write_text("pas du json", encoding="utf-8")
    assert [c.name for c in bt.developper_fusion([str(synchro)])] == ["2026-10-pc1.json", "2026-10-pc2.json"]
    sortie = tmp_path / "fusion"
    assert bt.commande_fusion(Namespace(fusionner=[str(synchro)], out=sortie, mois=None)) == 0
    consolide = json.loads((sortie / "2026-10-consolide.json").read_text(encoding="utf-8"))
    assert consolide["machines"] == ["pc1", "pc2"]


def test_fusion_dossier_ecarte_les_json_qui_ne_sont_pas_des_bilans_mensuels(tmp_path, capsys):
    """Bilans de période, mois invalide, JSON sans schéma ou illisible : écartés (avertissement pour les JSON), pas d'arrêt."""
    bon = json.dumps({"schema": bt.SCHEMA})
    for nom in ("2026-12-pc1.json", "2026-12-PC2.json", "2026-12-01_2026-12-15-pc2.json", "2026-13-pc1.json"):
        (tmp_path / nom).write_text(bon, encoding="utf-8")
    (tmp_path / "2026-12-comparaison.json").write_text('{"x": 1}', encoding="utf-8")
    (tmp_path / "2026-12-casse.json").write_text("pas du json", encoding="utf-8")
    assert [c.name for c in bt.developper_fusion([str(tmp_path)])] == ["2026-12-PC2.json", "2026-12-pc1.json"]
    err = capsys.readouterr().err
    assert "2026-12-comparaison.json écarté" in err and "2026-12-casse.json écarté" in err


def test_fusion_dossier_vide_et_melange_fichier_dossier(tmp_path, capsys):
    """Dossier vide : code 2 ; un fichier explicite garde sa place à côté d'un dossier ; --mois choisit le mois."""
    vide = tmp_path / "vide"
    vide.mkdir()
    with pytest.raises(SystemExit) as erreur:
        bt.developper_fusion([str(vide)])
    assert erreur.value.code == 2 and "aucun bilan" in capsys.readouterr().err
    dossier = tmp_path / "d"
    dossier.mkdir()
    bon = json.dumps({"schema": bt.SCHEMA})
    for nom in ("2026-11-pc1.json", "2026-12-pc1.json"):
        (dossier / nom).write_text(bon, encoding="utf-8")
    seul = tmp_path / "autre.json"
    seul.write_text(bon, encoding="utf-8")
    assert _developper(dossier, seul) == ["2026-12-pc1.json", "autre.json"]


def _developper(dossier, seul):
    return [c.name for c in bt.developper_fusion([str(dossier), str(seul)], "2026-12")]


def test_fusion_dossier_plusieurs_mois(tmp_path, capsys):
    """Deux mois sans --mois : code 2 et mois listés ; avec --mois, seul ce mois est retenu."""
    for nom in ("2026-11-pc1.json", "2026-12-pc1.json", "2026-12-pc2.json", "2026-12-consolide.json", "notes.json"):
        (tmp_path / nom).write_text(json.dumps({"schema": bt.SCHEMA}), encoding="utf-8")
    with pytest.raises(SystemExit) as erreur:
        bt.developper_fusion([str(tmp_path)])
    assert erreur.value.code == 2
    assert "2026-11, 2026-12" in capsys.readouterr().err
    assert [c.name for c in bt.developper_fusion([str(tmp_path)], "2026-12")] == ["2026-12-pc1.json", "2026-12-pc2.json"]
    with pytest.raises(SystemExit) as erreur:
        bt.developper_fusion([str(tmp_path)], "2027-01")
    assert erreur.value.code == 2


def test_fusion_dedoublonne_une_session_commune(racine, tmp_path, capsys):
    """Deux PC ayant collecté le même dossier synchronisé : la session commune n'est comptée qu'une fois."""
    racine_, depot_a, _ = racine
    out1, out2, out_fusion = tmp_path / "a", tmp_path / "b", tmp_path / "fusion"
    for machine, out in (("a", out1), ("b", out2)):
        bt.commande_collecte(Namespace(mois="2026-10", dossier=depot_a, racine=racine_, machine=machine, out=out, mix=mc.MIX_DEFAUT, methode=mc.METHODE_DEFAUT))
    j1, j2 = out1 / "2026-10-a.json", out2 / "2026-10-b.json"
    seul = json.loads(j1.read_text(encoding="utf-8"))
    assert set(seul["sessions"]) == {"session1"}

    assert bt.commande_fusion(Namespace(fusionner=[str(j1), str(j2)], out=out_fusion)) == 0
    assert "1 session en double (a, b)" in capsys.readouterr().out

    consolide = json.loads((out_fusion / "2026-10-consolide.json").read_text(encoding="utf-8"))
    opus = next(m for m in consolide["modeles"] if m["modele"] == "claude-opus-5-5")
    opus_seul = next(m for m in seul["modeles"] if m["modele"] == "claude-opus-5-5")
    # La session1 de b n'est pas recomptée : les totaux sont ceux d'une seule machine.
    assert opus["appels"] == opus_seul["appels"]
    assert opus["entree"] == opus_seul["entree"]
    assert opus["cout"]["entree"] == pytest.approx(opus_seul["cout"]["entree"], rel=1e-9)
    sonnet = next(m for m in consolide["modeles"] if m["modele"] == "claude-sonnet-5-5")
    assert sonnet["appels"] == 1  # le sous-agent de session1, une seule fois


def test_fusion_avertissement_sans_cle_sessions(racine, tmp_path, capsys):
    """Un bilan d'avant la clé ``sessions`` fusionne comme avant, avec un avertissement."""
    racine_, depot_a, _ = racine
    out1, out_fusion = tmp_path / "pc1", tmp_path / "fusion"
    # dossier=None des deux côtés : le bilan « tous les projets » fusionne avec un autre bilan « tous les projets ».
    bt.commande_collecte(Namespace(mois="2026-10", dossier=None, racine=racine_, machine="pc1", out=out1, mix=mc.MIX_DEFAUT, methode=mc.METHODE_DEFAUT))
    j1 = out1 / "2026-10-pc1.json"
    ancien = _bilan_min(tmp_path, "vieux-pc", methode=mc.METHODE_DEFAUT)  # sans clé sessions

    assert bt.commande_fusion(Namespace(fusionner=[str(j1), ancien], out=out_fusion)) == 0
    sortie = capsys.readouterr()
    assert "dédoublonnage impossible pour vieux-pc" in sortie.err
    assert "en double" not in sortie.out
    consolide = json.loads((out_fusion / "2026-10-consolide.json").read_text(encoding="utf-8"))
    opus = next(m for m in consolide["modeles"] if m["modele"] == "claude-opus-5-5")
    seul = json.loads(j1.read_text(encoding="utf-8"))
    opus_seul = next(m for m in seul["modeles"] if m["modele"] == "claude-opus-5-5")
    assert opus["appels"] == opus_seul["appels"]  # le bilan sans sessions n'ajoute que ses blocs vides


def test_fusion_sessions_vide_se_rabat_sur_modeles(racine, tmp_path, capsys):
    """Clé ``sessions`` présente mais vide : comme un bilan antérieur, on somme ``modeles`` avec un avertissement."""
    racine_, depot_a, depot_b = racine
    out1, out2, out_fusion = tmp_path / "pc1", tmp_path / "pc2", tmp_path / "fusion"
    bt.commande_collecte(Namespace(mois="2026-10", dossier=depot_a, racine=racine_, machine="pc1", out=out1, mix=mc.MIX_DEFAUT, methode=mc.METHODE_DEFAUT))
    bt.commande_collecte(Namespace(mois="2026-10", dossier=depot_b, racine=racine_, machine="pc2", out=out2, mix=mc.MIX_DEFAUT, methode=mc.METHODE_DEFAUT))
    j1, j2 = out1 / "2026-10-pc1.json", out2 / "2026-10-pc2.json"
    seul1, seul2 = json.loads(j1.read_text(encoding="utf-8")), json.loads(j2.read_text(encoding="utf-8"))
    vide = dict(seul1, sessions={})
    j1_vide = tmp_path / "2026-10-pc1-vide.json"
    j1_vide.write_text(json.dumps(vide), encoding="utf-8")

    assert bt.commande_fusion(Namespace(fusionner=[str(j1_vide), str(j2)], out=out_fusion)) == 0
    sortie = capsys.readouterr()
    assert "dédoublonnage impossible pour pc1" in sortie.err
    assert "clé sessions vide" in sortie.err
    assert "en double" not in sortie.out
    consolide = json.loads((out_fusion / "2026-10-consolide.json").read_text(encoding="utf-8"))
    fusionnes = {m["modele"]: m for m in consolide["modeles"]}
    # Aucun token de pc1 n'a disparu : le consolidé est la somme des ``modeles`` des deux bilans.
    noms = {m["modele"] for m in seul1["modeles"]} | {m["modele"] for m in seul2["modeles"]}
    assert set(fusionnes) == noms
    for nom in noms:
        b1 = next((m for m in seul1["modeles"] if m["modele"] == nom), None)
        b2 = next((m for m in seul2["modeles"] if m["modele"] == nom), None)
        assert fusionnes[nom]["appels"] == (b1["appels"] if b1 else 0) + (b2["appels"] if b2 else 0)
        assert fusionnes[nom]["entree"] == (b1["entree"] if b1 else 0) + (b2["entree"] if b2 else 0)


def test_fusion_session_commune_modeles_divergents_signales(racine, tmp_path, capsys):
    """Session commune avec des modèles différents (sync partiel) : la première machine gagne, les modèles ignorés sont signalés."""
    racine_, depot_a, depot_b = racine
    out1, out2, out_fusion = tmp_path / "a", tmp_path / "b", tmp_path / "fusion"
    bt.commande_collecte(Namespace(mois="2026-10", dossier=depot_a, racine=racine_, machine="a", out=out1, mix=mc.MIX_DEFAUT, methode=mc.METHODE_DEFAUT))
    bt.commande_collecte(Namespace(mois="2026-10", dossier=depot_b, racine=racine_, machine="b", out=out2, mix=mc.MIX_DEFAUT, methode=mc.METHODE_DEFAUT))
    j1, j2 = out1 / "2026-10-a.json", out2 / "2026-10-b.json"
    seul = json.loads(j1.read_text(encoding="utf-8"))
    # b n'a reçu qu'une copie partielle de session1 : elle n'y contient que haiku.
    jb = json.loads(j2.read_text(encoding="utf-8"))
    haiku = [m for m in jb["modeles"] if m["modele"] == "claude-haiku-5-5"]
    jb["sessions"] = {"session1": haiku}
    jb["modeles"] = haiku
    j2_div = tmp_path / "2026-10-b-div.json"
    j2_div.write_text(json.dumps(jb), encoding="utf-8")

    assert bt.commande_fusion(Namespace(fusionner=[str(j1), str(j2_div)], out=out_fusion)) == 0
    sortie = capsys.readouterr()
    assert "1 session en double (a, b)" in sortie.out
    assert "session1" in sortie.err and "claude-haiku-5-5" in sortie.err and "b" in sortie.err
    consolide = json.loads((out_fusion / "2026-10-consolide.json").read_text(encoding="utf-8"))
    modeles = {m["modele"]: m for m in consolide["modeles"]}
    # La session commune n'est comptée que sur la première machine (a) : haiku de b est ignoré, mais signalé.
    assert set(modeles) == {m["modele"] for m in seul["modeles"]}
    for nom, m in modeles.items():
        assert m["appels"] == next(x for x in seul["modeles"] if x["modele"] == nom)["appels"]


def _bloc(modele: str, appels: int, entree: int) -> dict:
    """Bloc de tokens d'un modèle, comme ``par_modele`` en écrit (champs lus par ``sommer_blocs``)."""
    return {"modele": modele, "appels": appels, "entree": entree, "ecrit_5m": 0, "ecrit_1h": 0, "lu": 0,
            "sortie_declaree": 0, "sortie": 0,
            "cout": {"entree": entree / 1e6 * 4, "ecriture": 0.0, "lecture": 0.0, "sortie": 0.0},
            "cout_sans_cache": entree / 1e6 * 4, "impact": None}


def test_fusion_session_commune_poursuivie_signale_les_appels_ignores(tmp_path, capsys):
    """Mêmes modèles, mais la copie écartée en a plus (session poursuivie sur l'autre PC) : l'écart est signalé,
    la fusion ne le perd plus en silence."""
    bloc_a, bloc_b = _bloc("claude-opus-5-5", 10, 1000), _bloc("claude-opus-5-5", 15, 1500)
    j1 = _bilan_min(tmp_path, "pc1", modeles=[dict(bloc_a)], sessions={"session1": [dict(bloc_a)]})
    j2 = _bilan_min(tmp_path, "pc2", modeles=[dict(bloc_b)], sessions={"session1": [dict(bloc_b)]})
    out_fusion = tmp_path / "fusion"

    assert bt.commande_fusion(Namespace(fusionner=[j1, j2], out=out_fusion)) == 0
    sortie = capsys.readouterr()
    assert "1 session en double (pc1, pc2)" in sortie.out
    assert "appels ou tokens ignorés sur pc2" in sortie.err
    assert "claude-opus-5-5 : 5 appel(s), 500 token(s) d'entrée" in sortie.err
    consolide = json.loads((out_fusion / "2026-10-consolide.json").read_text(encoding="utf-8"))
    opus = next(m for m in consolide["modeles"] if m["modele"] == "claude-opus-5-5")
    # Contrat inchangé (la première machine gagne) : 10 appels, mais l'écart de 5 est signalé.
    assert opus["appels"] == 10 and opus["entree"] == 1000

    # L'avertissement est actionnable : dans l'autre ordre, la copie la plus complète est comptée.
    out_inverse = tmp_path / "fusion-inverse"
    assert bt.commande_fusion(Namespace(fusionner=[j2, j1], out=out_inverse)) == 0
    inverse = json.loads((out_inverse / "2026-10-consolide.json").read_text(encoding="utf-8"))
    assert next(m for m in inverse["modeles"] if m["modele"] == "claude-opus-5-5")["appels"] == 15


def test_fusion_copie_ecartee_avec_plus_de_tokens_sans_plus_d_appels_est_signalee(tmp_path, capsys):
    """Même nombre d'appels, mais la copie écartée porte plus de tokens (entrée, sortie, cache) : signalé."""
    bloc_a = _bloc("claude-opus-5-5", 10, 1000)
    bloc_b = _bloc("claude-opus-5-5", 10, 1000)
    bloc_b.update(entree=1300, sortie=40, lu=700, ecrit_5m=20, ecrit_1h=5)
    j1 = _bilan_min(tmp_path, "pc1", modeles=[dict(bloc_a)], sessions={"session1": [dict(bloc_a)]})
    j2 = _bilan_min(tmp_path, "pc2", modeles=[dict(bloc_b)], sessions={"session1": [dict(bloc_b)]})

    assert bt.commande_fusion(Namespace(fusionner=[j1, j2], out=tmp_path / "fusion")) == 0
    err = capsys.readouterr().err
    assert ("claude-opus-5-5 : 300 token(s) d'entrée, 40 token(s) de sortie, 20 token(s) de cache écrit 5 min, "
            "5 token(s) de cache écrit 1 h, 700 token(s) de cache lu") in err
    assert "appel(s)" not in err


def test_fusion_copies_identiques_sans_avertissement_d_ecart(tmp_path, capsys):
    bloc = _bloc("claude-opus-5-5", 10, 1000)
    j1 = _bilan_min(tmp_path, "pc1", modeles=[dict(bloc)], sessions={"session1": [dict(bloc)]})
    j2 = _bilan_min(tmp_path, "pc2", modeles=[dict(bloc)], sessions={"session1": [dict(bloc)]})
    assert bt.commande_fusion(Namespace(fusionner=[j1, j2], out=tmp_path / "fusion")) == 0
    assert "ignorés" not in capsys.readouterr().err


def test_collecte_ecrit_la_cle_sessions(racine, tmp_path):
    """La clé ``sessions`` du JSON : identifiant de session → blocs par modèle, mêmes champs que ``modeles``."""
    racine_, depot_a, _ = racine
    out = tmp_path / "out"
    bt.commande_collecte(Namespace(mois="2026-10", dossier=depot_a, racine=racine_, machine="pc", out=out, mix=mc.MIX_DEFAUT, methode=mc.METHODE_DEFAUT))
    bilan = json.loads((out / "2026-10-pc.json").read_text(encoding="utf-8"))
    assert set(bilan["sessions"]) == {"session1"}  # session principale et sous-agent
    blocs = {m["modele"]: m for m in bilan["sessions"]["session1"]}
    assert set(blocs) == {"claude-opus-5-5", "claude-sonnet-5-5"}
    assert blocs["claude-opus-5-5"]["appels"] == 2
    assert blocs["claude-sonnet-5-5"]["appels"] == 1
    for m in bilan["modeles"]:
        assert set(blocs[m["modele"]]) >= {"modele", "appels", "entree", "ecrit_5m", "ecrit_1h", "lu", "sortie", "cout", "impact"}
        # La somme des blocs de sessions redonne les blocs par modèle du bilan.
        assert blocs[m["modele"]]["entree"] == m["entree"]
        assert blocs[m["modele"]]["appels"] == m["appels"]


def test_collecte_detail_sans_sessionid_rabat_sur_le_fichier(racine, tmp_path):
    """``--detail`` : un message sans ``sessionId`` a ``session: None`` lu dans le fichier ; la collecte le rabat
    sur le nom du fichier, pour que ``sessions`` couvre tous les appels (rien de perdu à la fusion)."""
    racine_, depot_a, _ = racine
    dossier = mc.dossier_transcriptions(depot_a, racine_)
    sans_session_id = json.dumps({
        "timestamp": "2026-10-07T10:00:00Z",
        "message": {"role": "assistant", "id": "msgSansSessionId", "model": "claude-opus-5-5",
                    "content": [{"type": "text", "text": "x" * 220}],
                    "usage": {"input_tokens": 700, "output_tokens": 10, "cache_creation_input_tokens": 0,
                              "cache_read_input_tokens": 0, "inference_geo": "global"}},
    })
    (dossier / "session1.jsonl").write_text(
        (dossier / "session1.jsonl").read_text(encoding="utf-8") + sans_session_id + "\n", encoding="utf-8")
    out = tmp_path / "out"
    bt.commande_collecte(Namespace(mois="2026-10", dossier=depot_a, racine=racine_, machine="pc", out=out,
                                   mix=mc.MIX_DEFAUT, methode=mc.METHODE_DEFAUT, detail=True))
    bilan = json.loads((out / "2026-10-pc.json").read_text(encoding="utf-8"))
    assert set(bilan["sessions"]) == {"session1"}
    blocs = {m["modele"]: m for m in bilan["sessions"]["session1"]}
    assert blocs["claude-opus-5-5"]["appels"] == 3  # msg1, msgDUP et msgSansSessionId, tous dans la session du fichier
    for m in bilan["modeles"]:
        assert blocs[m["modele"]]["entree"] == m["entree"]
        assert blocs[m["modele"]]["appels"] == m["appels"]


def test_fusion_detail_sans_sessionid_ne_perd_rien(racine, tmp_path, capsys):
    """Deux PC en ``--detail`` sur le même dossier (un message sans ``sessionId``) : la session commune n'est
    comptée qu'une fois et l'appel sans ``sessionId`` n'est pas perdu."""
    racine_, depot_a, _ = racine
    dossier = mc.dossier_transcriptions(depot_a, racine_)
    sans_session_id = json.dumps({
        "timestamp": "2026-10-07T10:00:00Z",
        "message": {"role": "assistant", "id": "msgSansSessionId", "model": "claude-opus-5-5",
                    "content": [{"type": "text", "text": "x" * 220}],
                    "usage": {"input_tokens": 700, "output_tokens": 10, "cache_creation_input_tokens": 0,
                              "cache_read_input_tokens": 0, "inference_geo": "global"}},
    })
    (dossier / "session1.jsonl").write_text(
        (dossier / "session1.jsonl").read_text(encoding="utf-8") + sans_session_id + "\n", encoding="utf-8")
    out1, out2, out_fusion = tmp_path / "pc1", tmp_path / "pc2", tmp_path / "fusion"
    for machine, out in (("pc1", out1), ("pc2", out2)):
        bt.commande_collecte(Namespace(mois="2026-10", dossier=depot_a, racine=racine_, machine=machine, out=out,
                                       mix=mc.MIX_DEFAUT, methode=mc.METHODE_DEFAUT, detail=True))
    j1, j2 = out1 / "2026-10-pc1.json", out2 / "2026-10-pc2.json"
    seul = json.loads(j1.read_text(encoding="utf-8"))

    assert bt.commande_fusion(Namespace(fusionner=[str(j1), str(j2)], out=out_fusion)) == 0
    assert "1 session en double (pc1, pc2)" in capsys.readouterr().out
    consolide = json.loads((out_fusion / "2026-10-consolide.json").read_text(encoding="utf-8"))
    fusionnes = {m["modele"]: m for m in consolide["modeles"]}
    for nom, m in fusionnes.items():
        seul_m = next(x for x in seul["modeles"] if x["modele"] == nom)
        assert m["appels"] == seul_m["appels"]  # y compris l'appel sans sessionId : rien n'est perdu ni doublé
        assert m["entree"] == seul_m["entree"]


def test_fusion_refuse_mois_differents_et_machine_en_double(tmp_path):
    base = {
        "schema": 1, "machine": "pc1", "mois": "2026-10", "dossier": None,
        "genere_le": "2026-10-23T00:00:00+00:00", "premier_appel": "2026-10-01T00:00:00Z",
        "dernier_appel": "2026-10-01T00:00:00Z", "mix": mc.MIX_DEFAUT, "modeles": [], "prix": {},
    }
    a = tmp_path / "a.json"
    b_autre_mois = tmp_path / "b.json"
    b_meme_machine = tmp_path / "c.json"
    a.write_text(json.dumps(base), encoding="utf-8")
    b_autre_mois.write_text(json.dumps({**base, "mois": "2026-11", "machine": "pc2"}), encoding="utf-8")
    b_meme_machine.write_text(json.dumps({**base, "machine": "pc1"}), encoding="utf-8")

    with pytest.raises(SystemExit):
        bt.commande_fusion(Namespace(fusionner=[str(a), str(b_autre_mois)], out=tmp_path / "out1"))
    with pytest.raises(SystemExit):
        bt.commande_fusion(Namespace(fusionner=[str(a), str(b_meme_machine)], out=tmp_path / "out2"))


def test_projets_retenus_exclut_un_dossier_frere(tmp_path):
    racine_ = tmp_path / "projects"
    depot = Path("C:/depot/projetA") if sys.platform == "win32" else Path("/depot/projetA")
    soi = mc.dossier_transcriptions(depot, racine_)
    sous = mc.dossier_transcriptions(depot / "sous", racine_)
    frere = mc.dossier_transcriptions(depot.parent / "projetA2", racine_)
    for d in (soi, sous, frere):
        d.mkdir(parents=True)
    noms = {d.name for d in bt.projets_retenus(racine_, depot)}
    assert noms == {soi.name, sous.name}


def test_cout_sans_cache_applique_long_contexte_et_geo_us():
    base = {"ts": "2026-10-01T10:00:00Z", "ecrit_5m": 0, "ecrit_1h": 0, "sortie": 0, "sortie_declaree": 0, "caracteres": 0}
    appels = [
        # Haiku 5.5 : 0,10 $/Mtok, x5 au-delà de 100 k de prompt.
        {**base, "id": "h1", "modele": "claude-haiku-5-5", "entree": 50_000, "lu": 100_000, "geo": "global"},
        {**base, "id": "h2", "modele": "claude-haiku-5-5", "entree": 50_000, "lu": 0, "geo": "global"},
        # Opus 5.5 en inférence US.
        {**base, "id": "o1", "modele": "claude-opus-5-5", "entree": 1_000_000, "lu": 0, "geo": "us"},
    ]
    blocs = {m["modele"]: m for m in bt.par_modele(appels, mc.MIX_DEFAUT)}
    assert blocs["claude-haiku-5-5"]["cout_sans_cache"] == pytest.approx(150_000 * 0.1 * 5 / 1e6 + 50_000 * 0.1 / 1e6)
    opus = mc.prix("claude-opus-5-5")["entree"]
    assert blocs["claude-opus-5-5"]["cout_sans_cache"] == pytest.approx(opus * mc.GEO_US_FACTEUR)
    assert mc.GEO_US_FACTEUR > 1


def test_html_echappe_la_fermeture_de_script(tmp_path):
    bilan = {"schema": 1, "machine": "pc</script><b>x", "mois": "2026-10", "dossier": None, "modeles": []}
    chemin = tmp_path / "b.html"
    bt.ecrire_html(bilan, chemin)
    html = chemin.read_text(encoding="utf-8")
    assert html.count("</script>") == bt.GABARIT.read_text(encoding="utf-8").count("</script>")
    assert r"pc<\/script>" in html
    assert html.startswith('<!doctype html>\n<html lang="fr">')


def _bilan_min(tmp_path, nom, **champs):
    base = {
        "schema": 1, "machine": nom, "mois": "2026-10", "dossier": None,
        "genere_le": "2026-10-23T00:00:00+00:00", "premier_appel": "2026-10-01T00:00:00Z",
        "dernier_appel": "2026-10-01T00:00:00Z", "mix": mc.MIX_DEFAUT, "modeles": [], "prix": {},
    }
    chemin = tmp_path / f"{nom}.json"
    chemin.write_text(json.dumps({**base, **champs}), encoding="utf-8")
    return str(chemin)


def test_fusion_porte_la_portee_et_refuse_portee_ou_mix_differents(tmp_path):
    a = _bilan_min(tmp_path, "pc1", dossier="C:/depot")
    b = _bilan_min(tmp_path, "pc2", dossier="C:/depot")
    assert bt.commande_fusion(Namespace(fusionner=[a, b], out=tmp_path / "ok")) == 0
    consolide = json.loads((tmp_path / "ok" / "2026-10-consolide.json").read_text(encoding="utf-8"))
    assert consolide["dossier"] == "C:/depot"

    tous = _bilan_min(tmp_path, "pc3")
    with pytest.raises(SystemExit):
        bt.commande_fusion(Namespace(fusionner=[a, tous], out=tmp_path / "ko1"))
    autre_mix = _bilan_min(tmp_path, "pc4", dossier="C:/depot", mix=next(m for m in mc.MIX if m != mc.MIX_DEFAUT))
    with pytest.raises(SystemExit):
        bt.commande_fusion(Namespace(fusionner=[a, autre_mix], out=tmp_path / "ko2"))


def test_fusion_refuse_des_methodes_differentes(tmp_path):
    a = _bilan_min(tmp_path, "pc1", methode="impactia")
    b = _bilan_min(tmp_path, "pc2", methode="ecologits")
    with pytest.raises(SystemExit, match="Méthodes"):
        bt.commande_fusion(Namespace(fusionner=[a, b], out=tmp_path / "ko"))
    # Un bilan d'avant 0.9.0 (sans champ methode) a été calculé en ecologits.
    ancien = _bilan_min(tmp_path, "pc3")
    assert bt.commande_fusion(Namespace(fusionner=[b, ancien], out=tmp_path / "ok")) == 0
    consolide = json.loads((tmp_path / "ok" / "2026-10-consolide.json").read_text(encoding="utf-8"))
    assert consolide["methode"] == "ecologits"
    with pytest.raises(SystemExit):
        bt.commande_fusion(Namespace(fusionner=[a, ancien], out=tmp_path / "ko2"))


def test_gabarit_de_remplacement_par_variable_d_environnement(tmp_path, monkeypatch):
    perso = tmp_path / "perso.html"
    perso.write_text("<p>charte perso</p><script>" + bt.PLACEHOLDER + "</script>", encoding="utf-8")
    monkeypatch.setenv(bt.ENV_GABARIT, str(perso))
    assert bt.chemin_gabarit() == perso
    sortie = tmp_path / "b.html"
    bt.ecrire_html({"schema": 1, "machine": "pc", "mois": "2026-10", "dossier": None, "modeles": []}, sortie)
    html = sortie.read_text(encoding="utf-8")
    assert html.startswith("<p>charte perso</p>")
    assert "const BILAN={" in html


def test_gabarit_de_remplacement_page_francaise_seule(tmp_path, monkeypatch, capsys):
    """Gabarit personnalisé et langues par défaut : seule la page française est écrite, avec un message."""
    perso = tmp_path / "perso.html"
    perso.write_text("<p>charte perso</p><script>" + bt.PLACEHOLDER + "</script>", encoding="utf-8")
    monkeypatch.setenv(bt.ENV_GABARIT, str(perso))
    out = tmp_path / "out"
    bt.ecrire_bilan({"schema": 1, "machine": "pc", "mois": "2026-10", "dossier": None, "modeles": []}, out, "2026-10", "pc")
    assert sorted(p.name for p in out.iterdir()) == ["2026-10-pc.html", "2026-10-pc.json"]
    assert "seule la page française" in capsys.readouterr().out
    assert 'class="lang"' not in (out / "2026-10-pc.html").read_text(encoding="utf-8")


def test_catalogue_obsolete_arrete_avant_toute_sortie(tmp_path, monkeypatch):
    """Un texte du catalogue disparu du gabarit du plugin : arrêt qui le cite, ni JSON ni page écrits."""
    import bilan_i18n as i18n

    texte = i18n.charger_catalogue("en")[0][0]
    copie = tmp_path / "gabarit.html"
    copie.write_text(bt.GABARIT.read_text(encoding="utf-8").replace(texte, ""), encoding="utf-8")
    monkeypatch.delenv(bt.ENV_GABARIT, raising=False)
    monkeypatch.setattr(bt, "GABARIT", copie)
    out = tmp_path / "out"
    with pytest.raises(SystemExit, match=re.escape(texte[:20])):
        bt.ecrire_bilan({"schema": 1, "machine": "pc", "mois": "2026-10", "dossier": None, "modeles": []},
                        out, "2026-10", "pc")
    assert not out.exists()


def test_gabarit_par_defaut_sans_variable(monkeypatch):
    monkeypatch.delenv(bt.ENV_GABARIT, raising=False)
    assert bt.chemin_gabarit() == bt.GABARIT


def test_gabarit_de_remplacement_introuvable_ou_sans_point_d_injection(tmp_path, monkeypatch):
    monkeypatch.setenv(bt.ENV_GABARIT, str(tmp_path / "absent.html"))
    with pytest.raises(SystemExit, match="fichier introuvable"):
        bt.chemin_gabarit()
    vide = tmp_path / "vide.html"
    vide.write_text("rien", encoding="utf-8")
    monkeypatch.setenv(bt.ENV_GABARIT, str(vide))
    with pytest.raises(SystemExit, match="point d'injection"):
        bt.ecrire_html({"schema": 1}, tmp_path / "o.html")


def test_gabarit_invalide_arrete_avant_toute_sortie(tmp_path, monkeypatch):
    bilan = {"schema": 1, "machine": "pc", "mois": "2026-10", "dossier": None, "modeles": []}
    latin1 = tmp_path / "latin1.html"
    latin1.write_bytes(("<p>charte é</p>" + bt.PLACEHOLDER).encode("latin-1"))
    for valeur, motif in [(latin1, "UTF-8"), (tmp_path, "est un dossier"), (tmp_path / "absent.html", "introuvable")]:
        monkeypatch.setenv(bt.ENV_GABARIT, str(valeur))
        out = tmp_path / f"out-{motif[:4]}"
        with pytest.raises(SystemExit, match=motif):
            bt.ecrire_bilan(bilan, out, "2026-10", "pc")
        assert not out.exists()


def test_gabarit_de_remplacement_avec_tilde_et_chemin_relatif(tmp_path, monkeypatch):
    perso = tmp_path / "perso.html"
    perso.write_text(bt.PLACEHOLDER, encoding="utf-8")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv(bt.ENV_GABARIT, "~/perso.html")
    assert bt.chemin_gabarit() == perso
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv(bt.ENV_GABARIT, "perso.html")
    assert bt.chemin_gabarit() == perso


def test_gabarit_du_plugin_coherent():
    import re

    gabarit = bt.GABARIT.read_text(encoding="utf-8")
    assert gabarit.count(bt.PLACEHOLDER) == 1
    assert "--ws-" not in gabarit
    # Seule mention admise : la citation factuelle des auteurs d'ImpactIA.
    assert "wavestone" not in gabarit.replace("SNCF, Wavestone et Resilio", "").lower()
    definis = set(re.findall(r"(--[a-z][\w-]*)\s*:", gabarit))
    utilises = set(re.findall(r"var\((--[a-z][\w-]*)", gabarit))
    assert utilises and utilises <= definis, sorted(utilises - definis)
    # var() n'est pas permis dans un attribut de présentation SVG : il passe par style.
    assert not re.search(r'\s(?:fill|stroke)="var\(', gabarit)
