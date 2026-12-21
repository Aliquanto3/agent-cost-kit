"""Sessions Mistral Vibe dans mesurer_couts.py : lecture du journal, tarifs Mistral, garde-fou modèle inconnu."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import mesurer_couts as mc


def session_vibe(tmp_path: Path, modele: str = "mistral-large-4-0", records: list | None = None) -> Path:
    """Construit une fausse racine ~/.vibe/logs/session/unified avec une session et son journal."""
    racine = tmp_path / "unified"
    dossier = racine / "sess-0001"
    (dossier / "journal").mkdir(parents=True)
    (dossier / "meta.json").write_text(
        json.dumps(
            {
                "session_id": "sess-0001",
                "start_time": "2026-11-23T21:00:00+00:00",
                "title": "audit repos",
                "config": {"active_model": modele},
            }
        ),
        encoding="utf-8",
    )
    records = records or [
        {
            "sequence": 1,
            "payload": {
                "action_id": "a1",
                "ts": "2026-11-23T21:01:00+00:00",
                "result": {"usage": {"input_tokens": 1000, "cached_input_tokens": 100, "cache_write_tokens": 0, "output_tokens": 50, "reasoning_tokens": 10}},
            },
        },
        {
            "sequence": 2,
            "payload": {
                "action_id": "a2",
                "ts": "2026-11-23T21:02:00+00:00",
                "result": {"usage": {"input_tokens": 2000, "cached_input_tokens": 200, "cache_write_tokens": 0, "output_tokens": 80, "reasoning_tokens": 20}},
            },
        },
    ]
    (dossier / "journal" / "0000000000000001.jsonl").write_text(
        "\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8"
    )
    return racine


def test_agents_vibe_une_ligne_main(tmp_path):
    agents = list(mc.agents_vibe(session_vibe(tmp_path)))
    assert len(agents) == 1
    session, ident, chemin, meta, liste = agents[0]
    assert ident == "MAIN"
    assert meta["agentType"] == "MAIN"
    assert "Vibe" in meta["description"] and "audit repos" in meta["description"]
    assert len(liste) == 2


def test_appels_vibe_champs_usage(tmp_path):
    liste = list(mc.agents_vibe(session_vibe(tmp_path)))[0][4]
    a = liste[0]
    # Mistral/Vibe : input_tokens INCLUT le cache -> entree = input - cached ; lu = cached ; sortie = output + reasoning
    assert (a["entree"], a["lu"], a["ecrit_5m"], a["ecrit_1h"]) == (900, 100, 0, 0)
    assert (a["sortie_declaree"], a["sortie"]) == (50, 60)
    assert a["modele"] == "mistral-large-4-0"
    assert a["fam"] == "mistral"



def test_appels_vibe_dates_avec_et_sans_fuseau_melees(tmp_path):
    """Session interrompue : le journal mêle des dates avec et sans fuseau ; le tri ne doit pas lever TypeError."""
    usage = {"input_tokens": 100, "cached_input_tokens": 0, "cache_write_tokens": 0, "output_tokens": 10, "reasoning_tokens": 0}
    records = [
        {"sequence": 1, "payload": {"action_id": "a1", "ts": "2026-11-23T21:03:00", "result": {"usage": usage}}},
        {"sequence": 2, "payload": {"action_id": "a2", "ts": "2026-11-23T23:01:00+02:00", "result": {"usage": usage}}},
        {"sequence": 3, "payload": {"action_id": "a3", "ts": "2026-11-23T21:02:00Z", "result": {"usage": usage}}},
    ]
    liste = list(mc.agents_vibe(session_vibe(tmp_path, records=records)))[0][4]
    assert [a["id"] for a in liste] == ["a2", "a3", "a1"]
    assert [a["ts"] for a in liste] == [
        "2026-11-23T21:01:00+00:00",
        "2026-11-23T21:02:00+00:00",
        "2026-11-23T21:03:00+00:00",
    ]

def test_prix_mistral():
    t = mc.prix("mistral-large-4-0")
    assert (t["entree"], t["sortie"], t["lecture"]) == (0.70, 2.10, 0.07)
    assert t["ecriture_cache"] == {"5m": 1.0, "1h": 1.0}
    assert mc.prix("zai-glm-5-3-flash-vibe-free")["entree"] == 0  # offre gratuite Vibe
    assert mc.prix("mistral-modele-pas-encore-la")["entree"] == 0.70  # repli famille mistral
    t = mc.prix("deepseek-v4-1-flash-1017")
    assert (t["entree"], t["sortie"], t["lecture"]) == (0.30, 1.20, 0.007)
    assert mc.prix("deepseek-modele-pas-encore-la")["entree"] == 0.30  # repli famille deepseek
    assert mc.prix("claude-opus-5-5")["entree"] == 4.0  # régression : Anthropic inchangé


def test_prix_des_modeles_5_6():
    """Sans entrée dédiée, le préfixe claude-opus-5 donnait 5 / 25 / 0,50 $ à Opus 5.6."""
    for modele, attendu in (("claude-opus-5-6", (4.0, 20.0, 0.2)), ("claude-sonnet-5-6", (2.0, 10.0, 0.1))):
        tarif = mc.prix(modele)
        assert (tarif["entree"], tarif["sortie"], tarif["lecture"]) == attendu


def test_prix_glm_5_3():
    t = mc.prix("zai-glm-5-3")
    assert (t["entree"], t["sortie"], t["lecture"]) == (1.40, 4.40, 0.14)  # prix public API relevé le 2026-12-10


def test_prix_glm_5_3_flash_ne_retombe_plus_sur_la_famille():
    t = mc.prix("zai-glm-5-3-flash")
    assert (t["entree"], t["sortie"], t["lecture"]) == (0.15, 0.50, 0.03)
    assert t["entree"] != mc.PRIX_FAMILLES["glm"]["entree"]  # avant la story 3 : repli glm au tarif du 5.3 complet
    # l'offre gratuite garde son identifiant propre : préfixe le plus long, pas le flash payant
    assert mc.prix("zai-glm-5-3-flash-vibe-free")["entree"] == 0


def test_prix_mistral_5_flash_et_nano_ne_retombent_pas_sur_la_famille():
    """Spec 0.32.0 phase 0 : sessions mistral-5-0-flash / mistral-5-0-nano pricées à leur propre tarif
    (relevé le 2026-12-17), pas au repli famille mistral (tarif large-4 : 0,70/0,07/2,10)."""
    flash = mc.prix("mistral-5-0-flash")
    assert (flash["entree"], flash["sortie"], flash["lecture"]) == (0.21, 0.60, 0.025)
    assert flash["ecriture_cache"] == {"5m": 1.0, "1h": 1.0}
    assert flash["entree"] != mc.PRIX_FAMILLES["mistral"]["entree"]
    nano = mc.prix("mistral-5-0-nano")
    assert (nano["entree"], nano["sortie"], nano["lecture"]) == (0.105, 0.30, 0.0125)
    assert nano["ecriture_cache"] == {"5m": 1.0, "1h": 1.0}
    assert nano["entree"] != mc.PRIX_FAMILLES["mistral"]["entree"]
    # le repli famille mistral reste en place pour les générations inconnues
    assert mc.prix("mistral-modele-pas-encore-la")["entree"] == 0.70


def test_prix_inconnu_fait_echouer_la_mesure():
    with pytest.raises(SystemExit):
        mc.prix("modele-inconnu-xyz")


def test_session_vibe_modele_inconnu_fait_echouer(tmp_path):
    with pytest.raises(SystemExit):
        list(mc.agents_vibe(session_vibe(tmp_path, modele="modele-inconnu-xyz")))


def test_cout_session_vibe(tmp_path):
    liste = list(mc.agents_vibe(session_vibe(tmp_path)))[0][4]
    c = mc.couts(liste)
    # entree non cachée (3000 - 300) à 0,70 $ + cache lu 300 à 0,07 $ + sortie 160 (reasoning inclus) à 2,10 $
    attendu = ((3000 - 300) * 0.70 + 300 * 0.07 + 160 * 2.10) / 1e6
    assert c["cout"] == pytest.approx(attendu, rel=1e-9)


def test_cout_session_vibe_mistral_5_flash(tmp_path):
    """Session synthétique sur mistral-5-0-flash : tarif Flash (0,21/0,025/0,60), pas le repli famille."""
    liste = list(mc.agents_vibe(session_vibe(tmp_path, modele="mistral-5-0-flash")))[0][4]
    c = mc.couts(liste)
    attendu = ((3000 - 300) * 0.21 + 300 * 0.025 + 160 * 0.60) / 1e6
    assert c["cout"] == pytest.approx(attendu, rel=1e-9)
    # le repli famille mistral aurait donné :
    repli = ((3000 - 300) * 0.70 + 300 * 0.07 + 160 * 2.10) / 1e6
    assert c["cout"] != pytest.approx(repli, rel=1e-9)


def test_cout_session_vibe_mistral_5_nano(tmp_path):
    """Session synthétique sur mistral-5-0-nano : tarif Nano (0,105/0,0125/0,30), pas le repli famille."""
    liste = list(mc.agents_vibe(session_vibe(tmp_path, modele="mistral-5-0-nano")))[0][4]
    c = mc.couts(liste)
    attendu = ((3000 - 300) * 0.105 + 300 * 0.0125 + 160 * 0.30) / 1e6
    assert c["cout"] == pytest.approx(attendu, rel=1e-9)
    repli = ((3000 - 300) * 0.70 + 300 * 0.07 + 160 * 2.10) / 1e6
    assert c["cout"] != pytest.approx(repli, rel=1e-9)


def test_bilan_collecter_bruts_vibe(tmp_path):
    import bilan_tokens as bt

    bruts = bt.collecter_bruts_vibe(session_vibe(tmp_path))
    assert len(bruts) == 2
    assert {a["modele"] for a in bruts} == {"mistral-large-4-0"}
    assert sum(a["entree"] for a in bruts) == 2700  # input_tokens (3000) moins le cache (300)


def _bilan_min(sources):
    return {
        "schema": 1, "machine": "pc", "mois": "2026-11", "dossier": None,
        "genere_le": "2026-11-23T00:00:00+00:00", "premier_appel": "2026-11-23T00:00:00Z",
        "dernier_appel": "2026-11-23T00:00:00Z", "mix": mc.MIX_DEFAUT, "methode": mc.METHODE_DEFAUT,
        "modeles": [], "prix": {}, "sources": sources,
    }


def test_page_html_label_vibe_seul():
    import bilan_tokens as bt

    page = bt.page_html(_bilan_min(["vibe"]), "fr")
    assert "Claude Code" not in page
    assert "Mistral Vibe" in page
    assert "~/.vibe/logs/session/unified" in page


def test_page_html_label_claude_code_par_defaut():
    import bilan_tokens as bt

    page = bt.page_html(_bilan_min(["claude-code"]), "fr")
    assert "Claude Code" in page  # comportement historique inchangé hors Vibe


# ---------------------------------------------------------------------------
# Story 3 : attribution des tours de sous-agents, résolution d'alias, dédoublonnage du journal
# ---------------------------------------------------------------------------

USAGE_ENFANT = {"input_tokens": 2000, "cached_input_tokens": 400, "cache_write_tokens": 0, "output_tokens": 30, "reasoning_tokens": 5}


def _home_vibe(tmp_path: Path, alias: dict[str, tuple[str, str]], agents: dict[str, str]) -> Path:
    """VIBE_HOME factice : config.toml (alias -> modèle, effort) et fichiers agents (config -> alias)."""
    home = tmp_path / "home-vibe"
    (home / "agents").mkdir(parents=True)
    blocs = []
    for nom_alias, (modele, effort) in alias.items():
        blocs.append(
            f'[[models]]\nname = "{modele}"\nprovider = "mistral"\nalias = "{nom_alias}"\nthinking = "{effort}"\n'
        )
    (home / "config.toml").write_text("\n".join(blocs), encoding="utf-8")
    for config_name, active_model in agents.items():
        (home / "agents" / f"{config_name}.toml").write_text(
            f'agent_type = "subagent"\nactive_model = "{active_model}"\n', encoding="utf-8"
        )
    return home


def _session_avec_enfant(tmp_path: Path, *, config_name: str | None = "second-avis", modele_parent: str = "zai-glm-5-3") -> Path:
    """Racine unified factice : une session parente et un enfant spawné, reliés comme en vrai.

    Le journal de l'enfant échoit chaque complétion deux fois (action_result puis core_input du tour
    suivant, même action_id, même usage, heure seulement dans le core_input) ; le config_name du
    spawn vit dans le runtime-state du parent, jamais dans le dossier de l'enfant.
    """
    racine = tmp_path / "unified"
    parent = racine / "parent-aaaa"
    enfant = racine / "child-bbbb"
    (parent / "journal").mkdir(parents=True)
    (enfant / "journal").mkdir(parents=True)
    (parent / "meta.json").write_text(
        json.dumps(
            {"session_id": "parent-aaaa", "start_time": "2026-12-10T17:00:00+00:00", "title": "vérification story 2",
             "config": {"active_model": modele_parent}}
        ),
        encoding="utf-8",
    )
    (parent / "journal" / "0000000000000001.jsonl").write_text(
        json.dumps({"sequence": 1, "payload": {"action_id": "p1", "ts": "2026-12-10T17:01:00+00:00",
                   "result": {"usage": {"input_tokens": 5000, "cached_input_tokens": 500, "cache_write_tokens": 0,
                                        "output_tokens": 100, "reasoning_tokens": 20}}}}) + "\n",
        encoding="utf-8",
    )
    (enfant / "listing-summary.json").write_text(
        json.dumps({"summary_version": 1, "entry": {
            "session": {"id": "child-bbbb", "preview": "Réponds en une ligne : quel est ton rôle ?",
                        "createdAt": 1796911216504,
                        "tokenUsage": {"inputTokens": 2000, "outputTokens": 30,
                                       "totalTokens": 2030, "cachedInputTokens": 400}},
            "identity": {"kind": "subagent", "session_id": "child-bbbb",
                         "parent_session_id": "parent-aaaa", "depth": 1},
        }}),
        encoding="utf-8",
    )
    (enfant / "journal" / "0000000000000001.jsonl").write_text(
        json.dumps({"sequence": 6, "payload": {"action_id": "c1",
                   "result": {"usage": dict(USAGE_ENFANT)}}}) + "\n"
        + json.dumps({"sequence": 7, "payload": {"input": {
            "command": {"action_id": "c1", "usage": dict(USAGE_ENFANT)},
            "determinism": {"time_unix_ms": 1796911220081}}}}) + "\n",
        encoding="utf-8",
    )
    enfants = {"avis": {"agent_name": "avis", "agent_type": config_name, "child_session_id": "child-bbbb", "depth": 1}}
    generation = parent / "generations" / "0000000000000001"
    generation.mkdir(parents=True)
    (generation / "runtime-state.json").write_text(
        json.dumps({"identity": {"kind": "main", "session_id": "parent-aaaa"},
                    "subagents": {"children": enfants}}),
        encoding="utf-8",
    )
    return racine


def test_attribution_des_tours_par_config_name(tmp_path, monkeypatch):
    monkeypatch.setenv("VIBE_HOME", str(_home_vibe(
        tmp_path, alias={"cost-kit-avis": ("zai-glm-5-3-flash", "high")}, agents={"second-avis": "cost-kit-avis"})))
    lignes = list(mc.agents_vibe(_session_avec_enfant(tmp_path)))
    assert [ident for _, ident, _, _, _ in lignes] == ["second-avis", "MAIN"]  # child-* trie avant le parent
    _, _, _, meta, liste = lignes[0]
    assert meta["spawnDepth"] == 1 and meta["parentAgentId"] == "parent-aaaa"
    # modèle et effort effectifs de l'agent (alias résolu), pas le modèle de la session qui orchestre
    assert {a["modele"] for a in liste} == {"zai-glm-5-3-flash"}
    assert "zai-glm-5-3-flash/high" in meta["description"]
    # l'usage de l'enfant (journal dédoublonné : une complétion, pas l'écho du tour suivant)
    assert len(liste) == 1
    assert (liste[0]["entree"], liste[0]["lu"], liste[0]["sortie"]) == (1600, 400, 35)
    assert liste[0]["ts"] == "2026-12-10T14:00:20.081000+00:00"  # determinism.time_unix_ms du core_input


def test_attribution_coute_au_tarif_de_l_agent(tmp_path, monkeypatch):
    monkeypatch.setenv("VIBE_HOME", str(_home_vibe(
        tmp_path, alias={"cost-kit-avis": ("zai-glm-5-3-flash", "high")}, agents={"second-avis": "cost-kit-avis"})))
    _, _, _, _, liste_enfant = next(l for l in mc.agents_vibe(_session_avec_enfant(tmp_path)) if l[1] == "second-avis")
    attendu = (1600 * 0.15 + 400 * 0.03 + 35 * 0.50) / 1e6  # tarifs zai-glm-5-3-flash, pas la famille glm
    assert mc.couts(liste_enfant)["cout"] == pytest.approx(attendu, rel=1e-9)


def test_spawn_generique_herite_du_modele_de_session(tmp_path, monkeypatch):
    monkeypatch.setenv("VIBE_HOME", str(_home_vibe(tmp_path, alias={}, agents={})))
    racine = _session_avec_enfant(tmp_path, config_name=None)
    lignes = list(mc.agents_vibe(racine))
    _, ident, _, meta, liste = next(l for l in lignes if l[1] != "MAIN")
    assert ident == "subagent"
    assert {a["modele"] for a in liste} == {"zai-glm-5-3"}  # modèle de la session parente


def test_alias_inconnu_signale_non_chiffre(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("VIBE_HOME", str(_home_vibe(
        tmp_path, alias={}, agents={"sonde-kit": "cost-kit-perdu"})))
    racine = _session_avec_enfant(tmp_path, config_name="sonde-kit")
    lignes = list(mc.agents_vibe(racine))  # aucun SystemExit : la mesure continue
    message = capsys.readouterr().err
    assert "cost-kit-perdu" in message and "aucun repli" in message
    _, _, _, meta, liste = next(l for l in lignes if l[1] == "sonde-kit")
    assert {a["source"] for a in liste} == {"vibe-alias-inconnu"}
    c = mc.couts(liste)  # jamais replié : tours non chiffrés, signalés dans non_chiffres
    assert c["cout"] == 0
    assert c["non_chiffres"]["appels"] == 1 and c["non_chiffres"]["modeles"] == ["alias-inconnu:cost-kit-perdu"]
    assert "alias inconnu" in meta["description"]


def test_config_name_inconnu_signale(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("VIBE_HOME", str(_home_vibe(tmp_path, alias={}, agents={})))
    racine = _session_avec_enfant(tmp_path, config_name="agent-qui-n-existe-partout")
    lignes = list(mc.agents_vibe(racine))
    message = capsys.readouterr().err
    assert "agent-qui-n-existe-partout" in message and "fichier agent" in message
    _, _, _, _, liste = next(l for l in lignes if l[1] == "agent-qui-n-existe-partout")
    assert {a["source"] for a in liste} == {"vibe-alias-inconnu"}


def test_journal_elague_recompte_pour_atteindre_le_total_de_session(tmp_path, monkeypatch):
    """Session fermée : le journal unifié ne garde que le dernier segment ; le total cumulé du
    listing-summary (tokenUsage) sert à recompter la part perdue, sans rien inventer sinon."""
    import json as _json

    monkeypatch.setenv("VIBE_HOME", str(_home_vibe(
        tmp_path, alias={"cost-kit-avis": ("zai-glm-5-3-flash", "high")}, agents={"second-avis": "cost-kit-avis"})))
    racine = _session_avec_enfant(tmp_path)
    listing = racine / "child-bbbb" / "listing-summary.json"
    donnees = _json.loads(listing.read_text(encoding="utf-8"))
    # 8 828 entrée et 51 sortie de plus que le journal ne montre : records élagués, cache lu de 1 000
    donnees["entry"]["session"]["tokenUsage"] = {"inputTokens": 10828, "outputTokens": 81,
                                                "totalTokens": 10909, "cachedInputTokens": 1400}
    listing.write_text(_json.dumps(donnees), encoding="utf-8")
    _, _, _, _, liste = next(l for l in mc.agents_vibe(racine) if l[1] == "second-avis")
    elague = next(a for a in liste if a["id"].endswith("journal-elague"))
    assert (elague["entree"], elague["ecrit_5m"], elague["lu"]) == (7828, 0, 1000)  # 10828 - 2000 vu, moins le cache
    assert (elague["sortie_declaree"], elague["sortie"]) == (51, 51)  # reasoning perdu : borne basse
    assert elague["ts"].startswith("2026-12-10T14:00:16")  # création de session, avant le segment vivant
    # cohérence avec le total de session : entrée cache comprise, sortie déclarée
    assert sum(a["entree"] + a["ecrit_5m"] + a["lu"] for a in liste) == 10828
    assert sum(a["sortie_declaree"] for a in liste) == 81


def test_dedouble_action_result_et_core_input(tmp_path):
    """Le journal unifié échoit chaque complétion (action_result puis core_input) : un seul appel compté."""
    racine = _session_avec_enfant(tmp_path)
    parent = racine / "parent-aaaa"
    (parent / "journal" / "0000000000000002.jsonl").write_text(
        json.dumps({"sequence": 3, "payload": {"action_id": "p2",
                   "result": {"usage": {"input_tokens": 800, "cached_input_tokens": 80, "cache_write_tokens": 0,
                                        "output_tokens": 40, "reasoning_tokens": 10}}}}) + "\n"
        + json.dumps({"sequence": 4, "payload": {"input": {
            "command": {"action_id": "p2", "usage": {"input_tokens": 800, "cached_input_tokens": 80,
                                                    "cache_write_tokens": 0, "output_tokens": 40, "reasoning_tokens": 10}},
            "determinism": {"time_unix_ms": 1796911300000}}}}) + "\n",
        encoding="utf-8",
    )
    liste = mc.appels_vibe(parent)
    assert len(liste) == 2  # p1 + p2, l'écho core_input de p2 ne compte pas
    assert {a["id"] for a in liste} == {"p1", "p2"}


def test_bilan_vibe_non_regression_attribution(tmp_path, monkeypatch):
    """bilan_tokens.py lit par mesurer_couts.agents_vibe : l'attribution profite sans changement du script."""
    import bilan_tokens as bt

    monkeypatch.setenv("VIBE_HOME", str(_home_vibe(
        tmp_path, alias={"cost-kit-avis": ("zai-glm-5-3-flash", "high")}, agents={"second-avis": "cost-kit-avis"})))
    bruts = bt.collecter_bruts_vibe(_session_avec_enfant(tmp_path))
    assert {a["modele"] for a in bruts} == {"zai-glm-5-3", "zai-glm-5-3-flash"}
    assert len(bruts) == 2  # un appel parent, un appel enfant : l'écho core_input dédoublonné
    assert all(a["session"] for a in bruts)


def test_alias_inconnu_au_nom_de_famille_jamais_chiffre(tmp_path, monkeypatch):
    """Un config_name inconnu qui contient un nom de famille de prix (« opus », « glm ») ne retombe pas
    sur le tarif de cette famille : il reste non chiffré, regroupé sous son étiquette."""
    monkeypatch.setenv("VIBE_HOME", str(_home_vibe(tmp_path, alias={}, agents={})))
    racine = _session_avec_enfant(tmp_path, config_name="relecteur-opus-glm")
    _, _, _, _, liste = next(l for l in mc.agents_vibe(racine) if l[1] == "relecteur-opus-glm")
    assert mc.famille("relecteur-opus-glm") is not None  # l'étiquette tomberait sur une famille
    c = mc.couts(liste)
    assert c["cout"] == 0 and c["non_chiffres"]["appels"] == len(liste)
    assert {a["fam"] for a in liste} == {"relecteur-opus-glm"}


def test_journal_illisible_signale_sans_faire_echouer(tmp_path, monkeypatch, capsys):
    racine = session_vibe(tmp_path)
    journal = racine / "sess-0001" / "journal" / "0000000000000001.jsonl"
    lire = Path.read_text

    def lecture(self, *args, **kwargs):
        if self == journal:
            raise PermissionError("verrouillé")
        return lire(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", lecture)
    assert mc.appels_vibe(racine / "sess-0001") == []
    assert "illisible" in capsys.readouterr().err


def test_journal_elague_hors_contexte_de_pic(tmp_path, monkeypatch):
    """L'appel « journal-élagué » cumule des tours : le pic de contexte d'agents.csv ne le prend pas
    pour une requête (sinon pic de plusieurs millions sur une session à quelques dizaines de milliers)."""
    racine = session_vibe(tmp_path)
    (racine / "sess-0001" / "listing-summary.json").write_text(json.dumps({"entry": {"session": {
        "tokenUsage": {"inputTokens": 503000, "outputTokens": 1130, "cachedInputTokens": 400300}}}}), encoding="utf-8")
    liste = mc.appels_vibe(racine / "sess-0001")
    assert any(a.get("elague") for a in liste)
    sortie = tmp_path / "mesures"
    monkeypatch.setattr(sys, "argv", ["mesurer_couts.py", "--racine", str(tmp_path / "claude-absent"),
                                      "--vibe", str(racine), "--out", str(sortie)])
    assert mc.main() == 0
    import csv
    with open(sortie / "agents.csv", encoding="utf-8") as f:
        ligne = next(csv.DictReader(f))
    assert int(ligne["pic_ctx"]) == 2000  # plus gros tour du journal (input 2000, cache compris)


def test_alias_inconnu_ni_prix_ni_impact_dans_le_bilan(tmp_path, monkeypatch):
    """Les consommateurs qui chiffrent par identifiant (bilan_tokens, impact) ne retombent pas non plus sur la
    famille contenue dans l'étiquette : coût null et volumes au « prix inconnu », impact non estimé."""
    import bilan_tokens as bt

    monkeypatch.setenv("VIBE_HOME", str(_home_vibe(tmp_path, alias={}, agents={})))
    racine = _session_avec_enfant(tmp_path, config_name="relecteur-opus-glm")
    _, _, _, _, liste = next(l for l in mc.agents_vibe(racine) if l[1] == "relecteur-opus-glm")
    assert mc.impact_appels(liste, mc.MIX_DEFAUT)["gwp_gco2e"]["max"] == 0
    assert mc.impact_non_estime(liste)["appels"] == len(liste)
    blocs = bt.par_modele(bt.collecter_bruts_vibe(racine), mc.MIX_DEFAUT)
    inconnu = next(b for b in blocs if "relecteur-opus-glm" in b["modele"])
    assert inconnu["cout"] is None and inconnu["impact"] is None
    couverture = bt.couverture_modeles(blocs)
    assert couverture["prix_inconnu"]["appels"] == inconnu["appels"]
    assert couverture["impact_non_estime"]["appels"] == inconnu["appels"]
