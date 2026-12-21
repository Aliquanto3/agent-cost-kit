---
title: "0.39.0 — quotas en direct, rétention, cache principal, Copilot et Kilo Code, export OTLP"
status: validated
date: 2026-12-21
source: "Veille du 2026-12-21 sur les moniteurs d'usage (dépôt veille-agents-code, synthese/complement-2026-12-21-moniteurs-usage.md, PR #14), fonctions n° 1 à 9 ; arbitrages d'Anaël du 2026-12-21 : tout comme recommandé"
---

# 0.39.0 — quotas en direct, rétention, cache principal, Copilot et Kilo Code, export OTLP

La veille du 2026-12-21 a comparé le kit à 17 moniteurs d'usage de Claude Code, et à 15 autres en bref. Aucun ne descend à la story, au rôle d'agent ni aux expirations du cache, et aucun ne calcule d'empreinte carbone : le positionnement du kit tient. Mais ils font mieux sur six points :
- voir en direct les quotas de 5 h et de 7 jours avec leur heure de remise à zéro, puis être prévenu avant l'épuisement ;
- garder l'historique au-delà des 30 jours de rétention de Claude Code ;
- prévenir l'expiration du cache au lieu de la compter après coup ;
- lire Copilot et Kilo Code, que les clients utilisent ;
- exporter vers les outils d'observabilité des clients ;
- dire d'où vient chaque chiffre (officiel ou recalculé).

Ce lot reprend ces fonctions **sans ce qui fait sortir des données ou consomme du quota** chez les moniteurs : aucun appel à l'endpoint OAuth non documenté `api/oauth/usage`, aucune sonde `max_tokens: 1`, aucun « warm-up » de fenêtre, aucune requête de maintien du cache, aucun classement ni cloud d'éditeur. L'export OTLP (3.7) n'envoie rien sans une destination donnée explicitement.

Correspondance avec la veille : 3.1 = n° 1 et 6, 3.2 = n° 2, 3.3 = n° 3, 3.4 = n° 4, 3.5 et 3.6 = n° 5, 3.7 = n° 7, 3.8 = n° 8, 3.9 = n° 9.

## Faits vérifiés (2026-12-21, `master` 543439f, v0.38.0)

Chaque story les revérifie sur sa base au lancement. L'orchestrateur transmet les écarts à `dev-story`.

**API des mods** (déclarations de types écrites par Claude Code 2.1.302, `.claude-plugin/types/claude-code/index.d.ts` d'un mod de développement local ; l'API est en accès anticipé).
- `$.session.usage()` rend `{ startedAt, context, rateLimits, cost }`.
- `SessionRateLimit = { kind: string; percentUsed: number; resetsAt?: string }` :
  - `kind` vaut `five_hour`, `seven_day` ou `spend_limit` (plafond d'une passerelle Claude) ;
  - `percentUsed` va de 0 à 100 avec une décimale au plus, et dépasse 100 pour un plafond de dépense dépassé ;
  - `resetsAt` est un horodatage ISO 8601, facultatif.
- `rateLimits` est vide hors abonnement et avant la première réponse.
- L'événement `session.measure` pousse ces chiffres à chaque tour, et quand une fenêtre bouge d'un point. Il n'est **pas** utilisé ici : rien ne garantit qu'il existe en 2.1.280, la plus ancienne version de la CI (`REVIEW.md` §1).
- `$.fs.write(chemin, texte)` crée le fichier et ses dossiers. L'écriture n'est pas atomique, et `$.fs` n'a pas de renommage (méthodes : `read`, `write`, `list`, `exists`, `stat`, `ancestors`).
- `$.env.get(nom)` lit une variable d'environnement.
- L'usage de `turn.complete` (`TurnUsage` = `ModelUsage` + `model`) n'a que `input_tokens`, `output_tokens`, `cache_read_input_tokens` et `cache_creation_input_tokens`, **sans ventilation 5 min / 1 h**. Celle-ci n'est que dans les transcriptions (`cache_creation.ephemeral_1h_input_tokens`, lue par `historique.ts` l. 57-58). La session principale se reconnaît à l'absence de `e.agentId` (`register.tsx` l. 374-381).

**Status line** (doc officielle https://code.claude.com/docs/en/statusline, relevée le 2026-12-21). `rate_limits.five_hour` et `rate_limits.seven_day`, avec `used_percentage` (0 à 100) et `resets_at` (epoch, secondes). Ils sont absents hors abonnement Pro, Max ou Ultra, et avant la première réponse de l'API.

**`cleanupPeriodDays`** (doc officielle https://code.claude.com/docs/en/settings, relevée le 2026-12-21). Défaut 30 jours, minimum 1, valeur 0 refusée. Le réglage supprime les transcriptions `~/.claude/projects/<projet>/<session>.jsonl` et d'autres fichiers sous `~/.claude/`.

**Kit.**
- `suivi-run` ne lit que `five_hour` (`lireUsage`, `register.tsx` l. 313-324) et l'affiche `⏱ 5 h : 63 %` (`rendu.ts` l. 237). Son `💰` est le `cost.usd` du moteur.
- Les notifications de `suivi-run` passent par `$.ui.notify`, testé par présence, avec un toast en repli (`register.tsx` l. 146-148). Elles sont dédoublonnées par des clés gardées dans `$.store`.
- `couts-session` affiche `💰 ≈` recalculé d'après l'usage de fin de tour et `tarifs.json`. Le total du moteur (`usage.cost.usd`) n'apparaît qu'aux niveaux 1 et 2. Il lit `$.session.usage()` à chaque rendu (`register.tsx` l. 452-457). Un minuteur de 30 s (`PERIODE_MS`) rafraîchit les durées des sous-agents en cours.
- Ni l'un ni l'autre ne lit `seven_day` ni `resetsAt`.
- `installer_global.py` fusionne `REGLAGES` dans `~/.claude/settings.json`, avec aperçu, sauvegarde et alertes (`alertes()`). `fusionner()` (l. 36-51) **remplace** toute valeur scalaire différente : une clé ajoutée à `REGLAGES` écraserait une valeur plus haute de l'utilisateur. Aucun test ne couvre `installer_global.py`. Le kit ne mentionne `cleanupPeriodDays` nulle part (grep de `docs`, `scripts`, `skills` et du README).
- Le paquet `uvx` liste ses modules en dur à trois endroits : `pyproject.toml` (deux `only-include`, l. 22 et 37) et `tests/test_uvx_paquet.py` (`MODULES`, l. 29).
- Le minuteur de 30 s de `couts-session` n'est démarré que lorsqu'un sous-agent est en cours, et il est arrêté quand il n'en reste plus (`demarrer` et `arreter`, `register.tsx` l. 250-259).
- `lireUsage` de `suivi-run` appelle `u.rateLimits.find(...)` sans garde : si le champ manquait, le `catch` rendrait `{}`, et le contexte et le coût seraient perdus avec lui.
- `mesurer_couts.py` ventile l'écriture du cache entre 5 min et 1 h par `cache_creation.ephemeral_1h_input_tokens` (l. 278). Colonnes d'`agents.csv` : `session, agent, parent, profondeur, type, description, jour, modele, appels, duree_min, premier_ctx, pic_ctx, ecrit_5m, ecrit_1h, lu, sortie_declaree, sortie_estimee, cout_usd, …, expirations, cout_reecriture_usd, cout_autre_ttl_usd`, puis les colonnes d'impact. Elles ne contiennent pas l'entrée non cachée.
- `bilan_tokens.py` ajoute Codex (`--codex`, `mesure_codex.py`, statuts observé / calculé / indisponible) et OpenCode (`--opencode`). `--fusionner a.json b.json …` prend des fichiers.
- `tarifs.json` : multiplicateurs d'écriture du cache `5m` = 1,25 et `1h` = 2,0 ; Opus 5.5 à 4 $ en entrée et 0,20 $ en lecture par Mtok. Clés Claude présentes : `claude-opus-4-5` à `claude-opus-5-5`, `claude-sonnet-4` à `claude-sonnet-5-5`, `claude-haiku-4-5`, `claude-haiku-5-5`, Fable et Mythos.
- CI des mods : Claude Code 2.1.280 et 2.1.341 (`plugins.yml`).

**Formats de Copilot CLI et de Kilo Code.** Lus dans le code de `ccusage/ccusage` (`rust/adapters/copilot/`, `rust/adapters/cline/`) et de `Piebald-AI/splitrail` (`src/analyzers/copilot_cli.rs`, `kilo_code.rs`), le 2026-12-21. **Jamais vérifiés sur de vrais fichiers** : voir 3.5 et 3.6.

## Story 3.1 — Quotas de 5 h et de 7 jours, remise à zéro, provenance des chiffres (mods)

Fiche courte (taille S, deux mods). Fichiers : `plugins/suivi-run/hooks/register.tsx` (`lireUsage`), `plugins/suivi-run/hooks/rendu.ts`, `plugins/suivi-run/types/index.d.ts`, `plugins/couts-session/hooks/register.tsx` (rendu `AbovePrompt`), `plugins/couts-session/hooks/rendu.ts`, les tests de ces deux mods, `docs/suivi-run.md`, `docs/couts-session.md`. Les deux plugins ne partagent pas de code : le formatage des quotas est dupliqué. C'est accepté, et un test de chaque côté le fige.

But : voir les deux fenêtres et l'heure de leur remise à zéro, et savoir quel chiffre vient du moteur et lequel est recalculé par le kit.

- Type interne de `suivi-run` : `Usage.limite5h` devient `Usage.limites: { genre: string; pct: number; remise?: number }[]`. `remise` est en millisecondes epoch, lue dans `resetsAt` ; une date invalide est ignorée. `lireUsage` lit `u.rateLimits ?? []` : un champ absent ne fait plus perdre le contexte ni le coût.
- Formatage commun, fonction pure `quotas(limites, maintenant, decalageMinutes)`. Le décalage horaire est passé en paramètre (le point d'appel donne `new Date().getTimezoneOffset()`) : les tests ne dépendent pas du fuseau du poste.
  - Ordre : `five_hour`, `seven_day`, `spend_limit`, puis les autres.
  - Libellés : `5 h`, `7 j`, `plafond`, et le `kind` brut pour un genre inconnu.
  - Pourcentage affiché arrondi à l'unité **inférieure** (69,6 s'affiche `69 %`). Les seuils (70 %, 90 %) portent sur la valeur brute : un chiffre affiché ne contredit jamais le niveau.
  - Remise : `→ HH:MM` le même jour (heure locale) ; `→ mar. 09:00` si elle tombe moins de 7 × 24 h plus tard ; `→ jj/mm` à 7 × 24 h et au-delà. Aucune flèche sans `resetsAt`.
- `suivi-run`, section Orchestrateur : `🧠 contexte 42 % · ⏱ 5 h 63 % → 14:20 · 7 j 41 % → mar. 09:00 · 💰 1,50 $ (moteur)`.
- `couts-session` :
  - niveau 0 : rien de nouveau, sauf si une fenêtre atteint 70 % (constante `SEUIL_VIGILANCE`, reprise par 3.2). Alors `⏱ 7 j 82 %` s'insère après le coût. Quand la ligne est trop étroite, il tombe avant le coût, après les sous-agents en cours ;
  - niveaux 1 et 2 : une ligne `Quotas (officiels) : 5 h 63 % → 14:20 · 7 j 41 % → mar. 09:00`, et le pied dit `💰 ≈ recalculé par le kit (tarifs publics, sous-agents compris) · moteur : 14,2 $ (officiel)`.
- Rien n'est affiché quand `rateLimits` est vide (clé d'API, Bedrock, Vertex, avant la première réponse).
- Documentation : dans `docs/couts-session.md` et `docs/suivi-run.md`, un tableau « officiel ou recalculé ». Officiels : 🧠, ⏱ et le coût du moteur. Recalculés : `💰 ≈`, 📖, 🪶 et 🌱 (estimé).

Critères :
- Étant donné `rateLimits` = [`five_hour` 63, remise 2026-12-21T14:20+01:00 ; `seven_day` 41,4, remise 2026-12-22T09:00+01:00], maintenant lundi 2026-12-21 10:00 et un décalage de −60 min, quand `suivi-run` rend l'Orchestrateur, alors la ligne contient `⏱ 5 h 63 % → 14:20 · 7 j 41 % → mar. 09:00`.
- Étant donné une remise à 6 j 23 h de maintenant, alors elle s'affiche par le nom du jour ; à 7 j exactement, au format `jj/mm`.
- Étant donné `seven_day` à 69,6, alors `69 %`, et pas de `⏱` au niveau 0 de `couts-session`.
- Étant donné un `$.session.usage()` sans champ `rateLimits`, alors `suivi-run` affiche toujours le contexte et le coût.
- Étant donné `rateLimits` vide, alors aucun des deux mods n'affiche `⏱`, et leurs tests existants restent verts.
- Étant donné `spend_limit` à 104, alors `plafond 104 %`.
- Étant donné `couts-session` au niveau 0, avec `seven_day` à 82, alors la ligne contient `⏱ 7 j 82 %` ; à 41, elle n'en contient pas.
- Étant donné `couts-session` au niveau 1, alors une ligne commence par `Quotas (officiels)`, et le pied nomme le total du moteur.
- Étant donné `resetsAt` absent ou illisible, alors aucune flèche, et aucune erreur.
- `claude plugin validate --strict` et `claude plugin test` passent pour les deux mods, sous 2.1.280 et 2.1.341 (`REVIEW.md` §3).

## Revue — story 3.1

### Passe 1 (2026-12-21, SHA revu 165dae4, CI absente)

Branche `feat/0.39.0-quotas-mods` non poussée (consigne) : pas de run de branche. Base à jour (`origin/master` 543439f), sans rebase. `plugins.yml` rejoué en local sous 2.1.280, 2.1.341 et 2.1.353 : validate --strict et test verts pour les deux mods. Correctifs : 9f25932.

- Important · low · second avis n° 5 · corrigé · `lireLimites` (deux mods) itérait `rateLimits` sans garde : un objet levait, `suivi-run` perdait contexte et coût, et le rendu de la bande de `couts-session` (appel hors `try`) était sauté. Garde `Array.isArray`, test.
- Important · low · second avis n° 3 · corrigé · une remise déjà passée s'affichait comme future (`→ sam. 14:20`, ou une heure plus tôt le même jour). `quotas` n'affiche plus de flèche quand `remise <= maintenant` ; test, docs des deux mods.
- Nit · low · second avis n° 4 · corrigé · `Date.now()` au rendu de `couts-session` : remplacé par `$.clock.now()` (lecture, rendu pur), repli sur la dernière heure connue si l'horloge échoue ; le monde de `bande.test.ts` répond à `clock.now`.
- Nit · low · second avis n° 2 · corrigé · un seul décalage horaire (celui de maintenant) pour une remise de l'autre côté d'un changement d'heure : 1 h d'écart. Le paramètre reste (tests indépendants du fuseau) mais accepte une fonction de l'instant (`Decalage`, `decalagePoste` au point d'appel) ; contrat compatible pour 3.2 et 3.4 (un nombre reste accepté). Test sur le passage à l'heure d'été 2027.
- Nit · low · second avis n° 6 · corrigé · le test « niveau 1 : ligne Quotas » ne vérifiait que le préfixe (et sa remise de 2000 était passée) : il vérifie maintenant `→ <jour>. HH:MM` et un plafond sans flèche (remise passée).
- Nit · low · écart déclaré · accepté · pied de `couts-session` changé aussi à l'état étroit : la provenance (`≈ recalculé`, `moteur : … (officiel)`) vaut à toutes les largeurs.
- Nit · low · écart déclaré · accepté · retour à la ligne par groupe (🧠, ⏱, 💰) dans l'Orchestrateur : la ligne des quotas dépasse souvent la largeur, le repli garde chaque groupe lisible.
- Nit · low · écart déclaré · accepté · au niveau 0, ⏱ tombe après ⏳ et avant 🧠 : conforme à « il tombe avant le coût, après les sous-agents en cours ».
- Nit · low · relecteur · reporté · `docs/demo.svg` montre encore l'ancien pied (`💰 Coût : prix API … · /cost du moteur : 4,50 $`) : à régénérer avec le README de la release (hors périmètre de la story, README non touché).
- Pre-existing · low · relecteur · noté · `lireUsage` de `suivi-run` lit `u.context.percent` sans garde : un `context` absent ferait perdre aussi le coût et les quotas (le `catch` rend `{}`).
- Complexité : 0 constat (listes de 3 fenêtres au plus, aucun parcours qui grossit).

## Story 3.2 — Alerte et projection d'épuisement, fichier de quota pour l'orchestrateur (`suivi-run`)

Fiche courte (taille M). Après 3.1. Fichiers : `plugins/suivi-run/hooks/projection.ts` (nouveau, pur), `plugins/suivi-run/hooks/register.tsx`, `plugins/suivi-run/hooks/rendu.ts`, ses tests, `docs/suivi-run.md`, `modeles/run-autonome.md` (consigne de l'orchestrateur), `REVIEW.md` (§4, exception de `quota.json`).

But : qu'un run ne s'arrête plus en pleine story sur un quota épuisé. Un quota hebdomadaire a déjà arrêté des cellules de banc en 2026-12 (`docs/spec-0.34.0-multi-harnais.md`), et une story coupée perd son travail partiel : jusqu'à la médiane de 2,36 $ et 50 min de « dev lancé → fusion ».

- **Échantillons** (état de module, hors rendu, `REVIEW.md` §4) :
  - un par fenêtre et par minute au plus, pris à chaque lecture de `lireUsage`, gardés 90 min ;
  - remis à zéro quand le pourcentage baisse ou quand `resetsAt` change (remise à zéro de la fenêtre).
- **Rythme et projection** (`projection.ts`) :
  - le rythme se calcule sur les échantillons des 60 dernières minutes, seulement s'ils couvrent au moins 10 min et au moins 1 point d'écart : rythme = (pct dernier − pct premier) / durée ;
  - épuisement estimé = dernier instant + (100 − pct) / rythme ;
  - si l'épuisement tombe après la remise à zéro connue, c'est « pas d'épuisement avant la remise » ;
  - sinon, pas de projection.
- **Niveaux** :
  - 🟢 : sous 70 % et pas d'épuisement avant la remise ;
  - 🟡 : à partir de 70 %, ou épuisement estimé avant la remise ;
  - 🔴 : à partir de 90 %, ou épuisement estimé dans moins de 60 min.

  Pour un `spend_limit`, mêmes seuils sur `percentUsed`.
- **Affichage** :
  - la section Orchestrateur préfixe chaque fenêtre de son niveau et ajoute `épuisement ≈ 15:40` quand il y en a un ;
  - quand une fenêtre est 🟡 ou 🔴, la ligne repliée (`▸ Run slm · 🟡 · 52 % · fin 04:40`) gagne `· ⏱ 7 j 92 %`, la pire fenêtre.
- **Notification** : une seule par couple (fenêtre, niveau) et par période de remise. Clé `quota:<kind>:<niveau>:<resetsAt>`, avec le mécanisme de dédoublonnage existant. Texte : `Quota 7 j à 91 %, épuisement estimé vers 15:40 (remise mar. 09:00)`.
- **Fichier `quota.json`** :
  - chemin `<accueil>/.claude/cost-kit/quota.json`, où accueil = `$.env.get('USERPROFILE')`, sinon `HOME` ;
  - si `$.fs.write` ou `$.env.get` est absent (testé par présence), rien n'est écrit, sans erreur ;
  - écrit quand une fenêtre bouge d'un point ou change de niveau, une fois par minute au plus, **et au moins toutes les 5 min tant qu'une fenêtre est jaune ou rouge**, pour qu'une fenêtre rouge figée (orchestrateur qui attend une CI) ne vieillisse pas ;
  - contenu exact : `{"version": 1, "maj": "<ISO>", "fenetres": [{"genre": "seven_day", "pct": 91, "remise": "<ISO>|null", "epuisement": "<ISO>|null", "niveau": "vert|jaune|rouge"}]}` ;
  - ni identifiant de session, ni chemin, ni coût ;
  - **écart assumé à `REVIEW.md` §4** : `$.fs` n'a pas de renommage, donc pas d'écriture atomique. Le fichier fait moins de 1 Kio et part en un seul `write`. Un lecteur qui trouve un JSON illisible relit une fois après 2 s, puis le tient pour un quota inconnu. La story ajoute cette exception à `REVIEW.md` §4.
- **Consigne de l'orchestrateur**, ajoutée à `modeles/run-autonome.md`, section des règles :
  - avant de lancer une story, lire `~/.claude/cost-kit/quota.json` ;
  - une fenêtre **rouge** dont la `remise` n'est pas passée reste valable jusqu'à cette remise, quel que soit l'âge du fichier (un quota ne baisse pas avant sa remise) : ne pas lancer ; journaliser `blocked · quota <genre> <pct> %, remise <heure>` et notifier Anaël ; avancer sur ce qui ne consomme pas de quota (fusions déjà vertes, ménage), puis reprendre après la remise ;
  - fenêtre **jaune**, fichier de moins de 10 min : lancer seulement si l'épuisement estimé laisse au moins la durée médiane d'une story (50 min, `CLAUDE.md` global) ;
  - sinon (fichier absent, illisible après une relecture, vert, ou jaune de plus de 10 min) : quota inconnu ou sain, on lance comme avant.

Critères :
- Étant donné les échantillons `seven_day` à 50 % (10:00) puis 60 % (10:30), avec une remise au lendemain 09:00, quand on calcule la projection, alors le rythme est de 20 points par heure, l'épuisement est à 12:30 (dans 2 h, avant la remise) et le niveau est 🟡.
- Étant donné les mêmes échantillons puis 80 % à 11:15, alors l'échantillon de 10:00 sort de la fenêtre de 60 min, le rythme est de 20 points en 45 min, et l'épuisement est à 12:00, dans 45 min : 🔴.
- Étant donné des échantillons sur 5 min seulement, alors pas de projection, et le niveau suit le seul pourcentage.
- Étant donné une baisse de 95 % à 2 %, alors les échantillons repartent de zéro, le niveau est 🟢, et une alerte de la période suivante sera de nouveau notifiée.
- Étant donné deux lectures successives à 91 %, alors une seule notification.
- Étant donné la fixture du premier critère, alors `quota.json` vaut exactement le JSON attendu, écrit en dur dans le test.
- Étant donné une fenêtre rouge stable pendant 12 min, alors `quota.json` a été réécrit au moins deux fois (horloge doublée).
- Étant donné `$.fs.write` absent, alors rien n'est écrit et le mod charge sous 2.1.280.
- Étant donné `modeles/run-autonome.md`, alors il contient la consigne, avec les trois cas (rouge jusqu'à la remise, jaune de moins de 10 min, inconnu).
- Étant donné `REVIEW.md`, alors §4 nomme l'exception de `quota.json`.

## Revue — story 3.2

### Passe 1 (2026-12-21, SHA revu 7b68dbe, CI absente)

Branche `feat/0.39.0-quota-alerte` rebasée sur `origin/master` 00ab4b5 (3.1 fusionnée : 165dae4 et 9f25932 déjà en amont, 1 commit de story conservé, 178b477 → 7b68dbe, sans conflit). Branche non poussée (consigne) : pas de run de branche. `plugins.yml` rejoué en local sous 2.1.280 et 2.1.341 : validate --strict et test verts (88 tests avec le correctif). Tests Python ciblés (consigne, `run-autonome.md`, `REVIEW.md`) : 256 verts ; ruff vert.

- Important · medium · second avis n° 1 · corrigé · une fenêtre rouge sans `remise` (`resetsAt` facultatif ; cas courant d'un `spend_limit` à 104 %) tombait dans « sinon » de la consigne : l'orchestrateur lançait. Consigne complétée : rouge sans remise, fichier de moins de 10 min, ne pas lancer (`blocked · quota <genre> <pct> %, remise inconnue`), relire toutes les 10 min ; plus vieux, le mod ne tourne plus (il réécrit toutes les 5 min tant qu'une fenêtre est rouge) : inconnu. Test de la consigne étendu. Pas de contradiction code/doc sur « sans remise, épuisement = avant la remise » : code (`niveau`) et `docs/suivi-run.md` donnent jaune, ou rouge sous 60 min, comme écrit.
- Nit · low · second avis n° 7 · corrigé · jaune sans `epuisement` (70 à 89 %, pas de projection) : la consigne dit maintenant « `epuisement` null : lancer ».
- Nit · low · second avis n° 5 · corrigé · un `usage()` en échec (`lireUsage` rend `{}`) remettait séries et fenêtres à zéro : 10 min sans projection après chaque panne. `suivreQuota` garde l'état quand `limites` manque, ne remet à zéro que sur un `rateLimits` vide. Test (échoue sans le correctif).
- Nit · low · second avis n° 4 · corrigé · le garde `if (!m.ecrit) return` ne sautait jamais : `on('fs.write')` se pose sous 2.1.280 comme sous 2.1.341 (vérifié, `m.ecrit` vrai sous les deux) et les assertions tournaient. Remplacé par `expect(m.ecrit).toBe(true)`, pour qu'un moteur sans double échoue au lieu de passer à vide.
- Rejeté · medium · second avis n° 3 · `$.fs.write` crée le fichier et ses dossiers : déclarations de types de 2.1.353 (« Writes a file, creating it and its directories as needed »), conforme aux faits vérifiés.
- Rejeté · medium · second avis n° 2 · suivi des quotas seulement si le run est actif : l'orchestrateur lit `quota.json` depuis sa propre session, où le mod est actif (le run y est) ; mod inactif = pas de run, donc pas de lecteur. Un jaune de plus de 10 min ne vient que d'un mod arrêté (réécriture toutes les 5 min sinon), et la consigne le tient pour inconnu, comme voulu par la spec.
- Nit · low · second avis n° 6 · non corrigé · une baisse minime (arrondi) remettrait la série à zéro et rouvrirait la notification ; une oscillation 90,1/90,0 notifierait à chaque minute. Non observé : dans une fenêtre, `percentUsed` ne baisse qu'à la remise ; une tolérance contredirait « remis à zéro quand le pourcentage baisse ». À reprendre si le moteur oscille.
- Nit · low · écarts déclarés · acceptés · tests 3.1 réalignés (`⏱ 🟢 5 h 63 %`, préfixe de niveau voulu par la spec) ; échantillonnage au battement de 30 s seulement (le rendu doit rester pur, `REVIEW.md` §4 ; « à chaque lecture » n'y est pas possible) ; clés `quota:<genre>:` retirées du store sur baisse ou remise (critère 4) ; `$.fs.write` testé par appel (try/catch, comme `ui.notify`) ; pct entier inférieur dans `quota.json` (exemple de la spec en entier, cohérent avec l'affichage).
- Complexité : 0 constat (90 échantillons au plus par fenêtre, 3 fenêtres, 200 clés de notification ; `filter` en O(90) par minute).

## Story 3.3 — Prévenir la rétention de 30 jours des transcriptions

Fiche courte (taille S à M). Fichiers : `scripts/retention.py` (nouveau, bibliothèque standard), `scripts/installer_global.py`, `scripts/mesurer_couts.py` (avertissement seulement), `scripts/bilan_tokens.py` (avertissement seulement), `pyproject.toml` (`retention.py` ajouté aux deux `only-include`, puisque `mesurer_couts` l'importe, `REVIEW.md` §1), `tests/test_uvx_paquet.py` (`retention.py` ajouté à `MODULES`), `tests/test_retention.py`, `tests/test_installer_global.py` (nouveau : aucun test ne couvre ce script aujourd'hui), `docs/installation.md`, `docs/mesurer-couts.md`, `docs/bilan-tokens.md`, `skills/bilan-tokens/SKILL.md` et `skills/cost-kit-install/SKILL.md` (sources de cibles : `scripts/generer_cibles.py` ensuite).

But : ne plus perdre l'historique que `--comparer`, `--avant-apres` et le bilan mensuel relisent. Par défaut, Claude Code supprime les transcriptions de plus de 30 jours. Un bilan du mois précédent lancé le 10 du mois perd ainsi ses premiers jours, sans rien dire.

- `retention.periode(claude_dir) -> (jours, source)` : lit `cleanupPeriodDays` dans `<claude_dir>/settings.json`. Entier ≥ 1, booléen exclu (`True` est un `int` en Python) : `(n, "reglage")`. Absent : `(30, "defaut")`. Autre valeur (0, chaîne, fichier illisible) : `(30, "invalide")`. `retention.horizon(jours, maintenant)` rend la date la plus ancienne encore conservée.
- `installer_global.py` (arbitrage 1, cible proposée : 180 jours). **Hors de `REGLAGES`**, dont `fusionner()` écraserait une valeur plus haute ; un traitement dédié dans le même aperçu, la même sauvegarde et le même `--appliquer` :
  - clé absente : la proposer ;
  - présente et inférieure à la cible : proposer de la relever, avec une alerte « relève de N à 180 jours » ;
  - présente et égale ou supérieure : ne pas la toucher. Le kit ne baisse jamais ce réglage.

  L'aperçu dit ce que la valeur implique : les transcriptions contiennent du code et des sorties d'outils, gardés plus longtemps sur le disque. Il donne aussi la taille actuelle de `~/.claude/projects` (somme des fichiers).
- `mesurer_couts.py` : un avertissement **sur stderr seulement** (sorties figées, `REVIEW.md` §1) quand la plus vieille transcription du projet mesuré a plus de `jours − 5` jours. Texte : « Claude Code supprime les transcriptions de plus de N jours (cleanupPeriodDays) : les mesures d'avant le JJ/MM disparaîtront. `/cost-kit-install` propose de relever ce délai. » Avec `--du`, `--comparer` ou `--avant-apres`, une période qui commence avant l'horizon reçoit l'avertissement « période incomplète », et `comparaison.json` gagne la clé `avertissements`, seulement si la liste n'est pas vide.
- `bilan_tokens.py` : une période qui commence avant l'horizon donne le même avertissement sur stderr, et la clé `avertissements: ["periode_avant_horizon"]` dans le JSON. La clé n'est présente que si la liste n'est pas vide, pour que les fixtures existantes ne bougent pas. La page HTML ne change pas dans ce lot.
- `skills/bilan-tokens/SKILL.md`, étape 2 : si `avertissements` contient `periode_avant_horizon`, le dire en tête du commentaire.

Critères :
- Étant donné un `settings.json` sans clé, alors `(30, "defaut")` ; avec 90, `(90, "reglage")` ; avec 0 ou `"x"`, `(30, "invalide")`.
- Étant donné l'aperçu d'`installer_global.py` sur un `settings.json` sans clé, alors 180 est proposé ; avec 365, rien n'est proposé et, après `--appliquer`, la valeur vaut toujours 365 ; avec 90, la relève est proposée avec l'alerte. Après `--appliquer`, les autres clés sont intactes (`tests/test_installer_global.py`, nouveau, avec `--claude-dir` sur `tmp_path`).
- Étant donné un projet dont la plus vieille transcription a 27 jours (mtime réglé dans `tmp_path`) et le défaut de 30, alors stderr contient l'avertissement, et `agents.csv`, `arbres.csv` et `resume.md` sont identiques à l'octet à ceux d'avant la story.
- Étant donné `bilan_tokens.py --mois` sur un mois qui commence avant l'horizon, alors le JSON contient `avertissements` ; sur le mois courant, la clé est absente.
- `tests/test_uvx_paquet.py` reste vert avec `retention` embarqué.

## Story 3.4 — Compte à rebours du cache de la session principale (`couts-session`)

Fiche courte (taille M). Après 3.1 (mêmes fichiers). Fichiers : `plugins/couts-session/hooks/register.tsx`, `plugins/couts-session/hooks/rendu.ts`, `plugins/couts-session/hooks/calcul.ts`, ses tests, `docs/couts-session.md`.

But : prévenir l'expiration du cache de la session principale, que le kit ne compte aujourd'hui qu'après coup. C'est le cas de l'orchestrateur qui attend une CI. Une expiration à 150 k tokens de contexte sur Opus 5.5 coûte une réécriture à 5 $/Mtok au lieu d'une lecture à 0,20 $/Mtok, soit 0,72 $ de plus.

- **Durée de vie (TTL)**. L'usage de `turn.complete` ne ventile pas l'écriture entre 5 min et 1 h (voir « Faits vérifiés ») ; la ventilation se lit dans la transcription de la session principale, avec le code de lecture de `historique.ts`. Une lecture au plus toutes les 5 min, et seulement après un `turn.complete` de la session principale (sans `e.agentId`). La lecture garde la limite de 4 Mio du moteur : au-delà, la durée reste la dernière connue.
  - 1 h si la dernière réponse de la session principale porte `cache_creation.ephemeral_1h_input_tokens > 0` ;
  - 5 min si elle porte une écriture de 5 min (`ephemeral_5m_input_tokens > 0`) ;
  - sinon, la dernière durée connue ;
  - sinon, 5 min, marqué « supposé ».
- **Départ** : l'instant du dernier `turn.complete` sans `e.agentId`. Un tour de sous-agent ne relance pas le compte.
- **Reste** = TTL − (maintenant − départ). Affichage :
  - `❄ cache N min`, avec N = reste arrondi à la minute supérieure ;
  - sous 60 s : `❄ cache < 1 min` ;
  - après l'expiration : `❄ cache froid`, pendant 30 min, puis plus rien jusqu'au tour suivant.
- **Niveau 0** : affiché seulement quand le reste passe sous 2 min (TTL de 5 min) ou sous 10 min (TTL d'une heure), et après l'expiration.
- **Niveaux 1 et 2** : toujours, sur une ligne `Cache principal : expire dans 3 min (TTL 5 min) · relancer après coûtera ≈ +0,72 $`. Surcoût = `usage.context.tokens` × (prix d'écriture de ce TTL − prix de lecture) du modèle de la session principale (`tarifs.ts`). Modèle sans tarif : pas de montant.
- **Rafraîchissement** : aujourd'hui, `demarrer` et `arreter` (`register.tsx` l. 250-259) ne lancent le minuteur de 30 s que pendant qu'un sous-agent est en cours. Leur condition devient : un sous-agent en cours **ou** un compte à rebours à afficher (cache vivant, ou froid depuis moins de 30 min). `$.ui.invalidate` est appelé hors rendu (`REVIEW.md` §4).
- **Jamais de requête** pour garder le cache au chaud (invariant des mods : aucun appel de modèle).

Critères :
- Étant donné un `turn.complete` principal à 10:00:00 avec une écriture de 5 min, et maintenant 10:03:30, alors le niveau 0 affiche `❄ cache 2 min`.
- Étant donné maintenant 10:01:00, alors le niveau 0 n'affiche rien de neuf.
- Étant donné maintenant 10:06:00, alors `❄ cache froid` ; et à 10:40:00, plus rien.
- Étant donné `ephemeral_1h_input_tokens > 0`, un départ à 10:00 et maintenant 10:52, alors `❄ cache 8 min`.
- Étant donné un contexte de 150 000 tokens sur `claude-opus-5-5` et un TTL de 5 min, alors le niveau 1 affiche `+0,72 $`.
- Étant donné un `turn.complete` de sous-agent à 10:04, alors le départ reste 10:00.
- Étant donné aucun sous-agent en cours et un cache principal vivant, alors le minuteur tourne ; 30 min après l'expiration, il s'arrête (horloge doublée).
- Étant donné une transcription principale dont la dernière réponse porte `ephemeral_1h_input_tokens > 0` (fixture `tmp_path`), alors la durée de vie lue est 1 h ; sans transcription lisible, 5 min « supposé ».
- Validation et tests du mod sous 2.1.280 et 2.1.341.

## Revue — story 3.4

### Passe 1 (2026-12-21, SHA revu c38c5e9, CI absente)

La branche `feat/0.39.0-cache-principal` n'a pas été poussée (consigne), donc pas de run de branche. Rebase sur `origin/master` 2959079 (3.5 fusionnée), sans conflit : 7df35ca devient c38c5e9, et le seul commit de la story est conservé. Les étapes de `plugins.yml` ont été rejouées en local sous 2.1.280, 2.1.341 et 2.1.353 : `validate --strict` vert, 96 tests verts avant les correctifs, 100 après. Les trois nouveaux tests du minuteur, du modèle absent et de la durée supposée échouent sans le correctif de `register.tsx`. Correctifs : ec102b8.

- Important · low · second avis n° 1 · corrigé · `battre` lisait `visible` avant `await $.ui.invalidate`. Si un tour principal finissait pendant l'attente, il relançait le compte, puis l'arrêt sur la valeur périmée tuait le minuteur. Ce cas suppose un sous-agent en cours ; sans sous-agent, la branche de fin appelait aussi `arreter()` après son `invalidate`. Désormais, l'arrêt se décide après l'attente (`compteVisible(instant, id)`), et une heure antérieure au départ compte comme le départ. Cela couvre aussi `retirer`, qui juge sur un `maintenant` posé par un battement plus ancien. Un test qui provoquait le tour pendant `invalidate` ne discriminait pas : le banc de test sérialise les événements. Il a été retiré, et la preuve tient à la relecture du code.
- Important · low · second avis n° 2 · corrigé · si la réponse n'était pas encore écrite dans la transcription au `turn.complete`, la durée restait « 5 min supposé » pendant 5 min. Un cache d'1 h s'affichait alors `❄ cache froid` au niveau 0, sans la mention « supposé ». Une durée supposée est maintenant relue une fois au battement suivant (`relireTtl`), soit au plus deux lectures par 5 min. Un tour principal arrivé pendant la lecture garde son état. Deux tests : la relecture donne 1 h, et une durée introuvable n'est relue qu'une fois. **Reporté** : vérifier sur une vraie session si la ligne de la réponse est écrite avant `turn.complete` (aucune session lancée, appel payant).
- Nit · low · second avis n° 3 · corrigé en partie · le constat tient pour le palier long contexte, pas pour la raison donnée : `cout()` n'applique ni ce palier ni `inference_geo`, et le dit. Le surcoût porte sur une requête dont le prompt est connu. `surcoutCache` applique donc `long_contexte` (Haiku 5.5, × 5 au-delà de 100 000 tokens, `>` comme `mesurer_couts.py`), avec un test en dur. `inference_geo` reste rejeté : le champ est absent de l'usage du mod.
- Important · low · second avis n° 4 · corrigé · un `turn.complete` principal sans `usage.model` levait au rendu (`prefixe` → `startsWith`), et toute la bande tombait. Le modèle est maintenant ramené à `''` (pas de tarif, pas de montant). Un test couvre ce cas.
- Écarts déclarés, acceptés (Nit) :
  - `ttlCache` dans `historique.ts` : la spec demande « le code de lecture de `historique.ts` » ;
  - ❄ au rang du ⏱ au niveau 0 ;
  - « supposé » aux niveaux 1-2 seulement : le niveau 0 reste court ;
  - libellé « froid · la prochaine requête coûtera » ;
  - dernier rendu à la fin du compte ;
  - horloge antérieure au départ → rien au rendu.
- Écart déclaré « départ fixé seulement par un `turn.complete` principal avec usage » · Nit · accepté et noté · un tour principal interrompu a pu rafraîchir le cache sans relancer le compte. L'affichage reste alors prudent : il annonce l'expiration trop tôt, jamais trop tard.
- Nit · low · relecteur · noté · la lecture du TTL (jusqu'à 4 Mio) est attendue dans `turn.complete`, avant la mise à jour du cumul. Elle a lieu au plus deux fois par 5 min et reste enveloppée par `sansEchec`. Aucun correctif.
- Pre-existing · low · relecteur · noté · `ajouter` range un usage sans modèle sous la clé `undefined`.
- Complexité : 0 constat. `ttlCache` fait une passe linéaire de la transcription, au plus deux fois par 5 min. Aucune structure ne grossit à chaque battement.

## Story 3.5 — Lecteur Copilot CLI pour le bilan (`bilan_tokens.py --copilot`)

Fiche courte (taille M). Après 3.3 (`bilan_tokens.py`, `SKILL.md`). Fichiers : `scripts/mesure_copilot.py` (nouveau, sur le modèle de `mesure_codex.py`), `scripts/bilan_tokens.py` (option et assemblage), `tests/test_mesure_copilot.py`, `tests/fixtures/copilot/`, `docs/bilan-tokens.md`, `skills/bilan-tokens/SKILL.md` (puis `generer_cibles.py`), `README.md` et `README.fr.md` (liste des harnais).

But : un bilan mensuel utilisable chez les clients qui codent avec Copilot.

**Première étape de la story, avant d'écrire les fixtures** : chercher un vrai `%USERPROFILE%\.copilot` sur le poste. S'il existe, relever la version de la CLI et confronter le format ci-dessous à un fichier réel, en ne lisant que les noms de champs et les compteurs, jamais le texte. Tout écart corrige la spec et les fixtures avant le code ; il est consigné dans le rapport de la story. La docstring dit « observé sur Copilot CLI x.y.z », ou à défaut « format lu chez ccusage et splitrail, non observé ». Dans ce second cas, les critères ne valident que le format supposé, et la doc le dit.

Format lu chez ccusage et splitrail :
- **Chemins** : `${COPILOT_HOME:-~/.copilot}/session-state/<session>/events.jsonl`, et des `.jsonl` posés directement dans `session-state/`. Splitrail lit aussi `history-session-state/`.
- **Lignes** : `{"type", "id", "timestamp" (RFC 3339), "data"}`.
- **Un appel** = un événement `session.usage_record`. Champs dans `data` : `model`, `inputTokens`, `outputTokens`, `cacheReadTokens`, `cacheWriteTokens`, `reasoningTokens`, `accounting.{sourceSessionId, sequence}`, `copilotUsage.totalNanoAiu`.
- **Repli** pour une session sans reçus : `session.shutdown` et `session.usage_checkpoint` portent des cumuls par (session, modèle) dans `data.modelMetrics.<modèle>.usage`. On compte des deltas : le premier cumul tel quel, puis chaque cumul moins le précédent. Une baisse donne l'anomalie `cumul_en_baisse`, et rien n'est compté.
- **Dès qu'une session a des reçus**, ses cumuls sont ignorés.
- **Dédoublonnage sur tous les fichiers** par (`sourceSessionId`, `sequence`), à défaut par l'`id` de l'événement dans le fichier.
- **Normalisation** : `inputTokens` contient le cache, donc entrée = input − cacheRead − cacheWrite (bornée à 0, anomalie `entree_negative`) ; `lu` = cacheRead ; `ecrit_5m` = cacheWrite ; `sortie` = outputTokens, raisonnement compris.
- **Valeurs tolérées** : nombre en chaîne ou non entier (arrondi). Une ligne illisible est comptée en anomalie.
- **Modèle** : on retire les suffixes `-1m` et `-internal`. Pour les seuls `claude-*`, on remplace aussi les points par des tirets (`claude-opus-4.6-1m` → `claude-opus-4-6`) ; les `gpt-*` gardent leur identifiant, puisque `tarifs-openai.json` se lit par clé exacte. Modèle absent d'un reçu : celui de `session.start` ou du dernier `session.model_change`, sinon `inconnu`.

Coût et impact (arbitrage 5), trois statuts comme pour Codex :
- tokens **observés** ;
- coût **calculé** en équivalent aux tarifs API publics : `claude-*` par `tarifs.json`, `gpt-*` par `tarifs-openai.json` (mappage exact). Sinon `null`, listé dans `modeles_sans_cout`, jamais 0 ;
- en plus, `credits_aiu` = somme de `totalNanoAiu` / 10⁹, affichés à part, en AIU. Ils ne sont convertis en dollars que si la story trouve la conversion dans une doc officielle de GitHub ; ccusage annonce 1 AIU = 0,01 $, non vérifié ;
- impact `null`, raison « modèle hébergé par GitHub, paramètres inconnus ».

Confidentialité : seuls les compteurs, le modèle, les horodatages et les identifiants (en mémoire) sont lus ; aucun texte n'est lu ni recopié.

Critères :
- Étant donné une session de fixture avec 3 reçus et un `session.shutdown`, alors 3 appels sont comptés et le shutdown est ignoré.
- Étant donné une session sans reçus et deux shutdowns cumulés (entrée 1 000 puis 1 500), alors deux appels de 1 000 et 500.
- Étant donné le même reçu (même `sourceSessionId` et même `sequence`) dans deux fichiers, alors il est compté une fois, et `doublons_ignores` vaut 1.
- Étant donné inputTokens 1 000, cacheRead 600 et cacheWrite 100, alors entrée 300, lu 600 et écrit 100.
- Étant donné le modèle `claude-sonnet-4.6-1m` et des tokens connus, alors le coût utilise le tarif `claude-sonnet-4-6`, avec la valeur attendue écrite en dur.
- Étant donné un modèle inconnu, alors coût `null`, listé, exclu des totaux.
- Étant donné une ligne `not json`, alors une anomalie est comptée et la lecture continue.
- Étant donné un bilan sans `--copilot`, alors les sorties sont identiques à l'octet à celles d'avant la story.

## Revue — story 3.5

### Passe 1 (2026-12-21, SHA revu 9e3e184, CI absente : branche non poussée, ruff et tests ciblés en local)

Rebase sur `origin/master` 00ab4b5 (les commits de 3.3 ont disparu, 1 commit de story conservé, aucun conflit) : 49c789e devient 9e3e184. Deux vraies sessions Copilot CLI 1.0.129 sont apparues pendant la revue (lancées à la demande d'Anaël). Elles ont été lues par un script qui ne montre que les clés, les types et les nombres. Aucune session supplémentaire n'a été lancée : aucun cas ne l'exigeait (0 message consommé).

Écarts entre le format réel (CLI 1.0.129) et celui de ccusage et splitrail :
- les compteurs d'un `session.usage_record` (`model`, `inputTokens`, `cacheReadTokens`, `accounting`, `copilotUsage.totalNanoAiu`…) sont dans `data.usage`, pas à plat dans `data` ; `data` n'a en plus que `apiCallIdFromUsageId` ;
- `session.usage_checkpoint` ne porte que `totalNanoAiu`, `totalPremiumRequests` et des états de cache, **sans `modelMetrics`** ;
- `session.start` n'a pas de modèle (`copilotVersion`, `version`) ;
- `session.model_change.newModel` vaut `auto`, et le vrai modèle n'arrive qu'avec chaque reçu (ici `mai-code-2-flash`) ;
- `session.shutdown.data.modelMetrics.<modèle>.usage` existe bien. Il égale la somme des reçus : session de 4 appels, entrée brute 70 365 = 17 443 + 17 578 + 17 657 + 17 687 ; sortie 163 ; cache lu 66 560 ; raisonnement 40 ; 112 760 000 nanoAIU ;
- `inputTokens` comprend bien le cache : 17 430 = `tokenDetails.input` 10 774 + `cache_read` 6 656.

Constats :
- Important · high · relecteur (sessions réelles) · corrigé : sur le vrai format, chaque reçu était lu à 0 token, sous le modèle `auto` et en appel incomplet, plus une anomalie `usage_absent` par checkpoint. Correctifs : reçu lu dans `data.usage` (repli sur la forme à plat de ccusage), checkpoint sans `modelMetrics` ignoré sans anomalie, `auto` jamais pris pour un modèle, `copilotVersion` repris dans `versions_cli`. Fixtures `sess-a` et `history-session-state` passées au format observé (compteurs inventés), `sess-b` et `sess-c` gardées à plat ; test `test_format_observe_cli_1_0_129`. Vérifié avec `bilan_tokens.py --mois 2026-12 --copilot` sur le poste : 2 sessions et 5 appels, dont **4 pour la seconde session**, conformes au cumul du shutdown (entrée nette 3 805 = `tokenDetails.input`, lu 66 560, sortie 163). Totaux du bilan : entrée 14 579, lu 73 216, sortie 168, 0,227406 AIU, `anomalies` vide, `versions_cli` `["1.0.129"]`. `mai-code-2-flash` n'a pas de tarif public, donc coût `null`.
- Important · medium · relecteur · corrigé : un bilan Copilot seul affichait « Claude Code (~/.claude/projects) » dans sa page HTML, et un bilan mixte taisait Copilot. `copilot` a été ajouté à `mesure_codex.SOURCES_PAGE` (« GitHub Copilot CLI », `~/.copilot/session-state`), avec un test. L'écart déclaré « pas de bandeau Copilot » est accepté pour un bandeau dédié, mais pas pour l'étiquette de source.
- Important · medium · second avis n° 1 · corrigé : dans un cumul, un cache absent était lu comme 0. Une baisse parasite suivait, puis un recomptage. Désormais `None` dans les cumuls : `_deltas` reprend le cumul précédent. Test 600 / absent / 700 → lu 600, 0, 100, sans anomalie.
- Nit · low · second avis n° 2 · conservé, documenté : un `claude-*` sans tarif exact prend le tarif de sa famille, comme `mesurer_couts.prix` pour Claude Code et Antigravity. Le critère « modèle inconnu → `null` » vaut pour un modèle sans famille (`mystery-model`, `mai-code-2-flash`). La docstring, `docs/bilan-tokens.md` et `SKILL.md` le disent désormais.
- Nit · low · second avis n° 3 · corrigé : le test « à l'octet » comparait deux exécutions du nouveau code, et aucune fixture de sortie de `tests/test_bilan_*.py` ne fige le bilan. La preuve a été faite en revue avec le code d'`origin/master` (`git archive`) contre celui de la branche, sur `tests/fixtures/codex` : JSON et pages fr, en et de identiques à l'octet (`genere_le` excepté), console identique au chemin près. Le test compare aussi les pages et la console, et vérifie l'absence de toute mention Copilot.
- Nit · low · second avis n° 4 · corrigé : un reçu sans modèle reçoit le modèle connu à son instant, sinon `inconnu`. Il ne reprend plus un `model_change` postérieur. Test ajouté.
- Nit · low · second avis n° 5 · rejeté : avertissements Pyright de typage seulement, sans défaut d'exécution ; ruff est vert.
- Nit · low · second avis n° 6 · documenté : comme Codex, les blocs Copilot sont sommés à la fusion, hors dédoublonnage de sessions. Un `~/.copilot` synchronisé entre deux PC serait compté deux fois. Une phrase a été ajoutée dans `docs/bilan-tokens.md` (§ Consolider) et `SKILL.md`.
- Écarts déclarés acceptés : module embarqué partout (`pyproject` ×2, `MODULES`, `REVIEW.md` §1, `generer_cibles`, Antigravity 37 fichiers ; `--verifier` vert) ; `SOURCES_BLOCS` et `CHAMPS_OPTIONNELS` de `mesure_codex` (sans effet sur Codex et OpenCode, qui n'ont pas `credits_aiu`) ; AIU non convertis (aucune doc officielle vérifiée). « Format non observé » est levé par les sessions 1.0.129.
- Reporté : le repli par cumuls (session sans reçus) et un `model_change` vers un modèle explicite en cours de session n'ont pas pu être observés, car la CLI 1.0.129 écrit toujours des reçus. À vérifier sur un historique d'une CLI plus ancienne, s'il en existe.
- Complexité : 0 constat (une passe par fichier, tri O(n log n) des reçus, dédoublonnage par ensemble).

## Story 3.6 — Lecteur Kilo Code pour le bilan (`bilan_tokens.py --kilo`)

Fiche courte (taille M). Après 3.5 (`bilan_tokens.py`, `SKILL.md`, README). Fichiers : `scripts/mesure_kilo.py` (nouveau), `scripts/bilan_tokens.py`, `tests/test_mesure_kilo.py`, `tests/fixtures/kilo/`, `docs/bilan-tokens.md`, `skills/bilan-tokens/SKILL.md` (puis `generer_cibles.py`), `README.md`, `README.fr.md`.

But : même chose pour l'extension Kilo Code (`kilocode.kilo-code`, fork de Cline).

Première étape, avant les fixtures : comme en 3.5, confronter le format à un vrai dossier de tâches s'il existe sur le poste, en ne lisant que les noms de champs et les compteurs. Les écarts corrigent la spec ; la docstring dit « observé » ou « non observé ».

Confidentialité : seuls les compteurs, le coût, le modèle, `ts` et l'`uuid` de tâche sont lus. Le `text` d'une entrée n'est analysé que pour ses champs numériques et `modelInfo`. Aucun autre fichier du dossier de tâche n'est ouvert. Les fixtures sont écrites à la main, sans aucun texte de conversation.

Format lu chez splitrail (`kilo_code.rs`) et ccusage (adaptateur Cline, format voisin) :
- **Chemins** : `<base>/<fork>/User/globalStorage/kilocode.kilo-code/tasks/<uuid>/ui_messages.json`.
  - `<base>` vaut `%APPDATA%` sous Windows, `~/.config` sous Linux, `~/Library/Application Support` sous macOS, plus `~/.vscode-server[-insiders]/data`.
  - `<fork>` vaut `Code`, `Code - Insiders`, `Cursor`, `Windsurf`, `VSCodium`, `Positron` ou `Antigravity`.
  - `--kilo` sans valeur parcourt toutes ces bases ; `--kilo DOSSIER` ne lit que ce dossier `tasks`.
- **Fichier** : un tableau JSON. **Un appel** = une entrée `{"type": "say", "say": "api_req_started", "ts": <ms>, "text": "<JSON>"}`, dont le `text` porte `tokensIn`, `tokensOut`, `cacheReads`, `cacheWrites` et `cost`.
- **Entrées ignorées**, chacune comptée en anomalie : `text` vide ou non JSON (« en attente de réponse »), `partial: true`, tous compteurs nuls, et `usage_missing: true`.
- `tokensIn` ne contient pas le cache, d'après le format Cline : à vérifier à la première étape.
- **Modèle** : `modelInfo.modelId` de l'entrée quand il existe, sinon `inconnu`. Splitrail va chercher le modèle dans `api_conversation_history.json`, qui contient le texte des conversations : **ce repli n'est pas repris**. Le coût rapporté par Kilo reste exact sans le modèle ; seuls l'équivalent API et la ventilation par modèle sont perdus, avec l'anomalie `modele_absent`.
- **Session** : l'`uuid` du dossier de tâche. **Dédoublonnage** par (tâche, `ts`, index).

Coût et impact :
- `cost` > 0 : il fait foi, au statut « coût rapporté par Kilo », comme pour OpenCode ;
- `cost` nul ou absent avec des tokens : équivalent API par `tarifs.json` ou `tarifs-openai.json` si le modèle est connu, sinon `null` ;
- impact `null`, raison « fournisseur inconnu ».

Kilo CLI (`~/.local/share/kilo/kilo.db`, schéma d'OpenCode selon splitrail) : la story vérifie si `--opencode <kilo.db>` le lit déjà. Si oui, une phrase dans la doc ; sinon, c'est hors lot.

Critères :
- Étant donné un `ui_messages.json` de fixture avec 4 `api_req_started` (deux valides, un `text` vide, un `partial`), alors 2 appels et 2 anomalies.
- Étant donné une entrée avec `cost` 0,0123, alors ce coût est repris tel quel.
- Étant donné `cost` 0 avec des tokens et un modèle connu, alors le coût est l'équivalent API, avec la valeur écrite en dur ; avec un modèle inconnu, `null`.
- Étant donné un `APPDATA` de fixture avec des dossiers `Code` et `Cursor`, alors les deux sont lus, et l'en-tête `kilo` liste les forks trouvés.
- Étant donné un bilan sans `--kilo`, alors les sorties sont identiques à l'octet.

### Réalisation — story 3.6

- Première étape : aucun dossier `kilocode.kilo-code` sous `%APPDATA%\<fork>\User\globalStorage` (seul `Code` existe, sans l'extension), ni sous `~/.vscode-server*`, ni dans `~/.vscode/extensions`. Le format de `ui_messages.json` reste « lu chez splitrail et ccusage, non observé » (docstring, `docs/bilan-tokens.md`) ; `tokensIn` hors cache est une hypothèse. Les fixtures (`tests/fixtures/kilo/appdata/{Code,Cursor}`) sont écrites à la main.
- Kilo CLI : `~/.local/share/kilo/kilo.db` existe mais `--opencode` ne la lit pas (table `session_v2` absente, schéma d'une autre version) ; elle ne contient d'ailleurs aucune session ni message (compteurs de `session` et `message` à 0). Hors lot.
- Anomalies : `texte_vide`, `texte_illisible`, `partiel`, `compteurs_nuls`, `usage_missing`, `modele_absent`, `valeur_invalide`, `horodatage_invalide`, `fichier_illisible`. Préfixe de fournisseur du `modelId` (`anthropic/`) retiré avant normalisation. Un coût rapporté est réparti entre les postes selon les proportions du recalcul API (tout au poste `sortie` sans tarif).
- Branchement identique à Copilot : module embarqué (`pyproject` x2, `MODULES`, `REVIEW.md` §1, `generer_cibles`, `test_generer_cibles_vibe` : Antigravity 38 fichiers), `SOURCES_BLOCS` et `SOURCES_PAGE` de `mesure_codex.py`, fusion de l'en-tête `kilo` (forks réunis).

## Revue — story 3.6

### Passe 1 (2026-12-21, SHA revu fef62b0, CI absente : branche non poussée, ruff et tests ciblés en local)

La branche a été rebasée sur `origin/master` 3b325e8, qui contient 3.5 et 3.2. Le rebase s'est fait sans conflit et a gardé le commit de la story : a955ff3 devient fef62b0. Entre la base d'origine et `origin/master`, rien n'a changé dans `scripts/` ni dans `skills/bilan-tokens`. Pour vérifier la sortie à l'octet, j'ai lancé le code d'`origin/master` (`git archive`) et celui de la branche sur `tests/fixtures/codex`, sans `--kilo`. Le JSON et les pages fr et en sont identiques une fois `genere_le` retiré, et la console aussi.

Constats :
- Important · medium · second avis n° 1 · corrigé : `--kilo` sans valeur, sur un poste sans Kilo Code, arrêtait le bilan (code 1) avant toute écriture, même quand Claude Code ou `--codex` étaient demandés. `--copilot` réagissait de la même façon à un dossier absent. Correctif : un Copilot ou un Kilo absent produit un avertissement sur stderr et la source est écartée. Le code 1 ne sort que si aucune autre source n'est demandée, comme pour une base OpenCode illisible. Copilot suit désormais cette règle, ce qui sort un peu du périmètre des fichiers prévus. Une phrase a été ajoutée dans `docs/bilan-tokens.md`, avec les tests `test_kilo_sans_valeur_rien_trouve_n_arrete_pas_les_autres_sources` (HOME, USERPROFILE et APPDATA vides : seul → 1, avec Codex → 0, `sources` `["codex"]`) et `test_dossier_absent_avec_autre_source_ecarte_copilot`. J'ai vérifié sur le poste : `bilan_tokens.py --kilo` produit un bilan Claude Code avec l'avertissement, code 0.
- Important · medium (le second avis le classait low) · second avis n° 2 · corrigé : un appel avec un coût rapporté mais sans tarif prenait `cout_sans_cache` égal au coût rapporté. Or ce champ se compare au coût de l'input seul (gabarit, paragraphe « Ce que le cache rapporte »). Comme tout le coût va au poste `sortie`, la page présentait la totalité du coût rapporté comme une économie due au cache. Le cas est courant avec Kilo, qui sert souvent des modèles sans tarif public (Gemini, DeepSeek…). Correctif : `cout_sans_cache` vaut 0 dans ce cas, comme `_parts_retenues` d'OpenCode quand le recalcul est nul. Assertion ajoutée (`inconnu` : 0.0).
- Nit · low · second avis n° 3 · rejeté : Pyright signale un faux positif à la décomposition de `calculs` dans `par_modele`. Les `None` n'y arrivent jamais, puisque la boucle ne s'exécute que si `sans_cout` vaut 0. ruff est vert.
- Écarts déclarés, jugés acceptables :
  - le format est donné comme « lu chez splitrail et ccusage, non observé », et la docstring comme la doc le disent ;
  - `kilo.db` reste hors lot : il manque `session_v2` et la base est vide ;
  - le branchement suit celui de Copilot (Antigravity 38 fichiers, `--verifier` vert) ;
  - le préfixe du fournisseur est retiré du nom de modèle ;
  - le coût rapporté est réparti selon les proportions du recalcul, comme pour OpenCode ;
  - `forks` vaut `["dossier"]` quand le dossier est donné explicitement ;
  - le test « à l'octet » compare deux exécutions du nouveau code, mais la preuve contre `origin/master` a été refaite en revue (voir plus haut).
- Reporté : confronter le format à un vrai `ui_messages.json`, notamment l'hypothèse que `tokensIn` est hors cache, dès qu'un poste aura l'extension.
- Complexité : 0 constat. Chaque fichier est lu en une passe, les doublons sont écartés par un ensemble et le tri est en O(n log n).

## Story 3.7 — Export OTLP des mesures (`scripts/export_otlp.py`)

Fiche courte (taille M, **à risque** : des données sortent du poste). Spec relue avant le code, revue Opus. Fichiers : `scripts/export_otlp.py` (nouveau, bibliothèque standard), `tests/test_export_otlp.py`, `docs/mesurer-couts.md` (section), `REVIEW.md` (invariant : aucun envoi sans destination explicite).

But : qu'un client qui a déjà un collecteur OpenTelemetry (Datadog, MLflow, Grafana) reçoive le coût par agent et par story dans ses tableaux de bord, sans page HTML à part.

- **Entrée** : un dossier de mesures de `mesurer_couts.py` (`agents.csv`, plus `branches.csv` s'il existe). Le script ne change rien à `mesurer_couts.py`.
- **Métriques** (OTLP/HTTP JSON, `resourceMetrics`) :
  - ressource : `service.name` = `agent-cost-kit`, `service.version` = version de `.claude-plugin/plugin.json` ;
  - `agent_cost_kit.agent.cost` (unité `USD`, Gauge) ;
  - `gen_ai.client.token.usage` (unité `{token}`, Sum, temporalité DELTA, monotone), un point par type de token : `gen_ai.token.type` vaut `cache_write_5m`, `cache_write_1h`, `cache_read` ou `output` (`sortie_estimee`). L'entrée non cachée n'est pas dans `agents.csv` et n'est pas exportée ; la doc le dit ;
  - `agent_cost_kit.agent.cache_expirations` (Gauge).

  Attributs de chaque point : `agent_cost_kit.session`, `.agent`, `.parent`, `.agent_type`, `.day` (colonne `jour`), `.branch` (si `branches.csv`), `.project` (`--projet-nom`, sinon le nom du dossier parent des mesures), et `gen_ai.request.model`. L'horodatage est celui de l'export.
- **Jamais envoyé** : la colonne `description`, qui peut contenir le texte d'une story ou un nom de client, ni aucun chemin.
- **Pseudonymisation par défaut** : la session, l'agent, le parent, la branche et le projet partent sous forme de HMAC-SHA-256 tronqué à 12 caractères hexadécimaux. La clé est un sel local de 32 octets, créé au premier usage dans `~/.claude/cost-kit/sel-otlp` (écriture atomique), jamais exporté. Les valeurs sont donc stables d'un export à l'autre sur un même poste, et ne se retrouvent pas par dictionnaire. `--avec-noms` envoie les noms en clair, et l'aperçu le signale. La doc dit « pseudonymisation, pas anonymisation ».
- **Destination** :
  - `--endpoint URL`, sinon `AGENT_COST_KIT_OTLP_ENDPOINT`. Les variables génériques `OTEL_EXPORTER_OTLP_*` ne sont **pas** lues : elles servent souvent à la télémétrie de Claude Code lui-même, et l'export partirait sans qu'on l'ait demandé ;
  - **aucune destination par défaut** : sans destination, code 2 ;
  - HTTPS exigé, sauf vers `localhost`, `127.0.0.1` ou `[::1]` ;
  - **aucune redirection suivie** (gestionnaire `urllib` dédié) : un 3xx donne le code 3, pour que les en-têtes ne partent pas vers un autre hôte ou en clair ;
  - en-têtes lus dans `AGENT_COST_KIT_OTLP_HEADERS` (`k=v,k2=v2`, décodés), jamais affichés ni journalisés ;
  - la destination (schéma, hôte, port) est affichée sur stderr avant l'envoi ;
  - envoi par `urllib`, délai de 10 s, 1 000 points au plus par requête.
- **Aperçu** : `--apercu FICHIER` écrit la charge utile et n'envoie rien.
- **Codes** : 0 succès ; 1 mesures absentes ; 2 configuration refusée ; 3 échec HTTP (statut affiché, sans les en-têtes).

Critères :
- Étant donné un `agents.csv` de fixture de 2 lignes et `--apercu`, alors le JSON a la structure attendue (ressource, 3 métriques, 2 points pour le coût, 8 pour les tokens), écrite en dur, et ne contient ni `description` ni chemin.
- Étant donné deux exports avec le même sel (`tmp_path` pour l'accueil), alors les sessions sont des chaînes de 12 caractères hexadécimaux identiques d'un export à l'autre ; avec un autre sel, elles diffèrent ; aucun nom de branche ni de projet n'apparaît en clair sans `--avec-noms`.
- Étant donné `--endpoint http://example.com`, alors code 2 « HTTPS exigé » ; avec `http://127.0.0.1:<port>`, l'envoi part.
- Étant donné un serveur HTTP de test sur 127.0.0.1 (fil séparé), alors il reçoit `POST /v1/metrics` avec l'en-tête tiré de `AGENT_COST_KIT_OTLP_HEADERS`. S'il répond 500, alors code 3, et la valeur de l'en-tête n'apparaît pas sur stderr. S'il répond 302 vers un autre port, alors code 3, et le second port ne reçoit rien.
- Étant donné `OTEL_EXPORTER_OTLP_ENDPOINT` défini et ni `--endpoint` ni `AGENT_COST_KIT_OTLP_ENDPOINT`, alors code 2, et rien n'est envoyé.

### Précisions après relecture (2026-12-21)

Second avis Haiku sur la fiche (2 high, 8 medium). Ces décisions priment sur la fiche ci-dessus.

1. **Pas de double comptage au rejeu** : les tokens sont un Sum CUMULATIVE (`aggregationTemporality` 2), `isMonotonic` vrai, `startTimeUnixNano` = début (00:00 UTC) du jour `jour` de la ligne, `timeUnixNano` = instant de l'export. Réexporter les mêmes mesures donne les mêmes valeurs. Test : deux exports successifs vers le collecteur de test donnent les mêmes points et la même somme.
2. **Nom** : `agent_cost_kit.token.usage` (unité `{token}`), attribut `agent_cost_kit.token.type` (`cache_write_5m`, `cache_write_1h`, `cache_read`, `output`), et non `gen_ai.client.token.usage` (un histogramme dans les conventions). La doc donne la correspondance avec `gen_ai`. `gen_ai.request.model` reste un attribut.
3. **Pseudonymisation étendue** : `agent_type` part en clair seulement s'il est dans une liste fermée de types connus (agents du kit `dev-story`, `second-avis`, `reviewer`, `lookup`, avec ou sans préfixe `agent-cost-kit:` ; types intégrés de Claude Code `general-purpose`, `Explore`, `Plan`, `statusline-setup`, `claude-code-guide` ; `MAIN`, la session principale écrite par `mesurer_couts`), sinon HMAC. Le modèle part en clair seulement s'il est une clé de `tarifs.json` (modèles ou familles) ou de `tarifs-openai.json` (chaque partie d'un `opus+sonnet`), sinon HMAC. Test avec un type `client-x` et un modèle `alias-inconnu:client-y`.
4. **Sel** : créé par `open(chemin, 'xb')` (O_EXCL), relu sur `FileExistsError`. Pas de chmod sous Windows (ACL du profil, dit dans la doc), 0600 en POSIX. Accueil = `USERPROFILE` puis `HOME` (les tests patchent les deux). L'aperçu dit « sel existant » ou « sel créé », jamais sa valeur.
5. **Aucun proxy implicite** : opener construit avec `ProxyHandler({})` ; pas d'option proxy dans ce lot (dit dans la doc).
6. **Contrôle de destination** sur `urlsplit(url)` : schéma `https`, ou `http` seulement si `hostname` (minuscules) ∈ {`localhost`, `127.0.0.1`, `::1`} exactement ; userinfo, query et fragment refusés (code 2). Tests : `http://localhost.evil.com`, `http://localhost@evil.com`, `http://[::1]:port`, `HTTP://LOCALHOST:port`, `https://h/v1/metrics?token=x`.
7. **Redirections** : gestionnaire dont `redirect_request` renvoie `None`, sur toutes les requêtes ; en cas d'erreur, seuls le statut et le schéma, l'hôte et le port sont affichés, jamais l'URL complète, le corps de la réponse ni les en-têtes.
8. **JSON OTLP** : coût en `asDouble` ; tokens et expirations en `asInt` sous forme de chaîne JSON (int64) ; `timeUnixNano` et `startTimeUnixNano` en chaînes. Une ligne à `cout_usd` vide ne donne pas de point de coût (jamais 0).
9. **Entrée** : les en-têtes d'`ENTETES_AGENTS` sont exigés ; un `agents.csv` issu de `--codex` ou `--opencode`, ou tout autre en-tête, est refusé (code 1, colonnes manquantes nommées).
10. **Lots de 1 000 points** : un lot en échec après un succès donne le code 3 et un message qui dit combien de lots sont partis ; le rejeu est sans danger (point 1).
11. **`AGENT_COST_KIT_OTLP_HEADERS`** : paires séparées par `,`, coupées au premier `=`, valeurs décodées en pourcentage (comme `OTEL_EXPORTER_OTLP_HEADERS`) ; test avec une valeur `Basic eHk6eg==`.
12. Script du dépôt seulement, hors paquet `uvx` (ni `pyproject.toml` ni `MODULES`) ; version lue dans `.claude-plugin/plugin.json` relatif au script.
13. `REVIEW.md`, invariant ajouté : aucun envoi sans destination explicite ; aucun proxy ni redirection implicite ; aucune description, chemin, type ou modèle non reconnu en clair sans `--avec-noms`.

Destination : une URL dont le chemin finit par `/v1/metrics` est prise telle quelle ; sinon `/v1/metrics` est ajouté au chemin (comme `OTEL_EXPORTER_OTLP_ENDPOINT`). Une valeur vide (`parent`, `branche`) part vide, sans HMAC. Avec `--avec-noms`, le sel n'est ni lu ni créé.

## Revue — story 3.7

### Passe 1 (2026-12-21, SHA revu 10582b4, CI absente)

La branche `feat/0.39.0-export-otlp` n'a pas été poussée (consigne), donc pas de run de branche ; ruff et tests ciblés en local. Rebase sur `origin/master` ff903da (3.4 fusionnée), sans conflit : 86ae309 devient 10582b4, et le seul commit de la story est conservé. Chaque constat du second avis a été reproduit sur 10582b4 avant correctif (script hors dépôt, serveurs sur 127.0.0.1). Correctifs : 64d1d3a, avec 8 tests qui échouent sans lui. Tests : `tests/test_export_otlp.py` (46) et les 4 fichiers qui citent `REVIEW.md` ou `docs/mesurer-couts.md`, soit 87 verts. Ruff vert.

- Important · high · second avis n° 1 · corrigé · une valeur d'`AGENT_COST_KIT_OTLP_HEADERS` contenant CR/LF (`%0D%0A` décodé) faisait lever `ValueError("Invalid header value b'Bearer SECRET\nx'")` par `http.client`. L'exception n'était pas rattrapée : la trace affichait le jeton sur stderr. Même chose pour un caractère hors Latin-1 (`UnicodeEncodeError`). `lire_entetes` valide maintenant le nom (token RFC 9110) et la valeur (ni contrôle sauf tabulation, ni DEL, ni hors Latin-1). Un refus donne le code 2 et le rang de la paire, sans la valeur, avant tout envoi.
- Important · medium · second avis n° 2 · corrigé · `http.client.HTTPException` (`BadStatusLine`, `LineTooLong`…) n'était pas rattrapée : sortie 1 avec trace, et le nombre de lots déjà partis était perdu. Elle donne maintenant le code 3 avec le message de connexion et ce nombre. Un test utilise un serveur qui répond une ligne de statut invalide. Un `IncompleteRead` ne se produit plus : la réponse est lue sur 1 Mio au plus (`read(n)` rend une lecture courte), et un 200 tronqué compte comme reçu.
- Important · low · second avis n° 3 · corrigé · une ligne CSV courte provoquait un `AttributeError` (`None` de `DictReader`) : les colonnes absentes sont désormais tenues pour vides. Un `agents.csv` ou `branches.csv` illisible (`OSError`, `UnicodeDecodeError`, `csv.Error`) donne le code 1 « mesures illisibles (Type) ». Un aperçu impossible à écrire donne le code 2 avec le nom du fichier seulement. « pas d'agents.csv » ne cite plus que le nom du dossier. Aucune trace ni aucun chemin complet sur stderr.
- Important · low · second avis n° 4 · corrigé · `cout_usd` à `nan` ou `inf` produisait `NaN` ou `Infinity` dans le JSON, et le collecteur rejetait tout le lot ; `1e30` donnait un `asInt` hors int64. Le coût non fini ne donne plus de point. `entier` borne à 0..2**63-1 : un négatif est aussi refusé, la Sum étant monotone.
- Important · low · second avis n° 5 · corrigé · `jour` partait brut. Il ne part plus que s'il est une date `AAAA-MM-JJ`, vide sinon. Une telle ligne n'avait déjà pas de point de tokens (pas de début de jour).
- Important · low · second avis n° 6 · corrigé · un 200 avec `partialSuccess.rejectedDataPoints` comptait comme un succès silencieux. Un avertissement donne maintenant le nombre de points rejetés. `errorMessage` n'est pas affiché (corps de réponse, `REVIEW.md` §1).
- Nit · low · relecteur · corrigé · un chemin d'URL avec espace ou non ASCII faisait lever `http.client` (`InvalidURL` ou `UnicodeEncodeError`, avec trace). Il est refusé en code 2. Les tabulations et sauts de ligne sont déjà retirés par `urlsplit`.
- Nit · low · relecteur · noté · `DELAI_S` vaut par opération de socket : un collecteur qui distille sa réponse peut prolonger l'envoi au-delà de 10 s. Destination choisie par l'utilisateur, sans fuite ; aucun correctif.
- Écarts déclarés par le dev, jugés :
  - `/v1/metrics` ajouté au chemin, valeur vide envoyée vide sans HMAC, `--avec-noms` sans sel : conformes aux précisions (dernier paragraphe) ; acceptés ;
  - `MAIN` connu : conforme à la précision 3 (`mesurer_couts` l'écrit) ; accepté ;
  - modèle `a+b` en clair si chaque partie est connue : conforme à la précision 3 ; accepté ;
  - sel de moins de 32 octets relu 20 fois puis code 2 : couvre l'écriture concurrente (O_EXCL puis `write`) ; un sel tronqué par un arrêt brutal demande sa suppression, et le message le dit ; accepté ;
  - import de `mesurer_couts` : sens script → `mesurer_couts`, hors paquet, donc `MODULES` inchangé (`REVIEW.md` §1) ; accepté.
- Reporté · POSIX : le droit 0600 du sel (`test_sel_cree_puis_reutilise`, branche `os.name == "posix"`) n'est pas joué sous Windows. À vérifier : le run Linux de la CI au premier push de la branche, ou ce test sous Linux ou macOS.
- Vérifié sans défaut (second avis et relecteur) : destination (nip.io, 0.0.0.0, 127.1, userinfo, query, fragment refusés), redirections refusées, `ProxyHandler({})`, aperçu sans fuite, Sum CUMULATIVE, `asInt` en chaîne, lots de 1 000. Compatibilité 3.10 relue (`timezone.utc`, `from __future__ import annotations`).
- Complexité : 0 constat. Une passe sur les lignes ; chaque lot est sérialisé une fois.

## Story 3.8 — Plusieurs postes sans service (bilan mensuel)

Voie légère (taille S). Après 3.6 (`bilan_tokens.py`, `docs/bilan-tokens.md`, `SKILL.md`). Fichiers : `scripts/bilan_tokens.py` (`--fusionner` accepte aussi un dossier), `tests/` (cas ajouté au test de fusion existant), `docs/bilan-tokens.md`, `skills/bilan-tokens/SKILL.md` (étape 4, puis `generer_cibles.py`).

But : consolider plusieurs PC sans copie à la main ni service tiers. Les hubs et clouds des moniteurs (tokscale, token-monitor, splitrail) font sortir des données : on ne les reprend pas.

- Chaque PC lance son bilan avec `--out <dossier synchronisé>` (OneDrive, partage réseau). Le nom `<mois>-<machine>.json` évite déjà les collisions.
- `--fusionner` accepte des fichiers **ou** un dossier. Un dossier donne ses `<mois>-*.json`, sauf `*-consolide.json`, pour le mois de `--mois` s'il est donné, sinon pour l'unique mois présent (plusieurs mois sans `--mois` : refus, code 2). PowerShell ne développe pas les jokers pour Python, d'où l'option dossier.
- La doc dit ce que contient le dossier synchronisé : des totaux par modèle, et par projet avec `--detail` (noms de projets), jamais de transcription.

Critères :
- Étant donné un dossier avec `2026-12-pc1.json`, `2026-12-pc2.json` et `2026-12-consolide.json`, alors `--fusionner <dossier>` fusionne les deux premiers.
- Étant donné un dossier avec deux mois et sans `--mois`, alors code 2, avec les mois trouvés.
- `--fusionner a.json b.json` reste identique (tests existants).

## Story 3.9 — Survie du code jusqu'à la PR (reportée, arbitrage 3B : spec gardée pour mémoire, hors du run)

Fiche courte (taille L). Après 3.7 (`docs/mesurer-couts.md`). Fichiers : `scripts/cout_par_pr.py` (option `--survie`), `tests/test_cout_par_pr.py`, `docs/mesurer-couts.md`.

But : rapporter le coût d'une story aux lignes qu'elle a livrées et qui sont encore là (vu chez sessionly). Cette mesure sert surtout aux bancs.

- Pour chaque PR fusionnée de `cout_par_pr` :
  - lignes ajoutées par la PR : `git diff --numstat <fusion>^1..<fusion>`, où le commit de fusion vient de `gh pr list --json mergeCommit`. Le premier parent est la base, que la fusion soit classique ou squash ;
  - lignes encore présentes à `HEAD` : `git blame --line-porcelain HEAD -- <fichier>` sur les fichiers touchés, en comptant les lignes dont le commit appartient à la PR. Pour une PR fusionnée par squash, c'est le commit de fusion ; pour une fusion classique, `git log <fusion>^1..<fusion>`.
- Sortie : par PR, les lignes ajoutées, les lignes présentes, leur part et le coût par ligne présente. Synthèse : médiane et étendue.
- Bornes : `--max-fichiers 200` par PR ; fichiers binaires, renommés ou supprimés comptés à part, sans erreur.
- `--hors-ligne` couvre aussi les commits de fusion (JSON enregistré), pour les tests sur un petit dépôt git de fixture.

Critères :
- Étant donné un dépôt de fixture où une PR ajoute 10 lignes, dont 4 sont réécrites ensuite, alors 6 présentes, part 60 %, coût par ligne = coût / 6.
- Étant donné une PR fusionnée par squash, alors le décompte est le même que pour la fusion classique équivalente.
- Sans `--survie`, `cout_par_pr.md` et `cout_par_pr.json` sont identiques à l'octet.

## Vagues et chaîne

Base : `master` (543439f ou plus récent). Une branche et une PR par story ; cette spec va dans la PR `docs/spec-0.39.0`. Au plus 2 stories en développement à la fois, chacune dans son worktree.

| Vague | Stories en parallèle | Après |
|---|---|---|
| V0 | 3.1 · 3.3 | fusion de la spec |
| V1 | 3.2 · 3.5 | 3.2 ← 3.1 ; 3.5 ← 3.3 |
| V2 | 3.4 · 3.6 | 3.4 ← 3.1 ; 3.6 ← 3.5 |
| V3 | 3.7 · 3.8 | 3.7 ← 3.3 ; 3.8 ← 3.6 |

Fichiers partagés, d'où l'ordre des vagues :
- mods : 3.1 → 3.2 (`suivi-run`), 3.1 → 3.4 (`couts-session`) ;
- `bilan_tokens.py` et `SKILL.md` : 3.3 → 3.5 → 3.6 → 3.8 ;
- `docs/mesurer-couts.md` : 3.3 → 3.7 ;
- README : 3.5 → 3.6 ;
- `pyproject.toml` : 3.3 seulement ;
- `REVIEW.md` : 3.2 → 3.7.

Dans une vague, aucune story n'écrit dans le fichier d'une autre.

Chaîne : `dev-story` (Sonnet) → `second-avis` (Haiku) → `reviewer` (Opus).
- 3.8 : revue Sonnet, si la story reste presque toute documentation.
- 3.7 : spec relue avant le code (story à risque), revue Opus.
- Mods (3.1, 3.2, 3.4) : `claude plugin validate --strict` et `claude plugin test` sous 2.1.280 et 2.1.341, en plus de la CI.
- À nommer dans chaque prompt de dev et de revue : les tests garde-fous `tests/test_uvx_paquet.py` (3.3), `tests/test_bilan_*.py` et les fixtures de sortie de `bilan_tokens` (3.3, 3.5, 3.6, 3.8), les tests des deux mods (3.1, 3.2, 3.4), et `scripts/generer_cibles.py --verifier` (stories qui touchent `SKILL.md`). Faire aussi chercher (grep) dans `tests/` et `plugins/*/tests/` les textes modifiés.

Version 0.39.0, portée par la dernière story fusionnée : `.claude-plugin/plugin.json`, `pyproject.toml`, manifestes Vibe et Antigravity, `CHANGELOG.md`, README en français et en anglais, dont la commande `uvx` épinglée (`REVIEW.md` §2). Tag annoté `v0.39.0` et release GitHub à la fin du lot.

Devis : 1,2 à 2,4 $ par story, mesurés avec le kit, soit 10 à 19 $ pour les 8 stories du run (3.9 reportée). Relectures de spec comprises.

## Arbitrages d'Anaël (2026-12-21)

Tranchés le 2026-12-21 : **tout comme recommandé**, soit 1 B (180 jours), 2 A (`quota.json` lu par l'orchestrateur), 3 B (3.9 reportée), 4 A (export OTLP dans le lot), 5 A (tokens, équivalent API et crédits AIU à part). Le détail des options reste ci-dessous pour mémoire.

1. **Durée de conservation proposée par `/cost-kit-install`** (3.3). Claude Code efface les transcriptions après 30 jours. Or ce sont elles que le kit relit pour mesurer.
   - A : 90 jours. Couvre une comparaison avant / après sur deux mois, mais pas un bilan semestriel.
   - B : 180 jours. Couvre les comparaisons et un semestre.
   - C : 365 jours. Une année complète, mais plus de code et de sorties d'outils gardés sur le disque.

   Recommandation : **B**. L'aperçu affiche la taille occupée avant de rien changer, et le kit ne baisse jamais une valeur déjà plus haute.
2. **Fichier de quota lu par l'orchestrateur** (3.2).
   - A : le mod écrit `~/.claude/cost-kit/quota.json` (pourcentages et heures seulement), et l'orchestrateur ne lance plus de story sur un quota rouge.
   - B : affichage et notification seulement.

   Recommandation : **A**. C'est ce qui évite une story coupée en pleine nuit, et le fichier ne contient rien de personnel.
3. **Story 3.9, survie du code**.
   - A : la garder, en dernier.
   - B : la reporter.

   Recommandation : **B**. Gain faible pour l'usage courant, taille L, et elle ne sert qu'aux bancs.
4. **Export OTLP** (3.7).
   - A : dans le lot. L'export est volontaire, sans destination par défaut, et sa spec est relue avant le code.
   - B : le reporter jusqu'à la demande d'un client.

   Recommandation : **A**. Les clients grands comptes qui ont MLflow ou Datadog reçoivent le coût par story sans outil de plus.
5. **Ce que le bilan montre pour Copilot** (3.5).
   - A : les tokens, l'équivalent au tarif public de l'API, et les crédits Copilot (AIU) à part.
   - B : les tokens seuls.

   Recommandation : **A**. Le client voit à la fois ce que GitHub lui décompte et ce que coûterait l'API, sans confondre les deux.

## Revue — story 3.8

### Passe 1 (2026-12-21, SHA revu 2e7c6d2, CI absente : branche non poussée, ruff et tests ciblés en local)

Base : empilée sur feat/0.39.0-kilo, #129 non fusionnée (`git branch -r --contains 2549327` ne donne que la branche kilo) : pas de rebase.
- Nit · medium · second avis · rejeté : CHANGELOG et version décrivent 3.7, absente de cette branche. Décision de l'orchestrateur : la PR de 3.7 est fusionnée avant celle-ci.
- Important · low · second avis · corrigé : le filtre `\d{4}-\d{2}-` acceptait les bilans de période (`2026-12-01_2026-12-15-pc2.json`) et les mois invalides (`2026-13-`). Regex `_BILAN_MENSUEL` : mois 01-12, puis `-<machine>.json`, bilans de période exclus. Test ajouté.
- Important · low · second avis · corrigé : un JSON non-bilan au préfixe mois bloquait toute la fusion (code 1). Écarté avec avertissement sur stderr (JSON illisible ou sans `schema` attendu) ; les fichiers donnés explicitement gardent l'arrêt.
- Nit · low · second avis · corrigé : tri sur `c.name` (ordre identique entre postes, Windows compris).
- Nit · low · second avis · corrigé : une machine nommée `consolide` serait écartée ; une phrase le dit dans `docs/bilan-tokens.md` (copie Antigravity régénérée, `--verifier` vert).
- Nit · low · second avis · corrigé : `docs/mesurer-couts.md` ligne 5, `@v0.37.0` devient `@v0.39.0`.
- Couverture · second avis · corrigée : dossier vide (code 2), mélange fichier + dossier avec `--mois`, `--mois` avec dossier au niveau CLI, `--mois` refusé sans dossier, JSON non-bilans, ordre. Les tests existants qui écrivaient `{}` écrivent désormais un bilan de schéma valide.
- Écart déclaré accepté : `--mois` admis avec `--fusionner` seulement quand un dossier est donné (sans dossier il serait ignoré en silence ; refus testé).
- Complexité : 0 constat (une lecture de chaque JSON candidat, un tri).

## Revue de la spec

### Passe 1 (2026-12-21, `second-avis` Haiku, base 543439f)

5 high, 9 medium et 9 low, tous repris après vérification dans le code :
- jour de semaine faux dans les critères de 3.1 (le 2026-12-22 est un mardi) ;
- `fusionner()` d'`installer_global.py` aurait baissé un `cleanupPeriodDays` plus haut : traitement dédié, hors de `REGLAGES` ;
- aucun test d'`installer_global.py` : `tests/test_installer_global.py` créé par 3.3 ;
- `quota.json` non atomique : écart assumé et documenté dans `REVIEW.md`, avec une relecture ;
- fenêtre rouge figée qui vieillissait : réécriture toutes les 5 min, et rouge valable jusqu'à la remise ;
- `rateLimits` sans garde dans `lireUsage` ;
- `TurnUsage` sans ventilation 5 min / 1 h, vérifié dans les types : durée de vie lue dans la transcription ;
- minuteur de `couts-session` lié aux seuls sous-agents ;
- `retention.py` absent de `MODULES` et des `only-include` ;
- `skills/cost-kit-install/SKILL.md` oublié ;
- `comparaison.json` qui gagnait une clé sans condition ;
- booléen pris pour un entier ;
- arrondi contre seuil, et frontière des 7 jours ;
- remplacement des points appliqué à tort aux `gpt-*` ;
- fixtures bâties sur un format non observé : confrontation avant les fixtures ;
- repli de Kilo sur `api_conversation_history.json` (texte des conversations) : retiré ;
- export OTLP : noms en clair par défaut, redirections suivies, variable `OTEL_EXPORTER_OTLP_ENDPOINT` générique, hachage sans sel. Désormais : pseudonymisation par HMAC à sel local par défaut, aucune redirection suivie, variables propres au kit ;
- base de `git diff` pour une fusion squash ;
- dossier `tools/` inexistant.

## Hors lot

- L'endpoint OAuth `api/oauth/usage`, la sonde facturable `max_tokens: 1`, le « warm-up » des fenêtres et les requêtes de maintien du cache. Ils consomment du quota ou manipulent le jeton de l'utilisateur, alors que Claude Code fournit les mêmes chiffres.
- Le quota dans la météo d'`avancement_run.py` (le rapport Markdown est une sortie figée), à voir après l'usage de 3.2.
- `mesurer_couts.py --copilot` et `--kilo` (mesure par projet), l'impact environnemental de Copilot et de Kilo Code, et le modèle de Kilo déduit de `api_conversation_history.json`.
- L'avertissement de rétention dans la page HTML du bilan.
- Les classements publics, les clouds d'éditeur et les prix tirés de LiteLLM.
- La story 3.9 (survie du code jusqu'à la PR), reportée par l'arbitrage 3B ; sa spec reste ci-dessus pour un lot futur.

## Revue

### Story 3.3 — Passe 1 (2026-12-21, SHA revu c5665d3, CI absente : branche non poussée, ruff et tests ciblés en local)

Base à jour (origin/master 543439f, pas de rebase). Correctif be134c6.
- Important · medium · second avis (Haiku) · corrigé : `relever_retention` écrasait par 180 une valeur ≥ 180 mal typée (`365.0`, `"365"`), contraire à « le kit ne baisse jamais ». `365.0` vaut désormais 365 (`retention.jours_valides`, aussi dans `periode`) ; une valeur illisible mais ≥ 180 est laissée telle quelle avec une alerte. Tests ajoutés.
- Important · medium · second avis · corrigé : `--fusionner` perdait `avertissements` ; union triée des bilans, clé absente si vide. Test ajouté (deux PC, un seul partiel).
- Nit · low · second avis · corrigé : `REVIEW.md` §1 nomme `retention` parmi les modules embarqués.
- Pre-existing · low · second avis · rejeté : `CLAUDE_CONFIG_DIR` ignoré. Le kit ne le lit nulle part (défaut `~/.claude/projects` en dur) ; les réglages sont lus à côté de `--racine`, qui suit donc un dossier de configuration déplacé.
- Écarts déclarés acceptés : cible Antigravity `retention.py` (nécessaire, `bilan_tokens` l'importe ; `--verifier` vert) ; valeur invalide < 180 remplacée par 180 avec alerte (relève effective, Claude Code l'ignore) ; JJ/MM = mtime de la plus vieille transcription + N (Claude Code nettoie d'après la date de modification).
- Nit · low · revue · corrigé : phrase T1/T24 de `docs/mesurer-couts.md` exacte (synthèse `complement-2026-12-21-inspiration-mesure.md` de veille-agents-code, arXiv 2610.35496 et 2610.34763) ; `tests-pratiques/T24-caveman` n'existe que sur la branche `t24-caveman-protocole`, désormais précisé.
- Nit · low · revue · rejeté : l'oracle de la date JJ/MM du test de `mesurer_couts` recalcule mtime + 30 ; l'horloge réelle l'impose, acceptable.
- Complexité : 0 constat (`plus_vieille` et `taille_dossier` parcourent une fois, à la demande).
