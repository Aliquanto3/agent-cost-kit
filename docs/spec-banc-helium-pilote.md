---
title: "Pilote du banc Helium (phase 4)"
status: review
date: 2026-12-25
prerequis: docs/spec-banc-helium.md (figé)
---

# Pilote du banc Helium (phase 4)

## Objectif

Jouer M9 et M10 de `docs/spec-banc-helium.md` par `banc_p2.py` avec `plans/P4.json` : `plan --phase 4`, `prep`, `run`, `m9`, `contre-revues`, `statut`, `bilan`. Code dans `banc_p4.py` ; le reste réutilise `banc_p3.py`, paramétré.

## Critères d'acceptation

- Le clone M9 ne contient aucun objet de R0 postérieur au SHA du développeur ; le clone R0 est inchangé.
- Passe suivante : correctif hors Markdown commité **et** Important annoncé ; rapport illisible : elle part ; jamais de 4e.
- Accès interdit ou avis vide de Helium : Opus n'est pas appelé, incident.
- 30 $ atteints avec la réserve : plus rien ne part.
- `plan --phase 2|3|4` régénère chaque plan à l'identique.

## Choix d'exécution

- Réserve M9 : 3,6 $ par essai (0,6 $ de Helium, une passe d'Opus à 3 $), puis plafond revérifié avant chaque passe avec le coût mesuré. Mesure manquante : 0,6 $ plus 3 $ par passe lancée.
- Réserve M10 : 7 $ par chaîne (6 $ d'orchestrateur, 1 $ de Helium).
- `run` sans `--only` ne joue que `usine-6-12`.
- Opus annonce ses Important par une dernière ligne « Important : N », ajoutée à la consigne de R0.
- Opus n'est pas isolé : un accès abouti à la racine de P2 ou de P3 est un incident de protocole, les autres sont notés.
- Part rejouée de R0 : transcriptions des sous-agents `second-avis` et `reviewer` ; l'un introuvable ou non chiffré : « inconnu ».

## Reports

- Aucun essai réel joué : `prep` puis un essai M9 seul restent à faire, après le banc en cours.
- Le bilan ne lit pas les jugements de R0 (racine P3) : le rapprochement de Q se fait à la main.
