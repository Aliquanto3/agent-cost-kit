---
title: "agent-cost-kit : prise en charge d'OpenCode (coût et impact)"
status: validée avec amendements (revue du 2026-12-10, section « Amendements » en fin de fichier, qui l'emporte sur le corps)
date: 2026-12-10
source: "OpenCode 2.4.5 : base opencode.db, binaire opencode-cli et catalogue models.dev v4 en cache, mesurés sur le poste Windows d'Anaël ; demande du 2026-12-10"
---

# Prise en charge d'OpenCode

Version cible : **0.26.0** (la 0.25.0 est prise par la PR #56, Antigravity, Vibe et Codex, sur laquelle cette branche est empilée). Aucun agent du kit ne change.

Surface : `scripts/mesure_opencode.py` (nouveau), `scripts/mesurer_couts.py`, `scripts/bilan_tokens.py`,
`plugins/couts-session/donnees/impact-opencode.json` (nouveau), `tests/test_mesure_opencode.py` (nouveau),
`docs/mesurer-couts.md`, `docs/bilan-tokens.md`, `README.md`, `CHANGELOG.md`.

## Objectif

Lire les sessions OpenCode locales, en tirer le même genre de mesure que pour Claude Code, Mistral Vibe et Codex :
tokens, coût, impact environnemental, par modèle, par agent et par projet, sans appel réseau et sans instrumentation.

Deux questions ont été tranchées avant ce plan :

- **Le coût est disponible et déjà calculé par OpenCode.** Le script lit, il ne réinvente pas les prix.
- **L'impact n'est disponible nulle part.** Il reste entièrement paramétrique, à partir d'une table de profils et
  des horodatages enregistrés. Pas de CodeCarbon, pas de mesure de puissance en direct.

## Ce que fournit OpenCode (vérifié sur 2.4.5)

Base SQLite unique, `~/.local/share/opencode/opencode.db` (même chemin sous Windows), tables `session_v2`,
`session_message`, `session_part`, `kv`.

| Donnée | Où | Remarque |
|---|---|---|
| Tokens d'entrée | `session_message.data.tokens.input` | **entrée non cachée** (`nonCachedInputTokens`) |
| Tokens de sortie | `tokens.output` | **sortie visible** (`outputTokens − reasoningTokens`) |
| Raisonnement | `tokens.reasoning` | séparé, facturé au prix de la sortie |
| Cache | `tokens.cache.read`, `tokens.cache.write` | l'écriture est un total, **sans TTL 5 min / 1 h** |
| Coût | `data.cost` (USD) | fourni par le provider s'il l'envoie, sinon calculé par OpenCode |
| Modèle | `data.model.{providerID,id,variant}` | clé de prix |
| Agent | `data.agent` | `build`, `plan`, etc. |
| Durées | `data.time.{created,firstToken,streamed,completed}` | TTFT et durée par appel |
| Session | `session_v2.{cost,tokens_*,model,agent,parent_id,directory,project_id,fork_session_id,fork_boundary}` | agrégats et hiérarchie |
| Catalogue | `kv` clé `models-dev:v4:catalog` | `{updatedAt, digest, body}`, `body` est un JSON encodé en chaîne |

Le catalogue en cache représente 335 fournisseurs et 10 921 modèles : 9 782 avec un `canonical_id`, 554 à prix
zéro, 789 **sans prix**, 1 115 avec des paliers de contexte, 589 avec des prix d'écriture de cache par TTL.
Sur ce poste, 375 modèles sont exposés : 337 `openrouter`, 25 `ollama` locaux, 13 `opencode`.

Trois constats qui commandent la conception :

- **`input` exclut le cache** : premier appel de la session de référence, `input = 394` pour
  `cache.read = 26 624`. Le contraire de Vibe et de Codex, où l'entrée inclut le cache.
- **La compaction est facturée mais rattachée à aucun message** : ses tokens sont dans les totaux de session.
  Delta mesuré sur une session : +794 entrée, +1 627 sortie, +826 raisonnement, +108 160 lectures de cache.
- **Un prix absent donne un coût de 0 sans erreur** : la fonction de coût d'OpenCode renvoie zéro quand aucun
  palier ne correspond. Un 0 stocké ne prouve donc pas la gratuité.

## Décisions

1. **Deux clés, jamais une.** Le prix se résout sur `providerID/modelID` (le même modèle ne coûte pas pareil via
   OpenRouter, OpenCode ou Ollama Cloud) ; l'impact se résout sur le `canonical_id` du catalogue, sinon `family`,
   sinon « non estimé ». Aucun repli sur Opus : il surestimerait un modèle local de 4 B de deux ordres de grandeur.
2. **Trois états pour le prix** : valeur connue, zéro déclaré (gratuit), prix inconnu. Le troisième donne `cout: null`,
   jamais 0.
3. **Trois états pour l'impact** : profil exact, proxy de famille, non estimé. Chaque bilan affiche la couverture.
4. **Le coût stocké fait foi, le recalcul contrôle.** `data.cost` reflète le prix au moment de l'appel ; le recalcul
   sert à détecter un écart (catalogue mis à jour depuis) et à remplir les messages anciens sans `cost`.
5. **Tokens normalisés au format commun** (`entree`, `ecrit_5m`, `ecrit_1h`, `lu`, `sortie_declaree`, `sortie`,
   `raisonnement`) : `entree = input`, `lu = cache.read`, `ecrit_5m = cache.write`, `ecrit_1h = 0` (OpenCode ne
   ventile pas le TTL), `sortie = output + reasoning`, `sortie_declaree = output`. Le TTL d'écriture est inconnu :
   convention 5 min, drapeau `ttl_inconnu: true`. `raisonnement` est un sous-ensemble de `sortie`, pour l'affichage
   seulement : jamais additionné une seconde fois.
6. **La compaction devient une ligne à part.** Calculée par session : agrégats `session_v2` moins la somme des
   messages. Elle porte son modèle, son horodatage et le drapeau `ventilation: delta`.
7. **Pas de double comptage des forks ni des sous-sessions.** Dédoublonnage sur l'identifiant de message ; pour une
   session forké, seuls les messages créés après `time_created` comptent, comme la requête de `opencode stats`.
   Les sous-sessions (`parent_id`) sont des agents distincts ; on vérifie qu'un parent n'agrège pas déjà ses enfants.
8. **Impact entièrement paramétrique.** Aucune mesure de puissance. La formule ImpactIA du kit est réutilisée pour
   l'hébergé ; une formule locale, plus simple, remplace la formule datacenter pour Ollama.
9. **Lecture seule stricte.** `file:…?mode=ro`, `PRAGMA query_only=1`, `busy_timeout`, jamais `immutable=1` sur une
   base vivante. Seuls les compteurs, le modèle, l'agent, les horodatages et les identifiants sont lus : aucun texte.

## Architecture

| Fichier | Rôle |
|---|---|
| `scripts/mesure_opencode.py` | ouverture de la base, lecture, normalisation, dédoublonnage, coût, résolution des profils, agrégats |
| `scripts/mesurer_couts.py` | `--opencode [base]` : une analyse par projet, sortie `mesures-couts/` comme pour Claude Code |
| `scripts/bilan_tokens.py` | `--opencode [base]` : agrégation mensuelle, champ `sources`, page HTML et i18n |
| `plugins/couts-session/donnees/impact-opencode.json` | profils d'impact (`actifs`, `ttft_s`, `latence_s_par_token`), familles, paramètres locaux |
| `tests/test_mesure_opencode.py` | fixtures SQLite synthétiques, non-régression des autres sources |

Le module expose, comme `mesure_codex.py` :

- `base_defaut()` → chemin (`$OPENCODE_DB`, sinon `~/.local/share/opencode/opencode.db`) ;
- `lire_sessions(base, depuis, jusqu_a, projet)` → lignes de session et messages utiles ;
- `appels(session)` → appels normalisés, un par message assistant, plus la ligne de compaction ;
- `bloc_modele(appels, profils, mix)` → agrégat par modèle, avec `cout`, `impact`, `qualite` et marques partielles ;
- `marques_partielles(...)`, `lignes_console(...)` : mêmes conventions que Codex ;
- `verifier_schema(con)` : tables et colonnes requises, sinon message explicite avec la version lue.

## Modèle de données interne

Un appel retenu porte : `session`, `projet`, `agent`, `modele`, `provider`, `canonical`, `famille`, `ts`,
`appels`, `entree`, `ecrit_5m`, `ecrit_1h`, `lu`, `sortie`, `sortie_declaree`, `raisonnement`, `cout`,
`cout_source` (`opencode` ou `recalcul`), `gratuit`, `impact`, `qualite` (`profil`, `proxy`, `local`, `non_estime`),
`duree_s`, `ttft_s`.

Coût recalculé, identique à la fonction d'OpenCode :

    cout = (entree × p_entree + sortie × p_sortie + lu × p_lecture + ecrit × p_ecriture) / 1e6

avec `sortie = output + reasoning`, et le palier de contexte choisi sur `entree + lu + ecrit`. Si `p_ecriture` est un
objet TTL, prendre `5m` s'il existe, sinon la valeur numérique, et lever `ttl_inconnu`. Un modèle sans prix ni famille
donne `cout: null` et une anomalie, jamais un tarif voisin.

## Résolution des modèles et couverture

Ordre : `canonical_id` exact → alias connu (table du fichier d'impact) → `family` du catalogue → non estimé.
Un modèle gratuit dont le `canonical_id` pointe le vrai modèle (ex. `opencode/deepseek-v4.1-flash-free` →
`deepseek/deepseek-v4.1-flash-1017`) reçoit un profil **proxy**, marqué comme tel : le coût est nul, l'impact ne l'est pas.

Couverture à afficher dans chaque bilan : nombre d'appels et part des tokens de sortie couverts par un profil exact,
un proxy, ou non estimés. Ordre de grandeur mesuré : EcoLogits couvre 68 modèles exacts et 28 variantes datées sur
les 375 exposés ici, soit 96 ; les 279 autres, dont les 25 modèles Ollama locaux, n'ont aucun profil.

## Impact

### Hébergé

Formule ImpactIA existante, par appel (le module a le nombre d'appels, donc l'ordonnée de 17,88 ms est exacte, ce que
le mod ne peut pas faire) :

- `N_in(min) = entree + ecrit`, `N_in(max) = entree + ecrit + lu` ;
- `N_out = sortie` ;
- `T_prefill = 6,2e-5 × (ttft_s / 0,44) × N_in + 0,01788` ;
- durée de génération `N_out × latence_s_par_token + T_prefill` ;
- puis serveur, réseau, bâtiment, PUE/WUE et mix, comme `docs/impact-input-impactia.md`.

`ttft_s` et `latence_s_par_token` viennent du profil. À défaut, de la famille. À défaut, non estimé. Les valeurs
mesurées dans `time` sont conservées dans la sortie comme contrôle, jamais utilisées pour le calcul par défaut : elles
incluent le réseau et la file d'attente, et ne sont pas comparables d'une machine à l'autre.

### Ollama local

La formule datacenter ne s'applique pas : une machine de bureau n'a ni PUE de salle, ni réseau de centre de données,
ni bâtiment industriel, et son nombre de GPU ne se divise pas par huit. Fonction dédiée :

    E_IT = durée × P_machine / 3600
    GWP  = E_IT × mix + fabrication_kgco2e × durée / duree_vie_s

`P_machine` (watts, machine entière sous charge) et `fabrication_kgco2e` sont des paramètres du fichier d'impact,
avec des valeurs par défaut documentées et surchargeables. Pas de réseau, pas de PUE, pas de WUE. Le mix local est
réglé par `--mix-local`, `FRA` par défaut, et affiché dans le rapport.

La durée est celle de l'appel mesurée par OpenCode (`time.completed − time.created`) quand elle est valide (finie,
strictement positive, au plus 1 800 s) ; à défaut (appel interrompu, durée aberrante, reste non ventilé), elle est
estimée par les débits par défaut du fichier d'impact, les mêmes pour tout modèle. Le bloc donne le nombre d'appels à
durée mesurée. Les paramètres du modèle local sont lus dans le tag (`qwen3.6:35b-a3b` → 35 B, 3 B actifs ;
`qwen3.5:4b` → 4 B, actifs non précisés), pour l'affichage seulement : aucune loi débit/paramètres sourcée ne permet
de les faire entrer dans le calcul. `/api/show` (`general.parameter_count`) est reporté (revue 4b, passe 1).

## Cas particuliers

| Cas | Coût | Impact | Traitement |
|---|---|---|---|
| Gratuit hébergé | 0 déclaré | non nul | `canonical_id` → proxy, drapeau `gratuit` + `proxy` |
| Ollama local | 0 par construction | local | formule locale, `P_machine`, mix local, durée mesurée sinon débits par défaut ; tag affiché |
| Ollama Cloud | prix du catalogue | datacenter | fournisseur distinct (`ollama-cloud`), ne pas le confondre avec `ollama` |
| Prix absent | `null` | non estimé | exclu des totaux, listé dans les marques partielles |
| Modèle inconnu du catalogue | `null` | non estimé | idem, aucune ligne à zéro |

## CLI et sorties

- `python scripts/mesurer_couts.py --opencode [base]` : analyse d'un projet (`--projet`, comparé à
  `session_v2.directory`) ou de sessions données (`--session` par préfixe). Sorties habituelles : `resume.md`,
  `agents.csv`, JSON.
- `python scripts/bilan_tokens.py --opencode [base]` : mois UTC, `--du/--au`, `--mix`, `--mix-local`, `--detail`,
  `--langues`. Le champ `sources` et l'étiquette de page acceptent `opencode` (libellé « OpenCode », chemin de la base).
- Mentions obligatoires sous les tableaux : coût lu depuis OpenCode, impact paramétrique, couverture, TTL d'écriture
  inconnu, compaction en delta.
- `--mix-local` ne s'applique qu'aux appels `ollama` locaux ; `--mix` garde son sens actuel.

## Découpage

### Story 1 — Lecture et normalisation

`mesure_opencode.py` : ouverture en lecture seule, vérification du schéma, extraction des messages assistant et de la
compaction, normalisation, dédoublonnage, hiérarchie. Aucun branchement CLI.

- Étant donné une base synthétique avec trois messages et une compaction, quand on lit la session, alors les appels
  portent les cinq compteurs de tokens, `cout_source` vaut `opencode`, et la compaction apparaît en ligne `delta`.
- Étant donné un message forké antérieur à la création de la session, quand on lit la session, alors il n'est pas compté.
- Étant donné un texte sentinelle dans un prompt, quand on lit, alors il n'apparaît dans aucune sortie.
- Étant donné une base sans la table `session_v2`, quand on lit, alors l'erreur nomme la table manquante et la version.

### Story 2 — Coût et analyse par projet

`mesurer_couts.py --opencode`, recalcul de contrôle, trois états de prix, tarifs TTL, `agents.csv` et `resume.md`.

- Étant donné un modèle à prix connu, quand on analyse, alors le coût stocké et le recalcul concordent à 1e-9.
- Étant donné un modèle sans prix, quand on analyse, alors `cout` vaut `null`, le modèle est listé « sans coût » et
  n'entre pas dans les totaux.
- Étant donné un modèle gratuit, quand on analyse, alors `cout` vaut 0, `gratuit` est vrai, et il reste dans les totaux.
- Étant donné un raisonnement de 911 tokens pour 224 de sortie visible, quand on analyse, alors `sortie` vaut 1 135
  et n'est compté qu'une fois.

### Story 3 — Bilan mensuel et page

`bilan_tokens.py --opencode`, source `opencode`, étiquette, i18n fr/en/de, non-régression des autres sources.

- Étant donné un bilan OpenCode seul, quand on génère la page, alors le titre est « OpenCode » et le chemin affiché
  est celui de la base, pas `~/.claude/projects`.
- Étant donné un bilan mixte Claude Code + OpenCode, quand on génère, alors l'étiquette combine les deux sources.
- Étant donné un mois sans session OpenCode, quand on bilan, alors la sortie est identique à aujourd'hui.

### Story 4 — Impact paramétrique et couverture

`impact-opencode.json`, résolution `canonical_id` → famille → non estimé, formule hébergée, formule locale Ollama,
couverture.

- Étant donné un modèle avec profil exact, quand on calcule, alors `qualite = profil` et l'énergie suit la formule
  ImpactIA avec le nombre d'appels exact.
- Étant donné un modèle sans profil mais avec famille, quand on calcule, alors `qualite = proxy` et le bilan affiche
  la part couverte.
- Étant donné un modèle local, quand on calcule, alors le réseau, le PUE et le bâtiment sont nuls, le mix local est
  appliqué et `qualite = local`.
- Étant donné un modèle sans profil ni famille, quand on calcule, alors `impact = null`, jamais un repli Opus.

### Story 5 — Documentation et version

`docs/mesurer-couts.md`, `docs/bilan-tokens.md`, `README.md`, `CHANGELOG.md`, version du plugin.

- Étant donné la doc, quand on la lit, alors les chemins, les trois états, la compaction et les limites y figurent.
- Étant donné la version, quand on l'affiche, alors elle est cohérente entre `plugin.json` et le CHANGELOG.

## Tests

`tests/test_mesure_opencode.py`, fixtures SQLite construites par le test (aucune donnée réelle) :

lecture et schéma ; `input` non caché ; `sortie = output + reasoning` ; coût stocké contre recalcul ; prix absent →
`null` ; gratuit → 0 ; TTL inconnu → 5 min + drapeau ; compaction en delta ; fork non recompté ; sous-session et
parent sans double comptage ; `canonical_id` → famille → non estimé ; impact local sans réseau ni PUE ; couverture ;
mois UTC et fuseau ; base verrouillée (busy_timeout) et lecture seule ; chemins Windows avec espaces ; non-régression
Claude Code, Vibe et Codex.

## Risques et limites

- **Schéma interne** : `session_v2` et le catalogue v4 ne sont pas un contrat public. `verifier_schema` et un message
  explicite par version, plutôt qu'une lecture silencieuse qui donnerait des zéros.
- **Base vivante** : WAL et verrou possible pendant qu'OpenCode tourne. Lecture seule, `busy_timeout`, et copie de la
  base dans un dossier temporaire en dernier recours.
- **Tokens rééchelonnés** : OpenCode peut ajuster les compteurs au `contextTokens` du provider ; le rapport le dit.
- **Prix du catalogue** : instantané au moment de la lecture ; le coût stocké reste la référence.
- **Compaction** : delta global par session, sans ventilation par événement.
- **Impact** : fourchette, pas une mesure ; les paramètres locaux par défaut sont des hypothèses affichées.
- **Couverture** : partielle par construction ; « non estimé » est un résultat, pas un bug.

## Hors périmètre

- Mesure de puissance en direct (CodeCarbon ou autre) : écartée, tout est paramétrique.
- Plugin OpenCode en TypeScript et bande de statut dans la TUI.
- Réécriture du mod `couts-session` de Claude Code.
- Génération automatique des profils d'impact depuis EcoLogits (procédure manuelle, `skills/new-model`).

## Amendements (revue du 2026-12-10)

Relecture contre le code de la 0.25.0 (PR #56) et contre la base réelle du poste (OpenCode 2.4.5, une session,
272 messages, lue en `mode=ro`). Ces points l'emportent sur le corps du plan.

### A1. La compaction est un message, plus un reste non attribué

Le corps dit que la compaction n'est « rattachée à aucun message ». Sur la base réelle, c'est faux : la table
`session_message` a une colonne `type` (`assistant` 260, `compaction` 3, `user` 4, `idle` 4, `synthetic` 1), et
chaque message `compaction` porte `tokens`, `cost` et `model`. Après addition des messages `assistant` et `compaction`,
il reste encore un écart avec `session_v2` (+983 entrée, +3 194 sortie, +826 raisonnement, +113 024 lectures de cache),
sans message qui le porte (titre de session, appel en échec : cause inconnue).

Règle : un appel par message `assistant`, une ligne par message `compaction` (`ventilation: compaction`), puis une seule
ligne `ventilation: reste` par session = agrégats `session_v2` − (assistant + compaction), bornée à zéro par compteur
(un reste négatif est une anomalie `reste_negatif`, jamais soustrait). Le reste porte le modèle de la session et
l'horodatage de sa dernière mise à jour. Ne jamais calculer le delta contre les seuls messages `assistant` : la
compaction serait comptée deux fois si elle est un jour lue aussi. Fixture : les trois sortes de lignes.

### A2. Filtrer sur la colonne `type`

Les messages se sélectionnent par `session_message.type`, pas par un champ `role` du JSON (absent). Un `type` inconnu
est compté en anomalie `type_inconnu`, jamais lu comme un appel.

### A3. Sous-sessions et reste

La base du poste n'a ni sous-session ni fork : l'agrégation des enfants dans `session_v2` du parent n'est pas vérifiée.
Le reste A1 est calculé sur les seuls messages de la session (`session_id`). Si le reste d'un parent est supérieur ou
égal à la somme des agrégats de ses enfants, ces agrégats sont retirés du reste et une anomalie `parent_agrege` est
levée ; le test couvre les deux hypothèses.

### A4. Réutiliser les conventions de la 0.25.0

- Statut des blocs : convention Codex (`cout: null`, `impact: null`, `marques_partielles`, `mcx.sommer_blocs`), pas
  `prix_connu: false` d'Antigravity. Rien de nouveau dans `afficher_tableau` au-delà de « indispo. ».
- `SOURCES_PAGE` (dans `mesure_codex.py`) : ajouter `("opencode", "OpenCode", "~/.local/share/opencode/opencode.db")`.
- `--detail` : appels passés par `completer_pour_detail` (agent OpenCode dans `agent_type` si `bilan_detail` l'accepte).
- `couverture_modeles` de `bilan_tokens.py` : les blocs OpenCode y entrent (la 0.25.0 a oublié Codex, à ne pas répéter).
- Robustesse, leçon des trois revues de la 0.25.0 : JSON non-objet, compteur texte, négatif ou au-delà de
  `MAX_TOKENS` (2^53), horodatage hors plage, `RecursionError` sur un JSON imbriqué : la ligne est ignorée et comptée
  (`message_illisible`), jamais un plantage de tout le bilan.

### A5. Pas de seconde table de paramètres

`impact-opencode.json` ne duplique pas `tarifs.json` : les profils hébergés (paramètres, TTFT) viennent de
`mesurer_couts.parametres()` et `ttft()`, qui lisent `tarifs.json` (DeepSeek, Mistral, Gemini 4 y sont déjà).
Le nouveau fichier ne contient que la table d'alias `canonical_id` → clé de `tarifs.json` et les paramètres locaux
(`P_machine`, fabrication, durée de vie). Normaliser le `canonical_id` avant la recherche : retirer le préfixe du
fournisseur, points → tirets (`deepseek/deepseek-v4.1-flash-1017` → `deepseek-v4-1-flash-1017`).

### A6. Données sensibles

La base contient aussi `account`, `credential` et `control_account` (jetons d'accès). Le module ne lit que
`session_v2`, `session_message` et la clé `models-dev:v4:catalog` de `kv`, par requêtes à colonnes nommées (jamais
`SELECT *`, jamais d'autre table). Le JSON `data` des messages contient le texte (`content`) : seuls `tokens`, `cost`,
`model`, `agent` et `time` en sont gardés. Le test sentinelle couvre un prompt, un `content` et une `credential`.
Le catalogue (14,5 Mo) n'est décodé qu'une fois par exécution, et seulement si un recalcul ou une résolution d'impact
en a besoin.

### A7. Découpage révisé

Story 4 coupée en deux : **4a** impact hébergé et couverture ; **4b** formule locale Ollama, en dernier. 4b introduit
une méthode nouvelle sans donnée réelle sur le poste (aucun appel `ollama` dans la base) : paramètres par défaut
affichés comme hypothèses, `/api/show` optionnel et testé par simulation seulement. Ordre : 1 → 2 → 3 → 4a → 4b → 5,
en série, car toutes touchent `mesure_opencode.py`. `--projet` compare `session_v2.directory` après normalisation
Windows (casse, barres, slash final).

## Revue

### Passe 1 (2026-12-10, SHA revu 5ad339d, CI absente : branche non poussée, consigne de l'orchestrateur ; tests ciblés locaux)

Story 1. Pas de rebase : branche empilée sur `feat/0.25.0-agents-tiers` (PR #56), déjà à jour.

- Important · medium · second avis 1 · corrigé : un entier JSON géant (`10**400`) dans `cost` ou `time` levait `OverflowError` hors `try` (`_cout`, `_duree`, et aussi `horodatage_ms`, non signalé), ce qui plantait tout le bilan, contrairement à A4. Ajout de `_fini`, garde dans `_duree`. Test `test_entiers_json_geants_ne_plantent_pas`.
- Important · medium · second avis 2 · corrigé : les tokens d'un message forké revenaient par la ligne `reste` si `session_v2` les agrège. Ils sont désormais retirés du reste quand il les couvre, selon la même règle que `parent_agrege` (A3). Un message illisible reste ignoré et compté : ses tokens, s'ils sont agrégés, tombent dans le reste, ce qui est voulu (c'est un usage réel, compté nulle part ailleurs). Test `test_fork_jamais_recompte_dans_le_reste` (deux hypothèses).
- Nit · low · second avis 4 · corrigé : la ligne `reste` portait `appels: 1`. Elle porte maintenant `appels: 0`, comme la convention `non_ventiles` de Codex. Test `test_reste_ne_compte_pas_comme_appel`.
- Nit · low · second avis 3 · rejeté : le schéma 2.4.5 déclare les agrégats `NOT NULL DEFAULT 0`. Une valeur NULL ou du texte signale une base corrompue, et la session est alors écartée et comptée (`session_illisible`).
- Nit · low · second avis 5 · rejeté : la coïncidence numérique qui déclenche `parent_agrege` est l'heuristique prévue par A3 (« reste ≥ somme des enfants »).
- Nit · low · pyright · corrigé pour `sommes` (flottant dans un dict d'int). Rejeté pour `:183` (`temps` est toujours un dict) et pour les types des arguments de la fixture de test (faux positifs).
- Complexité : 0 constat (une passe linéaire sur les messages, une boucle par session pour les enfants).

### Passe 2 (2026-12-10, SHA revu 386dc92, CI absente : branche non poussée, consigne de l'orchestrateur ; tests ciblés locaux)

Périmètre : correctifs de la passe 1 (`git diff 5ad339d 386dc92`).

- Important · medium · reviewer · corrigé : retirer le fork avant les enfants faisait manquer `parent_agrege` quand le fork n'est pas agrégé mais tient seul dans le reste (reste = enfants + résidu) : le fork était retiré à tort, les enfants ne tenaient plus et étaient comptés deux fois (mesuré : 60 tokens au lieu de 50). L'ordre inverse casse le cas symétrique. Désormais, si fork et enfants tiennent chacun seuls mais pas ensemble, seul le plus gros (en tokens) est retiré : celui qui laisse le plus petit résidu. Helpers `_couvre` et `_moins`. Test `test_fork_et_enfants_un_seul_couvert` (deux hypothèses ; le cas « fork non agrégé » échouait avant).
- Vérifié sans constat : `_fini` couvre `cost`, `time.*` et `horodatage_ms` (entier `10**400`, flottant `1e308`) ; `_compteur` rejette déjà les entiers géants avant `int()` ; les colonnes SQLite sont bornées à 64 bits. Aucun double retrait (chaque retrait est conditionné à la couverture du reste courant) ni reste négatif (bornage à 0 après chaque retrait). `appels: 0` du reste : aucun consommateur encore branché (story 1), conforme à `non_ventiles` de Codex.
- Complexité : 0 constat.

### Passe 3 (2026-12-10, SHA revu 8767c6d, CI absente : branche non poussée, consigne de l'orchestrateur ; tests ciblés locaux)

Périmètre : correctif de la passe 2 (`git diff 386dc92 8767c6d`). Aucun constat Important.

- Vérifié sans constat, exécuté sur `_ajouter_restes` : fork seul (enfants nuls, `_couvre` faux sur une part nulle), enfants seuls (`herite` vide, la somme fork + enfants n'est pas évaluée), les deux qui tiennent ensemble (deux retraits), les deux qui ne tiennent pas (le plus gros retiré), reste nul (rien retiré, pas de ligne `reste`), reste négatif (`reste_negatif`, borné à 0, rien retiré). Aucun plantage, aucun reste négatif. `parent_agrege` n'est levé que si les enfants sont effectivement retirés.
- Nit · low · reviewer · noté : ex aequo en tokens, ce sont les enfants qui sont retirés (et `parent_agrege` levé), le fork reste. La règle est déterministe ; la comparaison ignore le coût.
- Limite (sémantique, non tranchée par le code) : l'arbitrage « plus gros retiré » est une heuristique, comme `parent_agrege` (A3 : agrégation des enfants et des forks non vérifiée sur une base réelle, faute de sous-session et de fork sur le poste). Si une seule des deux parts X est vraiment agrégée et que l'autre Y est plus grosse, Y est retirée à tort dès que le résidu propre du parent atteint Y − X. À revoir sur une base OpenCode qui contient un fork et une sous-session.
- Complexité : 0 constat.

### Story 2, passe 1 (2026-12-10, SHA revu 7b659c7, CI absente : branche non poussée, consigne de l'orchestrateur ; tests ciblés locaux)

Référence vérifiée : fonction de coût d'OpenCode 2.4.5, lue dans le JS embarqué de `opencode-cli.exe` (`R1H`, `LU`, `tU`) : `(input × p_in + (output + reasoning) × p_out + read × p_read + write × p_write) / 1e6`, contexte `input + read + write`, palier = plus haut seuil strictement dépassé ; catalogue du poste parcouru (10 921 modèles).

- Important · medium · second avis 1 · corrigé : `overrides` non liste (entier) dans le catalogue levait une `TypeError` hors de tout `try` (traceback, pas d'`agents.csv`, contraire à A4). `_surcharges` ignore toute valeur non liste et tout élément non objet. Test `test_catalogue_malforme_ne_plante_pas`.
- Important · medium · second avis 2 · corrigé (règle tranchée) : TTL sans `5m`. OpenCode prend la première valeur de l'objet (`Object.values(write)[0]`). Règle : `5m` s'il existe (spec), sinon la première valeur dans l'ordre du catalogue, comme OpenCode ; sur le catalogue réel les deux règles coïncident (`{5m, 1h}` 520, `{30m}` 98, `{30m, 12h}` 78, `{5m}` 19). Mention de `resume.md` réalignée (« 5 min, à défaut le premier tarif du catalogue ») ; test réaligné (`{12h, 30m}` → 12h).
- Important · medium · second avis 3 · corrigé : le tableau « Par modèle » de `resume.md` affichait `cout_stocke` (`None` compté 0) alors que le total compte le recalcul des messages sans coût stocké. Nouveau champ de bloc `cout_retenu` (stocké, sinon recalcul), affiché. Test `test_bloc_par_modele_compte_le_recalcul_des_lignes_sans_cout_stocke`.
- Second avis 4 · low · rejeté : un modèle gratuit au catalogue mais au coût stocké 0,02 garde 0,02. Décision 4 (le coût stocké fait foi : le modèle a pu devenir gratuit depuis l'appel) ; `ecart_cout` est levé. Le critère « gratuit → 0 » tient (OpenCode stocke 0 pour un prix nul). Nit corrigé : `resume.md` ne dit plus « comptés à 0 $ » mais « au coût stocké ».
- Important · medium · reviewer · corrigé : `context.gte` ignoré (212 surcharges du catalogue), alors qu'OpenCode le lit comme `gt` ; recalcul faux au-delà du seuil (faux `ecart_cout`, coût faux des messages sans coût stocké). Paliers aussi rendus communs aux deux côtés comme chez OpenCode (seuils d'entrée et de sortie différents). Test `test_palier_gte_et_seuils_differents_par_cote_comme_opencode`.
- Important · medium · reviewer · corrigé : `cache.explicit.write` ignoré (74 modèles n'ont que lui, ex. `alibaba-cn/qwen-plus`) : écriture à 0 au recalcul. Repli ajouté, comme `tU` d'OpenCode. Unité autre que `token` (2 modèles d'embedding au caractère) : prix absent, comme `N1`. Test `test_ecriture_explicite_et_unite_autre_que_le_token`.
- Important · low · reviewer · corrigé : `main_opencode` reliait les blocs aux lignes retenues par `id[:8]`, soit `ses_` + 4 chiffres hexadécimaux d'horodatage, communs aux sessions d'un même quart d'heure (parent et sous-sessions) ; `--filtre` laissait aussi passer les autres ventilations de la session. Clé (fin d'identifiant, ventilation). Test `test_filtre_par_modele_ne_garde_que_les_lignes_retenues`.
- Écart développeur · validé : `--opencode` exclusif de `--vibe` / `--antigravity` (même règle que ces deux options, sortie sans `arbres.csv`).
- Écart développeur · validé : prix `reasoning` du catalogue ignoré (233 modèles, toujours égal au prix de sortie sur le poste) : c'est ce que fait OpenCode 2.4.5 (`LU` ne lit pas `reasoning`, `R1H` facture `output + reasoning` au prix de sortie). Aucun écart systématique.
- Nit · low · reviewer · noté : la colonne `session` d'`agents.csv` (`id[:8]`) est la même pour un parent et ses sous-sessions ; `agent` (`id[-8:]`) les distingue.
- Nit · low · reviewer · noté : si l'agrégat `session_v2.cost` inclut le coût d'un message qui n'en stocke pas, ce coût passe dans le reste et le recalcul du message l'ajoute une seconde fois. Non observé (aucun message sans coût sur le poste).
- Report story 3 · reviewer : `par_modele` met dans `cout` (convention Codex) les parts du recalcul, alors que les totaux de `mesurer_couts` prennent le coût stocké (décision 4). `mcx.sommer_blocs` dans `bilan_tokens` sommerait le recalcul : à trancher en story 3 (parts mises à l'échelle du coût stocké, ou `cout_retenu`).
- Pre-existing · low : `ruff` (version récente) signale 4 règles dans `mesurer_couts.py` (l. 193, 1256, 1273, 1276), hors du diff.
- Complexité : 0 constat (`lignes_opencode` : 3 passes par session, `par_modele` linéaire).

### Story 2, passe 2 (2026-12-10, SHA revu c6cd78b, CI absente : branche non poussée, consigne de l'orchestrateur ; tests ciblés locaux)

Périmètre : correctifs de la passe 1 (`git diff 7b659c7 c6cd78b`). Aucun constat Important.

- Vérifié : les six correctifs tiennent (overrides non liste, TTL `5m` puis première valeur, `cout_retenu`, `gte` lu comme `gt` avec paliers communs, repli `explicit.write` et unité autre que `token`, clé (fin d'id, ventilation)). Les oracles des nouveaux tests sont écrits à la main, pas recalculés par la formule du code.
- A4 vérifié : `tarif_modele` passé sur 312 catalogues malformés (`None`, booléen, chaîne, liste, objet, `10**400`, NaN, infini dans `overrides`, `when`, `context`, `gt` / `gte`, `price`, `cache`, `explicit`, `write`, `unit`, aux contextes 0 et 100) : aucune exception.
- Cohérence vérifiée : `cout_retenu` et `cout_usd` des lignes somment le même `a["cout"]` (stocké, sinon recalcul) sur les mêmes appels (clé (agent, ventilation) commune à `agents.csv` et aux blocs, filtre compris) ; somme des blocs = total de `resume.md`.
- Nit · low · reviewer · noté : un modèle dont seules les lignes au-delà d'un palier ont un prix absent (surcharge au prix invalide ou négatif) donne un bloc `cout` null annoncé « exclus des totaux », alors que ses lignes sous le palier restent dans le total. Déjà possible avant la passe 1 (`_palier`), aucun cas dans le catalogue du poste.
- Nit · low · reviewer · noté : la ligne « Écriture par TTL : `5m`, sinon le TTL le plus court » de la Réalisation est périmée ; la ligne « Revue passe 1 » qui la suit donne la règle en vigueur.
- Complexité : 0 constat.

### Story 3, passe 1 (2026-12-10, SHA revu 649cf11, CI absente : branche non poussée, consigne de l'orchestrateur ; tests ciblés locaux)

Pas de rebase (branche empilée sur `feat/0.25.0-agents-tiers`, à jour). Aucun constat Important.

- Nit · low (second avis : medium) · second avis 1 · corrigé : `sansCout.join` du bloc OpenCode du gabarit sans `esc()`. Par la base, pas d'injection possible : `_identifiant` (`^[A-Za-z0-9][A-Za-z0-9._:/+-]{0,119}$`) filtre modèle et fournisseur à la lecture. Reste un bilan JSON forgé passé à `--fusionner` : échappé par `map(m=>esc(m.modele))` (fragment i18n inchangé). Test `test_page_echappe_les_modeles_opencode_sans_cout`.
- Second avis 2 · medium · rejeté : `table_prix` est calculé avant `modeles.extend(mo.par_modele(...))`, et donc sur les seuls blocs Claude, Vibe et Antigravity. Le prix des blocs OpenCode ne vient que du catalogue models.dev (`tarif_modele`, jamais `mc.prix`). Vérifié par exécution : un modèle `opencode/acme-opus-7` absent du catalogue donne `cout: null` et `prix == {"claude-opus-5-5": …}`, sans tarif Opus.
- Nit · low · second avis 3 · noté : le chemin affiché est celui de `SOURCES_PAGE` (base par défaut), pas celui de `--opencode <chemin>` ni `OPENCODE_DB`. C'est la même convention que Codex. L'en-tête ne garde que `repertoire_type`, et aucun chemin absolu ne passe dans la page partagée. Le critère est tenu : la page montre la base OpenCode, pas `~/.claude/projects`.
- Nit · low · second avis 4 · rejeté : `mesure_codex` ne peut pas importer `mesure_opencode`, qui l'importe déjà (import circulaire). La chaîne `"opencode"` de `SOURCES_BLOCS` et de `SOURCES_PAGE` est donc voulue.
- Nit · low · second avis 5 · rejeté : la raison « modele gratuit (prix declares a zero dans le catalogue) » est exacte, puisque le catalogue déclare bien zéro. Elle ne change pas `statut` et la page ne l'affiche pas. Le coût stocké fait foi (décision 4, déjà tranché en story 2, passe 1).
- Écart développeur `--detail` · validé : A4 ne demande l'agent OpenCode dans `agent_type` que « si `bilan_detail` l'accepte ». Or `bd.construire` chiffre au tarif Claude et exige `fichier`. Vérifié par exécution : un bilan OpenCode seul avec `--detail` aboutit (code 0).
- Pre-existing · low : Codex reste absent de `couverture_modeles` (oubli de la 0.25.0, hors périmètre).
- Nit · low · orchestrateur (écart 3) · corrigé : en console, « Impact non estimé (absent d'EcoLogits) » était trompeur pour OpenCode, dont l'impact n'est pas encore calculé (story 4a), même pour un modèle connu d'EcoLogits. La cause affichée est désormais « non calculé pour OpenCode », ou « absent d'EcoLogits ou non calculé pour OpenCode » en bilan mixte. La page était déjà neutre (« Impact non estimé pour … tokens ») et `p-opencode` le dit. Test `test_console_impact_opencode_non_calcule_pas_absent_d_ecologits`.
- Vérifié sans constat : mois sans session OpenCode (JSON et pages identiques, test), base absente seule (code 1) ou en bilan mixte (source écartée), fusion par clé (source, modèle), coût des blocs égal au total de `resume.md` (oracle écrit à la main : 0,01 + 0,00425), `couverture` recalculée après l'ajout des blocs OpenCode (elle ne peut que grandir).
- Complexité : 0 constat (`_parts_retenues` et `par_modele` linéaires, `sommer_blocs` en dictionnaire).

### Story 4a, passe 1 (2026-12-10, SHA revu dd3fd03, CI absente : branche non poussée, consigne de l'orchestrateur ; tests ciblés locaux)

Pas de rebase (branche empilée sur `feat/0.25.0-agents-tiers`, à jour). Deux constats Important, corrigés.

- Important · medium · second avis 1 · corrigé : un modèle gratuit résolu par `canonical_id` exact recevait `qualite: profil`, alors que la spec (Résolution) demande un proxy. Le cas est réel : sur la base du poste, `opencode/deepseek-v4.1-flash-free` (262 appels, le seul modèle) était compté en « profil exact ». Dans `par_modele`, un bloc gratuit au profil exact passe en `proxy`, avec la raison « modele gratuit, profil de … ». Test `test_modele_gratuit_au_canonical_exact_recoit_un_proxy`.
- Important · medium (second avis : low) · second avis 2 · corrigé : `mistral-small-4`, `mistral-large-3` et `mistral-medium-*` (hors `-3`) ont des paramètres exacts mais pas de TTFT. Ils prenaient les paramètres de la famille `mistral` (Large 4 : 1 050 Md, 52 Md actifs), soit huit fois les 6,5 Md actifs de Small 4. La spec (Impact > Hébergé) ne replie que ce qui manque sur la famille. `_profil_exact` garde donc les paramètres exacts et prend le TTFT de la famille : celle du catalogue, ou à défaut celle de la clé de `tarifs.json` trouvée, jamais celle du nom brut. La qualité vaut `proxy`, puisque le TTFT n'est pas exact, et la raison est « parametres de X, TTFT de la famille Y ». Un profil complet (exact ou alias) passe avant. Test `test_parametres_exacts_sans_ttft_exact_gardent_leurs_parametres`.
- Second avis 3 · information · validé sans changement : avec `alias: {}`, les profils exacts sont ceux de `tarifs.json`. `gemini-4-pro` n'existe ni dans `tarifs.json` ni dans le code, et aucune famille `gemini` ne figure dans `parametres_famille`. En ajouter une demanderait d'inventer des paramètres, ce qui est exclu. Le modèle reste donc non estimé, conformément à la spec. A5 vise les noms de code `gemini-4-hydrogen/neon/argon/carbon`, qui sont bien résolus. Aucun alias vérifiable ne manque sur le poste : son seul modèle est résolu.
- Nit · low · second avis 4 · reporté : la page affiche « estimé d'après les paramètres (0 profil(s) exact(s), 0 proxy de famille) ; 0 % » quand rien n'est estimé. La phrase reste exacte, puisque les comptes sont affichés, mais elle est maladroite. Elle pourra être conditionnée à la story 5 (trois fragments i18n).
- Second avis 5 · Pre-existing · rejeté : pyright `bilan_tokens.py:483` (`reportOptionalSubscript`) porte sur une ligne de f21dfd59, antérieure à la story. C'est un faux positif : `gwp` n'est `None` que si `impact` l'est, branche déjà écartée.
- Écarts du développeur · validés : `resoudre_profil` n'utilise pas `mc.parametres()`, dont le repli de famille par nom aurait donné Opus à `acme-opus-7` (testé). `mc.impact(params=, ttft_s=)` est optionnel et laisse le défaut inchangé (tests d'impact, Vibe et Antigravity verts). Un alias reçoit `profil`, puisqu'il pointe vers une clé exacte vérifiée. La ligne `reste` n'a pas d'ordonnée de préfill : aucun appel connu, A1. `mcx.sommer_blocs` somme les impacts, `proxy` l'emporte, et un côté `null` donne `null` (testé).
- Pre-existing · low : le PUE vient de `mc.fournisseur(cle)` et, depuis la contre-revue de la PR #56 (master), rattache DeepSeek et GLM au PUE Mistral (les autres modèles retombent sur Anthropic). Ruff : 41 erreurs, toutes antérieures (même compte sur dd3fd03), aucune dans les lignes de la story.
- Complexité : 0 constat (`resoudre_profil` parcourt une fois par bloc environ 20 clés, `couverture` est linéaire).

### Story 4a, passe 2 (2026-12-10, SHA revu f6118e5, CI absente : branche non poussée, consigne de l'orchestrateur ; suite complète locale)

Branche rebasée par l'orchestrateur sur master 7367892 (PR #56) ; relu : correctifs de la passe 1 (`git diff 08d27b9 2c31830`), résolution des conflits (8d58e26, a131972) et f6118e5. Un constat Important, corrigé.

- Correctifs de la passe 1 · vérifiés : modèle gratuit au profil exact ou par alias passé en `proxy` avec sa raison ; paramètres exacts gardés quand seul le TTFT manque (`mistral-small-4` : 119 Md / 6,5 Md actifs, TTFT de la famille), profil complet toujours prioritaire. Pas de régression (tests d'impact, Vibe, Antigravity, Codex, Claude Code verts).
- Résolution du rebase · vérifiée : `sources` avec `(mo.SOURCE, bool(opencode_retenus))`, source claude-code limitée à la période, `marques_partielles` appelé une fois hors des `if` (bilan simple et fusion). `normaliser_inconnus` ne touche pas les blocs OpenCode (ni `prix_connu` ni `impact_connu`) : bilan mixte puis OpenCode seul, fusionnés, gardent `cout: null`, `statut`, `qualite` proxy et non estimé, impacts sommés ; un ancien bloc Claude Code à zéros passe à `null`. Ce cas n'était pas testé : `test_fusion_bilan_mixte_et_opencode_seul_normalise_sans_toucher_aux_blocs_opencode`.
- Important · medium · revue (rebase) · corrigé : master (contre-revue de la PR #56) rattache par le nom DeepSeek, GLM et Mistral au PUE/WUE de Mistral (1,16 ; WUE 0,09), parce que Vibe les sert chez Mistral. Via OpenCode, l'hébergeur est le provider : `opencode/deepseek-v4.1-flash-free` (OpenCode Zen), `openrouter/...` ou `deepseek/...` ne tournent pas chez Mistral. Le PUE retenu sous-estimait l'eau (WUE de site 0,09 contre 0,13 à 0,999 par défaut) et décalait l'énergie de 2 à 6 %. `mc.impact` gagne un `infra=` optionnel (défaut inchangé) ; `mo.infra_impact(provider, cle)` prend le fournisseur du provider s'il est connu (`anthropic`, `google`, `google-vertex`, `mistral`), sinon celui du nom pour un modèle propriétaire (Claude, Gemini), sinon le PUE/WUE par défaut, jamais celui de Mistral. Les deux tests réalignés par f6118e5 attendent de nouveau le PUE par défaut (provider `openrouter`). Test `test_pue_de_l_hebergeur_reel_pas_celui_de_mistral`. Limite : l'hébergeur d'OpenCode Zen ou de DeepSeek n'a pas de PUE publié dans EcoLogits ; le défaut (plage Anthropic, hyperscaler) reste un proxy.
- Complexité : 0 constat.

### Story 4a, passe 3 (2026-12-10, SHA revu 83c0091, CI absente : branche non poussée, consigne de l'orchestrateur ; tests ciblés locaux)

Périmètre : correctif de la passe 2 (`git diff f6118e5 83c0091`). Dernière passe autorisée. Aucun constat Important.

- Sans `infra` · vérifié : `mc.impact` garde `pue_wue(modele)` quand `infra is None` ; résultats identiques avec et sans `infra=None` (Claude, Gemini, Devstral, Codex) ; seuls les appelants OpenCode le passent. Propagation : `calculer_impact` le reçoit de `par_modele` (provider commun au bloc, clé `provider/modele`), que `bilan_tokens` et `mesurer_couts` appellent tous deux. Fusion : les blocs d'un même modèle chez deux providers ont des clés distinctes et les impacts sont sommés sans recalcul, donc une infra différente ne pose pas de problème. Provider vide ou `None` : repli sur le nom. Type inattendu : `_identifiant` ne laisse passer que `str` ou `None`, et `calculer_impact` intercepte `TypeError` (impact non estimé, pas de plantage A4).
- Nit · low · revue · rejeté : provider sensible à la casse (`Mistral` ou `mistralai` → PUE par défaut, pas celui de Mistral). Les `providerID` d'OpenCode (models.dev) sont en minuscules, et le regroupement comme `resoudre_profil` sont eux aussi sensibles à la casse. Ce serait à revoir si un provider personnalisé en majuscules apparaît.
- Nit · low · revue · rejeté : la docstring de `infra_impact` annonce « PUE/WUE par défaut » pour un modèle ouvert chez un hébergeur inconnu (Qwen, Kimi), mais `mc.fournisseur` renvoie `anthropic`. Les valeurs sont identiques aujourd'hui (`PUE`/`WUE_SITE` = plage Anthropic dans `tarifs.json`) ; l'écart n'apparaîtrait que si les deux divergeaient.
- Limite (fond, pas code) · reportée : Claude via `amazon-bedrock` ou `google-vertex-anthropic`, et Claude ou Gemini via `opencode` ou `openrouter`, prennent le PUE de l'éditeur, alors que l'hébergeur réel (AWS, Google) n'est pas connu. Mistral via `openrouter/mistralai/...` prend le défaut, alors qu'OpenRouter route en général vers Mistral. Choisir le PUE de chaque hébergeur revient à l'auteur des données d'impact, pas à cette story.
- Tests : test_impact_opencode, test_mesure_opencode, test_bilan_opencode, test_impact, test_mesurer_vibe : 137 passés. ruff sur les fichiers touchés : 5 alertes, toutes sur des lignes hors du diff (déjà présentes).
- Complexité : 0 constat.

### Story 4b, passe 1 (2026-12-10, SHA revu 4dacf90, CI absente : branche non poussée, consigne de l'orchestrateur ; tests ciblés locaux)

Base : rebasée sur master (7367892), aucun écart. Second avis (Haiku) repris point par point.

- Important · medium · second avis 1 · corrigé : la fusion sommait des blocs locaux calculés en FRA et en USA sous les hypothèses (et le « mix FRA ») du premier bilan ; `mix_local` n'était pas dans le bilan. `bilan["mix_local"]` stocké à la collecte ; `commande_fusion` refuse des `hypotheses` locales différentes (mix ou paramètres de la machine), un bilan sans bloc local ne contraint rien. Tests `test_fusion_refuse_des_mix_locaux_differents`, `test_fusion_meme_mix_local_somme_et_garde_le_mix` (2 × 2,5 s × 200 W / 3600).
- Important · medium · second avis 3 · corrigé : la durée mesurée (`duree_s`, extraite en story 1) n'entrait pas dans la formule locale, alors que la spec pose `E_IT = durée × P_machine / 3600`. Durée mesurée par appel si valide (0 < d ≤ 1 800 s), sinon débits par défaut. Test paramétré `test_duree_mesuree_sinon_debits_par_defaut` (12 s mesurées ; nulle, au-delà du plafond, absente, négative → 400/30 + 1100/400 = 16,083 s et + 5000/400) ; test à la main réaligné (2,5 + 2,5 + 20/30 + 50/400 = 5,7917 s, haut + 500/400).
- Important · medium · second avis 2 · corrigé en partie, le reste en limite : débits identiques pour tout modèle. Avec la durée mesurée, le débit par défaut ne sert plus qu'en repli. Le tag est lu (`parametres_tag`) et affiché, sans entrer dans le calcul : aucune loi débit/paramètres sourcée, inventer un facteur d'échelle serait pire. Test `test_parametres_du_tag` (11 cas).
- Important · medium · second avis 4 · corrigé : la couverture comptait le local comme couvert sans dire sur quelle base. `couverture()["local"]["appels_duree_mesuree"]`, ligne console et phrase `resume.md` « durée d'inférence mesurée pour n appel(s) sur m, le reste estimé par les débits par défaut (même débit pour tout modèle) ».
- Nit · low · second avis 5 · corrigé : lignes 156-158 et table des cas particuliers réalignées (tag affiché, `/api/show` reporté, durée mesurée).
- second avis 6 · rejeté : la phrase « Modèles locaux (Ollama) » du gabarit est traduite (catalogues en et de, `test_page_et_resume_affichent_les_hypotheses_locales`) ; vérifié sur des pages générées : aucune occurrence en en/de. Le seul texte français restant est la `note` de l'en-tête dans les données JSON embarquées, convention déjà en place pour toutes les sources.
- Nit · low · revue · noté : la phrase des hypothèses (console, page) cite les débits par défaut sans préciser qu'ils ne servent qu'en repli ; la ligne de durée mesurée, ajoutée juste après en console et dans `resume.md`, le dit. La page n'a pas cette ligne (catalogues i18n à étendre, pas bloquant).
- Report · `/api/show` : non implémenté (A7 : optionnel, testé par simulation seulement). Vérification à faire sur un poste avec Ollama : `general.parameter_count` de `qwen3.5:4b` (4,33 B attendu) contre `parametres_tag`.
- Tests : test_impact_opencode, test_mesure_opencode, test_bilan_opencode, test_bilan_tokens, test_bilan_i18n, test_impact : 218 passés après correctifs. ruff sur les fichiers touchés : 5 alertes, identiques à la base (hors diff).
- Complexité : 0 constat (parcours linéaires des lignes par bloc ; contrôle de fusion en O(blocs)).

### Story 4b, passe 2 (2026-12-10, SHA revu e5903c2, CI absente : branche non poussée, consigne de l'orchestrateur ; tests ciblés locaux)

Périmètre : correctifs de la passe 1 (`git diff 4dacf90 e5903c2`). Base à jour (master 7367892 ancêtre). Aucun constat Important.

- Fusion · vérifié par exécution : bilan hébergé seul (en-tête `mix_local` USA) + bilan local FRA → accepté, `mix_local` FRA (seuls les blocs locaux contraignent) ; deux bilans locaux identiques → sommés ; anciens bilans sans `mix_local` ni `appels_duree_mesuree` → acceptés, mix repris des `hypotheses`, compte sommé depuis 0 ; ancien bloc local sans `hypotheses` (non estimé avant 4b) + bloc FRA → accepté, impact sommé à `null` (pas de somme à tort).
- Mélange mesuré/estimé · vérifié : `calculer_impact_local` sur un appel mesuré (12 s), un appel estimé et une ligne `reste` portant une durée (ignorée, `appels: 0`) = 12 + 2 × 12,75 s (bas) et 12 + 2 × 25,25 s (haut), égal au calcul à la main ; fusion de deux machines = somme exacte des bornes, min ≤ max.
- Formule hébergée · vérifié : `calculer_impact` ne lit pas `duree_s`.
- i18n · vérifié : `appels_duree_mesuree`, `parametres_tag` et la phrase de durée ne sont rendus qu'en console et dans `resume.md` (français, comme leurs voisines) ; la page ne les affiche pas (Nit de la passe 1), donc ni catalogue ni échappement concernés.
- Nit · low · revue · corrigé : `parametres_tag("x:99999999999999999999b")` affichait « 1e+20 Md ». Plafond `TAG_MAX_MD` (100 000 Md) ; cas ajoutés à `test_parametres_du_tag` (plafond, au-delà, `x:`, vide). Autres tags vérifiés : `latest`, `q4_K_M`, `8x7b`, `e2b`, sans `:`, `None`, entier → `None` ; `1.5b` → 1,5 Md.
- Nit · low · revue · rejeté : la phrase console « durée mesurée pour 2 appel(s) sur 2, le reste estimé » paraît contradictoire, mais les lignes `reste` (0 appel, des tokens) sont bien estimées ; la couverture ne les compte pas, la phrase reste exacte.
- Tests : test_impact_opencode, test_mesure_opencode, test_bilan_opencode, test_bilan_tokens : 171 passés après correctif. ruff sur les fichiers touchés : aucune alerte.
- Complexité : 0 constat.

### Story 5, passe 1 (2026-12-10, SHA revu 8dcad55, CI absente : branche non poussée, consigne de l'orchestrateur ; tests ciblés locaux)

Périmètre : `git show 8dcad55` (doc OpenCode, CHANGELOG, version 0.26.0, phrases de page). Base à jour (master 7367892 ancêtre).

- Important · medium · second avis · corrigé : `mesurer-couts.md`, `bilan-tokens.md`, la skill `bilan-tokens` et le CHANGELOG disaient le PUE/WUE de « l'hébergeur réel, pas du nom ». Le code (`infra_impact`, validé en revue 4a passes 2 et 3) prend le provider s'il est connu, sinon l'éditeur d'après le nom pour Claude et Gemini, sinon le défaut pour un modèle ouvert (vérifié par exécution : `opencode`/`claude-sonnet-4-5` → anthropic, `openrouter`/`gemini-2-5-pro` → google, `opencode`/deepseek, glm, mistral → défaut). Doc réalignée, docstring précisé, code inchangé.
- Important · medium · second avis · corrigé : le test de la phrase « aucun modèle estimé » cherchait un littéral toujours présent dans le gabarit, sur un modèle local (autre branche). Remplacé par un rendu sous Node (`lancer_page` de `test_bilan_detail`), fr/en/de, pour les deux branches (modèle non estimé, modèle local) ; il échoue sur le gabarit d'avant la story.
- Nit · low · second avis · corrigé : « gratuit : compté en proxy » ; seul un gratuit au profil exact passe en proxy, un gratuit sans profil ni famille reste non estimé (`mesurer-couts.md`).
- Nit · low · second avis · corrigé : « connu : le coût est calculé » ; le coût stocké fait foi, le recalcul contrôle.
- Nit · low · second avis · rejeté : version de couts-session (0.2.2) inchangée et pas d'anomalie si `impact-opencode.json` manque. Le fichier n'est lu que par `scripts/mesure_opencode.py` du kit, pas par le plugin, dont le comportement ne change pas ; un fichier absent rend les alias vides (modèles en proxy ou non estimés, listés dans la couverture) et la section `local` absente donne `non_estime` avec la raison « parametre local », déjà visible.
- Nit · low · second avis · corrigé : docstring de `collecter_opencode` (« prêtes pour --detail ») ; `--detail` ne reprend que les appels Claude Code (`bd.construire(retenus, …)`).
- Tag de version : hors périmètre (orchestrateur).
- Tests : test_impact_opencode, test_bilan_opencode, test_mesure_opencode, test_bilan_i18n, test_bilan_detail, test_v024_skills_et_review (version) : 276 passés ; `claude plugin validate . --strict` : passé.
- Complexité : 0 constat.

### Story 5, passe 2 (2026-12-10, SHA revu 278b2e1, CI absente : branche non poussée, consigne de l'orchestrateur ; tests ciblés locaux)

Périmètre : `git diff 8dcad55 278b2e1` (correctifs de la passe 1).

- Important · medium · reviewer · corrigé : la phrase de la passe 1 « un modèle ouvert (Mistral, GLM, DeepSeek, Qwen…) prend le défaut » est fausse pour Qwen. `mesurer_couts.fournisseur` renvoie `google` pour « gemini », `mistral` (donc défaut ici) pour mistral, deepseek, glm, vibe, et `anthropic` pour tout autre nom ; vérifié par exécution de `infra_impact` : `opencode`/`qwen3-coder`, `openrouter`/`llama-4`, `opencode`/`gpt-5`, `opencode`/`kimi-k2` donnent `anthropic`. Doc (`mesurer-couts.md`, `bilan-tokens.md`, skill, CHANGELOG) et docstring réalignés sur ce comportement, code inchangé.
- Pre-existing · low · reviewer · reporté : un modèle non-Claude, non-Gemini chez un hébergeur inconnu (GPT, Qwen, Llama, Kimi) prend le PUE/WUE d'Anthropic faute de table plus fine ; décision de conception de la 4a, à traiter si une table de fournisseurs par nom est ajoutée.
- Vérifié, sans constat : doc de l'état gratuit (proxy seulement au profil exact, sinon non estimé : `mesure_opencode.py` l. 861), coût stocké qui fait foi (l. 509), `--detail` ne couvrant pas OpenCode, provider connu (`INFRA_PROVIDERS` : anthropic, google, google-vertex, mistral). Le test de page échoue (3 cas fr/en/de) si le ternaire du gabarit est inversé (essai fait, gabarit restauré) ; chaque cas a ses dossiers sous `tmp_path`, aucun état global ni ordre requis.
- Tests : test_impact_opencode, test_bilan_opencode ; ruff sur le fichier touché.
- Complexité : 0 constat.

## Réalisation

### Story 2 (2026-12-10) : coût et analyse par projet, en revue

`mesure_opencode.py` : `tarif_modele`, `cout_recalcule`, `chiffrer`, `par_modele` ; `mesurer_couts.py --opencode [base]` : `agents.csv` (une ligne par session et par ventilation) et `resume.md`. Choix et écarts à la spec :

- Codex n'est pas branché dans `mesurer_couts.py` (seulement dans `bilan_tokens.py`) : `--opencode` s'y branche comme `--vibe` / `--antigravity` (option à valeur facultative, base par `$OPENCODE_DB` sinon `~/.local/share/opencode/opencode.db`) mais se lance seul (erreur avec `--vibe` / `--antigravity`) et ne produit pas `arbres.csv`. Les blocs suivent la convention Codex (`cout` null, `impact` null, `mcx.marques_partielles`).
- Prix absent : `cout` null même si le coût stocké est positif (anomalie `cout_stocke_ignore`) ; catalogue absent ou illisible : tous les prix absents (`catalogue_indisponible`). Le coût stocké fait foi pour les prix connus et gratuits ; l'écart au recalcul (> 1e-9) est signalé (`ecart_cout`).
- Recalcul : `sortie × prix de sortie` (le prix `reasoning` du catalogue n'est pas utilisé), palier `context.gt` seul (les paliers `service_tier` et `batch` sont ignorés), cache sans prix = 0. Écriture par TTL : `5m`, sinon le TTL le plus court.
  Revue passe 1 : aligné sur la fonction de coût d'OpenCode 2.4.5 (lue dans `opencode-cli.exe`) : `context.gte` lu comme `gt`, paliers communs aux deux côtés, `cache.explicit.write` en repli, unité autre que `token` = prix absent, TTL sans `5m` = première valeur du catalogue.
- Report story 4a : l'impact reste `null`.

### Story 3 (2026-12-10) : bilan mensuel et page, revue passe 1 faite

`bilan_tokens.py --opencode [base]` branché comme Codex (`SOURCES_PAGE`, étiquette, mois UTC, `bilan["opencode"]`, marques partielles), page fr/en/de (`p-opencode` dans le gabarit, deux phrases au catalogue en/de). Choix et écarts :

- Coût (point laissé ouvert par la revue de la story 2) : le champ `cout` des blocs somme désormais le coût retenu (stocké, sinon recalcul), par mise à l'échelle des parts du recalcul ligne par ligne (`_parts_retenues`) ; recalcul nul mais coût positif : tout au poste `sortie`. Le bilan égale `resume.md` (test).
- Mois sans session OpenCode : aucune clé `opencode`, source absente, JSON et pages identiques à la sortie sans l'option (message sur stderr). Base absente ou de schéma inconnu : arrêt (code 1) si OpenCode est la seule source ; sinon message et source écartée.
- `couverture_modeles` : les blocs OpenCode y entrent (prix inconnu si `cout` null, impact non estimé toujours). Codex n'y entre toujours pas (oubli de la 0.25.0, non corrigé ici, à signaler).
- `--detail` : les lignes passent par `completer_pour_detail` mais ne sont pas injectées dans `bilan_detail.construire` (il chiffre au tarif Claude et exige `fichier`) : le détail ne couvre pas OpenCode, comme Codex ; l'agent OpenCode n'est donc pas dans `agent_type`.
- Fusion : `mcx.sommer_blocs` somme aussi les blocs OpenCode (clé source + modèle) ; `commande_fusion` fusionne l'en-tête `opencode`.

### Story 4a (2026-12-10) : impact hébergé et couverture, en revue

`mesure_opencode.py` : `normaliser_canonical`, `table_impact`, `resoudre_profil`, `calculer_impact`, `couverture` ; `impact-opencode.json` (alias, `local` vide pour la 4b) ; `mesurer_couts.impact` accepte `params` et `ttft_s` imposés (défaut inchangé). Choix et écarts :

- Résolution : clé exacte (`canonical_id` normalisé, à défaut l'identifiant du modèle, plus long préfixe de `tarifs.json` ; paramètres exacts sans TTFT exact, comme `mistral-small-4` : `proxy` avec le TTFT de la famille, correctif de revue) → alias → `family` du catalogue (clé de famille égale ou accolée par un tiret : `mistral-large` → `mistral`, `claude-opus` → `opus`) → non estimé. La famille ne vient jamais du nom du modèle (`mc.parametres` aurait replié `acme-opus-7` sur Opus). `profil` pour exact et alias, `proxy` pour la famille et pour un modèle gratuit (correctif de revue), `local` pour `ollama` (impact `null`, 4b).
- Formule : `mc.impact` (ImpactIA ou EcoLogits selon `--methode`, mix `--mix`), tokens du bloc sommés (formule linéaire), `appels` = somme exacte des `appels` des lignes. La ligne `reste` (`appels: 0`) apporte ses tokens, pas l'ordonnée de 17,88 ms ; la compaction compte pour un appel. Le PUE/WUE vient de l'hébergeur (`mo.infra_impact`) : celui du provider s'il est connu, sinon celui du nom pour Claude et Gemini, sinon le défaut (revue 4a passe 2).
- Bloc : `impact` `{grandeur: [min, max]}` ou `null`, `qualite`, `impact_cle` ; `statut.impact` = `calcule` / `proxy` / `indisponible`. Fusion multi-machines : impacts sommés, `proxy` l'emporte, un côté sans impact donne `null`.
- Couverture : `couverture.impact_proxy` (même forme que `impact_non_estime`) ; `impact_non_estime` regroupe désormais les blocs OpenCode sans impact (ni profil ni famille, ou local). Console : part des tokens, proxy, et ligne « impact couvert pour N appels sur M ... % des tokens de sortie couverts » ; page fr/en/de : phrase calculée par `BILAN.modeles` (`qualite`). Un bloc de seules lignes `reste` (0 appel, des tokens) compte dans la couverture.
- Robustesse A4 : `_profil_valide` (4 paramètres et TTFT finis et positifs), `calculer_impact` ne lève rien (mix ou méthode inconnus → `null`), table d'alias illisible → vide, fiche de catalogue malformée ignorée.
- `impact-opencode.json` livré avec `alias: {}` : aucun alias vérifié à ce jour (tous les modèles du poste résolus par clé exacte ou famille). À remplir quand un `canonical_id` réel ne tombe pas sur une clé de `tarifs.json`.

### Story 4b (2026-12-10) : formule locale Ollama, en revue

`mesure_opencode.py` : `parametres_locaux`, `calculer_impact_local`, `hypotheses_locales`, `libelle_hypotheses` ; `par_modele(..., mix_local, table)` ; `--mix-local` (défaut `FRA`) dans `mesurer_couts.py` et `bilan_tokens.py`. Choix et écarts :

- Paramètres dans la section `local` de `impact-opencode.json` (A5, pas de seconde table), valeurs par défaut **hypothétiques, non mesurées** : `p_machine_w` 200 (poste de bureau avec GPU grand public sous charge), `fabrication_kgco2e` 350 (ordre de grandeur des analyses de cycle de vie publiées pour un poste fixe), `duree_vie_ans` 5, `sortie_tokens_par_s` 30, `entree_tokens_par_s` 400 (débits supposés d'un modèle de 4 à 35 Md quantifié sur GPU grand public). Aucune donnée réelle sur le poste (A7) : à surcharger dans le fichier.
- Durée (revue passe 1) : par ligne, la durée mesurée de l'appel (`duree_s`, `time.completed − time.created`) si elle est finie, strictement positive et au plus `DUREE_LOCALE_MAX_S` = 1 800 s (au-delà : veille, outil bloqué), même valeur aux deux bornes. Sinon (et pour le reste non ventilé, qui n'est pas un appel), estimation `sortie / sortie_tokens_par_s + entree / entree_tokens_par_s` (entrée + écriture du cache) pour la borne basse, la borne haute y ajoutant la lecture du cache comme entrée. Le bloc porte `appels_duree_mesuree` (sommé par la fusion) ; `statut.raisons`, la console et `resume.md` donnent la part mesurée. Limite : la durée mesurée couvre tout l'intervalle du message (file d'attente, éventuellement l'exécution d'outils), donc plutôt un majorant.
- Tag : `parametres_tag` (`qwen3.6:35b-a3b` → `{"total_md": 35, "actifs_md": 3}`, `4b` → actifs `null`, `latest`, `8x7b`, `e4b` → `null`), dans le bloc et `statut.raisons`, pour l'affichage seulement : aucune loi débit/paramètres sourcée, donc les débits par défaut sont les mêmes pour tout modèle (limite). `/api/show` n'est pas implémenté (aucun appel réseau), reporté.
- `E_IT = durée × P_machine / 3600` ; GWP = `E_IT × mix + fabrication × durée / (durée de vie en s)` ; eau = énergie × WUE du mix (ni WUE de site, ni PUE) ; énergie primaire et ADPe = énergie × facteurs du mix, sans fabrication (le fichier ne donne que le GWP). La méthode (`--methode`) n'a pas d'effet sur le local.
- Mix : `--mix-local` (défaut `FRA`), indépendant de `--mix`, affiché dans les hypothèses et stocké dans le bilan (`mix_local`). La fusion refuse des blocs locaux aux hypothèses différentes (mix local ou paramètres de la machine), comme pour `--mix`.
- Robustesse A4 : paramètre absent, texte, booléen, nul, négatif ou non fini, section `local` absente ou mal formée, mix inconnu : `impact` `null`, `qualite` `non_estime`, raison « parametre local absent ou invalide (noms) » dans `statut.raisons` ; jamais d'exception.
- Couverture : un bloc local avec impact a `qualite = local` et entre dans la part couverte (profil + proxy + local) ; `impact_non_estime` ne regroupe plus que les blocs sans impact (« ni profil ni famille, ou paramètre local invalide »). Libellés réalignés (console, `resume.md`, page).
- Hypothèses : champ `hypotheses` du bloc local (conservé par la fusion), affichées en console, dans `resume.md` et sur la page (fr, en, de).
