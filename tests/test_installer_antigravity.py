"""0.29.0 story 3 : installation du plugin Antigravity (aperçu, --appliquer, sauvegarde, idempotence).

Destination toujours dans tmp_path, jamais le vrai ~/.gemini.
"""

from __future__ import annotations

import sys
from pathlib import Path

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
