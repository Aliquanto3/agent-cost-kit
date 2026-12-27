# Mesurer les coûts et l’empreinte

[← README](../README.md)

> **Essai sans installer le plugin** : `uvx --from git+https://github.com/Aliquanto3/agent-cost-kit@v0.39.0 agent-cost-kit-mesurer --projet .` lance ce même script (mêmes options, mêmes sorties) depuis un paquet construit à la volée ; voir `pyproject.toml`. Le paquet embarque les tables de `plugins/couts-session/donnees/` (`tarifs.json`, `tarifs-openai.json`, `impact-opencode.json`), pas les fichiers d'agents `vibe-agents/` : avec `--vibe`, le modèle d'un sous-agent se lit dans `~/.vibe/agents/` ou les plugins installés, sans le dernier repli sur le dépôt du kit.

## Ce que `/usage` fait déjà, ce que le kit ajoute

Claude Code a sa commande `/usage`. Commencez par elle pour la session en cours. Le kit sert pour le reste. Faits relevés le 2026-12-20 sur la [doc officielle des coûts](https://code.claude.com/docs/en/costs) (section « Using the /usage command »).

| `/usage` (Claude Code) | Le kit en plus |
|---|---|
| Tokens et coût estimé de la session en cours, remis à zéro par `/clear`. Sur Pro, Max et Ultra, ce coût estimé n'est pas la facture. | Le coût par story et par rôle (`dev-story`, `second-avis`, `reviewer`…), relu dans vos transcriptions. |
| Cache lu et écrit par modèle, ligne « Prompt cache (main) » : part servie par le cache, échecs, état chaud ou froid. La page précise qu'elle couvre la conversation principale, pas les sous-agents. | Le cache et les expirations des sous-agents. |
| Usage récent par skill, sous-agent, plugin et serveur MCP, en pourcentage, avec des recommandations (formules Pro, Max, Ultra, Team, Enterprise). La touche `f` les applique, chaque changement étant montré avant (v2.1.305 ou plus). | Le contrefactuel de durée de cache : le coût avec l’autre durée (5 min ou 1 h). |
| Données de la machine locale seulement. | L'empreinte carbone estimée, la comparaison avant / après (`--comparer`, `--avant-apres`) et plusieurs harnais (Claude Code, Vibe, Antigravity, Codex, OpenCode). |

La page officielle ne confirme pas le cache des sous-agents, le coût par story, les contrefactuels ni le carbone : c'est ce que le kit ajoute.

## Mesurer avant de changer

```
python scripts/mesurer_couts.py --projet /chemin/du/depot
python scripts/mesurer_couts.py --antigravity
python scripts/mesurer_couts.py --agent dev-story   # un seul type d'agent (colonne `type`), cumulable avec --filtre
```

Le résumé donne :
- le coût médian d'une story, ses appels et son pic de contexte ;
- les expirations médianes par agent ;
- le coût qu'aurait l'autre TTL.

Un changement de modèle entre deux appels réécrit le cache (chaque modèle a le sien) : cette écriture n'est comptée ni comme une expiration, ni comme un gain ou une perte de l'autre TTL ; le coût réel ne change pas. Au retour sur un modèle déjà utilisé (A, B, puis A), le script ne cherche pas si l'ancien cache avait expiré : les expirations sont alors un minimum.

La méthode : faites 3 à 5 stories avec votre méthode actuelle, installez le kit, refaites 3 à 5 stories, comparez.

Les prix (vérifiés sur la page de prix officielle, 5.6 relevés le 2026-12-22) sont dans `plugins/couts-session/donnees/tarifs.json` : Opus 5.5 et 5.6 à 4 / 20 $, Sonnet 5.5 et 5.6 à 2 / 10 $ avec une lecture du cache à 0,10 $, Haiku 5.5 à 0,10 / 0,50 $, et 5 fois plus au-delà de 100 k tokens de prompt.

Trois pièges du calcul, que le script corrige :
- certaines transcriptions ne gardent que l'usage du début d'une réponse ; la sortie est alors réestimée à 2,2 caractères par token, valeur mesurée avec l'endpoint `count_tokens` ;
- les écritures en cache de 5 minutes et d'une heure n'ont pas le même prix ;
- une session reprise ou redémarrée recopie les réponses de l'ancienne (mêmes `message.id`) : chacune n'est comptée qu'une fois, dans sa session d'origine (la première occurrence chronologique, à égalité la session démarrée en premier), mais reste le point de départ des pauses de la reprise (une reprise après plus de 5 min compte son expiration). Avec `--session`, `--filtre` ou `--agent`, le dédoublonnage ne porte que sur les transcriptions retenues, une réponse recopiée compte dans la session retenue ; les totaux de plusieurs sélections ne s'additionnent pas (même avertissement que `resume.md`). La durée et le premier contexte d'une reprise partent de sa première réponse propre.

## Contexte fixe et capacités sans usage observé

`scripts/contexte_fixe.py` dit, par type d'agent et sur une période (`--jours`, 30 par défaut), combien de tokens sont relus à chaque appel avant tout travail, d'où ils viennent et ce qu'ils coûtent. Il lit les mêmes transcriptions que `mesurer_couts.py` (options `--projet`, `--racine`, `--session`, `--out`) et importe ses fonctions `appels`, `dedoublonner`, `prix` et `tarif_appel` (les prix effectifs d'un appel : entrée, sortie, lecture, écriture 5 min et 1 h, long contexte, facteur US). Sorties : `contexte-fixe.md` et `contexte-fixe.json` dans `mesures-couts/`.

Sources mesurées, d'après les entrées `attachment` des transcriptions : prompt système (`prompt_snapshot`), `CLAUDE.md` et consignes (`instructions`), liste des skills (`skill_listing`), consignes des serveurs MCP (`mcp_instructions_delta`) et noms d'outils différés (`deferred_tools_delta`). Les trois derniers arrivent par ajouts et retraits : le script tient un état cumulé, et chaque appel a la part fixe de l'état au moment de l'appel. Les schémas JSON des outils ne sont pas enregistrés : le **reste** (taille exacte du prompt du premier appel moins les parties mesurées) les contient avec la consigne de l'agent, et s'affiche « estimé ». Une transcription sans entrée `attachment` donne « indisponible » (`null` en JSON), jamais zéro ; le script sort alors avec le code 0.

Le coût de la part fixe d'un appel est au prix d'écriture du cache si l'appel a réécrit le cache sur elle (son écriture, 5 min et 1 h, au moins égale à la part fixe), au prix de lecture sinon. Il ne dépend pas du seuil de 20 k des expirations.

Le rapport liste au plus 10 capacités chargées « sans usage observé », classées par gain estimé sur 30 jours : un skill jamais invoqué (outil `Skill` ou commande `/nom`), un serveur MCP dont aucun outil n'a été appelé, session et sous-agents compris. « Aucun usage observé » ne veut pas dire « inutile » : le rapport ne modifie aucun réglage. Un serveur dont aucun outil n'apparaît dans les noms d'outils différés n'est pas cité, son usage n'étant pas vérifiable.

**Conversion caractères vers tokens.** On calibre par différence : quand une liste de skills ou d'outils arrive seule entre deux appels consécutifs (ni message de l'utilisateur, ni autre attachement connu, ni résultat d'outil ou attachement inconnu pesant plus de 10 % de sa taille), la hausse de la taille du prompt, moins la sortie du premier appel, donne ses tokens. Mesure du 2026-12-20 sur les transcriptions de ce poste : **2,4 caractères par token** (médiane 2,36 sur 30 cas, écart interquartile 2,24 à 2,45, Claude Code 2.1.282 à 2.1.296 ; presque tous les cas sont des listes de skills, en français). Sans cas de calibration dans la période, chaque partie s'affiche en fourchette de 2,2 à 4,0 caractères par token (décision du run du 2026-12-20 : le bas suit la mesure ci-dessus, le haut le prompt système anglais, plus proche de 3,5 à 4), et le reste est borné des deux côtés ; si le bas du reste est négatif, le rapport affiche « ≤ » sa borne haute, ramenée à 0 si elle est elle-même négative (jamais un nombre négatif). Le ratio de 2,2 de `--car-par-token` vaut pour la sortie, pas pour ce texte.

### Outils des sous-agents : proposer, appliquer, annuler

Chaque outil de la liste `tools:` d'un agent ajoute son schéma au contexte fixe de chaque appel. Trois options, exclusives, en font un audit réversible :

- `--proposer` : pour chaque type de sous-agent observé sur la période (`agentType` du fichier `agent-<id>.meta.json` ; sans ce fichier, l'agent est « introuvable » et rien n'est proposé), les outils de sa liste `tools:` qu'il n'a jamais appelés sur **au moins 10 exécutions**. Sous 10 : « pas assez d'exécutions, n = k ». Sorties `outils-agents.md` et `outils-agents.json` dans `--out` seulement. Le rapport dit « aucun usage observé », jamais « inutile ».
- `--appliquer AGENT` : affiche le diff de la ligne `tools:` (aperçu, rien d'écrit) ; avec `--oui`, l'écrit.
- `--annuler AGENT` : rend le fichier dans son état d'origine, à l'octet, et retire l'agent du journal. Refus si le fichier a été modifié depuis l'application ; `--forcer` restaure quand même, après avoir sauvegardé la version modifiée (ou recrée un fichier disparu). `--annuler` ne lit pas les transcriptions.

**Origine de l'agent.** **Projet** si un `.claude/agents/*.md` du dépôt a ce `name:` (il prime, comme dans Claude Code) ; sinon **utilisateur** (`~/.claude/agents/`, ou `--accueil DOSSIER`) ; sinon **plugin** si l'identifiant s'écrit `<plugin>:<agent>` ; sinon **introuvable**. Un agent de plugin, dont ceux du kit, reçoit une proposition seule (liste resserrée, gain), jamais d'écriture : une copie dans `.claude/agents/` créerait un agent distinct et ne remplacerait pas `<plugin>:<agent>` (doc officielle des sous-agents et des plugins, relevée le 2026-12-20). Pour un agent du kit, ouvrir une issue.

**Garde-fous.** `Read` n'est jamais retiré. Un outil nommé dans la consigne de l'agent (mot entier) est gardé. Un agent sans ligne `tools:` hérite de tous les outils : il n'est pas modifié. Seule une ligne `tools:` du front matter, en chaîne à virgules ou en liste `[a, b]`, est réécrite ; une liste en bloc (`- Bash`), une entrée avec parenthèses (`Bash(git:*)`) ou un front matter illisible donnent une proposition seule. Le fichier est lu et écrit en octets : BOM, fins de ligne et séparateurs restent ; seule la valeur de `tools:` change.

**Sauvegarde et journal.** Avant toute écriture, l'état d'origine est copié dans `.claude/cost-kit/sauvegardes/` du projet (agent utilisateur : `~/.claude/cost-kit/sauvegardes/`), sous `<agent>-AAAAMMJJ-HHMMSS[-N].md`, sans jamais écraser une sauvegarde. `journal.json`, à côté, garde par fichier d'agent la sauvegarde d'origine et l'empreinte SHA-256 du fichier écrit. Ordre : sauvegarde, journal, puis fichier, chacun écrit par un temporaire et `os.replace`. Un agent déjà resserré n'est pas resserré de nouveau : `--appliquer` refuse et demande `--annuler` d'abord, si bien que `--annuler` rend toujours l'état d'origine.

**Gain estimé.** Les transcriptions ne donnent pas le poids d'un outil. Le gain multiplie un ordre de grandeur **non mesuré** de la taille de chaque schéma (table `TAILLE_SCHEMA_TOKENS` du script, de 150-400 tokens pour `Glob` à 1 500-4 000 pour `Bash`) par les appels de l'agent sur la période, au prix de lecture du cache, ramené à 30 jours. Il s'affiche en fourchette, marqué « estimation ».

**Codes de sortie.** 0 succès ; 1 aucune transcription (`--proposer`, `--appliquer`) ; 2 refus, raison sur la sortie d'erreur : agent de plugin ou introuvable, moins de 10 exécutions, rien à retirer, déjà resserré, format non pris en charge, journal absent (« rien à annuler ») ou illisible, fichier modifié ou disparu sans `--forcer`.

**Risque résiduel accepté.** Un outil utile mais rare, ou appelé sans être nommé dans la consigne (`Bash` pour `git`), peut être proposé au retrait. D'où l'aperçu par défaut, le seuil de 10 exécutions, la mention « aucun usage observé » et `--annuler`.

```bash
uv run --no-project python scripts/contexte_fixe.py --projet . --proposer
uv run --no-project python scripts/contexte_fixe.py --projet . --appliquer lecteur        # aperçu
uv run --no-project python scripts/contexte_fixe.py --projet . --appliquer lecteur --oui  # écrit
uv run --no-project python scripts/contexte_fixe.py --projet . --annuler lecteur
```

## Comparer des sessions côte à côte

`scripts/comparer_sessions.py` met deux à quatre sessions Claude Code côte à côte (même consigne sur deux modèles, kit contre sans kit) et dit d'où vient l'écart de coût. Il lit les mêmes transcriptions que `mesurer_couts.py` et en réutilise `appels`, `dedoublonner` et `tarif_appel` : aucun prix n'est recalculé. Options : `--session` (un préfixe, à répéter de 2 à 4 fois), `--projet`, `--racine`, `--out`. Sous-agents toujours inclus. Sorties : `comparer-sessions.md` et `comparer-sessions.json` dans `mesures-couts/`.

```
uv run --no-project python scripts/comparer_sessions.py --projet . --session 1a2b3c4d --session 5e6f7a8b
```

Par session : modèles, nombre d'appels, pic de contexte (le plus haut contexte d'un appel, tous agents confondus), indicateur « pic × appels » en millions de tokens, tokens et coût par type (entrée, écriture 5 min, écriture 1 h, lecture, sortie), durée active (somme des écarts d'au plus 5 min entre appels consécutifs, tous agents confondus : une pause plus longue n'est pas du travail ; une durée nulle, d'une session d'un seul appel par exemple, s'affiche « non mesurable »), nombre et coût des sous-agents avec une sous-ligne par sous-agent, cinq outils les plus appelés.

Verdict : la session la moins chère (au micro-dollar près, « égalité » sinon) et la plus rapide parmi les durées mesurables (« égalité » si deux durées sont identiques, « non mesurable » si aucune ne l'est), puis l'écart de coût entre la moins chère et chacune des autres, décomposé par type de token. Les types sont triés par valeur absolue de l'écart, le signe gardé sur le montant en dollars (un type peut coûter moins cher dans la session la plus chère) ; le pourcentage est la part du type dans la somme des écarts absolus, donc toujours entre 0 et 100 %. Les écarts signés retombent sur l'écart total.

Préfixes écartés, nommés sur la sortie d'erreur et dans le rapport : un préfixe inconnu, un préfixe ambigu (qui correspond à plusieurs sessions) et une session sans appel reconnu suivent la même règle : s'il reste au moins deux sessions, elles sont comparées (code 0), sinon rien n'est comparé et le script sort avec le code 2. Un préfixe répété, ou qui retombe sur une session déjà retenue, est dédoublonné avec un message. Le script compare l'effort, pas la qualité : pour la qualité, voir les bancs (`bancs/README.md`). Claude Code seulement.

## Vérifier le gain sur ses propres sessions

Plutôt que de croire les chiffres du README, comparez le coût par arbre d'agents (la « story » de ce document) avant et après l'installation du kit. La date d'installation n'est pas devinée : prenez celle du commit qui a ajouté `.claude/cost-kit/` :

```
git log --diff-filter=A --format=%as -- .claude/cost-kit | tail -1
```

Puis, avec cette date (`AAAA-MM-JJ`) :

```
uv run --no-project python scripts/mesurer_couts.py --avant-apres 2026-12-01
uv run --no-project python scripts/mesurer_couts.py --comparer 2026-10-01..2026-10-31 2026-12-01..2026-12-31
```

- `--avant-apres DATE` : période A = les 30 jours avant la date, période B = de la date à aujourd'hui. `--comparer A B` fixe les deux périodes (`AAAA-MM-JJ..AAAA-MM-JJ`, bornes incluses). `--du` et `--au` filtrent seulement les arbres d'`arbres.csv` et de `resume.md`, sans comparaison.
- Une période est jugée sur la date locale du premier appel de chaque arbre, et seuls comptent les arbres de plus d'un appel.
- Par période : nombre d'arbres, coût médian avec son intervalle à 95 % (bootstrap de la médiane, `scripts/stats_kit.py`, graine fixe), étendue, coût total et médiane par type d'agent ; puis l'écart B − A et le rapport des médianes A / B, donné comme une indication, sans intervalle.
- Sous 10 arbres, la période affiche son étendue et « n < 10 » au lieu de l'intervalle. Sous 5 arbres, elle affiche « échantillon trop petit (n = k) » et aucun rapport n'est calculé.
- Sorties : section `## Avant / après` de `resume.md` et `comparaison.json` dans `--out`. Sans `--comparer` ni `--avant-apres`, les sorties ne changent pas.

Cela compare le coût, pas la qualité ; les deux périodes n'ont pas forcément des stories de même taille. Claude Code, Vibe et Antigravity ; pas `--codex` ni `--opencode`.

## Coût par PR fusionnée ou abandonnée

`mesurer_couts.py` écrit aussi `branches.csv` (`session`, `agent`, `branche`) : la branche git de chaque agent, lue dans `gitBranch` de sa première entrée. Absente, ou `HEAD` (tête détachée) : vide. Les sessions Vibe, Antigravity, Codex et OpenCode n'ont pas ce champ (branche vide).

```bash
uv run --no-project python scripts/cout_par_pr.py mesures-couts/               # un appel `gh pr list --state all --limit 1000`
uv run --no-project python scripts/cout_par_pr.py mesures-couts/ --repo proprietaire/depot   # dépôt explicite
uv run --no-project python scripts/cout_par_pr.py mesures-couts/ --hors-ligne prs.json   # JSON enregistré, sans réseau
```

`cout_par_pr.py` regroupe les agents par branche, rattache chaque branche à sa PR et écrit `cout_par_pr.md` et `cout_par_pr.json` dans le dossier. Quatre catégories exclusives : **fusionné**, **abandonné** (PR fermée sans fusion), **en cours** (PR ouverte), **sans PR** (travail local, PR supprimée ou hors des 1 000 dernières ; le rapport signale la limite quand elle est atteinte). Sans `--repo`, `gh` interroge le dépôt du dossier courant : lancer depuis le projet mesuré. Les sessions principales (quelle que soit leur branche), `master` et `main` sont rangées à part (« orchestration et hors story »), les agents sans branche aussi. Part abandonnée = abandonné / (fusionné + abandonné). Par PR : coût, nombre d'agents, passes de revue (agents de type `reviewer`) ; les 5 plus chères de chaque état.

Limites : une branche réutilisée par plusieurs PR est rattachée à la plus récente créée au plus tard le jour du premier appel de l'agent, ou à la plus ancienne si le travail précède toutes les PR ; la comparaison se fait au jour près. Le coût d'une PR est celui des sous-agents rattachés à sa branche, jamais celui d'une session principale.

## Tarif d'une version plus ancienne, changement de modèle

Un modèle absent de `tarifs.json` prend le tarif du plus long préfixe. Quand ce qui suit la clé est un numéro de version (`claude-opus-5` + `-7` ; une date `-20261001`, `[1m]` ou `-0` ne compte pas), une mise en garde de `resume.md`, aussi écrite sur stderr, nomme le modèle, la clé et le fichier à compléter. Le montant ne change pas.

Quand `message.model` change (`[1m]` et date ignorés) entre deux appels consécutifs d'un même fil (session principale ou un sous-agent, appels dédoublonnés, `<synthetic>` ignoré), `resume.md` ajoute une section « Changements de modèle dans un fil » : modèles, heure (UTC), nombre d'appels consécutifs sur le nouveau. Avec `--comparer`, `comparaison.json` gagne la clé `changements_modele`. La section et la clé n'existent que s'il y a un changement. Il peut être volontaire (`/model`) : « refus » n'est indiqué que si la transcription porte à cet endroit un événement système `model_refusal_fallback` (un `model_fallback`, modèle en panne ou surchargé, n'est pas un refus). Claude Code seulement ; `--appels` ne fait aucun des deux signalements.

## Alerte de dérapage

`resume.md` liste, dans une section « Alerte de dérapage », les agents `dev-story` et `reviewer` dont le nombre d'appels dépasse 2 x la médiane des agents du même type dans le projet mesuré, avec leur coût. C'est une alerte, jamais une coupure : sur 2 109 sous-agents, couper un `dev-story` à 2 x la médiane de son dépôt économiserait 6,7 % mais interromprait 9,7 % des agents, qu'il faudrait reprendre ([veille-agents-code](https://github.com/Aliquanto3/veille-agents-code), tests-pratiques/T1). La section n'apparaît que s'il y a au moins un dépassement. Chaque sous-agent compte pour lui seul : les appels d'un sous-agent imbriqué ne s'ajoutent pas à ceux de son parent (`dev-story` et `reviewer` n'en lancent pas).

Réduire ce que l'agent lit rapporte peu (T1 : environ 3 %), et supprimer des éléments de l'historique coûte plus cher quand le cache est facturé, parce que le préfixe doit être réécrit (T24 : environ +12 %) ([veille-agents-code](https://github.com/Aliquanto3/veille-agents-code), tests-pratiques/T1, et tests-pratiques/T24-caveman sur la branche `t24-caveman-protocole`). Deux papiers indépendants le confirment sur SWE-bench Verified : au tarif avec cache, aucune des 42 configurations de suppression de trajectoire ne baisse le coût ([arXiv 2610.35496](https://arxiv.org/abs/2610.35496)), et garder les 5 dernières observations réduit le prompt de 33 % mais augmente de 608 % le préremplissage non mis en cache ([arXiv 2610.34763](https://arxiv.org/abs/2610.34763)).

### Historique conservé : la rétention de 30 jours

Claude Code supprime par défaut les transcriptions de plus de 30 jours (`cleanupPeriodDays`, lu dans `~/.claude/settings.json`). `--comparer`, `--avant-apres`, `--du` et le bilan mensuel relisent cet historique : une période qui commence avant la limite est incomplète, sans que rien ne le dise. Le script avertit donc **sur stderr seulement** (`agents.csv`, `arbres.csv` et `resume.md` ne changent pas) : quand la plus vieille transcription du projet a plus de `délai − 5` jours, et quand une période commence avant la limite (`comparaison.json` gagne alors la clé `avertissements`, absente sinon). `/cost-kit-install` propose de relever le délai à 180 jours, sans jamais baisser une valeur plus haute.

## Empreinte environnementale (GreenOps)

Le script estime aussi l'énergie, le GWP (gCO2e, usage et fabrication du matériel), l'eau, l'énergie primaire et l'ADPe des mêmes appels, en fourchette min-max, selon `--methode` :

- `impactia` (défaut, **expérimental**) : la méthode Impact'IA de la PR EcoLogits [#259](https://github.com/mlco2/ecologits/pull/259), non fusionnée. Les tokens d'entrée allongent la durée de traitement (prefill), donc l'énergie du serveur et du réseau et la fabrication ; réseau et bâtiment du centre de données s'ajoutent. Lecture du cache : 0 en borne basse, prefill complet en borne haute. Détail, formules et banc : [impact-input-impactia.md](impact-input-impactia.md) ;
- `ecologits` : la méthodologie [EcoLogits](https://ecologits.ai/latest/methodology/llm_inference/) publiée, sortie seule, identique à la version 0.8.0.

Les coefficients sont dans `tarifs.json` (données EcoLogits du 2026-10-14 pour Anthropic et 2026-12-10 pour Google Gemini 4 et Mistral, avec PUE/WUE par fournisseur) : pas de dépendance. Mix électrique des États-Unis par défaut, `--mix {USA,FRA,SWE,WOR}` pour en changer. La méthode figure dans `agents.csv` (`methode_impact`) et dans `resume.md`.

Aucun repli silencieux vers `opus` : si un modèle est absent des tables EcoLogits (ou sans tarif public sur `--antigravity`), ses tokens sont comptés et signalés explicitement en fin de sortie et dans `resume.md`.

### Sessions Antigravity (`--antigravity`)

`--antigravity [dossier]` (défaut `~/.gemini/antigravity/brain`) lit les transcriptions locales `<id>/.system_generated/logs/transcript.jsonl` (conversations principales et sous-agents) : `input_tokens` (entrée fraîche hors cache), `cache_read_tokens` (cache implicite, sans surcoût d'écriture) et `output_tokens` (réflexion déjà incluse, sans réestimation par caractères). Les étapes `CHECKPOINT` (compaction sans champ `model`) héritent du dernier modèle vu dans la conversation. Le script reconstruit l'arbre parent → sous-agents (`invoke_subagent`, `run_workflow`, repli `sender=`) dans `arbres.csv`, extrait le niveau d'effort suffixé (`-low`/`-medium`/`-high`/`-xhigh`/`-max`) dans la colonne `effort` d'`agents.csv` (et pour `bilan_tokens.py --detail`), chiffre aussi `gemini-3.5-flash-lite` (impact non estimé faute d'entrée EcoLogits), et filtre par `--projet` lorsqu'il est fourni explicitement (via `workspaceUris`, `conversation_summaries.db`, sous-dossiers et worktrees Git).

Trois limites, dites dans `resume.md` :
- en `ecologits`, seuls les tokens de **sortie** comptent ; le cache, qui fait environ 85 % du coût en dollars, n'a aucun impact, donc empreinte et coût ne sont pas proportionnels. En `impactia`, la fourchette porte surtout l'incertitude sur la lecture du cache, et l'énergie GPU du prefill n'est pas modélisée ;
- la réflexion masquée n'est pas comptée : c'est une borne basse ;
- les tailles des modèles Anthropic sont estimées par EcoLogits, d'où la fourchette.

`bancs/ecologits_ecart.py` vérifie que la méthode `ecologits` reproduit la librairie officielle, `bancs/impactia_ecart.py` que la méthode `impactia` reproduit la branche de la PR #259 (écarts de l'ordre de 1e-16).

### Sessions Codex (`--codex`)

`--codex [dossier]` lit les journaux `rollout-*.jsonl` d'OpenAI Codex : `dossier` s'il est donné, sinon `$CODEX_HOME/sessions`, sinon `~/.codex/sessions`. Même lecture que `bilan_tokens.py --codex` (module `scripts/mesure_codex.py`, appels dédoublonnés, voir [bilan-tokens.md](bilan-tokens.md)). Il se lance seul (erreur avec `--vibe`, `--antigravity` ou `--opencode`) et n'écrit pas `arbres.csv`.

- **Projet** : `--projet` désigne le dossier de travail (`cwd`) de la session Codex ; la comparaison ignore la casse, la différence `\` / `/` et le slash final. Une session sans `cwd` n'est jamais retenue ; leur nombre est signalé en console et dans `resume.md`. Comme pour `--opencode`, la comparaison est une égalité : une session lancée depuis un sous-dossier du projet n'est pas retenue. Le `cwd` ne sert qu'à ce filtre et n'est écrit nulle part.
- **Sorties** : `agents.csv` a une ligne par session et par modèle, `resume.md` reprend les totaux par modèle.
- **Coût** : **équivalent aux tarifs API OpenAI publics** (`tarifs-openai.json`, même chiffrage que `bilan_tokens.py --codex`), jamais le montant facturé par l'abonnement Codex. Un coût non calculable (modèle absent de la grille, ou catégories de tokens absentes ou invalides) est vide (`cout_usd`), exclu des totaux et listé « sans coût », avec sa raison, dans `resume.md` et en console.
- **Impact** : indisponible (« indispo. »), les paramètres des modèles OpenAI étant inconnus ; aucun repli sur un profil Claude ou Opus.
- **Robustesse** : une ligne de journal mal formée est ignorée et comptée (« Lignes de journal illisibles ignorées : N » dans `resume.md` et en console).

### Sessions OpenCode (`--opencode`)

`--opencode [base]` lit la base SQLite d'OpenCode (version 2.4.5, schéma interne non public) : `base` si elle est donnée, sinon `$OPENCODE_DB`, sinon `~/.local/share/opencode/opencode.db`. Il se lance seul (erreur avec `--vibe`, `--antigravity` ou `--codex`), `--projet` y désigne le dossier de la session, et il n'écrit pas `arbres.csv`. `agents.csv` a une ligne par session et par ventilation, `resume.md` reprend les totaux, la couverture et les hypothèses. Le bilan mensuel les ajoute avec `bilan_tokens.py --opencode` (voir [bilan-tokens.md](bilan-tokens.md)).

- **Appels** : un appel par message `assistant`, une ligne par message `compaction` (`ventilation: compaction`, comptée pour un appel), puis une ligne `reste` par session : les agrégats de la session moins ce que les messages expliquent (`appels: 0`, ses tokens sont comptés, pas un appel). Un reste négatif est borné à zéro et signalé (`reste_negatif`).
- **Trois états de prix**, d'après le catalogue models.dev que la base garde : **connu** (coût stocké, contrôlé par le recalcul), **gratuit** (prix déclarés à zéro, coût 0 ; pour l'impact, un modèle gratuit qui a le profil exact d'un vrai modèle passe en proxy, un gratuit sans profil ni famille reste non estimé), **absent** (modèle ou catalogue sans prix : coût `null`, exclu des totaux et listé, jamais compté à 0, même si OpenCode a stocké un coût positif, signalé `cout_stocke_ignore`). **Le coût stocké par OpenCode fait foi** pour les prix connus et gratuits ; un recalcul sur le catalogue sert de contrôle et un écart (au-delà de 1e-9) est signalé (`ecart_cout`).
- **Impact**, quatre qualités : `profil` (clé exacte de `tarifs.json` ou alias de `impact-opencode.json`), `proxy` (paramètres de la famille du catalogue, ou modèle gratuit au profil exact), `local` (provider `ollama`) et non estimé (ni profil ni famille : tokens comptés et signalés, impact `null`). La formule est celle de `--methode` (hébergé) sur les tokens du bloc. Le PUE et le WUE sont ceux du **provider** quand il est connu (Anthropic, Google, Mistral). Hors de cette liste (`opencode`, `openrouter`…), le fournisseur se déduit du nom (`mesurer_couts.fournisseur`) : Gemini prend Google, Mistral, DeepSeek et GLM prennent le PUE et le WUE par défaut (jamais ceux de Mistral), et tout autre nom (Claude, mais aussi GPT, Qwen, Llama…) prend ceux d'Anthropic, faute de table plus fine.
- **Modèles locaux (Ollama)** : `E_IT = durée × P_machine / 3600`, avec la durée **mesurée** de l'appel (entre 0 et 1 800 s) ; sans durée valide, estimation par des débits par défaut. Hypothèses par défaut, **non mesurées**, dans la section `local` de `plugins/couts-session/donnees/impact-opencode.json` (modifiable) : 200 W, fabrication 350 kgCO2e amortie sur 5 ans, 30 tokens/s en sortie et 400 tokens/s en entrée. `--mix-local` (défaut `FRA`) donne le mix électrique, indépendant de `--mix`. Ni réseau, ni PUE, ni bâtiment ; la méthode n'a pas d'effet sur le local.
- **Couverture** : la console et `resume.md` donnent la part des appels et des tokens de sortie dont l'impact est estimé, les proxys, les modèles non estimés et le nombre d'appels locaux à durée mesurée.
- **Fusion multi-machines** : les blocs sont sommés par (source, modèle) ; la fusion **refuse** des bilans dont les hypothèses locales diffèrent (mix local ou paramètres de la machine), comme pour `--mix`.
- **Données sensibles** : seules trois lectures, `session_v2`, `session_message` et la clé du catalogue dans `kv` ; les tables de comptes et d'identifiants ne sont jamais lues. Du message ne sont gardés que les tokens, le coût, le modèle, l'agent et les dates : aucun texte. Base ouverte en lecture seule.
- **Limites** : l'agrégation parent/enfants des sessions n'est pas vérifiée sur des sessions réelles (le retrait des enfants du reste d'un parent est une heuristique) ; `/api/show` d'Ollama n'est pas interrogé (le tag, par exemple `qwen3.6:35b-a3b`, est affiché mais n'entre pas dans le calcul, reporté) ; l'hébergeur d'OpenCode Zen ou de DeepSeek n'a pas de PUE publié (proxy) ; les débits par défaut sont identiques pour tous les modèles locaux et ne servent qu'en repli de la durée mesurée, dont l'intervalle peut inclure l'attente ou l'exécution d'outils (plutôt un majorant) ; les paliers `service_tier` et `batch` du catalogue sont ignorés.

## Plusieurs harnais par story

`mesurer_couts.py --appels <dossier>` donne le coût d'une story qui traverse plusieurs harnais (Claude, Vibe, Antigravity), orchestrateur compris. Il lit tous les `appel.json` sous le dossier (récursif), écrits par `scripts/lancer_role.py` ([multi-harnais.md](multi-harnais.md)), et rattache chaque session à sa story et à son rôle par son identifiant. Il se lance seul ; `--racine` (Claude), `--vibe` et `--antigravity` donnent les dossiers de journaux (défauts habituels ; sans `--antigravity`, l'application **et** la CLI `agy`, `$AGY_BRAIN` ou `~/.gemini/antigravity-cli/brain`), `--out` le dossier de sortie.

- **Rattachement** : par l'identifiant de session du manifeste (`rattachement = manifeste`). Une session absente du manifeste est rattachée par repli (`rattachement = repli`) si son dossier de travail (cwd Claude, `working_directory` Vibe, workspace Antigravity) est le worktree de l'appel ou un de ses sous-dossiers, et si elle commence dans [`debut`, `fin`] de l'appel (bornes incluses). À la jonction de deux appels, elle revient au plus récent. Les chemins sont comparés sans tenir compte de la casse ni des séparateurs. Une session n'est comptée qu'une fois, et jamais par repli si un manifeste la nomme.
- **Sorties** : `par-story.csv` (une ligne par story, harnais et rôle : `story`, `harnais`, `role`, `appels`, `cout_usd`, `sessions`, `incidents`, `rattachement`) et `resume.md` avec la section `## Par story, tous harnais` (un total par story). `incidents` compte les appels dont `incident` n'est pas nul (ou dont le code n'est pas 0), une fois par appel. `rattachement` d'une ligne vaut `repli` dès qu'une de ses sessions l'est.
- **Coût** : équivalent API, par les lecteurs et tarifs existants. Le forfait d'un abonnement (Claude Max, Google AI Pro) n'est jamais déduit : « Équivalent API ; la part de quota d'abonnement n'est pas un coût facturé. » Un appel Copilot n'a pas de lecteur de session : il est compté, son coût vaut 0 et un signalement le dit.
- **Robustesse** : un manifeste illisible ou d'un autre `format` que 1, un manifeste identique à un autre (copie, archive : compté une fois), une session introuvable ou illisible ou un modèle Vibe sans tarif sont signalés dans la section `## Signalements` de `resume.md`, sans arrêter la mesure.

Sans `--appels`, aucune sortie existante ne change.

## Export OTLP vers un collecteur OpenTelemetry

`scripts/export_otlp.py` envoie le contenu d'un dossier de mesures (`agents.csv`, plus `branches.csv` s'il existe) à un collecteur OpenTelemetry (Datadog, Grafana, MLflow…), en OTLP/HTTP JSON. C'est un script du dépôt, hors paquet `uvx`.

```
uv run --no-project python scripts/export_otlp.py mesures --apercu apercu.json
uv run --no-project python scripts/export_otlp.py mesures --endpoint https://collecteur.example:4318
```

- **Destination** : `--endpoint`, sinon `AGENT_COST_KIT_OTLP_ENDPOINT`. Aucune destination par défaut (code 2). Les variables `OTEL_EXPORTER_OTLP_*` ne sont **pas** lues : elles servent souvent à la télémétrie de Claude Code, et l'export partirait sans qu'on l'ait demandé. `/v1/metrics` est ajouté au chemin s'il n'y est pas. HTTPS exigé, sauf vers `localhost`, `127.0.0.1` ou `[::1]` ; identifiants dans l'URL, paramètres (`?`) et fragment (`#`) refusés. Aucun proxy (ni variables `*_PROXY` ni proxy système ; pas d'option proxy dans cette version) et aucune redirection suivie (code 3). Seuls le schéma, l'hôte et le port s'affichent.
- **En-têtes** : `AGENT_COST_KIT_OTLP_HEADERS`, au format d'`OTEL_EXPORTER_OTLP_HEADERS` (`clé=valeur,clé2=valeur2`, coupé au premier `=`, valeurs décodées en pourcentage). Jamais affichés.
- **Métriques** : `agent_cost_kit.agent.cost` (USD, Gauge), `agent_cost_kit.token.usage` (`{token}`, Sum cumulatif et monotone, attribut `agent_cost_kit.token.type` : `cache_write_5m`, `cache_write_1h`, `cache_read`, `output` d'après `sortie_estimee`) et `agent_cost_kit.agent.cache_expirations` (Gauge). Une ligne sans coût (`cout_usd` vide) n'a pas de point de coût. Les tokens commencent à 00:00 UTC du jour de la ligne : réexporter les mêmes mesures redonne les mêmes valeurs, sans double comptage, et un export interrompu (code 3, avec le nombre de lots de 1 000 points déjà partis) se rejoue sans danger.
- **Correspondance avec `gen_ai`** : `agent_cost_kit.token.usage` correspond à `gen_ai.client.token.usage` des conventions sémantiques, et `agent_cost_kit.token.type` à `gen_ai.token.type`. Le nom propre au kit évite un conflit de type : la convention définit un histogramme par requête, le kit envoie des totaux par agent. Le modèle part dans `gen_ai.request.model`.
- **Attributs** : session, agent, parent, type d'agent, jour, branche (si `branches.csv`), projet (`--projet-nom`, sinon le dossier parent des mesures) et modèle.
- **Jamais envoyé** : la colonne `description` (texte de story, nom de client), aucun chemin, ni l'entrée non cachée, absente d'`agents.csv` et donc non exportée.
- **Pseudonymisation, pas anonymisation** : session, agent, parent, branche et projet partent en HMAC-SHA-256 tronqué à 12 caractères hexadécimaux. Le type d'agent ne part en clair que s'il est connu (agents du kit, avec ou sans préfixe `agent-cost-kit:`, types intégrés de Claude Code, `MAIN`), le modèle que s'il figure dans `tarifs.json` ou `tarifs-openai.json` ; sinon HMAC. La clé est un sel local de 32 octets, `~/.claude/cost-kit/sel-otlp`, créé au premier export, jamais envoyé ni affiché (droits 0600 en POSIX ; sous Windows, les ACL du profil). Les valeurs sont stables d'un export à l'autre sur un même poste, donc recoupables entre elles par qui reçoit les données. `--avec-noms` envoie tout en clair, sauf `description`, et l'aperçu le dit.
- **Aperçu** : `--apercu FICHIER` écrit la charge utile et n'envoie rien.
- **Codes** : 0 succès (si le collecteur répond par un succès partiel, le nombre de points rejetés s'affiche) ; 1 mesures absentes ou illisibles, ou `agents.csv` d'un autre format (`--codex`, `--opencode`), avec les colonnes manquantes ; 2 configuration refusée (dont un en-tête au nom invalide, ou dont la valeur contient un caractère de contrôle ou hors Latin-1, refusé sans être affiché) ; 3 échec HTTP, redirection ou connexion. Une valeur non numérique ou hors bornes (`nan`, `inf`, négative, au-delà d'int64) ne donne pas de point, et un `jour` qui n'est pas une date AAAA-MM-JJ part vide.

## Quand de nouveaux modèles sortent

Les choix de modèles du kit ont été mesurés sur Opus, Sonnet et Haiku 5.5, aux prix d'octobre 2026. Depuis Claude Code 2.1.354, les alias `opus` et `sonnet` des agents visent la 5.6, au même prix : pas encore rejoué sur les bancs. À chaque nouvelle génération ou changement de prix :
1. mettez à jour les prix du script ;
2. vérifiez que les réglages de Claude Code existent toujours ;
3. rejouez les bancs de `bancs/README.md` sur vos stories : contre-revue par modèle, A contre kit, recherches, effort, caractères par token, cache.

Comptez environ 60 $ pour tout refaire. Ne changez un réglage qu'avec au moins 3 essais par cellule.
