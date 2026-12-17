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

### Réalisation de la story 2

- `--etat` accepte la racine d'un projet ou d'un worktree, ou directement `_bmad-output/implementation-artifacts` (si `run-autonome.md` est dans le dossier donné, c'est lui, sinon `<dossier>/_bmad-output/implementation-artifacts`).
- Heures du journal : `git blame` lancé dans le dépôt ou worktree qui contient le fichier ; `git log --all` reste lancé sur le projet et voit les commits du worktree (même dépôt), donc les heures ne se dégradent pas.
- Clés ajoutées : `dossier_etat`, `etat_modifie`, `etat_ailleurs` (nom du worktree ou `null`, lu par le mod) à la racine du JSON et dans `synthese` ; `etat_affiche` (chemin pour le Markdown) à la racine seulement.
- Mod `suivi-run` 0.2.0. Le mod ne s'activait pas seul quand la racine n'avait pas les fichiers et que `SUIVI_RUN_ETAT` n'était pas posé : traité par la story 3.

### Revue de la story 1

#### Passe 1 (2026-12-16, SHA revu 9c41f6d, CI absente : branche locale, tests ciblés en local)

- Important · medium · second avis 1 · corrigé : `--detail` disait « Tout est terminé. » sans story reconnue ou avec des rejets (et avec `hors_suivi`) ; dit désormais « Aucune story reconnue dans les vagues : rien à estimer. » ou « … terminés, mais le suivi est incomplet. ». Tests `test_detail_et_puces_sans_story_reconnue`, `test_detail_rejet_partiel_suivi_incomplet`.
- Nit · low · second avis 2 · corrigé : sans story reconnue, plus de puce « 0 stories sur 0 » ; « Points d'attention : aucune story suivie » au lieu de « rien de bloquant ».
- Pre-existing · low · second avis 3 · reporté : `1.1, 1.2` ou `1.1 ; 1.2` dans un morceau ne garde que `1.1`, sans alerte. Pas de correctif trivial sûr (une note « (mixte, après 1.1) » donnerait de fausses alertes) ; à traiter avec la grammaire des cellules.
- Nit · low · second avis 4 · corrigé : morceau fait seulement de `★`, d'une note entre parenthèses ou de ponctuation ignoré ; `3 (epic 3)` reste rejeté (nombre nu). Test `test_rejetees_ignore_pivot_note_et_ponctuation`.
- Nit · low · second avis 5 · rejeté : `modeles/CLAUDE.global.md` ne décrit pas la table des vagues, la règle reste dans `modeles/run-autonome.md`.
- Nit · low · second avis 6 · rejeté : raison de météo et puce en double, même schéma que `hors_suivi`.
- Nit · low · second avis 7 · corrigé : cas 0 story couvert pour `--detail` et les puces (le JSON l'était par `synthese`).
- Complexité : 0 constat (`rejetees` testé par `in` sur une liste de quelques morceaux, une fois par lecture du plan).

#### Passe 2 (2026-12-16, SHA revu 1b9f014, CI absente : branche locale, tests ciblés en local)

Relu `9c41f6d..1b9f014`. `rapport`, `--detail`, `puces` et `synthese` concordent dans les trois cas (0 story reconnue, rejet partiel avec tout fini, rien de rejeté) ; copie `plugins/antigravity` identique (même blob) ; fixtures `avancement-attendu` et `sortie-avancement.ts` du mod inchangées et vérifiées par leurs tests. Le filtre ne s'applique qu'aux morceaux où `ID.search` échoue : un vrai identifiant n'est jamais avalé (vérifié sur `★ · (humaine) · 2.1 ★`, `4.1 · (voir 3a)`, `4a (mixte)`, `(epic 3) 4b`).

- Nit · low · reviewer · rejeté : un morceau fait seulement d'un identifiant mal formé entre parenthèses (`(4a)`) est ignoré sans alerte, comme une note. Cas peu probable, et le distinguer d'une note demanderait la grammaire des cellules reportée en passe 1.
- Complexité : 0 constat.

### Revue de la story 2

#### Passe 1 (2026-12-16, SHA revu a1e7352, CI absente : branche locale, tests ciblés en local)

Base à jour (`lot/0.31.0` = 94464d7). Critères vérifiés par `tests/test_dossier_etat.py` sur de vrais worktrees git (worktree plus récent gagne, `--etat` impose la racine, sortie inchangée sans worktree, fixtures `avancement-attendu` vertes) et par `panneau.test.ts` (relance sur modification du worktree, en-tête). Les trois tests ajoutés pour les constats 1 à 3 échouent sur a1e7352.

- Important · medium · second avis 1 · corrigé : après un lancement, l'empreinte était recalculée, ce qui absorbait une écriture faite pendant le calcul (panneau périmé jusqu'aux 5 min). Les fichiers déjà surveillés gardent leur date d'avant le lancement ; seuls ceux d'un dossier nouvellement renvoyé prennent leur date actuelle (pas de relance inutile). Test « écriture pendant le calcul du script ».
- Important · medium · second avis 2 · corrigé : `SUIVI_RUN_ETAT` sans les fichiers du run, avec une racine valide, laissait l'en-tête sur « lecture… ». Le code 2 avec `SUIVI_RUN_ETAT` posé donne `⚠ SUIVI_RUN_ETAT : Introuvable : … doit contenir …`, avec un nouvel essai à chaque cycle. Test « SUIVI_RUN_ETAT sans les fichiers du run ».
- Important · medium · second avis 3 · corrigé : un `SUIVI_RUN_ETAT` relatif est résolu contre la racine de la session (`etatImpose`), pour le contrôle d'activation et pour `--etat` ; un chemin absolu, y compris à lettre de lecteur, passe tel quel. Test « SUIVI_RUN_ETAT relatif ».
- Nit · low · second avis 4 · corrigé : délai de `git worktree list` ramené de 30 s à 5 s, avec repli sur la racine. Test `test_git_lent_repli_sur_la_racine`.
- Nit · low · second avis 5 · corrigé : l'état passe en dernier dans l'en-tête, après `⚠ N` et « ⚠ données non rafraîchies » ; c'est donc lui qui est coupé dans un panneau étroit (test dans `rendu.test.ts`).
- Nit · low · second avis 6 · rejeté : le JSON réel couvre déjà `etat_ailleurs` (`test_worktree_plus_recent_gagne`, `test_etat_impose_la_racine_meme_plus_ancienne`, `test_sans_worktree_d_etat_sortie_inchangee`).
- Nit · low · second avis 7 · corrigé : `docs/suivi-run.md` dit quand le mod s'active (fichiers à la racine ou `SUIVI_RUN_ETAT`) et qu'il lit ensuite le dossier choisi par le script.
- Nit · low · reviewer · corrigé (doc), activation reportée : `modeles/run-autonome.md` dit de ne rien recopier à la racine et que le panneau « trouve seul » le worktree. Or, au premier run d'un projet, la racine n'a aucun fichier d'état et le panneau se tait sans `SUIVI_RUN_ETAT` (report déjà noté par dev-story). Le modèle le dit maintenant. L'activation automatique dans ce cas est la story 3.
- Complexité : 0 constat (`git worktree list` une fois par lancement ; empreinte sur 2 à 4 fichiers).

#### Passe 2 (2026-12-16, SHA revu fd0f750, CI absente : branche locale, tests ciblés en local)

Relu : `git diff a1e7352..fd0f750`. Aucun constat Important : les correctifs de la passe 1 tiennent.

- Vérifié · empreinte : pas de relance en boucle (une liste surveillée inchangée garde les dates d'avant le lancement, une liste changée n'est réalignée qu'une fois) ; aucun fichier perdu quand le dossier d'état passe d'un worktree à un autre ou revient à la racine (les fichiers de la racine sont toujours surveillés ; sous Windows, la racine renvoyée en `C:/…` par le script s'ajoute en doublon sous une autre graphie, sans effet) ; projet changé pendant le lancement : `lancer` rend `false` et vide l'empreinte. Mutation (retour au recalcul complet) : le test « écriture pendant le calcul du script » échoue, il prouve donc le correctif.
- Vérifié · `etatImpose` : `C:\…`, `C:/…`, `\\serveur\…` et `//serveur/…` passent tels quels ; `..\x` devient `<racine>/..\x`, que Windows et Python lisent bien ; une variable vide est ignorée.
- Vérifié · message d'erreur : `⚠ SUIVI_RUN_ETAT : Introuvable : <dossier> doit contenir …` au démarrage. L'empreinte est vidée sur erreur, donc le cycle suivant relance le script, et un succès efface l'erreur.
- Vérifié · `git worktree list` lent : `TimeoutExpired` est une `SubprocessError`, déjà interceptée, avec repli sur la racine. Les deux copies du script sont identiques ; les sorties existantes sont inchangées (155 tests Python verts).
- Nit · low · reviewer · non corrigé (consigne : Important seulement) : quand le script renvoie un dossier d'état nouveau (première découverte d'un worktree, ou passage d'un worktree à un autre), les fichiers de ce dossier prennent leur date d'après le lancement. Une écriture qui y arrive pendant le calcul peut donc attendre jusqu'à 5 min. La fenêtre est courte (durée du script). Correctif possible : une date sentinelle pour ces fichiers, au prix d'une relance de plus 30 s après chaque changement de dossier.
- Nit · low · reviewer · non corrigé : un `SUIVI_RUN_ETAT` fait de blancs n'est pas rogné. Sous Windows, il revient à la racine, qui perd ses blancs de fin. Sous POSIX, il donne l'erreur `SUIVI_RUN_ETAT : Introuvable`. Les chemins à lecteur relatif (`C:x`) et `~` sont aussi traités comme relatifs. Cas improbables, mais l'erreur affichée reste lisible.
- Complexité : 0 constat.

Tests : `pytest` ciblé (dossier_etat, avancement_run, avancement_synthese, antigravity_plugin) 155 réussis ; `claude plugin test` 41 réussis ; `claude plugin validate --strict .` OK ; ruff OK.

## Story 3 — activation par un worktree d'état

Décision d'Anaël (option A) : au premier run d'un projet, la racine n'a pas les fichiers d'état et le mod restait éteint sans rien dire.

- Quand la racine n'a pas les deux fichiers et que `SUIVI_RUN_ETAT` n'est pas posé, le mod lance `git -C <racine> worktree list --porcelain` par `$.process.run` (délai de 5 s). Si un worktree sur une branche `chore/etat-run…` a les deux fichiers sous `_bmad-output/implementation-artifacts`, le mod est actif et lance le script sur la racine, qui choisit seul le dossier (story 2).
- Recherche négative : relancée au plus toutes les 5 min (`RELANCE_MS`). Trouvé, le worktree est vérifié à chaque cycle par deux `exists`, sans git ; ses fichiers disparus, la recherche repart. Git en échec, hors dépôt ou trop lent : inactif et silencieux. Projet changé pendant la recherche : résultat ignoré. Racine avec les fichiers, ou `SUIVI_RUN_ETAT` posé : aucun appel git du mod.
- Parseur `worktreesEtat` (`hooks/rendu.ts`) : CRLF, chemins Windows (avec espaces), worktree détaché ou prunable, dernier bloc sans ligne vide. Il n'existait pas côté TS ; le script Python garde le sien.
- Script : aucun changement. `main` contrôle déjà le dossier retenu par `dossier_etat` (depuis la story 2). Tests Python ajoutés : racine vide et worktree complet → sortie 0 et `dossier_etat` sur le worktree ; racine vide et seule une branche `feat/x` → code 2.
- Docs : `docs/suivi-run.md`, `modeles/run-autonome.md` (plus de « poser `SUIVI_RUN_ETAT` au premier run »). Le mod reste en 0.2.0 (non publiée).
- Étant donné une racine sans fichiers et un worktree `chore/etat-run-x` qui les a, alors le mod est actif et l'en-tête nomme le worktree ; un worktree `feat/x` est ignoré ; git en échec ou en délai : inactif sans erreur ; recherche négative : pas relancée avant 5 min ; racine avec les fichiers : aucun appel git.
- Tests : `plugins/suivi-run/tests/panneau.test.ts` (6 scénarios plus `SUIVI_RUN_ETAT` sans recherche et projet changé), `rendu.test.ts` (parseur), `tests/test_dossier_etat.py`.

### Revue de la story 3

#### Passe 1 (2026-12-17, SHA revu 57df1d1, CI absente : branche locale, tests ciblés en local)

Base à jour (`lot/0.31.0` = 997fe39, ancêtre de HEAD). Choix de dev-story validés : pas de git quand `SUIVI_RUN_ETAT` est posé (l'utilisateur a imposé le dossier, le script fait de même) ; worktree trouvé vérifié par deux `exists` sans git, recherche relancée s'ils disparaissent. La recherche tourne dans `lecture` (un seul cycle en vol), avec un délai de 5 s et un résultat ignoré si le projet a changé (REVIEW.md §4). Le mod peut retenir un autre worktree que le script s'il y en a plusieurs, mais il ne s'en sert que pour s'activer : c'est le script qui choisit le dossier lu.

- Important · medium · second avis 1 · corrigé : si les fichiers d'un worktree déjà trouvé manquaient un seul cycle (rebase, checkout), la recherche relancée aussitôt échouait et posait l'attente de 5 min. Le mod restait donc éteint jusqu'à 5 min, alors que la racine se rétablit au cycle suivant. Désormais, une recherche négative juste après une perte ne pose pas l'attente : la recherche suivante part 30 s plus tard, et seule une deuxième recherche négative la pose. Coût : un appel git de plus quand le worktree est vraiment retiré. Tests « fichiers du worktree absents un cycle » et « worktree retiré pour de bon » ; les deux échouent sur 57df1d1.
- Important · medium · second avis 2 · corrigé : trois tests ajoutés dans `panneau.test.ts` : une écriture dans le worktree relance le script, le panneau ne s'ouvre qu'une fois en plusieurs cycles, et le retrait du worktree désactive le mod puis relance la recherche.
- Nit · low · second avis 3 · corrigé : `rechercheInstant` vaut maintenant `undefined` quand aucune recherche n'a eu lieu, au lieu de la sentinelle `0`.
- Pre-existing · low · second avis 4 · reporté : un `force` (`/suivi-run`) qui arrive pendant un cycle en vol rend la promesse de ce cycle, sans relance forcée.
- Nit · low · second avis 5 · rejeté : `chore/etat-runner` passe le filtre par préfixe, comme dans le script (`startswith("chore/etat-run")`). Les deux restent alignés.
- Complexité : 0 constat (au plus un `git worktree list` toutes les 5 min sans résultat, deux `exists` par cycle une fois le worktree trouvé).

Tests : `claude plugin test` 53 réussis ; `claude plugin validate --strict .` OK ; `pytest` ciblé (dossier_etat, avancement_synthese) 28 réussis ; ruff OK.

#### Passe 2 (2026-12-17, SHA revu 43de285, CI absente : branche locale, tests ciblés en local)

Relu : `git diff 57df1d1..43de285`. La « perte récente » n'est pas un état stocké : elle se déduit de `worktreeEtat` au début de l'appel, et elle ne vaut que pour cet appel. Elle repart donc à zéro dès que `oublierWorktree` est appelé (projet changé), au rechargement du mod (état du module neuf), et elle n'est jamais lue quand `SUIVI_RUN_ETAT` est posé, puisque `worktreeActif` n'est alors pas appelé. Le nombre d'appels git reste borné. Racine sans worktree dès le départ : un appel, puis une attente de 5 min. Git en échec permanent : même chose, ou deux appels après une perte. Worktree qui apparaît et disparaît : un seul appel git par disparition réelle, rien tant qu'il est présent. Les tests sont probants : si l'on retire `|| perdu`, les deux tests de perte échouent. Le troisième vérifie l'attente à la milliseconde près (270 s sans appel, puis un appel à 300 s).

- Aucun constat nouveau.
- Complexité : 0 constat.

Tests : `claude plugin test` 53 réussis ; `claude plugin validate --strict .` OK ; mutation `|| perdu` retirée : 2 échecs attendus ; ruff OK.

## Hors lot

- Les préversions par epic (point 42).
- Accepter « 4a » ou « 6 » comme identifiants.
- La date du dernier commit d'état : la date de modification du fichier suffit pour savoir s'il est frais.

## Versions et chaîne

- agent-cost-kit 0.31.0, mod `suivi-run` 0.2.0 ; régénérer la sortie de référence du mod (`MAJ_SORTIE_SUIVI_RUN=1`).
- Les deux stories sont multi-couches : `dev-story` (Sonnet), puis `second-avis`, puis `reviewer`, l'une après l'autre.
