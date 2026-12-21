"""Story 3.2 (0.39.0) : la consigne de quota du run autonome et l'exception de `quota.json` dans REVIEW.md."""

from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent


def test_run_autonome_porte_la_consigne_de_quota_avec_ses_trois_cas():
    texte = (RACINE / "modeles" / "run-autonome.md").read_text(encoding="utf-8")
    regle = texte[texte.index("- Quota : avant de lancer une story") :].split("\n- Suite complète", 1)[0]
    assert "~/.claude/cost-kit/quota.json" in regle
    # 1. rouge valable jusqu'à la remise, quel que soit l'âge du fichier
    assert "fenêtre rouge dont la `remise` n'est pas passée" in regle
    assert "quel que soit l'âge du fichier" in regle
    assert "blocked · quota <genre> <pct> %, remise <heure>" in regle
    # rouge sans remise (`remise` null) : bloquant aussi tant que le fichier est frais (revue 3.2)
    assert "Rouge sans remise" in regle
    assert "blocked · quota <genre> <pct> %, remise inconnue" in regle
    # jaune sans épuisement estimé : on lance
    assert "`epuisement` null (pas d'épuisement estimé avant la remise) : lancer" in regle
    # 2. jaune de moins de 10 min : lancer si l'épuisement laisse 50 min
    assert "fenêtre jaune, fichier de moins de 10 min" in regle
    assert "50 min" in regle
    # 3. inconnu ou sain : on lance comme avant
    assert "quota inconnu ou sain, lancer comme avant" in regle


def test_review_nomme_l_exception_de_quota_json():
    texte = (RACINE / "REVIEW.md").read_text(encoding="utf-8")
    section = texte[texte.index("## 4. Concurrence et état partagé") : texte.index("## 5.")]
    assert "~/.claude/cost-kit/quota.json" in section
    assert "relit une fois après 2 s" in section
    assert "sans renommage" in section
