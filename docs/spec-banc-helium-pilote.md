---
title: "Pilote du banc Helium (phase 4)"
status: review
date: 2026-12-25
prerequis: docs/spec-banc-helium.md (figé)
---

# Pilote du banc Helium (phase 4)

## Objectif

Jouer M9 et M10 de `docs/spec-banc-helium.md` par `banc_p2.py` avec `plans/P4.json` : `plan --phase 4`, `prep`, `run`, `m9`, `contre-revues`, `statut`, `bilan`. Code dans `banc_p4.py` ; le reste réutilise `banc_p3.py`, paramétré.

## Critères d'acceptation

- Le clone M9 ne contient aucun objet de R0 postérieur au SHA du développeur ; le clone R0 est inchangé.
- Passe suivante : correctif hors Markdown commité **et** Important annoncé ; rapport illisible : elle part ; jamais de 4e.
- Accès interdit ou avis vide de Helium : Opus n'est pas appelé, incident.
- 30 $ atteints avec la réserve : plus rien ne part.
- `plan --phase 2|3|4` régénère chaque plan à l'identique.

## Choix d'exécution

- Réserve M9 : 3,6 $ par essai (0,6 $ de Helium, une passe d'Opus à 3 $), puis plafond revérifié avant chaque passe avec le coût mesuré. Essai coupé ou mesure manquante : coût mesuré des appels finis, et au plus cher (0,6 $ ou 3 $) chaque appel non mesuré.
- Réserve M10 : 7 $ par chaîne (6 $ d'orchestrateur, 1 $ de Helium).
- `run` sans `--only` ne joue que `usine-6-12`.
- Opus annonce ses Important par une dernière ligne « Important : N », ajoutée à la consigne de R0. Ailleurs qu'en dernière ligne, elle ne compte pas : rapport illisible.
- Consigne de la passe 1 : ce que les six consignes de R0 ont en commun, dont les points du dev, repris mot pour mot par essai (`POINTS_DEV`). Les conseils propres à une story ne sont pas repris.
- La spec de story écrite par le dev est cachée à Helium et indiquée à Opus, même sous un autre nom que celui du plan (`usine-6-12` e1).
- Opus n'est pas isolé : un accès abouti à la racine de P2 ou de P3 est un incident de protocole, les autres sont notés.
- Part rejouée de R0 : transcriptions des sous-agents `second-avis` et `reviewer` ; l'un introuvable ou non chiffré : « inconnu ».

## Reports

- Aucun essai réel joué : `prep` puis un essai M9 seul restent à faire, après le banc en cours.
- Le bilan ne lit pas les jugements de R0 (racine P3) : le rapprochement de Q se fait à la main.

## Revue

### Passe 1 (2026-12-25, SHA revu bf3cbe2, CI absente)

La CI ne tourne que sur une PR, il n'y en a pas encore. Branche à jour de `origin/master`. Complexité : 0 constat.

- **Important** | medium | relecteur | `banc_p4.py`, consigne d'Opus : en `usine-6-12` e1, le dev de R0 a nommé sa spec `spec-6-12-bonus-mode-llm-local.md`. La consigne disait à Opus que le clone n'avait pas de spec, donc d'en créer une seconde, et Helium voyait dans cet essai un fichier caché dans les cinq autres. **Corrigé** (`specs_dev`, M9 seulement), avec test.
- **Important** | medium | second avis 1, vérifié sur les neuf consignes envoyées au relecteur dans les six R0 | Les passages cités par le second avis viennent bien de R0 : « avec un test », la vérification finale et « Rapport court » sont dans les six, « medium ou high » dans cinq. Le vrai écart : les six relecteurs de R0 recevaient aussi les points ou les résultats du dev et le SHA de son commit, absents de M9. **Corrigé** : textes repris mot pour mot. La vérification complète n'est plus demandée que si du code change, comme dans la plupart des R0.
- **Nit** | low | second avis 2 | Essai coupé : le coût mesuré de Helium et des passes finies était ignoré, donc compté trop bas si Helium dépassait 0,6 $. **Corrigé** ; le message d'incident annonce le montant réellement compté.
- **Nit** | low | second avis 3 | « Important : N » accepté sur n'importe quelle ligne. **Corrigé** : dernière ligne non vide seulement.
- **Nit** | low | second avis 4 | Mesureur doublé dans les tests. **Rejeté** : l'enveloppe exécute le vrai `mesurer_couts.py` et lui donne seulement les dossiers de test ; `lancer_role.py` est aussi le vrai.

Vérifié sans défaut :

- Aucun Markdown livré au SHA du dev des six R0 ne contient de revue ; ce SHA est toujours le premier de `banc-shas.txt`.
- L'orchestrateur de R0 transmettait tous les constats de Haiku, `low` compris, remis en forme, sans tri. M9 transmet la réponse de Helium telle quelle.
- `part_r0` est chiffrée pour les six essais : 1,18, 1,29 et 1,74 $ (`usine-6-12`), 1,26, 2,62 et 1,65 $ (`frugal-9-3`). L'orchestrateur n'est compté ni d'un côté ni de l'autre.
- Commande du dev M10 : 3 119 caractères au plus sur les vrais chemins (limite 8 000).
- Plafond de 30 $ : M9, M10, rejeux et juge sont dans le même cumul, contrôlé avant chaque essai, passe et jugement. Rien n'est réservé au juge.
- `P2.json` et `P3.json` sont inchangés.

Limites à garder pour la lecture :

- Haiku recevait dans R0 des pistes propres à la story (proxy, clés, reconnexion du flux) ; Helium n'en reçoit pas, protocole figé (« à l'aveugle, comme Neon en M8 »).
- R0 n'a fait une deuxième passe que dans trois essais sur six. Les trois autres se sont arrêtés après une passe qui avait commité un correctif : la règle figée de M9 peut donc y payer une passe de plus.
- Le relecteur de R0 était un sous-agent, celui de M9 est une session à part : le contexte de départ, donc une partie du coût, peut différer.

### Passe 2 (2026-12-25, SHA revu 1a80290, CI absente)

Limitée à `bf3cbe2..1a80290`. Branche à jour de `origin/master`, toujours sans PR. Complexité : 0 constat. Aucun Important, aucun code modifié.

- **Nit** | low | relecteur | `banc_p4.py`, `important()` : « Important : 0 » recopié avec ses guillemets, en titre (`##`), en liste numérotée, ou suivi d'une ligne `---` ou `~~~`, est jugé illisible. La passe suivante part alors, à 3 $ au plus, et c'est noté dans `notes`. **Reporté** : règle figée respectée, dépense bornée ; à regarder dans `notes` après le premier essai M9.

Vérifié sans défaut :

- `POINTS_DEV` : les six textes sont mot pour mot dans la première consigne du relecteur de R0. Le fond vient du rapport du dev ; seules les deux questions entre parenthèses (`usine-6-12` e1, `frugal-9-3` e3) sont de l'orchestrateur, sans reprise de l'avis de Haiku ni de la revue. Aucun SHA. Les fichiers et symboles cités du code existent au SHA du dev.
- « Important : N » : gras, puce, citation, code en ligne, bloc de code à accents graves, espaces insécables et fins de ligne Windows sont lus.
- Essai coupé : coûts mesurés, plus la passe en vol à 3 $ ; un appel non mesuré est compté à son plafond.
- Spec du dev : au SHA du dev, chacun des six R0 ajoute un seul Markdown, sa spec. Celle d'`usine-6-12` e1 est donc cachée à Helium et citée à Opus.
