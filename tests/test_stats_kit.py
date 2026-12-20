"""``stats_kit.intervalle_mediane`` (story 2.1) : bootstrap de la médiane, déterministe, None sous 10 valeurs."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import stats_kit

VALEUR_FIGEE = (9.5, 10.75)
NOVEMBRE = [8.0, 9.0, 9.5, 10.0, 10.0, 10.0, 10.0, 10.5, 11.0, 12.0]


@pytest.mark.parametrize("n", [0, 1, 5, 9])
def test_sous_dix_valeurs_rend_none(n):
    assert stats_kit.intervalle_mediane([1.0 + i for i in range(n)]) is None


def test_meme_graine_meme_intervalle():
    assert stats_kit.intervalle_mediane(NOVEMBRE) == stats_kit.intervalle_mediane(NOVEMBRE)


def test_valeur_figee():
    assert stats_kit.intervalle_mediane(NOVEMBRE) == VALEUR_FIGEE


def test_graine_differente_peut_changer_l_intervalle_sans_sortir_des_bornes():
    bas, haut = stats_kit.intervalle_mediane(NOVEMBRE, graine=7)
    assert 8.0 <= bas <= 10.0 <= haut <= 12.0


def test_valeurs_identiques_intervalle_degenere():
    assert stats_kit.intervalle_mediane([3.0] * 12) == (3.0, 3.0)


def test_niveau_plus_bas_donne_un_intervalle_inclus():
    bas95, haut95 = stats_kit.intervalle_mediane(NOVEMBRE, niveau=0.95)
    bas50, haut50 = stats_kit.intervalle_mediane(NOVEMBRE, niveau=0.5)
    assert bas95 <= bas50 <= haut50 <= haut95


def test_parametres_invalides():
    with pytest.raises(ValueError, match="niveau"):
        stats_kit.intervalle_mediane(NOVEMBRE, niveau=1.0)
    with pytest.raises(ValueError, match="tirages"):
        stats_kit.intervalle_mediane(NOVEMBRE, tirages=0)
