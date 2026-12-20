"""Comparaison de sessions (scripts/comparer_sessions.py) : fixtures synthétiques de tests/fixtures/comparer-sessions."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "scripts"))
import comparer_sessions as cs
import mesurer_couts as mc

SCRIPT = RACINE / "scripts" / "comparer_sessions.py"
FIXTURES = RACINE / "tests" / "fixtures" / "comparer-sessions"
HAIKU, OPUS, SONNET = "aaaa1111", "bbbb2222", "cccc3333"


def installer(tmp_path: Path, *fixtures: str) -> tuple[Path, Path]:
    projet = tmp_path / "proj"
    projet.mkdir()
    racine = tmp_path / "racine"
    dossier = mc.dossier_transcriptions(projet, racine)
    dossier.mkdir(parents=True)
    for f in fixtures:
        shutil.copytree(FIXTURES / f, dossier, dirs_exist_ok=True)
    return projet, racine


def lancer(projet: Path, racine: Path, out: Path, *prefixes: str) -> tuple[subprocess.CompletedProcess, dict | None]:
    args = [a for p in prefixes for a in ("--session", p)]
    r = subprocess.run(
        [sys.executable, str(SCRIPT), "--projet", str(projet), "--racine", str(racine), "--out", str(out), *args],
        capture_output=True, text=True, encoding="utf-8", check=False,
    )
    fichier = out / "comparer-sessions.json"
    return r, (json.loads(fichier.read_text(encoding="utf-8")) if fichier.exists() else None)


def session(donnees: dict, prefixe: str) -> dict:
    return next(s for s in donnees["sessions"] if s["session"].startswith(prefixe))


# --- critère 1 : Haiku contre Opus, écart décomposé -------------------------------------------------------------


def test_haiku_moins_chere_et_ecart_decompose(tmp_path):
    projet, racine = installer(tmp_path, "modeles")
    r, d = lancer(projet, racine, tmp_path / "out", OPUS, HAIKU)
    assert r.returncode == 0, r.stderr
    haiku, opus = session(d, HAIKU), session(d, OPUS)
    # 4 000 entrée, 35 000 écriture 5 min, 30 000 écriture 1 h, 100 000 lecture, 10 000 sortie
    assert haiku["types"]["entree"] == {"tokens": 4000, "cout_usd": 0.0004}
    assert haiku["types"]["ecriture_5m"] == {"tokens": 35000, "cout_usd": 0.004375}
    assert haiku["types"]["ecriture_1h"] == {"tokens": 30000, "cout_usd": 0.006}
    assert haiku["types"]["lecture"] == {"tokens": 100000, "cout_usd": 0.001}
    assert haiku["types"]["sortie"] == {"tokens": 10000, "cout_usd": 0.005}
    assert haiku["cout_usd"] == 0.016775
    assert opus["cout_usd"] == 0.651
    assert (haiku["appels"], haiku["pic_contexte"], haiku["pic_x_appels_millions"]) == (3, 86000, 0.258)
    assert haiku["modeles"] == ["claude-haiku-5-5"] and opus["modeles"] == ["claude-opus-5-5"]
    assert haiku["duree_active_s"] == 120.0
    assert [(o["nom"], o["appels"]) for o in haiku["outils"]] == [("Bash", 3), ("Edit", 1), ("Read", 1)]
    v = d["verdict"]
    assert v["moins_chere"].startswith(HAIKU)
    assert v["plus_rapide"] == [opus["session"], haiku["session"]]  # même durée : égalité, ordre des préfixes
    (ecart,) = v["ecarts"]
    assert ecart["session"] == opus["session"]
    assert ecart["ecart_usd"] == pytest.approx(0.634225, abs=1e-9)
    # Le type qui explique le plus d'écart vient en premier.
    assert [(x["type"], round(x["ecart_usd"], 6)) for x in ecart["par_type"]] == [
        ("ecriture_1h", 0.234), ("sortie", 0.195), ("ecriture_5m", 0.170625), ("lecture", 0.019), ("entree", 0.0156),
    ]
    assert sum(x["ecart_usd"] for x in ecart["par_type"]) == pytest.approx(ecart["ecart_usd"], abs=0.01)
    md = (tmp_path / "out" / "comparer-sessions.md").read_text(encoding="utf-8")
    assert md.rstrip().endswith("Compare l'effort, pas la qualité : pour la qualité, voir les bancs (`bancs/README.md`).")
    assert "- Moins chère : `aaaa1111`." in md
    assert "- Plus rapide : `bbbb2222` et `aaaa1111` (égalité)." in md
    assert "- Écriture 1 h : 0.2340 $ (37 %)" in md


def test_le_cout_par_type_retombe_sur_celui_de_mesurer_couts(tmp_path):
    projet, racine = installer(tmp_path, "modeles")
    _, d = lancer(projet, racine, tmp_path / "out", OPUS, HAIKU)
    dossier = mc.dossier_transcriptions(projet, racine)
    for prefixe in (HAIKU, OPUS):
        fichier = next(dossier.glob(f"{prefixe}*.jsonl"))
        attendu = {HAIKU: 0.016775, OPUS: 0.651}[prefixe]
        assert mc.couts(mc.appels(fichier))["cout"] == pytest.approx(attendu, abs=1e-6)
        assert session(d, prefixe)["cout_usd"] == pytest.approx(attendu, abs=1e-6)


# --- critères 2 et 3 : préfixe inconnu --------------------------------------------------------------------------


def test_prefixe_inconnu_parmi_trois_compare_les_deux_autres(tmp_path):
    projet, racine = installer(tmp_path, "modeles")
    r, d = lancer(projet, racine, tmp_path / "out", HAIKU, "zzzz9999", OPUS)
    assert r.returncode == 0
    assert "Préfixe(s) de session inconnu(s) : zzzz9999" in r.stderr
    assert [s["session"][:8] for s in d["sessions"]] == [HAIKU, OPUS]
    assert d["prefixes_inconnus"] == ["zzzz9999"]
    md = (tmp_path / "out" / "comparer-sessions.md").read_text(encoding="utf-8")
    assert "Préfixes inconnus, non comparés : `zzzz9999`." in md


def test_prefixe_inconnu_parmi_deux_ne_compare_rien_code_2(tmp_path):
    projet, racine = installer(tmp_path, "modeles")
    out = tmp_path / "out"
    r, d = lancer(projet, racine, out, HAIKU, "zzzz9999")
    assert r.returncode == 2
    assert "Préfixe(s) de session inconnu(s) : zzzz9999" in r.stderr
    assert "Rien n'est comparé : il faut au moins 2 sessions distinctes." in r.stderr
    assert d is None
    assert not out.exists()


def test_une_seule_session_ou_plus_de_quatre_est_refuse(tmp_path):
    projet, racine = installer(tmp_path, "modeles")
    r, _ = lancer(projet, racine, tmp_path / "out", HAIKU)
    assert r.returncode == 2 and "--session se répète de 2 à 4 fois" in r.stderr
    r, _ = lancer(projet, racine, tmp_path / "out", "a", "b", "c", "d", "e")
    assert r.returncode == 2 and "--session se répète de 2 à 4 fois" in r.stderr


def test_prefixe_ambigu_code_2(tmp_path):
    projet, racine = installer(tmp_path, "modeles", "sousagents")
    r, d = lancer(projet, racine, tmp_path / "out", HAIKU, "")  # préfixe vide : inconnu, jamais « toutes »
    assert r.returncode == 2 and d is None
    dossier = mc.dossier_transcriptions(projet, racine)
    shutil.copy2(dossier / f"{HAIKU}-0000-0000-0000-000000000001.jsonl", dossier / f"{HAIKU}-9999.jsonl")
    r, d = lancer(projet, racine, tmp_path / "out", HAIKU, OPUS)
    assert r.returncode == 2 and d is None
    assert f"ambigu(s) (plusieurs sessions correspondent) : {HAIKU}" in r.stderr


def test_sans_transcription_code_1(tmp_path):
    projet = tmp_path / "proj"
    projet.mkdir()
    r, d = lancer(projet, tmp_path / "vide", tmp_path / "out", "a", "b")
    assert r.returncode == 1 and d is None
    assert "Aucune transcription sous" in r.stderr


# --- critère 4 : sous-agents ------------------------------------------------------------------------------------


def test_cout_des_deux_sous_agents_compte_et_detaille(tmp_path):
    projet, racine = installer(tmp_path, "modeles", "sousagents")
    r, d = lancer(projet, racine, tmp_path / "out", SONNET, HAIKU)
    assert r.returncode == 0, r.stderr
    s = session(d, SONNET)
    # principale 0,05 $ ; dev-story 0,084 $ ; reviewer 0,0152 $
    assert s["appels"] == 5
    assert s["cout_usd"] == pytest.approx(0.1492, abs=1e-9)
    assert s["sous_agents"]["nombre"] == 2
    assert s["sous_agents"]["cout_usd"] == pytest.approx(0.0992, abs=1e-9)
    assert [(x["agent"], x["type"], x["appels"], x["cout_usd"]) for x in s["sous_agents"]["detail"]] == [
        ("a1b2c3d4", "dev-story", 2, 0.084), ("f6a7b8c9", "reviewer", 1, 0.0152),
    ]
    assert s["duree_active_s"] == 120.0
    assert [(o["nom"], o["appels"]) for o in s["outils"]] == [("Read", 3), ("Bash", 2), ("Edit", 2)]
    md = (tmp_path / "out" / "comparer-sessions.md").read_text(encoding="utf-8")
    assert "- `cccc3333` : 2 sous-agent(s), 0.0992 $" in md
    assert "  - dev-story (`a1b2c3d4`) : 2 appel(s), 0.0840 $" in md
    assert "  - reviewer (`f6a7b8c9`) : 1 appel(s), 0.0152 $" in md
    assert "- `cccc3333` : Read (3), Bash (2), Edit (2)" in md
    # Haiku, sans sous-agent : 0 · 0,0000 $ dans le tableau.
    assert session(d, HAIKU)["sous_agents"] == {"nombre": 0, "cout_usd": 0.0, "detail": []}


# --- unités -----------------------------------------------------------------------------------------------------


def test_duree_active_ignore_les_pauses_de_plus_de_cinq_minutes():
    ts = ["2026-12-08T10:00:00Z", "2026-12-08T10:01:00Z", "2026-12-08T10:06:00Z", "2026-12-08T10:06:30Z", "2026-12-08T11:00:00Z"]
    # 60 s + 300 s (pile 5 min, comptée) + 30 s ; la pause de 53 min 30 s est écartée
    assert cs.duree_active(ts) == 390.0
    assert cs.duree_active(["2026-12-08T10:00:00Z", "2026-12-08T10:05:01Z"]) == 0.0
    assert cs.duree_active([]) == 0.0


def test_resoudre_deduplique_et_garde_l_ordre(tmp_path):
    projet, racine = installer(tmp_path, "modeles", "sousagents")
    dossier = mc.dossier_transcriptions(projet, racine)
    assert cs.resoudre(dossier, [OPUS, "aaaa", "bbbb2222-0000", "nope"]) == (
        [f"{OPUS}-0000-0000-0000-000000000002", f"{HAIKU}-0000-0000-0000-000000000001"], ["nope"], [], ["bbbb2222-0000"])


# --- cas limites (revue, passe 1) -------------------------------------------------------------------------------


def copier_session(dossier: Path, source: str, cible: str, lignes: int | None = None) -> None:
    """Copie la session ``source`` sous l'identifiant ``cible``, message.id renommés (sinon dédoublonnés)."""
    texte = next(dossier.glob(f"{source}*.jsonl")).read_text(encoding="utf-8")
    garde = texte.splitlines()[:lignes] if lignes else texte.splitlines()
    (dossier / f"{cible}-0000-0000-0000-000000000009.jsonl").write_text(
        "\n".join(garde).replace('"msg_', f'"msg_{cible}_') + "\n", encoding="utf-8")


def test_session_sans_appel_traitee_comme_inconnue(tmp_path):
    projet, racine = installer(tmp_path, "modeles")
    dossier = mc.dossier_transcriptions(projet, racine)
    (dossier / "dddd4444-0000-0000-0000-000000000004.jsonl").write_text('{"type": "user", "message": {}}\n', encoding="utf-8")
    r, d = lancer(projet, racine, tmp_path / "out", HAIKU, "dddd4444", OPUS)
    assert r.returncode == 0, r.stderr
    assert "Session(s) sans appel reconnu : dddd4444-0000-0000-0000-000000000004" in r.stderr
    assert [s["session"][:8] for s in d["sessions"]] == [HAIKU, OPUS]
    assert d["sessions_sans_appel"] == ["dddd4444-0000-0000-0000-000000000004"]
    assert d["verdict"]["moins_chere"].startswith(HAIKU)
    md = (tmp_path / "out" / "comparer-sessions.md").read_text(encoding="utf-8")
    assert "Sessions sans appel reconnu, non comparées : `dddd4444`." in md
    r, d = lancer(projet, racine, tmp_path / "out2", HAIKU, "dddd4444")
    assert r.returncode == 2 and d is None


def test_session_d_un_appel_duree_non_mesurable(tmp_path):
    projet, racine = installer(tmp_path, "modeles")
    copier_session(mc.dossier_transcriptions(projet, racine), HAIKU, "eeee5555", lignes=1)
    r, d = lancer(projet, racine, tmp_path / "out", "eeee5555", OPUS)
    assert r.returncode == 0, r.stderr
    assert session(d, "eeee5555")["duree_active_s"] == 0.0
    assert d["verdict"]["plus_rapide"] == [session(d, OPUS)["session"]]
    md = (tmp_path / "out" / "comparer-sessions.md").read_text(encoding="utf-8")
    assert "| Durée active | non mesurable | 2 min 00 s |" in md
    assert "- Plus rapide : `bbbb2222`." in md


def test_egalite_de_cout(tmp_path):
    projet, racine = installer(tmp_path, "modeles")
    copier_session(mc.dossier_transcriptions(projet, racine), HAIKU, "ffff6666")
    r, d = lancer(projet, racine, tmp_path / "out", HAIKU, "ffff6666")
    assert r.returncode == 0, r.stderr
    v = d["verdict"]
    assert [x[:8] for x in v["moins_cheres"]] == [HAIKU, "ffff6666"]
    assert v["moins_chere"].startswith(HAIKU)
    assert v["ecarts"][0]["ecart_usd"] == 0.0
    md = (tmp_path / "out" / "comparer-sessions.md").read_text(encoding="utf-8")
    assert "- Moins chère : `aaaa1111` et `ffff6666` (égalité)." in md


def test_prefixe_ambigu_parmi_trois_compare_les_deux_autres(tmp_path):
    projet, racine = installer(tmp_path, "modeles", "sousagents")
    dossier = mc.dossier_transcriptions(projet, racine)
    copier_session(dossier, HAIKU, "aaaa1112")
    r, d = lancer(projet, racine, tmp_path / "out", "aaaa", OPUS, SONNET)
    assert r.returncode == 0, r.stderr
    assert "ambigu(s) (plusieurs sessions correspondent) : aaaa" in r.stderr
    assert [s["session"][:8] for s in d["sessions"]] == [OPUS, SONNET]
    assert d["prefixes_ambigus"] == ["aaaa"]


def test_prefixe_repete_dedoublonne_avec_message(tmp_path):
    projet, racine = installer(tmp_path, "modeles")
    r, d = lancer(projet, racine, tmp_path / "out", HAIKU, HAIKU, OPUS)
    assert r.returncode == 0, r.stderr
    assert f"Préfixe(s) en double, session déjà retenue : {HAIKU}" in r.stderr
    assert [s["session"][:8] for s in d["sessions"]] == [HAIKU, OPUS]
    r, d = lancer(projet, racine, tmp_path / "out2", HAIKU, HAIKU)
    assert r.returncode == 2 and d is None


def test_decomposition_signee_parts_entre_0_et_100():
    def s(nom, couts):
        return {"session": nom, "cout_usd": sum(couts.values()), "duree_active_s": 60.0,
                "couts": dict(zip(cs.TYPES, couts.values()))}
    a = s("a", {"entree": 0.10, "ecriture_5m": 0.0, "ecriture_1h": 0.0, "lecture": 0.50, "sortie": 0.0})
    b = s("b", {"entree": 0.40, "ecriture_5m": 0.0, "ecriture_1h": 0.0, "lecture": 0.30, "sortie": 0.0})
    v = cs.verdict([a, b])
    assert v["moins_chere"] == "a"
    (e,) = v["ecarts"]
    assert [(x["type"], round(x["ecart_usd"], 6), round(x["part"], 6)) for x in e["par_type"][:2]] == [
        ("entree", 0.3, 0.6), ("lecture", -0.2, 0.4)]
    assert all(x["part"] == 0.0 for x in e["par_type"][2:])
