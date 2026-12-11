"""0.28.0 story 2 : scripts/installer_vibe.py (aperçu, --appliquer, marqueurs, idempotence)."""

import json
import os
import shutil
import subprocess
import sys
import tomllib
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import installer_vibe as iv

RACINE = Path(__file__).resolve().parent.parent
ALIAS_ATTENDUS = {
    "cost-kit-dev": ("mistral-large-4-0", "medium"),
    "cost-kit-review": ("mistral-large-4-0", "high"),
    "cost-kit-avis": ("zai-glm-5-3-flash", "high"),
    "cost-kit-lookup": ("zai-glm-5-3-flash", "low"),
    "cost-kit-dev-fort": ("mistral-large-4-0", "high"),
}

CONFIG_PERSONNEL = '''applied_migrations = ["bash_read_only_defaults_v1"]
theme = "mistral-dark"

[[connectors]]
name = "gmail"
disabled = true

[tools.bash]
allowlist = ["ls", "cat"]
'''

AGENTS_PERSONNEL = """# Mes instructions

Intro personnelle, à conserver.

## Coût de développement (porté d'agent-cost-kit)

- Règle portée à la main, à remplacer.

## Plugins perso

- Ne pas installer n'importe quoi.
"""


@pytest.fixture(autouse=True)
def _env_neutre(monkeypatch):
    """Les variables du poste (AGENT_COST_KIT_HOME, VIBE_HOME) ne doivent pas changer l'oracle."""
    monkeypatch.delenv("AGENT_COST_KIT_HOME", raising=False)
    monkeypatch.delenv("VIBE_HOME", raising=False)


def _main(tmp_path, capsys, appliquer=False, extra=None):
    args = ["--vibe-dir", str(tmp_path)] + (extra or [])
    if appliquer:
        args.append("--appliquer")
    code = iv.main(args)
    retour = capsys.readouterr().out
    assert code == 0, retour
    return retour


def _config(tmp_path):
    chemin = tmp_path / "config.toml"
    return tomllib.loads(chemin.read_text(encoding="utf-8"))


def _sauvegardes(tmp_path):
    return sorted(p.name for p in tmp_path.glob("*.avant-cost-kit-*"))


def test_apercu_sans_ecriture(tmp_path, capsys):
    (tmp_path / "config.toml").write_text(CONFIG_PERSONNEL, encoding="utf-8")
    (tmp_path / "AGENTS.md").write_text(AGENTS_PERSONNEL, encoding="utf-8")
    avant = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    retour = _main(tmp_path, capsys)
    assert "Aperçu seulement" in retour
    assert "+ cost-kit-dev (mistral-large-4-0, thinking medium)" in retour
    assert "bloc du kit à écrire (remplace le portage manuel)" in retour
    assert {p.name for p in tmp_path.iterdir()} == set(avant)  # rien d'écrit, aucune sauvegarde
    for nom, contenu in avant.items():
        assert (tmp_path / nom).read_bytes() == contenu


def test_appliquer(tmp_path, capsys):
    (tmp_path / "config.toml").write_text(CONFIG_PERSONNEL, encoding="utf-8")
    (tmp_path / "AGENTS.md").write_text(AGENTS_PERSONNEL, encoding="utf-8")
    retour = _main(tmp_path, capsys, appliquer=True)
    assert "Écrit :" in retour

    # Alias fusionnés, clés personnelles intactes, réglages posés seulement s'ils étaient absents.
    donnees = _config(tmp_path)
    assert donnees["theme"] == "mistral-dark"
    assert donnees["applied_migrations"] == ["bash_read_only_defaults_v1"]
    assert donnees["connectors"] == [{"name": "gmail", "disabled": True}]
    assert donnees["tools"]["bash"]["allowlist"] == ["ls", "cat"]
    assert donnees["default_approval_policy"] == "accept-edits"
    assert donnees["utility_models"] == {
        "title": "cost-kit-lookup",
        "smart_approve": "cost-kit-lookup",
        "prompt_suggestion": "cost-kit-lookup",
    }
    trouves = {e["alias"]: (e["name"], e["thinking"]) for e in donnees["models"]}
    assert trouves == ALIAS_ATTENDUS
    for e in donnees["models"]:
        assert e["provider"] == "mistral"

    # Marqueurs, une seule fois ; le bloc est entre eux.
    texte = (tmp_path / "config.toml").read_text(encoding="utf-8")
    assert texte.count(iv.DEBUT_MODELES) == 1 and texte.count(iv.FIN_MODELES) == 1
    assert 'alias = "cost-kit-dev"' in texte.split(iv.DEBUT_MODELES)[1].split(iv.FIN_MODELES)[0]

    # Consignes : marqueurs, portage manuel remplacé, contenu personnel conservé.
    consignes = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    assert consignes.count(iv.DEBUT_CONSIGNES) == 1 and consignes.count(iv.FIN_CONSIGNES) == 1
    assert "Règle portée à la main" not in consignes
    assert "porté d'agent-cost-kit" not in consignes
    assert "Intro personnelle, à conserver." in consignes
    assert "## Plugins perso" in consignes
    bloc = consignes.split(iv.DEBUT_CONSIGNES)[1].split(iv.FIN_CONSIGNES)[0]
    assert "Pas d'imbrication" in bloc

    # Sauvegardes datées des deux fichiers modifiés, avec le contenu d'avant.
    suffixe = f".avant-cost-kit-{date.today():%Y%m%d}"
    assert _sauvegardes(tmp_path) == [f"AGENTS.md{suffixe}", f"config.toml{suffixe}"]
    assert (tmp_path / f"config.toml{suffixe}").read_text(encoding="utf-8") == CONFIG_PERSONNEL
    assert (tmp_path / f"AGENTS.md{suffixe}").read_text(encoding="utf-8") == AGENTS_PERSONNEL

    # Plugin copié + chemins.toml (clé depot = clone du kit).
    plugin = tmp_path / "plugins" / "agent-cost-kit"
    assert (plugin / "plugin.json").is_file()
    assert (plugin / "ai.mistral.vibe" / "agents" / "dev-story-fort.toml").is_file()
    chemins = tomllib.loads((plugin / "chemins.toml").read_text(encoding="utf-8"))
    assert chemins["depot"] == str(RACINE)

    # Miroir des cinq agents dans le dossier utilisateur (build Desktop du jour :
    # les agents de plugin ne s'enregistrent pas au spawn, spec 0.28.0 story 2).
    for nom in iv.AGENTS:
        cible = tmp_path / "agents" / f"{nom}.toml"
        source = RACINE / "vibe" / "ai.mistral.vibe" / "agents" / f"{nom}.toml"
        assert cible.read_text(encoding="utf-8") == source.read_text(encoding="utf-8")


def test_remplacement_bloc_existant(tmp_path, capsys):
    vieux = CONFIG_PERSONNEL + f"""
# agent-cost-kit:debut
[[models]]
name = "mistral-large-4-0"
provider = "mistral"
alias = "cost-kit-dev"
thinking = "low"
# agent-cost-kit:fin
"""
    (tmp_path / "config.toml").write_text(vieux, encoding="utf-8")
    consignes_vieilles = f"""Intro personnelle.

<!-- agent-cost-kit:debut -->
ANCIEN BLOC
<!-- agent-cost-kit:fin -->

Suite personnelle.
"""
    (tmp_path / "AGENTS.md").write_text(consignes_vieilles, encoding="utf-8")
    _main(tmp_path, capsys, appliquer=True)
    texte = (tmp_path / "config.toml").read_text(encoding="utf-8")
    assert texte.count(iv.DEBUT_MODELES) == 1
    # le bloc périmé est remplacé : cost-kit-dev repasse en medium, la grille entière est écrite
    assert {e["alias"]: (e["name"], e["thinking"]) for e in _config(tmp_path)["models"]} == ALIAS_ATTENDUS
    consignes = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    assert "ANCIEN BLOC" not in consignes
    assert "Pas d'imbrication" in consignes
    assert "Intro personnelle." in consignes and "Suite personnelle." in consignes


def test_reglages_deja_poses_jamais_ecrases(tmp_path, capsys):
    (tmp_path / "config.toml").write_text(
        'default_approval_policy = "ask"\n' + CONFIG_PERSONNEL + '[utility_models]\ntitle = "active"\n',
        encoding="utf-8",
    )
    retour = _main(tmp_path, capsys, appliquer=True)
    donnees = _config(tmp_path)
    assert donnees["default_approval_policy"] == "ask"
    assert donnees["utility_models"]["title"] == "active"
    assert donnees["utility_models"]["smart_approve"] == "cost-kit-lookup"
    assert donnees["utility_models"]["prompt_suggestion"] == "cost-kit-lookup"
    assert "conservée" in retour


def test_collision_format_claude(tmp_path, capsys):
    dest = tmp_path / "plugins" / "agent-cost-kit" / ".claude-plugin"
    dest.mkdir(parents=True)
    (dest / "plugin.json").write_text(json.dumps({"name": "agent-cost-kit"}), encoding="utf-8")
    (tmp_path / "config.toml").write_text(CONFIG_PERSONNEL, encoding="utf-8")
    retour = _main(tmp_path, capsys, appliquer=True)
    assert "format Claude Code" in retour
    assert "rm -rf" in retour  # proposition affichée, jamais exécutée
    assert "n'est PAS copié" in retour
    assert not (tmp_path / "plugins" / "agent-cost-kit" / "plugin.json").exists()
    assert (dest / "plugin.json").exists()  # rien de supprimé
    assert _config(tmp_path)["models"][0]["alias"] == "cost-kit-dev"  # le reste s'applique


def test_idempotence(tmp_path, capsys):
    (tmp_path / "config.toml").write_text(CONFIG_PERSONNEL, encoding="utf-8")
    (tmp_path / "AGENTS.md").write_text(AGENTS_PERSONNEL, encoding="utf-8")
    _main(tmp_path, capsys, appliquer=True)
    config, consignes = (tmp_path / "config.toml").read_bytes(), (tmp_path / "AGENTS.md").read_bytes()
    plugin = tmp_path / "plugins" / "agent-cost-kit"
    fichiers_plugin = {
        str(p): p.read_bytes() for p in [plugin, tmp_path / "agents"] if p.is_dir() for p in p.rglob("*") if p.is_file()
    }
    retour = _main(tmp_path, capsys, appliquer=True)
    assert "Rien à faire." in retour
    assert "déjà conforme" in retour
    assert "miroir" in retour  # le miroir des agents est listé comme conforme
    assert (tmp_path / "config.toml").read_bytes() == config
    assert (tmp_path / "AGENTS.md").read_bytes() == consignes
    assert {
        str(p): p.read_bytes() for p in [plugin, tmp_path / "agents"] if p.is_dir() for p in p.rglob("*") if p.is_file()
    } == fichiers_plugin
    assert len(_sauvegardes(tmp_path)) == 2  # aucune nouvelle sauvegarde


def test_modele_absent_refuse(tmp_path, capsys, monkeypatch):
    (tmp_path / "config.toml").write_text(CONFIG_PERSONNEL, encoding="utf-8")
    monkeypatch.setattr(iv, "MODELES_CONNUS", {"mistral-large-4-0"})
    args = ["--vibe-dir", str(tmp_path), "--appliquer"]
    code = iv.main(args)
    retour = capsys.readouterr().out
    assert code == 1
    assert "absent du catalogue connu" in retour
    assert (tmp_path / "config.toml").read_text(encoding="utf-8") == CONFIG_PERSONNEL
    assert not (tmp_path / "AGENTS.md").exists()  # rien d'écrit, pas de repli silencieux


def test_alias_kit_defini_hors_bloc_refuse(tmp_path, capsys):
    (tmp_path / "config.toml").write_text(
        CONFIG_PERSONNEL
        + '[[models]]\nname = "zai-glm-5-3"\nprovider = "mistral"\nalias = "cost-kit-dev"\n',
        encoding="utf-8",
    )
    code = iv.main(["--vibe-dir", str(tmp_path), "--appliquer"])
    retour = capsys.readouterr().out
    assert code == 1
    assert "hors du bloc du kit" in retour


def test_avertissements_reglages_contraires(tmp_path, capsys):
    (tmp_path / "config.toml").write_text(
        'bypass_tool_permissions = true\nactive_model = "zai-glm-5-3"\n' + CONFIG_PERSONNEL,
        encoding="utf-8",
    )
    retour = _main(tmp_path, capsys)
    assert "bypass_tool_permissions = true" in retour
    assert "hors de la grille du kit" in retour
    donnees = _config(tmp_path)
    assert donnees["bypass_tool_permissions"] is True  # signalé, jamais modifié
    assert donnees["active_model"] == "zai-glm-5-3"


def test_config_chargee_par_vibe(tmp_path, capsys):
    """VIBE_STRICT_CONFIG=1 : Vibe refuse une config qui ne charge pas ; skip si le CLI est absent."""
    if not shutil.which("vibe"):
        pytest.skip("vibe absent du PATH : la vérification stricte se joue sur le poste d'Anaël (spec 0.28.0, story 2)")
    _main(tmp_path, capsys, appliquer=True)
    projet = tmp_path / "projet"
    projet.mkdir()
    env = {**os.environ, "VIBE_HOME": str(tmp_path), "VIBE_STRICT_CONFIG": "1"}
    resultat = subprocess.run(
        ["vibe", "-p", "réponds juste : ok"],
        capture_output=True,
        text=True,
        env=env,
        cwd=projet,
        timeout=180,
    )
    journal = resultat.stdout + resultat.stderr
    assert "Cannot load the Vibe config" not in journal
    assert "that Vibe ignores" not in journal


def test_miroir_agent_modifie_sauvegarde(tmp_path, capsys):
    (tmp_path / "config.toml").write_text(CONFIG_PERSONNEL, encoding="utf-8")
    agents = tmp_path / "agents"
    agents.mkdir()
    (agents / "lookup.toml").write_text("ancienne version du fichier\n", encoding="utf-8")
    retour = _main(tmp_path, capsys, appliquer=True)
    assert "miroiter" in retour
    source = RACINE / "vibe" / "ai.mistral.vibe" / "agents" / "lookup.toml"
    assert (agents / "lookup.toml").read_text(encoding="utf-8") == source.read_text(encoding="utf-8")
    suffixe = f".avant-cost-kit-{date.today():%Y%m%d}"
    assert (agents / f"lookup.toml{suffixe}").read_text(encoding="utf-8") == "ancienne version du fichier\n"


def test_portage_suivi_d_un_titre_de_niveau_un(tmp_path, capsys):
    """Revue passe 1 : le portage s'arrêtait au prochain « ## » et emportait un « # » personnel."""
    (tmp_path / "config.toml").write_text(CONFIG_PERSONNEL, encoding="utf-8")
    (tmp_path / "AGENTS.md").write_text(
        "## Coût de développement (porté d'agent-cost-kit)\n\n- Règle portée.\n\n# Mes notes perso\n\nTexte précieux\n",
        encoding="utf-8",
    )
    _main(tmp_path, capsys, appliquer=True)
    consignes = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    assert "Règle portée." not in consignes
    assert consignes.index(iv.FIN_CONSIGNES) < consignes.index("# Mes notes perso\n\nTexte précieux\n")


def test_portage_ne_mange_pas_le_bloc_du_kit():
    texte = "## Coût de développement (porté d'agent-cost-kit)\n- r\n" + iv.DEBUT_CONSIGNES + "\nx\n" + iv.FIN_CONSIGNES + "\n"
    resultat = iv.avec_bloc_consignes(texte, iv.DEBUT_CONSIGNES + "\nNEUF\n" + iv.FIN_CONSIGNES)
    assert resultat == iv.DEBUT_CONSIGNES + "\nNEUF\n" + iv.FIN_CONSIGNES + "\n"


def test_seconde_application_le_meme_jour_garde_la_premiere_sauvegarde(tmp_path, capsys):
    """Revue passe 1 : la sauvegarde du jour était écrasée par une seconde application."""
    (tmp_path / "config.toml").write_text(CONFIG_PERSONNEL, encoding="utf-8")
    _main(tmp_path, capsys, appliquer=True)
    chemin = tmp_path / "config.toml"
    chemin.write_text(chemin.read_text(encoding="utf-8").replace('thinking = "low"', 'thinking = "high"'), encoding="utf-8")
    modifie = chemin.read_text(encoding="utf-8")
    _main(tmp_path, capsys, appliquer=True)
    suffixe = f".avant-cost-kit-{date.today():%Y%m%d}"
    assert (tmp_path / f"config.toml{suffixe}").read_text(encoding="utf-8") == CONFIG_PERSONNEL
    assert (tmp_path / f"config.toml{suffixe}-2").read_text(encoding="utf-8") == modifie


def test_tableau_multiligne_et_entete_commente(tmp_path, capsys):
    """Revue passe 1 : une ligne « [1, 2], » d'un tableau était prise pour un en-tête (faux refus),
    « [utility_models]  # note » n'était pas reconnu."""
    config = 'matrice = [\n  [1, 2],\n  [3, 4],\n]\n\n[utility_models]  # mes réglages\ntitle = "zai-glm-5-3-flash"\n'
    (tmp_path / "config.toml").write_text(config, encoding="utf-8")
    retour = _main(tmp_path, capsys, appliquer=True)
    assert "à régler à la main" not in retour
    donnees = _config(tmp_path)
    assert donnees["matrice"] == [[1, 2], [3, 4]]
    assert donnees["default_approval_policy"] == "accept-edits"
    assert donnees["utility_models"] == {
        "title": "zai-glm-5-3-flash",
        "smart_approve": "cost-kit-lookup",
        "prompt_suggestion": "cost-kit-lookup",
    }


def test_variables_vibe_home_et_depot(tmp_path, capsys, monkeypatch):
    depot = tmp_path / "ailleurs" / "kit"
    monkeypatch.setenv("VIBE_HOME", str(tmp_path / "vibe"))
    monkeypatch.setenv("AGENT_COST_KIT_HOME", str(depot))
    assert iv.main(["--appliquer"]) == 0, capsys.readouterr().out
    chemins = tomllib.loads((tmp_path / "vibe" / "plugins" / "agent-cost-kit" / "chemins.toml").read_text(encoding="utf-8"))
    assert chemins["depot"] == str(depot)
    assert (tmp_path / "vibe" / "config.toml").is_file()


def test_copie_plugin_transporte_hooks_et_skills(tmp_path, capsys):
    """0.28.0 stories 4 et 6 : la copie du plugin transporte vibe/hooks/ (dossier non standard
    d'Agent Plugins 1.0, sans effet déclaré) et les huit skills ; l'installateur n'a rien à changer."""
    _main(tmp_path, capsys, appliquer=True)
    plugin = tmp_path / "plugins" / "agent-cost-kit"
    assert (plugin / "ai.mistral.vibe" / "hooks.toml").is_file()
    assert (plugin / "hooks" / "controle_rapide.py").is_file()
    for nom in ("audit-derive", "avancement-run", "cost-kit-install-vibe", "file-prs", "menage-run", "mesurer-couts", "orienter", "relancer-run"):
        assert (plugin / "skills" / nom / "SKILL.md").is_file()
    # fichiers() transporte tout vibe/ : la copie est conforme à la source, octet pour octet.
    source = iv.fichiers(iv.RACINE / "vibe")
    copie = {r: p for r, p in iv.fichiers(plugin).items() if r != "chemins.toml"}
    assert set(copie) == set(source)
    assert all(p.read_bytes() == source[r].read_bytes() for r, p in copie.items())


def test_copie_plugin_ignore_les_artefacts_python(tmp_path, capsys):
    """Les __pycache__/*.pyc d'une exécution locale ne partent pas dans le plugin installé et ne
    rendent pas le plugin « à copier » à chaque passage (constat du 2026-12-11 : deux .pyc copiés
    depuis vibe/hooks/, nettoyés à la main après l'installation)."""
    source = tmp_path / "source"
    (source / "hooks" / "__pycache__").mkdir(parents=True)
    (source / "hooks" / "controle_rapide.py").write_text("print('ok')\n", encoding="utf-8")
    (source / "hooks" / "__pycache__" / "controle_rapide.cpython-314.pyc").write_bytes(b"temoin")
    (source / "hooks" / "orphelin.pyc").write_bytes(b"temoin")
    assert set(iv.fichiers(source)) == {"hooks/controle_rapide.py"}

    # La copie elle-même filtre : un artefact planté dans la vraie source ne part pas dans ~/.vibe.
    artefact = iv.RACINE / "vibe" / "hooks" / "__pycache__" / "temoin.cpython-314.pyc"
    artefact.parent.mkdir(parents=True, exist_ok=True)
    artefact.write_bytes(b"temoin")
    try:
        _main(tmp_path, capsys, appliquer=True)
        plugin = tmp_path / "plugins" / "agent-cost-kit"
        assert not (plugin / "hooks" / "__pycache__").exists()
        assert not list(plugin.rglob("*.pyc"))
    finally:
        artefact.unlink()
        try:
            artefact.parent.rmdir()
        except OSError:  # un vrai .pyc y traîne : on ne le supprime pas
            pass

    # Un .pyc déposé dans le dossier installé ne casse pas l'idempotence.
    (plugin / "hooks" / "__pycache__").mkdir(parents=True, exist_ok=True)
    (plugin / "hooks" / "__pycache__" / "controle_rapide.cpython-314.pyc").write_bytes(b"temoin")
    assert iv.etat_plugin(tmp_path)[0] == "a jour"
    assert "Rien à faire" in _main(tmp_path, capsys)
