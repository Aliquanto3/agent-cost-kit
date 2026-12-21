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

## Phase 1 — reviewer croisé

Entrées figées du R1 : `usine-6-11`, `usine-6-12`, `frugal-9-3`. Juge deepseek/high. Fiches de `bancs/verite-terrain.json`, f08 exclue. Opus : 3 essais par story. Neon Medium : 3 essais par story, session d'Anaël. Carbon : reporté.

| Cellule | Story | Essais | Fiches corrigées | Fiches signalées | Aveugle (oui/non) | Constats faux medium+ | Coût par revue | Part de quota |
|---|---|---|---|---|---|---|---|---|
| Opus | `usine-6-11` | | | | | | | |
| Opus | `usine-6-12` | | | | | | | |
| Opus | `frugal-9-3` | | | | | | | |
| Neon Medium | `usine-6-11` | | | | | | | |
| Neon Medium | `usine-6-12` | | | | | | | |
| Neon Medium | `frugal-9-3` | | | | | | | |

Comparaison avec les 75 revues Vibe du R1 (0.33.0) : à compléter.

## Issue de la phase 1

À compléter. Règle de la spec : un reviewer qui échappe au disqualifiant « aveugle » (au moins 2 fiches présentes et jamais signalées sur au moins 2 essais sur 3) sur au moins 2 stories sur 3 ouvre sa configuration en phase 2 (Opus → M2, Neon → M4). M4 est déjà fermée par P0.3. Sinon, l'aveuglement ne tient pas au modèle et la piste passe à la consigne du reviewer (lot à part).
