# Spec 0.34.0 — Pilote multi-harnais (brouillon)

Brouillon du 2026-12-18, **après la spec 0.33.0** : il réutilise ses stories, ses fiches, son pré-vol et sa règle de décision, ainsi que la grille Vibe qu'elle aura tranchée. Aucun run avant validation d'Anaël.

## Question

Une chaîne qui mélange les harnais coûte-t-elle moins, ou trouve-t-elle plus de défauts, que la meilleure chaîne d'un seul harnais ? Exemples : orchestrateur Claude Code et sous-agents Vibe, ou orchestrateur Vibe et reviewer Claude.

## Faisabilité

Un sous-agent d'un autre harnais est une commande lancée en ligne de commande, sans interaction, pas un sous-agent natif :

- **Claude Code → Vibe** : `vibe -p --trust --auto-approve --max-price … --time-limit …` lancé par Bash depuis la session Claude ;
- **Vibe → Claude Code** : `claude -p` lancé par l'outil shell de Vibe. Jamais `--bare`, qui ignore les hooks, les plugins et `CLAUDE.md` et ne reproduit donc pas l'usage réel ;
- **Antigravity** : non acquis. Le banc existant (`bancs/banc_contre_revue_antigravity.py`) tourne par `run_workflow` à l'intérieur d'une session Antigravity, pas en ligne de commande.
- **GitHub Copilot CLI** (candidat, options relevées par `copilot --help`, sans session lancée) : `copilot -p "…"` s'exécute sans interaction et s'arrête à la fin. Autoriser les outils un par un par `--allow-tool 'shell(…)'`, jamais `--allow-all-tools`. `--max-ai-credits <n>` plafonne la session, et `--usage-output-file <fichier>` écrit les statistiques finales en JSON (crédits IA, requêtes premium, jetons par modèle et par agent). La mesure passe par `bilan_tokens.py --copilot` (format observé sur Copilot CLI 1.0.129, lu depuis la v0.39.0). **Limite** : le compte d'Anaël est en Copilot Free, soit 200 messages de chat par mois et 0 requête premium, ce qui suffit à peine pour un banc : une cellule Copilot ne se joue qu'en essai unique, et le quota se relève avant.

À vérifier en phase 0 :
- **lancement d'Antigravity sans interaction**, par une commande appelable depuis Claude Code ou Vibe. À défaut, les configurations qui l'appellent (M4, M5) inversent le sens : c'est la session Antigravity qui pilote, par `run_workflow`, et le contrat d'appel s'applique de son côté ;
- **mesure Antigravity dans le total par story** : `mesurer_couts.py --antigravity` lit déjà ses sessions, il reste à les rattacher à l'identifiant de story comme pour Claude et Vibe ;
- **quota Google** (offre Google AI Pro) : trois revues Carbon ont vidé le quota de 5 h en 2026-12, et une cellule `frugal-9-3` s'est arrêtée en route. Il faut relever le quota avant chaque série et plafonner le nombre d'essais Antigravity par fenêtre de 5 h. Un essai coupé par le quota est un incident de harnais, pas un échec du modèle ;
- permissions : la commande de l'autre harnais doit être autorisée sans invite, sinon le headless échoue ;
- délai maximal du shell de chaque harnais (600 s par défaut côté Vibe 3.2.3, constat du 2026-12-12 dans `scripts/installer_vibe.py`) face à un `dev-story` qui dure plus longtemps ;
- quota d'abonnement Claude consommé par `claude -p`. Un quota hebdomadaire a déjà arrêté des cellules en 2026-12.

## Contrat d'appel commun

Un script `scripts/lancer_role.py`, seul point d'entrée des appels entre harnais :

```
lancer_role.py --harnais {claude,vibe,antigravity} --role {dev-story,second-avis,reviewer,lookup}
               --story <id> --worktree <chemin> --rapport <fichier> --max-price <$> --time-limit <s>
```

- un worktree par appel ; le rapport est écrit dans un fichier ; le code de sortie vaut 0 seulement si le rapport n'est pas vide et que les commits attendus sont présents (`merge-base --is-ancestor`) ;
- l'identifiant de story est transmis au harnais appelé (variable d'environnement et nom du worktree), pour regrouper les coûts ensuite ;
- les consignes du rôle sont celles du kit pour ce harnais (agents Claude, TOML Vibe, règles Antigravity), dont on vérifie l'équivalence avant le pilote.

## Mesure

- **Coût par story, tous harnais** : somme de `mesurer_couts.py` (Claude), `--vibe` et `--antigravity`, regroupés par identifiant de story, orchestrateur compris, en équivalent API. La gratuité ou le forfait d'un abonnement est noté à part.
- **Qualité** : celle de la spec 0.33.0 (fiches restées dans le livré, oracles, défauts medium+ certains en contre-revue). Le juge de contre-revue vient d'une **famille de modèles absente de la configuration jugée**, pour qu'aucun camp ne soit noté par son propre modèle. Le même juge note toutes les configurations d'une comparaison : pour R0, R1, M1 et M3 (Claude et Mistral), Gemini via `bancs/banc_contre_revue_antigravity.py` ; dès qu'une configuration contient Gemini (M4, M5), DeepSeek (`deepseek-v4-1-flash-1017`/high, via Vibe) pour toute la comparaison, ou GLM (`zai-glm-5-3`/high) si DeepSeek y figure.
- **Fiabilité** : taux d'échec des appels entre harnais (rapport vide, délai dépassé, permission refusée), compté comme un coût et comme un disqualifiant au-delà d'un essai sur six.
- **Durée** : temps de bout en bout par story, noté sans entrer dans la décision.

## Configurations

| Id | Orchestrateur | `dev-story` | `second-avis` | `reviewer` | Hypothèse |
|---|---|---|---|---|---|
| R0 | Claude (Opus) | Claude (Sonnet) | Claude (Haiku) | Claude (Opus) | référence tout-Claude, 1,18 à 1,60 $ par story (mesuré) |
| R1 | Vibe | grille 0.33.0 | grille 0.33.0 | grille 0.33.0 | référence tout-Vibe |
| M1 | Claude (Opus) | Vibe (grille 0.33.0) | Claude (Haiku) | Claude (Opus) | le poste le plus cher passe à Vibe ; Opus garde le protocole et la revue |
| M2 | Vibe | Vibe | Vibe | Claude (Opus), stories à risque seulement | combler le « reviewer aveugle » Vibe sans payer Opus partout |
| M3 | Claude (Opus) | Claude (Sonnet) | Vibe | Claude (Opus) | un second avis d'une autre famille rate d'autres défauts |
| M4 | Claude (Opus) | Vibe (grille 0.33.0) | Claude (Haiku) | Antigravity : `gemini-4-carbon-medium` pour les stories à risque, Neon Medium (`inherit`) sinon | équivalent moins cher de M2 : Carbon a trouvé f02 et f03 de `usine-6-11` sur 2 essais sur 3 (≈ 2 $ par revue, niveau Fable 5.2), Neon 4 défauts sur 9 sur une story réelle (0,74 $) |
| M5 | Vibe | Vibe | Antigravity (palier `flash` ou `flash_lite`) | Vibe | hypothèse de M3 sans Claude : un second avis Gemini repère d'autres défauts que la grille Vibe |

## Pilote

M1 contre R0 et R1, sur 2 stories (`usine-6-12`, `frugal-9-3`) avec 3 essais chacune, et même juge. M2 à M5 ne sont joués qu'ensuite, sur les mêmes stories et avec le même juge, dans deux cas : si M1 tient la règle de décision de la 0.33.0 (qualité équivalente, coût au plus 80 % de R0), ou si la 0.33.0 fait ressortir une faiblesse de Vibe que l'un d'eux vise. Exemple : un reviewer Vibe toujours « aveugle » ouvre M2 et M4, joués côte à côte pour départager Opus et Gemini sur ce rôle. M4 et M5 demandent en plus que les trois points Antigravity de la phase 0 soient réglés.

Devis estimatif : R0 environ 8 $, R1 et M1 environ 6 $ chacun, contre-revues de troisième famille 6 à 12 $, soit **25 à 35 $**. Ce montant baisse si les essais R1 de la phase 2 de la 0.33.0 sont réutilisés (mêmes stories, même base). Chaque configuration ajoutée ensuite coûte environ 6 à 10 $ (6 essais et leurs contre-revues). M4 coûte plus quand Carbon relit, à raison d'environ 2 $ par revue. Il faut aussi compter le quota Google : sur l'offre AI Pro, il limite le nombre d'essais par jour plus que le budget. Plafond à fixer par Anaël.

## Hors périmètre

- Aucune modification des agents ni de la `GRILLE` pendant le pilote.
- Pas de fusion automatique : `lancer_role.py` ne fusionne jamais, l'orchestrateur garde cette étape.
