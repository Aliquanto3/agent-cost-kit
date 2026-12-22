## Coût de développement (agent-cost-kit)
Réduire au minimum le coût de développement avec Claude Code, sans baisser la qualité du code :
- La session principale orchestre, elle code peu. Chaîne par story : `agent-cost-kit:dev-story` (Sonnet) → `agent-cost-kit:second-avis` (Haiku) → `agent-cost-kit:reviewer` (Opus, avec la liste du second avis) → intégration. Attendre le rapport de chaque agent avant l'étape suivante (en session interactive ou dans l'app, les agents partent toujours en arrière-plan : la notification de fin fait foi). Une passe de revue par défaut, relancée seulement après correction d'un constat Important (medium ou high réel), 3 passes au plus. Ne jamais sauter le second avis (2 centimes, il trouve l'essentiel des défauts graves), sauf changement de niveau doc.
- Classer chaque changement avant de lancer un agent, avec ou sans BMAD ; dans le doute, le niveau plus exigeant (`docs/aiguillage-stories.md` du kit) :
  - documentation seule → ni second avis ni revue ;
  - retouche (au plus ~30 lignes et 3 fichiers, ni module créé ni contrat partagé changé, décision déjà consignée, datée si elle relâche une garde) → `dev-story` → `second-avis`, `reviewer` seulement sur constat medium ou high ;
  - petit besoin clair (au plus 3 fichiers), ni à risque ni transverse → `dev-story` direct, sans fiche ni cadrage BMAD, puis `second-avis` et `reviewer`. Story BMAD : seulement si son entrée d'`epics.md` a au moins deux critères Given/When/Then et nomme ce qui est à créer (règle expérimentale) ;
  - besoin moyen, à risque ou multi-couches → courte fiche (~50 lignes) et `REVIEW.md` du dépôt (modèle `modeles/REVIEW.md` du kit), puis la chaîne complète ; à risque (sécurité, licence, refonte d'interface), faire relire la spec avant le code ;
  - démarrage, besoin flou ou mise en place de `REVIEW.md` → `/agent-cost-kit:orienter` ; doc à vérifier contre le code (avant release, reprise de projet) → `/agent-cost-kit:audit-derive`.
- Étapes optionnelles et expérimentales après `dev-story` : mutation guidée si la story crée ou réécrit un fichier source, jamais en porte de CI (`docs/mutation-guidee.md` du kit) ; vérification dans le navigateur si elle change un écran et que `verif-front` est installé, correction seulement sur un FAIL de la spec (`docs/verif-front.md` du kit).
- Pas d'imbrication : un sous-agent ne lance pas de sous-agent. Pas de workflow multi-agents sans demande explicite.
- Recherches et résumés de logs : `agent-cost-kit:lookup` (Haiku) plutôt que lire soi-même de gros fichiers. Projet Python avec le plugin `pyright-lsp` : navigation par symbole (outil LSP) plutôt que recherche textuelle.
- Effort `medium` par défaut ; monter l'effort avant de changer de modèle ; `high` quand `medium` cale, ou pour les cas de bord que les tests n'attrapent pas.
- Contexte court : lire des extraits ciblés, tests ciblés pendant le travail, pas de relecture d'un fichier qu'on vient d'éditer. Suite complète à mi-parcours (après 3 ou 4 fusions) et à la fin, pas après chaque retouche si la dernière suite de la branche est verte : les défauts croisés entre stories n'apparaissent qu'à la suite. En run parallèle, c'est la CI de branche qui la joue, pas le poste.
- Garder `CLAUDE.md` et `MEMORY.md` courts : ils sont relus à chaque appel. L'historique des lots terminés va dans un `archive/` non indexé.
- Couper la session principale entre le cadrage (spec, UX, plan, liste des stories) et l'exécution, puis avant la recette : `/rename`, `/clear`, reprise depuis ces fichiers. Proposer aussi `/clear` entre deux tâches sans lien : `/clear` ne coûte rien, `/compact` relit tout le contexte ; s'il faut compacter, dire quoi garder et quoi jeter (« `/compact` garde la refonte auth, jette le débogage des tests »). Piste sans issue : `/rewind` (double Échap) avant elle plutôt que d'empiler des corrections, qui restent dans le contexte et se relisent à chaque tour.
- PR empilées : recibler chaque PR fille sur la branche principale (`gh pr edit <n> --base main`) avant de fusionner sa base avec `--delete-branch`, sinon GitHub ferme les PR filles.
- Prompt de dev-story : objectif, contraintes (ce qui ne bouge pas, contrats à tenir) et critères d'acceptation dès le premier message ; nommer les tests et E2E à réaligner quand la story change une structure partagée (barre commune, liste d'outils, schéma d'événement). Documentation d'une story : en parallèle de sa revue, d'après la spec, réalignée après fusion.
- Après chaque fusion, vérifier la branche principale (`git log -1`) avant de lancer des tests dessus.
- Sorties de tests et de logs courtes (`pytest -q --tb=short`, filtrer les erreurs) ; préférer une CLI (`gh`, `git`) à un serveur MCP. Script `claude -p` qui n'a besoin ni des hooks, ni des plugins, ni de `CLAUDE.md` : `--bare` (auth par `ANTHROPIC_API_KEY` seulement), jamais pour un banc qui doit reproduire l'usage réel.
- Tâche complexe ou ambiguë : plan d'abord, validé avant d'écrire du code, pour éviter les reprises.
- Pas de fast mode (`/fast`, facturé en premium) sans demande.
- Ne pas poser `subagentPromptCacheTtl: "1h"` sans mesure (`/agent-cost-kit:mesurer-couts`) montrant au moins une expiration par agent.
- Signaler spontanément toute piste d'économie repérée (réglage, contexte fixe, enchaînement), avec le gain estimé.

### Runs autonomes (Windows, agents en parallèle)
Partir du modèle `modeles/run-autonome.md` du kit : ses règles (CI de branche comme suite complète, `gh run watch --interval 60`, état hors des PR de story, `file_prs.py`, `MERGED` vérifié, vagues par fichiers touchés, worktrees, arrêts, réveil, rebase, E2E, récapitulatif) s'appliquent ; copié dans l'état du run, il est relu à chaque reprise.

### Premier passage dans un projet
Si `.claude/cost-kit/` est absent du dépôt, proposer en une fois, avant le premier développement :
1. `/cost-kit-install` (contrôle rapide adapté, commandes de lint et de test dans `CLAUDE.md`) ;
2. si le projet a déjà un historique Claude Code, une mesure de départ (`/agent-cost-kit:mesurer-couts`), consignée en mémoire du projet ;
3. un `CLAUDE.md` court (moins de 200 lignes) ; le détail des workflows va dans des skills.
