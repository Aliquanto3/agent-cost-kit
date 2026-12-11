"""0.28.0 story 4 : skills user-invocable du plugin natif vibe/skills/."""

import re
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
DOSSIER_SKILLS = RACINE / "vibe" / "skills"
NOMS = ["audit-derive", "avancement-run", "cost-kit-install-vibe", "mesurer-couts", "orienter"]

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
