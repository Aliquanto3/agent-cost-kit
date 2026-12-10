"""``bilan_tokens.py --opencode`` (story 1.3) : bilan mensuel, page fr/en/de, mixte, mois vide, robustesse.

Bases SQLite synthétiques construites avec les fixtures de ``test_mesure_opencode`` ; transcriptions Claude Code en tmp_path.
"""

from __future__ import annotations

import json
import re
import sys
from argparse import Namespace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import bilan_tokens as bt
import mesure_opencode as mo
import mesurer_couts as mc
from test_bilan_tokens import ligne
from test_mesure_opencode import SENTINELLE, T0, Base, avec_catalogue, data, modele

MOIS = "2025-10"  # T0 (1_760_000_000_000 ms) tombe le 2025-10-09 UTC
CHEMIN_OPENCODE = "~/.local/share/opencode/opencode.db"
JOUR_MS = 86_400_000


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.delenv(bt.ENV_GABARIT, raising=False)
    mo._decoder_catalogue.cache_clear()


@pytest.fixture
def base(tmp_path):
    return Base(tmp_path / "opencode.db")


def remplir(base, cree=T0 + 1000, dossier="C:/p"):
    """Trois modèles : prix connu (coût stocké différent du recalcul, plus un message sans coût), gratuit, sans prix."""
    sid = "s1aaaaaa-1111"
    base.session(sid, agg=(1000 + 1000 + 10 + 5, 100 + 100 + 10 + 5, 0, 2000 + 2000, 100 + 100), cout=0.01 + 0.0 + 0.02, dossier=dossier)
    base.msg(sid, "assistant", data(1000, 100, 0, 2000, 100, 0.01), cree=cree)  # recalcul : 0,00425 ; stocké : 0,01 (fait foi)
    base.msg(sid, "assistant", data(1000, 100, 0, 2000, 100, None), cree=cree + 1)  # message ancien sans coût : recalcul 0,00425
    base.msg(sid, "assistant", data(10, 10, 0, 0, 0, 0.0, model=modele("m-libre")), cree=cree + 2)
    base.msg(sid, "assistant", data(5, 5, 0, 0, 0, 0.02, model=modele("sans-prix")), cree=cree + 3)
    avec_catalogue(base)
    return base.fini()


def claude(tmp_path, ts="2025-10-01T10:00:00Z"):
    racine = tmp_path / "projects"
    depot = Path("C:/depot/projetA") if sys.platform == "win32" else Path("/depot/projetA")
    dossier = mc.dossier_transcriptions(depot, racine)
    dossier.mkdir(parents=True)
    (dossier / "s.jsonl").write_text(ligne(ts, "msg1", "claude-opus-5-5") + "\n", encoding="utf-8")
    return racine


def options(tmp_path, racine=None, opencode=None, machine="pc", **extra):
    racine = racine if racine is not None else tmp_path / "vide"
    racine.mkdir(exist_ok=True)
    return Namespace(mois=MOIS, dossier=None, racine=racine, machine=machine, out=tmp_path / f"out-{machine}", mix=mc.MIX_DEFAUT,
                     methode=mc.METHODE_DEFAUT, opencode=None if opencode is None else str(opencode), **extra)


def lire(opts, nom=None):
    return json.loads((opts.out / f"{MOIS}-{opts.machine}.json").read_text(encoding="utf-8"))


def page(opts, suffixe=""):
    return (opts.out / f"{MOIS}-{opts.machine}{suffixe}.html").read_text(encoding="utf-8")


def blocs_opencode(bilan):
    return {m["modele"]: m for m in bilan["modeles"] if m.get("source") == "opencode"}


def test_bilan_opencode_seul_titre_et_chemin_de_la_base(base, tmp_path, capsys):
    opts = options(tmp_path, opencode=remplir(base))
    assert bt.commande_collecte(opts) == 0
    bilan = lire(opts)
    assert bilan["sources"] == ["opencode"]
    html = page(opts)
    assert "01 — Bilan OpenCode" in html and CHEMIN_OPENCODE in html
    assert "~/.claude/projects" not in html and "Claude Code" not in html
    assert set(blocs_opencode(bilan)) == {"opencode/m-un", "opencode/m-libre", "opencode/sans-prix"}
    assert SENTINELLE not in json.dumps(bilan) and SENTINELLE not in html
    assert bilan["opencode"]["sessions"] == 1 and bilan["opencode"]["appels"] == 4
    sortie = capsys.readouterr().out
    assert "OpenCode : coût indisponible pour opencode/sans-prix (exclu des totaux)." in sortie
    assert "indispo." in sortie and "claude-opus" not in sortie  # aucun repli sur Opus


def test_bilan_mixte_claude_code_et_opencode(base, tmp_path):
    opts = options(tmp_path, racine=claude(tmp_path), opencode=remplir(base))
    assert bt.commande_collecte(opts) == 0
    bilan = lire(opts)
    assert bilan["sources"] == ["claude-code", "opencode"]
    html = page(opts)
    assert "Claude Code + OpenCode" in html
    assert "<code>~/.claude/projects</code> + <code>" + CHEMIN_OPENCODE + "</code>" in html
    assert "claude-opus-5-5" in {m["modele"] for m in bilan["modeles"]}


def test_mois_sans_session_opencode_sortie_identique(base, tmp_path, capsys):
    ancien = remplir(base, cree=T0 - 60 * JOUR_MS)  # deux mois plus tôt : rien dans le mois du bilan
    racine = claude(tmp_path)
    sans = options(tmp_path, racine=racine, machine="pc")
    avec = options(tmp_path, racine=racine, opencode=ancien, machine="pc")
    avec.out = tmp_path / "out-avec"
    assert bt.commande_collecte(sans) == 0
    assert bt.commande_collecte(avec) == 0
    assert f"Aucune session OpenCode pour {MOIS}" in capsys.readouterr().err

    def normalise(texte):
        return re.sub(r'"genere_le":\s*"[^"]*"', '"genere_le":"-"', texte)

    for suffixe in ("", ".en", ".de"):
        assert normalise(page(avec, suffixe)) == normalise(page(sans, suffixe))
    assert normalise((avec.out / f"{MOIS}-pc.json").read_text(encoding="utf-8")) == normalise((sans.out / f"{MOIS}-pc.json").read_text(encoding="utf-8"))
    assert "opencode" not in lire(avec)


def test_textes_fr_en_de_pour_opencode(base, tmp_path):
    opts = options(tmp_path, opencode=remplir(base))
    assert bt.commande_collecte(opts) == 0
    fr, en, de = page(opts), page(opts, ".en"), page(opts, ".de")
    assert 'id="p-opencode"' in fr and "lu dans la base d'OpenCode (coût stocké par message)" in fr
    assert "OpenCode cost: read from the OpenCode database (cost stored per message)" in en
    assert "OpenCode environmental impact: estimated from the model parameters" in en and "Coût OpenCode :" not in re.sub(r'"note":[^}]*', "", en)
    assert "OpenCode-Kosten: aus der OpenCode-Datenbank gelesen" in de
    assert "Umweltwirkung OpenCode: aus den Modellparametern geschätzt" in de and "lu depuis OpenCode" not in re.sub(r'"note":[^}]*', "", de)
    assert "Claude Code" not in en and "Claude Code" not in de


def test_cout_du_bilan_egal_au_resume_de_mesurer_couts(base, tmp_path, monkeypatch):
    chemin = remplir(base)
    opts = options(tmp_path, opencode=chemin)
    assert bt.commande_collecte(opts) == 0
    blocs = blocs_opencode(lire(opts))
    total_bilan = sum(sum(b["cout"].values()) for b in blocs.values() if b["cout"] is not None)
    assert blocs["opencode/sans-prix"]["cout"] is None
    # Coût stocké 0,01 + recalcul 0,00425 (message sans coût) + gratuit 0 : pas 2 × 0,00425 des parts du recalcul.
    assert total_bilan == pytest.approx(0.01 + 0.00425, abs=5e-6)
    sortie = tmp_path / "resume"
    monkeypatch.setattr(sys, "argv", ["mesurer_couts.py", "--opencode", str(chemin), "--projet", "C:/p", "--out", str(sortie)])
    assert mc.main() == 0
    total_resume = float(re.search(r"\*\*Total : ([0-9.]+) \$\*\*", (sortie / "resume.md").read_text(encoding="utf-8")).group(1))
    assert total_bilan == pytest.approx(total_resume, abs=5e-5)
    assert blocs["opencode/m-un"]["cout_retenu"] == pytest.approx(0.01425)
    assert sum(blocs["opencode/m-un"]["cout"].values()) == pytest.approx(0.01425, abs=5e-6)
    assert sum(blocs["opencode/m-libre"]["cout"].values()) == 0 and blocs["opencode/m-libre"]["gratuit"] is True


def test_parts_retenues_somment_le_cout_retenu():
    ligne_ = {"parts": {"entree": 1.0, "ecriture": 1.0, "lecture": 0.0, "sortie": 2.0}, "cout_sans_cache": 3.0, "cout": 8.0}
    parts, evite = mo._parts_retenues(ligne_)
    assert parts == {"entree": 2.0, "ecriture": 2.0, "lecture": 0.0, "sortie": 4.0} and evite == 6.0
    nul = {"parts": dict.fromkeys(mo.mcx.POSTES, 0.0), "cout_sans_cache": 0.0, "cout": 0.5}  # devenu gratuit depuis l'appel
    parts, _ = mo._parts_retenues(nul)
    assert parts == {"entree": 0.0, "ecriture": 0.0, "lecture": 0.0, "sortie": 0.5}
    zero = {"parts": dict.fromkeys(mo.mcx.POSTES, 0.0), "cout_sans_cache": 0.0, "cout": 0.0}
    assert sum(mo._parts_retenues(zero)[0].values()) == 0


def test_impact_indisponible_et_couverture(base, tmp_path):
    opts = options(tmp_path, opencode=remplir(base))
    assert bt.commande_collecte(opts) == 0
    bilan = lire(opts)
    assert all(b["impact"] is None for b in blocs_opencode(bilan).values())
    assert bilan["impact_partiel"] is True and bilan["cout_partiel"] is True
    assert bilan["modeles_sans_cout"] == ["opencode/sans-prix"]
    couv = bilan["couverture"]
    assert couv["prix_inconnu"]["modeles"] == ["opencode/sans-prix"] and couv["prix_inconnu"]["tokens"] == 10
    assert couv["impact_non_estime"]["modeles"] == ["opencode/m-un", "opencode/m-libre", "opencode/sans-prix"]


def test_base_absente_seule_message_clair_sans_ecriture(tmp_path, capsys):
    opts = options(tmp_path, opencode=tmp_path / "absente.db")
    assert bt.commande_collecte(opts) == 1
    assert "OpenCode : base OpenCode introuvable : absente.db" in capsys.readouterr().err
    assert not opts.out.exists()


def test_schema_inconnu_nomme_la_table(tmp_path, capsys):
    import sqlite3
    chemin = tmp_path / "vieux.db"
    sqlite3.connect(chemin).close()
    assert bt.commande_collecte(options(tmp_path, opencode=chemin)) == 1
    assert "table session_v2 absente de la base OpenCode" in capsys.readouterr().err


def test_base_absente_ne_casse_pas_un_bilan_mixte(tmp_path, capsys):
    opts = options(tmp_path, racine=claude(tmp_path), opencode=tmp_path / "absente.db")
    assert bt.commande_collecte(opts) == 0
    err = capsys.readouterr().err
    assert "base OpenCode introuvable" in err and "OpenCode écarté du bilan" in err
    bilan = lire(opts)
    assert bilan["sources"] == ["claude-code"] and "opencode" not in bilan


@pytest.mark.parametrize("brut", ["[1, 2]", "{\"tokens\": \"beaucoup\"}", "[" * 100_000, "{\"tokens\": {\"input\": -5}}"])
def test_ligne_illisible_ne_plante_pas_le_bilan(base, tmp_path, brut):
    base.session("s1aaaaaa-1111", agg=(10, 5, 0, 0, 0), cout=0.0)
    base.msg("s1aaaaaa-1111", "assistant", data(10, 5, 0, 0, 0, 0.0))
    base.msg("s1aaaaaa-1111", "assistant", brut)
    avec_catalogue(base)
    opts = options(tmp_path, opencode=base.fini())
    assert bt.commande_collecte(opts) == 0
    bilan = lire(opts)
    anomalies = bilan["opencode"]["anomalies"]
    assert anomalies.get("message_illisible", 0) + anomalies.get("usage_absent", 0) >= 1
    assert blocs_opencode(bilan)["opencode/m-un"]["entree"] == 10


def test_fusion_de_deux_machines_somme_les_blocs_opencode(base, tmp_path):
    chemin = remplir(base)
    a, b = options(tmp_path, opencode=chemin, machine="pc1"), options(tmp_path, opencode=chemin, machine="pc2")
    assert bt.commande_collecte(a) == 0 and bt.commande_collecte(b) == 0
    out = tmp_path / "fusion"
    assert bt.commande_fusion(Namespace(fusionner=[str(a.out / f"{MOIS}-pc1.json"), str(b.out / f"{MOIS}-pc2.json")], out=out)) == 0
    fusion = json.loads((out / f"{MOIS}-consolide.json").read_text(encoding="utf-8"))
    assert fusion["sources"] == ["opencode"] and fusion["opencode"]["sessions"] == 2
    blocs = blocs_opencode(fusion)
    assert blocs["opencode/m-un"]["entree"] == 4000 and blocs["opencode/m-un"]["cout_retenu"] == pytest.approx(0.0285)
    assert blocs["opencode/sans-prix"]["cout"] is None
    assert fusion["couverture"]["prix_inconnu"]["modeles"] == ["opencode/sans-prix"]


def test_detail_n_inclut_pas_opencode_et_ne_plante_pas(base, tmp_path):
    opts = options(tmp_path, racine=claude(tmp_path), opencode=remplir(base), detail=True, config=tmp_path / "config.json")
    assert bt.commande_collecte(opts) == 0
    bilan = lire(opts)
    assert "detail" in bilan and "opencode" in bilan["sources"]


def test_console_impact_opencode_non_calcule_pas_absent_d_ecologits(base, tmp_path, capsys):
    """Revue passe 1 : un impact OpenCode non estimé n'est pas attribué à EcoLogits ; ici, modèles sans profil ni famille."""
    assert bt.commande_collecte(options(tmp_path, opencode=remplir(base))) == 0
    sortie = capsys.readouterr().out
    assert "Impact non estimé (sans profil ni famille, ou paramètre local invalide) : 6,430 tokens" in sortie
    assert "absent d'EcoLogits" not in sortie


def test_page_echappe_les_modeles_opencode_sans_cout(tmp_path):
    """Revue passe 1 : un nom de modèle venu d'un bilan JSON (``--fusionner`` sur un fichier forgé) est échappé."""
    gabarit = (Path(bt.__file__).resolve().parent.parent / "skills" / "bilan-tokens" / "gabarit.html").read_text(encoding="utf-8")
    ligne_js = next(l for l in gabarit.splitlines() if 'm.source==="opencode"&&m.cout==null' in l)
    assert "map(m=>esc(m.modele))" in ligne_js
