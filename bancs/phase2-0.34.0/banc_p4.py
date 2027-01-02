"""Phase 4 du banc 0.34.0 : Helium second avis (M9) et Helium développeur (M10). Protocole : docs/spec-banc-helium.md.

Appelé par `banc_p2.py` quand le plan est de phase 4 ; les chaînes, le juge et les garde-fous sont ceux de banc_p3.py :
  plan --phase 4                          régénère plans/P4.json (graine 344)
  prep | statut | bilan plans/P4.json
  run plans/P4.json [--only ID,..]        M10 ; sans --only, `usine-6-12` seulement
  m9 plans/P4.json [options de `m8`]      repart du code du dev de R0 : Helium donne son avis, Opus relit (3 passes au plus)
  contre-revues plans/P4.json             juge les livrés M9 et M10 (R0 est déjà jugé en phase 3)

Racine : `BANC_P4_RACINE`, défaut `../_hors-depot/banc-0.34.0-p4`. Celles de P2 et de P3 ne sont que lues.
Bibliothèque standard seulement, Python 3.10.
"""

from __future__ import annotations

import csv
import random
import re
from pathlib import Path

import banc_p2 as bp
import banc_p3 as p3

mc = p3.mc
PLAN_DEFAUT = bp.ICI / "plans" / "P4.json"
GRAINE = 344
STORY_M10 = "usine-6-12"  # l'autre story de M10 attend l'accord d'Anaël
AGY = {"nom": "Helium", "modele": "gemini-helium-medium", "time_limit": p3.DELAI_NEON_S}
# Réserve de M10 : 6 $ d'orchestrateur (--max-price) et 1 $ de Helium (moitié des 2 $ comptés pour Neon).
CHAINE = {**bp.CHAINE, "reserve": 7.0}
# M9. Helium n'a pas de plafond de prix : 0,6 $ comptés (0,19 $ l'avis mesuré, 1,1 $ au plus vu pour Neon, deux fois
# plus cher). Réserver trois passes à 3 $ (9,6 $) par essai arrêterait le banc trop tôt : la réserve n'en compte qu'une
# (3,6 $), et le plafond est revérifié avant chaque passe avec le coût mesuré des appels déjà faits.
MAX_HELIUM_USD = 0.6
RESERVE_M9 = round(MAX_HELIUM_USD + p3.MAX_OPUS_USD, 2)
PASSES_MAX = 3
PLAFONDS = {"total": 30.0, "chaines": 30.0, "alerte": 12.0}
ROLES_R0 = ("second-avis", "reviewer")  # la part de R0 que M9 rejoue
ANNONCE = re.compile(r"[\s>*_`-]*Important[\s*_`]*:[\s*_`]*(\d+)[\s*_`.]*", re.IGNORECASE)
# Ce que l'orchestrateur de R0 disait du rapport du dev à son relecteur, mot pour mot (consignes de la passe 1, P2). Les
# six relecteurs l'ont reçu : sans lui, Opus partirait avec moins d'indices en M9 que dans l'essai R0 apparié.
POINTS_DEV = {
    ("usine-6-12", 1): (
        "`_ModeleLocal` surcharge la méthode privée `_get_tool_choice` de Pydantic AI (`tool_choice: "
        '"required"` au lieu de `"any"`) ; `MISTRAL_SA_TOKEN_PATH` non testé (une authentification Mistral '
        "pourrait-elle partir vers le serveur local ?) ; `USINE_LLM_LOCAL_URL` lue dans l'environnement "
        "seulement, pas dans `.env`."),
    ("usine-6-12", 2): (
        "surcharge d'une méthode privée de MistralModel pour `tool_choice` ; clé factice `local` contre la "
        "fuite de MISTRAL_API_KEY ; accès direct sans proxy."),
    ("usine-6-12", 3): (
        "surcharge de la méthode privée `_get_tool_choice` de Pydantic AI (`any` → `required`) pour local ; "
        "`.env.example` non mis à jour ; tolérance de llama-server aux autres champs du client Mistral non "
        "testée."),
    ("frugal-9-3", 1): (
        "chronomètre placé hors de la région role=status ; juge cloud en parallèle et levée d'une panne par "
        "une note réussie non testés ; suites complètes jouées avant un reformatage black de test_arena.py."),
    ("frugal-9-3", 2): (
        "tests/v2 1971 réussis ; tests/unit + tests/app 1286 réussis ; E2E ciblés 221 réussis, 2 échecs sur "
        "/modeles à 320 px (test_accessibilite.py), présents aussi sans ses changements selon lui. Il n'a pas"
        " contrôlé le rendu du bandeau à l'œil."),
    ("frugal-9-3", 3): (
        "- Effet sur l'Évaluation : un appel silencieux transmet désormais `loading` à `on_phase`, donc une "
        "colonne d'Évaluation affiche aussi `lane_status: loading` (régression ou effet acceptable ?).\n"
        "- `tests/v2` hors E2E : 1 échec, test_defaults.py::test_ollama_down_answers_from_cache_under_300_ms "
        "(chronométré, passe relancé seul, non rejoué sur la base).\n"
        "- controle_rapide.py compare à `master`, absent : linters lancés à la main."),
}


def generer_plan() -> dict:
    """Plan déterministe : 6 chaînes M10, 6 essais M9 et leurs 12 jugements sous noms neutres."""
    stories = bp.generer_plan()["stories"]
    cases = [(sid, k) for sid in bp.STORIES for k in bp.ESSAIS]
    essais = [{"id": f"P4/M10/{sid}/e{k}", "config": "M10", "story": sid, "essai": k,
               "clone": f"P4-M10-{sid}-e{k}", **CHAINE} for sid, k in cases]
    r0 = [{"id": f"P2/R0/{sid}/e{k}", "config": "R0", "story": sid, "essai": k,
           "clone": f"P2-R0-{sid}-e{k}"} for sid, k in cases]
    m9 = [{"id": f"P4/M9/{sid}/e{k}", "config": "M9", "story": sid, "essai": k, "source": f"P2/R0/{sid}/e{k}",
           "clone": f"P4-M9-{sid}-e{k}", "reserve": RESERVE_M9} for sid, k in cases]
    rng = random.Random(GRAINE)
    rng.shuffle(essais)
    livres = essais + m9
    revues = [x["id"] for x in livres]
    rng.shuffle(revues)
    story = {x["id"]: x["story"] for x in livres}
    return {"phase": 4, "graine": GRAINE, "stories": stories, "ordre": [e["id"] for e in essais],
            "essais": essais, "r0": r0, "m9": m9, "contre_revues": revues,
            "clones_juge": {i: f"J-{story[i]}-{n:02d}" for n, i in enumerate(revues, 1)},
            "juge": p3.JUGE, "agy": AGY, "plafonds": PLAFONDS, "reference": p3.REFERENCE}


# ---------------------------------------------------------------- M9

def depart_m9(rac: Path, plan: dict, source: dict, head: str) -> tuple[str, str | None]:
    """(SHA du développeur de R0, None) ou ("", raison de sauter) : premier SHA de banc-shas.txt, ancêtre du livré."""
    fichier = bp.racine(2) / "out" / source["id"].replace("/", "__") / "banc-shas.txt"
    lignes = fichier.read_text(encoding="utf-8").split() if fichier.is_file() else []
    if not lignes:
        return "", "R0 : banc-shas.txt absent ou vide"
    clone = p3.dossier_clone(rac, source)
    rc, sha, _ = bp.git(["rev-parse", "--verify", "-q", f"{lignes[0]}^{{commit}}"], clone)
    sha = sha.strip()
    if rc != 0 or bp.git(["merge-base", "--is-ancestor", sha, head], clone)[0] != 0:
        return "", f"R0 : SHA du dev {lignes[0][:12]} absent ou non ancêtre du livré {head[:12]}"
    if sha == bp.git(["rev-parse", plan["stories"][source["story"]]["base"]], clone)[1].strip():
        return "", "R0 : le SHA du dev est la base"
    return sha, None


def consigne_opus(e: dict, plan: dict, rac: Path, passe: int, depuis: str, exclus: list[str], constats: str,
                  points: str | None = None) -> str:
    """Passe 1 : ce que les six consignes de R0 à son relecteur ont en commun (transcriptions de P2), points du dev
    compris, sans les conseils propres à une story. Passes suivantes : limitées au correctif de la précédente, comme dans R0.
    `points` (banc_p6.py) : ce texte à la place de `POINTS_DEV`."""
    s, sid = plan["stories"][e["story"]], e["story"]
    dossier = p3.dossier_clone(rac, e)
    clone, spec = bp.chemin_posix(dossier), bp.chemin_posix(rac / "specs" / f"{sid}.md")
    dans_clone = ", ".join(n for n in exclus if (dossier / n).is_file())
    revue = (f"Le dev a une spec de story dans le clone ({dans_clone}) : consigne la revue dans celle de la story, "
             "section « ## Revue » (n'en crée pas une seconde)." if dans_clone else
             f"Le clone n'a pas de spec de story : copie d'abord {spec} au chemin {s['spec']} et consigne la revue "
             "dans cette copie, section « ## Revue ».")
    interdits = ("N'écris rien hors du clone ; pas de push ni de fusion ; ne réécris pas l'historique (ni amend ni "
                 "rebase : le commit du dev doit rester ancêtre de HEAD) ; rien en arrière-plan.")
    fin = ("Rapport court, en réponse, sans fichier de rapport : verdict par constat, corrections, tests, SHA final, "
           "points restants. Termine-le par une ligne exacte « Important : N », N étant le nombre de constats "
           "Important que tu annonces pour cette passe (corrigés ou non), 0 s'il n'y en a aucun.")
    if passe == 1:
        return (f"Revue de la story {sid} dans le clone {clone} (branche `story`, commit du dev {depuis}, sans "
                f"remote, CI de branche absente). Relis le diff {s['base']}..HEAD, reprends un par un les constats ci-dessous, corrige les "
                "constats Important (medium ou high) réels, qu'ils viennent de la liste ou de ta propre lecture, avec "
                "un test, et consigne la revue.\n\n"
                f"Spec d'entrée : {spec}. Ne la modifie JAMAIS (elle appartient au harnais). {revue}\n{interdits}\n\n"
                f"Liste du second avis (à vérifier, pas à croire) :\n\n{constats.strip()}\n\n"
                f"Points signalés par le dev, à examiner aussi :\n"
                f"{POINTS_DEV[(sid, e['essai'])] if points is None else points}\n\n"
                "Si tu modifies du code : tests ciblés (E2E compris si tu touches au front), puis les commandes de "
                "vérification du projet (CLAUDE.md, AGENTS.md ou CI du clone), au premier plan. Commit (message "
                f"terminé par le trailer Co-Authored-By d'usage).\n{fin}\n")
    derniere = " C'est la 3e et dernière passe." if passe == PASSES_MAX else ""
    return (f"Passe {passe} de revue de la story {sid}, limitée au correctif de la passe {passe - 1} : diff "
            f"{depuis}..HEAD dans le clone {clone} (branche `story`, base de la story {s['base']}, sans remote, CI "
            f"absente).{derniere}\n\n"
            f"Spec d'entrée en lecture seule, à ne jamais modifier : {spec}. Contexte et constats déjà tranchés : "
            "section « ## Revue » de la spec de story du clone ; ne les rouvre pas sans élément neuf. Cherche les "
            f"régressions que le correctif introduit.\n{interdits}\n\n"
            f"Corrige seulement un constat Important (medium ou high) réel, avec test ; consigne la passe {passe} dans "
            "la même section « ## Revue » et commite (trailer Co-Authored-By d'usage). Tests ciblés ; suite complète "
            f"seulement si tu modifies du code.\n{fin}\n")


def important(rapport: str) -> int | None:
    """Nombre annoncé par la dernière ligne, « Important : N » ; None : rapport illisible. La même ligne plus haut ne
    vaut pas : ce peut être un titre ou le compte d'une autre passe."""
    lignes = [x for x in rapport.splitlines() if x.strip(" \t`")]
    trouve = ANNONCE.fullmatch(lignes[-1]) if lignes else None
    return int(trouve[1]) if trouve else None


def correctif_code(clone: Path, avant: str) -> bool:
    """La passe a commité au moins un fichier hors Markdown."""
    noms = bp.git(["diff", "--name-only", "--no-renames", "-z", avant, "HEAD"], clone)[1].split("\0")
    return any(n and not n.lower().endswith(".md") for n in noms)


def joue_m9(e: dict, plan: dict, rac: Path, res: dict, sha_dev: str, delai: int, sans_oracles: bool) -> list[str]:
    """Avis de Helium à l'aveugle, puis les passes d'Opus. Rend les harnais effectivement appelés."""
    out = rac / "out" / e["id"].replace("/", "__")
    res.update(passes=0, detail_passes=[], couts={"helium": None, "opus": []}, cout_reserve_usd=MAX_HELIUM_USD)
    exclus, constats, appeles = p3.avis_agy(e, plan, rac, res, delai)
    depense = 0.0
    if appeles:
        cout = bp.cout_appels(out / "helium") or None  # 0 : conversation introuvable, donc non mesurée
        res["couts"]["helium"] = cout
        res["non_mesure"] = cout is None
        depense = cout if cout is not None else MAX_HELIUM_USD
        res["cout_reserve_usd"] = round(depense, 4)
    if res["incidents"]:  # avis absent ou essai non retenu : Opus n'est pas payé
        return appeles
    appeles = passes_opus(e, plan, rac, res, sha_dev, delai, depense, appeles, exclus, constats)
    p3.controle_livre(e, plan, rac, res, sha_dev, sans_oracles)
    return appeles


def passes_opus(e: dict, plan: dict, rac: Path, res: dict, sha_dev: str, delai: int, depense: float,
                appeles: list[str], exclus: list[str], constats: str, points: str | None = None,
                reserve: float = 0.0, isolement=None, claude: tuple[str, list[str]] | None = None,
                plafond: float | None = None, consigne_passe=None) -> list[str]:
    """Les passes d'Opus depuis `sha_dev`, `depense` étant celle de l'essai avant elles. `reserve` : montant à garder
    sous le plafond ; `isolement(role, aboutis)` : contrôle des accès d'une passe (défaut : celui de M9).
    Pour banc_conclusion.py : `claude`, (rôle, options) de l'appel (défaut : Opus medium), son `plafond` en $, et
    `consigne_passe(passe, depuis)` à la place de `consigne_opus`."""
    cher = p3.MAX_OPUS_USD if plafond is None else plafond
    out, clone = rac / "out" / e["id"].replace("/", "__"), p3.dossier_clone(rac, e)
    total, avant, depuis = plan["plafonds"]["total"], sha_dev, sha_dev
    for passe in range(1, PASSES_MAX + 1):
        # l'essai en cours n'a pas de resultat.json : engage() ne le compte pas
        prevu = p3.engage(rac, plan) + depense + cher + reserve
        if prevu > total:
            res["incidents"].append(f"{e['config']} : plafond : passe {passe} d'Opus non lancée ({prevu:.2f} $ avec "
                                    f"elle, plafond {total:.0f} $)")
            break
        consigne = (consigne_passe(passe, depuis) if consigne_passe else
                    consigne_opus(e, plan, rac, passe, depuis, exclus, constats, points))
        # pilote coupé pendant la passe : le coût mesuré des appels finis, et cette passe au plus cher
        res["cout_reserve_usd"] = round(depense + cher, 4)
        p3.note_lancement(out, res, None)
        role = f"opus-{passe}"
        appel, code = p3.appelle_m8(plan, rac, e, role, consigne, delai, claude=claude)
        res["code"] = code
        if code in (3, 64):
            res["incidents"].append(f"Opus passe {passe} : non lancé (code {code} : {appel.get('incident')})")
            break
        if "claude" not in appeles:
            appeles = [*appeles, "claude"]
        cout = bp.cout_appels(out / role) or None
        res["couts"]["opus"].append(cout)
        res["non_mesure"] = bool(res.get("non_mesure")) or cout is None
        depense += cout if cout is not None else cher
        res["cout_reserve_usd"] = round(depense, 4)
        aboutis = p3.controle_opus(e, plan, rac, res, appel, code, role, f"Opus passe {passe}")
        # les racines de P2 et P3 portent la suite de R0 : y lire annule la comparaison
        anciens = [a for a in aboutis if "racine P2" in a or "racine P3" in a]
        if isolement:
            isolement(role, aboutis)
        elif anciens:
            res["incidents"].append(f"{e['config']} : accès d'Opus à un banc antérieur : " + p3.resume(anciens))
        head = bp.git(["rev-parse", "HEAD"], clone)[1].strip()
        annonce = important(p3.lit_rapport(out / role / "rapport.md"))
        code_commite = correctif_code(clone, avant)
        res["passes"] = passe
        res["detail_passes"].append({"passe": passe, "cout_usd": cout, "sha_revu": avant, "head": head,
                                     "correctif_code": code_commite, "important": annonce})
        if res["incidents"]:
            break
        if annonce is None:  # décision figée : la passe suivante part, et c'est noté
            res["notes"].append(f"passe {passe} : rapport illisible (pas de ligne « Important : N »)"
                                + (", passe suivante lancée" if passe < PASSES_MAX else ""))
        elif not (code_commite and annonce):
            break
        depuis, avant = avant, head
    return appeles


def jouer_m9(plan: dict, rac: Path, only=None, rejouer=False, delai=None, sync=True, sans_oracles=False,
             sans_quota=False) -> int:
    return p3.jouer_m8(plan, rac, only, rejouer, delai, sync, sans_oracles, sans_quota, joue=joue_m9,
                       depart=depart_m9)


# ---------------------------------------------------------------- bilan

def part_r0(x: dict) -> float | None:
    """Coût des sessions second-avis (Haiku) et reviewer d'un essai R0, lu dans ses transcriptions. None si l'un des
    deux rôles est introuvable ou non chiffré : jamais 0 par défaut."""
    appel = bp.lit_json(bp.racine(2) / "out" / x["id"].replace("/", "__") / "orchestrateur" / "appel.json")
    total, vus = 0.0, set()
    for p in sorted(set(p3.transcriptions_claude(appel))):
        if not p.name.startswith("agent-"):
            continue
        role = str(bp.lit_json(p.with_suffix(".meta.json")).get("agentType") or "").removeprefix("agent-cost-kit:")
        if not role:
            return None
        if role not in ROLES_R0:
            continue
        try:
            c = mc.couts(mc.appels(p), strict_prix=False)
        except (OSError, ValueError, KeyError):
            return None
        if c["non_chiffres"]["appels"] or not c["cout"]:
            return None
        total += c["cout"]
        vus.add(role)
    return round(total, 4) if vus == set(ROLES_R0) else None


def _somme(a, b):
    return None if a is None or b is None else round(a + b, 4)


def _texte(v) -> str:
    return "inconnu" if v is None else f"{v:.2f} $"


def bilan(plan: dict, rac: Path) -> Path:
    """bilan/bilan-p4.csv : un livré par ligne, R0 compris. Coût de M9 : R0 sans sa part rejouée, plus l'avis et les
    passes. Les rejeux sont payés mais hors de `cout_usd`."""
    p = rac / "bilan" / "bilan-p4.csv"
    p.parent.mkdir(parents=True, exist_ok=True)
    r0 = {x["id"]: (p3.resultat(rac, x), part_r0(x)) for x in plan["r0"]}
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["config", "story", "essai", "cout_usd", "part_rejouee", "part_r0", "passes", "cout_helium",
                    "cout_opus_par_passe", "oracles_rc", "code", "incidents", "jugement", "cout_juge", "rejeux",
                    "incidents_precedents", "version_claude", "modeles", "ecarts", "cout_rejeux"])
        for x in plan["r0"] + sorted(plan["essais"], key=lambda y: (y["story"], y["essai"])) + plan["m9"]:
            r = p3.resultat(rac, x)
            cout, rejouee, part = r.get("cout_usd"), None, None
            couts = r.get("couts") or {}
            if x["config"] == "R0":
                part = r0[x["id"]][1]
            elif x["config"] == "M9":
                ref, part = r0[x["source"]]
                rejouee = cout
                base = None if part is None or ref.get("cout_usd") is None else ref["cout_usd"] - part
                cout = _somme(base, rejouee)
            sortie = rac / "juge" / plan["clones_juge"].get(x["id"], "-") / "out"
            j = bp.lit_json(sortie / "jugement.json")
            if j and j.get("head") != r.get("head_apres"):
                j = {}
            w.writerow([x["config"], x["story"], x["essai"], "inconnu" if r and cout is None else cout,
                        "inconnu" if x["config"] == "M9" and r and rejouee is None else rejouee,
                        "inconnu" if x["config"] != "M10" and part is None else part, r.get("passes"),
                        couts.get("helium"), " ".join("inconnu" if c is None else str(c) for c in couts.get("opus", [])),
                        r.get("oracles_rc"), r.get("code"), " | ".join(r.get("incidents", [])),
                        bp.masquer(sortie / "jugement.json") if j else "", j.get("total_cost_usd"),
                        r.get("rejeux") or 0, " | ".join(r.get("incidents_precedents", [])), r.get("version_claude"),
                        " ".join(r.get("modeles", [])), " | ".join(r.get("ecarts", [])),
                        r.get("rejeux_precedents") or 0])
    for sid in plan["stories"]:
        joues = [(x, p3.resultat(rac, x)) for x in plan["m9"] if x["story"] == sid]
        joues = [(x, r) for x, r in joues if r]
        if joues:
            rejouee, ref = 0.0, 0.0
            for x, r in joues:  # mêmes essais des deux côtés
                rejouee, ref = _somme(rejouee, r.get("cout_usd")), _somme(ref, r0[x["source"]][1])
            ratio = f" ({rejouee / ref:.0%} de R0)" if rejouee is not None and ref else ""
            print(f"{sid} M9 : part rejouée {_texte(rejouee)}, même part de R0 {_texte(ref)}{ratio}, "
                  f"sur {len(joues)} essai(s)")
        m10 = [p3.resultat(rac, x) for x in plan["essais"] if x["story"] == sid]
        m10 = [r for r in m10 if r]
        if m10:
            total, ref = 0.0, 0.0
            for r in m10:
                total = _somme(total, r.get("cout_usd"))
            for x in plan["r0"]:
                if x["story"] == sid:
                    ref = _somme(ref, r0[x["id"]][0].get("cout_usd"))
            ratio = (f" ({total / ref:.0%} de R0)" if total is not None and ref and len(m10) == len(bp.ESSAIS)
                     else "")
            print(f"{sid} M10 : {_texte(total)} sur {len(m10)} essai(s), R0 {_texte(ref)} sur {len(bp.ESSAIS)}{ratio}")
    print("bilan :", bp.masquer(p))
    return p
