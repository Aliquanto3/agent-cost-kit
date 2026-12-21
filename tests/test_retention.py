"""Rétention des transcriptions (story 3.3) : ``retention.py`` et ses avertissements dans les mesures."""

from __future__ import annotations

import json
import os
import sys
import time
from argparse import Namespace
from datetime import date, datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import bilan_tokens as bt
import mesurer_couts as mc
import retention
from test_mesurer_comparer import DEPOT, faux_projet, fuseau_utc, lancer  # noqa: F401  (fuseau_utc : fixture autouse)


def reglages(tmp_path: Path, contenu) -> Path:
    (tmp_path / "settings.json").write_text(
        contenu if isinstance(contenu, str) else json.dumps(contenu), encoding="utf-8"
    )
    return tmp_path


def test_periode_sans_fichier_ni_cle(tmp_path):
    assert retention.periode(tmp_path) == (30, "defaut")
    assert retention.periode(reglages(tmp_path, {"effortLevel": "medium"})) == (30, "defaut")


def test_periode_reglee(tmp_path):
    assert retention.periode(reglages(tmp_path, {"cleanupPeriodDays": 90})) == (90, "reglage")
    assert retention.periode(reglages(tmp_path, {"cleanupPeriodDays": 1})) == (1, "reglage")


@pytest.mark.parametrize("valeur", [0, -3, "x", "90", True, False, 12.5, None, [90]])
def test_periode_valeur_invalide(tmp_path, valeur):
    assert retention.periode(reglages(tmp_path, {"cleanupPeriodDays": valeur})) == (30, "invalide")


@pytest.mark.parametrize("texte", ["{pas du json", "[1, 2]", '"x"'])
def test_periode_fichier_illisible(tmp_path, texte):
    assert retention.periode(reglages(tmp_path, texte)) == (30, "invalide")


def test_horizon():
    assert retention.horizon(30, date(2026, 12, 21)) == date(2026, 11, 21)
    assert retention.horizon(30, datetime(2026, 12, 21, 23, 59)) == date(2026, 11, 21)
    assert retention.horizon(180, date(2026, 12, 21)) == date(2026, 6, 24)


def vieillir(racine: Path, jours: float) -> None:
    """Date de modification de la plus vieille transcription : `jours` jours dans le passé."""
    plus_vieux = sorted(racine.rglob("*.jsonl"))[0]
    passe = time.time() - jours * 86400
    os.utime(plus_vieux, (passe, passe))


SORTIES = ("agents.csv", "arbres.csv", "resume.md")


def test_mesurer_avertit_sur_stderr_sans_changer_les_sorties(tmp_path, capsys):
    aujourdhui = date.today().isoformat()
    racine = faux_projet(tmp_path, [(aujourdhui, 1.0), (aujourdhui, 2.0)])
    assert lancer(racine, tmp_path / "avant") == 0
    capture = capsys.readouterr()
    assert "cleanupPeriodDays" not in capture.err

    vieillir(racine, 27)
    assert lancer(racine, tmp_path / "apres") == 0
    capture = capsys.readouterr()
    attendu = date.fromtimestamp(time.time() - 27 * 86400) + (date(2026, 1, 31) - date(2026, 1, 1))
    assert (
        f"Claude Code supprime les transcriptions de plus de 30 jours (cleanupPeriodDays) : les mesures "
        f"d'avant le {attendu:%d/%m} disparaîtront. `/cost-kit-install` propose de relever ce délai."
    ) in capture.err
    for nom in SORTIES:
        assert (tmp_path / "apres" / nom).read_bytes() == (tmp_path / "avant" / nom).read_bytes()
    assert "cleanupPeriodDays" not in capture.out


def test_mesurer_pas_d_avertissement_a_25_jours_ou_avec_un_delai_plus_long(tmp_path, capsys):
    racine = faux_projet(tmp_path, [(date.today().isoformat(), 1.0)])
    vieillir(racine, 24)
    assert lancer(racine, tmp_path / "o1") == 0
    assert "cleanupPeriodDays" not in capsys.readouterr().err
    vieillir(racine, 27)
    reglages(tmp_path, {"cleanupPeriodDays": 90})  # tmp_path = parent de `projects`
    assert lancer(racine, tmp_path / "o2") == 0
    assert "cleanupPeriodDays" not in capsys.readouterr().err


def test_mesurer_periode_avant_l_horizon_ajoute_la_cle(tmp_path, capsys):
    racine = faux_projet(tmp_path, [("2026-11-05", 1.0), ("2026-12-05", 2.0)])
    args = ("--comparer", "2026-11-01..2026-11-30", "2026-12-01..2026-12-20")
    assert lancer(racine, tmp_path / "o", *args, aujourdhui=date(2026, 12, 21)) == 0
    err = capsys.readouterr().err
    assert "Période incomplète : elle commence le 01/11/2026, avant le 21/11/2026" in err
    comparaison = json.loads((tmp_path / "o" / "comparaison.json").read_text(encoding="utf-8"))
    assert comparaison["avertissements"] == [(
        "Période incomplète : elle commence le 01/11/2026, avant le 21/11/2026, limite de conservation des "
        "transcriptions (30 jours, cleanupPeriodDays) ; les jours plus anciens ont pu être supprimés. "
        "`/cost-kit-install` propose de relever ce délai."
    )]


def test_mesurer_periode_apres_l_horizon_sans_cle(tmp_path, capsys):
    racine = faux_projet(tmp_path, [("2026-12-05", 2.0)])
    assert lancer(racine, tmp_path / "o", "--comparer", "2026-11-21..2026-12-01", "2026-12-02..2026-12-20",
                  aujourdhui=date(2026, 12, 21)) == 0
    assert "Période incomplète" not in capsys.readouterr().err
    assert "avertissements" not in json.loads((tmp_path / "o" / "comparaison.json").read_text(encoding="utf-8"))


def test_mesurer_du_avant_l_horizon_avertit_seulement(tmp_path, capsys):
    racine = faux_projet(tmp_path, [("2026-12-05", 2.0)])
    assert lancer(racine, tmp_path / "o", "--du", "2026-11-01", aujourdhui=date(2026, 12, 21)) == 0
    assert "Période incomplète" in capsys.readouterr().err
    assert not (tmp_path / "o" / "comparaison.json").exists()


def test_mesurer_avant_apres_proche_de_l_horizon(tmp_path, capsys):
    racine = faux_projet(tmp_path, [("2026-12-05", 2.0)])
    assert lancer(racine, tmp_path / "o", "--avant-apres", "2026-12-10", aujourdhui=date(2026, 12, 21)) == 0
    # A = 30 jours avant le 10/12 : commence le 10/11, avant l'horizon du 21/11
    assert "commence le 10/11/2026, avant le 21/11/2026" in capsys.readouterr().err
    assert "avertissements" in json.loads((tmp_path / "o" / "comparaison.json").read_text(encoding="utf-8"))


def options_bilan(racine: Path, out: Path, mois: str) -> Namespace:
    return Namespace(mois=mois, dossier=None, racine=racine, machine="pc", out=out, mix=mc.MIX_DEFAUT,
                     methode=mc.METHODE_DEFAUT)


def bilan_json(out: Path, mois: str) -> dict:
    return json.loads((out / f"{mois}-pc.json").read_text(encoding="utf-8"))


def projet_du_mois(tmp_path: Path, mois: str) -> Path:
    return faux_projet(tmp_path, [(f"{mois}-05", 1.0)])


def test_bilan_mois_ancien_porte_les_avertissements(tmp_path, capsys):
    racine = projet_du_mois(tmp_path, "2026-10")
    assert bt.commande_collecte(options_bilan(racine, tmp_path / "o", "2026-10")) == 0
    assert bilan_json(tmp_path / "o", "2026-10")["avertissements"] == ["periode_avant_horizon"]
    assert "Période incomplète : elle commence le 01/10/2026" in capsys.readouterr().err


def test_bilan_mois_courant_sans_la_cle(tmp_path, capsys):
    mois = datetime.now(bt.UTC).strftime("%Y-%m")
    racine = projet_du_mois(tmp_path, mois)
    assert bt.commande_collecte(options_bilan(racine, tmp_path / "o", mois)) == 0
    assert "avertissements" not in bilan_json(tmp_path / "o", mois)
    assert "Période incomplète" not in capsys.readouterr().err


def test_bilan_mois_ancien_sans_avertissement_si_delai_long(tmp_path):
    racine = projet_du_mois(tmp_path, "2026-10")
    reglages(tmp_path, {"cleanupPeriodDays": 36500})
    assert bt.commande_collecte(options_bilan(racine, tmp_path / "o", "2026-10")) == 0
    assert "avertissements" not in bilan_json(tmp_path / "o", "2026-10")


def test_periode_flottant_entier_compte_comme_entier(tmp_path):
    # JSON ne distingue pas 365 de 365.0 pour Claude Code : le kit non plus.
    assert retention.periode(reglages(tmp_path, '{"cleanupPeriodDays": 365.0}')) == (365, "reglage")


def test_fusion_reporte_les_avertissements(tmp_path):
    """Flux multi-PC : un seul bilan partiel suffit pour que le consolidé le dise."""
    pc1, pc2 = tmp_path / "pc1", tmp_path / "pc2"
    racine1, racine2 = projet_du_mois(pc1, "2026-10"), projet_du_mois(pc2, "2026-10")
    reglages(pc2, {"cleanupPeriodDays": 36500})  # pc2 garde tout : pas d'avertissement
    options1 = options_bilan(racine1, tmp_path / "o1", "2026-10")
    options2 = options_bilan(racine2, tmp_path / "o2", "2026-10")
    options2.machine = "pc2"
    assert bt.commande_collecte(options1) == 0 and bt.commande_collecte(options2) == 0
    assert "avertissements" not in json.loads((tmp_path / "o2" / "2026-10-pc2.json").read_text(encoding="utf-8"))
    fichiers = [str(tmp_path / "o1" / "2026-10-pc.json"), str(tmp_path / "o2" / "2026-10-pc2.json")]
    assert bt.commande_fusion(Namespace(fusionner=fichiers, out=tmp_path / "f")) == 0
    consolide = json.loads((tmp_path / "f" / "2026-10-consolide.json").read_text(encoding="utf-8"))
    assert consolide["avertissements"] == ["periode_avant_horizon"]

    seul = [str(tmp_path / "o2" / "2026-10-pc2.json")]
    assert bt.commande_fusion(Namespace(fusionner=seul, out=tmp_path / "g")) == 0
    assert "avertissements" not in json.loads((tmp_path / "g" / "2026-10-consolide.json").read_text(encoding="utf-8"))
