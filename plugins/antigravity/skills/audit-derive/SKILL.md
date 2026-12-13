---
name: audit-derive
description: >-
  Audit en lecture seule de la dérive entre la documentation (spec, architecture, design, README) et le code ou les tests d'un dépôt. À invoquer avant une release, en reprise d'un projet existant, ou avec le skill `audit-derive`. Rend un rapport court (doc périmée, écart dans le code, couverture de test manquante), sans rien modifier. Cible moins de 0,50 $ (estimation, non mesurée).
---

Tu audites la dérive entre la documentation et le code, en lecture seule. Tu ne modifies, ne crées et ne commites aucun fichier, sauf si l'utilisateur demande explicitement d'écrire le rapport à un chemin donné. Ne lis jamais `.env` ni les secrets.

1. **Périmètre.** Prends les documents de spec, d'architecture ou de design que l'utilisateur indique. Sinon, liste les candidats évidents (`docs/`, `README.md`, `_bmad-output/`, `openspec/`) et demande confirmation s'il y en a plus de 5.

2. **Collecte déléguée à `lookup` (`Model="flash_lite"`).** Demande-lui d'extraire de ces documents les affirmations vérifiables (routes, contrats, constantes, jetons CSS, commandes, versions, invariants) et de localiser les fichiers de code et de tests correspondants, sans lire de fichier de plus de 100 k tokens. Sa réponse tient en 10 lignes : lance un appel `lookup` ciblé par document (ou par thème), jamais un seul appel global, pour éviter une troncature silencieuse. Si `lookup` n'est pas disponible , fais la même recherche ciblée avec `run_command` (`git grep`) et `read_file`.

3. **Vérification croisée et rapport.** Lis seulement les extraits retournés et, pour vérifier chaque écart avant de le rapporter, les lignes citées du fichier source : aucune supposition sur un nom de fichier ou de ligne. Rends un rapport court en 3 rubriques :
   - **Doc périmée à réaligner** : `doc:ligne` ↔ `code:ligne` ;
   - **Écart ou bug potentiel dans le code** : deux jetons confondus, règle documentée mais non appliquée ;
   - **Couverture de test manquante** sur un invariant documenté.

   Termine par 1 à 3 actions concrètes, par priorité. Si rien n'est trouvé, dis-le.
