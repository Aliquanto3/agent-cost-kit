---
title: "0.34.0 — contre-revues de la phase 2 par Antigravity CLI (agy)"
status: review
date: 2026-12-22
source: "Demande d'Anaël du 2026-12-22 : adapter les contre-revues à agy, pour éviter deux sessions Antigravity ouvertes à la main"
---

# Contre-revues de la phase 2 par `agy`

## Objectif

`banc_p2.py antigravity` prépare 18 contre-revues, puis écrit deux prompts à coller à la main dans l'application. Ajouter une commande qui joue ces mêmes contre-revues sans interaction, par `agy` 1.6.1. Les 18 passent par le même outil (R0, M1 et R1), pour que le juge reste identique d'une configuration à l'autre.

## Faits vérifiés sur le poste (2026-12-22, agy 1.6.1, Windows 11)

- `agy --input-format stream-json --output-format stream-json --model <slug> --settings <fichier> --print-timeout <n>s` lit sur stdin une ligne `{"event":"user","message":{"content":"…"}}`, puis rend un flux JSONL sur stdout. Le premier événement est `{"event":"init","conversation_id":…,"init":{"model":…}}`, le dernier `{"event":"result","result":{"conversation_id","status","response","usage",…}}`. `status` vaut `SUCCESS` en cas de réussite ; `ERROR`, `CANCELED`, `INTERRUPTED`, `INVALID`, `WAITING`, `RUNNING` sinon.
- Avec `permissions.deny` = `write_file(*)` et une règle `command(regex:git (commit|push|…)( .*)?)`, l'écriture par l'outil et `git commit` sont refusés ; `git status`, `git log` et `uv run` passent sans invite. Un refus n'arrête pas l'appel (code 0). `python` nu échoue dans ce contexte : `uv run python`.
- `--mode plan` ajoute `/plan` au prompt et change la tâche : ne pas l'utiliser. Ne pas passer `--mode`.
- La transcription est dans `~/.gemini/antigravity-cli/brain/<conversation_id>`, au format que `mesurer_couts.appels_antigravity` lit déjà (coût vérifié).
- `agy usage --json` rend `command.data.groups[]`, avec `name` (« Gemini Models », « Claude and GPT models ») et `buckets[]` (`window` : `weekly` ou `5h`, `remaining_fraction`, `reset_time` ISO, absent si la fenêtre est pleine).
- `agy` n'est pas toujours sur le PATH : repli sur `%LOCALAPPDATA%\agy\bin\agy.exe`.

## Contraintes

- Ne changent pas : la règle de décision, le plan, les fiches, `consigne-contre-revue.md`, `banc_contre_revue_antigravity.py`, les agents du kit, `spec_et_fiches`. La commande `antigravity` reste, comme repli manuel, avec la même sortie.
- Même contenu de consigne que `banc_contre_revue_antigravity.py` : corps de `plugins/antigravity/agents/second-avis.md` (sans frontmatter), puis « Lis la consigne … et applique-la exactement », le worktree, le diff à lire par `read_file`, la spec. Seule la fin change : le rapport complet est la réponse finale.
- La consigne est copiée dans le dossier de la contre-revue, et seul ce dossier est ajouté par `--add-dir` : le juge ne doit pas voir `verite-terrain.json` ni les autres livrés. Répertoire courant : le clone.
- `useG1Credits: false` dans les réglages d'appel : jamais de crédits payants. Jamais `--dangerously-skip-permissions`.
- Code dans un nouveau module `bancs/phase2-0.34.0/contre_revue_agy.py` (stdlib, Python 3.10), qui réutilise `banc_p2` et `mesurer_couts` ; dans `banc_p2.py`, seulement l'extraction de la préparation commune, l'aiguillage de la commande et l'avis de `verifier-poste`.
- Aucun vrai `agy` dans les tests : faux exécutable, comme pour `claude` et `vibe`.

## Comportement attendu

Commande : `banc_p2.py contre-revues <plan> [--only ID,…] [--rejouer] [--modele gemini-4-neon-medium]`.

1. **Ordre** : celui de `plan["contre_revues"]`, une à la fois. Les livrés sans clone ou au diff vide sont listés et sautés.
2. **Sortie** : `out/cr-<story>-<étiquette>-e1.json`, mêmes champs que le script actuel (`story`, `etiquette`, `palier`, `modeles_reels`, `essai`, `conversation_id`, `total_cost_usd`, `erreur`, `result`), plus `outil` (`agy <version>`), `duree_s`, `quota_avant`, `quota_apres`, `incidents`. Flux, stderr, stdin et réglages gardés dans le même dossier `antigravity/<id>/`.
3. **Échec** (code non nul, délai, `status` autre que `SUCCESS`, réponse vide, modèle réel différent du modèle demandé) : JSON écrit sous `out/echec-…json`, jamais `cr-*`, pour que `bilan` ne le prenne pas pour une contre-revue. Le run continue. Trois échecs de suite l'arrêtent (code 3).
4. **Reprise** : une contre-revue réussie est sautée ; un échec est rejoué à la relance ; `--rejouer` refait aussi les réussies, l'ancien JSON étant renommé pour ne plus répondre à `cr-*.json`, et son coût restant au cumul.
5. **Quota** : relevé avant chaque contre-revue, groupe Gemini. Arrêt (code 3) si une fenêtre a 10 % ou moins de reste, avec la fenêtre et l'heure de remise ; arrêt aussi si le quota est illisible.
6. **Plafond** : 37 $ pour toute la phase, chaînes comprises. Pas de nouvelle contre-revue si les chaînes, les contre-revues déjà payées (échecs compris) et une réserve de 1 $ dépassent ce plafond. Un coût non mesuré est un incident, compté 1 $.
7. **Clone intact** : `HEAD` et `git status --porcelain` comparés avant et après. Tout écart est un incident consigné et affiché, sans nettoyage automatique.
8. **Délai** : 30 min par contre-revue, réglable par `--delai` ; à l'expiration, tout l'arbre de processus est tué.
9. **Journal** : une ligne par contre-revue par `journal_append` (rôle `juge`, harnais `antigravity`).
10. **`verifier-poste`** : dit si `agy` est présent et connecté (`agy login --status`), sans que son absence rende le poste non prêt.

## Critères d'acceptation

- Étant donné 6 livrés R1 et des chaînes au diff vide, quand la commande tourne avec un faux `agy`, alors 6 `cr-*.json` existent, dans l'ordre du plan, et `bilan` les retrouve.
- Étant donné un quota Gemini à 8 % sur 5 h, alors aucun appel de modèle ne part, le code est 3 et l'heure de remise est affichée. Le groupe Claude à 0 % ne bloque pas.
- Étant donné un `status` `ERROR`, une réponse vide ou un modèle réel différent, alors `echec-*.json` est écrit, `cr-*.json` ne l'est pas, et la relance rejoue cette contre-revue seule.
- Étant donné un faux `agy` qui crée un fichier dans le clone, alors l'incident « écriture dans le clone » est consigné et le fichier est laissé en place.
- Étant donné une réponse avec accents et `→`, alors elle est relue à l'identique sous Windows (UTF-8 partout).
- Étant donné des chaînes et contre-revues qui totalisent 36,50 $, alors aucune nouvelle contre-revue ne part.
- Étant donné un appel plus long que le délai, alors aucun processus fils ne reste et l'échec est consigné.
- La consigne n'est jamais dans la ligne de commande ; les réglages d'appel contiennent `write_file(*)` en refus et `useG1Credits` à `false`.

## Documentation

`bancs/phase2-0.34.0/README.md` (étape 5 : la commande d'abord, les prompts manuels en repli ; tableau des fichiers ; garde-fous ; étape 5 du prompt de nuit) et l'écart 21 dans `docs/banc-multi-harnais.md` : contre-revues de la phase 2 par `agy` au lieu de `run_workflow`, même modèle et même consigne, les 18 par le même outil ; les chiffres Neon de la phase 1 viennent, eux, de l'application.

## Rapport de développement (2026-12-22)

- Livré : `bancs/phase2-0.34.0/contre_revue_agy.py` ; `preparer_revues`, aiguillage et avis dans `banc_p2.py` ; `tests/test_contre_revue_agy.py` ; README et écart 21. Tests ciblés (48 avec `test_banc_p2.py`) et ruff verts, sur Windows ; aucun vrai `agy` appelé.
- Choix : le `--add-dir` porte sur `antigravity/<id>/entree/` (devenu `entree-juge/<id>/` à la revue), pour qu'un rejeu ne montre pas au juge les sorties précédentes. Flux, stderr, stdin, réglages et `echec-*.json` sont horodatés : aucun coût ni trace écrasé. `--delai` en secondes ; `--print-timeout` vaut le délai plus 60 s. L'arbre de processus est tué par `lancer_role.lancer`.
- Non vérifié sur le vrai `agy` : le code de `agy login --status` hors connexion (0 est lu comme « connecté »), et les noms de champs d'`agy usage --json` au-delà de la fiche. À sonder au premier appel réel (`--only`).
- Report : le coût d'un sous-agent que le juge lancerait malgré la consigne n'est pas compté (seule sa conversation l'est).

## Revue

### Passe 1 (2026-12-22, SHA revu ec179d1, CI absente)

Base à jour (`origin/master` 450524e, 0 commit de retard). Vrai `agy` jamais appelé pendant la revue ; « vérifié » renvoie aux essais de l'orchestrateur sur `agy` 1.6.1.

- **Important**, medium, second avis 1 — isolement du juge : `read_file` atteignait `verite-terrain.json`, les autres verdicts et les autres clones. Corrigé : entrée dans `entree-juge/<id>/`, vidée à chaque appel ; `read_file` refusé sur les dépôts du kit (worktrees compris), les clones de travail voisins des deux projets, et toute la racine sauf le clone jugé et son entrée. Racine placée dans un dépôt interdit : code 64.
- **Important**, medium, second avis 2 — `git -C x commit` et `git -c k=v commit` passaient. Corrigé : `git( .*)? (…)( .*)?` (vérifié ; `git log` et `git diff` passent).
- **Important**, medium, second avis 2 — `uv run python -c "open(…)"` lit et écrit partout, sans trace. Corrigé par détection : les paramètres d'outils du flux sont relus après l'appel, un chemin interdit ou `verite-terrain` donne l'incident « isolement du juge », avec « (refusé) » si `agy` a bloqué. Contrôle essayé sur le flux réel de l'essai de l'orchestrateur : les deux accès sont trouvés, le premier marqué refusé. Limite : un chemin construit par le code du juge échappe au contrôle.
- **Important**, medium, orchestrateur — `--modele` acceptait un modèle Claude alors que seul le quota Gemini est lu. Corrigé : code 64 hors `gemini-*`.
- **Important**, low, second avis 5 — deux `contre-revues` en parallèle payaient deux fois. Corrigé : verrou de l'OS sur `contre-revues.lock`, libéré à la mort du processus ; code 3.
- **Nit**, low, second avis 3 — `tests/test_contre_revue_agy.py` lancé seul échouait à l'import. Corrigé.
- **Nit**, low, second avis 4 — option sans valeur, ou `--delai`/`--workers` non entier : traceback. Corrigé : code 64 (vaut aussi pour `run`).
- **Nit**, low, second avis 6 — nom de modèle affiché différent du slug : rejeté, égalité vérifiée pour `gemini-4-hydrogen-low`. `agy login --status` : vérifié connecté ; hors connexion, reporté (se déconnecter, puis `verifier-poste` doit dire « NON connecté »).
- **Nit**, low, relecteur — reporté : non vérifié que le refus `read_file` couvre `list_dir`, `grep_search` et `find_by_name`, ni la forme sans lettre de lecteur pour une racine hors de `C:`. Le contrôle du flux couvre ces outils. À lire au premier appel réel (`--only`).
- Portabilité Linux : relue, non exécutée (ni WSL ni Docker disponibles). Faux `agy` à shebang, `LOCALAPPDATA` absent géré, verrou `fcntl`, chemins sans lecteur. À confirmer par la CI de la PR.
- Complexité : 0 constat (flux relu une fois par appel).

### Passe 2 (2026-12-22, SHA revu 1bfda96, CI absente)

Correctifs de la passe 1 seulement (`git diff ec179d1..HEAD`), base à jour (0 commit de retard). Vrai `agy` jamais appelé.

- **Important**, medium, relecteur — faux incident « isolement du juge » sur une revue saine : `cd src && cat ../tests/x.py`, un `Cwd` dans un sous-dossier ou `rg "from '../utils'"` étaient lus comme un accès à `racine/clones/…` (reproduit). Corrigé : chemins relatifs résolus depuis `Cwd`, et ignorés si leur premier dossier hors du clone n'existe pas ; les jokers et les vrais voisins restent signalés. Limite : `cd src && ls ..` reste signalé à tort. Le nom du paramètre `Cwd` n'a pas été vu dans les flux réels relevés : s'il diffère, le repli est le clone.
- **Nit**, low, relecteur — rejeté : le refus Git bloque aussi une lecture dont un argument est un de ces mots (`git log --grep add`). Un refus n'arrête pas l'appel, le diff est déjà fourni.
- Refus de lecture : aucun ne couvre le clone jugé, son `.venv`, son entrée ni un de leurs parents ; aucun nom de clone du plan n'est préfixe d'un autre.
- Verrou : pilote tué avec un processus fils encore vivant, verrou repris aussitôt (essayé sous Windows). Sous Linux, relu seulement : descripteur non hérité.
- README : cohérent avec `entree-juge/`. Portabilité Linux des chemins et des tests : relue, non exécutée.
- Complexité : 0 constat.

## Essai réel (2026-12-22, hors résultats officiels)

`contre-revues --only P2/R1/usine-6-12/e1` avec le vrai `agy` (lancé en 1.6.1, passé seul en 1.6.2 dans la matinée), Neon Medium, racine et journal à part :

- Code 0, 251 s, 0,66 $ en équivalent API, 5,2 points de la fenêtre de 5 h et 0,7 point de la semaine. Rapport complet, fiches f04 à f07 jugées PRESENT, clone intact, aucun incident ; les 22 lectures et 16 commandes du flux, relues, restent dans le clone et l'entrée.
- Défaut trouvé, medium : le juge ne pouvait rien exécuter. Ses commandes n'ont pas de réseau, les clones R1 n'avaient pas de venv, et `uv run` revérifie les dépendances en ligne même avec un venv à jour. Corrigé : `uv sync` des clones R1 à la préparation, `UV_NO_SYNC=1` et `VIRTUAL_ENV` retiré (il désignait le venv du kit) pour l'appel. Vérifié sur `agy` 1.6.2 (Hydrogen low) : import du projet et 46 tests exécutés par l'agent, dans le clone de l'essai après `uv sync`. Suite au second avis : `prep` refait un clone R1 sans venv garni, et `contre-revues` saute, sans le payer, un clone sans venv garni.
- Refus revérifiés sur 1.6.2 : lecture d'un clone voisin, `git -C . commit`, écriture de fichier. L'agent n'a pas d'outil de liste, de grep ni de recherche par nom : le report de la passe 1 est clos (le contrôle du flux reste).
- Non rejoué : une contre-revue Neon complète après correction. Les commandes PowerShell du juge peuvent lire hors du clone, comme `python -c` : seul le contrôle du flux les couvre.
