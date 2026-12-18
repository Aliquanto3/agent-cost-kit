# Spec 0.34.0 — Pilote multi-harnais (brouillon)

Brouillon du 2026-12-18, **après la spec 0.33.0** : il réutilise ses stories, ses fiches, son pré-vol et sa règle de décision, ainsi que la grille Vibe qu'elle aura tranchée. Aucun run avant validation d'Anaël.

## Question

Une chaîne qui mélange les harnais coûte-t-elle moins, ou trouve-t-elle plus de défauts, que la meilleure chaîne d'un seul harnais ? Exemples : orchestrateur Claude Code et sous-agents Vibe, ou orchestrateur Vibe et reviewer Claude.

## Faisabilité

Un sous-agent d'un autre harnais est une commande lancée en ligne de commande, sans interaction, pas un sous-agent natif :

- **Claude Code → Vibe** : `vibe -p --trust --auto-approve --max-price … --time-limit …` lancé par Bash depuis la session Claude ;
- **Vibe → Claude Code** : `claude -p` lancé par l'outil shell de Vibe. Jamais `--bare`, qui ignore les hooks, les plugins et `CLAUDE.md` et ne reproduit donc pas l'usage réel ;
- **Antigravity** : même principe avec sa ligne de commande.

À vérifier en phase 0 :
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

- **Coût par story, tous harnais** : somme de `mesurer_couts.py` (Claude) et `mesurer_couts.py --vibe`, regroupés par identifiant de story, orchestrateur compris, en équivalent API. La gratuité ou le forfait d'un abonnement est noté à part.
- **Qualité** : celle de la spec 0.33.0 (fiches restées dans le livré, oracles, défauts medium+ certains en contre-revue). Le juge de contre-revue vient d'une **troisième famille** de modèles, ni Claude ni Mistral, par exemple Gemini via `bancs/banc_contre_revue_antigravity.py`, pour qu'aucun camp ne soit noté par son propre modèle.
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

## Pilote

M1 contre R0 et R1, sur 2 stories (`usine-6-12`, `frugal-9-3`) avec 3 essais chacune, et même juge. M2 et M3 ne sont joués que si M1 tient la règle de décision de la 0.33.0 (qualité équivalente, coût au plus 80 % de R0) ou si la 0.33.0 fait ressortir une faiblesse Vibe que M2 viserait.

Devis estimatif : R0 environ 8 $, R1 et M1 environ 6 $ chacun, contre-revues de troisième famille 6 à 12 $, soit **25 à 35 $**. Ce montant baisse si les essais R1 de la phase 2 de la 0.33.0 sont réutilisés (mêmes stories, même base). Plafond à fixer par Anaël.

## Hors périmètre

- Aucune modification des agents ni de la `GRILLE` pendant le pilote.
- Pas de fusion automatique : `lancer_role.py` ne fusionne jamais, l'orchestrateur garde cette étape.
