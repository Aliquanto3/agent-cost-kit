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
