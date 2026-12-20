---
title: "0.36.0 — preuve avant / après, recentrage sur ce que le natif ne fait pas, essai en une commande"
status: validated
date: 2026-12-20
source: "Pistes d'inspiration de docs/veille-concurrence-2026-12-20.md, plan validé par Anaël le 2026-12-20 (arbitrages 1 à 5 : tout en A ; 2 précisé en A2)"
---

# 0.36.0 — preuve avant / après, recentrage, essai en une commande

La veille du 2026-12-20 range le kit parmi dix outils qui mesurent ou réduisent le coût des agents de code. Aucun ne prescrit une méthode justifiée par des mesures de qualité de revue, et c'est l'atout à garder. Mais les concurrents font mieux sur quatre points : faire vérifier le gain par l'utilisateur sur ses propres sessions (CodeBurn), publier leurs chiffres avec un protocole et des intervalles (caveman, TokenEconomizer), s'essayer en une commande (`npx ccusage`), et appliquer leurs conseils de façon réversible (CodeBurn `--apply` / `undo`, Token Optimizer `apply-safe`). Enfin, `/usage` couvre désormais la session principale : le kit doit renvoyer vers lui et se concentrer sur ce que `/usage` ne fait pas.

Ce lot part de `master` **après la fusion du lot 0.35.0** (arbitrage 1A) : les stories 1.1 (`scripts/contexte_fixe.py`, `tarif_appel`) et 1.3 (README réécrit en anglais, `README.fr.md`, `site/`) de ce lot sont des prérequis. Le lot 0.36.0 ne copie pas la compression des sorties shell (rtk, environ 2,7 % de gain mesuré par la veille d'Anaël).

Correspondance avec les pistes de la veille : 2.1 = piste 1, 2.2 = piste 2, 2.3 = piste 5, 2.4 = piste 6, 2.5 = piste 3, 2.6 = piste 4.

## Faits vérifiés sur `master` (1db0873, 2026-12-20)

Relevés **avant** le lot 0.35.0, qui modifie `scripts/mesurer_couts.py` (`tarif_appel`) et ajoute `scripts/contexte_fixe.py` : chaque story les revérifie sur sa base au lancement, et l'orchestrateur transmet les écarts à `dev-story`.

- `mesurer_couts.py` lit `timestamp`, `cwd` et `sessionId` de chaque entrée, jamais `gitBranch`. Aucune option de période (ni `--depuis`, ni `--jours`). La « story » de `docs/mesurer-couts.md` est l'**arbre d'agents** (racine de profondeur 1 et descendants, `arbres.csv`) ; dans la chaîne du kit, `dev-story`, `second-avis` et `reviewer` sont trois arbres distincts d'une même story.
- `mesurer_couts.py` n'utilise que la bibliothèque standard, importe `mesure_codex` et `mesure_opencode` (dossier `scripts/`) et lit `plugins/couts-session/donnees/tarifs.json` au chargement (repli `donnees/tarifs.json`). Pas d'en-tête PEP 723, pas de `pyproject.toml`.
- `file_prs.py` ne relie pas story, branche et PR : il reçoit des numéros de PR et les fusionne dans l'ordre par `gh`.
- **Aucune donnée brute des 109 stories n'est versionnée** ; seules existent `bancs/resultats/0.33.0/journal.csv` et les tableaux de `docs/mesures.md` et `bancs/README.md`. Aucun intervalle n'est publié pour les chiffres de tête, sauf celui de T21 dans le `CHANGELOG.md` (0.31.1). Le chiffre « 80 % du coût » (README, ligne du cache) n'a pas de ligne source dans `docs/mesures.md`.
- Ni le README, ni `docs/couts-session.md`, ni `docs/mesures.md` ne citent `/usage`.
- Outils des agents : `dev-story` et `reviewer` ont Read, Edit, Write, Grep, Glob, Bash, PowerShell, LSP ; `second-avis` et `lookup` ont Read, Grep, Glob, Bash.

## Story 2.1 — Comparer deux périodes (piste 1)

Fichiers : `scripts/mesurer_couts.py`, `scripts/stats_kit.py` (nouveau), `tests/test_mesurer_comparer.py` et `tests/test_stats_kit.py` (nouveaux), `docs/mesurer-couts.md` (section « Vérifier le gain sur ses propres sessions »). Les cibles Vibe et Antigravity sont régénérées par `scripts/generer_cibles.py` si une source change ; la ligne `scripts/mesurer_couts.py" … $ARGUMENTS` de `commands/mesurer-couts.md` ne bouge pas.

But : que l'utilisateur voie son propre gain, au lieu de croire celui du README.

- `--du AAAA-MM-JJ` et `--au AAAA-MM-JJ` (bornes incluses, date locale du premier appel de l'arbre) filtrent les arbres d'agents.
- `--comparer A B`, où A et B s'écrivent `AAAA-MM-JJ..AAAA-MM-JJ`. `--avant-apres AAAA-MM-JJ` en est le raccourci : A = les 30 jours avant la date, B = de la date à aujourd'hui. La date d'installation du kit n'est pas devinée : la doc dit de prendre celle du commit qui a ajouté `.claude/cost-kit/` (`git log --diff-filter=A --format=%as -- .claude/cost-kit | tail -1`).
- Par période : nombre d'arbres de plus d'un appel, coût médian par arbre avec son intervalle à 95 % (bootstrap de la médiane, `scripts/stats_kit.py`), étendue, coût total, coût médian par type d'agent ; puis l'écart B − A et le rapport des médianes A / B, présenté comme une indication, sans intervalle.
- `stats_kit.intervalle_mediane(valeurs, niveau=0.95, tirages=2000, graine=0)` : déterministe (graine fixe), bibliothèque standard, Python 3.10 ; rend `None` sous 10 valeurs (sous 10, le bootstrap de la médiane ne rééchantillonne que quelques valeurs observées et sous-couvre). Sous 10 arbres, la période affiche son étendue et « n < 10 » au lieu de l'intervalle ; sous 5 arbres, « échantillon trop petit (n = k) » et aucun rapport.
- Une ligne fixe : « Compare le coût, pas la qualité ; les deux périodes n'ont pas forcément des stories de même taille. »
- Sorties : section `## Avant / après` de `resume.md` et `comparaison.json` dans `--out`. Sans `--comparer` ni `--avant-apres`, les sorties existantes ne changent pas à l'octet.

Critères :
- Étant donné une fixture de 10 arbres en novembre (médiane 10 $) et 10 en décembre (médiane 2,50 $), quand on lance `--comparer 2026-11-01..2026-11-30 2026-12-01..2026-12-31`, alors le rapport donne n = 10 de chaque côté, les deux médianes, un rapport de 4,0 et un intervalle par période.
- Étant donné une période de 7 arbres, alors elle affiche son étendue et « n < 10 », sans intervalle, et le rapport des médianes reste affiché.
- Étant donné une période de 3 arbres, alors elle affiche « échantillon trop petit (n = 3) » et aucun rapport, code de sortie 0.
- Étant donné `--avant-apres 2026-12-01` lancé le 2026-12-20, alors A = 2026-11-01..2026-11-30 et B = 2026-12-01..2026-12-20.
- Étant donné les mêmes valeurs et la même graine, alors `intervalle_mediane` rend deux fois le même intervalle.
- Les tests existants de `mesurer_couts.py` restent verts sans changement.

## Story 2.2 — Renvoyer vers `/usage`, recentrer le message (piste 2, arbitrage 4A)

Fichiers : `docs/couts-session.md`, `docs/mesurer-couts.md` (introduction), `README.md` et `README.fr.md` (section des outils de mesure). Documentation seule : la bande `couts-session` ne change pas, et ni les commandes ni les gabarits (sources des cibles Vibe et Antigravity) ne sont touchés.

- Une sous-section « Ce que `/usage` fait déjà, ce que le kit ajoute », en deux colonnes. `/usage` : coût et cache de la session principale, part par skill, sous-agent, plugin et MCP, recommandations et touche `f`. Le kit : cache et expirations **des sous-agents**, coût **par story** et par rôle, contrefactuel de l'autre durée de cache (5 min ou 1 h ; le kit n'a pas de contrefactuel « autre modèle », corrigé le 2026-12-20), empreinte carbone, comparaison avant / après (2.1), plusieurs harnais. Chaque affirmation sur `/usage` cite `https://code.claude.com/docs/en/costs`, revérifiée sur la page le jour de la story (par un agent de lecture web), avec sa date de relevé ; ce que la page ne confirme pas est retiré.
- `docs/couts-session.md` : pour la session principale seule, `/usage` suffit ; la bande sert au détail par sous-agent et au carbone.
- Vibe, Antigravity, Codex et OpenCode n'ont pas `/usage` : leur doc et leurs cibles ne changent pas.

Critères :
- Étant donné les deux README et `docs/couts-session.md`, alors chacun cite `/usage` une fois au moins, avec le lien de la doc officielle.
- Étant donné `scripts/generer_cibles.py --verifier`, alors il passe sans régénération (aucune source de cible touchée).

## Story 2.3 — Effectifs et intervalles des chiffres de tête (piste 5, arbitrage 5)

Fiche courte (taille M). Fichiers : `scripts/intervalles_mesures.py` (nouveau, importe `stats_kit`), `tests/test_intervalles_mesures.py`, `docs/mesures.md` (colonne n et intervalle, paragraphe de méthode), `README.md`, `README.fr.md`, `site/index.html` si un chiffre change.

Constat qui borne la story : les données brutes des 109 stories ne sont pas versionnées. On ne calcule donc un intervalle que là où des valeurs par story ou par essai sont publiées (tableaux de `docs/mesures.md` et `bancs/README.md`, `bancs/resultats/`). Ailleurs, on donne l'effectif et l'étendue observée.

- `intervalles_mesures.py` lit un fichier de valeurs déclaré (`bancs/valeurs-tete.csv`, nouveau : `chiffre,source,valeur`, une ligne par story ou par essai, recopiée des tableaux sources avec le lien vers la ligne) et écrit pour chaque chiffre : n, médiane, étendue, intervalle à 95 % si n ≥ 10 (`stats_kit`, même règle que 2.1). La table de `docs/mesures.md` est régénérée entre deux marqueurs ; un test échoue si elle est périmée.
- Chaque chiffre de tête des README tels que livrés par la story 1.3 du lot 0.35.0 (anglais et `README.fr.md` ; au 2026-12-20 : 4 à 5 fois, 36 à 47 %, 28 à 30 %, 78 à 86 %, 0,31 à 0,36 $, 2,36 $ / 16,57 $, 80 % du coût), et ceux de `site/index.html`, porte son effectif, par exemple « (n = 3 dépôts) », et renvoie à sa ligne de `docs/mesures.md`.
- Un chiffre dont la source ne permet ni intervalle ni effectif clair est reformulé avec ce qu'on sait. Il est **listé dans la description de la PR pour Anaël avant la fusion** (arbitrage 5). C'est déjà le cas de « 80 % du coût », à sourcer ou retirer.
- Méthode écrite dans `docs/mesures.md` : bootstrap de la médiane, 2 000 tirages, graine 0, valeurs individuelles et non des moyennes de moyennes, et rappel que les bancs sont des indications.

Critères :
- Étant donné `bancs/valeurs-tete.csv`, quand on lance le script, alors la table de `docs/mesures.md` est identique à sa sortie (test de péremption).
- Étant donné un chiffre de n = 3, alors la table affiche son étendue et « n < 10 », sans intervalle.
- Étant donné le README livré, alors chaque chiffre de tête est suivi de son effectif et lié à une ligne de `docs/mesures.md` qui le contient.

## Story 2.4 — Essai en une commande, sans installer le plugin (piste 6, arbitrage 3A)

Fiche courte (taille M). Fichiers : `pyproject.toml` (nouveau), `scripts/mesurer_couts.py` (lecture de `tarifs.json`, sans changer le comportement depuis le dépôt), `tests/test_uvx_paquet.py`, `.github/workflows/ci.yml` (une étape), `README.md`, `README.fr.md`, `docs/mesurer-couts.md`, `REVIEW.md` (invariant du paquet).

- Commande cible, depuis l'URL GitHub seulement (pas de PyPI) : `uvx --from git+https://github.com/Aliquanto3/agent-cost-kit@v0.36.0 agent-cost-kit-mesurer --projet .`
- `pyproject.toml` : `[build-system]` hatchling ; paquet sans dépendance tierce, `requires-python >= 3.10` (invariant de `REVIEW.md`), script `agent-cost-kit-mesurer` qui appelle `mesurer_couts.main`. La racine du dépôt a plusieurs dossiers de premier niveau : pas d'auto-découverte, la roue liste explicitement `scripts/mesurer_couts.py`, `scripts/mesure_codex.py` et `scripts/mesure_opencode.py` comme modules de premier niveau (leurs imports mutuels restent valides) ; les autres scripts ne sont pas embarqués. Le dépôt reste utilisable comme avant : `uv run --no-project` (`REVIEW.md`) n'est pas affecté par le nouveau `pyproject.toml`, et la story le vérifie sur la commande de `commands/mesurer-couts.md`.
- `tarifs.json` : une seule source, `plugins/couts-session/donnees/tarifs.json`, copiée dans la roue par `force-include` de hatch, jamais dupliquée dans le dépôt. Installé, `_RACINE_SCRIPT` (`parent.parent`) pointe dans `site-packages` : la lecture cherche d'abord à côté du module (`Path(__file__).parent / "tarifs.json"`), puis aux chemins actuels, et l'erreur finale nomme les chemins essayés.
- La version du paquet est celle de `.claude-plugin/plugin.json`, et un test vérifie l'égalité.
- CI : une étape construit la roue, l'installe dans un environnement vide et lance `agent-cost-kit-mesurer --help`, sur les OS de la matrice de `ci.yml` (Ubuntu et Windows).
- README : un encadré « Essayer en 30 secondes » en tête de l'installation, avec la commande épinglée sur le tag et ce qu'elle lit (transcriptions locales, rien envoyé). 2.4 est la dernière story et porte la version : le tag `v0.36.0` est posé à la release qui suit sa fusion, avant toute annonce ; la CI teste la roue construite depuis la branche, pas l'URL.

Critères :
- Étant donné la roue construite, quand on lance `agent-cost-kit-mesurer --help` hors du dépôt, alors l'aide s'affiche, code 0.
- Étant donné une fixture de transcriptions, alors le script installé et `scripts/mesurer_couts.py` produisent un `agents.csv` identique.
- Étant donné `pyproject.toml` et `plugin.json` de versions différentes, alors le test échoue.

## Story 2.5 — Audit réversible du contexte fixe des sous-agents (piste 3, arbitrage A2)

Fiche courte (taille M, à risque : elle écrit des fichiers d'agents). Spec relue avant le code. Après la fusion de la PR #108 (story 1.1 du lot 0.35.0). Fichiers : `scripts/contexte_fixe.py` (options `--proposer`, `--appliquer`, `--annuler`), `tests/test_contexte_fixe_appliquer.py`, `docs/mesurer-couts.md` (section du contexte fixe créée par 1.1).

Fait qui fonde l'arbitrage (doc officielle, https://code.claude.com/docs/en/sub-agents et https://code.claude.com/docs/en/plugins-reference, relevé le 2026-12-20) : les agents d'un plugin sont nommés `<plugin>:<agent>` ; un `.claude/agents/lookup.md` de projet crée un agent `lookup` distinct, il ne remplace pas `agent-cost-kit:lookup`. Aucun réglage documenté ne retire un outil à un seul agent de plugin. Arbitrage A2 d'Anaël (2026-12-20) : appliquer seulement là où c'est efficace, proposer ailleurs.

- `--proposer` : pour chaque agent observé sur la période (identifiant tel qu'appelé, `agentType` des transcriptions), les outils de sa liste `tools:` qu'il n'a jamais appelés sur au moins 10 exécutions, avec le gain estimé sur 30 jours (formule de coût de la story 1.1). Sous 10 exécutions : « pas assez d'exécutions, n = k », rien de proposé. Chaque agent est classé par origine : **projet** (`.claude/agents/` du dépôt mesuré), **utilisateur** (`~/.claude/agents/`), **plugin** (identifiant `<plugin>:<agent>`), ou **introuvable**. Sortie Markdown et JSON dans `mesures-couts/` seulement.
- Agents **plugin** (dont ceux du kit) : proposition seule. Le rapport donne la liste `tools:` resserrée, le gain, et dit qu'une copie dans `.claude/agents/` ne remplacerait pas l'agent appelé ; pour le kit, il renvoie à une issue ou une story du kit. Jamais d'écriture.
- `--appliquer AGENT` : seulement pour un agent d'origine **projet** ou **utilisateur** ; refus (code 2) pour **plugin** ou **introuvable**, avec la raison. Il modifie la ligne `tools:` du fichier lui-même, et rien d'autre (octets du reste du fichier identiques, fins de ligne comprises). Aperçu par défaut (diff de la ligne) ; `--oui` pour écrire.
- Sauvegarde avant toute écriture : `.claude/cost-kit/sauvegardes/` du projet (pour un agent utilisateur, `~/.claude/cost-kit/sauvegardes/`), nom `<agent>-AAAAMMJJ-HHMMSS[-N].md` sans jamais écraser une sauvegarde existante. Un `journal.json` à côté garde, par chemin d'agent, la sauvegarde de **l'état d'origine** (avant la première application) et l'empreinte SHA-256 du fichier écrit.
- Un agent déjà resserré par l'outil (entrée au journal) n'est pas resserré de nouveau : `--appliquer` refuse (code 2) et demande `--annuler` d'abord. Ainsi `--annuler` rend toujours l'état d'origine de l'utilisateur.
- `--annuler AGENT` : restaure l'état d'origine et retire l'entrée du journal. Refus (code 2), sans rien toucher, si le fichier a été modifié depuis l'application (empreinte différente) ; `--forcer` restaure quand même, après avoir sauvegardé la version modifiée.
- Garde-fous : `Read` n'est jamais retiré ; un outil cité dans le corps de la consigne de l'agent n'est pas retiré ; un agent sans ligne `tools:` (il hérite de tous les outils) n'est pas modifié, le rapport le dit ; le rapport dit « aucun usage observé », jamais « inutile ».

Critères :
- Étant donné 12 exécutions d'un agent de projet `lecteur` dont `tools:` liste Read, Grep, Bash et qui n'appelle jamais `Bash`, quand on lance `--proposer`, alors `Bash` est proposé au retrait et `Read` ne l'est pas.
- Étant donné 8 exécutions seulement, alors rien n'est proposé et le rapport donne n = 8.
- Étant donné 12 exécutions de `agent-cost-kit:lookup`, alors le rapport propose sa liste resserrée, classe l'agent « plugin », et `--appliquer agent-cost-kit:lookup --oui` sort avec le code 2 sans rien écrire.
- Étant donné `--appliquer lecteur --oui` puis `--annuler lecteur`, alors `.claude/agents/lecteur.md` est identique à l'octet à l'original, et le journal n'a plus d'entrée pour lui (la sauvegarde reste dans `sauvegardes/`).
- Étant donné un deuxième `--appliquer lecteur --oui` sans `--annuler`, alors il sort avec le code 2 et le fichier ne change pas.
- Étant donné le fichier modifié à la main après application, alors `--annuler` sort avec le code 2 sans rien toucher ; avec `--forcer`, l'original est restauré et la version modifiée sauvegardée.
- Étant donné `--appliquer` sans `--oui`, alors aucun fichier n'est écrit.

### Précisions de 2.5 après la relecture de sa spec (2026-12-20, `second-avis` Haiku, base b5eadd8)

Décisions techniques de l'orchestrateur ; elles complètent les puces ci-dessus et l'emportent en cas d'écart.

- **Identifiant** : l'`agentType` vient du `agent-<id>.meta.json` (comme dans `mesurer_couts.agents_du_projet`), pas du `.jsonl`. Sans `.meta.json`, l'agent est « introuvable » : rien de proposé ni d'appliqué. `MAIN` est exclu.
- **Origine** : projet si un `.claude/agents/*.md` du dépôt a un `name:` de front matter égal à l'identifiant (le projet prime sur l'utilisateur, comme dans Claude Code) ; sinon utilisateur (`<accueil>/.claude/agents/*.md`) ; sinon plugin si l'identifiant contient `:` ; sinon introuvable. Option `--accueil DOSSIER` (défaut `Path.home()`) : les tests n'écrivent jamais dans le vrai `~`.
- **Ce qui est écrit** : la liste `tools:` d'origine moins les outils proposés au retrait, dans l'ordre d'origine, recalculée au moment de `--appliquer` sur la même période (`--jours`, `--fin`). Sous 10 exécutions, ou rien à retirer : refus (code 2). La liste écrite n'est jamais vide (`Read` gardé).
- **Format pris en charge** : seulement une ligne `tools:` dans le front matter (entre les deux `---` du début), en chaîne à virgules ou en liste `[a, b]`. Liste en bloc (`- Bash` sur les lignes suivantes), entrée avec parenthèses (`Bash(git:*)`) ou front matter illisible : proposition seule, `--appliquer` refuse (code 2) en nommant le format. Une ligne `tools:` dans le corps n'est jamais touchée.
- **Octets** : lecture et écriture en octets ; BOM, fins de ligne (CRLF ou LF) et séparateurs conservés ; seule la valeur de `tools:` change. Critères ajoutés : un fichier CRLF avec BOM ressort identique hors de la valeur, et `--annuler` le rend identique à l'octet.
- **Ordre et atomicité** (REVIEW.md §4) : 1) sauvegarde créée en exclusif (`open(..., "xb")`, suffixe `-N` en cas de collision) ; 2) contenu nouveau calculé et haché ; 3) `journal.json` écrit (temporaire puis `os.replace`) avec la sauvegarde d'origine et l'empreinte attendue ; 4) fichier d'agent remplacé (temporaire puis `os.replace`). `--annuler` restaure par copie d'octets atomique.
- **Gain estimé** : les transcriptions ne donnent pas le poids d'un outil. Le gain est une estimation par un ordre de grandeur de taille de schéma par outil intégré (table dans le script, source et « non mesuré » écrits à côté), multiplié par les appels de l'agent sur la période et le prix de lecture du cache (`tarif_appel`, garde si `None`), ramené à 30 jours, affiché en fourchette et marqué « estimation ».
- **Agents de plugin** : liste resserrée = outils appelés ∪ {Read} ; si la définition est trouvée sous `<accueil>/.claude/plugins/**/agents/<agent>.md`, sa liste `tools:` d'origine sert de base, sinon le rapport le dit.
- **Codes** : 0 succès ; 1 aucune transcription (mode rapport existant et `--proposer`, `--appliquer`) ; 2 refus, avec la raison sur stderr. `--annuler` ne lit pas les transcriptions.
- **Cas d'erreur couverts par des tests** : journal absent (« rien à annuler », code 2), journal illisible (code 2, rien écrit), fichier d'agent disparu (code 2 ; `--forcer` le restaure), collision de nom de sauvegarde, agent sans `.meta.json`, deux fichiers projet et utilisateur de même nom (le projet est choisi).
- **Risque résiduel accepté** : un outil utile mais rare, ou appelé sans être nommé dans la consigne (Bash pour `git`), peut être proposé au retrait. D'où l'aperçu par défaut, le seuil de 10 exécutions, la mention « aucun usage observé » et l'annulation ; la doc le dit.

## Story 2.6 — Coût par PR fusionnée ou abandonnée (piste 4)

Fiche courte (taille M). Fichiers : `scripts/mesurer_couts.py` (nouvelle sortie `branches.csv`), `scripts/cout_par_pr.py` (nouveau), `tests/test_cout_par_pr.py`, `docs/mesurer-couts.md`.

- `mesurer_couts.py` : nouveau fichier `branches.csv` (`session`, `agent`, `branche`), `branche` lue dans `gitBranch` de la première entrée de chaque agent (présent dans les transcriptions de sous-agents, worktrees compris, vérifié sur 200 fichiers le 2026-12-20). `agents.csv`, `arbres.csv` et `resume.md` ne changent pas (sorties figées, `REVIEW.md` §1). `gitBranch` absent ou valant `HEAD` (tête détachée) : branche vide.
- `cout_par_pr.py` : lit `agents.csv` et `branches.csv`, regroupe par branche les agents des sessions du projet, puis rattache chaque branche à sa PR par `gh pr list --state all --limit 1000 --json number,headRefName,state,mergedAt,createdAt,title` (un seul appel ; si la réponse atteint la limite, le rapport le signale) ; `--hors-ligne FICHIER` pour un JSON enregistré, utilisé par les tests. Par PR : état (fusionnée, fermée sans fusion, ouverte), coût, nombre d'agents, passes de revue.
- Synthèse en quatre catégories exclusives : **fusionné**, **abandonné** (PR fermée sans fusion), **en cours** (PR ouverte), **sans PR** (branche sans PR connue, rangée à part : travail local, PR supprimée ou hors limite). Part abandonnée = abandonné / (fusionné + abandonné). Les 5 PR les plus chères de chaque état. La branche principale (`master`, `main`) est rangée à part, « orchestration et hors story ».
- Une branche réutilisée par deux PR successives est rattachée à la plus récente dont la date de création précède le premier appel de l'agent.

Critères :
- Étant donné une fixture de 3 branches (une fusionnée, une fermée sans fusion, une sans PR) et un JSON de PR enregistré, alors chaque coût tombe dans sa catégorie et la part abandonnée est exacte au centime.
- Étant donné un JSON de PR de exactement 1 000 entrées, alors le rapport signale que la limite est atteinte.
- Étant donné des agents sur `master`, alors leur coût n'entre ni dans le fusionné ni dans l'abandonné.
- Étant donné une transcription sans `gitBranch`, ou avec `HEAD`, alors sa `branche` est vide dans `branches.csv` et l'agent est compté « sans branche ».
- Les tests existants de `mesurer_couts.py` restent verts sans changement.

## Vagues et chaîne

- Base : `master` après fusion du lot 0.35.0. Une branche et une PR par story ; la fiche de veille et cette spec vont dans la PR `docs/spec-0.36.0`.
- Vagues par fichiers touchés (second avis du 2026-12-20 : 2.1 et 2.2 touchaient tous deux `docs/mesurer-couts.md`, 2.4 et 2.6 tous deux `mesurer_couts.py`) : V0 = 2.1 · 2.5 ; V1 = 2.2 · 2.6 ; V2 = 2.3 ; V3 = 2.4. Dans une vague, chaque story n'écrit que sa propre section de `docs/mesurer-couts.md` (2.5 : section du contexte fixe créée par 1.1 ; 2.1 et 2.6 : sections nouvelles ; 2.2 : introduction). Dépendances : tout ← lot 0.35.0 fusionné ; 2.2 ← 2.1 ; 2.6 ← 2.1 (`mesurer_couts.py`) ; 2.3 ← 2.1 (`stats_kit`) ; 2.3 ← 2.2 (README) ; 2.4 ← 2.3 (README) ; 2.4 ← 2.6 (`mesurer_couts.py`).
- Chaîne : `dev-story` (Sonnet) → `second-avis` (Haiku) → `reviewer` (Opus). 2.2 en revue Sonnet (documentation seule). 2.5 : spec relue avant le code (story à risque), revue Opus.
- Version 0.36.0 portée par la dernière story fusionnée : `.claude-plugin/plugin.json`, manifestes Vibe et Antigravity, `CHANGELOG.md`, README FR et EN, comme l'exige `REVIEW.md`. Tag annoté `v0.36.0` et release GitHub à la fin du lot (projet `ai-portfolio`).
- Devis : 1,2 à 2,4 $ par story mesurés avec le kit, soit 10 à 17 $ pour le lot, fiches et relectures comprises.

## Arbitrages d'Anaël (2026-12-20)

1. **A** : le lot part de `master` après fusion du lot 0.35.0, en version 0.36.0.
2. **A2** (après vérification de la doc : une copie de projet ne remplace pas un agent de plugin) : 2.5 applique avec sauvegarde et annulation sur les agents de projet et d'utilisateur, et propose seulement pour les agents de plugin.
3. **A** : `uvx` depuis l'URL GitHub, pas de PyPI.
4. **A** : bande `couts-session` inchangée, seuls la doc et le message changent.
5. **A** : un chiffre de tête fragile est reformulé avec son effectif et signalé dans la PR avant fusion.

## Revue de la spec

### Passe 1 (2026-12-20, `second-avis` Haiku, base 1db0873)

2 high, 9 medium, 5 low, tous repris : surcharge de projet sans effet sur un agent de plugin (vérifié dans la doc, d'où l'arbitrage A2) ; `gh pr list` limité à 30 par défaut ; catégorie « abandonné » vide par construction ; faits relevés avant le lot 0.35.0 ; conflits de fichiers dans V0 et V2 ; exclusion de `/usage` des cibles impossible sans changer le générateur (2.2 réduite à la doc) ; paquet sans `[build-system]` ni découverte possible, `_RACINE_SCRIPT` faux une fois installé ; CI sur deux OS, pas trois ; sauvegardes écrasables et annulation vers un état intermédiaire ; bootstrap de la médiane sous 10 valeurs ; colonne ajoutée à une sortie figée ; critère « dépôt identique » contradictoire ; `/usage` à revérifier en ligne ; liste des chiffres à prendre sur les README de 1.3 ; Python 3.10 ; tag cité avant d'exister.

## Hors lot

- Compression des sorties shell (rtk).
- Publication sur PyPI (arbitrage 3A).
- Retrait du total de la session principale dans la bande `couts-session` (arbitrage 4A).
- Regroupement du coût par story sur la branche dans la comparaison de 2.1 : possible une fois `branches.csv` de 2.6 livré, à décider après mesure.
- Resserrer les listes `tools:` des agents du kit lui-même : story du kit, après les propositions de 2.5 sur des données réelles.
- Vibe, Antigravity, Codex et OpenCode pour 2.1, 2.5 et 2.6.
