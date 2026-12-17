"""Dossier d'état du run (point 44) : racine ou worktree ``chore/etat-run*``, choisi par le script (source unique)."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import avancement_run as ar

pytestmark = pytest.mark.skipif(subprocess.run(["git", "--version"], capture_output=True).returncode != 0,
                                reason="git absent")

STATUT = "last_updated: 10-19-2026 10:00\ndevelopment_status:\n  1-1-x: {}\n  1-2-x: backlog\n"
PLAN = ("# Run test : sujet (epic 1)\n\n## Sprint 1\n\n| Vague | Stories en parallèle | Après |\n|---|---|---|\n"
        "| V0 | 1.1 · 1.2 | — |\n\n## Journal\n\n{journal}\n")
NOW = "2026-10-19 22:00"
T10, T11 = 1_792_400_400, 1_792_404_000  # 2026-10-19 10:00 et 11:00 UTC environ ; seul l'écart compte


def git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                   check=True, capture_output=True)


def ecrire(dossier: Path, statut_1_1: str, journal: str = "", t: int | None = None, sprint_status: bool = True):
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / "run-autonome.md").write_text(PLAN.format(journal=journal), encoding="utf-8")
    if sprint_status:
        (dossier / "sprint-status.yaml").write_text(STATUT.format(statut_1_1), encoding="utf-8")
    if t is not None:
        os.utime(dossier / "run-autonome.md", (t, t))


@pytest.fixture()
def depot(tmp_path):
    p = tmp_path / "projet"
    p.mkdir()
    git(p, "init", "-q", "-b", "master")
    (p / "f.txt").write_text("x", encoding="utf-8")
    git(p, "add", "f.txt")
    git(p, "commit", "-q", "-m", "init")
    ecrire(p / ar.DOSSIER, "backlog", t=T10)
    return p


def worktree(depot: Path, branche: str, nom: str) -> Path:
    w = depot.parent / nom
    git(depot, "worktree", "add", "-q", "-b", branche, str(w))
    return w


def lire(depot, *args):
    return ar.main([str(depot), "--json", "--maintenant", NOW, *args])


def test_worktree_plus_recent_gagne(depot, capsys):
    w = worktree(depot, "chore/etat-run-x", "etat-x")
    ecrire(w / ar.DOSSIER, "done", t=T11)
    assert ar.dossier_etat(depot) == w / ar.DOSSIER
    assert lire(depot) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["dossier_etat"] == (w / ar.DOSSIER).resolve().as_posix()
    assert data["synthese"]["dossier_etat"] == data["dossier_etat"]
    assert data["synthese"]["etat_ailleurs"] == "etat-x"
    assert data["stories"]["1.1"]["etat"] == "fait"  # statut `done` du worktree, `backlog` à la racine
    assert data["etat_modifie"] == data["synthese"]["etat_modifie"]
    assert len(data["etat_modifie"]) == 16 and data["etat_modifie"][10] == " "


def test_markdown_dit_ou_l_etat_est_lu(depot, capsys):
    w = worktree(depot, "chore/etat-run-x", "etat-x")
    ecrire(w / ar.DOSSIER, "done", t=T11)
    assert ar.main([str(depot), "--maintenant", NOW]) == 0
    md = capsys.readouterr().out
    assert "État lu dans `" in md and "etat-x/_bmad-output/implementation-artifacts` (modifié " in md
    assert md.index("État lu dans") < md.index("**")  # sous le titre, avant la barre d'avancement


def test_racine_plus_recente_ou_egale(depot):
    w = worktree(depot, "chore/etat-run-x", "etat-x")
    ecrire(w / ar.DOSSIER, "done", t=T10)  # égalité : la racine
    assert ar.dossier_etat(depot) == depot / ar.DOSSIER
    os.utime(depot / ar.DOSSIER / "run-autonome.md", (T11, T11))
    os.utime(w / ar.DOSSIER / "run-autonome.md", (T10, T10))
    assert ar.dossier_etat(depot) == depot / ar.DOSSIER


def test_etat_impose_la_racine_meme_plus_ancienne(depot, capsys):
    w = worktree(depot, "chore/etat-run-x", "etat-x")
    ecrire(w / ar.DOSSIER, "done", t=T11)
    assert lire(depot, "--etat", str(depot)) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["dossier_etat"] == (depot / ar.DOSSIER).resolve().as_posix()
    assert data["synthese"]["etat_ailleurs"] is None
    assert data["stories"]["1.1"]["etat"] == "à faire"


def test_etat_accepte_le_dossier_lui_meme_et_un_worktree(depot):
    w = worktree(depot, "chore/etat-run-x", "etat-x")
    ecrire(w / ar.DOSSIER, "done", t=T10)
    assert ar.dossier_etat(depot, w) == (w / ar.DOSSIER).resolve()
    assert ar.dossier_etat(depot, w / ar.DOSSIER) == (w / ar.DOSSIER).resolve()
    assert ar.dossier_etat(depot, depot) == (depot / ar.DOSSIER).resolve()


def test_sans_worktree_d_etat_sortie_inchangee(depot, capsys):
    assert lire(depot) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["dossier_etat"] == (depot / ar.DOSSIER).resolve().as_posix()
    assert data["synthese"]["etat_ailleurs"] is None
    assert ar.main([str(depot), "--maintenant", NOW]) == 0
    assert "État lu dans" not in capsys.readouterr().out


def test_branche_autre_ou_sans_sprint_status_ignoree(depot):
    autre = worktree(depot, "feat/x", "feat-x")
    ecrire(autre / ar.DOSSIER, "done", t=T11)
    incomplet = worktree(depot, "chore/etat-run-y", "etat-y")
    ecrire(incomplet / ar.DOSSIER, "done", t=T11, sprint_status=False)
    assert ar.dossier_etat(depot) == depot / ar.DOSSIER


def test_racine_sans_fichiers_worktree_seul(depot):
    for f in (depot / ar.DOSSIER).iterdir():
        f.unlink()
    w = worktree(depot, "chore/etat-run-x", "etat-x")
    ecrire(w / ar.DOSSIER, "done", t=T10)
    assert ar.dossier_etat(depot) == w / ar.DOSSIER


def test_sans_git_la_racine(tmp_path):
    ecrire(tmp_path / ar.DOSSIER, "done", t=T10)
    assert ar.dossier_etat(tmp_path) == tmp_path / ar.DOSSIER


def test_introuvable_code_2(tmp_path, capsys):
    assert ar.main([str(tmp_path), "--etat", str(tmp_path)]) == 2
    assert "Introuvable" in capsys.readouterr().err


def test_heures_du_journal_prises_dans_le_worktree(depot, monkeypatch):
    """Le journal commité dans le worktree d'état : les lignes datées par git le sont depuis ce worktree."""
    w = worktree(depot, "chore/etat-run-x", "etat-x")
    ecrire(w / ar.DOSSIER, "done", journal="- 2026-10-19 09:00 · 1.1 · dev · lancé · —", t=T11)
    git(w, "add", "-A")
    git(w, "commit", "-q", "-m", "etat")
    vus = []
    reel = ar.heures_commit_lignes  # espion : l'appel réel est exécuté
    monkeypatch.setattr(ar, "heures_commit_lignes", lambda cwd, f: (vus.append((Path(cwd), Path(f))), reel(cwd, f))[1])
    assert lire(depot) == 0
    assert vus and vus[0][0].resolve() == (w / ar.DOSSIER).resolve()
    assert vus[0][1] == w / ar.DOSSIER / "run-autonome.md"


def test_git_lent_repli_sur_la_racine(tmp_path, monkeypatch):
    """Un ``git worktree list`` qui ne répond pas ne fait pas échouer le script : repli sur la racine, bien avant
    le délai de 30 s du panneau."""
    ecrire(tmp_path / ar.DOSSIER, "done", t=T10)
    delais = []

    def lent(argv, **kw):
        delais.append(kw.get("timeout"))
        raise subprocess.TimeoutExpired(argv, kw.get("timeout"))

    monkeypatch.setattr(ar.subprocess, "run", lent)
    assert ar.dossier_etat(tmp_path) == tmp_path / ar.DOSSIER
    assert delais and delais[0] is not None and delais[0] < 30


def test_racine_sans_fichiers_worktree_complet_sortie_0(depot, capsys):
    for f in (depot / ar.DOSSIER).iterdir():
        f.unlink()  # premier run : la racine n'a aucun fichier d'état
    w = worktree(depot, "chore/etat-run-x", "etat-x")
    ecrire(w / ar.DOSSIER, "done", t=T11)
    assert ar.dossier_etat(depot) == w / ar.DOSSIER
    assert lire(depot) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["dossier_etat"] == (w / ar.DOSSIER).resolve().as_posix()
    assert data["synthese"]["etat_ailleurs"] == "etat-x"
    assert data["stories"]["1.1"]["etat"] == "fait"


def test_racine_sans_fichiers_et_sans_worktree_d_etat_code_2(depot, capsys):
    for f in (depot / ar.DOSSIER).iterdir():
        f.unlink()
    w = worktree(depot, "feat/x", "feat-x")
    ecrire(w / ar.DOSSIER, "done", t=T11)  # branche autre : ignorée
    assert lire(depot) == 2
    assert "doit contenir run-autonome.md et sprint-status.yaml" in capsys.readouterr().err
