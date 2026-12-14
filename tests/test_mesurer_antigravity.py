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


def test_fusion_preserve_couverture_et_sources_antigravity(tmp_path, capsys):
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
    # Les deux PC ont collecté la même conversation (dossier synchronisé) : comptée une seule fois.
    assert bt.commande_fusion(
        Namespace(fusionner=[str(out1 / "2026-12-pc1.json"), str(out2 / "2026-12-pc2.json")], out=out_f, langues="fr")
    ) == 0
    assert "1 session en double (pc1, pc2)" in capsys.readouterr().out
    consolide = json.loads((out_f / "2026-12-consolide.json").read_text(encoding="utf-8"))
    assert consolide["sources"] == ["antigravity"]
    assert consolide["couverture"]["impact_non_estime"]["tokens"] == 11_000
    assert consolide["couverture"]["prix_inconnu"]["tokens"] == 11_000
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
    script = re.findall(r"<script>(.*?)</script>", html, re.DOTALL)[0]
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


def test_tarif_gemini_3_5_flash_lite_et_effort_extrait(tmp_path):
    t = mc.prix("gemini-3.5-flash-lite")
    assert (t["entree"], t["lecture"], t["sortie"]) == (0.3, 0.03, 2.5)
    assert t["ecriture_cache"] == {"5m": 1.0, "1h": 1.0}
    assert mc.fournisseur("gemini-3.5-flash-lite") == "google"

    assert mc.extraire_effort_antigravity("gemini-4-neon-xhigh") == "xhigh"
    assert mc.extraire_effort_antigravity("gemini-4-hydrogen-tiered-high") == "high"
    assert mc.extraire_effort_antigravity("claude-sonnet-5-5-medium") == "medium"
    assert mc.extraire_effort_antigravity("gemini-4-neon-low") == "low"
    assert mc.extraire_effort_antigravity("gemini-4-neon-max") == "max"
    assert mc.extraire_effort_antigravity("gemini-3.5-flash-lite") is None
    assert mc.extraire_effort_antigravity("gemini-4-carbon") is None

    racine = tmp_path / "brain"
    conv_antigravity(
        racine,
        "conv-fl",
        [
            {
                "step_index": 1,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-12-10T10:00:00Z",
                "model": "gemini-3.5-flash-lite",
                "input_tokens": 1_000_000,
                "cache_read_tokens": 2_000_000,
                "output_tokens": 100_000,
            }
        ],
    )
    liste = mc.appels_antigravity(racine / "conv-fl")
    assert liste[0]["effort"] is None
    c = mc.couts(liste)
    # 1M * 0.30 + 2M * 0.03 + 0.1M * 2.50 = 0.30 + 0.06 + 0.25 = 0.61 $
    assert c["cout"] == pytest.approx(0.61, rel=1e-9)
    assert c["non_chiffres"]["tokens"] == 0
    # Absent d'EcoLogits : aucun paramètre inventé.
    assert mc.impact_non_estime(liste, "impactia")["modeles"] == ["gemini-3.5-flash-lite"]


def test_arbre_parent_sous_agents_workflow_et_filtre_projet(tmp_path, monkeypatch):
    import csv

    racine = tmp_path / "brain"
    projet_a = tmp_path / "depot-a"
    projet_b = tmp_path / "depot-b"
    projet_a.mkdir()
    projet_b.mkdir()
    uri_a = projet_a.resolve().as_uri()
    uri_b = projet_b.resolve().as_uri()

    p_id = "11111111-1111-1111-1111-111111111111"
    c1_id = "22222222-2222-2222-2222-222222222222"
    c2_id = "33333333-3333-3333-3333-333333333333"
    gc_id = "44444444-4444-4444-4444-444444444444"
    other_id = "55555555-5555-5555-5555-555555555555"

    conv_antigravity(
        racine,
        p_id,
        [
            {
                "step_index": 1,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-12-10T10:00:00Z",
                "model": "gemini-4-neon-high",
                "input_tokens": 10_000,
                "cache_read_tokens": 0,
                "output_tokens": 200,
                "tool_calls": [
                    {
                        "name": "invoke_subagent",
                        "args": {"TypeName": '"research"', "Role": '"Probe Lookup"', "Model": '"flash_lite"'},
                    }
                ],
            },
            {
                "step_index": 2,
                "type": "GENERIC",
                "created_at": "2026-12-10T10:00:01Z",
                "content": (
                    "Created the following subagent:\n"
                    + json.dumps({"conversationId": c1_id, "workspaceUris": [uri_a]})
                ),
            },
            {
                "step_index": 3,
                "type": "SYSTEM_MESSAGE",
                "created_at": "2026-12-10T10:00:05Z",
                "content": f"- [agent:dev-story] Impl story 1: done ({c2_id}): {{\"ok\":true}}",
            },
        ],
    )
    conv_antigravity(
        racine,
        c1_id,
        [
            {
                "step_index": 0,
                "type": "SYSTEM_MESSAGE",
                "created_at": "2026-12-10T10:00:01Z",
                "content": f"[Message] sender={p_id} content=hello",
            },
            {
                "step_index": 1,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-12-10T10:00:02Z",
                "model": "gemini-3.5-flash-lite",
                "input_tokens": 7_000,
                "cache_read_tokens": 0,
                "output_tokens": 150,
            },
        ],
    )
    conv_antigravity(
        racine,
        c2_id,
        [
            {
                "step_index": 1,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-12-10T10:00:03Z",
                "model": "gemini-4-hydrogen-tiered-high",
                "input_tokens": 8_000,
                "cache_read_tokens": 0,
                "output_tokens": 300,
            }
        ],
    )
    # Petit-enfant relié uniquement via sender= dans son step 0.
    conv_antigravity(
        racine,
        gc_id,
        [
            {
                "step_index": 0,
                "type": "SYSTEM_MESSAGE",
                "created_at": "2026-12-10T10:00:04Z",
                "content": f"[Message] sender={c1_id} content=nested",
            },
            {
                "step_index": 1,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-12-10T10:00:04Z",
                "model": "claude-sonnet-5-5-medium",
                "input_tokens": 5_000,
                "cache_read_tokens": 0,
                "output_tokens": 100,
            },
        ],
    )
    # Autre projet : doit être exclu avec --projet projet_a.
    conv_antigravity(
        racine,
        other_id,
        [
            {
                "step_index": 1,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-12-10T10:01:00Z",
                "model": "gemini-4-neon-medium",
                "input_tokens": 4_000,
                "cache_read_tokens": 0,
                "output_tokens": 50,
            },
            {
                "step_index": 2,
                "type": "GENERIC",
                "created_at": "2026-12-10T10:01:01Z",
                "content": "Created the following subagent:\n"
                + json.dumps({"conversationId": "66666666-6666-6666-6666-666666666666", "workspaceUris": [uri_b]}),
            },
        ],
    )

    # Sans filtre projet : 5 agents (4 dans l'arbre p_id + other_id).
    tous = list(mc.agents_antigravity(racine))
    assert len(tous) == 5

    # Avec filtre projet_a : seuls les 4 agents de l'arbre p_id sont retenus.
    filtres = list(mc.agents_antigravity(racine, projet=projet_a))
    assert len(filtres) == 4
    par_ident = {ident: (sess, meta, liste) for sess, ident, _, meta, liste in filtres}
    assert set(par_ident) == {"MAIN", c1_id, c2_id, gc_id}
    assert all(sess == p_id for sess, _, _ in par_ident.values())
    assert par_ident["MAIN"][1]["spawnDepth"] == 0
    assert par_ident[c1_id][1]["agentType"] == "research"
    assert par_ident[c1_id][1]["spawnDepth"] == 1
    assert par_ident[c1_id][1]["parentAgentId"] is None
    assert par_ident[c1_id][1]["description"] == "Probe Lookup (Antigravity)"
    assert par_ident[c2_id][1]["agentType"] == "dev-story"
    assert par_ident[c2_id][1]["spawnDepth"] == 1
    assert par_ident[gc_id][1]["spawnDepth"] == 2
    assert par_ident[gc_id][1]["parentAgentId"] == c1_id

    # Vérification CLI : agents.csv (colonne effort) + arbres.csv (regroupement c1 + gc).
    out = tmp_path / "out-arbre"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "mesurer_couts.py",
            "--racine",
            str(tmp_path / "claude-absent"),
            "--antigravity",
            str(racine),
            "--projet",
            str(projet_a),
            "--out",
            str(out),
        ],
    )
    assert mc.main() == 0
    lignes_agents = list(csv.DictReader((out / "agents.csv").open(encoding="utf-8")))
    assert len(lignes_agents) == 4
    efforts = {r["type"]: r["effort"] for r in lignes_agents}
    assert efforts["MAIN"] == "high"
    assert efforts["research"] == ""
    assert efforts["dev-story"] == "high"
    assert efforts["SUB"] == "medium"

    lignes_arbres = list(csv.DictReader((out / "arbres.csv").open(encoding="utf-8")))
    arbres_par_racine = {r["racine"]: r for r in lignes_arbres}
    assert arbres_par_racine[c1_id[-8:]]["agents"] == "2"
    assert arbres_par_racine[c1_id[-8:]]["profondeur_max"] == "2"
    assert arbres_par_racine[c2_id[-8:]]["agents"] == "1"

    # Vérification bilan_tokens : agent_type et effort propagés pour --detail.
    bruts = bt.collecter_bruts_antigravity(racine)
    par_id = {a["id"]: a for a in bruts}
    assert par_id[f"antigravity-{p_id}-1"]["agent_type"] is None
    assert par_id[f"antigravity-{p_id}-1"]["effort"] == "high"
    assert par_id[f"antigravity-{c1_id}-1"]["agent_type"] == "research"
    assert par_id[f"antigravity-{c2_id}-1"]["agent_type"] == "dev-story"
    assert par_id[f"antigravity-{gc_id}-1"]["effort"] == "medium"


def _appel_ag(step: int, ts: str, modele: str = "gemini-4-neon-medium") -> dict:
    return {
        "step_index": step,
        "type": "PLANNER_RESPONSE",
        "created_at": ts,
        "model": modele,
        "input_tokens": 1_000,
        "cache_read_tokens": 0,
        "output_tokens": 10,
    }


def test_filtre_projet_conversation_seule_via_conversation_summaries(tmp_path, capsys):
    """Une conversation principale sans sous-agent ne déclare aucun workspace dans sa transcription :
    --projet la rattache par conversation_summaries.db (voisin de brain), sinon l'exclut en le disant."""
    import sqlite3

    racine = tmp_path / "antigravity" / "brain"
    projet_a = tmp_path / "depot-a"
    projet_b = tmp_path / "depot-b"
    projet_a.mkdir()
    projet_b.mkdir()
    seule_a = "aaaaaaaa-0000-0000-0000-000000000001"
    seule_b = "bbbbbbbb-0000-0000-0000-000000000002"
    inconnue = "cccccccc-0000-0000-0000-000000000003"
    for i, cid in enumerate((seule_a, seule_b, inconnue)):
        conv_antigravity(racine, cid, [_appel_ag(1, f"2026-12-10T10:0{i}:00Z")])
    base = sqlite3.connect(tmp_path / "antigravity" / "conversation_summaries.db")
    base.execute("CREATE TABLE conversation_summaries (conversation_id text, workspace_uris text NOT NULL)")
    # URI au format d'Antigravity : deux-points du lecteur encodé (file:///c%3A/...) sous Windows.
    uri_a = projet_a.resolve().as_uri().replace(":/", "%3A/", 1).replace("file%3A/", "file:/", 1)
    base.executemany(
        "INSERT INTO conversation_summaries VALUES (?, ?)",
        [(seule_a, json.dumps([uri_a])), (seule_b, json.dumps([projet_b.resolve().as_uri()]))],
    )
    base.commit()
    base.close()

    assert len(list(mc.agents_antigravity(racine))) == 3
    filtres = list(mc.agents_antigravity(racine, projet=projet_a))
    assert [sess for sess, *_ in filtres] == [seule_a]
    assert "1 conversation(s) sans workspace connu" in capsys.readouterr().err
    assert [sess for sess, *_ in mc.agents_antigravity(racine, projet=projet_b)] == [seule_b]


def test_filtre_projet_compte_sous_dossiers_et_worktrees(tmp_path):
    """--projet compte aussi une conversation lancée dans un sous-dossier ou un worktree git du dépôt,
    mais pas dans un dossier voisin dont le nom commence pareil."""
    import shutil
    import sqlite3
    import subprocess

    if shutil.which("git") is None:
        pytest.skip("git absent du PATH")
    depot = tmp_path / "depot"
    depot.mkdir()

    def git(*args):
        subprocess.run(["git", "-C", str(depot), *args], check=True, capture_output=True)

    git("init", "-q")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "init")
    worktree = tmp_path / "ailleurs" / "wt"
    git("worktree", "add", "-q", "--detach", str(worktree))
    sous_dossier = depot / "_worktrees" / "banc"
    sous_dossier.mkdir(parents=True)
    voisin = tmp_path / "depot-bis"
    voisin.mkdir()

    racine = tmp_path / "antigravity" / "brain"
    cids = {
        "racine": "aaaaaaaa-0000-0000-0000-000000000001",
        "sous": "bbbbbbbb-0000-0000-0000-000000000002",
        "wt": "cccccccc-0000-0000-0000-000000000003",
        "voisin": "dddddddd-0000-0000-0000-000000000004",
    }
    for i, cid in enumerate(cids.values()):
        conv_antigravity(racine, cid, [_appel_ag(1, f"2026-12-10T10:0{i}:00Z")])
    base = sqlite3.connect(tmp_path / "antigravity" / "conversation_summaries.db")
    base.execute("CREATE TABLE conversation_summaries (conversation_id text, workspace_uris text NOT NULL)")
    dossiers = {"racine": depot, "sous": sous_dossier, "wt": worktree, "voisin": voisin}
    base.executemany(
        "INSERT INTO conversation_summaries VALUES (?, ?)",
        [(cids[k], json.dumps([d.resolve().as_uri()])) for k, d in dossiers.items()],
    )
    base.commit()
    base.close()

    retenues = {sess for sess, *_ in mc.agents_antigravity(racine, projet=depot)}
    assert retenues == {cids["racine"], cids["sous"], cids["wt"]}

def test_meta_sous_agent_par_prompt_quand_un_lancement_echoue(tmp_path):
    """Un invoke_subagent sans « Created » (échec) ne décale pas TypeName et Role des enfants suivants :
    le prompt lancé est rapproché du premier message reçu par l'enfant."""
    racine = tmp_path / "brain"
    parent = "11111111-0000-0000-0000-000000000000"
    enfant = "22222222-0000-0000-0000-000000000000"

    def invoke(type_name: str, role: str, prompt: str) -> dict:
        return {
            "name": "invoke_subagent",
            "args": {"TypeName": json.dumps(type_name), "Role": json.dumps(role), "Prompt": json.dumps(prompt)},
        }

    conv_antigravity(
        racine,
        parent,
        [
            {
                **_appel_ag(1, "2026-12-10T10:00:00Z"),
                "tool_calls": [
                    invoke("echoue", "Lancement raté", "Prompt du lancement raté"),
                    invoke("research", "Bon rôle", "Cherche la ligne de main()\net réponds court."),
                ],
            },
            {
                "step_index": 2,
                "type": "GENERIC",
                "created_at": "2026-12-10T10:00:01Z",
                "content": "Created the following subagent:\n" + json.dumps({"conversationId": enfant}),
            },
        ],
    )
    conv_antigravity(
        racine,
        enfant,
        [
            {
                "step_index": 0,
                "type": "SYSTEM_MESSAGE",
                "created_at": "2026-12-10T10:00:01Z",
                "content": f"<SYSTEM_MESSAGE>\n[Message] timestamp=x sender={parent} priority=HIGH "
                "content=Cherche la ligne de main()\net réponds court.\n</SYSTEM_MESSAGE>",
            },
            _appel_ag(1, "2026-12-10T10:00:02Z"),
        ],
    )
    par_ident = {ident: meta for _, ident, _, meta, _ in mc.agents_antigravity(racine)}
    assert par_ident[enfant]["agentType"] == "research"
    assert par_ident[enfant]["description"] == "Bon rôle (Antigravity)"
