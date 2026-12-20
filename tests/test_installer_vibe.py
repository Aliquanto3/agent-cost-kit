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
ALIAS_ATTENDUS = {  # grille confirmée par la phase 2 du banc 0.33.0 (dev flash/high, avis nano/high)
    "cost-kit-dev": ("mistral-5-0-flash", "high"),
    "cost-kit-review": ("mistral-large-4-0", "high"),
    "cost-kit-avis": ("mistral-5-0-nano", "high"),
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
    assert "+ cost-kit-dev (mistral-5-0-flash, thinking high)" in retour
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
    assert not (plugin / "ai.mistral.vibe" / "agents").exists()  # défaut A : plus d'agents dans le plugin
    chemins = tomllib.loads((plugin / "chemins.toml").read_text(encoding="utf-8"))
    assert chemins["depot"] == str(RACINE)

    # Miroir des cinq agents dans le dossier utilisateur : seul mode de livraison, Vibe 3.2.3
    # refuse les agents de plugin au chargement (spec 0.28.0, story 2 rectifiée, PR #67).
    for nom in iv.AGENTS:
        cible = tmp_path / "agents" / f"{nom}.toml"
        source = iv.SOURCE_AGENTS / f"{nom}.toml"  # vibe-agents/ à la racine du dépôt
        assert cible.read_text(encoding="utf-8") == source.read_text(encoding="utf-8")


def test_remplacement_bloc_existant(tmp_path, capsys):
    vieux = CONFIG_PERSONNEL + """
# agent-cost-kit:debut
[[models]]
name = "mistral-large-4-0"
provider = "mistral"
alias = "cost-kit-dev"
thinking = "low"
# agent-cost-kit:fin
"""
    (tmp_path / "config.toml").write_text(vieux, encoding="utf-8")
    consignes_vieilles = """Intro personnelle.

<!-- agent-cost-kit:debut -->
ANCIEN BLOC
<!-- agent-cost-kit:fin -->

Suite personnelle.
"""
    (tmp_path / "AGENTS.md").write_text(consignes_vieilles, encoding="utf-8")
    _main(tmp_path, capsys, appliquer=True)
    texte = (tmp_path / "config.toml").read_text(encoding="utf-8")
    assert texte.count(iv.DEBUT_MODELES) == 1
    # le bloc périmé est remplacé : cost-kit-dev repasse à la grille, la grille entière est écrite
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
    # Repères présents : une entrée du kit hors du bloc reste un refus (hors du bloc du kit).
    (tmp_path / "config.toml").write_text(
        CONFIG_PERSONNEL
        + f"\n{iv.DEBUT_MODELES}\n{iv.FIN_MODELES}\n"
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


@pytest.mark.parametrize(
    "actif, entrees, alerte",
    [
        # alias perso vers le modèle principal recommandé : pas d'alerte (faux positif du 2026-12-20)
        ("principal", '[[models]]\nname = "deepseek-v4-1-flash-1017"\nprovider = "mistral"\nalias = "principal"\nthinking = "high"\n', False),
        ("deepseek-v4-1-flash-1017", "", False),  # nom direct du modèle principal
        ("mistral-5-0-flash", "", False),  # modèle de la grille
        # alias perso vers un modèle hors grille : alerte qui nomme le modèle désigné
        ("perso", '[[models]]\nname = "zai-glm-5-3"\nprovider = "mistral"\nalias = "perso"\nthinking = "high"\n', True),
        # entrée sans name (alias seul) : jugée sur active_model lui-même, ici un modèle de la grille
        ("mistral-5-0-flash", '[[models]]\nthinking = "max"\nalias = "mistral-5-0-flash"\n', False),
    ],
)
def test_active_model_resolu_par_alias(tmp_path, capsys, actif, entrees, alerte):
    (tmp_path / "config.toml").write_text(f'active_model = "{actif}"\n' + CONFIG_PERSONNEL + entrees, encoding="utf-8")
    retour = _main(tmp_path, capsys)
    assert ("hors de la grille du kit" in retour) is alerte, retour
    if alerte:
        assert "alias de 'zai-glm-5-3'" in retour and "deepseek-v4-1-flash-1017" in retour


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
    source = iv.SOURCE_AGENTS / "lookup.toml"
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


# --- Correctif repères perdus (config réécrite par Vibe) : entrée du kit hors repères, reconnue et replacée.

ENTREE_KIT = '[[models]]\nname = "{modele}"\nprovider = "mistral"\nalias = "{alias}"\nthinking = "{effort}"\n\n'
PERSO_AVANT = 'theme = "mistral-dark"\n\n[[models]]\nname = "zai-glm-5-3"\nprovider = "mistral"\nalias = "cost-kit-perso"\nthinking = "low"\n\n'
MILIEU = '[tools.bash]\nallowlist = ["ls", "cat"]\n\n'
PERSO_APRES = '[[models]]\nname = "zai-glm-5-3-flash"\nprovider = "mistral"\nalias = "mon-modele"\nthinking = "low"\n'
HORS_KIT_ATTENDU = tomllib.loads(PERSO_AVANT + MILIEU + PERSO_APRES)


def _entree_kit(alias, modele, effort):
    return ENTREE_KIT.format(modele=modele, alias=alias, effort=effort)


def _config_sans_reperes(thinking_review="high"):
    """Les cinq alias du kit (grille à jour) sans repères, au milieu de réglages perso et d'un
    [[models]] perso de chaque côté."""
    return (
        PERSO_AVANT
        + _entree_kit("cost-kit-dev", *ALIAS_ATTENDUS["cost-kit-dev"])
        + _entree_kit("cost-kit-review", "mistral-large-4-0", thinking_review)
        + MILIEU
        + _entree_kit("cost-kit-avis", *ALIAS_ATTENDUS["cost-kit-avis"])
        + _entree_kit("cost-kit-lookup", *ALIAS_ATTENDUS["cost-kit-lookup"])
        + _entree_kit("cost-kit-dev-fort", *ALIAS_ATTENDUS["cost-kit-dev-fort"])
        + PERSO_APRES
    )


def test_grille_0_28_0_migree_vers_la_grille_confirmee(tmp_path, capsys):
    """Poste installé avant la 0.33.0 : le bloc du kit porte la grille provisoire de la 0.28.0
    (dev large4/medium, avis glm-flash/high). L'aperçu annonce les deux alias changés et eux seuls ;
    --appliquer écrit la grille confirmée, une seconde exécution n'a plus rien à faire."""
    ancienne = {
        "cost-kit-dev": ("mistral-large-4-0", "medium"),
        "cost-kit-review": ("mistral-large-4-0", "high"),
        "cost-kit-avis": ("zai-glm-5-3-flash", "high"),
        "cost-kit-lookup": ("zai-glm-5-3-flash", "low"),
        "cost-kit-dev-fort": ("mistral-large-4-0", "high"),
    }
    bloc = "".join(_entree_kit(alias, modele, effort) for alias, (modele, effort) in ancienne.items())
    config = CONFIG_PERSONNEL + f"\n{iv.DEBUT_MODELES}\n{bloc}{iv.FIN_MODELES}\n"
    (tmp_path / "config.toml").write_text(config, encoding="utf-8")
    apercu = _main(tmp_path, capsys)
    assert "~ cost-kit-dev " in apercu and "~ cost-kit-avis" in apercu
    for inchange in ("cost-kit-review", "cost-kit-lookup", "cost-kit-dev-fort"):
        assert f"~ {inchange}" not in apercu
    _main(tmp_path, capsys, appliquer=True)
    assert {e["alias"]: (e["name"], e["thinking"]) for e in _config(tmp_path)["models"]} == ALIAS_ATTENDUS
    assert "Rien à faire." in _main(tmp_path, capsys, appliquer=True)


def test_sans_reperes_alias_du_kit_reconnus_et_replaces(tmp_path, capsys):
    (tmp_path / "config.toml").write_text(_config_sans_reperes(), encoding="utf-8")
    retour = _main(tmp_path, capsys, appliquer=True)
    assert "repères du kit absents" in retour
    texte = (tmp_path / "config.toml").read_text(encoding="utf-8")
    assert texte.count(iv.DEBUT_MODELES) == 1 and texte.count(iv.FIN_MODELES) == 1
    bloc = texte.split(iv.DEBUT_MODELES)[1].split(iv.FIN_MODELES)[0]
    donnees = tomllib.loads(texte)
    comptes: dict[str, int] = {}
    for e in donnees["models"]:
        comptes[e["alias"]] = comptes.get(e["alias"], 0) + 1
    for alias in ALIAS_ATTENDUS:
        assert comptes[alias] == 1, f"{alias} présent {comptes.get(alias)} fois"
        assert f'alias = "{alias}"' in bloc
    trouves = {e["alias"]: (e["name"], e["thinking"]) for e in donnees["models"] if e["alias"] in ALIAS_ATTENDUS}
    assert trouves == ALIAS_ATTENDUS
    # Tout le reste du fichier est préservé : le TOML hors bloc est identical à celui d'avant,
    # auquel s'ajoutent seulement les clés que le kit pose quand elles sont absentes.
    hors = tomllib.loads(iv.sans_bloc_modeles(texte))
    attendu = {
        **HORS_KIT_ATTENDU,
        "default_approval_policy": "accept-edits",
        "utility_models": {"title": "cost-kit-lookup", "smart_approve": "cost-kit-lookup", "prompt_suggestion": "cost-kit-lookup"},
    }
    assert hors == attendu
    assert {e["alias"] for e in hors["models"]} == {"cost-kit-perso", "mon-modele"}


def test_sans_reperes_seconde_execution_rien_a_faire(tmp_path, capsys):
    (tmp_path / "config.toml").write_text(_config_sans_reperes(), encoding="utf-8")
    _main(tmp_path, capsys, appliquer=True)
    apres = (tmp_path / "config.toml").read_bytes()
    retour = _main(tmp_path, capsys, appliquer=True)
    assert "Rien à faire." in retour
    assert (tmp_path / "config.toml").read_bytes() == apres


def test_sans_reperes_apercu_entree_modifiee_a_la_main(tmp_path, capsys):
    (tmp_path / "config.toml").write_text(_config_sans_reperes(thinking_review="low"), encoding="utf-8")
    avant = (tmp_path / "config.toml").read_bytes()
    retour = _main(tmp_path, capsys)  # aperçu : rien d'écrit
    assert "Aperçu seulement" in retour
    assert "~ cost-kit-review" in retour
    assert (tmp_path / "config.toml").read_bytes() == avant


def test_un_seul_repere_refuse(tmp_path, capsys):
    (tmp_path / "config.toml").write_text(CONFIG_PERSONNEL + f"\n{iv.DEBUT_MODELES}\n", encoding="utf-8")
    avant = (tmp_path / "config.toml").read_bytes()
    code = iv.main(["--vibe-dir", str(tmp_path), "--appliquer"])
    retour = capsys.readouterr().out
    assert code == 1
    assert "Erreur" in retour and "Rien n'est écrit" in retour
    assert (tmp_path / "config.toml").read_bytes() == avant


def test_alias_grille_defini_deux_fois_refuse(tmp_path, capsys):
    (tmp_path / "config.toml").write_text(
        CONFIG_PERSONNEL
        + _entree_kit("cost-kit-dev", "mistral-large-4-0", "medium")
        + _entree_kit("cost-kit-dev", "zai-glm-5-3-flash", "low"),
        encoding="utf-8",
    )
    avant = (tmp_path / "config.toml").read_bytes()
    code = iv.main(["--vibe-dir", str(tmp_path), "--appliquer"])
    retour = capsys.readouterr().out
    assert code == 1
    assert "deux fois" in retour and "Rien n'est écrit" in retour
    assert (tmp_path / "config.toml").read_bytes() == avant


def test_alias_perso_hors_grille_jamais_touche(tmp_path, capsys):
    (tmp_path / "config.toml").write_text(_config_sans_reperes(), encoding="utf-8")
    _main(tmp_path, capsys, appliquer=True)
    donnees = _config(tmp_path)
    perso = next(e for e in donnees["models"] if e["alias"] == "cost-kit-perso")
    assert (perso["name"], perso["thinking"]) == ("zai-glm-5-3", "low")
    texte = (tmp_path / "config.toml").read_text(encoding="utf-8")
    avant_bloc = texte.split(iv.DEBUT_MODELES)[0]
    assert 'alias = "cost-kit-perso"' in avant_bloc  # hors du bloc du kit, intact


def test_plugin_installe_sans_agents_le_miroir_est_la_seule_copie(tmp_path, capsys):
    """Défaut A (constat du 2026-12-12, Vibe 3.2.3) : le plugin natif ne livre plus aucun agent
    (son format est refusé au chargement), le miroir ~/.vibe/agents/ est la seule copie livrée."""
    (tmp_path / "config.toml").write_text(CONFIG_PERSONNEL, encoding="utf-8")
    _main(tmp_path, capsys, appliquer=True)
    plugin = tmp_path / "plugins" / "agent-cost-kit"
    assert not (plugin / "ai.mistral.vibe" / "agents").exists()
    assert (plugin / "ai.mistral.vibe" / "hooks.toml").is_file()  # les hooks restent dans le plugin
    for nom in iv.AGENTS:
        source = iv.SOURCE_AGENTS / f"{nom}.toml"
        cible = tmp_path / "agents" / f"{nom}.toml"
        assert cible.read_text(encoding="utf-8") == source.read_text(encoding="utf-8")


def test_plugin_ancien_les_agents_du_plugin_disparaissent_au_passage(tmp_path, capsys):
    """Défaut A : installation d'avant le correctif (agents dans ai.mistral.vibe/agents/ du plugin
    installé) -> état « à copier », et après --appliquer le plugin est recopié (rmtree + copytree) :
    ses anciens agents ont disparu, hooks.toml reste."""
    (tmp_path / "config.toml").write_text(CONFIG_PERSONNEL, encoding="utf-8")
    vieux = tmp_path / "plugins" / "agent-cost-kit"
    (vieux / "ai.mistral.vibe" / "agents").mkdir(parents=True)
    (vieux / "plugin.json").write_text('{"name": "agent-cost-kit"}', encoding="utf-8")
    (vieux / "ai.mistral.vibe" / "hooks.toml").write_text("# hooks\n", encoding="utf-8")
    (vieux / "ai.mistral.vibe" / "agents" / "dev-story.toml").write_text("ancien agent du plugin\n", encoding="utf-8")
    retour = _main(tmp_path, capsys)  # aperçu : le plugin périmé est annoncé « à copier »
    assert "à copier" in retour
    _main(tmp_path, capsys, appliquer=True)
    assert not (vieux / "ai.mistral.vibe" / "agents").exists()
    assert (vieux / "ai.mistral.vibe" / "hooks.toml").is_file()
    assert (vieux / "plugin.json").is_file()


def test_sans_reperes_commentaires_avant_entete_suivant_conserves(tmp_path, capsys):
    """Régression : les lignes de commentaire (et vides) situées entre la dernière clé d'une entrée
    du kit et l'en-tête de table suivant ne partent pas avec le segment retiré."""
    config = (
        _entree_kit("cost-kit-dev", "mistral-large-4-0", "medium")
        + "# commentaire perso\n"
        + '[[models]]\nname = "zai-glm-5-3"\nprovider = "mistral"\nalias = "cost-kit-perso"\nthinking = "low"\n'
        + "\n"
        + _entree_kit("cost-kit-review", "mistral-large-4-0", "high")
        + "# reglages bash perso\n"
        + MILIEU
    )
    (tmp_path / "config.toml").write_text(config, encoding="utf-8")
    retour = _main(tmp_path, capsys, appliquer=True)
    assert "repères du kit absents" in retour
    texte = (tmp_path / "config.toml").read_text(encoding="utf-8")
    # les deux commentaires sont encore là, hors du bloc du kit, au-dessus de leur en-tête
    avant_bloc = texte.split(iv.DEBUT_MODELES)[0]
    assert "# commentaire perso" in avant_bloc
    assert 'alias = "cost-kit-perso"' in avant_bloc
    assert "# reglages bash perso" in avant_bloc
    assert "[tools.bash]" in avant_bloc
    assert tomllib.loads(texte)["models"]  # le TOML réécrit se relit


def test_sans_reperes_fichier_lf_ne_contient_aucun_cr(tmp_path, capsys):
    """Fins de ligne : un config.toml en LF est réécrit en LF (aucun CR ajouté), bloc du kit compris."""
    (tmp_path / "config.toml").write_bytes(_config_sans_reperes().encode())
    _main(tmp_path, capsys, appliquer=True)
    apres = (tmp_path / "config.toml").read_bytes()
    assert apres.count(b"\r") == 0
    assert apres.count(b"\n") > 0
    bloc = apres.split(iv.DEBUT_MODELES.encode())[1].split(iv.FIN_MODELES.encode())[0]
    assert bloc.count(b"\n") > 0 and bloc.count(b"\r") == 0


def test_sans_reperes_fichier_crlf_reste_integralement_crlf(tmp_path, capsys):
    """Fins de ligne : un config.toml en CRLF est réécrit intégralement en CRLF, bloc du kit compris."""
    (tmp_path / "config.toml").write_bytes(_config_sans_reperes().replace("\n", "\r\n").encode())
    _main(tmp_path, capsys, appliquer=True)
    apres = (tmp_path / "config.toml").read_bytes()
    assert apres.count(b"\n") > 0
    assert apres.count(b"\r\n") == apres.count(b"\n")  # que des CRLF
    assert apres.count(b"\r") == apres.count(b"\r\n")  # aucun CR isolé
    bloc = apres.split(iv.DEBUT_MODELES.encode())[1].split(iv.FIN_MODELES.encode())[0]
    assert bloc.count(b"\n") > 0 and bloc.count(b"\r\n") == bloc.count(b"\n")  # bloc du kit en CRLF aussi
    assert tomllib.loads(apres.decode("utf-8"))["models"]  # le TOML réécrit se relit
