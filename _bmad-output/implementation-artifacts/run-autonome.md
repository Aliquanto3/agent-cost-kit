# Run autonome — banc cross-harnais, nuit du 2026-12-25

Fichier d'état de l'orchestrateur, à relire en premier après une compaction ou un `/clear`. Règles génériques : `modeles/run-autonome.md` ; limites du PC : `claude-config/runs/limites-poste.md` (priment).

## Périmètre

Accords d'Anaël : « Tu peux tout lancer » (2026-12-24), plafond de la phase 2 porté à 58 $ (2026-12-25), run de nuit demandé (2026-12-25).

| Périmètre | Contenu |
|---|---|
| Dans le run | 3 contre-revues P2, dépouillement P2, jugement R0, chaînes M7, M8 si la règle le permet, résultats et PR en brouillon |
| Hors run | fusions, release, mise à jour du plugin du poste, pistes de la session Antigravity (`agent-cost-kit-wt-agy`, `_hors-depot/banc-agy-pistes`) |

## Règles propres au run

- Plafonds : P2 58 $, P3 40 $ en équivalent API (28 $ de chaînes). Au plafond : arrêt de l'étape, notification, jamais de relèvement seul. Seul DeepSeek est facturé ; jamais de crédits Google (`useG1Credits: false`).
- Pool non paginé : seuil porté à 5 Go par Anaël pour cette nuit seulement (`BANC_P2_SEUIL_POOL_GO=5` devant chaque commande du banc ; 2,57 Go au départ). Relevé avant chaque lancement ; pas de relèvement au-delà.
- Quota : Claude par `~/.claude/cost-kit/quota.json` ou l'outil d'usage de l'app ; Gemini : arrêt sous 15 % restant sur 5 h, reprise après la remise.
- Pendant `run` de P3 : aucun commit ni écriture dans `agent-cost-kit-wt-p3` (le pilote y verrait une écriture hors clone). M8 se code dans un autre worktree.
- `prep`, `run` et `contre-revues` de P3 ne tournent jamais ensemble.
- Premier jugement DeepSeek seul, avec contrôle du modèle réel, d'un coût non nul et de l'isolement, avant les autres.
- Jamais `bancs/verite-terrain.json` dans une entrée testée.
- Une chaîne en échec technique est rejouée une fois ; un second échec est consigné tel quel.
- Règles de lecture figées (`docs/spec-banc-neon.md`) : aucune modifiée après lecture des résultats. Question de méthode : `decisions-a-confirmer.md`.
- Aucune fusion ; les PR restent ouvertes.

## Vagues

| Vague | Étapes | Après | Où |
|---|---|---|---|
| V0 | 1.1 (3 contre-revues P2) · 1.2 (clôture de la revue du lanceur P3) | — | wt-neon ; wt-p3 |
| V1 | 1.3 (DeepSeek juge les 6 R0) · 1.4 (dépouillement P2) | 1.3 ← 1.2 ; 1.4 ← 1.1 | wt-p3 ; wt-neon |
| V2 | 1.5 (6 chaînes M7, 2 à la fois) · 1.6 (code de M8, si Q(R0) cumulé ≥ 3) | 1.5 ← 1.3 ; 1.6 ← 1.3 | wt-p3 ; worktree neuf |
| V3 | 1.7 (jugement de M7) · 1.8 (M8 joué puis jugé) | 1.7 ← 1.5 ; 1.8 ← 1.6, 1.7 | wt-p3 |
| V4 | 1.9 (résultats, PR en brouillon, récapitulatif) | 1.9 ← 1.4, 1.7, 1.8 | wt-neon |

## Brief

- **Intention courante** : V2 reprise après redémarrage, M7 en vol et revue de M8 ; ne rien écrire dans wt-p3 tant que run tourne.
- **Commandes** : B=bancs/phase2-0.34.0 ; `uv run --no-project python $B/banc_p2.py contre-revues|run $B/plans/P2.json|P3.json`, `PYTHONIOENCODING=utf-8`.
- **Pièges** : `agy` sans permission rend code 0 et une réponse vide ; `python` nu bloque.

## Journal

- 2026-12-25 00:35 · 1.2 · CI · verte sur dc56b26, passe 2 en cours de clôture (4 Important corrigés) · dc56b26
- 2026-12-25 00:35 · 1.1 · dev · plafond porté à 58 $, tests ciblés en cours · —
- 2026-12-25 00:37 · run · décision · Anaël porte le seuil du pool à 5 Go pour cette nuit · —
- 2026-12-25 00:39 · 1.2 · review · passe 2 finie, 5 Important corrigés ; passe 3 lancée sur les seuls correctifs · 55fcdee
- 2026-12-25 00:39 · 1.3 · dev · premier jugement DeepSeek lancé (P2/R0/usine-6-12/e1) · —
- 2026-12-25 00:50 · 1.3 · dev · premier jugement valide (deepseek-v4-1-flash-1017, 0,1568 $, isolement faux, 625 s) ; 5 autres lancés · —
- 2026-12-25 00:50 · 1.1 · dev · P2/R1/frugal-9-3/e1 faite (0,83 $), 2 restantes en cours ; pool 2,76 Go · —
- 2026-12-25 00:51 · 1.2 · clôture · passe 3 finie, 1 Important corrigé ; CI de ce SHA à lire avant M7 · 8977513
- 2026-12-25 01:00 · 1.1 · clôture · 18 contre-revues sur 18, 14,40 $ · —
- 2026-12-25 01:00 · 1.4 · clôture · Q R0 7+3, M1 8+3, R1 12+6 ; M1 ne gagne pas · d384352
- 2026-12-25 01:40 · 1.3 · clôture · 6 jugements R0, 1,03 $, sans incident ; premier compte Q(R0) = 6 (usine-6-12) + 4 (frugal-9-3), avant ajout des reports de ## Revue ; seuil de 3 atteint, M8 autorisé · 71bc69f
- 2026-12-25 01:40 · 1.5 · dev · 6 chaînes M7 lancées, 2 à la fois (_hors-depot/run-neon/m7.log), pool 2,89 Go, Gemini 91 % (5 h) · 71bc69f
- 2026-12-25 01:40 · 1.6 · dev · lancé (dev-story Sonnet, agent-cost-kit-wt-m8, feat/banc-m8) · 71bc69f
- 2026-12-25 09:08 · 1.6 · dev · fini, 77 tests ciblés verts, PR 151 · ac9afcc
- 2026-12-25 09:08 · 1.6 · second-avis · 2 high, 2 medium, 3 low · ac9afcc
- 2026-12-25 09:08 · 1.6 · CI · verte sur ac9afcc ; reviewer Opus lancé (passe 1) · ac9afcc
- 2026-12-25 09:08 · run · blocked · PC en veille moderne malgré la demande de rester éveillé : dernier signe d'activité 02:02, réveil au bouton 09:06 ; environ 7 h perdues, M7 usine-6-12 e1 et e3 reprises en vol, durées de ces deux essais inutilisables ; pool 3,04 Go · —
- 2026-12-25 09:08 · run · décision · seuil du pool à 5 Go accordé « pour cette nuit » : prolongation demandée à Anaël · —
- 2026-12-25 09:10 · run · décision · Anaël veut redémarrer le PC pour libérer la mémoire : pause propre. Les 2 chaînes M7 en vol finissent, les 4 autres ne partent pas (45 dossiers vides `_hors-depot/_pause-run-p3-*` déclenchent la garde « commande trop longue », code 3). À LA REPRISE : supprimer ces dossiers vides, pool relevé, seuil normal de 3 Go, relancer la même commande `run` (elle reprend les 4 essais restants) · —
- 2026-12-25 09:13 · 1.6 · review · passe 1 en pause, 4 constats corrigés, reste : tests à ajouter et suites entières, essai à blanc sur R0 réels, spec et README, CI (liste dans le message du commit) ; ne pas lancer m8 avant · 2f77c5f
- 2026-12-25 09:28 · 1.5 · dev · e1 4,34 $ et e3 5,41 $ (usine-6-12) finis sans incident ; coupés par 7 h de veille, coût peut-être gonflé par le cache expiré, à vérifier ; 4 essais restants. Dossiers _pause-run-p3-* supprimés. Aucun processus du banc actif, pool 3,07 Go : prêt pour le redémarrage. Reprise : pool relevé, seuil normal 3 Go, même commande run · 1e33f8f
- 2026-12-25 09:35 · run · décision · PC redémarré à 09:33, pool 0,65 Go, seuil normal de 3 Go rétabli ; Gemini 98 % (5 h), Claude 2 % de la semaine · —
- 2026-12-25 09:35 · 1.5 · dev · 4 essais M7 restants lancés, 2 à la fois (m7-suite.log) · —
- 2026-12-25 09:35 · 1.6 · review · passe 1 reprise · 2f77c5f
- 2026-12-25 09:39 · run · décision · veille : à la demande d'Anaël, `_hors-depot/run-neon/eveil.py` garde le PC et l'écran éveillés (36 h au plus, arrêt par `eveil.stop`), et la veille sur secteur est à « Jamais ». À LA FIN DU RUN : créer eveil.stop, puis `powercfg /change standby-timeout-ac 10` · —
- 2026-12-25 09:39 · run · décision · banc Helium demandé pour après P3 ; fiche `docs/spec-banc-helium.md` (feat/banc-neon), devis provisoire 21 à 30 $, à recalculer puis à faire valider · —
- 2026-12-25 10:17 · 1.6 · review · passe 1 finie, 2 high et 2 medium corrigés, CI verte ; passe 2 lancée sur les seuls correctifs · f38a228
- 2026-12-25 10:23 · 1.6 · clôture · passe 2 propre (0 Important), M8 prêt à jouer après M7 · 1199780
- 2026-12-25 11:05 · 1.5 · clôture · 6 chaînes M7, 27,05 $, sans incident ; moyenne usine-6-12 4,49 $ (brut), frugal-9-3 4,53 $, contre 2,62 et 3,81 $ en R0 · —
- 2026-12-25 11:05 · 1.7 · dev · jugement de M7 lancé (juge-m7.log) ; budget : 28,08 $ engagés sur 40, M8 ne tiendra pas en entier · —
- 2026-12-25 12:14 · 1.7 · incident · jugement M7 frugal-9-3/e1 invalidé (le juge a listé clones-juge, qui ne contenait que son clone, sans fuite) ; rejoué, puis M8 usine-6-12/e1 enchaîné (juge-m7-rejoue.log, m8-premier.log) · —
- 2026-12-25 12:43 · 1.8 · clôture · M8 usine-6-12/e1 : 1,77 $ (Neon 0,96, Opus 0,82), 1 medium et 3 low de Neon, tous confirmés et corrigés par Opus, oracles verts ; code 1 = rapport d'Opus court, sans effet · a1543b3 (clone)
- 2026-12-25 12:43 · 1.8 · dev · M8 suivants lancés sous 40 $ (m8-suite.log) ; environ 31 $ engagés · —
- 2026-12-25 13:12 · 1.8 · incident · veille du PC de 12:55 à 13:10 (batterie vide, débranché depuis 11:48), pendant la suite de tests lancée par Neon sur M8 usine-6-12/e2 ; reprise sans perte, Neon code 0, durée gonflée de 15 min, coût à vérifier · —
- 2026-12-25 13:12 · 1.8 · décision · Anaël relève le plafond de P3 de 40 à 50 $ ; patch testé, à appliquer dans wt-m8 à l'arrêt de la série en cours · —
- 2026-12-25 14:19 · 1.8 · clôture · M8 usine-6-12 e2 1,66 $, e3 1,78 $, frugal-9-3 e1 2,08 $, oracles verts, aucun incident (note : Opus a listé ../../*/.venv, sans lire d'autre essai) ; arrêt normal à 40 $ · —
- 2026-12-25 14:19 · 1.8 · dev · plafond 50 $ appliqué et poussé, M8 frugal-9-3 e2/e3 puis 6 jugements enchaînés (m8-fin.log, juge-m8.log) · 2c5eb72
- 2026-12-25 15:03 · 1.10 · décision · Anaël demande d'enchaîner Helium après P3 ; protocole figé avant dépouillement (109d6fe), plafond 30 $ (haut du devis annoncé) ; pilote P4 en développement (agent-cost-kit-wt-p4) · 109d6fe
- 2026-12-25 15:03 · 1.10 · note · Antigravity, piste 3 finie (feat/banc-agy-pistes 046b224, non poussée) ; son R-AGY attend la fin de P3 ET de Helium, quota Gemini partagé · —
- 2026-12-25 16:16 · 1.8 · clôture · 6 M8 joués, 10,87 $, aucun incident ; jugements en cours · —
- 2026-12-25 16:16 · 1.10 · clôture · pilote P4 : second avis, 2 passes de revue (2 Important corrigés, puis 0), PR 152 brouillon ; prep puis M9 usine-6-12/e1 seul (p4-prep.log, m9-premier.log) · 791dcef
- 2026-12-25 16:25 · 1.9 · clôture · P3 dépouillée en aveugle : M7 perd sur le coût, M8 au seuil mais non confirmé par le code ; 41,12 $ sur 50 ; PR de résultats en brouillon · 1c91c98
- 2026-12-25 16:39 · 1.10 · clôture · M9 usine-6-12/e1 : 1,69 $ (Helium 0,23, Opus 1,03 + 0,44, 2 passes), oracles verts, sans incident ; 5 M9 suivants lancés (m9-suite.log) · 706bf18
- 2026-12-25 16:39 · 1.10 · incident · CI Linux de la PR 152 : coût des passes faux dans 3 tests simulés ; correctif à part (fix/p4-linux), le banc réel n'est pas touché à première vue · —
- 2026-12-25 22:33 · P4 · dev · 6 M9 joués et jugés sans incident (9,28 $ + 0,89 $ de juge) ; part rejouée à 93 % et 97 % de R0 : pas de gain de coût ; juge des M9 passé avant M10 (PC sur batterie) · —
- 2026-12-25 22:33 · run · décision · Anaël porte le seuil du pool à 5 Go pour ce soir (BANC_P2_SEUIL_POOL_GO=5, pool à 3,04 Go) ; M10 usine-6-12 e1 lancé · —
- 2026-12-25 22:34 · run · décision · Anaël rend permanent le seuil du pool à 5 Go : défaut changé dans banc_p2.py (PR 154) ; variable d'environnement jusqu'à son intégration · —
- 2026-12-25 23:02 · P4 · dev · M10 usine-6-12 e1 fini (coût=3.112) ; Anaël éteint le PC, rien d'autre lancé. À LA REPRISE : eveil.py 36, M10 e2 et e3 (BANC_P2_SEUIL_POOL_GO=5), juge des 3 M10, dépouillement aveugle · —
- 2026-12-26 09:14 · P4 · clôture · P4 dépouillée en aveugle : ni M9 (13 défauts contre 11, coût 93 et 97 %) ni M10 (7 contre 6, coût 99 %) dans la grille ; 18,35 $ sur 30 ; résultats dans la PR 153 ; PR 154 et feat/banc-m8 intégrées dans feat/banc-p4, tests verts ; veille du PC rétablie à 10 min · —
- 2026-12-26 10:02 · P5 · revue · pilote relu, 3 Important corrigés (3bce4d4, PR 155) ; feu vert d'Anaël, plafond 18 $ ; redémarrage du PC avant le lancement. À LA REPRISE : aligner la consigne de M11 sur celle de M12 (relecture complète + liste), passe 2 sur e93928e..HEAD, eveil.py, prep, pilotes M11 et M12 · 3bce4d4
