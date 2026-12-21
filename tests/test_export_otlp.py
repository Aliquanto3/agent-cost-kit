"""Story 3.7 (0.39.0) : export OTLP des mesures (`scripts/export_otlp.py`).

Aucun test ne sort du poste : les collecteurs sont des serveurs HTTP sur 127.0.0.1, dans un fil, port libre.
"""

from __future__ import annotations

import csv
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import export_otlp as eo
import mesurer_couts as mc

SEL = b"\x01" * 32
JOUR_NS = "1797724800000000000"  # 2026-12-20T00:00:00Z
VARIABLES = (
    "AGENT_COST_KIT_OTLP_ENDPOINT", "AGENT_COST_KIT_OTLP_HEADERS", "OTEL_EXPORTER_OTLP_ENDPOINT",
    "HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy", "NO_PROXY", "no_proxy",
)


@pytest.fixture(autouse=True)
def environnement(tmp_path, monkeypatch):
    accueil = tmp_path / "accueil"
    accueil.mkdir()
    monkeypatch.setenv("USERPROFILE", str(accueil))
    monkeypatch.setenv("HOME", str(accueil))
    for var in VARIABLES:
        monkeypatch.delenv(var, raising=False)
    return accueil


def poser_sel(accueil: Path, sel: bytes = SEL) -> Path:
    chemin = accueil / ".claude" / "cost-kit" / "sel-otlp"
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_bytes(sel)
    return chemin


def ligne(**valeurs) -> dict:
    base = {c: "" for c in mc.ENTETES_AGENTS}
    base.update({"session": "s0000001", "agent": "a0000001", "parent": "", "profondeur": "1", "type": "dev-story",
                 "description": "Story client ACME secrète", "jour": "2026-12-20", "modele": "sonnet",
                 "ecrit_5m": "1000", "ecrit_1h": "2000", "lu": "30000", "sortie_estimee": "400",
                 "cout_usd": "0.1234", "expirations": "2"})
    base.update(valeurs)
    return base


def mesures(tmp_path: Path, lignes: list[dict], branches: list[tuple[str, str, str]] | None = None,
            entetes: list[str] | None = None) -> Path:
    dossier = tmp_path / "projet-secret" / "mesures"
    dossier.mkdir(parents=True)
    with (dossier / "agents.csv").open("w", encoding="utf-8", newline="") as f:
        ecrivain = csv.DictWriter(f, fieldnames=entetes or mc.ENTETES_AGENTS, extrasaction="ignore")
        ecrivain.writeheader()
        ecrivain.writerows(lignes)
    if branches is not None:
        with (dossier / "branches.csv").open("w", encoding="utf-8", newline="") as f:
            ecrivain = csv.writer(f)
            ecrivain.writerow(mc.ENTETES_BRANCHES)
            ecrivain.writerows(branches)
    return dossier


def deux_lignes(tmp_path):
    return mesures(tmp_path, [
        ligne(),
        ligne(session="s0000001", agent="a0000002", parent="a0000001", type="agent-cost-kit:reviewer",
              modele="opus", ecrit_5m="10", ecrit_1h="0", lu="500", sortie_estimee="70", cout_usd="1.5",
              expirations="0"),
    ], branches=[("s0000001", "a0000001", "feat/client-acme"), ("s0000001", "a0000002", "")])


def apercu(tmp_path, dossier, *options) -> dict:
    sortie = tmp_path / "apercu.json"
    assert eo.main([str(dossier), "--apercu", str(sortie), *options]) == 0
    return json.loads(sortie.read_text(encoding="utf-8"))


def metriques(donnees: dict) -> dict:
    (rm,) = donnees["resourceMetrics"]
    (sm,) = rm["scopeMetrics"]
    return {m["name"]: m for m in sm["metrics"]}


def attrs(point: dict) -> dict:
    return {a["key"]: a["value"]["stringValue"] for a in point["attributes"]}


def sans_horodatage(corps: dict) -> list:
    """Points de toutes les métriques, sans `timeUnixNano` (instant de l'export)."""
    resultat = []
    for nom, m in sorted(metriques(corps).items()):
        donnees = m.get("gauge") or m["sum"]
        for p in donnees["dataPoints"]:
            resultat.append((nom, {k: v for k, v in p.items() if k != "timeUnixNano"}))
    return resultat


# --- Collecteur de test ------------------------------------------------------------------------------


class Collecteur:
    def __init__(self, reponses=None):
        self.requetes: list[dict] = []
        self.reponses = list(reponses or [])  # (statut, en-têtes, corps) ; vide : 200
        collecteur = self

        class Gestionnaire(BaseHTTPRequestHandler):
            def do_POST(self):
                corps = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                collecteur.requetes.append({"chemin": self.path, "entetes": dict(self.headers), "corps": corps})
                statut, entetes, reponse = collecteur.reponses.pop(0) if collecteur.reponses else (200, {}, b"{}")
                self.send_response(statut)
                for cle, valeur in entetes.items():
                    self.send_header(cle, valeur)
                self.send_header("Content-Length", str(len(reponse)))
                self.end_headers()
                self.wfile.write(reponse)

            do_GET = do_POST

            def log_message(self, *args):
                pass

        self.serveur = ThreadingHTTPServer(("127.0.0.1", 0), Gestionnaire)
        self.port = self.serveur.server_address[1]
        self.fil = threading.Thread(target=self.serveur.serve_forever, daemon=True)
        self.fil.start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def fermer(self):
        self.serveur.shutdown()
        self.serveur.server_close()


@pytest.fixture
def collecteurs():
    ouverts: list[Collecteur] = []

    def nouveau(reponses=None) -> Collecteur:
        c = Collecteur(reponses)
        ouverts.append(c)
        return c

    yield nouveau
    for c in ouverts:
        c.fermer()


# --- Aperçu et structure -----------------------------------------------------------------------------


def test_apercu_structure_ecrite_en_dur(tmp_path, environnement, capsys):
    poser_sel(environnement)
    donnees = apercu(tmp_path, deux_lignes(tmp_path))
    (rm,) = donnees["resourceMetrics"]
    assert rm["resource"]["attributes"] == [
        {"key": "service.name", "value": {"stringValue": "agent-cost-kit"}},
        {"key": "service.version", "value": {"stringValue": json.loads(
            (eo.RACINE / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]}},
    ]
    m = metriques(donnees)
    assert list(m) == ["agent_cost_kit.agent.cost", "agent_cost_kit.token.usage",
                       "agent_cost_kit.agent.cache_expirations"]
    cout = m["agent_cost_kit.agent.cost"]
    assert cout["unit"] == "USD"
    assert [p["asDouble"] for p in cout["gauge"]["dataPoints"]] == [0.1234, 1.5]
    tokens = m["agent_cost_kit.token.usage"]
    assert tokens["unit"] == "{token}"
    assert tokens["sum"]["aggregationTemporality"] == 2 and tokens["sum"]["isMonotonic"] is True
    pts = tokens["sum"]["dataPoints"]
    assert len(pts) == 8
    assert [(attrs(p)["agent_cost_kit.token.type"], p["asInt"]) for p in pts] == [
        ("cache_write_5m", "1000"), ("cache_write_1h", "2000"), ("cache_read", "30000"), ("output", "400"),
        ("cache_write_5m", "10"), ("cache_write_1h", "0"), ("cache_read", "500"), ("output", "70"),
    ]
    assert all(p["startTimeUnixNano"] == JOUR_NS for p in pts)
    assert all(isinstance(p["timeUnixNano"], str) and int(p["timeUnixNano"]) > int(JOUR_NS) for p in pts)
    exp = m["agent_cost_kit.agent.cache_expirations"]["gauge"]["dataPoints"]
    assert [p["asInt"] for p in exp] == ["2", "0"]
    premier = attrs(cout["gauge"]["dataPoints"][0])
    assert premier == {
        "agent_cost_kit.session": "ab7b2c108a8e", "agent_cost_kit.agent": premier["agent_cost_kit.agent"],
        "agent_cost_kit.parent": "", "agent_cost_kit.agent_type": "dev-story", "agent_cost_kit.day": "2026-12-20",
        "agent_cost_kit.branch": "1300a55119c3", "agent_cost_kit.project": "37cba5a88573",
        "gen_ai.request.model": "sonnet",
    }
    second = attrs(cout["gauge"]["dataPoints"][1])
    assert second["agent_cost_kit.agent_type"] == "agent-cost-kit:reviewer"
    assert second["agent_cost_kit.branch"] == "" and second["gen_ai.request.model"] == "opus"
    brut = (tmp_path / "apercu.json").read_text(encoding="utf-8")
    for interdit in ("description", "ACME", "secrète", "projet-secret", "feat/client-acme", "s0000001",
                     "a0000001", str(tmp_path), "\\\\", "mesures"):
        assert interdit not in brut
    err = capsys.readouterr().err
    assert "12 points, rien envoyé" in err and "sel existant" in err


def test_sans_branches_csv_pas_d_attribut_branche(tmp_path, environnement):
    poser_sel(environnement)
    donnees = apercu(tmp_path, mesures(tmp_path, [ligne()]), "--projet-nom", "autre")
    point = metriques(donnees)["agent_cost_kit.agent.cost"]["gauge"]["dataPoints"][0]
    assert "agent_cost_kit.branch" not in attrs(point)
    assert attrs(point)["agent_cost_kit.project"] != "37cba5a88573"


def test_cout_vide_pas_de_point_de_cout(tmp_path, environnement):
    poser_sel(environnement)
    donnees = apercu(tmp_path, mesures(tmp_path, [ligne(cout_usd=""), ligne(agent="a0000009", cout_usd="0")]))
    m = metriques(donnees)
    assert [p["asDouble"] for p in m["agent_cost_kit.agent.cost"]["gauge"]["dataPoints"]] == [0.0]
    assert len(m["agent_cost_kit.token.usage"]["sum"]["dataPoints"]) == 8


def test_avec_noms_en_clair_sans_sel(tmp_path, environnement, capsys):
    donnees = apercu(tmp_path, deux_lignes(tmp_path), "--avec-noms")
    point = attrs(metriques(donnees)["agent_cost_kit.agent.cost"]["gauge"]["dataPoints"][0])
    assert point["agent_cost_kit.session"] == "s0000001"
    assert point["agent_cost_kit.branch"] == "feat/client-acme"
    assert point["agent_cost_kit.project"] == "projet-secret"
    assert "description" not in (tmp_path / "apercu.json").read_text(encoding="utf-8")
    assert "noms en clair (--avec-noms)" in capsys.readouterr().err
    assert not (environnement / ".claude" / "cost-kit" / "sel-otlp").exists()


# --- Précision 3 : types et modèles non reconnus ---------------------------------------------------


def test_type_et_modele_inconnus_pseudonymises(tmp_path, environnement):
    poser_sel(environnement)
    donnees = apercu(tmp_path, mesures(tmp_path, [
        ligne(type="client-x", modele="alias-inconnu:client-y"),
        ligne(agent="a0000002", type="Explore", modele="opus+sonnet"),
        ligne(agent="a0000003", type="MAIN", modele="gpt-6-luna"),
        ligne(agent="a0000004", type="agent-cost-kit:client-x", modele="claude-opus-5-5"),
    ]))
    pts = [attrs(p) for p in metriques(donnees)["agent_cost_kit.agent.cost"]["gauge"]["dataPoints"]]
    assert [(p["agent_cost_kit.agent_type"], p["gen_ai.request.model"]) for p in pts[:3]] == [
        ("55fd13e92394", "e3fe5eb80ae3"), ("Explore", "opus+sonnet"), ("MAIN", "gpt-6-luna"),
    ]
    assert len(pts[3]["agent_cost_kit.agent_type"]) == 12 and pts[3]["gen_ai.request.model"] == "claude-opus-5-5"
    brut = (tmp_path / "apercu.json").read_text(encoding="utf-8")
    assert "client-x" not in brut and "client-y" not in brut


# --- Précision 4 : sel -------------------------------------------------------------------------------


def test_sel_cree_puis_reutilise(tmp_path, environnement, capsys):
    dossier = deux_lignes(tmp_path)
    premier = apercu(tmp_path, dossier)
    err1 = capsys.readouterr().err
    chemin = environnement / ".claude" / "cost-kit" / "sel-otlp"
    sel = chemin.read_bytes()
    assert len(sel) == 32 and "sel créé" in err1
    second = apercu(tmp_path, dossier)
    err2 = capsys.readouterr().err
    assert "sel existant" in err2
    assert sel.hex() not in err1 + err2
    assert chemin.read_bytes() == sel
    s1 = [attrs(p)["agent_cost_kit.session"] for p in metriques(premier)["agent_cost_kit.agent.cost"]["gauge"]["dataPoints"]]
    s2 = [attrs(p)["agent_cost_kit.session"] for p in metriques(second)["agent_cost_kit.agent.cost"]["gauge"]["dataPoints"]]
    assert s1 == s2 and all(len(s) == 12 and int(s, 16) >= 0 for s in s1)
    assert sel.hex() not in (tmp_path / "apercu.json").read_text(encoding="utf-8")
    if os.name == "posix":
        assert chemin.stat().st_mode & 0o777 == 0o600


def test_autre_sel_autres_valeurs(tmp_path, environnement):
    dossier = deux_lignes(tmp_path)
    poser_sel(environnement, b"\x02" * 32)
    point = attrs(metriques(apercu(tmp_path, dossier))["agent_cost_kit.agent.cost"]["gauge"]["dataPoints"][0])
    assert point["agent_cost_kit.session"] != "ab7b2c108a8e"
    assert len(point["agent_cost_kit.session"]) == 12


def test_sel_invalide_refuse(tmp_path, environnement, monkeypatch, capsys):
    poser_sel(environnement, b"court")
    monkeypatch.setattr(eo.time, "sleep", lambda s: None)
    assert eo.main([str(deux_lignes(tmp_path)), "--apercu", str(tmp_path / "a.json")]) == 2
    assert "32 octets attendus" in capsys.readouterr().err


def test_userprofile_prioritaire_sur_home(tmp_path, monkeypatch):
    profil = tmp_path / "profil"
    monkeypatch.setenv("USERPROFILE", str(profil))
    monkeypatch.setenv("HOME", str(tmp_path / "maison"))
    assert eo.accueil() == profil
    monkeypatch.delenv("USERPROFILE")
    assert eo.accueil() == tmp_path / "maison"


# --- Précision 9 : en-têtes exigés --------------------------------------------------------------------


def test_agents_csv_absent_code_1(tmp_path, capsys):
    vide = tmp_path / "vide"
    vide.mkdir()
    assert eo.main([str(vide), "--apercu", str(tmp_path / "a.json")]) == 1
    assert "pas d'agents.csv" in capsys.readouterr().err


def test_agents_csv_autre_format_code_1(tmp_path, capsys):
    entetes = ["session", "jour", "modele", "appels", "lu", "cout_usd", "type", "agent", "parent", "description"]
    dossier = mesures(tmp_path, [ligne()], entetes=entetes)
    assert eo.main([str(dossier), "--apercu", str(tmp_path / "a.json")]) == 1
    err = capsys.readouterr().err
    assert "colonnes manquantes : profondeur, effort" in err and "ecrit_5m" in err and "sortie_estimee" in err
    assert not (tmp_path / "a.json").exists()


# --- Précision 6 : destination ------------------------------------------------------------------------


@pytest.mark.parametrize("url, motif", [
    ("http://example.com", "HTTPS exigé"),
    ("http://localhost.evil.com", "HTTPS exigé"),
    ("http://127.0.0.1.evil.com:4318", "HTTPS exigé"),
    ("http://localhost@evil.com", "identifiants"),
    ("https://u:p@collecteur.example", "identifiants"),
    ("https://h/v1/metrics?token=x", "paramètres"),
    ("https://h/v1/metrics#x", "paramètres"),
    ("ftp://localhost/v1/metrics", "schéma"),
    ("collecteur.example", "schéma"),
    ("https://h:99999", "URL invalide"),
])
def test_destination_refusee(url, motif):
    with pytest.raises(eo.Refus) as refus:
        eo.verifier_destination(url)
    assert refus.value.code == 2 and motif in str(refus.value)


@pytest.mark.parametrize("url, attendu", [
    ("http://[::1]:4318", "http://[::1]:4318/v1/metrics"),
    ("HTTP://LOCALHOST:4318", "http://localhost:4318/v1/metrics"),
    ("http://127.0.0.1:4318/v1/metrics", "http://127.0.0.1:4318/v1/metrics"),
    ("https://otlp.example/base/", "https://otlp.example/base/v1/metrics"),
])
def test_destination_admise(url, attendu):
    assert eo.verifier_destination(url) == attendu


def test_http_distant_refuse_sans_rien_lire(tmp_path, capsys):
    assert eo.main([str(deux_lignes(tmp_path)), "--endpoint", "http://example.com"]) == 2
    assert "HTTPS exigé" in capsys.readouterr().err


def test_otel_generique_ignore(tmp_path, monkeypatch, collecteurs, capsys):
    c = collecteurs()
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", c.url)
    assert eo.main([str(deux_lignes(tmp_path))]) == 2
    assert "aucune destination" in capsys.readouterr().err
    assert c.requetes == []


# --- Envoi --------------------------------------------------------------------------------------------


def test_envoi_avec_en_tetes(tmp_path, environnement, monkeypatch, collecteurs, capsys):
    poser_sel(environnement)
    c = collecteurs()
    monkeypatch.setenv("AGENT_COST_KIT_OTLP_HEADERS", "Authorization=Basic eHk6eg==, X-Autre = a%2Cb%3Dc")
    assert eo.main([str(deux_lignes(tmp_path)), "--endpoint", c.url]) == 0
    (requete,) = c.requetes
    assert requete["chemin"] == "/v1/metrics"
    assert requete["entetes"]["Authorization"] == "Basic eHk6eg=="
    assert requete["entetes"]["X-Autre"] == "a,b=c"
    assert requete["entetes"]["Content-Type"] == "application/json"
    corps = json.loads(requete["corps"])
    assert len(metriques(corps)["agent_cost_kit.token.usage"]["sum"]["dataPoints"]) == 8
    err = capsys.readouterr().err
    assert f"Destination : http://127.0.0.1:{c.port}" in err
    assert "eHk6eg" not in err and "a,b=c" not in err


def test_en_tetes_mal_formes_code_2(tmp_path, monkeypatch, collecteurs, capsys):
    c = collecteurs()
    monkeypatch.setenv("AGENT_COST_KIT_OTLP_HEADERS", "Authorization=x,secret-sans-egal")
    assert eo.main([str(deux_lignes(tmp_path)), "--endpoint", c.url]) == 2
    err = capsys.readouterr().err
    assert "paire n° 2 mal formée" in err and "secret-sans-egal" not in err
    assert c.requetes == []


def test_rejeu_memes_points_meme_somme(tmp_path, environnement, collecteurs):
    poser_sel(environnement)
    c = collecteurs()
    dossier = deux_lignes(tmp_path)
    assert eo.main([str(dossier), "--endpoint", c.url]) == 0
    assert eo.main([str(dossier), "--endpoint", c.url]) == 0
    premier, second = (json.loads(r["corps"]) for r in c.requetes)
    assert sans_horodatage(premier) == sans_horodatage(second)

    def somme(corps):
        return sum(int(p["asInt"]) for p in metriques(corps)["agent_cost_kit.token.usage"]["sum"]["dataPoints"])

    assert somme(premier) == somme(second) == 33980


def test_erreur_500_sans_secret(tmp_path, environnement, monkeypatch, collecteurs, capsys):
    poser_sel(environnement)
    c = collecteurs([(500, {"X-Fuite": "entete-reponse-secret"}, b"corps-reponse-secret")])
    monkeypatch.setenv("AGENT_COST_KIT_OTLP_HEADERS", "Authorization=Bearer%20jeton-tres-secret")
    assert eo.main([str(deux_lignes(tmp_path)), "--endpoint", c.url + "/v1/metrics"]) == 3
    err = capsys.readouterr().err
    assert f"statut 500 de http://127.0.0.1:{c.port}" in err
    for interdit in ("jeton-tres-secret", "entete-reponse-secret", "corps-reponse-secret", "v1/metrics"):
        assert interdit not in err


def test_redirection_non_suivie(tmp_path, environnement, monkeypatch, collecteurs, capsys):
    poser_sel(environnement)
    autre = collecteurs()
    c = collecteurs([(302, {"Location": autre.url + "/v1/metrics?vol=1"}, b"")])
    monkeypatch.setenv("AGENT_COST_KIT_OTLP_HEADERS", "Authorization=Bearer secret")
    assert eo.main([str(deux_lignes(tmp_path)), "--endpoint", c.url]) == 3
    err = capsys.readouterr().err
    assert "redirection refusée : statut 302" in err
    assert str(autre.port) not in err and "vol=1" not in err
    assert len(c.requetes) == 1 and autre.requetes == []


@pytest.mark.parametrize("code", [301, 307, 308])
def test_redirections_toutes_refusees(tmp_path, environnement, collecteurs, code):
    poser_sel(environnement)
    autre = collecteurs()
    c = collecteurs([(code, {"Location": autre.url + "/v1/metrics"}, b"")])
    assert eo.main([str(deux_lignes(tmp_path)), "--endpoint", c.url]) == 3
    assert autre.requetes == []


def test_aucun_proxy_implicite(tmp_path, environnement, monkeypatch, collecteurs):
    poser_sel(environnement)
    proxy = collecteurs()
    c = collecteurs()
    for var in ("HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.setenv(var, proxy.url)
    assert eo.main([str(deux_lignes(tmp_path)), "--endpoint", c.url]) == 0
    assert len(c.requetes) == 1 and proxy.requetes == []


def test_lots_de_1000_et_echec_partiel(tmp_path, environnement, collecteurs, capsys):
    poser_sel(environnement)
    lignes = [ligne(agent=f"a{i:07d}") for i in range(200)]  # 6 points par ligne : 1 200 points
    dossier = mesures(tmp_path, lignes)
    ok = collecteurs()
    assert eo.main([str(dossier), "--endpoint", ok.url]) == 0
    tailles = [len(sans_horodatage(json.loads(r["corps"]))) for r in ok.requetes]
    assert tailles == [1000, 200]
    capsys.readouterr()
    partiel = collecteurs([(200, {}, b"{}"), (503, {}, b"")])
    assert eo.main([str(dossier), "--endpoint", partiel.url]) == 3
    err = capsys.readouterr().err
    assert "statut 503" in err and "1 lot(s) sur 2 déjà envoyé(s)" in err and "sans danger" in err


def test_connexion_impossible_code_3(tmp_path, environnement, collecteurs, capsys):
    poser_sel(environnement)
    c = collecteurs()
    port = c.port
    c.fermer()
    assert eo.main([str(deux_lignes(tmp_path)), "--endpoint", f"http://127.0.0.1:{port}"]) == 3
    assert f"échec de connexion à http://127.0.0.1:{port}" in capsys.readouterr().err


# --- Revue 3.7, passe 1 : erreurs attendues sans trace ni secret ------------------------------------


@pytest.mark.parametrize("brut, motif", [
    ("Authorization=Bearer%20jeton-tres-secret%0D%0AX-Injecte: 1", "valeur de la paire n° 1 refusée"),
    ("Authorization=Bearer jeton-tres-secret€", "valeur de la paire n° 1 refusée"),
    ("X-Ok=1,Mauvais%20Nom=jeton-tres-secret", "nom d'en-tête invalide (paire n° 2)"),
])
def test_en_tetes_invalides_code_2_sans_echo(tmp_path, monkeypatch, collecteurs, capsys, brut, motif):
    c = collecteurs()
    monkeypatch.setenv("AGENT_COST_KIT_OTLP_HEADERS", brut)
    assert eo.main([str(deux_lignes(tmp_path)), "--endpoint", c.url]) == 2
    err = capsys.readouterr().err
    assert motif in err and "jeton-tres-secret" not in err and "Traceback" not in err
    assert c.requetes == []


def test_ligne_de_statut_invalide_code_3(tmp_path, environnement, capsys):
    import socketserver

    class Casse(socketserver.BaseRequestHandler):
        def handle(self):
            self.request.recv(65536)
            self.request.sendall(b"PAS-HTTP n'importe quoi\r\n\r\n")

    serveur = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Casse)
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    try:
        poser_sel(environnement)
        port = serveur.server_address[1]
        assert eo.main([str(deux_lignes(tmp_path)), "--endpoint", f"http://127.0.0.1:{port}"]) == 3
        assert f"échec de connexion à http://127.0.0.1:{port} (BadStatusLine)" in capsys.readouterr().err
    finally:
        serveur.shutdown()
        serveur.server_close()


def test_valeurs_aberrantes_ecartees(tmp_path, environnement):
    poser_sel(environnement)
    dossier = mesures(tmp_path, [
        ligne(cout_usd="nan", ecrit_5m="1e30", ecrit_1h="-5", lu="inf", sortie_estimee="9223372036854775807",
              expirations="nan", jour="Story client ACME"),
        ligne(agent="a0000002", cout_usd="inf"),
    ])
    with (dossier / "agents.csv").open("a", encoding="utf-8", newline="") as f:
        f.write("s0000003,a0000003\n")  # ligne courte : colonnes absentes tenues pour vides
    sortie = tmp_path / "apercu.json"
    assert eo.main([str(dossier), "--apercu", str(sortie)]) == 0
    brut = sortie.read_text(encoding="utf-8")
    assert "NaN" not in brut and "Infinity" not in brut and "ACME" not in brut
    m = metriques(json.loads(brut))
    assert "agent_cost_kit.agent.cost" not in m
    # 1re ligne : jour libre, donc pas de début de jour, donc aucun point de tokens ; 2e ligne : 4 points.
    pts = m["agent_cost_kit.token.usage"]["sum"]["dataPoints"]
    assert [p["asInt"] for p in pts] == ["1000", "2000", "30000", "400"]
    exp = m["agent_cost_kit.agent.cache_expirations"]["gauge"]["dataPoints"]
    assert [(attrs(p)["agent_cost_kit.day"], p["asInt"]) for p in exp] == [("2026-12-20", "2")]


def test_succes_partiel_signale(tmp_path, environnement, collecteurs, capsys):
    poser_sel(environnement)
    c = collecteurs([(200, {"Content-Type": "application/json"},
                      b'{"partialSuccess":{"rejectedDataPoints":"3","errorMessage":"corps-reponse-secret"}}')])
    assert eo.main([str(deux_lignes(tmp_path)), "--endpoint", c.url]) == 0
    err = capsys.readouterr().err
    assert "rejeté 3 point(s) sur 12" in err and "corps-reponse-secret" not in err


def test_mesures_et_apercu_illisibles_sans_chemin(tmp_path, environnement, capsys):
    poser_sel(environnement)
    dossier = deux_lignes(tmp_path)
    assert eo.main([str(dossier), "--apercu", str(tmp_path / "absent" / "a.json")]) == 2
    err = capsys.readouterr().err
    assert "aperçu impossible à écrire" in err and str(tmp_path) not in err and "Traceback" not in err
    (dossier / "agents.csv").write_bytes(b"\xff\xfe\x00illisible")
    assert eo.main([str(dossier), "--apercu", str(tmp_path / "a.json")]) == 1
    err = capsys.readouterr().err
    assert "mesures illisibles (UnicodeDecodeError)" in err and str(tmp_path) not in err
    vide = tmp_path / "vide"
    vide.mkdir()
    assert eo.main([str(vide), "--apercu", str(tmp_path / "a.json")]) == 1
    assert str(tmp_path) not in capsys.readouterr().err


def test_chemin_d_url_non_ascii_refuse():
    for url in ("https://h/a b", "https://h/é"):  # (urlsplit retire déjà tabulations et sauts de ligne)
        with pytest.raises(eo.Refus) as refus:
            eo.verifier_destination(url)
        assert refus.value.code == 2
