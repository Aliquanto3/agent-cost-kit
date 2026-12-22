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
- Choix : le `--add-dir` porte sur `antigravity/<id>/entree/`, pour qu'un rejeu ne montre pas au juge les sorties précédentes. Flux, stderr, stdin, réglages et `echec-*.json` sont horodatés : aucun coût ni trace écrasé. `--delai` en secondes ; `--print-timeout` vaut le délai plus 60 s. L'arbre de processus est tué par `lancer_role.lancer`.
- Non vérifié sur le vrai `agy` : le code de `agy login --status` hors connexion (0 est lu comme « connecté »), et les noms de champs d'`agy usage --json` au-delà de la fiche. À sonder au premier appel réel (`--only`).
- Report : le coût d'un sous-agent que le juge lancerait malgré la consigne n'est pas compté (seule sa conversation l'est).
