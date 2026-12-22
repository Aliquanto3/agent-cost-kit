# Le mod couts-session

[← README](../README.md)

Pour la session principale seule, la commande `/usage` de Claude Code suffit : elle donne les tokens, le coût estimé et l'état du cache de la conversation principale (lecture et écriture) ([doc officielle](https://code.claude.com/docs/en/costs), relevé du 2026-12-20). La bande ci-dessous sert au détail par sous-agent et au carbone. Le tableau complet est dans [mesurer-couts.md](mesurer-couts.md#ce-que-usage-fait-déjà-ce-que-le-kit-ajoute).

## Le coût de la session en direct (mod `couts-session`)

Un mod Claude Code, installable seul, affiche au-dessus du prompt ce que coûte la session en cours, sans commande à taper :

```
/plugin marketplace add Aliquanto3/agent-cost-kit
/plugin install couts-session@agent-cost-kit
```

La bande a trois niveaux. Un clic sur la ligne (terminal plein écran) ou la touche `1` (prompt vide, ou après ctrl+x tab) passe au niveau suivant puis replie ; `2` remonte d'un niveau. Le niveau choisi est gardé d'une session à l'autre :
1. une ligne discrète : `💰 ≈ 14,5 $ · 📖 17 M lus · 🪶 62 k écrits · 🧠 238 k · 🌱 0,5–1 kgCO₂e estimé` (📖 : tout ce qui est renvoyé au modèle, entrée et cache, tous tours et sous-agents ; 🪶 : sortie ; 🧠 : contexte de la dernière réponse de la session principale, entrée et cache, le `total_input_tokens` de la status line, proche de `/context` sans lui être égal, absent après `/compact` jusqu'à la réponse suivante). Quand une fenêtre de quota atteint 70 % (5 h, 7 j ou plafond), `⏱ 7 j 82 %` s'insère après le coût ; sous 70 %, rien. `⚠ bascule` (changement de modèle dans un fil) et `⚠ tarif` (tarif d'une version plus ancienne) s'y ajoutent si le cas se présente, le détail est aux niveaux 2 et 3. Ligne trop large : la mention `⏳` tombe d'abord, puis le `⚠`, puis le `⏱`, puis le 🧠, puis les mots « lus » et « écrits » ; le coût et le carbone restent ;
2. un tableau par modèle (entrée, sortie, lecture et écriture du cache, coût, gCO₂e) suivi d'une ligne d'aide (📖 relu à chaque tour, 🪶 généré), une ligne par sous-agent (type, coût, impact, modèle, description), une ligne `Quotas (officiels) : 5 h 63 % → 14:20 · 7 j 41 % → mar. 09:00` (heure de remise : `→ 14:20` le même jour, `→ mar. 09:00` sous 7 jours, `→ 28/12` au-delà, sans flèche si elle est déjà passée ; ligne absente hors abonnement), la source de l'impact, un pied qui dit `💰 ≈ recalculé par le kit (tarifs publics, sous-agents compris) · moteur : 14,2 $ (officiel)` pour comparer avec le total du moteur, et la commande d'analyse complète de la session (`/agent-cost-kit:mesurer-couts --session <id>`, du plugin `agent-cost-kit`), qui relit toutes les transcriptions pour chercher des optimisations ;
3. en plus, le remplissage du contexte façon `/context`, par catégorie (estimation locale, gratuite).

Officiel ou recalculé :

| Chiffre | Origine |
|---|---|
| 🧠 contexte | officiel (moteur) |
| ⏱ quotas et heure de remise | officiel (moteur) |
| ❄ compte à rebours du cache | recalculé par le kit (durée lue dans la transcription, sinon 5 min supposé) |
| 💰 `moteur : … (officiel)` | officiel : le total du moteur, aux niveaux 2 et 3 |
| 💰 ≈ | recalculé par le kit (usage de fin de tour, tarifs publics) |
| 📖, 🪶 | recalculés par le kit |
| 🌱 | recalculé par le kit, estimé (fourchette) |

Les cumuls viennent de l'usage de chaque fin de tour, session principale et sous-agents. Ils survivent au rechargement du mod et à `--resume`, et repartent de zéro après `/clear`. Quand le mod est activé en cours de session (hot reload, ou session reprise sans cumul mémorisé), il reconstitue une fois l'historique en relisant les transcriptions locales (`~/.claude/projects/…`), sous-agents compris, sans retarder l'affichage de la bande. Les prix et les coefficients d'impact (EcoLogits, ImpactIA) sont dans `plugins/couts-session/donnees/tarifs.json`, les mêmes que ceux de `mesurer_couts.py` ; `donnees/generer_tarifs.py` en tire le module TypeScript du mod (`--verifier` contrôle les deux).

Aux niveaux 2 et 3, deux lignes n'apparaissent que si le cas se présente : `⚠ opus-5-7 au tarif de opus-5, version plus ancienne (tarifs.json à compléter)`, et `Changement de modèle : opus-5-6 → opus-5-5 (10:03)` quand le modèle d'un fil (session principale ou un sous-agent) change d'un tour à l'autre. Le changement peut être volontaire (`/model`) ; le mod n'en donne pas la cause. Il suit un modèle par tour, et l'heure d'un tour vu en direct est celle de sa fin.

Un sous-agent qui tourne est affiché « en cours » dès son lancement : replié, la ligne ajoute `· ⏳ 2 en cours` avant la flèche (première mention à tomber si la ligne est trop étroite, pour garder le coût visible) ; aux niveaux 2 et 3, il figure au-dessus des terminés avec `⏳ en cours · <durée>` à la place du coût (durée rafraîchie toutes les 30 s environ), et prend ses chiffres à la fin de son tour. Un tour interrompu ou en échec, sans usage, retire la ligne sans la chiffrer ; une reprise par SendMessage le remet en cours. Un sous-agent tué sans fin de tour quitte l'état « en cours » au battement suivant, ou une minute au moins après son lancement s'il n'est plus listé par le moteur.

Compte à rebours du cache de la session principale : le cache expire 5 min (ou 1 h) après la dernière requête, et une session qui attend une CI le laisse refroidir. Le départ est la fin du dernier tour de la session principale (un tour de sous-agent ne le relance pas). La durée vient de la transcription principale (`ephemeral_1h_input_tokens > 0` : 1 h ; `ephemeral_5m_input_tokens > 0` : 5 min ; sinon la dernière durée connue ; sinon 5 min, marquées « supposé »), relue au plus une fois par 5 min après un tour principal, et une fois de plus au battement suivant si elle reste supposée (réponse pas encore écrite dans la transcription à la fin du tour) ; une transcription illisible ou de plus de 4 Mio laisse la dernière durée connue. Replié, `❄ cache 2 min` (`< 1 min` sous 60 s) s'insère après le coût, à côté du `⏱` (même rang, il tombe avec lui sur une ligne étroite), sous 2 min de reste (TTL 5 min) ou 10 min (TTL 1 h), puis `❄ cache froid` après l'expiration, et plus rien 30 min plus tard. Aux niveaux 2 et 3, une ligne `Cache principal : expire dans 3 min (TTL 5 min) · relancer après coûtera ≈ +0,72 $` montre toujours le reste, avec le surcoût d'une relance après expiration (contexte × (prix d'écriture du TTL − prix de lecture) du modèle de la session principale, palier long contexte compris ; sans tarif, pas de montant). Le mod ne lance jamais de requête pour garder le cache chaud. Le rafraîchissement de 30 s tourne tant qu'un sous-agent est en cours ou qu'un compte à rebours est à montrer.

Limites :
- les tours interrompus (sans usage) ne sont pas comptés ;
- reprise de l'historique : une transcription de plus de 4 Mio (limite de lecture du moteur) est sautée ; le coût s'affiche alors précédé de `≥`, comme un minimum, et une ligne le dit dans le journal ;
- un sous-agent au milieu d'un tour quand le mod se charge n'est compté que par la fin de ce tour : s'il avait été relancé par SendMessage, ses tours précédents ne sont pas repris ;
- une fin de tour dont le mod n'a pas vu le début est retirée de l'historique relu : ce tour peut être sous-compté, jamais compté deux fois ;
- une session rouverte par `/resume` dans un process où le mod tourne déjà n'est pas reprise depuis ses transcriptions ;
- l'écriture du cache est ventilée 5 min / 1 h d'après `cache_creation.ephemeral_1h_input_tokens` quand l'usage le donne (transcriptions) ; un usage de fin de tour qui ne porte pas ce champ est compté tout à 5 min ;
- le surcoût Haiku au-delà de 100 k tokens de prompt n'est pas appliqué : l'usage d'un tour additionne ses requêtes ;
- l'impact suit la méthode ImpactIA, expérimentale (PR EcoLogits #259 non fusionnée, [impact-input-impactia.md](impact-input-impactia.md)) : l'entrée et l'écriture du cache comptent, la lecture du cache de 0 (borne basse) au prefill complet (borne haute) ; le pied l'indique. `impact_methode_par_defaut: "ecologits"` dans `tarifs.json` revient à la sortie seule. Les cumuls ne disent pas le nombre d'appels : l'ordonnée de 17,88 ms par appel est omise. C'est une estimation, en fourchette ;
- les tokens de sortie sont ceux que déclare l'usage du tour, exacts en direct ; `mesurer_couts.py`, qui relit des transcriptions où ce compte est parfois tronqué, les réestime (`max(sortie, caractères / 2,2)`) : les deux totaux peuvent donc différer pour une même session.
