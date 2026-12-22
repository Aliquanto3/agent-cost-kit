---
title: "0.41.0 — signaler un tarif de version plus ancienne et les changements de modèle dans un fil"
status: review
date: 2026-12-22
source: "Audit Opus 5.6, points P0 et P1"
---

# 0.41.0 — deux signalements et leurs suites

1. Un modèle chiffré au tarif d'une version plus ancienne (`claude-opus-5-7` sur la clé `claude-opus-5`) est signalé par `mesurer_couts.py`, `bilan_tokens.py` et le mod `couts-session` (0.3.0). Montants inchangés.
2. Un changement de `message.model` dans un fil est signalé par les trois ; « refus » seulement avec `model_refusal_fallback`.
3. `tarifs.json` : TTFT de Fable 5.2 à 3,89 s (valeur de Fable 5.1) ; aucun modèle Claude tarifé ne retombe sur une version plus ancienne dans `ttft_s` ni `parametres` (13 entrées de paramètres ajoutées, valeurs de leur génération).
4. `couts()` : un changement de modèle (`_modele_nu`) n'est ni une expiration ni un gain ou une perte de l'autre TTL. Mêmes volumes écrits et lus, au prix de l'autre TTL ; A → B → A traité de même, sans chercher si l'ancien cache de A avait expiré. Coût réel inchangé.
5. `relancer_run.py` : modèle servi différent de `--modele`, alerte et nouvelle session au tour suivant ; deux divergences de suite, arrêt (code 3). Un tour au modèle introuvable ou non reconnu ne décide rien et ne remet pas le compte à zéro.
6. Mod, niveau 0 : `⚠ bascule`, `⚠ tarif` ; ordre de coupe : `⏳`, `⚠`, `⏱`, 🧠, libellés.

Acceptation : `tests/test_signalements_modele.py`, `tests/test_relancer_run.py`, `plugins/couts-session/tests/signalements.test.ts`. Sans cas détecté, sorties inchangées.

## Reports

- `mesurer_couts.py --appels`, `--codex`, `--opencode` : aucun des deux signalements ; Vibe et Antigravity : pas de suivi des changements.
- `bilan_tokens.py` : ni clé JSON ni page HTML ; la fusion ne recompte pas les changements.
- `mesurer_couts.py` n'a de JSON que `comparaison.json` : la clé `changements_modele` n'existe qu'avec `--comparer` ou `--avant-apres`.
- Événement `model_refusal_fallback` : aucun exemplaire observé dans une transcription. Les noms de champs viennent des chaînes de `claude.exe` 2.1.354 (`originalModel`, `fallbackModel` ; `original_model`, `fallback_model` côté SDK). À vérifier sur une vraie bascule : sous-type, champs, place dans le fichier, et `scope: "local"` (sous-agent ou `/btw`), non distingué ici.
- Mod : un modèle par tour (`usage.model`) ; comportement sur un tour qui change de modèle en cours de route non vérifié.
- `bancs/cache_ttl.py` a sa propre lecture des pauses (« relu » ou « réécrit ») et compte encore un changement de modèle comme une réécriture : non corrigé, ses résultats publiés datent d'avant.
- Compte à rebours du cache du mod (`surcoutCache`) : il prévoit une relance sur le même modèle, pas le coût d'un `/model`.
- `relancer_run.py` : comportement sur une vraie bascule non observé (faux `claude` dans les tests). Si Claude Code écrivait un jour un appel auxiliaire d'un autre modèle en fin de fil principal, il serait pris pour une divergence : à relire dans `relancer-run.jsonl` (`modele_servi`) au premier run réel.

## Revue

### Passe 1 (2026-12-22, SHA revu c9c8f63, CI absente)

CI absente : branche non poussée, à la demande de l'orchestrateur. Base à jour (0 commit de retard sur `origin/master`).

- Important, medium (second avis 1) : `changements_modele` comparait les identifiants bruts ; `opus-5-6`, `opus-5-6[1m]` et `opus-5-6-20261001` donnaient de faux changements. Corrigé : comparaison sans `[1m]` ni date, comme le mod.
- Important, medium (second avis 2) : test qui neutralisait `changements_modele` (REVIEW.md §5). Corrigé : valeurs en dur sur un projet sans cas. « Sorties inchangées » vérifié à part, contre les scripts de 450524e.
- Important, low (second avis 3) : un horodatage illisible sur l'événement de refus arrêtait la mesure. Corrigé : événement ignoré. Écarté pour les appels : `appels()` retire déjà les horodatages vides, et un horodatage d'appel illisible y échouait avant la story (Pre-existing, non corrigé).
- Important, medium (reviewer) : `version_anterieure` signalait à tort `mistral-large-4-0` (modèle Vibe par défaut), `claude-opus-4-0` et `mistral-medium-3-5`. Corrigé dans le script et le mod : `-0` et les clés sans numéro ne comptent pas.
- Nit, low (second avis 4) : `claude-sonnet-4-5` signalé au tarif de `claude-sonnet-4`. Corrigé : clé ajoutée (3 / 15 / 0,30 $, `geo_us: false`, mêmes valeurs), `tarifs.ts` et la copie Antigravity régénérés.
- Nit, low (second avis 5) : CHANGELOG trop affirmatif sur la bascule. Corrigé.
- Nit, low (reviewer) : noms de champs supposés. Corrigé : les deux écritures sont lues, champs absents tolérés, `model_fallback` (panne ou surcharge) jamais compté comme refus.
- Pre-existing, low (reviewer) : `test_mutant_au_dela_du_timeout_test_tue_sans_orphelin` est instable sur ce poste Windows (deux échecs puis un succès sur la branche, un succès sur 450524e). Ni le test ni `mutation_story.py` ne sont touchés par la story ; cause non établie. Non corrigé.
- Complexité : 0 constat.

### Passe 2 (2026-12-22, SHA revu e0cde49, CI absente)

CI absente : commits non poussés, à la demande de l'orchestrateur. Base à jour (0 commit de retard sur `origin/master`). Diff relu : `45e496d..e0cde49`.

- Nit, low (second avis 1, annoncé medium) : appel auxiliaire d'un autre modèle en fin de fil principal, fausse divergence. Rejeté : aucun cas dans les transcriptions locales (6 sessions principales et 38 sous-agents, 764 appels, un seul modèle par fil). Échantillon petit ; ignorer un dernier appel isolé cacherait une vraie bascule de fin de tour. Reporté ci-dessus.
- Nit, low (second avis 2) : un identifiant servi non reconnu remettait le compte des divergences à zéro. Corrigé : `modele_diverge` rend `None` (pas de décision), le compte ne change pas ; test ajouté.
- Nit, low (second avis 3) : `--modele claude-sonnet-5` servi par `claude-sonnet-5-6`, divergence. Rejeté : deux modèles distincts, chacun avec son entrée de tarif ; l'alias `sonnet` ne compare que la famille.
- Nit, low (second avis 4) : « nouvelle session au tour suivant » annoncée alors que `--max-sessions` ou `--max-tours` arrête le run. Corrigé : mention omise dans ce cas ; test complété.
- Pre-existing, low (second avis 5) : mythos sans paramètres d'impact. Hors périmètre, non corrigé.
- Complexité : 0 constat.
