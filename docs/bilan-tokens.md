# Bilan mensuel des tokens

[← README](../README.md)

Statut : en revue.

## Ce que ça fait

`scripts/bilan_tokens.py` (stdlib seulement, réutilise `mesurer_couts.py` sans dupliquer de table de prix) rejoue le bilan mensuel des tokens Claude Code depuis les transcriptions locales : input détaillé (non caché, écriture 5 min / 1 h, lecture), output (déclaré et réestimé), coût en équivalent API par poste, et impact EcoLogits en fourchette, par modèle.

```
python scripts/bilan_tokens.py --mois 2026-10 --dossier C:/chemin/du/depot
```

- `--mois` (défaut : mois UTC courant) filtre sur le préfixe de l'horodatage UTC de chaque appel, tel qu'écrit par Claude Code.
- `--du AAAA-MM-JJ --au AAAA-MM-JJ` (dates UTC incluses, dans le même mois, exclusif avec `--mois`) remplace le mois entier. Le JSON gagne les champs `du` et `au` (`mois` reste le mois des deux dates) et les fichiers s'appellent `<du>_<au>-<machine>`.
- `--racine` est répétable : toutes les racines sont lues, un appel par `message.id` sur l'ensemble (première occurrence chronologique). Usage : une copie des transcriptions d'un PC plus le dossier local du même PC.
- `--antigravity` (optionnel, défaut `~/.gemini/antigravity/brain`) ajoute les transcriptions locales Antigravity (`--vibe` fait de même pour Mistral Vibe). Les modèles sans tarif public ou absents d'EcoLogits ne font pas échouer le bilan et sont signalés dans le champ `couverture` du JSON et en note sous le tableau HTML (avec le nombre exact de tokens non couverts).
- `--codex [dossier]` (optionnel, défaut `$CODEX_HOME/sessions`, sinon `~/.codex/sessions`) ajoute les journaux OpenAI Codex via `scripts/mesure_codex.py` : coût en équivalent aux tarifs API OpenAI publics (`plugins/couts-session/donnees/tarifs-openai.json`, jamais la facture d'abonnement), impact `null`, exclu de `--detail`. Un appel par `token_usage_record`, dédoublonné par identifiant de réponse sur tous les fichiers (un fil repris ou dupliqué ne compte qu'une fois) ; si le dernier cumul `token_count` d'une session dépasse ses records, anomalie `records_manquants`, rien d'ajouté. Une session de l'ancien format (seulement des `token_count`) est comptée par deltas de ses cumuls ; ses tokens sans catégorie vont dans `tokens_non_ventiles`, dans le bloc du modèle s'il a aussi des appels ventilés, sinon seulement dans l'en-tête `codex` (pas de ligne de modèle à zéro). Ils ne sont ni tarifés ni comptés en impact, et une période qui n'a qu'eux ne produit pas de bilan. Coût `null`, avec la raison (modèle sans tarif, catégories absentes ou invalides), si le mappage exact échoue (aujourd'hui `gpt-6-luna` seul) ; les `null` sont exclus des totaux et listés (`cout_partiel`, `modeles_sans_cout`). Claude Code reste compté si `~/.claude/projects` existe (un `--dossier` qui ne correspond à aucun projet donne un bilan Codex seul). En-tête `codex` du JSON : `repertoire_type` vaut `CODEX_HOME`, `defaut` ou `option` (dossier donné) ; `sessions` et `appels` portent sur la période, `doublons_ignores`, `anomalies` et `versions_cli` sur tous les journaux lus. Hypothèse : le cache écrit (`cache_write_input_tokens`, toujours 0 observé) est compris dans `input_tokens`, comme le cache lu. Limites : format interne de Codex (observé sur la CLI 0.174.0-alpha) ; traitement régional, Batch, Flex et fast mode invisibles dans les journaux, donc non tarifés. Aucun texte des journaux n'est lu ni recopié.
- `--copilot [dossier]` (optionnel, défaut `$COPILOT_HOME`, sinon `~/.copilot`) ajoute les journaux de GitHub Copilot CLI (`session-state/<session>/events.jsonl` et `history-session-state/`) via `scripts/mesure_copilot.py` : un appel par événement `session.usage_record` (compteurs dans `data.usage`, ou à plat dans `data`), dédoublonné sur tous les fichiers par (`sourceSessionId`, `sequence`) ; une session sans reçu est comptée par deltas de ses cumuls `session.shutdown` / `session.usage_checkpoint` (cumul en baisse : anomalie `cumul_en_baisse`, rien de compté). `inputTokens` contient le cache : entrée = input - cache lu - cache écrit. Modèles normalisés (`-1m` et `-internal` retirés, points remplacés par des tirets pour `claude-*` seulement). Coût en équivalent aux tarifs API publics (`claude-*` par `tarifs.json`, avec repli par famille opus / sonnet / haiku comme pour Claude Code, `gpt-*` par `tarifs-openai.json`, jamais la facture Copilot) ou `null` (listé dans `modeles_sans_cout`, exclu des totaux) ; `credits_aiu` (somme de `totalNanoAiu` / 10^9) affiché à part, sans conversion en dollars (aucune doc officielle de GitHub vérifiée) ; impact `null` (modèle hébergé par GitHub, paramètres inconnus) ; exclu de `--detail`. **Format observé sur Copilot CLI 1.0.129** (deux sessions, noms de champs et compteurs seulement) : les compteurs d'un reçu sont dans `data.usage` (à plat dans `data` chez ccusage et splitrail, forme encore lue), `session.usage_checkpoint` n'a pas de cumul par modèle, `session.model_change` peut valoir `auto` (jamais pris pour un modèle), et le cumul de `session.shutdown` égale la somme des reçus. La version de la CLI (`copilotVersion`) est reprise dans `versions_cli`. Aucun texte des journaux n'est lu.
- `--kilo [dossier]` (optionnel ; sans valeur, tous les forks VS Code trouvés : `Code`, `Code - Insiders`, `Cursor`, `Windsurf`, `VSCodium`, `Positron`, `Antigravity` sous `%APPDATA%`, `~/.config` ou `~/Library/Application Support`, plus `~/.vscode-server[-insiders]/data` ; avec une valeur, ce seul dossier `tasks`) ajoute les tâches de l'extension Kilo Code (`kilocode.kilo-code/tasks/<uuid>/ui_messages.json`) via `scripts/mesure_kilo.py` : un appel par entrée `api_req_started` (`tokensIn` hors cache, `tokensOut`, `cacheReads`, `cacheWrites`, `cost`), dédoublonné par (tâche, `ts`, index). Sont ignorées et comptées en anomalie : `text` vide (`texte_vide`) ou non JSON (`texte_illisible`), `partial` (`partiel`), compteurs nuls (`compteurs_nuls`) et `usage_missing`. Modèle = `modelInfo.modelId`, sinon `inconnu` avec l'anomalie `modele_absent` ; `api_conversation_history.json` (texte des conversations) n'est jamais ouvert. Coût : le `cost` rapporté par Kilo s'il est > 0, sinon l'équivalent aux tarifs API publics (`tarifs.json` ou `tarifs-openai.json`), sinon `null` (listé dans `modeles_sans_cout`, exclu des totaux) ; impact `null` (fournisseur inconnu) ; exclu de `--detail`. L'en-tête `kilo` du bilan liste les forks trouvés. **Format lu chez splitrail et ccusage, non observé** : aucun dossier de tâches de l'extension n'existait sur le poste de test, donc rien n'a été confronté à un vrai fichier (dont l'hypothèse que `tokensIn` exclut le cache). Kilo CLI (`~/.local/share/kilo/kilo.db`) n'est pas lu par `--opencode` : la base de la version observée n'a pas la table `session_v2` attendue (et ne contient aucune session) ; hors lot. Si `--kilo` ou `--copilot` ne trouve aucun dossier, un avertissement est écrit sur stderr et la source est écartée du bilan ; le script ne s'arrête (code 1) que si aucune autre source n'est demandée, comme pour une base OpenCode illisible.
- `--opencode [base]` (optionnel, défaut `$OPENCODE_DB`, sinon `~/.local/share/opencode/opencode.db`) ajoute les sessions OpenCode (module `scripts/mesure_opencode.py`, lecture seule de `session_v2`, `session_message` et du catalogue models.dev de `kv`, aucun texte lu). Le coût stocké par OpenCode fait foi (prix connu ou gratuit), contrôlé par un recalcul ; un prix absent donne un coût `null`, exclu des totaux et signalé, jamais 0. Les compactions sont des appels, et la ligne `reste` de chaque session porte les tokens que les messages n'expliquent pas (`appels: 0`). L'impact est qualifié `profil`, `proxy`, `local` ou non estimé, avec le PUE/WUE du provider quand il est connu (sinon d'après le nom : Google pour Gemini, défaut pour Mistral, DeepSeek et GLM, Anthropic pour tout autre nom) ; les modèles Ollama utilisent la durée mesurée et des hypothèses locales par défaut non mesurées (`--mix-local`, défaut `FRA`, et `impact-opencode.json`). La couverture est dans le champ `couverture` et sous la page HTML (aucun modèle estimé : la page le dit). `--detail` ne couvre pas OpenCode. La fusion de plusieurs PC refuse des bilans aux hypothèses locales différentes. Limites : agrégation parent/enfants non vérifiée, `/api/show` reporté, hébergeur parfois inconnu, mêmes débits par défaut pour tous les modèles locaux. Détail : [mesurer-couts.md](mesurer-couts.md#sessions-opencode---opencode).
- `--detail` ajoute le détail par projet, étape et rôle (section ci-dessous) ; `--config` (défaut `~/.claude/cost-kit/bilan-config.json`) le règle.
- `--dossier` limite aux dossiers de projet sous `--racine` (défaut `~/.claude/projects`) dont le nom encodé commence par celui du chemin donné (même encodage que `mesurer_couts.dossier_transcriptions`) : il couvre donc ce dossier et ses sous-dossiers, pas un dossier frère au nom plus long (`GitHub2` pour `GitHub`). Sans l'option, tous les projets du compte sont comptés.
- Les `*.jsonl` sont parcourus récursivement (sous-agents compris), un appel par `message.id` dédoublonné sur l'ensemble des fichiers retenus (première occurrence chronologique gardée), les messages synthétiques (`id == "<synthetic>"`) écartés.

Écrit `<mois>-<machine>.json` (schéma documenté dans le script, aucun contenu de transcription) puis les pages HTML correspondantes (une par langue, voir « Langues »), à partir du gabarit `skills/bilan-tokens/gabarit.html` : charte générique v2.1 (jetons CSS `--fond`, `--texte`, `--primaire`…, sombre d'abord, piles de polices de la charte sans appel réseau), un seul point d'injection (`const BILAN=…`), aucun chiffre ni chemin codé en dur dans la page — tout est calculé en JavaScript depuis le JSON.

### Page à votre propre charte

La variable d'environnement `AGENT_COST_KIT_GABARIT_BILAN` désigne un autre fichier de gabarit (chemin vers un `.html`) ; `scripts/bilan_tokens.py` l'utilise à la place de `skills/bilan-tokens/gabarit.html`. `~` est développé ; un chemin relatif se résout depuis le dossier courant au lancement du script : préférer un chemin absolu ou en `~/`. Le fichier doit être en UTF-8 et contenir le point d'injection `const BILAN=/*__BILAN__*/null;` tel quel. Sinon (fichier introuvable, dossier, autre encodage, point d'injection absent), le script s'arrête avec un message avant d'écrire le JSON ou la page. Marche à suivre : copier `gabarit.html`, y changer les jetons de couleur (bloc `JETONS charte`, et le pictogramme), puis définir la variable dans l'environnement du shell ou dans la clé `env` de `~/.claude/settings.json`. Sans la variable, le gabarit du plugin est utilisé. Le gabarit est autonome : le script n'y injecte que les données (`const BILAN=…`), aucune variable CSS ; une copie faite avant 0.20.1, avec ses jetons `--c-*`, reste donc valable telle quelle.

Avec un gabarit personnalisé, seule la page française est écrite, quel que soit `--langues` (le script l'annonce) : les catalogues de traduction suivent le texte du gabarit du plugin, pas celui de la copie. Les pages `.en.html` et `.de.html` d'une génération précédente ne sont pas supprimées.

Garder le bilan à la charte Wavestone : la version Wavestone de `skills/bilan-tokens/gabarit.html` est dans la copie privée `Aliquanto3/agent-cost-kit-wavestone`. La copier hors du plugin, par exemple dans `~/.claude/cost-kit/gabarit-wavestone.html` (une mise à jour du plugin écraserait une copie placée dans son dossier), puis définir la variable, par exemple dans `~/.claude/settings.json` :

```json
{ "env": { "AGENT_COST_KIT_GABARIT_BILAN": "~/.claude/cost-kit/gabarit-wavestone.html" } }
```

Le gabarit privé doit garder le point d'injection `const BILAN=/*__BILAN__*/null;`. Quand une version du kit ajoute une section au gabarit du plugin, la reporter dans la copie privée : sinon la page à l'ancienne charte ne l'affiche pas.

## Langues

Chaque bilan écrit trois pages : `<base>.html` (français), `<base>.en.html` (anglais) et `<base>.de.html` (allemand), reliées par un sélecteur de langue à drapeaux dans la barre de navigation, fixée en haut de l'écran. `--langues fr,en` restreint la liste (le français est toujours écrit ; `--langues fr` donne une seule page, sans sélecteur). Le JSON, lui, reste en français : les bilans de plusieurs PC se fusionnent comme avant.

- **Gabarit.** Il reste écrit en français, seule source. `skills/bilan-tokens/i18n/en.json` et `de.json` listent des paires [texte français exact, traduction], appliquées du plus long au plus court par `scripts/bilan_i18n.py`. Une paire dont le texte a disparu du gabarit fait échouer la génération : modifier une phrase du gabarit oblige à mettre les deux catalogues à jour. `tests/test_bilan_i18n.py` vérifie aussi qu'aucun texte français ne reste visible dans les pages traduites (liste `autorises` du catalogue pour les noms de skills et de fichiers en français) et que leurs scripts sont valides.
- **Données.** Les libellés d'étapes, de rôles, de statuts et le nom de la racine des dépôts sont traduits sur une copie du bilan (`LIBELLES` et `MOTIFS` de `bilan_i18n.py`) ; les noms de skills, de modèles et de dépôts restent tels quels. Les recommandations sont rédigées dans chaque langue (`RECOS`), avec les nombres et les montants au format de la langue (`1 234,5 $`, `$1,234.5`, `1.234,5 $`).
- **Ajouter une phrase au gabarit** : l'ajouter aussi à `en.json` et `de.json`, puis lancer `pytest tests/test_bilan_i18n.py`.

## Consolider plusieurs PC

```
python scripts/bilan_tokens.py --fusionner 2026-10-pc1.json 2026-10-pc2.json --out mesures/
```

**Plusieurs PC sans service.** Chaque PC lance son bilan avec `--out <dossier synchronisé>` (OneDrive, partage réseau) ; le nom `<mois>-<machine>.json` évite les collisions. `--fusionner <dossier>` prend les `<mois>-*.json` du dossier, sauf `*-consolide.json`, pour le mois de `--mois` s'il est donné, sinon pour l'unique mois présent (plusieurs mois sans `--mois` : code 2, avec la liste des mois trouvés). PowerShell ne développe pas les jokers pour Python, d'où cette option. Seuls les bilans mensuels `AAAA-MM-<machine>.json` (mois valide, schéma reconnu) sont retenus, triés par nom : les bilans de période, les autres JSON (avertissement) et `*-consolide.json` sont écartés ; ne nommez donc pas une machine `consolide`. `--fusionner a.json b.json` reste valable. Le dossier synchronisé contient des totaux par modèle, et par projet (noms de projets) avec `--detail`, jamais de transcription ; aucun service tiers n'est impliqué.

Refuse des bilans de périodes différentes (`mois`, `du`, `au`), la même machine en double, des mix électriques différents, ou un mélange de bilans « tous les projets » et de bilans limités à un dossier. Les dossiers des PC (chemins propres à chaque machine) sont recopiés dans le consolidé. Écrit `<mois>-consolide.json` (modèles sommés, liste des machines, total par machine) et sa page HTML, avec un bouton supplémentaire pour déplier le détail par PC. Quand une période `--du/--au` a été utilisée, le consolidé s'appelle `<du>_<au>-consolide`. Si **tous** les bilans ont un `detail`, il est fusionné (sommes recalculées, recommandations recalculées avec la config courante) ; sinon le consolidé n'en a pas et un avertissement le dit.

**Dédoublonnage par session.** Chaque bilan porte une clé `sessions` : identifiant de session → blocs de tokens par modèle (mêmes champs que `modeles`, aucun texte ni chemin). Quand un dossier de transcriptions est synchronisé entre deux PC, la même session y figure deux fois : à la fusion, une session présente dans plusieurs bilans n'est comptée qu'une fois (la première machine dans l'ordre des arguments), et la sortie signale le nombre de sessions en double et les machines concernées (ex. `1 session en double (a, b)`). Un bilan sans clé `sessions` (bilan antérieur) — ou avec une clé `sessions` vide — est fusionné tel quel (somme de ses `modeles`), avec un avertissement « dédoublonnage impossible pour <machine> ». Si une session en double a des modèles différents d'une machine à l'autre (synchronisation partielle), la copie de la première machine gagne et les modèles ignorés sont signalés en avertissement ; à modèles identiques, les appels et les tokens (entrée, sortie, cache écrit et lu) en plus de la copie écartée (session poursuivie sur l'autre PC) sont signalés de la même façon, avec leur nombre — relancer avec les bilans dans l'autre ordre si la copie écartée est la plus complète. Les blocs Codex/OpenCode/Copilot/Kilo ne sont pas des sessions : ils sont toujours sommés, hors dédoublonnage ; un dossier `~/.codex`, `~/.copilot` ou de tâches Kilo synchronisé entre deux PC serait donc compté deux fois (ne collecter ces sources que sur un PC). Sans session commune, les totaux restent la somme des bilans. Côté collecte, l'identifiant de session d'un appel est lu dans la transcription (`--detail`) ou repris du nom du fichier `*.jsonl` (du dossier parent pour un sous-agent) ; un appel sans identifiant (pas de `sessionId`) retombe dans la session de son fichier, donc `sessions` couvre tous les appels et la fusion n'en perd aucun.

## Détail par projet, étape et rôle

`--detail` ajoute au JSON un champ `detail` et à la page quatre sections : 04 par projet, 05 par étape, 06 par rôle, 07 recommandations. Le code est dans `scripts/bilan_detail.py`. Chaque appel est classé ainsi :

- **Projet.** Le dépôt est le premier segment du dossier de travail (`cwd`) sous un dossier parent de dépôts (`parents`, défaut `GitHub` et `dev`, sans tenir compte de la casse). On applique ensuite `alias` (préfixe de nom vers clé de dépôt), puis la clé du portfolio dont le nom est égal ou préfixe suivi de `-` ou `_` (la plus longue d'abord, pour les worktrees `depot-lot4`), sinon le nom tel quel, hors portfolio. Un dossier hors de tout parent, ou le parent lui-même, va dans « Racine des dépôts (sessions transverses) ».
- **Étape**, onze familles : cadrage du besoin, spécifications, architecture et plan, développement, relecture et tests, intégration et livraison, pilotage, recherche et documentation, outillage et mesure, contenus, échanges sans étape. Dans la session principale, le dernier skill invoqué (commande tapée ou outil `Skill`) vaut jusqu'au skill suivant ou à `/clear` ; une commande git ou gh de livraison l'emporte toujours ; sans skill, l'outil de l'appel décide (édition : développement, pytest ou ruff : tests, lancement d'agent : pilotage…). Pour un sous-agent, le type explicite (`dev-story`, `reviewer`, `second-avis`, `lookup`, `Explore`, `Plan`) décide ; sinon le skill qu'il exécute au moment de l'appel ; sinon les mots de sa description, puis de son premier prompt ; sinon le skill de la session qui l'a lancé ; sinon le développement.
- **Rôle.** L'orchestrateur (session principale) ou le type du sous-agent, avec la sous-clé `modèle · effort`.

Le JSON ne garde pas les appels : `detail.brut` contient des sommes par cellule (dimension, clé, sous-clé) et par modèle, plus le coût de chaque sous-agent arrondi au centime. C'est ce qui permet la fusion de plusieurs PC. Les blocs d'affichage (`projets`, `etapes`, `roles`, `orch`, `sous`, `total`) et les `recos` se recalculent depuis `brut`. Aucun texte de transcription n'en sort : seulement des noms de skills, de types d'agents et de dépôts ; les descriptions et premiers prompts des sous-agents servent au classement puis sont oubliés.

**Recommandations.** Huit, calculées en Python et affichées seulement si leur condition est remplie, triées par gain maximal décroissant (les neutres à la fin) : implémenter avec `dev-story` plutôt qu'un généraliste, simplifier la relecture, raccourcir le contexte de l'orchestrateur, quitter une version ancienne d'un modèle, faire le point d'un run dans une session neuve, et trois constats neutres (effort, amont, mesure). Les seuils sont des constantes nommées de `bilan_detail.py`.

**Config** `~/.claude/cost-kit/bilan-config.json` (absente : valeurs par défaut ; JSON invalide : erreur) :

```json
{
  "portfolio": {
    "url": "https://github.com/Aliquanto3",
    "fichier": "C:/chemin/vers/portfolio.json",
    "proprietaire": "Aliquanto3",
    "topic": "ai-portfolio"
  },
  "alias": {"ancien-nom-du-depot": "cle-du-depot"},
  "parents": ["GitHub", "dev"],
  "motif_experiences": "^(T\\d|Banc|banc|Test W)"
}
```

- `portfolio.fichier` : un `portfolio.json` au format du profil Aliquanto3 (`repos.<clé>.name`, `statuses.<topic>.fr`). `proprietaire` et `topic` servent à lire l'état (premier topic `status-*` connu) et la version (dernière release) par `gh repo list` ; si `gh` manque, échoue ou dépasse 30 s, le bilan continue sans état et avertit. Sans section `portfolio`, la page liste un dépôt par ligne, sans colonne État. `url` est le lien affiché.
- `motif_experiences` : description des sous-agents de bancs d'essai (recommandation « Mesurer reste rentable »).

Limites du classement :

- Un skill reste attribué jusqu'au suivant : le pilotage est surestimé après `avancement-run`, dont la session continue de compter comme pilotage même quand l'orchestrateur y relance des stories.
- La frontière entre familles voisines n'est fiable qu'à quelques pourcents près ; les ordres de grandeur le sont.
- La fusion applique la config courante aux états du portfolio et aux recommandations, mais le classement (projet, étape) a été fait à la collecte, avec la config de chaque PC.
- Seuls des noms de skills, de types d'agents et de dépôts sortent des transcriptions, jamais leur texte.
- Pas de période à cheval sur deux mois.

La sortie console signale aussi, seulement quand le cas se présente, un tarif repris d'une version plus ancienne et le nombre de changements de modèle dans un fil (détail avec `mesurer_couts.py`, voir [mesurer-couts.md](mesurer-couts.md)). Ni le JSON ni la page HTML ne les portent ; la fusion ne recompte pas les changements.

## Limites

- Rétention : Claude Code supprime par défaut les transcriptions de plus de 30 jours (`cleanupPeriodDays`). Un bilan dont la période commence avant cette limite est partiel : le script l'écrit sur stderr et ajoute `"avertissements": ["periode_avant_horizon"]` au JSON (clé absente sinon ; `--fusionner` reporte ceux des bilans fusionnés ; la page HTML ne change pas). `/cost-kit-install` propose de relever le délai à 180 jours.
- Transcriptions locales uniquement : un PC sans Claude Code dessus n'y figure pas.
- Le coût est un équivalent au tarif public de l'API, pas la facture d'un abonnement.
- Impact environnemental : `--methode impactia` (défaut, expérimental, PR EcoLogits #259 non fusionnée) compte l'input, la lecture du cache de 0 (borne basse) au prefill complet (borne haute) ; `--methode ecologits` ne compte que les tokens de **sortie** (borne basse). La méthode est écrite dans le JSON (`methode`) et dans la page ; `--fusionner` refuse des bilans de méthodes différentes (un bilan sans `methode`, d'avant 0.9.0, compte comme `ecologits`). Voir [impact-input-impactia.md](impact-input-impactia.md).

## Skill

`/bilan-tokens` (ou « bilan tokens », « combien de tokens ce mois », « consommation Claude Code du mois », « consolider mes PC ») lance le script, commente le résultat en quelques lignes et publie la page HTML.

## Revue

Revue du commit a9e2687 (2026-10-23), avec le second avis.

| Sévérité | Source | Constat | Suite |
|---|---|---|---|
| medium | second avis 1 | Pas de `<meta charset="utf-8">` : mojibake en `file://` | Corrigé |
| medium | second avis 2 | Fusion : portée (`dossier`) perdue, page « tous les projets » à tort | Corrigé : portée recopiée, mélange tous projets / dossier refusé. Chemins différents acceptés (un même dépôt a un chemin propre à chaque PC) |
| medium | second avis 3 | `cout_sans_cache` sans majoration long contexte (Haiku 5.5 ×5) ni inférence US | Corrigé : calcul par appel via `mc.couts`, test à valeurs fixes |
| medium | second avis 4 | `datetime.UTC` exige Python 3.11, docs promettent 3.10+ | Corrigé (`timezone.utc`) |
| medium | second avis 5 | `--dossier` en préfixe nu attrape les dossiers frères | Corrigé + test |
| medium | second avis 6 | Chemin et nom de machine dans la page | Rejeté : artefact privé, affichage voulu |
| low | second avis 7 | Mix non vérifié à la fusion | Corrigé (refus) |
| low | second avis 8 | Pas de test d'échappement `</` | Corrigé (test ajouté) |
| low | second avis 9 | Dossier, machine, identifiant de modèle inconnu injectés sans échappement en `innerHTML` | Corrigé (`esc`) |
| low | second avis 10 | Ordre à égalité d'instant dépendant de `rglob` | Corrigé (parcours trié) |
| info | revue | Complexité : `par_modele` et `sommer_blocs` en O(n), `ordre` linéaire sur quelques modèles seulement | Rien à corriger |
| info | revue | JS du gabarit exécuté sous Node (DOM simulé) sur le bilan réel d'octobre et sur une fusion : aucune erreur, 4,64 Md input, 15,1 M output, 1 665 $ | Vérifié |

### 0.16.0, passe 1 (2026-10-27, SHA revu c0d253d)

Revue après rebase sur `origin/master` (0.15.0), avec le second avis.

| Étiquette | Sévérité | Source | Constat | Suite |
|---|---|---|---|---|
| Important | medium | second avis 1 | Une balise `<command-name>` citée dans un texte utilisateur faisait d'un texte libre un « skill », repris comme sous-libellé d'étape dans le JSON | Corrigé : seul un nom plausible (`[\w:.-]{1,80}`) est retenu, aussi pour l'outil `Skill` ; test |
| Important | medium | second avis 2 | `projet()` prenait le premier parent : `/home/dev/GitHub/depot` donnait « GitHub » | Corrigé : premier parent suivi d'un segment qui n'est pas un parent (un sous-dossier `dev` d'un dépôt reste sans effet) ; tests |
| Nit | medium | second avis 3 | Base en retard de 5 commits | Traité par le rebase (conflits `CHANGELOG.md`, `plugin.json`, `README.md` résolus) |
| Nit | low | second avis 4 | `reco_effort` : division par un coût medium nul | Corrigé (garde) ; test |
| Nit | low | second avis 5 | `reco_implementation` avec une médiane `dev-story` nulle | Corrigé (garde) |
| Nit | low | second avis 6 | `relecture` déclenchée par un seul appel `reviewer` Opus | Rejeté : condition de la spec (plus de 50 % des appels sur Opus), sans seuil de gain demandé |
| Nit | low | second avis 7 | Motifs `DESC` non ancrés (`port` dans « report », « support ») | Corrigé pour `\bport` ; les autres restent ceux de la référence (frontière à quelques pourcents, voir Limites) |
| Nit | low | second avis 8 | `executer` non transmis depuis les commandes | Rejeté : injection exigée au niveau de `bilan_detail` et utilisée par les tests ; aucun test de commande n'a de propriétaire, donc aucun ne lance `gh` |
| Nit | low | second avis 9 | Double lecture des fichiers avec `--detail` | Accepté : 56 s de lecture sur 87 491 appels réels, classement 1,8 s |
| Nit | low | dev-story | `modele-ancien` en une seule recommandation pour tous les modèles ; part Opus non affichée dans `implementation-generaliste` ; à la fusion, classement figé par PC | Acceptés : présentation, et le classement ne peut se refaire sans les transcriptions |
| info | revue | Complexité : `skill_a` linéaire sur la chronologie d'une session (10 entrées au plus sur ce PC), agrégation en O(n) | Rien à corriger |
| info | revue | Bilan réel du 1er au 26 octobre (`--detail`) : JS des sections 04 à 07 exécuté sous Node sans erreur, 7 recommandations ; aucun `git push`, `Tu implémentes` ni `command-name` dans le JSON ; page sans `detail` identique au rendu de master (mêmes contenus sous Node) | Vérifié |

### Story 1.2, passe 1 (2026-12-13, SHA revu f94ddf5)

Revue du dédoublonnage par session à la fusion, avec le second avis. Les deux constats medium/high ont été reproduits par exécution avant correction.

| Étiquette | Sévérité | Source | Constat | Suite |
|---|---|---|---|---|
| Important | high | second avis 1 | `sessions: {}` (clé vide) : la contribution de la machine devenait une liste vide et tous ses tokens disparaissaient silencieusement du consolidé (reproduit : pcA `sessions:{}` + opus perdus) | Corrigé : clé vide traitée comme absente, repli sur la somme de `modeles` avec avertissement « dédoublonnage impossible pour <machine> (clé sessions vide) » ; test `test_fusion_sessions_vide_se_rabat_sur_modeles` |
| Important | medium | second avis 2 | Session commune avec modèles divergents (sync partiel) : la copie de la 2e machine était jetée sans signalement (reproduit : haiku de pcB perdu sans avertissement) | Corrigé dans le contrat « première machine gagne » : les modèles absents de la première copie sont désormais signalés en avertissement (« session <id> déjà comptée sur <machine> ; modèles ignorés sur <machine> : … ») ; test `test_fusion_session_commune_modeles_divergents_signales` |
| Nit | low | second avis 3 | Blocs Codex/OpenCode hors dédoublonnage, non documenté | Corrigé : documenté dans le paragraphe de fusion |
| Nit | low | revue | Paragraphe de fusion dupliqué dans le docstring du module (artefact de fusion) | Corrigé |

### Story 1.2, passe 2 (2026-12-13, SHA revu 7794e87, CI absente : branche non poussée)

Relecture du commit de la passe 1 et du diff complet `origin/master..HEAD` (branche à jour de `master`, aucun rebase nécessaire). Les corrections de la passe 1 ont été re-jouées par exécution : `sessions: {}` se rabat sur `modeles` avec l'avertissement « clé sessions vide » (opus de pc1 conservés, 2× comptés avec pc2 comme avant) ; session commune à modèles divergents signalée (« modèles ignorés sur b : claude-haiku-5-5 ») ; cas limites vérifiés à 3 machines (`1 session en double (a, b, c)`, totaux bons), ordre des arguments inversé (la première machine gagne toujours), `sessions` vide côté 2e machine ; garde-fous (machine en double, mois, période, mix, méthode, portée) toujours refusés par les tests existants.

| Étiquette | Sévérité | Source | Constat | Suite |
|---|---|---|---|---|
| Important | high | revue (reproduction) | `--detail` + message sans `sessionId` : `session` restait `None` (`setdefault` ne remplace pas une clé présente), l'appel était dans `modeles` mais hors de `sessions` et disparaissait silencieusement à la fusion (reproduit : 777 tokens d'entrée perdus, consolidé à 1100 au lieu de 1877) — même classe que le high du second avis, par la collecte cette fois | Corrigé : repli sur le nom du fichier quand l'identifiant lu est absent ou vide, `sessions` couvre alors tous les appels ; tests `test_collecte_detail_sans_sessionid_rabat_sur_le_fichier` et `test_fusion_detail_sans_sessionid_ne_perd_rien` (vérifiés rouges sans la correction) |
| Nit | low | revue | JSON malformé avec `sessions` qui n'est pas un objet (ex. liste non vide) : `AttributeError` avec traceback au lieu d'un message propre | Non corrigé (low, hors contrat : `charger_bilan` ne valide que le schéma) |
| info | revue | Complexité : boucle de fusion en O(blocs + machines² × sessions), le nombre de machines étant borné par le garde-fou « machine unique » | Rien à corriger |
| info | revue | `generer_cibles.py --verifier` OK ; 297 tests ciblés verts (`test_bilan_tokens`, `test_bilan_detail`, `test_bilan_opencode`, `test_impact_opencode`, `test_mesurer_antigravity`, `test_mesurer_codex`, `test_mesurer_vibe`, `test_mesure_codex`) | Vérifié |

### Story 1.2, passe 3 (2026-12-13, SHA revu 66c4361, CI absente : branche non poussée)

Relecture du commit de la passe 2 (66c4361) et du diff complet `origin/master..HEAD` (branche à jour de `master`, aucun rebase nécessaire). Corrections des passes 1 et 2 re-jouées par exécution, plus les cas limites voisins demandés (script jetable exécuté dans le worktree, supprimé ensuite).

Vérifications exécutées : `sessions: {}` → repli sur `modeles` avec « clé sessions vide » ; session commune à modèles divergents → avertissement (« session s1 déjà comptée sur pc1 ; modèles ignorés sur pc2 : claude-opus-5-5 », rejoué) ; `--detail` + message sans `sessionId` → rabattu sur le fichier, rien perdu à la fusion (rejoué aussi avec `sessionId` vide `""` : entrée consolidée 1700 = 1000 + 700) ; deux fichiers avec le même `sessionId` → une seule session, comptée une fois (300) ; 3 machines avec session commune → « 2 sessions en double (a, b, c) », totaux 550 ; session partagée seulement par b et c → « 1 session en double (b, c) », a non citée, totaux 510 ; bilan sans `sessions` + bilan neuf → « dédoublonnage impossible pour pc1 (JSON sans clé sessions) », somme sans dédoublonnage (1000) ; `sessions: null` traité comme absent ; JSON illisible → arrêt propre « illisible » ; `--detail` sans `--fusionner` → `sessions` couvre `modeles` (1111 = 1111) ; session à blocs vides côté 1re machine → 1re machine gagne (0) + avertissement, conforme au contrat ; garde-fous (machine en double, mois, période, mix, méthode, portée) toujours refusés. `generer_cibles.py --verifier` OK ; 280 tests ciblés verts (`test_bilan_tokens`, `test_bilan_detail`, `test_bilan_opencode`, `test_impact_opencode`, `test_mesure_codex`, `test_mesurer_antigravity`, `test_mesurer_vibe`).

| Étiquette | Sévérité | Source | Constat | Suite |
|---|---|---|---|---|
| Nit | low | revue (rejoué) | `sessions` qui n'est pas un objet (liste non vide) : `AttributeError` avec traceback au lieu d'un message propre | Laissé (low, hors contrat : `charger_bilan` ne valide que le schéma, `modeles` a le même comportement depuis master) |
| Nit | low | revue | JSON truqué à la main : blocs de `modeles` hors `sessions` et hors blocs Codex/OpenCode perdus silencieusement à la fusion | Laissé (low : impossible depuis la collecte, `sessions` couvre tous les appels depuis la passe 2 ; test `test_collecte_ecrit_la_cle_sessions` le vérifie) |
| Nit | low | revue | `par_machine` du consolidé garde les totaux complets de chaque machine (doublons inclus) : la somme des lignes par machine dépasse les totaux consolidés quand il y a des sessions en double | Laissé (présentation : « total par machine » = ce que chaque PC a collecté ; le message de doublons signale l'écart) |
| info | revue | Complexité : inchangée, O(blocs + machines² × sessions), nombre de machines borné par le garde-fou « machine unique » | Rien à corriger |
| info | revue | Aucun consommateur du JSON de bilan ne lit la clé `sessions` (grep plugins/skills/scripts/docs) ; clé additive, gabarit HTML et sorties inchangés | Vérifié |

Aucun constat Important (medium/high) réel restant à l'issue de cette passe : pas de correctif de code, commit de consignation seul.

### Story 1.2, passe 4 (2026-12-13, SHA revu f8b4678, session Vibe, sans second avis : delta de 15 lignes)

Relecture du diff `origin/master..f8b4678` en session Vibe. La passe 3 avait classé low le cas « session commune, mêmes modèles, appels en plus sur la copie écartée » ; il est en fait **medium** : c'est la perte silencieuse de tokens, le cas normal d'un dossier synchronisé où la session est poursuivie sur l'autre PC (l'avertissement ne regardait que les noms de modèles).

- Important, medium : la fusion écarte la copie non retenue d'une session commune sans un mot dès que les modèles sont identiques (pc1 = 10 appels / 1000 tokens, pc2 = 5 / 500 → consolidé 10 / 1000, aucun avertissement, vérifié à la main avant correctif). Corrigé : `blocs_vus` garde les blocs de la copie retenue et l'écart d'appels par modèle est signalé avec son nombre et le conseil de relancer dans l'autre ordre. Contrat inchangé (la première machine gagne). Test `test_fusion_session_commune_poursuivie_signale_les_appels_ignores` (avertissement, total 10, puis 15 dans l'ordre inverse).
- Nits, low (laissés, inchangés) : `par_machine` garde les totaux complets de chaque machine ; JSON truqué à la main hors `sessions` ; `sessions` non-objet → traceback.

Tests : `tests/test_bilan_tokens.py` 29 passed ; 288 tests ciblés verts ; `generer_cibles.py --verifier` : cible Antigravity conforme (21 fichiers).
