# Banc léger de calibration Vibe (0.28.0, story 5)

Protocole de calibration de la grille modèle×effort de Vibe. Aucun run n'est lancé ici : le CLI `vibe` est absent du PATH sur ce poste (même motif que le `pytest.skip` de `tests/test_installer_vibe.py`) ; les runs se jouent sur le poste d'Anaël, après accord sur le devis.

## Objet et limites

- Caler la grille provisoire modèle×effort de la 0.28.0 (`docs/spec-0.28.0-vibe.md`, « Grille provisoire »), par quatre duels, un par rôle.
- 3 à 4 stories du corpus, un seul auteur de corpus, pas d'intervalle de confiance : la sortie est marquée « indications, pas preuves ».
- Le banc reclasse la grille en réécrivant les alias de `config.toml` ; il ne touche jamais aux fichiers agents.

## Corpus

4 stories de `bancs/corpus.json`, 12 fiches de `bancs/verite-terrain.json` au total, deux dépôts, specs de 55 à 107 lignes :

| Story | Dépôt | Base | Fiches | Pourquoi |
|---|---|---|---|---|
| `usine-6-11` | usine-migration-jira-demo | `962ff545` | f01–f03 | 3 fiches, spec courte (57 l.) |
| `usine-6-12` | usine-migration-jira-demo | `962ff545` | f04–f08 | 5 fiches, le plus gros oracle reviewer |
| `usine-6-13` | usine-migration-jira-demo | `962ff545` | f09–f10 | 2 fiches, thème observabilité |
| `frugal-9-3` | frugal-ai-workbench | `7001b34` | f11–f12 | 2 fiches, second dépôt, spec longue (107 l.) |

Écartées : `frugal-9-1` (aucune fiche) et `frugal-9-4` (1 fiche, 122 l.) pour alléger le banc.

Rejeu sous Vibe : clone jetable sans remote du dépôt concerné, checkout de la `base`, puis spawn avec le chemin absolu du worktree passé dans le prompt, en headless `vibe -p --trust --add-dir <worktree>`.

## Quatre duels

Un duel par rôle, une passe de chaîne complète (orchestrateur + `dev-story` + `second-avis` + `reviewer` + `lookup`) par candidate et par story, même corpus. Seul l'alias du rôle testé change ; le reste de la chaîne reste sur la grille courante. Le résultat ne change que l'alias de `config.toml` (`GRILLE` de `scripts/installer_vibe.py`), jamais les TOML des agents.

| Duel | Rôle | Titulaire | Candidate | Mesuré |
|---|---|---|---|---|
| 1 | `dev-story` | mistral-large-4-0 / medium (`cost-kit-dev`) | zai-glm-5-3 / high | oracles de la story, reprises, coût par story |
| 2 | `reviewer` | mistral-large-4-0 / high (`cost-kit-review`) | zai-glm-5-3 / max | constats Important trouvés par story, coût par story |
| 3 | `second-avis` | zai-glm-5-3-flash / high (`cost-kit-avis`) | deepseek-v4-1-flash-1017 / high | constats repris en revue, coût par story |
| 4 | `lookup` | zai-glm-5-3-flash / low (`cost-kit-lookup`) | deepseek-v4-1-flash-1017 / off | réponses correctes, coût par story |

## Oracles et critères — fixés avant les runs (2026-12-11)

Cette section est datée du 2026-12-11 et ne changera plus avant les runs.

Oracles, par story et par essai :

- réussite aux oracles de la story : tests ciblés puis suite complète dans le clone (`uv run --no-project --with pytest python -m pytest tests -q --tb=short`), rc 0 ;
- contrôle rapide du projet (`uv run --no-project python .claude/cost-kit/controle_rapide.py` s'il existe), rc 0.

Critères, relevés par story et par duel :

| Critère | Comment |
|---|---|
| Réussite aux oracles | nombre de stories au vert sur 4 |
| Constats Important du reviewer | comptés par story dans la section « Revue » |
| Reprises | cycles de correction après retour du reviewer |
| Coût par story | équivalent API, par `plugins/couts-session/donnees/tarifs.json` (vérifié le 2026-12-10), via `mesurer_couts.py --vibe` |

Seuil de décision (chiffré) : on préfère la candidate si, sur les 4 stories,

- **au moins aussi bonne et moins chère** : tous les oracles au vert sur au moins autant de stories que le titulaire, pas plus de constats Important au total, pas plus de reprises, et coût total du duel inférieur d'au moins 20 % (≤ 80 % du coût du titulaire) ;
- **ou nettement meilleure pour un surcoût plafonné** : au moins un constat Important de moins au total (ou une story au vert de plus) pour un surcoût plafonné à +25 % du coût du titulaire.

Sinon le titulaire reste. La gratuité éventuelle de l'offre Vibe est notée à part, jamais mêlée au critère de coût.

Sondes annexes, hors critère : cache des sous-agents observable, coût des titres/suggestions selon `utility_models` posé ou non, effet d'`agent_max_output_tokens`.

## Commandes

Le CLI `vibe` doit d'abord être installé (absent du PATH sur le poste de préparation). Un essai en headless :

```
vibe -p --trust --add-dir <worktree> "<prompt de spawn de la chaîne complète ; le chemin du worktree est <worktree>>"
```

Mesure de l'essai (équivalent API, agrégation par agent) :

```
uv run --no-project python scripts/mesurer_couts.py --vibe --projet <worktree> --out mesures/banc-vibe/<duel>/<story>
```

Dépouillement : `resume.md` et `agents.csv` par essai, coût par agent et par modèle ; synthèse dans la section Résultats ci-dessous.

## Devis

Hypothèse de tokens par story et par rôle (chaîne complète), étayée par les références datées de `bancs/README.md` (2026-11-10/11 : chaîne complète du kit 1,18 à 1,60 $ par story aux tarifs Sonnet/Opus/Haiku ; reviewer 0,95 à 1,45 $ ; développement 0,33 à 0,60 $ ; second avis 0,03 $ ; vérification 0,17 $) converties en tokens à ces tarifs. Borne haute : aucune lecture de cache décomptée.

| Rôle | Entrée (k tok) | Sortie (k tok) |
|---|---|---|
| Orchestrateur (session) | 120 | 10 |
| `dev-story` | 200 | 12 |
| `reviewer` | 150 | 8 |
| `second-avis` | 150 | 4 |
| `lookup` | 30 | 3 |

Prix équivalent API par million de tokens (`tarifs.json`, vérifié le 2026-12-10) : mistral-large-4-0 (entrée `mistral-large-4`) 0,70 $ / 2,10 $ ; zai-glm-5-3 1,40 $ / 4,40 $ ; zai-glm-5-3-flash 0,15 $ / 0,50 $ ; deepseek-v4-1-flash-1017 0,30 $ / 1,20 $.

Sessions : 8 par duel (4 stories × 2 candidates), 32 au total. Coût estimé d'une passe titulaire : 0,42 $ par story, 1,69 $ par duel.

| Duel | Sessions | Coût estimé (équivalent API) |
|---|---|---|
| 1 dev-story | 8 | 4,05 $ |
| 2 reviewer | 8 | 3,87 $ |
| 3 second-avis | 8 | 3,48 $ |
| 4 lookup | 8 | 3,41 $ |
| **Total** | **32** | **≈ 15 $** |

Fourchette : 8 à 15 $ selon la part d'entrée relue en cache. **Plafond proposé : 25 $** (reprises et sessions plus longues que l'hypothèse, marge ~70 %). Au-delà, retour à Anaël avant de continuer.

## Résultats

« indications, pas preuves » (4 stories, un seul auteur de corpus, pas d'intervalle de confiance).

Aucun run joué : CLI `vibe` absent du PATH, décision de budget réservée à Anaël. Cette section reste sans tableau de scores tant qu'aucun run n'a été joué.
