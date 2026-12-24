---
title: "Banc Neon : agy dans lancer_role.py, Neon développeur (M7) et second relecteur (M8)"
status: draft
date: 2026-12-24
source: "Demande d'Anaël du 2026-12-24 (abonnement Antigravity relevé). Reprend les stories 5.2 et 5.3 de docs/spec-sonde-antigravity-cli.md (branche wip/tour-2026-12-21)"
---

# Banc Neon

## Question

Neon (Antigravity CLI) apporte-t-il quelque chose à la chaîne Claude du kit, comme développeur ou comme second relecteur derrière Opus ?

Rien ne change dans les agents, la `GRILLE` et la règle de décision de la spec 0.34.0.

## Faits vérifiés (sondes du 2026-12-24, agy 1.6.4, Windows 11, dépôt jouet)

- Consigne de 100 ko par stdin : reçue en entier (S3). `AGENTS.md` du dépôt est lu.
- `--mode accept-edits` seul : l'édition passe, toute commande est refusée. `agy` sort alors en **code 0, `status` `SUCCESS`, `response` vide**, avec un avis sur stderr (S5a).
- Avec `permissions.allow` = `command(*)`, `write_file(*)`, `read_file(*)` et `--mode accept-edits` : édition, Python et `git commit` passent sans invite. `git push` est refusé par `command(regex:git( .*)? (push|merge)( .*)?)` : le refus l'emporte sur l'autorisation (S5b).
- Délai dépassé : `lancer_role.lancer` coupe l'arbre de processus à l'heure dite (S9, processus restants non comptés).
- Transcriptions : `~/.gemini/antigravity-cli/brain/<conversation_id>` (l'application, elle, écrit dans `~/.gemini/antigravity/brain`). `mesurer_couts.appels_antigravity` lit ce format.

## Story N.1 — `--harnais antigravity` dans `lancer_role.py` (à risque)

- Exécutable : `agy` du PATH, sinon `%LOCALAPPDATA%\agy\bin\agy.exe`. Absent : code 3, comme aujourd'hui. `copilot` reste en code 3.
- Commande : `agy --input-format stream-json --output-format stream-json --model <slug> --settings <rapport>.agy-settings.json --print-timeout <time-limit + 60>s`, plus `--mode accept-edits` pour `dev-story`, `reviewer` et `orchestrateur`. Jamais `--dangerously-skip-permissions`, jamais `--mode plan`.
- Modèle : `--modele`, sinon `gemini-4-neon-medium`. `--effort` : remplace le suffixe d'effort du slug (`gemini-4-neon-high`) ; valeurs `low`, `medium`, `high`, `xhigh`. Modèle non `gemini-*` : code 64 (seul ce quota est suivi).
- Consigne : corps de `plugins/antigravity/agents/<role>.md` (sans frontmatter), puis la consigne reçue, puis « Ta réponse finale est le rapport complet. » Pour `orchestrateur`, pas de corps d'agent. Écrite sur une ligne dans `<rapport>.stdin.jsonl`, passée sur stdin, jamais dans argv.
- Réglages par appel, `useG1Credits: false` toujours :
  - refus pour tous les rôles : `git push`, `git merge` (formes `git -C x push` comprises) et `gh pr merge` ;
  - rôles qui écrivent : autorisation de `command(*)`, `write_file(*)`, `read_file(*)` ;
  - rôles en lecture seule : autorisation de `command(*)` et `read_file(*)`, refus de `write_file(*)` et des commandes git qui écrivent (réutiliser la liste de `contre_revue_agy.py`, une seule définition).
- Rapport : si le rôle n'a pas réécrit `--rapport`, le script y écrit `result.response` quand il n'est pas vide, **pour tous les rôles sous antigravity**. Le flux JSONL n'est jamais recopié comme rapport.
- Incidents : `status` autre que `SUCCESS`, ou aucun événement `result` hors délai → `rc_harnais`. Réponse et rapport vides → `rapport_vide`. Modèle annoncé par `init` différent du modèle demandé → `rc_harnais`, avec un message sur stderr. Codes et priorités inchangés.
- `sessions` : `sessions[0].id` = `conversation_id` du flux, `chemin` = dossier de transcription s'il existe ; `null` si le flux n'en donne pas (sans erreur). `BANC_P2_AGY_BRAIN` n'est pas lu ici : variable `AGY_BRAIN`, défaut `~/.gemini/antigravity-cli/brain`.
- `--max-price` : ignoré, avec un avis sur stderr.
- `mesurer_couts.py --appels` : un manifeste `antigravity` est retrouvé dans la racine de l'application **ou** dans celle de la CLI, sans double compte ; `--antigravity <dossier>` reste prioritaire.

Critères :
- Étant donné un faux `agy` qui rend un flux valide, quand on lance `second-avis`, alors le code vaut 0, le rapport contient `response` et `sessions[0].id` est le `conversation_id`.
- Étant donné `dev-story` et un faux `agy` qui commite sans écrire le rapport, alors le code vaut 0 et le rapport est repris de `response`.
- Étant donné un flux `SUCCESS` à réponse vide, alors le code vaut 1 (`rapport_vide`).
- Étant donné un `status` `ERROR` avec sortie 0, alors le code vaut 5.
- Étant donné une consigne de 100 ko avec accents, alors elle n'est pas dans `commande` et le faux `agy` la relit à l'identique sous Windows.
- Étant donné le rôle `reviewer`, alors les réglages contiennent les refus de push et de merge ; étant donné `lookup`, ils contiennent aussi `write_file(*)` en refus.
- Étant donné un manifeste `antigravity` dont la conversation est sous la racine de la CLI, alors `--appels` donne un coût non nul.

Tests à réaligner : `tests/test_lancer_role.py` (cas « antigravity sort en 3 »), `tests/test_contre_revue_agy.py` si une constante déménage. Doc : `docs/multi-harnais.md`. Aucun vrai `agy` dans les tests.

## Story N.2 — M7 et M8 dans le pilote de la phase 2

Même stories (`usine-6-12`, `frugal-9-3`), mêmes bases, mêmes oracles et 3 essais. Nouveau plan `plans/P3.json` (graine 343), sorties distinctes de P2, qui reste régénéré à l'identique.

- **M7** : M1 avec `--harnais antigravity --role dev-story` (Neon Medium) à la place de Vibe. 6 chaînes. Une chaîne M7 sans appel antigravity est un manquement au protocole, comme M1 sans appel Vibe.
- **M8** : part des 6 livrés R0 déjà joués (essais appariés, chaînes non rejouées). Sur une copie du clone R0 livré : Neon Medium relit en rôle `second-avis` **sans les fiches ni rien qui les cite**, puis Opus (`reviewer`) reçoit sa liste, vérifie, corrige et commite. Oracles et `livre.patch` après. Coût de M8 = coût de R0 + les deux appels.
- Isolement : l'appel Neon ne reçoit aucun chemin du kit ; un accès à `verite-terrain` dans le flux est un incident (contrôle de `contre_revue_agy.py`).
- Clones R0 d'origine jamais modifiés.
- Garde-fous : quota Claude et pool non paginé comme P2, quota Gemini comme `contre-revues` (arrêt à 10 % de reste). Plafond de P3 : **40 $** en équivalent API, juge compris.
- **Juge** : DeepSeek (`deepseek-v4-1-flash-1017`, high) par Vibe, pour R0, M7 et M8 (18 jugements), même consigne et mêmes fiches que les contre-revues Neon. Neon ne peut pas juger un code qu'il a écrit ou relu.

Critères :
- Étant donné le plan P3, alors `plan` le régénère à l'identique et P2 ne change pas.
- Étant donné un essai M8, alors le HEAD et le `git status` du clone R0 d'origine sont inchangés.
- Étant donné une chaîne M7 sans `dev/appel.json`, alors l'incident de protocole est consigné.
- Étant donné un quota Gemini à 8 %, alors aucun appel ne part et le code est 3.
- Étant donné un livré M7, alors le jugement part vers DeepSeek et jamais vers Neon.

## Lecture des résultats

Règle de décision de la spec 0.34.0, niveau `indicatif`. M7 gagne sur le coût s'il est au niveau et coûte au plus 80 % de R0 sur chaque story ; M7 ou M8 gagne sur la qualité avec au moins 3 défauts medium+ certains de moins que R0 cumulés, sans être pire que R0 + 1 sur une story. M8 coûte plus que R0 par construction : le surcoût par défaut évité est donné à Anaël, qui tranche.
