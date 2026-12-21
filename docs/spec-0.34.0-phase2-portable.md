---
title: "0.34.0 — pilote portable de la phase 2 du banc multi-harnais"
status: review
date: 2026-12-21
source: "Demande d'Anaël du 2026-12-21 : jouer la phase 2 ce soir depuis un PC portable Windows, sans accès à la tour ; devis de la phase 2 validé le même jour"
---

# Spec 0.34.0 — pilote portable de la phase 2

## Objet

La phase 2 de `docs/spec-0.34.0-multi-harnais.md` (R0 et M1, rejugement de R1, 18 contre-revues Neon Medium) doit pouvoir se jouer depuis un autre poste. Le pilote de la phase 1 et les entrées de la 0.33.0 sont hors dépôt, sur la tour, avec des chemins personnels en dur. Ce lot les remplace par `bancs/phase2-0.34.0/`, qui se reconstruit depuis GitHub.

## Livré

- `bancs/phase2-0.34.0/banc_p2.py` (stdlib, Python 3.10) : `verifier-poste`, `plan`, `prep`, `run`, `statut`, `antigravity`, `bilan`. Racine de travail par `BANC_P2_RACINE` (défaut `../_hors-depot/banc-0.34.0-p2` relatif au dépôt), journal par `BANC_JOURNAL`.
- `plans/P2.json` : plan figé, graine 342, régénérable à l'identique.
- `r1/` : les 6 `livre.patch` R1 de la 0.33.0 (`P2-phase1`, essais 1 à 3), relus (aucun secret, aucun chemin personnel ; seules des clés factices de test y figurent), et `r1.json` (SHA, coût, oracles d'origine).
- `README.md` : pas-à-pas du portable, garde-fous, prompt de la session de nuit.
- `tests/test_banc_p2.py` : tests à sec (faux `claude` et `vibe`, dépôts locaux en guise de GitHub, vrais `lancer_role.py` et `mesurer_couts.py --appels`).

## Protocole repris

Protocole de chaîne de la 0.33.0 : clone jetable sans remote, `main` locale à la base, spec tronquée hors clone, `.git/banc-shas.txt`, `git cherry` des commits du dev, aucun merge, oracles du dépôt, empreinte hors clone (config Vibe, specs d'entrée, état Git du kit), `livre.patch`. Rapport du rôle claude repris de la sortie standard quand le fichier manque (écart 16). Horloge lue par Python (écart 17).

## Choix propres à ce lot (à relire)

1. **Délai du `dev-story` Vibe de M1** : l'orchestrateur reçoit `BASH_MAX_TIMEOUT_MS=4200000` et lance `lancer_role.py` au premier plan avec ce délai ; à défaut, en arrière-plan avec attente de `appel.json`.
2. **Fiches du juge** : données à Neon en annexe de `spec_file` (seul canal du script Antigravity, comme l'écart 8), f08 exclue.
3. **Plafond** : 37 $ dont 16 $ réservés aux contre-revues ; le pilote n'ouvre plus de chaîne au-delà de 21 $, chaînes en vol comptées à leur `max_price`, alerte à 13,60 $. Arrêt aussi à 90 % d'une fenêtre de quota (`quota.json`), sans relevé de quota lisible (sauf `--sans-quota`), et à 3 Go de pool non paginé (seuil de la spec, `BANC_P2_SEUIL_POOL_GO`).
4. **Ordre** : graine 342 (phase 1 : 340). Contre-revues mêlées entre configurations, en deux sessions de 9.
5. **Rejeu** : un essai à rejouer l'est une fois automatiquement à la relance de `run`, jamais sur incident de protocole ; au-delà, `--rejouer`.

## Non vérifié à sec

- ~~Que l'orchestrateur Opus sous `claude -p` puisse lancer les sous-agents du kit par l'outil Agent.~~ Vérifié en réel le 2026-12-21 vers 13 h : sur le dépôt jouet, l'orchestrateur lancé par `lancer_role.py` (allowlist actuelle) a appelé le sous-agent `agent-cost-kit:lookup` par l'outil Agent (transcription `subagents/agent-*.jsonl` présente).
- La connexion de Vibe : aucune commande d'état sans appel de modèle (README, étape 1).
- Que `BASH_MAX_TIMEOUT_MS` soit pris en compte par la version de Claude Code du portable.
- Les oracles réels (`uv sync` et suites des deux dépôts) sur le portable, et le coût réel mesuré par `--appels` (sous-agents Claude et session Vibe imbriquée).
- Le pool non paginé par `Win32_PerfRawData_PerfOS_Memory` (la tour lisait la même grandeur par une autre voie).

## Reports

- Dépouillement automatique (Q(X) par fiche jugée) : fait à la main par la session selon la règle de décision, pas par le pilote.
- Ligne dans le tableau de `bancs/README.md` : non ajoutée, le tableau des 10 questions est figé par `tests/test_docs_vibe.py`.

## Revue

### Passe 1 (2026-12-21, SHA revu 5860408, CI absente)

CI de branche : aucune (`ci.yml` ne joue que `pull_request` et `push` sur `master`, pas de PR). Branche rebasée sur `origin/master` (3 commits, sans conflit). Second avis (Haiku) repris un par un.

- Rejeté · high · second avis 1 · `lancer_role.py:45`, Agent absent de l'allowlist : réfuté par l'essai réel de 13 h (sous-agent lancé par l'outil Agent sous l'allowlist actuelle). `lancer_role.py` inchangé ; « Non vérifié à sec » mis à jour.
- Important · medium · second avis 2 · corrigé · plafond compté sur les chaînes finies seulement : avec `--workers 2`, une chaîne partait alors que l'autre pouvait porter le cumul au-delà de 21 $. Le `max_price` de chaque chaîne en vol (6 $, 8 $ en M1) est réservé ; une chaîne bloquée par la seule réserve attend la fin des chaînes en vol au lieu d'arrêter le run.
- Important · medium · second avis 3 · corrigé · `cout_usd` None compté 0 sans incident : incident « coût non mesuré », compté à la réserve dans le cumul et dans les rejeux reportés. Un clone en échec (aucun modèle lancé) vaut 0 $.
- Important · medium · second avis 4 · corrigé · `run` rejouait sans limite les essais à rejouer, y compris un manquement au protocole (qui aurait effacé un disqualifiant du `resultat.json`) : rejeu automatique une fois (`rejeux`, `incidents_precedents`, colonnes de `bilan.csv`), jamais sur incident de protocole, sinon `--rejouer`. README et prompt de nuit alignés.
- Important · medium · second avis 5 · corrigé · sans `quota.json`, aucun arrêt à 90 % : arrêt « quota inconnu » (code 3), option explicite `--sans-quota` documentée (relevé `/usage` par la session). Mod `suivi-run` ajouté à l'installation ; `verifier-poste` signale le fichier absent.
- Important · medium · second avis 6 · corrigé · seuil de pool remis à 3 Go (spec, « Calendrier »), réglable par `BANC_P2_SEUIL_POOL_GO`.
- Nit · low · second avis 7 · corrigé · `--only` par identifiant exact (inconnu : code 64) ; exception d'un essai consignée en incident (`resultat.json` à rejouer, coût à la réserve) sans couper le run ; `antigravity` écarte un livré au diff vide ; `verifier-poste` contrôle `gh auth status` et `claude auth status` (JSON `loggedIn`, sans appel de modèle) ; Vibe documenté comme non vérifiable sans appel. Tests ajoutés pour 2 à 5 et ces cas.
- Nit · low · revue · corrigé · `lit_json` rend `{}` pour un JSON qui n'est pas un objet (un `quota.json` en liste faisait planter le garde-fou).
- Reporté · revue · vérification réelle sur le portable : un essai complet R0 et M1 avec `quota.json` du mod, et le coût mesuré par `--appels` (non jouable ici sans appel de modèle).

### Passe 2 (2026-12-21, SHA revu de66894, CI absente)

CI de branche : aucune (pas de PR, `ci.yml` limité à `master`). Branche à jour sur `origin/master` (551d7f5). Seuls les correctifs de la passe 1 (5860408..de66894) sont relus.

- Important · medium · revue · corrigé · `quota_haut` bloquait sur une fenêtre à 90 % même après sa `remise` : le mod `suivi-run` ne réécrit `quota.json` qu'au rendu d'une session interactive, donc à la relance de nuit après la remise un relevé périmé pouvait arrêter le run à tort (code 3 en boucle). Une fenêtre dont la `remise` ISO est passée ne bloque plus (règle de `modeles/run-autonome.md`) ; remise absente ou illisible : le relevé vaut toujours. Test `test_quota_remise_passee_ne_bloque_pas`.
- Important · medium · revue · corrigé · exception d'un essai après l'archivage de son rejeu : `essai_en_echec` ne retrouvait plus l'ancien `resultat.json` (déplacé), d'où `rejeux` remis à 0 (rejeu automatique sans fin, une fois par relance) et coût précédent sorti du cumul (plafond sous-estimé). `exec_essai` transmet le report (`rejeux`, `rejeux_precedents`, `incidents_precedents`) au gestionnaire d'exception. Test `test_exception_apres_archivage_garde_le_report`.
- Vérifié sans constat : réserve des chaînes en vol (attente sous `Condition`, réveil à chaque fin, pas d'interblocage à 2 workers ; une chaîne seule part toujours si le cumul est sous 21 $), préfixes de `PROTOCOLE` égaux aux libellés des incidents, `--only` exact, clone R1 commité (diff non vide pour `antigravity`), `verifier-poste` (`gh`/`claude auth status`), `lit_json`.
- Nit · low · revue · reporté · un essai dont seul le coût n'est pas mesuré est rejoué une fois (clone livré supprimé, chaîne repayée) : choix conservateur de la passe 1, à revoir si `mesurer_couts --appels` échoue sur le portable.
- Pre-existing · low · revue · noté · un essai tué en cours (poste éteint) n'écrit pas de `resultat.json` : son coût réel n'entre pas au cumul. Relever `/usage` au réveil, comme le prévoit le prompt de nuit.

### Passe 3 (2026-12-21, SHA revu b0075e6, CI absente)

CI de branche : aucune. Branche non rebasée : 3 commits de retard sur `master` (551d7f5, PR 139, `lancer_role.py` et ses tests seulement, disjoints du banc) ; rebase non fait pour pousser sans force. Seul le diff de66894..b0075e6 est relu.

- Vérifié sans constat · `remise_passee` : `quota.json` écrit par `toISOString()` (suffixe `Z`), comparaison en UTC conscient, donc indépendante du fuseau du portable ; décalage explicite (`+01:00`) correct ; heure naïve lue en UTC (cohérent avec l'écrivain, cas hypothétique). Remise `null`, vide, illisible ou en millisecondes : le relevé bloque toujours (prudent, conforme à `modeles/run-autonome.md`). Une autre fenêtre à 90 % dont la remise est future bloque encore.
- Vérifié sans constat · report d'`exec_essai` : rempli avant le `shutil.move`, local à chaque essai (pas d'état partagé entre workers) ; exception avant l'archivage : l'ancien `resultat.json` prime (`elif`), pas de double comptage.
- Tests : `test_banc_p2`, `test_docs_vibe`, `test_vitrine`, `test_banc_vibe`, `test_lancer_role` (91 réussis), `ruff` propre. Aucun correctif.
