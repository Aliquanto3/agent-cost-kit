"""0.28.0 story 5 : docs/banc-vibe.md — protocole, oracles fixés avant les runs, résultats vides."""

import re
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
DOC = RACINE / "docs" / "banc-vibe.md"
MARQUEUR = "indications, pas preuves"
MODELES = ["mistral-large-4-0", "zai-glm-5-3", "zai-glm-5-3-flash", "deepseek-v4-1-flash-1017"]
ROLES = ["dev-story", "reviewer", "second-avis", "lookup"]
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
LIGNE_CELLULE = re.compile(r"^\|\s*(\d)\s*\|\s*(titulaire|candidate)\s*\|")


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


def test_resultats_porte_le_marqueur_et_une_ligne_par_cellule():
    resultats = section(lire(), r"Résultats")
    assert MARQUEUR in resultats, "Résultats doit porter le marqueur « indications, pas preuves »"
    lignes = [l for l in resultats.splitlines() if LIGNE_CELLULE.match(l)]
    assert lignes, "aucune ligne de cellule jouée (| duel | titulaire|candidate | …) dans Résultats"
    couples = [LIGNE_CELLULE.match(l).groups() for l in lignes]
    assert len(set(couples)) == len(couples), f"deux lignes pour la même cellule : {couples}"
    for ligne in lignes:
        assert re.search(r"\|\s*(vert|rouge)\s*\|", ligne), f"oracle absent de la ligne : {ligne[:60]}"


def test_critere_duel2_appuye_sur_fiches_et_contre_revue_independante():
    oracles = section(lire(), r"Oracles et critères").lower()
    for motif in ["verite-terrain.json", "consigne-contre-revue.md", "contre-revue indépendante"]:
        assert motif in oracles, f"{motif} absent du critère de qualité de la section Oracles et critères"
    assert "revue du setup testé" in oracles, "la règle de bancs/README.md (jamais la revue du setup testé) manque"
    # un constat « vérifié » est défini par la preuve (vocabulaire de verite-terrain.json)
    assert "rejouee" in oracles and "`lue`" in oracles, "la définition d'un constat vérifié (rejouee/lue) manque"
    assert "nonconf" in oracles, "les preuves non vérifiées (rapportee/nonconf) doivent être distinguées"
    # un reviewer qui rate des fiches est disqualifié, le coût reste second
    assert "ne peut pas être retenu" in oracles, "la disqualification d'un reviewer qui rate des fiches manque"
    assert "second critère" in oracles, "le coût doit rester le second critère, pas le premier"


def test_un_essai_par_cellule_et_reclassement_reporte_au_banc_complet():
    texte = lire()
    assert "un seul essai par cellule" in texte, "le protocole doit dire qu'il n'y a qu'un essai par cellule"
    assert "3 essais par cellule" in texte, "la règle des 3 essais de bancs/README.md doit être citée"
    assert re.search(r"ne reclasse pas la grille", texte), "le banc à un essai ne doit pas reclasser la grille"
    assert "banc complet" in texte, "la décision de reclassement doit être reportée au banc complet"
    resultats = section(texte, r"Résultats")
    assert "un essai par cellule" in resultats, "Résultats doit porter la limite « un essai par cellule »"


def test_devis_recalcule_avec_les_contre_revues():
    devis = section(lire(), r"Devis")
    assert "64 sessions" in devis, "le devis doit compter 32 passes + 32 contre-revues = 64 sessions"
    assert "28 $" in devis, "le plafond ajusté (28 $) manque dans le devis"
    assert "16,20 $" in devis, "le coût total recalculé (≈ 16,20 $) manque dans le devis"
