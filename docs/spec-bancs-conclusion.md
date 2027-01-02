---
title: "Bancs de conclusion : A1 contre R0, relecteur 5.6, consigne du relecteur, stories hors échantillon"
status: phases 7 (2026-12-30), 8 (2026-12-31) et 11 (2027-01-02) jouées, phase 10 non lancée, phase 9 en attente d'accord
date: 2026-12-30
prerequis: phases 2 à 6 et R-AGY closes (docs/banc-multi-harnais.md)
---

# Bancs de conclusion (phases 7 à 11)

Demandé par Anaël le 2026-12-30 : conclure sur les points en suspens du kit 0.42.0. Protocoles et règles figés avant tout essai. **Aucun essai payant sans son feu vert, banc par banc.**

## Ce qui reste ouvert, et ce qui y répond

| Point en suspens | Réponse |
|---|---|
| Antigravity + Opus (`A1`) fait-il mieux que tout Claude (`R0`) ? | Phase 7, puis phase 10 si besoin |
| L'orchestrateur Opus sert-il à la qualité ? | Phases 7 et 10 |
| Réglages du relecteur choisis sur les 5.5 | Phase 8 |
| Avis d'un autre modèle avant la première relecture | Phase 8, bras `N` |
| Relecteurs aveugles aux défauts de fond (Claude et Vibe) | Phase 9 |
| Deux stories seulement, juge inconstant | Deux lecteurs indépendants (phase 7), stories nouvelles (phase 10) |
| 13 fiches jamais validées | Pas un banc : voir « Prérequis » |
| Codex | Pas un banc : sondes prêtes, voir « Hors banc » |
| Règles expérimentales (retouche, sans cadrage, relanceur, `verif-front`) | Pas un banc : relevé en usage réel, voir « Hors banc » |
| Vibe : `lookup` et `dev-story-fort` provisoires | Pas joué : voir « Hors banc » |

**Ordre : 7, 8, 9, 10**, du moins cher au plus cher. Chaque phase peut changer la suivante.

## Devis

Équivalent API. Seul Vibe est facturé ; Claude et Gemini consomment du quota d'abonnement. Les essais sont calculés sur les coûts mesurés des phases 2 à 6 ; **la lecture par sous-agents Opus n'a jamais été mesurée, son montant est une estimation**, à mesurer dès la phase 7.

| Phase | Essais | Attendu | Plafond des essais | Lecture (estimée) |
|---|---|---:|---:|---:|
| 7, relecture croisée | aucun, 18 livrés déjà payés | 0 $ | 0 $ | 9 à 15 $ |
| 8, relecteur | 24 relectures | 36 $ | 50 $ (42 $ avant le 2026-12-31) | 4 à 8 $ |
| 9, consigne | 36 relectures | 17 $ | 22 $ | 3 à 6 $ |
| 10, hors échantillon | 18 chaînes | 47 $ | 58 $ | 9 à 15 $ |
| **Total** | | **100 $** | **130 $** | **25 à 44 $** |

Le 2026-12-31, en cours de phase 8, Anaël a relevé son plafond de 42 à 46 $, puis à 50 $ : essais coupés par un arrêt du PC, dont deux comptés à leur réserve (6,25 $), et rejeux après incident. Ni les règles de décision, ni les bras, ni les essais ne changent.

## Prérequis

1. **Fiches.** Les 13 fiches de `bancs/verite-terrain.json` ont `validation: null` et la page de validation est vide au 2026-12-30. Anaël tranche au moins f01, f03, f09, f10 et f13 avant la phase 9, qui compte dessus. Les phases 7 et 8 n'en dépendent pas : leurs lecteurs vérifient dans le code.
2. **Disque.** 27 Go libres le 2026-12-30 pour un seuil de 25. Le pilote supprime le `.venv` d'un clone (environ 1 Go) quand son essai est fini. Libérer 10 Go avant la phase 8 reste prudent.
3. **Agents.** Le relecteur a changé entre 0.40.1 (phases 2 à 6) et 0.42.0 : chaque Important corrigé laisse un test et propose une ligne pour `REVIEW.md`. Les phases 8 à 10 fixent donc l'empreinte des agents **0.42.0** et rejouent leur témoin. Le plugin ne change pas de version pendant une phase.

## Règles communes

- Pilote : `bancs/phase2-0.34.0/banc_conclusion.py`, plans `plans/P7.json` à `P10.json`, graines 347 à 350, racines `BANC_P7_RACINE` à `BANC_P10_RACINE` (défaut `../_hors-depot/banc-0.34.0-p7` à `-p10`). Réutilise `banc_p2.py` à `banc_p6.py` et `banc_r_agy.py` par import. Racines passées en lecture seule.
- Garde-fous de P6 : quota, pool, disque, agents, plafond avant chaque essai et chaque appel, isolement, arrêt au premier incident, rejeu sur `--only <id> --rejouer` seulement. Appels Gemini : garde-fous de `banc_r_agy.py` en plus.
- Un clone neuf et purgé par essai. Le nom du clone ne dit pas la configuration.
- **Pas de juge DeepSeek** : inconstant en phases 3 et R-AGY. La qualité vient d'une lecture en aveugle par des sous-agents Opus, avec preuve par le code ou par une sonde. Les comptes sont figés (sha256) avant d'ouvrir la correspondance.
- Un même défaut a la même gravité partout. Un défaut trouvé dans un livré est cherché dans tous les autres de la même story.
- Résultats dans `docs/banc-multi-harnais.md`, une section par phase.

## Phase 7 — relecture croisée de R0, R0-S et A1

**Question.** `A1` a 6 défauts contre 11 pour `R0`, mais les deux comptes viennent d'un juge inconstant et de lectures différentes. Avec la même grille, que devient l'écart ?

**Matière.** 18 livrés existants : `R0` (P2), `R0-S` (P6), `A1` (R-AGY), 3 essais sur `usine-6-12` et `frugal-9-3`. `A1` et `R0-S` sont tous deux enchaînés par script : leur écart isole l'effet des modèles. `R0` contre `R0-S` isole l'orchestrateur.

**Lecture.** Deux lecteurs Opus **indépendants** par story, soit quatre. Chacun reçoit les 9 livrés de sa story sous noms neutres, hors Markdown, et la liste de défauts de P6 (`liste-defauts.md`) avec les gravités arrêtées en P6. Il peut ajouter un défaut, pas changer une gravité : son désaccord est noté à part, pour la sensibilité. Les deux comptes d'une story sont figés séparément. Ensuite, chaque désaccord entre lecteurs est tranché par une sonde dans le code, avant l'ouverture de la correspondance.

**Règle.** Q = défauts medium+ restés dans le livré, cumulés sur 3 essais, après arbitrage. Coûts déjà mesurés.

| Comparaison | Cas | Conclusion |
|---|---|---|
| `A1` contre `R0` | Q(A1) ≤ Q(R0) - 3 au cumul, et ≤ Q(R0) + 1 sur chaque story | `A1` fait mieux : la version croisée est proposée sous Claude Code, à confirmer en phase 10 |
| | Q(A1) ≤ Q(R0) + 1 sur chaque story, sans gain de 3 | Au niveau, 8 % et 32 % moins cher : phase 10 pour trancher |
| | Sinon | `R0` reste ; `A1` ne sert que sous Antigravity ; phase 10 sans `A1` |
| `R0-S` contre `R0` | Q(R0-S) ≤ Q(R0) + 1 sur chaque story, **chez les deux lecteurs** | Le verdict de P6 tenait au lecteur : `R0-S` va en phase 10 |
| | Dépassement chez les deux lecteurs | L'orchestrateur est gardé, phase 10 sans `R0-S` |
| | Lecteurs en désaccord | Non tranché : phase 10 |

**Contrôle de la méthode.** Si les deux lecteurs s'écartent de plus de 2 au total sur une même configuration et une même story, le comptage n'est pas assez stable pour un seuil de 3 : le dire, et doubler les lecteurs en phase 10.

**Résultat (2026-12-30).** Q : `R0` 8, `R0-S` 9, `A1` 15. `R0` reste, l'orchestrateur est gardé, phase 10 non lancée. Lecteurs sans désaccord medium+. Lecture : 9,43 $. Détail : `docs/banc-multi-harnais.md`, « Phase 7 ».

## Phase 8 — réglage du relecteur sur les modèles 5.6

**Question.** Le relecteur Opus medium vient de mesures sur les 5.5. Tient-il sur les 5.6, et un avis de Helium **avant** la première relecture apporte-t-il quelque chose ?

**Départ.** Le commit du développeur (`sha_dev`), son rapport et l'avis de Haiku des 6 essais `R0-S` de P6, déjà payés. Tous les bras partent donc du même code.

| Bras | Relecteur | Avis transmis | Coût attendu par essai (`usine` / `frugal`) |
|---|---|---|---:|
| `M`, témoin | Opus medium | Haiku | 1,24 / 1,57 $ |
| `H` | Opus high | Haiku | 1,9 / 2,4 $ |
| `S` | Sonnet medium | Haiku | 0,7 / 0,9 $ |
| `N` | Opus medium | Haiku, puis Helium medium sur le même commit | 1,5 / 1,8 $ |

4 bras × 6 essais, ordre tiré au sort, passes comme en P6 (1 à 3). Plafond d'un appel : 3 $ (`H` : 4,5 $).

**Lecture.** Un lecteur par story, sur le diff **du seul relecteur** (`sha_dev..livré`), comme en phase 5. Score C = défauts medium+ corrigés, moins les régressions medium+.

| Bras | Il est retenu si | Sinon |
|---|---|---|
| `H` | C(H) ≥ C(M) + 3 | Effort medium confirmé |
| `S` | C(S) ≥ C(M) - 1 **et** coût ≤ 80 % de `M` sur chaque story | Opus confirmé |
| `N` | C(N) ≥ C(M) + 3 | Haiku seul confirmé, piste close |

Relevé sans décider : `M` contre la relecture de `R0-S` en P6, même code de départ et même modèle. L'écart mesure la part du hasard, plus celle du changement d'agent. S'il atteint 3, aucun bras n'est retenu sur ce banc.

**Résultat (2026-12-31).** C : `M` 11, `H` 11, `S` 11, `N` 7 ; relecture de P6 9, écart du témoin 2. Effort medium confirmé, Haiku seul confirmé, **`S` retenu sur ce banc** (49 et 57 % du coût de `M`). Marge d'un point : le relecteur par défaut ne change pas sans décision d'Anaël. Détail : `docs/banc-multi-harnais.md`, « Phase 8 ».

## Phase 9 — consigne du relecteur

**Question.** Aucun modèle ne voit certains défauts de fond, chez Claude comme chez Vibe. La phase 1 désigne la consigne plutôt que le modèle. Une consigne qui impose une méthode les fait-elle voir ?

**Bras.** Consigne actuelle (`T`) contre consigne avec trois questions ajoutées (`Q`), pour deux relecteurs : Opus medium (Claude) et `mistral-large-4-0` high (Vibe).

Texte ajouté, figé :

> Avant de conclure, réponds par écrit à trois questions, preuve à l'appui (`chemin:ligne` ou commande) :
> 1. Pour chaque critère d'acceptation : quel chemin de production le satisfait, suivi depuis le point d'entrée réel ? Signale ce qui n'est exercé que par une doublure de test.
> 2. Pour chaque sortie ou état montré à l'utilisateur : dans quel cas est-il faux, incomplet ou en avance sur les faits, sans le dire ?
> 3. Pour chaque entrée ou réglage accepté : quelle valeur plausible est ignorée, ou n'échoue que plus tard ?
> Une réponse qui révèle un défaut devient un constat étiqueté, même si la spec l'accepte dans ses reports.

**Matière.** Clone à la `tete` livrée, une passe, sans second avis dans les deux bras. Stories `usine-6-11` (f01, f02, f03), `usine-6-13` (f09, f10), `frugal-9-4` (f13), 3 essais : 2 × 2 × 3 × 3 = 36 relectures. Coût attendu : 0,80 $ par relecture Opus, 0,15 $ par relecture Vibe.

**Mesure.** Fiche **vue** : corrigée, ou ligne de constat étiquetée dans `## Revue` (critère strict de la 0.33.0). Rapports lus sous noms neutres ; la réponse aux trois questions est retirée avant lecture, car elle trahit le bras. Constats medium+ faux comptés aussi. f13, corrigée 15 fois sur 15 en 0.33.0, sert de contrôle.

| Cas, par relecteur | Conclusion |
|---|---|
| `Q` voit au moins 4 fiches de plus que `T` sur 15 cas (f01, f02, f03, f09, f10 × 3), au plus 2 constats medium+ faux de plus, coût ≤ 130 % | Ajout proposé dans `agents/reviewer.md` pour ce harnais |
| Gain de 1 à 3 | Non concluant : rien ne change |
| Aucun gain | La consigne n'est pas la cause : piste close |

**Biais assumé.** Les trois questions ont été écrites en connaissant les fiches. Elles ne nomment ni fichier, ni technologie, ni symptôme, mais un gain ici doit être confirmé sur des défauts découverts après coup.

## Phase 10 — stories hors échantillon

**Question.** Les conclusions de la phase 7 tiennent-elles sur des stories jamais utilisées en chaîne ?

**Matière.** `usine-6-13` et `frugal-9-4`, 3 essais. Configurations : `R0`, plus `R0-S` et `A1` si la phase 7 les garde. Au plus 18 chaînes. Coût attendu par chaîne : 3,2 $, 2,2 $ et 2,5 $. Toutes rejouées, avec les mêmes versions de Claude Code et du plugin. `R0` prend l'orchestrateur de P2, `R0-S` le script de P6, `A1` les rôles de `banc_r_agy.py` : Helium medium développeur et second avis, Opus medium relecteur.

**Non lancée** si la phase 7 écarte `A1` et `R0-S`. C'est le cas depuis le 2026-12-30.

**Lecture.** Comme en phase 7, avec deux lecteurs par story. La liste de défauts part des fiches ; les lecteurs l'établissent ensemble avant de compter.

**Règle, sur les quatre stories des phases 7 et 10.**

| Cas | Conclusion |
|---|---|
| Q ≤ Q(R0) + 1 sur au moins 3 stories sur 4, jamais au-delà de Q(R0) + 2, et coût ≤ 90 % de `R0` au cumul | La configuration remplace `R0` par défaut (`A1` : si Antigravity est installé) |
| Q > Q(R0) + 1 sur 2 stories ou plus | `R0` confirmé, piste close |
| Autre cas | Non concluant : `R0` reste, et on n'y revient pas sans nouveau modèle |

Le dernier cas ferme la question exprès : un troisième banc coûterait plus que l'économie attendue, environ 0,8 $ par story.

**Limite.** Les deux specs ont été écrites après le code : `usine-6-13` déclare dans ses reports une partie de f09, `frugal-9-4` décrit ses fichiers. Elles aident également toutes les configurations.

## Phase 11 — Sonnet relecteur, sur d'autres stories (ajoutée le 2026-12-31)

**Question.** La phase 8 donne Sonnet à égalité avec Opus (11 contre 11), à un point du seuil, sur deux stories. Le résultat tient-il sur des stories différentes ? Anaël a choisi le 2026-12-31 de garder Opus par défaut et de vérifier. **Protocole et règle figés avant tout essai ; pilote écrit et testé à sec. Accord d'Anaël le 2026-12-31 : 36 $ d'essais au plus, lecture en plus.**

**Matière.** `usine-6-11` (doublons), `usine-6-13` (observabilité) et `frugal-9-4` (installation de modèles), 3 départs par story. Chaque départ est un développement neuf (`dev-story`, Sonnet medium) suivi d'un second avis Haiku, comme en P6. Les livrés du corpus ne servent pas de départ : ils sont déjà relus, et ce qu'il y reste échappe à tous les relecteurs.

**Bras.** `M` (Opus medium) et `S` (Sonnet medium) relisent les 9 mêmes départs, avec le même avis : 18 relectures, 1 à 3 passes. Ordre tiré au sort. Garde-fous de la phase 8, dont un rejeu sur accord nommé seulement.

**Lecture.** Un lecteur Opus par story, en aveugle, score C de la phase 8. Aucune grille n'existe pour ces stories : le lecteur établit la liste et les gravités sur les trois départs, puis elle est figée (sha256) **avant** qu'il reçoive les correctifs.

| Poste | Base mesurée | Attendu |
|---|---|---:|
| 9 développements et avis | 0,82 $ (P6) | 7,40 $ |
| 9 relectures `M` | 1,47 $ (P8) | 13,30 $ |
| 9 relectures `S` | 0,78 $ (P8) | 7,00 $ |
| **Essais** | plafond **36 $** | **27,70 $** |
| Lecture, liste comprise | 2,87 à 3,42 $ par story (P8), sans la liste | 10 à 14 $ |

**Règle, sur les 9 paires nouvelles.** Sonnet medium devient le relecteur par défaut si les quatre conditions tiennent :

1. C(S) ≥ C(M) - 2 au total ;
2. C(S) ≥ C(M) - 2 sur chaque story ;
3. pas plus de défauts high laissés ou introduits par `S` que par `M` ;
4. coût de `S` ≤ 80 % de celui de `M` au cumul.

Sinon Opus reste, et la question est close jusqu'à un nouveau modèle. Même retenu, Sonnet ne relit pas les stories à risque ou transverses, qui restent à Opus.

**Ce que ce banc peut dire.** En phase 8, l'écart `S` - `M` varie d'environ 1,5 point d'une paire à l'autre. Par une approximation normale, la condition 1 seule accepte environ 7 fois sur 10 un Sonnet qui vaut Opus, et moins d'une fois sur 10 un Sonnet qui corrige un défaut de moins par story. Un refus ne prouvera donc pas que Sonnet est moins bon.

**Résultat (2027-01-02).** C : `M` 6, `S` 5. Conditions 1, 2 et 4 tenues (coût de `S` : 49 % de `M`), condition 3 non : `S` laisse un défaut high que `M` corrige sur le même départ. **Opus reste le relecteur par défaut, question close jusqu'à un nouveau modèle.** Détail : `docs/banc-multi-harnais.md`, « Phase 11 ».

**Rentabilité.** Le gain mesuré est de 0,69 $ par story : environ 40 $ de banc se remboursent après une soixantaine de stories relues par Sonnet.

## Hors banc

- **f04** (`tool_choice: "any"`) demande un vrai `llama-server`, absent du poste. Le télécharger demande l'accord d'Anaël. Sans lui, la fiche garde `preuve: nonconf`.
- **Codex** : jouer d'abord les sondes de `bancs/sonde-codex/` ([spec](spec-sonde-codex-cli.md)). Un banc n'a de sens qu'une fois Codex lancé par `lancer_role.py`.
- **Règles expérimentales** : aucun usage journalisé trouvé dans les états de run présents sur ce poste le 2026-12-30. Les critères de sortie existent déjà ([catalogue](experimental.md)) ; il manque la mention `retouche`, `doc` ou `lancé, sans cadrage` dans le journal des runs. Décision après 10 cas réels, sans essai artificiel.
- **Vibe `lookup`** : environ 0,003 $ par essai, aucun enjeu de coût. **`dev-story-fort`** : aucune story transverse dans le corpus. Ni l'un ni l'autre ne vaut un banc ; ils restent `indicatif`.

## Commandes du pilote

`uv run --no-project python bancs/phase2-0.34.0/banc_conclusion.py <commande> --phase 7|8|9|10|11`

| Commande | Effet | Payant |
|---|---|---|
| `plan` | régénère `plans/P<n>.json` | non |
| `verifier` | poste, agents, quotas, disque, sources présentes et intactes ; liste ce qui manque | non |
| `prep` | sources, specs, clones | non |
| `run [--only ID,..] [--rejouer] [--sans-quota]` | essais des phases 8 à 11 ; refusé (64) en phase 7 | **oui** |
| `statut`, `bilan` | état, coûts par bras et par story | non |
| `liste [--rejouer]` | phase 11 seulement : par story, les trois départs en aveugle (D1 à D3), pour la liste de défauts | non |
| `lecture [--rejouer]` | paquet en aveugle, correspondance à part et non affichée ; en phase 11, refusé tant que la liste de chaque story n'est pas figée | non |
| `figer <comptes.json>..` | contrôle le format, écrit les sha256 et l'heure | non |
| `decision` | applique la règle de la phase aux comptes figés ; refuse sans eux | non |

`run` exige en plus `--accord <plafond en $>`, égal au plafond du plan : garde contre un lancement par erreur.

## Critères d'acceptation

1. **Given** chaque plan généré deux fois, **then** il est identique au fichier commité ; P2 à P6 et R-AGY restent inchangés à l'octet.
2. **Given** les racines réelles de P2, P6 et R-AGY, **when** `lecture --phase 7` tourne, **then** 18 livrés sortent en deux fichiers (9 par story) sans nom de configuration, de clone ni de modèle, et aucune racine passée n'est modifiée. Elle refuse si un livré manque.
3. **Given** un essai de phase 8, **then** le clone part de `sha_dev` de P6, sans la suite de l'essai source ; la consigne est celle de P6 au modèle et à l'effort près ; celle de `N` contient les deux avis sans nommer leurs modèles.
4. **Given** la phase 9, **then** les consignes `T` et `Q` ne diffèrent que du texte figé ci-dessus, et Vibe reçoit la même consigne qu'Opus, chemins exceptés.
5. **Given** la phase 10, **then** les configurations viennent de `--configs`, `R0` toujours présent ; aucune fiche ni solution n'est accessible depuis un clone.
6. **Given** une dépense engagée trop haute, avant un essai ou entre deux appels, **then** arrêt avant l'appel, total sous le plafond même si chaque appel coûte son maximum.
7. **Given** `run` sans `--accord` ou avec un autre montant, ou en phase 7, **then** code 64, rien n'est lancé.
8. **Given** un essai terminé, **then** son `.venv` est supprimé, et lui seul ; `resultat.json`, clone Git et patch restent.
9. **Given** un incident, **then** la série s'arrête et l'essai n'est rejoué qu'avec `--only <id> --rejouer`.
10. **Given** des comptes figés d'exemple, **then** `decision` rend chaque ligne des tableaux ci-dessus, cas limites compris (valeurs attendues écrites en dur). Un fichier modifié après `figer` est refusé.
11. Les tests des autres phases passent sans changement d'attente. Aucun test n'appelle un vrai modèle.

## Rapport de développement

Pilote : `bancs/phase2-0.34.0/banc_conclusion.py` ; tests : `tests/test_banc_conclusion.py`. Règles et plafonds inchangés. Aucun modèle réel lancé.

**Écarts et choix, du plus au moins important**

1. **Phase 9, cas absent du tableau** : un gain d'au moins 4, mais avec plus de 2 faux constats en plus ou plus de 130 % du coût. `decision` rend « gain sous réserve : rien ne change ».
2. **Phase 9, relecteur Vibe** : lancer_role.py lit d'abord le `reviewer.toml` installé dans `~/.vibe`. `verifier` et `run` refusent s'il diffère de celui du plugin 0.42.0.
3. **Phase 9, passe unique** : la consigne est la relecture complète de la phase 5 et sa phrase d'isolement, car les specs de `tete` contiennent déjà une section Revue. La lecture ne garde que les constats étiquetés ; une réponse aux trois questions sans étiquette n'est donc pas comptée.
4. **Phase 7, deux exclusions** : si `A1` et `R0-S` sont tous deux écartés, la phase 10 n'a plus rien à comparer. `decision` l'annonce et `run` refuse.
5. **« Doubler les lecteurs »** : 4 lecteurs au lieu de 2 en phase 10, puis l'arbitrage.
6. **Venv** : `prep` clone sans venv ; il est créé au début de l'essai et supprimé à la fin. Le disque ne tient pas 24 venv.
7. **Plafonds non donnés par la spec** : 1 $ par relecture Vibe, 0,60 $ par avis de Helium, 6 $ par essai `R0` ou `R0-S`, 4,60 $ pour lancer un essai `A1`. Un coût non mesuré compte au plafond de l'appel.
8. **Phase 8, grille** : la lecture inclut les six relectures de la phase 6, pour la clause du témoin (30 correctifs au lieu de 24).
9. **Phases 7 et 8, grille** : le rapport de la phase 6 mêle définitions et résultats par livré. Les précisions des défauts dédoublés (`U03a`, `F07b`...) sont réécrites sans les résultats, dans `PRECISIONS`.
10. **Coût de `A1` en phase 7** : le développeur et le second avis de R-AGY y sont ajoutés (2,42 et 2,59 $ en moyenne).
11. **Noms de modèles dans les paquets** : ceux qui font partie du code livré (`claude-haiku-5-5`, `mistral-large-latest`) restent ; ils ne disent rien de la configuration.

**Phase 11, choix du pilote** (aucun essai, aucun modèle lancé)

- Une relecture dont le départ manque est refusée (code 3) sans écrire de résultat ; la série continue avec les autres essais.
- Réglage servi au départ : `sonnet`/`medium` pour le développeur ; modèle seul pour le second avis (`haiku`).
- Comptes : une régression déjà présente dans le départ est refusée, comme un défaut corrigé qui n'y était pas. `gravites` reprend toute la liste figée, et `presents_ajouts` est obligatoire dès qu'il y a un ajout.
- Départ : un travail du développeur non commité est un incident, avant le second avis. Un fichier que git ignore n'est qu'une note, car les tests en créent (`data/`).
- Paquets des correctifs hors Markdown, comme en phase 8.

**Fichiers d'autres phases touchés**, par paramètre optionnel ou valeur par défaut : `banc_p6.etapes_depart` (première partie de `joue`, extraite) et `controle_isolement` (`config`), `banc_p5.ecrit_aveugle` (`largeur`), `banc_p4.passes_opus` (`claude`, `plafond`, `consigne_passe`), `banc_p5.ecrit_aveugle` (`nom_correspondance`), `banc_p6.reserve_juge` (plan sans juge), `banc_r_agy.dossier_clone` et `lectures_interdites` (configuration inconnue).

**À faire avant de payer** : libérer du disque (seuil de 25 Go), réinstaller les agents Vibe et valider les fiches f01, f03, f09, f10 et f13, et corriger la fausse alerte d'isolement vue en phase 11 (phase 9), rendre la décision de la phase 7 (phase 10).

## Revue

### Passe 1 (2026-12-30, SHA revu e9d281110275bcdc58475a6d38c25e9722221920, CI rouge sur ce SHA, corrigée ci-dessous)

Ni règle de décision ni plafond changés. Aucun modèle lancé.

- **Important**, medium, second avis 1, corrigé : `--plan` avec un plafond relevé et `--accord` égal contournait le plafond figé. `run` et `decision` refusent (64) un plan dont un champ autre que `stories` ou `reference` diffère de `generer_plan` ; un écart sur ces deux champs est affiché, car les tests à sec en dépendent.
- **Important**, medium, second avis 2, corrigé : phase 9, une relecture non commitée, ou sans Markdown commité, comptait ses fiches comme non vues, sans incident. C'est maintenant un incident. Phase 8 : même risque pour un correctif non commité, même incident ; une passe sans aucun changement y reste valide (score 0).
- **Important**, medium, liste de l'orchestrateur, corrigé : phase 8, rien ne vérifiait le réglage servi. L'en-tête de l'agent dit `opus` et `medium` ; s'il l'emportait sur `--effort high` ou `--model sonnet`, `H` ou `S` valait `M` sans que rien ne le dise. Le modèle et l'effort sont lus dans la transcription du relecteur Claude (phases 8 et 9, `A1` en phase 10) et un écart est un incident. Les options sont bien passées à `claude`, mais aucun essai passé ne prouve que `high` est servi : le premier essai `H` le dira.
- **Important**, medium, CI, corrigé : `test_docs_vibe.py` attendait 11 questions dans `bancs/README.md`, la branche en ajoute une douzième. Attente portée à 12.
- **Nit**, low, second avis 3, corrigé : champ facultatif `desaccords` dans les comptes, affiché par `decision`, sans effet sur le compte.
- **Nit**, low, second avis 4, rejeté : cas de la phase 9 hors tableau, déjà déclaré (écart 1) et prudent (rien ne change).
- **Nit**, low, second avis 5, corrigé : `decision` avertit si f13 n'est jamais vue par un bras.
- **Nit**, low, second avis 6, corrigé : l'avis de Haiku est masqué comme celui de Helium dans le bras `N`, sans toucher à `claude-haiku-5-5`, qui est du code relu. Les six avis réels ne se nomment pas : `M` et `N` reçoivent le même texte de Haiku.
- **Nit**, low, second avis 7, rejeté : `--max-budget-usd` peut être dépassé par le dernier tour d'un appel. Le coût mesuré est compté avant l'appel suivant : le dépassement se limite à un appel, comme dans les phases 2 à 6.
- **Nit**, low, second avis 8, rejeté : `bp.KIT` et `bp.MESURER` sont des chemins, remplacés pour simuler un dépôt et une mesure absente ; le code du projet est exécuté.
- **Nit**, low, second avis 9, corrigé : `CLONES_CFG` nomme les trois configurations de la phase 10 ; une configuration inconnue lève de nouveau.
- **Nit**, low, liste de l'orchestrateur, corrigé : `PRECISIONS`, `N01` de `frugal-9-3` disait « la fin d'une colonne », le rapport de P6 dit « la panne ». Paquet de la phase 7 régénéré. Les autres définitions suivent les rapports.
- **Nit**, low, liste de l'orchestrateur, noté : phase 9, la spec du clone porte déjà une section Revue. Elle ne cite aucune des six fiches, et les reports de `usine-6-13` touchent f09 (limite déjà écrite en phase 10). L'entrée est la même pour `T` et `Q`.
- **Nit**, low, liste de l'orchestrateur, sans défaut : phase 10, les motifs de masquage couvrent les cinq stories ; seul `POINTS_DEV` (phase 4) est propre à une story, et il n'est pas utilisé ici.
- **Nit**, low, liste de l'orchestrateur, test ajouté : pilote coupé pendant un appel, puis pendant son rejeu : l'essai compte le coût mesuré et l'appel en cours à son plafond, les deux fois.
- **Pre-existing**, low : `test_banc_p3.py::test_commande_du_dev_porte_tous_les_refus_et_tient_dans_le_shell` échoue sur ce poste parce qu'un worktree du kit est dans le dépôt lui-même (`.claude/worktrees/`) : son dossier parent est déjà refusé, il n'est donc pas répété. Non corrigé.
- Complexité : 0 constat.

Proposé pour REVIEW.md : « Banc à plusieurs bras : le modèle et l'effort servis se vérifient dans la transcription, jamais dans la commande seule. »

### Passe 2 (2026-12-30, SHA revu f5e424d38c92be0d8501b0078a3dc296d077e11c, CI Ubuntu et validations vertes, Windows en cours)

Relu : `e9d2811..f5e424d`. Aucun constat Important, aucun code changé, aucun modèle lancé.

- Réglage servi, sans défaut : la même lecture (`mc.appels`, hors `subagents`) sur les transcriptions réelles des phases 4 à 6 rend `claude-opus-5-6/medium`, et rien d'autre, pour les 31 appels du relecteur. Aucun effort absent, aucun Haiku auxiliaire dans ces sessions. `high` et Sonnet relecteur restent à constater au premier essai `H` et `S`.
- Travail non commité, sans défaut : tous les clones gardés des phases 2 à 6 sont propres. `uv.lock` est à jour aux trois têtes de la phase 9 (`uv lock --check`) : `uv sync` ne le modifiera pas.
- Revue non consignée, sans défaut pour Claude : les 12 relecteurs de la phase 5, même consigne, ont tous commité un Markdown. Aucun essai passé n'a de relecteur Vibe : s'il ne commite pas, la série s'arrête au premier essai `vibe`, comme voulu.
- Plan figé, sans défaut : les quatre plans commités passent `controle_plan` sans écart ni avis.
- **Nit**, low, noté : phase 9, l'effort servi à Vibe n'est pas lu, seul son modèle l'est. `T` et `Q` reçoivent la même option : la comparaison n'est pas biaisée.
- Complexité : 0 constat.

### Passe 3 (2026-12-31, SHA revu 52cb3fa1f14e5c959afe027ef0077ffcbc3d2735, CI absente sur ce SHA, non poussé ; verte sur b99715c)

Relu : `b99715c..52cb3fa`, la phase 11 seule. Ni protocole, ni règle, ni plafond, ni plan changés. Aucun modèle lancé.

- **Important**, high, second avis 1, corrigé : un travail du développeur non commité passait sans incident, et les relectures partaient sans lui. C'est un incident de la phase 11, avant de payer le second avis ; la phase 6 ne change pas. `.venv` et ce que la création du venv a modifié sont exclus. Les fichiers ignorés par git donnent une note : `frugal-ai-workbench` ignore `lib/`, `models/` et `tests/fixtures/*`, où un livré peut se perdre, mais aussi `data/`, que ses tests créent.
- **Important**, medium, second avis 2, corrigé : `figer` refuse des comptes dont `gravites` ne couvre pas toute la liste figée.
- **Important**, medium, second avis 3, corrigé : `presents_ajouts` est obligatoire dès qu'il y a un ajout. Un ajout déclaré au départ et compté en régression était déjà refusé ; il l'est maintenant aussi quand le lecteur oublie de le déclarer.
- **Nit**, low, second avis 4, corrigé en partie : la coupure du pilote est simulée sur `subprocess.run`, la frontière du processus, et non plus sur `run_cmd`. Gardés : `sur_secteur` (alimentation du poste) et `bp.MESURER` (un chemin), même motif qu'en passe 1.
- **Important**, medium, coupure du poste, corrigé : `ecrit_json` ne forçait pas l'écriture sur le disque. Un `resultat.json` vide après une coupure de courant effaçait un coût payé du cumul, et l'essai repartait sans `--rejouer`. L'écriture est forcée (`fsync`), et un résultat illisible à côté d'un `lance.json` est repris comme un essai interrompu, compté à sa réserve. Code commun aux phases 2 à 11, mêmes octets écrits.
- **Nit**, low, paquet aveugle, corrigé : un relecteur qui se nomme (« Opus : », `Co-Authored-By`) est masqué en phase 11, sans toucher à `claude-sonnet-5-5`, qui est du code relu. Aucun cas dans les deux paquets de correctifs de la phase 8.
- **Nit**, low, corrigé : un défaut de la liste présent dans aucun départ est refusé avant d'être figé ; aucun correctif n'aurait pu en être crédité ensuite.
- **Nit**, medium, tests, corrigé : `52cb3fa` ne couvrait que `auth status`. Les faux `claude` (phase 6 et suivantes), `vibe` et `agy` s'arrêtent maintenant avant d'écrire si leur dossier n'est pas sous celui du test. Le faux de `test_banc_p2.py` ne commite que dans le clone nommé par sa consigne, sauf son rôle `vibe`, qui prend le dossier courant : non changé.
- Coupure pendant un départ ou une relecture, sans autre défaut : coût compté au plafond de l'appel, reprise par `--only <id> --rejouer` sur un clone neuf, départ figé dès qu'une relecture est payée, même coupée (tests ajoutés).
- `M` et `S`, sans défaut : même commit, même avis, même rapport ; les consignes ne diffèrent que par le nom du clone. Le paquet ne contient aucun message de commit.
- Comptes légitimes, sans défaut : une variante grave corrigée et remplacée par une plus légère donne un corrigé et une régression, acceptés (test ajouté).
- Réglage servi, sans défaut : les transcriptions réelles de la phase 6 rendent `claude-sonnet-5-6/medium` pour le développeur et `claude-haiku-5-5` pour le second avis, et rien d'autre. `uv.lock` est à jour aux trois bases.
- Python 3.10 : le pilote s'importe sous 3.10. Linux : non exécuté ici, la CI le dira après le push.
- Complexité : 0 constat.

Proposé pour REVIEW.md : « Faux harnais (`claude`, `vibe`, `agy`) : il refuse d'écrire ou de commiter hors du dossier temporaire du test. »
