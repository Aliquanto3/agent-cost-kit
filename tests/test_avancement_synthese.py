"""Clés ``synthese`` et ``decisions_ouvertes`` de ``avancement_run.py --json`` (mod ``suivi-run``, 0.27.0).

La synthèse doit dire la même chose que le rapport Markdown : chaque test la confronte au texte de ``rapport()``
sur le même projet, puis vérifie des valeurs écrites en dur."""

import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import avancement_run as ar
import test_avancement_run as base
from test_avancement_run import (
    FIXTURES,
    JOURNAL_FINI,
    MAINTENANT,
    NOW,
    PLAN_PALIER,
    SPRINT_PALIER,
    commits_exemple,
    mini,
    projet_sprints,
    run_lettres,
)

projet, projet_hors_epics = base.projet, base.projet_hors_epics  # fixtures pytest partagées

RACINE = Path(__file__).resolve().parent.parent
SORTIE_MOD = RACINE / "plugins" / "suivi-run" / "tests" / "sortie-avancement.ts"
CLES_JSON_AVANT = {"projet", "maintenant", "plan", "stories", "menage", "noms", "meteo", "hors_suivi", "ecarts",
                   "maj_lisible", "futures", "rythme", "estimation", "decisions", "sources_heures", "hors_run"}


CLES_ETAT = {"dossier_etat", "etat_modifie", "etat_ailleurs", "etat_affiche"}


def plat(texte: str) -> str:
    return " ".join(texte.split())


def conforme(a: dict) -> dict:
    """La synthèse de ``a``, après l'avoir confrontée au rapport Markdown (pourcentage, météo, puces, fin, epics)."""
    s = ar.synthese(a)
    md = ar.rapport(a)
    texte = plat(md)
    assert (f"{s['pct']} %** · {s['faites']} / {s['total']} stories terminées "
            f"({s['en_cours']} en cours, {s['a_faire']} à faire)") in md
    assert f"**Météo : {s['meteo']['emoji']} {s['meteo']['mot']}**" in md
    assert s["puces"] and all(plat(f"- {p}") in texte for p in s["puces"])
    if s["fin"] and s["reste"]:
        f = s["fin"]
        assert f"**Fin estimée : {f['centrale']}** (entre {f['optimiste']} et {f['pessimiste']})" in md
    if s["fin_texte"] == "indisponible":
        assert "**Fin estimée : indisponible**" in md
    if s["fin_texte"] == "terminé":
        assert "**Tous les développements prévus sont terminés.**" in md
    if s["fin_texte"] == "terminé, suivi incomplet":
        assert "mais le suivi est incomplet" in md
    if len(s["epics"]) > 1:
        for ep in s["epics"]:
            assert (f"| {'—' if ep['id'] == ar.HORS_EPIC else ep['id']} | {ep['nom']} | {ar.barre(ep['pct'])} "
                    f"{ep['pct']} % | {ep['faites']} | {ep['en_cours']} | {ep['a_faire']} | {ep['statut']} |") in md
    json.dumps(s, ensure_ascii=False)  # sérialisable sans `default`
    return s


# ----------------------------------------------------------------------------- synthèse contre rapport


def test_synthese_exemple(projet):
    s = conforme(ar.analyser(projet, MAINTENANT))
    assert (s["pct"], s["faites"], s["total"], s["en_cours"], s["a_faire"], s["reste"]) == (25, 13, 62, 4, 45, 49)
    assert s["maintenant"] == "2026-10-18 20:30"
    assert s["meteo"] == {"emoji": "🟢", "mot": "dans les temps", "raisons": []}
    assert s["fin"] == {"centrale": "2026-10-19 06:19", "optimiste": "2026-10-19 03:28", "pessimiste": "2026-10-19 09:10"}
    assert s["fin_texte"] == "19/10 06:19 (19/10 03:28 – 19/10 09:10)"  # autre jour : date courte
    assert [x["id"] for x in s["epics"]] == list(range(1, 10))
    assert s["epics"][0] == {"id": 1, "nom": "Installer, lancer et diagnostiquer…", "pct": 100, "faites": 7,
                             "en_cours": 0, "a_faire": 0, "statut": "✅"}
    assert s["actives"] == [
        {"id": "2.6", "pivot": True, "etape": "review en cours", "pct": 75, "emoji": "🧪"},
        {"id": "2.4", "pivot": False, "etape": "dev en cours", "pct": 30, "emoji": "🛠️"},
        {"id": "3.1", "pivot": True, "etape": "review en cours", "pct": 75, "emoji": "🧪"},
        {"id": "9.1", "pivot": False, "etape": "review en cours", "pct": 75, "emoji": "🧪"}]
    # la question « pour Anaël » sur le run a reçu une `décision Anaël` plus loin : close, mais toujours au rapport
    assert s["a_agir"] == [] and len(ar.analyser(projet, MAINTENANT)["decisions"]) == 1


def test_synthese_vagues_repetees_par_sprint(tmp_path, monkeypatch):
    s = conforme(ar.analyser(projet_sprints(tmp_path, monkeypatch), datetime(2026, 10, 20, 12, 0)))
    assert (s["pct"], s["faites"], s["total"], s["reste"]) == (33, 2, 6, 4)
    assert s["fin_texte"] == "15:00 (15:00 – 15:00)"  # même jour : heure seule
    assert [(x["id"], x["nom"], x["pct"], x["statut"]) for x in s["epics"]] == [
        (1, "Installer et lancer", 67, "🔄"), (2, "Taper du git", 0, "⏳")]
    assert s["actives"] == [] and s["a_agir"] == []


def test_synthese_hors_epics(projet_hors_epics):
    s = conforme(ar.analyser(projet_hors_epics, datetime(2026, 10, 20, 12, 0)))
    assert (s["pct"], s["faites"], s["total"]) == (38, 1, 5)
    assert s["epics"] == [{"id": -1, "nom": "Hors epic", "pct": 38, "faites": 1, "en_cours": 2, "a_faire": 2,
                           "statut": "⛔"}]
    assert s["meteo"] == {"emoji": "🔴", "mot": "bloqué", "raisons": ["story O4a bloquée"]}
    assert s["fin_texte"] == "17:39 (14:00 – 21:18)"
    assert [a["id"] for a in s["actives"]] == ["C2", "O1"]
    assert s["a_agir"] == [{"id": "O4a", "motif": "bloquée"}]


def test_synthese_ids_prefixe_pointe(tmp_path, monkeypatch):
    monkeypatch.setattr(ar, "commits_git", lambda _p: [])
    monkeypatch.setattr(ar, "heures_commit_lignes", lambda _p, _f: {})
    cible = tmp_path / ar.DOSSIER
    cible.mkdir(parents=True)
    plan = PLAN_PALIER + "- 2026-12-08 09:10 · P1.2 · dev · lancé · eeeeeee\n" \
                         "- 2026-12-08 09:40 · — · décision pour Anaël · P1.3 : stockage SQLite ou fichiers ? · —\n"
    (cible / "run-autonome.md").write_text(plan, encoding="utf-8")
    (cible / "sprint-status.yaml").write_text(
        SPRINT_PALIER.replace("  p1-10-suite: backlog\n", "").replace("  8-3-ancienne-forme: done\n", "")
        .replace("  e12-hors-epic: backlog\n", ""), encoding="utf-8")
    a = ar.analyser(tmp_path, datetime(2026, 12, 8, 12, 0))
    s = conforme(a)
    assert (s["pct"], s["faites"], s["total"]) == (58, 2, 4)
    assert s["epics"] == [{"id": -1, "nom": "Hors epic", "pct": 58, "faites": 2, "en_cours": 1, "a_faire": 1,
                           "statut": "🔄"}]
    assert s["actives"] == [{"id": "P1.2", "pivot": False, "etape": "dev en cours", "pct": 30, "emoji": "🛠️"}]
    assert a["decisions_ouvertes"] == [{"id": "P1.3", "texte": "P1.3 : stockage SQLite ou fichiers ?"}]
    assert s["a_agir"] == [{"id": "P1.3", "motif": "attend une décision : P1.3 : stockage SQLite ou fichiers ?"}]


def test_synthese_run_termine_et_suivi_incomplet(tmp_path, monkeypatch):
    s = conforme(ar.analyser(mini(tmp_path / "a", monkeypatch, {"1.1": "done"}, JOURNAL_FINI), NOW))
    assert (s["fin_texte"], s["reste"], s["pct"]) == ("terminé", 0, 100)
    extra = ["- 2026-10-21 14:00 · 17.4 · dev · lancé · —"]
    p = run_lettres(tmp_path / "b", monkeypatch, ["17.1"], extra, {"17-1-a": "done"})
    s = conforme(ar.analyser(p, datetime(2026, 10, 21, 20, 0)))
    assert (s["fin_texte"], s["reste"]) == ("terminé, suivi incomplet", 0)


def test_synthese_fin_indisponible(tmp_path, monkeypatch):
    s = conforme(ar.analyser(mini(tmp_path, monkeypatch, {"1.1": "backlog", "1.2": "backlog"}, []), NOW))
    assert (s["fin"], s["fin_texte"], s["pct"]) == (None, "indisponible", 0)


def test_heure_courte():
    now = datetime(2026, 10, 19, 22, 0)
    assert ar.heure_courte(datetime(2026, 10, 19, 4, 40), now) == "04:40"
    assert ar.heure_courte(datetime(2026, 10, 20, 4, 40), now) == "20/10 04:40"


# ----------------------------------------------------------------------------- actions en attente

STATUTS_AGIR = {"1.1": "done", "1.2": "in-progress", "1.3": "in-progress", "1.4": "backlog", "1.5": "backlog"}
JOURNAL_AGIR = [
    "- 2026-10-19 08:00 · 1.1 · dev · lancé · —",
    "- 2026-10-19 09:00 · 1.1 · fusion · ok · —",
    "- 2026-10-19 10:00 · 1.2 · dev · lancé · —",
    "- 2026-10-19 10:30 · 1.3 · dev · lancé · —",
    "- 2026-10-19 11:00 · 1.2 · blocked · tests rouges · —",
    "- 2026-10-19 11:30 · 1.3 · attente humaine · vérification sur poste réel · —",
    "- 2026-10-19 12:00 · 1.4 · décision pour Anaël · garder l'ancien format ? · —",
    "- 2026-10-19 12:05 · 1.1 · décision pour Anaël · rouvrir pour la doc ? · —",
    "- 2026-10-19 12:10 · — · décision pour Anaël · 1.5 : couper ou garder ? · —",
    "- 2026-10-19 12:30 · 1.5 · décision · gardée · —",
    "- 2026-10-19 12:40 · — · décision pour Anaël · ajouter httpx au socle ? · —",
]


def test_a_agir_bloquee_attente_et_decisions(tmp_path, monkeypatch):
    a = ar.analyser(mini(tmp_path, monkeypatch, STATUTS_AGIR, JOURNAL_AGIR), NOW)
    # 1.1 terminée, 1.5 (id cité dans le texte) répondue plus loin : closes ; 1.4 (colonne) et le run : ouvertes
    assert a["decisions_ouvertes"] == [{"id": "1.4", "texte": "garder l'ancien format ?"},
                                       {"id": "run", "texte": "ajouter httpx au socle ?"}]
    assert len(a["decisions"]) == 4  # la liste du rapport ne change pas
    s = conforme(a)
    assert s["a_agir"] == [{"id": "1.2", "motif": "bloquée"},
                           {"id": "1.3", "motif": "attend Anaël"},
                           {"id": "1.4", "motif": "attend une décision : garder l'ancien format ?"},
                           {"id": "run", "motif": "attend une décision : ajouter httpx au socle ?"}]


def test_decision_du_run_close_par_toute_decision_plus_loin(tmp_path, monkeypatch):
    journal = JOURNAL_AGIR + ["- 2026-10-19 13:00 · — · décision · httpx refusé, on garde urllib · —"]
    a = ar.analyser(mini(tmp_path, monkeypatch, STATUTS_AGIR, journal), NOW)
    assert a["decisions_ouvertes"] == [{"id": "1.4", "texte": "garder l'ancien format ?"}]


def test_decision_sur_story_close_par_une_decision_qui_la_cite(tmp_path, monkeypatch):
    journal = JOURNAL_AGIR[:7] + ["- 2026-10-19 12:20 · — · décision · 1.4 : nouveau format · —"]
    a = ar.analyser(mini(tmp_path / "a", monkeypatch, STATUTS_AGIR, journal), NOW)
    assert a["decisions_ouvertes"] == []
    # une décision plus loin sur une autre story ne la ferme pas ; une décision plus haut non plus
    journal = JOURNAL_AGIR[:6] + ["- 2026-10-19 11:50 · 1.4 · décision · ancien format ·  —", JOURNAL_AGIR[6],
                                  "- 2026-10-19 12:20 · 1.2 · décision · relancer · —"]
    a = ar.analyser(mini(tmp_path / "b", monkeypatch, STATUTS_AGIR, journal), NOW)
    assert a["decisions_ouvertes"] == [{"id": "1.4", "texte": "garder l'ancien format ?"}]


# ----------------------------------------------------------------------------- JSON


def test_json_garde_ses_cles_et_ajoute_les_deux_nouvelles(projet, capsys):
    assert ar.main([str(projet), "--json", "--maintenant", "2026-10-18 20:30"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert set(data) == CLES_JSON_AVANT | {"decisions_ouvertes", "synthese"} | CLES_ETAT
    assert data["decisions_ouvertes"] == [] and data["synthese"]["pct"] == 25
    # racine : dossier_etat absolu (slashes), pas d'état « ailleurs », les mêmes valeurs dans la synthèse
    assert data["dossier_etat"] == (projet / ar.DOSSIER).resolve().as_posix()
    assert data["etat_ailleurs"] is None and data["etat_affiche"] is None
    assert data["synthese"]["dossier_etat"] == data["dossier_etat"]
    assert data["synthese"]["etat_modifie"] == data["etat_modifie"] and data["synthese"]["etat_ailleurs"] is None


def test_json_valide_si_la_synthese_echoue(projet, capsys, monkeypatch):
    def en_echec(_a):  # injection de panne : la synthèse lève, le reste du JSON reste intact
        raise KeyError("fin")
    monkeypatch.setattr(ar, "synthese", en_echec)
    assert ar.main([str(projet), "--json", "--maintenant", "2026-10-18 20:30"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["synthese"] == {"erreur": "KeyError: 'fin'"}
    assert set(data) == CLES_JSON_AVANT | {"decisions_ouvertes", "synthese"} | CLES_ETAT and data["stories"]["2.4"]["pct"] == 30


def test_markdown_sans_les_nouvelles_cles(projet, capsys):
    assert ar.main([str(projet), "--maintenant", "2026-10-18 20:30"]) == 0
    md = capsys.readouterr().out
    assert "synthese" not in md and "decisions_ouvertes" not in md


# ----------------------------------------------------------------------------- sortie lue par les tests du mod


def sortie_exemple(tmp_path, monkeypatch, capsys) -> str:
    """Le fichier attendu : la sortie `--json` du script sur tests/fixtures/avancement, projet nommé « exemple »."""
    monkeypatch.setattr(ar, "commits_git", lambda _p: commits_exemple())
    monkeypatch.setattr(ar, "heures_commit_lignes", lambda _p, _f: {})
    racine = tmp_path / "exemple"
    cible = racine / ar.DOSSIER
    cible.mkdir(parents=True)
    for f in FIXTURES.glob("*.*"):
        if f.name not in ("epics-titres.md", "commits.txt"):
            shutil.copy(f, cible / f.name)
    (racine / "_bmad-output" / "planning-artifacts").mkdir()
    shutil.copy(FIXTURES / "epics-titres.md", racine / "_bmad-output" / "planning-artifacts" / "epics.md")
    assert ar.main([str(racine), "--json", "--maintenant", "2026-10-18 20:30"]) == 0
    brut = json.loads(capsys.readouterr().out)
    # chemin du poste et date de fichier : valeurs fixes dans le fichier versionné
    for d in (brut, brut["synthese"]):
        d["dossier_etat"] = "/projets/exemple/" + ar.DOSSIER.as_posix()
        d["etat_modifie"] = "2026-10-18 20:00"
    sortie = json.dumps(brut, default=ar.serialisable, ensure_ascii=False, indent=1)
    assert str(tmp_path) not in sortie  # aucun chemin du poste dans le fichier versionné
    return ("// Généré par tests/test_avancement_synthese.py (sortie --json de scripts/avancement_run.py sur\n"
            "// tests/fixtures/avancement, --maintenant 2026-10-18 20:30). Ne pas éditer : relancer ce test avec\n"
            "// MAJ_SORTIE_SUIVI_RUN=1.\n"
            "export const SORTIE = " + sortie.rstrip("\n") + "\n")


def test_sortie_du_mod_a_jour(tmp_path, monkeypatch, capsys):
    attendu = sortie_exemple(tmp_path, monkeypatch, capsys)
    if os.environ.get("MAJ_SORTIE_SUIVI_RUN") == "1":
        SORTIE_MOD.write_text(attendu, encoding="utf-8", newline="\n")
    actuel = SORTIE_MOD.read_text(encoding="utf-8").replace("\r\n", "\n")
    assert actuel == attendu, ("plugins/suivi-run/tests/sortie-avancement.ts périmé : relancer "
                               "MAJ_SORTIE_SUIVI_RUN=1 pytest tests/test_avancement_synthese.py")
