---
title: "0.31.0 — suivi incomplet et emplacement de l'état du run"
status: validated
date: 2026-12-16
source: "docs/amelioration-continue.md, points 43 et 44 (run slm-quality-bench, piste décision, 2026-12-16)"
---

# 0.31.0 — suivi incomplet et emplacement de l'état du run

Deux échecs silencieux du panneau `suivi-run` pendant le même run : un plan aux identifiants non reconnus passe pour un run terminé (point 43), et le panneau lit une copie périmée de l'état (point 44).

## Story 1 — identifiants de vague non reconnus (point 43)

Fichiers : `scripts/avancement_run.py`, `tests/test_avancement_run.py`, `modeles/run-autonome.md`, `modeles/CLAUDE.global.md` (+ copie Antigravity régénérée par `scripts/generer_cibles.py`).

- `lire_plan` garde dans `plan["rejetees"]` chaque morceau non vide d'une cellule « Stories » d'une ligne `V…`/`W…` où `ID.search` ne trouve rien (on ignore « — », « - » et les blancs). On ne change pas la grammaire des identifiants : « 4a » et « 6 » restent refusés (un nombre nu se confondrait avec trop de choses).
- S'il y a au moins un morceau rejeté : météo 🟡 avec la raison `suivi incomplet : identifiants non reconnus (4a, 3a, 6)`, et une puce « à savoir » qui cite les morceaux rejetés et rappelle le format `N.M` ou `C1`.
- Si aucune story n'est reconnue alors que la table a des lignes `V…` : `fin_texte` vaut « suivi incomplet » (jamais « terminé ») et le rapport Markdown dit « Aucune story reconnue dans les vagues » au lieu de « Tous les développements prévus sont terminés ». Si les stories reconnues sont toutes finies mais qu'il y a des rejets, on affiche le texte existant « terminé, suivi incomplet ».
- Code de sortie 0, contrat JSON inchangé sauf l'ajout de `plan.rejetees` (le panneau affiche déjà la météo et les puces).
- Modèles : à côté de la table des vagues, écrire que les identifiants sont au format `N.M` (`4.1`) ou à préfixe (`C1`), et qu'il faut éviter les numéros d'epic encore présents dans `sprint-status.yaml` (laissés par le run précédent).

Critères :
- Étant donné une table `| V0 | 4a · 3a | — |` et aucune autre story, quand on lance le script, alors on obtient 🟡, `fin_texte` « suivi incomplet », et une puce qui cite `4a` et `3a`.
- Étant donné `| V0 | 4.1 · 4a | — |` avec 4.1 `done`, alors on obtient « terminé, suivi incomplet », 🟡, et `4a` est cité.
- Étant donné une table où tout est reconnu, alors la sortie ne change pas par rapport à la 0.30.1 (fixtures existantes vertes).

## Story 2 — dossier d'état lu par le script et le panneau (point 44)

Fichiers : `scripts/avancement_run.py`, `plugins/suivi-run/hooks/register.tsx`, `plugins/suivi-run/hooks/rendu.ts`, tests des deux côtés, `docs/suivi-run.md`, `modeles/run-autonome.md`. Elle passe après la story 1 (même script).

- Choix du dossier, dans le script, pour qu'il n'existe qu'à un seul endroit : les candidats sont la racine du projet et chaque worktree dont la branche commence par `chore/etat-run` (`git worktree list --porcelain`). On retient celui dont `run-autonome.md` a été modifié le plus récemment, à condition que `sprint-status.yaml` y soit aussi. L'option `--etat <dossier>` impose un dossier.
- Le JSON gagne `dossier_etat` (chemin absolu) et `etat_modifie` (« AAAA-MM-JJ HH:MM ») ; le rapport Markdown affiche « État lu dans <chemin relatif> » quand ce n'est pas la racine.
- Côté panneau : le mod reste actif dès que la racine a les deux fichiers, comme aujourd'hui. Il surveille aussi les fichiers de `dossier_etat` (renvoyé par le dernier lancement) pour relancer le script dès qu'ils changent. Si `dossier_etat` n'est pas la racine, il affiche « état : <nom du worktree> · HH:MM ». La variable `SUIVI_RUN_ETAT` est passée au script comme `--etat`.
- Modèle : on écrit la règle « l'orchestrateur écrit l'état dans le worktree `chore/etat-run…` et le commite là ; il ne recopie rien à la racine » ; le panneau et `avancement-run` le trouvent seuls.

Critères :
- Étant donné une racine avec un `run-autonome.md` daté de 10:00 et un worktree `chore/etat-run-x` daté de 11:00, alors le script lit le worktree et `dossier_etat` pointe sur lui.
- Étant donné `--etat <racine>`, alors le script lit la racine, même si elle est plus ancienne.
- Étant donné un projet sans worktree d'état, alors la sortie est identique à aujourd'hui, avec `dossier_etat` égal à la racine.
- Côté panneau : modifier le fichier du worktree relance le script sans attendre 5 minutes, et l'en-tête nomme le worktree.

## Hors lot

- Les préversions par epic (point 42).
- Accepter « 4a » ou « 6 » comme identifiants.
- La date du dernier commit d'état : la date de modification du fichier suffit pour savoir s'il est frais.

## Versions et chaîne

- agent-cost-kit 0.31.0, mod `suivi-run` 0.2.0 ; régénérer la sortie de référence du mod (`MAJ_SORTIE_SUIVI_RUN=1`).
- Les deux stories sont multi-couches : `dev-story` (Sonnet), puis `second-avis`, puis `reviewer`, l'une après l'autre.
