# Re-tester le kit quand de nouveaux modèles sortent

Les réglages du kit (Sonnet pour coder, Opus pour relire, Haiku pour le second avis et les recherches, effort medium, cache par défaut) reposent sur des mesures faites avec les modèles d'octobre 2026 : Opus 5.5, Sonnet 5.5, Haiku 5.5. À chaque nouvelle génération, ou à chaque changement de prix, refaites les bancs ci-dessous avant de changer un réglage. Ils tournent sur vos propres dépôts. Comptez environ 60 $ pour tout refaire, dont 50 $ pour le banc A contre kit.

## Avant de commencer

1. **Prix.** Relevez la page officielle (`platform.claude.com/docs/en/about-claude/pricing`) : entrée, écriture du cache à 5 min et à 1 h, lecture du cache, sortie, et seuils de contexte long. Mettez à jour `prix` dans `plugins/couts-session/donnees/tarifs.json` (une entrée par identifiant de modèle, avec repli par famille), puis `py plugins/couts-session/donnees/generer_tarifs.py` pour le mod. Un écart sur la lecture du cache fausse tout : c'est 40 % du coût, et Sonnet a déjà été compté au double par erreur.
2. **Noms des modèles.** `famille()` reconnaît les modèles par le nom de leur famille (`opus`, `sonnet`, `haiku`, `fable`). Ajoutez toute nouvelle famille dans `prix.familles` de `tarifs.json`, et chaque nouvelle génération dans `prix.modeles` (une génération n'a pas le tarif de la précédente).
3. **Réglages de Claude Code.** Vérifiez dans la doc que `CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH`, `subagentPromptCacheTtl`, `syncClaudeAiSkills` et les champs `model`, `effort`, `tools` et `disallowedTools` du frontmatter existent toujours, avec le même sens.
4. **Corpus.** `corpus.json` consigne les stories rejouables (dépôt, base, tête, spec, lignes de spec à garder) et `verite-terrain.json` les défauts connus de chacune, une fiche par défaut. Le corpus d'octobre 2026 n'avait pas été consigné : celui-ci date du 2026-11-10 (6 stories, 2 dépôts, 13 fiches). Ajoutez-y vos stories plutôt que d'en reconstituer un. Une fiche dont `validation` est `null` n'a pas été tranchée par un humain et ne compte pas dans un taux publié.
5. **Permissions.** Le classifieur du mode auto refuse de lancer des sessions en `bypassPermissions`. Les bancs tournent donc avec `reglages-banc.json` (`--settings`) : `acceptEdits`, liste d'outils explicite (édition, `git` local, `uv run`, lecture en shell), ni réseau ni push. Rejouez le développement dans un clone jetable sans remote, pas dans un worktree du dépôt réel : avec une liste trop courte, les agents se voient refuser `git add` et `git commit` (8 à 15 refus par chaîne le 2026-11-10).

## Les bancs, par ordre d'utilité

| # | Question | Banc | Coût | Décision qui en dépend |
|---|---|---|---|---|
| 1 | Quel relecteur trouve les défauts ? | Contre-revue (ci-dessous) | 0,03 à 1 $ par story et par modèle | modèle de `reviewer` et de `second-avis` |
| 2 | Quel setup coûte le moins à qualité égale ? | A contre kit (ci-dessous) | 25 à 50 $ | tout le kit |
| 3 | Quel modèle pour les recherches ? | `lookup.py` | moins de 2 $ | modèle de `lookup` |
| 4 | Effort medium ou high pour coder ? | 3 essais par effort sur 2 stories, contre-revue de chaque | environ 10 $ | `effort` de `dev-story` |
| 5 | Combien de caractères par token ? | `caracteres_par_token.py` | gratuit (count_tokens) | `--car-par-token` du script |
| 6 | Le cache à 1 h vaut-il le coup ? | `cache_ttl.py` et `/agent-cost-kit:mesurer-couts` | gratuit | `subagentPromptCacheTtl` |
| 7 | Combien pèse le contexte fixe ? | 2 sessions `claude -p` avec et sans `syncClaudeAiSkills`, puis le script | quelques centimes | conseils d'installation |
| 8 | Le calcul d'impact reproduit-il la librairie EcoLogits (et la PR #259 pour ImpactIA) ? | `ecologits_ecart.py`, `impactia_ecart.py` | gratuit | confiance dans les chiffres GreenOps |
| 9 | Le dédoublonnage des sessions reprises tient-il ? | `doublons.py` (transcriptions synthétiques) | gratuit | confiance dans les totaux de `mesurer_couts.py` |
| 10 | Quelle grille modèle×effort par rôle sous Mistral Vibe ? | Banc léger Vibe : quatre duels par rôle, oracles fixés avant les runs ([docs/banc-vibe.md](../docs/banc-vibe.md)) | ≈ 11,3 $ engagés le 2026-12-12 (plafond 40 $), une story par duel, 7 cellules ; duel 2 rejoué le 2026-12-15 à 3 essais sur 2 stories (20,69 $) | Grille Vibe : `reviewer` titulaire confirmé à 3 essais ; `dev-story` (flash/high) et `second-avis` (nano/high) confirmés en chaîne par le banc 0.33.0 ([docs/spec-0.33.0.md](../docs/spec-0.33.0.md)) et appliqués en 0.38.0 ; `dev-story-fort` et `lookup` restent provisoires |
| 11 | Une chaîne qui mélange les harnais coûte-t-elle moins, ou laisse-t-elle moins de défauts ? Un reviewer d'une autre famille voit-il les fiches que Vibe ne signale jamais ? | Pilote multi-harnais, banc 0.34.0 : phase 0 (sondes), phase 1 (reviewer croisé Opus et Neon sur entrées figées) ([docs/banc-multi-harnais.md](../docs/banc-multi-harnais.md)) | Plafond fixé par la spec 0.34.0 | Phase 0 faite, phase 1 en cours. Configurations de la phase 2 (M2, M4) |
| 12 | Que valent la chaîne Helium (`A1`) et la chaîne sans orchestrateur (`R0-S`) face à `R0`, y compris sur d'autres stories ? Quel modèle, quel effort et quelle consigne pour le relecteur ? | Bancs de conclusion, phases 7 à 11 : `phase2-0.34.0/banc_conclusion.py` ([docs/spec-bancs-conclusion.md](../docs/spec-bancs-conclusion.md)) | plafonds : 0, 50, 22, 58 et 36 $ | Orchestrateur, modèle et effort de `reviewer`, consigne de `agents/reviewer.md`. Phase 7 jouée (2026-12-30) : `R0` 8 défauts, `R0-S` 9, `A1` 15 ; `R0` reste, phase 10 non lancée. Phase 8 jouée (2026-12-31) : Opus medium 11, Opus high 11, Sonnet medium 11 pour environ la moitié du coût, Helium en plus 7 ; Sonnet retenu sur ce banc, à un point du seuil. Phase 11 jouée (2027-01-02), sur trois autres stories : Opus 6, Sonnet 5 pour 49 % du coût, mais un défaut high manqué par Sonnet ; Opus reste. Phase 9 en attente |

### 1. Contre-revue : quel modèle pour relire ?

Sur des stories déjà relues par le setup en place, lancez une contre-revue en lecture seule par modèle candidat, avec la même consigne (`consigne-contre-revue.md`). Seul le modèle change :

```bash
cd <worktree de la story>
claude -p "Lis la consigne <chemin>/bancs/consigne-contre-revue.md et applique-la exactement.
Worktree : <chemin>. Diff à relire : git diff <base>..HEAD." \
  --model <opus|sonnet|haiku> --effort medium --permission-mode bypassPermissions \
  --max-budget-usd 3 --output-format json > cr-<story>-<modele>.json
```

- Comptez par story les défauts medium et high certains, et notez ceux que chaque modèle trouve seul.
- Vérifiez vous-même au moins deux défauts « certains » par modèle : un rapport peut se tromper.
- Lancez aussi une fusion de toutes les branches dans un worktree jetable, puis la suite complète, **avec la même installation que la CI**. Un `uv sync` différent de la CI a déjà masqué un vrai défaut.
- Référence d'octobre 2026, sur 10 stories : Opus 11 défauts certains (0,63 $ par story), Sonnet 1 (0,27 $), Haiku 2 plus des constats propres (0,03 $). Aucun relecteur n'a tout trouvé.

- Référence du 2026-11-10 (Claude Code 2.1.322, 5 stories du corpus, 3 essais par cellule, 8 défauts medium ou plus signalés au moins deux fois) : Opus 5.5 `medium` 13 détections sur 24 (0,65 $ par revue), Fable 5.2 `low` 18 sur 24 (1,17 $), Fable 5.2 `medium` 20 sur 24 (1,36 $). Regroupement des signalements fait à la main, fiches non encore validées.
- Référence Antigravity 2.0 des 2026-12-10 et 2026-12-13 (`bancs/banc_contre_revue_antigravity.py`, `usine-6-11` [3 fiches] et `frugal-9-3` [2 fiches], 3 essais par cellule, 27 essais Google valides [9 cellules × 3, hors Carbon sur `frugal-9-3`] ; cellules Claude Sonnet/Opus reportées faute de quota hebdomadaire tiers, puis abandonnées le 2026-12-16) :
  - `gemini-3.5-flash-lite` (`flash_lite`) : 0/9 sur `usine-6-11` (0,025 $), 0/6 sur `frugal-9-3` (0,031 $) — disqualifié en revue, réservé à `lookup` ;
  - `gemini-4-hydrogen-medium` : 0/9 sur `usine-6-11` (0,277 $), 3/6 sur `frugal-9-3` (`f12` 3/3, 0,320 $) ;
  - `gemini-4-hydrogen-tiered-high` (`flash`) : 0/9 sur `usine-6-11` (0,821 $), 5/6 sur `frugal-9-3` (`f11` 2/3, `f12` 3/3, 1,194 $) — dominé par Neon Medium en coût et détection ;
  - `gemini-4-neon-medium` : 0/9 sur `usine-6-11` (0,818 $), **6/6** sur `frugal-9-3` (`f11` 3/3, `f12` 3/3, 0,472 $ sur `diff.patch`) — défaut provisoire pour `reviewer` en `inherit` (limite : 0/9 sur `usine-6-11`) ;
  - `gemini-4-carbon-medium` : **2/3 essais** sur `usine-6-11` (`f02` + `f03` prouvés sur 252/252 gabarits + bug réel sur `manifeste()`, médiane 2,015 $, 2,00–2,98 $) ; `frugal-9-3` arrêté par quota 5 h Google AI Pro vidé par les 3 revues (observation d'un essai) — à réserver aux stories à risque (équivalent de Fable 5.2).
  - Complément du 2026-12-16 (lot 0.30.0, story 4, script relancé essai par essai) : `gemini-4-carbon-medium` sur `frugal-9-3` **6/6** (`f11` 3/3, `f12` 3/3, 2,37 $ par essai, 2,11–2,66 $), soit la même détection que Neon Medium pour 5 fois son prix ; Carbon reste réservé aux stories à risque.
  - Complément du 2026-12-18 (`gemini-helium-medium`, tarif 1,5 / 7,5 / 0,075 $/M identique à `gemini-4-hydrogen`, 3 essais par story en `inherit` sur `diff.patch`, 1,60 $ au total, 0 erreur) : `frugal-9-3` **5/6** (`f11` 3/3 dont 2× classé `low`, `f12` 2/3 dont 1× en complément ; 0,259 $ en moyenne, 0,232–0,295 $) ; `usine-6-11` **0/9** (0,276 $ en moyenne, 0,229–0,310 $ ; trouve 3/3 un constat `low` hors fiches sur `PaireDoublon._distinctes`). Domine `gemini-4-hydrogen-medium` et `flash` (`hydrogen-tiered-high`, 4,6× plus cher sur `frugal-9-3`), mais ne remplace ni Neon Medium en `reviewer` (6/6 sur `frugal-9-3`) ni Carbon sur les stories à risque (0/9 sur `usine-6-11`).
  - Banc `dev-story` Antigravity 2.0 du 2026-12-18 (`usine-6-11`, clones jetables sans remote, spec tronquée à 57 lignes, 3 essais par cellule, 7,04 $ au total ; sonde préalable : `Model="flash"` pointe toujours vers `gemini-4-hydrogen-tiered-high`) : `gemini-helium-medium` (`inherit`) **0,621 $** en moyenne (0,484–0,701 $, 39,0 appels, 22 567 tokens de sortie, 22,3 `read_file`, diff 36 871 B, 3/3 en 2 commits avec tests ciblés verts) contre `gemini-4-hydrogen-tiered-high` (`flash`) **1,724 $** (1,466–1,867 $, 73,3 appels, 57 379 tokens de sortie, 64,3 `read_file`, diff 47 579 B, 3/3 en 2 commits avec suite complète verte) — soit **-64 % de coût** (2,78× moins cher), **-61 % de sortie** et **-65 % de `read_file`**. Contre-revue des 6 diffs produits (par `gemini-helium-medium`, 1,37 $ au total, limite : non aveugle sur ses propres diffs) : même défaut `palier=2` (`consultation.anomalies()` appelé au `palier=2` par défaut, couplage à `classification.json` sans effet sur un Passage valide) présent dans 4 diffs sur 6 (`inh-e1`, `inh-e3`, `fla-e1`, `fla-e3`) et signalé 4/4, mais classé `medium` 2 fois (`inh-e1`, `fla-e3`) et `low` 2 fois, 10 `low` sur `inherit` vs 5 `low` sur `flash`, 2/3 fusionnables chacun. Contrôle direct du code sur `f01` (`SortieDoublons` tronquée sans total ni indicateur) : **0/3** des diffs Helium incluent `total`/indicateur de troncature contre **3/3** des diffs `flash` (non signalé par la contre-revue Helium ; sur la démo, 50 paires rendues sur 10 665 au-dessus de 0,6) ; `f02` absent des 6 diffs ; `f03` présent dans les 6 diffs (aucun filtre par Entité : 7 818 des 10 665 paires, 73 %, relient deux Entités différentes).
  - Story réelle `s1-7447cac` (installation Antigravity sur lien, 3 défauts medium connus trouvés par la chaîne Claude Code, spec passée par `spec_file`), 3 essais : Neon Medium en `inherit` **4/9** (O1, qui cassait la CI Linux, 3/3), 0,74 $ ; palier `flash` (servi par `gemini-4-hydrogen-tiered-high`) **2/9** (O1 0/3, O2 vu mais classé low 2 fois), 0,61 $. `inherit` reste le défaut du `reviewer`.
  - Cellules Claude Sonnet/Opus dans Antigravity **abandonnées** en usage courant (décision du 2026-12-16, confirmée et chiffrée le 2026-12-19 sur `usine-6-11` en `inherit`, `diff.patch`, quota Google AI Pro) :
    - `claude-sonnet-5-5-medium` (3 essais) : **3/9** (`f02` 2/3, `f03` 1/3, tous classés `low` ; `f01` 0/3), **0,147 $** en moyenne (0,128–0,175 $, total 0,440 $) ; quota consommé **-13 % hebdo / -26 % 5 h** (~4,3 % / ~8,7 % par revue, soit ~23 revues/sem., ~11/5 h). Pertinent seulement en contre-revue croisée ciblée.
    - `claude-opus-5-5-medium` (1 essai) : **0/3** fiches connues mais 2 `medium` réels hors fiches (pic mémoire `O(n²)` mesuré à 498 Mio à `--seuil 0` sur 1 500 Anomalies synthétiques, 316 Mio sur la démo de 1 100, 8 Mio au seuil par défaut de 0,6 : `medium` conditionnel, seulement à seuil bas ; mocks internes dans `test_doublons.py`) + e-mail non pseudonymisé hors diff ; **0,799 $** ; quota consommé **-23 % hebdo / -45 % 5 h** (~4 revues/sem., ~2/5 h).
    - Enveloppe Claude Google AI Pro déduite (linéaire sur les deux modèles) : **~3,4 $ équivalent API / semaine** (**~1,7 $ / 5 h**). À reposer si le tiers d'abonnement change.
  - Palier `pro` écarté : sur Antigravity 2.0, `Model="pro"` bascule sur `gemini-4-hydrogen-tiered-xhigh` (réflexion ×8) au lieu d'un modèle supérieur.

### 1 bis. Le relecteur dans la chaîne

Une contre-revue isolée ne prédit pas le relecteur du kit : le 2026-11-10, Opus signalait un défaut 3 fois sur 3 en contre-revue et ne le corrigeait que 2 fois sur 6 dans la chaîne. `banc_relecteur.sh` rejoue donc le développement (Sonnet) et le second avis (Haiku) une fois par essai, copie le clone pour chaque relecteur candidat, puis fait dire à un vérificateur quelles fiches restent présentes :

```bash
bash bancs/banc_relecteur.sh <dossier hors dépôt> "usine-6-11 frugal-9-3" "opus:medium claude-fable-5-2:medium" 3
uv run --no-project python bancs/noter.py <dossier hors dépôt>/resultats
```

Le script tient lieu d'orchestrateur : son coût sort de la comparaison. Écart avec un run réel : ni rebase, ni push, ni CI de branche.

- Le vérificateur (Sonnet) ne juge que les fiches connues. Lisez aussi les sections `## Revue` : deux relecteurs peuvent laisser les mêmes fiches et corriger des défauts différents.
- Une fiche déjà absente du développement relu ne mesure rien : comptez les cas applicables, pas les fiches.
- Référence du 2026-11-10 (Claude Code 2.1.322, 2 stories, 3 essais, 12 revues, 26,11 $) : `reviewer` Opus 5.5 `medium` 0,99 $ par revue, Fable 5.2 `medium` 1,97 $ ; 9 fiches présentes sur 15 cas après revue pour chacun, mêmes verdicts fiche par fiche. Fable mentionne F01 à 3 essais sur 3 (Opus 0) mais la classe low et la reporte. Développement 1,01 $, second avis 0,03 $, vérification 0,17 $. Fiches non validées. Le `reviewer` reste sur Opus.
- Référence du 2026-11-11 (mêmes stories, développements rejoués, 22,85 $) : `reviewer` Opus 5.5 `medium` 0,95 $ par revue, `high` 1,45 $ (+53 %) ; 9 fiches présentes sur 15 cas pour chacun. Aucun des deux ne mentionne F01 ni F03. `high` corrige un constat Important de plus dans 1 essai sur 6. L'effort reste `medium`.
- Limite de ces deux références : sous Windows, la liste du second avis arrivait vide quand elle contenait un caractère hors cp1252 (3 essais sur 6 le 10, 1 sur 6 le 11), à l'identique pour les relecteurs comparés. Corrigé dans le script depuis.
- Autres mesures du 2026-11-10, hors de ce script : développement d'une story par Fable 5.2 `low` de 1,72 à 2,07 $ contre 0,33 à 0,60 $ pour Sonnet `medium`, même nombre de défauts en contre-revue ; orchestration de la chaîne par Fable 5.2 `medium` à 2,63 $ en moyenne contre 1,76 $ pour Opus, sans écart de qualité.
- Le skill `/agent-cost-kit:new-model` rejoue cette démarche pour un nouveau modèle.

### 2. A contre kit : le setup complet

Une même story, 3 essais par setup, chacun dans un worktree partant de la même base :
- l'ancien setup (ou un concurrent), lancé tel quel ;
- le kit, chargé tel quel : `--plugin-dir <agent-cost-kit>`, orchestrateur en `--effort medium`, `--settings '{"subagentPromptCacheTtl":"5m","env":{"CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH":"1"}}'`.

Mesurez chaque session complète, orchestration comprise, avec `python scripts/mesurer_couts.py --projet <worktree>`. Puis passez chaque résultat en contre-revue Opus (banc 1) pour comparer la qualité.

Référence d'octobre 2026 (jira 6.12) : ancien setup de 6,77 à 7,31 $, kit (reviewer Sonnet) de 1,18 à 1,60 $. Dans chaque setup, 1 essai sur 3 avait un défaut medium ou plus.

### 3. Recherches dans le dépôt

```bash
python bancs/lookup.py questions --depot <dépôt> --src <dossier du code> --out bancs-lookup
# pour chaque question i et chaque modèle m :
claude -p "<question i>" --model m --effort low \
  --append-system-prompt "<corps de agents/lookup.md>" \
  --allowedTools "Read Grep Glob Bash(git grep:*) Bash(grep:*)" --output-format json > bancs-lookup/r<i>-<m>.json
python bancs/lookup.py noter --out bancs-lookup --modeles haiku sonnet
```

Relisez les cas notés faux, car le corrigé peut se tromper. Référence Claude Code : Haiku et Sonnet à 20 sur 20, pour 0,07 $ contre 1,22 $.

Référence Antigravity 2.0 du 2026-12-10 (`bancs/banc_lookup_antigravity.py`, 20 questions sur `agent-cost-kit/scripts`, 60 essais, scores vérifiés à la main sur réponses brutes) :
- `flash_lite` (`gemini-3.5-flash-lite`) : **17/20** pour **0,125 $** (médiane 0,0057 $/question) — 20/20 sur les fichiers, 3 numéros de ligne faux sur 8 définitions ;
- `flash` (`gemini-4-hydrogen-tiered-high`) : **20/20** pour **0,714 $** (médiane 0,0280 $/question) ;
- `inherit` (`gemini-4-neon-medium`) : **20/20** pour **1,134 $** (médiane 0,0486 $/question).

### 8. Écart avec EcoLogits

`uv run --with ecologits python bancs/ecologits_ecart.py` compare, pour chaque modèle et pour 1 000 et 100 000 tokens de sortie, l'énergie, le GWP, l'eau, l'énergie primaire et l'ADPe du script à ceux de la librairie officielle, et sort en erreur au-delà de 1e-6 d'écart relatif. À relancer quand EcoLogits change ses coefficients ou ses paramètres de modèles : mettez alors à jour `ecologits` dans `plugins/couts-session/donnees/tarifs.json`. Référence du 2026-10-18 (ecologits 0.11.3) : écart maximal 4e-16.

`py bancs/doublons.py` (gratuit) fabrique deux sessions synthétiques qui partagent des `message.id` et un sous-agent, et vérifie que `mesurer_couts.py` compte chaque appel une fois, dans sa session d'origine, avec les coûts calculés à la main, l'expiration d'une reprise tardive, le rattachement d'un enfant à l'arbre de son parent dédoublonné et des horodatages de formats mêlés, avec ou sans `--session`.

### 5 à 7. Mesures gratuites

```bash
ANTHROPIC_API_KEY=... python bancs/caracteres_par_token.py --projet <dépôt1> <dépôt2>
python bancs/cache_ttl.py --projet <dépôt1> <dépôt2>
```

Références : 2,13 caractères par token. En TTL 1 h, une pause de 5 min à 1 h est relue dans 100 % des cas ; en TTL 5 min, elle est réécrite dans 91 % des cas. Sans les skills claude.ai, le premier contexte baisse de 8,4 k tokens.

## Codex : sondes de pilotage

`uv run --no-project python bancs/sonde-codex/sonde_codex.py [--sans-modele]` vérifie sur le poste qu'on peut lancer Codex sans interaction (au plus 3 appels de modèle) ; détail dans [docs/spec-sonde-codex-cli.md](../docs/spec-sonde-codex-cli.md).

## Règles pour conclure

- Au moins 3 essais par cellule avant de changer un réglage. Un essai unique a déjà donné des conclusions inverses d'un projet à l'autre.
- Comparez la qualité avec une contre-revue indépendante, jamais avec la revue du setup testé.
- Mesurez le coût de la session principale avec le reste : quand les sous-agents deviennent bon marché, c'est elle qui pèse.
- Notez la date, les versions de modèles, la version de Claude Code et les prix utilisés à côté de chaque résultat, et mettez à jour les références de ce fichier.
