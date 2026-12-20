"""Story 2.3 : effectifs et intervalles des chiffres de tête (table de docs/mesures.md, README, vitrine)."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "scripts"))
import intervalles_mesures as im

MESURES = RACINE / "docs" / "mesures.md"
README_EN = RACINE / "README.md"
README_FR = RACINE / "README.fr.md"
PAGE = RACINE / "site" / "index.html"


def _csv(tmp_path: Path, lignes: list[tuple[str, str, float]]) -> Path:
    chemin = tmp_path / "valeurs.csv"
    chemin.write_text(
        "chiffre,source,valeur\n" + "".join(f"{c},{s},{v}\n" for c, s, v in lignes), encoding="utf-8"
    )
    return chemin


def test_table_de_mesures_a_jour():
    assert im.table_est_a_jour(), "lancer scripts/intervalles_mesures.py --ecrire"
    assert im.main(["--verifier"]) == 0


def test_chiffre_de_trois_valeurs_etendue_sans_intervalle(tmp_path):
    chemin = _csv(tmp_path, [("Part (%)", "a#L1", 47), ("Part (%)", "a#L2", 38), ("Part (%)", "a#L3", 36)])
    assert im.ligne_table("Part (%)", im.lire_valeurs(chemin)["Part (%)"]) == (
        "| Part (%) | 3 | 38 | 36 à 47 | n < 10 (n = 3), pas d'intervalle |"
    )


def test_dix_valeurs_donnent_un_intervalle(tmp_path):
    chemin = _csv(tmp_path, [("X", f"a#L{i}", float(i)) for i in range(1, 11)])
    assert im.ligne_table("X", im.lire_valeurs(chemin)["X"]) == "| X | 10 | 5,5 | 1 à 10 | 3 à 8,5 |"


def test_neuf_valeurs_pas_d_intervalle(tmp_path):
    chemin = _csv(tmp_path, [("X", f"a#L{i}", float(i)) for i in range(1, 10)])
    assert im.ligne_table("X", im.lire_valeurs(chemin)["X"]) == "| X | 9 | 5 | 1 à 9 | n < 10 (n = 9), pas d'intervalle |"


def test_ecrire_remplace_la_table_et_detecte_la_peremption(tmp_path):
    valeurs = _csv(tmp_path, [("A", "s#L1", 2.5), ("A", "s#L2", 3.5)])
    doc = tmp_path / "mesures.md"
    doc.write_text(f"avant\n{im.DEBUT}\nvieille table\n{im.FIN}\naprès\n", encoding="utf-8")
    assert not im.table_est_a_jour(doc, valeurs)
    im.ecrire(doc, valeurs)
    assert doc.read_text(encoding="utf-8") == (
        "avant\n" + im.DEBUT + "\n| Chiffre | n | Médiane | Étendue | Intervalle à 95 % |\n|---|---|---|---|---|\n"
        "| A | 2 | 3 | 2,5 à 3,5 | n < 10 (n = 2), pas d'intervalle |\n" + im.FIN + "\naprès\n"
    )
    assert im.table_est_a_jour(doc, valeurs)


def test_marqueurs_absents_refuses(tmp_path):
    doc = tmp_path / "mesures.md"
    doc.write_text("rien\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        im.ecrire(doc, _csv(tmp_path, [("A", "s", 1)]))


def test_valeurs_du_fichier_publie():
    v = im.lire_valeurs()
    assert [len(x) for x in v.values()] == [3, 3, 3, 3, 5]
    nuit = list(v.values())[-1]
    assert nuit == [2.41, 1.21, 2.29, 3.37, 2.36]


# --- README et vitrine : chaque chiffre de tête porte son effectif et renvoie à sa ligne ---

# README : lien relatif ; site : URL absolue du dépôt (la page est servie par GitHub Pages)
_LIEN = re.compile(
    r"(?:\]\(|href=\")(?:https://github\.com/Aliquanto3/agent-cost-kit/blob/master/)?docs/mesures\.md\?plain=1#L(\d+)[)\"]"
)
_EFFECTIF = re.compile(r"\bn = \d+ (?:stories|projects|projets|runs|essais)\b|\b\d+ (?:projects|projets)\b|count not published|effectif non publié")
FIGURES = {
    README_EN: ["4 to 5 times", "36 to 47 %", "28 to 30 %", "78 to 86 %", "0.31 to 0.36", "$2.36", "$16.57", "about 80 %"],
    README_FR: ["4 à 5 fois", "36 à 47 %", "28 à 30 %", "78 à 86 %", "0,31 à 0,36", "2,36 $", "16,57 $", "environ 80 %"],
    PAGE: ["4 to 5 times", "36 to 47 %", "28 to 30 %", "78 to 86 %", "0.31 to 0.36", "$2.36", "$16.57", "about 80 %"],
}


def _texte(chemin: Path) -> str:
    t = chemin.read_text(encoding="utf-8")
    if chemin == PAGE:
        t = re.sub(r"<style.*?</style>", " ", t, flags=re.DOTALL)
        t = re.sub(r"<[^>]+>", "", t)
    return t


@pytest.mark.parametrize("chemin", [README_EN, README_FR, PAGE], ids=["en", "fr", "site"])
def test_chaque_chiffre_de_tete_porte_son_effectif(chemin):
    texte = _texte(chemin)
    for figure in FIGURES[chemin]:
        positions = [m.start() for m in re.finditer(re.escape(figure), texte)]
        assert positions, figure
        for debut in positions:
            suite = texte[debut : debut + 250]
            assert _EFFECTIF.search(suite), (figure, suite[:120])


def _ligne_de(lignes: list[str], jeton: str) -> int:
    debut = next(i for i, ligne in enumerate(lignes) if ligne.startswith("## Effectifs et intervalles"))
    return next(i + 1 for i in range(debut, len(lignes)) if jeton in lignes[i])


@pytest.mark.parametrize("chemin", [README_EN, README_FR, PAGE], ids=["en", "fr", "site"])
def test_liens_vers_les_lignes_de_mesures(chemin):
    lignes = MESURES.read_text(encoding="utf-8").splitlines()
    cibles = {
        "| Part de l'agent intermédiaire": "36 à 47",
        "| Surcoût du cache à 1 h": "28 à 30",
        "| Sous-agents sans aucune expiration": "78 à 86",
        "| Part du cache dans le coût": "79 à 80",
        "| Coût de la chaîne d'une story": "1,21 à 3,37",
        "| 4 fois moins cher": "2,36 $",
        "| 5 fois moins cher": "6,77 à 7,31 $",
        "| 0,31 à 0,36 $": "3 projets",
    }
    texte = chemin.read_text(encoding="utf-8")
    assert "mesures.md#" not in texte, "lien vers un titre : renvoyer à la ligne (?plain=1#Lnn)"
    liens = {int(n) for n in _LIEN.findall(texte)}
    for debut, contenu in cibles.items():
        numero = _ligne_de(lignes, debut)
        assert contenu in lignes[numero - 1], (debut, contenu)
        assert numero in liens, (debut, numero)
