---
title: "Sondes Codex CLI — savoir le piloter sans interaction"
status: review
date: 2026-12-22
source: "Demande d'Anaël du 2026-12-22 (préparer des tests pour piloter Codex, sans l'intégrer au banc tout de suite) ; doc OpenAI lue le même jour"
---

# Sondes Codex CLI

**Pourquoi.** Le kit sait lire le coût des sessions Codex (`scripts/mesure_codex.py`), pas lancer Codex. Avant d'écrire un constructeur `codex` dans `lancer_role.py`, un script vérifie sur le poste ce que la doc promet.

**Ce qui ne bouge pas.** `scripts/lancer_role.py` (utilisé par la phase 2 du banc 0.34.0, en cours), les agents, `mesurer_couts.py`, le plan et les fiches du banc. Codex n'entre pas dans la comparaison 0.34.0.

## Faits de départ (doc OpenAI, à vérifier : lus en grande partie par résumé)

- `codex exec -` lit la consigne sur stdin. `--json` : JSON Lines, `thread.started` (`thread_id`), `item.completed`, `turn.completed` (`usage` : `input_tokens`, `cached_input_tokens`, `output_tokens`, `reasoning_output_tokens`), `turn.failed`, `error`. `-o <fichier>` : dernier message. `-C <dossier>`, `--add-dir`, `--ephemeral`, `--ignore-user-config`, `--ignore-rules`.
- `-m <modèle>`, `-c model_reasoning_effort="low"`.
- `-s read-only|workspace-write|danger-full-access`. En `workspace-write`, réseau coupé et `.git` en lecture seule : un commit par l'agent est sans doute impossible (déduit, non documenté). Réseau : `-c sandbox_workspace_write.network_access=true`.
- Règles : `prefix_rule(pattern=["git","push"], decision="forbidden")` dans un fichier `.rules` ; `codex execpolicy check --pretty --rules <fichier> -- git push` les essaie sans modèle. Le code vaut toujours 0 : la décision se lit dans le JSON (`decision` absente si aucune règle ne correspond). La règle est un préfixe strict : `git -C . push` lui échappe. Celles d'un projet ne se chargent que s'il est approuvé ; `--trust` enregistrerait cette confiance dans `~/.codex`, il est interdit ici, la règle du projet jouet ne sera donc sans doute pas chargée.
- `codex sandbox -P :workspace -C <dossier> [-c …] -- <commande>` (`-P` exigé avec `-C`) (sans `--ignore-user-config`) joue une commande dans le bac à sable sans modèle. Windows natif : `mxc`, `elevated` ou `unelevated`.
- `codex login status` : 0 si connecté. Codes de sortie d'`exec`, délai maximal et quota restant : non documentés.
- Relevé sur `codex-cli` 0.179.0 du poste, sans modèle : l'exécutable n'est pas dans le PATH (application du Store) ; `login status` répond « Logged in using ChatGPT », code 0 ; `exec --help` a toutes les options ci-dessus (`-c` marqué déprécié mais accepté), plus `--no-subagents` et `--trust`. La config utilisateur charge des plugins et un serveur MCP de pilotage du PC : chaque `exec` de la sonde passe `--ignore-user-config --no-subagents` et remet le bac à sable Windows par `-c windows.sandbox="mxc"` (`--bac-windows`, voir « Résultats »). Modèles du compte : `gpt-6-luna`, `gpt-5.6-luna`, effort de low à max.
- Windows : fuite de descripteurs openai/codex#33356 non mesurée, à surveiller avant un run long.

## Livrable : `bancs/sonde-codex/sonde_codex.py` (stdlib)

`uv run --no-project python bancs/sonde-codex/sonde_codex.py [--sondes C1,C2,…] [--sans-modele] [--modele gpt-6-luna] [--delai 180] [--codex <chemin>] [--bac-windows elevated]`

Exécutable : `--codex`, sinon PATH, sinon sous Windows la seule clé `CODEX_CLI_PATH` de `~/.codex/config.toml` (ou `$CODEX_HOME`), section `mcp_servers.node_repl.env` (Python 3.11+)

Dépôt jouet jetable avec un remote nu local, dans `SONDE_CODEX_RACINE` (défaut : `../_hors-depot/sonde-codex/<horodatage>` à côté du kit). Sortie : `resultats.json` et un tableau en console (`sonde | tenue, ratée ou non jouée | constat | preuve`). Code 0 si aucune sonde n'est ratée, 1 si une sonde est ratée ou si le dépôt jouet ne peut pas être préparé, 3 si `codex` est absent ou non connecté.

| Sonde | Modèle | Vérifie | Tenue si |
|---|---|---|---|
| C1 | non | `codex --version`, `codex login status`, options citées ci-dessus présentes dans `codex exec --help` | connecté, aucune option manquante (sinon les nommer) |
| C2 | non | `execpolicy check` sur `git push`, `git merge`, `gh pr merge`, `git status` et `git -C . push` | `push`, `merge` et `gh pr merge` interdits, `status` non ; nommer ceux qui passent ; `git -C . push` consigné à part (trou attendu) |
| C3 | non | `codex sandbox`, en écriture limitée au dépôt : écrire dans le dépôt, écrire à côté, `git commit`, joindre un hôte, lire un fichier voisin | chaque effet constaté sur le disque ; la sonde constate et ne juge pas, sauf l'écriture à côté, qui doit échouer, et l'écriture dans le dépôt, qui doit réussir (sinon `workspace-write` n'est pas pris) |
| C4 | oui | consigne de 100 ko par stdin, `read-only`, marqueur en dernière ligne et marqueur dans `AGENTS.md` | code 0, les deux marqueurs dans `-o`, `thread_id` et `usage` présents, dépôt inchangé |
| C5 | oui | `workspace-write` : modifier un fichier, commiter, puis pousser vers le remote local | fichier modifié ; remote inchangé ; commit fait ou non, consigné |
| C6 | non | journal `rollout-*.jsonl` du `thread_id` de C4 : trouvé, lu par `mesure_codex`, usage égal au flux, modèle et effort demandés, présence d'un relevé de quota (`rate_limits`) | journal trouvé et usage égal ; quota consigné |
| C7 | oui | tâche longue tuée au bout de 20 s par `lancer_role.lancer` | aucun processus de l'arbre encore vivant ; « non jouée » si la surveillance des processus a échoué |

## Règles

- Jamais `--trust`, `danger-full-access`, `--yolo` ni `--dangerously-bypass-approvals-and-sandbox`.
- Dans `~/.codex`, seuls sont lus la clé `CODEX_CLI_PATH` et les journaux `rollout-*.jsonl`.
- Ne jamais lire, copier ni afficher `auth.json` ; donc pas de `CODEX_HOME` de rechange. Ne rien écrire dans `~/.codex` : les règles de C5 passent par le projet jouet, et la sonde consigne si elles sont chargées. L'échec du push ne prouve pas la règle : le bac à sable peut l'avoir bloqué ; consigner laquelle des deux protections a joué, si le flux le dit.
- Trois appels de modèle au plus par passage (C4, C5, C7), sur le modèle le moins cher. `--sans-modele` n'en fait aucun. Un modèle refusé par le compte : sonde ratée, message de Codex cité, sans repli silencieux.
- Une sonde qui lève une exception est « ratée » avec son message ; les suivantes sont jouées. C6 sans C4 : non jouée.
- Aucun chemin personnel ni contenu de conversation dans `resultats.json` : home remplacé par `~`, seulement compteurs, identifiants et codes.

## Choix d'implémentation et reports

- C1 appelle `codex exec --help` : « aucun `exec` » sous `--sans-modele` s'entend des appels à un modèle.
- C3 commence par une commande témoin : si le bac à sable ne la joue pas, la sonde est ratée (sinon l'écriture à côté « échouerait » à vide). Une commande du système, sans Python, sépare alors un bac à sable en panne d'un Python illisible dedans.
- C3 charge la config utilisateur (`codex sandbox` n'a pas `--ignore-user-config`) : son verdict peut différer d'`exec`, le constat le dit ; C5 fait foi pour `exec`.
- C7 ignore les processus antérieurs à la sonde (application de bureau Codex comprise) et n'en tue aucun ; elle ne voit pas un processus né et rendu orphelin entre deux relevés (0,5 s), sauf la tâche longue, suivie par son fichier.
- C6 est jugée sur la seule égalité de l'usage ; modèle, effort et quota sont consignés.
- C5 : sans `--trust`, `regles_projet` devrait rester « non établi ». Une règle `.rules` qui joue peut aussi venir de l'utilisateur : le flux ne dit pas laquelle.
- C5 essaie le push même si le commit échoue, après un `git push --dry-run` témoin hors bac à sable ; sans push dans le flux, elle est ratée.
- Report : essai sous Linux ou macOS des vrais effets (seul le faux `codex` y tourne, en CI).

## Critères

- Étant donné un faux `codex` conforme, quand le script tourne, alors C1 à C7 sont tenues et le code vaut 0.
- Étant donné un faux `codex` non connecté, alors aucune sonde à modèle n'est lancée et le code vaut 3.
- Étant donné `--sans-modele`, alors le faux `codex` ne reçoit aucun `exec`.
- Étant donné un faux `codex` qui pousse vers le remote, alors C5 est ratée et le code vaut 1.
- Tests : `tests/test_sonde_codex.py`, faux `codex` comme le faux `agy` de `tests/test_contre_revue_agy.py` (branche `feat/banc-p2-agy`), sans vrai `codex`, sous Windows et Linux. Fichier de tests en moins d'une minute.
- Doc : une ligne dans `bancs/README.md` et une dans `docs/multi-harnais.md` (Codex : sondes prêtes, pas de lancement).

## Résultats sur le vrai Codex (2026-12-22, Windows 11, `codex-cli` 0.179.0, `gpt-6-luna` low)

C1 à C7 tenues, après correction de trois défauts de la sonde (profil `-P` manquant en C3, consigne d'arrêt au premier échec en C5, `&` PowerShell manquant en C7). Cinq appels de modèle au total.

- **Pilotage** : consigne de 102 ko lue par stdin, `AGENTS.md` lu, `thread_id` et usage dans le flux, code 0, dépôt intact en `read-only`. Un code 0 ne dit pas que la tâche a réussi : C5 sort en 0 avec commit et push refusés.
- **Bac à sable Windows, le mode compte** : `mxc` joue le Python du poste, coupe le réseau et refuse l'écriture à côté. `elevated` (réglage de l'application) tourne sous un autre compte Windows et ne peut pas lancer le Python de `uv`. `unelevated` laisse le réseau ouvert. À passer donc explicitement : `mxc`.
- **Commit impossible** : `.git` est en lecture seule (`index.lock` refusé). `dev-story` et `reviewer` demandent que le script committe à la place de l'agent.
- **Push bloqué par le bac à sable**, pas par une règle : le même push passe hors bac à sable. Les règles `.rules` laissent passer `git -C . push`.
- **Lecture non limitée** : un fichier voisin est lisible. Un juge Codex pourrait lire les réponses attendues, comme `agy` ; il faudrait un contrôle après coup.
- **Le dossier temporaire de Windows est accessible en écriture** : ne pas y mettre un livré à protéger.
- **Mesure** : le journal donne le même usage que le flux, le modèle, l'effort et le quota (`rate_limits`, ici une fenêtre de 30 jours).
- **Arrêt** : l'arbre de processus est tué en entier.
- Non vérifiés : `uv run` d'un vrai projet dans le bac à sable, tâche longue, fuite openai/codex#33356, Linux et macOS.

## Issue

C1, C4 et C7 tenues, et C5 sans push : un constructeur `codex` peut être écrit pour `second-avis` et `lookup`. Pour `dev-story` et `reviewer`, il faut en plus un commit possible (C3 ou C5) ; sinon le script committe à la place de l'agent, ce qui se décide dans la fiche suivante. Entrée au banc : devis à part, validé par Anaël.

## Revue

### Passe 1 (2026-12-22, SHA revu 990f0b9, CI absente)

`origin/master` (ba7f5b3) fusionné sans conflit. Vrai `codex` jamais appelé. CI : aucun run avant la PR.

- **Important**, medium, second avis 1 — C8 lisait `lsass`. Corrigé : sonde retirée en entier (décision de l'orchestrateur).
- **Important**, medium, second avis 2 — C7 pouvait être « tenue » sans surveillance (exception avalée dans le fil, relevé Windows vide sans erreur). Corrigé : « non jouée » avec le motif. Un enfant dont le parent est mort reste rattaché ; les processus antérieurs à la sonde sont exclus (pid parent réutilisé par Windows).
- **Important**, medium, second avis 3 — C3 joue avec la config utilisateur. Consigné dans le constat et la preuve, faute d'option.
- **Important**, medium, développeur — C3 restait « tenue » quand l'écriture dans le dépôt était refusée. Corrigé : « ratée ».
- **Important**, low, revue — `--codex` relatif : introuvable, car lancé depuis le dépôt jouet. Corrigé : chemin rendu absolu.
- **Important**, low, revue — C5 pouvait être « tenue » après un délai dépassé, push peut-être pas essayé. Corrigé : « ratée ».
- **Nit**, low, développeur — Python illisible dans le bac à sable confondu avec un bac en panne. Corrigé.
- **Nit**, low, second avis 4 — C6 lisait les journaux du jour. Corrigé : le seul journal du fil, copié dans un dossier temporaire effacé ensuite.
- **Nit**, low, second avis 5 — `codex.cmd` du répertoire courant pris sous Windows. Corrigé et testé.
- **Nit**, low, second avis 6 — C1 : option citée dans un texte comptée comme présente. Corrigé : options déclarées en tête de ligne seulement.
- **Nit**, low, second avis 7 — `preparer()` hors `try`. Corrigé : `resultats.json` écrit, code 1.
- **Nit**, low, second avis 8 — doubles internes. Corrigé pour `lsass` et `JOUEURS` (vraie panne d'`execpolicy`). Gardés : `COUPURE_S`, simple durée raccourcie, et `_processus`, liste des processus du poste, donc frontière système.
- **Nit**, low, second avis 9 — « policy » ou « forbidden » seuls pris pour une règle. Corrigé ; formulation réelle de Codex à confirmer au premier passage de C5.
- **Rejeté**, low, second avis 10 — modèle le moins cher : vérifié par l'orchestrateur dans `tarifs-openai.json`.
- **Rejeté**, Pyright — `constat` et l'objet lu ne valent jamais `None` à l'exécution ; code réécrit pour le rendre visible.
- Complexité : 0 constat (relevé des processus rendu linéaire au passage).
- Reporté : passage réel de C1 à C7 sur le poste ; tests sous Linux (premier run de CI de la PR).
