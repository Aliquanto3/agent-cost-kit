"""0.28.0 story 7 : cohérence documentaire du lot Vibe (installation, README, bancs, CHANGELOG)."""

from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent

SKILLS = [
    "cost-kit-install-vibe",
    "mesurer-couts",
    "avancement-run",
    "bilan-tokens",
    "orienter",
    "audit-derive",
    "file-prs",
    "relancer-run",
    "menage-run",
]


def lire(relatif: str) -> str:
    doc = RACINE / relatif
    assert doc.is_file(), f"{relatif} absent"
    return doc.read_text(encoding="utf-8").replace("\r\n", "\n")


def test_installation_section_vibe_cite_installateur_et_chemins():
    texte = lire("docs/installation.md")
    assert "## Mistral Vibe" in texte, "section '## Mistral Vibe' absente de docs/installation.md"
    section = texte.split("## Mistral Vibe", 1)[1]
    assert "installer_vibe.py" in section, "installer_vibe.py non cité dans la section Vibe"
    assert "chemins.toml" in section, "chemins.toml non cité dans la section Vibe"


def test_readme_nomme_les_huit_skills_et_renvoie_au_banc():
    # Le README français (README.fr.md) porte le détail Vibe ; README.md est la vitrine anglaise.
    texte = lire("README.fr.md")
    for skill in SKILLS:
        assert skill in texte, f"skill {skill} absente du README"
    assert "docs/installation.md#mistral-vibe" in texte, "renvoi à docs/installation.md#mistral-vibe absent du README"
    assert "docs/banc-vibe.md" in texte, "renvoi à docs/banc-vibe.md absent du README"


def test_changelog_entree_0280_publiee_avec_run_pilote():
    texte = lire("CHANGELOG.md")
    assert "- **0.28.0** (2026-12-12)" in texte, "entrée 0.28.0 datée absente de CHANGELOG.md"
    entree = texte.split("- **0.28.0** (2026-12-12)", 1)[1].split("- **0.27.0**", 1)[0]
    for etat in ("en préparation", "non publiée", "en draft", "aucun run joué"):
        assert etat not in entree.lower(), f"l'entrée 0.28.0 dit encore « {etat} »"
    assert "plugin natif" in entree.lower(), "le plugin natif n'est pas mentionné dans l'entrée 0.28.0"
    assert "banc" in entree.lower() and "sept cellules" in entree, "l'état du banc n'est pas dans l'entrée 0.28.0"
    for pr in ("#72", "#73", "#74", "#75"):
        assert pr in entree, f"{pr} absente de l'entrée 0.28.0"
    assert "run pilote" in entree.lower()


def test_bancs_readme_renvoie_au_banc_vibe():
    texte = lire("bancs/README.md")
    assert "docs/banc-vibe.md" in texte, "bancs/README.md ne renvoie pas à docs/banc-vibe.md"


def bloc_table(lignes: list[str], debut: int) -> list[str]:
    """Rangées contiguës d'un tableau GFM à partir de l'indice `debut` (en-tête compris)."""
    assert lignes[debut].startswith("|"), f"ligne {debut + 1} : pas une rangée de tableau"
    fin = debut
    while fin < len(lignes) and lignes[fin].startswith("|"):
        fin += 1
    return lignes[debut:fin]


def test_tableau_skills_installation_sans_ligne_vide():
    # Garde-fou revue passe 1 : une ligne vide entre l'en-tête, le séparateur ou
    # les rangées casse le tableau en GFM (les rangées rendent en texte à barres).
    lignes = lire("docs/installation.md").splitlines()
    i = lignes.index("| Skill | Rôle |")
    bloc = bloc_table(lignes, i)
    assert len(bloc) == 11, f"tableau des skills cassé ou incomplet : {len(bloc)} lignes au lieu de 11 (en-tête + séparateur + 9 skills)"
    for skill in SKILLS:
        assert any(skill in rangee for rangee in bloc), f"{skill} sorti du tableau des skills"


def test_lignes_vibe_du_readme_dans_le_tableau_existant():
    # Garde-fou revue passe 1 : les rangées Vibe du README doivent faire partie du
    # tableau « Ce que vous obtenez », pas être insérées hors tableau par une ligne vide.
    lignes = lire("README.fr.md").splitlines()
    i = lignes.index("| Quoi | Pour quoi faire |")
    bloc = bloc_table(lignes, i)
    assert len(bloc) == 17, f"tableau « Ce que vous obtenez » cassé : {len(bloc)} lignes au lieu de 17 (en-tête + séparateur + 15 rangées)"
    for marqueur in ("| 5 agents Mistral Vibe", "| 9 skills du plugin Vibe"):
        assert any(l.startswith(marqueur) for l in bloc), f"{marqueur!r} sorti du tableau du README"


def test_ligne_banc_vibe_dans_le_tableau_de_bancs_readme():
    # Garde-fou revue passe 1 : la rangée 10 de bancs/README.md doit suivre la
    # rangée 9 sans ligne vide, sinon elle rend hors du tableau des 10 questions.
    lignes = lire("bancs/README.md").splitlines()
    i = lignes.index("| # | Question | Banc | Coût | Décision qui en dépend |")
    bloc = bloc_table(lignes, i)
    assert len(bloc) == 13, f"tableau des bancs cassé : {len(bloc)} lignes au lieu de 13 (en-tête + séparateur + 11 questions)"
    assert any(l.startswith("| 10 |") for l in bloc), "la question 10 (banc Vibe) est sortie du tableau"


def test_modele_run_autonome_politique_headless():
    texte = lire("modeles/run-autonome.md")
    section = texte.split("## Spécificités Mistral Vibe", 1)[1].split("\n## ", 1)[0]
    for terme in ("--auto-approve", "--max-price", "--time-limit", "AGENT_COST_KIT_HOME", "clone dédié"):
        assert terme in section, f"{terme} absent de la section Vibe de run-autonome.md"
    assert "ne fusionne pas" in section, "l'interdiction de fusionner est absente"
    assert "gh pr merge" in section and "--a-sec" in section, "fusion non explicitement interdite"
    blocs = section.split("```")[1::2]
    assert len(blocs) == 2, "lancement attendu en Git Bash et en PowerShell"
    for bloc in blocs:
        commande = next(l for l in bloc.splitlines() if " vibe " in l)
        for option in ("--auto-approve", "--max-price 15", "--time-limit", "AGENT_COST_KIT_HOME"):
            assert option in commande, f"{option} absent de la commande de lancement"
        assert "fetch origin" in bloc and "origin/master" in bloc
        assert " -p " not in commande, "-p redondant avec --prompt-file"
    assert "$env:AGENT_COST_KIT_HOME" in blocs[1]
    assert "run pilote headless" in section and "Pour ce run seulement" in section, "interdiction de fusionner non bornée au run pilote"
