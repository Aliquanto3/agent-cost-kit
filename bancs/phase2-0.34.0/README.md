# Phase 2 du banc 0.34.0 — pilote portable

Ce dossier joue la phase 2 de `docs/spec-0.34.0-multi-harnais.md` (« Phase 2 — chaînes croisées ») depuis n'importe quel poste Windows, sans les fichiers hors dépôt de la tour. Tout se reconstruit depuis GitHub : les deux dépôts de stories sont publics, et les 6 livrés R1 de la 0.33.0 sont dans `r1/`.

Ce qui est joué (issue de la phase 1, `docs/banc-multi-harnais.md` sur la branche `docs/banc-0.34.0-resultats`) :

- **R0** : orchestrateur Opus (`lancer_role.py --harnais claude --role orchestrateur`), puis les sous-agents du kit `dev-story` (Sonnet), `second-avis` (Haiku) et `reviewer` (Opus). 6 chaînes.
- **M1** : le même, sauf que le `dev-story` passe par `lancer_role.py --harnais vibe --role dev-story` (`cost-kit-dev` = flash/high), appelé par l'orchestrateur. 6 chaînes.
- **R1** : pas rejoué. Ses 6 livrés de la 0.33.0 sont rejugés (`r1/*.patch`, coûts d'origine dans `r1/r1.json`).
- **Juge** : Neon Medium (`inherit`) par `bancs/banc_contre_revue_antigravity.py`, soit 18 contre-revues (R0, M1 et R1), jouées par `agy` (`contre-revues`), ou à la main dans l'application en repli.
- Stories `usine-6-12` et `frugal-9-3`, 3 essais chacune, ordre tiré au sort (graine 342, consignée dans `plans/P2.json`).

## Fichiers

| Fichier | Rôle |
|---|---|
| `banc_p2.py` | pilote (stdlib) : `verifier-poste`, `plan`, `prep`, `run`, `statut`, `antigravity`, `contre-revues`, `bilan` |
| `contre_revue_agy.py` | contre-revues par `agy` (commande `contre-revues`) |
| `banc_p3.py`, `plans/P3.json` | phase 3 : chaînes M7 (Neon développeur), essais M8 (Neon relit, Opus corrige), juge DeepSeek (voir « Phase 3 ») |
| `banc_p6.py`, `plans/P6.json` | phase 6 : R0-S, la chaîne Claude enchaînée par script (voir « Phase 6 ») |
| `banc_p5.py`, `plans/P5.json` | phase 5 : M11 (Helium relit le livré de R0) et M12 (passe d'Opus seule), voir « Phase 5 » |
| `banc_p4.py`, `plans/P4.json` | phase 4 : M10 (Helium développeur) et M9 (Helium second avis sur le code du dev de R0, voir « Phase 4 ») |
| `plans/P2.json` | plan figé : 12 chaînes dans l'ordre tiré, 6 livrés R1, ordre des 18 contre-revues. `banc_p2.py plan` le régénère à l'identique (`tests/test_banc_p2.py` le vérifie) |
| `r1/*.patch`, `r1/r1.json` | livrés R1 de la 0.33.0 (`git diff --binary base..livré`) ; SHA, coût et oracles d'origine |

La racine de travail (clones, sorties, prompts) est hors du dépôt : `BANC_P2_RACINE`, ou par défaut `../_hors-depot/banc-0.34.0-p2` à côté du clone du kit. Le journal va dans `bancs/resultats/0.34.0/journal.csv` (même en-tête qu'en phase 1, `phase` = 2, chemins personnels masqués en `~`).

## Pas-à-pas sur le portable

### 1. Installation (une fois)

1. Outils : `git`, `gh` (connecté), `uv`, Claude Code (`claude`, connecté au compte Max), Mistral Vibe (`vibe`, connecté), et Antigravity CLI (`agy`, `agy login`, compte Google AI Pro) ; à défaut, l'application Antigravity.
2. Plugin du kit, version 0.40.0 ou plus, en portée utilisateur : `claude plugin marketplace add Aliquanto3/agent-cost-kit` puis `claude plugin install agent-cost-kit@agent-cost-kit`. Mod `suivi-run` aussi (`claude plugin install suivi-run@agent-cost-kit`) : il écrit `~/.claude/cost-kit/quota.json`, sans lequel le run s'arrête (voir « Garde-fous »). Le fichier n'apparaît qu'après une session Claude Code interactive où le mod est actif.
   Vibe n'a pas de commande d'état de connexion sans appel de modèle : ouvrir `vibe` une fois et le fermer sans rien envoyer (un écran de connexion signale un compte déconnecté).
3. Alias Vibe du kit (`cost-kit-dev` = `mistral-5-0-flash` / `high`) et agents Vibe : `uv run --no-project python scripts/installer_vibe.py`. Ajouter aussi, si absent, un modèle `deepseek-v4-1-flash-1017` en `thinking = "high"` dans `~/.vibe/config.toml` (orchestrateur Vibe recommandé ; juge de repli).
4. Le kit : `gh repo clone Aliquanto3/agent-cost-kit`, puis `git switch feat/banc-phase2-portable`. Si la PR #137 (résultats de la phase 1) est fusionnée, rebaser d'abord la branche sur `origin/master` : le journal de phase 1 y est, et la phase 2 s'y ajoute. Sinon, le journal part vide et se fusionne à la main à l'intégration.

### 2. Vérifier le poste

```
uv run --no-project python bancs/phase2-0.34.0/banc_p2.py verifier-poste
```

Il contrôle les 5 outils et leur version, la connexion de `gh` (`gh auth status`) et de `claude` (`claude auth status`, sans appel de modèle), le plugin (0.40.0 ou plus), les modèles Vibe (flash/high par `cost-kit-dev`, deepseek/high), l'espace disque (25 Go libres pour 18 clones et leurs venv) et le pool non paginé du noyau (moins de 3 Go). Il signale aussi un `quota.json` absent, et dit si `agy` est présent et connecté (avis seulement). Code 0 : poste prêt. Code 1 : il liste ce qui manque.

### 3. Préparer

```
uv run --no-project python bancs/phase2-0.34.0/banc_p2.py prep
```

Il clone les dépôts publics `Aliquanto3/usine-migration-jira-demo` et `Aliquanto3/frugal-ai-workbench`, et vérifie que la base et la tête de chaque story existent sur GitHub. S'il en manque une, il s'arrête sans rien préparer (code 2) et le dit. Sinon il écrit les specs tronquées (`specs/`), prépare un clone jetable par chaîne et par essai (sans remote, `main` locale à la base, `uv sync`), et les 6 clones R1 avec leur `livre.patch` appliqué et commité (`uv sync` aussi : le juge doit pouvoir les exécuter). Relancé, il garde les clones déjà prêts (un clone R1 sans venv garni est refait). Compter de 10 à 30 min (venv de `frugal-ai-workbench`).

### 4. Le run de nuit

```
uv run --no-project python bancs/phase2-0.34.0/banc_p2.py run bancs/phase2-0.34.0/plans/P2.json --workers 2
```

- 2 chaînes à la fois sur un portable (la spec permet 3 sur la tour). Une chaîne dure de 30 min à 1 h 30.
- Reprise : un essai terminé sans incident est sauté. Un essai « à rejouer » (incident de harnais, dont la coupure par quota) est rejoué **une fois** automatiquement à la relance de `run` (compteur `rejeux` du `resultat.json`, incidents d'avant dans `incidents_precedents`) ; jamais s'il porte un incident de protocole (écriture hors clone, M1 sans appel Vibe, merge, commits du dev perdus). Au-delà, `--rejouer` seulement. `--only P2/R0/usine-6-12/e1,…` (identifiants complets) restreint le run ; les sorties précédentes sont gardées à côté, leur coût est reporté.
- Chaque essai : orchestrateur par `lancer_role.py`, rapport repris de la sortie standard si le fichier manque (écart 16), appels imbriqués journalisés (chaque code non nul de `lancer_role.py` est un incident), contrôles Git (`.git/banc-shas.txt`, commits du dev au livré, aucun merge), oracles du dépôt, empreinte hors clone, `livre.patch`, coût par `mesurer_couts.py --appels`. Le clone est gardé pour les contre-revues.
- `statut` donne l'état et le coût cumulé ; `bilan` écrit `bilan.csv` dans la racine.

### 5. Contre-revues (après le run)

```
uv run --no-project python bancs/phase2-0.34.0/banc_p2.py contre-revues bancs/phase2-0.34.0/plans/P2.json
```

Il joue les 18 contre-revues par Antigravity CLI (`agy`, connecté par `agy login` au compte Google AI Pro ; PATH, sinon `%LOCALAPPDATA%\agy\bin\agy.exe`), une à la fois dans l'ordre du plan, avec la même consigne que les prompts manuels. Les 18 passent par ce même outil : le juge reste identique d'une configuration à l'autre.

- Options : `--only <identifiants>`, `--rejouer` (refait aussi les réussies ; l'ancien JSON devient `ancien-…`, son coût reste compté), `--modele` (défaut `gemini-4-neon-medium`), `--delai` en secondes (défaut 1800 ; à l'expiration, tout l'arbre de processus est tué).
- Sortie : `antigravity/<id>/out/cr-<story>-<étiquette>-e1.json`. Un clone sans venv garni est sauté sans être payé (code 1). Un échec (code, délai, statut, réponse vide, autre modèle) écrit `echec-…json`, que `bilan` ignore ; relancer la commande le rejoue. Trois échecs de suite arrêtent (code 3) ; des échecs isolés rendent le code 1.
- Le juge ne reçoit, par `--add-dir`, que `entree-juge/<id>/` (consigne, diff, spec et fiches ; vidé à chaque appel) ; répertoire courant : le clone. Réglages d'appel : écriture et commandes Git qui modifient refusées ; `read_file` refusé sur les dépôts du kit, les clones de travail voisins des deux projets, et toute la racine sauf ce clone et cette entrée ; `useG1Credits` à `false`. Ses commandes n'ont pas de réseau : `UV_NO_SYNC=1` fait prendre à `uv run` le venv du clone tel quel. Flux, stderr, stdin et réglages de chaque essai restent dans `antigravity/<id>/`.
- Arrêts (code 3) : quota Gemini à 10 % de reste ou moins sur une fenêtre, ou illisible (`agy usage --json`) ; plafond de la phase. Un `HEAD` ou un `git status` du clone qui change est un incident, sans nettoyage.
- Incident « isolement du juge » : `uv run python -c` lit partout malgré les refus, donc le flux est relu après chaque appel. Un outil qui cite `verite-terrain` ou un chemin interdit est consigné, avec « (refusé) » si `agy` l'a bloqué. Un accès non refusé peut fausser le verdict : lire le flux, puis rejouer par `--only <id> --rejouer` s'il a abouti. Un chemin construit par le code du juge échappe à ce contrôle.
- Une seule commande `contre-revues` à la fois par racine (code 3 sinon). `--modele` n'accepte qu'un modèle Gemini, seul groupe de quota surveillé (code 64).

**Repli manuel** (application Antigravity) :

```
uv run --no-project python bancs/phase2-0.34.0/banc_p2.py antigravity bancs/phase2-0.34.0/plans/P2.json
```

Il écrit pour chaque livré `diff.patch` et `spec-et-fiches.md` (la spec tronquée, plus les fiches de `bancs/verite-terrain.json` à juger, f08 exclue), puis deux fichiers `antigravity-session-1.md` et `antigravity-session-2.md` de 9 appels chacun (ordre tiré au sort, livrés R0, M1 et R1 mêlés). Pour chaque fichier : ouvrir une session Antigravity **sur le dépôt agent-cost-kit du portable**, modèle Neon Medium, relever le quota Google AI Pro, coller le prompt, relever le quota après. Une session par fenêtre de 5 h (environ 3 points par revue, donc 27 points par session).

### 6. Dépouillement (session Claude, une fois les contre-revues faites)

Règle de décision de la spec, figée avant le premier run (« Règle de décision ») :

1. Par configuration (R0, M1, R1) et par story : Q(X) = défauts medium+ certains restés dans le livré, cumulés sur 3 essais. Sources, dans cet ordre : oracles (`oracles_rc` de `bilan.csv`), fiches jugées PRESENT par Neon (`cr-*.json` de chaque livré), puis constats medium+ certains de la contre-revue.
2. Disqualifiants : manquement au protocole sur une chaîne (incident Git, écriture hors clone, M1 sans appel Vibe), ou plus d'un incident de harnais sur six essais. Un essai coupé par un quota est un incident, rejoué une fois.
3. Qref = min(Q(R0), Q(R1)) par story. Au niveau : Q(X) ≤ Qref + 1 sur chaque story.
4. Meilleure chaîne d'un seul harnais : la moins chère de R0 et R1 parmi celles au niveau. M1 **gagne sur le coût** s'il est au niveau et coûte au plus 80 % de celle-ci sur chacune des deux stories ; **sur la qualité** s'il a au moins 3 défauts de moins que Qref cumulés sur les deux stories, sans dépasser Qref + 1 nulle part ni coûter plus que R0.
5. Niveau `indicatif`. Tout cas hors règle est consigné et soumis à Anaël, jamais tranché par la session.

Les résultats et les écarts du jour vont dans `docs/banc-multi-harnais.md` (section « Phase 2 »), le journal dans `bancs/resultats/0.34.0/journal.csv`.

## Garde-fous

- **Plafond 58 $** en équivalent API pour la phase 2 (devis de 37 $, relevé par Anaël à 54 $ le 2026-12-22, puis à 58 $ le 2026-12-25), dont 16 $ réservés aux 18 contre-revues Neon. `contre-revues` n'en lance plus quand les chaînes, les contre-revues déjà payées (échecs compris) et 1 $ de réserve dépassent 58 $ ; un coût non mesuré compte 1 $. Le pilote n'ouvre plus de chaîne quand les chaînes cumulées, plus le `max_price` des chaînes en vol (6 $, 8 $ en M1 avec le dev Vibe), atteignent 42 $ : la chaîne suivante attend la fin de celles en vol. Un coût non mesuré est un incident, compté à ce `max_price`. Alerte dès 30,40 $ (80 % du plafond total, réserve déduite).
- **Quota** : avant chaque chaîne, le pilote lit `~/.claude/cost-kit/quota.json` (mod `suivi-run`) et s'arrête si une fenêtre atteint 90 % et que sa `remise` n'est pas passée (un relevé d'avant la remise ne bloque plus). Fichier absent ou illisible : arrêt (code 3, « quota inconnu »). Option explicite `--sans-quota` : le pilote ne lit plus le quota, et la session le relève (`/usage`) avant chaque série et à chaque réveil, et coupe le run à 90 %.
- **Pool non paginé** : arrêt à 5 Go (décision d'Anaël du 2026-12-25 ; la spec disait 3 Go ; `BANC_P2_SEUIL_POOL_GO` pour le changer, à consigner en écart).
- **Pas de `--bare`** : `lancer_role.py` ne l'emploie jamais, hooks, plugins et `CLAUDE.md` restent chargés.
- **Aucune fusion, aucun push** depuis les chaînes (`--disallowedTools` de `lancer_role.py`, clones sans remote). La session du portable ne fusionne aucune PR.
- Arrêt du run, ou alerte : prévenir Anaël (notification) et ne rien relancer avant sa réponse.

## Phase 3 : Neon développeur (M7) et second relecteur (M8)

Protocole et règle de lecture : `docs/spec-banc-neon.md`. Mêmes commandes, avec `plans/P3.json` (graine 343, `plan --phase 3`). Racine à part : `BANC_P3_RACINE`, défaut `../_hors-depot/banc-0.34.0-p3` ; celle de P2 n'est que lue. M8 a sa commande, `m8` : `run` ne le joue jamais.

```
uv run --no-project python bancs/phase2-0.34.0/banc_p2.py prep bancs/phase2-0.34.0/plans/P3.json
uv run --no-project python bancs/phase2-0.34.0/banc_p2.py contre-revues bancs/phase2-0.34.0/plans/P3.json --only P2/R0/usine-6-12/e1,P2/R0/usine-6-12/e2,P2/R0/usine-6-12/e3,P2/R0/frugal-9-3/e1,P2/R0/frugal-9-3/e2,P2/R0/frugal-9-3/e3
uv run --no-project python bancs/phase2-0.34.0/banc_p2.py run bancs/phase2-0.34.0/plans/P3.json --workers 2
uv run --no-project python bancs/phase2-0.34.0/banc_p2.py m8 bancs/phase2-0.34.0/plans/P3.json
uv run --no-project python bancs/phase2-0.34.0/banc_p2.py contre-revues bancs/phase2-0.34.0/plans/P3.json
uv run --no-project python bancs/phase2-0.34.0/banc_p2.py bilan bancs/phase2-0.34.0/plans/P3.json
```

- **M7** : `run` demande `lancer_role.py --harnais antigravity` (story N.1). Il s'arrête (code 3) si `lancer_role.py` ne l'a pas, si les agents du plugin installé ne sont plus ceux de R0 (0.40.1), si le quota Gemini est à 10 % de reste ou illisible, ou à 28 $ de chaînes. Ne pas mettre le plugin à jour avant la fin de la phase. Le flux de Neon est relu : un accès abouti hors de son clone est un incident de protocole, jamais rejoué seul. Un modèle Claude que R0 n'a pas utilisé est noté dans `ecarts`.
- **M8** : `m8` joue les 6 essais un à un, après `prep` (options `--only`, `--rejouer`, `--delai`, `--sans-sync`, `--sans-oracles`, `--sans-quota`). Chaque essai clone le livré R0 (`clones-m8`, clone R0 jamais modifié), fait relire à Neon le diff dans ce clone rendu aveugle (la base et un seul commit, sans la revue d'Opus), remet l'histoire complète, puis donne sa liste à Opus (`reviewer`), qui corrige et commite. Un essai réussi n'est pas rejoué ; un échec technique l'est une fois, en relançant la commande ; un incident `M8 : ` seulement avec `--rejouer`. Il s'arrête (code 3) aux mêmes garde-fous que M7, à 40 $ engagés (4,2 $ réservés par essai, dont 3 $ au plus pour Opus) ou après 3 échecs de suite. Une coupure compte la réserve. `cout_usd` ne porte que les deux appels ; `bilan` y ajoute celui de R0 et donne les rejeux à part (`cout_rejeux`). Un accès d'Opus hors de son clone est écrit dans `notes`, sans incident. Comme pendant `run`, ne rien modifier dans le worktree du kit.
- **Juge** : DeepSeek high par Vibe, avec la consigne et les fiches des contre-revues de P2. Il ne demande ni `agy` ni M7 joué. Chaque livré est cloné sous un nom neutre (`J-<story>-<rang>`, correspondance dans `juge/correspondance.json`), puis le clone est supprimé. Résultat : `juge/J-…/out/jugement.json`. Un accès hors du clone, ou une session illisible, écarte le jugement : relancer la commande le rejoue une fois, ensuite `--rejouer`. Un livré dont le HEAD a changé est rejugé.
- **Pendant `run`** : ne rien commiter, tirer ni modifier dans le worktree du kit qui lance le pilote (hors `bancs/resultats/`), ni dans la configuration de Vibe. Leur empreinte est comparée avant et après chaque chaîne : un changement donne « ÉCRITURE HORS CLONE » aux chaînes en vol, incident de protocole jamais rejoué seul.
- **Plafond** : 50 $ (`plafonds` du plan ; 40 $ au départ, relevé par Anaël le 2026-12-25 pour jouer les 6 essais M8), M7, M8 et juge compris. Une seule commande de la phase 3 à la fois par racine.
- `bilan` écrit `bilan/bilan-p3.csv` et le rapport de coût à R0 par story. Le calcul de Q (écart 2 de la spec compris) reste à la main.

## Prompt à coller dans la session Claude du portable

Ouvrir Claude Code à la racine du clone du kit, sur la branche `feat/banc-phase2-portable`, puis coller :

```
Tu pilotes ce soir la phase 2 du banc 0.34.0, seul, jusqu'au matin. Lis d'abord bancs/phase2-0.34.0/README.md et les sections « Phase 2 — chaînes croisées », « Mesure », « Règle de décision » et « Devis » de docs/spec-0.34.0-multi-harnais.md. Ne modifie ni la spec, ni les oracles, ni les fiches, ni le plan, ni les agents du kit.

1. Lance `uv run --no-project python bancs/phase2-0.34.0/banc_p2.py verifier-poste`. S'il manque quelque chose, corrige ce qui est une installation (README, étape 1) et relance ; sinon arrête-toi et dis-moi quoi.
2. Lance `uv run --no-project python bancs/phase2-0.34.0/banc_p2.py prep`, en arrière-plan (run_in_background), et attends sa fin. Code 2 : un SHA de base manque sur GitHub, arrête-toi et dis lequel.
3. Relève le quota Claude (/usage) et note-le. Lance en arrière-plan `uv run --no-project python bancs/phase2-0.34.0/banc_p2.py run bancs/phase2-0.34.0/plans/P2.json --workers 2`. Attends sa fin sans sonder en boucle : un réveil au plus toutes les 30 min, pour lire `banc_p2.py statut` et le quota. Ne lance rien d'autre de lourd sur le poste pendant le run.
4. Si le run s'arrête (code 3 : plafond, quota à 90 %, quota inconnu ou pool non paginé) : quota, attends la remise puis relance la même commande `run` ; quota inconnu (pas de quota.json), relance avec `--sans-quota` et relève /usage toi-même à chaque réveil, en coupant le run à 90 %. À la relance, le pilote rejoue seul une fois un essai « à rejouer » (jamais un incident de protocole) : n'utilise pas `--rejouer`. Signale-moi chaque incident. Ne dépasse jamais le plafond de 58 $ ; à l'alerte, préviens-moi.
5. À la fin du run : `banc_p2.py contre-revues bancs/phase2-0.34.0/plans/P2.json` en arrière-plan, puis `banc_p2.py bilan bancs/phase2-0.34.0/plans/P2.json`. Code 1 : relance une fois la même commande. Code 3 sur quota : attends la remise affichée et relance ; autre code 3, préviens-moi. Si `agy` est absent ou non connecté : `banc_p2.py antigravity …` et laisse-moi les chemins des deux prompts.
6. Consigne dans docs/banc-multi-harnais.md une section « Phase 2 » : déroulé, coûts par configuration et par story, incidents, écarts au protocole datés (horloge lue par Python). Le dépouillement selon la règle de décision attend les contre-revues.
7. Commite le journal (bancs/resultats/0.34.0/journal.csv) et le document avec le préfixe `docs(banc):`, pousse la branche feat/banc-phase2-portable. Aucune PR fusionnée, aucun push --force.

Rends-moi au matin, en 15 lignes au plus : essais faits et à rejouer, coût cumulé, quota avant et après, incidents, ce qui m'attend.
```

## Phase 4 (Helium)

Protocole : `docs/spec-banc-helium.md`. Racine `BANC_P4_RACINE` (défaut `../_hors-depot/banc-0.34.0-p4`) ; P2 et P3 ne sont que lues. Plafond : 30 $, juge compris.

```
uv run --no-project python bancs/phase2-0.34.0/banc_p2.py prep bancs/phase2-0.34.0/plans/P4.json
... m9 bancs/phase2-0.34.0/plans/P4.json --only P4/M9/usine-6-12/e1    # un essai seul, à contrôler
... m9 bancs/phase2-0.34.0/plans/P4.json                               # les cinq autres
... run bancs/phase2-0.34.0/plans/P4.json                              # M10 : usine-6-12 seulement sans --only
... contre-revues bancs/phase2-0.34.0/plans/P4.json                    # puis statut, bilan
```

M9 : un dossier de sortie par appel (`out/<essai>/helium`, `opus-1` à `opus-3`) ; passes, coûts et ligne « Important : N » de chaque passe dans `resultat.json`. `frugal-9-3` en M10 attend l'accord d'Anaël.

## Phase 5 (Helium ajouté)

Protocole : `docs/spec-banc-helium-ajoute.md`. Racine `BANC_P5_RACINE` (défaut `../_hors-depot/banc-0.34.0-p5`) ; P2, P3 et P4 ne sont que lues. Plafond : 18 $, juge compris. `run`, `m8` et `m9` sont refusés.

```
uv run --no-project python bancs/phase2-0.34.0/banc_p2.py prep bancs/phase2-0.34.0/plans/P5.json
... relus bancs/phase2-0.34.0/plans/P5.json --only P5/M11/usine-6-12/e1,P5/M12/usine-6-12/e1    # à contrôler
... relus bancs/phase2-0.34.0/plans/P5.json                               # les dix autres
... contre-revues bancs/phase2-0.34.0/plans/P5.json                       # puis statut, bilan
... lecture bancs/phase2-0.34.0/plans/P5.json                             # correctifs sous noms neutres
```

`lecture` écrit `lecture/correctifs-aveugles.md` et `lecture/correspondance.json` (à n'ouvrir qu'après les comptes) ; elle refuse s'il manque un essai, et ne réécrit une correspondance qu'avec `--rejouer`.

## Phase 6 (R0-S)

Protocole : `docs/spec-banc-r0s.md`. Racine `BANC_P6_RACINE` (défaut `../_hors-depot/banc-0.34.0-p6`) ; les autres ne sont que lues. Plafond : 20 $, juge compris. `m8`, `m9` et `relus` sont refusés. Aucun essai payant sans le feu vert d'Anaël.

```
uv run --no-project python bancs/phase2-0.34.0/banc_p2.py prep bancs/phase2-0.34.0/plans/P6.json
... run bancs/phase2-0.34.0/plans/P6.json --only P6/R0-S/usine-6-12/e1    # un essai seul, à contrôler
... run bancs/phase2-0.34.0/plans/P6.json                                 # les cinq autres, un à la fois
... contre-revues bancs/phase2-0.34.0/plans/P6.json                       # puis statut, bilan
... lecture bancs/phase2-0.34.0/plans/P6.json                             # les 12 livrés sous noms neutres
```

Un dossier de sortie par appel (`out/<essai>/dev`, `avis`, `opus-1` à `opus-3`). `lecture` écrit `lecture/livres-aveugles.md` et `lecture/correspondance.json` (à n'ouvrir qu'après les comptes).

## Phases 7 à 10 (bancs de conclusion)

Protocoles et règles : `docs/spec-bancs-conclusion.md`. Un seul pilote, `banc_conclusion.py`, racines `BANC_P7_RACINE` à `BANC_P11_RACINE` (défaut `../_hors-depot/banc-0.34.0-p7` à `-p11`). Plafonds : 0, 50, 22, 58 et 36 $. Aucun essai payant sans le feu vert d'Anaël.

```
uv run --no-project python bancs/phase2-0.34.0/banc_conclusion.py verifier --phase 8
... prep --phase 8                                              # phase 10 : --configs R0-S,A1 (R0 toujours joué)
... run --phase 8 --accord 42 --only P8/M/usine-6-12/e1         # PAYANT : un essai seul, à contrôler
... run --phase 8 --accord 42                                   # le reste, un essai à la fois
... lecture --phase 8                                           # un paquet et une grille par story
... figer --phase 8 <racine>/lecture/comptes-usine-6-12-1.json  # un fichier par story et par lecteur
... decision --phase 8
```

Un incident arrête la série (code 3) ; l'essai n'est rejoué qu'avec `--only <id> --rejouer`. Le venv est créé au début de l'essai et supprimé à la fin. N'ouvrir `lecture/correspondance-<story>.json` qu'après `decision`.

### Format des comptes

Un JSON par story et par lecteur, sous `lecture/`. Chaque table a une entrée par nom du paquet, liste vide comprise. `gravites` (high, medium ou low) reprend la grille pour les défauts connus ; un défaut ajouté prend un nouveau numéro.

| Phase | Lecteurs | Exemple |
|---|---|---|
| 7 et 10 | `1`, `2` (jusqu'à 4 en phase 10 si la phase 7 le demande), puis `"arbitrage"` | `{"phase": 7, "story": "usine-6-12", "lecteur": 1, "gravites": {"U01": "medium", "N03": "low"}, "presents": {"L01": ["U01"], "L02": []}}` |
| 8 | `1` | `{"phase": 8, "story": "usine-6-12", "lecteur": 1, "gravites": {"U01": "medium"}, "corriges": {"C01": ["U01"]}, "regressions": {"C01": []}}` |
| 11, liste (avant `lecture`) | aucun champ `lecteur` | `{"phase": 11, "story": "usine-6-11", "gravites": {"U01": "high"}, "titres": {"U01": "..."}, "presents": {"D1": ["U01"], "D2": [], "D3": []}}` |
| 11, comptes | `1` | `{"phase": 11, "story": "usine-6-11", "lecteur": 1, "gravites": {"U01": "high", "N01": "high"}, "corriges": {"C01": ["N01"]}, "regressions": {"C01": []}, "presents_ajouts": {"D1": ["N01"], "D2": [], "D3": []}}` |
| 9 | `1` | `{"phase": 9, "story": "usine-6-11", "lecteur": 1, "vues": {"V01": ["f01"]}, "faux": {"V01": 0}}` |

Phase 11 : `liste --phase 11`, `figer` la liste de chaque story, puis `lecture`, `figer` les comptes et `decision`. `gravites` des comptes reprend toute la liste ; `presents_ajouts` (départs où se trouvait chaque défaut ajouté) est obligatoire dès qu'il y a un ajout, avec des listes vides s'il n'était dans aucun départ. Une fois la liste figée, un défaut qu'on y a oublié pour un départ s'ajoute sous un nouveau numéro.

`presents` : défauts qui restent dans le livré. `corriges`, `regressions` : ce que le correctif répare ou casse. `vues` : fiches relevées par un constat étiqueté ; `faux` : nombre de constats medium ou plus qui sont faux. L'arbitrage se fige après les lecteurs et ne change que leurs désaccords.

Phases 7, 8 et 10 : `desaccords`, facultatif, donne la gravité que le lecteur aurait choisie, par exemple `"desaccords": {"U01": "low"}`. Il n'entre dans aucun compte ; `decision` l'affiche pour la sensibilité.
