# Aiguillage des petites stories sans cadrage (expérimental)

Une règle que l'orchestrateur applique avant `dev-story` : une petite story bien décrite dans `epics.md` part directement en développement, sans le cadrage BMAD. **Expérimental et optionnel** : les agents ne changent pas, et la règle ne vise que les projets BMAD dont les stories viennent d'un `epics.md`. Il n'y a pas de script : c'est l'orchestrateur qui décide.

## La règle

**`dev-story` direct** si toutes ces conditions sont réunies :
- la story touche au plus 3 fichiers source attendus (environ 200 lignes) ;
- son entrée dans `epics.md` a au moins deux critères d'acceptation Given/When/Then (ou « Étant donné / quand / alors ») ;
- elle nomme ce qui est à créer (module, fonction, commande, écran).

L'orchestrateur donne alors à `dev-story` :
- l'entrée de `epics.md` telle quelle ;
- le chemin des documents de planification utiles (architecture, story précédente), s'il y en a ;
- la consigne d'écrire ses tests à partir des critères.

Pas de fichier de spec de story, pas d'étape « clarifier » ni « planifier ».

**Cadrage BMAD comme aujourd'hui** dans tous les autres cas :
- entrée à un seul critère ou sans critère ;
- story transverse ou multi-couches ;
- plus de 3 fichiers ;
- story à risque (sécurité, licence, refonte d'interface) ;
- doute de l'orchestrateur.

`second-avis` puis `reviewer` restent inchangés dans les deux cas. Les étapes expérimentales (mutation guidée, `verif-front`) s'appliquent pareil, avec l'entrée de `epics.md` comme spec.

## Pourquoi

Deux tests de la [veille agents de code](https://github.com/Aliquanto3/veille-agents-code) :
- **[T13](https://github.com/Aliquanto3/veille-agents-code/tree/main/tests-pratiques/T13-story-legere)** (10 petites stories, 3 dépôts) : une voie de cadrage légère façon OpenSpec coûte 46 % de moins que le cadrage BMAD complet (étapes « clarifier » et « planifier » de `bmad-build`), mais réussit 10 points de moins aux tests cachés (IC [−19 ; −3]). Elle est écartée.
- **[T13 bis](https://github.com/Aliquanto3/veille-agents-code/tree/main/tests-pratiques/T13bis-sans-cadrage)** (22 petites stories, 4 dépôts publics, 84 runs, critère fixé avant les runs) : sans aucun cadrage, `dev-story` lancé sur l'entrée de `epics.md` réussit autant que le cadrage BMAD complet à 10 points près (−0,6 point, IC [−8,4 ; +7,4]), pour 73 % de moins (0,35 $ contre 1,32 $ par story, cadrage compris, avant revue). Retirer les critères de l'entrée ne change rien de mesurable (−1,4 point, IC [−8,9 ; +5,4]). Seul signal contraire, sur les 6 entrées brèves (moins de 1 200 caractères, souvent un seul critère, presque toutes d'un même dépôt) : le cadrage garde l'avantage, de 11,5 points sur toutes les données (IC [−23 ; −1], qui exclut 0) et de 8,0 points sur les seuls nouveaux runs, la lecture prévue au protocole (IC [−24 ; +8], au-dessus du seuil d'exclusion fixé à −10). La condition « au moins deux critères » est une précaution tirée de ce signal, pas une exigence démontrée : la strate est définie par la longueur de l'entrée, pas par le nombre de critères.

Gain attendu : environ 0,95 $ par petite story aiguillée.

## Limites

- Non-infériorité à 10 points seulement : sans cadrage, la réussite pourrait être jusqu'à 8 points plus basse sans que le banc le voie (borne basse −8,4). La démontrer à 5 points demanderait environ 90 stories.
- Le banc mesure la conformité aux tests cachés de l'implémentation d'origine, pas la qualité du code.
- Aucune entrée vraiment courte n'a été jouée : toutes les entrées avaient des critères, et le cadrage d'une story mal décrite n'a pas été mesuré.
- Les tests cachés discriminent peu (environ 52 % de réussite dans les deux bras).
- Quatre dépôts, d'un seul auteur.
- Le `reviewer` n'a pas été joué dans le banc.
- Dans le banc, `dev-story` recevait aussi l'interface publique imposée par les tests cachés. Dans la vraie chaîne, il écrit lui-même ses tests.

## Suivi

Dans le journal d'un run autonome, marquer la story aiguillée par le résultat de l'étape `dev` :

```
- 2026-10-25 10:00 · 3.2 · dev · lancé, sans cadrage · —
- 2026-10-25 10:25 · 3.2 · dev · fini, sans cadrage, 14 tests verts · abc1234
```

`avancement-run` compte ces lignes comme `lancé` et `fini` : la mention est libre, un test le garantit.

Après au moins 10 stories aiguillées, comparer avec les stories cadrées : constats Important du reviewer par story, passes de revue, reprises (`dev-story` relancé), coût par story (`mesurer-couts`).

**Stable** si les stories aiguillées n'ont pas plus de constats Important ni de reprises que les stories cadrées comparables. **Sinon**, retirer la règle ou la restreindre.

## Niveaux retouche et doc (expérimental, 0.40.0)

Les règles ci-dessus classent des *stories*. Beaucoup de changements n'en sont pas : correctif après revue, décision déjà prise à appliquer, constante, liste, réalignement de tests, réécriture de documentation. Avant de lancer quoi que ce soit, l'orchestrateur classe donc chaque *changement* :

| Niveau | Conditions (toutes réunies) | Chaîne | Tests |
|---|---|---|---|
| **Doc** | aucun fichier de code ni de test modifié | l'orchestrateur ou un sous-agent Sonnet écrit ; ni second avis ni revue | seulement les tests qui lisent ces documents (grep dans `tests/`) |
| **Retouche** | au plus ~30 lignes de code et 3 fichiers ; aucun module créé ; aucun contrat partagé changé (schéma, commande, format, événement) ; décision de fond déjà consignée (spec, revue ou arbitrage humain daté) | `dev-story` (Sonnet) → `second-avis` ; `reviewer` seulement si le second avis relève un constat medium ou high | tests ciblés et grep des textes modifiés |
| **Petite story** | règle de la section « La règle » | `dev-story` direct → `second-avis` → `reviewer` | tests ciblés |
| **Story moyenne ou à risque** | tous les autres cas | fiche, spec relue si à risque, chaîne complète | tests ciblés |

Garde-fous :
- un changement qui **relâche une garde** (sécurité, licence, publication) n'est une retouche que si la décision humaine est consignée avec sa date ; sinon, chaîne complète ;
- un changement dans un module importé partout (chargeur de configuration, registre, `conftest`) n'est jamais une retouche ;
- dans le doute, le niveau plus exigeant.

**Suite complète** : une fois par intégration dans la branche principale (ou par la CI de branche) et à mi-parcours d'un run, pas après chaque retouche quand la dernière suite complète de la branche est verte.

**Pourquoi** : sur LibrarianBench (2026-12-21), une licence ajoutée à une liste blanche après un arbitrage d'Anaël (une ligne de code, un drapeau de configuration, de la documentation) partait en chaîne complète : revue Opus et deux suites complètes de 15 minutes, pour un risque porté par la décision et non par le code. Gain estimé, non mesuré : une revue Opus par retouche (environ 0,30 à 0,80 $ selon le contexte) et 15 minutes de poste par suite évitée.

**Suivi** : journaliser l'étape `dev` avec la mention `retouche` (`- 2026-12-21 21:10 · 11.2 · dev · fini, retouche · abc1234`) ou `doc`. Après 10 retouches, compter les CI rouges à l'intégration et les reprises qui leur sont imputables. **Stable** si elles n'en ont pas plus que les petites stories ; **sinon**, restreindre les conditions ou retirer le niveau.

## Suivi du cadrage des stories moyennes

La voie légère (fiche d'environ 50 lignes et `REVIEW.md`) est le défaut des stories moyennes, multi-couches ou à risque. L'essai de décembre 2026 (`docs/spec-0.24.0.md`) ne prouve pas qu'elle vaut le cadrage BMAD : 2 réussites strictes sur 4 contre 4 sur 4, et `dev-story` n'y tournait pas sur le même modèle dans les deux bras. Ce suivi sert d'alerte en usage réel ; sans groupe témoin, il ne compare pas les deux voies.

- **Noter** : l'étape `dev` du journal porte le cadrage de la story, `sans cadrage`, `fiche` ou `BMAD` (`- 2026-12-23 10:00 · 4.2 · dev · lancé, fiche · —`). Hors run, l'écrire en tête de la section `## Revue` de la fiche.
- **Compter**, après 20 à 30 stories moyennes : stories avec au moins un constat Important, oublis entre couches (fichier, appelant ou test non réaligné), reprises de `dev-story`, coût par story (`mesurer-couts`).
- **Décider** : si au moins 3 stories sur 20 ont un oubli entre couches qui n'a été vu qu'après la fusion, revenir au cadrage BMAD pour les stories multi-couches. Sinon, garder la voie légère. Ce seuil est un choix de prudence, pas une mesure.
