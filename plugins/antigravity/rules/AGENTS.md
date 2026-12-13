# Agent Cost Kit — règles Antigravity (voie légère + maîtrise des coûts)

## Voie légère et contre-revue
- **Lire `REVIEW.md` en priorité** : si `REVIEW.md` existe à la racine du dépôt, le lire avant toute analyse, spec ou revue de code et vérifier chacun de ses points.
- **Aiguillage sobre** : petit besoin clair (<= 3 fichiers, ni à risque ni transverse) -> `dev-story` direct ; besoin moyen, à risque ou multi-couches -> fiche courte (40 à 60 lignes dans la conversation, pas de `.md` jetable) puis `dev-story` -> `reviewer` (`second-avis` optionnel sous Antigravity, désactivé par défaut, provisoire) ; démarrage flou -> skill `orienter` ; contrôle doc <-> code -> skill `audit-derive`.
- **Contre-revue froide** : vérifier les points d'accroche partagés, la concurrence/verrous, les tests exclus de la boucle rapide (`@pytest.mark.slow`, E2E) et l'hygiène des tests (pas de mocks de modules internes, pas d'oracle qui recalcule la formule du code). Séparer `Important`, `Nit` et `Pre-existing` avec preuves (`chemin:ligne`).

## Routage des modèles, paliers et coûts (Antigravity)
- **Paliers mesurés (bancs 2026-12)** : `lookup` -> `Model="flash_lite"` (médiane 0,0057 $/question, `bancs/README.md` §3) ; `dev-story` -> `Model="flash"` par défaut (aucune mesure de dev-story sous Google), `Model="inherit"` possible ; `reviewer` -> **`Model="inherit"`** sur **Neon Medium**, défaut provisoire (0,47–0,82 $ par revue ; 6/6 sur 2 fiches de `frugal-9-3` mais 0/9 sur `usine-6-11`), **Carbon Medium** pour les stories à risque (2,00–2,98 $ par revue ; observation d'un essai : 3 revues ont vidé le quota 5 h Google AI Pro).
- **`second-avis` désactivé par défaut sous Antigravity (exception propre à Antigravity, provisoire)** : `flash_lite` trouve 0/15 en contre-revue et `flash` (Hydrogen `high`) coûte 0,82–1,19 $ par revue, au moins autant que `reviewer` en Neon Medium (0,82 $ sur `usine-6-11`, 0,47 $ sur `frugal-9-3`) ; Neon Medium trouve aussi 0/9 sur `usine-6-11`. Ce n'est pas une preuve contre le rôle : ne pas lancer `second-avis` sur `flash` par défaut, à revoir avec de nouvelles mesures. Sous Claude Code, la règle « ne jamais sauter le second avis » ne change pas.
- **Ne pas utiliser `Model="pro"`** pour la revue : il bascule sur Hydrogen en `xhigh` au lieu d'utiliser le modèle principal et multiplie les tokens de réflexion.
- **Ne pas changer de modèle en cours de session** : un changement de modèle invalide 100 % du cache de la conversation.
- **Pas d'imbrication** : un sous-agent ne lance jamais de sous-agent (verrouillé par ses `tools:`).
- **Orchestration de story et parallélisme** : préférer `run_workflow` (skill `story-workflow`) à des `invoke_subagent` échelonnés qui réveillent et relisent tout le contexte parent à chaque retour.
- **Worktrees sous Windows** : toujours créer les worktrees Git **hors du dépôt** (un dossier `_worktrees/` non suivi dans le dépôt casse `workspace="branch"` et `"share"`).
- **Contexte court** : lire des extraits ciblés, déléguer les recherches/résumés de logs à `lookup`, sorties de tests courtes (`pytest -q --tb=short`), couper la session entre cadrage et implémentation.
- **Mesure** : utiliser le skill `mesurer-couts` (`mesurer_couts.py --antigravity --projet .`) pour suivre le coût réel par arbre, rôle et niveau d'effort.
