# REVIEW.md

Points que le relecteur (humain ou agent) vérifie à chaque story d'agent-cost-kit. Modèle : `modeles/REVIEW.md`.

## 1. Invariants non négociables

- Scripts `scripts/*.py` : bibliothèque standard seulement, lancés par `uv run --no-project`. Minimum Python 3.10 (`timezone.utc`, pas de `datetime.UTC`), sauf `scripts/installer_vibe.py` qui exige 3.11+ (`tomllib`). La CI ne joue que Python 3.13 : la compatibilité 3.10 n'est pas testée, elle se vérifie à la relecture.
- Sorties figées : une story qui ne vise pas une sortie Markdown ne la change pas (`tests/fixtures/avancement-attendu/`, sorties de `mesurer_couts`, `bilan_tokens`). Le JSON gagne des clés, n'en retire ni n'en renomme aucune.
- Mods (`plugins/*`) : aucun appel de modèle, aucun appel réseau, rien ajouté au prompt ; tout hook enveloppé pour ne jamais faire échouer la session.
- Compatibilité Claude Code : un mod charge sous la version de la CI la plus ancienne (`plugins.yml`) ; une API absente de cette version est testée par présence (`$.ui.notify ?`), jamais nommée en dur dans un `on(...)` qui ferait échouer le chargement.
- Paquet `agent-cost-kit` (`pyproject.toml`, essai par `uvx`) : sa version égale celle de `.claude-plugin/plugin.json` (`tests/test_uvx_paquet.py`) ; les modules embarqués sont listés explicitement (`mesurer_couts`, `mesure_codex`, `mesure_copilot`, `mesure_kilo`, `mesure_opencode`, `stats_kit`, `retention`) : un nouvel `import` de `mesurer_couts` vers un autre script l'ajoute à la liste ; `tarifs.json` reste une source unique (`plugins/couts-session/donnees/`), copiée dans la roue, jamais dupliquée dans le dépôt.
- Confidentialité : aucune adresse, jeton ni chemin personnel dans les fixtures, docs ou sorties publiées.
- Export OTLP (`scripts/export_otlp.py`, script du dépôt hors paquet `uvx`) : aucun envoi sans destination explicite (`--endpoint` ou `AGENT_COST_KIT_OTLP_ENDPOINT`, jamais `OTEL_EXPORTER_OTLP_*`) ; aucun proxy ni redirection implicite (`ProxyHandler({})`, redirections refusées) ; aucune description, chemin, type d'agent ou modèle non reconnu en clair sans `--avec-noms` ; ni en-têtes, ni URL complète, ni corps de réponse affichés.

## 2. Points d'accroche partagés

| Quand on ajoute… | Penser aussi à… |
|---|---|
| une version | `.claude-plugin/plugin.json`, `pyproject.toml`, manifestes Vibe et Antigravity, `CHANGELOG.md` (FR), README (FR et EN, dont la commande `uvx` épinglée sur le tag) |
| une version de Claude Code en CI | `plugins.yml` (matrice des mods) et `ci.yml` (validation du kit), chaque mod validé sous chaque version |
| un mod | `plugins/<mod>/.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, `docs/<mod>.md`, README (tableau et installation), `plugins.yml` |
| une clé JSON d'`avancement_run` | commande `commands/avancement-run.md`, `docs/avancement-run.md`, consommateurs (mod `suivi-run`) |
| un agent Vibe | modifier `agents/*.md` (ou `AGENTS_VIBE` / `REMPLACEMENTS_AGENTS_VIBE` du générateur), puis `uv run --no-project python scripts/generer_cibles.py` ; jamais `vibe-agents/*.toml` à la main |
| un skill ou un agent | README, `cost-kit-install`, tests `tests/test_v0*_*.py` qui listent skills et agents |

## 3. Tests exclus de la boucle rapide

- Python : `uv run --no-project --with pytest python -m pytest -q --tb=short` (suite complète avant intégration ; ciblé pendant le travail).
- Lint : `uvx ruff@0.17.7 check .` (règles ciblées dans `ruff.toml`, porte de CI ; garder la version alignée avec `.github/workflows/ci.yml`).
- Mods : `claude plugin validate plugins/<mod> --strict` et `CLAUDE_CODE_ENABLE_FUNCTION_HOOKS=1 claude plugin test plugins/<mod>`, sous la version de la CI et la version locale.
- Quand un parser d'`avancement_run` change : `git grep` de la fonction dans `tests/`, relancer les tests de fixtures (`avancement`, `avancement-sprints`, `avancement-hors-epics`).

## 4. Concurrence et état partagé

- Mods : état de module et `$.store` modifiés hors rendu ; rendu pur ; `$.ui.invalidate` après changement, jamais dans le rendu.
- Processus lancés par un mod : délai borné, un seul en vol à la fois, résultat ignoré s'il arrive après un changement de projet.
- Fichier écrit par un script et lu par un autre processus (mod, hook) : écriture atomique (temporaire puis `os.replace`) ; les sorties existantes (`write_text` direct) ne sont pas concernées.
- Exception : `~/.claude/cost-kit/quota.json`, écrit par le mod `suivi-run` (`$.fs.write`, sans renommage possible dans `$.fs`). Moins de 1 Kio, un seul `write`. Le lecteur (l'orchestrateur, `modeles/run-autonome.md`) relit une fois après 2 s un JSON illisible, puis tient le quota pour inconnu. Il ne contient ni identifiant de session, ni chemin, ni coût.

## 5. Hygiène des tests

- Zéro mock de modules internes : on les exécute. Ne doubler que le système de fichiers hors du dépôt, l'horloge, `$.process.run` et les API de Claude Code.
- Fichiers : `tmp_path` réel. Valeurs attendues écrites en dur, pas recalculées par la formule du code.
- Banc à plusieurs bras : le modèle et l'effort servis se vérifient dans la transcription, jamais dans la commande seule.
