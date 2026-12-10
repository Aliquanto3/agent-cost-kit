# REVIEW.md

Points que le relecteur (humain ou agent) vérifie à chaque story d'agent-cost-kit. Modèle : `modeles/REVIEW.md`.

## 1. Invariants non négociables

- Scripts `scripts/*.py` : bibliothèque standard seulement, Python 3.10 compatible (`timezone.utc`, pas de `datetime.UTC`), lancés par `uv run --no-project`.
- Sorties figées : une story qui ne vise pas une sortie Markdown ne la change pas (`tests/fixtures/avancement-attendu/`, sorties de `mesurer_couts`, `bilan_tokens`). Le JSON gagne des clés, n'en retire ni n'en renomme aucune.
- Mods (`plugins/*`) : aucun appel de modèle, aucun appel réseau, rien ajouté au prompt ; tout hook enveloppé pour ne jamais faire échouer la session.
- Compatibilité Claude Code : un mod charge sous la version de la CI la plus ancienne (`plugins.yml`) ; une API absente de cette version est testée par présence (`$.ui.notify ?`), jamais nommée en dur dans un `on(...)` qui ferait échouer le chargement.
- Confidentialité : aucune adresse, jeton ni chemin personnel dans les fixtures, docs ou sorties publiées.

## 2. Points d'accroche partagés

| Quand on ajoute… | Penser aussi à… |
|---|---|
| une version | `.claude-plugin/plugin.json`, `CHANGELOG.md` (FR), README (FR et EN) |
| un mod | `plugins/<mod>/.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, `docs/<mod>.md`, README (tableau et installation), `plugins.yml` |
| une clé JSON d'`avancement_run` | skill `avancement-run`, `docs/avancement-run.md`, consommateurs (mod `suivi-run`) |
| un skill ou un agent | README, `cost-kit-install`, tests `tests/test_v0*_*.py` qui listent skills et agents |

## 3. Tests exclus de la boucle rapide

- Python : `uv run --no-project --with pytest python -m pytest -q --tb=short` (suite complète avant intégration ; ciblé pendant le travail).
- Mods : `claude plugin validate plugins/<mod> --strict` et `CLAUDE_CODE_ENABLE_FUNCTION_HOOKS=1 claude plugin test plugins/<mod>`, sous la version de la CI et la version locale.
- Quand un parser d'`avancement_run` change : `git grep` de la fonction dans `tests/`, relancer les tests de fixtures (`avancement`, `avancement-sprints`, `avancement-hors-epics`).

## 4. Concurrence et état partagé

- Mods : état de module et `$.store` modifiés hors rendu ; rendu pur ; `$.ui.invalidate` après changement, jamais dans le rendu.
- Processus lancés par un mod : délai borné, un seul en vol à la fois, résultat ignoré s'il arrive après un changement de projet.
- Fichiers écrits par les scripts : écriture atomique (temporaire puis remplacement).

## 5. Hygiène des tests

- Zéro mock de modules internes : on les exécute. Ne doubler que le système de fichiers hors du dépôt, l'horloge, `$.process.run` et les API de Claude Code.
- Fichiers : `tmp_path` réel. Valeurs attendues écrites en dur, pas recalculées par la formule du code.
