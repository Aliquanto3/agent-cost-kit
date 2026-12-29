"""0.29.0 story 2 : vibe/skills/ généré par scripts/generer_cibles.py depuis une source unique.

Tous les tests qui écrivent ou modifient travaillent sur des copies dans tmp_path : l'arbre du
dépôt n'est jamais touché.
"""

from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "scripts"))
import generer_cibles as gc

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
SANS_ETAPE_0 = {"audit-derive"}


def _lire(p: Path) -> str:
    return p.read_text(encoding="utf-8").replace("\r\n", "\n")


def _copie_skills_vibe(tmp_path: Path) -> Path:
    cible = tmp_path / "vibe" / "skills"
    shutil.copytree(RACINE / "vibe" / "skills", cible)
    return cible


@pytest.fixture
def arbre(tmp_path, monkeypatch):
    """Copie des sources du générateur dans tmp_path, constantes du module redirigées vers elle."""
    for rel in ("agents", "commands", "skills", "sources", "modeles", ".claude-plugin", "plugins/couts-session/donnees"):
        shutil.copytree(RACINE / rel, tmp_path / rel)
    (tmp_path / "scripts").mkdir()
    for script in ("mesurer_couts.py", "stats_kit.py", "retention.py", "contexte_fixe.py", "comparer_sessions.py", "mesure_opencode.py", "mesure_codex.py", "mesure_copilot.py", "mesure_kilo.py", "avancement_run.py",
                   "bilan_tokens.py", "bilan_detail.py", "bilan_i18n.py", "file_prs.py", "menage_run.py", "lancer_role.py"):
        shutil.copy2(RACINE / "scripts" / script, tmp_path / "scripts" / script)
    monkeypatch.setattr(gc, "RACINE", tmp_path)
    monkeypatch.setattr(gc, "SOURCES_VIBE", tmp_path / "sources" / "vibe" / "skills")
    monkeypatch.setattr(gc, "TARIFS_SRC", tmp_path / "plugins" / "couts-session" / "donnees" / "tarifs.json")
    monkeypatch.setattr(gc, "PLUGIN_CLAUDE", tmp_path / ".claude-plugin" / "plugin.json")
    return tmp_path


# --- Critère 1 : contenu servi inchangé, rien hors de vibe/skills/ ----------------------------


def test_vibe_skills_du_depot_synchronises():
    assert gc.verifier_vibe(gc.CIBLE_VIBE) == []


def test_neuf_skills_generes_identiques_aux_fichiers_du_depot(tmp_path):
    cible = tmp_path / "skills"
    ecrits = gc.generer_vibe(cible)
    assert ecrits == [f"{nom}/SKILL.md" for nom in NOMS]
    for nom in NOMS:
        assert _lire(cible / nom / "SKILL.md") == _lire(RACINE / "vibe" / "skills" / nom / "SKILL.md"), nom
        assert b"\r\n" not in (cible / nom / "SKILL.md").read_bytes(), f"{nom} : écriture en LF attendue"


def test_generation_ne_touche_rien_hors_de_vibe_skills(tmp_path):
    shutil.copytree(RACINE / "vibe", tmp_path / "vibe")
    hors_skills = {
        p.relative_to(tmp_path).as_posix(): p.read_bytes()
        for p in (tmp_path / "vibe").rglob("*")
        if p.is_file() and "skills" not in p.relative_to(tmp_path / "vibe").parts[:1]
    }
    assert "vibe/plugin.json" in hors_skills and "vibe/OUTILS.md" in hors_skills
    assert any(k.startswith("vibe/hooks/") for k in hors_skills)
    assert any(k.startswith("vibe/ai.mistral.vibe/") for k in hors_skills)
    skills = tmp_path / "vibe" / "skills"
    # Copie désynchronisée et orphelin : la génération doit écrire et supprimer, mais dans skills/ seulement.
    (skills / "orienter" / "SKILL.md").write_text("désynchronisé\n", encoding="utf-8")
    (skills / "orphelin").mkdir()
    (skills / "orphelin" / "SKILL.md").write_text("---\nname: orphelin\n---\n", encoding="utf-8")
    assert gc.generer_vibe(skills) == ["orienter/SKILL.md", "-orphelin/SKILL.md", "-orphelin/"]
    apres = {
        p.relative_to(tmp_path).as_posix()
        for p in (tmp_path / "vibe").rglob("*")
        if p.is_file() and "skills" not in p.relative_to(tmp_path / "vibe").parts[:1]
    }
    assert apres == set(hors_skills)
    for rel, contenu in hors_skills.items():
        assert (tmp_path / rel).read_bytes() == contenu, rel
    assert gc.verifier_vibe(skills) == []


def test_en_tete_vibe_nom_description_sur_une_ligne_user_invocable():
    for rel, contenu in gc.fichiers_vibe().items():
        lignes = contenu.split("\n")
        nom = rel.split("/")[0]
        assert lignes[0] == "---" and lignes[1] == f"name: {nom}", rel
        assert lignes[2].startswith("description: ") and len(lignes[2]) > len("description: "), rel
        assert lignes[3:6] == ["user-invocable: true", "---", ""], rel


# --- Critère 2 : --verifier signale l'écart par cible ----------------------------------------


def test_octet_modifie_dans_orienter_signale_different(tmp_path, monkeypatch, capsys):
    cible = _copie_skills_vibe(tmp_path)
    fichier = cible / "orienter" / "SKILL.md"
    fichier.write_bytes(fichier.read_bytes().replace(b"Tu orientes", b"Tu orienteS", 1))
    assert gc.verifier_vibe(cible) == ["vibe/skills/orienter/SKILL.md (différent)"]
    monkeypatch.setattr(gc, "CIBLE_VIBE", cible)
    assert gc.main(["--verifier"]) == 1
    err = capsys.readouterr().err
    assert "  - vibe/skills/orienter/SKILL.md (différent)\n" in err
    assert "plugins/antigravity/" not in err


def test_dossier_inconnu_signale_inattendu_puis_retire(tmp_path):
    cible = _copie_skills_vibe(tmp_path)
    (cible / "inconnu").mkdir()
    assert gc.verifier_vibe(cible) == ["vibe/skills/inconnu/ (inattendu)"]
    (cible / "inconnu" / "SKILL.md").write_text("---\nname: inconnu\n---\n", encoding="utf-8")
    assert gc.verifier_vibe(cible) == ["vibe/skills/inconnu/SKILL.md (inattendu)"]
    assert gc.generer_vibe(cible) == ["-inconnu/SKILL.md", "-inconnu/"]
    assert not (cible / "inconnu").exists()
    assert gc.verifier_vibe(cible) == []


def test_skill_absent_signale_absent(tmp_path):
    cible = _copie_skills_vibe(tmp_path)
    (cible / "file-prs" / "SKILL.md").unlink()
    assert gc.verifier_vibe(cible) == ["vibe/skills/file-prs/SKILL.md (absent)"]


def test_verifier_sans_ecart_code_0(capsys):
    assert gc.main(["--verifier"]) == 0
    assert capsys.readouterr().out.strip() == "Cibles conformes : Antigravity (39 fichiers), Vibe (9 skills, 5 agents)."


# --- Critère 3 : l'étape 0 a une seule source -------------------------------------------------


def test_etape_0_modifiee_change_les_huit_skills_ensemble(monkeypatch):
    avant = gc.fichiers_vibe()
    ancien = gc.FRAGMENT_ETAPE_0_VIBE
    assert sum("chemins.toml" in c for c in avant.values()) == 8
    monkeypatch.setattr(gc, "FRAGMENT_ETAPE_0_VIBE", "0. **Chemin du dépôt.** Étape 0 modifiée pour le test.")
    apres = gc.fichiers_vibe()
    changes = sorted(rel.split("/")[0] for rel in avant if avant[rel] != apres[rel])
    assert changes == sorted(set(NOMS) - SANS_ETAPE_0)
    for rel in avant:
        if rel.split("/")[0] in SANS_ETAPE_0:
            assert apres[rel] == avant[rel]
        else:
            assert ancien in avant[rel]
            assert apres[rel] == avant[rel].replace(ancien, "0. **Chemin du dépôt.** Étape 0 modifiée pour le test.")


def test_paragraphe_arguments_nomme_la_commande_du_skill():
    fichiers = gc.fichiers_vibe()
    for nom in ("avancement-run", "file-prs", "menage-run", "mesurer-couts", "relancer-run"):
        assert gc.fragment_arguments_vibe(nom) in fichiers[f"{nom}/SKILL.md"], nom
    assert gc.fragment_arguments_vibe("file-prs").startswith(
        "`<arguments>` : le texte tapé par l'utilisateur après `/file-prs` (rien s'il n'a rien tapé). "
    )
    for nom in ("audit-derive", "cost-kit-install-vibe", "orienter"):
        assert "`<arguments>`" not in fichiers[f"{nom}/SKILL.md"], nom


# --- Critère 4 : skills/orienter/SKILL.md alimente les deux cibles ----------------------------


def test_source_orienter_modifiee_arrive_dans_antigravity_et_vibe(arbre):
    ag_avant = gc.fichiers_antigravity()["skills/orienter/SKILL.md"]
    vibe_avant = gc.fichiers_vibe()["orienter/SKILL.md"]
    source = arbre / "skills" / "orienter" / "SKILL.md"
    texte = _lire(source)
    assert texte.count("Tu ne codes pas ici.") == 1
    source.write_text(texte.replace("Tu ne codes pas ici.", "Tu ne codes jamais ici."), encoding="utf-8")

    assert gc.generer(arbre / "plugins" / "antigravity")
    assert gc.generer_vibe(arbre / "vibe" / "skills")
    ag = _lire(arbre / "plugins" / "antigravity" / "skills" / "orienter" / "SKILL.md")
    vibe = _lire(arbre / "vibe" / "skills" / "orienter" / "SKILL.md")
    assert "Tu ne codes jamais ici." in ag and "Tu ne codes jamais ici." in vibe
    assert ag.replace("jamais ici.", "pas ici.") == ag_avant
    assert vibe.replace("jamais ici.", "pas ici.") == vibe_avant


def test_remplacement_vibe_sans_effet_fait_echouer(arbre):
    source = arbre / "skills" / "audit-derive" / "SKILL.md"
    source.write_text(_lire(source).replace("(hors Claude Code)", "(hors de Claude Code)"), encoding="utf-8")
    with pytest.raises(RuntimeError, match=r"REMPLACEMENTS_SKILL_VIBE .*Si `lookup` n'est pas disponible \(hors Claude"):
        gc.fichiers_vibe()


# --- Critère 5 : gabarit invalide -> RuntimeError qui nomme le fichier ----------------------


def _modifier_gabarit(arbre: Path, nom: str, ancien: str, nouveau: str) -> None:
    gabarit = arbre / "sources" / "vibe" / "skills" / f"{nom}.md"
    texte = _lire(gabarit)
    assert ancien in texte
    gabarit.write_text(texte.replace(ancien, nouveau, 1), encoding="utf-8")


def test_gabarit_avec_dollar_arguments_refuse(arbre):
    _modifier_gabarit(arbre, "file-prs", "{{ARGUMENTS:file-prs}}", "$ARGUMENTS")
    with pytest.raises(RuntimeError, match=r"^sources/vibe/skills/file-prs\.md : `\$ARGUMENTS` interdit"):
        gc.fichiers_vibe()


def test_gabarit_avec_marqueur_inconnu_refuse(arbre):
    _modifier_gabarit(arbre, "menage-run", "{{ETAPE_0}}", "{{ETAPE_ZERO}}")
    with pytest.raises(RuntimeError, match=r"^sources/vibe/skills/menage-run\.md : marqueur inconnu \{\{ETAPE_ZERO\}\}$"):
        gc.fichiers_vibe()


def test_gabarit_arguments_d_une_autre_commande_refuse(arbre):
    _modifier_gabarit(arbre, "relancer-run", "{{ARGUMENTS:relancer-run}}", "{{ARGUMENTS:menage-run}}")
    with pytest.raises(RuntimeError, match=r"^sources/vibe/skills/relancer-run\.md : marqueur inconnu \{\{ARGUMENTS:menage-run\}\}$"):
        gc.fichiers_vibe()


@pytest.mark.parametrize(
    ("injection", "motif"),
    [("$ARGUMENTS", r"`\$ARGUMENTS` interdit"), ("{{ETAPE_0}}", r"marqueur \{\{ETAPE_0\}\} non pris en charge")],
)
def test_skill_adapte_avec_dollar_arguments_ou_marqueur_refuse(arbre, injection, motif):
    source = arbre / "skills" / "orienter" / "SKILL.md"
    texte = _lire(source)
    source.write_text(texte.replace("Tu ne codes pas ici.", f"Tu ne codes pas ici. {injection}", 1), encoding="utf-8")
    with pytest.raises(RuntimeError, match=rf"^skills/orienter/SKILL\.md : {motif}"):
        gc.fichiers_vibe()


def test_gabarit_nom_d_en_tete_different_refuse(arbre):
    _modifier_gabarit(arbre, "avancement-run", "name: avancement-run", "name: avancement")
    with pytest.raises(RuntimeError, match=r"^sources/vibe/skills/avancement-run\.md : `name`"):
        gc.fichiers_vibe()


def test_aucun_gabarit_sous_vibe():
    # installer_vibe.py copie tout vibe/ : les gabarits n'y ont pas leur place.
    assert sorted(p.stem for p in (RACINE / "sources" / "vibe" / "skills").glob("*.md")) == sorted(
        nom for nom, conf in gc.SKILLS_VIBE.items() if conf["mode"] == "gabarit"
    )
    for p in (RACINE / "vibe" / "skills").rglob("*.md"):
        assert "{{" not in _lire(p), p


# --- Critères 6 et 7 : CI et README -----------------------------------------------------------


def test_ci_verifie_les_deux_cibles():
    ci = _lire(RACINE / ".github" / "workflows" / "ci.yml")
    assert "      - name: Vérifier les cibles générées (Antigravity, Vibe)\n" in ci
    assert "        run: uv run --no-project python scripts/generer_cibles.py --verifier\n" in ci


def test_readme_section_cibles_generees():
    lignes = _lire(RACINE / "README.fr.md").splitlines()
    debut = lignes.index("## Cibles générées")
    fin = next(i for i in range(debut + 1, len(lignes)) if lignes[i].startswith("## "))
    section = "\n".join(lignes[debut:fin])
    assert "| Cible | Source | Commande |" in section
    for attendu in ("`plugins/antigravity/`", "`vibe/skills/`", "`sources/vibe/skills/<nom>.md`", "--verifier"):
        assert attendu in section, attendu
    assert "modifier la source, jamais la copie" in section.lower()


# --- 0.30.0 story 3 : vibe-agents/*.toml générés depuis agents/*.md ---------------------------

AGENTS_VIBE = ["dev-story-fort", "dev-story", "lookup", "reviewer", "second-avis"]  # ordre de tri des fichiers


def test_agents_vibe_du_depot_synchronises_et_en_lf(tmp_path):
    assert gc.verifier_vibe_agents(gc.CIBLE_VIBE_AGENTS) == []
    cible = tmp_path / "vibe-agents"
    assert gc.generer_vibe_agents(cible) == [f"{nom}.toml" for nom in AGENTS_VIBE]
    for nom in AGENTS_VIBE:
        assert b"\r\n" not in (cible / f"{nom}.toml").read_bytes(), nom
        assert _lire(cible / f"{nom}.toml") == _lire(RACINE / "vibe-agents" / f"{nom}.toml"), nom
    assert gc.generer_vibe_agents(cible) == []


def test_ligne_modifiee_dans_reviewer_et_dev_story_arrive_dans_les_toml(arbre):
    for nom, ligne in (("reviewer", "- Ne fusionne pas."), ("dev-story", "- Lis seulement les extraits utiles")):
        source = arbre / "agents" / f"{nom}.md"
        texte = _lire(source)
        assert ligne in texte
        source.write_text(texte.replace(ligne, ligne + " NOUVEAU", 1), encoding="utf-8")
    attendus = gc.fichiers_vibe_agents()
    assert "- Ne fusionne pas. NOUVEAU\n" in attendus["reviewer.toml"]
    assert "NOUVEAU" not in attendus["lookup.toml"]
    for nom in ("dev-story", "dev-story-fort"):
        assert "- Lis seulement les extraits utiles NOUVEAU" in attendus[f"{nom}.toml"], nom
    assert "instructions" in attendus["dev-story-fort.toml"]
    assert attendus["dev-story-fort.toml"].split("instructions", 1)[1] == attendus["dev-story.toml"].split("instructions", 1)[1]


@pytest.mark.parametrize(
    ("nom", "ancien"),
    [(nom, ancien) for nom, paires in sorted(gc.REMPLACEMENTS_AGENTS_VIBE.items()) for ancien, _ in paires],
)
def test_remplacement_agent_vibe_sans_effet_nomme_l_agent(arbre, nom, ancien):
    source = arbre / "agents" / f"{gc.AGENTS_VIBE[nom].get('source', nom)}.md"
    texte = _lire(source)
    assert ancien in texte
    source.write_text(texte.replace(ancien, "Formulation reformulée", 1), encoding="utf-8")
    with pytest.raises(RuntimeError, match=rf"agent Vibe {nom} \(agents/.*\.md\) : formulation absente.*{re.escape(ancien)}"):
        gc._generer_agent_vibe(nom)  # dev-story-fort partage sa source : fichiers_vibe_agents nommerait dev-story
    with pytest.raises(RuntimeError, match="formulation absente"):
        gc.fichiers_vibe_agents()


def test_octet_modifie_dans_lookup_toml_signale_different(tmp_path, monkeypatch, capsys):
    cible = tmp_path / "vibe-agents"
    shutil.copytree(RACINE / "vibe-agents", cible)
    fichier = cible / "lookup.toml"
    fichier.write_bytes(fichier.read_bytes().replace(b"Tu r", b"Tu R", 1))
    assert gc.verifier_vibe_agents(cible) == ["vibe-agents/lookup.toml (différent)"]
    monkeypatch.setattr(gc, "CIBLE_VIBE_AGENTS", cible)
    assert gc.main(["--verifier"]) == 1
    err = capsys.readouterr().err
    assert "  - vibe-agents/lookup.toml (différent)\n" in err
    assert "vibe/skills" not in err and "plugins/antigravity/" not in err


def test_agent_vibe_absent_ou_inattendu(tmp_path):
    cible = tmp_path / "vibe-agents"
    shutil.copytree(RACINE / "vibe-agents", cible)
    (cible / "second-avis.toml").unlink()
    (cible / "autre.toml").write_text("x = 1\n", encoding="utf-8")
    assert gc.verifier_vibe_agents(cible) == ["vibe-agents/second-avis.toml (absent)", "vibe-agents/autre.toml (inattendu)"]
    assert gc.generer_vibe_agents(cible) == ["second-avis.toml", "-autre.toml"]
    assert gc.verifier_vibe_agents(cible) == []
