---
title: "0.34.0 — pilote portable de la phase 2 du banc multi-harnais"
status: review
date: 2026-12-21
source: "Demande d'Anaël du 2026-12-21 : jouer la phase 2 ce soir depuis un PC portable Windows, sans accès à la tour ; devis de la phase 2 validé le même jour"
---

# Spec 0.34.0 — pilote portable de la phase 2

## Objet

La phase 2 de `docs/spec-0.34.0-multi-harnais.md` (R0 et M1, rejugement de R1, 18 contre-revues Neon Medium) doit pouvoir se jouer depuis un autre poste. Le pilote de la phase 1 et les entrées de la 0.33.0 sont hors dépôt, sur la tour, avec des chemins personnels en dur. Ce lot les remplace par `bancs/phase2-0.34.0/`, qui se reconstruit depuis GitHub.

## Livré

- `bancs/phase2-0.34.0/banc_p2.py` (stdlib, Python 3.10) : `verifier-poste`, `plan`, `prep`, `run`, `statut`, `antigravity`, `bilan`. Racine de travail par `BANC_P2_RACINE` (défaut `../_hors-depot/banc-0.34.0-p2` relatif au dépôt), journal par `BANC_JOURNAL`.
- `plans/P2.json` : plan figé, graine 342, régénérable à l'identique.
- `r1/` : les 6 `livre.patch` R1 de la 0.33.0 (`P2-phase1`, essais 1 à 3), relus (aucun secret, aucun chemin personnel ; seules des clés factices de test y figurent), et `r1.json` (SHA, coût, oracles d'origine).
- `README.md` : pas-à-pas du portable, garde-fous, prompt de la session de nuit.
- `tests/test_banc_p2.py` : tests à sec (faux `claude` et `vibe`, dépôts locaux en guise de GitHub, vrais `lancer_role.py` et `mesurer_couts.py --appels`).

## Protocole repris

Protocole de chaîne de la 0.33.0 : clone jetable sans remote, `main` locale à la base, spec tronquée hors clone, `.git/banc-shas.txt`, `git cherry` des commits du dev, aucun merge, oracles du dépôt, empreinte hors clone (config Vibe, specs d'entrée, état Git du kit), `livre.patch`. Rapport du rôle claude repris de la sortie standard quand le fichier manque (écart 16). Horloge lue par Python (écart 17).

## Choix propres à ce lot (à relire)

1. **Délai du `dev-story` Vibe de M1** : l'orchestrateur reçoit `BASH_MAX_TIMEOUT_MS=4200000` et lance `lancer_role.py` au premier plan avec ce délai ; à défaut, en arrière-plan avec attente de `appel.json`.
2. **Fiches du juge** : données à Neon en annexe de `spec_file` (seul canal du script Antigravity, comme l'écart 8), f08 exclue.
3. **Plafond** : 37 $ dont 16 $ réservés aux contre-revues ; le pilote n'ouvre plus de chaîne au-delà de 21 $, alerte à 13,60 $. Arrêt aussi à 90 % d'une fenêtre de quota (`quota.json`) et à 5 Go de pool non paginé.
4. **Ordre** : graine 342 (phase 1 : 340). Contre-revues mêlées entre configurations, en deux sessions de 9.

## Non vérifié à sec

- Que l'orchestrateur Opus sous `claude -p` (outils `Read,Grep,Glob,Bash,Edit,Write`, `acceptEdits`) puisse lancer les sous-agents du kit par l'outil Agent.
- Que `BASH_MAX_TIMEOUT_MS` soit pris en compte par la version de Claude Code du portable.
- Les oracles réels (`uv sync` et suites des deux dépôts) sur le portable, et le coût réel mesuré par `--appels` (sous-agents Claude et session Vibe imbriquée).
- Le pool non paginé par `Win32_PerfRawData_PerfOS_Memory` (la tour lisait la même grandeur par une autre voie).

## Reports

- Dépouillement automatique (Q(X) par fiche jugée) : fait à la main par la session selon la règle de décision, pas par le pilote.
- Ligne dans le tableau de `bancs/README.md` : non ajoutée, le tableau des 10 questions est figé par `tests/test_docs_vibe.py`.
