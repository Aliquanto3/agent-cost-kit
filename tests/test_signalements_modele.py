"""0.41.0 : tarif repris d'une version plus ancienne, et changement de modèle dans un fil."""

from __future__ import annotations

import csv
import json
import sys
from argparse import Namespace
from datetime import timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import bilan_tokens as bt
import mesurer_couts as mc
from test_bilan_tokens import ligne

DEPOT = Path("C:/depot/projetC") if sys.platform == "win32" else Path("/depot/projetC")
OPUS_56, OPUS_55, OPUS_48 = "claude-opus-5-6", "claude-opus-5-5", "claude-opus-4-8"
TITRE = "## Changements de modèle dans un fil"


def evenement(ts, sous_type: str = "model_refusal_fallback", **champs) -> str:
    return json.dumps({"type": "system", "subtype": sous_type, "timestamp": ts, **champs})


def refus(ts: str, origine: str, repli: str) -> str:
    return evenement(ts, originalModel=origine, fallbackModel=repli)


def projet(tmp_path: Path, principal: list[str], sous_agents: dict[str, list[str]] | None = None) -> Path:
    racine = tmp_path / "projects"
    dossier = mc.dossier_transcriptions(DEPOT, racine)
    (dossier / "session01" / "subagents").mkdir(parents=True)
    (dossier / "session01.jsonl").write_text("\n".join(principal) + "\n", encoding="utf-8")
    for nom, lignes in (sous_agents or {}).items():
        (dossier / "session01" / "subagents" / f"agent-{nom}.jsonl").write_text("\n".join(lignes) + "\n", encoding="utf-8")
    return racine


def mesurer(tmp_path: Path, racine: Path, *options: str) -> str:
    out = tmp_path / "out"
    assert mc.main(["--projet", str(DEPOT), "--racine", str(racine), "--out", str(out), *options]) == 0
    return (out / "resume.md").read_text(encoding="utf-8")


def appel(minute: int, mid: str, modele: str) -> str:
    return ligne(f"2026-12-20T10:{minute:02d}:00Z", mid, modele)


@pytest.mark.parametrize(
    "modele, cle",
    [
        ("claude-opus-5-7", "claude-opus-5"),
        ("claude-opus-5-12[1m]", "claude-opus-5"),
        ("claude-opus-5-6", None),
        ("claude-opus-5-20261001", None),
        ("claude-opus-5-6[1m]", None),
        ("claude-opus-5-6-20261001", None),
        ("claude-opus-5", None),
        ("claude-opus-9", None),
        ("claude-sonnet-4-5-20250929", None),
        # « -0 » est la même version ; mistral-medium n'a pas de numéro à dépasser
        ("claude-opus-4-0", None),
        ("mistral-large-4-0", None),
        ("mistral-large-4-1t-a52b", None),
        ("mistral-medium-3-5", None),
    ],
)
def test_version_anterieure(modele, cle):
    assert mc.version_anterieure(modele) == cle


def test_tarif_ancien_averti_et_montant_inchange(tmp_path, capsys):
    racine = projet(tmp_path, [appel(0, "m1", "claude-opus-5-7")])
    resume = mesurer(tmp_path, racine)
    assert mc.prix("claude-opus-5-7") == mc.PRIX_MODELES["claude-opus-5"]
    assert ("- Attention : `claude-opus-5-7` est chiffré au tarif de `claude-opus-5`, une version plus ancienne ; "
            "complétez plugins/couts-session/donnees/tarifs.json.") in resume
    assert "claude-opus-5-7 est chiffré au tarif de claude-opus-5" in capsys.readouterr().err


@pytest.mark.parametrize("modele", ["claude-opus-5-6", "claude-opus-5-20261001", "claude-opus-5-6[1m]"])
def test_tarif_connu_sans_avertissement(tmp_path, capsys, modele):
    resume = mesurer(tmp_path, projet(tmp_path, [appel(0, "m1", modele)]))
    assert "version plus ancienne" not in resume
    assert "version plus ancienne" not in capsys.readouterr().err
    assert TITRE not in resume


def test_deux_changements_sans_refus(tmp_path):
    lignes = [appel(0, "m1", OPUS_56), appel(1, "m2", OPUS_55), appel(2, "m3", OPUS_55),
              # ligne répétée d'un même message.id et appel synthétique : ni appel de plus ni changement
              appel(2, "m3", OPUS_55), appel(3, "s1", "<synthetic>"), appel(4, "m4", OPUS_48)]
    resume = mesurer(tmp_path, projet(tmp_path, lignes))
    assert TITRE in resume
    assert ("- `session0` MAIN : changement de modèle `claude-opus-5-6` → `claude-opus-5-5`, 2026-12-20 10:01 UTC, "
            "2 appels sur `claude-opus-5-5`.\n") in resume
    assert ("- `session0` MAIN : changement de modèle `claude-opus-5-5` → `claude-opus-4-8`, 2026-12-20 10:04 UTC, "
            "1 appel sur `claude-opus-4-8`.\n") in resume
    assert "Cause : refus" not in resume


def test_cause_refus_seulement_a_son_endroit(tmp_path):
    lignes = [appel(0, "m1", OPUS_56), refus("2026-12-20T10:00:30Z", OPUS_56, OPUS_55),
              appel(1, "m2", OPUS_55), appel(5, "m3", OPUS_48)]
    chemin = mc.dossier_transcriptions(DEPOT, projet(tmp_path, lignes)) / "session01.jsonl"
    obtenus = mc.changements_modele(chemin, mc.appels(chemin), principal=True)
    assert [(c["vers"], c["cause"], c["appels"]) for c in obtenus] == [(OPUS_55, "refus", 1), (OPUS_48, None, 1)]


def test_evenement_ecrit_en_fin_de_tour(tmp_path):
    lignes = [appel(0, "m1", OPUS_56), appel(1, "m2", OPUS_55), appel(2, "m3", OPUS_55),
              refus("2026-12-20T10:03:00Z", OPUS_56 + "[1m]", OPUS_55)]
    resume = mesurer(tmp_path, projet(tmp_path, lignes))
    assert "2 appels sur `claude-opus-5-5`. Cause : refus (`model_refusal_fallback`)." in resume


@pytest.mark.parametrize(
    "ligne_systeme, cause",
    [
        (evenement("2026-12-20T10:00:30Z", original_model=OPUS_56, fallback_model=OPUS_55), "refus"),
        (evenement("2026-12-20T10:00:30Z"), "refus"),
        (evenement("2026-12-20T10:00:30"), "refus"),
        (evenement("2026-12-20T10:00:30Z", originalModel=OPUS_56, fallbackModel=OPUS_48), None),
        (evenement("2026-12-20T10:00:30Z", "model_fallback", originalModel=OPUS_56, fallbackModel=OPUS_55), None),
        (evenement(""), None),
        (evenement(None), None),
        (evenement("hier"), None),
        (evenement(12), None),
    ],
)
def test_evenement_variantes_et_horodatage_illisible(tmp_path, ligne_systeme, cause):
    lignes = [appel(0, "m1", OPUS_56), ligne_systeme, ligne("", "m0", OPUS_48), appel(1, "m2", OPUS_55)]
    resume = mesurer(tmp_path, projet(tmp_path, lignes))
    assert "`claude-opus-5-6` → `claude-opus-5-5`, 2026-12-20 10:01 UTC, 1 appel" in resume
    assert ("Cause : refus" in resume) == (cause == "refus")


def test_ecritures_d_un_meme_modele_sans_changement(tmp_path):
    lignes = [appel(0, "m1", OPUS_56), appel(1, "m2", OPUS_56 + "[1m]"), appel(2, "m3", OPUS_56 + "-20261001")]
    assert TITRE not in mesurer(tmp_path, projet(tmp_path, lignes))


def test_deux_fils_sur_deux_modeles_et_sidechain_sans_changement(tmp_path):
    annexe = json.loads(appel(1, "x1", OPUS_48))
    annexe["isSidechain"] = True
    racine = projet(tmp_path, [appel(0, "m1", OPUS_56), json.dumps(annexe), appel(2, "m2", OPUS_56)],
                    {"aaa": [appel(1, "a1", OPUS_55)], "bbb": [appel(3, "b1", OPUS_48)]})
    assert TITRE not in mesurer(tmp_path, racine)


def test_changement_dans_un_sous_agent(tmp_path, monkeypatch):
    monkeypatch.setattr(mc, "FUSEAU", timezone.utc)
    lignes = {"aaa": [appel(1, "a1", OPUS_56), appel(2, "a2", OPUS_55)]}
    racine = projet(tmp_path, [appel(0, "m1", OPUS_56)], lignes)
    resume = mesurer(tmp_path, racine, "--comparer", "2026-12-01..2026-12-10", "2026-12-11..2026-12-31")
    comparaison = json.loads((tmp_path / "out" / "comparaison.json").read_text(encoding="utf-8"))
    assert comparaison["changements_modele"] == [
        {"session": "session0", "agent": "aaa", "de": OPUS_56, "vers": OPUS_55,
         "heure": "2026-12-20T10:02:00Z", "appels": 1, "cause": None}
    ]
    assert resume.index(TITRE) < resume.index("## Impact environnemental")


def test_sans_cas_ni_section_ni_cle_et_cout_en_dur(tmp_path, monkeypatch):
    monkeypatch.setattr(mc, "FUSEAU", timezone.utc)
    racine = projet(tmp_path, [appel(0, "m1", OPUS_56)], {"aaa": [appel(1, "a1", OPUS_55)]})
    resume = mesurer(tmp_path, racine, "--comparer", "2026-12-01..2026-12-10", "2026-12-11..2026-12-31")
    assert "hangement" not in resume and "version plus ancienne" not in resume
    assert "changements_modele" not in json.loads((tmp_path / "out" / "comparaison.json").read_text(encoding="utf-8"))
    with (tmp_path / "out" / "agents.csv").open(encoding="utf-8-sig", newline="") as f:
        couts = [ligne_csv["cout_usd"] for ligne_csv in csv.DictReader(f)]
    # 1 000 en entrée à 4 $, 2 000 lus à 0,20 $, 100 en sortie (220 caractères / 2,2) à 20 $ : 0,0064 $
    assert couts == ["0.0064", "0.0064"]


def test_bilan_tokens_une_ligne(tmp_path, capsys):
    lignes = [appel(0, "m1", "claude-opus-5-7"), appel(1, "m2", OPUS_55), appel(2, "m3", OPUS_48)]
    racine = projet(tmp_path, lignes)
    # session reprise qui recopie l'ancienne : les changements ne comptent qu'une fois
    dossier = mc.dossier_transcriptions(DEPOT, racine)
    (dossier / "session02.jsonl").write_text("\n".join(lignes) + "\n", encoding="utf-8")
    options = Namespace(mois="2026-12", dossier=None, racine=racine, out=tmp_path / "out", machine="poste",
                        mix=mc.MIX_DEFAUT, methode=mc.METHODE_DEFAUT, langues="fr")
    assert bt.commande_collecte(options) == 0
    sortie = capsys.readouterr().out
    assert "Changements de modèle dans un fil : 2 (détail : mesurer_couts.py).\n" in sortie
    assert "Tarif d'une version plus ancienne : claude-opus-5-7 au tarif de claude-opus-5 (compléter tarifs.json).\n" in sortie


def test_bilan_tokens_muet_sans_cas(tmp_path, capsys):
    racine = projet(tmp_path, [appel(0, "m1", OPUS_56)], {"aaa": [appel(1, "a1", OPUS_55)]})
    options = Namespace(mois="2026-12", dossier=None, racine=racine, out=tmp_path / "out", machine="poste",
                        mix=mc.MIX_DEFAUT, methode=mc.METHODE_DEFAUT, langues="fr")
    assert bt.commande_collecte(options) == 0
    sortie = capsys.readouterr().out
    assert "Changements de modèle" not in sortie
    assert "version plus ancienne" not in sortie


CLAUDE_TARIFES = [m for m in mc.PRIX_MODELES if m.startswith("claude-")]


@pytest.mark.parametrize("table", [mc.PARAMETRES, mc.TTFT], ids=["parametres", "ttft_s"])
def test_modeles_tarifes_sans_repli_sur_une_version_plus_ancienne(table):
    fautifs = {}
    for modele in CLAUDE_TARIFES:
        cle = max((c for c in table if mc.prefixe(modele, c)), key=len, default=modele)
        if cle != modele:  # sans entrée du tout : repli de famille (dernière génération), pas une version plus ancienne
            fautifs[modele] = cle
    assert len(CLAUDE_TARIFES) >= 24
    assert fautifs == {}


def test_valeurs_reprises_en_dur():
    assert mc.ttft("claude-fable-5-2") == 3.89
    assert mc.ttft("claude-fable-5") == 3.58
    assert mc.parametres("claude-fable-5-2") == (1340, 1340, 134, 400)
    assert mc.parametres("claude-sonnet-5-6") == (293, 293, 29, 88)
    assert mc.parametres("claude-opus-4-8") == (670, 670, 67, 200)
    assert mc.parametres("claude-haiku-4-5") == (10, 35, 10, 35)


def _a(minute: int, modele: str, ecrit: int, lu: int, ttl: str = "5m") -> dict:
    return {"id": f"m{minute}", "modele": modele, "ts": f"2026-12-20T{10 + minute // 60}:{minute % 60:02d}:00Z", "entree": 0, "sortie": 0,
            "lu": lu, "ecrit_5m": ecrit if ttl == "5m" else 0, "ecrit_1h": ecrit if ttl == "1h" else 0}


# Écriture de 100 k tokens : Opus 5.5 et 5.6 à 4 $ l'entrée, 0,50 $ (5 min) ou 0,80 $ (1 h) ; lecture 0,02 $.
@pytest.mark.parametrize(
    "liste, expirations, reecriture, cout, contrefactuel",
    [
        # même modèle, 10 min de pause : expiration, qu'un cache d'une heure aurait évitée
        ([_a(0, OPUS_56, 100_000, 0), _a(10, OPUS_56, 100_000, 0)], 1, 0.5, 1.0, 0.82),
        # deux écritures d'un même identifiant : toujours une expiration
        ([_a(0, OPUS_56, 100_000, 0), _a(10, OPUS_56 + "[1m]", 100_000, 0)], 1, 0.5, 1.0, 0.82),
        # changement de modèle : ni expiration ni gain, les deux écritures auraient eu lieu à 1 h
        ([_a(0, OPUS_56, 100_000, 0), _a(10, OPUS_55, 100_000, 0)], 0, 0.0, 1.0, 1.6),
        # A -> B -> A, retour qui relit l'ancien cache : volumes gardés
        ([_a(0, OPUS_56, 100_000, 0), _a(1, OPUS_55, 100_000, 0), _a(2, OPUS_56, 0, 100_000)], 0, 0.0, 1.02, 1.62),
        # l'appel suivant sur le même modèle redevient comparable : expiration comptée
        ([_a(0, OPUS_56, 100_000, 0), _a(10, OPUS_55, 100_000, 0), _a(20, OPUS_55, 100_000, 0)], 1, 0.5, 1.5, 1.62),
        # TTL 1 h, retour après 10 min : pas de perte supposée à 5 min (0,02 $ lu, pas 0,50 $ réécrit)
        ([_a(0, OPUS_56, 100_000, 0, "1h"), _a(1, OPUS_55, 100_000, 0, "1h"), _a(11, OPUS_56, 1_000, 100_000, "1h")],
         0, 0.0, 1.628, 1.025),
    ],
)
def test_changement_de_modele_ni_expiration_ni_gain(liste, expirations, reecriture, cout, contrefactuel):
    c = mc.couts(liste)
    assert c["expirations"] == expirations
    assert c["reecriture"] == pytest.approx(reecriture)
    assert c["cout"] == pytest.approx(cout)
    assert c["contrefactuel"] == pytest.approx(contrefactuel)
