"""0.29.0 story 3 : installation du plugin Antigravity (aperçu, --appliquer, sauvegarde, idempotence).

Destination toujours dans tmp_path, jamais le vrai ~/.gemini.
"""

from __future__ import annotations

import errno
import os
import subprocess
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "scripts"))
import generer_cibles as gc


def source(tmp_path: Path) -> Path:
    src = tmp_path / "src"
    (src / "skills").mkdir(parents=True)
    (src / "a.txt").write_text("A", encoding="utf-8")
    (src / "skills" / "b.txt").write_text("B", encoding="utf-8")
    return src


def test_apercu_n_ecrit_rien(tmp_path, capsys):
    dest = tmp_path / ".gemini" / "config" / "plugins" / "agent-cost-kit"
    plan, sauvegarde = gc.installer_local(dest, source(tmp_path))
    assert plan == {"créé": ["a.txt", "skills/b.txt"], "remplacé": [], "supprimé": []}
    assert sauvegarde is None
    assert not (tmp_path / ".gemini").exists()


def test_apercu_cli_et_existant_intact(tmp_path, capsys):
    dest = tmp_path / "p" / "c" / "agent-cost-kit"
    dest.mkdir(parents=True)
    (dest / "vieux.txt").write_text("V", encoding="utf-8")
    src = source(tmp_path)
    gc.CIBLE_AG, avant = src, gc.CIBLE_AG
    try:
        assert gc.main(["--installer-local", str(dest)]) == 0
    finally:
        gc.CIBLE_AG = avant
    sortie = capsys.readouterr().out
    assert "créé : a.txt" in sortie and "supprimé : vieux.txt" in sortie
    assert "Aperçu seulement" in sortie
    assert [p.name for p in dest.iterdir()] == ["vieux.txt"]
    assert not (tmp_path / "p" / "avant-cost-kit").exists()


def test_appliquer_cree_les_fichiers(tmp_path):
    dest = tmp_path / ".gemini" / "config" / "plugins" / "agent-cost-kit"
    plan, sauvegarde = gc.installer_local(dest, source(tmp_path), appliquer=True)
    assert (dest / "a.txt").read_text(encoding="utf-8") == "A"
    assert (dest / "skills" / "b.txt").read_text(encoding="utf-8") == "B"
    assert sauvegarde is None  # rien à sauvegarder à la première installation
    assert plan["créé"] == ["a.txt", "skills/b.txt"]


def test_appliquer_sauvegarde_avant_remplacement(tmp_path):
    dest = tmp_path / ".gemini" / "config" / "plugins" / "agent-cost-kit"
    dest.mkdir(parents=True)
    (dest / "a.txt").write_text("ancien", encoding="utf-8")
    (dest / "perso.txt").write_text("P", encoding="utf-8")
    plan, sauvegarde = gc.installer_local(dest, source(tmp_path), appliquer=True, jour="20261214")
    assert plan == {"créé": ["skills/b.txt"], "remplacé": ["a.txt"], "supprimé": ["perso.txt"]}
    assert sauvegarde == tmp_path / ".gemini" / "config" / "avant-cost-kit" / "agent-cost-kit-20261214"
    assert (sauvegarde / "a.txt").read_text(encoding="utf-8") == "ancien"
    assert (sauvegarde / "perso.txt").read_text(encoding="utf-8") == "P"
    assert (dest / "a.txt").read_text(encoding="utf-8") == "A"
    assert not (dest / "perso.txt").exists()
    assert not (dest.parent / "agent-cost-kit-20261214").exists()  # jamais dans le dossier des plugins


def test_sauvegarde_du_jour_jamais_ecrasee(tmp_path):
    dest = tmp_path / "g" / "c" / "plugins" / "agent-cost-kit"
    src = source(tmp_path)
    dest.mkdir(parents=True)
    (dest / "x.txt").write_text("1", encoding="utf-8")
    _, s1 = gc.installer_local(dest, src, appliquer=True, jour="20261214")
    (dest / "x.txt").write_text("2", encoding="utf-8")
    _, s2 = gc.installer_local(dest, src, appliquer=True, jour="20261214")
    assert s1 != s2 and s2.name == "agent-cost-kit-20261214-2"
    assert (s1 / "x.txt").read_text(encoding="utf-8") == "1"
    assert (s2 / "x.txt").read_text(encoding="utf-8") == "2"


def test_deuxieme_installation_idempotente(tmp_path, capsys):
    dest = tmp_path / ".gemini" / "config" / "plugins" / "agent-cost-kit"
    src = source(tmp_path)
    gc.installer_local(dest, src, appliquer=True)
    plan, sauvegarde = gc.installer_local(dest, src, appliquer=True)
    assert plan == {"créé": [], "remplacé": [], "supprimé": []}
    assert sauvegarde is None
    assert not (tmp_path / ".gemini" / "config" / "avant-cost-kit").exists()


def test_vraie_cible_installable(tmp_path):
    dest = tmp_path / "plugin"
    plan, _ = gc.installer_local(dest, appliquer=True)
    assert plan["créé"] and (dest / "plugin.json").is_file()
    assert gc.installer_local(dest)[0] == {"créé": [], "remplacé": [], "supprimé": []}


# Revue passe 1 (second avis) : garde de --appliquer, échecs de copie, sortie CLI, cible périmée.


def test_appliquer_sans_installer_local_refuse(capsys):
    import pytest

    with pytest.raises(SystemExit) as exc:
        gc.main(["--appliquer"])
    assert exc.value.code == 2
    assert "--installer-local" in capsys.readouterr().err


def test_echec_de_copie_laisse_l_installation_intacte(tmp_path):
    import pytest

    dest = tmp_path / "g" / "c" / "plugins" / "agent-cost-kit"
    dest.mkdir(parents=True)
    (dest / "a.txt").write_text("ancien", encoding="utf-8")
    with pytest.raises(OSError):
        gc.installer_local(dest, tmp_path / "source-absente", appliquer=True, jour="20261214")
    assert (dest / "a.txt").read_text(encoding="utf-8") == "ancien"
    assert list((tmp_path / "g" / "c" / "avant-cost-kit").iterdir()) == []  # ni sauvegarde ni copie partielles


def test_echec_apres_sauvegarde_donne_le_chemin(tmp_path, monkeypatch):
    import pytest

    dest = tmp_path / "g" / "c" / "plugins" / "agent-cost-kit"
    dest.mkdir(parents=True)
    (dest / "a.txt").write_text("ancien", encoding="utf-8")

    def verrouille(chemin, *a, **k):  # fichier verrouillé sous Windows (Antigravity ouvert)
        raise PermissionError("verrouillé")

    src = source(tmp_path)
    monkeypatch.setattr(gc.shutil, "rmtree", verrouille)
    with pytest.raises(gc.InstallationEchouee) as exc:
        gc.installer_local(dest, src, appliquer=True, jour="20261214")
    monkeypatch.undo()
    sauvegarde = tmp_path / "g" / "c" / "avant-cost-kit" / "agent-cost-kit-20261214"
    assert str(sauvegarde) in str(exc.value)
    assert (sauvegarde / "a.txt").read_text(encoding="utf-8") == "ancien"


def test_fichiers_caches_sauvegardes(tmp_path):
    dest = tmp_path / "g" / "c" / "plugins" / "agent-cost-kit"
    (dest / ".local").mkdir(parents=True)
    (dest / ".local" / "reglage.json").write_text("{}", encoding="utf-8")
    (dest / ".cache").write_text("c", encoding="utf-8")
    _, sauvegarde = gc.installer_local(dest, source(tmp_path), appliquer=True, jour="20261214")
    assert (sauvegarde / ".local" / "reglage.json").read_text(encoding="utf-8") == "{}"
    assert (sauvegarde / ".cache").read_text(encoding="utf-8") == "c"
    assert not (dest / ".cache").exists()


def test_cli_appliquer_affiche_la_sauvegarde(tmp_path, capsys):
    dest = tmp_path / "g" / "c" / "plugins" / "agent-cost-kit"
    dest.mkdir(parents=True)
    (dest / "vieux.txt").write_text("V", encoding="utf-8")
    assert gc.main(["--installer-local", str(dest), "--appliquer"]) == 0
    sortie = capsys.readouterr().out
    assert "Sauvegarde : " in sortie and "avant-cost-kit" in sortie
    assert "Plugin Antigravity installé" in sortie
    assert (dest / "plugin.json").is_file() and not (dest / "vieux.txt").exists()
    assert gc.main(["--installer-local", str(dest), "--appliquer"]) == 0
    assert "déjà conforme" in capsys.readouterr().out


def test_cli_appliquer_refuse_une_cible_perimee(tmp_path, capsys):
    dest = tmp_path / "g" / "c" / "plugins" / "agent-cost-kit"
    gc.CIBLE_AG, avant = source(tmp_path), gc.CIBLE_AG  # ne correspond pas à la source canonique
    try:
        assert gc.main(["--installer-local", str(dest), "--appliquer"]) == 1
    finally:
        gc.CIBLE_AG = avant
    assert "pas à jour" in capsys.readouterr().err
    assert not dest.exists()


def test_interruption_clavier_apres_sauvegarde_donne_chemins_et_relance(tmp_path, capsys, monkeypatch):
    import pytest

    dest = tmp_path / "g" / "c" / "plugins" / "agent-cost-kit"
    dest.mkdir(parents=True)
    (dest / "a.txt").write_text("ancien", encoding="utf-8")
    remplacer_reel = Path.replace

    def interrompu(self, cible):
        if self.name == ".agent-cost-kit-en-cours":
            raise KeyboardInterrupt()
        return remplacer_reel(self, cible)

    monkeypatch.setattr(Path, "replace", interrompu)
    with pytest.raises(KeyboardInterrupt):
        gc.installer_local(dest, source(tmp_path), appliquer=True, jour="20261214")
    monkeypatch.undo()
    err = capsys.readouterr().err
    sauvegarde = tmp_path / "g" / "c" / "avant-cost-kit" / "agent-cost-kit-20261214"
    attente = tmp_path / "g" / "c" / "avant-cost-kit" / ".agent-cost-kit-en-cours"
    assert str(sauvegarde) in err
    assert str(attente) in err
    assert not dest.exists()
    assert (sauvegarde / "a.txt").read_text(encoding="utf-8") == "ancien"
    assert (attente / "a.txt").read_text(encoding="utf-8") == "A"
    assert (attente / "skills" / "b.txt").read_text(encoding="utf-8") == "B"


def test_repli_shutil_move_si_replace_echoue(tmp_path, capsys, monkeypatch):
    import errno

    dest = tmp_path / "g" / "c" / "plugins" / "agent-cost-kit"
    dest.mkdir(parents=True)
    (dest / "vieux.txt").write_text("V", encoding="utf-8")
    remplacer_reel = Path.replace
    move_reel = gc.shutil.move
    appels_move: list[tuple[Path, Path]] = []

    def autre_volume(self, cible):
        if self.name == ".agent-cost-kit-en-cours":
            raise OSError(errno.EXDEV, "autre volume")
        return remplacer_reel(self, cible)

    def espion_move(src_path, dst_path, *a, **k):
        appels_move.append((Path(src_path), Path(dst_path)))
        return move_reel(src_path, dst_path, *a, **k)

    monkeypatch.setattr(Path, "replace", autre_volume)
    monkeypatch.setattr(gc.shutil, "move", espion_move)
    assert gc.main(["--installer-local", str(dest), "--appliquer"]) == 0
    monkeypatch.undo()
    sortie = capsys.readouterr().out
    attente = tmp_path / "g" / "c" / "avant-cost-kit" / ".agent-cost-kit-en-cours"
    assert "Sauvegarde : " in sortie and "Plugin Antigravity installé" in sortie
    assert appels_move == [(attente, dest)]
    assert not attente.exists()
    assert (dest / "plugin.json").is_file() and not (dest / "vieux.txt").exists()
    assert gc.plan_installation(dest) == {"créé": [], "remplacé": [], "supprimé": []}
    assert gc.main(["--installer-local", str(dest), "--appliquer"]) == 0
    assert "déjà conforme" in capsys.readouterr().out


def test_echec_repli_shutil_move_donne_la_sauvegarde(tmp_path, capsys, monkeypatch):
    import errno

    import pytest

    dest = tmp_path / "g" / "c" / "plugins" / "agent-cost-kit"
    dest.mkdir(parents=True)
    (dest / "a.txt").write_text("ancien", encoding="utf-8")
    remplacer_reel = Path.replace

    def autre_volume(self, cible):
        if self.name == ".agent-cost-kit-en-cours":
            raise OSError(errno.EXDEV, "autre volume")
        return remplacer_reel(self, cible)

    def move_refuse(src_path, dst_path, *a, **k):
        raise OSError("repli impossible")

    monkeypatch.setattr(Path, "replace", autre_volume)
    monkeypatch.setattr(gc.shutil, "move", move_refuse)
    with pytest.raises(gc.InstallationEchouee) as exc:
        gc.installer_local(dest, source(tmp_path), appliquer=True, jour="20261214")
    monkeypatch.undo()
    sauvegarde = tmp_path / "g" / "c" / "avant-cost-kit" / "agent-cost-kit-20261214"
    attente = tmp_path / "g" / "c" / "avant-cost-kit" / ".agent-cost-kit-en-cours"
    assert str(sauvegarde) in str(exc.value)
    assert str(attente) in str(exc.value)
    assert "repli impossible" in str(exc.value)
    assert (sauvegarde / "a.txt").read_text(encoding="utf-8") == "ancien"
    assert (attente / "a.txt").read_text(encoding="utf-8") == "A"

    dest2 = tmp_path / "g2" / "c" / "plugins" / "agent-cost-kit"
    dest2.mkdir(parents=True)
    (dest2 / "vieux.txt").write_text("V", encoding="utf-8")

    def move_erreur_shutil(src_path, dst_path, *a, **k):
        raise gc.shutil.Error("copie échouée")

    monkeypatch.setattr(Path, "replace", autre_volume)
    monkeypatch.setattr(gc.shutil, "move", move_erreur_shutil)
    assert gc.main(["--installer-local", str(dest2), "--appliquer"]) == 1
    monkeypatch.undo()
    err = capsys.readouterr().err
    assert "Échec : " in err and "avant-cost-kit" in err and "copie échouée" in err


# 0.30.0 story 1 : dest lien ou jonction (même cassé), repli après échec de replace, interruptions.
# Jonction par mklink /J sous Windows (pas de skip), lien symbolique ailleurs.

PLAN_VIDE = {"créé": [], "remplacé": [], "supprimé": []}


def faire_lien(lien: Path, cible: Path, genre: str = "jonction") -> None:
    lien.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt" and genre == "jonction":
        r = subprocess.run(["cmd", "/c", "mklink", "/J", str(lien), str(cible)], capture_output=True)
        assert r.returncode == 0, r
        return
    try:
        os.symlink(cible, lien, target_is_directory=True)
    except OSError as exc:  # Windows sans le mode développeur : lien symbolique refusé
        if os.name == "nt":
            pytest.skip(f"lien symbolique impossible : {exc}")
        raise


def dossier(racine: Path, **fichiers: str) -> Path:
    racine.mkdir(parents=True, exist_ok=True)
    for nom, contenu in fichiers.items():
        (racine / f"{nom}.txt").write_text(contenu, encoding="utf-8")
    return racine


def chemins_dest(tmp_path: Path) -> tuple[Path, Path, Path]:
    dest = tmp_path / "g" / "c" / "plugins" / "agent-cost-kit"
    base = tmp_path / "g" / "c" / "avant-cost-kit"
    return dest, base / "agent-cost-kit-20261214", base / ".agent-cost-kit-en-cours"


@pytest.mark.parametrize("genre", ["jonction", "symlink"])
def test_dest_lien_remplace_par_vrai_dossier_cible_intacte(tmp_path, genre):
    cible = dossier(tmp_path / "D", temoin="T", a="ancien")
    faire_lien(cible / "sous", dossier(tmp_path / "E", temoin="TE"), genre)
    dest, sauvegarde_attendue, attente = chemins_dest(tmp_path)
    faire_lien(dest, cible, genre)
    assert gc.est_lien(dest)
    src = source(tmp_path)
    plan, sauvegarde = gc.installer_local(dest, src, appliquer=True, jour="20261214")
    assert plan == {"créé": ["skills/b.txt"], "remplacé": ["a.txt"], "supprimé": ["sous/temoin.txt", "temoin.txt"]}
    assert sauvegarde == sauvegarde_attendue
    assert not gc.est_lien(dest) and dest.is_dir()
    assert gc.plan_installation(dest, src) == PLAN_VIDE
    assert (cible / "temoin.txt").read_text(encoding="utf-8") == "T"
    assert (cible / "a.txt").read_text(encoding="utf-8") == "ancien"
    assert (tmp_path / "E" / "temoin.txt").read_text(encoding="utf-8") == "TE"
    assert not gc.est_lien(sauvegarde) and not gc.est_lien(sauvegarde / "sous")  # vrais dossiers
    assert (sauvegarde / "temoin.txt").read_text(encoding="utf-8") == "T"
    assert (sauvegarde / "sous" / "temoin.txt").read_text(encoding="utf-8") == "TE"
    assert not attente.exists()


def test_sous_dossier_jonction_de_dest_garde_sa_cible(tmp_path):
    dest, sauvegarde_attendue, _ = chemins_dest(tmp_path)
    dossier(dest, vieux="V")
    externe = dossier(tmp_path / "E", temoin="TE")
    faire_lien(dest / "lie", externe)
    _, sauvegarde = gc.installer_local(dest, source(tmp_path), appliquer=True, jour="20261214")
    assert sauvegarde == sauvegarde_attendue
    assert (externe / "temoin.txt").read_text(encoding="utf-8") == "TE"
    assert not (dest / "lie").exists() and not os.path.lexists(dest / "lie")
    assert not gc.est_lien(sauvegarde / "lie")
    assert (sauvegarde / "lie" / "temoin.txt").read_text(encoding="utf-8") == "TE"


def test_dest_lien_conforme_jamais_touche(tmp_path):
    src = source(tmp_path)
    copie = tmp_path / "copie"
    gc.shutil.copytree(src, copie)
    dest, _, _ = chemins_dest(tmp_path)
    faire_lien(dest, copie)
    assert gc.installer_local(dest, src, appliquer=True) == (PLAN_VIDE, None)
    assert gc.est_lien(dest)
    assert not (tmp_path / "g" / "c" / "avant-cost-kit").exists()


def test_dest_lien_casse_retire_sans_sauvegarde(tmp_path):
    cible = dossier(tmp_path / "D", a="ancien")
    dest, _, _ = chemins_dest(tmp_path)
    faire_lien(dest, cible)
    gc.shutil.rmtree(cible)
    assert gc.est_lien(dest) and not dest.exists()
    src = source(tmp_path)
    plan, sauvegarde = gc.installer_local(dest, src)  # aperçu : rien n'est écrit
    assert plan == {"créé": ["a.txt", "skills/b.txt"], "remplacé": [], "supprimé": []} and sauvegarde is None
    assert gc.est_lien(dest)
    plan, sauvegarde = gc.installer_local(dest, src, appliquer=True, jour="20261214")
    assert sauvegarde is None
    assert not gc.est_lien(dest) and dest.is_dir()
    assert gc.plan_installation(dest, src) == PLAN_VIDE
    assert not cible.exists()
    assert not (tmp_path / "g" / "c" / "avant-cost-kit").exists()


def test_dest_lien_vers_la_source_conforme_jamais_touche(tmp_path):
    src = source(tmp_path)
    dest, _, _ = chemins_dest(tmp_path)
    faire_lien(dest, src)
    assert gc.installer_local(dest, src, appliquer=True) == (PLAN_VIDE, None)
    assert gc.est_lien(dest) and (src / "a.txt").read_text(encoding="utf-8") == "A"
    assert not (tmp_path / "g" / "c" / "avant-cost-kit").exists()


@pytest.mark.parametrize("vers", ["parent", "dedans"])
def test_dest_lien_qui_recouvre_la_source_refuse(tmp_path, vers):
    depot = tmp_path / "depot"
    src = source(depot)
    (depot / "autre.txt").write_text("X", encoding="utf-8")
    (src / "skills" / "extra.txt").write_text("Y", encoding="utf-8")
    cible = {"parent": depot, "dedans": src / "skills"}[vers]
    dest, _, _ = chemins_dest(tmp_path)
    faire_lien(dest, cible)
    for appliquer in (False, True):
        with pytest.raises(gc.InstallationEchouee) as exc:
            gc.installer_local(dest, src, appliquer=appliquer, jour="20261214")
        assert "refus, rien n'est écrit" in str(exc.value) and str(dest) in str(exc.value)
    assert gc.est_lien(dest)
    assert not (tmp_path / "g" / "c" / "avant-cost-kit").exists()
    assert sorted(p.relative_to(depot).as_posix() for p in depot.rglob("*") if p.is_file()) == [
        "autre.txt", "src/a.txt", "src/skills/b.txt", "src/skills/extra.txt"
    ]


@pytest.mark.parametrize("vers", ["parent", "grand-parent"])
def test_dest_lien_vers_un_ancetre_refuse(tmp_path, vers):
    # Sans refus, la sauvegarde copierait dest dans lui-même jusqu'à la limite de longueur des chemins.
    src = source(tmp_path / "depot")
    dest, _, _ = chemins_dest(tmp_path)
    (dest.parent / "voisin.txt").parent.mkdir(parents=True)
    (dest.parent / "voisin.txt").write_text("V", encoding="utf-8")
    faire_lien(dest, {"parent": dest.parent, "grand-parent": dest.parent.parent}[vers])
    for appliquer in (False, True):
        with pytest.raises(gc.InstallationEchouee, match="refus, rien n'est écrit"):
            gc.installer_local(dest, src, appliquer=appliquer, jour="20261214")
    assert gc.est_lien(dest) and (dest.parent / "voisin.txt").read_text(encoding="utf-8") == "V"
    assert not (tmp_path / "g" / "c" / "avant-cost-kit").exists()


def test_dest_lien_vers_un_voisin_accepte(tmp_path):
    src = source(tmp_path / "depot")
    dest, sauvegarde_attendue, _ = chemins_dest(tmp_path)
    voisin = dossier(dest.parent / "clone", temoin="T")
    faire_lien(dest, voisin)
    _, sauvegarde = gc.installer_local(dest, src, appliquer=True, jour="20261214")
    assert sauvegarde == sauvegarde_attendue and not gc.est_lien(dest)
    assert (voisin / "temoin.txt").read_text(encoding="utf-8") == "T"


def test_plan_suit_les_sous_liens_sans_boucler(tmp_path):
    dest, _, _ = chemins_dest(tmp_path)
    dossier(dest, vieux="V")
    faire_lien(dest / "lie", dossier(tmp_path / "E", temoin="TE"))
    faire_lien(dest / "boucle", dest)
    plan = gc.plan_installation(dest, source(tmp_path / "depot"))
    assert plan["supprimé"] == ["lie/temoin.txt", "vieux.txt"]


@pytest.mark.parametrize("vers", ["dest", "grand-parent"])
def test_sous_lien_en_boucle_refuse(tmp_path, vers):
    # Sans refus, copytree recopierait la boucle sans fin pendant la sauvegarde (RecursionError ou chemin trop long).
    src = source(tmp_path / "depot")
    dest, _, _ = chemins_dest(tmp_path)
    dossier(dest, vieux="V")
    faire_lien(dest / "boucle", {"dest": dest, "grand-parent": dest.parent.parent}[vers])
    for appliquer in (False, True):
        with pytest.raises(gc.InstallationEchouee, match=r"boucle.*refus, rien n'est écrit"):
            gc.installer_local(dest, src, appliquer=appliquer, jour="20261214")
    assert (dest / "vieux.txt").read_text(encoding="utf-8") == "V" and gc.est_lien(dest / "boucle")
    assert not (tmp_path / "g" / "c" / "avant-cost-kit").exists()


def test_cli_dest_lien_annonce_le_retrait(tmp_path, capsys):
    cible = dossier(tmp_path / "D", vieux="V")
    dest, _, _ = chemins_dest(tmp_path)
    faire_lien(dest, cible)
    cible_lue = gc.cible_lien(dest)
    assert os.path.samefile(cible_lue, cible)
    assert gc.main(["--installer-local", str(dest)]) == 0
    sortie = capsys.readouterr().out
    assert f"{dest} est un lien vers {cible_lue} : il sera retiré (cible intacte)" in sortie
    assert gc.est_lien(dest)
    assert gc.main(["--installer-local", str(dest), "--appliquer"]) == 0
    sortie = capsys.readouterr().out
    assert f"{dest} était un lien vers {cible_lue} ; lien retiré, cible intacte" in sortie
    assert not gc.est_lien(dest) and (dest / "plugin.json").is_file()
    assert (cible / "vieux.txt").read_text(encoding="utf-8") == "V"
    assert gc.main(["--installer-local", str(dest), "--appliquer"]) == 0
    sortie = capsys.readouterr().out
    assert "déjà conforme" in sortie and "un lien vers" not in sortie


def _replace_autre_volume(monkeypatch):
    remplacer_reel = Path.replace

    def autre_volume(self, cible):
        if self.name == ".agent-cost-kit-en-cours":
            raise OSError(errno.EXDEV, "autre volume")
        return remplacer_reel(self, cible)

    monkeypatch.setattr(Path, "replace", autre_volume)


def test_repli_conforme_mais_attente_restante_avertit(tmp_path, capsys, monkeypatch):
    dest, sauvegarde_attendue, attente = chemins_dest(tmp_path)
    dossier(dest, vieux="V")
    copier_reel = gc.shutil.copytree

    def move_copie_puis_echoue(src_path, dst_path, *a, **k):
        copier_reel(src_path, dst_path)
        raise OSError("attente verrouillée")

    _replace_autre_volume(monkeypatch)
    monkeypatch.setattr(gc.shutil, "move", move_copie_puis_echoue)
    src = source(tmp_path)
    plan, sauvegarde = gc.installer_local(dest, src, appliquer=True, jour="20261214")
    monkeypatch.undo()
    assert sauvegarde == sauvegarde_attendue
    assert gc.plan_installation(dest, src) == PLAN_VIDE
    err = capsys.readouterr().err
    assert f"Avertissement : {dest} est conforme" in err
    assert str(attente) in err and "attente verrouillée" in err
    assert "incomplet" not in err


def test_dest_encore_present_apres_retrait_pas_de_move(tmp_path, monkeypatch):
    dest, sauvegarde, attente = chemins_dest(tmp_path)
    dossier(dest, vieux="V")
    rmtree_reel = gc.shutil.rmtree
    appels_move = []

    def rmtree_sans_effet_sur_dest(chemin, *a, **k):
        if Path(chemin) != dest:
            rmtree_reel(chemin, *a, **k)

    _replace_autre_volume(monkeypatch)
    monkeypatch.setattr(gc.shutil, "rmtree", rmtree_sans_effet_sur_dest)
    monkeypatch.setattr(gc.shutil, "move", lambda *a, **k: appels_move.append(a))
    with pytest.raises(gc.InstallationEchouee) as exc:
        gc.installer_local(dest, source(tmp_path), appliquer=True, jour="20261214")
    monkeypatch.undo()
    message = str(exc.value)
    assert f"{dest} existe encore après son retrait" in message
    assert str(sauvegarde) in message and str(attente) in message
    assert appels_move == []
    assert not (dest / attente.name).exists()  # attente jamais emboîtée dans dest
    assert (attente / "a.txt").read_text(encoding="utf-8") == "A"


@pytest.mark.parametrize("etape", ["rmtree", "move", "unlink"])
@pytest.mark.parametrize("erreur", [KeyboardInterrupt, OSError])
def test_interruption_ou_echec_apres_retrait_dit_dest_incomplet(tmp_path, capsys, monkeypatch, etape, erreur):
    dest, sauvegarde, attente = chemins_dest(tmp_path)
    if etape == "unlink":
        faire_lien(dest, dossier(tmp_path / "D", vieux="V"))
        unlink_reel = os.unlink

        def unlink_coupe(chemin, *a, **k):
            if Path(chemin) == dest:
                raise erreur()
            return unlink_reel(chemin, *a, **k)

        monkeypatch.setattr(gc.os, "unlink", unlink_coupe)
    else:
        dossier(dest, vieux="V")
        if etape == "rmtree":
            rmtree_reel = gc.shutil.rmtree

            def rmtree_coupe(chemin, *a, **k):
                if Path(chemin) == dest:
                    raise erreur()
                return rmtree_reel(chemin, *a, **k)

            monkeypatch.setattr(gc.shutil, "rmtree", rmtree_coupe)
        else:
            _replace_autre_volume(monkeypatch)

            def move_coupe(*a, **k):
                raise erreur()

            monkeypatch.setattr(gc.shutil, "move", move_coupe)
    attendu = KeyboardInterrupt if erreur is KeyboardInterrupt else gc.InstallationEchouee
    with pytest.raises(attendu) as exc:
        gc.installer_local(dest, source(tmp_path), appliquer=True, jour="20261214")
    monkeypatch.undo()
    message = capsys.readouterr().err if erreur is KeyboardInterrupt else str(exc.value)
    assert f"dest incomplet : {dest}" in message
    assert str(sauvegarde) in message and str(attente) in message
    assert (sauvegarde / "vieux.txt").read_text(encoding="utf-8") == "V"
    assert (attente / "a.txt").read_text(encoding="utf-8") == "A"


def test_libelle_de_boucle_dit_lien_vers_dest_lui_meme(tmp_path):
    src = source(tmp_path / "depot")
    dest, _, _ = chemins_dest(tmp_path)
    dossier(dest, vieux="V")
    faire_lien(dest / "boucle", dest)
    with pytest.raises(gc.InstallationEchouee) as exc:
        gc.installer_local(dest, src)
    msg = str(exc.value)
    assert f"contient une boucle (boucle) : un lien vers un dossier qui le contient ({dest} lui-même" in msg
    assert "refus, rien n'est écrit" in msg and "lien vers la sauvegarde" not in msg


def test_lien_vers_un_ancetre_de_dest_est_une_boucle_pas_un_lien_vers_la_sauvegarde(tmp_path):
    # Le grand-parent de dest contient aussi avant-cost-kit : le message doit dire boucle.
    src = source(tmp_path / "depot")
    dest, _, _ = chemins_dest(tmp_path)
    dossier(dest, vieux="V")
    faire_lien(dest / "x", dest.parent.parent)
    with pytest.raises(gc.InstallationEchouee, match=r"contient une boucle \(x\)"):
        gc.installer_local(dest, src)


def test_frere_deja_parcouru_n_est_pas_une_boucle(tmp_path):
    # Seuls les dossiers du chemin courant comptent : un lien vers un frère est suivi, pas refusé.
    src = source(tmp_path / "depot")
    dest, _, _ = chemins_dest(tmp_path)
    dossier(dest / "a", f="F")
    faire_lien(dest / "b", dest / "a")
    plan, _ = gc.installer_local(dest, src)
    assert "a/f.txt" in plan["supprimé"] and "b/f.txt" in plan["supprimé"]


@pytest.mark.parametrize("existe", [True, False])
@pytest.mark.parametrize("sous", [False, True])
def test_sous_lien_vers_la_sauvegarde_refuse(tmp_path, existe, sous):
    # Sans refus, base serait recopiée dans elle-même pendant la sauvegarde ; un lien pendant
    # devient vivant dès que base.mkdir passe, d'où le refus même quand base n'existe pas.
    src = source(tmp_path / "depot")
    dest, _, _ = chemins_dest(tmp_path)
    base = tmp_path / "g" / "c" / "avant-cost-kit"
    dossier(dest, vieux="V")
    if existe:
        dossier(base / "ancien", a="A")
    cible = base / "ancien" if sous else base
    faire_lien(dest / "versbase", cible)
    avant = sorted(p.name for p in base.iterdir()) if existe else None
    for appliquer in (False, True):
        with pytest.raises(gc.InstallationEchouee, match=r"avant-cost-kit.*refus, rien n'est écrit"):
            gc.installer_local(dest, src, appliquer=appliquer, jour="20261214")
    assert (dest / "vieux.txt").read_text(encoding="utf-8") == "V" and gc.est_lien(dest / "versbase")
    if existe:
        assert sorted(p.name for p in base.iterdir()) == avant
    else:
        assert not base.exists()
