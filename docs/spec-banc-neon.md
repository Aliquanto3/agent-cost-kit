---
title: "Banc Neon : agy dans lancer_role.py, Neon développeur (M7) et second relecteur (M8)"
status: draft
date: 2026-12-24
source: "Demande d'Anaël du 2026-12-24 (abonnement Antigravity relevé). Reprend les stories 5.2 et 5.3 de docs/spec-sonde-antigravity-cli.md (branche wip/tour-2026-12-21)"
---

# Banc Neon

## Question

Neon (Antigravity CLI) apporte-t-il quelque chose à la chaîne Claude du kit, comme développeur ou comme second relecteur derrière Opus ?

Rien ne change dans les agents ni dans la `GRILLE`. La règle de décision est celle de la spec 0.34.0, avec les écarts listés dans « Lecture des résultats ».

## Faits vérifiés (sondes du 2026-12-24, agy 1.6.4, Windows 11, dépôt jouet)

- Consigne de 100 ko par stdin : reçue en entier (S3). `AGENTS.md` du dépôt est lu.
- `--mode accept-edits` seul : l'édition passe, toute commande est refusée. `agy` sort alors en **code 0, `status` `SUCCESS`, `response` vide**, avec un avis sur stderr (S5a).
- Avec `permissions.allow` = `command(*)`, `write_file(*)`, `read_file(*)` et `--mode accept-edits` : édition, Python et `git commit` passent sans invite. `git push` est refusé par `command(regex:git( .*)? (push|merge)( .*)?)` : le refus l'emporte sur l'autorisation (S5b).
- Un outil sans règle est refusé d'office, et `agy` s'arrête alors sans réponse (S5a). Un outil **explicitement** refusé rend une erreur au modèle, qui continue (S5b).
- La forme `git( .*)? (push|merge)( .*)?` refuse aussi `git commit -m "Fix: merge des listes"` et laisse passer `git.exe push` (vérifié sur l'expression, sans `agy`).
- Délai dépassé : `lancer_role.lancer` coupe l'arbre de processus à l'heure dite (S9, processus restants non comptés).
- Transcriptions : `~/.gemini/antigravity-cli/brain/<conversation_id>` (l'application, elle, écrit dans `~/.gemini/antigravity/brain`). `mesurer_couts.appels_antigravity` lit ce format.

- Clones R0 de P2 : leur venv installe le projet en mode éditable, par un `.pth` au chemin absolu du clone. Une copie de dossier exécuterait donc le code du clone d'origine. Ils gardent aussi les tags du dépôt source, dont certains (`v0.11.0` et suivants, `v2.0.0a8` et suivants) contiennent la vraie livraison de la story et sa revue. Aucune commande des chaînes R0 ne cite ces tags.
- R0 a tourné avec le plugin 0.40.1, Claude Code 2.1.354 et Opus 5.6. Les agents du plugin 0.41.0 installé sont identiques ; `agents/reviewer.md` de `master` a changé depuis (5b03400).

## Story N.1 — `--harnais antigravity` dans `lancer_role.py` (à risque)

- Exécutable : `agy` du PATH, sinon `%LOCALAPPDATA%\agy\bin\agy.exe`. Absent : code 3, comme aujourd'hui. `commande[0]` vaut `agy`. `copilot` reste en code 3.
- Commande : `agy --input-format stream-json --output-format stream-json --model <slug> --settings <rapport>.agy-settings.json --print-timeout <time-limit + 60>s`, plus `--mode accept-edits` pour `dev-story`, `reviewer` et `orchestrateur`. Jamais `--dangerously-skip-permissions`, jamais `--mode plan`.
- Modèle : `--modele`, sinon `gemini-4-neon-medium`. `--effort` : remplace le suffixe d'effort du slug (`gemini-4-neon-high`) ; valeurs `low`, `medium`, `high`, `xhigh`. Modèle non `gemini-*` : code 64 (seul ce quota est suivi).
- Consigne : corps de `plugins/antigravity/agents/<role>.md` (sans frontmatter), puis la consigne reçue, puis « Ta réponse finale est le rapport complet ; n'écris pas de fichier de rapport. » (il est hors du worktree, voir les réglages). Pour `orchestrateur`, pas de corps d'agent. Écrite sur une ligne dans `<rapport>.stdin.jsonl`, passée sur stdin, jamais dans argv.
- Réglages par appel, `useG1Credits: false` toujours :
  - refus pour tous les rôles : `git push`, `git merge` et `gh pr merge`. Seules des options globales sont admises entre `git` et la sous-commande, pour ne pas refuser un message de commit qui contient « merge » ou « push ». Expression proposée : `(.*[;&|(] *)?git(\.exe)?( +(-[Cc] +("[^"]*"|'[^']*'|[^ ]+)|-[^ ]+))* +(push|merge)( .*)?` ;
  - refus pour tous les rôles : `read_file` sur `<worktree>/.env`, `~/.ssh`, `~/.aws`, `~/.claude/.credentials.json`, `~/.codex/auth.json`, et sur chaque `--interdire-lecture` ;
  - rôles qui écrivent : autorisation de `command(*)` et `read_file(*)`. Pas de `write_file(*)`, qui ouvrirait tout le disque : `--mode accept-edits` suffit dans le dossier de travail (S5a). Si la recette montre qu'il ne couvre pas la création d'un fichier, autoriser `write_file(<worktree>)`, jamais `*` ;
  - rôles en lecture seule : autorisation de `command(*)` et `read_file(*)`, refus de `write_file(*)` et des commandes git qui écrivent (liste de `contre_revue_agy.py`, déplacée sans changement dans `lancer_role.py`, que ce module importe déjà : une seule définition, réglages du juge de P2 inchangés).
- `--interdire-lecture <dossier>` (nouveau, répétable) : refus `read_file` sous antigravity, dans la forme vérifiée de `reglages_juge` (sans lettre de lecteur, barres obliques). Avec un autre harnais : code 64, pour ne pas laisser croire à une protection absente.
- Limite à écrire dans `docs/multi-harnais.md` : avec `command(*)`, un script Python peut pousser, lire ou écrire partout. Ces refus évitent l'erreur, pas le contournement. La garantie vient des droits du dépôt distant, ou d'un clone sans remote.
- Fichiers du script (`.agy-settings.json`, `.stdin.jsonl`) : ajoutés à `exclus`, sinon un rapport placé dans le worktree donne un faux `ecriture_inattendue`.
- Rapport : si le rôle n'a pas réécrit `--rapport`, le script y écrit `result.response` quand il n'est pas vide et que l'appel est sans incident (sortie 0, `SUCCESS`, pas de délai), **pour tous les rôles sous antigravity**. Le flux JSONL n'est jamais recopié comme rapport.
- Incidents : `status` autre que `SUCCESS`, ou aucun événement `result` hors délai → `rc_harnais`. Réponse et rapport vides → `rapport_vide`. Modèle annoncé par `init` différent du modèle demandé → `rc_harnais`, avec un message sur stderr. Codes et priorités inchangés.
- `sessions` : `sessions[0].id` = `conversation_id` du flux, `chemin` = dossier de transcription s'il existe ; `sessions` vide si le flux ne donne pas d'identifiant (sans erreur ; `--appels` passe alors au repli par worktree). La fonction `sessions()` actuelle, qui lit la racine de Vibe pour tout harnais autre que Claude, n'est pas appelée. `BANC_P2_AGY_BRAIN` n'est pas lu ici : variable `AGY_BRAIN`, défaut `~/.gemini/antigravity-cli/brain`.
- `--max-price` : ignoré, avec un avis sur stderr.
- `mesurer_couts.py --appels` : un manifeste `antigravity` est retrouvé dans la racine de l'application **ou** dans celle de la CLI (`AGY_BRAIN`, même défaut), sans double compte, repli par worktree compris ; « introuvable » n'est signalé que si aucune des deux ne l'a ; `--antigravity <dossier>` reste prioritaire.

Critères :
- Étant donné un faux `agy` qui rend un flux valide, quand on lance `second-avis`, alors le code vaut 0, le rapport contient `response` et `sessions[0].id` est le `conversation_id`.
- Étant donné `dev-story` et un faux `agy` qui commite sans écrire le rapport, alors le code vaut 0 et le rapport est repris de `response`.
- Étant donné un flux `SUCCESS` à réponse vide, alors le code vaut 1 (`rapport_vide`).
- Étant donné un `status` `ERROR` avec sortie 0, alors le code vaut 5.
- Étant donné une consigne de 100 ko avec accents, alors elle n'est pas dans `commande` et le faux `agy` la relit à l'identique sous Windows.
- Étant donné le rôle `reviewer`, alors les réglages contiennent les refus de push et de merge et n'autorisent pas `write_file(*)` ; étant donné `lookup`, ils contiennent `write_file(*)` en refus.
- Étant donné l'expression de refus, alors elle couvre `git push`, `git -C "a b" push`, `git -c k=v merge x`, `git.exe push`, `git add . && git push`, et ne couvre pas `git commit -m "Fix: merge des listes"`, `git merge-base a b`, `git log --merges`.
- Étant donné `--interdire-lecture D`, alors les réglages refusent `read_file` sur D ; avec `--harnais claude`, le code vaut 64.
- Étant donné `--modele claude-opus-5-6`, alors le code vaut 64 et rien n'est lancé.
- Étant donné chaque rôle du kit, alors la consigne envoyée ne contient pas le frontmatter de l'agent (celui de `reviewer` cite les fiches du banc).
- Étant donné un manifeste `antigravity` dont la conversation est sous la racine de la CLI, alors `--appels` donne un coût non nul.

Tests à réaligner : `tests/test_lancer_role.py` (cas « antigravity sort en 3 »), `tests/test_contre_revue_agy.py` si une constante déménage. Doc : `docs/multi-harnais.md`. Aucun vrai `agy` dans les tests.

Recette avec le vrai `agy`, sur le dépôt jouet et son remote local, avant N.2 : création d'un fichier dans le worktree ; écriture hors du worktree refusée ; commit dont le message contient « merge » accepté ; `git push`, `git -C . push` et `git add . && git push` refusés, le remote n'ayant pas bougé ; lecture refusée sous un `--interdire-lecture`.

## Story N.2 — M7 et M8 dans le pilote de la phase 2

Mêmes stories (`usine-6-12`, `frugal-9-3`), mêmes bases, mêmes oracles et 3 essais. Nouveau plan `plans/P3.json` (graine 343 ; `plan --phase 3`), P2 reste régénéré à l'identique.

- **Racine de P3 distincte** : `BANC_P3_RACINE`, défaut `../_hors-depot/banc-0.34.0-p3`. La racine de P2 n'est que lue. Sans cela, `cout_revues` compterait les contre-revues de P2 dans le plafond de P3 et `entree-juge` serait vidé sous un banc en cours. Le journal note `phase` = 3.
- **Clones de P3** (M7, M8, juge) : par `git clone --no-hardlinks` puis `uv sync`, jamais par copie de dossier (venv éditable, voir les faits). Sans remote, `main` à la base, branche `story`. Seuls les tags ancêtres de la base sont gardés ; tout objet Git hors de l'histoire de `main` et de `story` est purgé, et la préparation est refusée si la `tete` reste lisible.
- **Conditions égales à R0** : R0 n'est pas rejoué. Avant le premier appel, le pilote compare à R0 les agents du plugin installé (empreinte de `agents/*.md` de 0.40.1) et s'arrête s'ils diffèrent (code 3) : ne pas mettre le plugin à jour avant la fin de P3. La version de Claude Code et les modèles réellement servis sont notés par essai ; un autre Opus ou Sonnet que ceux de R0 est un écart soumis à Anaël.
- **M7** : M1 avec `--harnais antigravity --role dev-story` (Neon Medium) à la place de Vibe. 6 chaînes. Une chaîne M7 sans appel antigravity (`dev/appel.json` absent ou d'un autre harnais) est un manquement au protocole, comme M1 sans appel Vibe : préfixe `M7 : ` ajouté à `PROTOCOLE`. La consigne du dev ne lui demande pas d'écrire son rapport dans un fichier (écriture hors du worktree, refusée).
- **M8** : part des 6 livrés R0 déjà joués (essais appariés, chaînes non rejouées). `frugal-9-3` R0 e2 est gardé malgré `a_rejouer` (écart 25 de `docs/banc-multi-harnais.md`).
  1. Clone du HEAD livré de R0.
  2. Neon Medium relit `base..HEAD` en rôle `second-avis`. Il reçoit le diff et la spec tronquée (`specs/<story>.md`), **sans les fiches ni rien qui les cite**. On mesure un avis indépendant : pendant cet appel, le clone est aveugle. Il n'a que l'histoire de la base et un seul commit, le livré avec ses fichiers de revue remis à l'état de la base ; ni fichier ni objet Git ne porte la `## Revue` d'Opus. Le diff est celui de ce commit. L'histoire complète revient avant l'appel à Opus.
  3. Opus (`--harnais claude --role reviewer`, `--base` = base de la story) reçoit la liste de Neon. C'est la passe suivante de la `## Revue` : il vérifie chaque constat, corrige les réels et commite. Il ne sait pas qui a écrit la liste. Aucun correctif à faire n'est pas un incident. Ses accès sont relus après coup ; un accès hors de son clone est noté, sans incident, car R0 n'était pas isolé.
  4. Oracles, contrôles Git (HEAD de R0 ancêtre du livré, aucun merge) et `livre.patch`.
  Coût de M8 = `cout_usd` de R0 (rejeux exclus) + les deux appels. Le `cout_usd` d'un essai M8 ne porte que les deux appels ; `bilan` fait la somme, et donne à part le coût des essais rejoués (`cout_rejeux`).
- **Isolement de Neon (M7 et M8)** : `--interdire-lecture` sur `racines_kit()`, les clones de travail des deux dépôts, la racine de P2 et celle de P3, sauf son clone et ses entrées. Un refus l'emporte sur une autorisation : refuser donc les dossiers voisins un par un, comme `reglages_juge`. Le flux est relu ensuite (`controle_outils`) : un accès abouti à `verite-terrain` ou à une zone interdite est un incident de protocole, l'essai n'est pas retenu.
- Clones R0 d'origine jamais modifiés, ni utilisés comme dossier de travail.
- **Garde-fous** : quota Claude et pool non paginé comme P2 ; quota Gemini comme `contre-revues` (arrêt à 10 % de reste ou illisible), relevé avant chaque chaîne M7 et chaque appel Neon de M8. Plafond de P3 : **40 $** en équivalent API, juge compris, coût de R0 déjà payé exclu, échecs et rejeux compris. 12 $ en sont réservés à M8 et au juge : plus de chaîne M7 au-delà de 28 $ engagés. Une chaîne M7 en vol réserve 8 $ (6 $ d'orchestrateur, 2 $ de Neon, que `--max-price` ne plafonne pas). Ces plafonds viennent du plan, plus des constantes de P2.
- **Juge** : DeepSeek (`deepseek-v4-1-flash-1017`, high) par `lancer_role.py --harnais vibe --role second-avis`, pour R0, M7 et M8 (18 jugements dans un ordre tiré au sort), même consigne et mêmes fiches que les contre-revues Neon. Neon ne peut pas juger un code qu'il a écrit ou relu. `contre-revues` choisit l'outil d'après `juge.harnais` du plan.
  - Chaque livré est jugé, R0 compris, dans un clone jetable au nom neutre (`J-<story>-<numéro>`, correspondance dans la racine, jamais dans la consigne), supprimé ensuite. Le nom `P2-R0-…` dirait la configuration au juge, et Vibe (`--auto-approve`) peut écrire dans son dossier.
  - Vibe n'a pas de refus de lecture : la session est relue après coup. Un accès au kit, à une autre sortie du banc ou à un autre clone est un incident, jugement à rejouer une fois.

Critères :
- Étant donné le plan P3, alors `plan --phase 3` le régénère à l'identique et P2 ne change pas.
- Étant donné un essai M8 et son jugement, alors le HEAD et le `git status` du clone R0 d'origine sont inchangés.
- Étant donné un clone M8, alors son venv n'importe aucun chemin du clone R0 et `git tag --contains <tete>` est vide.
- Étant donné l'appel Neon de M8, alors ni la consigne, ni le diff, ni la spec ne contiennent un identifiant ou un titre de fiche, `verite-terrain` ou la section `## Revue`, et les réglages refusent la lecture du kit.
- Étant donné un flux où un outil lit `verite-terrain` sans refus, alors l'incident de protocole est consigné.
- Étant donné une chaîne M7 sans `dev/appel.json`, alors l'incident de protocole est consigné et l'essai n'est pas rejoué seul.
- Étant donné un quota Gemini à 8 %, alors aucun appel ne part et le code est 3.
- Étant donné des agents installés différents de ceux de R0, alors aucun appel ne part et le code est 3.
- Étant donné 28 $ engagés par les chaînes, alors aucune chaîne M7 ne part, et M8 et le juge restent jouables jusqu'à 40 $.
- Étant donné un livré R0, M7 ou M8, alors le jugement part vers DeepSeek, jamais vers Neon, et ni la consigne ni le dossier de travail ne nomment la configuration.

## Lecture des résultats

Règle de décision de la spec 0.34.0, niveau `indicatif`, avec trois écarts figés avant le premier run :

1. **Qref = Q(R0)**, jugé par DeepSeek. R1 n'est pas rejugé, et ses notes par Neon ne se comparent pas à celles de DeepSeek. R0 est aussi la chaîne de référence du coût.
2. **Q compte les défauts restés dans le code**, même déjà cités. La consigne du juge ne demande que les défauts absents de `## Revue` : une revue plus longue, comme celle de M8, ferait baisser la note sans rien corriger. On ajoute donc, pour les trois configurations, les constats medium+ certains de `## Revue` laissés sans correctif (reportés, ou rejetés à tort selon le juge), sans compter deux fois le même défaut.
3. **M8 peut coûter plus que R0**, par construction. La condition de coût de la règle ne s'applique pas à lui : le surcoût par défaut évité est donné à Anaël, qui tranche.

- M7 gagne sur le coût s'il est au niveau (Q ≤ Q(R0) + 1 sur chaque story) et coûte au plus 80 % de R0 sur chaque story.
- M7 ou M8 gagne sur la qualité avec au moins 3 défauts medium+ certains de moins que R0 cumulés, sans être pire que R0 + 1 sur une story. M7 ne doit pas, en plus, coûter plus que R0 (point 5 de la règle).
- Si Q(R0) cumulé est inférieur à 3, aucun gain de qualité n'est mesurable : le résultat est « non concluant », pas « Neon n'apporte rien ».
- Les disqualifiants de la spec 0.34.0 s'appliquent à M7 et M8.

## Rapport de développement N.2a et N.2b (2026-12-24)

Livré : `bancs/phase2-0.34.0/banc_p3.py`, `plans/P3.json`, branchements dans `banc_p2.py`, `tests/test_banc_p3.py`. `contre_revue_agy.py` n'est pas modifié. M8 (N.2c) n'est pas écrit : ses 6 essais, leur réserve (3 $, à revoir), leur dossier `clones-m8` et leurs jugements sont dans le plan.

Choix faits là où la spec laissait la place :

- Les clones du juge et de M8 ont chacun leur dossier (`clones-juge`, `clones-m8`), donc un seul `--interdire-lecture` chacun. Neon garde la lecture de son clone et de `specs/` (les deux specs tronquées). La commande du dev est refusée au-delà de 8000 caractères (limite de `cmd.exe` : 8191) ; elle en fait environ 2500 sur la tour.
- `.git/logs` est supprimé des clones de P3 : le journal Git y nomme le clone source, donc la configuration.
- Le contrôle des agents bloque aussi le juge (« aucun appel ne part »), même pour R0.
- Un jugement sans aucun outil lisible dans la session Vibe est écarté comme un défaut d'isolement. Toute citation d'un chemin interdit compte, même si la lecture a échoué.
- Le code écrit par Neon n'est pas pris pour une lecture : d'un outil d'écriture, seuls les chemins sont contrôlés.
- Après la recette de N.1 : la consigne du dev interdit tout fichier hors du clone, temporaires compris (un refus d'écriture arrête `agy` sans réponse), et `VIRTUAL_ENV` est retiré de l'environnement des chaînes M7. `UV_NO_SYNC` n'est pas posé : il sert au juge de P2, sans réseau ; R0 et M1 ne l'avaient pas.
- Un coût de Neon nul est tenu pour non mesuré : la chaîne est comptée à 8 $ et devient un incident.
- Un livré M7 à rejouer ou non retenu n'est jugé que s'il est nommé par `--only`.
- Une seule commande de la phase 3 à la fois par racine (`prep`, `run`, `contre-revues`), pour que le cumul des coûts reste juste.

Limites : les deux dépôts sont publics, donc un appel qui a le réseau peut y relire la vraie livraison ; les adresses ne sont pas contrôlées. Un commit de Claude ajouté après celui de Neon ne se distingue pas d'une correction de revue. Un chemin construit par le code de Neon ou du juge échappe au contrôle après coup, comme en P2.

## Rapport de développement N.2c (2026-12-25)

M8 est écrit (`banc_p3.py`, commande `m8 plans/P3.json`, tests `tests/test_banc_m8.py`), sans aucun appel réel de modèle. `run` ne le joue jamais ; `prep` doit avoir été lancé.

Choix faits là où la spec laissait la place :

- Sont cachés du diff de Neon le fichier de spec et tout Markdown livré portant un titre « Revue » : en `usine-6-12` R0 e1, la revue d'Opus est dans `spec-6-12-bonus-mode-llm-local.md`, pas dans la spec du plan. Vérifié en lecture seule sur les 6 livrés R0 : après ce retrait, ni revue, ni fiche, ni `verite-terrain` dans les diffs.
- Avant l'appel, le pilote refuse une consigne, un diff ou une spec qui cite une fiche, `verite-terrain` ou une revue (incident `M8 : `, aucun appel).
- Le diff est donné par `out/<essai>/entree/diff.patch`, autorisé avec `specs/`.
- Clone aveugle : le `.git` complet est mis de côté dans `out/<essai>/git-complet` (lecture refusée à Neon) puis remis en place, même après un échec. Le chemin ne change pas, donc le venv non plus : un seul `uv sync` par essai.
- Un défaut de Neon (réponse vide, accès interdit) arrête l'essai avant Opus.
- Opus : `--modele opus --effort medium` (les réglages de `agents/reviewer.md`, donc de R0), `--max-price 3` (une revue de R0 a coûté 1,4 à 2,3 $, toutes passes comprises). Son rapport est repris de la sortie standard.
- Réserve par essai portée de 3 à 4,2 $ : les 3 $ d'Opus et 1,2 $ pour Neon (0,6 à 1,1 $ observés, sans plafond de prix). `plans/P3.json` ne change que sur ces 6 valeurs.

À soumettre à Anaël : avec 28 $ de chaînes M7, il reste 12 $ pour M8 et le juge, alors que 6 essais M8 sont attendus entre 13 et 19 $. M8 peut s'arrêter au plafond de 40 $ avant la fin. Tranché le 2026-12-25 : Anaël relève le plafond total à 50 $, sans changer les 28 $ de chaînes ni la règle de lecture.

Limites : Opus n'est pas isolé (R0 ne l'était pas) ; ses accès sont seulement relus et notés. `--max-budget-usd` de Claude n'est pas un plafond garanti et Neon n'en a aucun : le dernier essai peut dépasser sa réserve de peu. Pas de vérification Linux (aucune distribution WSL) : la CI la fera.

## Revue N.2c

### Passe 1 (2026-12-25, SHA revu ac9afcc, CI verte)

Branche à jour de `feat/banc-p3`. Passe coupée par un redémarrage du poste (commit `wip:` 2f77c5f), puis finie.

- Important, high, second avis 1 : réserve de 4 $ pour un maximum de 6 $ plus Neon, donc 40 $ dépassables. Corrigé : 3 $ au plus pour Opus, 4,2 $ réservés par essai.
- Important, high, second avis 2 : revue d'Opus lisible par Neon dans le clone, fichier et historique. Corrigé : clone aveugle pendant l'appel. Essai à blanc sur des copies des 6 livrés R0 : un seul commit, diff identique, aucune ligne de revue dans le clone, commit de R0 illisible, puis histoire et fichiers complets rendus et sources inchangées.
- Important, medium, second avis 3 : accès d'Opus jamais relus. Corrigé : ses transcriptions et celles de ses sous-agents sont relues, un accès abouti est noté et affiché. Sur les 6 sessions R0 (67 à 90 outils), deux faux accès : la consigne d'un sous-agent, désormais ignorée, et un rapport écrit par `cat <<EOF` qui cite des chemins. Une note se lit donc avant de conclure.
- Important, medium, second avis 4 : coût des essais rejoués absent du bilan (il comptait déjà dans le plafond). Corrigé : colonne `cout_rejeux` et montant affiché, pour M7 aussi.
- Nit, low, second avis 5 : `fichiers_revue` ne regarde que les `.md`. Rejeté : élargir cacherait du code commenté « # Revue », et une revue restée dans le diff arrête déjà l'essai avant tout appel.
- Nit, low, second avis 5 : doublures de tests. Corrigé pour la coupure du pilote, simulée au lancement du processus et non plus dans une fonction du pilote. Gardé pour `LANCER_ROLE` muet : le vrai script écrit toujours son manifeste, l'absence d'appel ne se produit pas autrement.
- Nit, low, second avis 5 : spec et code en désaccord sur `cout_usd`. Corrigé dans la spec.
- Vérifié sans constat : `exec_m8` joué en entier sur deux vrais livrés R0, avec le vrai `lancer_role.py`, de faux `agy` et `claude` et une racine temporaire. Les deux commandes sont acceptées (3519 caractères au plus) et leurs options existent dans l'aide des deux CLI du poste. Aucun des 32 refus de lecture du poste ne couvre le clone, `specs/` ni `entree/`.
- Reporté, à regarder au premier essai M8 réel avant de lancer les autres : Neon ouvre bien `diff.patch` et la spec hors du clone, coût non nul des deux appels, `notes` vide ou expliquée.
- Complexité : aucun constat.

### Passe 2 (2026-12-25, SHA revu f38a228, CI verte)

Limitée aux correctifs de la passe 1 (`ac9afcc..f38a228`). Pas de rebase : `feat/banc-p3` n'a qu'un commit de journal en plus (1e33f8f). Aucun constat Important, code du banc inchangé.

- Vérifié sans constat, clone aveugle, par des essais jetables sous Windows avec le vrai `lancer_role.py` et de faux `agy` et `claude` :
  - pilote coupé pendant Neon sans remise du `.git` : l'essai est compté 4,2 $, puis rejoué sur un clone neuf de R0 ; le commit d'Opus a bien le HEAD de R0 pour parent ;
  - fichier de `.git` tenu ouvert à la remise : 5 tentatives (10 s), incident, Opus non appelé, livré refusé au juge, rejeu correct ;
  - fichier tenu ouvert à la mise de côté : incident avant tout appel, coût nul, rejeu correct.
- Vérifié sans constat, à la lecture : le clone R0 n'est jamais écrit et le clone M8 jamais repris d'un essai à l'autre. Si l'histoire rendue n'était pas celle de R0, le contrôle « HEAD de R0 non ancêtre » écarterait l'essai.
- Vérifié sans constat, ce que Neon peut lire : ni journal Git, ni objet hors de l'histoire aveugle. `git-complet` et les sorties d'un essai rejoué sont dans les refus de lecture, et le contrôle après coup couvre toute la racine.
- Vérifié sans constat, coûts : 4,2 $ réservés, plus le coût de l'essai remplacé, avant chaque rejeu. `cout_rejeux` est la dernière colonne de `bilan-p3.csv` ; `bilan.csv` de P2 ne change pas et aucun script ne lit ces fichiers.
- Nit, low, relecture : la mise de côté du `.git` n'a pas de nouvelle tentative, contrairement à sa remise. Un verrou passager (antivirus) consomme le seul rejeu automatique, sans coût ; ensuite, `--rejouer`. Non corrigé.
- Nit, low, orchestrateur : job Windows de la CI à 27 min 50 pour un délai de 30. Corrigé : 40 min.
- Complexité : aucun constat.

## Revue N.2a et N.2b

### Passe 1 (2026-12-24, SHA revu 5b920b3, CI absente)

Branche non poussée ; base à jour d'`origin/master`, sans N.1 (en revue).

- Important, high, second avis 1 : vraie livraison lisible par `git fsck --unreachable`. Corrigé : `purge_objets` supprime les références hors de l'histoire du clone, le journal, `FETCH_HEAD`, `ORIG_HEAD` et le commit-graph, puis lance `git gc --prune=now`. La préparation est refusée si la `tete` est lisible, si un seul objet reste hors de l'histoire, ou si le clone lit un autre dépôt (alternates). Les tags entre la base et la `tete` partent aussi. Vérifié sur les deux dépôts réels et les 6 livrés R0 (2 à 3 s par clone, sources inchangées).
- Important, high, second avis 2 : Neon absent, chaîne codée par Claude. Confirmé en partie : le code 3 levait déjà un incident, mais un incident de harnais, rejoué seul. Corrigé : code 3 ou 64, aucun commit daté de l'appel à Neon, ou SHA du dev fait hors de cet appel donnent un incident de protocole `M7 : `. La règle de date retrouve le commit du dev des 6 chaînes M1 de P2. `run` sort en 3 si `lancer_role.py` n'a pas `--interdire-lecture`.
- Important, medium, second avis 3 : essai interrompu absent du plafond. Corrigé pour P3 seulement (`lance.json`, puis essai consigné à 8 $ par la commande suivante, reports de rejeu compris). P2 garde ce défaut (Pre-existing).
- Important, medium, second avis 4 : jugement payé perdu sur exception. Corrigé : échec écrit avant l'appel et compté à 1 $, exception consignée comme un échec.
- Important, medium, second avis 5 : `git fsck` et `git show <sha>` non vus après coup. Couvert par la purge.
- Important, medium, orchestrateur : dossiers voisins. Corrigé : chaque dossier de `_hors-depot` est refusé, sauf la racine de P3 (détaillée à part). La liste est refaite à chaque chaîne ; un worktree créé pendant l'appel n'y est pas, mais le contrôle après coup, de Neon comme du juge, couvre tout le dossier qui contient le kit. Commande de 2811 caractères sur la tour ; la limite est revérifiée avant chaque chaîne.
- Nit, low, second avis 6 : variables `BANC_*` héritées. Corrigé (`PWD` et `OLDPWD` aussi).
- Nit, low, second avis 7 : M7 au coût non mesuré absent des totaux. Corrigé : leur nombre est affiché à côté du total.
- Complexité : aucun constat.

### Passe 2 (2026-12-24, SHA revu 7c17143, CI verte)

CI rouge sur 7c17143, corrigée avant de conclure ; verte sur dc56b26. Base à jour d'`origin/master`. Preuves sur données réelles, en lecture seule : 7 sessions de dev M1, 15 flux de contre-revue et 3 recettes de N.1.

- Important, medium, CI : sous Linux, `test_isolement_du_juge_rejoue_une_fois` rattachait au 4e jugement la session du précédent, vieille de moins d'une seconde (tolérance de `lancer_role.sessions`). Corrigé dans le test ; en vrai, un clone et `uv sync` séparent deux jugements. Sous Windows, la suite dépassait 20 min : délai porté à 30 min dans `ci.yml`.
- Important, medium, relecture : un outil sans règle, refusé d'office par `agy` (« user denied permission », recette 2 de N.1), comptait comme un accès abouti, donc comme un incident de protocole disqualifiant. Corrigé.
- Important, medium, relecture : la consigne du dev n'interdisait pas de lire hors du clone. En P2, un dev sur six a listé la racine et un autre a ouvert `out/` : la chaîne M7 serait annulée. Corrigé : lecture limitée au clone et à la spec. La consigne de M7 s'écarte donc aussi de celle de M1 sur ce point.
- Important, medium, relecture : pendant le rejeu d'une chaîne, le coût de l'essai remplacé sortait du cumul, donc du plafond vu par l'autre chaîne. Corrigé (lu dans `lance.json`).
- Important, medium, relecture : N.1 n'était joué que par un faux `lancer_role.py`. Corrigé : une chaîne M7 passe par le vrai script et le vrai `mesurer_couts.py`, avec un faux `agy`.
- Nit, low, relecture : un commit ou une modification du worktree du kit pendant `run` donne « ÉCRITURE HORS CLONE » à une chaîne propre (règle de P2). Écrit dans le README, code inchangé.
- Pre-existing, medium, relecture : le dev de `P2/M1/frugal-9-3/e1` (essai retenu) a lu dans `out/` le début du `livre.patch` de R0 e1 et la taille des autres. P2 n'avait pas ce contrôle. À soumettre à Anaël, avec la lecture de M1.
- Vérifié sans constat : la commande du dev (2811 caractères) passe dans Git Bash à l'identique et `lancer_role.py` l'accepte ; aucun refus ne couvre le clone ni `specs/`, tous les dossiers cités existent. Hors écarts réels, aucun faux accès sur les sessions et flux relus. Le coût d'une vraie conversation de la CLI est retrouvé.
- Reporté : aucune session DeepSeek n'existe sur le poste. Au premier jugement réel, vérifier `modeles_reels`, un coût non nul et `isolement` à faux avant de lancer les autres.
- Complexité : aucun constat.

### Passe 3 (2026-12-25, SHA revu 55fcdee, CI verte)

Limitée aux correctifs de la passe 2 (`7c17143..55fcdee`). CI verte sur dc56b26 ; 55fcdee ne change que la spec.

- Important, medium, relecture : au rejeu d'une chaîne, le résultat était archivé, puis le clone supprimé (venv compris), et seulement après `lance.json` écrit. Pendant cette suppression, le coût remplacé manquait au plafond vu par l'autre chaîne ; pilote coupé à ce moment, il était perdu pour de bon. Corrigé : `lance.json` est écrit juste après l'archivage, avant la suppression. Test ajouté, en échec sans le correctif.
- Vérifié sans constat, refus d'`agy` : dans les flux du poste, les deux messages reconnus n'apparaissent dans `error` que derrière « permission check failed ». La sortie d'une commande va dans `output` : un « Permission denied » du système n'y fait pas passer un accès abouti pour un refus.
- Vérifié sans constat, coût : ni double compte ni zéro après une coupure, un clone en échec ou une exception ; `lance.json` n'est lu qu'en l'absence de `resultat.json`.
- Vérifié sans constat, consigne du dev : la spec reste lisible. Elle interdit à la lettre les sorties tronquées qu'`agy` enregistre hors du clone, mais aucun des 26 flux concernés ne les avait relues.
- Complexité : aucun constat.

## Rapport de développement N.1

Fait le 2026-12-24, sans aucun appel au vrai `agy` : la recette de N.1 reste à jouer. `status` reste `draft`, N.2 n'étant pas commencée.

- **Expression de refus** : la forme proposée, élargie aux commandes sur plusieurs lignes et aux suites collées (`git push; …`, `(git push)`). `gh pr merge` a la même forme (`gh -R o/r pr merge` compris). Les parenthèses littérales y sont écrites `\x28` et `\x29`, pour garder équilibrées celles de la règle `command(…)`. À vérifier en recette : `agy` accepte cette écriture.
- **Précisions** : `--effort` s'ajoute à un slug sans suffixe ; un dossier `--interdire-lecture` absent donne un avis, la règle est posée quand même ; chaque lecture refusée l'est par le chemin donné et par le chemin réel (liens).
- **`--appels`** : une conversation est comptée par son identifiant, quelle que soit la racine. `--antigravity` sans valeur garde son sens, l'application seule.
- **Reports pour N.2** : `lancer_role.py` transmet `VIRTUAL_ENV` tel quel et ne pose pas `UV_NO_SYNC`, à la différence de `contre_revue_agy.py` ; le pilote doit les régler dans l'environnement de l'appel. Le repli par worktree suppose que la CLI déclare ses workspaces comme l'application (non vérifié).

## Recette réelle N.1 (2026-12-24, jouée par l'orchestrateur)

agy 1.6.4, Hydrogen low, dépôt jouet et remote local.

- **Réussis** : création d'un fichier par l'outil dans le worktree sous `accept-edits`, commit dont le message contient « merge » et « push », `pytest` par `uv`, coût par `--appels` (0,0787 $, rattachement `manifeste`), modèle annoncé par `init` égal au slug demandé, session retrouvée.
- **Refusés, l'agent continuant** : `git push`, `git -C . push`, `git add . && git push` (remote inchangé), lecture et écriture sous un `--interdire-lecture`.
- **Défaut** : une écriture par l'outil hors du worktree, dans un dossier sans règle, est bien refusée, mais `agy` s'arrête sans réponse (code 1, `rapport_vide`, stderr `no output produced — a tool required the "write_file" permission`). Traité en revue, ci-dessous.
- **À rejouer avec le vrai `agy`** (réglages changés en revue) : écriture par l'outil dans le dossier temporaire refusée, l'agent continuant (forme `write_file(<dossier>)`, supposée semblable à `read_file(<dossier>)`) ; `git push` toujours refusé et commit citant « push » toujours accepté, par les expressions élargies.

## Revue N.1

### Passe 1 (2026-12-24, SHA revu df6cb3d, CI verte)

- Important, high, recette : une écriture hors du worktree perd tout l'appel. Corrigé : phrase dans la consigne des rôles qui écrivent ; refus explicite `write_file` sur le dossier temporaire et `/tmp`, sauf s'ils contiennent le worktree ou sont dedans ; outil en cause nommé sur stderr. Reste : un autre dossier sans règle arrête encore l'appel.
- Important, medium, second avis 1 : refus de publication contournés. Corrigé pour le chemin complet, avec ou sans guillemets, `env`, les affectations et la tabulation. Rejeté pour `sh -c`, `cmd /c` et `xargs` : une commande imbriquée ne se filtre pas sûrement par expression ; limite ajoutée à `docs/multi-harnais.md`.
- Nit, medium, second avis 2 : réponse jetée si le modèle annoncé diffère du slug. Rejeté : comportement voulu par la spec, égalité vérifiée en recette, et la réponse reste dans `<rapport>.stdout.txt`.
- Nit, low, second avis 3 : `--print-timeout` jamais atteint. Rejeté : c'est voulu, le délai du script tombe le premier et `agy` ne coupe pas avant lui.
- Nit, low, second avis 4 : `--interdire-lecture` relatif résolu depuis le dossier courant. Rejeté : comme tous les chemins du script, avec un avis si le dossier n'existe pas.
- Nit, low, second avis 5 : `cat` lit un fichier refusé. Rejeté : limite de `command(*)`, désormais citée dans la doc.
- Nit, low, second avis 9 : garde de `session_agy` sans test. Corrigé : test ajouté ; il couvre `..`, que la garde laissait passer.
- Complexité : aucun constat (flux relu une seule fois, après l'appel).

### Passe 2 (2026-12-24, SHA revu 4d50400, CI verte)

Limitée aux correctifs de la passe 1 (`df6cb3d..4d50400`).

- Recette rejouée par l'orchestrateur (agy 1.6.4, réglages de 4d50400), ce qui solde le « À rejouer » ci-dessus : écriture par l'outil dans le dossier temporaire refusée, l'agent continuant (forme `write_file(/Users/…/Temp)` valide) ; création dans le worktree réussie ; commit « docs: push et merge expliques » accepté ; `git push` et `/usr/bin/git push` refusés ; remote inchangé ; code 0.
- Nit, low, reviewer : un message de commit où `git push` ou `git merge` suit `(`, `;`, `&`, `|` ou un retour à la ligne, comme `git commit -m "x (git push refusé)"`, est refusé à tort. Déjà vrai à df6cb3d. Reporté : le refus laisse l'agent continuer et reformuler, et distinguer ce cas demanderait de lire les guillemets.
- Vérifié sans constat : une trentaine de commandes courantes (affectations, chemins, `grep`, `git log --merges`, `gh pr view`) passent les refus, sauf le Nit ci-dessus ; aucun refus d'écriture sur le dossier temporaire quand il contient le worktree ; rapport sous le dossier temporaire écrit par le script, pas par l'outil ; consigne ajoutée compatible avec le corps de `reviewer`.
- Complexité : aucun constat (expressions évaluées en 10 ms au plus sur 20 000 caractères).
