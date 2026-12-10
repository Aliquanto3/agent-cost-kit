"""Sessions Antigravity dans mesurer_couts.py et bilan_tokens.py : lecture, CHECKPOINT, tarifs Gemini 4, couverture."""

from __future__ import annotations

import json
import sys
from argparse import Namespace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import bilan_tokens as bt
import mesurer_couts as mc


def conv_antigravity(racine: Path, conv_id: str, etapes: list[dict]) -> Path:
    """Crée une conversation Antigravity synthétique sous ``<racine>/<conv_id>/.system_generated/logs/transcript.jsonl``."""
    logs = racine / conv_id / ".system_generated" / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    chemin = logs / "transcript.jsonl"
    chemin.write_text("\n".join(json.dumps(e) for e in etapes) + "\n", encoding="utf-8")
    return chemin


@pytest.fixture(autouse=True)
def _sans_gabarit_perso(monkeypatch):
    monkeypatch.delenv(bt.ENV_GABARIT, raising=False)


def test_appels_antigravity_semantique_et_checkpoint(tmp_path):
    racine = tmp_path / "brain"
    (racine / "tempmediaStorage").mkdir(parents=True)  # dossier technique sans transcript.jsonl
    conv_antigravity(
        racine,
        "11111111-aaaa-bbbb-cccc-222222222222",
        [
            {"step_index": 0, "type": "USER_INPUT", "created_at": "2026-12-08T10:00:00Z", "content": "bonjour"},
            {
                "step_index": 1,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-12-08T10:00:01Z",
                "model": "gemini-4-neon-xhigh",
                "input_tokens": 10_000,
                "cache_read_tokens": 0,
                "output_tokens": 500,
                "content": "x" * 5000,  # ne doit PAS déclencher la réestimation car/2,2
            },
            {
                "step_index": 2,
                "type": "GENERIC",
                "created_at": "2026-12-08T10:00:02Z",
                "content": "sortie d'outil",
            },
            {
                "step_index": 3,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-12-08T10:00:05Z",
                "model": "gemini-4-neon-high",
                "input_tokens": 4_000,
                "cache_read_tokens": 10_000,
                "output_tokens": 300,
            },
            {
                "step_index": 4,
                "type": "CHECKPOINT",
                "created_at": "2026-12-08T10:00:10Z",
                "input_tokens": 2_000,
                "cache_read_tokens": 14_000,
                "output_tokens": 200,
            },
        ],
    )
    agents = list(mc.agents_antigravity(racine))
    assert len(agents) == 1
    session, ident, chemin, meta, liste = agents[0]
    assert session == "11111111-aaaa-bbbb-cccc-222222222222"
    assert ident == "MAIN"
    assert meta["agentType"] == "MAIN"
    assert "Antigravity" in meta["description"] and "bonjour" not in meta["description"]
    assert len(liste) == 3

    a1, a2, a3 = liste
    assert (a1["entree"], a1["lu"], a1["ecrit_5m"], a1["ecrit_1h"]) == (10_000, 0, 0, 0)
    assert (a1["sortie_declaree"], a1["sortie"]) == (500, 500)  # pas de réestimation par caractères
    assert a1["modele"] == "gemini-4-neon-xhigh" and a1["fam"] == "gemini-4-neon"
    assert a2["modele"] == "gemini-4-neon-high" and (a2["entree"], a2["lu"]) == (4_000, 10_000)
    # Le CHECKPOINT sans champ model hérite du dernier modèle vu dans la conversation.
    assert a3["modele"] == "gemini-4-neon-high" and (a3["entree"], a3["lu"], a3["sortie"]) == (2_000, 14_000, 200)


def test_checkpoint_avant_tout_modele_et_seul(tmp_path):
    racine = tmp_path / "brain"
    conv_antigravity(
        racine,
        "conv-avant",
        [
            {"step_index": 0, "type": "CHECKPOINT", "created_at": "2026-12-08T10:00:00Z", "input_tokens": 100, "cache_read_tokens": 0, "output_tokens": 20},
            {"step_index": 1, "type": "PLANNER_RESPONSE", "created_at": "2026-12-08T10:00:05Z", "model": "gemini-4-carbon", "input_tokens": 200, "cache_read_tokens": 0, "output_tokens": 50},
        ],
    )
    conv_antigravity(
        racine,
        "conv-seul",
        [
            {"step_index": 0, "type": "CHECKPOINT", "created_at": "2026-12-08T10:01:00Z", "input_tokens": 100, "cache_read_tokens": 0, "output_tokens": 20},
        ],
    )
    par_session = {s: liste for s, _, _, _, liste in mc.agents_antigravity(racine)}
    assert par_session["conv-avant"][0]["modele"] == "gemini-4-carbon"
    assert par_session["conv-seul"][0]["modele"] == "antigravity-checkpoint"


def test_tarifs_gemini_4_et_cout_exact(tmp_path):
    t_neon = mc.prix("gemini-4-neon-xhigh")
    assert (t_neon["entree"], t_neon["lecture"], t_neon["sortie"]) == (3.0, 0.15, 15.0)
    assert t_neon["ecriture_cache"] == {"5m": 1.0, "1h": 1.0}
    assert mc.prix("gemini-4-hydrogen")["entree"] == 1.5
    assert mc.prix("gemini-4-carbon")["sortie"] == 20.0
    assert mc.prix("gemini-4-argon")["lecture"] == 0.2
    # Option sobre : pas de repli tarifaire silencieux sur un futur modèle inconnu.
    assert mc.prix("gemini-5-preview-secret", strict=False) is None

    racine = tmp_path / "brain"
    conv_antigravity(
        racine,
        "conv-cout",
        [
            {
                "step_index": 1,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-12-08T10:00:00Z",
                "model": "gemini-4-neon-xhigh",
                "input_tokens": 1_000_000,
                "cache_read_tokens": 2_000_000,
                "output_tokens": 100_000,
            }
        ],
    )
    liste = list(mc.agents_antigravity(racine))[0][4]
    c = mc.couts(liste)
    # 1M * 3,00 $ + 2M * 0,15 $ + 0,1M * 15,00 $ = 3,00 + 0,30 + 1,50 = 4,80 $
    assert c["cout"] == pytest.approx(4.80, rel=1e-9)
    assert c["non_chiffres"]["tokens"] == 0


def test_option_sobre_modele_antigravity_inconnu(tmp_path):
    racine = tmp_path / "brain"
    conv_antigravity(
        racine,
        "conv-mixte",
        [
            {
                "step_index": 1,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-12-08T10:00:00Z",
                "model": "gemini-4-neon-xhigh",
                "input_tokens": 100_000,
                "cache_read_tokens": 200_000,
                "output_tokens": 10_000,
            },
            {
                "step_index": 2,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-12-08T10:01:00Z",
                "model": "gemini-5-secret-preview",
                "input_tokens": 50_000,
                "cache_read_tokens": 100_000,
                "output_tokens": 5_000,
            },
        ],
    )
    out = tmp_path / "out"
    options = Namespace(
        mois="2026-12",
        dossier=None,
        racine=[tmp_path / "claude-absent"],
        antigravity=racine,
        machine="pc-ag",
        out=out,
        mix=mc.MIX_DEFAUT,
        methode=mc.METHODE_DEFAUT,
        langues="fr,en,de",
    )
    assert bt.commande_collecte(options) == 0

    bilan = json.loads((out / "2026-12-pc-ag.json").read_text(encoding="utf-8"))
    assert bilan["sources"] == ["antigravity"]
    par_nom = {m["modele"]: m for m in bilan["modeles"]}
    assert "prix_connu" not in par_nom["gemini-4-neon-xhigh"]
    assert par_nom["gemini-5-secret-preview"]["prix_connu"] is False
    assert par_nom["gemini-5-secret-preview"]["impact_connu"] is False
    assert par_nom["gemini-5-secret-preview"]["cout"] is None
    assert par_nom["gemini-5-secret-preview"]["cout_sans_cache"] is None
    assert par_nom["gemini-5-secret-preview"]["impact"] is None
    assert bilan["cout_partiel"] is True and bilan["modeles_sans_cout"] == ["gemini-5-secret-preview"]
    assert bilan["impact_partiel"] is True and bilan["modeles_sans_impact"] == ["gemini-5-secret-preview"]
    assert "gemini-4-neon-xhigh" in bilan["prix"]
    assert "gemini-5-secret-preview" not in bilan["prix"]
    assert bilan["couverture"]["prix_inconnu"] == {
        "appels": 1,
        "entree": 50_000,
        "lu": 100_000,
        "sortie": 5_000,
        "tokens": 155_000,
        "modeles": ["gemini-5-secret-preview"],
    }
    assert bilan["couverture"]["impact_non_estime"] == bilan["couverture"]["prix_inconnu"]

    html_fr = (out / "2026-12-pc-ag.html").read_text(encoding="utf-8")
    assert "Claude Code" not in html_fr
    assert "Antigravity" in html_fr
    assert "~/.gemini/antigravity/brain" in html_fr
    assert "Tarif public absent pour" in html_fr
    assert "Impact non estimé pour" in html_fr

    html_en = (out / "2026-12-pc-ag.en.html").read_text(encoding="utf-8")
    assert "No public pricing for" in html_en
    assert "Environmental impact not estimated for" in html_en


def test_fusion_preserve_couverture_et_sources_antigravity(tmp_path):
    racine = tmp_path / "brain"
    conv_antigravity(
        racine,
        "conv-1",
        [
            {
                "step_index": 1,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-12-08T10:00:00Z",
                "model": "gemini-5-secret-preview",
                "input_tokens": 10_000,
                "cache_read_tokens": 0,
                "output_tokens": 1_000,
            }
        ],
    )
    out1, out2, out_f = tmp_path / "o1", tmp_path / "o2", tmp_path / "of"
    for machine, out in (("pc1", out1), ("pc2", out2)):
        assert bt.commande_collecte(
            Namespace(
                mois="2026-12",
                dossier=None,
                racine=[tmp_path / "vide"],
                antigravity=racine,
                machine=machine,
                out=out,
                mix=mc.MIX_DEFAUT,
                methode=mc.METHODE_DEFAUT,
                langues="fr",
            )
        ) == 0
    assert bt.commande_fusion(
        Namespace(fusionner=[str(out1 / "2026-12-pc1.json"), str(out2 / "2026-12-pc2.json")], out=out_f, langues="fr")
    ) == 0
    consolide = json.loads((out_f / "2026-12-consolide.json").read_text(encoding="utf-8"))
    assert consolide["sources"] == ["antigravity"]
    assert consolide["couverture"]["impact_non_estime"]["tokens"] == 22_000
    assert consolide["couverture"]["prix_inconnu"]["tokens"] == 22_000
    assert consolide["modeles"][0]["cout"] is None and consolide["modeles"][0]["impact"] is None
    assert all(m["cout"] is None and m["impact"] is None for m in consolide["par_machine"])


def test_mesurer_couts_cli_antigravity_seul(tmp_path, monkeypatch, capsys):
    racine = tmp_path / "brain"
    conv_antigravity(
        racine,
        "conv-cli",
        [
            {
                "step_index": 1,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-12-08T10:00:00Z",
                "model": "gemini-4-neon-xhigh",
                "input_tokens": 100_000,
                "cache_read_tokens": 500_000,
                "output_tokens": 10_000,
            },
            {
                "step_index": 2,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-12-08T10:01:00Z",
                "model": "modele-futur-sans-tarif",
                "input_tokens": 20_000,
                "cache_read_tokens": 0,
                "output_tokens": 2_000,
            },
        ],
    )
    out = tmp_path / "mesures"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "mesurer_couts.py",
            "--racine",
            str(tmp_path / "claude-absent"),
            "--antigravity",
            str(racine),
            "--out",
            str(out),
        ],
    )
    assert mc.main() == 0
    sortie = capsys.readouterr().out
    assert "Coût non chiffré (tarif public absent) : 22,000 tokens" in sortie
    assert "Impact non estimé (absent d'EcoLogits) : 22,000 tokens" in sortie
    resume_txt = (out / "resume.md").read_text(encoding="utf-8")
    assert "modele-futur-sans-tarif" in resume_txt
    assert (out / "agents.csv").exists()


ETAPE_VALIDE = {
    "step_index": 9,
    "type": "PLANNER_RESPONSE",
    "created_at": "2026-12-08T10:05:00Z",
    "model": "gemini-4-neon-xhigh",
    "input_tokens": 1_000,
    "cache_read_tokens": 0,
    "output_tokens": 100,
}


def test_lignes_mal_formees_ignorees_sans_arreter_la_mesure(tmp_path, capsys):
    racine = tmp_path / "brain"
    logs = racine / "conv-abimee" / ".system_generated" / "logs"
    logs.mkdir(parents=True)
    lignes = [
        "null",
        "[1, 2]",
        "{tronqué",
        json.dumps({**ETAPE_VALIDE, "step_index": 1, "input_tokens": "beaucoup"}),
        json.dumps({**ETAPE_VALIDE, "step_index": 2, "created_at": "pas-une-date"}),
        json.dumps({**ETAPE_VALIDE, "step_index": 3, "output_tokens": -5}),
        json.dumps({**ETAPE_VALIDE, "step_index": 5, "input_tokens": True}),
        json.dumps({**ETAPE_VALIDE, "step_index": 6, "output_tokens": 12.5}),
        json.dumps({**ETAPE_VALIDE, "step_index": 4, "created_at": "2026-12-08T09:00:00"}),  # sans fuseau : UTC
        json.dumps(ETAPE_VALIDE),
    ]
    # BOM en tête et un octet non UTF-8 dans une chaîne : ni l'un ni l'autre n'arrête la lecture.
    contenu = "\ufeff" + "\n".join(lignes) + "\n"
    brut = contenu.encode("utf-8").replace(b'{"step_index": 9,', b'{"step_index": 9, "note": "\xff",')
    assert b"\xff" in brut
    (logs / "transcript.jsonl").write_bytes(brut)
    liste = mc.appels_antigravity(racine / "conv-abimee")
    assert [a["id"] for a in liste] == ["antigravity-conv-abimee-4", "antigravity-conv-abimee-9"]
    assert liste[0]["ts"] == "2026-12-08T09:00:00+00:00"
    assert "8 ligne(s) mal formée(s)" in capsys.readouterr().err


def test_bom_premiere_ligne_lue(tmp_path):
    racine = tmp_path / "brain"
    chemin = conv_antigravity(racine, "conv-bom", [ETAPE_VALIDE])
    chemin.write_text(chemin.read_text(encoding="utf-8"), encoding="utf-8-sig")
    assert len(mc.appels_antigravity(racine / "conv-bom")) == 1


@pytest.mark.parametrize("source", ["antigravity", "vibe"])
def test_collecte_detail_hors_claude_code(tmp_path, source):
    if source == "antigravity":
        racine = tmp_path / "brain"
        conv_antigravity(racine, "conv-detail", [ETAPE_VALIDE])
    else:
        racine = tmp_path / "unified"
        dossier = racine / "sess-1"
        (dossier / "journal").mkdir(parents=True)
        (dossier / "meta.json").write_text(json.dumps({"start_time": "2026-12-08T10:00:00+00:00", "config": {"active_model": "mistral-medium-3.5"}}), encoding="utf-8")
        record = {"sequence": 1, "payload": {"ts": "2026-12-08T10:01:00+00:00", "usage": {"input_tokens": 100, "output_tokens": 10}}}
        (dossier / "journal" / "1.jsonl").write_text(json.dumps(record) + "\n", encoding="utf-8")
    out = tmp_path / "out"
    options = Namespace(
        mois="2026-12", dossier=None, racine=[tmp_path / "claude-absent"], machine="pc", out=out,
        mix=mc.MIX_DEFAUT, methode=mc.METHODE_DEFAUT, langues="fr", detail=True, config=None,
        **{source: racine},
    )
    assert bt.commande_collecte(options) == 0
    bilan = json.loads((out / "2026-12-pc.json").read_text(encoding="utf-8"))
    assert "detail" in bilan


def test_sources_n_inclut_que_les_agents_ayant_des_appels_sur_la_periode(tmp_path):
    """Un dossier Claude Code existant mais vide sur le mois ne doit pas étiqueter un bilan Codex comme Claude Code."""
    racine_claude = tmp_path / "projects"
    (racine_claude / "C--depot").mkdir(parents=True)
    # Appel Claude en octobre seulement (hors 2026-12).
    (racine_claude / "C--depot" / "s.jsonl").write_text(
        json.dumps({
            "timestamp": "2026-10-05T10:00:00Z",
            "message": {
                "role": "assistant", "id": "m-oct", "model": "claude-sonnet-5-5",
                "content": [{"type": "text", "text": "ok"}],
                "usage": {"input_tokens": 100, "output_tokens": 10, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0},
            },
        }) + "\n",
        encoding="utf-8",
    )
    codex_dir = tmp_path / "codex"
    codex_dir.mkdir()
    (codex_dir / "rollout.jsonl").write_text(
        json.dumps({
            "timestamp": "2026-12-05T10:00:00Z", "type": "token_usage_record",
            "payload": {"model": "gpt-6-luna", "response_id": "r1", "session_id": "s1",
                        "usage": {"input_tokens": 100, "cached_input_tokens": 0, "cache_write_input_tokens": 0, "output_tokens": 10}},
        }) + "\n",
        encoding="utf-8",
    )
    out_dec = tmp_path / "out-dec"
    assert bt.commande_collecte(Namespace(
        mois="2026-12", dossier=None, racine=[racine_claude], codex=str(codex_dir),
        machine="pc", out=out_dec, mix=mc.MIX_DEFAUT, methode=mc.METHODE_DEFAUT, langues="fr",
    )) == 0
    bilan_dec = json.loads((out_dec / "2026-12-pc.json").read_text(encoding="utf-8"))
    assert bilan_dec["sources"] == ["codex"]

    # Symétrique : en octobre, seul Claude Code a des appels -> pas de source « codex ».
    out_oct = tmp_path / "out-oct"
    assert bt.commande_collecte(Namespace(
        mois="2026-10", dossier=None, racine=[racine_claude], codex=str(codex_dir),
        machine="pc", out=out_oct, mix=mc.MIX_DEFAUT, methode=mc.METHODE_DEFAUT, langues="fr",
    )) == 0
    bilan_oct = json.loads((out_oct / "2026-10-pc.json").read_text(encoding="utf-8"))
    assert bilan_oct["sources"] == ["claude-code"]
    assert "codex" not in bilan_oct


def test_page_html_antigravity_inconnu_consolide_executee_sous_node(tmp_path):
    """Sous Node : donut, légende et lignes PC n'affichent jamais 0 $ quand le tarif est inconnu."""
    import re
    import shutil
    import subprocess

    if shutil.which("node") is None:
        pytest.skip("node absent")
    racine = tmp_path / "brain"
    conv_antigravity(
        racine,
        "conv-node",
        [{
            "step_index": 1, "type": "PLANNER_RESPONSE", "created_at": "2026-12-08T10:00:00Z",
            "model": "gemini-5-secret-preview", "input_tokens": 10_000, "cache_read_tokens": 0, "output_tokens": 1_000,
        }],
    )
    out1, out2, out_f = tmp_path / "o1", tmp_path / "o2", tmp_path / "of"
    for machine, out in (("pc1", out1), ("pc2", out2)):
        assert bt.commande_collecte(Namespace(
            mois="2026-12", dossier=None, racine=[tmp_path / "vide"], antigravity=racine,
            machine=machine, out=out, mix=mc.MIX_DEFAUT, methode=mc.METHODE_DEFAUT, langues="fr",
        )) == 0
    assert bt.commande_fusion(Namespace(
        fusionner=[str(out1 / "2026-12-pc1.json"), str(out2 / "2026-12-pc2.json")], out=out_f, langues="fr",
    )) == 0
    html = (out_f / "2026-12-consolide.html").read_text(encoding="utf-8")
    script = re.findall(r"<script>(.*?)</script>", html, re.S)[0]
    harness = """
const els = {};
const el = id => (els[id] ||= { id, innerHTML: "", textContent: "", hidden: false, style: {}, dataset: {}, setAttribute(){} });
global.document = {
  title: "",
  documentElement: { scrollHeight: 0 },
  getElementById: el,
  querySelectorAll: () => [],
  addEventListener: () => {},
};
global.addEventListener = () => {};
global.innerHeight = 0;
global.scrollY = 0;
global.localStorage = { getItem: () => JSON.stringify({ rows: true, machines: true }), setItem: () => {} };
""" + script + """
console.log(JSON.stringify({
  donut: els.donut.innerHTML,
  legend: els.legend.innerHTML,
  tbl: els.tbl.innerHTML,
  hint: els["p-hint-impact"].textContent,
  cache: els["p-cache-rapporte"].innerHTML,
}));
"""
    js_path = tmp_path / "check.js"
    js_path.write_text(harness, encoding="utf-8")
    res = subprocess.run(["node", str(js_path)], capture_output=True, text=True, encoding="utf-8", check=True)
    rendu = json.loads(res.stdout)
    assert "0 $" not in rendu["donut"] and "indisponible" in rendu["donut"]
    assert "0 $" not in rendu["legend"] and "indisponible" in rendu["legend"]
    assert "0 $" not in rendu["tbl"] and "0 – 0" not in rendu["tbl"]
    assert "Tarif public absent pour" in rendu["hint"] and "Impact non estimé pour" in rendu["hint"]
    assert "indisponible" not in rendu["cache"] and "NaN" not in rendu["cache"]


def test_fusion_bilan_ancien_a_zeros_prix_inconnu_reste_null(tmp_path):
    """Bilan écrit avant les ``null`` (cout et impact à zéro, ``prix_connu``/``impact_connu`` faux) : pas de faux 0 $."""
    racine = tmp_path / "brain"
    conv_antigravity(
        racine,
        "conv-ancien",
        [{
            "step_index": 1, "type": "PLANNER_RESPONSE", "created_at": "2026-12-08T10:00:00Z",
            "model": "gemini-5-secret-preview", "input_tokens": 10_000, "cache_read_tokens": 0, "output_tokens": 1_000,
        }],
    )
    out1, out2, out_f = tmp_path / "o1", tmp_path / "o2", tmp_path / "of"
    for machine, out in (("pc1", out1), ("pc2", out2)):
        assert bt.commande_collecte(Namespace(
            mois="2026-12", dossier=None, racine=[tmp_path / "vide"], antigravity=racine,
            machine=machine, out=out, mix=mc.MIX_DEFAUT, methode=mc.METHODE_DEFAUT, langues="fr",
        )) == 0
    ancien = out1 / "2026-12-pc1.json"
    bilan = json.loads(ancien.read_text(encoding="utf-8"))
    (bloc,) = bilan["modeles"]
    assert bloc["prix_connu"] is False and bloc["impact_connu"] is False
    bloc["cout"] = {"entree": 0.0, "ecriture": 0.0, "lecture": 0.0, "sortie": 0.0}
    bloc["cout_sans_cache"] = 0.0
    bloc["impact"] = {g: [0.0, 0.0] for g in mc.GRANDEURS}
    ancien.write_text(json.dumps(bilan), encoding="utf-8")
    assert bt.commande_fusion(Namespace(
        fusionner=[str(ancien), str(out2 / "2026-12-pc2.json")], out=out_f, langues="fr",
    )) == 0
    consolide = json.loads((out_f / "2026-12-consolide.json").read_text(encoding="utf-8"))
    (m,) = consolide["modeles"]
    assert m["cout"] is None and m["cout_sans_cache"] is None and m["impact"] is None
    for ligne in consolide["par_machine"]:
        assert ligne["cout"] is None and ligne["impact"] is None
