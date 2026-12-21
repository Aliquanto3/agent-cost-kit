# Mod `suivi-run` : l'avancement du run, sans token

[← README](../README.md) · [avancement-run](avancement-run.md)

Le mod montre l'état d'un run autonome d'un coup d'œil, sans relancer `/agent-cost-kit:avancement-run`. Chaque relance coûte un tour d'orchestrateur (environ 0,05 $ sur Opus) et ajoute 2 à 4 k tokens au contexte. Le mod, lui, ne coûte rien : il n'appelle aucun modèle, ne fait aucun appel réseau et n'ajoute rien au prompt.

## Installation

```
/plugin install suivi-run@agent-cost-kit
```

Il faut aussi le kit (`/plugin install agent-cost-kit@agent-cost-kit`) : le mod lance son script `scripts/avancement_run.py`, en 0.27.0 ou plus récent. Comme `couts-session`, il exige les mods de code de Claude Code : `"CLAUDE_CODE_ENABLE_FUNCTION_HOOKS": "1"` dans le bloc `env` de `~/.claude/settings.json`, puis un redémarrage. Il faut aussi `uv` dans le `PATH`. Testé avec Claude Code 2.1.280 et 2.1.341.

Le mod n'agit que dans un projet qui a `_bmad-output/implementation-artifacts/run-autonome.md` et `sprint-status.yaml` à la racine, ou dans un worktree sur une branche `chore/etat-run…` qui les a, ou quand la variable `SUIVI_RUN_ETAT` désigne un dossier qui les a (voir « D'où viennent les chiffres »). Sans fichiers à la racine ni `SUIVI_RUN_ETAT`, il lance `git worktree list --porcelain` (5 s au plus) pour chercher ce worktree, au plus une fois toutes les 5 min tant qu'il n'en trouve pas ; si git échoue ou dépasse le délai, il reste inactif, sans message. Une fois actif, il lit le dossier d'état choisi par le script, qui peut être ce worktree : un premier run n'a donc rien à configurer. Sinon, il se tait et ne lance pas le script. Si ces fichiers disparaissent en cours de session, le panneau et la bande s'effacent.

## Ce qu'on voit

Déplié, un panneau `Run` à côté de la conversation :

```
▾ Run slm · 🟡 · 52 % · fin 04:40
Avancement
█████░░░░░ 52 % · 13 / 25 stories
2 en cours, 10 à faire
Fin estimée : 04:40 (03:50 – 06:10)
Météo : 🟡 vigilance
· story 2.4 reprise
Données du 2026-10-28 01:10
En cours
🛠️ 2.4 · dev en cours · 30 %
🧪 2.6★ · review finie · 90 %
À savoir
• 13 stories sur 25 sont livrées.
• Points d'attention : rien de bloquant.
Epics
✅ 1 · Socle · ██████ 100 %
🔄 2 · Banc · ██░░░░ 40 %
Orchestrateur
🤖 dev-story · sonnet-5-5 · 12 min · story 2.4
⏳ CI attendue depuis 3 min
🧠 contexte 42 % · ⏱ 🟢 5 h 63 % → 14:20 · 🟡 7 j 72 % → mar. 09:00 (épuisement ≈ 15:40) · 💰 1,50 $ (moteur)
```

Les quotas viennent du moteur : `5 h`, `7 j` et `plafond` (plafond de dépense d'une passerelle Claude, qui peut dépasser 100 %), chacun avec son heure de remise à zéro (`→ 14:20` le même jour, `→ mar. 09:00` sous 7 jours, `→ 28/12` au-delà ; pas de flèche si le moteur ne la donne pas, ni si elle est déjà passée). Le pourcentage est arrondi à l'unité inférieure. Rien n'est affiché hors abonnement (clé d'API, Bedrock, Vertex) ni avant la première réponse.

### Niveaux, projection d'épuisement et alerte

Chaque fenêtre porte un niveau : 🟢 sous 70 % et sans épuisement avant la remise, 🟡 à partir de 70 % ou si l'épuisement est estimé avant la remise, 🔴 à partir de 90 % ou si l'épuisement est estimé dans moins de 60 min (un `plafond` suit les mêmes seuils).

L'épuisement vient du rythme des 60 dernières minutes : le mod prend un échantillon par fenêtre et par minute (gardés 90 min, remis à zéro quand le pourcentage baisse ou que la remise change) et calcule le rythme seulement si les échantillons couvrent au moins 10 min et 1 point. Sans cela, ou si l'épuisement tombe après la remise, il n'y a pas de projection et le niveau suit le seul pourcentage. Sans remise connue, un épuisement estimé compte comme avant la remise.

Replié, la ligne gagne la pire fenêtre jaune ou rouge : `▸ Run slm · 🟡 · 52 % · fin 04:40 · ⏱ 7 j 92 %`.

Une notification part une fois par fenêtre, niveau et période de remise (`Quota 7 j à 91 %, épuisement estimé vers 15:40 (remise mar. 09:00)`). Un toast la remplace sous Claude Code 2.1.280.

### Fichier de quota pour l'orchestrateur

Le mod écrit `~/.claude/cost-kit/quota.json` (accueil : `USERPROFILE`, sinon `HOME`) quand une fenêtre bouge d'un point ou change de niveau, une fois par minute au plus, et au moins toutes les 5 min tant qu'une fenêtre est jaune ou rouge :

```json
{"version": 1, "maj": "2026-12-21T09:30:00.000Z", "fenetres": [{"genre": "seven_day", "pct": 91, "remise": "2026-12-22T08:00:00.000Z", "epuisement": null, "niveau": "rouge"}]}
```

Il ne contient ni identifiant de session, ni chemin, ni coût. Sans `$.fs.write` (Claude Code 2.1.280) ou sans accueil, rien n'est écrit. `$.fs` n'a pas de renommage : l'écriture n'est pas atomique (moins de 1 Kio, un seul `write`) ; un lecteur qui trouve un JSON illisible relit une fois après 2 s, puis tient le quota pour inconnu. L'orchestrateur du run le lit avant chaque story (`modeles/run-autonome.md`, règle « Quota »).

Officiel ou recalculé :

| Chiffre | Origine |
|---|---|
| 🧠 contexte | officiel (moteur) |
| ⏱ quotas et heure de remise | officiel (moteur) |
| 💰 (moteur) | officiel : le `cost.usd` du moteur |
| 💰 ≈, 📖, 🪶, 🌱 (dans `couts-session`) | recalculés par le kit, 🌱 estimé |

Quand une action vous attend (story bloquée, attente humaine, décision), une ligne s'ajoute au-dessus du prompt :

```
🔴 2.11 attend une décision : garder 2.11 dans le run ? · [voir]
```

Replié, le panneau est fermé. Il ne reste qu'une ligne au-dessus du prompt :

```
▸ Run slm · 🟡 · 52 % · fin 04:40 · ⚠ 1
```

`⚠ 1` compte les actions qui vous attendent.

## Replier et déplier

- Un clic sur l'en-tête `▾ Run …` replie : le panneau se ferme et la colonne est libre.
- Un clic sur la ligne `▸ Run …` déplie : le panneau rouvre.
- La touche `3` fait de même (`couts-session` utilise `1` et `2`). Hors plein écran, le clic n'est pas rapporté : la ligne rappelle `(touche 3)`.
- Fermer le panneau à la main compte comme un repli.
- `/suivi-run` ouvre ou déplie le panneau.

Le choix est gardé d'une session à l'autre. Au démarrage, le panneau s'ouvre seul s'il n'était pas replié.

## D'où viennent les chiffres

- **Avancement, météo, fin estimée, epics, à savoir** : la clé `synthese` de `avancement_run.py --json` (contrat ci-dessous). Le script reste la seule source de vérité : mêmes chiffres que `/agent-cost-kit:avancement-run`. Le mod le trouve dans l'installation la plus récente d'`agent-cost-kit` (`~/.claude/plugins/installed_plugins.json`, ou `CLAUDE_CONFIG_DIR`). La variable `SUIVI_RUN_SCRIPT` impose un autre chemin.
- **Dossier d'état** : le choix est fait par le script (source unique) : la racine du projet ou un worktree sur une branche `chore/etat-run…` (`git worktree list`), celui dont `run-autonome.md` est le plus récent, à condition qu'il ait aussi `sprint-status.yaml`. Le mod suit ce choix : il surveille aussi les deux fichiers du dossier renvoyé par le dernier lancement (`synthese.dossier_etat`) et affiche `état : <worktree> · HH:MM` dans l'en-tête quand ce n'est pas la racine. La variable `SUIVI_RUN_ETAT` (racine d'un projet ou d'un worktree, ou dossier `_bmad-output/implementation-artifacts`) impose le dossier : elle est passée au script comme `--etat`, et suffit à activer le mod si elle désigne un dossier qui a les deux fichiers, même sans fichiers à la racine. Sans elle, un worktree `chore/etat-run…` qui a les deux fichiers active aussi le mod (recherche git décrite plus haut). Le mod reste actif dès que la racine a les deux fichiers, comme avant, sans appel git.
- **Rafraîchissement** : toutes les 30 s, le mod regarde si le journal ou `sprint-status.yaml` a changé, et relance le script si oui. Il le relance aussi toutes les 5 min, car la fin estimée dépend de l'heure.
- **Orchestrateur** : en direct. Les sous-agents lancés dans la session (type, modèle, durée, story lue dans la description), les `gh run watch` (CI attendue) et `gh pr merge` (fusion) en cours. Le contexte, la limite des 5 h et le coût viennent de la session elle-même, sans frais.
- **Notifications** : une notification à chaque nouvelle action en attente, et une à la fin du run. Jamais deux fois la même tant qu'elle dure : une alerte close (action traitée, run suivant dans le même projet) est oubliée, et notifiée de nouveau si elle revient. Une question « décision pour Anaël » du journal est close par une ligne `décision` plus loin qui cite sa story (ou par toute ligne `décision` plus loin si elle n'en cite aucune), ou quand sa story est terminée. Sans notification possible (Claude Code 2.1.280), un toast la remplace.

Si le script échoue (introuvable, `uv` absent, délai de 30 s dépassé, JSON illisible, synthèse en erreur), une ligne `⚠` le dit dans le panneau et le mod réessaie au cycle suivant. La session n'est jamais gênée.

## Contrat avec le script

`avancement_run.py <projet> --json` ajoute deux clés au JSON, sans toucher aux autres ni au rapport Markdown :

- `synthese` : `projet`, `maintenant`, `pct` (arrondi comme le rapport), `faites`, `total`, `en_cours`, `a_faire`, `reste`, `meteo` (`emoji`, `mot`, `raisons`), `fin` (`centrale`, `optimiste`, `pessimiste`, au format `AAAA-MM-JJ HH:MM`, ou `null`), `fin_texte` (`04:40 (03:50 – 06:10)`, `20/10 04:40 (…)` un autre jour, `terminé`, `terminé, suivi incomplet` ou `indisponible`), `puces` (celles du rapport), `epics` (`id` entier, `-1` pour les stories hors epics, affiché `—`), `actives` (stories en cours) et `a_agir` (bloquées, attentes humaines, décisions ouvertes), puis, depuis la 0.31.0, `dossier_etat` (dossier d'état lu, chemin absolu à slashes), `etat_modifie` (`AAAA-MM-JJ HH:MM`, date de modification de `run-autonome.md`) et `etat_ailleurs` (nom du worktree d'état, `null` si c'est la racine). `dossier_etat` et `etat_modifie` sont aussi au niveau racine du JSON. Un script plus ancien, sans ces clés, ne casse rien : le mod n'affiche alors pas de dossier. Si la synthèse échoue, elle vaut `{"erreur": "<message>"}` et le reste du JSON est intact.
- `decisions_ouvertes` : les lignes « décision pour Anaël » sans réponse, `[{id, texte}]` (`id` : la story de la colonne, sinon l'identifiant cité dans le texte, sinon `run`).

Les tests du mod lisent une sortie réelle du script sur `tests/fixtures/avancement` (`plugins/suivi-run/tests/sortie-avancement.ts`). `tests/test_avancement_synthese.py` échoue si elle n'est plus à jour ; `MAJ_SORTIE_SUIVI_RUN=1` la régénère.

## Limites

- Le panneau ouvert seul au démarrage attend un terminal d'au moins 144 colonnes (110 une fois que vous l'avez ouvert vous-même). En attendant, la ligne repliée le remplace au-dessus du prompt ; ouvert par un clic sur elle ou par `/suivi-run`, il s'affiche à toute largeur.
- Les sous-agents et la CI ne sont vus que dans la session où le mod tourne.
- Rien n'est bloqué ni réécrit : le mod observe seulement. Des garde-fous (refus ou réécriture d'outils) sont prévus en 0.2.
