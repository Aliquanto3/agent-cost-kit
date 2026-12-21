# Fiche : sortir les règles de run du `CLAUDE.md` global

[← README](../README.md)

Origine : constat M1 de l'audit des réglages Claude du 2026-12-21. Le `CLAUDE.md` global d'Anaël pèse 16,7 Ko, soit environ 5 000 jetons relus à chaque tour de session principale. La moitié (sections « Runs autonomes », « Implémentation de plusieurs stories » et « Limites connues des runs autonomes », environ 9 Ko) ne sert qu'à l'orchestrateur d'un run. La doc Claude Code conseille de mettre les workflows dans des skills ou des fichiers lus à la demande.

## Options

| | A. Règles dans `modeles/run-autonome.md` | B. Nouvelle skill du kit, invocation manuelle |
|---|---|---|
| Chargement | Copié dans le `run-autonome.md` du projet, relu en premier après chaque `/clear` : présent pendant tout le run, absent hors run | Chargé seulement si l'orchestrateur pense à l'invoquer ; sa description reste dans chaque session |
| Existant | Couvre déjà environ 70 % des règles (format, worktrees, vagues, état hors PR, `MERGED`, heure, `uv run`, périmètre, contrats) ; une dizaine de tests | Rien : tout serait à écrire |
| Autres harnais | Vibe et Antigravity lisent déjà ce modèle | Portage Vibe et Antigravity à générer et tester |
| Coût | ~1 Ko de plus dans chaque état de run | Nouvelle skill, tests, génération des cibles |

**Décision : A.** Les règles vivent là où l'orchestrateur les relit déjà, une seule source pour les trois harnais. Pas de skill.

Les limites propres au poste de l'utilisateur (matériel, mémoire du noyau, débit et charge mesurés sur ce poste) restent hors du kit public : fichier personnel dans un dépôt privé, cité par le `CLAUDE.md` global. Le modèle dit que ces limites priment sur son plafond par défaut.

## Ce qui reste dans le `CLAUDE.md` global

Trois lignes : proposer par défaut un run autonome quand plusieurs stories sont à implémenter (déclencheur, utile hors run), copier le modèle du kit, lire le fichier des limites du poste.

## Où va chaque règle

| Règle du `CLAUDE.md` global | Destination |
|---|---|
| Run sans Anaël, arrêt seulement pour une décision ou une ressource, notification | Déclencheur : `CLAUDE.md` ; arrêt et notification : règle « Arrêts » du modèle |
| Format de `run-autonome.md` (périmètre, vagues, journal), fichier compagnon pour règles, décisions, reports et recettes | Déjà dans le modèle (plus complet) ; « sans heure sûre, la date seule » et le fichier compagnon ajoutés |
| Tenir à jour après chaque étape, commiter avec le sprint status | En-tête du modèle ; état dans le worktree `chore/etat-run` (déjà) |
| Format du récapitulatif demandé par l'utilisateur | Règle « Récapitulatif » du modèle |
| Plafonds du poste, durée de la suite locale sous charge, mémoire du noyau, débit et charge mesurés | Fichier personnel des limites du poste (privé) ; la raison générique de `--interval 60` reste dans le modèle |
| Suite complète par la CI, `gh run watch --interval 60`, `worktree prune`, état hors PR, vagues par fichiers, `uv run`, heure par `date`, périmètre confirmé | Déjà dans le modèle |
| Empiler les branches revues, vérifier les contrôles et `MERGED` | Déjà dans le modèle et `file_prs.py` ; rebase de la PR suivante ajouté à « Fusion » |
| Contrats partagés décidés tôt et envoyés | Section « Contrats partagés en cours » du modèle ; règle ajoutée |
| Rebaser avant de juger | Règle « Revue » du modèle : rebase avant le second avis et la revue |
| Signal de réveil, sous-agent « en attente de sa tâche de fond » | Règle « Réveil » du modèle |
| Tests garde-fous nommés et `grep` dans `tests/` et `tools/` | Règle « Prompts » du modèle |
| E2E un à la fois par un verrou réel, rejoué sur la branche principale | Règle « E2E » du modèle |
| CHANGELOG en fragments ou à la release | Règle « CHANGELOG » du modèle |

Le bloc « Runs autonomes » de `modeles/CLAUDE.global.md` perd ses trois puces « En plus », désormais dans le modèle : le bloc installé par `cost-kit-install` raccourcit aussi chez les autres utilisateurs.

## Fini quand

- PR du kit fusionnée (voie doc : aucun code ni test modifié, tests existants verts).
- `CLAUDE.md` global réduit d'environ moitié, fichier des limites créé, sauvés dans le dépôt privé de configuration.
