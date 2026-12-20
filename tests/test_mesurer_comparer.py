"""``mesurer_couts.py --du/--au/--comparer/--avant-apres`` (story 2.1).

Fixtures : faux arbres d'agents (un ``dev-story`` de deux appels, plus un ``reviewer`` enfant pour certains),
tous à midi UTC. Le coût d'un arbre vient d'un seul appel Opus 5.5 : 50 000 tokens de sortie = 1 $.
"""

from __future__ import annotations

import csv
import json
import sys
from datetime import date, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import mesurer_couts as mc
from test_bilan_tokens import ligne

DEPOT = Path("C:/depot/projetB") if sys.platform == "win32" else Path("/depot/projetB")
NOVEMBRE = [8.0, 9.0, 9.5, 10.0, 10.0, 10.0, 10.0, 10.5, 11.0, 12.0]
DECEMBRE = [2.0, 2.2, 2.4, 2.5, 2.5, 2.5, 2.5, 2.6, 2.8, 3.0]


@pytest.fixture(autouse=True)
def fuseau_utc(monkeypatch):
    """Les fixtures sont à midi UTC : en UTC+13 (Nouvelle-Zélande l'été), la date locale changerait."""
    monkeypatch.setattr(mc, "FUSEAU", timezone.utc)


def faux_projet(tmp_path: Path, arbres: list[tuple[str, float]], *, reviewer: bool = False) -> Path:
    """arbres : (jour AAAA-MM-JJ, coût en $). Rend la racine `projects`."""
    racine = tmp_path / "projects"
    dossier = mc.dossier_transcriptions(DEPOT, racine)
    for i, (jour, cout) in enumerate(arbres):
        session = f"sess{i:04d}"
        sous = dossier / session / "subagents"
        sous.mkdir(parents=True)
        (dossier / f"{session}.jsonl").write_text(
            ligne(f"{jour}T11:55:00Z", f"m-{i}-0", "claude-opus-5-5", texte="x",
                  input_tokens=0, cache_read_input_tokens=0, output_tokens=0) + "\n",
            encoding="utf-8",
        )
        dev = sous / f"agent-dev{i:05d}"
        dev.with_suffix(".jsonl").write_text(
            "\n".join(
                [
                    ligne(f"{jour}T12:00:00Z", f"m-{i}-1", "claude-opus-5-5", texte="x",
                          input_tokens=0, cache_read_input_tokens=0, output_tokens=round(cout * 50000)),
                    ligne(f"{jour}T12:05:00Z", f"m-{i}-2", "claude-opus-5-5", texte="x",
                          input_tokens=0, cache_read_input_tokens=0, output_tokens=0),
                ]
            ) + "\n",
            encoding="utf-8",
        )
        dev.with_suffix(".meta.json").write_text(
            json.dumps({"agentType": "dev-story", "description": f"story {i}", "spawnDepth": 1}), encoding="utf-8"
        )
        if reviewer:
            rev = sous / f"agent-rev{i:05d}"
            rev.with_suffix(".jsonl").write_text(
                ligne(f"{jour}T12:30:00Z", f"m-{i}-r", "claude-opus-5-5", texte="x",
                      input_tokens=0, cache_read_input_tokens=0, output_tokens=0) + "\n",
                encoding="utf-8",
            )
            rev.with_suffix(".meta.json").write_text(
                json.dumps({"agentType": "reviewer", "description": f"rev {i}", "spawnDepth": 2,
                            "parentAgentId": f"dev{i:05d}"}),
                encoding="utf-8",
            )
    return racine


def lancer(racine: Path, out: Path, *extra: str, aujourdhui: date | None = None) -> int:
    return mc.main(
        ["--projet", str(DEPOT), "--racine", str(racine), "--out", str(out), *extra], aujourdhui=aujourdhui
    )


def deux_mois(tmp_path: Path, nov=NOVEMBRE, dec=DECEMBRE) -> Path:
    arbres = [(f"2026-11-{10 + i:02d}", c) for i, c in enumerate(nov)]
    arbres += [(f"2026-12-{5 + i:02d}", c) for i, c in enumerate(dec)]
    return faux_projet(tmp_path, arbres, reviewer=True)


def test_dix_contre_dix_rapport_quatre(tmp_path):
    racine = deux_mois(tmp_path)
    out = tmp_path / "out"
    assert lancer(racine, out, "--comparer", "2026-11-01..2026-11-30", "2026-12-01..2026-12-31") == 0
    comp = json.loads((out / "comparaison.json").read_text(encoding="utf-8"))
    assert (comp["A"]["n"], comp["B"]["n"]) == (10, 10)
    assert (comp["A"]["mediane_usd"], comp["B"]["mediane_usd"]) == (10.0, 2.5)
    assert comp["rapport_medianes"] == 4.0
    assert comp["ecart_usd"] == -7.5
    assert comp["A"]["intervalle_95_usd"] == [9.5, 10.75]
    assert len(comp["B"]["intervalle_95_usd"]) == 2
    assert comp["A"]["etendue_usd"] == [8.0, 12.0]
    assert comp["A"]["total_usd"] == 100.0
    assert comp["A"]["mediane_par_type_usd"] == {"dev-story": 10.0, "reviewer": 0.0}
    assert comp["avertissement"] == (
        "Compare le coût, pas la qualité ; les deux périodes n'ont pas forcément des stories de même taille."
    )
    texte = (out / "resume.md").read_text(encoding="utf-8")
    assert "## Avant / après" in texte
    assert "**A** : 2026-11-01..2026-11-30, 10 arbres de plus d'un appel : coût médian 10.00 $ (intervalle à 95 % 9.50-10.75 $)" in texte
    assert "Écart des médianes B - A : -7.50 $. Rapport des médianes A / B : 4.00 (indication, sans intervalle)." in texte
    assert texte.rstrip().endswith("Compare le coût, pas la qualité ; les deux périodes n'ont pas forcément des stories de même taille.")


def test_sept_arbres_etendue_sans_intervalle_rapport_affiche(tmp_path):
    racine = deux_mois(tmp_path, dec=DECEMBRE[:7])
    out = tmp_path / "out"
    assert lancer(racine, out, "--comparer", "2026-11-01..2026-11-30", "2026-12-01..2026-12-31") == 0
    comp = json.loads((out / "comparaison.json").read_text(encoding="utf-8"))
    assert comp["B"]["n"] == 7
    assert comp["B"]["statut"] == "n<10"
    assert comp["B"]["intervalle_95_usd"] is None
    assert comp["B"]["etendue_usd"] == [2.0, 2.5]
    assert comp["rapport_medianes"] == 4.0
    texte = (out / "resume.md").read_text(encoding="utf-8")
    assert "étendue 2.00-2.50 $, n < 10 (pas d'intervalle)" in texte
    assert "Rapport des médianes A / B : 4.00" in texte


def test_trois_arbres_trop_petit_sans_rapport_code_zero(tmp_path):
    racine = deux_mois(tmp_path, dec=DECEMBRE[:3])
    out = tmp_path / "out"
    assert lancer(racine, out, "--comparer", "2026-11-01..2026-11-30", "2026-12-01..2026-12-31") == 0
    comp = json.loads((out / "comparaison.json").read_text(encoding="utf-8"))
    assert comp["B"]["statut"] == "trop_petit"
    assert comp["B"]["mediane_usd"] is None
    assert comp["rapport_medianes"] is None
    assert comp["ecart_usd"] is None
    texte = (out / "resume.md").read_text(encoding="utf-8")
    assert "échantillon trop petit (n = 3)" in texte
    assert "Rapport des médianes" not in texte


def test_avant_apres_periodes_horloge_injectee(tmp_path):
    racine = deux_mois(tmp_path)
    out = tmp_path / "out"
    assert lancer(racine, out, "--avant-apres", "2026-12-01", aujourdhui=date(2026, 12, 20)) == 0
    comp = json.loads((out / "comparaison.json").read_text(encoding="utf-8"))
    assert (comp["A"]["du"], comp["A"]["au"]) == ("2026-11-01", "2026-11-30")
    assert (comp["B"]["du"], comp["B"]["au"]) == ("2026-12-01", "2026-12-20")
    assert (comp["A"]["n"], comp["B"]["n"]) == (10, 10)


def test_periodes_avant_apres_pure():
    a, b = mc.periodes_avant_apres(date(2026, 12, 1), date(2026, 12, 20))
    assert a == (date(2026, 11, 1), date(2026, 11, 30))
    assert b == (date(2026, 12, 1), date(2026, 12, 20))


def test_arbre_d_un_seul_appel_non_compte(tmp_path):
    racine = faux_projet(tmp_path, [("2026-11-10", 1.0)] * 5)
    for f in (racine.rglob("agent-dev*.jsonl")):
        f.write_text(f.read_text(encoding="utf-8").splitlines()[0] + "\n", encoding="utf-8")
    out = tmp_path / "out"
    assert lancer(racine, out, "--comparer", "2026-11-01..2026-11-30", "2026-12-01..2026-12-31") == 0
    comp = json.loads((out / "comparaison.json").read_text(encoding="utf-8"))
    assert comp["A"]["n"] == 0


def test_du_au_filtrent_arbres_csv_bornes_incluses(tmp_path):
    racine = faux_projet(tmp_path, [("2026-11-09", 1.0), ("2026-11-10", 2.0), ("2026-11-20", 3.0), ("2026-11-21", 4.0)])
    out = tmp_path / "out"
    assert lancer(racine, out, "--du", "2026-11-10", "--au", "2026-11-20") == 0
    with (out / "arbres.csv").open(encoding="utf-8", newline="") as f:
        couts_ = sorted(float(r["cout_usd"]) for r in csv.DictReader(f))
    assert couts_ == [2.0, 3.0]
    assert not (out / "comparaison.json").exists()
    assert "## Avant / après" not in (out / "resume.md").read_text(encoding="utf-8")


def test_sans_options_pas_de_section_ni_de_json(tmp_path):
    racine = deux_mois(tmp_path)
    out = tmp_path / "out"
    assert lancer(racine, out) == 0
    assert not (out / "comparaison.json").exists()
    assert "Avant / après" not in (out / "resume.md").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "args",
    [
        ["--comparer", "2026-11-01..2026-11-30", "2026-12-01"],
        ["--comparer", "2026-11-30..2026-11-01", "2026-12-01..2026-12-31"],
        ["--du", "2026-13-01"],
        ["--avant-apres", "2026-12-01", "--comparer", "2026-11-01..2026-11-30", "2026-12-01..2026-12-31"],
        ["--du", "2026-11-01", "--avant-apres", "2026-12-01"],
        ["--du", "2026-12-01", "--au", "2026-11-01"],
        ["--avant-apres", "2999-01-01"],
    ],
)
def test_arguments_invalides(tmp_path, args):
    with pytest.raises(SystemExit) as e:
        lancer(tmp_path / "projects", tmp_path / "out", *args)
    assert e.value.code == 2
