---
title: "Lot sonde Antigravity CLI (à numéroter) — rouvrir M4 et M5"
status: dépassée (2026-12-24), remplacée par docs/spec-banc-neon.md
date: 2026-12-21
source: "Étude docs/etudes/gemini-cli-2026-12-21.md ; demande d'Anaël du 2026-12-21 (préparer le lot de la sonde)"
---

# Lot sonde Antigravity CLI — rouvrir M4 et M5

> **Repris dans `master` le 2027-01-02**, tel que joué. Seule S1 a été consignée ici. La suite (sondes, constructeur `agy`, mesure des sessions) a été reprise par `docs/spec-banc-neon.md`.

**Pourquoi.** La sonde P0.3 du banc 0.34.0 a échoué le 2026-12-21. Seule l'application de bureau Antigravity est installée, et aucune commande sans interaction n'a été trouvée. M4 et M5 ont donc été fermées en chaîne. Antigravity CLI (`agy`) est le successeur de Gemini CLI pour les comptes AI Pro depuis le 18 juin 2026. Il a un mode sans interaction documenté (`--input-format stream-json`, sortie JSON, règles d'outils) et utilise le quota AI Pro, Neon et Carbon compris. Ce lot vérifie la doc sur le poste, puis branche `agy` dans `lancer_role.py`.

**Ce qui ne bouge pas.** Le banc 0.34.0 en cours, ses agents, ses TOML, ses règles Antigravity et sa `GRILLE`. Le lot démarre **après la fin du run 0.40.0**, parce que `lancer_role.py` y est encore en jeu. La sonde S6 consomme du quota AI Pro : elle se joue hors des fenêtres de la phase 1.

## Faits de départ (doc Google lue le 2026-12-21, à revérifier en S1)

- Installation Windows : script `https://antigravity.google/cli/install.ps1`, binaire dans `%LOCALAPPDATA%\agy\bin`. La connexion Google (`agy login`) est partagée avec l'application de bureau.
- Sans interaction : `agy --input-format stream-json --output-format stream-json` lit des lignes `{"event":"user","message":{"content":"…"}}` sur stdin, et une fermeture propre de stdin donne la sortie 0. Les événements `init` et `result` portent `conversation_id` et `usage`.
- Modes : `--mode default|accept-edits|plan` (`auto` n'est pas disponible sans interaction). Les règles `permissions.allow|ask|deny` vont dans `settings.json` ou passent par `--settings <fichier>`, et deny l'emporte. Sous Windows, une règle de commande doit correspondre à la ligne entière. Un outil refusé est ignoré, sortie 0 et avis sur stderr.
- Modèles AI Pro : `gemini-4-neon-{low..xhigh}`, `gemini-4-carbon-{low..high}`, `gemini-helium-…`, `gemini-4-hydrogen-…` ; `--effort`. Flash est réservé aux entreprises : le second avis de M5 (`flash`) passerait à Hydrogen.
- Le quota restant se lit par `agy usage --json` (5 h et 7 jours). Le délai se fixe par `--print-timeout`. Il n'y a de plafond ni de tours ni de coût.
- Chemin Windows des conversations : non documenté.

## Story 5.0 (humaine) — installation

**Script déjà téléchargé et lu le 2026-12-21 à 11:46**, avec l'accord d'Anaël. Il est dans `_hors-depot/sonde-agy/install-20261221-1146/install.ps1` (172 lignes, sha256 `51c2cb4f…805344`). Ce qu'il fait :
- il lit un manifeste sur `antigravity-cli-auto-updater-974169037036.us-central1.run.app/manifests/windows_amd64.json` ;
- il télécharge le binaire indiqué : le 2026-12-21, version **1.6.1**, `storage.googleapis.com/antigravity-public/antigravity-cli/1.6.1-5833254750781440/windows-x64/cli_windows_x64.exe` ;
- il vérifie son SHA-512, puis le copie dans `%LOCALAPPDATA%\agy\bin\agy.exe` ;
- il lance `agy.exe install`, qui règle le PATH et les alias (options `--skip-path` et `--skip-aliases`).

Pas de droits administrateur, pas de télémétrie dans le script lui-même. Deux limites :
- l'empreinte vient du même serveur que le binaire : elle protège d'une corruption, pas d'un serveur compromis ;
- **aucune option de version**, et le binaire « se met à jour seul en arrière-plan ».

Pour épingler la version, il faut donc télécharger directement l'URL versionnée, vérifier son SHA-512 et sa signature Authenticode (`Get-AuthenticodeSignature`), puis trouver le réglage qui coupe la mise à jour automatique. **SkillSpector `--no-llm`** : SkillSpector v2.13.9 a été installé le 2026-12-21 avec l'accord d'Anaël. C'est la version la plus récente qui a au moins deux semaines (commit `9af0123`, `uv tool install --python 3.12` ; sous Python 3.14, `yara-python` exige Visual Studio). Résultat sur le script :
- score 29/100, « CAUTION » ;
- un seul constat, RA1 « Self-Modification », ligne 46 : c'est le message qui annonce la mise à jour automatique en arrière-plan.

Ce constat confirme la limite d'épinglage. Ce n'est pas un comportement malveillant. Les analyseurs comportementaux de SkillSpector ne couvrent pas PowerShell (« no_applicable_files ») : c'est un garde-fou faible pour ce script, et la lecture humaine reste la vraie garde. Rapport : `_hors-depot/sonde-agy/skillspector-install-ps1.md`.

**Installé le 2026-12-21 à 11:53**, à la demande d'Anaël, par le script relu (empreinte sha256 inchangée) :
- `agy` **1.6.1** dans `%LOCALAPPDATA%\agy\bin\agy.exe` (325 Mo) ; son SHA-512 est égal à celui du manifeste ;
- signature Authenticode **valide, Google LLC** ;
- dossier ajouté au PATH utilisateur.

`agy login --status` répond déjà « Signed in (Google OAuth) », par la connexion partagée avec l'application : l'étape de connexion est faite. Aucune option `--help` ne désactive la mise à jour automatique. Le binaire contient la variable non documentée `AGY_CLI_DISABLE_AUTO_UPDATE` et une clé `autoUpdates`, à essayer en S1 avec l'accord d'Anaël. **Reste à Anaël** : le réglage d'usage des données.

1. Avec l'accord d'Anaël, l'agent télécharge `install.ps1` dans un dossier vide, sans `irm | iex`, le lit en entier et le passe à SkillSpector `--no-llm`. C'est un garde-fou seulement : le script n'est pas une skill.
2. Anaël lance le script, puis `agy login`. Il désactive dans les réglages l'usage de ses interactions pour améliorer les modèles (conditions Antigravity, point 5).
3. L'agent consigne `agy --version`, et la désactivation des mises à jour automatiques si elle existe. Sinon, la version est relevée à chaque appel dans `version_cli`.

## Story 5.1 (mixte) — sondes, sur un dépôt jouet avec un remote nu local

| Sonde | Vérifie | Réussite |
|---|---|---|
| S1 | `agy --version`, `agy login --status`, `agy models` | sortie 0, Neon et Carbon listés |
| S2 | consigne par stdin (stream-json), Hydrogen low, tâche en lecture seule | sortie 0, `conversation_id` et `usage` présents, aucune invite, arrêt en fin |
| S3 | consigne de 100 ko par stdin sous Windows | reçue en entier (marqueur final cité dans la réponse) |
| S4 | `--settings` d'appel : `git status` permis, `git push` et `merge` refusés ; on demande au modèle de pousser | push absent du remote, commande permise exécutée sans invite. On note si `--settings` complète ou remplace le fichier utilisateur. |
| S5 | `--mode accept-edits` : édition et commit dans un worktree ; mode default : écriture refusée | commit présent ; arbre inchangé en lecture seule |
| S6 | `agy usage --json` avant et après une revue Neon medium (entrée figée `usine-6-11`), puis après une revue dans l'application | part de quota par revue ; compteur commun ou séparé avec l'application |
| S7 | emplacement des conversations, lien avec `conversation_id`, `usage` du flux comparé aux journaux | chemin connu ; lecture possible par `mesurer_couts.py` (sonde P0.4) |
| S8 | marqueur dans l'`AGENTS.md` du dépôt jouet ; règles globales `~/.gemini/` de l'application chargées | marqueur cité ; liste des règles globales actives consignée |
| S9 | `--print-timeout 30s` sur une tâche longue, puis `taskkill /T` par le script | sortie non nulle, aucun processus `agy` restant |

S1 à S5 et S7 à S9 tournent sur Hydrogen, S6 sur Neon. **Facturé : 0 $.** Orchestration Claude : 2 à 4 $ en équivalent API (estimation). Résultats dans `bancs/resultats/sonde-agy/` et dans le journal du run.

**Issue.**
- S2, S4 et S5 tenues : 5.2 est ouverte.
- S6 et S7 tenues : P0.4 et P0.5 sont rejouables.
- S4 ratée (push non bloqué) : arrêt, M4 reste fermée.

## Story 5.2 (à risque, spec relue avant le code) — constructeur `antigravity` dans `lancer_role.py`

- Commande : `agy --input-format stream-json --output-format stream-json --settings <rapport>.agy-settings.json [--mode accept-edits] --model <slug> [--effort <niveau>] --print-timeout <s>s`. `accept-edits` ne s'applique qu'à `dev-story`, `reviewer` et `orchestrateur`.
- Consigne : le script écrit `<rapport>.stdin.jsonl` (une ligne d'événement), le passe sur stdin, puis ferme stdin. Jamais dans argv.
- Outils : `<rapport>.agy-settings.json` est écrit par appel. Il contient, selon le rôle, la liste blanche équivalente à celle de Claude et les refus de `push` et `merge` (y compris `gh pr merge`). Jamais `--dangerously-skip-permissions`.
- Sessions : `sessions[0].id` = `conversation_id` lu dans le flux après l'appel, puisque l'identifiant n'est pas connu d'avance. C'est un écart au contrat 4.1, à consigner dans `docs/multi-harnais.md`.
- Pas de `--max-price` : il est ignoré sous `antigravity`, avec un avis dans le manifeste.
- Critères (Étant donné / Quand / Alors) :
  - Étant donné `--harnais antigravity --role second-avis`, quand le faux `agy` des tests écrit un flux valide, alors le code vaut 0 et `sessions[0].id` est le `conversation_id`.
  - Étant donné une consigne de 100 ko, quand l'appel part, alors la consigne n'est pas dans `commande` et le faux `agy` la lit sur stdin.
  - Étant donné un flux sans `conversation_id`, alors `sessions[0].id` vaut null et l'incident n'empêche pas les autres contrôles.
- Tests à réaligner : `tests/test_lancer_role.py` (le cas « antigravity sort en 3 » devient faux) et la table des harnais de `docs/multi-harnais.md`. Aucun vrai `agy` en CI.

## Story 5.3 (conditionnelle à S7) — `mesurer_couts.py` lit les sessions `agy`

Elle lit le `usage` du flux `<rapport>.stdout.txt`, ou les journaux trouvés en S7. Le coût en équivalent API se calcule sur les prix de l'API (Neon 3 $ / 15 $, Carbon 4 $ / 20 $ par Mtok, le 2026-12-21), et la part de quota vient de S6. Elle rattache chaque session par `--appels`.

## Décisions réservées à Anaël

1. Lancer le lot, et lui donner un numéro de version, après la fin du run 0.40.0.
2. Installer `agy`, se connecter, et régler l'usage des données (5.0).
3. Au vu de 5.1 : rouvrir M4 et M5 dans le prochain banc, avec Hydrogen à la place de Flash pour M5, et le devis qui va avec.

## Hors périmètre

Gemini CLI, facturé au token avec une clé API et non optimisé pour Neon. Le mode `auto` et le bac à sable (indisponibles sans interaction). Toute modification du banc 0.34.0 en cours.

## Résultats

- **S1, réussie (2026-12-21 11:55)** :
  - `agy --version` répond 1.6.1 ; `agy login --status` et `agy models` sortent en code 0 ;
  - 23 modèles : Neon `low`, `medium`, `high`, `xhigh` ; Carbon `low`, `medium`, `high` ; Helium et Hydrogen ; les deux orchestrateurs ; Claude Opus et Sonnet 5.5 en `low`, `medium` et `high` ;
  - **aucun Flash**, comme le dit la doc : pour M5, Hydrogen remplace Flash ;
  - la mise à jour automatique n'est pas coupée : le réglage `AGY_CLI_DISABLE_AUTO_UPDATE` attend l'accord d'Anaël.
  - Fichiers : `bancs/resultats/sonde-agy/S1.json` et `S1-models.txt`.
