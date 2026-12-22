"""Vitrine (story 1.3) : page autonome, chiffres retrouvés dans le README, workflow Pages épinglé."""

from __future__ import annotations

import json
import re
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
PAGE = (RACINE / "site" / "index.html").read_text(encoding="utf-8")
README = (RACINE / "README.md").read_text(encoding="utf-8")
WORKFLOW = (RACINE / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")


def _texte(html: str) -> str:
    html = re.sub(r"<style.*?</style>", " ", html, flags=re.DOTALL)
    return re.sub(r"<[^>]+>", " ", html)


_NOMBRE = r"(?<![\w.,])\d+(?:[.,]\d+)*"


def _nombres(texte: str) -> set[str]:
    return set(re.findall(_NOMBRE, texte))


def _chiffres_avec_unite(texte: str) -> set[str]:
    """Nombres complets suivis de leur unité ($, %, k, times) ou précédés de $, forme normalisée."""
    apres = re.findall("(" + _NOMBRE + r")\s*(\$|%|k\b|times\b)", texte)
    avant = re.findall(r"\$(\d+(?:[.,]\d+)*)(?![\w.,]*\d)", texte)
    return {f"{n} {u}" for n, u in apres} | {f"{n} $" for n in avant}


def _dans(chiffre: str, texte: str) -> bool:
    n, u = chiffre.split(" ")
    if u == "$":
        motif = rf"(?<![\w.,]){re.escape(n)}\s*\$|\${re.escape(n)}(?![\d.,]*\d)"
    else:
        motif = rf"(?<![\w.,]){re.escape(n)}\s*{re.escape(u)}"
    return re.search(motif, texte) is not None


def test_page_sans_ressource_externe():
    assert "<script" not in PAGE
    assert "@import" not in PAGE
    assert "url(" not in PAGE
    assert "<img" not in PAGE and "<iframe" not in PAGE
    for balise in re.findall(r"<[^>]+>", PAGE):
        if balise.startswith("<link"):
            # seul le lien canonique est permis : ce n'est pas une ressource chargée
            assert 'rel="canonical"' in balise, balise
        assert not re.search(r"\bsrc=", balise), balise
    # aucune autre feuille de style que le bloc intégré
    assert "stylesheet" not in PAGE


def test_chiffres_de_la_page_dans_le_readme():
    page = _texte(PAGE)
    nombres = _nombres(page)
    attendus = {"4", "5", "16.57", "2.36", "36", "47", "28", "30", "78", "86", "80", "0.31", "0.36", "8.4", "109", "1,850"}
    assert attendus <= nombres, attendus - nombres
    # nombre complet borné, jamais une sous-chaîne (« 4 » ne doit pas passer grâce à « 47 »)
    manquants = nombres - _nombres(README)
    assert not manquants, manquants
    chiffres = _chiffres_avec_unite(page)
    assert {"16.57 $", "2.36 $", "4 $", "47 %", "30 %", "86 %", "80 %", "0.36 $", "8.4 k", "1,850 $"} <= chiffres, chiffres
    sans_source = {c for c in chiffres if not _dans(c, README)}
    assert not sans_source, sans_source


def test_controle_des_chiffres_borne():
    assert _nombres("36 to 47 %") == {"36", "47"}
    assert not _dans("4 %", "36 to 47 %")
    assert _dans("4 $", "about $4 per story")
    assert not _dans("4 $", "about $47 per story")
    assert _chiffres_avec_unite("from $16.57 to about $4, and 2.36 $") == {"16.57 $", "4 $", "2.36 $"}


def test_accroche_du_readme_liee_aux_sources():
    mesures = (RACINE / "docs" / "mesures.md").read_text(encoding="utf-8").splitlines()
    genese = (RACINE / "docs" / "genese.md").read_text(encoding="utf-8").splitlines()
    fichiers = {"mesures": mesures, "genese": genese}
    accroche = README.split("\n\n## ", 1)[0]
    liens = re.findall(r"docs/(mesures|genese)\.md\?plain=1#L(\d+)", accroche)
    assert sorted(set(liens)) == [("genese", "23"), ("mesures", "12"), ("mesures", "14"), ("mesures", "15"), ("mesures", "26"), ("mesures", "54"), ("mesures", "85"), ("mesures", "86"), ("mesures", "87"), ("mesures", "89"), ("mesures", "96"), ("mesures", "97")]
    ligne = {(f, int(n)): fichiers[f][int(n) - 1] for f, n in liens}
    # chaque borne de « 4 à 5 fois » a sa ligne : 4 fois (nuit, orchestration comprise), 5 fois (kit 0.1 contre l'ancien setup)
    assert re.search(r"\b4 fois moins\b", ligne[("mesures", 26)]) and "orchestration" in ligne[("mesures", 26)]
    assert re.search(r"\b5 fois moindre\b", ligne[("mesures", 54)])
    assert "[4 times](docs/mesures.md?plain=1#L26)" in accroche and "[5 times](docs/mesures.md?plain=1#L54)" in accroche
    for nombre in ("16,57", "4 $", "2,36"):
        assert nombre in ligne[("genese", 23)], nombre
    assert re.search(r"\b47 %.*\b36 %", ligne[("mesures", 12)])
    assert re.search(r"\+28 %.*\+30 %", ligne[("mesures", 14)])
    assert re.search(r"\b78 %.*\b86 %", ligne[("mesures", 15)])


def test_workflow_pages_ne_publie_que_site():
    assert re.findall(r"^\s+path:\s*(\S+)", WORKFLOW, flags=re.MULTILINE) == ["site"]
    assert 'paths:\n      - "site/**"' in WORKFLOW
    assert "workflow_dispatch" in WORKFLOW
    assert "branches: [master]" in WORKFLOW
    assert "contents: read" in WORKFLOW and "pages: write" in WORKFLOW and "id-token: write" in WORKFLOW
    assert "concurrency:" in WORKFLOW
    assert "docs" not in re.findall(r"path:\s*(\S+)", WORKFLOW)


def test_workflow_actions_epinglees_par_sha():
    usages = re.findall(r"uses:\s*(\S+)", WORKFLOW)
    assert {u.split("@")[0] for u in usages} >= {"actions/upload-pages-artifact", "actions/deploy-pages"}
    for u in usages:
        assert re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", u), u
    for ligne in WORKFLOW.splitlines():
        if "uses:" in ligne:
            assert re.search(r"# v\d", ligne), ligne


def test_readmes_se_renvoient_l_un_a_l_autre():
    fr = (RACINE / "README.fr.md").read_text(encoding="utf-8")
    assert README.splitlines()[0] == "[Version française](README.fr.md)"
    assert fr.splitlines()[0] == "[English version](README.md)"


def test_vitrine_anglaise_gardee():
    assert re.search(r"^## Start in 3 commands$", README, flags=re.MULTILINE)
    assert "/plugin install agent-cost-kit@agent-cost-kit" in README
    for doc in ("docs/installation.md", "docs/mesures.md", "docs/genese.md"):
        assert f"]({doc})" in README, doc
    for cible in re.findall(r"\]\(([^)#?<]+?)(?:[#?][^)]*)?\)", README):
        if not cible.startswith("http"):
            assert (RACINE / cible).exists(), cible


def test_version_identique_partout():
    """Une seule version : manifeste Claude Code, manifestes Vibe et Antigravity, pyproject, tête du
    CHANGELOG (hors « Non publié ») et commande uvx des deux README."""
    version = json.loads((RACINE / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    assert re.fullmatch(r"\d+\.\d+\.\d+", version)
    for rel in ("vibe/plugin.json", "plugins/antigravity/plugin.json"):
        assert json.loads((RACINE / rel).read_text(encoding="utf-8"))["version"] == version, rel
    assert re.search(rf'^version = "{re.escape(version)}"$', (RACINE / "pyproject.toml").read_text(encoding="utf-8"), re.MULTILINE)
    entrees = [x for x in (RACINE / "CHANGELOG.md").read_text(encoding="utf-8").splitlines() if x.startswith("- **")]
    publiees = entrees[1:] if entrees[0].startswith("- **Non publié**") else entrees  # une seule, en tête
    assert publiees[0].startswith(f"- **{version}**")
    for texte in (README, (RACINE / "README.fr.md").read_text(encoding="utf-8")):
        assert f"agent-cost-kit@v{version} " in texte and f"(version {version})" in texte


def test_fichiers_du_site():
    assert "https://aliquanto3.github.io/agent-cost-kit/" in (RACINE / "site" / "sitemap.xml").read_text(encoding="utf-8")
    assert "Sitemap: https://aliquanto3.github.io/agent-cost-kit/sitemap.xml" in (RACINE / "site" / "robots.txt").read_text(encoding="utf-8")
    assert (RACINE / "site" / "llms.txt").read_text(encoding="utf-8").startswith("# agent-cost-kit")
