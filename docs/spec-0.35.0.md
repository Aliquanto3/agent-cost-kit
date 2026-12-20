---
title: "0.35.0 — contexte fixe, comparaison de sessions, vitrine"
status: validated
date: 2026-12-20
source: "Comparaison avec splunk/token-meter (commit e236a31, 2026-12-19), session du 2026-12-20"
---

# 0.35.0 — contexte fixe, comparaison de sessions, vitrine

token-meter (Splunk by Cisco, MIT, 180 étoiles) mesure la consommation des agents de code sans rien changer à la façon de travailler. Le kit fait l'inverse : il change la méthode et mesure pour la valider. La comparaison a fait ressortir trois choses que token-meter fait mieux et que le kit peut reprendre à peu de frais : montrer ce que coûte le contexte chargé à chaque appel, comparer deux sessions côte à côte, et se faire connaître. Ce lot les reprend sans copier son tableau de bord, qui est un logiciel à part entière.

## Ce que les transcriptions permettent (vérifié le 2026-12-20)

Sur les 400 transcriptions les plus récentes du poste (Claude Code 2.1.345 à 2.1.353), chaque session et chaque sous-agent enregistre des entrées `type: "attachment"` :

| `attachment.type` | Contenu utile | Présence |
|---|---|---|
| `prompt_snapshot` | `systemPrompt` (texte complet), `leadingTools` (noms seulement) | 66/67 sessions, 333/333 sous-agents |
| `instructions` | `files` : les `CLAUDE.md` et consignes chargés | 40/67, 321/333 |
| `skill_listing` | `names`, `content` (la liste vue par le modèle) | 38/67, 27/333 |
| `deferred_tools_delta` | `addedNames` des outils différés (`mcp__<serveur>__<outil>`) | 38/67, 27/333 |
| `mcp_instructions_delta` | `addedNames` (serveurs), `addedServerInstructions` | idem |

Ce qui manque : **les schémas JSON des outils**. On connaît leurs noms, pas leur poids. token-meter lit les mêmes entrées pour Claude Code (`_loaded_capabilities` dans `runtimes/claude.py`) : il liste les skills et serveurs chargés, et ne calcule la taille des définitions que lorsqu'un catalogue de schémas est disponible. Les transcriptions plus anciennes n'ont rien de tout cela : la mesure y est « indisponible », jamais zéro.

## Story 1 — Contexte fixe et capacités inutilisées

Fichiers : `scripts/contexte_fixe.py` (nouveau), `tests/test_contexte_fixe.py` et ses fixtures (nouveaux), `scripts/mesurer_couts.py` (extraction d'un tarif par appel, sans changer son comportement), `docs/mesurer-couts.md` (nouvelle section), `commands/mesurer-couts.md` et `sources/vibe/skills/mesurer-couts.md` (une ligne qui renvoie au script), puis copies Antigravity et Vibe régénérées par `scripts/generer_cibles.py` (la CI lance `--verifier`). Dans `commands/mesurer-couts.md`, ne pas toucher la ligne `scripts/mesurer_couts.py" … $ARGUMENTS` : le générateur la cherche par motif et s'arrête en erreur s'il ne la trouve plus.

But : dire, par agent et sur une période, combien de tokens sont relus à chaque appel avant tout travail, d'où ils viennent, et ce qu'on gagnerait à couper ce qui ne sert pas.

- Entrée : `--projet`, `--racine`, `--session` comme `mesurer_couts.py` ; `--jours N` (défaut 30) ; sortie Markdown et JSON dans `mesures-couts/`. Le script importe `appels`, `dedoublonner` et `prix` de `mesurer_couts.py` (le module ne s'exécute pas à l'import : `main` est protégé par `__main__`). `couts()` ne rend que des totaux : on en extrait une fonction `tarif_appel(appel)` qui rend les prix effectifs d'un appel (entrée, sortie, lecture, écriture 5 min et 1 h, avec long contexte et facteur US), que `couts()` et le nouveau script utilisent tous les deux. Les tests existants de `mesurer_couts.py` restent verts sans changement.
- **Contexte fixe par source** : prompt système (`prompt_snapshot`), `CLAUDE.md` et consignes (`instructions`), liste des skills, consignes des serveurs MCP, liste des noms d'outils différés. `deferred_tools_delta`, `mcp_instructions_delta` et `skill_listing` arrivent par **ajouts et retraits** au fil de la session : on tient un état cumulé, et chaque appel a sa propre part fixe, celle de l'état au moment de l'appel. Le **reste** = taille exacte du prompt du premier appel (entrée + lecture + écriture de cache) moins la somme des parties mesurées. Il couvre les schémas d'outils, la consigne de l'agent et ce qui n'est pas enregistré, et s'affiche « estimé ».
- **Conversion caractères → tokens** : on calibre par différence. Quand un attachement connu (`skill_listing`, `deferred_tools_delta`) arrive seul entre deux appels consécutifs, la hausse exacte de la taille du prompt donne ses tokens. La story consigne dans la doc le ratio obtenu sur au moins 5 cas, avec sa date. Sans cas de calibration dans la période, chaque partie s'affiche en fourchette, de 2,2 à 4,0 caractères par token (décision du run du 2026-12-20 : 2,4 mesuré sur 30 cas, surtout des listes de skills en français ; le prompt système anglais est plus proche de 3,5 à 4 ; d'abord 3,0 à 4,0). Le ratio de 2,2 de `--car-par-token` vaut pour la sortie, pas pour ce texte. Si le bas de la fourchette du reste est négatif, on affiche « ≤ » sa borne haute, jamais un nombre négatif.
- **Coût du contexte fixe** : pour chaque appel, la part fixe de cet appel est payée au prix d'écriture si l'appel a réécrit le cache sur elle, c'est-à-dire si son écriture de cache (5 min et 1 h) est au moins égale à la part fixe ; sinon au prix de lecture. La durée d'écriture se lit dans l'appel : 1 h si `ecrit_1h > 0`, 5 min sinon. On utilise les prix de `tarif_appel`, donc les tarifs sans prix d'écriture distinct (Mistral, GLM) sont traités comme dans `mesurer_couts.py`. Le seuil de 20 k (`SEUIL_REECRITURE`) qui sert à compter les expirations ne s'applique pas ici : une compaction ou une petite part fixe réécrite compte aussi.
- **Capacités inutilisées** : un skill listé jamais invoqué ; un serveur MCP chargé dont aucun outil n'a été appelé. La recherche d'usage couvre la session **et tous ses sous-agents**, car un skill listé dans la session mère peut être appelé par un sous-agent. Invoqué = un `tool_use` `Skill` avec ce nom, ou une commande `/nom` tapée. Un appel d'outil est rattaché à son serveur par la liste des serveurs connus (`mcp_instructions_delta`, préfixes de `deferred_tools_delta`), pas en coupant sur `__` (un nom de serveur peut contenir `__`). Pour chaque capacité : son poids mesuré (sa ligne dans la liste des skills, son bloc de consignes et ses noms d'outils), le nombre de sessions où elle était chargée, et le gain estimé sur 30 jours avec la formule ci-dessus.
- Le rapport dit « aucun usage observé », jamais « inutile », et classe au plus 10 candidats par gain estimé. Il ne modifie aucun réglage.

Critères :
- Étant donné une fixture de session avec `prompt_snapshot`, `instructions`, `skill_listing` (3 skills : 1 invoqué par la session, 1 invoqué seulement par un sous-agent) et `deferred_tools_delta` (2 serveurs MCP dont 1 appelé), quand on lance le script, alors le rapport donne le poids de chaque source et un reste estimé positif, et cite comme inutilisés exactement le skill et le serveur jamais appelés.
- Étant donné une transcription sans aucune entrée `attachment`, alors chaque source vaut « indisponible » dans le Markdown et `null` dans le JSON, et le script sort avec le code 0.
- Étant donné une session Sonnet de 10 appels, avec une part fixe de 12 000 tokens, où l'appel 1 et l'appel 6 écrivent en cache 5 min au moins 12 000 tokens et les 8 autres n'écrivent rien sur la part fixe, alors le coût du contexte fixe vaut 8 lectures plus 2 écritures 5 min de 12 000 tokens au tarif de `tarif_appel` (test chiffré à la main ; le seuil de 20 k ne joue pas).
- Étant donné un `deferred_tools_delta` qui ajoute un serveur au 4e appel, alors les appels 1 à 3 n'ont pas sa part dans leur contexte fixe, et les appels 4 et suivants l'ont.
- Étant donné un serveur nommé `mon__serveur` dont l'outil `mcp__mon__serveur__lire` est appelé, alors ce serveur n'est pas cité comme inutilisé.

## Story 2 — Comparer des sessions côte à côte

Fichiers : `scripts/comparer_sessions.py` (nouveau), `tests/test_comparer_sessions.py` et ses fixtures (nouveaux), `docs/mesurer-couts.md` (section voisine de celle de la story 1). Après la story 1 : même section de doc, et même façon d'importer `mesurer_couts.py`.

But : remplacer les comparaisons faites à la main dans les bancs. On met deux à quatre sessions côte à côte (même consigne sur deux modèles, kit contre sans kit) et on voit d'où vient l'écart.

- Entrée : 2 à 4 préfixes de session (`--session`), `--projet`, `--racine` ; sous-agents inclus par défaut ; sortie Markdown et JSON.
- Par session : modèles, nombre d'appels, pic de contexte, indicateur « pic × appels » (en millions), tokens et coût par type (entrée, écriture 5 min, écriture 1 h, lecture, sortie), durée active, nombre et coût des sous-agents, outils les plus appelés.
- Verdict : la moins chère et la plus rapide, puis l'écart de coût entre la moins chère et chacune des autres, **décomposé par type de token** (le type qui explique le plus d'écart vient en premier).
- Une ligne fixe en bas : « Compare l'effort, pas la qualité : pour la qualité, voir les bancs (`bancs/README.md`). »
- Claude Code seulement dans ce lot.

Critères :
- Étant donné deux fixtures de sessions identiques sauf le modèle (Haiku et Opus), quand on les compare, alors Haiku sort la moins chère et l'écart décomposé par type retombe sur l'écart total à 0,01 $ près.
- Étant donné trois préfixes dont un ne correspond à aucune session, alors le script nomme le préfixe inconnu et compare les deux autres (code 0).
- Étant donné deux préfixes dont un inconnu, alors le script nomme le préfixe inconnu, ne compare rien et sort avec le code 2.
- Étant donné une session avec deux sous-agents, alors leur coût est compté dans la session et détaillé dans une sous-ligne.

## Story 3 — Vitrine (arbitrages A1 à A3 tranchés le 2026-12-20)

Fichiers : `README.md` (réécrit en anglais), `README.fr.md` (nouveau : le README français actuel, mis à jour), `site/index.html`, `site/llms.txt`, `site/robots.txt`, `site/sitemap.xml` (nouveaux), `.github/workflows/pages.yml` (nouveau). Elle passe en dernier, pour citer les stories 1 et 2. Les mots-clés (A3) sont déjà posés.

- **README** : en anglais, avec un lien « Version française » vers `README.fr.md` en première ligne de chacun des deux, qui se renvoient l'un à l'autre. Les docs détaillées restent en français ; le README anglais le dit et donne les liens.
- **Site** : une page unique en anglais, autonome (CSS intégré, sans police ni script externe), qui reprend l'accroche, les cinq règles et l'installation, avec des liens vers le dépôt. `llms.txt` résume le kit pour les assistants, `sitemap.xml` et `robots.txt` pour les moteurs. On ne publie que `site/`, par le workflow `pages.yml` (`actions/upload-pages-artifact` puis `actions/deploy-pages`, versions épinglées par SHA, déclenché sur `master` quand `site/**` change, plus un lancement manuel). On ne sert pas `docs/` par Pages : les docs françaises seraient converties en pages web en vrac.
- **Activation de Pages** : action visible, faite après la fusion de la story, avec l'accord d'Anaël au moment de le faire (`gh api -X POST repos/Aliquanto3/agent-cost-kit/pages -f build_type=workflow`), puis l'adresse du site posée comme page d'accueil du dépôt (`gh repo edit --homepage`). Rien n'est publié avant.

- En tête du README, une accroche chiffrée faite des mesures du kit, chacune liée à sa source dans `docs/mesures.md` : 4 à 5 fois moins cher ; story médiane d'une nuit de 5 stories passée de 16,57 $ à environ 4 $ orchestration comprise (2,36 $ hors orchestration) ; un agent qui relance des agents pèse 36 à 47 % d'une story ; un cache de sous-agent à 1 h coûte 28 à 30 % de plus.
- Une capture de la bande `couts-session` (le `docs/demo.svg` existant convient), plus la sortie de la story 2 sur un exemple réel.
- Sur le site, les cinq règles : pour chaque règle, le chiffre, ce qu'il faut faire, et comment le vérifier avec le kit. Le modèle est l'article « Five levers » de token-meter, sans en copier le texte.

Critères :
- Étant donné `site/index.html`, quand on l'ouvre sans réseau, alors la page s'affiche entière (aucune ressource externe chargée) et chacun de ses chiffres se retrouve dans le README.
- Étant donné `pages.yml`, alors il ne publie que `site/` et chaque action est épinglée par un SHA de 40 caractères.
- Étant donné le README livré, chaque chiffre de l'accroche renvoie à une ligne de `docs/mesures.md` ou `docs/genese.md` qui le contient.
- Étant donné le README livré, quand on lance `claude plugin validate . --strict`, alors la validation passe.
- Étant donné les liens relatifs des README FR et EN et de la page des cinq règles, quand le reviewer vérifie que chaque cible existe (vérification ponctuelle consignée dans la revue, pas une porte de CI), alors aucun lien n'est cassé.

## Story 4 — Fiche d'essai token-meter

Fichiers : `docs/experimental.md` (nouvelle fiche, au format des autres).

Contenu de la fiche, rubrique par rubrique (les faits sur token-meter sont relevés le 2026-12-20 et la fiche le dit) :

- **Dépôt** : `splunk/token-meter`, commit `e236a3159399545841f245e916596556063cec35`, licence MIT.
- **Problème visé** : savoir si son tableau de bord, en continu, révèle des dérives que `mesurer-couts` et `couts-session` ne montrent pas (outils inutilisés, coût par branche, recadrages).
- **Quand** : une semaine d'usage normal, sans run autonome en cours. Demande Anaël : installer et regarder le tableau de bord. Réserves : installation Windows en bêta ; démarrage automatique et mises à jour automatiques, à couper pour garder la version épinglée ; serveur local sur le port 8722 ; « Work insights » exige Ollama, environ 10 Go de mémoire et macOS, donc hors essai. C'est une application à part, installée dans son propre dossier : le contrôle 5 s'applique à ses skills et à son serveur MCP, qu'on n'installe pas dans `~/.claude/` (bouton « Token Meter skills » laissé de côté, connexion MCP au niveau projet seulement si l'essai en a besoin).
- **Protocole** : les cinq contrôles de la règle d'essai ; installation sans compagnon (`-BackendOnly`) ; une semaine d'usage ; puis comparer ses constats avec ceux de `mesurer-couts` et de la story 1 sur la même période ; désinstallation par son script si le verdict n'est pas favorable.
- **Observer** : dérives qu'il montre et que le kit ne montre pas, écart entre ses coûts et ceux de `mesurer-couts` sur les mêmes sessions, charge du poste.
- **Sortie** : garder à côté du kit s'il révèle au moins une dérive chiffrée que le kit ne voit pas ; écarter sinon.
- **Veille** : comparaison du 2026-12-20 (cette spec), pas encore passé par la veille.

Critère : étant donné la fiche, alors elle a exactement les rubriques de ses voisines (Dépôt, Problème visé, Quand, Protocole, Observer, Sortie, Veille), un commit épinglé de 40 caractères et sa date de relevé.

## Arbitrages d'Anaël (2026-12-20)

- **A1 — Langue du README : option A.** README en anglais, version française dans `README.fr.md`, docs détaillées en français comme aujourd'hui.
- **A2 — Page « cinq règles » : option B.** Un site GitHub Pages en plus (page unique, `llms.txt`, plan du site), publié depuis `site/` seulement ; activation de Pages confirmée par Anaël au moment de le faire.
- **A3 — Mots-clés GitHub : accepté.** `token-usage`, `cost-tracking`, `token-optimization`, `ai-coding-agents`, `anthropic` ajoutés le 2026-12-20, ceux d'avant gardés.

## Hors lot

- Le tableau de bord continu, la barre de menus, les budgets avec alertes, les remises négociées, les quotas des fournisseurs : c'est le terrain de token-meter, à voir après l'essai de la story 4.
- La classification du travail par un modèle local (types de travail, recadrages).
- Le coût par branche Git ou par ligne poussée.
- La comparaison et le contexte fixe pour Vibe, Antigravity, Codex et OpenCode.
- Mesurer les schémas d'outils directement : les transcriptions ne les contiennent pas.

## Versions et chaîne

- agent-cost-kit 0.35.0 : `.claude-plugin/plugin.json`, `CHANGELOG.md`, README FR et EN (tableau « Ce que vous obtenez »), comme l'exige `REVIEW.md` ; tag et release GitHub à la fin du lot (projet `ai-portfolio`). Le kit publié est en 0.31.1 : les numéros 0.32 à 0.34 sont pris par les specs des bancs Vibe et du pilote multi-harnais, qui n'ont pas encore de version publiée. Ce lot garde 0.35.0 pour ne pas leur prendre leur numéro, et l'entrée du `CHANGELOG.md` le dit.
- Stories 1 et 2 : nouveau script, tests, doc, commande, donc plus de trois fichiers. Fiche courte (celle-ci) puis `dev-story` (Sonnet), `second-avis`, `reviewer` (Opus).
- Story 4 : documentation seulement. `dev-story` (Sonnet), `second-avis`, `reviewer` en Sonnet (story mécanique).
- Story 3 : documentation, site et un workflow de publication. `dev-story` (Sonnet), `second-avis`, `reviewer` en Opus (le workflow publie sur le web).
- Vagues par fichiers touchés : V0 = 1 · 4 ; V1 = 2 (même doc et même `tarif_appel` que la 1) ; V2 = 3 (cite 1 et 2). Dépendances : 2 ← 1 ; 3 ← 1, 2.

## Revue de la spec

### Passe 1 (2026-12-20, `second-avis` Haiku, base `1db0873`)

Rien de bloquant ; 10 constats moyens et 3 faibles, vérifiés dans le code et repris : chiffre « 2,36 $ » cité sans préciser qu'il exclut l'orchestration (`genese.md:23`) ; attachements reçus par ajouts et retraits, pas en une seule fois ; formule de coût sans tarif complet par appel (long contexte, facteur US, écriture absente chez Mistral) ; seuil de 20 k des expirations inadapté et `couts()` qui ne rend que des totaux ; calibration circulaire ; usage cherché aussi dans les sous-agents ; découpe des noms MCP ; critères chiffrés précisés ; gabarit Vibe de `mesurer-couts` et ligne lue par le générateur ; fichiers de version exigés par `REVIEW.md` ; vérification des liens sortie de la CI ; rubriques de la fiche d'essai.
- Devis : 1,2 à 2,4 $ par story mesurés avec le kit, soit 5 à 10 $ pour le lot, plus environ 0,50 $ pour la calibration de la story 1.
