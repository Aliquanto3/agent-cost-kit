"""0.28.0 story 7 : cohérence documentaire du lot Vibe (installation, README, bancs, CHANGELOG)."""

from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent

SKILLS = [
    "cost-kit-install-vibe",
    "mesurer-couts",
    "avancement-run",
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
    texte = lire("README.md")
    for skill in SKILLS:
        assert skill in texte, f"skill {skill} absente du README"
    assert "docs/installation.md#mistral-vibe" in texte, "renvoi à docs/installation.md#mistral-vibe absent du README"
    assert "docs/banc-vibe.md" in texte, "renvoi à docs/banc-vibe.md absent du README"


def test_changelog_entree_0280_plugin_natf_et_banc_en_preparation():
    texte = lire("CHANGELOG.md")
    # La version 0.28.0 reste « en préparation » : la décision de version est
    # réservée à Anaël (spec 0.28.0, hors périmètre), et le test de cohérence de
    # version (`test_v024_skills_et_review.py::test_version`) exige que la
    # version en tête du CHANGELOG soit celle de `.claude-plugin/plugin.json`.
    assert "**0.28.0 — en préparation, non publiée**" in texte, "entrée 0.28.0 absente de CHANGELOG.md"
    entree = texte.split("**0.28.0 — en préparation, non publiée**", 1)[1].split("- **0.27.0**", 1)[0].lower()
    assert "plugin natif" in entree, "le plugin natif n'est pas mentionné dans l'entrée 0.28.0"
    assert "banc" in entree and "aucun run joué" in entree, \
        "le banc en préparation (aucun run joué) n'est pas mentionné dans l'entrée 0.28.0"


def test_bancs_readme_renvoie_au_banc_vibe():
    texte = lire("bancs/README.md")
    assert "docs/banc-vibe.md" in texte, "bancs/README.md ne renvoie pas à docs/banc-vibe.md"
