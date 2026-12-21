# Reprise story 4.2 (pause avant redémarrage)

Fait : `mesurer_couts.py --appels` (lire_manifestes, cout_par_story, section_par_story, main_appels, option parser) ;
`tests/test_mesurer_appels.py` (14 tests, VERTS au dernier lancement) ; ajouts au contrat pris en compte : `incident` non nul
ou `code` != 0 (dont 64 usage) compte comme incident, une fois par appel ; `incidents` (liste), `duree_s`, `arbre_sale` ignorés.

Reste : 
- docs/mesurer-couts.md : section « Plusieurs harnais par story » (avant « Export OTLP ») ;
- CHANGELOG.md : paragraphe « Pilote multi-harnais (spec 0.34.0) » dans l'entrée 0.40.0 existante ;
- `uvx ruff@0.17.7 check .` ; tests ciblés : test_mesurer_vibe, test_mesurer_antigravity, test_mesurer_agent, puis autres mesurer/mesure ;
- `uv run --no-project python scripts/generer_cibles.py --verifier` ;
- commit final `feat(mesurer): --appels, coût par story tous harnais (story 4.2)` ; supprimer ce fichier.
Lancer les tests avec : `uv run --no-project --with pytest python -m pytest -q --tb=short ...`
Choix d'interprétation : mode autonome (--appels seul) ; repli = cwd égal ou sous-dossier du worktree ; copilot compté à coût 0 avec signalement.
