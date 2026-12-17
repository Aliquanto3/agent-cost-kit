"""Tests de scripts/avancement_run.py sur des copies de l'exemple wavedevsecops (tests/fixtures/avancement)."""

import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import avancement_run as ar

FIXTURES = Path(__file__).parent / "fixtures" / "avancement"
MAINTENANT = datetime(2026, 10, 18, 20, 30)


def commits_exemple():
    sortie = []
    for ligne in (FIXTURES / "commits.txt").read_text(encoding="utf-8").splitlines():
        h, d, sujet = ligne.split("|", 2)
        sortie.append((h, datetime.strptime(d, "%Y-%m-%d %H:%M"), sujet))
    return sortie


@pytest.fixture()
def projet(tmp_path, monkeypatch):
    monkeypatch.setattr(ar, "commits_git", lambda _p: commits_exemple())
    monkeypatch.setattr(ar, "heures_commit_lignes", lambda _p, _f: {})
    cible = tmp_path / ar.DOSSIER
    cible.mkdir(parents=True)
    for f in FIXTURES.glob("*.*"):
        if f.name not in ("epics-titres.md", "commits.txt"):
            shutil.copy(f, cible / f.name)
    plan_dir = tmp_path / "_bmad-output" / "planning-artifacts"
    plan_dir.mkdir()
    shutil.copy(FIXTURES / "epics-titres.md", plan_dir / "epics.md")
    return tmp_path


@pytest.fixture()
def plan():
    return ar.lire_plan((FIXTURES / "run-autonome.md").read_text(encoding="utf-8"))


def evt(date="2026-10-18", heure=None, stories=(), etape="dev", resultat="", commit=""):
    return {"date": date, "heure": heure, "stories": list(stories), "etape": etape, "brut": etape,
            "resultat": resultat, "commit": commit, "t": None, "source": ""}


def test_statuts_et_identifiants():
    st = ar.ids_statut(ar.lire_statuts(FIXTURES / "sprint-status.yaml"))
    assert st["1.1"] == "done" and st["2.4"] == "in-progress" and st["7.2"] == "backlog"
    assert st["2.10"] == "backlog" and "epic-1" not in st and len(st) >= 80


def test_plan_vagues_et_dependances(plan):
    assert plan["ordre"][0] == "V0" and "W8" in plan["ordre"] and len(plan["ordre"]) == 27
    assert plan["vagues"]["V5"] == ["2.4", "2.7", "3.1"]
    assert plan["deps"]["1.3"] == {"1.2"}  # ← propre à chaque story
    assert plan["deps"]["2.1"] == {"1.4"} and plan["deps"]["1.6"] == {"1.4"}
    assert plan["deps"]["2.10"] == {"2.7", "2.8", "3.3"}
    assert plan["deps"]["1.2"] == {"1.1"} and plan["deps"]["1.4"] == {"1.1"}  # cellule simple : toute la vague
    assert plan["deps"]["8.3"] == {"8.1", "8.2"} and plan["deps"]["1.1"] == set()
    assert "1.1" in plan["deps"]["6.7"] and "6.7" not in plan["deps"]["6.7"] and "6.6" in plan["deps"]["6.7"]
    assert "9.4" in plan["deps"]["9.5"] and "6.1" not in plan["deps"]["9.5"]  # epics 7 à 9 seulement
    assert plan["type"]["6.7"] == "mixte" and plan["type"]["9.5"] == "mixte" and plan["type"]["1.1"] == "dev"
    assert {"1.1", "2.1", "3.1", "4.3", "7.1", "7.4"} <= plan["pivot"] and "1.2" not in plan["pivot"]
    assert plan["parallelisme"] == 3 and plan["hors_run"] == {10, 11, 12}
    assert not any(s.startswith("10.") for s in plan["deps"])


def test_journal_lignes_avec_et_sans_heure():
    evts = ar.lire_journal((FIXTURES / "run-autonome.md").read_text(encoding="utf-8"))
    assert evts[0]["heure"] is None and evts[0]["stories"] == []
    multi = next(e for e in evts if e["stories"] == ["1.2", "1.4"])
    assert multi["etape"] == "dev" and "lanc" in multi["resultat"]
    avec = [e for e in evts if e["heure"]]
    assert avec and avec[0]["heure"] == "19:58" and avec[0]["commit"] == "5bf1f3d"
    assert any("pour Anaël" in e["brut"] for e in evts)


def test_dater_repli_suivi_commit_puis_interpolation():
    evts = [evt(heure="10:00", stories=["1.1"], resultat="lancé"),
            evt(stories=["1.1"], etape="dev", resultat="fini", commit="abc1234"),
            evt(stories=["1.1"], etape="fusion"),
            evt(stories=["1.2"], etape="dev", resultat="lancé"),
            evt(heure="12:00", stories=["1.2"], etape="fusion")]
    commits = [("abc1234" + "0" * 33, datetime(2026, 10, 18, 10, 40), "feat: x"),
               ("f" * 40, datetime(2026, 10, 18, 11, 10), "chore: suivi du run autonome (story 1.1 fusionnée)")]
    ar.dater(evts, commits, None)
    assert [e["source"] for e in evts] == ["journal", "commit", "suivi", "interpolé", "journal"]
    assert evts[1]["t"] == datetime(2026, 10, 18, 10, 40) and evts[2]["t"] == datetime(2026, 10, 18, 11, 10)
    assert evts[3]["t"] == datetime(2026, 10, 18, 11, 35)


def test_dater_ecarte_un_repli_qui_recule():
    evts = [evt(heure="10:00"), evt(commit="abc1234"), evt(heure="10:30")]
    ar.dater(evts, [("abc1234" + "0" * 33, datetime(2026, 10, 18, 9, 0), "x")], None)
    assert evts[1]["source"] == "interpolé" and evts[1]["t"] == datetime(2026, 10, 18, 10, 15)


def test_repli_sur_date_de_fichier():
    evts = [evt(), evt()]
    ar.dater(evts, [], datetime(2026, 10, 18, 8, 0))
    assert evts[1]["source"] == "mtime" and evts[0]["t"] == datetime(2026, 10, 18, 8, 0)


def test_etape_story_et_bareme():
    d = [evt(resultat="lancé")]
    assert ar.etape_story(d)[1:] == ("dev en cours", 30)
    d.append(evt(resultat="fini, 12 tests"))
    assert ar.etape_story(d)[2] == 60
    d.append(evt(etape="second-avis"))
    assert ar.etape_story(d)[2] == 75
    d.append(evt(etape="review"))
    assert ar.etape_story(d)[2] == 90
    d.append(evt(etape="ci", resultat="rouge sous Windows"))
    assert ar.etape_story(d)[2] == 85
    assert ar.etape_story([evt(resultat="lancé"), evt(etape="report", resultat="non lancé : attend 2.4")]) is None
    assert ar.etape_story([]) is None


def test_sans_cadrage_compte_comme_lance_et_fini():
    """Aiguillage 0.14 : « lancé, sans cadrage » vaut « lancé », « fini, sans cadrage » vaut « fini »."""
    avec = [evt(resultat="lancé, sans cadrage")]
    assert ar.etape_story(avec) == ar.etape_story([evt(resultat="lancé")])
    assert ar.etape_story(avec)[1:] == ("dev en cours", 30)
    avec.append(evt(resultat="fini, sans cadrage, 14 tests verts"))
    assert ar.etape_story(avec) == ar.etape_story([evt(resultat="lancé"), evt(resultat="fini, 14 tests verts")])
    assert ar.etape_story(avec)[2] == 60
    journal = "## Journal\n- 2026-10-25 10:00 · 3.2 · dev · lancé, sans cadrage · —\n"
    e = ar.lire_journal(journal)[0]
    assert e["etape"] == "dev" and e["resultat"] == "lancé, sans cadrage" and e["stories"] == ["3.2"]


def test_analyse_de_l_exemple(projet):
    a = ar.analyser(projet, MAINTENANT)
    S = a["stories"]
    assert len(S) == 62 and sum(s["etat"] == "fait" for s in S.values()) == 13
    assert {k: (S[k]["etat"], S[k]["pct"]) for k in ("2.4", "9.1", "2.6", "3.1")} == {
        "2.4": ("en cours", 30), "9.1": ("en cours", 75), "2.6": ("en cours", 75), "3.1": ("en cours", 75)}
    assert S["7.2"]["etat"] == "à faire" and "retenue" in S["7.2"]["drapeaux"] and not S["7.2"]["eligible"]
    assert S["6.6"]["eligible"] and not S["2.7"]["eligible"] and S["2.7"]["attend"] == ["2.6"]
    assert not any(k.startswith("10.") for k in S)
    assert "vérification humaine due" in S["1.6"]["drapeaux"]
    assert a["decisions"] and a["rythme"]["fusionnees"] == 13
    es = a["estimation"]
    assert es["fin"]["optimiste"] <= es["fin"]["centrale"] <= es["fin"]["pessimiste"]
    assert es["chemin"][-1] == "6.7" and es["longueur"] > 5


def test_rapport_synthese_dirigeant(projet, capsys):
    assert ar.main([str(projet), "--maintenant", "2026-10-18 20:30"]) == 0
    md = capsys.readouterr().out
    lignes = md.splitlines()
    assert lignes[0].startswith("# ") and "2026-10-18 20:30" in lignes[0]
    assert "███░░░░░░░ 26 %" not in md and "13 / 62 stories terminées" in md
    assert "**Fin estimée : 2026-10-" in md and "(entre " in md and "**Météo : 🟢 dans les temps**" in md
    puces = [ln for ln in lignes if ln.startswith("- ")]
    assert 3 <= len(puces) <= 5 and md.index("## Ce qu'il faut savoir") < md.index("## Par epic")
    assert "| Epic | Nom | Avancement | ✅ | 🔄 | ⏳ | |" in md
    assert "| 1 | Installer, lancer et diagnostiquer… | ██████████ 100 % | 7 | 0 | 0 | ✅ |" in md
    assert "<details>" not in md and "## Détail par story" not in md and "| 2.4 |" not in md
    assert "Détails de l'estimation" in md and "### Rythme" not in md
    assert max(len(ln) for ln in lignes) <= 120


def test_detail_par_story_avec_option_ou_sans_epics(projet, capsys):
    assert ar.main([str(projet), "--stories", "--maintenant", "2026-10-18 20:30"]) == 0
    md = capsys.readouterr().out
    assert "## Détail par story" in md and "## Par epic" in md
    assert "| 2.4 | Taper de vraies commandes git dans le terminal | 🛠️ | 30 % |  |" in md
    assert "| 2.6 |" in md and "| 🧪 | 75 % | ★ |" in md
    a = ar.analyser(projet, ar.datetime(2026, 10, 18, 20, 30))
    for s in a["stories"].values():
        s["epic"] = 1  # un seul regroupement : pas de niveau de consolidation
    md = ar.rapport(a)
    assert "## Détail par story" in md and "## Par epic" not in md and "| 2.4 |" in md


def test_option_detail_et_json(projet, capsys):
    assert ar.main([str(projet), "--detail", "--maintenant", "2026-10-18 20:30"]) == 0
    md = capsys.readouterr().out
    for titre in ("## Détails de l'estimation", "### Par vague", "### Rythme", "### Calcul de la fin", "### Alertes"):
        assert titre in md
    assert "Non compté" in md and "Barème" in md
    assert ar.main([str(projet), "--json", "--maintenant", "2026-10-18 20:30"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["stories"]["2.4"]["pct"] == 30 and data["meteo"]["mot"] == "dans les temps"
    assert data["estimation"]["fin"]["centrale"].startswith("2026-10-")


def test_titres_depuis_epics_md_ou_slug(projet):
    n = ar.lire_titres(projet, ar.lire_statuts(projet / ar.DOSSIER / "sprint-status.yaml"))
    assert n["epics"][3] == "Collaborer dans un GitHub simulé" and n["stories"]["2.2"].startswith("Faire passer")
    (projet / "_bmad-output" / "planning-artifacts" / "epics.md").unlink()
    n = ar.lire_titres(projet, ar.lire_statuts(projet / ar.DOSSIER / "sprint-status.yaml"))
    assert n["epics"] == {} and n["stories"]["2.2"].startswith("faire passer chaque action")


def test_nom_epic_depuis_titre_de_sprint(tmp_path):
    texte = "\n".join([
        "# Run", "", "## Sprint 0 — Fondations", "", "| Vague | Stories en parallèle | Après |", "|---|---|---|",
        "| V0 | 1.1 · 1.2 | |", "", "## Sprint 1 – Collaboration", "", "| Vague | Stories en parallèle | Après |",
        "|---|---|---|", "| V1 | 2.1 | |", "", "## Sprint 2 - Tableau de bord", "", "| V2 | 3.1 | |", "",
        "## Sprint 3 : Mélangé", "", "| V3 | 4.1 · 5.1 | |", "", "## Sprint 4 — Coupé A", "", "| V4 | 6.1 | |", "",
        "## Sprint 5 — Coupé B", "", "| V5 | 6.2 | |", ""])
    (tmp_path / ar.DOSSIER).mkdir(parents=True)
    n = ar.lire_titres(tmp_path, {}, ar.lire_plan(texte))
    assert n["epics"] == {1: "Fondations", 2: "Collaboration", 3: "Tableau de bord"}  # 4, 5, 6 : sprint partagé ou epic coupé


def test_nom_epic_cas_limites_du_titre_de_sprint(tmp_path):
    texte = "\n".join([
        "## Sprint 1 — Socle (Epic 1)", "", "| V0 | 1.1 | |", "", "## Sprint 1 — Doublon", "",
        "## Sprint 2 — Lecture", "", "| V1 | 2.1 | |", "", "## Sprint 3 — Autre", "", "| V2 | 2.1 · 3.1 | |", "",
        "## Sprint 4 — A | B", "", "| V3 | 4.1 | |", ""])
    (tmp_path / ar.DOSSIER).mkdir(parents=True)
    n = ar.lire_titres(tmp_path, {}, ar.lire_plan(texte))
    # 1 : parenthèse d'epic retirée, premier titre retenu ; 2 et 3 : story 2.1 listée dans deux sprints, pas de nom
    assert n["epics"] == {1: "Socle", 4: "A | B"}


def test_cellule_nom_echappe_le_pipe(projet):
    a = ar.analyser(projet, ar.datetime(2026, 10, 18, 20, 30))
    a["noms"]["epics"][1] = "A | B"
    ligne = next(ln for ln in ar.rapport(a).splitlines() if ln.startswith("| 1 |"))
    assert ligne.startswith(r"| 1 | A \| B | ") and ligne.replace(r"\|", "").count("|") == 8


def test_epics_md_prioritaire_sur_titre_de_sprint(projet):
    plan = ar.lire_plan("## Sprint 0 — Autre nom\n\n| V0 | 3.1 | |\n")
    st = ar.lire_statuts(projet / ar.DOSSIER / "sprint-status.yaml")
    assert ar.lire_titres(projet, st, plan)["epics"][3] == "Collaborer dans un GitHub simulé"


def test_cellule_nom_vide_et_json(projet, capsys):
    (projet / "_bmad-output" / "planning-artifacts" / "epics.md").unlink()
    a = ar.analyser(projet, ar.datetime(2026, 10, 18, 20, 30))
    md = ar.rapport(a)
    ligne = next(ln for ln in md.splitlines() if ln.startswith("| 1 |"))
    assert ligne.startswith("| 1 |  | ") and ligne.count("|") == 8
    assert ar.main([str(projet), "--json", "--maintenant", "2026-10-18 20:30"]) == 0
    assert "epics" in json.loads(capsys.readouterr().out)["noms"]


def test_barre_court_et_emojis():
    assert ar.barre(0) == "░" * 10 and ar.barre(100) == "█" * 10 and ar.barre(25) == "███░░░░░░░"
    assert ar.court("un titre assez long pour être coupé", 15) == "un titre assez…" and ar.court("court", 15) == "court"
    base = {"etat": "en cours", "pct": 30, "drapeaux": []}
    assert ar.emoji_story(base) == "🛠️" and ar.emoji_story({**base, "pct": 60}) == "🔍"
    assert ar.emoji_story({**base, "pct": 75}) == "🧪" and ar.emoji_story({**base, "etat": "fait"}) == "✅"
    assert ar.emoji_story({**base, "etat": "à faire", "pct": 0}) == "⏳"
    assert ar.emoji_story({**base, "drapeaux": ["bloquée"]}) == "⛔"
    assert ar.emoji_story({**base, "drapeaux": ["attente humaine"]}) == "👤"
    assert ar.emoji_story({**base, "etat": "à faire", "drapeaux": ["coupée"]}) == "✂️"


def story(etat="à faire", drapeaux=()):
    return {"etat": etat, "pct": 0, "drapeaux": list(drapeaux)}


def test_statut_epic():
    assert ar.statut_epic([story("fait"), story("fait")]) == "✅"
    assert ar.statut_epic([story(), story()]) == "⏳"
    assert ar.statut_epic([story("fait"), story()]) == "🔄"
    assert ar.statut_epic([story("en cours", ["bloquée"]), story()]) == "⛔"
    assert ar.statut_epic([story("en cours", ["attente humaine"]), story()]) == "👤"


def test_meteo_regles():
    sans = {"chemin": ["a"]}
    assert ar.meteo({"a": story()}, sans)["emoji"] == "🟢"
    assert ar.meteo({"a": story("en cours", ["CI rouge"])}, sans)["emoji"] == "🟡"
    assert ar.meteo({"a": story("en cours", ["reprise"])}, sans)["emoji"] == "🟡"
    assert ar.meteo({"a": story("en cours", ["bloquée"])}, sans)["emoji"] == "🔴"
    humaine = {"a": story("en cours", ["attente humaine"]), "b": story()}
    assert ar.meteo(humaine, {"chemin": ["a"]})["emoji"] == "🔴"
    assert ar.meteo(humaine, {"chemin": ["b"]})["emoji"] == "🟢"  # attente humaine hors chemin critique


def test_meteo_depuis_le_journal(projet):
    run = projet / ar.DOSSIER / "run-autonome.md"
    run.write_text(run.read_text(encoding="utf-8") +
                   "- 2026-10-18 20:10 · 2.4 · CI · rouge sous Windows · abc1234\n", encoding="utf-8")
    a = ar.analyser(projet, MAINTENANT)
    assert "CI rouge" in a["stories"]["2.4"]["drapeaux"] and a["meteo"]["emoji"] == "🟡"
    assert "contrôle automatique rouge sur 2.4" in " ".join(ar.rapport(a).split())
    run.write_text(run.read_text(encoding="utf-8") + "- 2026-10-18 20:20 · 2.4 · blocked · deux échecs Opus · —\n", encoding="utf-8")
    a = ar.analyser(projet, MAINTENANT)
    assert a["meteo"]["emoji"] == "🔴" and "⛔" in ar.rapport(a)


def test_projet_sans_run(tmp_path, capsys):
    assert ar.main([str(tmp_path)]) == 2
    assert "Introuvable" in capsys.readouterr().err


def test_tout_termine_puis_rien_de_mesure(projet):
    sp = projet / ar.DOSSIER / "sprint-status.yaml"
    original = sp.read_text(encoding="utf-8")
    sp.write_text(original.replace(": backlog", ": done").replace(": in-progress", ": done"), encoding="utf-8")
    run = projet / ar.DOSSIER / "run-autonome.md"
    journal_initial = run.read_text(encoding="utf-8")
    ids = " ".join(ar.ids_statut(ar.lire_statuts(sp)))
    # une story `done` dont le journal n'a aucune fusion n'est pas terminée : on journalise les fusions
    run.write_text(journal_initial.rstrip("\n") + f"\n- 2026-10-18 20:00 · {ids} · fusion · ok · —\n", encoding="utf-8")
    a = ar.analyser(projet, MAINTENANT)
    assert a["estimation"]["reste"] == 0 and "Tous les développements prévus sont terminés" in ar.rapport(a)
    # journal vide : aucune durée mesurable, donc pas d'estimation chiffrée
    run.write_text(journal_initial.split("## Journal")[0] + "## Journal\n", encoding="utf-8")
    sp.write_text(original, encoding="utf-8")
    b = ar.analyser(projet, MAINTENANT)
    assert b["estimation"]["fin"] is None and "pas assez de stories" in ar.rapport(b)


@pytest.mark.skipif(shutil.which("git") is None, reason="git absent")
def test_git_reel_pour_les_heures_sans_horodatage(projet, monkeypatch):
    monkeypatch.undo()  # git réel, sans la liste de commits de l'exemple
    run = projet / ar.DOSSIER / "run-autonome.md"
    journal = "## Journal\n\n- 2026-10-18 · 1.1 · dev · lancé · —\n- 2026-10-18 · 1.1 · fusion · ff · —\n"
    run.write_text(run.read_text(encoding="utf-8").split("## Journal")[0] + journal, encoding="utf-8")
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@t", "GIT_AUTHOR_DATE": "2026-10-18T14:20:00",
           "GIT_COMMITTER_DATE": "2026-10-18T14:20:00"}
    subprocess.run(["git", "init", "-q", str(projet)], check=True, env=env)
    subprocess.run(["git", "-C", str(projet), "add", "."], check=True, env=env)
    subprocess.run(["git", "-C", str(projet), "commit", "-q", "-m",
                    "chore: suivi du run autonome (story 1.1 fusionnée)"], check=True, env=env)
    a = ar.analyser(projet, MAINTENANT)
    assert a["stories"]["1.1"]["fini"] == datetime(2026, 10, 18, 14, 20)
    assert a["sources_heures"].get("suivi") == 1


# ----------------------------------------------------------------------------- S1 : PR, fusion, journal qui prime

def mini(tmp_path, monkeypatch, statuts, journal, maj="10-19-2026 10:00", vagues=None):
    """Projet minimal : `statuts` {id: statut}, `journal` lignes brutes, une vague par story sans dépendance."""
    monkeypatch.setattr(ar, "commits_git", lambda _p: [])
    monkeypatch.setattr(ar, "heures_commit_lignes", lambda _p, _f: {})
    d = tmp_path / ar.DOSSIER
    d.mkdir(parents=True)
    ligne = lambda k, v: f"  {k.replace('.', '-')}-x: {v}"
    (d / "sprint-status.yaml").write_text(
        f"last_updated: {maj}\ndevelopment_status:\n" + "\n".join(ligne(k, v) for k, v in statuts.items()) + "\n",
        encoding="utf-8")
    tab = "\n".join(f"| V{i} | {k} | — |" for i, k in enumerate(statuts))
    (d / "run-autonome.md").write_text(
        "## Sprint 1\n\n| Vague | Stories en parallèle | Après |\n|---|---|---|\n" + tab
        + "\n\n## Journal\n\n" + "\n".join(journal) + "\n", encoding="utf-8")
    return tmp_path


NOW = datetime(2026, 10, 19, 22, 0)


def test_normaliser_etape_pr():
    assert ar.normaliser_etape("PR") == "pr" and ar.normaliser_etape(" pr ouverte") == "pr"
    assert ar.normaliser_etape("PR #104") == "pr"
    assert ar.normaliser_etape("report") == "report" and ar.normaliser_etape("review") == "review"
    assert ar.normaliser_etape("préparation") != "pr"


def test_done_sans_fusion_n_est_pas_terminee(tmp_path, monkeypatch):
    # 0.21.1 : « review · finie » sans fusion relève désormais du repli « terminée sans fusion journalisée »
    # (test_done_sans_fusion_repli_avec_alerte) ; une étape lancée en dernier (1.1) ou une PR ouverte (1.2) restent en cours.
    p = mini(tmp_path, monkeypatch, {"1.1": "done", "1.2": "done", "1.3": "done", "1.4": "done"}, [
        "- 2026-10-19 09:00 · 1.1 · dev · lancé · —",
        "- 2026-10-19 09:30 · 1.1 · review · lancée · —",
        "- 2026-10-19 09:00 · 1.2 · dev · lancé · —",
        "- 2026-10-19 09:40 · 1.2 · PR · #12 ouverte · abc1234",
        "- 2026-10-19 09:00 · 1.3 · dev · lancé · —",
        "- 2026-10-19 09:50 · 1.3 · fusion · PR #13 fusionnée · abc1235"])  # 1.4 : aucune ligne
    S = ar.analyser(p, NOW)["stories"]
    assert (S["1.1"]["etat"], S["1.1"]["etape"], S["1.1"]["pct"]) == ("en cours", "review en cours", 75)
    assert (S["1.2"]["etat"], S["1.2"]["etape"], S["1.2"]["pct"]) == ("en cours", "fusion en attente", 93)
    assert "PR ouverte" in S["1.2"]["drapeaux"] and "fusion attendue" in S["1.1"]["drapeaux"]
    assert S["1.3"]["etat"] == "fait" and S["1.3"]["pct"] == 100
    assert S["1.4"]["etat"] == "fait"  # compatibilité : aucune ligne de journal
    texte = " ".join(ar.rapport(ar.analyser(p, NOW)).split())
    assert "2 en attente de fusion" in texte and "1.1, 1.2" in texte and "2 / 4 stories terminées" in texte


def test_goulot_fusion_au_dela_de_trois_pr(tmp_path, monkeypatch):
    ids = ["1.1", "1.2", "1.3", "1.4"]
    j = [f"- 2026-10-19 10:0{i} · {s} · PR · #{i} ouverte · —" for i, s in enumerate(ids)]
    p = mini(tmp_path, monkeypatch, {s: "done" for s in ids}, j)
    assert "goulot CI / fusion : 4 PR attendent" in " ".join(ar.rapport(ar.analyser(p, NOW)).split())
    p2 = mini(tmp_path / "b", monkeypatch, {s: "done" for s in ids[:3]}, j[:3])
    assert "goulot" not in ar.rapport(ar.analyser(p2, NOW))


def test_mediane_pr_fusion_et_estimation(tmp_path, monkeypatch):
    statuts = {"1.1": "done", "1.2": "done", "1.3": "done", "1.4": "in-progress", "1.5": "done", "1.6": "done"}
    j = ["- 2026-10-19 08:00 · 1.1 · dev · lancé · —", "- 2026-10-19 08:30 · 1.1 · PR · #1 ouverte · —",
         "- 2026-10-19 09:00 · 1.1 · fusion · ok · —",       # 30 min
         "- 2026-10-19 08:00 · 1.2 · dev · lancé · —", "- 2026-10-19 09:00 · 1.2 · PR · #2 ouverte · —",
         "- 2026-10-19 10:00 · 1.2 · fusion · ok · —",       # 60 min -> médiane 45
         "- 2026-10-19 10:30 · 1.5 · PR · #5 ouverte · —", "- 2026-10-19 10:31 · 1.6 · PR · #6 ouverte · —"]
    a = ar.analyser(mini(tmp_path, monkeypatch, statuts, j), NOW)
    ry = a["rythme"]
    assert ry["pr_fusion_mediane_min"] == 45 and ry["pr_fusion_echantillon"] == 2
    assert "« PR ouverte -> fusion » : médiane 45 min" in ar.rapport(a, detail=True)
    # 2 PR en attente x 45 min = 90 min bornent la fin ; sans les lignes PR, rien ne change
    assert a["estimation"]["bornant"] == "fusions en série"
    assert a["estimation"]["fin"]["optimiste"] >= NOW + timedelta(minutes=90)


def test_journal_prime_sur_sprint_status_en_retard(tmp_path, monkeypatch):
    p = mini(tmp_path, monkeypatch, {"1.1": "ready-for-dev", "1.2": "ready-for-dev", "1.3": "ready-for-dev"}, [
        "- 2026-10-19 11:00 · 1.1 · dev · lancé · —",
        "- 2026-10-19 11:05 · 1.2 · attente humaine · clé API · —",
        "- 2026-10-19 09:00 · 1.3 · dev · lancé · —"])  # plus ancien que last_updated : pas d'écart
    a = ar.analyser(p, NOW)
    S = a["stories"]
    assert S["1.1"]["etat"] == "en cours" and S["1.1"]["etape"] == "dev en cours" and not S["1.1"]["eligible"]
    assert S["1.2"]["etat"] == "à faire" and "attente humaine" in S["1.2"]["drapeaux"] and not S["1.2"]["eligible"]
    assert S["1.3"]["etat"] == "à faire" and S["1.3"]["eligible"]  # journal plus ancien : le statut prime
    assert a["ecarts"] == ["1.1"]
    texte = " ".join(ar.rapport(a).split())
    assert "sprint-status en retard sur le journal pour 1.1" in texte
    assert "prête mais pas lancée : 1.2" not in texte


def test_journal_fusion_plus_recente_que_sprint_status(tmp_path, monkeypatch):
    p = mini(tmp_path, monkeypatch, {"1.1": "review"}, ["- 2026-10-19 11:00 · 1.1 · fusion · ok · —"])
    a = ar.analyser(p, NOW)
    assert a["stories"]["1.1"]["etat"] == "fait" and a["ecarts"] == ["1.1"]


def test_lignes_du_journal_dans_le_futur(tmp_path, monkeypatch):
    p = mini(tmp_path, monkeypatch, {"1.1": "in-progress"}, ["- 2026-10-19 23:30 · 1.1 · dev · lancé · —"])
    a = ar.analyser(p, NOW)
    assert len(a["futures"]) == 1 and a["futures"][0]["stories"] == ["1.1"]
    assert "heure future au journal pour 1.1" in " ".join(ar.rapport(a).split())
    assert "Heure future au journal" in ar.rapport(a, detail=True)
    sans = ar.analyser(p, datetime(2026, 10, 20, 0, 0))
    assert sans["futures"] == [] and "heure future" not in ar.rapport(sans)


# ----------------------------------------------------------------------------- revue S1 : extrait réel anonymisé

PLAN_REEL = """## Sprint 1 — extrait

Au plus 3 stories en développement à la fois

| Vague | Stories en parallèle | Après |
|---|---|---|
| V14 | 4.9 ★ | — |
| V14b | 1.12 · 2.7 | suite du correct course, fusionnées avant 3.6 et 4.9 |
| V18 | 5.4 · 5.7 (mixte) · 6.3 | — |
| V20 | 6.4 · 7.4 | 6.4 ← 6.3 |

## Journal

- 2026-10-19 02:41 · 1.12 · contrôles · verts · 1cdca6a
- 2026-10-19 06:17 · 1.12 · fusion · PR #66 fusionnée · b90056e
- 2026-10-19 01:44 · 2.7 · contrôles · verts ; PR ouverte, fusion après 3.2 · f424965
- 2026-10-19 03:52 · 2.7 · fusion · PR #63 fusionnée · f6e3841
- 2026-10-19 11:52 · 4.9 · PR · #79 ouverte, file de fusion · 47ee04f
- 2026-10-19 12:05 · 4.9 · fusion · PR #79 fusionnée · 1a2b3c4
- 2026-10-19 16:01 · 5.4 · dev · lancé · 2dbb19d
- 2026-10-19 16:56 · 5.4 · second-avis · lancé (Haiku) · —
- 2026-10-19 16:33 · 6.3 · dev · lancé · 19a01bd
- 2026-10-19 16:55 · 6.3 · dev · fini · —
- 2026-10-19 17:11 · 6.3 · fusion master · 6.1 fusionnée sans conflit · aeb37a8
- 2026-10-19 17:11 · 6.3 · review · lancée (Opus) · aeb37a8
- 2026-10-19 17:17 · 6.3 · review · 2 medium corrigés · —
- 2026-10-19 17:42 · 6.3 · PR · #95 ouverte · —
- 2026-10-19 19:39 · 6.3 · CI · verte sur les 3 OS ; PR en conflit après les fusions · —
- 2026-10-19 19:39 · 6.3 · fusion master · conflit résolu ; poussé sur #95 · 7122bc2
- 2026-10-19 17:25 · 6.4 · dev · lancé · 7db423c
- 2026-10-19 18:21 · 6.4 · fusion 6.3 et master · conflit résolu · ff0ce9e
- 2026-10-19 18:21 · 6.4 · review · lancée (Opus) · ff0ce9e
- 2026-10-19 07:09 · 7.4 · fusion · refusée (PR #68 en conflit) ; master à fusionner dans la branche · —
- 2026-10-19 18:32 · 7.4 · fusion master · sans conflit · —
- 2026-10-19 17:37 · 5.7 · attente humaine · données du banc absentes · —
- 2026-10-19 19:31 · 5.7 · décision · Anaël : 5.7 reportée après le run · —
"""


def test_extrait_reel_fusion_master_v14b_decision_pr(tmp_path, monkeypatch):
    monkeypatch.setattr(ar, "commits_git", lambda _p: [])
    monkeypatch.setattr(ar, "heures_commit_lignes", lambda _p, _f: {})
    d = tmp_path / ar.DOSSIER
    d.mkdir(parents=True)
    statuts = {"4.9": "done", "1.12": "done", "2.7": "done", "5.4": "done", "5.7": "backlog",
               "6.3": "done", "6.4": "in-progress", "7.4": "in-progress"}
    (d / "sprint-status.yaml").write_text(
        "last_updated: 10-19-2026 19:56\ndevelopment_status:\n"
        + "".join(f"  {k.replace('.', '-')}-x: {v}\n" for k, v in statuts.items()), encoding="utf-8")
    (d / "run-autonome.md").write_text(PLAN_REEL, encoding="utf-8")
    a = ar.analyser(tmp_path, datetime(2026, 10, 19, 20, 0))
    S = a["stories"]
    assert len(S) == 8 and a["plan"]["ordre"] == ["V14", "V14b", "V18", "V20"]  # V14b lue, dans l'ordre
    assert S["1.12"]["deps"] == [] and S["2.7"]["deps"] == []  # « avant 3.6 et 4.9 » n'est pas une dépendance
    assert sorted(k for k, s in S.items() if s["etat"] == "fait") == ["1.12", "2.7", "4.9"]
    # « fusion master », « fusion 6.3 et master », « refusée » : mise à jour de branche, pas une fusion
    assert (S["6.3"]["etat"], S["6.3"]["pct"]) == ("en cours", 93) and "PR ouverte" in S["6.3"]["drapeaux"]
    assert (S["6.4"]["etat"], S["6.4"]["etape"], S["6.4"]["pct"]) == ("en cours", "review en cours", 75)
    assert S["7.4"]["etat"] == "en cours" and S["7.4"]["pct"] < 95
    # « second-avis · lancé » : second avis en cours (60 %), pas fini
    assert (S["5.4"]["etape"], S["5.4"]["pct"]) == ("second-avis en cours", 60)
    # décision récente sur une story pas lancée : retenue, jamais « prête mais pas lancée »
    assert "retenue" in S["5.7"]["drapeaux"] and not S["5.7"]["eligible"]
    assert "prête mais pas lancée" not in ar.rapport(a)
    # PR -> fusion : ouverture de la PR fusionnée (2.7 : « PR ouverte » dans les contrôles)
    ry = a["rythme"]
    assert ry["pr_fusion_echantillon"] == 2 and ry["pr_fusion_mediane_min"] == (13 + 128) / 2
    assert a["ecarts"] == []  # done sans fusion : pas un retard de sprint-status


def test_last_updated_iso_ou_illisible(tmp_path):
    f = tmp_path / "s.yaml"
    f.write_text("last_updated: '2026-10-19 19:56'\n", encoding="utf-8")
    assert ar.lire_maj(f) == datetime(2026, 10, 19, 19, 56)
    f.write_text("last_updated: hier\n", encoding="utf-8")
    assert ar.lire_maj(f) is None


@pytest.mark.skipif(shutil.which("git") is None, reason="git absent")
def test_heure_posterieure_au_commit_qui_ajoute_la_ligne(tmp_path, monkeypatch):
    p = mini(tmp_path, monkeypatch, {"1.1": "in-progress"}, [
        "- 2026-10-19 19:55 · 1.1 · dev · lancé · —", "- 2026-10-19 21:30 · 1.1 · dev · fini · —"])
    monkeypatch.undo()
    monkeypatch.setattr(ar, "commits_git", lambda _p: [])
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@t", "GIT_AUTHOR_DATE": "2026-10-19T20:00:00",
           "GIT_COMMITTER_DATE": "2026-10-19T20:00:00"}
    subprocess.run(["git", "init", "-q", str(p)], check=True, env=env)
    subprocess.run(["git", "-C", str(p), "add", "."], check=True, env=env)
    subprocess.run(["git", "-C", str(p), "commit", "-q", "-m", "chore: état du run"], check=True, env=env)
    a = ar.analyser(p, datetime(2026, 10, 20, 8, 0))  # 21:30 n'est plus « futur », mais postérieur au commit de 20:00
    assert [(f["t"].hour, f["commit_t"]) for f in a["futures"]] == [(21, datetime(2026, 10, 19, 20, 0))]
    assert "après le commit qui l'ajoute (2026-10-19 20:00)" in ar.rapport(a, detail=True)


# ----------------------------------------------------------------------------- 0.7.1 : stories reportées

JOURNAL_DEC = ["- 2026-10-19 08:00 · 1.1 · dev · lancé · —", "- 2026-10-19 09:00 · 1.1 · fusion · ok · —",
               "- 2026-10-19 09:30 · 1.2 · dev · lancé · —", "- 2026-10-19 09:40 · 1.2 · fusion · ok · —"]
STATUTS_DEC = {"1.1": "done", "1.2": "done", "1.3": "backlog", "1.4": "backlog"}


def test_decision_qui_reporte_sort_de_l_estimation(tmp_path, monkeypatch):
    j = JOURNAL_DEC + [("- 2026-10-19 10:00 · 1.3 · décision · Anaël : 1.3 reportée après le run ; prévenir Anaël "
                        "quand Ollama est libre · —")]
    a = ar.analyser(mini(tmp_path, monkeypatch, STATUTS_DEC, j), NOW)
    s = a["stories"]["1.3"]
    assert "retenue" in s["drapeaux"] and "reportée" in s["drapeaux"] and not s["eligible"]
    assert a["estimation"]["reste"] == 1  # seule 1.4 compte
    assert len(a["stories"]) == 4
    r = ar.rapport(a, detail=True)
    assert "1.3 retenue par décision du journal (reportée après le run)" in r
    assert "attend la fin d'une autre story" not in r
    assert "reportée, hors estimation" in r and "reportées hors estimation : 1.3" in r
    # décision déjà prise : pas de « décision à prendre », seulement la suite demandée, tronquée
    assert a["decisions"] == [] and "décision à prendre" not in r
    assert ("1.3 reportée après le run (décision prise), à faire ensuite : prévenir Anaël quand Ollama est libre"
            in " ".join(r.split()))


@pytest.mark.parametrize("texte", ["report · non lancé : attend 1.4", "report · déplacée en V3",
                                   "report · non reportée après le run", "décision · pas reportée hors run",
                                   "décision · vérifier l'écran après le run", "décision · attendre l'accord"])
def test_report_ou_decision_sans_sortie_du_run_reste_compte(tmp_path, monkeypatch, texte):
    j = JOURNAL_DEC + [f"- 2026-10-19 10:00 · 1.3 · {texte} · —"]
    a = ar.analyser(mini(tmp_path, monkeypatch, STATUTS_DEC, j), NOW)
    s = a["stories"]["1.3"]
    assert s["drapeaux"] == ["retenue"] and a["estimation"]["reste"] == 2
    etape = texte.split(" · ")[0]
    assert s["raison"] == f"{etape} du journal"
    r = " ".join(ar.rapport(a).split())
    assert f"1.3 retenue par {etape} du journal;" in r and "(reportée" not in r


@pytest.mark.parametrize("texte", ["report · hors run", "report · reportée au prochain run",
                                   "décision · 1.3 retirée du run", "report · report après la fin du run"])
def test_sortie_explicite_du_run(tmp_path, monkeypatch, texte):
    j = JOURNAL_DEC + [f"- 2026-10-19 10:00 · 1.3 · {texte} · —"]
    a = ar.analyser(mini(tmp_path, monkeypatch, STATUTS_DEC, j), NOW)
    assert "reportée" in a["stories"]["1.3"]["drapeaux"] and a["estimation"]["reste"] == 1


def test_relance_apres_report_redevient_normale(tmp_path, monkeypatch):
    j = JOURNAL_DEC + ["- 2026-10-19 10:00 · 1.3 · report · reportée après le run · —",
                       "- 2026-10-19 11:00 · 1.3 · dev · lancé · —"]
    a = ar.analyser(mini(tmp_path, monkeypatch, STATUTS_DEC, j, maj="10-19-2026 09:50"), NOW)
    s = a["stories"]["1.3"]
    assert s["etat"] == "en cours" and not ar.hors_run(s) and a["estimation"]["reste"] == 2


def test_dependante_d_une_reportee_sort_de_l_estimation(tmp_path, monkeypatch):
    statuts = dict(STATUTS_DEC, **{"1.5": "backlog", "1.6": "backlog"})
    j = JOURNAL_DEC + ["- 2026-10-19 10:00 · 1.3 · décision · 1.3 reportée après le run · —"]
    p = mini(tmp_path, monkeypatch, statuts, j)
    f = p / ar.DOSSIER / "run-autonome.md"
    f.write_text(f.read_text(encoding="utf-8").replace("| V3 | 1.4 | — |", "| V3 | 1.4 | 1.4 ← 1.3 |")
                 .replace("| V4 | 1.5 | — |", "| V4 | 1.5 | 1.5 ← 1.4 |"), encoding="utf-8")
    a = ar.analyser(p, NOW)
    S = a["stories"]
    assert S["1.4"]["raison"] == "bloquée par 1.3 reportée" and S["1.5"]["raison"] == "bloquée par 1.3 reportée"
    assert not ar.hors_run(S["1.6"]) and "bloquée" not in S["1.4"]["drapeaux"]
    assert a["estimation"]["reste"] == 1 and "1.4" not in a["estimation"]["chemin"]
    r = ar.rapport(a, detail=True)
    assert "1.4 bloquée par 1.3 reportée (hors estimation)" in " ".join(r.split())
    assert "Hors estimation, en attente d'une story reportée : 1.4 (bloquée par 1.3 reportée)" in r


# ----------------------------------------------------------------------------- 0.7.3 : suivi incomplet, lettres, titre d'epic

def test_identifiants_a_suffixe_lettre():
    assert ar.ID.findall("17.5a · 17.5b · 17.5 · 17.1b, v0.3.0 et 3.2.") == ["17.5a", "17.5b", "17.5", "17.1b", "3.2"]
    assert ar.ids_statut({"17-5a-x": "done", "17-5-y": "backlog", "17-1b-z": "done"}) == {
        "17.5a": "done", "17.5": "backlog", "17.1b": "done"}
    assert sorted(["17.5b", "17.10", "17.5", "17.5a"], key=ar.cle_id) == ["17.5", "17.5a", "17.5b", "17.10"]
    p = ar.lire_plan("| Vague | Stories en parallèle | Après |\n|---|---|---|\n| V0 | 17.1 ★ | |\n"
                     "| V1 | 17.4 · 17.5a | 17.4 ← 17.1 |\n| V2 | 17.5b · 17.1b | 17.5b ← 17.4 ; 17.1b ← 17.4 |\n")
    assert p["vagues"]["V2"] == ["17.5b", "17.1b"] and p["deps"]["17.5b"] == {"17.4"} and p["pivot"] == {"17.1"}
    e = ar.lire_journal("## Journal\n\n- 2026-10-21 10:00 · 17.5b · fusion · squash · abc1234\n")
    assert e[0]["stories"] == ["17.5b"]


def run_lettres(tmp_path, monkeypatch, perimetre, journal_extra=(), statuts=None, titre="# Run : sujet (epic 17)"):
    monkeypatch.setattr(ar, "commits_git", lambda _p: [])
    monkeypatch.setattr(ar, "heures_commit_lignes", lambda _p, _f: {})
    d = tmp_path / ar.DOSSIER
    d.mkdir(parents=True)
    statuts = statuts or {"17-1-a": "done", "17-1b-b": "done", "17-5a-c": "done", "17-5b-d": "done"}
    (d / "sprint-status.yaml").write_text("last_updated: 10-21-2026 10:00\ndevelopment_status:\n" + "\n".join(
        f"  {k}: {v}" for k, v in statuts.items()) + "\n", encoding="utf-8")
    tab = "\n".join(f"| V{i} | {s} | |" for i, s in enumerate(perimetre))
    lignes = [f"- 2026-10-21 {9 + i}:00 · {s} · fusion · squash · —" for i, s in enumerate(perimetre)]
    (d / "run-autonome.md").write_text(
        f"{titre}\n\n## Sprint 1\n\n| Vague | Stories en parallèle | Après |\n|---|---|---|\n{tab}\n\n## Journal\n\n"
        + "\n".join(lignes + list(journal_extra)) + "\n", encoding="utf-8")
    return tmp_path


def test_stories_a_lettre_comptees_une_par_une(tmp_path, monkeypatch):
    p = run_lettres(tmp_path, monkeypatch, ["17.1", "17.1b", "17.5a", "17.5b"])
    a = ar.analyser(p, datetime(2026, 10, 21, 20, 0))
    assert list(a["stories"]) == ["17.1", "17.1b", "17.5a", "17.5b"]
    assert all(s["etat"] == "fait" for s in a["stories"].values()) and a["hors_suivi"] == []
    r = ar.rapport(a)
    assert "4 / 4 stories" in r and "Tous les développements prévus sont terminés" in r and "🟢" in r


def test_suivi_incomplet_journal_hors_perimetre(tmp_path, monkeypatch):
    extra = ["- 2026-10-21 14:00 · 17.4 · dev · lancé · —", "- 2026-10-21 15:00 · 17.6 · dev · fini · —",
             "- 2026-10-21 15:30 · 16.2 · dev · lancé · —"]
    p = run_lettres(tmp_path, monkeypatch, ["17.1"], extra, {"17-1-a": "done"})
    f = p / ar.DOSSIER / "run-autonome.md"
    f.write_text(f.read_text(encoding="utf-8").replace("## Sprint 1", "| Hors run | Epics 16 à 16 | x |\n\n## Sprint 1"),
                 encoding="utf-8")
    a = ar.analyser(p, datetime(2026, 10, 21, 20, 0))
    assert a["hors_suivi"] == ["17.4", "17.6"]  # 16.2 : epic déclaré hors run
    r = " ".join(ar.rapport(a).split())
    assert "le journal cite 17.4, 17.6 hors du périmètre et de sprint-status : périmètre ou sprint-status à mettre à jour" in r
    assert "Tous les développements prévus sont terminés" not in r and a["meteo"]["emoji"] == "🟡"
    # présentes dans sprint-status.yaml : le suivi est complet
    p2 = run_lettres(tmp_path / "b", monkeypatch, ["17.1"], extra, {"17-1-a": "done", "17-4-b": "done", "17-6-c": "done", "16-2-d": "done"})
    assert ar.analyser(p2, datetime(2026, 10, 21, 20, 0))["hors_suivi"] == []


def test_vieilles_lignes_hors_perimetre_ignorees(tmp_path, monkeypatch):
    extra = ["- 2026-10-10 14:00 · 5.4 · dev · lancé · —"]
    p = run_lettres(tmp_path, monkeypatch, ["17.1"], ["- 2026-10-21 18:00 · 17.1 · CI · verte · —"] + extra,
                    {"17-1-a": "done"})
    assert ar.analyser(p, datetime(2026, 10, 21, 20, 0))["hors_suivi"] == []


def test_titre_d_epic_absent_sans_parentheses(tmp_path, monkeypatch):
    p = run_lettres(tmp_path, monkeypatch, ["17.1"], statuts={"17-1-a": "done"}, titre="# Run sans numéro d'epic")
    r = ar.rapport(ar.analyser(p, datetime(2026, 10, 21, 20, 0)))
    assert "terminé : epic 17." in " ".join(r.split()) and "()" not in r
    p2 = run_lettres(tmp_path / "b", monkeypatch, ["17.1"], statuts={"17-1-a": "done"},
                     titre="# Run autonome du 21 octobre : modèle distant et hybride (epic 17)")
    r2 = " ".join(ar.rapport(ar.analyser(p2, datetime(2026, 10, 21, 20, 0))).split())
    assert "terminé : epic 17 (modèle distant et hybride)." in r2


def test_etape_menage_reconnue():
    assert ar.normaliser_etape("ménage") == "ménage" and ar.normaliser_etape("Menage") == "ménage"
    evts = ar.lire_journal("## Journal\n\n- 2026-10-27 12:00 · run · ménage · 3 worktrees retirés, 0 verrous levés · —\n")
    assert len(evts) == 1 and evts[0]["etape"] == "ménage" and evts[0]["stories"] == []


JOURNAL_FINI = ["- 2026-10-19 08:00 · 1.1 · dev · lancé · —", "- 2026-10-19 09:00 · 1.1 · fusion · ok · —"]
MENAGE = "- 2026-10-19 21:00 · run · ménage · 2 worktrees retirés, 1 verrous levés, 4 branches locales, 0 distantes supprimées · —"


def test_menage_sans_effet_sur_stories_et_estimation(tmp_path, monkeypatch):
    sans = ar.analyser(mini(tmp_path / "a", monkeypatch, {"1.1": "done", "1.2": "backlog"}, JOURNAL_FINI), NOW)
    avec = ar.analyser(mini(tmp_path / "b", monkeypatch, {"1.1": "done", "1.2": "backlog"}, JOURNAL_FINI + [MENAGE]), NOW)
    assert list(avec["stories"]) == ["1.1", "1.2"] and avec["hors_suivi"] == []
    assert avec["estimation"] == sans["estimation"] and avec["rythme"] == sans["rythme"]
    assert {k: s["etat"] for k, s in avec["stories"].items()} == {"1.1": "fait", "1.2": "à faire"}


def test_puce_menage_fait(tmp_path, monkeypatch):
    a = ar.analyser(mini(tmp_path, monkeypatch, {"1.1": "done"}, JOURNAL_FINI + [MENAGE]), NOW)
    r = " ".join(ar.rapport(a, detail=True).split())
    assert ("Ménage de clôture fait le 2026-10-19 21:00 : 2 worktrees retirés, 1 verrous levés, 4 branches locales, "
            "0 distantes supprimées.") in r
    assert "Ménage de clôture à faire" not in r and "Ménage de clôture fait le 2026-10-19 21:00." in r


def test_puce_menage_a_faire_seulement_quand_tout_est_termine(tmp_path, monkeypatch):
    fini = " ".join(ar.rapport(ar.analyser(mini(tmp_path / "a", monkeypatch, {"1.1": "done"}, JOURNAL_FINI), NOW)).split())
    assert "Tous les développements prévus sont terminés" in fini
    assert "Ménage de clôture à faire : `menage_run.py` (commande ou skill `menage-run`) en simulation, puis `--appliquer`." in fini
    enc = " ".join(ar.rapport(ar.analyser(mini(tmp_path / "b", monkeypatch, {"1.1": "done", "1.2": "backlog"},
                                               JOURNAL_FINI), NOW)).split())
    assert "Ménage de clôture" not in enc


# ----------------------------------------------------------------------------- run hors epics

HORS_EPICS = Path(__file__).parent / "fixtures" / "avancement-hors-epics"


@pytest.fixture()
def projet_hors_epics(tmp_path, monkeypatch):
    monkeypatch.setattr(ar, "commits_git", lambda _p: [])
    monkeypatch.setattr(ar, "heures_commit_lignes", lambda _p, _f: {})
    cible = tmp_path / ar.DOSSIER
    cible.mkdir(parents=True)
    for f in HORS_EPICS.glob("*.*"):
        shutil.copy(f, cible / f.name)
    return tmp_path


def test_ids_alphanumeriques_sans_faux_positifs():
    assert ar.ID.findall("C1 · O4a · E1b · S3 · 3.2") == ["C1", "O4a", "E1b", "S3", "3.2"]
    assert ar.ID.findall("v14 #C1 m1 a1b2c3d 10:30 abcdef1 PR12ab") == []
    assert ar.ids_perimetre("Stories C1 à C3, O1, O4a") == ["C1", "C2", "C3", "O1", "O4a"]
    assert sorted(["C10", "O4a", "12.3", "C2", "2.1", "O4"], key=ar.cle_id) == ["2.1", "12.3", "C2", "C10", "O4", "O4a"]


def test_plan_hors_epics(projet_hors_epics):
    plan = ar.lire_plan((HORS_EPICS / "run-autonome.md").read_text(encoding="utf-8"))
    assert plan["vagues"]["V0"] == ["C1", "C2"] and plan["vagues"]["V1"] == ["O1", "O4a"]
    assert plan["perimetre"] == ["C1", "C2", "C3", "O1", "O4a"] and "—" not in plan["vagues"]
    assert plan["deps"]["C1"] == {"C2"} and plan["deps"]["C3"] == {"O1", "O4a"}  # V0 et M1 ne sont pas des stories
    assert plan["pivot"] == {"C2"} and plan["type"]["C3"] == "mixte" and plan["parallelisme"] == 2
    assert plan["titres"] == {"C1": "Correctif du filtre", "C2": "Expérience d'entraînement"}


def test_perimetre_sans_vagues():
    plan = ar.lire_plan("| Périmètre | Epics | Note |\n|---|---|---|\n| Dans le run | Stories C1 à C2, S3 | x |\n")
    assert plan["vagues"]["—"] == ["C1", "C2", "S3"] and plan["deps"]["S3"] == set()


def test_journal_hors_epics_seul(projet_hors_epics):
    a = ar.analyser(projet_hors_epics, datetime(2026, 10, 20, 10, 0))
    S = a["stories"]
    assert set(S) == {"C1", "C2", "C3", "O1", "O4a"}
    assert S["C1"]["etat"] == "fait" and S["C1"]["pct"] == 100
    assert S["C2"]["etat"] == "en cours" and S["C2"]["etape"] == "dev en cours"
    assert S["O1"]["etape"] == "second-avis en cours" and S["O1"]["pct"] == 60
    assert "bloquée" in S["O4a"]["drapeaux"] and S["C3"]["etat"] == "à faire"
    assert a["noms"]["stories"]["C1"] == "Correctif du filtre" and a["noms"]["stories"]["O1"] == "O1"
    assert ar.agregat(list(S.values()))[0] == 1  # 1 terminée sur 5, pas « 1/1 »


def test_rapport_hors_epics(projet_hors_epics):
    texte = ar.rapport(ar.analyser(projet_hors_epics, datetime(2026, 10, 20, 10, 0)))
    assert "1 / 5 stories terminées" in texte and "## Détail par story" in texte
    assert "| C1 | Correctif du filtre | ✅ | 100 % |" in texte and "Par epic" not in texte


def test_perimetre_ignore_les_notes_et_developpe_les_plages():
    assert ar.ids_perimetre("Stories C1 à C2 (hors M1, GPU6)") == ["C1", "C2"]
    assert ar.ids_perimetre("Stories 1.1 à 1.3, O4a à O4c") == ["1.1", "1.2", "1.3", "O4a", "O4b", "O4c"]
    assert ar.ids_perimetre("Stories O4a à O5b") == ["O4a", "O5b"]  # suffixes sur numéros différents : extrémités
    assert ar.ID.findall("e2e E2E tests e2e") == []


def test_hors_run_alphanumerique():
    plan = ar.lire_plan("| Dans le run | Stories C1 | x |\n| Hors run | Stories C5 à C7 | y |\n")
    assert plan["hors_run"] == {"C5", "C6", "C7"}


def _journal(tmp_path, monkeypatch, lignes):
    monkeypatch.setattr(ar, "commits_git", lambda _p: [])
    monkeypatch.setattr(ar, "heures_commit_lignes", lambda _p, _f: {})
    d = tmp_path / ar.DOSSIER
    d.mkdir(parents=True)
    (d / "sprint-status.yaml").write_text("last_updated: 10-20-2026 07:00\ndevelopment_status:\n  epic-1: in-progress\n",
                                          encoding="utf-8")
    (d / "run-autonome.md").write_text(
        "| Dans le run | Stories C1 à C2 | x |\n\n## Journal\n\n" + "\n".join(lignes) + "\n", encoding="utf-8")
    return ar.analyser(tmp_path, datetime(2026, 10, 20, 12, 0))["stories"]


def test_hors_epics_bloquee_seule_reste_a_faire(tmp_path, monkeypatch):
    S = _journal(tmp_path, monkeypatch, ["- 2026-10-20 09:50 · C1 · blocked · attend le GPU · abc1234"])
    assert S["C1"]["etat"] == "à faire" and "bloquée" in S["C1"]["drapeaux"]


def test_decision_ne_marque_pas_reprise_et_sortie_apres_dev_lance(tmp_path, monkeypatch):
    S = _journal(tmp_path, monkeypatch, [
        "- 2026-10-20 09:00 · C1 · dev · lancé · abc1234",
        "- 2026-10-20 09:30 · C1 · décision · Anaël : story reprise plus tard, hors du run · abc1234",
        "- 2026-10-20 09:40 · C2 · décision · Anaël tranche le choix · abc1234"])
    assert "reprise" not in S["C1"]["drapeaux"] and "reprise" not in S["C2"]["drapeaux"]
    assert "reportée" in S["C1"]["drapeaux"]


# ----------------------------------------------------------------------------- 0.21.1 : clôture, done sans fusion

def test_cloture_compte_comme_terminee(tmp_path, monkeypatch):
    assert ar.normaliser_etape("clôture") == "clôture" and ar.normaliser_etape("Cloture") == "clôture"
    p = mini(tmp_path, monkeypatch, {"0.0": "done", "1.1": "done"}, [
        "- 2026-10-19 08:00 · 0.0 · clôture · poussée sur main à la création du dépôt · abc1234",
        "- 2026-10-19 09:00 · 1.1 · dev · lancé · —",
        "- 2026-10-19 10:00 · 1.1 · clôture · terminée sans PR (doublon) · abc1235"])
    a = ar.analyser(p, NOW)
    S = a["stories"]
    assert (S["0.0"]["etat"], S["0.0"]["pct"]) == ("fait", 100) and S["0.0"]["drapeaux"] == []
    assert S["1.1"]["etat"] == "fait" and S["1.1"]["fini"] == datetime(2026, 10, 19, 10, 0)
    r = " ".join(ar.rapport(a).split())
    assert "2 / 2 stories" in r and "sans fusion journalisée" not in r and "🟢" in r


def test_cloture_suit_une_story_hors_epics_absente_de_sprint_status(tmp_path, monkeypatch):
    S = _journal(tmp_path, monkeypatch, ["- 2026-10-20 09:00 · C1 · dev · lancé · —",
                                         "- 2026-10-20 09:30 · C1 · clôture · terminée sans PR · abc1234"])
    assert S["C1"]["etat"] == "fait" and S["C2"]["etat"] == "à faire"


def test_done_sans_fusion_repli_avec_alerte(tmp_path, monkeypatch):
    p = mini(tmp_path, monkeypatch, {"0.0": "done", "3.6": "done", "3.7": "backlog"}, [
        "- 2026-10-19 08:00 · 0.0 · dev · fini · poussée sur main · abc1234",
        "- 2026-10-19 09:00 · 3.6 · dev · lancé · —",
        "- 2026-10-19 10:00 · 3.6 · review · finie · —"])
    a = ar.analyser(p, NOW)
    S = a["stories"]
    assert [S[k]["etat"] for k in ("0.0", "3.6", "3.7")] == ["fait", "fait", "à faire"]
    assert "sans fusion journalisée" in S["3.6"]["drapeaux"] and "fusion attendue" not in S["3.6"]["drapeaux"]
    assert a["estimation"]["reste"] == 1 and a["meteo"]["emoji"] == "🟢"
    r = " ".join(ar.rapport(a).split())
    assert ("0.0, 3.6 terminées sans fusion journalisée (`done` dans sprint-status) : ajouter au journal une ligne "
            "`fusion` ou `clôture`.") in r
    assert "2 / 3 stories terminées" in r and "en attente de fusion" not in r


def test_done_sans_fusion_singulier(tmp_path, monkeypatch):
    p = mini(tmp_path, monkeypatch, {"3.6": "done"}, ["- 2026-10-19 10:00 · 3.6 · review · finie · —"])
    r = " ".join(ar.rapport(ar.analyser(p, NOW)).split())
    assert "3.6 terminée sans fusion journalisée (`done` dans sprint-status)" in r and "terminées sans" not in r


def test_pas_d_alerte_avec_une_fusion(tmp_path, monkeypatch):
    p = mini(tmp_path, monkeypatch, {"3.6": "done"}, ["- 2026-10-19 09:00 · 3.6 · review · finie · —",
                                                      "- 2026-10-19 10:00 · 3.6 · fusion · PR #12 fusionnée · abc1234"])
    a = ar.analyser(p, NOW)
    assert a["stories"]["3.6"]["drapeaux"] == [] and "sans fusion journalisée" not in ar.rapport(a)


def test_done_bloquee_en_dernier_reste_en_cours(tmp_path, monkeypatch):
    p = mini(tmp_path, monkeypatch, {"3.6": "done"}, ["- 2026-10-19 09:00 · 3.6 · review · finie · —",
                                                      "- 2026-10-19 10:00 · 3.6 · blocked · CI cassée · —"])
    a = ar.analyser(p, NOW)
    s = a["stories"]["3.6"]
    assert s["etat"] == "en cours" and "bloquée" in s["drapeaux"] and "sans fusion journalisée" not in s["drapeaux"]
    assert a["meteo"]["emoji"] == "🔴"


def test_epic_dont_la_seule_non_fusionnee_est_done_est_terminee(tmp_path, monkeypatch):
    p = mini(tmp_path, monkeypatch, {"0.0": "done", "0.1": "done", "1.1": "backlog"}, [
        "- 2026-10-19 08:00 · 0.0 · dev · fini · poussée sur main · —",
        "- 2026-10-19 09:00 · 0.1 · fusion · PR #2 fusionnée · abc1234"])
    a = ar.analyser(p, NOW)
    r = ar.rapport(a)
    assert "terminé : epic 0." in " ".join(r.split())
    ligne = next(l for l in r.splitlines() if l.startswith("| 0 |"))
    assert ligne.endswith("| 2 | 0 | 0 | ✅ |") and "100 %" in ligne


def test_derniere_etape_fait_foi_fusion_puis_dev_lance(tmp_path, monkeypatch):
    p = mini(tmp_path, monkeypatch, {"2.1": "done"}, [
        "- 2026-10-19 09:00 · 2.1 · fusion · PR #5 fusionnée · abc1234",
        "- 2026-10-19 11:00 · 2.1 · dev · lancé · correctif après fusion · —"])
    a = ar.analyser(p, NOW)
    s = a["stories"]["2.1"]
    assert (s["etat"], s["etape"], s["pct"]) == ("en cours", "dev en cours", 30) and "reprise" in s["drapeaux"]
    assert a["meteo"]["emoji"] == "🟡"


# ----------------------------------------------------------------------------- 0.21.1 : revue, passe 1

def test_perimetre_sauf_exclut_et_hors_run_sans_mot_stories():
    assert ar.ids_perimetre("Stories C1 à C3 (sauf C2), O1 (note O9)") == ["C1", "C3", "O1"]
    plan = ar.lire_plan("| Dans le run | Stories C1 à C4 (sauf C2, C3) | x |\n| Hors run | C5 à C7 | plus tard |\n")
    assert plan["perimetre"] == ["C1", "C4"] and plan["hors_run"] == {"C5", "C6", "C7"}


def test_cloture_puis_dev_lance_est_une_reprise(tmp_path, monkeypatch):
    S = _journal(tmp_path, monkeypatch, ["- 2026-10-20 09:00 · C1 · clôture · terminée sans PR · abc1234",
                                         "- 2026-10-20 10:00 · C1 · dev · lancé · correctif · —"])
    assert (S["C1"]["etat"], S["C1"]["pct"]) == ("en cours", 30) and "reprise" in S["C1"]["drapeaux"]


def test_done_sans_fusion_en_vol_ci_rouge_ou_pr_ouverte(tmp_path, monkeypatch):
    p = mini(tmp_path, monkeypatch, {"3.6": "done", "3.7": "done"}, [
        "- 2026-10-19 09:00 · 3.6 · review · finie · —",
        "- 2026-10-19 09:30 · 3.6 · CI · rouge · abc1234",
        "- 2026-10-19 09:00 · 3.7 · review · finie · —",
        "- 2026-10-19 09:40 · 3.7 · PR · #12 ouverte · abc1235"])
    S = ar.analyser(p, NOW)["stories"]
    for k in ("3.6", "3.7"):
        assert S[k]["etat"] == "en cours" and "sans fusion journalisée" not in S[k]["drapeaux"]
    assert "CI rouge" in S["3.6"]["drapeaux"] and "PR ouverte" in S["3.7"]["drapeaux"]


def test_story_numerique_absente_de_sprint_status_suit_le_journal(tmp_path, monkeypatch):
    # fusion antérieure à last_updated : avant, 2.1 restait « à faire » faute de statut
    p = mini(tmp_path, monkeypatch, {"2.1": "done", "2.2": "backlog"},
             ["- 2026-10-19 09:00 · 2.1 · fusion · PR #5 fusionnée · abc1234"])
    f = p / ar.DOSSIER / "sprint-status.yaml"
    f.write_text("last_updated: 10-19-2026 10:00\ndevelopment_status:\n  2-2-x: backlog\n", encoding="utf-8")
    S = ar.analyser(p, NOW)["stories"]
    assert S["2.1"]["etat"] == "fait" and S["2.2"]["etat"] == "à faire"


# --- vagues de même nom d'un sprint à l'autre ---

FIXTURES_SPRINTS = Path(__file__).parent / "fixtures" / "avancement-sprints"
ATTENDU = Path(__file__).parent / "fixtures" / "avancement-attendu"
LIGNE_V0_S2 = "| V0 | 2.1 · 2.2 | Epics 1 à 1 |"


def projet_sprints(tmp_path, monkeypatch, remplace=None):
    monkeypatch.setattr(ar, "commits_git", lambda _p: [])
    monkeypatch.setattr(ar, "heures_commit_lignes", lambda _p, _f: {})
    d = tmp_path / "projet"
    cible = d / ar.DOSSIER
    cible.mkdir(parents=True)
    texte = (FIXTURES_SPRINTS / "run-autonome.md").read_text(encoding="utf-8")
    for avant, apres in (remplace or {}).items():
        assert avant in texte
        texte = texte.replace(avant, apres)
    (cible / "run-autonome.md").write_text(texte, encoding="utf-8")
    shutil.copy(FIXTURES_SPRINTS / "sprint-status.yaml", cible)
    plan_dir = d / "_bmad-output" / "planning-artifacts"
    plan_dir.mkdir(parents=True)
    shutil.copy(FIXTURES_SPRINTS / "epics.md", plan_dir / "epics.md")
    return d


def test_vagues_repetees_qualifiees_par_sprint(tmp_path, monkeypatch, capsys):
    p = projet_sprints(tmp_path, monkeypatch)
    plan = ar.lire_plan((p / ar.DOSSIER / "run-autonome.md").read_text(encoding="utf-8"))
    assert plan["ordre"] == ["Sprint 1 · V0", "Sprint 1 · V1", "Sprint 2 · V0", "Sprint 2 · V1"]
    assert plan["vagues"]["Sprint 2 · V0"] == ["2.1", "2.2"] and plan["multi_vagues"] == {}
    assert plan["deps"]["2.1"] == {"1.1", "1.2", "1.3"} and plan["deps"]["2.3"] == {"2.1", "2.2"}
    assert plan["deps"]["1.3"] == {"1.1", "1.2"}
    a = ar.analyser(p, NOW)
    assert list(a["stories"]) == ["1.1", "1.2", "1.3", "2.1", "2.2", "2.3"]
    assert a["stories"]["2.2"]["vague"] == "Sprint 2 · V0"
    assert sum(s["etat"] == "fait" for s in a["stories"].values()) == 2
    assert ar.main([str(p), "--stories", "--detail", "--maintenant", "2026-10-19 22:00"]) == 0
    sortie = capsys.readouterr().out
    assert "2 / 6 stories terminées" in sortie and "33 %" in sortie
    assert "| Sprint 2 · V0 |" in sortie and "| V0 |" not in sortie
    assert sortie.count("| 2.1 |") == 1 and sortie.count("| 1.1 |") == 1  # une ligne par story, sans doublon


def test_nom_epic_avec_tiret_long_ou_court(tmp_path, monkeypatch):
    p = projet_sprints(tmp_path, monkeypatch)
    n = ar.lire_titres(p, ar.lire_statuts(p / ar.DOSSIER / "sprint-status.yaml"))
    assert n["epics"] == {1: "Installer et lancer", 2: "Taper du git"}
    assert n["stories"]["1.1"] == "Installer" and n["stories"]["2.1"] == "Taper"
    assert ar.main([str(p), "--detail", "--maintenant", "2026-10-19 22:00"]) == 0


def test_nom_epic_rempli_dans_le_tableau_par_epic(tmp_path, monkeypatch):
    p = projet_sprints(tmp_path, monkeypatch)
    rapport = ar.rapport(ar.analyser(p, NOW), detail=True)
    assert "| 1 | Installer et lancer |" in rapport and "| 2 | Taper du git |" in rapport


def test_story_dans_deux_vagues_comptee_une_fois_avec_alerte(tmp_path, monkeypatch):
    p = projet_sprints(tmp_path, monkeypatch, {LIGNE_V0_S2: "| V0 | 2.1 · 2.2 · 1.1 | Epics 1 à 1 |"})
    a = ar.analyser(p, NOW)
    assert list(a["stories"]) == ["1.1", "1.2", "1.3", "2.1", "2.2", "2.3"]
    assert a["stories"]["1.1"]["vague"] == "Sprint 1 · V0"
    assert a["plan"]["multi_vagues"] == {"1.1": ["Sprint 1 · V0", "Sprint 2 · V0"]}
    detail = " ".join(ar.rapport(a, detail=True).split())
    assert "- 1.1 figure dans plusieurs vagues (Sprint 1 · V0, Sprint 2 · V0) : comptée une fois." in detail
    assert "1.1 listée dans plusieurs vagues (comptée une fois)" in " ".join(ar.rapport(a).split())


def test_vague_en_double_sans_titre_de_sprint_suffixee():
    texte = "\n".join(["| V0 | 1.1 | |", "| V0 | 1.2 | |", "| V0 | 1.3 | |"])
    plan = ar.lire_plan(texte)
    assert plan["ordre"] == ["V0", "V0 (2)", "V0 (3)"] and plan["vagues"]["V0 (3)"] == ["1.3"]


def test_vagues_uniques_gardent_leur_nom_brut():
    plan = ar.lire_plan("## Sprint 1\n| V0 | 1.1 | |\n## Sprint 2\n| V1 | 2.1 | |\n")
    assert plan["ordre"] == ["V0", "V1"]


@pytest.mark.parametrize("nom,args", [("synthese", []), ("detail", ["--detail"]), ("stories", ["--stories"])])
def test_vagues_continues_sortie_identique_a_la_0_24_0(tmp_path, monkeypatch, capsys, nom, args):
    monkeypatch.setattr(ar, "commits_git", lambda _p: commits_exemple())
    monkeypatch.setattr(ar, "heures_commit_lignes", lambda _p, _f: {})
    d = tmp_path / "projet"
    cible = d / ar.DOSSIER
    cible.mkdir(parents=True)
    for f in FIXTURES.glob("*.*"):
        if f.name not in ("epics-titres.md", "commits.txt"):
            shutil.copy(f, cible / f.name)
    plan_dir = d / "_bmad-output" / "planning-artifacts"
    plan_dir.mkdir(parents=True)
    shutil.copy(FIXTURES / "epics-titres.md", plan_dir / "epics.md")
    assert ar.main([str(d), *args, "--maintenant", "2026-10-18 20:30"]) == 0
    assert capsys.readouterr().out == (ATTENDU / f"{nom}.md").read_text(encoding="utf-8")


def test_trois_sprints_repartant_de_v0_chaque_story_comptee_une_fois(tmp_path, monkeypatch):
    sprint3 = ("| V1 | 2.3 | 2.3 ← 2.1, 2.2 |\n\n## Sprint 3 — Finition\n\n### Vagues\n\n"
               "| Vague | Stories en parallèle | Après |\n|---|---|---|\n| V0 | 3.1 · 3.2 | Epics 2 à 2 |\n")
    p = projet_sprints(tmp_path, monkeypatch, {"| V1 | 2.3 | 2.3 ← 2.1, 2.2 |\n": sprint3})
    plan = ar.lire_plan((p / ar.DOSSIER / "run-autonome.md").read_text(encoding="utf-8"))
    assert plan["ordre"] == ["Sprint 1 · V0", "Sprint 1 · V1", "Sprint 2 · V0", "Sprint 2 · V1", "Sprint 3 · V0"]
    assert plan["vagues"]["Sprint 3 · V0"] == ["3.1", "3.2"] and plan["sprint"]["3.1"] == "Sprint 3"
    a = ar.analyser(p, NOW)
    assert list(a["stories"]) == ["1.1", "1.2", "1.3", "2.1", "2.2", "2.3", "3.1", "3.2"]
    assert "2 / 8 stories terminées" in ar.rapport(a)


def test_sous_titre_entre_sprint_et_table_ne_quitte_pas_le_sprint():
    texte = "## Sprint 1 — A\n### Vagues\n| V0 | 1.1 | |\n## Sprint 2 — B\n### Vagues\n| V0 | 2.1 | |\n## Journal\n"
    plan = ar.lire_plan(texte)
    assert plan["ordre"] == ["Sprint 1 · V0", "Sprint 2 · V0"]
    assert plan["sprint"] == {"1.1": "Sprint 1", "2.1": "Sprint 2"}


def test_accord_pluriel_stories_dans_plusieurs_vagues(tmp_path, monkeypatch):
    p = projet_sprints(tmp_path, monkeypatch, {LIGNE_V0_S2: "| V0 | 2.1 · 2.2 · 1.1 · 1.2 | Epics 1 à 1 |"})
    synthese = " ".join(ar.rapport(ar.analyser(p, NOW)).split())
    assert "1.1, 1.2 listées dans plusieurs vagues (comptées une fois)" in synthese

# ----------------------------------------------------------------------------- ids à préfixe lettres et numéro pointé

PLAN_PALIER = """# Run palier

## Périmètre

| Périmètre | Epics | Note |
|---|---|---|
| Dans le run | Stories P1.0 à P1.3 | |

## Sprint 1 — Palier 1

| Vague | Stories en parallèle | Après |
|---|---|---|
| V0 | P1.0 | — |
| V1 | P1.1 ★ · P1.2 · P1.3 | P1.1 ← V0 ; P1.2 ← P1.1 |

- **P1.0** squelette : chemins et couches

## Journal

- 2026-12-08 08:00 · P1.0 · dev · lancé · aaaaaaa
- 2026-12-08 08:30 · P1.0 · fusion · #22 MERGED · bbbbbbb
- 2026-12-08 08:34 · P1.1 · dev · lancé · ccccccc
- 2026-12-08 09:00 · P1.1 · fusion · #21 MERGED · ddddddd
"""

SPRINT_PALIER = """development_status:
  palier-1: in-progress
  p1-0-squelette-chemins-et-couches: done
  p1-1-identifiants-et-schemas: done
  p1-2-cadrage: in-progress
  p1-3-stockage: backlog
  p1-10-suite: backlog
  8-3-ancienne-forme: done
  e12-hors-epic: backlog
  epic-9: done
"""


def test_ids_prefixe_pointe_regex():
    assert ar.ID.findall("P1.1 ★ · P1.0 · C1 · 3.2a · P1.10b · v0.7.0 · 08:34 · #104 · E12") == [
        "P1.1", "P1.0", "C1", "3.2a", "P1.10b", "E12"]
    assert ar.ID.findall("P1") == ["P1"]
    assert ar.ID.findall("src/P1.0/x") == []


def test_ids_prefixe_pointe_sprint_status_et_titres():
    st = ar.ids_statut({"palier-1": "in-progress", "p1-0-squelette-chemins": "done", "p1-10-suite": "backlog",
                        "8-3-ancienne-forme": "done", "e12-hors-epic": "backlog", "epic-9": "done"})
    assert st["P1.0"] == "done" and st["P1.10"] == "backlog"
    assert st["8.3"] == "done" and st["E12"] == "backlog"
    assert "P1" not in st and "P1.1" not in st and len(st) == 4


def test_ids_prefixe_pointe_tri():
    ids = ["P1.10", "P1.2", "P1.0", "P1.9", "C1", "3.2"]
    assert sorted(ids, key=ar.cle_id) == ["3.2", "C1", "P1.0", "P1.2", "P1.9", "P1.10"]


def test_ids_prefixe_pointe_plan():
    plan = ar.lire_plan(PLAN_PALIER)
    assert plan["vagues"]["V1"] == ["P1.1", "P1.2", "P1.3"]
    assert plan["pivot"] == {"P1.1"}
    assert plan["titres"]["P1.0"] == "squelette : chemins et couches"
    assert plan["deps"]["P1.2"] == {"P1.1"}


def test_ids_prefixe_pointe_analyse(tmp_path, monkeypatch):
    monkeypatch.setattr(ar, "commits_git", lambda _p: [])
    monkeypatch.setattr(ar, "heures_commit_lignes", lambda _p, _f: {})
    cible = tmp_path / ar.DOSSIER
    cible.mkdir(parents=True)
    (cible / "run-autonome.md").write_text(PLAN_PALIER, encoding="utf-8")
    (cible / "sprint-status.yaml").write_text(
        SPRINT_PALIER.replace("  p1-10-suite: backlog\n", "").replace("  8-3-ancienne-forme: done\n", "")
        .replace("  e12-hors-epic: backlog\n", ""), encoding="utf-8")
    a = ar.analyser(tmp_path, datetime(2026, 12, 8, 12, 0))
    S = a["stories"]
    assert sorted(S, key=ar.cle_id) == ["P1.0", "P1.1", "P1.2", "P1.3"]
    assert {k for k, s in S.items() if s["etat"] == "fait"} == {"P1.0", "P1.1"}
    assert ar.lire_titres(tmp_path, {"p1-0-squelette-chemins-et-couches": "done"})["stories"]["P1.0"] \
        == "squelette chemins et couches"


PLAN_E12 = """# Run hors epics

| Vague | Stories en parallèle | Après |
|---|---|---|
| V0 | E12 · C1 | — |
| V1 | C2 | E12.3 ; C1 |

- **C1 ★** titre en gras étoilé
- W3 garde la règle de la vague
- C2 : titre à deux points
- **E12 :** titre deux points en gras

## Journal

- 2026-12-08 08:00 · E12.3 · dev · lancé · aaaaaaa
- 2026-12-08 08:30 · E12.3 · fusion · #5 MERGED · bbbbbbb
"""


def test_ids_prefixe_pointe_sous_numero_rattache_a_la_story(tmp_path, monkeypatch):
    """« E12.3 » d'une story « E12 » (forme antérieure à 0.26.1) reste rattaché à E12 : journal et dépendances."""
    plan = ar.lire_plan(PLAN_E12)
    assert plan["deps"]["C2"] == {"E12", "C1"}
    assert plan["titres"] == {"C1": "titre en gras étoilé", "C2": "titre à deux points",
                             "E12": "titre deux points en gras"}  # pas « W3 », prose
    assert ar.rattacher("P1.10", {"P1.10", "P1"}) == "P1.10" and ar.rattacher("X1.2", {"E12"}) == "X1.2"
    monkeypatch.setattr(ar, "commits_git", lambda _p: [])
    monkeypatch.setattr(ar, "heures_commit_lignes", lambda _p, _f: {})
    cible = tmp_path / ar.DOSSIER
    cible.mkdir(parents=True)
    (cible / "run-autonome.md").write_text(PLAN_E12, encoding="utf-8")
    (cible / "sprint-status.yaml").write_text("development_status:\n  c1-x: backlog\n", encoding="utf-8")
    a = ar.analyser(tmp_path, datetime(2026, 12, 8, 12, 0))
    assert a["stories"]["E12"]["etat"] == "fait"
    assert "E12.3" not in a["hors_suivi"]


def test_ids_prefixe_pointe_plage_perimetre(capsys):
    """« Stories P1.0 à P1.9 » développe tout le palier (revue passe 1) ; paliers différents : avertissement."""
    assert ar.ids_perimetre("Stories P1.0 à P1.3, C1 (sauf P1.2)") == ["C1", "P1.0", "P1.1", "P1.3"]
    assert ar.ids_perimetre("Stories P1.8 à P1.10") == ["P1.8", "P1.9", "P1.10"]
    assert ar.ids_perimetre("Stories P1.0 à P2.1") == ["P1.0", "P2.1"]
    assert "paliers différents" in capsys.readouterr().err


def test_ids_prefixe_pointe_titre_gras_premier_gagne():
    """Une puce de prose en gras plus bas (« - **C1** bloquée ») n'écrase pas le titre de la liste."""
    plan = ar.lire_plan(PLAN_E12 + "\n## Décisions\n\n- **C1** bloquée par la revue\n")
    assert plan["titres"]["C1"] == "titre en gras étoilé"


def test_ids_prefixe_pointe_suivi_rattache():
    """Commit « suivi du run » citant E12.3 : la fusion de E12 est datée par le suivi."""
    d = datetime(2026, 12, 8, 9, 15)
    evts = [{"date": "2026-12-08", "heure": "", "etape": "fusion", "stories": ["E12"], "commit": "", "resultat": ""}]
    ar.dater(evts, [("abc1234", d, "chore: suivi du run, E12.3 fusionnée")], None, {"E12"})
    assert evts[0]["t"] == d and evts[0]["source"] == "suivi"


def test_ids_prefixe_pointe_cle_c1_slug_chiffre(tmp_path, monkeypatch):
    """« c1-2-colonnes » d'une story C1 du plan reste C1 (statut et titre), pas C1.2."""
    monkeypatch.setattr(ar, "commits_git", lambda _p: [])
    monkeypatch.setattr(ar, "heures_commit_lignes", lambda _p, _f: {})
    cible = tmp_path / ar.DOSSIER
    cible.mkdir(parents=True)
    (cible / "run-autonome.md").write_text(
        "| Vague | Stories en parallèle | Après |\n|---|---|---|\n| V0 | C1 · P1.2 | — |\n", encoding="utf-8")
    (cible / "sprint-status.yaml").write_text(
        "development_status:\n  c1-2-colonnes: done\n  p1-2-cadrage: done\n", encoding="utf-8")
    a = ar.analyser(tmp_path, datetime(2026, 12, 8, 12, 0))
    assert a["stories"]["C1"]["etat"] == "fait" and a["stories"]["P1.2"]["etat"] == "fait"
    assert "C1.2" not in a["stories"]
    plan = ar.lire_plan((cible / "run-autonome.md").read_text(encoding="utf-8"))
    titres = ar.lire_titres(tmp_path, {"c1-2-colonnes": "done", "p1-2-cadrage": "done"}, plan)["stories"]
    assert titres["C1"] == "2 colonnes" and titres["P1.2"] == "cadrage" and "C1.2" not in titres


# ----------------------------------------------------------------------------- 0.31.0 : identifiants de vague non reconnus

def projet_vagues(tmp_path, monkeypatch, cellule, statuts, journal=()):
    monkeypatch.setattr(ar, "commits_git", lambda _p: [])
    monkeypatch.setattr(ar, "heures_commit_lignes", lambda _p, _f: {})
    d = tmp_path / ar.DOSSIER
    d.mkdir(parents=True)
    corps = "".join(f"  {k.replace('.', '-')}-x: {v}\n" for k, v in statuts.items())
    (d / "sprint-status.yaml").write_text("last_updated: 10-19-2026 10:00\ndevelopment_status:\n" + corps,
                                          encoding="utf-8")
    (d / "run-autonome.md").write_text(
        "## Sprint 1\n\n| Vague | Stories en parallèle | Après |\n|---|---|---|\n"
        f"| V0 | {cellule} | — |\n\n## Journal\n\n" + "\n".join(journal) + "\n", encoding="utf-8")
    return tmp_path


def test_plan_rejetees_ordre_sans_doublon_ni_tirets():
    plan = ar.lire_plan("| Vague | Stories | Après |\n|---|---|---|\n| V0 | 4a · 3.1 ·  · — · 6 · 4a | — |\n"
                        "| V1 | - · 5 | — |\n")
    assert plan["rejetees"] == ["4a", "6", "5"]
    assert ar.lire_plan("| V0 | 1.1 | — |\n")["rejetees"] == []


def test_identifiants_non_reconnus_seuls(tmp_path, monkeypatch):
    p = projet_vagues(tmp_path, monkeypatch, "4a · 3a", {})
    a = ar.analyser(p, NOW)
    assert a["plan"]["rejetees"] == ["4a", "3a"]
    assert a["meteo"]["emoji"] == "🟡"
    assert "suivi incomplet : identifiants non reconnus (4a, 3a)" in a["meteo"]["raisons"]
    s = ar.synthese(a)
    assert s["fin_texte"] == "suivi incomplet"
    assert any("4a, 3a" in x and "`N.M`" in x and "`C1`" in x for x in s["puces"])
    md = ar.rapport(a)
    assert "Tous les développements prévus sont terminés" not in md
    assert "**Aucune story reconnue dans les vagues (voir ci-dessous).**" in md


def test_identifiants_non_reconnus_avec_story_finie(tmp_path, monkeypatch):
    p = projet_vagues(tmp_path, monkeypatch, "4.1 · 4a", {"4.1": "done"},
                      ["- 2026-10-19 09:00 · 4.1 · dev · lancé · —",
                       "- 2026-10-19 09:50 · 4.1 · fusion · PR #13 fusionnée · abc1235"])
    a = ar.analyser(p, NOW)
    assert a["plan"]["rejetees"] == ["4a"] and a["stories"]["4.1"]["etat"] == "fait"
    assert a["meteo"]["emoji"] == "🟡"
    s = ar.synthese(a)
    assert s["fin_texte"] == "terminé, suivi incomplet"
    assert any("4a" in x for x in s["puces"])
    md = ar.rapport(a)
    assert "Développements du périmètre terminés, mais le suivi est incomplet" in md
    assert "Tous les développements prévus sont terminés" not in md
    assert "Ménage de clôture à faire" not in "\n".join(s["puces"])


def test_rejetees_ignore_pivot_note_et_ponctuation():
    plan = ar.lire_plan("| V0 | 1.1 · ★ · (mixte) · ; · 3 (epic 3) | — |\n")
    assert plan["vagues"]["V0"] == ["1.1"] and plan["rejetees"] == ["3 (epic 3)"]


def test_detail_et_puces_sans_story_reconnue(tmp_path, monkeypatch):
    a = ar.analyser(projet_vagues(tmp_path, monkeypatch, "4a · 3a", {}), NOW)
    detail = ar.rapport(a, detail=True)
    assert "Tout est terminé." not in detail
    assert "Aucune story reconnue dans les vagues : rien à estimer." in detail
    puces = ar.synthese(a)["puces"]
    assert not any("0 stories sur 0" in x for x in puces)
    assert "Points d'attention : aucune story suivie." in puces
    assert not any("rien de bloquant" in x for x in puces)


def test_detail_rejet_partiel_suivi_incomplet(tmp_path, monkeypatch):
    p = projet_vagues(tmp_path, monkeypatch, "4.1 · 4a", {"4.1": "done"},
                      ["- 2026-10-19 09:00 · 4.1 · dev · lancé · —",
                       "- 2026-10-19 09:50 · 4.1 · fusion · PR #13 fusionnée · abc1235"])
    detail = ar.rapport(ar.analyser(p, NOW), detail=True)
    assert "Tout est terminé." not in detail
    assert "Développements du périmètre terminés, mais le suivi est incomplet." in detail
