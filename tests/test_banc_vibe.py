"""0.28.0 story 5 : docs/banc-vibe.md — protocole, oracles fixés avant les runs, résultats vides."""

import re
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
DOC = RACINE / "docs" / "banc-vibe.md"
MARQUEUR = "indications, pas preuves"
MODELES = ["mistral-large-4-0", "zai-glm-5-3", "zai-glm-5-3-flash", "deepseek-v4-1-flash-1017"]
ROLES = ["dev-story", "reviewer", "second-avis", "lookup"]
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def lire() -> str:
    assert DOC.is_file(), "docs/banc-vibe.md absent"
    return DOC.read_text(encoding="utf-8").replace("\r\n", "\n")


def section(texte: str, motif: str) -> str:
    m = re.search(rf"^## {motif}.*$", texte, re.MULTILINE)
    assert m, f"section '## {motif}…' absente de docs/banc-vibe.md"
    suite = texte[m.end():]
    fin = re.search(r"^## ", suite, re.MULTILINE)
    return suite[: fin.start()] if fin else suite


def test_document_existe():
    lire()


def test_marqueur_indications_pas_preuves():
    assert MARQUEUR in lire()


def test_quatre_duels_et_quatre_modeles_nommes():
    texte = lire()
    for modele in MODELES:
        assert modele in texte, f"modèle {modele} absent de docs/banc-vibe.md"
    for role in ROLES:
        assert role in texte, f"rôle {role} absent de docs/banc-vibe.md"
    assert len(re.findall(r"(?i)duel", texte)) >= 4, "moins de quatre duels nommés"


def test_oracles_dates_et_avant_resultats():
    texte = lire()
    oracles = section(texte, r"Oracles et critères")
    assert DATE.search(oracles), "la section des oracles et critères n'est pas datée"
    assert texte.index("## Oracles et critères") < texte.index("## Résultats"), \
        "la section des oracles doit précéder la section Résultats"


def test_resultats_vides_sans_tableau_de_scores():
    resultats = section(lire(), r"Résultats")
    assert MARQUEUR in resultats
    assert re.search(r"(?i)aucun run", resultats), "la mention « aucun run joué » manque dans Résultats"
    lignes_tableau = [l for l in resultats.splitlines() if l.lstrip().startswith("|")]
    assert not lignes_tableau, f"tableau de scores présent dans Résultats avant tout run : {lignes_tableau}"
