---
name: bilan-tokens
description: Refait le bilan mensuel des tokens Mistral Vibe et Claude Code (input détaillé, output, coût API équivalent, impact ImpactIA ou EcoLogits) par modèle, publie une page HTML à la charte générique en français, anglais et allemand, et consolide plusieurs PC. À invoquer avec « bilan tokens », « combien de tokens ce mois », « consommation Claude Code du mois », « consolider mes PC ».
user-invocable: true
---

Tu rejoues le bilan mensuel des tokens depuis les transcriptions locales, sans appel d'API.

0. **Chemin du dépôt.** Le dépôt agent-cost-kit se résout ainsi : la variable `AGENT_COST_KIT_HOME` si elle est posée, sinon la clé `depot` de `chemins.toml` à la racine de ce plugin, `~/.vibe/plugins/agent-cost-kit/` (dossier qui contient `plugin.json`, `ai.mistral.vibe/`, `skills/`). Pour savoir si la variable est posée, lis-la par le shell : `echo "$AGENT_COST_KIT_HOME"` (Git Bash ; `$env:AGENT_COST_KIT_HOME` sous PowerShell), commande sans écriture et seule commande shell de cette étape ; sortie vide : variable non posée. `chemins.toml` se lit avec l'outil de lecture de fichier (`read_file`), jamais par une commande shell (`cat`, `Get-Content`, `type`) : l'approbation intelligente la refuse (« couldn't tell whether this command writes … »). Jamais non plus de liste ni de lecture de `~/.vibe/logs` par le shell. Fichier absent et variable non posée : arrête-toi et renvoie vers `scripts/installer_vibe.py` du dépôt du kit (jamais de chemin codé en dur, jamais de repli silencieux).

1. **Collecte.** Demande le mois et le périmètre seulement s'ils ne sont pas donnés dans la demande (défaut : mois UTC courant, tous les projets). Lance :

   ```
   uv run --no-project python "<depot>/scripts/bilan_tokens.py" --vibe --mois AAAA-MM [--dossier <chemin>] [--methode impactia|ecologits]
   ```

   `--vibe` ajoute les sessions Vibe au bilan de Claude Code (compté lui aussi si `~/.claude/projects` existe) : le bilan couvre tous les outils du poste.

   `--methode` : `impactia` par défaut (expérimental, d'après la PR EcoLogits #259 non fusionnée : l'input compte, la lecture du cache de 0 en borne basse au prefill complet en borne haute) ; `ecologits` pour l'output seul.

   Période en jours : `--du AAAA-MM-JJ --au AAAA-MM-JJ` (UTC, inclus, même mois, à la place de `--mois`). `--racine` est répétable (une copie des transcriptions d'un PC plus le dossier local du même PC ; un appel n'est compté qu'une fois). `--detail` ajoute au JSON et à la page le détail par projet, étape et rôle, et des recommandations chiffrées ; `--config` désigne `~/.claude/cost-kit/bilan-config.json` (portfolio, alias, dossiers parents). Si cette config est absente et que l'utilisateur parle de son portfolio, propose de la créer d'après l'exemple de `<depot>/docs/bilan-tokens.md`.

   **Agents tiers** : `--vibe [dossier]` (défaut `~/.vibe/logs/session/unified`) et `--antigravity [dossier]` (défaut `~/.gemini/antigravity/brain`) ajoutent respectivement les sessions Mistral Vibe et Google Antigravity (tarifs et paramètres EcoLogits dans `tarifs.json`, couverture explicite si un modèle est sans tarif ou absent d'EcoLogits).

   **Codex** : `--codex [dossier]` ajoute les sessions Codex (défaut : `$CODEX_HOME/sessions` si la variable est définie, sinon `~/.codex/sessions`). Un appel par `token_usage_record`, dédoublonné par identifiant de réponse sur tous les fichiers (un fil repris ou dupliqué ne compte qu'une fois ; si le dernier cumul `token_count` d'une session dépasse ses records, anomalie `records_manquants`, rien d'ajouté) ; une session de l'ancien format (seulement des `token_count`) est comptée par deltas de ses cumuls, et ses tokens sans catégorie vont dans `tokens_non_ventiles` : dans le bloc du modèle s'il a aussi des appels ventilés, sinon seulement dans l'en-tête `codex` (pas de ligne de modèle à zéro) ; ils ne sont ni tarifés ni comptés en impact, et une période qui n'a qu'eux ne produit pas de bilan. Trois statuts par bloc : tokens **observés** ; coût **calculé** en équivalent aux tarifs API OpenAI publics (`<depot>/plugins/couts-session/donnees/tarifs-openai.json`, mappage exact, aujourd'hui `gpt-6-luna` seul), jamais le montant facturé par l'abonnement Codex, ou **indisponible** (`null`, avec la raison : modèle sans tarif, catégories absentes ou invalides) ; impact **indisponible** (aucune méthode du kit n'a les paramètres de ces modèles). Les `null` sont exclus des totaux et listés (`cout_partiel`, `modeles_sans_cout`), jamais comptés à 0. Limites : format interne de Codex (observé sur la CLI 0.174.0-alpha), traitement régional, Batch, Flex et fast mode invisibles dans les journaux donc non tarifés, `--detail` ne couvre pas les appels Codex, et Claude Code reste compté si `~/.claude/projects` existe (un `--dossier` qui ne correspond à aucun projet donne un bilan Codex seul). Hypothèse : le cache écrit (`cache_write_input_tokens`, toujours 0 observé) est compris dans `input_tokens`, comme le cache lu. En-tête `codex` du JSON : `repertoire_type` vaut `CODEX_HOME`, `defaut` ou `option` (dossier donné) ; `sessions` et `appels` portent sur la période, `doublons_ignores`, `anomalies` et `versions_cli` sur tous les journaux lus. Aucun texte des journaux n'est lu ni recopié.

   **OpenCode** : `--opencode [base]` ajoute les sessions OpenCode (défaut : `$OPENCODE_DB`, sinon `~/.local/share/opencode/opencode.db`), `--mix-local` (défaut `FRA`) fixant le mix des modèles Ollama. Le coût stocké par OpenCode fait foi (prix connu ou gratuit) ; un prix absent donne un coût `null`, exclu des totaux et signalé, jamais 0. Une ligne `reste` par session porte les tokens que les messages n'expliquent pas (`appels: 0`). Impact `profil`, `proxy`, `local` ou non estimé (PUE/WUE du provider s'il est connu, sinon d'après le nom : Google pour Gemini, défaut pour Mistral, DeepSeek et GLM, Anthropic pour tout autre nom) ; modèles locaux : durée mesurée et hypothèses par défaut non mesurées (`impact-opencode.json`). La fusion refuse des hypothèses locales différentes. Seules `session_v2`, `session_message` et le catalogue de `kv` sont lues, sans texte. Limites : agrégation parent/enfants non vérifiée, `/api/show` reporté, hébergeur parfois inconnu, mêmes débits par défaut pour tous les modèles locaux, `--detail` ne couvre pas OpenCode. Détail : `<depot>/docs/mesurer-couts.md`.

   `--dossier` limite aux projets dont le chemin encodé commence par celui donné (lui et ses sous-dossiers). Le script écrit `<mois>-<machine>.json` et `.html` dans `~/.claude/cost-kit/bilans` (`--out` pour changer) et affiche un tableau par modèle.

2. **Commentaire, 10 lignes maximum.** D'après la sortie du script : input traité (dont la part de lecture de cache), output (déclaré → réestimé), coût total et son premier poste, impact en kgCO2e (fourchette), modèle dominant, une piste d'économie (cache perdu, dossier à exclure, modèle à router vers Sonnet/Haiku). Avec `--detail`, cite la première recommandation de `detail.recos` (titre, gain estimé) plutôt qu'une piste générique.

3. **Publication.** Le script écrit trois pages reliées par un sélecteur de langue : `<base>.html` (français), `<base>.en.html` et `<base>.de.html` (`--langues fr` pour une seule page). Si l'outil Artifact est disponible, publie-les en un seul Artifact multi-fichiers : la page française comme page principale (`file_path`), et les trois fichiers sous leur propre nom dans `files` (`{"<base>.html": …, "<base>.en.html": …, "<base>.de.html": …}`), pour que les liens du sélecteur fonctionnent depuis chaque page. Titre stable du type « Bilan tokens <mois> <année> », description d'une phrase. Sans l'outil Artifact, donne les chemins des fichiers écrits.

   Si la génération échoue avec « Catalogue en/de : texte(s) absent(s) du gabarit », le gabarit a changé sans ses catalogues : mets à jour `<depot>/skills/bilan-tokens/i18n/en.json` et `de.json` (paires [texte français exact, traduction]) puis relance, ou relance avec `--langues fr` si l'utilisateur ne veut que le français.

4. **Consolidation de plusieurs PC.** Rapatrie d'abord les JSON des autres PC (OneDrive, clé USB, ou un commit dans `mesures/bilans/` d'un dépôt — demande confirmation avant tout commit ou push), puis :

   ```
   uv run --no-project python "<depot>/scripts/bilan_tokens.py" --fusionner a.json b.json ... --out <dossier>
   ```

   Le script refuse deux fichiers de période (mois, `du`, `au`), de mix ou de méthode d'impact différents, ou une machine présente deux fois. Publie ensuite le `<mois>-consolide.html` comme à l'étape 3.

Rappels à donner si le sujet surprend l'utilisateur : les transcriptions sont lues en local uniquement ; le coût est un équivalent au tarif public de l'API, pas la facture d'un abonnement ; l'impact environnemental suit la méthode indiquée dans la page : ImpactIA (défaut, expérimental) compte l'input, sa fourchette reflète surtout la lecture du cache ; EcoLogits ne compte que l'output, c'est une borne basse.
