"""0.40.0 : niveaux retouche et doc de l'aiguillage (docs/aiguillage-stories.md)."""

from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent


def _lire(rel: str) -> str:
    return (RACINE / rel).read_text(encoding="utf-8")


def test_niveaux_dans_l_aiguillage():
    a = _lire("docs/aiguillage-stories.md")
    assert "## Niveaux retouche et doc" in a
    assert "relâche une garde" in a  # garde-fou : décision humaine datée
    assert "n'est jamais une retouche" in a  # module importé partout


def test_consigne_globale_retouche():
    g = _lire("modeles/CLAUDE.global.md")
    assert "sauf changement de niveau doc" in g
    assert "`reviewer` seulement sur constat medium ou high" in g
    assert "pas après chaque retouche" in g
    assert "ni à risque ni transverse → `dev-story` direct" in g  # règle 0.24.0 conservée


def test_fiche_experimentale():
    assert "## niveaux retouche et doc" in _lire("docs/experimental.md")
