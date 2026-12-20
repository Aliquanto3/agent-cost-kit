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


def _nombres(texte: str) -> set[str]:
    return {m.rstrip(".,") for m in re.findall(r"\d[\d.,]*", texte)}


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
    nombres = _nombres(_texte(PAGE))
    attendus = {"4", "5", "16.57", "2.36", "36", "47", "28", "30", "78", "86", "80", "0.31", "0.36", "8.4", "109", "1,850"}
    assert attendus <= nombres, attendus - nombres
    manquants = {n for n in nombres if n not in README}
    assert not manquants, manquants


def test_accroche_du_readme_liee_aux_sources():
    mesures = (RACINE / "docs" / "mesures.md").read_text(encoding="utf-8").splitlines()
    genese = (RACINE / "docs" / "genese.md").read_text(encoding="utf-8").splitlines()
    fichiers = {"mesures": mesures, "genese": genese}
    liens = re.findall(r"docs/(mesures|genese)\.md\?plain=1#L(\d+)", README)
    assert len(liens) >= 5
    ligne = {(f, int(n)): fichiers[f][int(n) - 1] for f, n in liens}
    assert "36" in ligne[("mesures", 12)] and "47" in ligne[("mesures", 12)]
    assert "28" in ligne[("mesures", 14)] and "30" in ligne[("mesures", 14)]
    assert "16,57" in ligne[("genese", 23)] and "2,36" in ligne[("genese", 23)]
    assert "16,57" in ligne[("mesures", 26)] and "2,36" in ligne[("mesures", 26)]
    assert "78" in ligne[("mesures", 15)] and "86" in ligne[("mesures", 15)]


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


def test_version_0_35_0_partout():
    version = json.loads((RACINE / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    assert version == "0.35.0"
    assert (RACINE / "CHANGELOG.md").read_text(encoding="utf-8").splitlines()[2].startswith("- **0.35.0**")
    assert "0.35.0" in README and "0.35.0" in (RACINE / "README.fr.md").read_text(encoding="utf-8")


def test_fichiers_du_site():
    assert "https://aliquanto3.github.io/agent-cost-kit/" in (RACINE / "site" / "sitemap.xml").read_text(encoding="utf-8")
    assert "Sitemap: https://aliquanto3.github.io/agent-cost-kit/sitemap.xml" in (RACINE / "site" / "robots.txt").read_text(encoding="utf-8")
    assert (RACINE / "site" / "llms.txt").read_text(encoding="utf-8").startswith("# agent-cost-kit")
