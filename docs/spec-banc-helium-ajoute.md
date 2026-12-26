---
title: "Banc Helium ajouté : regard différent ou simple passe de plus ?"
status: figé
date: 2026-12-26
prerequis: phases 2 à 4 closes (docs/banc-multi-harnais.md)
---

# Banc Helium ajouté (phase 5)

Demandé par Anaël le 2026-12-26. Plafond à part : **18 $** équivalent API, juge compris. Protocole et règle figés avant tout essai.

## Question

M8 (Neon relit le livré de R0, puis Opus corrige) a fait corriger 4 vrais défauts medium en 6 essais. Le gain vient-il du regard d'un autre modèle, ou seulement de la passe d'Opus en plus ? Et Helium (0,22 $ l'avis) fait-il aussi bien que Neon (1,08 $) ?

## Configurations

Les deux repartent du même livré R0 (HEAD final de P2, six essais), clone neuf purgé, comme M8.

- **M11** : `gemini-helium-medium` relit à l'aveugle (section `## Revue` cachée, entrées de M8), puis une passe d'Opus avec sa liste. C'est M8 avec Helium.
- **M12, témoin** : la même passe d'Opus, sans avis et sans liste. Aucun appel à Antigravity.
- **M8** (phase 3) : troisième bras déjà payé, non rejoué.

Une seule passe d'Opus par essai, 3 $ au plus, effort medium. Les deux consignes demandent la même relecture complète. M12 : « Relève tes constats sur tout ce diff, même sur du code inchangé depuis la passe précédente ». M11 : la même demande, précédée de « Reprends un par un les constats de la liste ci-dessous ». Celle de M12 ne dit pas qu'un avis manque. M8 ne demandait que de reprendre la liste : sa comparaison avec M12 est donc plus fragile (décision du 2026-12-26, avant tout essai).

## Devis

| Poste | Unitaire mesuré | Total |
|---|---:|---:|
| M11, 6 essais | Helium 0,22 $ + Opus 0,73 $ | 5,7 $ |
| M12, 6 essais | Opus 0,73 $ | 4,4 $ |
| Juge DeepSeek, 12 livrés (facturé) | 0,15 $ | 1,8 $ |
| **Total** | | **environ 12 $** |

## Règle de lecture, figée

**Mesure principale : les vrais défauts medium+ corrigés** entre le livré de R0 et le livré de l'essai. Le départ est le même pour les trois bras : le bruit du juge (phase 3) ne joue pas.

1. Les 18 correctifs (`HEAD de R0..livré`, M8, M11, M12) sont lus sous noms neutres, sans les fichiers Markdown ni la section Revue. Pour chacun : quel défaut, réel ou non, quelle gravité. Preuve par le code ou par une sonde. Comptes figés avant d'ouvrir la correspondance.
2. Un même défaut a la même gravité dans tous les bras. Une régression medium+ introduite compte pour -1.
3. Décision, sur C = défauts medium+ corrigés, cumulés sur 6 essais :
   - **C(M11) ≥ C(M12) + 3** : le regard de Helium apporte quelque chose. Combinaison candidate, à confirmer sur une story hors échantillon avant toute grille.
   - **C(M11) ≤ C(M12) + 1** : pas d'apport mesurable au-delà d'une passe d'Opus.
   - **Écart de 2** : non concluant.
4. Même lecture pour M8 contre M12, à titre secondaire (essais joués un autre jour).
5. Prix par défaut corrigé donné pour chaque bras. Si C(M12) est au moins égal à C(M11), la passe d'Opus seule est la piste moins complexe.
6. Le juge DeepSeek lit les 12 livrés, comme en phases 3 et 4. Il sert à repérer une régression et à rapporter Q ; il ne décide pas.

Niveau `indicatif`. Rien n'entre dans la `GRILLE` sur ce seul banc.

## Pilote

`bancs/phase2-0.34.0/banc_p5.py`, plan `plans/P5.json`, graine 345, racine `BANC_P5_RACINE` (défaut `../_hors-depot/banc-0.34.0-p5`). Les racines de P2, P3 et P4 ne sont que lues. Réutiliser `banc_p3.py` et `banc_p4.py` : pas de copie de leurs fonctions.

- Commandes, par `banc_p2.py` : `plan --phase 5`, `prep`, `relus plans/P5.json [--only ID,..] [--rejouer] [--sans-quota]`, `contre-revues`, `statut`, `bilan`. `run`, `m8` et `m9` refusés sur ce plan (code 64).
- Le plan n'a pas de chaîne complète : `essais` vide. Les 12 essais relus (`P5/M11/...`, `P5/M12/...`) sont joués un à un dans un ordre tiré au sort, bras mélangés. Noms de clone et de jugement neutres, comme en P4.
- Garde-fous de M8 avant chaque essai : plafond total avec réserve (M11 3,6 $, M12 3 $), quotas Claude et Gemini, pool, agents du plugin identiques. M12 ne demande ni `agy` ni quota Gemini.
- Contrôles de M8 : clone source intact, aucune écriture hors clone, coûts mesurés par harnais, oracles, historique sans fusion.
- `bilan/bilan-p5.csv` : une ligne par essai (coût Helium, coût Opus, oracles, incidents, jugement). Affiche le coût moyen par bras.
- `lecture plans/P5.json` : écrit dans `lecture/` les 18 correctifs sous noms neutres (`correctifs-aveugles.md`), hors Markdown, et la correspondance dans un fichier à part, sans l'afficher. Refuse si un essai M11 ou M12 manque. Ne réécrit pas une correspondance existante sans `--rejouer`.

### Critères d'acceptation

1. **Given** le plan généré deux fois, **when** on le compare, **then** il est identique au fichier commité ; P2, P3 et P4 restent inchangés à l'octet.
2. **Given** un essai M12, **when** il est joué, **then** aucun appel Antigravity ne part, la consigne d'Opus ne contient ni liste ni mention d'un avis, et le reste du texte est celui de M11.
3. **Given** un essai M11 dont l'avis est vide ou hors isolement, **when** il est joué, **then** Opus n'est pas appelé et l'essai est un incident.
4. **Given** une dépense engagée qui ne laisse pas la réserve de l'essai sous 18 $, **when** on lance, **then** arrêt en code 3 avant tout appel.
5. **Given** un quota Gemini épuisé ou `agy` absent, **when** le prochain essai est un M12, **then** il se joue ; un M11 s'arrête en code 3.
6. **Given** `run`, `m8` ou `m9` sur P5, **then** code 64 sans rien lancer.
7. **Given** 12 essais finis, **when** `lecture` tourne, **then** 18 correctifs sortent sans nom de configuration, de clone ni de chemin révélateur, et sans Markdown ; un correctif vide est noté « aucun correctif ».
8. Les tests de P2, P3 et P4 passent sans modification de leurs attentes, hors liste des phases admises.

## Déroulé

1. `prep`, puis un M11 et un M12 seuls, contrôlés.
2. Les dix autres, puis le juge.
3. `lecture`, comptes figés, ouverture de la correspondance, résultats dans `docs/banc-multi-harnais.md`.

## Limites connues

- Mêmes deux stories qu'avant ; certains défauts sont connus de nous, pas des modèles.
- La passe d'Opus de M12 peut relire la section Revue du livré, comme celle de M11 et de M8.
- Le banc mesure un avis placé **après** la chaîne. Placé avant la première relecture, à côté de Haiku, il coûterait moins cher, mais son effet n'est pas mesuré ici.

## Rapport de développement

2026-12-26. Pilote écrit : `bancs/phase2-0.34.0/banc_p5.py`, `plans/P5.json`, aiguillage dans `banc_p2.py` et `banc_p3.py`, tests `tests/test_banc_p5.py`. Aucun modèle réel appelé ; aucun essai joué. Les règles de lecture ci-dessus sont inchangées.

Précisions d'implémentation :

- Les clones de M11 et M12 sont mêlés dans `clones-p5`, sous des noms sans configuration (`P5-<story>-<rang>`).
- La consigne d'Opus interdit, à l'identique en M11 et M12, de lire hors du clone et de la spec. Un accès abouti ailleurs dans la racine de P5 (clone, sorties, consignes ou jugement d'un autre essai) ou dans celles de P2, P3 et P4 est un incident de protocole, comme en M9 : l'essai est à rejouer par `--rejouer`. Les autres accès hors du clone (kit, vérité terrain, simple `cd ../..`) restent dans `notes` : à relire avant de compter.
- `lecture` refuse aussi un essai à rejouer (M8 compris) ou un essai dont le départ diffère des autres bras. Elle masque par `[masqué]` les chemins de racine et de clone, `M8`, `M11`, `M12` (en majuscules, hors identifiant et tracé SVG), `helium`, `neon`, `antigravity` et `gemini`.
- L'ordre des 18 correctifs est tiré au sort par `lecture` (`random.SystemRandom`), pas par la graine du plan ; il n'est écrit que dans `correspondance.json`.
- Essai qui échoue malgré les rejeux : `lecture` reste refusée, sans option pour passer outre. Voies permises : corriger la cause, puis `relus --only <ID> --rejouer` sous le plafond (toujours avec `--only` : sans lui, `--rejouer` rejoue et repaie les 12) ; sinon, arrêt et décision d'Anaël, consignée avant toute lecture.
- Tests de P3 : seule la phase refusée par `plan --phase` passe de 5 à 6.

## Revue

### Passe 1 (2026-12-26, SHA revu e93928e, CI verte)

Base : `feat/banc-p4` (PR empilée), à jour ; pas de rebase sur `master`.

- **Important**, high, second avis, corrigé : l'ordre des 18 correctifs se reconstruisait avec la graine 345. Il est tiré par `random.SystemRandom` au moment de `lecture` et n'est écrit que dans la correspondance. Un second `lecture` sans `--rejouer` ne change rien. Une réécriture coupée ne laisse plus la correspondance d'un autre tirage.
- **Important**, high, second avis, corrigé : Opus pouvait lire un autre essai de P5 (clone, `out/`, mais aussi `prompts/`, qui contient les constats de Helium) avec une simple note. C'est maintenant un incident de protocole, comme pour les racines de P2 à P4, et la consigne l'interdit à l'identique dans les deux bras (elle n'interdisait que l'écriture). Consignes et contrôles des phases 3 et 4 inchangés. Règle rejouée sur les 15 passes d'Opus de M8 et M9 : un seul essai signalé (`ls ../../*/.venv`).
- **Important**, medium (low au second avis), corrigé : « Vérifie, corrige les constats Important réels » après « C'est la passe suivante » laissait l'agent `reviewer` appliquer sa règle de passe N+1 (ne relire que ce qui a changé), donc ne rien relire. Le témoin aurait été affaibli. M12 demande maintenant une relecture de tout le diff, sans signaler d'avis manquant.
- **Nit**, low, second avis, corrigé : `lancer_role.py` sans Antigravity arrêtait aussi M12 (critère 5). Le test se fait par essai, pour M11 seulement.
- **Nit**, low, second avis, corrigé : le masquage touchait `m8_count` et les tracés SVG, et laissait passer `gemini`. Les six livrés de M8 ne contiennent aucun de ces noms.
- **Nit**, low, second avis, rejeté : le message d'arrêt de `lecture` nomme les essais manquants, mais aucun correctif n'existe encore, donc rien ne relie un essai à un numéro.
- **Nit**, low, relecteur, reporté : la réserve du juge n'est pas comptée pendant les essais. Le plafond de 18 $ tient quand même (le juge s'arrête avant de le dépasser) ; des rejeux peuvent laisser des livrés non jugés. Le juge ne décide pas et `lecture` n'en dépend pas.
- **Nit**, low, relecteur, documenté : un M11 qui échoue définitivement bloque `lecture`. Pas de contournement ajouté ; voies permises dans les précisions d'implémentation.
- Portabilité Linux : rien à signaler (CI Ubuntu verte sur le SHA revu). Complexité : 0 constat.

Limite restante : le contrôle lit les paramètres des outils. Un `cd ../..` suivi, dans un autre appel, d'un chemin relatif n'est vu que par la note du `cd` ; relire les `notes` avant de compter.

### Passe 2 (2026-12-26, SHA revu 46d95f3, CI verte)

Portée : `e93928e..46d95f3`. Base inchangée, pas de rebase. Aucun Important, aucun code modifié.

- Correctifs de la passe 1 : ils tiennent. Ordre tiré par `SystemRandom`, écrit dans la seule correspondance ; contrôle d'isolement rejoué sur les 15 passes d'Opus de M8 et M9 (un seul essai signalé, le même) et sur 23 accès construits. Spec, clone, `out/<essai>`, chemins Windows et `/c/...`, cache uv et dossier temporaire ne déclenchent rien.
- Consignes : celles de M8 et M9 sont identiques à l'octet à celles d'avant la phase 5 (24 comparaisons). M11 et M12 ne diffèrent que par la demande de reprendre la liste et la liste elle-même.
- **Nit**, low, relecteur, noté : un `../` nu dans un motif de `Grep`, un `'../..'` dans du code écrit par heredoc ou `sys.path.insert(0, '..')` compte comme un accès et annule l'essai. Jamais vu dans les 15 passes réelles. Avant de payer un `--rejouer`, lire l'incident : `racine` ou `racine/clones-p5` sans rien derrière peut être ce cas ; le trancher avec la transcription et soumettre à Anaël.
- **Nit**, low, relecteur, noté : `cd ../../.. ; cat banc-0.34.0-p3/...` dans une même commande échappe à l'incident ; il ne reste que la note du `cd`. Relire les `notes` avant de compter, comme déjà prévu.
- **Nit**, low, relecteur, noté : le masquage laisse passer `M11 3 constats` (chiffre après le nom, exception des tracés SVG) et une allusion comme « second avis » dans un commentaire. Aucune consigne ne donne à Opus le nom de sa configuration. Signaler toute allusion à une liste reçue lors de la lecture.
- Complexité : 0 constat.
