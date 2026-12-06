---
title: "agent-cost-kit 0.24.0 : voie légère sans BMAD (REVIEW.md, orienter, audit-derive)"
status: review
date: 2026-12-06
source: "Essai A/B brownfield sur devsecops-dojo v0.2.1 (14 runs autonomes, contre-revue aveugle, test sec egm-drift-report) ; cahier des charges spec-agent-cost-kit-0.24.0"
---

# agent-cost-kit 0.24.0 : voie légère sans BMAD

Surface : `modeles/REVIEW.md`, `agents/reviewer.md`, `agents/second-avis.md`, `agents/dev-story.md`, `skills/audit-derive/SKILL.md`, `skills/orienter/SKILL.md`, `skills/cost-kit-install/SKILL.md`, `modeles/CLAUDE.global.md`, `tests/test_v024_skills_et_review.py`.

## Constats de l'essai A/B (devsecops-dojo v0.2.1)

Quatre bras, deux tâches (T1 simple, T2 en 5 couches et 7 à 9 fichiers), chaîne aval du kit constante, oracles cachés et contre-revue aveugle.

- La chaîne aval (`dev-story`, `second-avis` Haiku, `reviewer` Opus) tient l'essentiel de la qualité : les 14 runs passent 100 % des assertions fonctionnelles des oracles cachés (hors un bug d'oracle). `second-avis` coûte 0,02 à 0,11 $.
- Bras A (BMAD + kit) : 4/4 en réussite stricte, 0 défaut Important ; T1 à 1,67 $ en moyenne parce que la règle d'aiguillage a court-circuité BMAD (+0 à +50 lignes `.md`) ; T2 à 4,95 $ (sur T2, A a escaladé `dev-story` sur Opus, B a tourné sur Sonnet).
- Bras B (voie légère + `REVIEW.md` + kit) : T2 à 3,00 $ en moyenne (-39 % contre A), +0 ligne `.md`, mais 1/2 en réussite stricte sur T1 et T2. Les deux seuls défauts Important : un verrou manquant (`run_lock` relu hors verrou, `B-T1-r2`) et deux tests `@pytest.mark.slow` non réalignés après le durcissement d'un parser (`B-T2-r2`, reproduit : FAILED).
- Bras C (OpenSpec v2.3) : 3,63 $ en T1 (2,17 fois A) et 5,17 $ en T2, +237 à +268 lignes `.md` par changement, sans éviter les oublis inter-couches (`views.js`, `projections/links.py` oubliés en `C-T2-r1`, 2 Important à 6,42 $). Gardé en option pour un client qui exige des delta-specs versionnées.
- Bras D (EGM-lite) : 6,13 $ en T2, 0/2 en réussite stricte, 3 Important, +216 lignes `.md`, bloqué par `disable-model-invocation: true` en `claude -p`. Écarté.
- Premier déterminant du coût : le routage de `dev-story`. Sonnet en T2 : 0,65 à 1,22 $ ; Opus : 2,25 à 4,07 $, sans empêcher les oublis inter-couches.
- Test sec `/egm:egm-drift-report` (`D-drift-dry`, 88,8 s, 1,10 $, 0 faux positif) : dérive `DESIGN.md` v1 vers v2.1, 2 régressions réelles dans `tokens.css`, 3 couples de contraste absents de `test_charte.py`, 2 écarts dans `ARCHITECTURE-SPINE.md`. Avec la collecte déléguée à `lookup`, le rapport estime le coût à 0,35 à 0,50 $ (estimation, non mesurée).

## Choix

- `modeles/REVIEW.md` : canevas neutre de 60 lignes au plus, 5 rubriques (invariants, points d'accroche partagés, tests exclus de la boucle rapide, concurrence, hygiène des tests), lisible hors Claude Code. Il vise les deux défauts du bras B et les oublis inter-couches des bras C et D.
- `reviewer` (+3 puces), `second-avis` (+2), `dev-story` (+1, et livrable 1 précisé) lisent `REVIEW.md` s'il existe ; le reviewer cherche aussi les tests lents ou exclus et la concurrence. `dev-story` n'écrit une spec que s'il existe un dossier de specs ou si le prompt en demande une.
- `skills/audit-derive` : lecture seule, collecte déléguée à `lookup`, rapport en 3 rubriques, aucun `disable-model-invocation`.
- `skills/orienter` : diagnostic greenfield ou brownfield, aiguillage (cadrage flou, audit, petit besoin, fiche courte, gros démarrage, contexte audité), proposition de `REVIEW.md` avec confirmation avant écriture.
- `cost-kit-install` : étape 3 bis ; `modeles/CLAUDE.global.md` : règle d'aiguillage généralisée hors BMAD, en 30 lignes (plafond 36). `docs/aiguillage-stories.md` et la règle `epics.md` sont inchangés.
- Plafonds : `reviewer` 40 lignes, `second-avis` 24, `dev-story` 38, `REVIEW.md` 60, `CLAUDE.global.md` 36 ; vérifiés par test.

## Tests

`tests/test_v024_skills_et_review.py` : frontmatter et absence de `disable-model-invocation` dans les deux nouveaux skills ; règles clés de chacun (lecture seule et `lookup` ; greenfield, brownfield, `REVIEW.md`, confirmation avant écriture) ; `REVIEW.md` (5 rubriques, 60 lignes au plus) ; ajouts et plafonds des trois agents et de `CLAUDE.global.md` ; étape 3 bis ; version 0.24.0 dans `plugin.json` et le CHANGELOG.

## Reports

- Skills de cadrage socratique portables (remplaçants de `bmad-forge-idea` et `bmad-party-mode`) : hors périmètre, après test UX interactif.
- Vérification de portabilité de `REVIEW.md` hors Claude Code (Antigravity, Vibe) : non faite ici.
- Coût réel d'`audit-derive` avec `lookup` : à mesurer sur un dépôt.

## Revue

### Passe 1 (2026-12-06, SHA revu 76b6e65, CI absente)

Base 6f2bc7b = `origin/master`, pas de retard. Plafonds tenus : `REVIEW.md` 46/60, `reviewer` 35/40, `second-avis` 20/24, `dev-story` 34/38, `CLAUDE.global.md` 30/36. `claude plugin validate .` : passé.

- Important, medium, second avis 1 : la nouvelle règle d'aiguillage de `modeles/CLAUDE.global.md` envoyait tout petit besoin (au plus 3 fichiers) en `dev-story` direct, sans l'exclusion « ni à risque ni transverse » de la règle `epics.md` ni celle d'`orienter` : une petite story de sécurité sautait la relecture de spec. Corrigé : clause ajoutée, sans fusionner les deux lignes (la règle `epics.md` reste inchangée, rétro-compatibilité) ; test.
- Nit, low, second avis 2 : tests lents à exécuter par le reviewer contre la limite de suite locale en run parallèle. Rejeté : la puce vise les tests ciblés des fonctions touchées, pas la suite.
- Nit, low, second avis 3 : `audit-derive` « lis seulement les extraits retournés » contre « vérifie chaque écart ». Corrigé : la vérification autorise la lecture des lignes citées du fichier source.
- Nit, low, second avis 4 : tests de présence de chaînes seulement. Rejeté : livrables en Markdown, style de `tests/test_modele_verif_front.py` demandé par le cahier des charges.
- Nit, low, second avis 5 : CHANGELOG et spec annonçaient `dev-story` (+2) pour une ligne ajoutée et une reformulée. Corrigé dans les deux.
- Nit, low, second avis 6 : `claude plugin validate` non exécuté. Rejeté : exécuté par dev-story et par la revue (« Validation passed ») ; pas de ruff configuré.

Décision : aucun constat Important restant ; pas de seconde passe nécessaire.

### Contre-revue externe (2026-12-06)

- Important : `audit-derive` pouvait confier tous les documents à un seul appel `lookup`, plafonné à 10 lignes de réponse. Corrigé : un appel par document ou par thème.
- Important : `orienter` disait « sans risque transverse » et ne situait pas la fiche courte. Corrigé : « ni à risque ni transverse », fiche dans la conversation ou dans un dossier de specs existant.
- Nits corrigés : aiguillage « moyen, à risque ou multi-couches » dans `CLAUDE.global.md`, coût d'`audit-derive` marqué estimé, voie légère dans le README et `plugin.json`, routage de `dev-story` précisé sur T2.
