# Coût des agents : projetA

Sortie réestimée à 2.2 caractères par token (réflexion masquée non comptée).

| Périmètre | Agents | Coût | Écriture | Lecture | Sortie | Expirations | Coût avec l'autre TTL |
|---|---|---|---|---|---|---|---|
| Sessions principales | 2 | 0.01 $ | 0% | 6% | 33% | 0 | 0.01 $ |
| Sous-agents | 3 | 0.03 $ | 4% | 20% | 18% | 0 | 0.03 $ |

## Arbres d'agents de plus d'un agent (racine de profondeur 1 et descendants)

| Arbres | Coût médian | Coût P90 | Appels médians | Pic médian | Part médiane de la racine | Expirations médianes |
|---|---|---|---|---|---|---|
| 1 | 0.03 $ | 0.03 $ | 3 | 22 k | 52% | 0 |

## Contexte du premier appel des sous-agents, par jour (médiane)

| Jour | Sous-agents | Premier contexte médian | Pic médian |
|---|---|---|---|
| 2026-10-01 | 2 | 16.8 k | 17 k |
| 2026-10-02 | 1 | 3.5 k | 4 k |

## Impact environnemental (ImpactIA, expérimental)

Estimation en fourchette min-max, mix électrique USA, méthode ImpactIA **expérimentale**, d'après la PR [EcoLogits #259](https://github.com/mlco2/ecologits/pull/259) non fusionnée (docs/impact-input-impactia.md), sur les données [EcoLogits](https://ecologits.ai/latest/methodology/llm_inference/) du 2026-10-14.

| Périmètre | Énergie | GWP (usage + fabrication) | Eau |
|---|---|---|---|
| Sessions principales | 1.0-2.1 Wh | 0.5-1.0 gCO2e | 0.0033-0.01 L |
| Sous-agents | 1.1-2.3 Wh | 0.5-1.2 gCO2e | 0.0036-0.01 L |
| Total | 2.1-4.4 Wh | 1.0-2.2 gCO2e | 0.01-0.02 L |

Médiane par arbre d'agents de plus d'un agent : 1.1-2.3 Wh, 0.5-1.2 gCO2e, 0.0036-0.01 L.

| Modèle | Part du GWP (moyenne min-max) | GWP |
|---|---|---|
| opus | 75% | 0.8-1.7 gCO2e |
| sonnet | 25% | 0.3-0.5 gCO2e |
| haiku | 1% | 0.0043-0.013 gCO2e |

Mises en garde :

- L'entrée compte par la durée de prefill (serveur, réseau, fabrication ; pas l'énergie GPU, que la PR ne modélise pas). Lecture du cache : 0 en borne basse (le KV cache n'est pas recalculé), prefill complet en borne haute ; la fourchette porte donc surtout cette incertitude. `--methode ecologits` : sortie seule, comme EcoLogits.
- La réflexion masquée n'est pas dans les tokens comptés : l'estimation est une borne basse.
- Les paramètres des modèles Anthropic ne sont pas publiés ; EcoLogits les estime et le signale (avertissement « architecture non publiée »), d'où la fourchette. Latence : formule de repli ML.ENERGY (pas de mesure).
- Mix électrique USA (USA : choix d'EcoLogits pour Anthropic) ; changez-le avec `--mix`. La fabrication du matériel est incluse dans le GWP, pas dans l'eau.
