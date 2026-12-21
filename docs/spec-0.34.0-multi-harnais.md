---
title: "0.34.0 — pilote multi-harnais : appel entre harnais, coût par story, reviewer croisé"
status: validated
date: 2026-12-21
source: "Brouillon du 2026-12-18 (f9b6491, cfc4095), résultats de la spec 0.33.0 (banc clos le 2026-12-20), demande d'Anaël du 2026-12-21 (ajout de Copilot CLI)"
---

# Spec 0.34.0 — Pilote multi-harnais

Spec et plafond des phases 0 et 1 validés par Anaël le 2026-12-21. Le numéro 0.34.0 nomme la spec, réservée depuis le 2026-12-18. Les deux stories de code sortent dans la première version libre : 0.40.0, la 0.39.0 étant publiée le 2026-12-21. Le `CHANGELOG.md` le dit, comme pour la 0.35.0.

## Question et livrable

**Question** : une chaîne qui mélange les harnais coûte-t-elle moins, ou laisse-t-elle moins de défauts, que la meilleure chaîne d'un seul harnais ? Exemples : orchestrateur Claude Code et sous-agents Vibe, ou chaîne Vibe et reviewer Claude ou Gemini.

**Question prioritaire, héritée de la 0.33.0** : le reviewer Vibe est « aveugle » dans les 5 cellules testées, titulaire compris. Il laisse au moins 2 fiches présentes et jamais signalées sur 3 stories sur 5 (f02, f03, f04 et f12 ne sont jamais signalées). Un reviewer d'une autre famille (Opus, Gemini) voit-il ces fiches sur les mêmes entrées ?

**Livrable** :
- `scripts/lancer_role.py` (story 4.1), seul point d'entrée d'un appel d'un harnais vers un autre ;
- le coût par story tous harnais confondus dans `mesurer_couts.py` (story 4.2) ;
- un tableau par configuration (coût par story, défauts medium+ certains, fiches vues par le reviewer, incidents de harnais, niveau `confirmé` ou `indicatif`) dans `docs/banc-multi-harnais.md` ;
- une ligne 11 dans `bancs/README.md`.

Aucun agent, aucune `GRILLE` et aucune consigne du kit ne change dans ce lot. Une recommandation tirée du pilote fait l'objet d'une décision d'Anaël, puis d'un lot à part.

## Ce qui change depuis le brouillon

- **La grille Vibe est tranchée** (0.38.0) : `cost-kit-dev` flash/high, `cost-kit-avis` nano/high (confirmés en chaîne) ; reviewer large4/high, dev-story-fort large4/high, lookup glm-flash/low et orchestrateur deepseek/high restent `indicatif`. R1 est cette grille.
- **R1 est déjà joué** : les 6 chaînes « phase 1 » de la phase 2 de la 0.33.0 (`usine-6-12`, `frugal-9-3`, 3 essais chacune, mêmes stories que ce pilote) ont gardé leur `livre.patch` (`_hors-depot/banc-0.33.0/out/P2__P2-phase1__*`). Elles ont aussi leur coût de session (0,88 $ par chaîne en moyenne). Pour R1, il suffit de les faire rejuger par le juge de ce pilote, sans rejouer les chaînes.
- **Le reviewer passe en tête** : le brouillon ne jouait M2 et M4 qu'après M1. La 0.33.0 ayant établi la faiblesse qu'ils visent, une phase 1 compare d'abord les reviewers sur entrées figées, pour un coût moindre que des chaînes complètes.
- **Règle du juge précisée** : la famille du juge doit être absente des rôles qui écrivent ou relisent le code (`dev-story`, `second-avis`, `reviewer`). L'orchestrateur et `lookup` n'en écrivent pas. Sans cette précision, DeepSeek (orchestrateur Vibe) et GLM (lookup Vibe) seraient exclus partout dès que M4 entre.
- **Copilot CLI** (demande d'Anaël du 2026-12-21) : sonde de phase 0 seulement, sans configuration dans le pilote (voir P0.6).
- **Plafond et règle de décision** : figés ci-dessous, avant tout run.

## Faits vérifiés sur `master` (543439f, 2026-12-21)

Relevés avant la 0.39.0 (publiée le 2026-12-21, `origin/master` ecf29a2), qui lit désormais l'usage Copilot (sa story 3.5) : chaque story les revérifie sur sa base au lancement.

- `scripts/lancer_role.py` n'existe pas. Aucun script du kit ne lance un autre harnais.
- `mesurer_couts.py` lit déjà Vibe (`--vibe`, `~/.vibe/logs/session/unified`, identité par `listing-summary.json` ou `meta.json`) et Antigravity (`--antigravity`, `~/.gemini/antigravity/brain`, workspace lu dans `conversation_summaries.db`). Il ne sait pas regrouper des sessions de plusieurs harnais par story : la « story » y est l'arbre d'agents Claude.
- Vibe 3.2.3 : délai de 600 s du shell (`max_timeout_seconds`, `scripts/installer_vibe.py`). Côté Claude Code, l'outil Bash est limité à 10 min au premier plan : un `dev-story` Vibe lancé depuis Claude doit tourner en arrière-plan.
- Antigravity : aucun lancement sans interaction connu. `bancs/banc_contre_revue_antigravity.py` tourne par `run_workflow` **dans** une session Antigravity, qu'Anaël ouvre lui-même.
- Le pilote de la 0.33.0 (`banc.py`, `dep_p2.py`, gabarits, clones) est hors dépôt, dans `_hors-depot/banc-0.33.0/`. Le pilote de la 0.34.0 y reste aussi : seuls `lancer_role.py` et la mesure entrent dans le kit.
- Poste d'Anaël : `active_model = "principal"`, alias vers deepseek/high (PR #122).

## Story 4.1 — `scripts/lancer_role.py` (à risque : spec relue avant le code)

Fichiers : `scripts/lancer_role.py` et `tests/test_lancer_role.py` (nouveaux), `docs/multi-harnais.md` (nouveau, mode d'emploi). À risque parce que le script lance un agent avec approbation automatique : la spec de la story est relue avant le code.

```
uv run python scripts/lancer_role.py --harnais {claude,vibe,antigravity,copilot} --role {orchestrateur,dev-story,second-avis,reviewer,lookup}
    --story <id> --worktree <chemin> --base <sha> --consigne <fichier> --rapport <fichier>
    --time-limit <s> [--max-price <$>] [--modele <id>] [--effort <niveau>]
```

- **Commande lancée** :
  - `claude -p`, jamais `--bare` (il ignorerait hooks, plugins et `CLAUDE.md`) ;
  - `vibe -p --trust --auto-approve --max-price … --time-limit …`.

  Le rôle est désigné comme le fait le harnais (agent du kit sous Claude, alias de la `GRILLE` sous Vibe). La story vérifie la syntaxe exacte de chaque CLI installée et la consigne dans `docs/multi-harnais.md`, avec la version testée.
- **`antigravity` et `copilot`** sont des valeurs connues qui sortent en code 3 (« pas de lancement sans interaction ») tant que la phase 0 n'a pas prouvé une commande. Les ajouter ensuite ne demande que leur constructeur de commande.
- **Délai** : `--time-limit` est tenu par le script lui-même, en plus de l'option du harnais. Au-delà, l'arbre de processus est tué (sous Windows, `taskkill /T /F` sur le PID), puis l'incident `delai` est noté.
- **Prix** : `--max-price` est passé à Vibe. Sous Claude, aucun plafond de prix n'est garanti par la CLI. Le coût est relevé après coup par la story 4.2, et le pilote, lui, tient le plafond par série.
- **Story** : `COST_KIT_STORY` et `COST_KIT_ROLE` sont posés dans l'environnement de l'appel. Le dossier de travail est `--worktree`, qui contient l'identifiant de story dans son nom.
- **Manifeste** `appel.json`, écrit à côté de `--rapport` même en cas d'échec : harnais, rôle, story, worktree, base, version de la CLI, commande sans secrets, début et fin (heure locale avec fuseau), code de sortie du harnais, code final, incident, et identifiants des sessions créées pendant l'appel (dossiers de session du harnais apparus entre le début et la fin, sous sa racine de journaux).
- **Code de sortie** :

  | Code | Incident | Condition |
  |---|---|---|
  | 0 | — | rapport non vide et contrôle Git conforme au rôle |
  | 1 | `rapport_vide` | rapport absent ou vide |
  | 2 | `commits_absents` | `dev-story` ou `reviewer` : HEAD égal à `--base`, ou `--base` qui n'est pas ancêtre de HEAD (`merge-base --is-ancestor`) |
  | 3 | `harnais_absent` | CLI introuvable, ou harnais sans lancement sans interaction |
  | 4 | `ecriture_inattendue` | `second-avis` ou `lookup` : HEAD a bougé, ou l'arbre de travail est modifié |
  | 5 | `rc_harnais` | le harnais sort en erreur, rapport présent ou non |
  | 124 | `delai` | délai dépassé |

- **Jamais** de fusion ni de `git push`, et rien d'écrit hors de `--worktree` et du dossier du rapport.

Critères :
- Étant donné un faux harnais (script Python de test placé en tête du `PATH`) qui écrit un rapport et un commit, quand on lance `--role dev-story`, alors le code vaut 0 et `appel.json` porte la story, le rôle et un identifiant de session.
- Étant donné un faux harnais qui n'écrit aucun rapport, alors le code vaut 1 et `appel.json` existe avec `incident = "rapport_vide"`.
- Étant donné `--role dev-story` et un faux harnais qui n'a rien commité, alors le code vaut 2.
- Étant donné `--role second-avis` et un faux harnais qui commite, alors le code vaut 4.
- Étant donné un faux harnais qui dort au-delà de `--time-limit 2`, alors le code vaut 124 en moins de 10 s, et aucun processus enfant ne survit (test sous Windows et Linux).
- Étant donné `--harnais antigravity`, alors le code vaut 3 sans rien lancer.
- Étant donné le code du script, alors il ne contient ni `--bare`, ni `push`, ni `merge` dans une commande (test par lecture du source).
- Les tests ne lancent aucun vrai harnais : CI sur les trois OS sans Claude, Vibe ni Antigravity installés.

## Revue (story 4.1)

### Passe 1 (2026-12-21, SHA revu c0000e6, CI absente)

CI absente : branche non poussée à la revue, consigne de l'orchestrateur ; la CI de branche (ubuntu-latest, windows-latest) reste à lire sur le SHA final avant fusion. Base origin/master 322281e, à jour. Tests locaux sous Windows.

- **Important**, medium, second avis 1, corrigé : un rapport préexistant (appel précédent) que le harnais ne réécrit pas donnait le code 0. Date (ns) et taille sont relevées avant le lancement. Si elles sont inchangées après, l'incident est `rapport_vide` (`scripts/lancer_role.py`, `main`). Le fichier n'est ni effacé ni renommé. Test `test_rapport_preexistant_non_reecrit_code_1`.
- **Important**, medium, second avis 2, corrigé : un TOML de rôle Vibe sans `active_model` produisait `--model None` puis `AttributeError` dans `masquer`. Un TOML invalide ou non UTF-8 finissait en traceback, sans `appel.json`. Désormais : code 64 (`usage`), manifeste écrit, rien de lancé (`commande_vibe`). Test `test_vibe_toml_de_role_invalide_code_64`, 3 cas.
- **Important**, medium, second avis 3, corrigé : le contrôle 4 ne comparait que les lignes porcelain. Réécrire un fichier déjà modifié ou non suivi passait inaperçu sur un arbre sale. Chaque entrée de `statut` porte maintenant le SHA-256 du contenu. Tests `test_second_avis_reecrit_un_fichier_deja_sale_code_4` et `test_second_avis_arbre_sale_inchange_code_0`.
- **Important**, medium, second avis 4, corrigé : le test du délai exigeait que le petit-enfant écrive son témoin dans les 2 s. Le faux harnais écrit maintenant le PID du petit-enfant dès son lancement. Le test exige ce PID, puis un témoin figé, absent ou non, pendant 3 s. Le critère n'est pas relâché : `--time-limit 2`, moins de 10 s, aucun survivant.
- **Nit**, low, second avis 5, corrigé (doc) : `git -C <dossier> push` ou `env git push` échappent à `--disallowedTools`. Limite documentée dans `docs/multi-harnais.md`.
- **Nit**, low, second avis 6, corrigé (doc) : quand le harnais sort normalement, les processus qu'il laisse ne sont pas tués. Hors spec, documenté.
- **Nit**, low, second avis 7, rejeté : `--max-budget-usd` sous Claude est voulu, et la doc dit déjà que ce n'est pas un plafond garanti (« Limites », « Prix »).
- **Nit**, low, second avis 8, corrigé (doc) : sous Vibe, le balayage par date de modification de la racine globale peut lister une session concurrente. Documenté ; `sessions[0]` reste l'uuid fixé.
- **Nit**, low, revue, reporté : sous Windows, une CLI `.cmd` (installation npm de Claude) reçoit ses arguments par `cmd.exe`, où `%` et `&` ne sont pas neutralisés hors guillemets (« BatBadBut »). Les arguments viennent du pilote, pas d'un tiers. À vérifier en phase 0 : `where claude` doit pointer vers un `.exe`.
- **Nit**, low, revue, reporté : le critère « CI sur les trois OS » n'est pas tenu par `ci.yml`, qui ne joue que `ubuntu-latest` et `windows-latest`. Le délai est couvert sous Linux et Windows, comme le critère l'exige ; macOS n'est pas testé. Sort de la story.
- Vérifié sans constat : la consigne ne passe jamais par argv (stdin Claude, `--prompt-file` Vibe) ; aucun `shell=True` ; l'exécutable est résolu par `shutil.which`. Options Claude et Vibe vérifiées contre `claude --help` et `vibe --help` locaux, `--allowedTools` variadique suivi d'une option. Sous POSIX, `start_new_session` puis `killpg` : SIGTERM, 5 s de grâce, SIGKILL au groupe même après la sortie du meneur. Priorité des codes, ancêtre par `rev-list --count HEAD..<base>`, clés du format 1 inchangées. Compatibilité Python 3.10 vérifiée à la lecture. Complexité : 0 constat.

### Passe 2 (2026-12-21, SHA revu 382ad6e, CI verte)

CI de branche verte sur 382ad6e (run 50766702514) : tests ubuntu-latest (1348 passés, 1 ignoré, `test_lancer_role.py` compris) et windows-latest, validation. Base origin/master 322281e, à jour. Relu seulement `c0000e6..382ad6e`.

- **Important**, medium, revue, corrigé : `empreinte` lisait chaque fichier modifié ou non suivi d'un bloc (`read_bytes`) et suivait les liens symboliques. Un gros fichier non suivi pouvait lever `MemoryError`, que rien n'attrape : traceback sans `appel.json`. Un lien vers `/dev/zero` bloquait le script avant le lancement. L'empreinte est maintenant lue par blocs de 1 Mio, d'après `lstat`. Un lien est haché sur sa cible, comme Git. Un fichier non régulier (FIFO, dossier) vaut `None`. Elle n'est calculée que pour les rôles en lecture (`second-avis`, `lookup`). Test `test_empreinte_par_blocs_sans_suivre_ni_bloquer`.
- **Nit**, low, revue, corrigé : sous tomllib, un TOML de rôle Vibe avec `instructions` ou `enabled_tools` mal typés finissait en `TypeError`, sans `appel.json`. Il donne maintenant le code 64. Deux cas ajoutés à `test_vibe_toml_de_role_invalide_code_64`, ignorés sous Python 3.10 (lecteur minimal sans types).
- Vérifié sans constat : rapport préexistant. Il n'y a faux positif que si le harnais réécrit le rapport à la même taille et à la même date que l'appel précédent. Il faudrait donc moins d'un pas d'horloge du système de fichiers entre deux appels : 2 s sous FAT, 1 s sous HFS+ ou ext3, quelques ms sous ext4 ou NTFS. C'est exclu, car le démarrage d'un harnais dure plus longtemps. Avec `--untracked-files=all`, Git ne liste que des fichiers, jamais un dossier `?? dir/`. Le test du délai passe sous ubuntu-latest et windows-latest. Le contrat `appel.json` (clés, codes) n'a pas changé. Complexité : 0 constat.

### Passe 3 (2026-12-21, SHA revu 91a290f, CI verte)

CI de branche verte sur 91a290f. Base origin/master 322281e, à jour (pas de rebase). Relu seulement `382ad6e..91a290f`.

- **Nit**, low, revue, rejeté : un fichier non régulier (FIFO, périphérique, jonction Windows) vaut `None` avant et après l'appel, donc un changement de son contenu passe inaperçu. Sa ligne porcelain reste comparée, et Git ne suit pas ces fichiers (une jonction est un dossier pour lui) : acceptable pour un garde-fou de rôle en lecture.
- Vérifié sans constat, en exécutant `empreinte` sous Windows : jonction → `None`, fichier verrouillé par `msvcrt.locking` → `PermissionError` attrapée, `None`. Lien cassé ou vers un dossier : `lstat` et `readlink` ne suivent pas la cible, toute `OSError` est attrapée. Aucune autre exception possible (`os.fsencode` sur un `str`). `statut` avant et après utilise la même empreinte : la comparaison n'a lieu que pour les rôles en lecture, où `contenu` vaut `True` des deux côtés. TOML mal typé → 64 sous tomllib ; le lecteur minimal de Python 3.10 ne produit que des `str` et des listes de `str`. ruff, `tests/test_lancer_role.py` (41 passés) et `generer_cibles.py --verifier` verts en local. Complexité : 0 constat.

## Story 4.2 — Coût par story, tous harnais

Fichiers : `scripts/mesurer_couts.py`, `tests/test_mesurer_appels.py` (nouveau), `docs/mesurer-couts.md` (section « Plusieurs harnais par story »). Les cibles Vibe et Antigravity sont régénérées par `scripts/generer_cibles.py` si une source change.

- `--appels <dossier>` lit tous les `appel.json` sous le dossier et rattache chaque session à sa story et à son rôle par son identifiant. Les sessions Claude, Vibe et Antigravity sont lues par les lecteurs existants.
- Une session sans identifiant dans le manifeste est rattachée par repli, si son dossier de travail ou son workspace est le worktree de l'appel et qu'elle commence dans la fenêtre de l'appel. Elle est alors marquée `rattachement = repli`.
- Sorties : `par-story.csv` (story, harnais, rôle, appels, coût en équivalent API, sessions, incidents) et une section `## Par story, tous harnais` dans `resume.md`. Le forfait d'un abonnement (Claude Max, Google AI Pro) n'est jamais déduit. Il est noté à part, sur une ligne fixe : « Équivalent API ; la part de quota d'abonnement n'est pas un coût facturé. »
- Sans `--appels`, les sorties existantes ne changent pas à l'octet.

Critères :
- Étant donné trois manifestes (orchestrateur Claude, `dev-story` Vibe, `reviewer` Claude) d'une même story et leurs sessions en fixtures, alors `par-story.csv` donne trois lignes et un total égal à la somme des trois coûts.
- Étant donné une session Vibe absente du manifeste mais dont le dossier de travail est le worktree et qui démarre dans la fenêtre, alors elle est comptée avec `rattachement = repli`.
- Étant donné une session dans le bon worktree mais hors de la fenêtre de l'appel, alors elle n'est pas comptée.
- Les tests existants de `mesurer_couts.py` restent verts sans changement.

Ordre : 4.2 dépend du format de `appel.json`, figé par 4.1. Les deux stories peuvent tourner ensemble si 4.1 fusionne d'abord son format (contrat partagé envoyé à 4.2 dès le lancement).

### Revue (story 4.2)

Section `## Revue` de la story 4.2, placée ici pour ne pas entrer en conflit avec celle de 4.1.

#### Passe 1 (2026-12-21, SHA revu 15d7df3, CI absente : pas de run de branche, branche non poussée ; suite ciblée locale verte)

- Important, medium, second avis n° 2 : deux `appel.json` identiques (copie, archive) comptaient l'appel deux fois et le coût une fois. Corrigé : manifeste identique à un autre ignoré et signalé (`lire_manifestes`).
- Nit, low, second avis n° 3 : `"sessions": 5` levait `TypeError`. Corrigé : signalé, sessions ignorées.
- Nit, low, second avis n° 4 : une transcription Claude non UTF-8 arrêtait la commande (repli et lecture par identifiant). Corrigé : session signalée (lecture par id) ou écartée (repli).
- Nit, low, second avis n° 5 : session démarrant à la jonction exacte de deux appels rattachée au premier. Corrigé : l'appel le plus récent l'emporte (repli parcouru du plus récent au plus ancien), documenté.
- Nit, low, relecture (complexité) : `_candidats_repli` relisait tous les journaux du harnais à chaque manifeste (0,7 s par appel Antigravity sur 282 conversations locales). Corrigé : un balayage par harnais et worktree. Reste O(sessions × dossiers) pour la lecture par identifiant (`agents_vibe`, `agents_antigravity`, 0,7 s par session) : accepté au volume du banc.
- Nit, medium (second avis n° 1), rejeté : `resume.md` réécrit au lieu d'y ajouter la section. `--appels` est un mode autonome, comme `--codex` et `--opencode`, qui écrivent aussi leur propre `resume.md` dans `--out` ; la section exigée y figure, et un ajout à un fichier existant se dupliquerait à chaque relance. Garder un `--out` dédié.
- Second avis n° 6 : liste `incidents` non lue, voulu (décision de l'orchestrateur : un incident par appel). Rien à faire.

#### Passe 2 (2026-12-21, SHA revu 8a553ac, CI verte)

Relu : `git diff 15d7df3..8a553ac`. Aucun constat Important.
- Vérifié, sans constat : les fonctions modifiées ne sont appelées que sous `--appels` (sorties sans `--appels` inchangées, tests `test_mesurer_*` verts). L'empreinte du dédoublonnage couvre tout le manifeste (`rapport`, `debut`, `fin`, `sessions`) : deux appels réels d'une même story ne sont jamais identiques. Le vérifier en direct a donné 2 appels, 2 sessions et le double du coût. Le cache `(harnais, worktree)` ne garde que la liste brute des candidats et la fenêtre est filtrée par manifeste : avec deux fenêtres différentes sur un même worktree, chaque session va au bon rôle (sonde locale). Les journaux Antigravity sont déjà lus avec `errors="replace"`.
- Nit, low, relecture : deux écritures d'un même worktree (casse, séparateurs) donnent deux clés de cache, donc deux balayages. Le résultat reste juste. Non corrigé.

## Phase 0 — pré-vol (bloquante, ≤ 3 $)

Elle se joue sur un dépôt jouet et ne commence qu'après la fusion de 4.1 et 4.2. Chaque sonde a un critère de réussite. Une sonde ratée ferme les configurations qui en dépendent, et rien d'autre.

| Sonde | Vérifie | Réussite | Ferme si ratée |
|---|---|---|---|
| P0.1 | Claude → Vibe : `lancer_role.py --harnais vibe --role dev-story` lancé en arrière-plan depuis une session Claude, sur une tâche de plus de 10 min | code 0, commits présents, aucune invite de permission | M1 |
| P0.2 | Vibe → Claude : `lancer_role.py --harnais claude --role reviewer` lancé par le shell de Vibe ; hooks et `CLAUDE.md` chargés (marqueur posé dans le `CLAUDE.md` du dépôt jouet et retrouvé dans le rapport) | code 0, marqueur présent | M2 |
| P0.3 | Antigravity sans interaction, appelable depuis Claude ou Vibe | une commande prouvée, ajoutée à 4.1 | M4 et M5 en chaîne : Antigravity ne joue alors qu'en phase 1, par `run_workflow` dans une session ouverte par Anaël |
| P0.4 | Coût d'un appel Antigravity rattaché à sa story par `--appels` (workspace égal au worktree) | coût non nul, `rattachement` renseigné | M4 et M5 |
| P0.5 | Quotas : Claude Max (5 h et 7 j) et Google AI Pro (5 h) relevés avant et après une revue Opus et une revue Neon | part de quota par revue consignée, nombre d'essais par fenêtre fixé | rien : elle sert à planifier les séries |
| P0.6 | Copilot CLI (compte Free ; options relevées par `copilot --help` sur la version 1.0.129, sans session lancée, PR #132) : `copilot -p` s'exécute sans interaction et s'arrête à la fin ; outils autorisés un par un par `--allow-tool 'shell(…)'`, jamais `--allow-all-tools` ; `--max-ai-credits` plafonne la session ; `--usage-output-file` écrit les statistiques finales en JSON, lues par `bilan_tokens.py --copilot` (v0.39.0) ; modèles disponibles sans requête premium. Quota relevé avant la sonde | les quatre points tenus sur une vraie session | aucune configuration du pilote (Copilot n'en a pas). Si la sonde réussit, une configuration M6 (second avis Copilot, en essai unique) est proposée pour un lot suivant. Le compte Free (200 messages de chat par mois, 0 requête premium) suffit à peine à un banc |
| P0.7 | Entrées figées du R1 de la 0.33.0 (clones, base, livré du dev, liste du second avis) toujours présentes pour `usine-6-11`, `usine-6-12` et `frugal-9-3`, et `livre.patch` des 6 chaînes « phase 1 » applicables à leur base | les trois stories rejouables | phase 1 sur la story manquante ; R1 en phase 2 (à rejouer, environ 6 $) |
| P0.8 | Équivalence des consignes de rôle entre harnais (`scripts/generer_cibles.py --verifier` vert, et relecture des écarts propres à chaque format) | aucun écart de fond | la configuration du rôle concerné, jusqu'à correction dans un lot à part |

## Configurations

| Id | Orchestrateur | `dev-story` | `second-avis` | `reviewer` | Hypothèse |
|---|---|---|---|---|---|
| R0 | Claude (Opus) | Claude (Sonnet) | Claude (Haiku) | Claude (Opus) | référence tout-Claude, 1,18 à 1,60 $ par story (mesuré) |
| R1 | Vibe (deepseek/high) | Vibe (flash/high) | Vibe (nano/high) | Vibe (large4/high) | référence tout-Vibe, déjà jouée en phase 2 de la 0.33.0 |
| M1 | Claude (Opus) | Vibe (flash/high) | Claude (Haiku) | Claude (Opus) | le poste le plus cher passe à Vibe ; Opus garde le protocole et la revue |
| M2 | Vibe | Vibe | Vibe | Claude (Opus) | combler le reviewer aveugle de Vibe. Dans le pilote, Opus relit les deux stories ; en usage, il ne relirait que les stories à risque, et le coût est extrapolé à part |
| M3 | Claude (Opus) | Claude (Sonnet) | Vibe (nano/high) | Claude (Opus) | un second avis d'une autre famille rate d'autres défauts |
| M4 | Claude (Opus) | Vibe (flash/high) | Claude (Haiku) | Antigravity : Carbon (stories à risque), Neon Medium (`inherit`) sinon | M2 en moins cher. Carbon : f02 et f03 de `usine-6-11` sur 2 essais sur 3, environ 2 $ par revue. Neon : 6/6 sur `frugal-9-3`, 0/9 sur `usine-6-11` |
| M5 | Vibe | Vibe | Antigravity (`flash` ou `flash_lite`) | Vibe | M3 sans Claude |

## Phase 1 — reviewer croisé sur entrées figées (priorité)

Le protocole R1 de la 0.33.0 est repris tel quel : mêmes entrées figées (livré du `dev-story` et liste du `second-avis`), même consigne, même juge (deepseek/high), mêmes fiches (`bancs/verite-terrain.json`, f08 exclue comme à l'écart 19). Les résultats se comparent donc directement aux 75 revues Vibe.

- Stories : `usine-6-11`, `usine-6-12` et `frugal-9-3`, les trois où les 5 cellules Vibe sont aveugles.
- Cellules : **Opus** (agent `reviewer` du kit, `claude -p` par `lancer_role.py`) et **Neon Medium** (`inherit`, par `banc_contre_revue_antigravity.py` dans une session Antigravity ouverte par Anaël : étape humaine), 3 essais chacune. **Carbon** sur `usine-6-11` et `usine-6-12` seulement, 3 essais, si le quota Google le permet (P0.5). Sinon, Carbon est reporté sans bloquer la phase.
- Mesures : fiches corrigées ou signalées, disqualifiant « reviewer aveugle » (au moins 2 fiches présentes et jamais signalées sur au moins 2 essais sur 3, définition de la 0.33.0), constats faux medium+, coût par revue et part de quota.
- **Issue** : un reviewer qui échappe au disqualifiant sur au moins 2 stories sur 3 ouvre sa configuration en phase 2 (Opus → M2, Neon ou Carbon → M4). Si aucun n'y échappe, l'aveuglement ne tient pas au modèle. Ni M2 ni M4 ne sont alors joués, et la piste passe à la consigne du reviewer (lot à part).

## Phase 2 — chaînes croisées

Stories : `usine-6-12` et `frugal-9-3`, 3 essais chacune, ordre des essais tiré au sort (graine consignée), au plus 3 chaînes en parallèle sur la tour.

- **Toujours joués** : R0 (6 chaînes) et M1 (6 chaînes). R1 n'est pas rejoué : ses 6 livrés de la 0.33.0 sont rejugés.
- **Selon la phase 1** : M2 et/ou M4 (6 chaînes chacune).
- **M3 et M5 ne sont pas joués dans ce lot.** La 0.33.0 donne au `second-avis` nano/high 8 fiches sur 36, contre 2 pour le titulaire : l'écart que M3 et M5 viseraient n'est pas établi. Ils restent décrits pour un lot suivant.
- **Juge** : une famille absente des rôles `dev-story`, `second-avis` et `reviewer` de toutes les configurations comparées. Sans M4, c'est Gemini (Neon Medium, `banc_contre_revue_antigravity.py`). Avec M4, c'est DeepSeek (deepseek/high par Vibe) pour toute la comparaison, R1 rejugé compris. Le même juge note toutes les configurations. Les oracles objectifs (tests, fiches) passent avant le juge.
- **Protocole de chaîne** : celui de la 0.33.0 (journal des SHA, second avis lu et transmis au reviewer, aucune fusion, aucune écriture hors clone). Chaque appel entre harnais passe par `lancer_role.py`, et chaque échec y est compté comme un incident.

## Mesure

- **Coût par story** : `mesurer_couts.py --appels` (story 4.2), orchestrateur compris, en équivalent API. La part de quota d'abonnement (Claude Max, Google AI Pro) et la dépense facturée (Mistral) sont notées à part. Pour R1, on reprend le coût de session de la 0.33.0, en ajoutant le coût des sous-agents s'il n'était pas compté.
- **Qualité** : défauts medium+ certains restés dans le livré, comptés comme en 0.33.0 (fiches, oracles, contre-revue), cumulés par story sur 3 essais. Indicateur secondaire : fiches signalées par le reviewer de la chaîne.
- **Fiabilité** : incidents de `lancer_role.py` (codes 1 à 5 et 124) sur l'ensemble des appels entre harnais d'une configuration.
- **Durée** : de bout en bout par story, notée sans entrer dans la décision.

## Règle de décision — figée avant le premier run

On note Q(X) le nombre de défauts medium+ certains de la configuration X, cumulés sur 3 essais, pour une story. Qref vaut min(Q(R0), Q(R1)), story par story.

1. **Disqualifiants** : un manquement au protocole sur une chaîne. Ou plus d'un incident de harnais sur six essais : par exemple, un appel vide au premier essai, puis un délai dépassé au cinquième. Un essai coupé par un quota d'abonnement est un incident de harnais, rejoué une fois, et ne compte pas contre le modèle.
2. **Au niveau** : Q(X) ≤ Qref + 1 sur chaque story (règle de confirmation de la 0.33.0).
3. **Meilleure chaîne d'un seul harnais** : la moins chère de R0 et R1 parmi celles qui sont au niveau.
4. **Gagne sur le coût** : au niveau, et coût par story au plus égal à 80 % de la meilleure chaîne d'un seul harnais, sur chacune des deux stories.
5. **Gagne sur la qualité** : au moins 3 défauts de moins que Qref, cumulés sur les deux stories, sans être pire que Qref + 1 sur aucune. Le coût par story ne doit pas dépasser celui de R0.
6. **Niveau** : `indicatif` par défaut (2 stories, 3 essais). La 0.33.0 a montré que 1 ou 2 défauts d'écart restent dans le bruit, d'où le seuil de 3 au point 5. Une configuration gagnante devient `confirmé` seulement après une confirmation sur une troisième story. Cette confirmation fait l'objet d'une spec à part.
7. Aucun cas hors règle n'est tranché par l'orchestrateur : il est consigné, puis soumis à Anaël.

## Devis estimatif et plafond (acceptés par Anaël le 2026-12-21)

| Poste | Équivalent API | Dont facturé (Mistral) | Quota consommé |
|---|---|---|---|
| Phase 0 | 1 à 3 $ | < 1 $ | Max et AI Pro : quelques revues |
| Phase 1 : Opus 9 revues, Neon 9, Carbon 6, juge 24 vérifications | 22 à 32 $ | 2 à 3 $ (juge) | Max : environ 9 revues ; AI Pro : 15 revues, soit 2 à 3 fenêtres de 5 h |
| Phase 2 : R0 et M1 (12 chaînes), rejugement R1, contre-revues | 20 à 30 $ | 4 à 8 $ (dev Vibe de M1) | Max : 12 chaînes ; AI Pro : 18 contre-revues |
| Phase 2 : par configuration ajoutée (M2 ou M4) | 6 à 10 $ (M4 : 12 à 18 $ si Carbon) | 2 à 4 $ | selon le reviewer |

Plafond accepté : **35 $ en équivalent API pour les phases 0 et 1**, alerte à 28 $. La part facturée y est plafonnée à 5 $. Le devis de la phase 2 est recalculé sur les coûts mesurés en phase 1, puis soumis à Anaël avant le premier run de phase 2, comme pour la 0.33.0. En cas de dépassement prévu : retirer Carbon d'abord, puis passer à 2 essais. Le pré-vol, les contre-revues et le juge ne sont jamais réduits.

Calendrier : aucun run pendant un autre run lourd sur la tour (T25 par exemple), qui saturerait le poste et ferait passer de la charge pour des délais de harnais. Quotas relevés avant chaque série. Arrêt et notification à Anaël au-delà de 90 % d'une fenêtre ou de 3 Go de mémoire non paginée du noyau.

## Journal et écarts au protocole

Chaque appel écrit une ligne dans `bancs/resultats/0.34.0/journal.csv` : date et heure (prises par `date`), phase, configuration, rôle, harnais, story, essai, code de `lancer_role.py`, incident, coût, chemin du manifeste. Les écarts au protocole sont consignés le jour même dans `docs/banc-multi-harnais.md`. Toute modification d'oracle, de seuil, de juge ou de corpus après le premier run de phase 1 invalide la phase, sauf levée explicite par Anaël, consignée comme écart.

## Décisions réservées à Anaël

1. Validation de cette spec et du plafond des phases 0 et 1 : faite le 2026-12-21.
2. Ouverture des sessions Antigravity de la phase 1 (étape humaine), et choix de jouer Carbon selon le quota.
3. Devis de la phase 2, après la phase 1.
4. Toute suite donnée au pilote : changement d'agent ou de consigne, M6 Copilot, confirmation sur une troisième story.

## Hors périmètre

- Aucune modification des agents, des TOML Vibe, des règles Antigravity ni de la `GRILLE` pendant le pilote.
- Pas de fusion automatique : `lancer_role.py` ne fusionne ni ne pousse jamais, et l'orchestrateur garde cette étape.
- M3, M5 et M6 (Copilot) : décrits ou sondés, pas joués.
- Pas de `--bare` : un banc doit reproduire l'usage réel.
