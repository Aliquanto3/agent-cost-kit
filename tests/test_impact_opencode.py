"""Impact hébergé d'OpenCode (story 1.4 / 4a) : résolution du profil, formule ImpactIA, couverture, bilan mixte.

Bases SQLite synthétiques (fixtures de ``test_mesure_opencode``), tables d'alias dans tmp_path.
"""

from __future__ import annotations

import html
import json
import math
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import bilan_tokens as bt
import mesure_codex as mcx
import mesure_opencode as mo
import mesurer_couts as mc
from test_bilan_detail import lancer_page
from test_bilan_opencode import MOIS, claude, lire, options
from test_mesure_opencode import Base, avec_catalogue, data


@pytest.fixture(autouse=True)
def _cache():
    mo._decoder_catalogue.cache_clear()


@pytest.fixture
def base(tmp_path):
    return Base(tmp_path / "opencode.db")


def fiche(identifiant, **extra):
    return {"id": identifiant, "cost": {"text": {"input": {"price": 1}, "output": {"price": 2}}}, **extra}


CATALOGUE = {
    "openrouter": {"id": "openrouter", "models": {
        "deepseek/deepseek-v4.1-flash-1017": fiche("deepseek/deepseek-v4.1-flash-1017", canonical_id="deepseek/deepseek-v4.1-flash-1017",
                                                   family="deepseek"),
        "acme/glm-inconnu": fiche("acme/glm-inconnu", canonical_id="acme/glm-inconnu-9", family="glm"),
        "acme/acme-opus-7": fiche("acme/acme-opus-7", canonical_id="acme/acme-opus-7"),
        "acme/sans-rien": fiche("acme/sans-rien"),
    }},
    "ollama": {"id": "ollama", "models": {"qwen3:4b": fiche("qwen3:4b", family="qwen")}},
}


def modele_de(provider, ident):
    return {"providerID": provider, "id": ident}


def blocs_de(chemin, mix=None, methode=None):
    mo._decoder_catalogue.cache_clear()
    sessions, _ = mo.lire_sessions(chemin)
    lignes = [a for s in sessions for a in mo.appels(s)]
    mo.chiffrer(lignes, chemin)
    return {b["modele"]: b for b in mo.par_modele(lignes, mix, methode)}


def une_session(base, ident, provider="openrouter"):
    """Un message assistant, une compaction et un reste (agrégat de session plus grand que les messages)."""
    m = modele_de(provider, ident)
    base.session("s1aaaaaa-1111", agg=(1000 + 200 + 50, 300 + 80 + 20, 100 + 10, 5000 + 400 + 500, 100 + 20))
    base.con.execute("UPDATE session_v2 SET model=? WHERE id=?", (json.dumps(m), "s1aaaaaa-1111"))  # le reste porte le modèle de la session
    base.msg("s1aaaaaa-1111", "assistant", data(1000, 300, 100, 5000, 100, 0.01, model=m))
    base.msg("s1aaaaaa-1111", "compaction", data(200, 80, 10, 400, 20, 0.002, model=m), cree=1_760_000_002_000)
    avec_catalogue(base, CATALOGUE)
    return base.fini()


def attendu_energie_min(entree, lu, sortie, appels, cle, ttft):
    """Formule ImpactIA écrite à la main (borne basse, énergie Wh) : docs/impact-input-impactia.md."""
    total, _, actif, _ = mc.PARAMETRES[cle][0], 0, mc.PARAMETRES[cle][2], 0
    alpha, beta, gamma = mc.GPU_ENERGIE
    la, lb, lg = mc.GPU_LATENCE
    prefill = mc.PREFILL_COEF * (ttft / mc.PREFILL_TTFT_REF) * entree + mc.PREFILL_ORDONNEE * appels
    duree = sortie * (la * actif + lb * mc.LOT + lg) + prefill
    gpus = 2 ** math.ceil(math.log2(max(1, math.ceil(1.2 * total * 16 / 8 / mc.GPU_MEMOIRE_GO))))
    e_ti = duree / 3600 * (mc.SERVEUR_PUISSANCE_W + mc.RESEAU_W) * (gpus / mc.SERVEUR_GPUS) / mc.LOT \
        + gpus * sortie * (alpha * math.exp(beta * mc.LOT) * actif + gamma)
    return mc.PUE[0] * e_ti  # hébergeur openrouter : PUE par défaut, jamais celui de Mistral (revue 4a passe 2)


def test_profil_exact_formule_impactia_et_nombre_d_appels_exact(base):
    chemin = une_session(base, "deepseek/deepseek-v4.1-flash-1017")
    bloc = blocs_de(chemin)["openrouter/deepseek/deepseek-v4.1-flash-1017"]
    # assistant (1 appel) + compaction (1 appel) ; le reste (appels: 0) apporte ses tokens, pas d'appel.
    assert bloc["appels"] == 2 and bloc["qualite"] == "profil" and bloc["impact_cle"] == "deepseek-v4-1-flash-1017"
    entree = (1000 + 100) + (200 + 20) + 50  # entrée + écriture : assistant, compaction, reste
    sortie = (300 + 100) + (80 + 10) + (20 + 0)  # sortie + raisonnement ; le reste porte 20 de sortie
    lu = 5000 + 400 + 500
    assert (bloc["entree"] + bloc["ecrit_5m"], bloc["sortie"], bloc["lu"]) == (entree, sortie, lu)
    attendu = attendu_energie_min(entree, lu, sortie, 2, "deepseek-v4-1-flash-1017", 0.5)
    assert bloc["impact"]["energie_wh"][0] == pytest.approx(attendu, rel=1e-12)
    # Borne haute : la lecture du cache compte comme de l'entrée.
    assert bloc["impact"]["energie_wh"][1] > bloc["impact"]["energie_wh"][0]
    assert bloc["statut"]["impact"] == "calcule" and "profil exact (deepseek-v4-1-flash-1017)" in bloc["statut"]["raisons"][-1]


def test_ordonnee_a_l_origine_proportionnelle_au_nombre_d_appels_exact():
    lignes = [{"entree": 0, "ecrit_5m": 0, "ecrit_1h": 0, "lu": 0, "sortie": 0, "appels": n} for n in (0, 1, 3)]
    profil = mo.resoudre_profil("openrouter", "x", "deepseek/deepseek-v4.1-flash-1017")
    e = [mo.calculer_impact([l], profil, "USA", "impactia")["energie_wh"][0] for l in lignes]
    assert e[0] == 0.0  # le reste seul (appels: 0, aucun token) ne coûte rien
    assert e[2] == pytest.approx(3 * e[1], rel=1e-12)
    assert e[1] == pytest.approx(attendu_energie_min(0, 0, 0, 1, "deepseek-v4-1-flash-1017", 0.5), rel=1e-12)


def test_methode_ecologits_compte_la_sortie_seule(base):
    chemin = une_session(base, "deepseek/deepseek-v4.1-flash-1017")
    bloc = blocs_de(chemin, methode="ecologits")["openrouter/deepseek/deepseek-v4.1-flash-1017"]
    sortie = 400 + 90 + 20
    attendu = mc.impact("deepseek-v4-1-flash-1017", sortie, methode="ecologits", infra="")  # openrouter : PUE/WUE par défaut
    assert bloc["impact"]["energie_wh"] == [attendu["energie_wh"]["min"], attendu["energie_wh"]["max"]]


def test_famille_donne_un_proxy(base):
    chemin = une_session(base, "acme/glm-inconnu")
    bloc = blocs_de(chemin)["openrouter/acme/glm-inconnu"]
    assert bloc["qualite"] == "proxy" and bloc["impact_cle"] == "glm" and bloc["impact"] is not None
    assert bloc["statut"]["impact"] == "proxy"
    params = mc.PARAMETRES_FAMILLE["glm"]
    assert params == (320, 753, 18, 40) and mc.TTFT_FAMILLE["glm"] == 0.5  # proxy glm de tarifs.json
    direct = mc.impact("glm", 510, entree=1370, lu=5900, appels=2, params=params, ttft_s=mc.TTFT_FAMILLE["glm"], infra="")
    assert bloc["impact"]["gwp_gco2e"] == [direct["gwp_gco2e"]["min"], direct["gwp_gco2e"]["max"]]


def test_sans_profil_ni_famille_pas_de_repli_opus(base):
    chemin = une_session(base, "acme/acme-opus-7")
    bloc = blocs_de(chemin)["openrouter/acme/acme-opus-7"]
    assert bloc["impact"] is None and bloc["qualite"] == "non_estime" and bloc["impact_cle"] is None
    assert bloc["statut"]["impact"] == "indisponible" and "opus" not in " ".join(bloc["statut"]["raisons"]).replace("acme-opus-7", "")
    assert mo.resoudre_profil("openrouter", "acme/acme-opus-7")["qualite"] == "non_estime"
    assert mo.resoudre_profil("x", "opus", None, None)["params"] is None  # « opus » dans le nom n'est pas une famille
    assert mo.resoudre_profil("x", "m", None, "opuscule")["qualite"] == "non_estime"


def test_modele_local_ollama_formule_locale_calculee_a_la_main(base):
    chemin = une_session(base, "qwen3:4b", provider="ollama")
    bloc = blocs_de(chemin, mix="USA")["ollama/qwen3:4b"]  # --mix USA ne s'applique pas au local : mix local FRA par défaut
    assert bloc["qualite"] == "local" and bloc["statut"]["impact"] == "calcule" and bloc["impact_cle"] is None
    # Revue 4b passe 1 : durée mesurée par appel (completed - created = 2,5 s pour l'assistant et la compaction) ; le reste
    # (pas un appel : sortie 20, entrée 50, lecture 500) est estimé aux débits par défaut (30 tok/s sortie, 400 en entrée).
    # Défauts : 200 W, 350 kgCO2e sur 5 ans.
    d_min = 2.5 + 2.5 + 20 / 30 + 50 / 400  # 5,791 666... s
    d_max = d_min + 500 / 400  # 7,041 666... s
    vie_s = 5 * 365.25 * 86400
    for i, d in enumerate((d_min, d_max)):
        e_kwh = d * 200 / 3600 / 1000
        assert bloc["impact"]["energie_wh"][i] == pytest.approx(d * 200 / 3600, rel=1e-12)
        assert bloc["impact"]["gwp_gco2e"][i] == pytest.approx((e_kwh * 0.04144 + 350 * d / vie_s) * 1000, rel=1e-12)  # mix FRA
        assert bloc["impact"]["eau_l"][i] == pytest.approx(e_kwh * 3.6737, rel=1e-12)  # eau du mix seule : ni PUE ni WUE de site
        assert bloc["impact"]["pe_mj"][i] == pytest.approx(e_kwh * 9.3135, rel=1e-12)
        assert bloc["impact"]["adpe_mgsbe"][i] == pytest.approx(e_kwh * 4.858e-8 * 1e6, rel=1e-12)
    # Sans réseau, PUE ni bâtiment : l'énergie est exactement durée × P / 3600 (une formule hébergée ajouterait un PUE > 1).
    assert bloc["impact"]["energie_wh"] == pytest.approx([0.32175925925925924, 0.3912037037037037], rel=1e-12)
    assert bloc["appels_duree_mesuree"] == 2 and bloc["parametres_tag"] == {"total_md": 4.0, "actifs_md": None}
    # Mix local : --mix-local (paramètre), indépendant de --mix.
    usa = blocs_de(chemin, mix="FRA")
    mo._decoder_catalogue.cache_clear()
    sessions, _ = mo.lire_sessions(chemin)
    lignes = [a for s in sessions for a in mo.appels(s)]
    mo.chiffrer(lignes, chemin)
    bloc_usa = mo.par_modele(lignes, "FRA", None, "USA")[0]
    assert bloc_usa["impact"]["gwp_gco2e"][0] == pytest.approx((d_min * 200 / 3600 / 1000 * 0.3844 + 350 * d_min / vie_s) * 1000, rel=1e-12)
    assert bloc_usa["hypotheses"]["mix_local"] == "USA" and usa["ollama/qwen3:4b"]["hypotheses"]["mix_local"] == "FRA"
    # Même un canonical_id qui aurait un profil n'ouvre pas la formule hébergée pour un modèle Ollama.
    assert mo.resoudre_profil("ollama", "x", "deepseek/deepseek-v4.1-flash-1017")["qualite"] == "local"


def test_parametres_par_defaut_affiches_comme_hypotheses(base):
    bloc = blocs_de(une_session(base, "qwen3:4b", provider="ollama"))["ollama/qwen3:4b"]
    assert bloc["hypotheses"] == {"p_machine_w": 200.0, "fabrication_kgco2e": 350.0, "duree_vie_ans": 5.0, "sortie_tokens_par_s": 30.0,
                                  "entree_tokens_par_s": 400.0, "mix_local": "FRA"}
    assert "formule locale (hypotheses par defaut)" in bloc["statut"]["raisons"][-1]
    ligne = mo.libelle_hypotheses(bloc["hypotheses"])
    assert ("hypothèses par défaut, non mesurées : machine 200 W sous charge, fabrication 350 kgCO2e amortie sur 5 ans, "
            "30 tokens/s en sortie et 400 tokens/s en entrée, mix FRA, sans réseau, PUE ni bâtiment") in ligne
    console = mo.lignes_console([bloc])
    assert any(l.startswith("OpenCode : modèles locaux (Ollama) : hypothèses par défaut") for l in console)
    assert not any("non estimé pour l'instant" in l for l in console)
    assert any(l.endswith("local : 1, non estimé : 0) ; 100.0% des tokens de sortie couverts.") for l in console)
    assert ("OpenCode : modèles locaux : durée d'inférence mesurée pour 2 appel(s) sur 2, le reste estimé par les débits par défaut "
            "(même débit pour tout modèle).") in console
    assert "impact local : duree mesuree pour 2 appel(s) sur 2, le reste estime par les debits par defaut" in bloc["statut"]["raisons"]
    assert "parametres d'apres le tag : 4 Md au total, actifs non precises (affichage seulement)" in bloc["statut"]["raisons"]


@pytest.mark.parametrize("local", [
    {"p_machine_w": "beaucoup"}, {"p_machine_w": -200}, {"p_machine_w": 0}, {"p_machine_w": True}, {"p_machine_w": None},
    {"p_machine_w": float("nan")}, {"p_machine_w": float("inf")}, {"p_machine_w": None, "_absent": True},
    {"duree_vie_ans": -1}, {"fabrication_kgco2e": "x"}, {"sortie_tokens_par_s": 0}, {"entree_tokens_par_s": [1]}, "pas un dict",
])
def test_parametre_local_invalide_impact_null_et_anomalie(base, tmp_path, local):
    valides = {"p_machine_w": 200, "fabrication_kgco2e": 350, "duree_vie_ans": 5, "sortie_tokens_par_s": 30, "entree_tokens_par_s": 400}
    if isinstance(local, dict):
        local = {**valides, **local}
        if local.pop("_absent", False):
            del local["p_machine_w"]
    chemin_table = tmp_path / "impact.json"
    chemin_table.write_text(json.dumps({"alias": {}, "local": local}), encoding="utf-8")  # NaN et Infinity : json de Python
    table = mo.table_impact(chemin_table)
    chemin = une_session(base, "qwen3:4b", provider="ollama")
    sessions, _ = mo.lire_sessions(chemin)
    lignes = [a for s in sessions for a in mo.appels(s)]
    mo.chiffrer(lignes, chemin)
    bloc = mo.par_modele(lignes, table=table)[0]
    assert bloc["impact"] is None and bloc["qualite"] == "non_estime" and "hypotheses" not in bloc
    assert bloc["statut"]["impact"] == "indisponible"
    assert "parametre local absent ou invalide (" in bloc["statut"]["raisons"][-1] and "non estime" in bloc["statut"]["raisons"][-1]
    assert mo.couverture([bloc])["non_estime"]["modeles"] == 1 and mo.couverture([bloc])["local"]["modeles"] == 0


def test_parametre_invalide_nomme_dans_la_raison(base, tmp_path):
    chemin_table = tmp_path / "impact.json"
    chemin_table.write_text(json.dumps({"alias": {}, "local": {"p_machine_w": -1, "fabrication_kgco2e": 1, "duree_vie_ans": 1,
                                                                 "sortie_tokens_par_s": 1}}), encoding="utf-8")
    assert mo.parametres_locaux(mo.table_impact(chemin_table)) == (None, ["p_machine_w", "entree_tokens_par_s"])
    assert mo.parametres_locaux({"alias": {}, "local": {}})[1] == list(mo.PARAMETRES_LOCAUX)


def test_mix_local_inconnu_ne_plante_pas(base):
    chemin = une_session(base, "qwen3:4b", provider="ollama")
    sessions, _ = mo.lire_sessions(chemin)
    lignes = [a for s in sessions for a in mo.appels(s)]
    mo.chiffrer(lignes, chemin)
    bloc = mo.par_modele(lignes, mix_local="XXX")[0]
    assert bloc["impact"] is None and bloc["qualite"] == "non_estime" and "mix local inconnu (XXX)" in bloc["statut"]["raisons"][-1]


def test_bilan_mixte_hebergee_et_locale_la_couverture_compte_les_deux(base, tmp_path, capsys):
    s = "s1aaaaaa-1111"
    base.session(s, agg=(30, 30, 0, 0, 0))
    base.msg(s, "assistant", data(10, 10, 0, 0, 0, 0.0, model=modele_de("openrouter", "deepseek/deepseek-v4.1-flash-1017")))
    base.msg(s, "assistant", data(10, 10, 0, 0, 0, 0.0, model=modele_de("ollama", "qwen3:4b")), cree=1_760_000_001_000)
    base.msg(s, "assistant", data(10, 10, 0, 0, 0, 0.0, model=modele_de("openrouter", "acme/acme-opus-7")), cree=1_760_000_002_000)
    avec_catalogue(base, CATALOGUE)
    opts = options(tmp_path, opencode=base.fini())
    assert bt.commande_collecte(opts) == 0
    bilan = lire(opts)
    assert {m["modele"]: m["qualite"] for m in bilan["modeles"]} == {
        "openrouter/deepseek/deepseek-v4.1-flash-1017": "profil", "ollama/qwen3:4b": "local", "openrouter/acme/acme-opus-7": "non_estime"}
    local = next(m for m in bilan["modeles"] if m["qualite"] == "local")
    assert local["impact"] is not None and local["hypotheses"]["mix_local"] == "FRA"
    assert bilan["modeles_sans_impact"] == ["openrouter/acme/acme-opus-7"]  # le local n'est plus « non estimé »
    assert bilan["couverture"]["impact_non_estime"]["modeles"] == ["openrouter/acme/acme-opus-7"]
    sortie = capsys.readouterr().out
    assert "OpenCode : impact couvert pour 2 appels sur 3 (profil exact : 1 modèle(s), proxy de famille : 0, local : 1, non estimé : 1) ; 66.7% des tokens de sortie couverts." in sortie
    assert "OpenCode : modèles locaux (Ollama) : hypothèses par défaut, non mesurées : machine 200 W" in sortie
    assert mo.couverture(bilan["modeles"])["part_sortie_couverte"] == pytest.approx(2 / 3)


def test_hosted_inchange_par_la_formule_locale(base):
    """Un modèle hébergé du même bilan que le local garde exactement son impact hébergé (PUE, réseau, bâtiment)."""
    chemin = une_session(base, "deepseek/deepseek-v4.1-flash-1017")
    bloc = blocs_de(chemin)["openrouter/deepseek/deepseek-v4.1-flash-1017"]
    assert "hypotheses" not in bloc and bloc["qualite"] == "profil"
    assert bloc["impact"]["energie_wh"][0] == pytest.approx(attendu_energie_min(1370, 5900, 510, 2, "deepseek-v4-1-flash-1017", 0.5), rel=1e-12)


def test_page_et_resume_affichent_les_hypotheses_locales(base, tmp_path, monkeypatch, capsys):
    chemin = une_session(base, "qwen3:4b", provider="ollama")
    opts = options(tmp_path, opencode=chemin)
    assert bt.commande_collecte(opts) == 0
    pages = {s: (opts.out / f"{MOIS}-pc{s}.html").read_text(encoding="utf-8") for s in ("", ".en", ".de")}
    assert "Modèles locaux (Ollama) : hypothèses par défaut, non mesurées : machine ${nf(hy.p_machine_w,0)} W" in pages[""]
    assert "Local models (Ollama): default assumptions, not measured: machine ${nf(hy.p_machine_w,0)} W under load" in pages[".en"]
    assert "Lokale Modelle (Ollama): Standardannahmen, nicht gemessen: Maschine ${nf(hy.p_machine_w,0)} W unter Last" in pages[".de"]
    assert all("les modèles locaux ou sans profil" not in p and "local or profile-less" not in p for p in pages.values())
    sortie = tmp_path / "resume"
    monkeypatch.setattr(sys, "argv", ["mesurer_couts.py", "--opencode", str(chemin), "--projet", "C:/Mon Projet", "--out", str(sortie),
                                      "--mix-local", "USA"])
    assert mc.main() == 0
    resume = (sortie / "resume.md").read_text(encoding="utf-8")
    assert "Estimé par la formule locale, modèles locaux (Ollama) : hypothèses par défaut, non mesurées : machine 200 W sous charge" in resume
    assert "mix USA, sans réseau, PUE ni bâtiment" in resume and "`ollama/qwen3:4b`" in resume
    assert "local 2, non estimé 0 ; 100.0% des tokens de sortie couverts." in resume
    assert "formule locale à hypothèses par défaut, estimé" in resume and "non estimé pour l'instant" not in resume
    assert "mix USA" in capsys.readouterr().out


@pytest.mark.parametrize(("brut", "attendu"), [
    ("deepseek/deepseek-v4.1-flash-1017", "deepseek-v4-1-flash-1017"),
    ("DeepSeek/DeepSeek-V4.1-Flash-1017", "deepseek-v4-1-flash-1017"),
    ("openrouter/deepseek/deepseek-v4.1", "deepseek-v4-1"),
    ("mistral-large-4", "mistral-large-4"),
    ("", None), ("   ", None), (None, None), (12, None), ({"a": 1}, None), ("deepseek/", None),
])
def test_normalisation_du_canonical_id(brut, attendu):
    assert mo.normaliser_canonical(brut) == attendu


def test_ordre_exact_puis_alias_puis_famille(tmp_path):
    chemin = tmp_path / "impact.json"
    chemin.write_text(json.dumps({"alias": {"Acme/Mon-Modele.2": "mistral-large-4", "acme/exact.1": "gemini-4-neon"},
                                  "local": {}}), encoding="utf-8")
    table = mo.table_impact(chemin)
    assert table["alias"] == {"mon-modele-2": "mistral-large-4", "exact-1": "gemini-4-neon"}
    p = mo.resoudre_profil("openrouter", "m", "acme/mon-modele.2", "deepseek", table)  # alias avant famille
    assert (p["qualite"], p["cle"]) == ("profil", "mistral-large-4") and p["params"] == mc.PARAMETRES["mistral-large-4"]
    assert p["ttft"] == mc.TTFT["mistral-large-4"]
    # Clé exacte avant alias : le canonical est déjà une clé de tarifs.json.
    p = mo.resoudre_profil("openrouter", "m", "gemini-4-neon", "deepseek", {"alias": {"gemini-4-neon": "mistral-large-4"}, "local": {}})
    assert p["cle"] == "gemini-4-neon"
    # Sinon famille (proxy), sinon non estimé.
    assert mo.resoudre_profil("openrouter", "m", "inconnu/x", "mistral-large", table)["qualite"] == "proxy"
    assert mo.resoudre_profil("openrouter", "m", "inconnu/x", "claude-opus", table)["cle"] == "opus"
    assert mo.resoudre_profil("openrouter", "m", "inconnu/x", "gpt", table)["qualite"] == "non_estime"


def test_fichier_d_alias_livre_est_valide():
    table = mo.table_impact()
    assert set(table) == {"alias", "local"} and set(table["local"]) == set(mo.PARAMETRES_LOCAUX)
    assert mo.parametres_locaux(table)[1] == []  # les cinq valeurs par défaut sont valides
    for cible in table["alias"].values():  # chaque alias pointe une clé de tarifs.json
        assert cible in mc.PARAMETRES and cible in mc.TTFT


@pytest.mark.parametrize("contenu", [None, "pas du json", "[1, 2]", '{"alias": [1], "local": 3}', '{"alias": {"a": 3, "": "b", "c": "d"}}'])
def test_fichier_d_alias_illisible_ne_plante_pas(tmp_path, contenu):
    chemin = tmp_path / "impact.json"
    if contenu is not None:
        chemin.write_text(contenu, encoding="utf-8")
    table = mo.table_impact(chemin)
    assert set(table) == {"alias", "local"} and isinstance(table["local"], dict)
    assert set(table["alias"]) <= {"c"}


def test_profil_invalide_ne_plante_jamais(monkeypatch):
    lignes = [{"entree": 10, "ecrit_5m": 0, "ecrit_1h": 0, "lu": 0, "sortie": 10, "appels": 1}]
    for params, ttft in (((0, 0, 0, 0), 0.5), ((float("nan"), 1, 1, 1), 0.5), ((1, 1, 1, 1), -1), ((1, 1, 1), 0.5), (None, 0.5)):
        assert mo.calculer_impact(lignes, {"qualite": "profil", "cle": "x", "params": params, "ttft": ttft}, "USA", "impactia") is None
    bon = mo.resoudre_profil("openrouter", "m", "deepseek/deepseek-v4.1-flash-1017")
    assert mo.calculer_impact(lignes, bon, "MIX-INCONNU", "impactia") is None  # mix inconnu : pas d'exception
    assert mo.calculer_impact(lignes, bon, "USA", "methode-inconnue") is None
    monkeypatch.setitem(mc.PARAMETRES, "deepseek-v4-1-flash-1017", (552, 552, -16, 16))  # table corrompue : repli sur famille
    assert mo.resoudre_profil("openrouter", "m", "deepseek/deepseek-v4.1-flash-1017", "deepseek")["qualite"] == "proxy"
    monkeypatch.setitem(mc.PARAMETRES_FAMILLE, "deepseek", (0, 0, 0, 0))
    assert mo.resoudre_profil("openrouter", "m", "deepseek/deepseek-v4.1-flash-1017", "deepseek")["qualite"] == "non_estime"


def test_catalogue_malforme_ne_plante_pas_la_resolution(base):
    base.session("s1aaaaaa-1111", agg=(10, 5, 0, 0, 0))
    base.msg("s1aaaaaa-1111", "assistant", data(10, 5, 0, 0, 0, 0.0, model=modele_de("openrouter", "deepseek/deepseek-v4.1-flash-1017")))
    avec_catalogue(base, {"openrouter": {"models": {"deepseek/deepseek-v4.1-flash-1017": {"canonical_id": 12, "family": ["x"]}}}})
    bloc = blocs_de(base.fini())["openrouter/deepseek/deepseek-v4.1-flash-1017"]
    # canonical illisible : le nom du modèle (préfixe retiré, points en tirets) donne tout de même la clé exacte.
    assert bloc["qualite"] == "profil" and bloc["impact"] is not None


def test_bilan_couverture_proxy_et_non_estime_console_et_json(base, tmp_path, capsys):
    s = "s1aaaaaa-1111"
    base.session(s, agg=(30, 30, 0, 0, 0))
    base.msg(s, "assistant", data(10, 10, 0, 0, 0, 0.0, model=modele_de("openrouter", "deepseek/deepseek-v4.1-flash-1017")))
    base.msg(s, "assistant", data(10, 10, 0, 0, 0, 0.0, model=modele_de("openrouter", "acme/glm-inconnu")), cree=1_760_000_001_000)
    base.msg(s, "assistant", data(10, 10, 0, 0, 0, 0.0, model=modele_de("openrouter", "acme/acme-opus-7")), cree=1_760_000_002_000)
    avec_catalogue(base, CATALOGUE)
    opts = options(tmp_path, opencode=base.fini())
    assert bt.commande_collecte(opts) == 0
    bilan = lire(opts)
    qualites = {m["modele"]: m["qualite"] for m in bilan["modeles"]}
    assert qualites == {"openrouter/deepseek/deepseek-v4.1-flash-1017": "profil", "openrouter/acme/glm-inconnu": "proxy",
                        "openrouter/acme/acme-opus-7": "non_estime"}
    couv = bilan["couverture"]
    assert couv["impact_proxy"]["modeles"] == ["openrouter/acme/glm-inconnu"] and couv["impact_proxy"]["appels"] == 1
    assert couv["impact_non_estime"]["modeles"] == ["openrouter/acme/acme-opus-7"] and couv["impact_non_estime"]["tokens"] == 20
    assert bilan["modeles_sans_impact"] == ["openrouter/acme/acme-opus-7"]
    sortie = capsys.readouterr().out
    assert "Impact non estimé (sans profil ni famille, ou paramètre local invalide) : 20 tokens (33.3%) (openrouter/acme/acme-opus-7)" in sortie
    assert "Impact estimé par proxy de famille (profil exact absent) : 20 tokens (33.3%) (openrouter/acme/glm-inconnu)" in sortie
    assert "OpenCode : impact couvert pour 2 appels sur 3 (profil exact : 1 modèle(s), proxy de famille : 1, local : 0, non estimé : 1) ; 66.7% des tokens de sortie couverts." in sortie
    assert "absent d'EcoLogits" not in sortie and "claude-opus" not in sortie


def test_page_decrit_la_couverture_en_trois_langues(base, tmp_path):
    base.session("s1aaaaaa-1111", agg=(20, 20, 0, 0, 0))
    base.msg("s1aaaaaa-1111", "assistant", data(10, 10, 0, 0, 0, 0.0, model=modele_de("openrouter", "deepseek/deepseek-v4.1-flash-1017")))
    base.msg("s1aaaaaa-1111", "assistant", data(10, 10, 0, 0, 0, 0.0, model=modele_de("openrouter", "acme/glm-inconnu")), cree=1_760_000_001_000)
    avec_catalogue(base, CATALOGUE)
    opts = options(tmp_path, opencode=base.fini())
    assert bt.commande_collecte(opts) == 0
    pages = {s: (opts.out / f"{MOIS}-pc{s}.html").read_text(encoding="utf-8") for s in ("", ".en", ".de")}
    assert "Impact environnemental OpenCode : estimé d'après les paramètres du modèle" in pages[""]
    assert "OpenCode environmental impact: estimated from the model parameters" in pages[".en"]
    assert "Umweltwirkung OpenCode: aus den Modellparametern geschätzt" in pages[".de"]
    assert all("non calculé pour OpenCode" not in p and "not computed for OpenCode" not in p and "für OpenCode nicht berechnet" not in p
               for p in pages.values())


def test_bilan_mixte_claude_code_et_opencode_couverture_combinee(base, tmp_path, capsys):
    base.session("s1aaaaaa-1111", agg=(40, 40, 0, 0, 0))
    base.msg("s1aaaaaa-1111", "assistant", data(10, 10, 0, 0, 0, 0.0, model=modele_de("openrouter", "acme/glm-inconnu")))
    base.msg("s1aaaaaa-1111", "assistant", data(30, 30, 0, 0, 0, 0.0, model=modele_de("openrouter", "acme/acme-opus-7")), cree=1_760_000_001_000)
    avec_catalogue(base, CATALOGUE)
    racine = claude(tmp_path)  # un appel claude-opus-5-5 : 1000 entrée, 50 sortie, 2000 lus ; connu d'EcoLogits
    opts = options(tmp_path, racine=racine, opencode=base.fini())
    assert bt.commande_collecte(opts) == 0
    bilan = lire(opts)
    assert bilan["sources"] == ["claude-code", "opencode"]
    couv = bilan["couverture"]
    assert couv["impact_non_estime"] == {"appels": 1, "entree": 30, "lu": 0, "sortie": 30, "tokens": 60, "modeles": ["openrouter/acme/acme-opus-7"]}
    assert couv["impact_proxy"]["modeles"] == ["openrouter/acme/glm-inconnu"]
    claude_bloc = next(m for m in bilan["modeles"] if m["modele"] == "claude-opus-5-5")
    assert claude_bloc["impact"] is not None and "qualite" not in claude_bloc and "impact_connu" not in claude_bloc
    sortie = capsys.readouterr().out
    assert "Impact non estimé (sans profil ni famille, ou paramètre local invalide) : 60 tokens" in sortie


def test_non_regression_claude_code_sans_opencode_pas_de_cle_proxy(tmp_path):
    opts = options(tmp_path, racine=claude(tmp_path))
    assert bt.commande_collecte(opts) == 0
    bilan = lire(opts)
    assert "couverture" not in bilan and all("qualite" not in m for m in bilan["modeles"])


def test_fusion_de_deux_machines_somme_l_impact_opencode(base, tmp_path):
    base.session("s1aaaaaa-1111", agg=(1000, 100, 0, 500, 0))
    base.msg("s1aaaaaa-1111", "assistant", data(1000, 100, 0, 500, 0, 0.0, model=modele_de("openrouter", "deepseek/deepseek-v4.1-flash-1017")))
    avec_catalogue(base, CATALOGUE)
    chemin = base.fini()
    a, b = options(tmp_path, opencode=chemin, machine="pc1"), options(tmp_path, opencode=chemin, machine="pc2")
    assert bt.commande_collecte(a) == 0 and bt.commande_collecte(b) == 0
    from argparse import Namespace
    out = tmp_path / "fusion"
    assert bt.commande_fusion(Namespace(fusionner=[str(a.out / f"{MOIS}-pc1.json"), str(b.out / f"{MOIS}-pc2.json")], out=out)) == 0
    fusion = json.loads((out / f"{MOIS}-consolide.json").read_text(encoding="utf-8"))
    bloc = next(m for m in fusion["modeles"] if m.get("source") == "opencode")
    un = next(m for m in lire(a)["modeles"] if m.get("source") == "opencode")
    assert bloc["qualite"] == "profil" and bloc["statut"]["impact"] == "calcule"
    assert bloc["impact"]["energie_wh"] == [2 * un["impact"]["energie_wh"][0], 2 * un["impact"]["energie_wh"][1]]
    assert "impact_partiel" not in fusion


def test_sommer_blocs_un_cote_sans_impact_donne_non_estime():
    def bloc(impact, qualite, **extra):
        return {"modele": "m", "source": "opencode", "appels": 1, "entree": 1, "ecrit_5m": 0, "ecrit_1h": 0, "lu": 0, "sortie_declaree": 1,
                "sortie": 1, "raisonnement": 0, "tokens_non_ventiles": 0, "cout": None, "cout_sans_cache": None, "impact": impact,
                "qualite": qualite, "impact_cle": "x" if impact else None, "statut": mcx.statut(None, ["a"], qualite if impact else None),
                "tarif": None, **extra}
    g = {gr: [1.0, 2.0] for gr in mc.GRANDEURS}
    somme = mcx.sommer_blocs([[bloc(g, "profil")], [bloc(None, "non_estime")]])[0]
    assert somme["impact"] is None and somme["qualite"] == "non_estime" and somme["impact_cle"] is None
    assert somme["statut"]["impact"] == "indisponible"
    mixte = mcx.sommer_blocs([[bloc(g, "profil")], [bloc(g, "proxy")]])[0]
    assert mixte["qualite"] == "proxy" and mixte["impact"]["energie_wh"] == [2.0, 4.0] and mixte["statut"]["impact"] == "proxy"
    # Local avec impact + local sans impact (pré-4b ou paramètre invalide) : qualite=non_estime et hypotheses retirées.
    hy = {"p_machine_w": 200.0, "fabrication_kgco2e": 350.0, "duree_vie_ans": 5.0, "sortie_tokens_par_s": 30.0,
          "entree_tokens_par_s": 400.0, "mix_local": "FRA"}
    zero = dict.fromkeys(mcx.POSTES, 0.0)
    loc_ok = bloc(g, "local", cout=zero, cout_sans_cache=0.0, hypotheses=hy, gratuit=True, ttl_inconnu=False)
    for qualite_sans in ("local", "non_estime"):
        loc_sans = bloc(None, qualite_sans, cout=zero, cout_sans_cache=0.0, gratuit=False, ttl_inconnu=True)
        for ordre in ([[loc_ok], [loc_sans]], [[loc_sans], [loc_ok]]):
            f = mcx.sommer_blocs(ordre)[0]
            assert f["impact"] is None and f["qualite"] == "non_estime" and "hypotheses" not in f
            assert f["statut"]["impact"] == "indisponible" and mo.couverture([f])["part_sortie_couverte"] == 0.0
            assert f["ttl_inconnu"] is True and f["gratuit"] is False
    # gratuit passe à False si l'un des côtés a un coût absent (null).
    f_null = mcx.sommer_blocs([[loc_ok], [bloc(g, "local", cout=None, gratuit=True, ttl_inconnu=False)]])[0]
    assert f_null["cout"] is None and f_null["gratuit"] is False


def test_mesurer_couts_opencode_affiche_impact_et_couverture(base, tmp_path, monkeypatch, capsys):
    chemin = une_session(base, "deepseek/deepseek-v4.1-flash-1017")
    sortie = tmp_path / "resume"
    monkeypatch.setattr(sys, "argv", ["mesurer_couts.py", "--opencode", str(chemin), "--projet", "C:/Mon Projet", "--out", str(sortie)])
    assert mc.main() == 0
    resume = (sortie / "resume.md").read_text(encoding="utf-8")
    assert "- Impact (ImpactIA, expérimental, mix USA) : " in resume and "(1 modèle(s) sur 1)." in resume
    assert "- Couverture : profil exact 2 appels, proxy de famille 0, local 0, non estimé 0 ; 100.0% des tokens de sortie couverts." in resume
    out = capsys.readouterr().out
    assert "Impact (ImpactIA, expérimental, mix USA) : " in out and "Impact non calculé" not in out


def test_modele_gratuit_au_canonical_exact_recoit_un_proxy(base):
    """Spec (Résolution) : un modèle gratuit dont le canonical_id pointe le vrai modèle reçoit un profil proxy."""
    m = modele_de("opencode", "deepseek-v4.1-flash-free")
    base.session("s1aaaaaa-1111", agg=(1000, 300, 0, 0, 0))
    base.msg("s1aaaaaa-1111", "assistant", data(1000, 300, 0, 0, 0, 0.0, model=m))
    gratuit = {"id": "deepseek-v4.1-flash-free", "cost": {"text": {"input": {"price": 0}, "output": {"price": 0}}},
               "canonical_id": "deepseek/deepseek-v4.1-flash-1017", "family": "deepseek"}
    avec_catalogue(base, {**CATALOGUE, "opencode": {"id": "opencode", "models": {"deepseek-v4.1-flash-free": gratuit}}})
    bloc = blocs_de(base.fini())["opencode/deepseek-v4.1-flash-free"]
    assert bloc["gratuit"] is True and bloc["impact"] is not None
    assert bloc["qualite"] == "proxy" and bloc["statut"]["impact"] == "proxy"
    assert bloc["impact_cle"] == "deepseek-v4-1-flash-1017"  # paramètres du vrai modèle, marqués proxy
    assert "modele gratuit" in bloc["statut"]["raisons"][-1]
    assert mo.couverture([bloc])["profil"]["modeles"] == 0 and mo.couverture([bloc])["proxy"]["modeles"] == 1


def test_parametres_exacts_sans_ttft_exact_gardent_leurs_parametres():
    """mistral-small-4 : 119 Md / 6,5 Md actifs dans tarifs.json, sans TTFT propre. Ses paramètres sont gardés (pas
    ceux de la famille mistral, 1 050 Md / 52 Md actifs) ; seul le TTFT vient de la famille, d'où ``proxy``."""
    assert "mistral-small-4" not in mc.TTFT and mc.PARAMETRES["mistral-small-4"] == (119, 119, 6.5, 6.5)
    for famille in ("mistral-small", None):  # famille du catalogue, à défaut celle de la clé trouvée
        p = mo.resoudre_profil("mistral", "mistral-small-4", "mistral/mistral-small-4", famille)
        assert (p["qualite"], p["cle"], p["params"], p["ttft"]) == ("proxy", "mistral-small-4", (119, 119, 6.5, 6.5), 1.11)
        assert "TTFT de la famille mistral" in mo._raison_impact(p)
    # Un profil complet passe toujours avant : alias vers une clé complète l'emporte sur des paramètres seuls.
    table = {"alias": {"mistral-small-4": "mistral-large-4"}, "local": {}}
    assert mo.resoudre_profil("mistral", "mistral-small-4", None, None, table)["qualite"] == "profil"
    # Famille du catalogue inconnue de tarifs.json : TTFT de la famille de la clé trouvée (mistral).
    assert mo.resoudre_profil("x", "mistral-small-4", None, "gpt")["cle"] == "mistral-small-4"  # famille de la clé : mistral


@pytest.mark.parametrize("provider", ["opencode", "openrouter", "deepseek"])
def test_pue_de_l_hebergeur_reel_pas_celui_de_mistral(base, provider):
    """Revue 4a passe 2 : master rattache DeepSeek et GLM au PUE de Mistral (Vibe les sert chez Mistral). Via OpenCode,
    l'hébergeur est le provider : PUE/WUE de Mistral seulement pour le provider ``mistral``, défaut sinon."""
    assert mc.FOURNISSEURS["mistral"] == ((1.16, 1.16), (0.09, 0.09)) and mc.PUE == (1.09, 1.14)
    profil = mo.resoudre_profil(provider, "deepseek-v4.1-flash", "deepseek/deepseek-v4.1-flash-1017")
    ligne = [{"entree": 5000, "ecrit_5m": 0, "ecrit_1h": 0, "lu": 20000, "sortie": 800, "appels": 2}]
    ailleurs = mo.calculer_impact(ligne, profil, "USA", "impactia", provider)
    chez_mistral = mo.calculer_impact(ligne, profil, "USA", "impactia", "mistral")
    assert chez_mistral["energie_wh"][0] / ailleurs["energie_wh"][0] == pytest.approx(1.16 / 1.09, rel=1e-12)
    assert chez_mistral["energie_wh"][1] / ailleurs["energie_wh"][1] == pytest.approx(1.16 / 1.14, rel=1e-12)
    assert mo.infra_impact(provider, "zai-glm-5-3") == "" and mo.infra_impact(provider, "mistral-large-4") == ""
    # Modèles propriétaires : l'hébergeur est celui du nom, quel que soit le provider (OpenRouter route vers lui).
    assert mo.infra_impact(provider, "gemini-4-neon") == "google" and mo.infra_impact(provider, "claude-opus-5-5") == "anthropic"
    assert mo.infra_impact("google-vertex", "x") == "google" and mo.infra_impact(None, "deepseek-v4-1-flash-1017") == ""


def test_fusion_bilan_mixte_et_opencode_seul_normalise_sans_toucher_aux_blocs_opencode(base, tmp_path):
    """Revue 4a passe 2 : ``normaliser_inconnus`` (master) passe avant ``--fusionner``. Les blocs OpenCode (convention
    Codex : ``cout: null``, ``statut``, ``qualite``) n'ont ni ``prix_connu`` ni ``impact_connu`` : il les laisse
    intacts ; un bloc Claude Code d'un ancien bilan à zéros (``prix_connu: false``) passe, lui, à ``null``."""
    from argparse import Namespace
    gratuit = {"id": "deepseek-v4.1-flash-free", "cost": {"text": {"input": {"price": 0}, "output": {"price": 0}}},
               "canonical_id": "deepseek/deepseek-v4.1-flash-1017", "family": "deepseek"}
    base.session("s1aaaaaa-1111", agg=(2000, 400, 0, 0, 0))
    base.msg("s1aaaaaa-1111", "assistant", data(1000, 300, 0, 0, 0, 0.0, model=modele_de("opencode", "deepseek-v4.1-flash-free")))
    base.msg("s1aaaaaa-1111", "assistant", data(1000, 100, 0, 0, 0, None, model=modele_de("openrouter", "acme/absent")),
             cree=1_760_000_003_000)
    avec_catalogue(base, {**CATALOGUE, "opencode": {"id": "opencode", "models": {"deepseek-v4.1-flash-free": gratuit}}})
    chemin = base.fini()
    (tmp_path / "pc1").mkdir()
    (tmp_path / "pc2").mkdir()
    a = options(tmp_path / "pc1", racine=claude(tmp_path / "pc1"), opencode=chemin, machine="pc1")
    b = options(tmp_path / "pc2", opencode=chemin, machine="pc2")
    assert bt.commande_collecte(a) == 0 and bt.commande_collecte(b) == 0
    fichier_b = b.out / f"{MOIS}-pc2.json"
    bilan_b = json.loads(fichier_b.read_text(encoding="utf-8"))
    ancien = {"modele": "claude-inconnu-9", "appels": 1, "entree": 10, "ecrit_5m": 0, "ecrit_1h": 0, "lu": 0, "sortie_declaree": 5,
              "sortie": 5, "cout": {"entree": 0.0, "ecriture": 0.0, "lecture": 0.0, "sortie": 0.0}, "cout_sans_cache": 0.0,
              "impact": {g: [0.0, 0.0] for g in mc.GRANDEURS}, "prix_connu": False, "impact_connu": False}
    bilan_b["modeles"].append(ancien)
    bilan_b.pop("sessions", None)  # ce bilan devient un « ancien » bilan, sans clé sessions
    fichier_b.write_text(json.dumps(bilan_b), encoding="utf-8")
    un = {m["modele"]: m for m in lire(a)["modeles"] if m.get("source") == "opencode"}
    out = tmp_path / "fusion"
    assert bt.commande_fusion(Namespace(fusionner=[str(a.out / f"{MOIS}-pc1.json"), str(fichier_b)], out=out)) == 0
    fusion = json.loads((out / f"{MOIS}-consolide.json").read_text(encoding="utf-8"))
    assert fusion["sources"] == ["claude-code", "opencode"]
    blocs = {m["modele"]: m for m in fusion["modeles"]}
    libre, inconnu = blocs["opencode/deepseek-v4.1-flash-free"], blocs["openrouter/acme/absent"]
    assert libre["qualite"] == "proxy" and libre["statut"] == un["opencode/deepseek-v4.1-flash-free"]["statut"]
    assert libre["cout"] == {p: 0.0 for p in mcx.POSTES} and libre["appels"] == 2
    assert libre["impact"]["energie_wh"] == [2 * v for v in un["opencode/deepseek-v4.1-flash-free"]["impact"]["energie_wh"]]
    assert inconnu["cout"] is None and inconnu["impact"] is None and inconnu["qualite"] == "non_estime" and inconnu["appels"] == 2
    assert blocs["claude-inconnu-9"]["cout"] is None and blocs["claude-inconnu-9"]["impact"] is None
    assert blocs["claude-opus-5-5"]["cout"] is not None and blocs["claude-opus-5-5"]["impact"] is not None
    assert sorted(fusion["modeles_sans_cout"]) == ["claude-inconnu-9", "openrouter/acme/absent"]
    assert fusion["couverture"]["impact_proxy"]["modeles"] == ["opencode/deepseek-v4.1-flash-free"]


def _lignes_locales(base, temps):
    """Un seul message assistant Ollama (entrée 1000, écriture 100, lecture 5000, sortie 300 + 100) au ``time`` donné."""
    m = modele_de("ollama", "qwen3.6:35b-a3b")
    base.session("s1aaaaaa-1111", agg=(1000, 300, 100, 5000, 100))
    base.msg("s1aaaaaa-1111", "assistant", data(1000, 300, 100, 5000, 100, 0.0, model=m, time=temps))
    avec_catalogue(base, CATALOGUE)
    chemin = base.fini()
    sessions, _ = mo.lire_sessions(chemin)
    lignes = [a for s in sessions for a in mo.appels(s)]
    mo.chiffrer(lignes, chemin)
    return lignes


T = 1_760_000_000_000


@pytest.mark.parametrize(("temps", "mesuree"), [
    ({"created": T, "completed": T + 12_000}, True),  # 12 s mesurées
    ({"created": T, "completed": T}, False),  # durée nulle : estimée
    ({"created": T, "completed": T + 1_800_001}, False),  # au-delà du plafond de 1800 s : estimée
    ({"created": T}, False),  # completed absent (appel interrompu) : estimée
    ({"created": T, "completed": T - 1000}, False),  # négative : estimée
])
def test_duree_mesuree_sinon_debits_par_defaut(base, temps, mesuree):
    """Revue 4b passe 1 : la durée de la formule est celle de l'appel quand elle est valide, sinon l'estimation."""
    bloc = mo.par_modele(_lignes_locales(base, temps))[0]
    # Estimation à la main : 400 / 30 + 1100 / 400 = 16,083 333 s (bas) ; + 5000 / 400 = 28,583 333 s (haut).
    attendu = [12.0, 12.0] if mesuree else [400 / 30 + 1100 / 400, 400 / 30 + 6100 / 400]
    assert bloc["impact"]["energie_wh"] == pytest.approx([d * 200 / 3600 for d in attendu], rel=1e-12)
    assert bloc["appels_duree_mesuree"] == (1 if mesuree else 0)
    assert (f"impact local : duree mesuree pour {1 if mesuree else 0} appel(s) sur 1"
            + ("" if mesuree else ", le reste estime par les debits par defaut")) in bloc["statut"]["raisons"]
    # Le tag ne sert qu'à l'affichage : 35 Md au total, 3 Md actifs.
    assert bloc["parametres_tag"] == {"total_md": 35.0, "actifs_md": 3.0}
    assert "parametres d'apres le tag : 35 Md au total, 3 Md actifs (affichage seulement)" in bloc["statut"]["raisons"]


@pytest.mark.parametrize(("modele", "attendu"), [
    ("qwen3.6:35b-a3b", {"total_md": 35.0, "actifs_md": 3.0}),
    ("qwen3.5:4b", {"total_md": 4.0, "actifs_md": None}),
    ("deepseek-r1:1.5b", {"total_md": 1.5, "actifs_md": None}),
    ("llama3.1:8b-instruct-q4_K_M", {"total_md": 8.0, "actifs_md": None}),
    ("qwen3:30b-a3b-q4_K_M", {"total_md": 30.0, "actifs_md": 3.0}),
    ("gemma3:latest", None), ("mixtral:8x7b", None), ("gemma3n:e4b", None), ("qwen3", None), ("x:3b-a5b", None), (None, None),
    ("x:99999999999999999999b", None), ("x:100000b", {"total_md": 100_000.0, "actifs_md": None}), ("x:", None), ("", None),
])
def test_parametres_du_tag(modele, attendu):
    assert mo.parametres_tag(modele) == attendu


def _deux_bilans_locaux(base, tmp_path, mix_a, mix_b):
    base.session("s1aaaaaa-1111", agg=(1000, 300, 100, 5000, 100))
    base.msg("s1aaaaaa-1111", "assistant", data(1000, 300, 100, 5000, 100, 0.0, model=modele_de("ollama", "qwen3:4b")))
    avec_catalogue(base, CATALOGUE)
    chemin = base.fini()
    a = options(tmp_path, opencode=chemin, machine="pc1", mix_local=mix_a)
    b = options(tmp_path, opencode=chemin, machine="pc2", mix_local=mix_b)
    assert bt.commande_collecte(a) == 0 and bt.commande_collecte(b) == 0
    from argparse import Namespace
    return a, Namespace(fusionner=[str(a.out / f"{MOIS}-pc1.json"), str(b.out / f"{MOIS}-pc2.json")], out=tmp_path / "fusion")


def test_fusion_refuse_des_mix_locaux_differents(base, tmp_path):
    """Revue 4b passe 1 : FRA et USA ne se somment pas sous le libellé « mix FRA » du premier bilan."""
    a, fusion = _deux_bilans_locaux(base, tmp_path, "FRA", "USA")
    assert lire(a)["mix_local"] == "FRA"
    with pytest.raises(SystemExit, match="Hypothèses locales OpenCode différentes"):
        bt.commande_fusion(fusion)
    assert not (tmp_path / "fusion").exists()


def test_fusion_meme_mix_local_somme_et_garde_le_mix(base, tmp_path):
    _, fusion = _deux_bilans_locaux(base, tmp_path, "USA", "USA")
    assert bt.commande_fusion(fusion) == 0
    consolide = json.loads((tmp_path / "fusion" / f"{MOIS}-consolide.json").read_text(encoding="utf-8"))
    bloc = next(m for m in consolide["modeles"] if m.get("source") == "opencode")
    assert consolide["mix_local"] == "USA" and bloc["hypotheses"]["mix_local"] == "USA" and bloc["qualite"] == "local"
    assert bloc["appels_duree_mesuree"] == 2  # un appel mesuré (2,5 s) par machine
    assert bloc["impact"]["energie_wh"] == pytest.approx([2 * 2.5 * 200 / 3600] * 2, rel=1e-12)


@pytest.mark.skipif(shutil.which("node") is None, reason="node absent")
@pytest.mark.parametrize("langue", ["fr", "en", "de"])
def test_page_phrases_story_5_aucun_modele_estime_et_debits_de_repli(tmp_path, langue):
    """Story 5, page exécutée sous Node : sans modèle estimé, « aucun modèle estimé » et plus de « (0 ... 0) ; 0 % » ;
    avec un modèle local, les compteurs et les débits « de repli » ; en fr, en et de."""
    textes = {"fr": ("aucun modèle estimé", "0 profil(s) exact(s), 0 proxy de famille, 1 local",
                     "débits de repli, utilisés seulement quand la durée de l'appel n'est pas mesurée"),
              "en": ("no model estimated", None, "fallback rates, used only when the call duration is not measured"),
              "de": ("kein Modell geschätzt", None, "Ersatzraten, nur verwendet, wenn die Aufrufdauer nicht gemessen wurde")}
    vide, compteurs, repli = textes[langue]
    rendus = {}
    for cas, (ident, provider) in {"local": ("qwen3:4b", "ollama"), "aucun": ("acme/acme-opus-7", "openrouter")}.items():
        (tmp_path / cas).mkdir()
        chemin = Base(tmp_path / cas / "opencode.db")
        opts = options(tmp_path / cas, opencode=une_session(chemin, ident, provider=provider))
        assert bt.commande_collecte(opts) == 0
        bilan = json.loads((opts.out / f"{MOIS}-pc.json").read_text(encoding="utf-8"))
        rendus[cas] = html.unescape(lancer_page(tmp_path / cas, bilan, langue)["p-opencode"])
    assert vide in rendus["aucun"] and "(0 " not in rendus["aucun"] and "0 %" not in rendus["aucun"]
    assert repli not in rendus["aucun"]  # pas d'hypothèses locales sans modèle local
    assert vide not in rendus["local"] and repli in rendus["local"]
    if compteurs:
        assert compteurs in rendus["local"]
