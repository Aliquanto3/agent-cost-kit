"""Mesure OpenCode (``scripts/mesure_opencode.py``), story 1 : lecture et normalisation.

Bases SQLite construites par le test (schéma observé sur OpenCode 2.4.5), aucune donnée réelle.
"""

from __future__ import annotations

import csv
import json
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import mesure_opencode as mo
import mesurer_couts as mc

SENTINELLE = "SENTINELLE_SECRET_42"
T0 = 1_760_000_000_000  # ms
SCHEMA = """
CREATE TABLE kv (key text PRIMARY KEY, value text NOT NULL, time_created integer NOT NULL, time_updated integer NOT NULL);
CREATE TABLE credential (id text PRIMARY KEY, token text);
CREATE TABLE session_v2 (
  id text PRIMARY KEY, project_id text NOT NULL DEFAULT 'p', parent_id text, fork_session_id text, fork_boundary text,
  directory text NOT NULL, title text, cost real DEFAULT 0 NOT NULL, tokens_input integer DEFAULT 0 NOT NULL,
  tokens_output integer DEFAULT 0 NOT NULL, tokens_reasoning integer DEFAULT 0 NOT NULL,
  tokens_cache_read integer DEFAULT 0 NOT NULL, tokens_cache_write integer DEFAULT 0 NOT NULL,
  agent text, model text, time_created integer NOT NULL, time_updated integer NOT NULL);
CREATE TABLE session_message (id text PRIMARY KEY, session_id text NOT NULL, type text NOT NULL, seq integer NOT NULL,
  time_created integer NOT NULL, time_updated integer NOT NULL DEFAULT 0, data text NOT NULL);
"""
MODELE = {"providerID": "opencode", "id": "m-un"}


def data(i=0, o=0, r=0, cr=0, cw=0, cost=0.0, agent="build", **extra):
    d = {"tokens": {"input": i, "output": o, "reasoning": r, "cache": {"read": cr, "write": cw}}, "cost": cost,
         "model": MODELE, "agent": agent, "time": {"created": T0, "firstToken": T0 + 500, "completed": T0 + 2500},
         "content": SENTINELLE, "prompt": SENTINELLE}
    d.update(extra)
    return d


class Base:
    def __init__(self, chemin: Path):
        self.chemin = chemin
        self.con = sqlite3.connect(chemin)
        self.con.executescript(SCHEMA)
        self.seq = 0

    def session(self, sid, agg=(0, 0, 0, 0, 0), cout=0.0, parent=None, cree=T0, maj=T0 + 10_000, dossier="C:/Mon Projet"):
        self.con.execute(
            "INSERT INTO session_v2 (id, parent_id, directory, cost, tokens_input, tokens_output, tokens_reasoning, "
            "tokens_cache_read, tokens_cache_write, agent, model, time_created, time_updated) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (sid, parent, dossier, cout, *agg, "build", json.dumps(MODELE), cree, maj))

    def msg(self, sid, genre, d, cree=T0 + 1000, mid=None):
        self.seq += 1
        brut = d if isinstance(d, str) else json.dumps(d)
        self.con.execute("INSERT INTO session_message (id, session_id, type, seq, time_created, data) VALUES (?,?,?,?,?,?)",
                         (mid or f"m{self.seq}", sid, genre, self.seq, cree, brut))

    def fini(self):
        self.con.commit()
        self.con.close()
        return self.chemin


@pytest.fixture
def base(tmp_path):
    return Base(tmp_path / "opencode.db")


def lignes(chemin, **kw):
    sessions, infos = mo.lire_sessions(chemin, **kw)
    return [a for s in sessions for a in mo.appels(s)], infos


def test_trois_appels_compaction_et_reste(base):
    base.session("s1", agg=(100 + 20 + 30 + 40 + 7, 50 + 10 + 20 + 30 + 9, 5 + 2 + 3 + 1 + 4, 1000 + 500 + 300 + 200 + 11, 60 + 6),
                 cout=0.1 + 0.2 + 0.3 + 0.4 + 0.05)
    base.msg("s1", "user", {"content": SENTINELLE})
    base.msg("s1", "assistant", data(100, 50, 5, 1000, 60, 0.1), cree=T0 + 1000)
    base.msg("s1", "assistant", data(20, 10, 2, 500, 0, 0.2, agent="plan"), cree=T0 + 2000)
    base.msg("s1", "assistant", data(30, 20, 3, 300, 0, 0.3), cree=T0 + 3000)
    base.msg("s1", "compaction", data(40, 30, 1, 200, 0, 0.4), cree=T0 + 4000)
    out, infos = lignes(base.fini())
    assert [a["ventilation"] for a in out] == ["appel", "appel", "appel", "compaction", "reste"]
    a1 = out[0]
    assert (a1["entree"], a1["sortie_declaree"], a1["raisonnement"], a1["sortie"], a1["lu"], a1["ecrit_5m"], a1["ecrit_1h"]) \
        == (100, 50, 5, 55, 1000, 60, 0)
    assert a1["ttl_inconnu"] is True and out[1]["ttl_inconnu"] is False
    assert a1["cout"] == 0.1 and a1["modele"] == "m-un" and a1["provider"] == "opencode"
    assert a1["duree_s"] == 2.5 and a1["ttft_s"] == 0.5 and out[1]["agent"] == "plan"
    assert all(a["cout_source"] == "opencode" and a["source"] == "opencode" for a in out)
    comp, reste = out[3], out[4]
    assert (comp["entree"], comp["sortie"], comp["lu"]) == (40, 31, 200)
    assert (reste["entree"], reste["sortie_declaree"], reste["raisonnement"], reste["lu"], reste["ecrit_5m"]) == (7, 9, 4, 11, 6)
    assert reste["cout"] == pytest.approx(0.05) and reste["ts"] == mo.horodatage_ms(T0 + 10_000)
    assert infos["anomalies"] == {}


def test_pas_de_reste_quand_les_agregats_concordent(base):
    base.session("s1", agg=(10, 5, 0, 0, 0), cout=0.1)
    base.msg("s1", "assistant", data(10, 5, 0, 0, 0, 0.1))
    out, _ = lignes(base.fini())
    assert [a["ventilation"] for a in out] == ["appel"]


def test_message_fork_anterieur_non_compte(base):
    base.session("s1", agg=(10, 0, 0, 0, 0), cout=0.0, cree=T0 + 5000)
    base.msg("s1", "assistant", data(999, 0), cree=T0 + 1000)  # hérité du parent
    base.msg("s1", "assistant", data(10, 0), cree=T0 + 6000)
    out, infos = lignes(base.fini())
    assert [(a["ventilation"], a["entree"]) for a in out] == [("appel", 10)]
    assert infos["anomalies"] == {"message_fork_ignore": 1}


def test_sentinelle_absente_de_toute_sortie(base):
    base.session("s1", agg=(10, 0, 0, 0, 0))
    base.msg("s1", "user", {"content": SENTINELLE, "prompt": SENTINELLE})
    base.msg("s1", "assistant", data(10, 0, content=SENTINELLE))
    base.msg("s1", "inconnu", {"content": SENTINELLE})
    base.con.execute("INSERT INTO credential VALUES ('c', ?)", (SENTINELLE,))
    base.con.execute("INSERT INTO kv VALUES ('autre', ?, 0, 0)", (SENTINELLE,))
    chemin = base.fini()
    sessions, infos = mo.lire_sessions(chemin)
    tout, infos2 = mo.collecter(chemin)
    assert SENTINELLE not in json.dumps([sessions, infos, tout, infos2])


def test_base_sans_session_v2(tmp_path):
    chemin = tmp_path / "x.db"
    con = sqlite3.connect(chemin)
    con.execute("CREATE TABLE session_message (id text)")
    con.commit()
    con.close()
    with pytest.raises(mo.ErreurOpenCode) as e:
        mo.lire_sessions(chemin)
    assert "session_v2" in str(e.value) and "2.4.5" in str(e.value)


def test_colonne_manquante_nommee(tmp_path):
    chemin = tmp_path / "x.db"
    con = sqlite3.connect(chemin)
    con.executescript("CREATE TABLE session_v2 (id text); CREATE TABLE session_message (id text);")
    con.close()
    with pytest.raises(mo.ErreurOpenCode, match=r"colonne\(s\) parent_id.*session_v2.*2\.4\.5"):
        mo.lire_sessions(chemin)


def test_base_introuvable(tmp_path):
    with pytest.raises(mo.ErreurOpenCode, match="introuvable.*2.4.5"):
        mo.lire_sessions(tmp_path / "absente.db")


def test_type_inconnu(base):
    base.session("s1", agg=(10, 0, 0, 0, 0))
    base.msg("s1", "assistant", data(10, 0))
    base.msg("s1", "bizarre", data(500, 500))
    out, infos = lignes(base.fini())
    assert [a["entree"] for a in out] == [10]
    assert infos["anomalies"] == {"type_inconnu": 1}


@pytest.mark.parametrize("agrege", [True, False])
def test_fork_jamais_recompte_dans_le_reste(base, agrege):
    """Revue passe 1 : que session_v2 agrège ou non les messages hérités, ils ne reviennent pas par la ligne reste."""
    base.session("s1", agg=(10 + 7 + (999 if agrege else 0), 0, 0, 0, 0), cout=0.5 + (3.0 if agrege else 0), cree=T0 + 5000)
    base.msg("s1", "assistant", data(999, 0, cost=3.0), cree=T0 + 1000)  # hérité du parent
    base.msg("s1", "assistant", data(10, 0, cost=0.5), cree=T0 + 6000)
    out, infos = lignes(base.fini())
    assert [(a["ventilation"], a["entree"]) for a in out] == [("appel", 10), ("reste", 7)]
    assert out[1]["cout"] == pytest.approx(0.0, abs=1e-9)
    assert infos["anomalies"] == {"message_fork_ignore": 1}


def test_reste_ne_compte_pas_comme_appel(base):
    base.session("s1", agg=(15, 0, 0, 0, 0))
    base.msg("s1", "assistant", data(10, 0))
    out, _ = lignes(base.fini())
    assert [(a["ventilation"], a["appels"]) for a in out] == [("appel", 1), ("reste", 0)]


def test_entiers_json_geants_ne_plantent_pas(base):
    """Revue passe 1 : 10**400 dans cost ou time ne lève pas OverflowError (A4)."""
    base.session("s1", agg=(20, 0, 0, 0, 0))
    base.msg("s1", "assistant", json.dumps({"tokens": {"input": 10}, "cost": 10**400, "time": {"created": 0, "completed": 10**400}}))
    base.msg("s1", "assistant", data(10, 0))
    out, _ = lignes(base.fini())
    assert [(a["entree"], a["cout"], a["duree_s"]) for a in out] == [(10, None, None), (10, 0.0, 2.5)]
    assert mo.horodatage_ms(10**400) is None and mo._cout(10**400) is None and mo._duree(0, 10**400) is None


def test_reste_negatif_borne_a_zero(base):
    base.session("s1", agg=(5, 0, 0, 0, 0), cout=0.0)
    base.msg("s1", "assistant", data(10, 0, 0, 0, 0, 0.5))
    out, infos = lignes(base.fini())
    assert [a["ventilation"] for a in out] == ["appel"]  # reste nul : pas de ligne, jamais de valeur négative
    assert infos["anomalies"] == {"reste_negatif": 1}


def _famille(base, enfant_agrege: bool):
    base.session("p", agg=(10 + (100 if enfant_agrege else 0), 0, 0, 0, 0), cout=1.0 + (2.0 if enfant_agrege else 0))
    base.session("e", agg=(100, 0, 0, 0, 0), cout=2.0, parent="p")
    base.msg("p", "assistant", data(10, 0, cost=1.0))
    base.msg("e", "assistant", data(100, 0, cost=2.0))
    return base.fini()


def test_parent_agrege_retire_les_enfants(base):
    out, infos = lignes(_famille(base, True))
    assert sorted((a["session"], a["ventilation"], a["entree"]) for a in out) == [("e", "appel", 100), ("p", "appel", 10)]
    assert infos["anomalies"] == {"parent_agrege": 1}


@pytest.mark.parametrize("fork_agrege", [False, True])
def test_fork_et_enfants_un_seul_couvert(base, fork_agrege):
    """Revue passe 2 : fork et enfants tiennent chacun seuls dans le reste, pas ensemble. L'ordre des retraits ne doit
    pas faire manquer parent_agrege (fork non agrégé) ni retirer à tort les enfants (fork agrégé)."""
    fork, cout_fork = (120, 2.5) if fork_agrege else (60, 0.5)
    base.session("p", agg=(10 + 3 + (fork if fork_agrege else 100), 0, 0, 0, 0),
                 cout=1.0 + (cout_fork if fork_agrege else 2.0), cree=T0 + 5000)
    base.session("e", agg=(100, 0, 0, 0, 0), cout=2.0, parent="p")
    base.msg("p", "assistant", data(fork, 0, cost=cout_fork), cree=T0 + 1000)  # hérité du fork
    base.msg("p", "assistant", data(10, 0, cost=1.0), cree=T0 + 6000)
    base.msg("e", "assistant", data(100, 0, cost=2.0))
    out, infos = lignes(base.fini())
    assert sorted((a["session"], a["ventilation"], a["entree"]) for a in out) == [
        ("e", "appel", 100), ("p", "appel", 10), ("p", "reste", 3)]
    attendu = {"message_fork_ignore": 1} if fork_agrege else {"message_fork_ignore": 1, "parent_agrege": 1}
    assert infos["anomalies"] == attendu


def test_parent_non_agrege_garde_son_reste(base):
    base.session("p", agg=(10 + 30, 0, 0, 0, 0), cout=1.0)
    base.session("e", agg=(100, 0, 0, 0, 0), cout=2.0, parent="p")
    base.msg("p", "assistant", data(10, 0, cost=1.0))
    base.msg("e", "assistant", data(100, 0, cost=2.0))
    out, infos = lignes(base.fini())
    assert sorted((a["session"], a["ventilation"], a["entree"]) for a in out) == [
        ("e", "appel", 100), ("p", "appel", 10), ("p", "reste", 30)]
    assert infos["anomalies"] == {}


@pytest.mark.parametrize("brut", [
    "[1, 2]", "pas du json", "[" * 100_000,
    json.dumps(data(i="12")), json.dumps(data(i=-1)), json.dumps(data(o=2**53 + 2)), json.dumps(data(r=1.5)),
    json.dumps(data(cr=True)),
])
def test_message_illisible_ignore_et_compte(base, brut):
    base.session("s1", agg=(10, 0, 0, 0, 0))
    base.msg("s1", "assistant", brut)
    base.msg("s1", "assistant", data(10, 0))
    out, infos = lignes(base.fini())
    assert [a["entree"] for a in out] == [10]
    assert infos["anomalies"] == {"message_illisible": 1}


def test_horodatage_hors_plage(base):
    base.session("s1", agg=(10, 0, 0, 0, 0))
    base.msg("s1", "assistant", data(5, 0), cree=2**62)
    base.msg("s1", "assistant", data(10, 0))
    out, infos = lignes(base.fini())
    assert [a["entree"] for a in out] == [10]
    assert infos["anomalies"]["message_illisible"] == 1


def test_usage_absent_compte(base):
    base.session("s1", agg=(0, 0, 0, 0, 0))
    base.msg("s1", "assistant", {"cost": 0})
    out, infos = lignes(base.fini())
    assert out == [] and infos["anomalies"] == {"usage_absent": 1}


def test_lecture_seule(base):
    chemin = base.fini()
    con = mo.ouvrir(chemin)
    try:
        with pytest.raises(sqlite3.OperationalError):
            con.execute("INSERT INTO kv VALUES ('k', 'v', 0, 0)")
    finally:
        con.close()
    check = sqlite3.connect(chemin)
    assert check.execute("SELECT count(*) FROM kv").fetchone() == (0,)
    check.close()


def test_chemin_avec_espaces_et_caracteres_speciaux(tmp_path):
    dossier = tmp_path / "Mon Dossier #1 %20"
    dossier.mkdir()
    b = Base(dossier / "open code.db")
    b.session("s1", agg=(10, 0, 0, 0, 0))
    b.msg("s1", "assistant", data(10, 0))
    out, _ = lignes(b.fini())
    assert [a["entree"] for a in out] == [10]


def test_filtres_projet_et_periode(base):
    base.session("a", agg=(10, 0, 0, 0, 0), dossier="C:\\Mon Projet\\")
    base.session("b", agg=(20, 0, 0, 0, 0), dossier="C:/Autre")
    base.msg("a", "assistant", data(10, 0), cree=T0 + 1000)
    base.msg("b", "assistant", data(20, 0), cree=T0 + 1000)
    chemin = base.fini()
    out, _ = lignes(chemin, projet="c:/mon projet")
    assert [a["session"] for a in out] == ["a"]
    assert lignes(chemin, depuis=mo.horodatage_ms(T0 + 2000))[0] == []
    assert len(lignes(chemin, jusqu_a=mo.horodatage_ms(T0 + 2000))[0]) == 2


def test_catalogue_paresseux_et_decode_une_fois(base):
    base.con.execute("INSERT INTO kv VALUES (?, ?, 0, 0)",
                     (mo.CLE_CATALOGUE, json.dumps({"updatedAt": 1, "digest": "d", "body": json.dumps({"fournisseurs": [1]})})))
    base.session("s1", agg=(10, 0, 0, 0, 0))
    base.msg("s1", "assistant", data(10, 0))
    chemin = base.fini()
    mo._decoder_catalogue.cache_clear()
    lignes(chemin)
    assert mo._decoder_catalogue.cache_info().misses == 0  # lire les sessions ne décode pas le catalogue
    assert mo.catalogue(chemin) == {"fournisseurs": [1]}
    assert mo.catalogue(chemin) == {"fournisseurs": [1]}
    assert mo._decoder_catalogue.cache_info().misses == 1


def test_catalogue_absent(base):
    chemin = base.fini()
    mo._decoder_catalogue.cache_clear()
    with pytest.raises(mo.ErreurOpenCode, match="models-dev:v4:catalog.*2.4.5"):
        mo.catalogue(chemin)


def test_base_defaut(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENCODE_DB", str(tmp_path / "x.db"))
    assert mo.base_defaut() == tmp_path / "x.db"
    monkeypatch.delenv("OPENCODE_DB")
    assert mo.base_defaut().parts[-4:] == (".local", "share", "opencode", "opencode.db")


# --- Story 2 : coût, recalcul de contrôle, trois états de prix, analyse par projet ---
CATALOGUE = {"opencode": {"id": "opencode", "models": {
    "m-un": {"id": "m-un", "cost": {"text": {"input": {"price": 2, "cache": {"read": 0.5, "write": {"5m": 2.5, "1h": 4}}},
                                              "output": {"price": 10}}}},
    "m-libre": {"id": "m-libre", "cost": {"text": {"input": {"price": 0}, "output": {"price": 0}}}},
    "m-ttl": {"id": "m-ttl", "cost": {"text": {"input": {"price": 2, "cache": {"write": {"12h": 5, "30m": 3}}},
                                               "output": {"price": 10}}}},
    "m-plat": {"id": "m-plat", "cost": {"text": {"input": {"price": 2, "cache": {"write": 3}}, "output": {"price": 10}}}},
    "m-palier": {"id": "m-palier", "cost": {"text": {
        "input": {"price": 1, "overrides": [{"when": {"context": {"gt": 1000}}, "price": 2}]},
        "output": {"price": 4, "overrides": [{"when": {"context": {"gt": 1000}}, "price": 8}]}}}},
    "m-sans-sortie": {"id": "m-sans-sortie", "cost": {"text": {"input": {"price": 1.75}}}},
}}}


def avec_catalogue(base, catalogue=CATALOGUE):
    base.con.execute("INSERT INTO kv VALUES (?, ?, 0, 0)",
                     (mo.CLE_CATALOGUE, json.dumps({"updatedAt": 1, "digest": "d", "body": json.dumps(catalogue)})))


def chiffrees(chemin):
    mo._decoder_catalogue.cache_clear()
    sessions, _ = mo.lire_sessions(chemin)
    out = [a for s in sessions for a in mo.appels(s)]
    anomalies = mo.chiffrer(out, chemin)
    return out, anomalies


def modele(nom):
    return {"providerID": "opencode", "id": nom}


def test_prix_connu_recalcul_egal_au_cout_stocke(base):
    attendu = (1000 * 2 + 500 * 10 + 2000 * 0.5 + 100 * 2.5) / 1e6
    base.session("s1", agg=(1000, 500, 0, 2000, 100), cout=attendu)
    base.msg("s1", "assistant", data(1000, 500, 0, 2000, 100, attendu))
    avec_catalogue(base)
    (a,), anomalies = chiffrees(base.fini())
    assert a["etat_prix"] == "connu" and a["gratuit"] is False and a["ecart_cout"] is False
    assert a["cout_recalcule"] == pytest.approx(attendu, abs=1e-9) and a["cout"] == attendu
    assert a["parts"]["ecriture"] == pytest.approx(250 / 1e6) and a["cout_source"] == "opencode"
    assert anomalies == {}


def test_ecart_entre_cout_stocke_et_recalcul_signale(base):
    base.session("s1", agg=(1000, 0, 0, 0, 0), cout=0.5)
    base.msg("s1", "assistant", data(1000, 0, 0, 0, 0, 0.5))
    avec_catalogue(base)
    (a,), anomalies = chiffrees(base.fini())
    assert a["cout"] == 0.5 and a["ecart_cout"] is True and anomalies == {"ecart_cout": 1}  # le stocké fait foi


def test_prix_absent_cout_null_hors_des_totaux(base):
    base.session("s1", agg=(300, 20, 0, 0, 0), cout=0.1)
    base.msg("s1", "assistant", data(100, 10, 0, 0, 0, 0.0, model=modele("inconnu-du-catalogue")))
    base.msg("s1", "assistant", data(200, 10, 0, 0, 0, 0.1))
    avec_catalogue(base)
    out, anomalies = chiffrees(base.fini())
    absent, connu = out[0], out[1]
    assert absent["etat_prix"] == "absent" and absent["cout"] is None and absent["cout_recalcule"] is None and absent["gratuit"] is False
    assert connu["etat_prix"] == "connu"
    blocs = mo.par_modele(out)
    assert {b["modele"]: b["cout"] is None for b in blocs} == {"opencode/inconnu-du-catalogue": True, "opencode/m-un": False}
    assert mcx_marques(blocs)["modeles_sans_cout"] == ["opencode/inconnu-du-catalogue"]
    assert all(b["impact"] is None for b in blocs)
    assert anomalies.get("cout_stocke_ignore") is None


def mcx_marques(blocs):
    import mesure_codex as mcx
    return mcx.marques_partielles(blocs)


def test_prix_sans_sortie_ou_stocke_a_zero_ne_prouve_pas_la_gratuite(base):
    base.session("s1", agg=(10, 0, 0, 0, 0), cout=0.0)
    base.msg("s1", "assistant", data(10, 0, 0, 0, 0, 0.0, model=modele("m-sans-sortie")))
    avec_catalogue(base)
    (a,), _ = chiffrees(base.fini())
    assert a["etat_prix"] == "absent" and a["cout"] is None and a["gratuit"] is False


def test_modele_gratuit_cout_zero_dans_les_totaux(base):
    base.session("s1", agg=(300, 20, 0, 0, 0), cout=0.1)
    base.msg("s1", "assistant", data(100, 10, 0, 0, 0, 0.0, model=modele("m-libre")))
    base.msg("s1", "assistant", data(200, 10, 0, 0, 0, 0.1))
    avec_catalogue(base)
    out, _ = chiffrees(base.fini())
    libre = out[0]
    assert libre["etat_prix"] == "gratuit" and libre["gratuit"] is True and libre["cout"] == 0.0 and libre["cout_recalcule"] == 0.0
    blocs = {b["modele"]: b for b in mo.par_modele(out)}
    assert blocs["opencode/m-libre"]["gratuit"] is True and blocs["opencode/m-libre"]["cout"] == dict.fromkeys(("entree", "ecriture", "lecture", "sortie"), 0.0)
    assert blocs["opencode/m-un"]["gratuit"] is False
    assert "modeles_sans_cout" not in mcx_marques(list(blocs.values()))


def test_raisonnement_compte_une_seule_fois_dans_la_sortie(base):
    attendu = (1135 * 10) / 1e6
    base.session("s1", agg=(0, 224, 911, 0, 0), cout=attendu)
    base.msg("s1", "assistant", data(0, 224, 911, 0, 0, attendu))
    avec_catalogue(base)
    (a,), _ = chiffrees(base.fini())
    assert (a["sortie_declaree"], a["raisonnement"], a["sortie"]) == (224, 911, 1135)
    assert a["parts"]["sortie"] == pytest.approx(0.01135, abs=1e-12) and a["ecart_cout"] is False
    (bloc,) = mo.par_modele([a])
    assert bloc["sortie"] == 1135 and bloc["raisonnement"] == 911


def test_ttl_inconnu_vaut_5_minutes_et_leve_le_drapeau(base):
    base.session("s1", agg=(0, 0, 0, 0, 3000), cout=0.0)
    base.msg("s1", "assistant", data(0, 0, 0, 0, 1000, 0.0))  # écriture {"5m": 2.5, "1h": 4} : le 5 min
    base.msg("s1", "assistant", data(0, 0, 0, 0, 1000, 0.0, model=modele("m-ttl")))  # {"12h": 5, "30m": 3} : le premier
    base.msg("s1", "assistant", data(0, 0, 0, 0, 1000, 0.0, model=modele("m-plat")))  # nombre seul
    avec_catalogue(base)
    out, _ = chiffrees(base.fini())
    # sans 5m, la première valeur dans l'ordre du catalogue, comme OpenCode 2.4.5 (Object.values(write)[0])
    assert [a["parts"]["ecriture"] * 1e6 for a in out] == pytest.approx([2500, 5000, 3000])
    assert all(a["ttl_inconnu"] is True for a in out)


def test_palier_de_contexte_sur_entree_lu_et_ecriture(base):
    base.session("s1", agg=(0, 0, 0, 0, 0), cout=0.0)
    base.msg("s1", "assistant", data(500, 100, 0, 400, 0, 0.0, model=modele("m-palier")))   # contexte 900 : palier de base
    base.msg("s1", "assistant", data(500, 100, 0, 600, 0, 0.0, model=modele("m-palier")))   # 1100 > 1000 : palier haut
    avec_catalogue(base)
    out, _ = chiffrees(base.fini())
    assert out[0]["cout_recalcule"] * 1e6 == pytest.approx(500 * 1 + 100 * 4)
    assert out[1]["cout_recalcule"] * 1e6 == pytest.approx(500 * 2 + 100 * 8)


def test_catalogue_absent_tous_les_prix_absents(base):
    base.session("s1", agg=(10, 0, 0, 0, 0), cout=0.2)
    base.msg("s1", "assistant", data(10, 0, 0, 0, 0, 0.2))
    out, anomalies = chiffrees(base.fini())
    assert out[0]["cout"] is None and anomalies == {"catalogue_indisponible": 1, "cout_stocke_ignore": 1}


def test_bout_en_bout_agents_csv_et_resume(base, tmp_path, monkeypatch, capsys):
    base.session("s1aaaaaa-1111", agg=(3000 + 40 + 7, 700 + 30 + 9, 911 + 1 + 4, 2000 + 11, 100 + 6), cout=0.1 + 0.3 + 0.05,
                 dossier="C:\\Mon Projet\\")
    base.session("s2bbbbbb-2222", agg=(5, 5, 0, 0, 0), cout=0.0, dossier="C:/autre")  # autre projet : ignoré
    base.msg("s1aaaaaa-1111", "assistant", data(3000, 700, 911, 2000, 100, 0.1))
    base.msg("s1aaaaaa-1111", "compaction", data(40, 30, 1, 0, 0, 0.3, model=modele("sans-prix")), cree=T0 + 4000)
    base.msg("s2bbbbbb-2222", "assistant", data(5, 5, 0, 0, 0, 0.0))
    avec_catalogue(base)
    chemin = base.fini()
    mo._decoder_catalogue.cache_clear()
    sortie = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["mesurer_couts.py", "--opencode", str(chemin), "--projet", "c:/mon projet", "--out", str(sortie)])
    assert mc.main() == 0
    with (sortie / "agents.csv").open(encoding="utf-8", newline="") as f:
        lignes_csv = list(csv.DictReader(f))
    assert [l["ventilation"] for l in lignes_csv] == ["appel", "compaction", "reste"]
    appel, compaction, reste = lignes_csv
    assert appel["session"] == "s1aaaaaa" and appel["type"] == "MAIN" and appel["sortie"] == str(700 + 911)
    assert appel["cout_usd"] == "0.1" and appel["ttl_inconnu"] == "True"
    assert compaction["cout_usd"] == "" and compaction["modeles_sans_cout"] == "sans-prix"
    assert reste["appels"] == "0" and reste["entree"] == "7" and reste["modele"] == "m-un"
    resume = (sortie / "resume.md").read_text(encoding="utf-8")
    assert "Modèles sans coût" in resume and "`opencode/sans-prix`" in resume
    assert "compaction (en delta)" in resume and "reste non attribué (en delta)" in resume
    assert "s2bbbbbb" not in resume and "**Total : 0.1500 $**" in resume
    assert "Impact paramétrique (ImpactIA / EcoLogits)" in resume and "Impact non estimé" in resume
    assert "Coût indisponible" in capsys.readouterr().out


def test_opencode_refuse_d_etre_combine(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "argv", ["mesurer_couts.py", "--opencode", "--vibe", str(tmp_path)])
    with pytest.raises(SystemExit):
        mc.main()


def test_base_introuvable_message_clair(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(sys, "argv", ["mesurer_couts.py", "--opencode", str(tmp_path / "absente.db"), "--out", str(tmp_path / "o")])
    assert mc.main() == 1
    assert "introuvable" in capsys.readouterr().err


def tarif(cote_entree, cote_sortie, contexte):
    cat = {"p": {"models": {"m": {"cost": {"text": {"input": cote_entree, "output": cote_sortie}}}}}}
    return mo.tarif_modele(cat, "p", "m", contexte)


def test_palier_gte_et_seuils_differents_par_cote_comme_opencode():
    # OpenCode 2.4.5 : gte lu comme gt (contexte > seuil) ; les seuils des deux côtés forment les paliers, le plus haut
    # dépassé est retenu, et un côté sans surcharge à ce seuil garde son prix de base.
    entree = {"price": 1, "overrides": [{"when": {"context": {"gte": 200}}, "price": 3}]}
    sortie = {"price": 4, "overrides": [{"when": {"context": {"gt": 100}}, "price": 8}]}
    assert (tarif(entree, sortie, 200)["entree"], tarif(entree, sortie, 200)["sortie"]) == (1, 8)
    assert (tarif(entree, sortie, 201)["entree"], tarif(entree, sortie, 201)["sortie"]) == (3, 4)
    ignore = {"price": 1, "overrides": [{"when": {"context": {"gt": 10}, "service_tier": {"equals": "priority"}}, "price": 9}]}
    assert tarif(ignore, {"price": 2}, 50)["entree"] == 1


def test_ecriture_explicite_et_unite_autre_que_le_token():
    entree = {"price": 1, "cache": {"read": 0.1, "explicit": {"read": 0.05, "write": 1.5}}}
    assert tarif(entree, {"price": 2}, 0)["ecriture"] == 1.5 and tarif(entree, {"price": 2}, 0)["lecture"] == 0.1
    assert tarif({"price": 0.025, "unit": "character"}, {"price": 0}, 0) is None


@pytest.mark.parametrize("overrides", [5, "x", {"a": 1}, [None, 3, {"when": 2}, {"when": {"context": {"gt": "1"}}}]])
def test_catalogue_malforme_ne_plante_pas(overrides):
    t = tarif({"price": 1, "overrides": overrides, "cache": {"write": {}}}, {"price": 2, "overrides": overrides}, 10**6)
    assert t == {"entree": 1.0, "sortie": 2.0, "lecture": 0.0, "ecriture": 0.0}


def test_bloc_par_modele_compte_le_recalcul_des_lignes_sans_cout_stocke(base, tmp_path, monkeypatch):
    base.session("s1aaaaaa-1111", agg=(2000, 0, 0, 0, 0), cout=0.002, dossier="C:/p")  # agrégat sans le coût manquant
    base.msg("s1aaaaaa-1111", "assistant", data(1000, 0, 0, 0, 0, 0.002))
    base.msg("s1aaaaaa-1111", "assistant", data(1000, 0, 0, 0, 0, None))  # message ancien sans coût : recalcul
    avec_catalogue(base)
    chemin = base.fini()
    mo._decoder_catalogue.cache_clear()
    sessions, _ = mo.lire_sessions(chemin)
    lignes = [a for s in sessions for a in s["appels"]]
    mo.chiffrer(lignes, chemin)
    (bloc,) = mo.par_modele(lignes)
    assert bloc["cout_retenu"] == pytest.approx(0.004) and bloc["cout_stocke"] == pytest.approx(0.002)
    sortie = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["mesurer_couts.py", "--opencode", str(chemin), "--projet", "C:/p", "--out", str(sortie)])
    mo._decoder_catalogue.cache_clear()
    assert mc.main() == 0
    resume = (sortie / "resume.md").read_text(encoding="utf-8")
    assert "| `opencode/m-un` | 2 |" in resume and "| 0.0040 $ | connu |" in resume and "**Total : 0.0040 $**" in resume


def test_filtre_par_modele_ne_garde_que_les_lignes_retenues(base, tmp_path, monkeypatch):
    # Deux sessions au même début d'identifiant (même quart d'heure chez OpenCode) ; le filtre ne retient que les compactions.
    for sid, nom in (("ses_da12aaaa-un", "m-un"), ("ses_da12bbbb-deux", "m-plat")):
        base.session(sid, agg=(10, 0, 0, 0, 0), cout=0.0, dossier="C:/p")
        base.msg(sid, "assistant", data(10, 0, 0, 0, 0, 0.0, model=modele(nom)))
    base.msg("ses_da12aaaa-un", "compaction", data(0, 0, 0, 0, 0, 0.0, model=modele("m-libre")), cree=T0 + 4000)
    avec_catalogue(base)
    chemin = base.fini()
    mo._decoder_catalogue.cache_clear()
    sortie = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["mesurer_couts.py", "--opencode", str(chemin), "--projet", "C:/p", "--out", str(sortie),
                                      "--filtre", "compaction"])
    assert mc.main() == 0
    resume = (sortie / "resume.md").read_text(encoding="utf-8")
    assert "`opencode/m-libre`" in resume and "`opencode/m-un`" not in resume and "`opencode/m-plat`" not in resume


def test_residu_flottant_de_cout_ne_cree_pas_de_reste(base):
    # 1.0 - sum([0.1] * 10) == 1.11e-16 : ne doit jamais émettre de ligne « reste » fantôme (même si maj tombe le mois suivant).
    base.session("s1", agg=(100, 100, 0, 0, 0), cout=1.0, maj=T0 + 30 * 86_400_000)
    for i in range(10):
        base.msg("s1", "assistant", data(10, 10, 0, 0, 0, 0.1), cree=T0 + 1000 + i)
    out, infos = lignes(base.fini())
    assert [a["ventilation"] for a in out] == ["appel"] * 10
    assert infos["anomalies"] == {}


def test_session_time_created_non_fini_rejetee(base):
    base.session("s_inf", agg=(10, 0, 0, 0, 0), cout=0.0, cree=9e999)
    base.msg("s_inf", "assistant", data(10, 0), cree=T0 + 1000)
    out, infos = lignes(base.fini())
    assert out == [] and infos["anomalies"] == {"session_illisible": 1}


def test_fork_trie_avant_origine_ne_masque_pas_le_message_d_origine(tmp_path):
    chemin = tmp_path / "dup.db"
    con = sqlite3.connect(chemin)
    con.executescript(SCHEMA.replace("id text PRIMARY KEY, session_id", "id text NOT NULL, session_id"))
    for sid, agg, cree in (("ses_a_fork", (0, 0, 0, 0, 0), T0 + 5000), ("ses_b_orig", (100, 50, 0, 0, 0), T0)):
        con.execute(
            "INSERT INTO session_v2 (id, parent_id, directory, cost, tokens_input, tokens_output, tokens_reasoning, "
            "tokens_cache_read, tokens_cache_write, agent, model, time_created, time_updated) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (sid, None, "C:/p", 0.0, *agg, "build", json.dumps(MODELE), cree, cree + 2000),
        )
    brut = json.dumps(data(100, 50, 0, 0, 0, 0.0))
    con.execute("INSERT INTO session_message (id, session_id, type, seq, time_created, data) VALUES (?,?,?,?,?,?)",
                ("m_partage", "ses_a_fork", "assistant", 1, T0 + 1000, brut))
    con.execute("INSERT INTO session_message (id, session_id, type, seq, time_created, data) VALUES (?,?,?,?,?,?)",
                ("m_partage", "ses_b_orig", "assistant", 1, T0 + 1000, brut))
    con.commit()
    con.close()
    out, infos = lignes(chemin)
    assert [(a["session"], a["ventilation"], a["appels"], a["entree"]) for a in out] == [("ses_b_orig", "appel", 1, 100)]
    assert infos["anomalies"] == {"message_fork_ignore": 1}


def test_lecture_base_en_mode_wal_ouverte_en_ecriture(tmp_path):
    b = Base(tmp_path / "wal.db")
    b.con.execute("PRAGMA journal_mode=WAL")
    b.session("s1", agg=(10, 5, 0, 0, 0), cout=0.0)
    b.msg("s1", "assistant", data(10, 5, 0, 0, 0, 0.0))
    b.con.commit()  # connexion écrivain volontairement laissée ouverte en mode WAL
    try:
        out, infos = lignes(b.chemin)
        assert [(a["ventilation"], a["entree"], a["sortie"]) for a in out] == [("appel", 10, 5)]
        assert infos["anomalies"] == {}
    finally:
        b.con.close()

