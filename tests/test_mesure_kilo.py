"""Tests de ``scripts/mesure_kilo.py`` et de ``bilan_tokens.py --kilo`` (story 3.6).

Fixtures ``tests/fixtures/kilo/appdata`` : écrites à la main, sans aucun texte de conversation, au format **lu chez
splitrail et ccusage, non observé** (aucun dossier de tâches Kilo Code sur le poste de développement).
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
import mesure_kilo as mk
import mesurer_couts as mc

APPDATA = Path(__file__).resolve().parent / "fixtures" / "kilo" / "appdata"
TACHES_CODE = APPDATA / "Code" / mk.EXTENSION
CODEX = Path(__file__).resolve().parent / "fixtures" / "codex" / "sessions"
MODELE = {"modelInfo": {"modelId": "anthropic/claude-sonnet-4.6"}}


@pytest.fixture(autouse=True)
def _sans_gabarit_de_remplacement(monkeypatch):
    monkeypatch.delenv(bt.ENV_GABARIT, raising=False)


def ecrire(dossier: Path, tache: str, entrees: list) -> Path:
    chemin = dossier / tache / mk.FICHIER
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(entrees), encoding="utf-8")
    return chemin


def req(ts=1796115600000, texte=None, **champs) -> dict:
    return {"ts": ts, "type": "say", "say": "api_req_started", "text": json.dumps(champs) if texte is None else texte}


def lire(dossier: Path):
    return mk.collecter([("Code", dossier)])


def options(tmp_path, kilo=str(TACHES_CODE), machine="pc-kilo", **autres) -> Namespace:
    base = {"mois": "2026-12", "dossier": None, "racine": [tmp_path / "pas-de-claude"], "machine": machine,
            "out": tmp_path / machine, "mix": mc.MIX_DEFAUT, "methode": mc.METHODE_DEFAUT, "kilo": kilo, "langues": "fr"}
    base.update(autres)
    return Namespace(**base)


def bilan_json(dossier: Path) -> dict:
    return json.loads(next(dossier.glob("*.json")).read_text(encoding="utf-8"))


def bloc(bilan: dict, modele: str) -> dict:
    return next(m for m in bilan["modeles"] if m.get("source") == "kilo" and m["modele"] == modele)


# --- Critères de la fiche ---
def test_quatre_entrees_deux_appels_deux_anomalies():
    appels, infos = lire(TACHES_CODE)
    assert len(appels) == 2
    assert infos["anomalies"] == {"partiel": 1, "texte_vide": 1}  # l'entrée completion_result n'est pas un appel
    assert [(a["entree"], a["sortie"], a["lu"], a["ecrit_5m"]) for a in appels] == [(1000, 200, 600, 100), (2000, 500, 0, 0)]
    assert {a["session"] for a in appels} == {"3f1c0a52-0000-4000-8000-00000000000a"}


def test_cout_rapporte_repris_tel_quel():
    appels, _ = lire(TACHES_CODE)
    (b,) = mk.par_modele(appels[:1], mc.METHODE_DEFAUT)
    assert sum(b["cout"].values()) == pytest.approx(0.0123, abs=1e-6)
    assert b["statut"]["cout"] == "calcule"
    assert any("cout rapporte par Kilo pour 1 appel(s) sur 1" in r for r in b["statut"]["raisons"])
    assert b["tarif"] is None


def test_cout_nul_modele_connu_equivalent_api_valeur_en_dur():
    appels, _ = lire(TACHES_CODE)
    (b,) = mk.par_modele(appels[1:], mc.METHODE_DEFAUT)
    # Sonnet 4.6 : 3 / 15 $ par Mtok ; 2 000 entrée, 500 sortie.
    assert b["cout"] == {"entree": 0.006, "ecriture": 0.0, "lecture": 0.0, "sortie": 0.0075}
    assert b["cout_sans_cache"] == 0.006
    assert any("aucun cout rapporte" in r for r in b["statut"]["raisons"])
    assert b["tarif"]["grille"] == "tarifs.json"


def test_bloc_mixte_rapporte_et_equivalent_somme_exacte():
    appels, _ = lire(TACHES_CODE)
    (b,) = mk.par_modele(appels, mc.METHODE_DEFAUT)
    assert b["modele"] == "claude-sonnet-4-6" and b["appels"] == 2
    assert sum(b["cout"].values()) == pytest.approx(0.0123 + 0.0135, abs=1e-5)
    assert b["cout_sans_cache"] == pytest.approx(0.0051 * 0.0123 / 0.006555 + 0.006, abs=1e-5)
    assert (b["entree"], b["ecrit_5m"], b["lu"], b["sortie"]) == (3000, 100, 600, 700)
    assert b["impact"] is None
    assert any("fournisseur inconnu" in r for r in b["statut"]["raisons"])


def test_cout_nul_modele_inconnu_donne_null_liste_et_exclu():
    appels, infos = lire(APPDATA / "Cursor" / mk.EXTENSION)
    assert infos["anomalies"] == {"compteurs_nuls": 1, "modele_absent": 1, "texte_illisible": 1, "usage_missing": 1}
    blocs = {b["modele"]: b for b in mk.par_modele(appels, mc.METHODE_DEFAUT)}
    assert blocs["mystery-model"]["cout"] is None and blocs["mystery-model"]["cout_sans_cache"] is None
    assert blocs["mystery-model"]["statut"]["cout"] == "indisponible"
    # Modèle absent mais coût rapporté : exact sans modèle, tout au poste sortie.
    assert blocs["inconnu"]["cout"] == {"entree": 0.0, "ecriture": 0.0, "lecture": 0.0, "sortie": 0.5}
    # Revue 3.6 : rien n'est attribué à l'input, donc pas d'« économie du cache » de 0,5 $ sur la page.
    assert blocs["inconnu"]["cout_sans_cache"] == 0.0


def test_dossier_appdata_code_et_cursor_forks_dans_l_entete():
    dossiers = mk.decouvrir("win32", home=Path("introuvable"), appdata=str(APPDATA))
    assert [f for f, _ in dossiers] == ["Code", "Cursor"]
    appels, infos = mk.collecter(dossiers)
    assert infos["forks"] == ["Code", "Cursor"]
    assert len(appels) == 4
    e = mk.entete(appels, infos, "defaut")
    assert e["forks"] == ["Code", "Cursor"] and e["sessions"] == 2 and e["appels"] == 4 and e["versions_cli"] == []


def test_bases_par_plateforme(tmp_path):
    home = tmp_path / "h"
    linux = dict(mk.bases("linux", home=home))
    assert linux["Cursor"] == home / ".config" / "Cursor" / mk.EXTENSION
    assert linux["vscode-server"] == home / ".vscode-server" / "data" / mk.EXTENSION
    assert linux["vscode-server-insiders"] == home / ".vscode-server-insiders" / "data" / mk.EXTENSION
    assert dict(mk.bases("darwin", home=home))["Code"] == home / "Library" / "Application Support" / "Code" / mk.EXTENSION
    assert dict(mk.bases("win32", home=home, appdata=str(tmp_path / "ad")))["Windsurf"] == tmp_path / "ad" / "Windsurf" / mk.EXTENSION
    assert [f for f, _ in mk.bases("linux", home=home)] == [*mk.FORKS, "vscode-server", "vscode-server-insiders"]
    assert mk.decouvrir("linux", home=home) == []


# --- Bilan ---
def test_bilan_kilo_seul_blocs_entete_et_page(tmp_path):
    assert bt.dossiers_kilo(None) == (None, None)
    assert bt.dossiers_kilo("x") == ([("dossier", Path("x"))], "option")
    assert bt.dossiers_kilo("")[1] == "defaut"
    o = options(tmp_path, kilo=str(TACHES_CODE))
    assert bt.commande_collecte(o) == 0
    bilan = bilan_json(o.out)
    assert bilan["sources"] == ["kilo"]
    assert bilan["kilo"]["forks"] == ["dossier"] and bilan["kilo"]["appels"] == 2 and bilan["kilo"]["repertoire_type"] == "option"
    assert bilan["kilo"]["anomalies"] == {"partiel": 1, "texte_vide": 1}
    b = bloc(bilan, "claude-sonnet-4-6")
    assert b["impact"] is None and bilan["impact_partiel"] is True
    page = next(o.out.glob("*.html")).read_text(encoding="utf-8")
    assert "Kilo Code" in page and "Claude Code (~/.claude/projects)" not in page


def test_bilan_kilo_modele_inconnu_cout_partiel(tmp_path):
    o = options(tmp_path, kilo=str(APPDATA / "Cursor" / mk.EXTENSION))
    assert bt.commande_collecte(o) == 0
    bilan = bilan_json(o.out)
    assert bilan["cout_partiel"] is True and bilan["modeles_sans_cout"] == ["mystery-model"]
    assert bt.totaux_machine(bilan["modeles"])["cout"]["sortie"] == 0.5


def test_dossier_sans_tache_arrete_le_bilan(tmp_path, capsys):
    assert bt.commande_collecte(options(tmp_path, kilo=str(tmp_path / "absent"))) == 1
    assert "Aucun dossier de tâches Kilo Code" in capsys.readouterr().err


def test_kilo_sans_valeur_rien_trouve_n_arrete_pas_les_autres_sources(tmp_path, monkeypatch, capsys):
    # Revue 3.6 : ``--kilo`` sans valeur sur un poste sans Kilo Code avertit et laisse passer les autres sources.
    vide = tmp_path / "poste-sans-kilo"
    for variable in ("APPDATA", "HOME", "USERPROFILE"):
        monkeypatch.setenv(variable, str(vide))
    assert mk.decouvrir() == []
    seul = options(tmp_path, kilo="", machine="seul")
    assert bt.commande_collecte(seul) == 1
    assert "Aucun dossier de tâches Kilo Code trouvé" in capsys.readouterr().err
    o = options(tmp_path, kilo="", codex=str(CODEX))
    assert bt.commande_collecte(o) == 0
    err = capsys.readouterr().err
    assert "Aucun dossier de tâches Kilo Code trouvé" in err and "écartée(s)" in err
    bilan = bilan_json(o.out)
    assert bilan["sources"] == ["codex"] and "kilo" not in bilan


def test_fusion_somme_les_blocs_et_unit_les_forks(tmp_path):
    a = options(tmp_path, machine="a", kilo=str(TACHES_CODE))
    b = options(tmp_path, machine="b", kilo=str(APPDATA / "Cursor" / mk.EXTENSION))
    assert bt.commande_collecte(a) == 0 and bt.commande_collecte(b) == 0
    ja, jb = next(a.out.glob("*.json")), next(b.out.glob("*.json"))
    sortie = tmp_path / "consolide"
    fusion = Namespace(fusionner=[str(ja), str(jb)], out=sortie, langues="fr", config=None)
    assert bt.commande_fusion(fusion) == 0
    c = bilan_json(sortie)
    assert c["kilo"]["forks"] == ["dossier"] and c["kilo"]["appels"] == 4
    assert {m["modele"] for m in c["modeles"] if m.get("source") == "kilo"} == {"claude-sonnet-4-6", "mystery-model", "inconnu"}


class HeureFigee(datetime):
    """La page porte ``genere_le`` à la seconde : sans heure figée, deux collectes à cheval sur une seconde diffèrent."""

    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 26, 11, 28, 43, tzinfo=tz)


def test_bilan_sans_kilo_inchange_a_l_octet(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(bt, "datetime", HeureFigee)
    # Comparé à la sortie d'avant la story pendant la revue de 3.5 (même méthode) ; ici, option absente et ``--kilo``
    # non donné rendent les mêmes octets, console comprise.
    a = options(tmp_path, machine="m", out=tmp_path / "a", kilo=None, codex=str(CODEX))
    b = options(tmp_path, machine="m", out=tmp_path / "b", codex=str(CODEX))
    del b.kilo
    assert bt.commande_collecte(a) == 0
    console_a = capsys.readouterr().out.replace(str(tmp_path / "a"), "")
    assert bt.commande_collecte(b) == 0
    assert capsys.readouterr().out.replace(str(tmp_path / "b"), "") == console_a
    assert "Kilo" not in console_a
    for page in (tmp_path / "a").glob("*.html"):
        assert page.read_bytes() == (tmp_path / "b" / page.name).read_bytes()
    ja, jb = bilan_json(tmp_path / "a"), bilan_json(tmp_path / "b")
    for j in (ja, jb):
        j.pop("genere_le"), j.pop("machine")
    assert ja == jb
    assert "kilo" not in ja and "kilo" not in ja["sources"]
    assert all(m.get("source") != "kilo" for m in ja["modeles"])


# --- Détails du format ---
def test_dedoublonnage_tache_ts_index_entre_deux_dossiers(tmp_path):
    entrees = [req(tokensIn=10, tokensOut=1, **MODELE), req(ts=1796119200000, tokensIn=20, tokensOut=2, **MODELE)]
    ecrire(tmp_path / "a", "t1", entrees)
    ecrire(tmp_path / "b", "t1", entrees)  # même tâche synchronisée sous un autre fork
    ecrire(tmp_path / "b", "t2", entrees)  # autre tâche : comptée
    appels, infos = mk.collecter([("Code", tmp_path / "a"), ("Cursor", tmp_path / "b")])
    assert len(appels) == 4 and infos["doublons_ignores"] == 2
    assert infos["forks"] == ["Code", "Cursor"]


def test_anomalies_compteurs_nuls_usage_missing_et_texte(tmp_path):
    ecrire(tmp_path, "t", [
        req(tokensIn=0, tokensOut=0, cacheReads=0, cacheWrites=0, cost=0.4),
        req(usage_missing=True, tokensIn=5),
        {**req(tokensIn=5, tokensOut=5), "usage_missing": True},
        req(texte="   "), req(texte="[1]"), req(texte="{pas json"),
        req(tokensIn=5, tokensOut=5, **MODELE)])
    appels, infos = lire(tmp_path)
    assert len(appels) == 1
    assert infos["anomalies"] == {"compteurs_nuls": 1, "usage_missing": 2, "texte_vide": 1, "texte_illisible": 2}


def test_valeurs_invalides_horodatage_et_fichier_illisible(tmp_path):
    ecrire(tmp_path, "t1", [req(tokensIn="abc", tokensOut=5, **MODELE), req(ts="x", tokensIn=5, tokensOut=5),
                            req(tokensIn="1500.4", tokensOut=2, cost=-1, **MODELE)])
    (tmp_path / "t2").mkdir()
    (tmp_path / "t2" / mk.FICHIER).write_text("{pas un tableau", encoding="utf-8")
    (tmp_path / "t3").mkdir()
    (tmp_path / "t3" / mk.FICHIER).write_text('{"a": 1}', encoding="utf-8")
    appels, infos = lire(tmp_path)
    assert infos["anomalies"] == {"valeur_invalide": 1, "horodatage_invalide": 1, "fichier_illisible": 2}
    assert [(a["entree"], a["complet"], a["cout_rapporte"]) for a in appels] == [(0, False, None), (1500, True, None)]
    (b,) = mk.par_modele(appels, mc.METHODE_DEFAUT)
    assert b["cout"] is None and b["appels_incomplets"] == 1  # un appel incomplet rend le coût indisponible


def test_modele_prefixe_normalise_et_absent_inconnu(tmp_path):
    ecrire(tmp_path, "t", [req(tokensIn=1, tokensOut=1, modelInfo={"modelId": "openai/gpt-5.1"}),
                           req(ts=1796119200000, tokensIn=1, tokensOut=1, modelInfo={"modelId": "claude-opus-4.6-1m"}),
                           req(ts=1796122800000, tokensIn=1, tokensOut=1, modelInfo={"modelId": "texte avec espaces"}),
                           req(ts=1796126400000, tokensIn=1, tokensOut=1)])
    appels, infos = lire(tmp_path)
    assert [a["modele"] for a in appels] == ["gpt-5.1", "claude-opus-4-6", "inconnu", "inconnu"]
    assert infos["anomalies"] == {"modele_absent": 2}


def test_horodatage_en_ms_utc():
    appels, _ = lire(TACHES_CODE)
    assert appels[0]["ts"] == "2026-12-01T09:00:00.000Z"


def test_api_conversation_history_jamais_ouvert(tmp_path, monkeypatch):
    chemin = ecrire(tmp_path, "t", [req(tokensIn=1, tokensOut=1, **MODELE)])
    (chemin.parent / "api_conversation_history.json").write_text('[{"secret": "texte de conversation"}]', encoding="utf-8")
    (chemin.parent / "autre.json").write_text("{}", encoding="utf-8")
    lus: list[str] = []
    lire_texte = Path.read_text
    monkeypatch.setattr(Path, "read_text", lambda self, *a, **k: (lus.append(self.name), lire_texte(self, *a, **k))[1])
    appels, infos = lire(tmp_path)
    assert lus == [mk.FICHIER]
    assert len(appels) == 1 and infos["anomalies"] == {}


def test_lignes_console():
    assert mk.lignes_console([]) == []
    appels, infos = mk.collecter(mk.decouvrir("win32", home=Path("x"), appdata=str(APPDATA)))
    blocs = mk.par_modele(appels, mc.METHODE_DEFAUT)
    lignes = mk.lignes_console(blocs, mk.entete(appels, infos, "defaut"))
    assert lignes[1] == "Kilo : coût indisponible pour mystery-model (exclu des totaux)."
    assert lignes[-1] == "Kilo : forks trouvés : Code, Cursor."
    assert lignes[0] == "Kilo : coût rapporté par Kilo quand il est positif, sinon équivalent aux tarifs API publics ; impact non calculé (fournisseur inconnu)."
