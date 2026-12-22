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

   **Autres sources**, en option, ajoutées au même bilan (valeur facultative : un autre dossier ou une autre base) :

   | Option | Source par défaut | À savoir |
   |---|---|---|
   | `--vibe` | `~/.vibe/logs/session/unified` | modèle sans tarif ou absent d'EcoLogits : signalé dans `couverture` |
   | `--antigravity` | `~/.gemini/antigravity/brain` | idem |
   | `--codex` | `$CODEX_HOME/sessions`, sinon `~/.codex/sessions` | seul `gpt-6-luna` a un tarif ; Batch, Flex et fast mode invisibles |
   | `--copilot` | `$COPILOT_HOME`, sinon `~/.copilot` | `credits_aiu` à part, non converti en dollars |
   | `--kilo` | tous les forks VS Code trouvés | format non observé sur un vrai fichier |
   | `--opencode` | `$OPENCODE_DB`, sinon `~/.local/share/opencode/opencode.db` | le coût stocké par OpenCode fait foi ; `--mix-local` (défaut `FRA`) pour les modèles Ollama |

   Codex, Copilot et Kilo Code : coût en équivalent aux tarifs API publics (`<depot>/plugins/couts-session/donnees/tarifs-openai.json` pour les modèles OpenAI), jamais la facture ; Kilo Code garde d'abord le coût qu'il rapporte. Impact indisponible. Pour ces trois sources et OpenCode : un coût `null` est exclu des totaux et listé dans le JSON, dis-le dans le commentaire, jamais « 0 $ » ; `--detail` ne les couvre pas. Aucun texte de conversation n'est lu. Avant d'expliquer une anomalie ou une limite d'une de ces sources, lis son paragraphe dans la doc du bilan (citée plus haut pour `--config`). Détail : `<depot>/docs/mesurer-couts.md`.

   `--dossier` limite aux projets dont le chemin encodé commence par celui donné (lui et ses sous-dossiers). Le script écrit `<mois>-<machine>.json` et `.html` dans `~/.claude/cost-kit/bilans` (`--out` pour changer) et affiche un tableau par modèle.

2. **Commentaire, 10 lignes maximum.** D'après la sortie du script : input traité (dont la part de lecture de cache), output (déclaré → réestimé), coût total et son premier poste, impact en kgCO2e (fourchette), modèle dominant, une piste d'économie (cache perdu, dossier à exclure, modèle à router vers Sonnet/Haiku). Avec `--detail`, cite la première recommandation de `detail.recos` (titre, gain estimé) plutôt qu'une piste générique. Si le JSON contient `avertissements` avec `periode_avant_horizon`, dis-le en tête du commentaire : la période commence avant la limite de conservation des transcriptions de Claude Code (`cleanupPeriodDays`, 30 jours par défaut), donc ses premiers jours ont pu être supprimés et le bilan est partiel ; propose `/cost-kit-install` pour relever ce délai.

3. **Publication.** Le script écrit trois pages reliées par un sélecteur de langue : `<base>.html` (français), `<base>.en.html` et `<base>.de.html` (`--langues fr` pour une seule page). Si l'outil Artifact est disponible, publie-les en un seul Artifact multi-fichiers : la page française comme page principale (`file_path`), et les trois fichiers sous leur propre nom dans `files` (`{"<base>.html": …, "<base>.en.html": …, "<base>.de.html": …}`), pour que les liens du sélecteur fonctionnent depuis chaque page. Dans l'app Claude (outil `publish_files` du serveur claude-artifacts, qui exige un `index.html`) : passe quatre entrées `{as, path}` dans `files`, `index.html` et `<base>.html` vers la page française, puis `<base>.en.html` et `<base>.de.html`. Titre stable du type « Bilan tokens <mois> <année> », description d'une phrase. Sans aucun de ces outils, donne les chemins des fichiers écrits.

   Si la génération échoue avec « Catalogue en/de : texte(s) absent(s) du gabarit », le gabarit a changé sans ses catalogues : mets à jour `<depot>/skills/bilan-tokens/i18n/en.json` et `de.json` (paires [texte français exact, traduction]) puis relance, ou relance avec `--langues fr` si l'utilisateur ne veut que le français.

4. **Consolidation de plusieurs PC.** Rapatrie d'abord les JSON des autres PC (OneDrive, clé USB, ou un commit dans `mesures/bilans/` d'un dépôt — demande confirmation avant tout commit ou push), puis :

   ```
   uv run --no-project python "<depot>/scripts/bilan_tokens.py" --fusionner a.json b.json ... --out <dossier>
   ```

   Si les PC écrivent dans un dossier synchronisé (OneDrive, partage réseau), passe le dossier : `--fusionner <dossier synchronisé> [--mois AAAA-MM]` prend ses `<mois>-*.json` (hors `*-consolide.json`) ; avec plusieurs mois et sans `--mois`, le script s'arrête (code 2) en listant les mois.

   Le script refuse deux fichiers de période (mois, `du`, `au`), de mix ou de méthode d'impact différents, ou une machine présente deux fois. Publie ensuite le `<mois>-consolide.html` comme à l'étape 3.

Rappels à donner si le sujet surprend l'utilisateur : les transcriptions sont lues en local uniquement ; le coût est un équivalent au tarif public de l'API, pas la facture d'un abonnement ; l'impact environnemental suit la méthode indiquée dans la page : ImpactIA (défaut, expérimental) compte l'input, sa fourchette reflète surtout la lecture du cache ; EcoLogits ne compte que l'output, c'est une borne basse.
