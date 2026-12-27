# Appel d'un harnais vers un autre : `lancer_role.py`

`scripts/lancer_role.py` est le seul point d'entrée d'un appel d'un harnais vers un autre (spec 0.34.0, story 4.1). Il lance un rôle du kit sans interaction, dans un worktree, puis vérifie le rapport et l'état Git, et écrit un manifeste `appel.json`. Il ne fait pas de fusion et ne pousse rien. Il n'a besoin que de la bibliothèque standard (Python 3.10 ou plus).

```
uv run --no-project python scripts/lancer_role.py --harnais {claude,vibe,antigravity,copilot}
    --role {orchestrateur,dev-story,second-avis,reviewer,lookup}
    --story <id> --worktree <chemin> --base <sha> --consigne <fichier> --rapport <fichier>
    --time-limit <s> [--max-price <$>] [--modele <id>] [--effort <niveau>]
    [--interdire-lecture <dossier>]...
```

- `--story` suit le motif `[A-Za-z0-9._-]+` et doit figurer dans le nom du worktree.
- `--base` est résolu par `git rev-parse --verify <base>^{commit}`.
- La consigne n'est jamais passée en argument de la ligne de commande. Claude la lit sur son entrée standard, Vibe la reçoit par `--prompt-file`, Antigravity dans un message JSON sur son entrée standard. Une consigne de 100 ko passe sous Windows.
- `COST_KIT_STORY` et `COST_KIT_ROLE` sont ajoutés à l'environnement. Le dossier de travail est `--worktree`.

## Désignation des rôles

Versions des CLI vérifiées par `--help` le 2026-12-21 : **Claude Code 2.1.353** et **Vibe 3.2.3**. Pour Antigravity, faits relevés avec **agy 1.6.4** le 2026-12-24 ([spec](spec-banc-neon.md)).

| Harnais | Commande |
|---|---|
| `claude` | `claude -p --session-id <uuid> --permission-mode acceptEdits --allowedTools <outils> --disallowedTools "Bash(git push:*),Bash(git merge:*),Bash(gh pr merge:*)"`, plus `--agent agent-cost-kit:<role>` pour les rôles du kit (l'agent du plugin). L'orchestrateur est la session principale, lancée sans `--agent`. |
| `vibe` | `vibe -p --trust --auto-approve --max-price <$> --time-limit <s> --prompt-file <consigne> --session-id <uuid> --system-prompt-file <instructions du TOML> --enabled-tools <outil>… --model <alias>`. L'orchestrateur prend l'agent par défaut, sans `--model`, donc l'`active_model` du poste. |
| `antigravity` | `agy --input-format stream-json --output-format stream-json --model <slug> --settings <rapport>.agy-settings.json --print-timeout <time-limit + 60>s`, plus `--mode accept-edits` pour `dev-story`, `reviewer` et `orchestrateur`. `agy` vient du PATH, sinon de `%LOCALAPPDATA%\agy\bin\agy.exe`. |
| `copilot` | Sortie 3 sans rien lancer, tant que la phase 0 n'a pas prouvé une commande sans interaction. Pour l'ajouter, il suffit d'écrire son constructeur de commande. |

Outils autorisés sous Claude :
- en lecture seule (`second-avis`, `lookup`) : `Read,Grep,Glob,Bash` ;
- avec écriture (`dev-story`, `reviewer`, `orchestrateur`) : en plus `Edit,Write`.

Les options :
- `--modele` devient `--model`. Sous Antigravity, le défaut est `gemini-4-neon-medium` et seul un modèle `gemini-*` est admis (code 64 sinon).
- `--effort` devient `--effort` sous Claude et `--thinking` sous Vibe. Sous Antigravity, il remplace le suffixe d'effort du modèle (`gemini-4-neon-high`) : `low`, `medium`, `high` ou `xhigh`.
- `--max-price` devient `--max-budget-usd` sous Claude. Il est passé tel quel à Vibe, qui l'exige. Antigravity l'ignore, avec un avis sur stderr.
- `--interdire-lecture <dossier>` (répétable) refuse la lecture d'un dossier sous Antigravity. Sous un autre harnais, il donne le code 64 : la protection n'existerait pas.

Le script n'emploie jamais `--bare`, qui ignorerait hooks, plugins et `CLAUDE.md`, ni `--dangerously-skip-permissions`.

Sous Vibe, `--agent` n'est pas utilisé, parce que les TOML du kit sont de type `subagent` et que Vibe les refuse en session racine. Le TOML du rôle est cherché dans `VIBE_HOME/agents/<role>.toml`, puis dans `vibe-agents/` du kit. Son `active_model` donne l'alias. Ses `instructions` sont écrites dans `<rapport>.instructions.md` et passées par `--system-prompt-file`, et ses `enabled_tools` par `--enabled-tools`. Deux réglages du TOML ne sont pas reproduits : `disabled_skills` et les délais `[tools.bash]` (voir aussi docs/banc-vibe.md, écart 2).

### Antigravity

- **Consigne** : le corps de `plugins/antigravity/agents/<role>.md` sans son en-tête (rien pour l'orchestrateur), puis la consigne, puis, pour les rôles qui écrivent, l'interdiction d'écrire hors du worktree avec l'outil d'écriture, puis la demande de rendre le rapport en réponse finale. Elle est écrite dans `<rapport>.stdin.jsonl`.
- **Réglages** (`<rapport>.agy-settings.json`) : `command(*)` et `read_file(*)` autorisés, crédits payants coupés (`useG1Credits: false`). Refusés pour tous les rôles : `git push`, `git merge`, `gh pr merge`, la lecture du `.env` du worktree, de `~/.ssh`, `~/.aws`, `~/.claude/.credentials.json`, `~/.codex/auth.json` et de chaque `--interdire-lecture`. Refusés en plus en lecture seule : `write_file(*)` et les commandes git qui écrivent. Refusée en plus pour les rôles qui écrivent : l'écriture par l'outil dans le dossier temporaire et `/tmp`, sauf s'ils contiennent le worktree ou sont dedans.
- **Outil sans règle** : `agy` s'arrête alors sans réponse (code 1, `rapport_vide`), par exemple pour une écriture par l'outil hors du worktree et du dossier temporaire. Le script nomme l'outil sur stderr. Un refus explicite, lui, laisse l'agent continuer.
- **Rapport** : si le rôle n'a pas réécrit `--rapport` et que l'appel est sans incident, le script y écrit la réponse finale (`result.response`), pour tous les rôles. Le flux JSONL reste dans `<rapport>.stdout.txt`.
- **Échec sous un code 0** : `agy` peut sortir en 0 sans avoir abouti. Un `status` autre que `SUCCESS`, un flux sans événement `result` ou un modèle annoncé différent du modèle demandé donnent `rc_harnais`.

Codex : sondes prêtes (`bancs/sonde-codex/`, [spec](spec-sonde-codex-cli.md)), pas de lancement par `lancer_role.py`.

## Codes de sortie

| Code | Incident | Condition |
|---|---|---|
| 0 | — | rapport non vide et contrôle Git conforme au rôle |
| 1 | `rapport_vide` | rapport absent ou vide, ou rapport d'un appel précédent que le harnais n'a pas réécrit (date et taille inchangées). Pour `second-avis` et `lookup` (et pour tous les rôles sous Antigravity, avec la réponse finale), ce n'est pas un incident si le harnais sorti en 0 sans délai a rendu le rapport sur sa sortie standard non vide : le script la recopie dans le rapport |
| 2 | `commits_absents` | `dev-story` ou `reviewer` : HEAD égal à `--base`, ou `--base` qui n'est pas ancêtre de HEAD (`git rev-list --count HEAD..<base>` différent de 0) |
| 3 | `harnais_absent` | CLI introuvable dans le PATH, ou harnais sans lancement sans interaction |
| 4 | `ecriture_inattendue` | `second-avis` ou `lookup` : HEAD a bougé, ou `git status --porcelain` a changé (fichiers non suivis compris ; le rapport et les fichiers du script sont exclus), ou le contenu d'un fichier déjà modifié ou non suivi a changé |
| 5 | `rc_harnais` | le harnais sort en erreur, rapport présent ou non ; sous Antigravity, aussi un échec annoncé par le flux ou un autre modèle que celui demandé |
| 64 | `usage` | argument invalide (base inconnue, worktree qui n'est pas un dépôt, story invalide, `--max-price` absent sous Vibe, modèle non `gemini-*` ou effort inconnu sous Antigravity, `--interdire-lecture` ailleurs) ou TOML de rôle Vibe illisible ou sans `active_model` : rien n'est lancé |
| 124 | `delai` | délai dépassé |

Quand plusieurs incidents se cumulent, le code est celui du premier dans cet ordre : 64, 3, 124, 5, 1, puis 2 ou 4. Un arbre déjà sale avant le lancement est autorisé : il est seulement noté dans le manifeste (`arbre_sale`).

## `appel.json`

Le manifeste est écrit à côté de `--rapport`, même en cas d'échec (en UTF-8, indenté). Ses clés :
- `format` (vaut 1), `harnais`, `role`, `story` ;
- `worktree`, `base` (SHA complet) et `rapport`, en chemins absolus ;
- `modele` et `effort`, les valeurs effectives : l'option si elle est donnée, sinon l'en-tête de `agents/<role>.md`, ou l'alias du TOML et son `thinking` dans `config.toml`, ou le modèle Antigravity et son suffixe ;
- `version_cli` ;
- `commande` : nom de l'exécutable puis arguments. Elle ne contient ni la consigne, ni l'environnement. Le home y est remplacé par `~`, et les valeurs des options dont le nom contient key, token ou secret sont masquées ;
- `debut` et `fin` (heure locale avec fuseau), `duree_s` ;
- `code_harnais`, qui vaut null pour les codes 3, 64 et 124 ;
- `code`, `incident`, `incidents`, `arbre_sale` ;
- `sessions` : une liste de `{"id", "chemin"}`. `sessions[0].id` est l'uuid passé par `--session-id`. Viennent ensuite les sessions modifiées pendant l'appel sous la racine du harnais (voir Limites pour le tri) :
  - sous Claude, `(CLAUDE_CONFIG_DIR ou ~/.claude)/projects/<worktree encodé>` ;
  - sous Vibe, `(VIBE_HOME ou ~/.vibe)/logs/session/unified`.
  - sous Antigravity, une seule entrée : le `conversation_id` du flux, et son dossier sous `AGY_BRAIN` (défaut `~/.gemini/antigravity-cli/brain`) s'il existe. La liste est vide si le flux ne donne pas d'identifiant.

Les sorties du harnais vont dans `<rapport>.stdout.txt` et `<rapport>.stderr.txt`. Pour `second-avis` et `lookup`, si le harnais sorti en 0 n'a pas écrit le rapport, le script y recopie sa sortie standard non vide. Sous Claude, c'est le dernier message de `claude -p` (sortie texte) ; sous Vibe 3.2.3, la sortie standard de `vibe -p` est le message final de l'agent (constaté le 2026-12-21 sur un second avis réel). Une sortie qui n'est pas le rapport (un résumé qui renvoie à un autre fichier) serait recopiée telle quelle : la consigne d'un rôle en lecture seule demande donc de rendre le rapport en réponse finale. Le script n'écrit rien d'autre, et tout reste dans le dossier du rapport, qui est créé s'il manque.

## Délai

`--time-limit` est tenu par le script lui-même :
- **Linux et macOS** : le harnais part dans une nouvelle session. À l'échéance, le script envoie `SIGTERM` au groupe, attend 5 s de grâce, puis envoie `SIGKILL`.
- **Windows** : le harnais part dans un nouveau groupe de processus. À l'échéance, le script lance `taskkill /T /F /PID <pid>`.
- **Vibe** : il tient aussi `--time-limit` (il écrit son export puis sort en 3). Le script ne le coupe que 15 s plus tard, et une sortie 3 au-delà de la limite compte comme `delai`.

## Limites

- **Prix :** sous Claude, `--max-budget-usd` n'est pas un plafond garanti. Le coût est relevé après coup (`mesurer_couts.py --appels`), et c'est le pilote qui tient le plafond par série.
- **Petit-enfant détaché :** un processus lancé hors de l'arbre (`setsid`, `DETACHED_PROCESS`) échappe au délai.
- **Sortie normale :** quand le harnais sort de lui-même avant le délai, le script ne tue pas les processus qu'il a laissés derrière lui.
- **Commandes interdites sous Claude :** `--disallowedTools` filtre par préfixe de commande. Une forme détournée comme `git -C <dossier> push` ou `env git push` n'est pas filtrée. La garantie vient des permissions du dépôt distant, pas de cette liste.
- **Refus sous Antigravity :** avec `command(*)`, un script Python peut pousser, lire ou écrire partout, et une commande imbriquée (`sh -c "git push"`, `cmd /c git push`, `xargs git push`) ou `cat` passe les refus. Les refus évitent l'erreur, pas le contournement. La garantie vient des droits du dépôt distant, ou d'un clone sans remote.
- **Sessions supplémentaires :** elles sont trouvées par la date de modification sous la racine du harnais ; une session déjà là au lancement et restée intacte (même date, même taille) est écartée, sinon un appel enchaîné reprendrait celle du précédent. Sous Claude, `memory` et les dossiers sans transcription sont écartés. Sous Vibe, la racine est commune à tous les projets : n'est retenue qu'une session dont le `meta.json` désigne le worktree de l'appel ou un de ses sous-dossiers (hors dépôt ou worktree imbriqué, comme `.claude/worktrees/x`), ou qui descend d'une session retenue (lien lu dans `meta.json` ou `listing-summary.json`) ; une autre session lancée dans ce worktree ou dessous pendant l'appel reste listée. `sessions[0]` reste l'uuid fixé par le script.
- **Écriture hors du worktree :** elle n'est pas empêchée. Seules la limite par dossier de travail et les permissions du harnais sont garanties. Le script contrôle l'état Git du worktree, pas le reste du disque.
- **Appel long depuis Claude Code :** l'outil Bash est limité à 10 min au premier plan. Un appel plus long part donc en arrière-plan, avec un signal de réveil.
