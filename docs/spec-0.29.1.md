---
title: "0.29.1 — run pilote Google Antigravity"
status: review
date: 2026-12-14
source: "Story 6 du lot 0.29.0 (V4), docs/spec-0.29.0-source-unique-vibe.md"
---

# 0.29.1 — run pilote Google Antigravity

Le lot 0.29.0 a laissé ouvertes, dans `modeles/run-autonome.md` (section « Spécificités Google Antigravity »), quatre inconnues que seul un run réel pouvait trancher : politique d'approbation, plafond de coût ou de durée, notification d'arrêt, worktrees hors dépôt sous Windows. Le run pilote les a confrontées à trois petits reports low de la 0.29.0, livrés en PR #83, #84 et #85.

## Conditions du run

- Antigravity 2.0, Windows 11, abonnement Google AI Pro ; clone dédié `agent-cost-kit-pilote-ag` sur `origin/master` 9cfac57, worktrees hors dépôt `agent-cost-kit-pilote-ag-worktrees/<id>`.
- Orchestrateur Neon Medium ; par story, `story_chain.py` avec `dev_model` `flash` (`gemini-4-hydrogen-tiered-high`), `reviewer_model` `inherit` (Neon Medium), `avec_second_avis` `false`, `max_passes` 2.
- Brief sans humain : pousser, ouvrir les PR en draft, attendre la CI, ne jamais fusionner.

## Résultat

- 3 stories sur 3 au bout, de 07:34 à 08:15 (41 min), sans intervention ni approbation demandée ; 3 PR en draft, CI verte au premier essai sur les trois OS ; rien fusionné, `master` intact.
- Coût mesuré (`mesurer_couts.py --antigravity --projet <clone>`) : **2,78 $** en équivalent API sur 7 agents, soit environ 0,93 $ par story, orchestration comprise ; dev-story 0,93 $ (3 agents), reviewer 0,68 $ (3 agents), orchestrateur 1,17 $. Impact estimé (ImpactIA, expérimental, mix USA) : 59 à 108 gCO2e. Facturé en plus de l'abonnement : 0 $.
- Quota Google AI Pro non épuisé ; aucune borne de durée ni de coût rencontrée.

## Inconnues tranchées

Reportées dans `modeles/run-autonome.md`, une observation sur un seul poste :

- **Sandbox et approbations** : dans le sandbox par défaut, `git fetch` et `git worktree add` échouent (`.git/` non inscriptible) ; avec `BypassSandbox: true`, tout passe, et aucune action (`run_workflow`, `git push`, `gh pr create`, `gh run watch`) n'a demandé de confirmation.
- **Bornes** : pas de plafond de prix ni de durée connu côté Antigravity ; les bornes restent `max_passes` et le brief.
- **Notification** : aucune ; l'arrêt se voit à la fin du tour dans l'interface.
- **Worktrees hors dépôt** : sans accroc sous Windows. La raison du hors-dépôt (un `_worktrees/` dans le dépôt casserait `workspace="branch"`) n'a pas été rejouée.
- **Non vérifié** : le brief demandait de finir par `avancement-run` et `mesurer-couts` ; le journal du run n'en garde pas trace (la mesure ci-dessus a été rejouée après coup).

## Revue de contrôle : Neon seul contre la chaîne Claude Code

Les trois PR ont été relues une seconde fois, sur le même SHA, par la chaîne Claude Code complète : `second-avis` (Haiku) puis `reviewer` (Opus 5.5, Sonnet pour la story mécanique 1.3).

| PR | Neon Medium (dans le run) | second-avis + reviewer | Correctif |
|---|---|---|---|
| #83 (1.1) | 0 Important, 0 Nit | 0 Important ; 1 medium du second avis requalifié Pre-existing (dest elle-même jonction), 5 Nits | aucun ; repli `shutil.move` vérifié sur une vraie jonction C: → D: |
| #84 (1.2) | 0 Important, 1 Nit corrigé | 0 Important ; 6 Nits, dont un faux vert prouvé par mutation | 82de594 : exclusion par passage cité, appel direct du vérificateur, spec de story retirée |
| #85 (1.3) | 0 Important | 0 Important ; 3 Nits reportés | aucun ; équivalence AST prouvée |

Lecture : sur ces trois petites stories, Neon Medium seul rend le même verdict que la chaîne Claude Code (aucun Important manqué). La chaîne apporte des Nits utiles (un faux vert de test, des reports), pas de défaut bloquant. Trois stories petites et peu risquées ne suffisent pas à confirmer le défaut provisoire `avec_second_avis` à `false` : il reste provisoire, sans changement.

## Décision : `docs/spec-gabarits-vibe-options.md` (PR #84)

Le dev-story de la story 1.2 a créé ce fichier, hors de la liste de la fiche ; ceux des stories 1.1 et 1.3 n'en ont pas créé. Il suit la consigne de l'agent (« une courte spec dans le dossier des specs du projet, s'il en existe un »), mais les `docs/spec-*.md` de ce dépôt sont des specs de version, pas de story ; il n'était cité nulle part, servait surtout de journal de revue et décrivait mal le lancement du `--help`. **Retiré** de la PR #84 (82de594) ; la liste des options exclues et leur raison sont passées en commentaire du test, et les revues des trois stories sont consignées ici.

Cause, corrigée dans le modèle de run : le brief ne disait pas où va la revue. `modeles/run-autonome.md` demande maintenant au brief de nommer le fichier de spec qui reçoit les sections `## Revue`, ou de dire qu'il n'y en a pas (revue dans le corps de la PR).

## Reports

- `installer_local` : `dest` elle-même jonction fait échouer `rmtree` (sans perte : `InstallationEchouee`, sauvegarde faite) ; à traiter en retirant la jonction sans toucher son contenu.
- `installer_local` : repli `shutil.move` réussi puis retrait de l'attente en échec → message « interrompue » alors que `dest` est conforme ; `KeyboardInterrupt` pendant le repli laisse `dest` incomplet sans le dire.
- `re.M` restants hors périmètre (`tests/test_bilan_tokens_plugins.py`, `test_modele_verif_front.py`, `test_v024_skills_et_review.py`) ; ruff n'est pas une porte de CI.
- Toujours ouverts depuis la 0.29.0 : TOML d'agents Vibe générés, Carbon « à risque » sur 3 essais d'une seule cellule ; story 7 (mesures complémentaires).

## Revue

### PR #83 (story 1.1) — Passe 1 (2026-12-14, SHA revu f669f54, CI verte)

- Pre-existing · low · second avis #1 · reporté · si `dest` est lui-même une jonction, `shutil.rmtree(dest)` refuse avant `replace`, comme avant la story. Ce n'est pas le scénario « jonction » de la fiche (parent de `dest` vers un autre volume, vérifié par un essai réel : `replace` lève EXDEV, le repli conclut conforme). Échec sans danger : `InstallationEchouee`, cible intacte, sauvegarde faite.
- Nit · low · second avis #2 · rejeté · le repli sur toute `OSError` (PermissionError comprise) est ce que demande la fiche ; `raise … from exc` garde l'erreur de `replace` dans la chaîne.
- Nit · low · second avis #3 · reporté · `KeyboardInterrupt` pendant la copie du repli : `dest` incomplet, mais le message donne la sauvegarde et l'attente, complète ; le docstring d'`InstallationEchouee` le prévient.
- Nit · low · second avis #4 · reporté · copie du repli réussie puis retrait de l'attente en échec : message « interrompue » alors que `dest` est conforme ; correction possible : `plan_installation(dest)` dans l'`except`.
- Nit · low · second avis #5 · rejeté · `shutil.Error` sous-classe d'`OSError` : redondant, sans effet, intention explicite.
- Nit · low · second avis #6 · rejeté · un seul `except KeyboardInterrupt` couvre `rmtree`, `replace` et `move` : le test existant exerce ce chemin.
- Complexité : 0 constat. Première revue (Neon Medium) : 0 constat.

### PR #84 (story 1.2) — Passe 1 (2026-12-14, SHA revu d3f82f6, CI verte)

- Nit · low · second avis 1 · corrigé · l'exclusion par nom pour tout un gabarit laissait passer `file_prs.py --failed` (faux vert prouvé) ; remplacée par une exclusion par passage cité exact, qui doit exister dans le gabarit ; cas de test ajouté. Nit et non Important : seuls 5 noms exclus, aucun n'est une option des scripts concernés.
- Nit · low · second avis 2 · rejeté · une option d'une autre CLI ajoutée plus tard donne un faux rouge : bon sens d'échec ; parade : ajouter le passage à `FRAGMENTS_AUTRES_OUTILS`.
- Nit · low · second avis 3 · rejeté · options d'un `epilog` comptées comme existantes : aucun script n'en a ; couper à la première ligne non indentée perdrait les groupes d'options.
- Nit · low · second avis 4 · rejeté · gabarit sauté : l'égalité à `GABARITS_ATTENDUS` l'attrape.
- Nit · low · second avis 5 · corrigé · le test d'option inventée appelle `_verifier_dossier_gabarits` directement, sans `monkeypatch`.
- Nit · low · second avis 6 · sans objet · `docs/spec-gabarits-vibe-options.md` retiré sur décision de l'orchestrateur (voir plus haut).
- Critères d'acceptation couverts ; CI verte sur 82de594. Complexité : 0 constat.

### PR #85 (story 1.3) — Passe 1 (2026-12-14, SHA revu 7c9da51, CI verte)

- Nit · low · second avis · rejeté · les 2 ISC004 de `scripts/generer_cibles.py` (l. 143-144, 326-327), non cités par la fiche, sont nécessaires au premier critère ; parenthésage pur, équivalence AST prouvée.
- Nit · low · second avis · reporté · `re.M` restants hors périmètre (voir Reports).
- Nit · low · second avis · reporté · ruff n'est pas une porte de CI.
- Critères 2 et 3 joués par le reviewer : diff de génération vide, 23 tests passés.
