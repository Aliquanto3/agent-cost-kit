## Coût de développement (agent-cost-kit, Mistral Vibe)
Réduire au minimum le coût de développement avec Mistral Vibe, sans baisser la qualité du code :
- La session principale orchestre, elle code peu. Par story : `dev-story` → `second-avis` → `reviewer` (avec la liste du second avis) → intégration, agents du plugin `agent-cost-kit`, spawn par `agents.spawn` avec le `config_name`. Le spawn rend la main immédiatement : attends explicitement le rapport de chaque sous-agent (essayé en 0.28.0 : le rapport n'arrive qu'après une attente ; sans elle, l'orchestrateur avance sans le retour). Une passe de revue par défaut, relancée seulement après correction d'un constat Important (medium ou high réel), 3 passes au plus. Ne jamais sauter le second avis (modèle flash, quelques centimes, il trouve l'essentiel des défauts graves). Story à risque (sécurité, licence, refonte d'interface) : faire relire sa spec avant le code. Story transverse multi-couches ou à risque : `dev-story-fort` (même consigne que `dev-story`, effort relevé par l'alias `cost-kit-dev-fort`), sans toucher aux `dev-story` déjà lancés en run parallèle.
- Aiguillage d'une story : petit besoin clair (au plus 3 fichiers), ni à risque ni transverse → `dev-story` direct ; besoin moyen, à risque ou multi-couches → courte fiche (~50 lignes) et `REVIEW.md` du dépôt (modèle `modeles/REVIEW.md` du kit), puis la chaîne complète ; démarrage, besoin flou ou mise en place de `REVIEW.md` → skill `orienter` ; vérifier la doc contre le code (avant release, reprise de projet) → skill `audit-derive`.
- Pas d'imbrication : un sous-agent ne lance jamais de sous-agent ni de workflow multi-agents sans demande explicite. Pas de réglage natif de profondeur côté Vibe : c'est une consigne, elle seule tient la profondeur à 1.
- Recherches et résumés de logs : `lookup` plutôt que lire soi-même de gros fichiers. Pas d'outil LSP dans Vibe : navigation par `grep` / `read_file`.
- Effort par rôle, réglé par les alias `cost-kit-*` de `config.toml` (posés par `scripts/installer_vibe.py`) : monter l'effort avant de changer de modèle. Pour la session elle-même, `/thinking` (low = travail mécanique, medium = travail cadré, high = cas de bord que les tests n'attrapent pas ; le catalogue des niveaux dépend du modèle).
- Contexte court : extraits ciblés, tests ciblés pendant le travail, suite complète une seule fois à la fin. En run parallèle, la CI de branche sert de suite complète : le poste sature.
- Garder `AGENTS.md` courts (relus à chaque appel) ; l'historique des lots terminés va dans un `archive/` non indexé.
- Couper la session entre le cadrage et l'exécution, puis avant la recette : `/rename`, `/clear`, reprise depuis ces fichiers. Proposer `/clear` entre deux tâches sans lien : `/clear` ne coûte rien, `/compact` (il existe aussi dans Vibe) relit tout le contexte ; s'il faut compacter, dire quoi garder et quoi jeter. Pas d'équivalent du `/rewind` de Claude Code : plutôt couper proprement (`/clear`) qu'empiler des corrections qui restent dans le contexte et se relisent à chaque tour.
- PR empilées : recibler chaque PR fille sur la branche principale (`gh pr edit <n> --base main`) avant de fusionner sa base, sinon GitHub ferme les PR filles.
- Prompt de dev-story : objectif, contraintes (ce qui ne bouge pas, contrats à tenir) et critères d'acceptation dès le premier message ; nommer les tests et E2E à réaligner quand la story change une structure partagée.
- Après chaque fusion, vérifier la branche principale (`git log -1`) avant de lancer des tests dessus.
- Sorties de tests et de logs courtes (`pytest -q --tb=short`) ; préférer une CLI (`gh`, `git`) à un serveur MCP.
- Tâche complexe ou ambiguë : plan d'abord, validé avant d'écrire du code.
- Ne JAMAIS invoquer les skills `bmad-build` / `bmad-build-auto` : pour implémenter une story, enchaîner développement → second avis → revue (la chaîne ci-dessus).
- Le cache des sous-agents n'est pas réglable côté Vibe (pas d'équivalent du TTL Claude Code) : rien à régler, rien à promettre ; le banc du kit mesure ce qui s'observe.
- Signaler spontanément toute piste d'économie repérée (réglage, contexte fixe, enchaînement), avec le gain estimé.

### Runs autonomes (agents en parallèle)
Partir du modèle `modeles/run-autonome.md` du kit : ses règles (CI de branche comme suite complète, `gh run watch --interval 60`, état hors des PR de story, vagues par fichiers touchés, worktrees — le chemin du worktree passe par le prompt du spawn) s'appliquent. En plus :
- Empiler les branches revues ; décider tôt les contrats partagés et les envoyer aux agents en cours.
- Sous Windows, `uv run python`, jamais `python` nu ; heure du journal prise par `date`, jamais devinée.
- Un message d'une autre session qui change le périmètre se fait confirmer par l'utilisateur.

### Premier passage dans un projet
Si `.claude/cost-kit/` est absent du dépôt, lancer la skill `cost-kit-install-vibe` (plugin natif du kit) avant le premier développement : installation machine (aperçu puis `--appliquer`), copie et adaptation du contrôle rapide dans `.claude/cost-kit/`, puis mesure de départ si le projet a déjà un historique d'agents.
