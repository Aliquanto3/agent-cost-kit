"""Impact environnemental de mesurer_couts.py : méthodes ecologits (sortie seule) et impactia (entrée comptée)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import mesurer_couts as mc

# Valeurs de la version 0.8.0 (sortie seule), mix USA : (modèle, sortie, énergie Wh min-max, GWP gCO2e min-max).
ANCIENS = [
    ("claude-opus-5-5", 1000, (4.778044014590133, 9.792504712723275), (2.289455745431124, 4.676421444182033)),
    ("claude-sonnet-5-5", 2500, (4.165020787724337, 7.076478495470172), (1.9858911460610258, 3.365680617542787)),
    ("claude-haiku-5-5", 10000, (0.8318457433960033, 2.316363904172596), (0.3949932610345876, 1.096090987578126)),
]


@pytest.mark.parametrize(("modele", "sortie", "energie", "gwp"), ANCIENS)
def test_ecologits_identique_a_la_version_precedente(modele, sortie, energie, gwp):
    i = mc.impact(modele, sortie, methode="ecologits", entree=50_000, lu=900_000, appels=7)
    assert (i["energie_wh"]["min"], i["energie_wh"]["max"]) == energie  # bit à bit
    assert (i["gwp_gco2e"]["min"], i["gwp_gco2e"]["max"]) == gwp


def test_methode_par_defaut_impactia():
    assert mc.METHODE_DEFAUT == "impactia"
    assert mc.impact("claude-opus-5-5", 100, entree=10_000) == mc.impact("claude-opus-5-5", 100, entree=10_000, methode="impactia")
    with pytest.raises(ValueError):
        mc.impact("claude-opus-5-5", 100, methode="autre")


@pytest.mark.parametrize("modele", ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5", "claude-fable-5-1"])
def test_impactia_monotone_en_tokens_d_entree(modele):
    precedent = None
    for entree in (0, 1_000, 10_000, 100_000, 500_000):
        i = mc.impact(modele, 500, entree=entree, appels=1)
        if precedent:
            for g in mc.GRANDEURS:
                for b in ("min", "max"):
                    assert i[g][b] > precedent[g][b]
        precedent = i
    eco = mc.impact(modele, 500, methode="ecologits")
    for g in mc.GRANDEURS:
        assert precedent[g]["max"] > eco[g]["max"]


def test_lecture_du_cache_zero_en_borne_basse_complete_en_borne_haute():
    sans = mc.impact("claude-opus-5-5", 2000, entree=1_000, appels=1)
    lu = mc.impact("claude-opus-5-5", 2000, entree=1_000, lu=200_000, appels=1)
    comme_entree = mc.impact("claude-opus-5-5", 2000, entree=201_000, appels=1)
    for g in mc.GRANDEURS:
        assert lu[g]["min"] == sans[g]["min"]
        assert lu[g]["max"] == pytest.approx(comme_entree[g]["max"], rel=1e-12)
        assert lu[g]["max"] > sans[g]["max"]


# Valeurs produites par la librairie de la PR (ecologits@4c552f64, compute_llm_impacts, tps=None, mix USA,
# TTFT du script, voir bancs/impactia_ecart.py) : (modèle, sortie, entrée, énergie Wh, GWP gCO2e, eau L), min-max.
REFERENCES_PR = [
    ("claude-opus-5-5", 2000, 100_000, (11.05919801346913, 21.719486124478102), (5.510322126148022, 10.662169076093926), (0.03595750101702426, 0.08706073112061262)),
    ("claude-sonnet-5-5", 300, 25_000, (0.6273223903673764, 1.0016906515412078), (0.3167422504205973, 0.49652704451833884), (0.0020396547256107222, 0.00401519262380596)),
    ("claude-haiku-5-5", 100, 500_000, (0.108012842361156, 0.23203667355723095), (0.0643799696893649, 0.13554799629941713), (0.00035118928916208334, 0.0009300994660237554)),
    ("claude-opus-5-5", 0, 10_000, (0.09772676426398107, 0.10220964335865908), (0.0592171641107755, 0.06094038283476973), (0.00031774548399737796, 0.00040969874827532317)),
]


@pytest.mark.parametrize(("modele", "sortie", "entree", "energie", "gwp", "eau"), REFERENCES_PR)
def test_impactia_reproduit_la_librairie_de_la_pr(modele, sortie, entree, energie, gwp, eau):
    i = mc.impact(modele, sortie, entree=entree, appels=1)
    for g, attendu in (("energie_wh", energie), ("gwp_gco2e", gwp), ("eau_l", eau)):
        assert (i[g]["min"], i[g]["max"]) == pytest.approx(attendu, rel=1e-9)
    assert mc.ttft("claude-opus-5-5") == 2.68


def test_ttft_repli_par_famille():
    assert mc.ttft("claude-sonnet-5-5-20261001") == 2.21
    assert mc.ttft("claude-opus-4-1") == mc.TTFT_FAMILLE["opus"]
    assert mc.ttft("gemini-4-neon-xhigh") == 3.27
    assert mc.ttft("modele-inconnu") is None


def test_modele_inconnu_sans_repli_silencieux():
    assert mc.parametres("modele-inconnu") is None
    assert mc.impact("modele-inconnu", 100, methode="ecologits") is None
    assert mc.impact("modele-inconnu", 100, entree=1000, appels=1, methode="impactia") is None
    appels = [
        {"modele": "claude-opus-5-5", "sortie": 100, "entree": 500, "ecrit_5m": 0, "ecrit_1h": 0, "lu": 0},
        {"modele": "modele-inconnu", "sortie": 200, "entree": 800, "ecrit_5m": 0, "ecrit_1h": 0, "lu": 400},
    ]
    total = mc.impact_appels(appels, mc.MIX_DEFAUT, "ecologits")
    seul = mc.impact("claude-opus-5-5", 100, mc.MIX_DEFAUT, methode="ecologits")
    assert total == seul
    ne = mc.impact_non_estime(appels, "ecologits")
    assert ne == {"appels": 1, "entree": 800, "lu": 400, "sortie": 200, "tokens": 1400, "modeles": ["modele-inconnu"]}


def test_impact_gemini_4_et_pue_google():
    assert mc.parametres("gemini-4-neon-xhigh") == (375, 375, 38, 112)
    assert mc.pue_wue("gemini-4-neon-xhigh") == ((1.09, 1.09), (0.999, 0.999))
    eco = mc.impact("gemini-4-neon-xhigh", 1000, methode="ecologits")
    imp = mc.impact("gemini-4-neon-xhigh", 1000, entree=50_000, lu=200_000, appels=1, methode="impactia")
    assert eco is not None and imp is not None
    assert 0 < eco["gwp_gco2e"]["min"] < eco["gwp_gco2e"]["max"]
    assert imp["gwp_gco2e"]["max"] > imp["gwp_gco2e"]["min"] > eco["gwp_gco2e"]["min"]


def test_impact_appels_compte_entree_ecriture_lecture_et_appels():
    base = {"modele": "claude-sonnet-5-5", "sortie": 300, "entree": 10, "ecrit_5m": 2_000, "ecrit_1h": 1_000, "lu": 40_000}
    total = mc.impact_appels([base, base], mc.MIX_DEFAUT)
    attendu = mc.impact("claude-sonnet-5-5", 600, entree=6_020, lu=80_000, appels=2)
    assert total["gwp_gco2e"]["max"] == pytest.approx(attendu["gwp_gco2e"]["max"], rel=1e-12)
    eco = mc.impact_appels([base, base], mc.MIX_DEFAUT, "ecologits")
    assert eco["gwp_gco2e"] == mc.impact("claude-sonnet-5-5", 600, methode="ecologits")["gwp_gco2e"]


def test_parametres_modeles_vibe():
    # coefficients des poids ouverts (tarifs.json, ecologits.parametres) : plus long préfixe, sinon famille
    assert mc.parametres("mistral-large-4-0") == (1050, 1050, 52, 52)
    assert mc.parametres("zai-glm-5-3") == (744, 753, 40, 40)
    assert mc.parametres("zai-glm-5-3-flash-vibe-free") == (320, 320, 18, 18)  # flash plus long que zai-glm-5-3
    # 8 Md actifs au prefill, 16 Md au décodage : seule la sortie passe par les paramètres actifs
    assert mc.parametres("deepseek-v4-1-flash-1017") == (552, 552, 16, 16)
    assert mc.parametres("deepseek-modele-pas-encore-la") == (552, 552, 16, 16)  # repli famille deepseek
    # Large 3 et Small 4 ont leurs propres paramètres : pas le repli famille (Large 4, ~1 050 Md)
    assert mc.parametres("mistral-large-3-0") == (675, 675, 39, 41)
    assert mc.parametres("mistral-small-4-0") == (119, 119, 6.5, 6.5)
    petit = mc.impact("mistral-small-4-0", 1000)["energie_wh"]["max"]
    assert petit < mc.impact("mistral-large-4-0", 1000)["energie_wh"]["max"] / 3
    assert mc.parametres("mistral-modele-pas-encore-la") == (1050, 1050, 52, 52)  # repli famille mistral
    assert mc.parametres("glm-modele-pas-encore-la") == (320, 753, 18, 40)  # repli famille glm
    # Mistral 5 Flash et Nano ont leurs propres paramètres (poids ouverts relevés le 2026-12-17) : pas le repli Large 4
    assert mc.parametres("mistral-5-0-flash") == (422.1, 422.1, 24.1, 24.1)
    assert mc.parametres("mistral-5-0-nano") == (95.2, 95.2, 6.7, 6.7)
    assert mc.ttft("mistral-large-4-0") == 1.11
    assert mc.ttft("mistral-5-0-flash") == 1.11  # pas de médiane publique au 2026-12-17 : repli famille mistral
    assert mc.ttft("mistral-5-0-nano") == 1.11
    assert mc.ttft("zai-glm-5-3") == 0.5
    assert mc.ttft("zai-glm-5-3-flash-vibe-free") == 0.5  # préfixe zai-glm-5-3
    assert mc.ttft("deepseek-v4-1-flash-1017") == 0.5
    assert mc.ttft("deepseek-modele-pas-encore-la") == 0.5  # repli famille deepseek
    # Modèles hébergés par Mistral (Vibe) : PUE/WUE Mistral, pas Anthropic.
    assert mc.pue_wue("mistral-large-4-0") == ((1.16, 1.16), (0.09, 0.09))
    assert mc.pue_wue("deepseek-v4-1-flash-1017") == ((1.16, 1.16), (0.09, 0.09))
    assert mc.pue_wue("zai-glm-5-3-flash-vibe-free") == ((1.16, 1.16), (0.09, 0.09))


def test_resume_signale_les_modeles_non_estimes_sans_repli_opus(tmp_path):
    assert mc.impact("claude-mythos-5", 1000) is None
    ne = {"appels": 2, "entree": 1000, "lu": 500, "sortie": 100, "tokens": 1600, "modeles": ["claude-mythos-5"]}
    mc.resume(tmp_path, tmp_path, [], [], {}, mc.MIX_DEFAUT, non_estimes=ne, tokens_total=3200)
    texte = (tmp_path / "resume.md").read_text(encoding="utf-8")
    assert "Impact environnemental non estimé (modèles absents d'EcoLogits) : 1,600 tokens (50.0% des tokens) sur 2 appels : `claude-mythos-5`." in texte
    assert "estimés avec ceux d'Opus" not in texte
    assert "TTFT d'Opus" not in texte
