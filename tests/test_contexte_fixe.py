"""Contexte fixe (scripts/contexte_fixe.py) et tarif par appel (mesurer_couts.tarif_appel)."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "scripts"))
import contexte_fixe as cf
import mesurer_couts as mc

SCRIPT = RACINE / "scripts" / "contexte_fixe.py"
FIXTURES = RACINE / "tests" / "fixtures" / "contexte-fixe"
FIN = "2026-12-10T00:00:00Z"


def installer(tmp_path: Path, fixture: str | None = None) -> tuple[Path, Path]:
    """Un projet et une racine de transcriptions réels sous tmp_path ; copie la fixture dans le dossier encodé."""
    projet = tmp_path / "proj"
    projet.mkdir()
    racine = tmp_path / "racine"
    dossier = mc.dossier_transcriptions(projet, racine)
    if fixture:
        shutil.copytree(FIXTURES / fixture, dossier)
    else:
        dossier.mkdir(parents=True)
    return projet, racine


def lancer(projet: Path, racine: Path, out: Path, *extra: str) -> tuple[subprocess.CompletedProcess, dict | None]:
    r = subprocess.run(
        [sys.executable, str(SCRIPT), "--projet", str(projet), "--racine", str(racine), "--out", str(out), "--fin", FIN, *extra],
        capture_output=True, text=True, encoding="utf-8", check=False,
    )
    fichier = out / "contexte-fixe.json"
    return r, (json.loads(fichier.read_text(encoding="utf-8")) if fichier.exists() else None)


def usage(entree: int, ecrit: int, lu: int, sortie: int) -> dict:
    return {
        "input_tokens": entree,
        "cache_creation_input_tokens": ecrit,
        "cache_creation": {"ephemeral_5m_input_tokens": ecrit, "ephemeral_1h_input_tokens": 0},
        "cache_read_input_tokens": lu,
        "output_tokens": sortie,
    }


def appel(minute: int, mid: str, u: dict, contenu: list | None = None) -> dict:
    return {
        "type": "assistant",
        "timestamp": f"2026-12-08T10:{minute:02d}:00.000Z",
        "message": {"id": mid, "role": "assistant", "model": "claude-sonnet-5-5",
                    "content": contenu or [{"type": "text", "text": "ok"}], "usage": u},
    }


def attachement(minute: int, a: dict) -> dict:
    return {"type": "attachment", "timestamp": f"2026-12-08T10:{minute:02d}:00.000Z", "attachment": a}


def ecrire(chemin: Path, lignes: list[dict]) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text("\n".join(json.dumps(x) for x in lignes) + "\n", encoding="utf-8")


def agent_main(json_: dict) -> dict:
    return next(a for a in json_["agents"] if a["type"] == "MAIN")


# --- critère 1 : poids par source, reste estimé positif, inutilisés ---------------------------------------------


def test_poids_de_chaque_source_et_capacites_sans_usage(tmp_path):
    projet, racine = installer(tmp_path, "complete")
    r, donnees = lancer(projet, racine, tmp_path / "out")
    assert r.returncode == 0, r.stderr
    main = agent_main(donnees)
    # 3500 / 1400 caractères, fourchette sans calibration : 4,0 à 2,2 caractères par token
    assert main["sources"]["prompt"] == {"caracteres": 3500, "tokens_min": 875, "tokens_max": 1591, "cout_usd": main["sources"]["prompt"]["cout_usd"]}
    assert (main["sources"]["instructions"]["caracteres"], main["sources"]["instructions"]["tokens_min"]) == (1400, 350)
    assert main["sources"]["skills"]["caracteres"] == 147  # 55 + 56 + 36 : chaque ligne et son saut de ligne
    assert main["sources"]["mcp"]["caracteres"] == len("## srv-used\n" + "u" * 300) + len("## srv-idle\n" + "d" * 500)
    assert main["sources"]["outils"]["caracteres"] == len("mcp__srv-used__lire") + len("mcp__srv-idle__ecrire") + 2
    # reste : 9000 - parties mesurées, estimé et positif
    assert main["reste"]["estime"] is True
    assert main["reste"]["tokens_min"] > 0
    assert main["reste"]["tokens_max"] > main["reste"]["tokens_min"]
    # skill-sub est invoqué par le sous-agent seulement : il compte comme utilisé ; srv-used est appelé
    assert sorted((c["genre"], c["nom"]) for c in donnees["sans_usage_observe"]) == [("mcp", "srv-idle"), ("skill", "skill-idle")]
    assert len(donnees["sans_usage_observe"]) == 2


def test_rapport_dit_aucun_usage_observe_jamais_inutile(tmp_path):
    projet, racine = installer(tmp_path, "complete")
    lancer(projet, racine, tmp_path / "out")
    md = (tmp_path / "out" / "contexte-fixe.md").read_text(encoding="utf-8")
    assert "Aucun usage observé" in md
    assert "inutile" not in md.lower()
    assert "`skill-idle`" in md and "`srv-idle`" in md
    assert "`skill-sub`" not in md and "`srv-used`" not in md


# --- critère 2 : aucune entrée attachment ---------------------------------------------------------------------


def test_sans_attachement_indisponible_et_code_zero(tmp_path):
    projet, racine = installer(tmp_path, "sans-attachement")
    r, donnees = lancer(projet, racine, tmp_path / "out")
    assert r.returncode == 0, r.stderr
    main = agent_main(donnees)
    assert main["sources"] == {s: None for s in cf.SOURCES}
    assert main["reste"] is None
    assert main["cout_usd"] is None
    assert main["appels"] == 2
    assert donnees["sans_usage_observe"] == []
    md = (tmp_path / "out" / "contexte-fixe.md").read_text(encoding="utf-8")
    assert md.count("indisponible") >= 6
    assert "| Prompt système | indisponible | indisponible |" in md


# --- critère 3 : coût chiffré à la main --------------------------------------------------------------------------


def test_cout_du_contexte_fixe_huit_lectures_deux_ecritures(tmp_path):
    projet, racine = installer(tmp_path)
    lignes = [attachement(0, {"type": "prompt_snapshot", "systemPrompt": ["s" * 4000]})]
    for i in range(1, 11):
        ecrit = 12000 if i in (1, 6) else 100
        lu = 0 if i == 1 else 12000
        lignes.append(appel(i, f"m{i}", usage(0, ecrit, lu, 20)))
    ecrire(mc.dossier_transcriptions(projet, racine) / "cccc3333.jsonl", lignes)
    r, donnees = lancer(projet, racine, tmp_path / "out")
    assert r.returncode == 0, r.stderr
    # Sonnet 5.5 : lecture 0,10 $/Mtok, écriture 5 min 2,50 $/Mtok (2,00 x 1,25)
    # 8 x 12 000 x 0,10 / 1e6 + 2 x 12 000 x 2,50 / 1e6 = 0,0096 + 0,06
    assert agent_main(donnees)["cout_usd"] == pytest.approx(0.0696, abs=1e-9)
    assert agent_main(donnees)["appels"] == 10


# --- critère 4 : serveur ajouté au 4e appel ------------------------------------------------------------------------


def test_serveur_ajoute_au_quatrieme_appel(tmp_path):
    chemin = tmp_path / "s.jsonl"
    lignes = [
        attachement(0, {"type": "mcp_instructions_delta", "addedNames": ["srv-a"], "addedBlocks": ["## srv-a\n" + "a" * 100]}),
        attachement(0, {"type": "deferred_tools_delta", "addedNames": ["mcp__srv-a__x"], "addedLines": ["mcp__srv-a__x"]}),
        appel(1, "m1", usage(0, 5000, 0, 5)),
        appel(2, "m2", usage(0, 0, 5000, 5)),
        appel(3, "m3", usage(0, 0, 5000, 5)),
        attachement(3, {"type": "mcp_instructions_delta", "addedNames": ["srv-b"], "addedBlocks": ["## srv-b\n" + "b" * 200]}),
        attachement(3, {"type": "deferred_tools_delta", "addedNames": ["mcp__srv-b__y"], "addedLines": ["mcp__srv-b__y"]}),
        appel(4, "m4", usage(0, 0, 5000, 5)),
        appel(5, "m5", usage(0, 0, 5000, 5)),
    ]
    ecrire(chemin, lignes)
    etats = cf.lire_transcription(chemin)["etats"]
    for mid in ("m1", "m2", "m3"):
        assert set(cf.serveurs_de_etat(etats[mid])) == {"srv-a"}
        assert etats[mid]["mcp"] == {"srv-a": len("## srv-a\n") + 100}
    for mid in ("m4", "m5"):
        assert cf.serveurs_de_etat(etats[mid]) == {
            "srv-a": len("## srv-a\n") + 100 + len("mcp__srv-a__x") + 1,
            "srv-b": len("## srv-b\n") + 200 + len("mcp__srv-b__y") + 1,
        }


# --- critère 5 : nom de serveur contenant « __ » ---------------------------------------------------------------------


def test_serveur_a_double_soulignement_appele_n_est_pas_cite(tmp_path):
    projet, racine = installer(tmp_path)
    lignes = [
        attachement(0, {"type": "prompt_snapshot", "systemPrompt": ["s" * 400]}),
        attachement(0, {"type": "mcp_instructions_delta", "addedNames": ["mon__serveur", "autre"],
                        "addedBlocks": ["## mon__serveur\nx", "## autre\ny"]}),
        attachement(0, {"type": "deferred_tools_delta", "addedNames": ["mcp__mon__serveur__lire", "mcp__autre__ecrire"],
                        "addedLines": ["mcp__mon__serveur__lire", "mcp__autre__ecrire"]}),
        appel(1, "m1", usage(0, 3000, 0, 5), [{"type": "tool_use", "id": "t", "name": "mcp__mon__serveur__lire", "input": {}}]),
        appel(2, "m2", usage(0, 0, 3000, 5)),
    ]
    ecrire(mc.dossier_transcriptions(projet, racine) / "dddd4444.jsonl", lignes)
    r, donnees = lancer(projet, racine, tmp_path / "out")
    assert r.returncode == 0, r.stderr
    assert [(c["genre"], c["nom"]) for c in donnees["sans_usage_observe"]] == [("mcp", "autre")]


def test_serveur_de_prefere_le_plus_long_serveur_connu():
    assert cf.serveur_de("mcp__mon__serveur__lire", {"mon", "mon__serveur"}) == "mon__serveur"
    assert cf.serveur_de("mcp__a__b__c", set()) == "a__b"  # repli : dernier « __ »
    assert cf.serveur_de("Read", {"mon"}) is None
    assert cf.serveur_de("mcp__plugin_x_docs__search", {"plugin:x:docs"}) == "plugin:x:docs"


# --- calibration, bornes, plafond de candidats ------------------------------------------------------------------------


def test_calibration_par_difference(tmp_path):
    projet, racine = installer(tmp_path)
    liste = "\n".join(f"- skill-{i}: " + "d" * 20 for i in range(2))
    lignes = [
        attachement(0, {"type": "prompt_snapshot", "systemPrompt": ["s" * 400]}),
        appel(1, "m1", usage(0, 5000, 0, 100)),
        attachement(1, {"type": "skill_listing", "content": liste, "names": ["skill-0", "skill-1"], "isInitial": False}),
        appel(2, "m2", usage(0, 0, 5000 + 100 + 10, 5)),
    ]
    ecrire(mc.dossier_transcriptions(projet, racine) / "eeee5555.jsonl", lignes)
    r, donnees = lancer(projet, racine, tmp_path / "out")
    assert r.returncode == 0, r.stderr
    # contenu de 63 caractères (2 lignes de 31 + un saut de ligne) ; hausse de 10 tokens : 6,3 car/token
    assert donnees["conversion"] == {"car_par_token_min": 6.3, "car_par_token_max": 6.3, "cas_calibration": 1}
    # l'état compte 64 caractères (chaque ligne et son saut de ligne) : 64 / 6,3 = 10 tokens, sans fourchette
    assert agent_main(donnees)["sources"]["skills"]["tokens_min"] == 10
    assert agent_main(donnees)["sources"]["skills"]["tokens_max"] == 10


def test_reste_borne_haute_quand_le_bas_est_negatif(tmp_path):
    projet, racine = installer(tmp_path)
    lignes = [
        attachement(0, {"type": "prompt_snapshot", "systemPrompt": ["s" * 30000]}),
        appel(1, "m1", usage(0, 9000, 0, 5)),
    ]
    ecrire(mc.dossier_transcriptions(projet, racine) / "ffff6666.jsonl", lignes)
    r, donnees = lancer(projet, racine, tmp_path / "out")
    assert r.returncode == 0, r.stderr
    # 30 000 caractères : 7 500 à 13 636 tokens ; 9 000 - 7 500 = 1 500 en haut, 9 000 - 13 636 < 0 en bas
    reste = agent_main(donnees)["reste"]
    assert reste["tokens_min"] is None
    assert reste["tokens_max"] == 1500
    md = (tmp_path / "out" / "contexte-fixe.md").read_text(encoding="utf-8")
    assert "≤ 1 500 (estimé)" in md


def test_au_plus_dix_candidats_classes_par_gain(tmp_path):
    projet, racine = installer(tmp_path)
    noms = [f"skill-{i:02d}" for i in range(12)]
    contenu = "\n".join(f"- {n}: " + "d" * (10 + 100 * i) for i, n in enumerate(noms))
    lignes = [
        attachement(0, {"type": "prompt_snapshot", "systemPrompt": ["s" * 400]}),
        attachement(0, {"type": "skill_listing", "content": contenu, "names": noms, "isInitial": True}),
        appel(1, "m1", usage(0, 9000, 0, 5)),
        appel(2, "m2", usage(0, 0, 9000, 5)),
    ]
    ecrire(mc.dossier_transcriptions(projet, racine) / "gggg7777.jsonl", lignes)
    r, donnees = lancer(projet, racine, tmp_path / "out")
    assert r.returncode == 0, r.stderr
    candidats = donnees["sans_usage_observe"]
    assert len(candidats) == 10
    assert [c["nom"] for c in candidats] == [f"skill-{i:02d}" for i in range(11, 1, -1)]  # les plus lourds d'abord


def test_commande_tapee_compte_comme_invocation(tmp_path):
    projet, racine = installer(tmp_path)
    lignes = [
        attachement(0, {"type": "prompt_snapshot", "systemPrompt": ["s" * 400]}),
        attachement(0, {"type": "skill_listing", "content": "- tape: x\n- jamais: y", "names": ["tape", "jamais"], "isInitial": True}),
        {"type": "user", "timestamp": "2026-12-08T10:00:30.000Z",
         "message": {"role": "user", "content": "<command-name>/tape</command-name>\n<command-args></command-args>"}},
        appel(1, "m1", usage(0, 3000, 0, 5)),
    ]
    ecrire(mc.dossier_transcriptions(projet, racine) / "hhhh8888.jsonl", lignes)
    r, donnees = lancer(projet, racine, tmp_path / "out")
    assert r.returncode == 0, r.stderr
    assert [c["nom"] for c in donnees["sans_usage_observe"]] == ["jamais"]


def test_periode_exclut_les_appels_anciens(tmp_path):
    projet, racine = installer(tmp_path)
    lignes = [
        attachement(0, {"type": "prompt_snapshot", "systemPrompt": ["s" * 400]}),
        appel(1, "m1", usage(0, 3000, 0, 5)),
    ]
    ecrire(mc.dossier_transcriptions(projet, racine) / "iiii9999.jsonl", lignes)
    # 2026-12-08 est à deux jours de FIN : une période d'un jour ne la retient pas
    _, un_jour = lancer(projet, racine, tmp_path / "o1", "--jours", "1")
    _, trois_jours = lancer(projet, racine, tmp_path / "o3", "--jours", "3")
    assert agent_main(un_jour)["appels"] == 0
    assert agent_main(trois_jours)["appels"] == 1


def test_aucune_transcription_code_un(tmp_path):
    projet = tmp_path / "proj"
    projet.mkdir()
    r, donnees = lancer(projet, tmp_path / "vide", tmp_path / "out")
    assert r.returncode == 1
    assert donnees is None


# --- tarif_appel (mesurer_couts) -----------------------------------------------------------------------------------------


def appel_tarif(modele: str, **champs) -> dict:
    return {"modele": modele, "geo": None, "entree": 0, "ecrit_5m": 0, "ecrit_1h": 0, "lu": 0, **champs}


def test_tarif_appel_sonnet():
    t = mc.tarif_appel(appel_tarif("claude-sonnet-5-5"))
    assert (t["entree"], t["sortie"], t["lecture"]) == (2.0, 10.0, 0.1)
    assert (t["ecriture_5m"], t["ecriture_1h"]) == (2.5, 4.0)
    assert t["ecriture"] == {"5m": 1.25, "1h": 2.0}


def test_tarif_appel_long_contexte_haiku():
    court = mc.tarif_appel(appel_tarif("claude-haiku-5-5", lu=100_000))
    long = mc.tarif_appel(appel_tarif("claude-haiku-5-5", lu=100_001))
    assert (court["entree"], court["lecture"]) == (0.1, 0.01)
    assert (long["entree"], long["sortie"], long["lecture"]) == (0.5, 2.5, 0.05)
    assert long["ecriture_5m"] == pytest.approx(0.625)


def test_tarif_appel_facteur_us_et_tarif_sans_ecriture_distincte():
    us = mc.tarif_appel(appel_tarif("claude-sonnet-5-5", geo="us"))
    assert us["entree"] == pytest.approx(2.0 * mc.GEO_US_FACTEUR)
    assert us["sortie"] == pytest.approx(10.0 * mc.GEO_US_FACTEUR)
    mistral = mc.tarif_appel(appel_tarif("mistral-large-3"))
    assert mistral["ecriture_5m"] == mistral["entree"] == mistral["ecriture_1h"]


def test_tarif_appel_alias_vibe_inconnu_sans_tarif():
    assert mc.tarif_appel(appel_tarif("claude-sonnet-5-5", source="vibe-alias-inconnu")) is None


# --- revue passe 1 : bruit de calibration, reste jamais négatif, formes atypiques ---------------------------------


def test_attachement_inconnu_dans_l_intervalle_ecarte_la_calibration(tmp_path):
    projet, racine = installer(tmp_path)
    liste = "\n".join(f"- skill-{i}: " + "d" * 20 for i in range(2))
    lignes = [
        attachement(0, {"type": "prompt_snapshot", "systemPrompt": ["s" * 400]}),
        appel(1, "m1", usage(0, 5000, 0, 100)),
        attachement(1, {"type": "skill_listing", "content": liste, "names": ["skill-0", "skill-1"], "isInitial": False}),
        attachement(1, {"type": "date_change", "texte": "x" * 8000}),
        appel(2, "m2", usage(0, 0, 5000 + 100 + 4000, 5)),
    ]
    ecrire(mc.dossier_transcriptions(projet, racine) / "abab1212.jsonl", lignes)
    r, donnees = lancer(projet, racine, tmp_path / "out")
    assert r.returncode == 0, r.stderr
    # sans le bruit compté, 63 / 4 000 donnerait 0,016 car/token ; le cas est écarté : repli 2,2 à 4,0
    assert donnees["conversion"] == {"car_par_token_min": 2.2, "car_par_token_max": 4.0, "cas_calibration": 0}


def test_reste_jamais_negatif_meme_en_borne_haute(tmp_path):
    projet, racine = installer(tmp_path)
    lignes = [
        attachement(0, {"type": "prompt_snapshot", "systemPrompt": ["s" * 40000]}),
        appel(1, "m1", usage(0, 5000, 0, 5)),
    ]
    ecrire(mc.dossier_transcriptions(projet, racine) / "cdcd3434.jsonl", lignes)
    r, donnees = lancer(projet, racine, tmp_path / "out")
    assert r.returncode == 0, r.stderr
    # 40 000 caractères : 10 000 à 18 182 tokens, au-dessus des 5 000 du prompt : reste borné à 0
    reste = agent_main(donnees)["reste"]
    assert (reste["tokens_min"], reste["tokens_max"], reste["cout_usd"]) == (None, 0, 0.0)
    md = (tmp_path / "out" / "contexte-fixe.md").read_text(encoding="utf-8")
    assert "≤ 0 (estimé)" in md
    assert "-" not in md.split("Reste")[1].split("\n")[0]


def test_formes_atypiques_ne_font_pas_planter(tmp_path):
    projet, racine = installer(tmp_path)
    lignes = [
        attachement(0, {"type": "prompt_snapshot", "systemPrompt": ["s" * 40, {"type": "text"}, 7]}),
        attachement(0, {"type": "instructions", "files": {"CLAUDE.md": "x"}}),
        attachement(0, {"type": "instructions", "files": ["brut", {"path": "A.md", "content": "a" * 10}]}),
        appel(1, "m1", usage(0, 5000, 0, 5)),
    ]
    ecrire(mc.dossier_transcriptions(projet, racine) / "efef5656.jsonl", lignes)
    r, donnees = lancer(projet, racine, tmp_path / "out")
    assert r.returncode == 0, r.stderr
    assert agent_main(donnees)["sources"]["instructions"]["caracteres"] == 10
