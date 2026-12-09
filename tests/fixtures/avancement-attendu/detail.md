# projet : avancement du run au 2026-10-18 20:30

**███░░░░░░░ 25 %** · 13 / 62 stories terminées (4 en cours, 45 à faire)

**Fin estimée : 2026-10-19 06:19** (entre 2026-10-19 03:28 et 2026-10-19 09:10)

**Météo : 🟢 dans les temps**

Hors estimation : étapes humaines, limites d'usage, reprises en cas d'échec, pauses.

## Ce qu'il faut savoir

- 13 stories sur 62 sont livrées ; terminé : epic 1 (Installer, lancer et diagnostiquer…).
- 4 stories avancent en ce moment : 2.6, 3.1, 9.1 en relecture, 2.4 en développement.
- Points d'attention : 7.2 retenue par report du journal; prête mais pas lancée : 6.6.
- Attendu d'Anaël : décision à prendre : ajouter httpx==0.28.1 à la table Stack du spine et au test de cohérence AD-16
  ; diagnostic_seen à ajouter à…; vérification sur poste réel pour 1.6, 1.7; étapes humaines à venir pour 6.7, 9.5.
- L'heure de fin est approximative : la plupart des lignes du journal n'ont pas d'heure (ajouter AAAA-MM-JJ HH:MM à
  chaque ligne l'affine).

## Par epic

| Epic | Nom | Avancement | ✅ | 🔄 | ⏳ | |
|---|---|---|---|---|---|---|
| 1 | Installer, lancer et diagnostiquer… | ██████████ 100 % | 7 | 0 | 0 | ✅ |
| 2 | Taper du vrai git dans un bac à sable… | █████░░░░░ 46 % | 4 | 2 | 5 | 🔄 |
| 3 | Collaborer dans un GitHub simulé | ██░░░░░░░░ 15 % | 0 | 1 | 4 | 🔄 |
| 4 | Suivre un scénario guidé avec quiz… | ░░░░░░░░░░ 0 % | 0 | 0 | 7 | ⏳ |
| 5 | Comprendre ce que l'agent a fait… | ░░░░░░░░░░ 0 % | 0 | 0 | 8 | ⏳ |
| 6 | Parcourir le socle git complet dans… | ░░░░░░░░░░ 0 % | 0 | 0 | 7 | ⏳ |
| 7 | Voir le poste local et le pipeline… | ██░░░░░░░░ 17 % | 1 | 0 | 5 | 🔄 |
| 8 | Voir les barrières de sécurité et de… | ██░░░░░░░░ 17 % | 1 | 0 | 5 | 🔄 |
| 9 | Se situer dans la chaîne et en parler… | ██░░░░░░░░ 15 % | 0 | 1 | 4 | 🔄 |

✅ terminé · 🧪 en relecture · 🔍 second avis · 🛠️ développement · 🔄 en cours · ⏳ à faire · ⛔ bloqué · 👤 attente
humaine · ✂️ coupée · ★ story pivot

Météo : 🔴 si une story est bloquée ou si une attente humaine est sur le chemin critique ; 🟡 si un contrôle
automatique est rouge, si une story est reprise ou si le suivi est incomplet ; sinon 🟢.

## Détails de l'estimation

**13 terminées, 4 en cours, 45 à faire sur 62 stories (25 %).** Créneaux de développement : 1/3 occupés (les stories en second-avis ou en review n'en occupent pas).

Hors périmètre : epics 10, 11, 12.

Barème d'un en-cours (dernière étape journalisée) : dev lancé -> dev en cours 30 % ; dev fini -> second-avis en cours 60 % ; second-avis fini -> review en cours 75 % ; review finie -> fusion en cours 90 % ; PR ouverte -> fusion en attente 93 % ; fusion faite -> CI de main 95 % ; CI rouge -> correctif CI 85 %.

### Par vague

| Vague | Stories | Avancement |
|---|---|---|
| V0 | 1.1★ ✓ | 100 % |
| V1 | 1.2 ✓ · 1.4 ✓ | 100 % |
| V2 | 1.3 ✓ · 2.1★ ✓ · 1.6 ✓ | 100 % |
| V3 | 1.5 ✓ · 2.2★ ✓ · 1.7 ✓ | 100 % |
| V4 | 2.3 ✓ · 2.6★ ▶75% · 2.11 ✓ | 92 % |
| V5 | 2.4 ▶30% · 2.7 · · 3.1★ ▶75% | 35 % |
| V6 | 2.5 · · 3.2 · · 4.1 · | 0 % |
| V7 | 2.8 · · 3.3 · · 4.2 · | 0 % |
| V8 | 2.9 · · 3.4 · · 4.3★ · | 0 % |
| V9 | 2.10 · · 3.5 · · 4.4 · | 0 % |
| V10 | 4.5 · · 5.1 · | 0 % |
| V11 | 4.6 · · 5.2 · | 0 % |
| V12 | 4.7 · · 5.3 · | 0 % |
| V13 | 5.4 · · 6.1 · | 0 % |
| V14 | 5.5 · · 6.4 · · 6.6 · | 0 % |
| V15 | 5.6 · · 6.2 · · 6.5 · | 0 % |
| V16 | 5.7 · · 6.3 · | 0 % |
| V17 | 5.8 · | 0 % |
| V18 | 6.7 · | 0 % |
| W1 | 7.1★ ✓ · 8.2 ✓ · 9.1 ▶75% | 92 % |
| W2 | 7.2 · (retenue) · 7.4★ · · 9.4 · | 0 % |
| W3 | 7.3 · · 7.5 · · 9.2 · | 0 % |
| W4 | 7.6 · · 8.1 · · 9.3 · | 0 % |
| W5 | 8.3 · | 0 % |
| W6 | 8.4 · · 8.5 · | 0 % |
| W7 | 8.6 · | 0 % |
| W8 | 9.5 · | 0 % |

✓ terminée · ▶n % en cours · · à faire · ★ pivot

### En cours

- 2.6 (V4) : review en cours, ~75 %, lancée 2026-10-18 19:04
- 2.4 (V5) : dev en cours, ~30 %, lancée 2026-10-18 19:50
- 3.1 (V5) : review en cours, ~75 %, lancée 2026-10-18 19:11
- 9.1 (W1) : review en cours, ~75 %, lancée 2026-10-18 19:50

### Rythme

- 13 stories fusionnées ; 11 dans les 3 dernières heures (3.7 par heure) ;
- durée « dev lancé -> fusion » : médiane 27 min, 75e centile 40 min (13 stories mesurées).

### Calcul de la fin

- **Centrale : 2026-10-19 06:19** ; optimiste 2026-10-19 03:28, pessimiste 2026-10-19 09:10.
- Reste 49 stories (~46.5 en équivalent story) ; contrainte dominante : débit.
- Débit à 3 en parallèle : 6 h 58 à 12 h 40.
- Chemin critique (9.2 stories) : 2.6 -> 4.1 -> 4.2 -> 5.2 -> 5.3 -> 5.5 -> 5.6 -> 5.7 -> 5.8 -> 6.7 : 4 h 10 à 6 h 07.
- Non compté : étapes humaines (stories `mixte`/`humaine`, vérifications sur poste réel, accord pour couper une story), limites d'usage, ressources à activer (Ollama, GPU), CI rouges et reprises Opus, pauses.

### Alertes

- Bloquées : aucune.
- En attente humaine : aucune ; étapes humaines à venir (mixtes) : 6.7, 9.5.
- Éligibles non lancées (dépendances terminées) : 6.6 -> créneau libre.
- Retenues par le journal (report) : 7.2.
- Terminées mais avec une vérification humaine citée au journal : 1.6, 1.7.
- Décisions pour Anaël notées au journal (1, résolues ou non ?) : ajouter httpx==0.28.1 à la table Stack du spine et au test de cohérence AD-16 ; diagnostic.

Heures du journal : 7 explicites, 30 reprises de git, 44 interpolées, 0 sur date de fichier : durées approximatives.
