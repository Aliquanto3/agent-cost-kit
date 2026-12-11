"""0.28.0 story 4 : hooks post_agent de vibe/ai.mistral.vibe/hooks.toml et résolveur vibe/hooks/controle_rapide.py.

0.28.0 story 6 : hook notification (vibe/hooks/notifier.py) et non-régression de
modeles/run-autonome.md (section « Spécificités Mistral Vibe »).
"""

import importlib.util
import json
import os
import re
import subprocess
import sys
import tomllib
from datetime import datetime
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
# Chargé sous un nom distinct : tests/test_controle_rapide.py importe déjà
# scripts/controle_rapide.py sous le nom `controle_rapide` dans le même processus.
_spec = importlib.util.spec_from_file_location(
    "hooks_controle_rapide", RACINE / "vibe" / "hooks" / "controle_rapide.py"
)
cr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cr)

# Idem pour le hook notification de la story 6.
_spec_n = importlib.util.spec_from_file_location(
    "hooks_notifier", RACINE / "vibe" / "hooks" / "notifier.py"
)
nt = importlib.util.module_from_spec(_spec_n)
_spec_n.loader.exec_module(nt)

HOOKS_TOML = RACINE / "vibe" / "ai.mistral.vibe" / "hooks.toml"
RESOLVEUR = RACINE / "vibe" / "hooks" / "controle_rapide.py"
NOTIFICATEUR = RACINE / "vibe" / "hooks" / "notifier.py"

CHAMPS_REQUIS = {"name", "type", "match", "command", "timeout", "description"}


def _hooks():
    return tomllib.loads(HOOKS_TOML.read_text(encoding="utf-8"))["hooks"]


def _hooks_post_agent():
    return [h for h in _hooks() if h["type"] == "post_agent"]


def _hook_notification():
    return next(h for h in _hooks() if h["type"] == "notification")


def _hook_dev():
    return next(h for h in _hooks_post_agent() if "dev-story" in h["match"])


def _hook_reviewer():
    return next(h for h in _hooks_post_agent() if "reviewer" in h["match"])


def _match(hook, agent):
    motif = hook["match"]
    assert motif.startswith("re:"), motif
    # Sémantique de Vibe 3.2.3 (_hook_matcher.match_predicate) : fullmatch, insensible à la casse.
    return re.fullmatch(motif[len("re:"):], agent, re.IGNORECASE) is not None


def _note(sortie: str) -> str:
    """Contrat de réponse des hooks de Vibe : stdout = un seul objet JSON, note d'interface
    seule (`system_message`), jamais de `decision` (pas de reprise du tour)."""
    assert sortie.count("\n") == 1, sortie
    reponse = json.loads(sortie)
    assert set(reponse) == {"system_message"}, reponse
    return reponse["system_message"]


def test_hooks_structure():
    hooks = _hooks()
    assert len(hooks) == 3
    noms = [h["name"] for h in hooks]
    assert len(set(noms)) == 3  # noms uniques
    for h in hooks:
        assert CHAMPS_REQUIS <= set(h), h
        assert isinstance(h["timeout"], (int, float)) and h["timeout"] > 0
        assert h["description"].strip()
        assert "\n" not in h["description"]  # une ligne
        assert "$PLUGIN_ROOT" in h["command"]
    post = _hooks_post_agent()
    assert len(post) == 2  # les deux hooks post_agent de la story 4, inchangés
    for h in post:
        assert h["timeout"] > cr.DELAI_CONTROLE
        assert "hooks/controle_rapide.py" in h["command"]
    notif = _hook_notification()
    assert notif["timeout"] <= 15  # timeout court : le hook ne doit pas bloquer
    assert "hooks/notifier.py" in notif["command"]


def test_match_attrape_les_agents_de_developpement():
    dev = _hook_dev()
    for agent in ("dev-story", "dev-story-fort", "agent-cost-kit:dev-story", "agent-cost-kit:dev-story-fort"):
        assert _match(dev, agent), agent  # dev-story-fort écrit du code lui aussi : même filet
    reviewer = _hook_reviewer()
    for agent in ("reviewer", "agent-cost-kit:reviewer"):
        assert _match(reviewer, agent), agent


def test_match_n_attrape_ni_second_avis_ni_lookup_ni_main():
    for hook in _hooks():
        for agent in ("second-avis", "lookup", "main", "agent-cost-kit:second-avis", "agent-cost-kit:lookup"):
            assert not _match(hook, agent), (hook["name"], agent)


def test_match_notification_attrape_les_arret_reserves():
    """Story 6 : le hook notification attrape approbation demandée, question posée et
    tour en échec — mais pas le tour terminé sans encombre (déjà couvert par le journal
    du run, pas de bruit)."""
    hook = _hook_notification()
    assert hook["type"] == "notification"
    for notif in ("approval_requested", "question_asked", "turn_failed"):
        assert _match(hook, notif), notif
    assert not _match(hook, "turn_completed")


def test_commande_du_hook_post_agent_cible_le_resolveur_du_plugin():
    for hook in _hooks_post_agent():
        relatif = hook["command"].split("$PLUGIN_ROOT/", 1)[1].strip('"')
        assert (RACINE / "vibe" / relatif) == RESOLVEUR
        assert RESOLVEUR.is_file()


def test_commande_du_hook_notification_cible_le_notificateur_du_plugin():
    hook = _hook_notification()
    relatif = hook["command"].split("$PLUGIN_ROOT/", 1)[1].strip('"')
    assert (RACINE / "vibe" / relatif) == NOTIFICATEUR
    assert NOTIFICATEUR.is_file()


def _faux_controle(dossier: Path) -> Path:
    dossier.mkdir(parents=True)
    controle = dossier / "controle_rapide.py"
    controle.write_text(
        "from pathlib import Path\n"
        "Path('temoin.txt').write_text('controle execute', encoding='utf-8')\n"
        "print('contrôle : ok')\n",
        encoding="utf-8",
    )
    return controle


def _executeur_reel(appels):
    """Exécuteur injecté qui lance vraiment la commande (sous-processus réel, borné)."""

    def executer(commande, cwd, delai):
        appels.append((commande, cwd, delai))
        resultat = subprocess.run(commande, cwd=cwd, capture_output=True, text=True, timeout=delai, check=False)
        return resultat.returncode, (resultat.stdout or "") + (resultat.stderr or "")

    return executer


def test_controle_execute_quand_present(tmp_path, capsys):
    controle = _faux_controle(tmp_path / ".claude" / "cost-kit")
    appels = []
    evenement = json.dumps({"agent_name": "dev-story", "cwd": str(tmp_path)})
    # PATH vide injecté : uv absent, repli sur l'interpréteur courant attendu.
    assert cr.main(evenement, environ={"PATH": ""}, executeur=_executeur_reel(appels)) == 0
    assert (tmp_path / "temoin.txt").read_text(encoding="utf-8") == "controle execute"
    assert _note(capsys.readouterr().out) == "contrôle : ok"  # la sortie du contrôle est renvoyée
    commande, cwd, delai = appels[0]
    assert cwd == str(tmp_path)
    assert delai == cr.DELAI_CONTROLE
    assert commande == [sys.executable, str(controle)]


def test_absence_signalee_avec_renvoi_a_la_skill(tmp_path, capsys):
    appels = []
    evenement = json.dumps({"agent_name": "reviewer", "cwd": str(tmp_path)})
    assert cr.main(evenement, environ={"PATH": ""}, executeur=_executeur_reel(appels)) == 0
    assert appels == []  # rien exécuté
    assert _note(capsys.readouterr().out) == cr.MESSAGE_INSTALL  # une seule ligne, au format de Vibe


def test_controle_en_echec_lisible_dans_la_note(tmp_path, capsys):
    dossier = tmp_path / ".claude" / "cost-kit"
    dossier.mkdir(parents=True)
    (dossier / "controle_rapide.py").write_text("print('ruff : 2 erreurs')\nraise SystemExit(1)\n", encoding="utf-8")
    evenement = json.dumps({"agent_name": "dev-story", "cwd": str(tmp_path)})
    assert cr.main(evenement, environ={"PATH": ""}, executeur=_executeur_reel([])) == 0
    note = _note(capsys.readouterr().out)
    assert note.startswith("agent-cost-kit : contrôle rapide en échec (code 1).")
    assert "ruff : 2 erreurs" in note


def test_sortie_blanche_laisse_stdout_vide(tmp_path, capsys):
    """Contrôle réussi qui n'écrit que des blancs : stdout vide (pas de note vide affichée)."""
    dossier = tmp_path / ".claude" / "cost-kit"
    dossier.mkdir(parents=True)
    (dossier / "controle_rapide.py").write_text("print('   ')\n", encoding="utf-8")
    evenement = json.dumps({"agent_name": "dev-story", "cwd": str(tmp_path)})
    assert cr.main(evenement, environ={"PATH": ""}, executeur=_executeur_reel([])) == 0
    assert capsys.readouterr().out == ""


def test_sortie_longue_coupee_debut_et_fin_gardes():
    """Vibe coupe stdout à 1 Mo : un JSON coupé serait rejeté. La note garde début et fin."""
    texte = "DEBUT " + "x" * 2_000_000 + " FIN"
    reponse = cr.repondre(texte)
    assert len(reponse.encode("utf-8")) < 1_000_000
    note = _note(reponse)
    assert note.startswith("DEBUT ") and note.endswith(" FIN") and "caractères coupés" in note


def test_lecture_seule_ne_declenche_rien(tmp_path, capsys):
    _faux_controle(tmp_path / ".claude" / "cost-kit")  # le contrôle existe, il ne doit pas être lancé
    for agent in ("second-avis", "lookup", "agent-cost-kit:second-avis", "agent-cost-kit:lookup"):
        appels = []
        evenement = json.dumps({"agent_name": agent, "cwd": str(tmp_path)})
        assert cr.main(evenement, environ={"PATH": ""}, executeur=_executeur_reel(appels)) == 0
        assert appels == []
        assert capsys.readouterr().out == ""
        assert not (tmp_path / "temoin.txt").exists()


def test_cwd_absent_ou_json_invalide_sans_exception(capsys):
    for texte in ('{"agent_name": "dev-story"}', "", "pas du json", '["liste"]'):
        assert cr.main(texte, environ={"PATH": ""}) == 0
    sortie = capsys.readouterr().out
    assert sortie.count("cost-kit-install-vibe") == 4  # signalé, jamais d'exception


def test_executable_seul_en_post_agent(tmp_path):
    """Le fichier reste exécutable seul : second-avis en stdin, code 0 et silence."""
    evenement = json.dumps({"agent_name": "second-avis", "cwd": str(tmp_path)})
    resultat = subprocess.run(
        [sys.executable, str(RESOLVEUR)],
        input=evenement,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert resultat.returncode == 0
    assert resultat.stdout == ""


FLECHE = chr(0x2192)  # hors cp1252, comme la console Windows par défaut


def test_sortie_hors_cp1252_renvoyee_sans_traceback_ni_echec(tmp_path):
    """Console cp1252 (Windows) : un caractère hors cp1252 dans la sortie du contrôle est
    renvoyé en UTF-8 — jamais d'UnicodeEncodeError, code de sortie toujours 0."""
    dossier = tmp_path / ".claude" / "cost-kit"
    dossier.mkdir(parents=True)
    (dossier / "controle_rapide.py").write_text(
        "import sys\n"
        "sys.stdout.buffer.write(" + repr(FLECHE + " controle ok\n") + ".encode('utf-8'))\n",
        encoding="utf-8",
    )
    evenement = json.dumps({"agent_name": "dev-story", "cwd": str(tmp_path)})
    env = {**os.environ, "PYTHONIOENCODING": "cp1252"}  # console Windows simulée
    resultat = subprocess.run(
        [sys.executable, str(RESOLVEUR)],
        input=evenement.encode("utf-8"),
        capture_output=True,
        timeout=30,
        check=False,
        env=env,
    )
    assert resultat.returncode == 0
    assert b"Traceback" not in resultat.stderr
    assert _note(resultat.stdout.decode("utf-8")) == FLECHE + " controle ok"


def test_stdin_utf8_cwd_non_ascii(tmp_path):
    """Console cp1252 (Windows) : l'événement arrive en UTF-8 brut ; un cwd non-ASCII doit être
    lu en UTF-8, sinon le contrôle du projet est introuvable alors qu'il existe."""
    projet = tmp_path / ("projet" + FLECHE)
    dossier = projet / ".claude" / "cost-kit"
    dossier.mkdir(parents=True)
    (dossier / "controle_rapide.py").write_text(
        "from pathlib import Path\n"
        "Path('temoin.txt').write_text('ok', encoding='utf-8')\n"
        "print('controle ok')\n",
        encoding="utf-8",
    )
    evenement = json.dumps({"agent_name": "dev-story", "cwd": str(projet)}, ensure_ascii=False)
    env = {**os.environ, "PYTHONIOENCODING": "cp1252"}
    resultat = subprocess.run(
        [sys.executable, str(RESOLVEUR)],
        input=evenement.encode("utf-8"),
        capture_output=True,
        timeout=30,
        check=False,
        env=env,
    )
    assert resultat.returncode == 0
    assert (projet / "temoin.txt").read_text(encoding="utf-8") == "ok"  # le contrôle a tourné
    assert _note(resultat.stdout.decode("utf-8")) == "controle ok"


def test_stdin_corrompu_lu_avec_remplacement_renvoi_sans_traceback_ni_echec():
    """Console cp1252 (Windows) : un événement dont les octets ne sont pas de l'UTF-8 valide est
    lu avec remplacement — jamais d'UnicodeDecodeError, code de sortie toujours 0."""
    evenement = b'{"agent_name": "dev-story", "cwd": "' + b"\xff\xfe" + b'"}'
    env = {**os.environ, "PYTHONIOENCODING": "cp1252"}  # console Windows simulée
    resultat = subprocess.run(
        [sys.executable, str(RESOLVEUR)],
        input=evenement,
        capture_output=True,
        timeout=30,
        check=False,
        env=env,
    )
    assert resultat.returncode == 0
    assert b"Traceback" not in resultat.stderr
    assert _note(resultat.stdout.decode("utf-8")) == cr.MESSAGE_INSTALL  # événement illisible = signaler


# --- Story 6 : hook notification (vibe/hooks/notifier.py) ---


def _evenement(notification_type="approval_requested", **extra):
    donnees = {
        "hook_event_name": "notification",
        "notification_type": notification_type,
        "message": "Approuver cette édition ?",
        "agent_name": "dev-story",
        "cwd": "C:/projet/session",
        "session_id": "abc123",
    }
    donnees.update(extra)
    return json.dumps(donnees, ensure_ascii=False)


def test_notifier_ecrit_exactement_une_ligne_jsonl(tmp_path):
    """Une notification pertinente écrit UNE ligne JSONL valide, champs attendus, dans
    PLUGIN_DATA/notifications.jsonl ; un second événement ajoute une seconde ligne."""
    plugin_data = tmp_path / "plugin-data"
    env = {"PLUGIN_DATA": str(plugin_data)}  # hors Windows : pas de visuel
    assert nt.main(_evenement(), environ=env) == 0
    assert nt.main(_evenement("turn_failed"), environ=env) == 0
    lignes = (plugin_data / "notifications.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lignes) == 2
    ligne = json.loads(lignes[0])
    assert set(ligne) == {"ts", "notification_type", "agent_name", "message", "cwd", "session_id"}
    assert ligne["notification_type"] == "approval_requested"
    assert ligne["agent_name"] == "dev-story"
    assert ligne["message"] == "Approuver cette édition ?"
    assert ligne["cwd"] == "C:/projet/session"
    assert ligne["session_id"] == "abc123"
    assert ligne["ts"].endswith("+00:00")  # UTC ISO 8601
    datetime.fromisoformat(ligne["ts"])  # horodatage parsable
    assert json.loads(lignes[1])["notification_type"] == "turn_failed"


def test_notifier_ignore_les_evenements_non_pertinents(tmp_path):
    """Rien n'est écrit pour un tour terminé sans encombre ni pour un hook_event_name
    inconnu, même avec un notification_type pertinent."""
    env = {"PLUGIN_DATA": str(tmp_path)}
    for texte in (
        _evenement("turn_completed"),
        _evenement("permission_prompt"),
        json.dumps({"hook_event_name": "post_agent", "notification_type": "approval_requested", "message": "x"}),
        json.dumps({"hook_event_name": "inconnu", "notification_type": "question_asked"}),
        json.dumps(["liste"]),
    ):
        assert nt.main(texte, environ=env) == 0
    assert not (tmp_path / "notifications.jsonl").exists()


def test_notifier_repli_documente_quand_plugin_data_manque(tmp_path, monkeypatch):
    """Sans PLUGIN_DATA, le repli documenté s'appuie sur le dossier temporaire
    (<tempdir>/agent-cost-kit/notifications/) — jamais le dossier du plugin ni le dépôt."""
    monkeypatch.setattr(nt.tempfile, "gettempdir", lambda: str(tmp_path / "tmp"))
    assert nt.main(_evenement(), environ={}) == 0
    chemin = tmp_path / "tmp" / "agent-cost-kit" / "notifications" / "notifications.jsonl"
    assert chemin.is_file()
    assert len(chemin.read_text(encoding="utf-8").splitlines()) == 1
    assert RACINE not in chemin.parents and (RACINE / "vibe") not in chemin.parents


def test_notifier_json_corrompu_ou_vide_renvoie_0_et_stdout_vide(tmp_path, capsys):
    env = {"PLUGIN_DATA": str(tmp_path)}
    for texte in ("", "   ", "pas du json", '{"notification_type": ', '["liste"]'):
        assert nt.main(texte, environ=env) == 0
    assert not (tmp_path / "notifications.jsonl").exists()
    assert capsys.readouterr().out == ""  # sortie stdout vide


def test_notifier_n_appelle_pas_le_visuel_hors_windows(tmp_path):
    appels = []
    env = {"PLUGIN_DATA": str(tmp_path)}  # pas de OS=Windows_NT
    assert nt.main(_evenement(), environ=env, notificateur=lambda *a: appels.append(a)) == 0
    assert appels == []  # pas de notification visuelle hors Windows
    assert (tmp_path / "notifications.jsonl").is_file()  # mais le journal, oui


def test_notifier_appelle_le_visuel_sous_windows(tmp_path):
    appels = []
    env = {"PLUGIN_DATA": str(tmp_path), "OS": "Windows_NT"}
    assert nt.main(_evenement(), environ=env, notificateur=lambda *a: appels.append(a)) == 0
    assert len(appels) == 1
    assert appels[0][1] == "Approuver cette édition ?"


def test_notificateur_qui_leve_ne_fait_pas_echouer_le_hook(tmp_path):
    """Best effort : un notificateur visuel qui lève est avalé, code de sortie 0."""
    env = {"PLUGIN_DATA": str(tmp_path), "OS": "Windows_NT"}

    def boom(*args):
        raise RuntimeError("powershell absent")

    assert nt.main(_evenement(), environ=env, notificateur=boom) == 0
    assert (tmp_path / "notifications.jsonl").is_file()


def test_notifier_executable_seul_en_notification(tmp_path):
    """Le fichier reste exécutable seul : événement pertinent en stdin, code 0, stdout
    vide, une ligne dans PLUGIN_DATA/notifications.jsonl (OS surchargé pour ne pas
    déclencher le visuel sous Windows pendant les tests)."""
    env = {**os.environ, "PLUGIN_DATA": str(tmp_path), "OS": "Linux"}
    resultat = subprocess.run(
        [sys.executable, str(NOTIFICATEUR)],
        input=_evenement(),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
        env=env,
    )
    assert resultat.returncode == 0
    assert resultat.stdout == ""
    lignes = (tmp_path / "notifications.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lignes) == 1
    assert json.loads(lignes[0])["notification_type"] == "approval_requested"


def test_notifier_message_avec_surrogate_isole_ne_fait_pas_echouer(tmp_path):
    """Un message contenant un surrogate isolé (échappement \\udXXX dans un JSON ASCII pur,
    donc non filtré par le reconfigure(errors="replace") de stdin) est nettoyé (U+FFFD) avant
    sérialisation : la ligne reste encodable en UTF-8, rc 0, contrat « rc 0 toujours ».
    Échoue sur 64853c3 : UnicodeEncodeError à l'écriture, rc 1 + traceback en sous-processus."""
    # JSON ASCII pur contenant l'échappement \udXXX : json.loads en fait un surrogate isolé.
    texte = (
        '{"hook_event_name": "notification", "notification_type": "approval_requested", '
        '"message": "emoji \\ud800 fin", "agent_name": "dev-story", "cwd": "C:/p", "session_id": "s1"}'
    )
    assert texte.isascii()  # l'échappement \udXXX est ASCII pur : reconfigure(errors="replace") ne le filtre pas
    donnees = json.loads(texte)
    assert donnees["message"] == "emoji \ud800 fin"  # surrogate isolé bien présent en mémoire

    # La ligne rendue est toujours encodable en UTF-8 (contrat de rendre_ligne).
    ligne = nt.rendre_ligne(donnees, ts="2026-12-11T00:00:00+00:00")
    assert ligne.encode("utf-8")  # lèverait UnicodeEncodeError sur l'ancien code
    assert json.loads(ligne)["message"] == "emoji \ufffd fin"

    # Écriture réelle : rc 0, une ligne valide dans le journal.
    env = {"PLUGIN_DATA": str(tmp_path)}
    assert nt.main(texte, environ=env) == 0
    lignes = (tmp_path / "notifications.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lignes) == 1
    assert json.loads(lignes[0])["message"] == "emoji \ufffd fin"

    # Sous-processus réel : rc 0, aucune traceback (rc 1 + UnicodeEncodeError sur 64853c3).
    env_proc = {**os.environ, "PLUGIN_DATA": str(tmp_path / "proc"), "OS": "Linux"}
    resultat = subprocess.run(
        [sys.executable, str(NOTIFICATEUR)],
        input=texte,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
        env=env_proc,
    )
    assert resultat.returncode == 0
    assert "Traceback" not in resultat.stderr


def test_run_autonome_section_specifies_mistral_vibe():
    """Non-régression de modeles/run-autonome.md : la section « Spécificités Mistral
    Vibe » existe (après « ## Règles ») et cite l'attente du rapport de chaque
    sous-agent, le chemin d'état relu après /clear et la notification d'Anaël."""
    texte = (RACINE / "modeles" / "run-autonome.md").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert "## Spécificités Mistral Vibe" in texte
    apres_regles = texte.split("## Règles", 1)[1]
    section = apres_regles.split("## Spécificités Mistral Vibe", 1)[1].split("\n## ", 1)[0]
    assert "_bmad-output/implementation-artifacts/run-autonome.md" in section  # chemin d'état
    assert "rapport" in section and "attente" in section.lower()  # attente explicite du rapport
    assert "notification" in section.lower() and "notifications.jsonl" in section  # notification d'Anaël
