"""Mesure OpenCode (``scripts/mesure_opencode.py``), story 1 : lecture et normalisation.

Bases SQLite construites par le test (schéma observé sur OpenCode 2.4.5), aucune donnée réelle.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import mesure_opencode as mo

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
