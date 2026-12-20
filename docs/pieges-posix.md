# Pièges POSIX et vérification sous WSL

À lire par `dev-story` avant de pousser, quand la story touche des chemins, un venv, des sous-processus, des fichiers projetés en mémoire (mmap) ou des comparaisons de flottants, et que la CI tourne aussi sous Linux ou macOS.

## Pièges

- Un `.venv/bin/python` POSIX peut être un lien vers l'interpréteur de base : `resolve()` perd le venv.
- `realpath` de macOS réécrit `/home`, `/tmp` ou `/var` (`/System/Volumes/Data/…`, `/private/…`) : comparer des chemins résolus des deux côtés.
- Sous Linux, remplacer un fichier encore projeté en mémoire laisse l'ancien contenu visible à qui le tient : fermer ou recharger d'abord.
- Deux formes de matmul ne donnent pas les mêmes bits (BLAS) : calculer la référence avec la même forme, ou écrire une tolérance dans la spec.

## Vérification sous WSL

Si WSL a une distribution (`wsl -l -q` en liste une), lancer les tests ciblés sous WSL avant le push, dans un clone à part côté Linux :

```
wsl -- git clone /mnt/c/<chemin du worktree> ~/posix-check && cd ~/posix-check && uv run pytest <tests>
```

Jamais sur le worktree Windows : `uv` y réécrirait le `.venv`. Sans WSL, le signaler dans le rapport.
