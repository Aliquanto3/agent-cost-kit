---
title: "Banc Helium : second avis et développeur"
status: brouillon
date: 2026-12-25
prerequis: fin du banc Neon (P3), docs/spec-banc-neon.md
---

# Banc Helium : second avis et développeur

Demandé par Anaël le 2026-12-25. À jouer après P3. Rien n'est lancé avant son accord sur le plafond.

## Questions

1. **M9, second avis.** `gemini-helium-medium` à la place de Haiku, dans une chaîne par ailleurs tout Claude : reste-t-il moins de défauts dans le livré, ou une passe d'Opus en moins ?
2. **M10, développeur.** `gemini-helium-medium` à la place de Sonnet : la chaîne est-elle au niveau de R0, et moins chère ?
3. **Antigravity seul.** Helium développeur donne-t-il le même niveau que Neon développeur pour moitié prix ? Utile à qui n'a que ce harnais.

## Ce qui est déjà mesuré

| Fait | Source |
|---|---|
| Second avis isolé : Helium medium 10 fiches sur 27, Haiku 1 sur 27, aucun faux constat medium+ ; 0,191 $ contre 0,029 $ l'avis | `docs/banc-agy-pistes.md` (branche `feat/banc-agy-pistes`) |
| Hydrogen medium : 7 sur 27, un faux constat medium+, 0,295 $ ; Helium et Hydrogen low : 1 et 0 sur 27 | idem |
| Prix par million de jetons (entrée, sortie, lecture du cache) : Helium 1,50 / 7,50 / 0,075 $ ; Neon 3 / 15 / 0,15 $ ; Sonnet 5.6 2 / 10 / 0,10 $ | `tarifs.json` du kit |
| R0 : 2,62 $ sur `usine-6-12` (dont Sonnet 0,69 $) et 3,81 $ sur `frugal-9-3` (dont Sonnet 1,26 $) | `docs/banc-multi-harnais.md` |
| Derrière un développeur Vibe, la relecture Opus coûte 0,49 à 0,79 $ de plus que derrière Sonnet | idem |

Hydrogen et le niveau `low` sont donc écartés. Le second avis isolé n'est pas remesuré : il manque son effet **dans une chaîne**.

## Protocole

- Mêmes stories (`usine-6-12`, `frugal-9-3`), bases, oracles, consignes et purge des clones que P3. Trois essais par case. Juge DeepSeek, sous noms neutres.
- **Témoin** : les six R0 de la phase 2, déjà jugés par DeepSeek. Ils ne valent que si les agents du plugin et les modèles servis sont les mêmes (contrôle de P3). Sinon, R0 est à rejouer et le devis change.
- **M9, étape appariée d'abord.** Le code livré par Sonnet dans chaque R0 est figé (premier SHA de `banc-shas.txt`). Helium donne son avis sur ce code, puis Opus relit avec cette liste, en trois passes au plus comme dans R0. On compare à la fin du même essai R0 : même code de départ, donc moins de bruit, et le développement n'est pas repayé.
- **M10** : M7 avec `--modele gemini-helium-medium`. Une story d'abord, `usine-6-12`, trois essais.
- **Arrêt de M10** : si la moyenne sur `usine-6-12` dépasse 80 % de R0 (2,10 $) ou si Q dépasse Q(R0) + 1, `frugal-9-3` n'est pas joué pour la question 2. Il l'est pour la question 3 seulement si Anaël le demande.
- Neon n'est comparé à Helium (question 3) que par les M7 de P3, même juge.

## Règle de lecture, figée avant le premier essai

- **M9 gagne sur la qualité** : au moins 3 défauts medium+ certains de moins que R0, cumulés, sans dépasser Q(R0) + 1 sur une story.
- **M9 gagne sur le coût** : au niveau de R0, et coût de la partie rejouée (avis et relecture) au plus égal à 80 % de la même partie de R0 sur chaque story.
- **M10** : règle de M7, inchangée (`docs/spec-banc-neon.md`, « Lecture des résultats »).
- Q compte aussi les constats medium+ laissés sans correctif dans `## Revue`, comme en P3.
- Niveau `indicatif`. Une combinaison gagnante est ensuite comparée aux chaînes d'un seul harnais avant d'entrer dans la version croisée du kit.

## Risques

- **Biais des fiches.** f04, f07, f11 et f12 viennent de ces mêmes stories. Un gain se confirme sur une story hors échantillon (`usine-6-13` ou `frugal-9-4`) avant tout changement de grille.
- **Avis plus long, relecture plus chère.** Dix constats à vérifier peuvent coûter plus à Opus qu'ils n'évitent. C'est ce que M9 mesure.
- **Plafond de `f05` et `f06`.** Présentes dans tous les livrés de la phase 2, corrigées par personne. Helium n'a signalé que f06, une fois sur trois.
- **Quota Gemini** partagé avec les sessions Antigravity : un seul banc à la fois.

## Devis provisoire (équivalent API)

À recalculer avec les coûts réels de P3 avant de demander l'accord.

| Lot | Calcul | Estimation |
|---|---|---:|
| M9, 6 essais appariés | avis 0,2 $ + relecture Opus 1,4 à 2,3 $ + orchestration 0,5 à 0,7 $ | 13 à 19 $ |
| M10, `usine-6-12`, 3 essais | 2,3 à 3,1 $ par chaîne | 7 à 9 $ |
| Juge DeepSeek, 9 livrés | 0,17 $ l'un, seul poste facturé | 1,5 $ |
| **Total sans `frugal-9-3` en M10** | | **21 à 30 $** |

Ordre conseillé : M9 puis M10. M9 vise le plus gros poste de la chaîne, la relecture ; M10 ne peut gagner que si le développement tombe à 0,17 $ sur `usine-6-12` sans alourdir la relecture.

## À coder

1. `lancer_role.py` : le modèle Helium est déjà accepté par `--modele` ? À vérifier, tarif compris.
2. `banc_p3.py` : préparer un clone au SHA livré par le développeur de R0, avis par `agy`, relecture par Opus en trois passes au plus (repris de M8).
3. Un plan `P4.json`, avec sa racine et son plafond propres.
