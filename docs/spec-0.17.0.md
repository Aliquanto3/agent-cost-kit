---
title: "agent-cost-kit 0.17.0 : mod suivi-run, l'avancement du run à 0 token"
status: review
date: 2026-10-28
source: "plan approuvé par Anaël (concurrent-hatching-bachman.md) ; exigence : replier la majeure partie du mod en un clic et la redéplier en un clic"
---

# agent-cost-kit 0.17.0 : mod `suivi-run`

Une story, branche `feat/0.17-suivi-run`. Voir l'état d'un run autonome sans relancer `/agent-cost-kit:avancement-run` (un tour d'orchestrateur, environ 0,05 $ sur Opus, 2 à 4 k tokens de contexte par relance). Le mod observe et affiche ; toute la logique d'avancement reste dans `scripts/avancement_run.py`.

## Livrables

### 1. `scripts/avancement_run.py` : clé `synthese`

`synthese(a)` (appuyée sur `agregat`, `statut_epic`, `emoji_story`, `puces`, `court`, `fmt_t`) est ajoutée sous `"synthese"` de la sortie `--json` ; le reste du JSON ne change pas. Contrat :

```
{ projet, maintenant, pct, faites, total, en_cours, a_faire, reste,
  meteo: {emoji, mot, raisons[]},
  fin: {centrale, optimiste, pessimiste} | null, fin_texte,   # « 04:40 (03:50 – 06:10) » / « terminé » / « indisponible »
  puces: [str],
  epics: [{id, nom, pct, faites, en_cours, a_faire, statut}],
  actives: [{id, pivot, etape, pct, emoji}],
  a_agir: [{id, motif}] }                                    # bloquée, attend Anaël, attend une décision : …
```

`reste` s'ajoute au contrat du plan : le mod en a besoin pour la notification de fin. `fin_texte` met la date (`20/10 04:40`) quand l'heure tombe un autre jour. Une décision du journal (« décision pour Anaël ») prend l'identifiant de story cité dans son texte, sinon `run`.

### 2. Plugin `plugins/suivi-run/` 0.1.0

Sur le modèle de `couts-session` : `register.tsx` (hooks et `$`), `rendu.ts` (fonctions pures), variables de module, `$.store` (`replie`, `notifiees`), `$.ui.invalidate('ui.render')` hors rendu, enveloppe `sansEchec`.

- Données : script trouvé par `SUIVI_RUN_SCRIPT`, sinon `installed_plugins.json` (entrée `agent-cost-kit@agent-cost-kit` au `lastUpdated` le plus récent) ; `$.process.run(['uv','run','--no-project','python',script,root,'--json'], {timeoutMs: 30000})` ; relance si un `mtimeMs` change (contrôle toutes les 30 s) et au moins toutes les 5 min.
- Direct : `agent.spawn` / `turn.complete` / `$.agent.list` pour les sous-agents (story tirée de la description) ; `tool.call` Bash avec `gh run watch` ou `gh pr merge` ; `$.session.usage()` au rendu.
- Déplié : panneau `suivi-run` (`$.ui.open`), en-tête cliquable `▾ Run …`, sections avancement, en cours, à savoir, epics, orchestrateur. Bande seulement si `a_agir` n'est pas vide (`[voir]` donne le clavier au panneau).
- Replié : `$.ui.close`, une ligne `▸ Run …· ⚠ n` dans la bande ; un clic rouvre. Touche `3` sur les deux boutons. Fermeture à la main (`ui.close`, origine `person`) = repli.
- Ouverture auto au `session.start` si le run existe et que la préférence n'est pas « replié » ; commande `/suivi-run`.
- `$.ui.notify` à chaque nouvel élément de `a_agir` et à la fin du run, sans redite ; repli sur `$.ui.toast` si `notify` échoue ou manque.

### 3. Intégration

Kit en 0.17.0, entrée `suivi-run` dans `marketplace.json`, `CHANGELOG.md`, `docs/suivi-run.md`, liens depuis le README et `docs/avancement-run.md`. `plugins.yml` boucle déjà sur `plugins/*/`.

## Tests

- `tests/test_avancement_run.py` : clés de la synthèse, cohérence avec `rapport()` (pourcentage, météo, puces, fin), epics, actives, `a_agir` (bloquée, attente humaine, décision avec et sans identifiant), run terminé, fin indisponible, `heure_courte`.
- `plugins/suivi-run/tests/` : rendu replié et déplié, bascule persistée dans les deux sens, préférence relue au démarrage, bande vide sans action en attente, `[voir]`, identifiant de story, script le plus récent, notification non répétée, fin du run, relance sur changement ou après 5 min, erreur du script affichée, sous-agent en cours puis fini, projet sans run, `/suivi-run`.

## Écarts et constats

- Claude Code 2.1.280 (version de la CI) n'a pas `ui.notify` : le mod se replie sur un toast, et le test n'accroche `ui.notify` que si `$.ui.notify` existe (le nom littéral empêche le fichier de charger en 2.1.280). `ui.open`, `ui.close`, `process.run`, `fs.stat`, `command.register` et `agent.spawn` y existent (tests verts sous 2.1.280 et 2.1.312).
- Le kit de test ne sait pas fermer un panneau « à la main » (`$.ui.close` absent du `$` de test) : le repli par la marque de fermeture se vérifie en session réelle.

## Reports

- Garde-fous (refus et réécriture d'outils) : 0.2 du mod.
- Vérification en session réelle par Anaël (`claude --plugin-dir <dépôt>/plugins/suivi-run` dans un projet avec un run) : placement du panneau, clic, touche `3`, notification.
