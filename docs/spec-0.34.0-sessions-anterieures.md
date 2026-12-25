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
