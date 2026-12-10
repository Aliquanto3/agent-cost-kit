---
title: "agent-cost-kit 0.27.0 : mod suivi-run, l'avancement du run à 0 token"
status: review
date: 2026-12-10
source: "refonte du mod 0.17 jamais fusionné (tag archive/0.17-suivi-run, spec et revue passe 1 de docs/spec-0.17.0.md) sur master 8a0dadf (0.26.1)"
---

# 0.27.0 : mod `suivi-run`

**Objectif.** Voir l'avancement d'un run autonome au-dessus du prompt sans relancer `/agent-cost-kit:avancement-run` (un tour d'orchestrateur, ~0,05 $ et 2 à 4 k tokens par relance). Le mod n'appelle aucun modèle ni le réseau ; il lance le script et affiche. Toute la logique d'avancement reste dans `scripts/avancement_run.py`. Branche `feat/0.27.0-suivi-run`, plugin `suivi-run` 0.1.0, kit 0.27.0.

**Ce qui ne bouge pas.** Sorties Markdown d'`avancement_run.py` (défaut, `--detail`, `--stories`) octet pour octet (fixtures `tests/fixtures/avancement-attendu/`) ; clés existantes de `--json` ; parsing 0.24.1 (vagues qualifiées par sprint) et 0.26.1 (ids à préfixe `P1.0`) ; mod `couts-session` (comportement et tests ; voir Intégration pour son typage) ; agents et skills.

**Reprise de l'archive.** Lire `git show archive/0.17-suivi-run:<fichier>` : conception, tests et correctifs de la revue passe 1 (§ « Revue » de `docs/spec-0.17.0.md`) sont acquis et à reporter. Ne pas reprendre le diff de l'archive sur `avancement_run.py` tel quel : il part d'une base antérieure à 0.18.

## Contrat script ↔ mod

1. `avancement_run.py <projet> --json` gagne deux clés, le reste du JSON est inchangé :
   - `synthese` : `{projet, maintenant, pct, faites, total, en_cours, a_faire, reste, meteo:{emoji,mot,raisons[]}, fin:{centrale,optimiste,pessimiste}|null, fin_texte, puces[], epics:[{id,nom,pct,faites,en_cours,a_faire,statut}] (id entier, `-1` = hors epics, nom « Hors epic », affiché `—` ; c'est l'epic des ids `C1`, `P1.0`), actives:[{id,pivot,etape,pct,emoji}], a_agir:[{id,motif}]}`, calculée à partir des mêmes fonctions que `rapport()` (même pourcentage, météo, puces, fin). `fin_texte` : `04:40 (03:50 – 06:10)`, date `20/10 04:40` si autre jour, `terminé`, `terminé, suivi incomplet` (`reste = 0` et `hors_suivi` non vide, comme `rapport()`), `indisponible`. Dates JSON au format de `serialisable` (`AAAA-MM-JJ HH:MM`). Les ids sont ceux du rapport (`P1.0` compris).
   - `decisions_ouvertes` : `[{id, texte}]`, calculée dans `analyser()` (seule à voir les événements ; `decisions` n'est qu'une liste de textes). Une ligne « pour Anaël » prend la story de sa colonne, sinon l'id cité dans son texte, sinon `run` ; close si la story est terminée ou si une étape `décision` plus loin la cite (toute `décision` plus loin pour `run`). `a_agir` = bloquées, attentes humaines, décisions ouvertes. `decisions` et le rapport Markdown ne changent pas.
   - Si `synthese()` lève une exception : `synthese = {"erreur": "<message>"}`, sortie JSON valide, code 0.
2. Le mod lance `uv run --no-project python <script> <racine> --json` (`$.process.run`, délai 30 s). Script : `SUIVI_RUN_SCRIPT`, sinon `installed_plugins.json` (entrée `agent-cost-kit@agent-cost-kit` au `lastUpdated` le plus récent, BOM retiré). Relance si le `mtimeMs` de `run-autonome.md` ou `sprint-status.yaml` change (contrôle toutes les 30 s), et au moins toutes les 5 min. Un seul processus en vol ; code 2 (fichiers absents) = pas de run, pas une erreur.

## Mod `plugins/suivi-run/`

Structure, types et tests calqués sur `couts-session` : `register.tsx` (hooks, `$`), `rendu.ts` (fonctions pures), `types/index.d.ts`, `tsconfig.json`, `hooks/hooks.json`, `.claude-plugin/plugin.json`, `tests/`. Types Claude Code 2.1.341 (`isCollapsed` requis, `AgentInfo` complet dans les doubles de test), le code chargeant aussi sous 2.1.280 (`ui.notify` testé par présence). Comportement de l'archive : panneau déplié (`▾ Run …`, sections avancement, en cours, à savoir, epics, orchestrateur), repli en un clic en une ligne de bande `▸ Run … · ⚠ n`, préférence persistée (`$.store`), touche `3`, commande `/suivi-run`, ouverture au `session.start`, fermeture à la main (`ui.close`, `e.origin?.kind === 'person'`) = repli, notification (repli toast protégé) de chaque nouvel élément de `a_agir` et de la fin du run sans redite (`notifiees` en `$.store`, écrit avant l'envoi, plafonné à 200 ; `cleGardees` oublie les clés d'une alerte close, pour renotifier une alerte revenue ou la fin d'un run suivant du même projet), sous-agents en direct (`agent.spawn`, `turn.start`, `turn.complete`).

## Critères d'acceptation

- **Given** un projet avec `run-autonome.md` et `sprint-status.yaml`, **When** la session démarre, **Then** le panneau affiche le taux arrondi, la météo et `fin_texte` de la synthèse. Le test du mod lit un JSON produit par le script sur `tests/fixtures/avancement` (`--maintenant` fixé) et versionné dans `plugins/suivi-run/tests/` ; un test pytest échoue si ce JSON n'est plus à jour.
- **Given** le panneau déplié, **When** on clique l'en-tête (ou touche `3`), **Then** il se replie en une ligne ; un clic le rouvre ; la préférence survit au redémarrage.
- **Given** une story passée `blocked` au journal, **When** le fichier change, **Then** la bande et une notification le signalent une seule fois ; débloquée puis de nouveau bloquée, elle est renotifiée.
- **Given** un projet sans `run-autonome.md` ou sans `sprint-status.yaml`, **When** la session démarre, **Then** le mod n'affiche rien et ne lance pas le script.
- **Given** le JSON d'un run, **Then** `pytest` vérifie `synthese` contre `rapport()` (pourcentage, météo, puces, fin) sur `avancement`, `avancement-sprints` (vagues répétées par sprint), `avancement-hors-epics` et le projet `P1.0` de `test_avancement_run.py`, plus `a_agir` (bloquée, attente humaine, décision avec et sans id, close) et `synthese` en erreur.

## Cas limites

- Fichier d'état absent ou retiré en cours de session : rien d'affiché, ancienne synthèse effacée.
- Run fini (`reste = 0`) : `fin_texte = terminé`, une notification de fin, pas de bande d'alerte.
- Journal mal formé (ligne sans `·`, heure illisible) : le script l'ignore comme aujourd'hui ; `synthese` en erreur affiche le message dans le panneau, sans planter le mod.
- Script introuvable, `uv` absent, délai dépassé, JSON illisible : message court dans le panneau, nouvel essai au prochain cycle.
- Terminal de moins de 144 colonnes (panneau non placé) : la ligne repliée s'affiche dans la bande, son clic ouvre le panneau.

## Intégration et contrôles

`marketplace.json` (entrée `suivi-run`), kit 0.27.0, `CHANGELOG.md`, `docs/suivi-run.md`, README (FR et EN), lien depuis `docs/avancement-run.md`. `plugins.yml` boucle déjà sur `plugins/*/` mais n'a qu'une version : y ajouter la matrice 2.1.280 (plus ancienne supportée) et 2.1.341 (locale, épinglée). Sous 2.1.341, `couts-session` échoue à `validate --strict` (TS2769 `register.tsx` l. 285, TS2322 l. 423, constaté le 2026-12-10) : correctif de typage seul, sans changement de comportement, version 0.2.3 (exception à « ce qui ne bouge pas »). Contrôles : `uv run pytest -q --tb=short`, `claude plugin validate plugins/suivi-run --strict`, `claude plugin test plugins/suivi-run` (avec `CLAUDE_CODE_ENABLE_FUNCTION_HOOKS=1`).

## Reports

Garde-fous sur les outils, suivi des `gh run watch` lancés en arrière-plan : 0.2 du mod. Vérification en session réelle par Anaël (placement, clic, touche `3`, notification).

## Revue

Écarts de l'implémentation, à juger :

- `couts-session` 0.2.3 : sous 2.1.341, `validate --strict` vérifie aussi les types des tests (61 erreurs, constatées le 2026-12-10). Correctif de typage des doubles seul (`isCollapsed`, `AgentInfo` complet via `tests/doubles.ts`, `TurnStartInput.text`, `Engine` de `claude-code/testing`), 53 tests inchangés.
- `ci.yml` : la validation du kit sous 2.1.341 est un job à part ; le contrôle requis `validation` (protection de master) garde son nom et sa version 2.1.280.
- Mod : un résultat arrivé après un changement de projet est ignoré (`REVIEW.md` § 4) ; un code 2 du script vide le panneau sans erreur.
- Test « synthèse en erreur » : panne injectée en remplaçant `avancement_run.synthese` (seul moyen de la provoquer sans toucher au script).

### Passe 1 (2026-12-10, SHA revu 35547f9, CI absente)

Base `master` 8a0dadf, à jour (pas de rebase). Branche non poussée (consigne de l'orchestrateur) : pas de CI de branche sur ce SHA, contrôles joués en local sous 2.1.341 et 2.1.280. Second avis (Haiku) repris point par point ; écarts de dev-story jugés.

- Important · medium · second avis 3 · corrigé : après un échec (script introuvable, `uv` absent, délai, JSON illisible, synthèse en erreur), `empreinte` restait posée et le nouvel essai attendait 5 min ou un changement de fichier, contre « nouvel essai au prochain cycle » (Cas limites). Le test de l'implémenteur avançait l'horloge de 300 s et masquait le défaut. `empreinte` remise à zéro dans le `catch` de `lancer` ; test « script introuvable » ramené à 30 s, test « script en échec : relancé au cycle suivant ».
- Nit · low · second avis 5 · corrigé : `reste = 0` sur un plan vide (`total = 0`) notifiait « run terminé (0 / 0 stories) ». Condition `total > 0` dans `enCours` (rendu.ts) ; test.
- Nit · low · second avis 4 · corrigé : projet changé pendant le calcul, la synthèse de l'ancien projet restait affichée jusqu'au cycle suivant (contraire à « rien de périmé », `REVIEW.md` § 4). `synthese` et `erreur` effacées avec le résultat ignoré ; test « projet changé pendant une relecture ».
- Rejeté · medium · second avis 1 : deux `hotkey="3"` (en-tête du panneau, bande) ; déjà jugé en 0.17 : une touche ne répond que sur le site qui a le focus, et l'enchaînement est voulu (3 depuis le prompt donne le focus au panneau, 3 ensuite replie). La validation des `Button` du binaire 2.1.341 n'a pas changé sur ce point ; reste dans la vérification en session réelle.
- Rejeté · medium · second avis 2 : (orchestrateur) les contrôles requis de master sont `tests (ubuntu-latest)`, `tests (windows-latest)` et `validation` ; le job `valider` de `plugins.yml` n'en fait pas partie, le renommer par la matrice ne casse rien.
- Rejeté · low · second avis 6 : minuteur gardé d'une session à l'autre avec le `$` du premier `session.start` ; même schéma que `couts-session` (un rechargement du mod annule ses minuteurs), et `$.session.root()` lu à chaque battement.
- Rejeté · low · second avis 7 : `prompt` → `text` dans les `turn.start` des tests de `couts-session` : typage exigé par `TurnStartInput` en 2.1.341, sans effet sur les 53 tests.
- Rejeté · low · second avis 8 : `/suivi-run` pendant une lecture en vol renvoie cette lecture ; un fichier modifié après son `stat` change l'empreinte et relance au battement suivant (30 s au plus de retard).
- Vérifié · second avis 9 : `claude plugin validate . --strict` passe sous 2.1.341 et 2.1.280 (jobs de `ci.yml`), `validate --strict` et `plugin test` des deux mods aussi.
- Écart accepté · `couts-session` 0.2.3 : diff de `register.tsx` limité au typage (`Object.keys(reste)` équivaut à `cumul.enCours` qu'on vient d'affecter ; `invalidate` dans un `async`) ; 53/53 tests sous les deux versions.
- Écart accepté · job `validation (Claude Code 2.1.341)` à part dans `ci.yml` : garde le nom du contrôle requis `validation`.
- Écart accepté · résultat ignoré après changement de projet, code 2 = pas de run : conformes à `REVIEW.md` § 4 et au contrat (§ 2).
- Nit · low · écart dev-story · accepté : le test « synthèse en erreur » remplace `avancement_run.synthese` (doublure d'un module interne, contraire à la lettre de `REVIEW.md` § 5). Aucune entrée réelle ne fait lever `synthese()` (c'est l'objet de la garde) ; la panne injectée porte sur la seule fonction protégée et tout le reste (`analyser`, `main`, sérialisation) s'exécute. Alternative écartée : un JSON d'entrée corrompu testerait `analyser`, pas la garde.
- Écart accepté · sortie réelle versionnée en `.ts` + test pytest de péremption : seul moyen pour un test de mod de lire la sortie du script ; aucun chemin du poste dedans (assertion).
- Nit · low · revue · corrigé (Complexité) : `couper` recalculait la largeur de tout le préfixe à chaque caractère (O(n²) par ligne coupée, à chaque rendu) ; largeur cumulée en une passe, même résultat.
- Complexité : 1 constat (ci-dessus). `notifiees` plafonné à 200 ; `decisions_ouvertes` en O(questions × réponses) ; `fiches` croît d'une entrée par sous-agent lancé (déjà accepté en 0.17).

Contrôles : `pytest` complet 687 réussis, 1 sauté ; `claude plugin test` suivi-run 33/33 et couts-session 53/53 sous 2.1.341 et 2.1.280 ; `validate --strict` du kit et des deux mods sous les deux versions. Mutation à la main : sans les deux correctifs de `register.tsx`, 4 tests échouent.

Passe 2 : non nécessaire au sens strict (le seul Important est un correctif de deux lignes, couvert par deux tests qui échouent sans lui) ; à la discrétion de l'orchestrateur.
