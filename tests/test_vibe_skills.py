"""0.28.0 story 4 : skills user-invocable du plugin natif vibe/skills/.

0.28.0 story 6 : les trois skills de run autonome (file-prs, relancer-run, menage-run)
rejoignent les cinq skills de la story 4.
"""

import re
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
DOSSIER_SKILLS = RACINE / "vibe" / "skills"

NOMS = [
    "audit-derive",
    "avancement-run",
    "bilan-tokens",
    "cost-kit-install-vibe",
    "file-prs",
    "menage-run",
    "mesurer-couts",
    "orienter",
    "relancer-run",
]

# Toute skill qui cite un chemin du kit (script ou modèle) porte la résolution en trois
# marqueurs, formulée comme à l'étape 0 de cost-kit-install-vibe.
MARQUEURS = ("AGENT_COST_KIT_HOME", "chemins.toml", "installer_vibe.py")
CHEMIN_ABSOLU = re.compile(r"[A-Za-z]:[\\/]|/home/|/Users/|/root/")


def _skill(nom):
    texte = (DOSSIER_SKILLS / nom / "SKILL.md").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert texte.startswith("---\n"), nom
    fin = texte.index("\n---", 4)
    champs = {}
    for ligne in texte[:fin].splitlines()[1:]:
        if ":" in ligne:
            cle, valeur = ligne.split(":", 1)
            champs[cle.strip()] = valeur.strip()
    return champs, texte[fin + 4:], texte


def test_frontmatter_complet():
    for nom in NOMS:
        champs, _, _ = _skill(nom)
        assert champs["name"] == nom  # name identique au dossier
        assert champs["user-invocable"] == "true"
        assert len(champs["description"]) > 40


def test_resolution_des_chemins_presente_la_ou_un_chemin_du_kit_est_cite():
    for nom in NOMS:
        _, corps, _ = _skill(nom)
        if "scripts/" in corps or "modeles/" in corps or "<depot>" in corps:
            for marqueur in MARQUEURS:
                assert marqueur in corps, (nom, marqueur)


def test_aucun_chemin_absolu_ni_claude_plugin_root():
    for nom in NOMS:
        _, corps, texte = _skill(nom)
        assert "${CLAUDE_PLUGIN_ROOT}" not in texte, nom
        assert not CHEMIN_ABSOLU.search(corps), nom


def test_mesurer_couts_cible_la_surface_vibe_par_defaut():
    _, corps, _ = _skill("mesurer-couts")
    assert "--vibe" in corps
    assert "mesurer_couts.py" in corps


def test_orienter_et_audit_derive_sans_outils_claude_code():
    for nom in ("orienter", "audit-derive"):
        _, _, texte = _skill(nom)
        for absent in ("Glob", "Grep", "LSP", "/agent-cost-kit:"):
            assert absent not in texte, (nom, absent)
        assert "lookup" in texte  # délégation de recherche à l'agent lookup


def test_skills_run_autonome_invoquent_leur_script_du_kit():
    """Story 6 : file-prs, relancer-run et menage-run invoquent le script du kit par
    `uv run --no-project python "<depot>/scripts/<script>.py"` avec les arguments."""
    for nom, script in (("file-prs", "file_prs.py"), ("relancer-run", "relancer_run.py"), ("menage-run", "menage_run.py")):
        _, corps, _ = _skill(nom)
        assert "uv run --no-project python" in corps, nom
        assert f'"<depot>/scripts/{script}"' in corps, nom
        assert "<arguments>" in corps, nom
    # relancer-run passe -I comme docs/relancer-run.md et l'usage du script (mode isolé :
    # le venv du projet ne doit pas fuir dans le sous-processus claude -p).
    _, corps_rel, _ = _skill("relancer-run")
    assert "python -I" in corps_rel
    assert "python -I" in (RACINE / "docs" / "relancer-run.md").read_text(encoding="utf-8")


def test_skills_sans_variable_d_arguments_de_claude_code():
    """Vibe 3.2.3 ne substitue aucune variable dans une skill (le tour utilisateur reste
    `/nom texte`) : un `$ARGUMENTS` copié tel quel dans bash deviendrait une chaîne vide et
    ferait tomber les options de l'utilisateur, `--a-sec` compris."""
    for dossier in sorted((RACINE / "vibe" / "skills").iterdir()):
        corps = (dossier / "SKILL.md").read_text(encoding="utf-8")
        for ligne in corps.splitlines():
            if ligne.startswith("uv run"):
                assert "$ARGUMENTS" not in ligne, (dossier.name, ligne)


def test_relancer_run_demande_un_accord_avant_les_sessions_claude():
    _, corps, _ = _skill("relancer-run")
    assert "--a-sec" in corps and "accord explicite" in corps and "Claude Code" in corps


def test_skills_run_autonome_garde_fous_des_docs():
    """Story 6 : les garde-fous écrits dans docs/file-prs.md, docs/relancer-run.md et
    docs/menage-run.md sont repris par les skills."""
    _, corps_prs, _ = _skill("file-prs")
    assert "--a-sec" in corps_prs  # simulation
    assert "MERGED" in corps_prs and "contrôles" in corps_prs  # jamais de fusion sans CI verte ni sans MERGED
    _, corps_rel, _ = _skill("relancer-run")
    assert "--seuil" in corps_rel and "ETAT:" in corps_rel and "Brief" in corps_rel
    assert "vibe -p --trust" in corps_rel  # limite honnête : pas d'équivalent Vibe en 0.28.0
    _, corps_men, _ = _skill("menage-run")
    assert "--appliquer" in corps_men and "--distant" in corps_men
    assert "simulation" in corps_men.lower()  # simulation par défaut


LECTURE_SHELL = re.compile(
    r"(?:\bcat|Get-Content|\btype|\bgc|\brg|\bgrep|Select-String|\bhead|\btail|\bsed)\b[^`\n]*chemins\.toml", re.IGNORECASE
)


def test_chemins_toml_lu_par_read_file_jamais_par_le_shell():
    # Constat 2 du headless : --smart-approve refuse la lecture shell de chemins.toml.
    citent = []
    for nom in NOMS:
        _, _, texte = _skill(nom)
        if "chemins.toml" not in texte:
            continue
        citent.append(nom)
        assert "read_file" in texte, f"{nom} : chemins.toml sans read_file"
        assert not LECTURE_SHELL.search(texte), f"{nom} : lecture shell de chemins.toml"
        assert "~/.vibe/logs" in texte, f"{nom} : interdiction du shell sur ~/.vibe/logs absente"
        assert 'echo "$AGENT_COST_KIT_HOME"' in texte, f"{nom} : lecture de la variable non décrite"
    assert len(citent) == 8, citent
