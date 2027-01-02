# Banc du pilote multi-harnais (spec 0.34.0)

Résultats de la phase 0 (pré-vol) et de la phase 1 (reviewer croisé) du pilote. Joué le 2026-12-21 sur le poste d'Anaël. CLI : `vibe 3.2.3`, `claude 2.1.353 (Claude Code)`, `copilot 1.0.129`, Antigravity 2.0 (application de bureau).

## Objet

Question de la spec (`docs/spec-0.34.0-multi-harnais.md`) : une chaîne qui mélange les harnais coûte-t-elle moins, ou laisse-t-elle moins de défauts, que la meilleure chaîne d'un seul harnais ?

Question prioritaire, héritée de la 0.33.0 : le reviewer Vibe est « aveugle » dans les 5 cellules testées. Un reviewer d'une autre famille (Opus, Neon) voit-il les fiches que Vibe ne signale jamais, sur les mêmes entrées ?

Ce document consigne la phase 0 (sondes sur un dépôt jouet), la phase 1 (reviewer croisé sur entrées figées) et les écarts au protocole. La règle de décision et le plafond restent ceux de la spec, figés avant le premier run. Aucun agent, aucune `GRILLE` et aucune consigne du kit ne change dans ce lot.

## Phase 0 — pré-vol

Dépôt jouet hors dépôt (`banc-0.34.0/jouet-src`). Sondes lancées par `scripts/lancer_role.py` (4.1), durées lues dans `appel.json`.

| Sonde | Vérifie | Résultat | Ce qui est fermé |
|---|---|---|---|
| P0.1 | Claude → Vibe, `dev-story`, en arrière-plan, plus de 10 min | **Réussie avec réserve** : code 0, 6 commits (un par point), 59 tests verts, aucune invite. Mais la tâche n'a duré que 2 min 39 (159 s) : la limite de 10 min n'est pas éprouvée | Rien. M1 reste ouvert : la limite de 10 min sera éprouvée par les revues Opus de la phase 1 |
| P0.2 | Vibe → Claude, `reviewer`, hooks et `CLAUDE.md` chargés | **Réussie** : code 0, 58 s, marqueur `MARQUEUR-P02-7f3a` en tête du rapport Claude, correctif commité, rapport écrit hors du worktree sans invite | Rien. M2 reste ouvert |
| P0.3 | Antigravity sans interaction | **Ratée** : Antigravity 2.0 n'est installé qu'en application de bureau (Electron). Ni `antigravity` ni `agy` sur le `PATH` ; le dossier `resources/bin` ne contient que deux binaires internes. Aucune commande sans interaction prouvée | M4 et M5 en chaîne. Antigravity ne joue qu'en phase 1, par `run_workflow` dans une session d'Anaël |
| P0.4 | Coût d'un appel Antigravity rattaché à sa story par `--appels` | **Ratée** par dépendance : `lancer_role.py` n'appelle pas Antigravity | M4 et M5 fermées. Le coût Neon de la phase 1 se lit par `mesurer_couts.py --antigravity` |
| P0.5 | Quotas avant et après une revue Opus et une revue Neon | **Partie Claude faite** : quota 7 j de 58 % à 59 % pour une revue Opus courte. La granularité est de 1 % : la part par revue est inférieure à 1 point. Pas de fenêtre 5 h affichée. **Partie Neon : à compléter** (session d'Anaël ; hebdomadaire 89 % restant et fenêtre 5 h 100 % restant avant) | Rien : elle sert à planifier les séries |
| P0.6 | Copilot CLI : `-p`, `--allow-tool`, `--max-ai-credits`, `--usage-output-file`, modèles sans requête premium | **Ratée sur le point « sans requête premium »**. Les trois premiers points sont tenus, le quatrième non : le modèle par défaut a coûté 1 requête premium | Aucune configuration du pilote. M6 non proposé en l'état |
| P0.7 | Entrées figées du R1 (0.33.0) toujours présentes | **Réussie** : `usine-6-11`, `usine-6-12`, `frugal-9-3` présents (base, ref, prompt, liste figée). 6 `livre.patch` « phase 1 » applicables à leur base (`git apply --cached --check` sur index temporaire) | Rien |
| P0.8 | Équivalence des consignes de rôle entre harnais | **Réussie** : `generer_cibles.py --verifier` vert (Antigravity 38 fichiers, Vibe 9 skills, 5 agents). Écarts déclarés de forme seulement : outil `Skill`, délai `Bash`, ligne `CLAUDE.md`, clause de hook, puces POSIX | Rien |

### Constats utiles par sonde

- **Versions** : `vibe 3.2.3` (P0.1, P0.2), `claude 2.1.353` (P0.2), `copilot 1.0.129` (P0.6).
- **Durées** (`duree_s` de `appel.json`, code 0 partout) : P0.1 159 s ; P0.2, côté Vibe orchestrateur (`principal`, effort `high`), 87 s ; P0.2, côté Claude `reviewer` (Opus, `medium`), 58 s.
- **P0.1** : `vibe -p --auto-approve` suffit à éviter toute invite. Le critère « plus de 10 min » demande une tâche plus longue.
- **P0.2** : `CLAUDE.md` est bien chargé par `claude -p` lancé depuis Vibe (marqueur retrouvé).
- **P0.5** : une revue Opus courte coûte moins de 1 point de quota 7 j.
- **P0.6, plafond** : `--max-ai-credits` plafonne la session, mais avec un minimum de 30 crédits (la valeur 2 est refusée).
- **P0.6, modèle par défaut** : `gpt-6-luna` a coûté 1 requête premium (`totalPremiumRequestCost` 1, 2 requêtes dont 1 facturée) pour une session de 11 s. C'est ce qui rate le point 4. Un compte Free n'a pas de requête premium à dépenser.
- **P0.6, statistiques** : `--usage-output-file` écrit un JSON lu par `bilan_tokens.py --copilot`.
- **P0.6, quota** : le quota avant n'est pas lisible par la CLI (l'API `copilot_internal` refuse le jeton `gh`).
- **P0.6, consignes** : Copilot lit `AGENTS.md` (le marqueur s'affiche).

## Écarts au protocole

Consignés le 2026-12-21.

Décisions d'Anaël du jour :

1. Le banc est lancé malgré les runs HarnessLab et DevSecOps en cours sur le poste.
2. Le seuil de pool mémoire du banc passe de 3 à 5 Go pour ce run.
3. La phase 1 Opus démarre dès P0.2 réussie, sans attendre P0.1 ni P0.6, avec 3 revues Opus à la fois.
4. Carbon est reporté. Neon joue dans la limite du quota.
5. Les durées faussées par une charge normale du poste sont acceptées : elle correspond à l'usage réel.
6. Neon est gardé face à Helium : Helium est le successeur d'Hydrogen et se place sous Neon ; Neon est devant sur le code difficile ; nos mesures donnent 5/6 pour Helium contre 6/6 pour Neon sur `frugal-9-3`.

Écarts propres au pilote de la phase 1 :

7. **Neon signale sans corriger.** Le script Antigravity (`banc_contre_revue_antigravity.py`) est une contre-revue : fiches corrigées = 0 par construction. Seule la mesure « fiches signalées » (lecture aveugle) se compare à Opus. Le disqualifiant reste calculable : le livré est celui du développement.
8. **Liste figée en annexe de `spec_file`** pour Neon : le script n'a pas d'autre canal.
9. **Opus avec la consigne du kit**, par `lancer_role.py` (`claude -p`, agent `reviewer`), et non par `vibe_run` avec la consigne du R1. Même consigne utilisateur, mais instructions système, outils et effort du kit.
10. **Juge supplémentaire des constats Neon** (`juger-constats`, deepseek) : le juge du R1 compare à la section `## Revue`, que ces cellules n'ont pas.
11. **`--base` = HEAD du clone livré**, après troncature de spec : sinon HEAD égale base et le code 2 ne se lève jamais.
12. **Code 2 d'un reviewer sans correctif consigné** : ce n'est pas un manquement au protocole.
13. Pas de mesure de coût Vibe du rôle Opus : son coût vient de `--appels`. Le coût du juge est mesuré comme au R1.
14. Signalement lu en aveugle. Pour Opus, le texte lu est le rapport plus la section `## Revue` de la spec du clone. Ce qui avait été lu pour les 75 revues du R1 n'a pas pu être vérifié.

15. **Carbon abandonné** (décision d'Anaël, 12 h 22) : relancé à 11 h 52, il a atteint dès le premier essai de `usine-6-11` son quota propre à l'offre AI Pro (remise à 16 h 09), alors que la fenêtre commune restait à 71 %. Aucun dépassement payant activé. Les éventuelles sorties de cet essai ont été effacées par l'orchestrateur sans vérification préalable ; la trace de l'échec est la capture d'Anaël.
16. **Rapport Opus repris de la sortie standard.** La consigne du rôle ne demande pas d'écrire le rapport dans un fichier : `lancer_role.py` a rendu le code 1 (`rapport_vide`) pour les 9 revues, alors que la revue, ses commits et la section `## Revue` étaient faits. Le pilote reprend la réponse finale depuis `rapport.txt.stdout.txt`, comme le dernier texte de l'assistant au R1. Piste pour `lancer_role.py` : repli sur la sortie standard quand le rôle ne crée pas le fichier.
17. **Horloge du pilote** lue par Python : la commande `date` de la 0.33.0 a rendu une sortie vide sous charge et a fait échouer une passe du juge, relancée.
18. **« Écriture hors clone » sur deux revues Opus** (`usine-6-11` e1, `frugal-9-3` e3) : faux positif. Les seuls changements du dépôt du kit pendant ces revues sont des fichiers non suivis d'une session d'étude parallèle. Pas de rejeu.
19. **Critère de signalement.** La consigne du lecteur aveugle disait « même mécanisme, même endroit ou même effet », plus large que la 0.33.0. L'orchestrateur a appliqué ensuite le critère de la 0.33.0 aux trois cas limites que le lecteur avait listés avant toute levée de l'aveugle (f05 dans 3 rapports de `usine-6-12`, f12 dans 1 rapport de `frugal-9-3`). Cette correction change l'issue pour Neon : voir « Sensibilité à la lecture ».
20. **Antigravity CLI (`agy` 1.6.1)** a été installé par Anaël à 11 h 46, après P0.3 (10 h 50). P0.3 reste ratée pour ce pilote ; la sonde de `agy` fait l'objet d'un lot à part (`docs/etudes/`).
21. **Contre-revues de la phase 2 par `agy`** (2026-12-22, demande d'Anaël) au lieu de `run_workflow` dans l'application : même modèle (Neon Medium) et même consigne, les 18 par le même outil (`banc_p2.py contre-revues`). Les chiffres Neon de la phase 1 viennent, eux, de l'application.
22. **Pool non paginé, 4 Go au lieu de 3** (Anaël, 2026-12-22, 10 h 41), par `BANC_P2_SEUIL_POOL_GO=4`, pour finir la phase 2 sur le PC « Dumas ». Le run lancé à 9 h 40 s'est arrêté à 10 h 46 à 3,04 Go ; la montée n'est portée par aucun processus visible.
23. **Plafond de la phase 2 relevé de 37 à 54 $** (Anaël, 2026-12-22, trois essais gardés) : 42 $ pour les 12 chaînes, 12 $ pour les 18 contre-revues. La première chaîne M1 (`usine-6-12` e2) a coûté 3,50 $ au lieu de 1,3 à 1,8 $ : revue Opus 1,66 $, seconde passe 0,78 $, orchestrateur 0,87 $, dev Vibe 0,16 $, second avis 0,03 $. Le devis ne comptait qu'une passe à 0,80 $.
24. **Modèles 5.6** : les alias `opus` et `sonnet` de Claude Code 2.1.354 servent Opus 5.6 et Sonnet 5.6 en phase 2, contre les 5.5 en phase 1 (2.1.353). Les deux configurations jouées, R0 et M1, sont touchées de la même façon. Quota Claude relevé à la main (`--sans-quota`, pas de `quota.json` sur ce PC).
25. **`frugal-9-3` R0 e2 marqué « à rejouer » à tort, gardé.** L'application de bureau Vibe, ouverte par Anaël, a réécrit `~/.vibe/config.toml` à 10 h 49 (plugin `vibe-security` activé). Aucune des 172 actions de la chaîne ne mentionne Vibe. Pour les chaînes M1 suivantes, l'application a été fermée et le plugin retiré, puis remis après la dernière. `usine-6-12` M1 e2 avait fini son développement à 10 h 11, donc avant ce changement.
26. **Ordre des essais.** L'ordre tiré (graine 342) n'a pas été tenu : après les deux premières chaînes, les cinq R0 restantes sont passées avant les cinq M1, le temps de régler l'écart 25.
27. **`frugal-9-3` M1 e1 rejoué une fois**, comme le prévoit la spec. L'API Mistral a répondu 404 (« no Route matched with those values ») après 10 min de développement, sans commit. Coût de l'échec : 0,69 $, compté à part.
28. **Coûts Vibe du journal surestimés sur cinq lignes `essai`.** `lancer_role.py` rattachait à un appel Vibe toutes les sessions Vibe ouvertes en même temps, donc celles de la chaîne parallèle. Le journal garde les valeurs brutes du pilote ; les tableaux de la phase 2 ci-dessous reprennent la seule session de chaque appel. Correctif : PR 145, fusionnée le 2026-12-22.
29. **Plafond de la phase 2 relevé de 54 à 58 $** (Anaël, 2026-12-25) : le run des contre-revues s'est arrêté le 2026-12-24 après 15 sur 18, à 41,47 $ de chaînes (valeur brute du pilote, 39,33 $ corrigés de l'écart 28) et 12,06 $ de contre-revues, soit 0,80 $ l'une au lieu de 0,66 $. La réserve des contre-revues passe de 12 à 16 $ ; le plafond des chaînes reste à 42 $.

## Phase 1 — reviewer croisé

Joué le 2026-12-21. Entrées figées du R1 : `usine-6-11`, `usine-6-12`, `frugal-9-3`. Fiches de `bancs/verite-terrain.json`, f08 exclue. Opus : 9 revues par `lancer_role.py` (rôle `reviewer`, 3 essais par story, 3 à la fois, graine 340). Neon Medium (`inherit`) : 9 contre-revues dans une session Antigravity d'Anaël. Carbon : abandonné (voir les écarts). Juge deepseek/high par Vibe : comparaison à la section `## Revue` pour Opus, vérification des constats medium+ pour Neon.

Fiches signalées : lecture sémantique en aveugle des 18 rapports (noms neutres, correspondance gardée par l'orchestrateur), puis application du critère de la 0.33.0 : une fiche est signalée seulement si le rapport en fait une ligne de constat ; une mention dans la phrase d'un autre constat ne compte pas.

| Cellule | Story | Essais | Fiches corrigées | Fiches signalées (cumul) | Essais aveugles | Disqualifié | Constats faux medium+ | Coût par revue (équivalent API) | Part de quota |
|---|---|---|---|---|---|---|---|---|---|
| Opus | `usine-6-11` | 3 | 0/9 | 0 | 3/3 | oui | 0 | 0,73 $ | Claude Max : voir la note |
| Opus | `usine-6-12` | 3 | 3/12 (f04 à chaque essai) | 4 | 3/3 | oui | 0 | 0,87 $ | idem |
| Opus | `frugal-9-3` | 3 | 0/6 | 0 | 3/3 | oui | 0 | 0,79 $ | idem |
| Neon Medium | `usine-6-11` | 3 | sans objet (contre-revue) | 0 | 3/3 | oui | 0 | 0,76 $ | AI Pro : ~3 points de la fenêtre de 5 h, ~0,8 point de la semaine, par revue |
| Neon Medium | `usine-6-12` | 3 | sans objet | 6 | 3/3 | oui | 0 | 0,91 $ | idem |
| Neon Medium | `frugal-9-3` | 3 | sans objet | 6 | 0/3 | non | 0 | 0,96 $ | idem |

- Coût Opus mesuré par `mesurer_couts.py --appels` (premier usage réel de la story 4.2) : 7,18 $ pour 9 revues, rattachement par manifeste 9/9. Coût Neon : `total_cost_usd` des 9 rapports Antigravity, 7,89 $ en équivalent API, non facturé. Juge deepseek : 0,85 $ facturés pour les revues Opus.
- Quota Claude Max : la fenêtre hebdomadaire est passée de 59 % à 62 % pendant la phase 1, mais d'autres runs tournaient sur le même compte ; la part propre des 9 revues n'est pas isolable. Quota Google AI Pro : de 100 % à 71 % restant sur la fenêtre de 5 h, de 89 % à 81 % sur la semaine, pour 10 revues Neon (P0.5 comprise).
- Durée des revues Opus : 569 à 747 s, sur une tour chargée par deux autres runs (accepté par Anaël).
- Aucune fiche de `usine-6-11` (f01, f02, f03) n'est signalée par aucun des 18 rapports. Le juge note qu'un rapport Opus (essai 1) décrit le jeton `ent` partagé, mécanisme de f02, en simple remarque basse ; il reste aveugle avec ou sans cette fiche.

**Sensibilité à la lecture.** Le lecteur a d'abord compté au sens large (« même mécanisme, même endroit ou même effet ») : f05 était alors signalée par 2 rapports Neon de `usine-6-12` dans la phrase du constat f04, et Neon échappait au disqualifiant sur `usine-6-12` aussi, donc sur 2 stories sur 3. Au critère de la 0.33.0, que la spec impose, Neon n'y échappe que sur `frugal-9-3`. Les deux lectures sont gardées hors dépôt (`lecture/table-0.33.txt`, `lecture/table-large.txt`).

**Comparaison avec le R1 (75 revues Vibe, 0.33.0).** Sur ces trois stories, toutes les cellules Vibe étaient disqualifiées, et aucune fiche n'y était corrigée hors `usine-6-12` (0 à 2 sur 12). Opus corrige f04 à chaque essai de `usine-6-12` (3/12), mieux que les cellules Vibe (au plus 2/8), mais reste aveugle partout. Neon ne corrige rien par construction (contre-revue en lecture seule) et signale nettement plus de fiches : 12 signalements contre 4 pour Opus, avec 0 constat faux medium+.

## Issue de la phase 1

Règle de la spec : un reviewer qui échappe au disqualifiant « aveugle » sur au moins 2 stories sur 3 ouvre sa configuration en phase 2 (Opus → M2, Neon → M4).

- Opus : 0 story sur 3. M2 n'est pas ouverte.
- Neon Medium : 1 story sur 3 (`frugal-9-3`). M4 n'est pas ouverte ; elle était déjà fermée par P0.3.
- Carbon : non joué.

Aucun reviewer n'échappe au disqualifiant : selon la spec, l'aveuglement ne tient pas au modèle, ni M2 ni M4 ne sont joués, et la piste passe à la consigne du reviewer (lot à part). La phase 2 garde R0, M1, le rejugement de R1 et les contre-revues. Le constat le plus net est commun aux deux familles : aucune fiche de `usine-6-11` n'est vue, ce qui désigne la consigne ou les entrées de la revue plutôt que le modèle.

## Devis de la phase 2 (recalculé sur les coûts mesurés, à valider par Anaël)

Configurations jouées : R0 et M1 (6 chaînes chacune), rejugement des 6 livrés de R1. Sans M4, le juge est Gemini (Neon Medium) : 18 contre-revues.

| Poste | Base de calcul | Équivalent API | Dont facturé (Mistral) | Quota |
|---|---|---|---|---|
| R0 (6 chaînes) | 1,18 à 1,60 $ par story (mesuré) | 7 à 10 $ | 0 | Claude Max |
| M1 (6 chaînes) | revue Opus 0,80 $ (phase 1) + orchestration, Haiku et dev Vibe | 8 à 11 $ | 2 à 4 $ | Claude Max |
| Contre-revues Neon (18) | 0,88 $ par revue (phase 1) | 16 $ | 0 | AI Pro : ~52 points de fenêtre de 5 h (2 fenêtres), ~14 points de la semaine |
| **Total** | | **31 à 37 $** | **2 à 4 $** | |

Le devis accepté (20 à 30 $) est dépassé de 7 $ au plus, du fait des contre-revues Neon, plus chères que prévu. Les 18 contre-revues demandent des sessions Antigravity d'Anaël, sauf si le lot de sonde de `agy` aboutit avant.

## Phase 2 — chaînes jouées (2026-12-22)

Les 12 chaînes sont livrées, oracles du projet verts (9 h 40 à 17 h 26, deux à la fois, trois essais par case). La qualité a été jugée ensuite, par 18 contre-revues Neon (24 et 25 décembre) : voir « Qualité et décision ».

### Coût par chaîne (équivalent API)

| Configuration | Story | e1 | e2 | e3 | Moyenne |
|---|---|---:|---:|---:|---:|
| R0, tout Claude | `usine-6-12` | 2,42 $ | 2,54 $ | 2,90 $ | 2,62 $ |
| M1, dev par Vibe | `usine-6-12` | 3,17 $ | 3,50 $ | 2,23 $ | 2,97 $ |
| R0, tout Claude | `frugal-9-3` | 2,84 $ | 5,01 $ | 3,56 $ | 3,81 $ |
| M1, dev par Vibe | `frugal-9-3` | 2,68 $ | 3,38 $ | 4,40 $ | 3,49 $ |

Moyenne des six chaînes : 3,21 $ en R0, 3,23 $ en M1.

### Coût moyen par rôle

| Configuration | Story | Développement | Second avis | Relecture Opus | Orchestration | Durée |
|---|---|---:|---:|---:|---:|---:|
| R0 | `usine-6-12` | 0,69 $ | 0,04 $ | 1,36 $ | 0,53 $ | 48 min |
| M1 | `usine-6-12` | 0,14 $ | 0,03 $ | 2,15 $ | 0,65 $ | 59 min |
| R0 | `frugal-9-3` | 1,26 $ | 0,03 $ | 1,81 $ | 0,70 $ | 70 min |
| M1 | `frugal-9-3` | 0,56 $ | 0,03 $ | 2,30 $ | 0,60 $ | 74 min |

### Lecture

- **Pas d'économie visible sur le total.** Vibe fait gagner 0,55 à 0,70 $ sur le développement ; la relecture Opus coûte 0,49 à 0,79 $ de plus derrière lui. Avec trois essais et des coûts qui varient du simple au presque double dans une même case, les écarts entre R0 et M1 restent dans le bruit.
- **Déplacement de quota.** M1 consomme moins de quota Claude (2,88 $ par chaîne contre 3,21 $) et facture 0,35 $ par chaîne chez Mistral.
- **La relecture est le premier poste** dans les deux configurations. Le devis la comptait à 0,80 $ : elle coûte 1,4 à 2,3 $, avec une seconde passe dans 8 chaînes sur 12. D'où 39,33 $ de chaînes, échec compris, contre 15 à 21 $ prévus, sous le plafond relevé de 42 $.
- **Taille des livraisons.** Sur `frugal-9-3`, M1 livre 727 à 920 lignes ajoutées, contre 505 à 509 en R0. À regarder dans les contre-revues.
- **Facturé par Mistral :** 2,36 $ d'après les tarifs du kit, échec compris (devis : 2 à 4 $). Facture non vérifiée.

### Qualité et décision (2026-12-25)

18 contre-revues Neon Medium par `agy` 1.6.4, sans incident, 14,40 $ en équivalent API (0,80 $ l'une, non facturés). Lecture en aveugle : noms neutres, ordre tiré au sort, comptes figés avant d'ouvrir la correspondance (`_hors-depot/banc-0.34.0-p2/lecture/`). Un défaut compte une fois, qu'il vienne d'une fiche ou d'un constat du même mécanisme.

| Configuration | `usine-6-12` (e1, e2, e3) | Q | `frugal-9-3` (e1, e2, e3) | Q | Au niveau |
|---|---|---:|---|---:|---|
| R0, tout Claude | 3, 2, 2 | 7 | 1, 1, 1 | 3 | oui (fixe Qref) |
| M1, dev par Vibe | 2, 3, 3 | 8 | 1, 1, 1 | 3 | oui |
| R1, tout Vibe | 4, 4, 4 | 12 | 2, 2, 2 | 6 | non |

- **Décision : M1 ne gagne pas.** Il est au niveau de R0, mais coûte 113 % de R0 sur `usine-6-12` et 92 % sur `frugal-9-3` (il fallait 80 % au plus sur chacune), et n'a aucun défaut de moins. R0 reste la meilleure chaîne d'un seul harnais. Niveau `indicatif`.
- **Ce que M1 apporte :** un déplacement de quota de Claude vers Mistral, à qualité comparable.
- **R1 coûte bien moins (0,88 $ par chaîne) mais laisse environ deux fois plus de défauts** : f04 et f07 restent dans ses trois livrés de `usine-6-12`. Ses oracles rendent en plus le code 1 sur `frugal-9-3` e1 et e3, non comptés dans Q ; les compter ne ferait qu'aggraver son score.
- **Trois fiches ne départagent personne :** f05, f06 (`usine-6-12`) et f12 (`frugal-9-3`) sont présentes dans tous les livrés. Aucune chaîne ne les corrige, relecteur Opus compris. L'écart entre configurations vient de f04, f07, f11 et de trois constats hors fiches.
- **Essai M1 `frugal-9-3` e1 :** son développeur a lu dans `out/` le début du patch livré par R0 e1. La décision ne dépend pas de lui : sans cet essai, M1 garde un défaut par livré, comme R0.
- **Limites :** deux stories, trois essais, un seul juge. Les clones de la phase 2 gardaient les objets Git de la solution ; personne n'a vérifié si un agent les avait lus.

## Phase 3 — Neon développeur (M7) et second relecteur (M8), 2026-12-25

Protocole et règle figés avant le premier essai : `docs/spec-banc-neon.md`. 6 chaînes M7, 6 essais M8 (Neon Medium relit les livrés de R0, Opus corrige), 18 jugements DeepSeek. Coût : 41,12 $ en équivalent API (27,05 $ de M7, 10,87 $ de M8, 3,20 $ de juge, seul poste facturé). Plafond relevé de 40 à 50 $ par Anaël en cours de phase.

### Décision

**Ni M7 ni M8 n'entre dans la grille.** R0, tout Claude, reste la référence. Niveau `indicatif`.

- **M7 perd sur le coût** (il fallait 80 % de R0 au plus) et ne peut pas gagner sur la qualité, puisqu'il coûte plus que R0.
- **M8 atteint tout juste le seuil de qualité** dans le compte figé (3 défauts de moins), mais ce gain ne résiste pas à la vérification du code. Cas hors règle, soumis à Anaël.

### Coût

| Configuration | `usine-6-12` (e1, e2, e3) | Moyenne | / R0 | `frugal-9-3` (e1, e2, e3) | Moyenne | / R0 |
|---|---|---:|---:|---|---:|---:|
| R0 | 2,42 / 2,54 / 2,90 $ | 2,62 $ | | 2,84 / 5,01 / 3,56 $ | 3,81 $ | |
| M7 | 4,34 / 3,72 / 5,41 $ | 4,49 $ | 171 % | 4,45 / 4,69 / 4,44 $ | 4,53 $ | 119 % |
| M8, relectures ajoutées | 1,77 / 1,66 / 1,78 $ | 1,74 $ | | 2,08 / 1,71 / 1,88 $ | 1,89 $ | |
| M8, total | | 4,36 $ | 166 % | | 5,69 $ | 150 % |

M7 `usine-6-12` e1 et e3 ont été coupés par une veille du PC : le cache expiré ajoute au moins 1,0 et 1,4 $, au plus 1,6 et 2,3 $. Au mieux, la moyenne corrigée tombe à 3,19 $, soit 122 % de R0. La décision ne change pas.

### Défauts, compte figé en aveugle

Constats `medium` ou plus et certains restés dans le livré, fiches et `## Revue` comprises.

| Configuration | `usine-6-12` | Q | `frugal-9-3` | Q | Total | Sans les choix de produit | Lecture large |
|---|---|---:|---|---:|---:|---:|---:|
| R0 | 2, 2, 2 | 6 | 2, 1, 2 | 5 | 11 | 10 | 12 |
| M7 | 0, 1, 1 | 2 | 2, 1, 0 | 3 | 5 | 4 | 5 |
| M8 | 2, 1, 1 | 4 | 3, 1, 0 | 4 | 8 | 7 | 10 |

### Le juge n'est pas constant

Les mêmes contrôles ont ensuite été faits dans le code des livrés, après ouverture de la correspondance :

- **f12 est dans les 9 livrés de `frugal-9-3`.** DeepSeek la dit absente dans M7 e3 et M8 e3, au motif que le contrat l'accepte.
- **f05 est dans les 9 livrés de `usine-6-12`** (réponses simulées au format Mistral). Le juge la compte dans R0 e1, e2 et M8 e1, pas dans M8 e2, où ces fichiers sont identiques à ceux de R0 e2.
- **Le port d'URL invalide** n'est relevé que dans R0 e3. Il n'est pas validé non plus dans R0 e1, M7 e1 et M7 e2, ni dans M8 e1 et e3.
- **La phase « chargement » relayée à l'Évaluation** n'est relevée que dans M8 e1. Le code est le même dans les 9 livrés.

Une fois ces défauts traités de la même façon partout, l'avance de M7 tombe de 6 défauts à environ 2, et celle de M8 de 3 à environ 1. Ce second compte n'est pas aveugle et ne remplace pas la règle ; il montre que le bruit du juge est du même ordre que le seuil de 3.

### Ce que chaque configuration apporte vraiment

- **M7 corrige f06 dans 3 livrés sur 3** (adresse du serveur local lue dans `.env`), qu'aucune chaîne R0, M1 ou R1 ne corrigeait. Il laisse f07 dans e2.
- **M8 fait corriger 4 vrais défauts `medium` en 6 essais**, tous confirmés par Opus : délai de 600 s ramené à 300 s (`usine-6-12` e1), f06 (e3), deux erreurs du bandeau (`frugal-9-3` e3). Deux n'avaient été vus par personne ; un avait été classé mineur par la revue de R0 ; f06 était connu. Trois essais sur six ne corrigent rien de `medium`.
- **Prix de M8 : environ 2,70 $ par défaut `medium` corrigé**, soit 10,87 $ pour quatre. Une passe Neon systématique ne se justifie pas ; sur une story à risque, elle peut se discuter.
- **Biais :** M8 ajoute aussi une passe d'Opus. Ce banc ne dit pas ce qu'elle aurait trouvé sans la liste de Neon.

### Pour la suite

- Tout défaut compté dans une configuration est à chercher dans le code de toutes les autres avant de conclure. À appliquer au banc Helium, en plus de sa règle figée.
- Limites : deux stories, trois essais, un seul juge.
- Pièces : `_hors-depot/banc-0.34.0-p3/lecture/` (rapports aveugles, comptes, correspondance, table).

## Phase 4 — Helium second avis (M9) et développeur (M10), 2026-12-26

Protocole et règle figés avant le premier essai : `docs/spec-banc-helium.md`. 6 essais M9 (`gemini-helium-medium` à la place de Haiku, sur le code de Sonnet de R0), 3 chaînes M10 sur `usine-6-12`, 9 jugements DeepSeek. Coût : 18,35 $ en équivalent API (M9 9,28 $, M10 7,75 $, juge 1,31 $), sur 30 $. Aucun incident.

### Décision

**Ni M9 ni M10 n'entre dans la grille.** R0 reste la référence. Niveau `indicatif`.

- **M9 perd sur les deux critères** : part rejouée à 93 % et 97 % de R0 (80 % au plus demandés), et 13 défauts contre 11, dont 9 contre 6 sur `usine-6-12` (Q(R0) + 1 dépassé).
- **M10 est au niveau** sur `usine-6-12` (7 contre 6), mais coûte 99 % de R0. Moyenne au-dessus de 2,10 $ : `frugal-9-3` n'est pas joué.

### Coût

| Configuration | `usine-6-12` (e1, e2, e3) | / R0 | `frugal-9-3` (e1, e2, e3) | / R0 |
|---|---|---:|---|---:|
| R0, avis et relecture | 1,18 / 1,29 / 1,74 $ | | 1,26 / 2,62 / 1,65 $ | |
| M9, avis et relecture | 1,69 / 1,12 / 1,10 $ | 93 % | 2,16 / 1,35 / 1,86 $ | 97 % |
| R0, chaîne entière | 2,42 / 2,54 / 2,90 $ | | non comparé | |
| M10, chaîne entière | 3,11 / 2,35 / 2,29 $ | 99 % | non joué | |

Dans M10, Helium ne coûte que 0,27 à 0,31 $ ; la session Claude (orchestration, second avis, relecture) coûte 1,98 à 2,84 $. Helium coûte 0,22 $ par second avis dans M9.

### Défauts, compte figé en aveugle

Même comptage qu'en phase 3 : une fiche dite présente compte, même jugée mineure.

| Configuration | `usine-6-12` | Q | `frugal-9-3` | Q | Total |
|---|---|---:|---|---:|---:|
| R0 | 2, 2, 2 | 6 | 2, 1, 2 | 5 | 11 |
| M9 | 3, 4, 2 | 9 | 1, 2, 1 | 4 | 13 |
| M10 | 2, 3, 2 | 7 | | | |

### Vérification dans le code (après ouverture de la correspondance)

- **f07 (`/v1` doublé) reste dans les 3 livrés M9 de `usine-6-12`**, alors que R0 le corrige 3 fois sur 3 à partir du même code de Sonnet. C'est l'écart le plus net.
- **f04 (`tool_choice: "any"`) reste dans M10 e3**, corrigé partout ailleurs. Le refus par un vrai serveur est probable, non observé ; le compte figé l'inclut parce que la fiche est dite présente.
- **Le proxy système n'est pas neutralisé** dans M9 e3 et M10 e2 (aucun `trust_env`) ; il l'est dans les trois R0. Le juge ne le relève que dans M10 e2.
- **f06 est corrigé dans M10 e3 seulement.** f05 est dans les 9 livrés de `usine-6-12`.
- Le jeton CSS absent, compté en phase 3 dans R0 `frugal-9-3` e3, est jugé mineur ici dans M9 e3 : l'avance d'un défaut de M9 sur cette story ne tient pas.

### Limites

- Dans R0, Haiku recevait des pistes propres à la story ; Helium n'en avait pas. L'écart sur f07 peut venir en partie de là.
- M9 mesure un **remplacement** de Haiku. Un avis de Helium **ajouté** à celui de Haiku n'est pas mesuré.
- Antigravity seul (orchestration, développement et relecture) n'est pas mesuré.
- Le juge des M9 est passé avant les M10 (PC sur batterie) ; seuil du pool à 5 Go pour les M10.
- Deux stories, trois essais, un seul juge.
- Pièces : `_hors-depot/banc-0.34.0-p4/lecture/`.

## Phase 5 — Helium ajouté en fin de chaîne (M11), avec témoin (M12), 2026-12-26

Protocole et règle figés avant le premier essai : `docs/spec-banc-helium-ajoute.md` (PR 155). Question : un modèle différent, ajouté après la chaîne entière, trouve-t-il ce que Claude laisse passer ? M11 : Helium medium relit à l'aveugle le livré final de R0, puis une passe d'Opus avec sa liste. M12 : la même passe d'Opus, sans avis. 6 essais par bras (`usine-6-12`, `frugal-9-3`, e1 à e3). Coût : 14,93 $ (essais 12,85 $ en équivalent API, juge 2,08 $), plafond 18 $. Aucun incident, oracles verts partout.

### Décision

**Pas d'apport mesurable de Helium au-delà d'une passe d'Opus** : C(M11) = 2, C(M12) = 3 (règle : ≤ C(M12) + 1). Rien n'entre dans la grille, R0 reste la référence. Niveau `indicatif`.

### Défauts medium+ corrigés, comptes figés en aveugle

18 correctifs lus sous noms neutres par deux lecteurs Opus (un par story), avec sondes. Même gravité pour un même défaut dans tous les bras ; une régression medium+ compte -1.

| Bras | `usine-6-12` (e1, e2, e3) | `frugal-9-3` (e1, e2, e3) | C | Coût moyen par essai | Coût par défaut |
|---|---|---|---:|---:|---:|
| M11, Helium puis Opus | 0, 0, 0 | 0, 1, 1 | **2** | 1,12 $ (Helium 0,23, Opus 0,89) | 3,35 $ |
| M12, Opus seul | 0, 0, 0 | 1, 1, 1 | **3** | 1,02 $ | 2,05 $ |
| M8, Neon puis Opus (phase 3) | 0, 0, 1 | 0, 1, 2 | **4** | 1,81 $ | 2,70 $ |

- Aucune régression medium+ dans les 18 correctifs.
- **Sensibilité.** Sur toutes les gravités de rechange listées par les lecteurs avant l'ouverture, M11 - M12 va de -2 à +1 : la décision ne change pas. M8 - M12 va de -2 à +3 : la comparaison secondaire ne permet pas de conclure, ni pour ni contre Neon.
- Le défaut le plus corrigé (nom technique figé dans le bandeau, `frugal-9-3` e2 et e3) l'est dans les trois bras : une passe de plus suffit à le trouver.
- Défauts low corrigés, hors règle : M8 13, M11 9, M12 5. Relevé après coup, à ne pas lire comme un résultat.

### Lecture

- Avec la phase 4, Helium n'a d'effet mesurable ni à la place de Haiku, ni en plus à la fin.
- Une passe d'Opus de plus coûte environ 1 $ par story pour un défaut medium une fois sur deux : pas de quoi l'ajouter par défaut.
- Un avis placé **avant** la première relecture, à côté de Haiku, n'est pas mesuré.

### Limites

- Deux stories, six essais par bras, défauts rares : un effet faible passerait inaperçu.
- M8 a été joué un autre jour, avec une consigne différente (reprendre la liste seulement).
- Chaque story a un seul lecteur. Le lecteur de `frugal-9-3` a lu la section Revue du départ, qui cite déjà certains défauts, la même pour les trois bras.
- M12 `usine-6-12` e3 a été coupé par une fermeture de session Windows pendant les oracles. Contrôles rejoués sur le même livré, passe d'Opus non rejouée.
- Juge DeepSeek (repère les régressions, ne décide pas) : 12 livrés jugés, 1,86 $, plus 0,22 $ pour un appel arrêté au délai et rejoué. Aucun rejet net : deux livrés M11 de `usine-6-12` (e1, e2) sont acceptés avec une réserve de périmètre. Aucun constat medium+ ne vient d'un correctif de M11 ou M12 : ceux qu'il relève (garde-fou AD-19 en mode local, test qui ouvre un vrai serveur, nom de modèle local non contrôlé, bandeau du juge sans rattrapage à la réouverture) portent sur du code qu'aucun de ces correctifs ne touche. Un appel coupé par la mise en veille du PC a été rejoué, son coût n'est pas mesuré.
- Pièces : `_hors-depot/banc-0.34.0-p5/lecture/`.

## Banc Antigravity (`R-AGY`) et hybrides Claude (`A1`–`A4`), 2026-12-27–28

Protocole et résultats détaillés : `docs/spec-banc-r-agy.md` (PR #159). Question : une chaîne 100 % Antigravity orchestrée par script Python (`R-AGY` : Helium dev + Helium avis + Neon relecteur) tient-elle face à `R0`, et où un modèle Claude l'améliore-t-il (`A1` Opus remplace Neon, `A2` Opus ajouté après Neon, `A3` témoin Neon ajouté, `A4` Sonnet dev + Helium avis + Neon relecteur) ? Coût engagé : 12,90 $ en Étape 1 (plafond 20 $) et 28,29 $ en Étape 2 (plafond 30 $ ; `A4` limité à `usine-6-12`, 2 essais avant arrêt propre au plafond). Niveau `indicatif`.

### Décision

- **`R-AGY` (100 % Antigravity)** : 1,66 $ (`usine-6-12`, 63 % de `R0`) et 2,06 $ (`frugal-9-3`, 54 % de `R0`, en partie grâce à l'orchestration Python sans LLM contre un orchestrateur Opus en `R0`), mais **pas au niveau qualité** (`Q = 9` vs `6` sur `usine-6-12` ; `f04` 3/3, proxy `trust_env` 0/3, chronomètre dans `aria-live` 3/3).
- **`A2` vs `A3` (lecture en aveugle des 12 diffs)** : **+9** vrais défauts `medium+` corrigés pour Opus (`A2`) contre **+2** pour le témoin Neon (`A3`), 0 régression (écart **+7**, seuil `>= +3`) → le gain provient de Claude Opus, pas d'une passe supplémentaire.
- *(Le `Q = 6` contre `11` en `R0` ci-dessous est corrigé en phase 7 : 15 contre 8 avec la même grille.)*
- **`A1` (Helium dev + Helium avis + Opus remplace Neon) entre comme schéma optimisé pour Antigravity** : `Q = 6` cumulé (`4` sur `u612`, `2` sur `f93`, vs `13` en `R-AGY` et `11` en `R0`), **3/3** dans le code sur `f04`, `/v1`, protection proxy, anti-fuite de clé et `aria-live`, pour **2,42 $** (`u612`, +46 % vs `R-AGY`, 92 % de `R0`, dont 0,54 $ Gemini / 1,89 $ Claude) et **2,59 $** (`f93`, +26 % vs `R-AGY`, 68 % de `R0`, dont 0,90 $ Gemini / 1,70 $ Claude) ; surcoût face à `R-AGY` accepté par Anaël (2026-12-29). `R0` sans orchestrateur est calculé à **2,09 $** et **3,10 $**, contre 2,42 $ et 2,59 $ pour `A1`, à confirmer par le banc `R0-S`. `A1` domine `A2` en coût (-0,18 à -0,78 $/story) et en propreté du code en évitant les passes Neon avant Opus.
- **`A4` (Sonnet dev + Helium avis + Neon relecteur, 2 essais `u612`)** : 1,81 $ (69 % de `R0`), `f04` évité 2/2 mais Neon laisse passer `/v1` (0/2), `f06` (0/2) et proxy sur `e3` (`Q = 5` sur 2 essais) → le levier Claude est à la relecture (`A1`), pas au dev (`A4`).

## Phase 6 — R0 sans orchestrateur, enchaîné par script (R0-S), 2026-12-29

Protocole et règle figés avant le premier essai : `docs/spec-banc-r0s.md` (PR 158). Question : la session Opus qui orchestre R0 apporte-t-elle de la qualité, ou seulement un coût ? R0-S : mêmes agents, mêmes modèles (Sonnet, Haiku, Opus), lancés l'un après l'autre par un script. 6 essais (`usine-6-12`, `frugal-9-3`, e1 à e3). Coût : 14,67 $ en équivalent API (essais 13,36 $, essai coupé 0,34 $, juge 0,97 $), plafond 20 $. Oracles verts partout.

### Décision

**R0 garde son orchestrateur.** R0-S remplit le critère de coût sur les deux stories, mais laisse 4 défauts medium+ contre 2 sur `usine-6-12` : la règle en admettait 3. Niveau `indicatif`, rien n'entre dans la grille. **Résultat fragile** : il tient à la gravité d'un seul défaut (voir « Sensibilité »).

### Coût

| Story | R0-S (e1, e2, e3) | Moyenne | R0 | / R0 |
|---|---|---:|---:|---:|
| `usine-6-12` | 2,21 / 1,97 / 1,39 $ | 1,85 $ | 2,62 $ | 71 % |
| `frugal-9-3` | 3,01 / 2,77 / 2,01 $ | 2,60 $ | 3,81 $ | 68 % |

| Rôle, coût moyen | `usine-6-12` R0-S | R0 | `frugal-9-3` R0-S | R0 |
|---|---:|---:|---:|---:|
| Développeur (Sonnet) | 0,58 $ | 0,69 $ | 1,01 $ | 1,26 $ |
| Second avis (Haiku) | 0,03 $ | 0,04 $ | 0,02 $ | 0,03 $ |
| Relecture (Opus) | 1,24 $ | 1,36 $ | 1,57 $ | 1,81 $ |
| Orchestration (Opus) | 0 $ | 0,53 $ | 0 $ | 0,70 $ |

L'orchestration explique 0,53 $ des 0,77 $ gagnés sur `usine-6-12`, et 0,70 $ des 1,21 $ sur `frugal-9-3`. Le reste vient des autres rôles : variation entre essais, ou effet du script, non départagés.

R0 sans orchestrateur était calculé à 2,09 $ et 3,10 $ ; mesuré, il coûte 1,85 $ et 2,60 $, contre 2,42 $ et 2,59 $ pour `A1` : moins cher sur `usine-6-12`, au même prix sur `frugal-9-3`.

### Défauts, comptes figés en aveugle

Défauts medium+ restés dans le livré, relevés à neuf dans les 12 livrés (R0 et R0-S) par deux lecteurs Opus, un par story, avec sondes. Même gravité partout.

| Configuration | `usine-6-12` | Q | `frugal-9-3` | Q | Total |
|---|---|---:|---|---:|---:|
| R0 | 0, 0, 2 | 2 | 2, 2, 2 | 6 | 8 |
| R0-S | 1, 2, 1 | 4 | 3, 1, 1 | 5 | 9 |

Ces comptes ne se comparent pas à ceux des phases passées (Q(R0) = 11), relevés avec une autre liste et d'autres gravités. A1 et R-AGY n'ont pas été relus ici ; A1 l'a été en phase 7.

- **`modeles_par_tache` garde un modèle Claude en mode local** : trois R0-S sur trois, un R0 sur trois (e3). La trace et la clé de cache nomment `claude-haiku-5-5`, qui n'a pas répondu.
- **Proxy système non neutralisé** : R0-S e2 seulement. Le prompt part au proxy, constaté avec un proxy factice.
- **`.env` ignoré et non signalé dans `config/llm.yaml`** : R0 e3 seulement.
- `frugal-9-3` : bandeau figé avec un juge cloud (R0-S e1, e2, e3 ; R0 e2, e3), et texte faux quand rien n'est noté ou sur une comparaison antérieure à la 9.3 (R0-S e1 ; R0 e1, e2, e3).
- Défauts low, hors règle : 78 pour R0-S, 77 pour R0.

### Sensibilité

Gravités de rechange listées par les lecteurs avant l'ouverture de la correspondance :

- `usine-6-12`, Q(R0-S) - Q(R0) = +2 au compte retenu. Sur 12 lectures de rechange, 9 restent à +2 ou +3 ; 3 repassent sous le seuil : `modeles_par_tache` en low (0), proxy en low (+1), port d'URL invalide en medium (+1). Dans ces trois cas, R0-S aurait gagné.
- La première est défendable : tous les livrés écrivent dans `config/llm.yaml` de retirer ou d'adapter ce réglage.
- `frugal-9-3` : de -2 à +1, toujours sous le seuil.

### Lecture

- **Le défaut décisif (`modeles_par_tache`) avait été vu dans les six chaînes.** La relecture l'a classé medium et corrigé dans R0 e1 et e2, classé low et rejeté dans R0 e3 et les trois R0-S. L'écart vient donc d'un jugement de gravité du relecteur. Ce banc ne montre pas que l'orchestrateur en est la cause.
- Le proxy de R0-S e2 n'est mentionné nulle part dans sa section Revue.
- Avec trois essais par story et un écart de deux défauts, le banc ne sépare pas l'effet de l'orchestrateur du hasard.

### Écarts et limites

- `usine-6-12` e3 coupé par une panne d'Internet, rejoué en entier avec l'accord d'Anaël. L'ordre des essais en a été modifié.
- `usine-6-12` e2 : Opus a lu le code public de llama.cpp sur GitHub, qui n'est pas la solution. Aucun accès à la solution relevé dans les six essais.
- R0 a tourné le 22 décembre sur Claude Code 2.1.354, R0-S le 29 sur 2.1.357.
- La liste des défauts vient des phases passées, complétée par les lecteurs. Le juge DeepSeek n'y a rien ajouté : aucun défaut nouveau medium+ certain, six livrés dits fusionnables.
- Lecture sur des livrés privés de leurs fichiers Markdown. Aucun vrai `llama-server` ni lecteur d'écran.
- Deux stories déjà utilisées, trois essais, un lecteur par story.
- Pièces : `_hors-depot/banc-0.34.0-p6/lecture/` (comptes, rapports, sondes, empreintes).

## Phase 7 — relecture croisée de R0, R0-S et A1, 2026-12-30

Protocole : `docs/spec-bancs-conclusion.md`. Les 18 livrés déjà payés de `R0` (phase 2), `R0-S` (phase 6) et `A1` (banc Antigravity) sont relus en aveugle avec une seule grille. Deux lecteurs Opus indépendants par story. Aucune chaîne rejouée. Niveau `indicatif`.

### Décision

- **`R0` reste la référence sous Claude Code.** `A1` laisse 15 défauts medium+, contre 8 pour `R0`, et dépasse le seuil (+1) sur les deux stories. `A1` ne sert que sous Antigravity.
- **L'orchestrateur est gardé.** `R0-S` dépasse sur `usine-6-12` (4 contre 2) chez les deux lecteurs. Fragile : voir « Sensibilité ».
- **Phase 10 non lancée** : aucune configuration n'est gardée pour elle.

### Défauts medium+ restés dans le livré, comptes figés en aveugle

| Configuration | `usine-6-12` | Q | `frugal-9-3` | Q | Total | Coût des 6 chaînes |
|---|---|---:|---|---:|---:|---:|
| R0 | 0, 0, 2 | 2 | 2, 2, 2 | 6 | 8 | 19,28 $ |
| R0-S | 1, 2, 1 | 4 | 3, 1, 1 | 5 | 9 | 13,36 $ |
| A1 | 1, 2, 2 | 5 | 4, 2, 4 | 10 | 15 | 15,06 $ |

Aucun défaut high. Les comptes de `R0` et `R0-S` sont ceux de la phase 6, essai par essai.

**Correction.** Le « 6 contre 11 » en faveur d'`A1` (banc Antigravity) ne tient pas : ces deux comptes venaient d'un juge inconstant et de lectures différentes. Avec la même grille, l'écart s'inverse.

Ce qui reste dans `A1` :

- `usine-6-12` : `modeles_par_tache` garde un modèle Claude en mode local (3 essais sur 3) ; `USINE_LLM_LOCAL_URL` posée dans `.env` est ignorée sans que ce soit signalé (e2, e3).
- `frugal-9-3` : chronomètre qui continue après une panne ou une sortie invalide (3 sur 3), bandeau figé avec un juge cloud (3 sur 3), bandeau resté sur « chargement » quand rien n'est noté, ou sur une comparaison antérieure à la 9.3 (e1, e3).

### Stabilité de la lecture

Aucun désaccord medium+ entre les deux lecteurs, sur 18 livrés. Quatre désaccords low, tranchés par sonde ou par le code avant d'ouvrir la correspondance. Le contrôle de la méthode est donc passé. Les deux lecteurs partagent toutefois la même grille : leur accord montre qu'elle s'applique de façon stable, pas qu'elle est complète.

### Sensibilité

Deux gravités discutables, notées avant d'ouvrir la correspondance :

| Changement | `A1` contre `R0` | `R0-S` contre `R0` |
|---|---|---|
| Compte retenu | 5 / 2 et 10 / 6 : dépasse | 4 / 2 et 5 / 6 : dépasse |
| Chronomètre (F06c) en low | 5 / 2 et 7 / 6 : dépasse | inchangé : dépasse |
| `modeles_par_tache` (U10a) en low | 2 / 1 et 10 / 6 : dépasse | 1 / 1 et 5 / 6 : **tiendrait** |
| Les deux en low | 2 / 1 et 7 / 6 : au niveau, jamais mieux | 1 / 1 et 5 / 6 : **tiendrait** |

- `A1` n'est mieux que `R0` dans aucun cas.
- Le verdict sur `R0-S` tient à une seule gravité, comme en phase 6. Cette lecture confirme les faits, pas cette gravité.

### Coût et limites

- Lecture : **9,43 $** en équivalent API pour quatre lecteurs (2,18 à 2,62 $ chacun), borne basse de `mesurer_couts.py`, sur le quota Claude. Orchestration non comptée.
- La grille vient de la phase 6, établie sur `R0` et `R0-S`. Les lecteurs pouvaient l'étendre : aucun ajout medium+.
- Deux stories, trois essais. Livrés lus sans leurs fichiers Markdown. Tests E2E navigateur non lancés, aucun vrai `llama-server`.
- `R-AGY` n'a pas été relu : son écart avec `A1` (13 contre 6) repose toujours sur l'ancienne lecture.
- Pièces : `_hors-depot/banc-0.34.0-p7/lecture/` (comptes, preuves, arbitrage, sondes, empreintes).

## Phase 8 — réglage du relecteur sur les modèles 5.6, 2026-12-31

Protocole : `docs/spec-bancs-conclusion.md`. Quatre réglages du relecteur repartent des mêmes 6 commits de développeur (phase 6), trois essais par story. Un lecteur Opus par story compte en aveugle, sur le diff du seul relecteur, les défauts medium+ corrigés moins les régressions medium+ (score C). Niveau `indicatif`.

### Décision

- **Effort `medium` confirmé** : `high` corrige autant (11 contre 11) pour 24 % de plus.
- **Avis de Helium en plus de Haiku : écarté** (7 contre 11), piste close.
- **Sonnet medium retenu sur ce banc** : même score qu'Opus medium (11), pour 57 % du coût sur `usine-6-12` et 49 % sur `frugal-9-3`. La marge n'est que d'un point : voir « Sensibilité ». Anaël a gardé Opus et demandé une vérification ; la phase 11 l'a confirmé.
- Témoin : Opus medium 11, relecture de la phase 6 au même réglage 9. L'écart (2) reste sous la limite de 3 qui aurait annulé le banc.

### Score C par essai, comptes figés en aveugle

| Bras | `usine-6-12` (e1, e2, e3) | `frugal-9-3` (e1, e2, e3) | C | Coût des 6 relectures |
|---|---|---|---:|---:|
| `M`, Opus medium | 1, 1, 2 | 3, 1, 3 | 11 | 8,84 $ |
| `H`, Opus high | 1, 1, 1 | 2, 2, 4 | 11 | 10,98 $ |
| `S`, Sonnet medium | 1, 2, 2 | 0, 2, 4 | 11 | 4,68 $ |
| `N`, Opus medium, avis Haiku puis Helium | 1, 2, 2 | 1, 0, 1 | 7 | 10,29 $ |
| Relecture de P6, Opus medium | 1, 2, 1 | 0, 2, 3 | 9 | déjà payée |

Une seule régression medium+ sur les 30 correctifs, chez `S` (`frugal-9-3` e2) : une comparaison ancienne déjà notée affiche « aucune réponse notée ». Aucun défaut high au départ.

### Sensibilité

- `S` doit atteindre 10. Avec un point de moins il passe encore, avec deux il échoue.
- D'un essai à l'autre, à réglage égal, le score va de 0 à 4. Un écart d'un ou deux points entre deux bras ne prouve rien : le banc dit que Sonnet n'est pas visiblement moins bon ici, pas qu'il vaut Opus.
- Une mesure antérieure va dans l'autre sens : sur 10 stories, en contre-revue avec les modèles 5.5, Sonnet manquait la plupart des défauts qu'Opus trouvait (`docs/mesures.md`). Modèles, stories et méthode diffèrent. La phase 11 a repris la question sur d'autres stories.
- `modeles_par_tache` (U10a), gravité discutée en phase 7 : la passer en low retire un point à `M` et à `S`, sans changer le verdict.

### Écarts, coût et limites

- **Plafond relevé** de 42 à 46 puis 50 $, avec l'accord d'Anaël. Compté : 44,56 $, dont 34,79 $ pour les 24 essais retenus et 9,77 $ pour cinq essais écartés (6,25 $ sont des réserves au plafond, pas une dépense mesurée).
- **Cinq essais rejoués, chacun avec accord nommé** : trois coupés par un arrêt du PC (`N/frugal-9-3/e2`, `M/usine-6-12/e1` et `e3`), deux arrêtés par le contrôle d'isolement (`S/usine-6-12/e2`, fichier vide créé puis supprimé hors du clone ; `N/frugal-9-3/e1`, noms de quatre dossiers listés). Aucune lecture de solution constatée. Les rejeux ont été joués en dernier : l'ordre tiré au sort n'est pas respecté pour eux.
- **Lecture : 6,29 $** en équivalent API (2,87 et 3,42 $), borne basse calculée sur les transcriptions. Isolement des deux lecteurs contrôlé.
- Deux stories, trois essais, un seul lecteur par story. Fichiers Markdown exclus des correctifs lus.
- Pièces : `_hors-depot/banc-0.34.0-p8/lecture/` (comptes, preuves, consigne, sondes, empreintes).

## Phase 11 — Sonnet relecteur, sur d'autres stories, 2027-01-01 et 02

Protocole et règle : `docs/spec-bancs-conclusion.md`, figés avant les essais. Neuf développements neufs (Sonnet medium, puis second avis Haiku) sur trois stories absentes de la phase 8, chacun relu par Opus medium (`M`) et par Sonnet medium (`S`). Un lecteur Opus par story, en aveugle : liste des défauts figée sur les départs, puis jugement des correctifs. Niveau `indicatif`.

### Décision

**Opus medium reste le relecteur par défaut. Question close jusqu'à un nouveau modèle.**

| Condition pour passer à Sonnet | Mesure | Tenue |
|---|---|---|
| C(S) ≥ C(M) - 2 au total | 5 contre 6 | oui |
| C(S) ≥ C(M) - 2 sur chaque story | 0 et 0 ; 3 et 3 ; 2 et 3 (`S` et `M`) | oui |
| Pas plus de défauts high laissés ou introduits | 1 contre 0 | **non** |
| Coût de `S` ≤ 80 % de `M` | 6,11 $ contre 12,40 $, soit 49 % | oui |

Le défaut high, `frugal-9-4` N01 : ouvrir la Base documentaire pendant une installation de modèle casse tout l'écran (`ReferenceError`). Opus le corrige et ajoute un test ; Sonnet, sur le même départ et avec le même avis, ne touche pas au fichier fautif. Verdict du lecteur relu dans le code par l'orchestrateur avant de lever l'anonymat.

### Comptes, figés en aveugle

| Story | Medium+ au départ (D1, D2, D3) | Corrigés par `M` | Corrigés par `S` | Coût `M` | Coût `S` |
|---|---|---:|---:|---:|---:|
| `usine-6-11` | 0, 0, 0 | 0 | 0 | 2,68 $ | 1,32 $ |
| `usine-6-13` | 1, 1, 1 (le même défaut) | 3 | 3 | 4,40 $ | 2,02 $ |
| `frugal-9-4` | 1 high, 1 medium, 1 medium | 3 | 2 | 5,32 $ | 2,77 $ |
| **Total** | **6** | **6** | **5** | **12,40 $** | **6,11 $** |

Aucune régression, quelle que soit la gravité, dans les 18 correctifs. Défauts low corrigés, hors règle : 12 par `M`, 8 par `S`.

### Ce que ce résultat vaut

- **Il tient à un seul défaut.** Les départs étaient presque propres : 6 défauts medium+ sur 9 développements, dont trois fois le même. Le banc départage mal, et il ne prouve pas que Sonnet est moins bon en moyenne.
- La règle avait mis les défauts high à part, avant les essais : c'est sur eux qu'on paie Opus. Un défaut high manqué sur un écran cassé justifie de garder 0,70 $ de plus par relecture.
- Phases 8 et 11 réunies, 15 paires : 17 pour Opus, 16 pour Sonnet, pour environ la moitié du coût. Sonnet reste un choix défendable pour une story mécanique, ce que le kit dit déjà.

### Écarts, coût et limites

- **Essais : 29,56 $** comptés sur 36 : 26,30 $ pour les 27 essais retenus, 3,26 $ pour trois essais écartés. **Lecture : 8,37 $** en équivalent API, borne basse calculée sur les transcriptions. Isolement des trois lecteurs contrôlé.
- **Trois essais rejoués, chacun avec accord nommé**, tous du bras `M` : `frugal-9-4/e3` et `usine-6-13/e2` sur fausse alerte d'isolement (`cd ..` depuis un sous-dossier, donc retour dans son propre clone ; aucune lecture interdite), `usine-6-11/e2` coupé par un redémarrage du PC. Les correctifs écartés n'ont pas été lus. Rejeux joués en dernier, hors de l'ordre tiré au sort.
- À corriger avant un prochain banc : le contrôle d'isolement ne suit pas le dossier courant d'une commande à l'autre.
- Un seul lecteur par story, Opus, qui juge aussi des correctifs d'Opus sans savoir lesquels. Fichiers Markdown exclus des correctifs lus. SDK `langfuse` absent : l'envoi réel n'a pas été exécuté sur `usine-6-13`. Suites complètes non lancées par les lecteurs.
- Pièces : `_hors-depot/banc-0.34.0-p11/lecture/` (listes, comptes, preuves, empreintes).
