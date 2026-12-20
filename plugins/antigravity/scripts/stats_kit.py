"""Statistiques partagées des scripts du kit (bibliothèque standard seulement, Python 3.10).

API stable (utilisée par ``mesurer_couts.py`` et la story 2.3) :

``intervalle_mediane(valeurs, niveau=0.95, tirages=2000, graine=0) -> tuple[float, float] | None``
    Intervalle de confiance de la médiane par bootstrap percentile : `tirages` rééchantillons avec
    remise (taille n), médiane de chacun, puis les quantiles ``(1 - niveau) / 2`` et
    ``1 - (1 - niveau) / 2`` des médianes triées. Déterministe : le générateur est
    ``random.Random(graine)``, jamais l'état global. Rend ``None`` sous ``N_MIN_INTERVALLE`` (10)
    valeurs : le bootstrap de la médiane ne rééchantillonne alors que quelques valeurs observées
    et sous-couvre. Les valeurs ``None`` ne sont pas filtrées : passer des nombres.
"""

from __future__ import annotations

import random
import statistics

N_MIN_INTERVALLE = 10


def intervalle_mediane(
    valeurs, niveau: float = 0.95, tirages: int = 2000, graine: int = 0
) -> tuple[float, float] | None:
    valeurs = list(valeurs)
    n = len(valeurs)
    if n < N_MIN_INTERVALLE:
        return None
    if not 0 < niveau < 1:
        raise ValueError("niveau doit être strictement entre 0 et 1")
    if tirages < 1:
        raise ValueError("tirages doit être positif")
    rng = random.Random(graine)
    medianes = sorted(statistics.median(rng.choices(valeurs, k=n)) for _ in range(tirages))
    marge = (1 - niveau) / 2
    bas = medianes[int(marge * tirages)]
    haut = medianes[min(tirages - 1, int((1 - marge) * tirages))]
    return (bas, haut)
