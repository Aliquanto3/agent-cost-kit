"""``mesurer_couts.py --appels`` (story 4.2, spec 0.34.0) : coût par story, tous harnais, depuis les appel.json."""

from __future__ import annotations

import csv
import json
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import mesurer_couts as mc

STORY = "4.2"
LIGNE_QUOTA = "Équivalent API ; la part de quota d'abonnement n'est pas un coût facturé."


def claude_session(racine: Path, projet: Path, ident: str, debut: str, entree: int, sortie: int, lu: int = 0) -> Path:
    """Session Claude Code d'un seul appel, rangée sous le dossier encodé de ``projet``."""
    dossier = mc.dossier_transcriptions(projet, racine)
    dossier.mkdir(parents=True, exist_ok=True)
    entree_json = {
        "timestamp": debut,
        "sessionId": ident,
        "cwd": str(projet),
        "message": {
            "id": f"m-{ident}",
            "role": "assistant",
            "model": "claude-opus-5-5",
            "content": [],
            "usage": {"input_tokens": entree, "output_tokens": sortie, "cache_read_input_tokens": lu},
        },
    }
    chemin = dossier / f"{ident}.jsonl"
    chemin.write_text(json.dumps(entree_json) + "\n", encoding="utf-8")
    return chemin


def vibe_session(racine: Path, ident: str, debut: str, cwd: Path, entree: int = 1_000_000, sortie: int = 100_000) -> None:
    dossier = racine / ident
    (dossier / "journal").mkdir(parents=True)
    (dossier / "meta.json").write_text(
        json.dumps(
            {
                "session_id": ident,
                "start_time": debut,
                "title": "dev",
                "config": {"active_model": "mistral-large-4-0"},
                "environment": {"working_directory": str(cwd)},
            }
        ),
        encoding="utf-8",
    )
    record = {
        "sequence": 1,
        "payload": {
            "action_id": f"a-{ident}",
            "ts": debut,
            "result": {"usage": {"input_tokens": entree, "cached_input_tokens": 0, "cache_write_tokens": 0, "output_tokens": sortie, "reasoning_tokens": 0}},
        },
    }
    (dossier / "journal" / "0000000000000001.jsonl").write_text(json.dumps(record) + "\n", encoding="utf-8")


def antigravity_conv(racine: Path, ident: str, debut: str) -> None:
    logs = racine / ident / ".system_generated" / "logs"
    logs.mkdir(parents=True)
    etape = {"step_index": 1, "type": "PLANNER_RESPONSE", "created_at": debut, "model": "gemini-4-neon-medium",
             "input_tokens": 1_000_000, "cache_read_tokens": 0, "output_tokens": 100_000}
    (logs / "transcript.jsonl").write_text(json.dumps(etape) + "\n", encoding="utf-8")


def manifeste(dossier: Path, nom: str, harnais: str, role: str, sessions: list[str], worktree: Path,
              debut: str = "2026-12-21T09:40:00+01:00", fin: str = "2026-12-21T10:00:00+01:00",
              code: int = 0, incident: str | None = None, story: str = STORY) -> None:
    dossier = dossier / nom
    dossier.mkdir(parents=True)
    (dossier / "appel.json").write_text(
        json.dumps(
            {
                "format": 1, "harnais": harnais, "role": role, "story": story, "worktree": str(worktree),
                "base": "322281e", "rapport": str(dossier / "rapport.md"), "modele": "m", "effort": None,
                "version_cli": None, "commande": ["x"], "debut": debut, "fin": fin, "code_harnais": 0,
                "code": code, "incident": incident, "incidents": [incident] if incident else [],
                "sessions": [{"id": s, "chemin": f"/x/{s}"} for s in sessions],
            }
        ),
        encoding="utf-8",
    )


@pytest.fixture
def monde(tmp_path):
    """Racines factices des trois harnais, un worktree et un dossier d'appels."""
    worktree = tmp_path / "wt" / "0.40-4.2"
    worktree.mkdir(parents=True)
    for nom in ("projects", "unified", "brain", "appels"):
        (tmp_path / nom).mkdir()
    return {
        "claude": tmp_path / "projects",
        "vibe": tmp_path / "unified",
        "antigravity": tmp_path / "brain",
        "worktree": worktree,
        "appels": tmp_path / "appels",
        "out": tmp_path / "out",
    }


def lancer(monde, capsys, *extra) -> int:
    code = mc.main(
        ["--appels", str(monde["appels"]), "--racine", str(monde["claude"]), "--vibe", str(monde["vibe"]),
         "--antigravity", str(monde["antigravity"]), "--out", str(monde["out"]), *extra]
    )
    capsys.readouterr()
    return code


def lignes_csv(monde) -> list[dict]:
    with (monde["out"] / "par-story.csv").open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_trois_manifestes_trois_lignes_et_total_egal_a_la_somme(monde, capsys):
    wt = monde["worktree"]
    claude_session(monde["claude"], wt, "orch-1", "2026-12-21T09:30:00Z", entree=1_000_000, sortie=100_000)  # 4,00 + 2,00
    vibe_session(monde["vibe"], "vibe-1", "2026-12-21T08:45:00+00:00", wt)  # 0,70 + 0,21
    claude_session(monde["claude"], wt, "rev-1", "2026-12-21T08:55:00Z", entree=500_000, sortie=0, lu=1_000_000)  # 2,00 + 0,20
    manifeste(monde["appels"], "a1", "claude", "orchestrateur", ["orch-1"], wt)
    manifeste(monde["appels"], "a2", "vibe", "dev-story", ["vibe-1"], wt)
    manifeste(monde["appels"], "a3", "claude", "reviewer", ["rev-1"], wt)
    assert lancer(monde, capsys) == 0
    lignes = lignes_csv(monde)
    assert [(l["story"], l["harnais"], l["role"], l["appels"], l["cout_usd"], l["sessions"], l["incidents"], l["rattachement"])
            for l in lignes] == [
        ("4.2", "claude", "orchestrateur", "1", "6.0", "1", "0", "manifeste"),
        ("4.2", "claude", "reviewer", "1", "2.2", "1", "0", "manifeste"),
        ("4.2", "vibe", "dev-story", "1", "0.91", "1", "0", "manifeste"),
    ]
    resume = (monde["out"] / "resume.md").read_text(encoding="utf-8")
    assert "## Par story, tous harnais" in resume
    assert LIGNE_QUOTA in resume.splitlines()
    assert "| **Total 4.2** | | | 3 | **9.1100** | 3 | 0 | |" in resume


def test_en_tete_du_csv(monde, capsys):
    manifeste(monde["appels"], "a1", "claude", "lookup", [], monde["worktree"])
    lancer(monde, capsys)
    premiere = (monde["out"] / "par-story.csv").read_text(encoding="utf-8").splitlines()[0]
    assert premiere == "story,harnais,role,appels,cout_usd,sessions,incidents,rattachement"


def test_repli_session_absente_du_manifeste_dans_la_fenetre(monde, capsys):
    wt = monde["worktree"]
    vibe_session(monde["vibe"], "vibe-orpheline", "2026-12-21T08:50:00+00:00", wt)  # 09:50+01:00 : dans [09:40, 10:00]
    manifeste(monde["appels"], "a1", "vibe", "dev-story", [], wt)
    assert lancer(monde, capsys) == 0
    (ligne,) = lignes_csv(monde)
    assert (ligne["cout_usd"], ligne["sessions"], ligne["rattachement"]) == ("0.91", "1", "repli")


def test_repli_hors_fenetre_ou_hors_worktree_non_compte(monde, capsys, tmp_path):
    wt = monde["worktree"]
    vibe_session(monde["vibe"], "trop-tot", "2026-12-21T08:39:00+00:00", wt)  # 09:39+01:00
    vibe_session(monde["vibe"], "trop-tard", "2026-12-21T09:01:00+00:00", wt)  # 10:01+01:00
    vibe_session(monde["vibe"], "autre-dossier", "2026-12-21T08:50:00+00:00", tmp_path / "ailleurs")
    manifeste(monde["appels"], "a1", "vibe", "dev-story", [], wt)
    assert lancer(monde, capsys) == 0
    (ligne,) = lignes_csv(monde)
    assert (ligne["cout_usd"], ligne["sessions"], ligne["rattachement"]) == ("0.0", "0", "manifeste")


def test_bornes_de_la_fenetre_incluses(monde, capsys):
    wt = monde["worktree"]
    vibe_session(monde["vibe"], "debut-pile", "2026-12-21T08:40:00+00:00", wt)
    vibe_session(monde["vibe"], "fin-pile", "2026-12-21T09:00:00+00:00", wt)
    manifeste(monde["appels"], "a1", "vibe", "dev-story", [], wt)
    lancer(monde, capsys)
    (ligne,) = lignes_csv(monde)
    assert (ligne["cout_usd"], ligne["sessions"]) == ("1.82", "2")


def test_session_nommee_par_un_manifeste_jamais_reprise_par_repli(monde, capsys):
    wt = monde["worktree"]
    vibe_session(monde["vibe"], "vibe-1", "2026-12-21T08:50:00+00:00", wt)
    manifeste(monde["appels"], "a1", "vibe", "dev-story", ["vibe-1"], wt)
    manifeste(monde["appels"], "a2", "vibe", "second-avis", [], wt)
    lancer(monde, capsys)
    par_role = {l["role"]: l for l in lignes_csv(monde)}
    assert (par_role["dev-story"]["cout_usd"], par_role["dev-story"]["rattachement"]) == ("0.91", "manifeste")
    assert (par_role["second-avis"]["cout_usd"], par_role["second-avis"]["sessions"]) == ("0.0", "0")


def test_repli_claude_par_cwd(monde, capsys):
    wt = monde["worktree"]
    claude_session(monde["claude"], wt, "libre", "2026-12-21T08:50:00Z", entree=1_000_000, sortie=0)
    manifeste(monde["appels"], "a1", "claude", "reviewer", [], wt)
    lancer(monde, capsys)
    (ligne,) = lignes_csv(monde)
    assert (ligne["cout_usd"], ligne["rattachement"]) == ("4.0", "repli")


def test_repli_antigravity_par_workspace_et_cout_par_identifiant(monde, capsys):
    wt = monde["worktree"]
    antigravity_conv(monde["antigravity"], "conv-lue-par-id", "2026-12-21T08:50:00Z")
    antigravity_conv(monde["antigravity"], "conv-orpheline", "2026-12-21T08:51:00Z")
    base = sqlite3.connect(monde["antigravity"].parent / "conversation_summaries.db")
    base.execute("CREATE TABLE conversation_summaries (conversation_id text, workspace_uris text NOT NULL)")
    base.execute("INSERT INTO conversation_summaries VALUES (?, ?)", ("conv-orpheline", json.dumps([wt.as_uri()])))
    base.commit()
    base.close()
    manifeste(monde["appels"], "a1", "antigravity", "reviewer", ["conv-lue-par-id"], wt)
    lancer(monde, capsys)
    (ligne,) = lignes_csv(monde)
    assert (ligne["cout_usd"], ligne["sessions"], ligne["rattachement"]) == ("9.0", "2", "repli")  # 2 x (3,00 + 1,50)


def test_delai_et_usage_comptent_comme_incidents(monde, capsys):
    wt = monde["worktree"]
    manifeste(monde["appels"], "a1", "claude", "reviewer", [], wt, code=124, incident="delai")
    manifeste(monde["appels"], "a2", "claude", "reviewer", [], wt)
    manifeste(monde["appels"], "a3", "claude", "reviewer", [], wt, code=3, incident="harnais_absent")
    manifeste(monde["appels"], "a4", "claude", "reviewer", [], wt, code=64, incident="usage")
    lancer(monde, capsys)
    (ligne,) = lignes_csv(monde)
    assert (ligne["appels"], ligne["incidents"], ligne["sessions"]) == ("4", "3", "0")


def test_manifeste_illisible_ou_d_un_autre_format_signale_sans_exception(monde, capsys):
    wt = monde["worktree"]
    manifeste(monde["appels"], "bon", "claude", "lookup", [], wt)
    (monde["appels"] / "casse").mkdir()
    (monde["appels"] / "casse" / "appel.json").write_text("{pas du json", encoding="utf-8")
    (monde["appels"] / "futur").mkdir()
    (monde["appels"] / "futur" / "appel.json").write_text(json.dumps({"format": 2, "story": "9"}), encoding="utf-8")
    assert lancer(monde, capsys) == 0
    assert len(lignes_csv(monde)) == 1
    resume = (monde["out"] / "resume.md").read_text(encoding="utf-8")
    assert "## Signalements" in resume
    assert "- Manifeste illisible, ignoré : casse/appel.json (JSONDecodeError)." in resume
    assert "- Manifeste ignoré : futur/appel.json (format 2, seul le format 1 est lu)." in resume


def test_session_introuvable_signalee(monde, capsys):
    manifeste(monde["appels"], "a1", "vibe", "dev-story", ["fantome"], monde["worktree"])
    lancer(monde, capsys)
    resume = (monde["out"] / "resume.md").read_text(encoding="utf-8")
    assert "- Session vibe fantome introuvable ou sans appel mesuré." in resume
    assert lignes_csv(monde)[0]["sessions"] == "0"


def test_sous_chemin_ignore_casse_et_separateurs():
    assert mc._sous_chemin("C:\\Depot\\WT\\0.40-4.2\\", "c:/depot/wt/0.40-4.2")
    assert mc._sous_chemin("c:/depot/wt/0.40-4.2/scripts", "C:\\Depot\\WT\\0.40-4.2")
    assert not mc._sous_chemin("c:/depot/wt/0.40-4.22", "c:/depot/wt/0.40-4.2")
    assert not mc._sous_chemin(None, "c:/depot")


def test_appels_se_lance_seul(monde, capsys):
    with pytest.raises(SystemExit):
        mc.main(["--appels", str(monde["appels"]), "--codex"])
    assert "--appels se lance seul" in capsys.readouterr().err


def test_dossier_d_appels_absent(monde, capsys):
    assert mc.main(["--appels", str(monde["appels"] / "nope"), "--out", str(monde["out"])]) == 1
    assert "Aucun dossier d'appels" in capsys.readouterr().err


def test_manifeste_en_double_compte_une_fois(monde, capsys):
    wt = monde["worktree"]
    vibe_session(monde["vibe"], "vibe-1", "2026-12-21T08:50:00+00:00", wt)
    manifeste(monde["appels"], "a1", "vibe", "dev-story", ["vibe-1"], wt)
    copie = monde["appels"] / "archive" / "a1"
    copie.mkdir(parents=True)
    (copie / "appel.json").write_bytes((monde["appels"] / "a1" / "appel.json").read_bytes())
    assert lancer(monde, capsys) == 0
    (ligne,) = lignes_csv(monde)
    assert (ligne["appels"], ligne["cout_usd"], ligne["sessions"]) == ("1", "0.91", "1")
    resume = (monde["out"] / "resume.md").read_text(encoding="utf-8")
    assert "- Manifeste en double, ignoré : archive/a1/appel.json (identique à a1/appel.json)." in resume


def test_sessions_qui_n_est_pas_une_liste_signalee(monde, capsys):
    manifeste(monde["appels"], "a1", "claude", "lookup", [], monde["worktree"])
    chemin = monde["appels"] / "a1" / "appel.json"
    brut = json.loads(chemin.read_text(encoding="utf-8"))
    brut["sessions"] = 5
    chemin.write_text(json.dumps(brut), encoding="utf-8")
    assert lancer(monde, capsys) == 0
    assert lignes_csv(monde)[0]["sessions"] == "0"
    assert "- Manifeste a1/appel.json : sessions n'est pas une liste, ignorées." in (monde["out"] / "resume.md").read_text(encoding="utf-8")


def test_transcription_claude_non_utf8_ne_bloque_pas(monde, capsys):
    wt = monde["worktree"]
    chemin = claude_session(monde["claude"], wt, "casse", "2026-12-21T08:50:00Z", entree=1, sortie=0)
    chemin.write_bytes(b"\xff\xfe\x00 pas de l'utf-8\n")
    claude_session(monde["claude"], wt, "libre", "2026-12-21T08:51:00Z", entree=1_000_000, sortie=0)
    manifeste(monde["appels"], "a1", "claude", "reviewer", ["casse"], wt)
    assert lancer(monde, capsys) == 0
    (ligne,) = lignes_csv(monde)
    assert (ligne["cout_usd"], ligne["sessions"], ligne["rattachement"]) == ("4.0", "1", "repli")
    assert "- Session claude casse non lue : UnicodeDecodeError." in (monde["out"] / "resume.md").read_text(encoding="utf-8")


def test_session_a_la_jonction_de_deux_appels_revient_au_suivant(monde, capsys):
    wt = monde["worktree"]
    vibe_session(monde["vibe"], "jonction", "2026-12-21T09:00:00+00:00", wt)  # 10:00+01:00 : fin de a1, début de a2
    manifeste(monde["appels"], "a1", "vibe", "dev-story", [], wt)
    manifeste(monde["appels"], "a2", "vibe", "reviewer", [], wt, debut="2026-12-21T10:00:00+01:00", fin="2026-12-21T10:20:00+01:00")
    lancer(monde, capsys)
    par_role = {l["role"]: l["sessions"] for l in lignes_csv(monde)}
    assert par_role == {"dev-story": "0", "reviewer": "1"}


# ---------------------------------------------------------------- Antigravity : application et CLI

@pytest.fixture
def deux_racines(monde, monkeypatch, tmp_path):
    """Racine de l'application sous un faux home, racine de la CLI par AGY_BRAIN ; rend un lanceur sans --antigravity."""
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    appli, cli = home / ".gemini" / "antigravity" / "brain", tmp_path / "cli" / "brain"
    monkeypatch.setenv("AGY_BRAIN", str(cli))

    def mesurer(*extra) -> tuple[dict, str]:
        assert mc.main(["--appels", str(monde["appels"]), "--racine", str(monde["claude"]), "--out", str(monde["out"]),
                        *extra]) == 0
        (ligne,) = lignes_csv(monde)
        return ligne, (monde["out"] / "resume.md").read_text(encoding="utf-8")

    return {"appli": appli, "cli": cli, "home": home, "mesurer": mesurer}


def workspace(brain: Path, ident: str, wt: Path) -> None:
    base = sqlite3.connect(brain.parent / "conversation_summaries.db")
    base.execute("CREATE TABLE conversation_summaries (conversation_id text, workspace_uris text NOT NULL)")
    base.execute("INSERT INTO conversation_summaries VALUES (?, ?)", (ident, json.dumps([wt.as_uri()])))
    base.commit()
    base.close()


@pytest.mark.parametrize("ou", ["appli", "cli"])
def test_antigravity_trouve_dans_l_une_ou_l_autre_racine(monde, deux_racines, ou):
    deux_racines["appli"].mkdir(parents=True)
    deux_racines["cli"].mkdir(parents=True)
    antigravity_conv(deux_racines[ou], "conv-1", "2026-12-21T08:50:00Z")
    manifeste(monde["appels"], "a1", "antigravity", "second-avis", ["conv-1"], monde["worktree"])
    ligne, resume = deux_racines["mesurer"]()
    assert (ligne["cout_usd"], ligne["sessions"], ligne["rattachement"]) == ("4.5", "1", "manifeste")
    assert "## Signalements" not in resume


def test_antigravity_cli_seule_au_dossier_par_defaut(monde, deux_racines, monkeypatch):
    monkeypatch.delenv("AGY_BRAIN")
    antigravity_conv(deux_racines["home"] / ".gemini" / "antigravity-cli" / "brain", "conv-1", "2026-12-21T08:50:00Z")
    manifeste(monde["appels"], "a1", "antigravity", "second-avis", ["conv-1"], monde["worktree"])
    ligne, resume = deux_racines["mesurer"]()
    assert ligne["cout_usd"] == "4.5" and "## Signalements" not in resume


def test_antigravity_meme_conversation_dans_les_deux_racines_comptee_une_fois(monde, deux_racines):
    for ou in ("appli", "cli"):
        antigravity_conv(deux_racines[ou], "conv-1", "2026-12-21T08:50:00Z")
    manifeste(monde["appels"], "a1", "antigravity", "second-avis", ["conv-1"], monde["worktree"])
    ligne, _ = deux_racines["mesurer"]()
    assert (ligne["cout_usd"], ligne["sessions"]) == ("4.5", "1")


def test_antigravity_repli_dans_les_deux_racines_sans_double_compte(monde, deux_racines):
    for ou in ("appli", "cli"):
        antigravity_conv(deux_racines[ou], "conv-orpheline", "2026-12-21T08:50:00Z")
        workspace(deux_racines[ou], "conv-orpheline", monde["worktree"])
    manifeste(monde["appels"], "a1", "antigravity", "dev-story", [], monde["worktree"])
    ligne, _ = deux_racines["mesurer"]()
    assert (ligne["cout_usd"], ligne["sessions"], ligne["rattachement"]) == ("4.5", "1", "repli")


def test_antigravity_introuvable_signale_une_seule_fois(monde, deux_racines):
    for ou in ("appli", "cli"):
        antigravity_conv(deux_racines[ou], "autre", "2026-12-21T08:50:00Z")
    manifeste(monde["appels"], "a1", "antigravity", "second-avis", ["fantome"], monde["worktree"])
    ligne, resume = deux_racines["mesurer"]()
    assert ligne["cout_usd"] == "0.0"
    assert resume.count("fantome") == 1 and "- Session antigravity fantome introuvable ou sans appel mesuré." in resume


def test_antigravity_aucune_racine_signale_les_deux(monde, deux_racines):
    manifeste(monde["appels"], "a1", "antigravity", "second-avis", ["conv-1"], monde["worktree"])
    _, resume = deux_racines["mesurer"]()
    assert (f"- Session antigravity conv-1 : dossier des journaux introuvable "
            f"({deux_racines['appli']}, {deux_racines['cli']}).") in resume


def test_option_antigravity_prioritaire_sur_les_deux_racines(monde, deux_racines):
    antigravity_conv(deux_racines["cli"], "conv-1", "2026-12-21T08:50:00Z")
    manifeste(monde["appels"], "a1", "antigravity", "second-avis", ["conv-1"], monde["worktree"])
    ligne, resume = deux_racines["mesurer"]("--antigravity", str(monde["antigravity"]))
    assert ligne["cout_usd"] == "0.0" and "- Session antigravity conv-1 introuvable" in resume
