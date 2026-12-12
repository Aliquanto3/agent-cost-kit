# REVIEW.md

Canevas à copier à la racine d'un dépôt (hors Claude Code aussi : Antigravity, Mistral Vibe, Codex, OpenCode, Copilot) puis à remplir avec les vraies valeurs du projet. Le relecteur (humain ou agent) vérifie chaque point. 60 lignes au plus : ce qui n'est pas vérifiable en une passe n'a rien à faire ici.

## 1. Invariants non négociables

Règles dont la violation est toujours un défaut Important. À remplacer par celles du projet.

- Architecture : <ex. la couche `domain/` n'importe jamais `infra/`>.
- Sécurité et hors ligne : <ex. aucun appel réseau au chargement ; aucun secret en clair ni dans les journaux>.
- Confidentialité : <ex. mots de passe, jetons et adresses masqués avant affichage ou journal>.
- Charte : <ex. jetons de la charte seulement, pas de couleur codée en dur>.

## 2. Points d'accroche partagés

Fichiers faciles à oublier quand on ajoute un type, une route ou un composant. Un diff qui ajoute l'un sans toucher aux autres est suspect.

| Quand on ajoute… | Penser aussi à… |
|---|---|
| <un type d'objet> | <registre, liens entre objets, vues> |
| <une route ou une commande> | <table des routes, aide, sélecteurs> |
| <un composant d'interface> | <registre des vues, styles, tests de charte> |

## 3. Tests exclus de la boucle rapide

Les tests marqués lents (`@pytest.mark.slow`), les E2E et l'intégration ne tournent pas à chaque commit. Quand un parser, une validation, une garde ou un contrat partagé change :

- `git grep` des fonctions touchées dans tout le dossier des tests, marqués compris ;
- exécuter ces tests, ciblés, avant de conclure (commande : `<ex. pytest -m slow tests/test_x.py>`) ;
- réaligner ceux qui supposent l'ancien comportement dans le même commit.

## 4. Concurrence et état partagé

Pour tout verrou, cache, singleton ou état serveur touché :

- lecture et écriture de la même donnée sous le même verrou (pas de relecture hors verrou) ;
- double-check après acquisition quand la condition peut changer entre-temps ;
- opérations idempotentes : un rejeu ou deux appels simultanés ne corrompent rien ;
- écriture de fichier atomique (fichier temporaire puis remplacement).

## 5. Hygiène des tests

- Zéro mock de modules internes du projet : on les exécute.
- Ne doubler que les frontières externes (réseau, services tiers, horloge, aléatoire, système de fichiers hors du dépôt).
- Fichiers : un dossier temporaire réel (`tmp_path`), pas un mock.
- Un oracle qui recalcule la valeur attendue avec la formule du code ne prouve rien : valeurs écrites en dur, bornes, cas d'erreur, messages.
