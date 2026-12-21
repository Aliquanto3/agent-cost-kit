# Étude : Gemini CLI, Antigravity CLI et Code Assist (2026-12-21)

Étude documentaire, sans installation ni essai. Pages lues le 2026-12-21. Sources : **[G]** doc officielle Google, **[GH]** dépôt `google-gemini/gemini-cli`, **[T]** tiers (à confirmer). « Non vérifié » signifie qu'aucune page lue ne le dit.

## L'essentiel en 5 lignes

1. **Gemini CLI ne sert plus les comptes Google AI Pro depuis le 18 juin 2026.** Google l'a remplacé par **Antigravity CLI** (commande `agy`) pour les comptes gratuits, AI Pro et AI Ultra [G, GH discussion #27274 du 19 mai 2026].
2. **`agy` a un vrai mode sans interaction** (`agy -p`, sortie JSON, entrée par stdin). Il utilise le quota AI Pro et donne accès à Neon et Carbon [G].
3. La sonde P0.3 a échoué parce que seule l'**application de bureau** Antigravity est installée sur le poste. `agy` s'installe à part, et il n'est pas sur le PATH (vérifié le 2026-12-21).
4. Gemini CLI reste utilisable avec une **clé API payante** (facturée au token), Vertex AI ou une licence Code Assist d'entreprise. Google indique lui-même qu'il « n'est pas optimisé pour Gemini 4 Neon » [G].
5. **Recommandation** : ne pas sonder Gemini CLI. Sonder plutôt **Antigravity CLI** dans un petit lot à part. Si la sonde réussit, M4 et M5 sont rouvertes.

## Quel outil Google fait quoi (perso et pro)

| Outil | Ce que c'est | Perso | Pro | Prix (2026-12-21) |
|---|---|---|---|---|
| **Antigravity** (application) | Éditeur et agent de code de bureau, celui qu'utilise Anaël | Gratuit, AI Pro, AI Ultra | Gemini Team, Workspace à la consommation, Gemini Enterprise | voir la ligne des offres |
| **Antigravity CLI** (`agy`) | Le même agent en ligne de commande. Il succède à Gemini CLI. | idem, connexion partagée avec l'application | idem | idem |
| **Gemini CLI** (`gemini`) | Ancienne CLI open source (Apache 2.0), encore publiée (v0.74.1, 17 déc. 2026) [GH] | Clé API payante seulement | Clé API, Vertex, Code Assist Standard ou Enterprise (en fin de vie) | facturé au token (voir plus bas) |
| **Gemini Code Assist** | Extensions VS Code et JetBrains, plus droits Gemini CLI | **Arrêté le 18 juin 2026** (offre individuelle, AI Pro, AI Ultra) [G] | Standard et Enterprise **en fin de vie** : plus de vente depuis le 9 oct. 2026, droits conservés jusqu'au 31 mars 2027 au plus tard (Gemini Enterprise) ou au 31 déc. 2027 (abonnement mensuel) [G] | non republié |
| **Jules** | Agent asynchrone dans le cloud : il clone un dépôt GitHub et ouvre une PR | Gratuit : 15 tâches par jour ; Pro : 100 ; Ultra : 300 [G] | une page de migration vers Antigravity existe [G] | inclus dans l'offre |

Offres [G, gemini.google/subscriptions et antigravity.google/pricing] :
- **Grand public** : AI Plus 4,99 €/mois, sans Neon ni Carbon dans Antigravity (une autre page Google indique 9,99 € : à vérifier) ; **AI Pro 21,99 €/mois** (19,99 $) ; AI Ultra 99,99 €/mois (limites ×5) ou 219,99 €/mois (×20).
- **Entreprise** : Gemini Team Standard à 20 $ par siège et par mois en annuel (25 $ en mensuel), Team Premium à 100 $ (125 $), jusqu'à 200 sièges ; Workspace à la consommation, sans frais de siège, avec des crédits prépayés ; Gemini Enterprise dès 30 $ par siège et par mois, avec un quota hebdomadaire mutualisé. Un abonnement Workspace seul n'inclut aucun usage d'Antigravity [G].
- **Au-delà du quota (Pro et Ultra)** : achat de « crédits IA », au tarif de consommation de Gemini Enterprise. Le prix unitaire n'est pas affiché [G].
- **Clé API Gemini, prix par million de tokens en entrée / en sortie** [G, aistudio.google.com/docs/pricing] : Carbon 4 $ / 20 $ ; Neon 3 $ / 15 $ ; Helium et Hydrogen 1,50 $ / 7,50 $. Le traitement par lots est à moitié prix. Carbon et Neon n'ont pas d'offre gratuite. Helium et Hydrogen sont gratuits, mais les données de l'offre gratuite servent à améliorer les produits Google.

## 1. Fonctionnalités : Gemini CLI et Antigravity CLI côte à côte

| Besoin | Gemini CLI [G geminicli.com, GH] | Antigravity CLI `agy` [G antigravity.google/docs] |
|---|---|---|
| Sans interaction | `-p`, ou tout lancement sans terminal | `-p` (ou `--print`) ; `--input-format stream-json` lit la consigne sur stdin |
| Sortie | `--output-format json` (`response`, `stats`, `error`) ou `stream-json` (`init` avec l'identifiant de session, `tool_use`, `result`…) | `text`, `json` (`conversation_id`, `status`, `num_turns`, `usage` : tokens d'entrée, de sortie, de réflexion et lus en cache) ou `stream-json` |
| Code de sortie | 0 ; 1 erreur ; 42 entrée invalide ; 53 limite de tours atteinte | 0 si réussi, non nul sinon. Un outil refusé est **ignoré en silence** : la sortie reste 0, avec un avis sur stderr. |
| Approbation | `--approval-mode default, auto_edit, yolo, plan` ; `--yolo` et `--allowed-tools` dépréciés | `--mode default, accept-edits, plan` (`auto` n'est pas disponible sans interaction) ; `--dangerously-skip-permissions` pour tout approuver |
| Liste blanche | « Policy Engine » : fichiers TOML dans `~/.gemini/policies/`, règles par outil, préfixe ou expression régulière de commande, décisions allow, deny ou ask_user | `permissions.allow`, `ask` et `deny` dans `settings.json` (`command(git)`, `command(regex:…)`, `read_file`, `write_file`, `mcp(…)`) ; deny l'emporte. **Sous Windows, une règle de commande doit correspondre à la ligne entière.** Option `--settings <fichier>`. |
| Fichiers de contexte | `GEMINI.md` (nom réglable : non vérifié pour `AGENTS.md`) | `AGENTS.md` et `GEMINI.md`, cumulés du dossier de travail jusqu'à la racine du dépôt, plus `~/.gemini/…` et `.agents/rules/*.md` ; plafond de 24 ko par fichier et de 20 000 tokens au total |
| Sous-agents | oui (`experimental.enableAgents`, non vérifié) | oui : `.agents/agents/<nom>.md` avec en-tête YAML (outils, modèle) ; 10 niveaux d'imbrication |
| MCP, hooks | oui, dans `settings.json` | oui : `~/.gemini/config/mcp_config.json` et `hooks.json`, ou `.agents/` du dépôt |
| Bac à sable | Docker, Podman ou natif Windows (qui change durablement les niveaux d'intégrité des fichiers) | `--sandbox` ; sous Windows, AppContainer, qui exige Windows 11 24H2 avec la mise à jour d'août 2026 |
| Reprise | `--resume <uuid>` ; sessions dans `~/.gemini/tmp/<empreinte>/chats/`, gardées 30 jours | `-c` ou `--conversation <id>` ; sessions par dossier de travail, rangées dans le dossier de données de l'application : **chemin Windows non documenté** |
| Modèle et effort | `--model` | `--model gemini-4-neon-medium` (l'effort est dans le nom) ou `--effort low…max` ; `agy models` liste les noms |
| Plafond | `model.maxSessionTurns` (illimité par défaut) | aucun plafond de tours ni de coût, seulement `--print-timeout` (par ex. `15m`) |
| Statistiques | `/stats`, `telemetry.outfile` (non vérifié) | `usage` dans la sortie JSON ; **`agy usage --json`** donne le quota restant (5 h et 7 jours) sauf avec une clé API |

## 2. Modèles accessibles

- **`agy` avec AI Pro payant** [G, docs/models] : Neon (`gemini-4-neon-{xhigh,high,medium,low}`, 512 k tokens de contexte), Carbon (`gemini-4-carbon-{high,medium,low}`), Helium (`gemini-helium-…`), Hydrogen (`gemini-4-hydrogen-…`), ainsi que Claude Opus 5.5 et Sonnet 5.5. Gratuit, AI Plus et essai d'AI Pro : Helium et Hydrogen seulement.
- **Réservés aux entreprises dans `agy`** : Argon, les Flash 3.6 à 3.8 et Gemini 3.1 Pro. **Les configurations M5 (`flash` ou `flash_lite`) et M4 devraient donc passer à Hydrogen ou Helium avec AI Pro.** Côté API, Argon renvoie vers Carbon depuis le 15 déc. 2026 [G].
- **Gemini CLI avec une clé API** : `gemini-4-neon`, `gemini-4-carbon`, `gemini-helium`, `gemini-4-hydrogen` existent sur l'API [G], mais la CLI n'est « pas optimisée pour Neon » et Google renvoie vers Antigravity [G].

## 3. Abonnements et quotas

| Accès | Gemini CLI | `agy` | Quota | Facturé à l'usage |
|---|---|---|---|---|
| Gratuit (compte Google) | non, depuis le 18 juin | Helium, Hydrogen | hebdomadaire | non |
| Google AI Pro (celui d'Anaël) | **non** | Neon, Carbon, Helium, Hydrogen, Claude | fenêtre de 5 h plus plafond hebdomadaire, par groupe (Gemini, Claude) ; chiffres non publiés | crédits IA en option |
| AI Ultra | non | tous les modèles grand public | ×5 ou ×20 par rapport à Pro | crédits IA |
| Workspace | seulement avec Code Assist (en fin de vie) | Team, consommation ou Enterprise | Enterprise : hebdomadaire, mutualisé | selon l'offre |
| Clé API Gemini | oui (clé payante) | oui (`modelProvider: gemini`) | limites de débit de l'API | **oui, au token** |
| Vertex AI | oui | oui (`AGY_ADC_AUTH=true`) | quota du projet Google Cloud | oui |

**Quota partagé avec l'application Antigravity ?** La connexion est commune à l'application, à la CLI et aux extensions [G], et la doc parle d'un « quota Gemini partagé » pour Pro. Elle ne dit pas expressément que l'application et la CLI puisent dans le même compteur. Un guide tiers l'affirme [T, toolcolumn.com]. **À mesurer** avec `agy usage --json` avant et après une revue lancée dans l'application. En novembre et décembre 2026, des comptes Pro payants sont restés bloqués sur un « Starter Quota » réduit [T, discuss.ai.google.dev] : c'est un risque pour un banc.

## 4. Conséquences pour agent-cost-kit

**Lancer un reviewer ou un second avis sur Neon ou Carbon, sans interaction, depuis un script, sur le quota AI Pro : oui en théorie, avec `agy`, pas avec Gemini CLI.** Rien n'est prouvé sur le poste.

Constructeur proposé pour `lancer_role.py --harnais antigravity` (nom gardé : c'est le même produit) :

```
agy --input-format stream-json --output-format stream-json
    --settings <rapport>.agy-settings.json
    [--mode accept-edits]            # dev-story, reviewer, orchestrateur ; rien (default) en lecture seule
    --model gemini-4-neon-medium     # ou gemini-4-carbon-high ; --effort <niveau> si --effort
    --print-timeout <s>s
```

- **Consigne** : jamais dans argv. Le script écrit une ligne `{"event":"user","message":{"content":"<consigne>"}}` puis ferme stdin (une fermeture propre donne la sortie 0) [G]. `agy -p "…"` est exclu, car il met la consigne dans argv.
- **Outils un par un** : un fichier `--settings` écrit par appel, avec `permissions.allow` (`read_file`, `command(regex:git (status|diff|log|show)( .*)?)`, plus `write_file` pour les rôles qui écrivent) et `deny` (`command(regex:.*\bpush\b.*)`, `command(regex:.*\bmerge\b.*)`). À sonder : savoir si `--settings` remplace ou complète `~/.gemini/antigravity-cli/settings.json`, et comment se comporte la correspondance « ligne entière » sous Windows. **Ne jamais utiliser `--dangerously-skip-permissions`.**
- **Identifiant de session** : pas fixé d'avance. On le **retrouve** dans `conversation_id` (événement `init` ou `result` de la sortie). `sessions[0]` serait rempli après l'appel : c'est un petit écart au contrat actuel, où l'identifiant est fixé avant.
- **Délai** : `--print-timeout` plus le délai propre au script. **Prix** : pas de `--max-price` ; le coût en équivalent API se calcule depuis `usage` (Neon 3 $ / 15 $ par million de tokens) et la part de quota depuis `agy usage --json`. Cela rend P0.5 scriptable.
- **Refus silencieux** : un outil refusé n'empêche pas une sortie 0. Les contrôles existants (`rapport_vide` et `ecriture_inattendue`) restent donc la vraie garde.
- `mesurer_couts.py --antigravity` lit `~/.gemini/antigravity/brain`, le dossier de l'application. Savoir où `agy` range ses conversations est l'objet de la sonde P0.4.

**Risques**
- **Approbation automatique** : le mode `auto` exécute les commandes dans un bac à sable, mais il n'existe pas sans interaction. La garde repose donc sur des listes de règles, contournables par une forme détournée de commande, comme sous Claude. La vraie garantie reste les droits du dépôt distant.
- **Données** : en offre personnelle (gratuite ou Pro), les conditions d'Antigravity prévoient que Google utilise les « Interactions » pour améliorer ses technologies d'apprentissage automatique, sauf désactivation dans les réglages [G, antigravity.google/terms]. Les offres Team, Workspace et Enterprise sont exclues de cet usage [G]. Les dépôts du banc (clones de projets) partent donc chez Google : vérifier ce réglage avant tout essai.
- **Conditions** : aucune page lue n'interdit l'usage scripté, et le mode sans interaction est documenté. Les quotas Pro ne sont pas publiés et leur comportement a varié (comptes bloqués) [T].
- **Pérennité** : Google a fermé Gemini CLI aux particuliers en un mois. `agy` est jeune (version 1.5.x ; `agy usage` date de la 1.5.22).

## Recommandation pour Anaël

**Contexte.** Le banc 0.34.0 a fermé M4 et M5 parce qu'Antigravity ne se lançait pas sans interaction. Tu demandais si Gemini CLI comble ce manque. Non : Google ne l'ouvre plus à ton abonnement AI Pro. Son remplaçant, **Antigravity CLI**, en revanche, se lance sans interaction, avec ton quota, Neon et Carbon compris. La sonde de ce matin ne l'a pas vu parce qu'il s'installe à part de l'application.

**Question.** Ajouter une sonde « Antigravity CLI » à la phase 0 d'un prochain banc ?

1. **Oui, un petit lot à part (recommandé).** Une sonde en six points : installation et version, lancement sans interaction sur Hydrogen (coût quasi nul), règles d'outils (push refusé), écriture dans un worktree, `agy usage --json` avant et après (cela mesure aussi le partage du quota avec l'application) et emplacement des journaux pour le calcul des coûts. Si tout passe, M4 et M5 sont rouvertes, et les revues Neon n'exigent plus que tu ouvres toi-même une session.
2. **Gemini CLI avec une clé API payante.** C'est possible, mais facturé au token (Neon : environ 0,50 à 1 $ par revue, estimation non mesurée), hors de ton abonnement et sur un outil que Google dit non optimisé pour Neon. Je ne le recommande pas.
3. **Ne rien faire.** Tu continues à lancer les revues Neon à la main.

**Coût d'installation (tes règles)** : environ 30 min de ta part, plus une heure d'agent.
- Lire `install.ps1` avant de l'exécuter, sans faire `irm … | iex` à l'aveugle.
- Passer ce script à SkillSpector `--no-llm`, comme simple garde-fou : c'est un binaire et non une skill, donc la valeur du contrôle est faible.
- Épingler la version : la noter dans `version_cli`. Le mécanisme de mise à jour automatique (`agy update`, verrou `updater`) se désactive-t-il ? Non vérifié.
- **Ta part** : la connexion Google dans le navigateur (`agy login`) et la vérification du réglage d'usage des données.
- Quota consommé : quelques appels sur Hydrogen.
