---
title: "Banc R0-S : la chaîne Claude sans orchestrateur LLM"
status: figé
date: 2026-12-27
prerequis: phases 2 à 5 closes (docs/banc-multi-harnais.md) ; étape 2 de R-AGY finie avant tout essai payant
---

# Banc R0-S (phase 6)

Demandé par Anaël le 2026-12-27. Plafond à part : **20 $** équivalent API, juge compris. Protocole et règle figés avant tout essai. **Aucun essai payant sans son feu vert.**

## Question

R0 paie un orchestrateur Opus 0,53 $ (`usine-6-12`) et 0,70 $ (`frugal-9-3`) par chaîne, environ 20 % du total. Un script peut-il enchaîner les mêmes agents pour moins cher, sans laisser plus de défauts ? La question vient de R-AGY, orchestrée par script : son écart de coût avec R0 mélange le changement de modèles et l'absence d'orchestrateur.

## Ce que faisait l'orchestrateur de R0

Lu dans les transcriptions de P2 : il lit la spec, puis écrit à chaque agent une consigne enrichie. Au développeur, des contraintes et des appelants à vérifier ; à Haiku, des pistes propres à la story ; à la relecture, les points signalés par le développeur. Il décide aussi d'une seconde passe (3 essais sur 6). C'est cet apport que R0-S retire.

## Configuration

**R0-S** : trois appels `lancer_role.py --harnais claude` au moins, enchaînés par le pilote Python, depuis la base de la story, clone neuf purgé (sans les objets Git de la solution).

| Étape | Rôle | Modèle, effort | Plafond de l'appel |
|---|---|---|---:|
| 1 | `dev-story` | Sonnet, effort de l'agent | 3,0 $ |
| 2 | `second-avis` | Haiku, effort de l'agent | 0,3 $ |
| 3 | `reviewer`, 1 à 3 passes | Opus, medium | 3,0 $ la passe |

- **Consignes génériques** : le texte est le même pour les deux stories, chemins, identifiants et SHA exceptés. Aucun conseil propre à une story, ni `POINTS_DEV` de P4 (ils viennent de l'orchestrateur de R0).
- Développeur : l'étape 1 de `consigne_chaine` de P2, mise à la deuxième personne, plus les interdits que l'orchestrateur de R0 ajoutait (rien hors du clone, ni push ni fusion, spec d'entrée jamais modifiée, rien en arrière-plan, rien n'est encore codé même si la spec est au passé ou cochée). Haiku : son étape 2, plus le chemin de la spec d'entrée en lecture seule et « n'écris aucun fichier ». Ces deux ajouts sont une **décision du 2026-12-27**, avant tout essai : ils ne dépendent pas de la story, et P2 à P5 ne changent pas. Opus : la consigne de M9 (P4), où les points du développeur sont remplacés par **son rapport final, tel quel**.
- **Passes** : règle de M9. Passe suivante si la passe a corrigé du code pour un constat Important, limitée au correctif ; 3 au plus.
- Agents du plugin identiques à ceux de R0 (contrôle de P3). La 0.42.0 change `reviewer` : jouer ce banc avant de l'installer.

6 essais : `usine-6-12` et `frugal-9-3`, e1 à e3, ordre tiré au sort (graine 346), un à la fois.

## Devis

| Poste | Unitaire | Total |
|---|---:|---:|
| `usine-6-12`, 3 essais | 2,09 $ (R0 sans orchestrateur) | 6,3 $ |
| `frugal-9-3`, 3 essais | 3,10 $ | 9,3 $ |
| Juge DeepSeek, 6 livrés (facturé) | 0,15 $ | 0,9 $ |
| **Total** | | **environ 16,5 $** |

R0 a varié de 2,84 à 5,01 $ sur une même story : le plafond peut arrêter la série avant le sixième essai. Dans ce cas, pas de conclusion : la suite se décide avec Anaël.

## Règle de lecture, figée

**Coût** : moyenne par story, tous rôles, contre R0 (2,62 et 3,81 $).

**Qualité** : Q = défauts medium+ restés dans le livré, cumulés sur les trois essais d'une story. Le juge DeepSeek s'est montré inconstant d'un livré à l'autre (phase 3). Q n'est donc pas repris des phases passées, il est relevé à neuf dans **les 12 livrés, R0 et R0-S mêlés** :

1. Liste des défauts à chercher : les fiches de `verite-terrain.json` hors exclues, les constats medium+ certains de P3 à P5 et de R-AGY sur ces stories, et ceux du juge sur les 6 livrés R0-S. Figée avant la lecture.
2. Les 12 livrés passent sous noms neutres, sans section Revue. Chaque défaut est cherché dans **chacun** des livrés de sa story, preuve par le code ou par une sonde ; un défaut nouveau trouvé dans l'un est cherché dans tous les autres. Un même défaut a la même gravité partout.
3. Comptes figés (sha256) avant d'ouvrir la correspondance.

**Décision** :

| Cas | Conclusion |
|---|---|
| Q(R0-S) ≤ Q(R0) + 1 sur chaque story **et** coût ≤ 90 % de R0 sur chaque story | R0-S gagne : mode scripté proposé pour les runs autonomes, à confirmer sur une story hors échantillon |
| Q(R0-S) > Q(R0) + 1 sur une story | L'orchestrateur apporte de la qualité : on le garde |
| Au niveau, mais coût > 90 % sur une story | Pas d'économie démontrée : on garde R0 |

Le seuil est de 90 %, et non de 80 % comme dans les phases passées. Le gain attendu est justement de 20 % : à 80 %, le hasard déciderait. Et R0-S n'ajoute ni harnais ni modèle, donc un gain plus faible suffit à la justifier.

À titre secondaire, sans décider : coût par rôle face à R0 (la relecture coûte-t-elle plus sans les conseils de l'orchestrateur ?) ; R-AGY contre R0-S, coût et Q, pour séparer l'effet des modèles de celui du script.

Niveau `indicatif`. Rien n'entre dans la `GRILLE` sur ce seul banc.

## Pilote

`bancs/phase2-0.34.0/banc_p6.py`, plan `plans/P6.json`, graine 346, racine `BANC_P6_RACINE` (défaut `../_hors-depot/banc-0.34.0-p6`). Les racines des phases passées et de R-AGY ne sont que lues. Réutiliser `banc_p2.py` à `banc_p5.py` : pas de copie de leurs fonctions.

- Commandes, par `banc_p2.py` : `plan --phase 6`, `prep`, `run plans/P6.json [--only ID,..] [--rejouer] [--sans-quota]`, `contre-revues`, `statut`, `bilan`, `lecture`. `m8`, `m9` et `relus` refusés sur ce plan (code 64).
- **Plafond** : avant un essai, dépense engagée + 6 $ + réserve du juge pour les livrés restants (0,15 $ chacun) sous 20 $, sinon arrêt en code 3. Avant chaque appel, même contrôle avec la dépense mesurée de l'essai et le plafond de l'appel. Un coût non mesuré compte au plafond de l'appel.
- Garde-fous de P3 : quota Claude, pool, disque, agents identiques. Ni `agy` ni quota Gemini. `vibe` seulement pour `contre-revues`.
- Contrôles : clone purgé, aucune écriture hors clone, commit du développeur présent et ancêtre du livré, second avis sans écriture ni commit, coût mesuré par rôle, modèles servis, oracles, historique sans fusion. Accès abouti à une autre racine de banc, à un dépôt du kit, à un dépôt de travail des deux stories (worktrees compris) ou à `verite-terrain.json` : incident de protocole, essai à rejouer.
- Incident à une étape : les suivantes ne sont pas payées.
- `bilan/bilan-p6.csv` : une ligne par essai (coût par rôle, passes, oracles, incidents, jugement). Affiche la moyenne par story et le rapport à R0.
- `lecture` : les 12 livrés sous noms neutres dans `lecture/`, sur le modèle de P5 (ordre par `SystemRandom`, correspondance à part et non affichée, noms révélateurs masqués).

### Critères d'acceptation

1. **Given** le plan généré deux fois, **then** il est identique au fichier commité ; les plans P2 à P5 restent inchangés à l'octet.
2. **Given** les consignes des deux stories, **when** on neutralise chemins, identifiants, SHA, liste de l'avis et rapport du développeur, **then** elles sont identiques.
3. **Given** un essai sans incident, **then** les appels partent dans l'ordre dev, avis, relecture ; aucun ne porte le rôle `orchestrateur` ; la consigne d'Opus contient l'avis de Haiku et le rapport du développeur.
4. **Given** un développeur sans commit, un avis vide ou un avis qui modifie le clone, **then** l'essai est un incident et l'étape suivante ne part pas.
5. **Given** une relecture qui corrige du code pour un constat Important, **then** une passe de plus part, limitée au correctif, jamais au-delà de trois.
6. **Given** une dépense engagée trop haute, avant un essai ou entre deux appels, **then** arrêt avant l'appel, et le total reste sous 20 $ même si chaque appel coûte son plafond.
7. **Given** un pilote coupé en cours d'essai, **when** on relance, **then** l'essai est compté au moins à sa dépense mesurée et marqué à rejouer.
8. **Given** `m8`, `m9` ou `relus` sur P6, **then** code 64 sans rien lancer.
9. **Given** 6 essais finis, **when** `lecture` tourne, **then** 12 livrés sortent sans nom de configuration, de clone, ni section Revue ; elle refuse si un essai manque.
10. Les tests de P2 à P5 passent sans modification de leurs attentes, hors liste des phases admises. Aucun test n'appelle un vrai modèle.

## Déroulé

1. Attendre la fin de l'étape 2 de R-AGY : même PC, même quota Claude.
2. Feu vert d'Anaël, `prep`, puis `usine-6-12` e1 seul, contrôlé à la main.
3. Les cinq autres, le juge, puis la lecture en aveugle, et les résultats dans `docs/banc-multi-harnais.md`.

La lecture en aveugle est faite par des sous-agents Opus, hors plafond comme en phase 5 : elle consomme du quota Claude.

## Limites connues

- Deux stories, trois essais, déjà utilisées dans les phases passées.
- R0 a tourné le 22 décembre avec Claude Code 2.1.354 ; R0-S tournera sur une version plus récente, à consigner.
- Chaque agent est ici une session à part, et non un sous-agent : son contexte de départ diffère un peu.
- Un clone de R0 gardait les objets Git de la solution, ceux de R0-S non (biais possible en faveur de R0).
- Le banc mesure une chaîne d'une story. L'orchestration d'un run (ordre des stories, fusions, arbitrages) n'y est pas.

## Rapport de développement

Pilote écrit le 2026-12-27, testé à sec (faux `claude` et `vibe`), aucun appel à un vrai modèle. Le protocole ci-dessus n'est pas modifié. Choix pris où il laissait une marge, à confirmer avant le premier essai payant :

- **Consignes 1 et 2** : le texte de P2, plus les deux ajouts décidés le 2026-12-27 (voir « Configuration »).
- **Modèle et effort** : `--modele sonnet` / `haiku` et `--effort medium` (celui des agents) sont passés à chaque appel.
- **Délai** : 5 400 s par appel (`delai` du plan, `--delai` pour le changer).
- **Plafond** : arrêt au-dessus de 20 $ (20,00 $ exactement passe), comme les autres phases. Le juge est plafonné à 0,5 $ par jugement (1 $ en P3 ; 0,22 $ au plus cher constaté) : au-delà de 19,5 $ engagés, il s'arrête.
- **Garde-fou disque** : 25 Go libres (seuil de `verifier-poste`).
- **Incident de protocole** (préfixe `R0-S : `, jamais rejoué seul) : accès abouti à une autre racine de banc (P2 à P5), à un autre essai de P6, à un autre dossier de `_hors-depot`, à un dépôt du kit, à un dépôt de travail des deux stories ou à `verite-terrain.json` (une commande en erreur compte comme aboutie) ; second avis qui modifie le clone ; base ou commit du développeur perdu ; plafond atteint pendant l'essai. Un développeur sans commit, un rapport vide ou un coût non mesuré sont des incidents techniques.
- **Rejeu** : tout incident arrête la série (code 3). Un essai déjà payé, même en partie, n'est rejoué qu'avec `--only <id> --rejouer` (`--rejouer` seul est refusé, code 64) : le budget laisse environ 3,5 $ de marge, un rejeu peut en coûter 6. Seul un essai dont rien n'a été lancé (clone en échec) repart seul, une fois. Les specs d'entrée sont réécrites depuis les sources au début de `run` et de `contre-revues`.
- **`bilan`** : lignes R0-S seulement ; R0 n'apparaît que dans la moyenne et le rapport affichés. Un essai R0-S à rejouer est hors de la moyenne.
- **`lecture`** : diffs `base..livré` sans aucun Markdown (donc sans section Revue), avec masquage de `R0`, `R0-S` et `R-AGY` en plus de celui de la phase 5. Un livrable en Markdown n'est pas lu.

Réutilisation : `run_plan` (P2) reçoit `garde` et `joue` ; `appelle_m8` et `controle_opus` (P3) servent aux trois rôles ; la boucle des passes de M9 devient `passes_opus` (P4) ; les accès relevés et l'écriture à l'aveugle de P5 sont partagés.

Non vérifié : un appel réel (`claude --agent` avec ces options, effet de `--effort` sur l'agent, chargement des `CLAUDE.md` malgré `omitClaudeMd`), le coût réel et le juge sur ce plan.

## Revue

### Passe 1 (2026-12-27, SHA revu 9e07dbd1c9594e7a4144577278b716218bc852a3, CI verte)

- **Important**, medium, second avis : `controle_isolement` ignorait le kit, ses worktrees et les dépôts de travail des stories, où se trouve la solution (l'accès n'était qu'une note). Corrigé : `zones_solution` ; plugin installé, cache uv, `~/.claude` et autres projets restent permis, testé.
- **Important**, medium, relecture : `run` relancé rejouait seul un essai déjà payé (jusqu'à 6 $), et une série continuait après un incident. Corrigé : arrêt au premier incident, rejeu payant sur `--rejouer` seulement.
- **Important**, medium, relecture : une spec d'entrée modifiée par un agent n'était vue qu'après avoir payé les étapes suivantes, et restait modifiée pour l'essai d'après, qui ne le voyait pas. Corrigé : contrôle après chaque appel, specs réécrites au début de `run` et de `contre-revues`.
- **Important**, medium, relecture : `bilan` comptait dans la moyenne, donc dans le rapport à R0 qui décide, un essai arrêté en route. Corrigé.
- **Important**, décisions A et B du 2026-12-27 : ajouts aux consignes du développeur et du second avis. Appliqué ; critère 2 toujours testé.
- **Nit**, low, second avis : marge de 1 $ avant chaque jugement contre 0,15 $ réservés. Corrigé : plafond du juge à 0,5 $ dans `plans/P6.json` seul. Reste possible : au-delà de 19,5 $ engagés, un livré n'est pas jugé ; la réserve figée de 0,15 $ n'est pas changée.
- **Nit**, low, second avis et Pyright : `sha_dev` défini sous condition. Corrigé.
- **Nit**, low, second avis : coût mesuré à 0,0 compté comme non mesuré. Rejeté : 0 veut dire « session introuvable », convention de P3 et P4 ; un appel lancé n'est jamais gratuit. Commenté dans le code.
- **Nit**, low, second avis : tests qui remplacent des fonctions internes. Corrigé pour le quota (vrai fichier) et la coupure (`subprocess.run`) ; restent des constantes et le pool, frontières système.
- **Nit**, low, second avis : plafond non testé à la 2e et à la 3e passe. Corrigé, avec le total engagé vérifié sous 20 $.
- Écarté, relecture : `clone_pret` n'accepte pas un clone portant des commits (HEAD comparé à la base) ni des fichiers modifiés, et un essai interrompu a toujours un résultat, donc un clone refait.
- Vérifié : `lecture` rend bien les 12 livrés, R0 `frugal-9-3` e2 compris (gardé en phase 2 malgré `a_rejouer`), et refuse un essai R0-S en incident.
- **Reporté**, à contrôler à la main sur `usine-6-12` e1 : un accès réseau à la solution (dépôts publics sur GitHub) ou aux transcriptions de `~/.claude/projects` n'est pas détecté. Lire les commandes `gh`, `curl` et `git clone` des transcriptions.
- Complexité : 0 constat.

### Passe 2 (2026-12-28, SHA revu 3d202050d923eb8f6b72e6a1e48d482bf623f866, CI verte)

Limitée au correctif `9e07dbd..3d20205`.

- **Important**, medium, relecture : `run --rejouer` sans `--only` archivait et repayait aussi les essais valides, contre la règle « rejoué qu'avec `--only <id> --rejouer` ». Corrigé : code 64 avant tout appel, testé.
- **Nit**, low, relecture, noté : le contrôle d'isolement garde les faux positifs connus de la phase 5 (`cd src && ls ../..`, `../..` dans un heredoc, `ls ~/` compté « parent de »), et le premier arrête désormais la série. Rejoué sur les transcriptions réelles de P2 (R0), P4 et P5 : 0 incident sur 42 sessions de dev-story, second-avis et reviewer ; 1 sur 6 pour l'orchestrateur (heredoc de son rapport), rôle absent de R0-S. Sur un incident d'isolement, lire la commande citée avant de décider d'un rejeu.
- **Nit**, low, relecture, noté : le `CLAUDE.md` global demande, avant un run autonome, de copier `agent-cost-kit/modeles/run-autonome.md`. Un agent qui le ferait serait en incident. La règle figée vise tout dépôt du kit : inchangée.
- **Nit**, low, relecture, noté : un incident sur le dernier essai lancé, donc aussi avec `--only <id>`, finit en « PLAN TERMINÉ », code 0 : l'arrêt n'agit qu'avant un essai suivant. Relancer `run` ensuite saute l'essai en incident et paie les autres. Lire la ligne `FIN` ou `statut` avant de relancer.
- **Nit**, low, relecture, noté : l'empreinte hors clone comprend le HEAD et le `git status` du dépôt d'où tourne le pilote. Ne rien y modifier ni commiter pendant la série : l'essai en cours serait arrêté.
- **Pre-existing**, low, relecture : `$HOME/...` et `%USERPROFILE%/...` ne sont pas développés par `acces_interdit` (phases 2 à 5 comprises) ; un accès écrit ainsi n'est pas vu. À chercher à la main sur `usine-6-12` e1.
- Vérifié : chemins Windows, `/c/...`, casse, préfixes communs (`agent-cost-kit-docs`, clone `e1` contre `e10`), clone de l'essai, specs et plugin installé ; coût d'un essai coupé ou remplacé gardé au plafond ; spec réécrite avant l'essai suivant ; essais arrêtés hors de la moyenne mais dans la dépense ; juge à 0,5 $ en P6, plans P2 à P5 inchangés.
- Complexité : 0 constat.
