"""``installer_global.py`` (story 3.3) : relève de ``cleanupPeriodDays``, sans toucher au reste."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import installer_global as ig

AUTRES = {"proxy": "http://localhost:1", "env": {"MA_VAR": "1"}, "permissions": {"allow": ["Bash(ls:*)"]}}


@pytest.fixture()
def executer(monkeypatch, tmp_path, capsys):
    def _executer(*extra: str) -> str:
        monkeypatch.setattr(sys, "argv", ["installer_global.py", "--claude-dir", str(tmp_path), *extra])
        assert ig.main() == 0
        return capsys.readouterr().out

    return _executer


def ecrire(tmp_path: Path, reglages: dict) -> None:
    (tmp_path / "settings.json").write_text(json.dumps(reglages), encoding="utf-8")


def lire(tmp_path: Path) -> dict:
    return json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))


def test_sans_cle_180_est_propose_puis_ecrit(tmp_path, executer):
    ecrire(tmp_path, AUTRES)
    projets = tmp_path / "projects" / "p"
    projets.mkdir(parents=True)
    (projets / "a.jsonl").write_bytes(b"x" * 1500)
    (projets / "b.jsonl").write_bytes(b"y" * 548)
    apercu = executer()
    assert "cleanupPeriodDays : absent (défaut 30 jours) -> 180" in apercu
    assert "pèse aujourd'hui 2,0 Ko" in apercu
    assert "Le kit ne baisse jamais ce réglage." in apercu
    assert "code, sorties d'outils" in apercu
    assert "Attention : cleanupPeriodDays" not in apercu  # clé absente : pas d'alerte de relève
    assert "cleanupPeriodDays" not in lire(tmp_path)  # aperçu seulement
    executer("--appliquer")
    reglages = lire(tmp_path)
    assert reglages["cleanupPeriodDays"] == 180
    assert reglages["proxy"] == "http://localhost:1"
    assert reglages["env"]["MA_VAR"] == "1"
    assert "Bash(ls:*)" in reglages["permissions"]["allow"]
    assert reglages["effortLevel"] == "medium"  # REGLAGES appliqués comme avant


def test_valeur_plus_haute_jamais_touchee(tmp_path, executer):
    ecrire(tmp_path, {**AUTRES, "cleanupPeriodDays": 365})
    apercu = executer()
    assert "cleanupPeriodDays" not in apercu
    executer("--appliquer")
    assert lire(tmp_path)["cleanupPeriodDays"] == 365
    assert lire(tmp_path)["proxy"] == "http://localhost:1"


def test_valeur_egale_a_la_cible_jamais_touchee(tmp_path, executer):
    ecrire(tmp_path, {"cleanupPeriodDays": 180})
    assert "cleanupPeriodDays" not in executer()


def test_valeur_plus_basse_releve_avec_alerte(tmp_path, executer):
    ecrire(tmp_path, {**AUTRES, "cleanupPeriodDays": 90})
    apercu = executer()
    assert "cleanupPeriodDays : 90 -> 180" in apercu
    assert "Attention : cleanupPeriodDays : relève de 90 à 180 jours." in apercu
    assert lire(tmp_path)["cleanupPeriodDays"] == 90
    executer("--appliquer")
    assert lire(tmp_path)["cleanupPeriodDays"] == 180
    assert lire(tmp_path)["env"]["MA_VAR"] == "1"
    assert (tmp_path / f"settings.json.avant-cost-kit-{__import__('datetime').date.today():%Y%m%d}").exists()


@pytest.mark.parametrize("valeur", [0, "x", True])
def test_valeur_invalide_remplacee_avec_alerte(tmp_path, executer, valeur):
    ecrire(tmp_path, {"cleanupPeriodDays": valeur})
    assert "est invalide (entier >= 1 attendu) : remplacé par 180 jours." in executer("--appliquer")
    assert lire(tmp_path)["cleanupPeriodDays"] == 180


def test_taille_lisible():
    assert ig.taille_lisible(0) == "0 o"
    assert ig.taille_lisible(1023) == "1023 o"
    assert ig.taille_lisible(1536) == "1,5 Ko"
    assert ig.taille_lisible(5 * 1024**2) == "5,0 Mo"


@pytest.mark.parametrize("valeur", [365.0, "365", 365.5, "400"])
def test_valeur_haute_mal_typee_jamais_baissee(tmp_path, executer, valeur):
    """Le kit ne baisse jamais ce réglage, même écrit en flottant ou en chaîne."""
    ecrire(tmp_path, {"cleanupPeriodDays": valeur})
    apercu = executer("--appliquer")
    assert "-> 180" not in apercu
    assert lire(tmp_path)["cleanupPeriodDays"] == valeur
    if valeur != 365.0:  # 365.0 vaut 365 pour Claude Code : rien à dire
        assert "laissé tel quel, à corriger à la main (entier, au moins 180)." in apercu


def test_flottant_entier_plus_bas_releve(tmp_path, executer):
    ecrire(tmp_path, {"cleanupPeriodDays": 90.0})
    assert "Attention : cleanupPeriodDays : relève de 90 à 180 jours." in executer("--appliquer")
    assert lire(tmp_path)["cleanupPeriodDays"] == 180
