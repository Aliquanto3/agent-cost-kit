"""Table des effectifs et intervalles des chiffres de tête (bibliothèque standard seulement, Python 3.10).

Lit ``bancs/valeurs-tete.csv`` (``chiffre,source,valeur`` : une ligne par story, par projet ou par
essai, recopiée d'un tableau publié) et écrit, pour chaque chiffre : effectif n, médiane, étendue et
intervalle à 95 % de la médiane (bootstrap, ``stats_kit.intervalle_mediane``) si n >= 10, sinon
« n < 10 ». Aucune valeur n'est calculée ni inventée : seules les valeurs du fichier comptent.

Usage :
    uv run --no-project python scripts/intervalles_mesures.py            # table sur la sortie standard
    uv run --no-project python scripts/intervalles_mesures.py --ecrire   # régénère docs/mesures.md
    uv run --no-project python scripts/intervalles_mesures.py --verifier # code 1 si la table est périmée
"""

from __future__ import annotations

import argparse
import csv
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from stats_kit import intervalle_mediane  # noqa: E402

RACINE = Path(__file__).resolve().parent.parent
VALEURS = RACINE / "bancs" / "valeurs-tete.csv"
MESURES = RACINE / "docs" / "mesures.md"
DEBUT = "<!-- intervalles-mesures:debut -->"
FIN = "<!-- intervalles-mesures:fin -->"
EN_TETE = (
    "| Chiffre | n | Médiane | Étendue | Intervalle à 95 % |",
    "|---|---|---|---|---|",
)


def lire_valeurs(chemin: Path = VALEURS) -> dict[str, list[float]]:
    """Valeurs par chiffre, dans l'ordre du fichier."""
    par_chiffre: dict[str, list[float]] = {}
    with chemin.open(encoding="utf-8", newline="") as f:
        for ligne in csv.DictReader(f):
            par_chiffre.setdefault(ligne["chiffre"], []).append(float(ligne["valeur"]))
    return par_chiffre


def _fr(x: float) -> str:
    return f"{x:g}".replace(".", ",") if x == int(x) else f"{x:.2f}".rstrip("0").replace(".", ",")


def ligne_table(chiffre: str, valeurs: list[float]) -> str:
    n = len(valeurs)
    mediane = statistics.median(valeurs)
    etendue = f"{_fr(min(valeurs))} à {_fr(max(valeurs))}"
    intervalle = intervalle_mediane(valeurs)
    if intervalle is None:
        texte = f"n < 10 (n = {n}), pas d'intervalle"
    else:
        texte = f"{_fr(intervalle[0])} à {_fr(intervalle[1])}"
    return f"| {chiffre} | {n} | {_fr(mediane)} | {etendue} | {texte} |"


def table(chemin: Path = VALEURS) -> str:
    lignes = [ligne_table(c, v) for c, v in lire_valeurs(chemin).items()]
    return "\n".join([*EN_TETE, *lignes])


def bloc(chemin: Path = VALEURS) -> str:
    return f"{DEBUT}\n{table(chemin)}\n{FIN}"


def table_du_document(texte: str) -> str | None:
    """Le bloc entre marqueurs (marqueurs compris), ou None s'il manque."""
    if DEBUT not in texte or FIN not in texte:
        return None
    debut = texte.index(DEBUT)
    return texte[debut : texte.index(FIN) + len(FIN)]


def table_est_a_jour(doc: Path = MESURES, valeurs: Path = VALEURS) -> bool:
    return table_du_document(doc.read_text(encoding="utf-8")) == bloc(valeurs)


def ecrire(doc: Path = MESURES, valeurs: Path = VALEURS) -> None:
    texte = doc.read_text(encoding="utf-8")
    actuel = table_du_document(texte)
    if actuel is None:
        raise SystemExit(f"marqueurs {DEBUT} / {FIN} absents de {doc}")
    doc.write_text(texte.replace(actuel, bloc(valeurs)), encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = p.add_mutually_exclusive_group()
    g.add_argument("--ecrire", action="store_true", help="régénère la table de docs/mesures.md")
    g.add_argument("--verifier", action="store_true", help="échoue si la table de docs/mesures.md est périmée")
    a = p.parse_args(argv)
    if a.verifier:
        if table_est_a_jour():
            return 0
        print("docs/mesures.md : table périmée, lancer scripts/intervalles_mesures.py --ecrire", file=sys.stderr)
        return 1
    if a.ecrire:
        ecrire()
        return 0
    sys.stdout.reconfigure(encoding="utf-8")
    print(table())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
