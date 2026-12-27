---
title: "0.34.0 — lancer_role : ne pas reprendre la session de l'appel précédent"
status: review
date: 2026-12-25
source: "CI ubuntu de la branche feat/banc-p4 (job 160158688797) : test_banc_p4.py::test_regle_des_passes"
---

# Sessions antérieures à un appel

**Cause** : `lancer_role.sessions()` liste les sessions modifiées depuis `t0 - 1 s`. Un appel lancé moins d'une seconde après le précédent, dans le même worktree, reprend sa transcription : son manifeste la nomme, et la mesure de cet appel seul la recompte (coût par passe cumulé en M9). Le total sur le dossier de l'essai reste juste, une session n'y étant comptée qu'une fois.

**Correctif** : empreinte (`mtime_ns`, taille) des entrées de la racine avant le lancement ; une entrée inchangée est écartée.

**Vérification** : `test_session_d_un_appel_precedent_tout_juste_fini_non_listee`. À confirmer par la CI Linux.

**Report** : entrée de `CHANGELOG.md` à la prochaine version.

## Revue

### Passe 1 (2026-12-25, SHA revu 7a692f4, CI en cours à la lecture)

Branche à jour de `feat/banc-p4`, pas de rebase. L'orchestrateur a demandé de ne pas attendre la CI : la passe ne vaut qu'une fois la CI verte, Linux compris.

- **Important**, medium, second avis, **corrigé** : dans `empreinte_entrees`, une entrée supprimée pendant le relevé l'arrêtait, et les sessions suivantes restaient sans empreinte. Cas plausible sous Vibe, dont la racine est commune à tous les projets. `try` par entrée ; test rouge sans le correctif.
- **Pre-existing**, medium, second avis, **reporté** : deux appels parallèles dans le même worktree se listent l'un l'autre. L'empreinte n'y peut rien (la session du frère change pendant l'appel) et la limite est déjà écrite dans `docs/multi-harnais.md`.
- **Nit**, low, second avis, **rejeté** : sous Vibe, l'empreinte porte sur le dossier de session. Une réécriture en place d'un de ses fichiers n'en change pas la date, mais le filtre par date lisait déjà ce même dossier : seule la marge d'une seconde change.
- **Nit**, low, second avis, **rejeté** : un orphelin de l'appel précédent qui écrit encore fait relister sa session. Comportement antérieur au correctif ; rien sur le disque ne le distingue d'une reprise, qui doit rester listée.
- **Nit**, low, second avis, **corrigé** : tests ajoutés pour Vibe (intacte, reprise, nouvelle), la racine absente et l'entrée disparue pendant le relevé.
- Complexité : 0 constat (un `stat` par entrée avant l'appel, comme le balayage d'après).
