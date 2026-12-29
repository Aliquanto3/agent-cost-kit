"""Fixtures communes : états disque des bancs, construits une fois par processus puis recopiés.

Préparer un banc (dépôts, clones, `git gc`) prend jusqu'à 20 s sous Windows. Les tests qui utilisent `banc`
reçoivent donc tous le même chemin `tmp_path`, vidé avant chacun : les chemins absolus écrits dans les clones
restent valides, et chaque test part d'une copie neuve de l'état préparé par le vrai code.
"""

import copy
import os
import shutil
import sys
import zlib
from pathlib import Path

import pytest


def pytest_configure(config):
    # connu même sans pytest-xdist, qui l'emploie avec `--dist loadgroup` (CI)
    config.addinivalue_line("markers", "xdist_group(name): tests à jouer dans le même processus")


def _efface(chemin: Path) -> None:
    def relance(func, p, _exc):  # objets Git en lecture seule sous Windows
        os.chmod(p, 0o777)
        func(p)
    if chemin.exists():
        shutil.rmtree(chemin, **{"onexc" if sys.version_info >= (3, 12) else "onerror": relance})


def _etat(racine: Path) -> dict[str, tuple]:
    """Chemin relatif → (taille, date) ; None pour un dossier."""
    vus, pile = {}, [str(racine)]
    while pile:
        with os.scandir(pile.pop()) as entrees:
            for e in entrees:
                rel = os.path.relpath(e.path, racine)
                if e.is_dir(follow_symlinks=False):
                    vus[rel] = None
                    pile.append(e.path)
                else:
                    s = os.stat(e.path, follow_symlinks=False)
                    vus[rel] = (s.st_size, s.st_mtime_ns)
    return vus


def _empreinte(racine: Path, etat: dict) -> int:
    """Chemins et contenus ; un objet Git est déjà nommé par son contenu."""
    h = 0
    for rel in sorted(etat):
        h = zlib.crc32(rel.encode("utf-8", "surrogateescape"), h)
        if etat[rel] is not None and f"{os.sep}objects{os.sep}" not in rel:
            h = zlib.crc32((racine / rel).read_bytes(), h)
    return h


class Gabarits:
    def __init__(self, base: Path):
        self.base, self.numero, self.faits = base, 0, {}

    @property
    def racine(self) -> Path:
        return self.base / f"r{self.numero}"

    def vide(self) -> Path:
        """Racine vide pour le test suivant ; un nouveau chemin si l'ancien est verrouillé (les états, liés au
        chemin, sont alors refaits)."""
        try:
            _efface(self.racine)
        except OSError:
            self.numero += 1
            self.faits = {}
        self.racine.mkdir(parents=True)
        return self.racine

    def etape(self, nom: str, construire):
        """Joue `construire()`, ou recopie ce qu'il avait écrit sous la racine. Rend sa valeur, copiée.

        Elle est rejouée pour de vrai dès que le contenu de départ diffère. Variables d'environnement et
        monkeypatch n'entrent pas dans la clé : un test qui les change avant l'étape appelle le code directement."""
        avant = _etat(self.racine)
        cle = (nom, _empreinte(self.racine, avant))
        fait = self.faits.get(cle)
        if fait is None:
            valeur = construire()
            self.faits[cle] = self._retient(avant, copy.deepcopy(valeur))
            return valeur
        for rel in fait["disparus"]:
            p = self.racine / rel
            if p.is_dir() and not p.is_symlink():
                _efface(p)
            else:
                p.unlink(missing_ok=True)
        for rel in fait["dossiers"]:
            (self.racine / rel).mkdir(parents=True, exist_ok=True)
        for rel in fait["fichiers"]:
            self._copie(fait["copie"] / rel, self.racine / rel)
        return copy.deepcopy(fait["valeur"])

    def _retient(self, avant: dict, valeur) -> dict:
        apres = _etat(self.racine)
        nouveaux = [rel for rel, v in apres.items() if rel not in avant or avant[rel] != v]
        dossiers = [rel for rel in nouveaux if apres[rel] is None]
        fichiers = [rel for rel in nouveaux if apres[rel] is not None]
        copie = self.base / f"gabarit-{self.numero}-{len(self.faits)}"
        for rel in fichiers:
            (copie / rel).parent.mkdir(parents=True, exist_ok=True)
            self._copie(self.racine / rel, copie / rel)
        return {"valeur": valeur, "copie": copie, "dossiers": dossiers,
                "fichiers": fichiers, "disparus": [rel for rel in avant if rel not in apres]}

    @staticmethod
    def _copie(source: Path, cible: Path) -> None:
        if cible.exists():
            os.chmod(cible, 0o666)
            cible.unlink()
        shutil.copy2(source, cible, follow_symlinks=False)  # date gardée : l'index Git reste valable


@pytest.fixture(scope="session")
def _gabarits(tmp_path_factory):
    return Gabarits(tmp_path_factory.mktemp("banc"))


@pytest.fixture
def tmp_path(request, tmp_path):
    """Chemin constant et vide pour les tests du banc ; le `tmp_path` ordinaire pour tous les autres."""
    if "banc" in request.fixturenames:
        return request.getfixturevalue("_gabarits").vide()
    return tmp_path


@pytest.fixture
def gabarit(request, _gabarits, tmp_path):
    assert "banc" in request.fixturenames, "`gabarit` suppose la racine vidée pour `banc`"
    return _gabarits.etape
