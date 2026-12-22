---
title: "0.41.0 — signaler un tarif de version plus ancienne et les changements de modèle dans un fil"
status: review
date: 2026-12-22
source: "Audit Opus 5.6, points P0 et P1"
---

# 0.41.0 — deux signalements

1. Un modèle chiffré au tarif d'une version plus ancienne (`claude-opus-5-7` sur la clé `claude-opus-5`) est signalé par `mesurer_couts.py`, `bilan_tokens.py` et le mod `couts-session` (0.3.0). Montants inchangés.
2. Un changement de `message.model` dans un fil est signalé par les trois ; « refus » seulement avec `model_refusal_fallback`.

Acceptation : `tests/test_signalements_modele.py`, `plugins/couts-session/tests/signalements.test.ts`. Sans cas détecté, sorties inchangées.

## Reports

- `mesurer_couts.py --appels`, `--codex`, `--opencode` : aucun des deux signalements ; Vibe et Antigravity : pas de suivi des changements.
- `bilan_tokens.py` : ni clé JSON ni page HTML ; la fusion ne recompte pas les changements.
- `mesurer_couts.py` n'a de JSON que `comparaison.json` : la clé `changements_modele` n'existe qu'avec `--comparer` ou `--avant-apres`.
- Format réel de l'événement `model_refusal_fallback` dans une transcription : non observé, à confirmer.
- Mod : un modèle par tour (`usage.model`) ; comportement sur un tour qui change de modèle en cours de route non vérifié.
