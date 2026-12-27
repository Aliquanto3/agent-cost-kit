"""Coût réel des agents Claude Code, calculé depuis les transcriptions locales.

Lit ``~/.claude/projects/<projet encodé>/<session>.jsonl`` (session principale) et
``<session>/subagents/agent-<id>.jsonl`` + ``.meta.json`` (sous-agents), puis calcule pour
chaque agent, avec les mêmes règles :

- le coût en équivalent API par catégorie : entrée, écriture du cache (5 min ou 1 h selon
  ``usage.cache_creation``), lecture du cache, sortie ;
- la sortie réestimée : certaines transcriptions ne gardent que l'usage du début de la réponse
  (``output_tokens`` de 3 à 60). On retient max(sortie déclarée, caractères émis / k), avec
  k = 2,2 caractères par token : valeur mesurée avec l'endpoint count_tokens le 2026-10-13
  (médiane 2,13 sur 200 réponses en français). La réflexion masquée reste invisible : borne basse ;
- le pic de contexte, le contexte du premier appel, le nombre d'appels, la durée ;
- les expirations du cache (pause plus longue que le TTL, suivie d'une écriture > 20 k tokens) ;
- le coût contrefactuel avec l'autre TTL (5 min <-> 1 h) ;
- les arbres d'agents (racine de profondeur 1 et descendants), pour le coût par story ;
- une estimation de l'impact environnemental (énergie, GWP, eau, énergie primaire, ADPe) en
  fourchette min-max, sur les mêmes appels que le coût, selon ``--methode`` :
  ``impactia`` (défaut, expérimental : PR EcoLogits #259 non fusionnée, docs/impact-input-impactia.md)
  ajoute la durée de prefill des tokens d'entrée (lecture du cache : 0 en borne basse, prefill complet
  en borne haute), le réseau et le bâtiment du centre de données ; ``ecologits``
  (https://ecologits.ai/latest/methodology/llm_inference/) ne compte que les tokens de SORTIE.
  La réflexion masquée est absente des tokens comptés :
  l'estimation est une borne basse. Les paramètres des modèles Anthropic ne sont pas publiés,
  EcoLogits les estime (fourchettes). Latence : formule de repli ML.ENERGY d'EcoLogits (la voie
  OpenRouter n'est pas reproductible hors ligne). Mix électrique par défaut : USA (choix d'EcoLogits
  pour Anthropic), option --mix. Aucune dépendance à ``ecologits`` : coefficients intégrés,
  extraits de la librairie (commit d0b76e3, données du 2026-10-14) ; ``bancs/ecologits_ecart.py``
  compare ce calcul à la librairie.

Usage :
    python mesurer_couts.py                      # projet = dossier courant, toutes les sessions
    python mesurer_couts.py --projet C:/chemin/du/depot --session 3add3916 --out mesures/
    python mesurer_couts.py --filtre "Banc 6.11"  # agents dont la description contient le motif
    python mesurer_couts.py --agent dev-story      # un seul type d'agent (colonne type d'agents.csv, cumulable avec --filtre)
    python mesurer_couts.py --vibe               # + sessions Mistral Vibe (voir --vibe ci-dessous)
    python mesurer_couts.py --antigravity        # + sessions Antigravity (voir --antigravity ci-dessous)
    python mesurer_couts.py --codex             # sessions Codex du projet (seul ; coût en équivalent tarifs API publics)
    python mesurer_couts.py --opencode           # sessions OpenCode du projet (seul : base SQLite, voir mesure_opencode.py)

Sorties : agents.csv, arbres.csv, resume.md dans --out (par défaut ./mesures-couts/), et un
tableau par agent sur la sortie standard. Aucun contenu de transcription n'est recopié, sauf la
description courte de chaque agent.

Prix : plugins/couts-session/donnees/tarifs.json, vérifiés sur https://platform.claude.com/docs/en/about-claude/pricing
(date dans le fichier), par identifiant de modèle (l'ancienne génération n'a pas le tarif de la récente).
Multiplicateur x 1,1 des appels dont ``usage.inference_geo`` vaut "us" (modèles 4.6 et suivants) ; les
transcriptions observées ne portent que "global" ou "not_available".
Coefficients d'impact : EcoLogits (https://ecologits.ai), commit d0b76e3, données du 2026-10-14.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import sqlite3
import statistics
import subprocess
import sys
import time
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote, urlparse

import mesure_codex as mcx
import mesure_opencode as mo
import retention
import stats_kit

UTC = timezone.utc  # noqa: UP017 - datetime.UTC n'existe qu'à partir de Python 3.11

# Prix et coefficients EcoLogits : une seule table, plugins/couts-session/donnees/tarifs.json
# (partagée avec le mod couts-session). Ce script la lit, il n'a plus de constantes de prix.
_RACINE_SCRIPT = Path(__file__).resolve().parent.parent
# Ordre : à côté du module (roue installée, `uvx`), puis le dépôt (plugins/couts-session/donnees/), puis donnees/.
_CANDIDATS_TARIFS = (
    Path(__file__).resolve().parent / "tarifs.json",
    _RACINE_SCRIPT / "plugins" / "couts-session" / "donnees" / "tarifs.json",
    _RACINE_SCRIPT / "donnees" / "tarifs.json",
)
TARIFS_JSON = next((c for c in _CANDIDATS_TARIFS if c.is_file()), _CANDIDATS_TARIFS[1])
try:
    _TARIFS = json.loads(TARIFS_JSON.read_text(encoding="utf-8"))
except (OSError, ValueError) as erreur:
    essayes = ", ".join(str(c) for c in _CANDIDATS_TARIFS)
    sys.exit(f"Table des prix illisible ({TARIFS_JSON}) : {erreur}. Chemins essayés : {essayes}. "
             "Ce script doit rester dans le dépôt agent-cost-kit, ou être installé avec sa table (tarifs.json).")
_PRIX = _TARIFS["prix"]
_ECO = _TARIFS["ecologits"]

PRIX_MODELES = _PRIX["modeles"]  # {préfixe d'identifiant: {entree, sortie, lecture, ...}} en $/Mtok
PRIX_FAMILLES = _PRIX["familles"]  # repli, dans l'ordre : la première famille dont le nom figure dans l'identifiant
ECRITURE = _PRIX["ecriture_cache"]  # l'écriture coûte entrée x 1,25 (5 min) ou x 2 (1 h)
GEO_US_FACTEUR = _PRIX["inference_geo_us"]["facteur"]
TTL_S = {"5m": 300, "1h": 3600}
CARACTERES_PAR_TOKEN = 2.2
SEUIL_REECRITURE = 20_000

# Impact environnemental, méthodologie EcoLogits. Paramètres en milliards :
# (total_min, total_max, actif_min, actif_max). MoE : total fixe ; dense : total = actif.
# Le plus long préfixe de l'identifiant du modèle l'emporte ; à défaut, repli par famille.
PARAMETRES = {k: tuple(v) for k, v in _ECO["parametres"].items()}
PARAMETRES_FAMILLE = {k: tuple(v) for k, v in _ECO["parametres_famille"].items()}
FAMILLE_PAR_DEFAUT = _ECO["famille_par_defaut"]
LOT = _ECO["lot"]  # taille de lot supposée par EcoLogits
GPU_ENERGIE = tuple(_ECO["gpu_energie_wh_par_token"])  # Wh/token
GPU_LATENCE = tuple(_ECO["gpu_latence_s_par_token"])  # s/token
GPU_MEMOIRE_GO = _ECO["gpu_memoire_go"]
SERVEUR_PUISSANCE_W = _ECO["serveur_puissance_w"]
SERVEUR_GPUS = _ECO["serveur_gpus"]
DUREE_VIE_S = _ECO["duree_vie_s"]
# Fabrication : (kgCO2e, MJ, kgSbe) du serveur sans GPU et d'un GPU H100.
FAB_SERVEUR = tuple(_ECO["fabrication_serveur"].values())
FAB_GPU = tuple(_ECO["fabrication_gpu"].values())
PUE = tuple(_ECO["pue"])  # Anthropic (défaut)
WUE_SITE = tuple(_ECO["wue_site_l_par_kwh"])  # L/kWh, Anthropic (défaut)
FOURNISSEURS = {
    k: (tuple(v["pue"]), tuple(v["wue_site_l_par_kwh"]))
    for k, v in _ECO.get("fournisseurs", {}).items()
}
# Mix électrique par kWh : (kgCO2e, MJ d'énergie primaire, kgSbe, L d'eau).
MIX = {k: tuple(v.values()) for k, v in _ECO["mix"].items()}
MIX_DEFAUT = _ECO["mix_par_defaut"]
# Méthode ImpactIA (PR EcoLogits #259, expérimentale) : prefill selon les tokens d'entrée, réseau, bâtiment.
_IMP = _TARIFS["impactia"]
METHODES = ("impactia", "ecologits")
METHODE_DEFAUT = _TARIFS["impact_methode_par_defaut"]
PREFILL_COEF = _IMP["prefill_coef_ref_s_par_token"]  # s/token d'entrée, Mistral 7B (Agrawal et al., 2024)
PREFILL_TTFT_REF = _IMP["prefill_ttft_ref_s"]  # s, TTFT médian OpenRouter de Mistral 7B
PREFILL_ORDONNEE = _IMP["prefill_ordonnee_s"]  # s par appel
RESEAU_W = _IMP["reseau_puissance_w"]
RESEAU_FAB = _IMP["reseau_fabrication_kgco2e"]
RESEAU_VIE_S = _IMP["reseau_duree_vie_s"]
BATIMENT = _IMP["batiment_kgco2e_par_kwh"]
TTFT = _IMP["ttft_s"]
TTFT_FAMILLE = _IMP["ttft_famille_s"]
GRANDEURS = ("energie_wh", "gwp_gco2e", "eau_l", "pe_mj", "adpe_mgsbe")


OUTILS_COMMANDE = ("Bash", "PowerShell")
OUTILS_DETAIL = {"Agent": "subagent_type", "Task": "subagent_type", "Skill": "skill"}
COMMANDE_MAX = 160


def dossier_transcriptions(projet: Path, racine: Path) -> Path:
    """Claude Code encode le chemin du projet en remplaçant tout caractère hors [A-Za-z0-9] par '-'."""
    encode = re.sub(r"[^A-Za-z0-9]", "-", str(projet.resolve()))
    return racine / encode


# Identifiant des tours Vibe d'un alias ou config_name non résolu (agents_vibe) : aucune famille, donc ni
# tarif, ni paramètres, ni TTFT par repli, pour tous les consommateurs (couts, impact, bilan_tokens, bilan_detail).
ALIAS_INCONNU = "alias-inconnu:"


def famille(modele: str) -> str | None:
    if modele.startswith(ALIAS_INCONNU):
        return None
    return next((nom for nom in PRIX_FAMILLES if nom in modele), None)


def famille_modele(modele: str) -> str:
    """Étiquette de regroupement pour l'affichage : famille connue, sinon préfixe tarifaire, sinon identifiant."""
    fam = famille(modele)
    if fam is not None:
        return fam
    candidats = [cle for cle in PRIX_MODELES if prefixe(modele, cle)]
    if candidats:
        return max(candidats, key=len)
    return modele


def fournisseur(modele: str) -> str:
    """Fournisseur d'infrastructure pour le PUE/WUE EcoLogits."""
    bas = modele.lower()
    if "gemini" in bas:
        return "google"
    if any(k in bas for k in ("mistral", "deepseek", "glm", "vibe")):
        return "mistral"
    return "anthropic"


def pue_wue(modele: str) -> tuple[tuple[float, float], tuple[float, float]]:
    return FOURNISSEURS.get(fournisseur(modele), (PUE, WUE_SITE))


def prefixe(modele: str, cle: str) -> bool:
    """``cle`` préfixe ``modele`` sans couper un numéro : claude-opus-4-5 couvre claude-opus-4-5-20251101
    et claude-opus-4-5[1m], pas claude-opus-4-50."""
    return modele.startswith(cle) and not modele[len(cle) : len(cle) + 1].isdigit()


def prix(modele: str, *, strict: bool = True) -> dict | None:
    """Tarif du modèle : plus long préfixe de l'identifiant, sinon repli par famille.

    Si ``strict`` est vrai (défaut), un modèle sans tarif ni famille connue fait échouer la mesure
    (SystemExit) : jamais de repli silencieux sur la famille par défaut. Si ``strict`` est faux
    (option sobre, ex. modèles preview sans tarif public), renvoie ``None``.
    """
    candidats = [cle for cle in PRIX_MODELES if prefixe(modele, cle)]
    if candidats:
        return PRIX_MODELES[max(candidats, key=len)]
    fam = famille(modele)
    if fam is None:
        if not strict:
            return None
        sys.exit(
            f"Tarif inconnu pour le modèle '{modele}' : ajoutez-le dans "
            "plugins/couts-session/donnees/tarifs.json (prix.modeles, ou prix.familles pour un repli), "
            "puis régénérez plugins/couts-session/hooks/tarifs.ts avec donnees/generer_tarifs.py."
        )
    return PRIX_FAMILLES[fam]


def instant(texte: str) -> datetime:
    return datetime.fromisoformat(texte.replace("Z", "+00:00"))


def detail_outil(nom: str, entree: dict) -> str | None:
    """Détail court d'un outil : commande (160 caractères), type de sous-agent ou nom du skill."""
    if nom in OUTILS_COMMANDE:
        valeur = entree.get("command")
        return str(valeur)[:COMMANDE_MAX] if valeur else None
    cle = OUTILS_DETAIL.get(nom)
    valeur = entree.get(cle) if cle else None
    return str(valeur) if valeur else None


def appels(chemin: Path, details: bool = False) -> list[dict]:
    """Un appel par message.id : usage max, caractères émis cumulés sur ses lignes.

    ``details`` ajoute ``effort``, ``cwd``, ``session`` et ``outils`` (liste de ``(nom, détail)``) ;
    les autres champs ne changent pas.
    """
    par_id: dict[str, dict] = {}
    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        try:
            entree = json.loads(ligne)
        except ValueError:
            continue
        message = entree.get("message") or {}
        if message.get("role") != "assistant" or not message.get("id"):
            continue
        fam = famille(str(message.get("model", "")))
        if fam is None:
            continue
        appel = par_id.setdefault(
            message["id"],
            {"fam": fam, "modele": str(message.get("model", "")), "ts": entree.get("timestamp", ""), "car": 0, "u": {},
             "effort": None, "cwd": None, "session": None, "outils": []},
        )
        if details:
            for champ, cle in (("effort", "effort"), ("cwd", "cwd"), ("session", "sessionId")):
                if appel[champ] is None:
                    appel[champ] = entree.get(cle)
        for bloc in message.get("content") or []:
            if not isinstance(bloc, dict):
                continue
            if bloc.get("type") == "text":
                appel["car"] += len(bloc.get("text", ""))
            elif bloc.get("type") == "thinking":
                appel["car"] += len(bloc.get("thinking", ""))
            elif bloc.get("type") == "tool_use":
                appel["car"] += len(json.dumps(bloc.get("input"), ensure_ascii=False))
                if details:
                    saisie = bloc.get("input") if isinstance(bloc.get("input"), dict) else {}
                    appel["outils"].append((str(bloc.get("name")), detail_outil(str(bloc.get("name")), saisie)))
        usage = message.get("usage") or {}
        if usage and int(usage.get("output_tokens") or 0) >= int(appel["u"].get("output_tokens") or 0):
            appel["u"] = usage
    resultat = []
    for mid, appel in par_id.items():
        u = appel["u"]
        ecrit = int(u.get("cache_creation_input_tokens") or 0)
        ecrit_1h = int((u.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0)
        sortie_declaree = int(u.get("output_tokens") or 0)
        extra = (
            {"effort": appel["effort"], "cwd": appel["cwd"], "session": appel["session"], "outils": appel["outils"]}
            if details
            else {}
        )
        resultat.append(
            {
                **extra,
                "id": mid,
                "fam": appel["fam"],
                "modele": appel["modele"],
                "geo": u.get("inference_geo"),
                "ts": appel["ts"],
                "entree": int(u.get("input_tokens") or 0),
                "ecrit_5m": ecrit - ecrit_1h,
                "ecrit_1h": ecrit_1h,
                "lu": int(u.get("cache_read_input_tokens") or 0),
                "sortie_declaree": sortie_declaree,
                "sortie": max(sortie_declaree, int(appel["car"] / CARACTERES_PAR_TOKEN)),
            }
        )
    return sorted((a for a in resultat if a["ts"]), key=lambda a: instant(a["ts"]))


def dedoublonner(agents: list[tuple]) -> tuple[list[tuple], int]:
    """Chaque message.id n'est compté qu'une fois sur l'ensemble des transcriptions retenues.

    Une session reprise ou redémarrée recopie les réponses de l'ancienne avec les mêmes message.id, et un
    sous-agent peut figurer sous les deux sessions. On garde la première occurrence chronologique (à égalité,
    la session qui a démarré en premier), rattachée à sa session d'origine ; les agents devenus vides sont
    retirés. Les instants sont comparés parsés (formats « .500Z » et « Z » mêlés).
    ``agents`` : [(session, ident, chemin, meta, appels)]. Retourne ([(session, ident, chemin, meta, gardés,
    tous)], nombre de doublons) : ``tous`` garde les appels retirés, qui restent le « précédent » des
    suivants pour les pauses et les expirations (une reprise qui attend après la réponse recopiée expire).
    """
    debut: dict[str, datetime] = {}
    for session, _, _, _, liste in agents:
        for a in liste:
            t = instant(a["ts"])
            debut[session] = min(debut.get(session, t), t)
    proprietaire: dict[str, tuple] = {}
    for session, ident, _, _, liste in agents:
        for a in liste:
            cle = (instant(a["ts"]), debut[session], session, ident)
            if a["id"] not in proprietaire or cle < proprietaire[a["id"]]:
                proprietaire[a["id"]] = cle
    resultat, doublons = [], 0
    for session, ident, chemin, meta, liste in agents:
        gardes = [a for a in liste if proprietaire[a["id"]][2:] == (session, ident)]
        doublons += len(liste) - len(gardes)
        if gardes:
            resultat.append((session, ident, chemin, meta, gardes, liste))
    return resultat, doublons


def parametres(modele: str) -> tuple[float, float, float, float] | None:
    """(total_min, total_max, actif_min, actif_max) en milliards de paramètres, ou ``None`` si absent d'EcoLogits."""
    candidats = [cle for cle in PARAMETRES if prefixe(modele, cle)]
    if candidats:
        return PARAMETRES[max(candidats, key=len)]
    return PARAMETRES_FAMILLE.get(famille(modele) or "")


def ttft(modele: str) -> float | None:
    """TTFT médian (s) : plus long préfixe de l'identifiant, sinon famille connue, sinon ``None``."""
    candidats = [cle for cle in TTFT if prefixe(modele, cle)]
    if candidats:
        return TTFT[max(candidats, key=len)]
    return TTFT_FAMILLE.get(famille(modele) or "")


def impact(
    modele: str, sortie: float, mix: str = MIX_DEFAUT, *, entree: float = 0, lu: float = 0, appels: float = 0,
    methode: str = METHODE_DEFAUT, params: tuple[float, float, float, float] | None = None, ttft_s: float | None = None,
    infra: str | None = None,
) -> dict[str, dict[str, float]] | None:
    """Impact de ``appels`` appels de ``modele`` : {grandeur: {"min", "max"}}, ou ``None`` si non estimable.

    ``params`` et ``ttft_s`` (optionnels) imposent le profil au lieu de le chercher par le nom : OpenCode résout le
    profil par ``canonical_id`` ou famille (``mesure_opencode.resoudre_profil``) et ``modele`` ne sert alors qu'au
    fournisseur d'infrastructure (PUE/WUE). ``infra`` (optionnel) impose ce fournisseur (clé de ``FOURNISSEURS``,
    inconnue : PUE/WUE par défaut) quand l'hébergeur réel n'est pas celui que suggère le nom du modèle.

    ``sortie`` : tokens générés ; ``entree`` : entrée fraîche + écriture du cache (prefill complet) ;
    ``lu`` : lecture du cache (0 en borne basse, prefill complet en borne haute). ``entree``, ``lu`` et
    ``appels`` ne servent qu'à la méthode impactia ; ``ecologits`` ne compte que la sortie.
    Énergie en Wh, GWP en gCO2e, eau en L, énergie primaire en MJ, ADPe en mgSbe. Grandeurs
    linéaires en chaque argument : on peut donc sommer les tokens et les appels avant d'appeler.
    Renvoie ``None`` (aucun repli silencieux sur opus) si le modèle est absent des tables EcoLogits
    (ou sans TTFT en méthode ``impactia``).
    """
    if methode not in METHODES:
        raise ValueError(f"méthode inconnue : {methode}")
    params = params if params is not None else parametres(modele)
    if params is None:
        return None
    t_min, t_max, a_min, a_max = params
    impactia = methode == "impactia"
    ttft_val = (ttft_s if ttft_s is not None else ttft(modele)) if impactia else 0.0
    if impactia and ttft_val is None:
        return None
    gwp_kwh, pe_kwh, adpe_kwh, wue_mix = MIX[mix]
    alpha, beta, gamma = GPU_ENERGIE
    la, lb, lg = GPU_LATENCE
    pue_bornes, wue_bornes = pue_wue(modele) if infra is None else FOURNISSEURS.get(infra, (PUE, WUE_SITE))
    # Prefill (PR #259, llm.py l. 105-144). En ecologits, les zéros ajoutés laissent le calcul identique bit à bit.
    coef = PREFILL_COEF * ttft_val / PREFILL_TTFT_REF if impactia else 0.0
    ordonnee = PREFILL_ORDONNEE * appels if impactia else 0.0
    prefill = {"min": coef * entree + ordonnee, "max": coef * (entree + lu) + ordonnee}
    reseau_w = RESEAU_W if impactia else 0.0
    resultat: dict[str, dict[str, float]] = {}
    for borne, total, actif, pue, wue in (
        ("min", t_min, a_min, pue_bornes[0], wue_bornes[0]),
        ("max", t_max, a_max, pue_bornes[1], wue_bornes[1]),
    ):
        f_energie = alpha * math.exp(beta * LOT) * actif + gamma
        duree = sortie * (la * actif + lb * LOT + lg) + prefill[borne]
        gpus = 2 ** math.ceil(math.log2(max(1, math.ceil(1.2 * total * 16 / 8 / GPU_MEMOIRE_GO))))
        part = gpus / SERVEUR_GPUS
        e_ti_wh = duree / 3600 * (SERVEUR_PUISSANCE_W + reseau_w) * part / LOT + gpus * sortie * f_energie
        e_wh = pue * e_ti_wh
        e_kwh = e_wh / 1000
        fab = [
            duree / (LOT * DUREE_VIE_S) * (part * serveur + gpus * gpu)
            for serveur, gpu in zip(FAB_SERVEUR, FAB_GPU)
        ]
        if impactia:  # réseau et bâtiment : GWP seulement (llm.py l. 477-546)
            fab[0] += duree / (LOT * RESEAU_VIE_S) * part * RESEAU_FAB + e_ti_wh / 1000 * BATIMENT
        valeurs = {
            "energie_wh": e_wh,
            "gwp_gco2e": (e_kwh * gwp_kwh + fab[0]) * 1000,
            "eau_l": e_ti_wh / 1000 * (wue + pue * wue_mix),
            "pe_mj": e_kwh * pe_kwh + fab[1],
            "adpe_mgsbe": (e_kwh * adpe_kwh + fab[2]) * 1e6,
        }
        for nom, v in valeurs.items():
            resultat.setdefault(nom, {})[borne] = v
    return resultat


def impact_appels(liste: list[dict], mix: str, methode: str = METHODE_DEFAUT) -> dict[str, dict[str, float]]:
    """Somme des impacts d'une liste d'appels (sortie réestimée ; entrée et cache selon la méthode).

    Les modèles absents d'EcoLogits (``impact(...) is None``) sont ignorés ici ; ``impact_non_estime``
    donne leurs volumes exacts.
    """
    tokens: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0, 0])  # sortie, entrée + écriture, lecture, appels
    for a in liste:
        t = tokens[a["modele"]]
        t[0] += a["sortie"]
        t[1] += a["entree"] + a["ecrit_5m"] + a["ecrit_1h"]
        t[2] += a["lu"]
        t[3] += 1
    total = {g: {"min": 0.0, "max": 0.0} for g in GRANDEURS}
    for modele, (n, entree, lu, nb) in tokens.items():
        calcule = impact(modele, n, mix, entree=entree, lu=lu, appels=nb, methode=methode)
        if calcule is None:
            continue
        for g, bornes in calcule.items():
            for b in ("min", "max"):
                total[g][b] += bornes[b]
    return total


def impact_non_estime(liste: list[dict], methode: str = METHODE_DEFAUT) -> dict:
    """Volumes d'appels et de tokens dont l'impact environnemental n'a pas pu être estimé."""
    appels_n = entree = lu = sortie = 0
    modeles: set[str] = set()
    cache: dict[str, bool] = {}
    for a in liste:
        m = a["modele"]
        if m not in cache:
            cache[m] = impact(m, 0, methode=methode) is not None
        if not cache[m]:
            appels_n += 1
            entree += a["entree"] + a["ecrit_5m"] + a["ecrit_1h"]
            lu += a["lu"]
            sortie += a["sortie"]
            modeles.add(m)
    return {
        "appels": appels_n,
        "entree": entree,
        "lu": lu,
        "sortie": sortie,
        "tokens": entree + lu + sortie,
        "modeles": sorted(modeles),
    }


def fourchette(bas: float, haut: float, chiffres: int = 2) -> str:
    """``chiffres`` décimales ; deux chiffres significatifs si l'arrondi effacerait une valeur non nulle."""

    def texte(v: float) -> str:
        t = f"{v:.{chiffres}f}"
        return f"{v:.2g}" if v and float(t) == 0 else t

    return f"{texte(bas)}-{texte(haut)}"


def hors_liste(modeles) -> list[str]:
    """Identifiants sans entrée dans PARAMETRES mais couverts par repli de famille connue."""
    return sorted(
        {
            m
            for m in modeles
            if not any(prefixe(m, cle) for cle in PARAMETRES) and parametres(m) is not None
        }
    )


def version_anterieure(modele: str) -> str | None:
    """Clé de tarif d'une version plus ancienne appliquée à ``modele`` (claude-opus-5 pour claude-opus-5-7), sinon ``None``.

    Seul un numéro de version après la clé compte (``-`` puis 1 ou 2 chiffres) : ni date, ni ``[1m]``, ni ``-0``
    (mistral-large-4-0, claude-opus-4-0 : la même version), ni clé sans numéro (mistral-medium).
    """
    candidats = [cle for cle in PRIX_MODELES if prefixe(modele, cle)]
    if not candidats:
        return None
    cle = max(candidats, key=len)
    return cle if cle[-1].isdigit() and re.match(r"-(?!0)\d{1,2}(?![0-9a-z])", modele[len(cle) :]) else None


def avertissement_version(modele: str, cle: str) -> str:
    return (
        f"Attention : {modele} est chiffré au tarif de {cle}, une version plus ancienne ; "
        "complétez plugins/couts-session/donnees/tarifs.json."
    )


def tarifs_anciens(modeles) -> list[tuple[str, str]]:
    """(modèle, clé) des identifiants chiffrés au tarif d'une version plus ancienne."""
    return sorted((m, cle) for m in set(modeles) if (cle := version_anterieure(m)))


def _instant_sur(texte) -> datetime | None:
    """``instant`` sans échec : ``None`` si l'horodatage est absent ou illisible, UTC s'il est sans fuseau."""
    try:
        moment = instant(texte)
    except (AttributeError, TypeError, ValueError):
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _evenements_fil(chemin: Path) -> tuple[list[tuple[datetime, str, str]], set[str]]:
    """Refus d'une transcription (heure, modèle d'origine, modèle de repli) et message.id de ses lignes ``isSidechain``.

    Événement système ``model_refusal_fallback`` seulement : ``model_fallback`` (modèle en panne ou surchargé) n'est
    pas un refus. Noms de champs lus dans le programme de Claude Code 2.1.354 : ``originalModel`` et
    ``fallbackModel``, ``original_model`` et ``fallback_model`` dans le flux du SDK. Champ absent : chaîne vide.
    """
    refus: list[tuple[datetime, str, str]] = []
    annexes: set[str] = set()
    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        try:
            entree = json.loads(ligne)
        except ValueError:
            continue
        if not isinstance(entree, dict):
            continue
        if entree.get("type") == "system" and entree.get("subtype") == "model_refusal_fallback":
            moment = _instant_sur(entree.get("timestamp"))
            if moment:
                refus.append((moment, _modele_nu(entree.get("originalModel") or entree.get("original_model")),
                              _modele_nu(entree.get("fallbackModel") or entree.get("fallback_model"))))
        message = entree.get("message")
        if entree.get("isSidechain") is True and isinstance(message, dict) and message.get("id"):
            annexes.add(message["id"])
    return refus, annexes


def _modele_nu(modele) -> str:
    """Identifiant sans ``[1m]`` ni date, comme ``nomCourt`` du mod : deux écritures d'un même modèle sont égales."""
    return re.sub(r"-\d{8}$", "", re.sub(r"\[.*\]$", "", str(modele or "")))


def changements_modele(chemin: Path, liste: list[dict], *, principal: bool, comptes: set[str] | None = None) -> list[dict]:
    """Changements de ``message.model`` (``[1m]`` et date ignorés) entre deux appels consécutifs d'un fil.

    ``liste`` : les appels de ``appels(chemin)``. ``principal`` : session principale, ses lignes ``isSidechain``
    ne sont pas du même fil. ``comptes`` : les message.id comptés ici (les autres, recopiés d'une autre
    session, servent de précédent mais ne sont ni signalés ni comptés). ``appels`` : nombre d'appels consécutifs
    sur le nouveau modèle. ``cause`` : « refus » si un événement ``model_refusal_fallback`` est à cet endroit
    (entre les deux appels, ou écrit plus loin dans la même série en nommant les deux modèles), sinon ``None``.
    """
    if len({_modele_nu(a["modele"]) for a in liste}) < 2:
        return []
    refus, annexes = _evenements_fil(chemin)
    dates = [(moment, a) for a in liste if (moment := _instant_sur(a["ts"])) and not (principal and a["id"] in annexes)]
    dates.sort(key=lambda x: x[0])
    instants, fil = [moment for moment, _ in dates], [a for _, a in dates]
    debuts = [i for i in range(1, len(fil)) if _modele_nu(fil[i]["modele"]) != _modele_nu(fil[i - 1]["modele"])]
    resultat = []
    for rang, i in enumerate(debuts):
        fin = debuts[rang + 1] if rang + 1 < len(debuts) else len(fil)
        premier = fil[i]
        if comptes is not None and premier["id"] not in comptes:
            continue
        de, vers = fil[i - 1]["modele"], premier["modele"]
        avant, debut = instants[i - 1], instants[i]
        apres = instants[fin] if fin < len(fil) else None
        cause = None
        for t, origine, repli in refus:
            entre = avant <= t <= debut and repli in ("", _modele_nu(vers))
            ensuite = (debut < t and (apres is None or t < apres)
                       and origine == _modele_nu(de) and repli == _modele_nu(vers))
            if entre or ensuite:
                cause = "refus"
                break
        resultat.append(
            {
                "id": premier["id"],
                "de": de,
                "vers": vers,
                "heure": premier["ts"],
                "appels": sum(1 for a in fil[i:fin] if comptes is None or a["id"] in comptes),
                "cause": cause,
            }
        )
    return resultat


def section_changements(changements: list[dict]) -> list[str]:
    if not changements:
        return []
    sortie = ["", "## Changements de modèle dans un fil", ""]
    for c in changements:
        heure = instant(c["heure"]).astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        cause = " Cause : refus (`model_refusal_fallback`)." if c["cause"] == "refus" else ""
        sortie.append(
            f"- `{c['session']}` {c['agent']} : changement de modèle `{c['de']}` → `{c['vers']}`, {heure}, "
            f"{c['appels']} appel{'s' if c['appels'] > 1 else ''} sur `{c['vers']}`.{cause}"
        )
    sortie += ["", "Un changement peut être volontaire (`/model`) ; un refus n'est indiqué que si la transcription le dit."]
    return sortie


def tarif_appel(appel: dict, *, strict_prix: bool = True) -> dict | None:
    """Prix effectifs d'un appel en $/Mtok : entrée, sortie, lecture, écriture 5 min et 1 h.

    Applique le tarif du modèle, le long contexte (contexte de l'appel au-delà du seuil) et le facteur
    ``inference_geo`` US. ``ecriture`` donne les facteurs d'écriture du cache (multiples du prix d'entrée) ;
    ``ecriture_5m`` et ``ecriture_1h`` les prix d'écriture effectifs. ``None`` si le modèle n'a pas de tarif
    public (``strict_prix`` faux) ou pour un alias Vibe non résolu ; un modèle inconnu fait sinon échouer
    la mesure (voir ``prix``).
    """
    if appel.get("source") == "vibe-alias-inconnu":
        return None
    tarif = prix(appel["modele"], strict=strict_prix and appel.get("source") != "antigravity")
    if tarif is None:
        return None
    p_entree, p_sortie, p_lu = tarif["entree"], tarif["sortie"], tarif["lecture"]
    ecriture = tarif.get("ecriture_cache", ECRITURE)  # Mistral / Gemini : pas de surcoût d'écriture de cache
    ctx = appel["entree"] + appel["ecrit_5m"] + appel["ecrit_1h"] + appel["lu"]
    long = tarif.get("long_contexte")
    if long and ctx > long["seuil_tokens"]:
        p_entree, p_sortie, p_lu = (p * long["facteur"] for p in (p_entree, p_sortie, p_lu))
    if appel.get("geo") == "us" and tarif.get("geo_us", True):
        p_entree, p_sortie, p_lu = (p * GEO_US_FACTEUR for p in (p_entree, p_sortie, p_lu))
    return {
        "entree": p_entree,
        "sortie": p_sortie,
        "lecture": p_lu,
        "ecriture": ecriture,
        "ecriture_5m": p_entree * ecriture["5m"],
        "ecriture_1h": p_entree * ecriture["1h"],
    }


def couts(liste: list[dict], compter: set[str] | None = None, *, strict_prix: bool = True) -> dict:
    """Coût réel, expirations et contrefactuel avec l'autre TTL.

    ``compter`` : les message.id à compter (défaut : tous). Les autres appels de ``liste`` (recopiés d'une
    autre session) ne coûtent rien ici mais servent de précédent pour la pause et le contexte.
    Pour les appels Antigravity, les appels Vibe d'alias non résolu (config_name ou alias inconnu,
    signalés par agents_vibe) ou si ``strict_prix=False``, un modèle sans tarif public n'échoue pas :
    il est comptabilisé dans ``non_chiffres``.

    Changement de modèle depuis l'appel précédent (``_modele_nu``) : chaque modèle a son propre cache, la grosse
    écriture vient du changement et non du TTL. Ni expiration ni réécriture évitable ; le contrefactuel garde les
    mêmes volumes écrits et lus, au prix de l'autre TTL. Traitement prudent d'un retour A -> B -> A : l'ancien
    cache de A peut être relu ou avoir vraiment expiré, on ne cherche pas à le savoir (ni gain ni perte supposés).
    """
    total: dict[str, float] = defaultdict(float)
    expirations = 0
    reecriture = 0.0
    contrefactuel = 0.0
    precedent = None
    ctx_precedent = 0
    nc_appels = nc_entree = nc_lu = nc_sortie = 0
    nc_modeles: set[str] = set()
    for a in liste:
        # Alias Vibe non résolu : jamais chiffré, même si son étiquette contient un nom de famille
        # (config_name « opus-helper », alias « mon-glm ») — aucun repli.
        tarif = None if a.get("source") == "vibe-alias-inconnu" else prix(a["modele"], strict=strict_prix and a.get("source") != "antigravity")
        ecrit = a["ecrit_5m"] + a["ecrit_1h"]
        ctx = a["entree"] + ecrit + a["lu"]
        if compter is not None and a["id"] not in compter:
            precedent = a
            ctx_precedent = ctx + a["sortie"]
            continue
        if tarif is None:
            nc_appels += 1
            nc_entree += a["entree"] + ecrit
            nc_lu += a["lu"]
            nc_sortie += a["sortie"]
            nc_modeles.add(a["modele"])
            precedent = a
            ctx_precedent = ctx + a["sortie"]
            continue
        prix_appel = tarif_appel(a, strict_prix=strict_prix)
        p_entree, p_sortie, p_lu = prix_appel["entree"], prix_appel["sortie"], prix_appel["lecture"]
        ecriture = prix_appel["ecriture"]
        ttl = "1h" if a["ecrit_1h"] > a["ecrit_5m"] else "5m"
        autre = "5m" if ttl == "1h" else "1h"
        total["entree"] += a["entree"] * p_entree / 1e6
        total["ecriture"] += (a["ecrit_5m"] * ecriture["5m"] + a["ecrit_1h"] * ecriture["1h"]) * p_entree / 1e6
        total["lecture"] += a["lu"] * p_lu / 1e6
        total["sortie"] += a["sortie"] * p_sortie / 1e6
        pause = (instant(a["ts"]) - instant(precedent["ts"])).total_seconds() if precedent else 0.0
        nouveau = max(0, ctx - ctx_precedent) if precedent else ecrit
        bascule = bool(precedent) and _modele_nu(a["modele"]) != _modele_nu(precedent["modele"])
        expire = bool(precedent) and not bascule and pause > TTL_S[ttl] and ecrit > SEUIL_REECRITURE
        if expire:
            expirations += 1
            reecriture += max(0, ecrit - nouveau) * ecriture[ttl] * p_entree / 1e6
        if precedent and not bascule and pause > TTL_S[autre]:
            alt_ecrit, alt_lu = ctx - a["entree"], 0
        elif expire:
            alt_ecrit, alt_lu = nouveau, ctx - a["entree"] - nouveau
        else:
            alt_ecrit, alt_lu = ecrit, a["lu"]
        contrefactuel += (
            a["entree"] * p_entree + alt_ecrit * ecriture[autre] * p_entree + alt_lu * p_lu + a["sortie"] * p_sortie
        ) / 1e6
        precedent = a
        ctx_precedent = ctx + a["sortie"]
    return {
        "cout": sum(total.values()),
        "parts": total,
        "expirations": expirations,
        "reecriture": reecriture,
        "contrefactuel": contrefactuel,
        "non_chiffres": {
            "appels": nc_appels,
            "entree": nc_entree,
            "lu": nc_lu,
            "sortie": nc_sortie,
            "tokens": nc_entree + nc_lu + nc_sortie,
            "modeles": sorted(nc_modeles),
        },
    }


def agents_du_projet(dossier: Path, sessions: list[str] | None):
    for transcription in sorted(dossier.glob("*.jsonl")):
        session = transcription.stem
        if sessions and not any(session.startswith(s) for s in sessions):
            continue
        yield session, "MAIN", transcription, {"agentType": "MAIN", "description": "session principale", "spawnDepth": 0}
        for fichier in sorted((dossier / session / "subagents").glob("agent-*.jsonl")):
            meta_chemin = fichier.with_suffix(".meta.json")
            meta = json.loads(meta_chemin.read_text(encoding="utf-8")) if meta_chemin.exists() else {}
            yield session, fichier.stem[len("agent-") :], fichier, meta


def _usage_profond(obj, trouve: list) -> None:
    """Collecte récursivement les dicts portant ``input_tokens`` (le schéma du journal Vibe peut dériver)."""
    if isinstance(obj, dict):
        if "input_tokens" in obj:
            trouve.append(obj)
        for v in obj.values():
            _usage_profond(v, trouve)
    elif isinstance(obj, list):
        for v in obj:
            _usage_profond(v, trouve)


def _ts_profond(obj):
    if isinstance(obj, dict):
        for cle in ("ts", "timestamp", "created_at"):
            if isinstance(obj.get(cle), str) and obj[cle]:
                return obj[cle]
        for v in obj.values():
            t = _ts_profond(v)
            if t:
                return t
    elif isinstance(obj, list):
        for v in obj:
            t = _ts_profond(v)
            if t:
                return t
    return None


def _temps_unix_profond(obj) -> str | None:
    """Horodatage epoch ms (``determinism.time_unix_ms`` du journal Vibe) en ISO UTC, ou ``None``.

    Les records ``action_result`` du journal unifié ne portent pas d'heure : le ``core_input`` qui
    suit échoit l'action (même ``action_id``, même usage) et porte l'heure du tour suivant.
    """
    if isinstance(obj, dict):
        for cle, v in obj.items():
            if cle == "time_unix_ms" and isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0:
                return datetime.fromtimestamp(v / 1000, tz=UTC).isoformat()
        for v in obj.values():
            t = _temps_unix_profond(v)
            if t:
                return t
    elif isinstance(obj, list):
        for v in obj:
            t = _temps_unix_profond(v)
            if t:
                return t
    return None


def _home_vibe() -> Path:
    """Racine Vibe : ``VIBE_HOME`` l'emporte (tests, poste à plusieurs clones), sinon ``~/.vibe``."""
    return Path(os.environ.get("VIBE_HOME") or Path.home() / ".vibe")


def _modeles_config_vibe() -> dict[str, dict]:
    """Alias -> champs de l'entrée ``[[models]]`` de ``~/.vibe/config.toml`` (``name``, ``thinking``...).

    Lecture ciblée par blocs (la bibliothèque standard n'écrit pas de TOML et ``mesurer_couts.py``
    ne s'impose pas Python 3.11+) : chaque bloc ``[[models]]`` est un tableau de clés à valeurs texte.
    Fichier absent ou illisible : table vide (un alias devient alors « inconnu », signalé).
    """
    try:
        texte = (_home_vibe() / "config.toml").read_text(encoding="utf-8")
    except (OSError, ValueError):
        return {}
    entrees: dict[str, dict] = {}
    for bloc in re.finditer(r"\[\[models\]\](.*?)(?=\n\[|\Z)", texte, re.DOTALL):
        champs = dict(re.findall(r'^\s*([A-Za-z_][\w-]*)\s*=\s*"([^"]*)"', bloc.group(1), re.MULTILINE))
        if champs.get("alias"):
            entrees[champs["alias"]] = champs
    return entrees


def _alias_du_config_name(config_name: str) -> str | None:
    """``active_model`` du fichier agent de ``config_name`` : miroir ``~/.vibe/agents/``, plugins
    installés à l'ancien chemin (installations d'avant le correctif du 2026-12-12, où le plugin
    livrait encore ``ai.mistral.vibe/agents/``), puis ``vibe-agents/`` du dépôt du kit.
    ``None`` : fichier agent introuvable."""
    relatif = Path("ai.mistral.vibe") / "agents" / f"{config_name}.toml"
    home = _home_vibe()
    candidats = [home / "agents" / f"{config_name}.toml"]
    candidats += sorted((home / "plugins").glob(f"*/{relatif.as_posix()}"))
    candidats.append(Path(__file__).resolve().parent.parent / "vibe-agents" / f"{config_name}.toml")
    for chemin in candidats:
        try:
            texte = chemin.read_text(encoding="utf-8")
        except OSError:
            continue
        m = re.search(r'^\s*active_model\s*=\s*"([^"]+)"', texte, re.MULTILINE)
        if m:
            return m.group(1)
    return None


def _identite_session_vibe(dossier: Path) -> dict:
    """Kind, parent, titre, aperçu et date de création d'une session Vibe (listing-summary, sinon meta)."""
    entree: dict = {}
    session: dict = {}
    chemin = dossier / "listing-summary.json"
    if chemin.exists():
        try:
            brut = json.loads(chemin.read_text(encoding="utf-8")).get("entry") or {}
            if isinstance(brut, dict):
                entree = brut
                session = brut.get("session") or {}
        except (OSError, ValueError):
            entree, session = {}, {}
    if not isinstance(session, dict):
        session = {}
    meta: dict = {}
    if (dossier / "meta.json").exists():
        try:
            meta = json.loads((dossier / "meta.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            meta = {}
    # identité au niveau « entry » du listing-summary (kind, parent_session_id) ; parent en
    # camelCase dans « session » (parentSessionId), snake_case dans meta.json.
    identite = entree.get("identity") or {}
    if not isinstance(identite, dict):
        identite = {}
    parent = identite.get("parent_session_id") or session.get("parentSessionId") or meta.get("parent_session_id")
    return {
        "enfant": identite.get("kind") == "subagent" or bool(parent),
        "parent": str(parent or "") or None,
        "titre": str(session.get("title") or meta.get("title") or ""),
        "apercu": str(session.get("preview") or ""),
        "cree_ms": session.get("createdAt"),
        "usage": session.get("tokenUsage") if isinstance(session.get("tokenUsage"), dict) else {},
    }


def _config_names_enfants(racine: Path, parents: set[str]) -> dict[str, str | None]:
    """``{id de session enfant: config_name du spawn}`` lus dans le runtime-state des parents.

    Le journal du sous-agent ne consigne ni son modèle ni son ``config_name`` : le parent les garde
    dans ``generations/*/runtime-state.json`` (``subagents.children[].agent_type`` et
    ``child_session_id``). La génération la plus récente l'emporte ; un spawn générique (sans
    ``config_name``) donne ``None`` et hérite du modèle de la session parente.
    """
    resultat: dict[str, str | None] = {}
    for parent in sorted(parents):
        for runtime in sorted((racine / parent / "generations").glob("*/runtime-state.json")):
            try:
                etat = json.loads(runtime.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            enfants = ((etat.get("subagents") or {}).get("children") or {})
            if not isinstance(enfants, dict):
                continue
            for entree in enfants.values():
                if not isinstance(entree, dict):
                    continue
                sid = str(entree.get("child_session_id") or "")
                if sid:
                    resultat[sid] = str(entree.get("agent_type") or "") or None
    return resultat


def appels_vibe(dossier_session: Path, modele: str | None = None) -> list[dict]:
    """Appels d'une session Mistral Vibe : ``<dossier_session>/journal/*.jsonl`` + ``meta.json``.

    Sémantique d'usage Mistral/Vibe, différente de Claude Code : ``input_tokens`` INCLUT le cache
    (``total_tokens`` = input + output et ``cached_input_tokens`` en est un sous-ensemble), donc
    ``entree`` = input_tokens - cached_input_tokens (entrée non cachée), ``lu`` = cached_input_tokens,
    ``ecrit_5m`` = cache_write_tokens ; ``sortie`` = output_tokens + reasoning_tokens (le reasoning est
    facturé en sortie chez Mistral).

    Le journal unifié échoit chaque complétion deux fois : le ``action_result`` puis le
    ``core_input`` du tour suivant (même ``action_id``, même usage). Un appel est compté une seule
    fois, sur son ``action_id`` ; l'heure vient du ``core_input`` (``determinism.time_unix_ms``),
    à défaut du ``meta.json`` de la session ou de la date de création du listing-summary — les
    ``action_result`` n'en portent aucune.

    Une session fermée ne garde que le dernier segment de son journal : les records antérieurs sont
    élagués à chaque génération. Le listing-summary porte le total cumulé de la session
    (``tokenUsage`` : entrée cache comprise, sortie sans le reasoning) : la part manquante est
    recomptée en un appel « journal-élagué » — entrée fraîche et écriture confondues (écriture sans
    surcoût chez Mistral), lecture pour le cache, sortie déclarée seulement, le reasoning des tours
    perdus restant invisible (borne basse). Sans listing-summary ni delta, rien n'est inventé.

    ``modele`` : modèle effectif des tours (sous-agent Vibe : résolu par ``agents_vibe`` depuis le
    ``config_name`` du spawn). Par défaut, celui de ``meta.json`` (``config.active_model``), résolu
    aussi comme alias ``[[models]]`` de ``~/.vibe/config.toml`` le cas échéant ; un modèle sans
    tarif fait échouer la mesure (voir ``prix``).
    """
    meta: dict = {}
    meta_chemin = dossier_session / "meta.json"
    if meta_chemin.exists():
        try:
            meta = json.loads(meta_chemin.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            meta = {}
    if modele is None:
        modele = str((meta.get("config") or {}).get("active_model") or "")
        if famille(modele) is None and _modeles_config_vibe().get(modele, {}).get("name"):
            modele = _modeles_config_vibe()[modele]["name"]  # la session tourne sur un alias [[models]]
        if famille(modele) is None:
            sys.exit(
                f"Tarif inconnu pour le modèle Vibe '{modele}' (session {dossier_session.name}) : ajoutez-le dans "
                "plugins/couts-session/donnees/tarifs.json (prix.modeles, ou prix.familles pour un repli), "
                "puis régénérez plugins/couts-session/hooks/tarifs.ts avec donnees/generer_tarifs.py."
            )
    fam = famille(modele) or famille_modele(modele)
    # ``modele`` explicite (sous-agent) : un identifiant sans tarif (alias non résolu, signalé par
    # agents_vibe) garde son étiquette en famille de regroupement et passe en « non chiffré ».
    identite = _identite_session_vibe(dossier_session)
    debut = str(meta.get("start_time") or "")
    if not debut and isinstance(identite.get("cree_ms"), (int, float)) and not isinstance(identite.get("cree_ms"), bool):
        debut = datetime.fromtimestamp(identite["cree_ms"] / 1000, tz=UTC).isoformat()
    resultat: dict[str, dict] = {}
    dernier_temps = ""
    journal = dossier_session / "journal"
    if journal.is_dir():
        for fichier in sorted(journal.glob("*.jsonl")):
            try:
                lignes = fichier.read_text(encoding="utf-8").splitlines()
            except (OSError, ValueError) as erreur:
                # Fichier verrouillé (session ouverte sous Windows) ou illisible : signalé ; le
                # recomptage depuis le listing-summary ci-dessous couvre alors la part non lue.
                print(f"Vibe : journal {fichier} illisible ({erreur}) : ignoré.", file=sys.stderr)
                continue
            for ligne in lignes:
                try:
                    record = json.loads(ligne)
                except ValueError:
                    continue
                ts = _ts_profond(record) or _temps_unix_profond(record)
                if ts:
                    dernier_temps = ts
                usages: list = []
                _usage_profond(record, usages)
                if not usages:
                    continue
                u = usages[-1]
                payload = record.get("payload") or {}
                identifiant = str(
                    payload.get("action_id")
                    or ((payload.get("input") or {}).get("command") or {}).get("action_id")
                    or ""
                )
                if not identifiant:
                    identifiant = f"{dossier_session.name}-{record.get('sequence', len(resultat))}"
                if identifiant in resultat:
                    if ts and not resultat[identifiant]["ts"]:
                        resultat[identifiant]["ts"] = ts  # le core_input horodate l'action résultat qui le précède
                    continue
                sortie_declaree = int(u.get("output_tokens") or 0)
                resultat[identifiant] = {
                    "id": identifiant,
                    "fam": fam,
                    "modele": modele,
                    "geo": None,
                    "source": "vibe",
                    "ts": ts or "",
                    "entree": max(0, int(u.get("input_tokens") or 0) - int(u.get("cached_input_tokens") or 0)),
                    "ecrit_5m": int(u.get("cache_write_tokens") or 0),
                    "ecrit_1h": 0,
                    "lu": int(u.get("cached_input_tokens") or 0),
                    "sortie_declaree": sortie_declaree,
                    "sortie": sortie_declaree + int(u.get("reasoning_tokens") or 0),
                }
    # Journal élagué : les records antérieurs au dernier segment sont perdus, le listing-summary
    # porte le total cumulé (entrée cache comprise, sortie sans reasoning). Le manquant est
    # recompté en un appel, placé au début de session. Sans listing-summary, rien n'est inventé.
    usage = identite.get("usage") or {}
    if usage.get("inputTokens") is not None:
        vu_entree = sum(a["entree"] + a["ecrit_5m"] + a["lu"] for a in resultat.values())
        vu_lu = sum(a["lu"] for a in resultat.values())
        vu_sortie = sum(a["sortie_declaree"] for a in resultat.values())
        manque_entree = int(usage.get("inputTokens") or 0) - vu_entree
        manque_lu = int(usage.get("cachedInputTokens") or 0) - vu_lu
        manque_sortie = int(usage.get("outputTokens") or 0) - vu_sortie
        if (manque_entree or manque_sortie) and min(manque_entree, manque_lu, manque_sortie) >= 0:
            identifiant = f"{dossier_session.name}-journal-elague"
            resultat[identifiant] = {
                "id": identifiant,
                "fam": fam,
                "modele": modele,
                "geo": None,
                "source": "vibe-journal-elague",
                "elague": True,  # cumul des tours perdus, pas une requête : hors métriques de contexte
                "ts": debut,
                "entree": max(0, manque_entree - manque_lu),  # entrée fraîche et écriture (sans surcoût)
                "ecrit_5m": 0,
                "ecrit_1h": 0,
                "lu": manque_lu,
                "sortie_declaree": manque_sortie,
                "sortie": manque_sortie,  # reasoning des tours perdus invisible : borne basse
            }
        elif min(manque_entree, manque_lu, manque_sortie) < 0 and resultat:
            print(
                f"Vibe : journal de {dossier_session.name} supérieur au total du listing-summary "
                f"({vu_entree} > {usage.get('inputTokens')} entrée ou {vu_sortie} > {usage.get('outputTokens')} sortie) : "
                "recomptage écarté, mesure sur le journal seul.",
                file=sys.stderr,
            )
    # Appels sans heure propre (action_result sans core_input, schéma dérivé) : dernière heure vue
    # dans le journal, sinon début de session — jamais silenceusement jetés.
    # Session interrompue : dates avec et sans fuseau mêlées ; tout ramener en UTC avec fuseau avant le tri.
    for appel in resultat.values():
        if not appel["ts"]:
            appel["ts"] = dernier_temps or debut
        if appel["ts"]:
            moment = instant(appel["ts"])
            appel["ts"] = (moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment.astimezone(UTC)).isoformat()
    return sorted((a for a in resultat.values() if a["ts"]), key=lambda a: instant(a["ts"]))


def agents_vibe(racine: Path, sessions: list[str] | None = None):
    """Sessions Mistral Vibe sous ``racine`` (défaut ``~/.vibe/logs/session/unified/<id>/``).

    Une ligne « MAIN » par session racine, une ligne par sous-agent spawné : le ``config_name`` du
    spawn (``subagents.children[].agent_type`` du runtime-state du parent) identifie l'agent, son
    fichier agent donne l'alias (``active_model``), résolu en modèle et effort par le ``[[models]]``
    de ``~/.vibe/config.toml`` (``VIBE_HOME`` l'emporte) — jamais le modèle de la session, qui
    orchestre. Un spawn générique (sans ``config_name``) hérite du modèle de sa session parente ;
    un ``config_name`` ou un alias inconnu est signalé sur stderr et ses tours restent non chiffrés
    (aucun repli sur une famille de prix). Cache et reasoning tokens sont comptés par agent.
    """
    dossiers = sorted(p for p in racine.iterdir() if p.is_dir())
    identites = {d.name: _identite_session_vibe(d) for d in dossiers}
    enfants = {nom: v for nom, v in identites.items() if v["enfant"]}
    config_names = _config_names_enfants(racine, {v["parent"] for v in enfants.values() if v["parent"]})
    modeles_config = _modeles_config_vibe()
    for dossier in dossiers:
        session = dossier.name
        identite = identites[session]
        if sessions and not any(session.startswith(s) or str(identite["parent"] or "").startswith(s) for s in sessions):
            continue
        if not identite["enfant"]:
            liste = appels_vibe(dossier)
            if not liste:
                continue
            titre = identite["titre"] or "session Vibe"
            yield session, "MAIN", None, {"agentType": "MAIN", "description": f"{titre} (Vibe)", "spawnDepth": 0}, liste
            continue
        # Sous-agent : modèle effectif par config_name -> alias -> [[models]], pas le modèle de session.
        config_name = config_names.get(session)
        modele: str | None = None
        effort: str | None = None
        non_resolu: str | None = None
        if config_name:
            alias = _alias_du_config_name(config_name)
            if alias is None:
                non_resolu = config_name
                print(
                    f"Vibe : config_name '{config_name}' (sous-agent {session}) sans fichier agent connu "
                    f"(miroir ~/.vibe/agents/, plugins installés, vibe/ du kit) : tours non chiffrés, aucun repli.",
                    file=sys.stderr,
                )
            else:
                entree = modeles_config.get(alias) or {}
                if entree.get("name"):
                    modele, effort = str(entree["name"]), str(entree.get("thinking") or "") or None
                else:
                    non_resolu = alias
                    print(
                        f"Vibe : alias '{alias}' (agent '{config_name}', sous-agent {session}) absent des [[models]] "
                        f"de {_home_vibe() / 'config.toml'} : tours non chiffrés, aucun repli.",
                        file=sys.stderr,
                    )
        else:
            # Spawn générique : pas de config_name, l'agent tourne sur le modèle de sa session parente.
            modele = None
            if identite["parent"]:
                parent_meta = racine / identite["parent"] / "meta.json"
                if parent_meta.exists():
                    try:
                        modele = str((json.loads(parent_meta.read_text(encoding="utf-8")).get("config") or {}).get("active_model") or "") or None
                    except (OSError, ValueError):
                        modele = None
                    if modele is not None and famille(modele) is None:
                        modele = str((modeles_config.get(modele) or {}).get("name") or "") or None
            if modele is None:
                non_resolu = config_name or "spawn generique"
                print(
                    f"Vibe : sous-agent {session} sans config_name ni modèle de session parente connu : "
                    "tours non chiffrés, aucun repli.",
                    file=sys.stderr,
                )
        effectif = modele or (f"{ALIAS_INCONNU}{non_resolu}" if non_resolu else None)
        liste = appels_vibe(dossier, modele=effectif) if effectif else []
        if not liste:
            continue
        if non_resolu:
            for a in liste:
                a["source"] = "vibe-alias-inconnu"
                a["fam"] = non_resolu  # regroupement sous son étiquette, jamais sous une famille de prix
        description = identite["apercu"] or f"sous-agent {config_name or 'Vibe'}"
        suffixe = f"{modele}/{effort}" if modele and effort else (modele or f"alias inconnu : {non_resolu}")
        yield (
            session,
            config_name or "subagent",
            None,
            {
                "agentType": config_name or "subagent",
                "description": f"{description} (Vibe, {suffixe})",
                "spawnDepth": 1,
                "parentAgentId": identite["parent"],
            },
            liste,
        )


ANTIGRAVITY_TYPES = ("PLANNER_RESPONSE", "CHECKPOINT")


def _entier_non_negatif(valeur) -> int:
    """Entier >= 0 (None -> 0) ; refuse booléens, flottants non entiers ou non finis et valeurs négatives."""
    if valeur is None:
        return 0
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)):
        raise ValueError("entier attendu")
    if isinstance(valeur, float) and (not math.isfinite(valeur) or valeur != int(valeur)):
        raise ValueError("entier fini attendu")
    entier = int(valeur)
    if entier < 0:
        raise ValueError("valeur négative")
    return entier


ANTIGRAVITY_EFFORT = re.compile(r"-(low|medium|high|xhigh|max)$", re.IGNORECASE)
ANTIGRAVITY_UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
ANTIGRAVITY_SENDER = re.compile(rf"\bsender=({ANTIGRAVITY_UUID})\b", re.IGNORECASE)
ANTIGRAVITY_CREATED = re.compile(r"Created the following subagent:\s*(\{.*?\})", re.DOTALL)
ANTIGRAVITY_WF_AGENT = re.compile(rf"\[agent:([^\]]+)\]\s+([^:\n]+?):\s+(?:done|error)\s+\(({ANTIGRAVITY_UUID})\)", re.IGNORECASE)


def extraire_effort_antigravity(modele: str) -> str | None:
    """Extrait le niveau d'effort suffixé dans un identifiant de modèle Antigravity (ex. ``-xhigh`` -> ``xhigh``)."""
    m = ANTIGRAVITY_EFFORT.search(modele)
    return m.group(1).lower() if m else None


def _chemin_depuis_uri(uri: str) -> Path | None:
    """Convertit un URI ``file:///...`` (Windows ou POSIX) en ``Path``, ou ``None`` si invalide."""
    if not isinstance(uri, str) or not uri.startswith("file://"):
        return None
    brut = unquote(urlparse(uri).path)
    if len(brut) >= 3 and brut[0] == "/" and brut[2] == ":":
        brut = brut[1:]
    return Path(brut) if brut else None


def _norm_chemin(chemin: Path) -> str:
    try:
        resolu = str(chemin.resolve())
    except OSError:
        resolu = str(chemin)
    return resolu.replace("\\", "/").rstrip("/").lower()


def _racines_projet(projet: Path) -> set[str]:
    """Le dépôt ``projet`` et ses worktrees git (``git worktree list``), normalisés par ``_norm_chemin``."""
    racines = {_norm_chemin(projet)}
    try:
        sortie = subprocess.run(
            ["git", "-C", str(projet), "worktree", "list", "--porcelain"],
            capture_output=True, text=True, encoding="utf-8", timeout=10, check=False,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return racines
    for ligne in sortie.splitlines():
        if ligne.startswith("worktree "):
            racines.add(_norm_chemin(Path(ligne[len("worktree "):].strip())))
    return racines


def _dans_projet(workspace: str, racines: set[str]) -> bool:
    """Vrai si ``workspace`` (normalisé) est une des racines ou un de leurs sous-dossiers."""
    return any(workspace == r or workspace.startswith(r + "/") for r in racines)


def _arg_str(args: dict, cle: str) -> str | None:
    val = args.get(cle)
    if not isinstance(val, str):
        return None
    val = val.strip()
    if len(val) >= 2 and val[0] == val[-1] == '"':
        try:
            dec = json.loads(val)
            if isinstance(dec, str):
                val = dec
        except ValueError:
            pass
    return val or None


def _cle_prompt(texte: str | None) -> str:
    """Clé de rapprochement d'un prompt ``invoke_subagent`` et du message initial du sous-agent."""
    return " ".join((texte or "").split())


def _rattacher_par_prompt(enfants: dict[str, dict], invocations: list[dict], messages: dict[str, str | None]) -> None:
    """Corrige les méta (TypeName, Role, Model) des enfants en rapprochant chaque prompt lancé du
    message initial reçu par l'enfant (``sender=<parent> ... content=<prompt>``).

    L'association par ordre (FIFO) se décale dès qu'un ``invoke_subagent`` n'a pas d'événement
    « Created » (échec) ; le prompt, lui, est recopié tel quel dans le premier message de l'enfant.
    Sans message initial ou sans prompt correspondant, l'association par ordre est conservée.
    """
    libres = [inv for inv in invocations if _cle_prompt(inv.get("prompt"))]
    for cid, einfo in enfants.items():
        message = _cle_prompt(messages.get(cid))
        if not message:
            continue
        for inv in libres:
            if message.startswith(_cle_prompt(inv["prompt"])[:200]):
                einfo["type"], einfo["role"], einfo["model_tier"] = inv["type"], inv["role"], inv["model_tier"]
                libres.remove(inv)
                break


def _lire_liens_antigravity(chemin: Path) -> dict:
    """Extrait d'un ``transcript.jsonl`` le parent ``sender=``, les enfants lancés et les workspaces."""
    info: dict = {"sender_parent": None, "enfants": {}, "workspaces": set(), "invocations": [], "message_initial": None}
    try:
        lignes = chemin.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    except OSError:
        return info
    en_attente: list[dict] = []
    for ligne in lignes:
        if not ligne.strip():
            continue
        try:
            obj = json.loads(ligne)
        except ValueError:
            continue
        if not isinstance(obj, dict):
            continue
        typ = obj.get("type")
        contenu = obj.get("content")
        if typ == "PLANNER_RESPONSE":
            for tc in obj.get("tool_calls") or []:
                if isinstance(tc, dict) and tc.get("name") == "invoke_subagent":
                    args = tc.get("args") if isinstance(tc.get("args"), dict) else {}
                    appel = {
                        "type": _arg_str(args, "TypeName"),
                        "role": _arg_str(args, "Role"),
                        "model_tier": _arg_str(args, "Model"),
                        "prompt": _arg_str(args, "Prompt"),
                    }
                    en_attente.append(appel)
                    info["invocations"].append(appel)
        elif typ == "GENERIC" and isinstance(contenu, str) and "Created the following subagent:" in contenu:
            m = ANTIGRAVITY_CREATED.search(contenu)
            if m:
                try:
                    bloc = json.loads(m.group(1))
                except ValueError:
                    bloc = None
                if isinstance(bloc, dict) and isinstance(bloc.get("conversationId"), str):
                    cid = bloc["conversationId"]
                    appel_meta = en_attente.pop(0) if en_attente else {}
                    ws_enfant = set()
                    for uri in bloc.get("workspaceUris") or []:
                        p = _chemin_depuis_uri(uri)
                        if p is not None:
                            norm = _norm_chemin(p)
                            ws_enfant.add(norm)
                            info["workspaces"].add(norm)
                    info["enfants"][cid] = {
                        "type": appel_meta.get("type"),
                        "role": appel_meta.get("role"),
                        "model_tier": appel_meta.get("model_tier"),
                        "workspaces": ws_enfant,
                    }
        elif typ == "SYSTEM_MESSAGE" and isinstance(contenu, str):
            if info["sender_parent"] is None and obj.get("step_index") == 0:
                ms = ANTIGRAVITY_SENDER.search(contenu)
                if ms:
                    info["sender_parent"] = ms.group(1)
                    _, sep, reste = contenu.partition(" content=")
                    if sep:
                        info["message_initial"] = reste
            for mw in ANTIGRAVITY_WF_AGENT.finditer(contenu):
                tname, role, cid = mw.group(1).strip(), mw.group(2).strip(), mw.group(3)
                existant = info["enfants"].setdefault(cid, {"type": None, "role": None, "model_tier": None, "workspaces": set()})
                if not existant["type"]:
                    existant["type"] = tname
                if not existant["role"]:
                    existant["role"] = role
    return info


def appels_antigravity(dossier_conv: Path) -> list[dict]:
    """Appels d'une conversation Antigravity : ``<conv>/.system_generated/logs/transcript.jsonl``.

    Sémantique vérifiée sur les transcriptions locales :
    - ``input_tokens`` est l'entrée fraîche (hors cache), comme Claude Code ;
    - ``cache_read_tokens`` est la lecture du cache implicite (aucun surcoût d'écriture) ;
    - ``output_tokens`` inclut déjà la réflexion interne (pas de réestimation par caractères) ;
    - les étapes ``CHECKPOINT`` (compaction) n'ont pas de champ ``model`` : elles héritent du
      dernier modèle vu dans la conversation (ou du premier modèle de la conversation à défaut).
    """
    chemin = dossier_conv / ".system_generated" / "logs" / "transcript.jsonl"
    try:
        if not chemin.is_file():
            return []
        # utf-8-sig : un BOM ne rend pas la première ligne illisible ; errors="replace" : un octet
        # invalide n'abîme que sa ligne au lieu d'arrêter toute la mesure (Claude Code compris).
        lignes_brutes = chemin.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    except OSError as erreur:
        print(f"Antigravity : {chemin} illisible ({erreur}), conversation ignorée.", file=sys.stderr)
        return []
    entrees: list[dict] = []
    ignorees = 0
    for ligne in lignes_brutes:
        if not ligne.strip():
            continue
        try:
            obj = json.loads(ligne)
        except ValueError:
            ignorees += 1
            continue
        if not isinstance(obj, dict):
            ignorees += 1
            continue
        if obj.get("type") not in ANTIGRAVITY_TYPES:
            continue
        ts = obj.get("created_at")
        try:
            if not isinstance(ts, str) or not ts:
                raise ValueError("created_at absent")
            moment = instant(ts)
            entree, lu, sortie = (_entier_non_negatif(obj.get(cle)) for cle in ("input_tokens", "cache_read_tokens", "output_tokens"))
        except (TypeError, ValueError):
            ignorees += 1
            continue
        if entree + lu + sortie <= 0:
            continue
        if moment.tzinfo is None:  # heure sans fuseau : UTC, pour pouvoir la trier avec les autres sources
            ts = moment.replace(tzinfo=UTC).isoformat()
        entrees.append({**obj, "created_at": ts, "input_tokens": entree, "cache_read_tokens": lu, "output_tokens": sortie})
    if ignorees:
        print(f"Antigravity : {ignorees} ligne(s) mal formée(s) ignorée(s) dans {chemin}.", file=sys.stderr)
    if not entrees:
        return []
    premier_modele = next((str(e["model"]) for e in entrees if e.get("model")), None)
    dernier_modele: str | None = None
    resultat = []
    for idx, obj in enumerate(entrees):
        if obj.get("model"):
            modele = str(obj["model"])
            dernier_modele = modele
        else:
            modele = dernier_modele or premier_modele or "antigravity-checkpoint"
        sortie = int(obj.get("output_tokens") or 0)
        step = obj.get("step_index", idx)
        resultat.append(
            {
                "id": f"antigravity-{dossier_conv.name}-{step}",
                "fam": famille_modele(modele),
                "modele": modele,
                "effort": extraire_effort_antigravity(modele),
                "geo": None,
                "source": "antigravity",
                "ts": str(obj["created_at"]),
                "entree": int(obj.get("input_tokens") or 0),
                "ecrit_5m": 0,
                "ecrit_1h": 0,
                "lu": int(obj.get("cache_read_tokens") or 0),
                "sortie_declaree": sortie,
                "sortie": sortie,
            }
        )
    return sorted(resultat, key=lambda a: instant(a["ts"]))


def _workspaces_resumes_antigravity(racine: Path) -> dict[str, set[str]]:
    """Workspaces de chaque conversation, lus dans ``conversation_summaries.db`` (voisin de ``brain``).

    C'est la seule source qui couvre une conversation principale sans sous-agent : sa transcription
    ne déclare pas de workspace. Base absente, illisible ou d'un autre schéma : dictionnaire vide.
    """
    base = racine.parent / "conversation_summaries.db"
    if not base.is_file():
        return {}
    resultat: dict[str, set[str]] = defaultdict(set)
    try:
        connexion = sqlite3.connect(f"{base.resolve().as_uri()}?mode=ro", uri=True)
        try:
            lignes = connexion.execute("SELECT conversation_id, workspace_uris FROM conversation_summaries").fetchall()
        finally:
            connexion.close()
    except sqlite3.Error:
        return {}
    for cid, brut in lignes:
        if not isinstance(cid, str) or not isinstance(brut, str):
            continue
        try:
            uris = json.loads(brut)
        except ValueError:
            uris = [brut]
        for uri in uris if isinstance(uris, list) else []:
            chemin = _chemin_depuis_uri(uri)
            if chemin is not None:
                resultat[cid].add(_norm_chemin(chemin))
    return dict(resultat)


def agents_antigravity(racine: Path, sessions: list[str] | None = None, projet: Path | None = None):
    """Conversations Antigravity sous ``racine`` (défaut ``~/.gemini/antigravity/brain``).

    Reconstruit l'arbre parent -> sous-agents (``invoke_subagent``, ``run_workflow`` et ``sender=``)
    et rattache les workspaces déclarés pour permettre le filtrage ``--projet``.
    """
    dossiers = sorted(p for p in racine.iterdir() if p.is_dir())
    convs: dict[str, tuple[Path, list[dict]]] = {}
    liens_par_conv: dict[str, dict] = {}
    for dossier in dossiers:
        chemin = dossier / ".system_generated" / "logs" / "transcript.jsonl"
        if not chemin.is_file():
            continue
        liens_par_conv[dossier.name] = _lire_liens_antigravity(chemin)
        liste = appels_antigravity(dossier)
        if liste:
            convs[dossier.name] = (chemin, liste)

    parent_de: dict[str, str] = {}
    meta_enfant: dict[str, dict] = {}
    ws_par_conv: dict[str, set[str]] = defaultdict(set)
    messages_initiaux = {cid: liens["message_initial"] for cid, liens in liens_par_conv.items()}
    for cid, ws in _workspaces_resumes_antigravity(racine).items():
        ws_par_conv[cid].update(ws)
    for cid, liens in liens_par_conv.items():
        ws_par_conv[cid].update(liens["workspaces"])
        _rattacher_par_prompt(liens["enfants"], liens["invocations"], messages_initiaux)
        for enfant_id, einfo in liens["enfants"].items():
            if enfant_id != cid:
                parent_de[enfant_id] = cid
                meta_enfant[enfant_id] = einfo
                ws_par_conv[enfant_id].update(einfo["workspaces"])
    for cid, liens in liens_par_conv.items():
        sp = liens["sender_parent"]
        if sp and sp != cid and cid not in parent_de and sp in liens_par_conv:
            parent_de[cid] = sp

    def racine_et_profondeur(cid: str) -> tuple[str, int]:
        courant, prof, vus = cid, 0, {cid}
        while courant in parent_de and prof < 10:
            p = parent_de[courant]
            if p in vus:
                break
            vus.add(p)
            courant, prof = p, prof + 1
        return courant, prof

    ws_par_racine: dict[str, set[str]] = defaultdict(set)
    for cid in liens_par_conv:
        r, _ = racine_et_profondeur(cid)
        ws_par_racine[r].update(ws_par_conv[cid])

    racines_projet = _racines_projet(projet) if projet is not None else None
    sans_workspace: set[str] = set()
    for cid, (chemin, liste) in convs.items():
        root, prof = racine_et_profondeur(cid)
        if sessions and not any(root.startswith(s) or cid.startswith(s) for s in sessions):
            continue
        if racines_projet is not None and not any(_dans_projet(ws, racines_projet) for ws in ws_par_racine[root]):
            if not ws_par_racine[root]:
                sans_workspace.add(root)
            continue
        if prof == 0:
            yield root, "MAIN", chemin, {
                "agentType": "MAIN",
                "description": f"session {cid[:8]} (Antigravity)",
                "spawnDepth": 0,
            }, liste
        else:
            p = parent_de[cid]
            _, prof_p = racine_et_profondeur(p)
            einfo = meta_enfant.get(cid, {})
            tname = einfo.get("type") or "SUB"
            role = einfo.get("role")
            desc = f"{role} (Antigravity)" if role else f"agent {cid[:8]} (Antigravity)"
            yield root, cid, chemin, {
                "agentType": tname,
                "parentAgentId": p if prof_p >= 1 else None,
                "spawnDepth": prof,
                "description": desc,
            }, liste
    if sans_workspace:
        print(
            f"Antigravity : {len(sans_workspace)} conversation(s) sans workspace connu "
            "(ni conversation_summaries.db, ni sous-agent déclaré), exclue(s) par --projet : "
            "relancer sans --projet pour les compter.",
            file=sys.stderr,
        )


def mediane(valeurs):
    valeurs = [v for v in valeurs if v is not None and v != ""]
    return statistics.median(valeurs) if valeurs else 0


TYPES_ALERTE = ("dev-story", "reviewer")
FACTEUR_ALERTE = 2


def derapages(lignes: list[dict], types=TYPES_ALERTE, facteur: float = FACTEUR_ALERTE) -> list[dict]:
    """Agents dont le nombre d'appels dépasse `facteur` x la médiane des agents du même type (alerte, jamais une coupure)."""
    sortie = []
    for t in types:
        groupe = [l for l in lignes if str(l["type"]).split(":")[-1] == t]
        if not groupe:
            continue
        med = mediane([l["appels"] for l in groupe])
        sortie += [
            {**l, "type": t, "mediane": med, "seuil": facteur * med}
            for l in groupe
            if l["appels"] > facteur * med
        ]
    return sorted(sortie, key=lambda l: (l["type"], -l["cout_usd"]))


def section_derapage(sous: list[dict]) -> list[str]:
    """Lignes de la section « Alerte de dérapage » de resume.md ; vide sans dépassement."""
    derives = derapages(sous)
    if not derives:
        return []
    sortie = ["", f"## Alerte de dérapage (plus de {FACTEUR_ALERTE} x la médiane d'appels du même type)", ""]
    sortie.append("Information seulement : aucune coupure (une story coupée doit être reprise, et les plus longues sont souvent les plus difficiles).")
    sortie += ["", "| Type | Session | Agent | Appels | Médiane du type | Coût | Description |", "|---|---|---|---|---|---|---|"]
    for l in derives:
        desc = " ".join(str(l["description"]).split()).replace("|", "\\|")
        sortie.append(
            f"| {l['type']} | {l['session']} | {l['agent']} | {l['appels']} | {l['mediane']:.0f} "
            f"| {l['cout_usd']:.2f} $ | {desc} |"
        )
    return sortie


OPENCODE_VENTILATIONS = (("appel", "appels"), ("compaction", "compaction (en delta)"), ("reste", "reste non attribué (en delta)"))


def _profondeur_opencode(session: dict, par_id: dict) -> int:
    n = 0
    while session["parent"] in par_id and n < 10:
        session, n = par_id[session["parent"]], n + 1
    return n + (1 if session["parent"] and session["parent"] not in par_id else 0)


def lignes_opencode(sessions: list[dict]) -> list[dict]:
    """Une ligne d'``agents.csv`` par session et par ventilation (appels, compaction, reste) ; ``cout_usd`` vide si aucun
    prix n'est connu, somme des seuls modèles à prix connu ou gratuit sinon (``modeles_sans_cout`` liste les autres)."""
    par_id = {s["id"]: s for s in sessions}
    lignes = []
    for s in sorted(sessions, key=lambda s: s["appels"][0]["ts"]):
        profondeur = _profondeur_opencode(s, par_id)
        for ventilation, libelle in OPENCODE_VENTILATIONS:
            liste = [a for a in s["appels"] if a["ventilation"] == ventilation]
            if not liste:
                continue
            chiffres = [a for a in liste if a["cout"] is not None]
            ctxs = [a["entree"] + a["ecrit_5m"] + a["ecrit_1h"] + a["lu"] for a in liste]
            debut, fin = instant(liste[0]["ts"]), instant(liste[-1]["ts"])
            lignes.append({
                "session": s["id"][:8], "agent": s["id"][-8:], "parent": (s["parent"] or "")[-8:], "profondeur": profondeur,
                "type": "MAIN" if profondeur == 0 else "SUB", "ventilation": ventilation,
                "description": f"session {s['id'][:8]} : {libelle} (OpenCode, {liste[0]['agent'] or 'agent inconnu'})"[:60],
                "jour": liste[0]["ts"][:10], "modele": "+".join(sorted({a["modele"] for a in liste})),
                "appels": sum(a["appels"] for a in liste), "duree_min": round((fin - debut).total_seconds() / 60, 1),
                "premier_ctx": ctxs[0], "pic_ctx": max(ctxs), "entree": sum(a["entree"] for a in liste),
                "ecrit_5m": sum(a["ecrit_5m"] for a in liste), "ecrit_1h": 0, "lu": sum(a["lu"] for a in liste),
                "sortie_declaree": sum(a["sortie_declaree"] for a in liste), "raisonnement": sum(a["raisonnement"] for a in liste),
                "sortie": sum(a["sortie"] for a in liste),
                "cout_usd": round(sum(a["cout"] for a in chiffres), 6) if chiffres else "",
                "gratuit": all(a["gratuit"] for a in liste), "ttl_inconnu": any(a["ttl_inconnu"] for a in liste),
                "modeles_sans_cout": "+".join(sorted({a["modele"] for a in liste if a["cout"] is None})),
            })
    return lignes


def lignes_impact_opencode(blocs: list[dict], mix: str, methode: str) -> list[str]:
    """Impact total des modèles hébergés estimés et couverture (appels et tokens de sortie), en lignes de texte."""
    c = mo.couverture(blocs)
    estimes = [b for b in blocs if b["impact"] is not None]
    texte = [f"Impact ({NOM_METHODE[methode]}, mix {mix}) : "
             + (f"{fourchette(sum(b['impact']['gwp_gco2e'][0] for b in estimes), sum(b['impact']['gwp_gco2e'][1] for b in estimes), 0)} gCO2e, "
                f"{fourchette(sum(b['impact']['energie_wh'][0] for b in estimes), sum(b['impact']['energie_wh'][1] for b in estimes), 1)} Wh"
                if estimes else "aucun modèle estimable")
             + f" ({len(estimes)} modèle(s) sur {len(blocs)}).",
             f"Couverture : profil exact {c['profil']['appels']} appels, proxy de famille {c['proxy']['appels']}, "
             f"local {c['local']['appels']}, non estimé {c['non_estime']['appels']}"
             + (f" ; {c['part_sortie_couverte']:.1%} des tokens de sortie couverts." if c["part_sortie_couverte"] is not None else ".")]
    proxy = [b["modele"] for b in blocs if b["qualite"] == "proxy"]
    if proxy:
        texte.append("Estimé par proxy de famille (profil exact absent) : " + ", ".join(f"`{m}`" for m in proxy) + ".")
    hypotheses = next((b["hypotheses"] for b in blocs if b.get("hypotheses")), None)
    if hypotheses:
        texte.append("Estimé par la formule locale, " + mo.libelle_hypotheses(hypotheses) + " : "
                     + ", ".join(f"`{b['modele']}`" for b in blocs if b["qualite"] == "local") + " ; " + mo.phrase_durees_locales(c) + ".")
    sans = [b["modele"] for b in blocs if b["impact"] is None]
    if sans:
        texte.append("Impact non estimé (ni profil ni famille, ou paramètre local invalide), exclu des totaux d'impact : "
                     + ", ".join(f"`{m}`" for m in sans) + ".")
    return texte


def resume_opencode(dossier: Path, projet: Path, lignes: list[dict], blocs: list[dict], infos: dict,
                    mix: str = MIX_DEFAUT, methode: str = METHODE_DEFAUT) -> None:
    sans_cout = [b["modele"] for b in blocs if b["cout"] is None]
    total = sum(l["cout_usd"] for l in lignes if l["cout_usd"] != "")
    sortie = [f"# Coût des agents OpenCode : {projet.resolve().name}", "",
              f"Coût {mo.LIBELLE_COUT}. {mo.LIBELLE_IMPACT}.", "",
              "| Ventilation | Lignes | Appels | Entrée | Écriture | Lecture | Sortie (dont raisonnement) | Coût |",
              "|---|---|---|---|---|---|---|---|"]
    for ventilation, libelle in OPENCODE_VENTILATIONS:
        g = [l for l in lignes if l["ventilation"] == ventilation]
        if not g:
            continue
        cout = sum(l["cout_usd"] for l in g if l["cout_usd"] != "")
        sortie.append(f"| {libelle} | {len(g)} | {sum(l['appels'] for l in g)} | {sum(l['entree'] for l in g):,} "
                      f"| {sum(l['ecrit_5m'] for l in g):,} | {sum(l['lu'] for l in g):,} | {sum(l['sortie'] for l in g):,} "
                      f"({sum(l['raisonnement'] for l in g):,}) | {cout:.4f} $ |")
    sortie += ["", "## Par modèle", "", "| Modèle | Appels | Entrée | Écriture | Lecture | Sortie | Coût | Prix |", "|---|---|---|---|---|---|---|---|"]
    for b in blocs:
        if b["cout"] is None:
            cout, etat = "indispo.", "sans coût"
        else:
            cout, etat = f"{b['cout_retenu']:.4f} $", "gratuit" if b["gratuit"] else "connu"
        sortie.append(f"| `{b['modele']}` | {b['appels']} | {b['entree']:,} | {b['ecrit_5m']:,} | {b['lu']:,} | {b['sortie']:,} | {cout} | {etat} |")
    sortie += ["", f"**Total : {total:.4f} $** sur {len(lignes)} lignes (hors modèles sans coût)."]
    sortie += [f"- {l}" for l in lignes_impact_opencode(blocs, mix, methode)]
    if sans_cout:
        sortie.append(f"- Modèles sans coût (prix absent du catalogue), exclus des totaux : {', '.join(f'`{m}`' for m in sans_cout)}.")
    if any(b["gratuit"] for b in blocs):
        sortie.append("- Modèles gratuits (prix déclarés à zéro dans le catalogue), comptés dans les totaux au coût stocké : "
                      + ", ".join(f"`{b['modele']}`" for b in blocs if b["gratuit"]) + ".")
    ecarts = sum(b["ecart_cout"] for b in blocs)
    if ecarts:
        sortie.append(f"- {ecarts} ligne(s) dont le coût stocké s'écarte du recalcul au prix actuel du catalogue (le coût stocké fait foi).")
    if any(b["ttl_inconnu"] for b in blocs):
        sortie.append("- TTL d'écriture du cache inconnu : OpenCode ne le ventile pas ; le recalcul prend le tarif 5 min, "
                      "à défaut le premier tarif d'écriture du catalogue (celui que retient OpenCode).")
    sortie.append("- La compaction et le reste (tokens facturés que ne porte aucun message : agrégats de session moins messages) "
                  "sont des deltas, sans ventilation par événement.")
    if infos["anomalies"]:
        sortie.append("- Anomalies de lecture : " + ", ".join(f"{k} ({v})" for k, v in infos["anomalies"].items()) + ".")
    (dossier / "resume.md").write_text("\n".join(sortie) + "\n", encoding="utf-8")


def main_opencode(options: argparse.Namespace) -> int:
    """``--opencode`` : analyse les sessions OpenCode dont le dossier est ``--projet``, écrit agents.csv et resume.md."""
    try:
        sessions, infos = mo.lire_sessions(options.opencode, projet=str(options.projet))
        if options.session:
            sessions = [s for s in sessions if any(s["id"].startswith(p) for p in options.session)]
        anomalies = Counter(infos["anomalies"])
        mo.chiffrer([a for s in sessions for a in s["appels"]], options.opencode, anomalies)
    except mo.ErreurOpenCode as erreur:
        print(f"OpenCode : {erreur}", file=sys.stderr)
        return 1
    infos = {**infos, "anomalies": dict(sorted(anomalies.items()))}
    motif = re.compile(options.filtre, re.IGNORECASE) if options.filtre else None
    lignes = [l for l in lignes_opencode(sessions) if not motif or motif.search(l["description"])]
    if not lignes:
        print("Aucun agent retenu.", file=sys.stderr)
        return 1
    options.out.mkdir(parents=True, exist_ok=True)
    with (options.out / "agents.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(lignes[0]))
        writer.writeheader()
        writer.writerows(lignes)
    # Clé (fin d'identifiant, ventilation) : le début (« ses_ » + horodatage) est commun aux sessions d'un même quart d'heure.
    retenues = {(l["agent"], l["ventilation"]) for l in lignes}
    blocs = mo.par_modele([a for s in sessions for a in s["appels"] if (s["id"][-8:], a["ventilation"]) in retenues],
                          options.mix, options.methode, getattr(options, "mix_local", None))
    resume_opencode(options.out, options.projet, lignes, blocs, infos, options.mix, options.methode)
    print(f"{'session':8} {'agent':8} {'ventil.':10} {'appels':>6} {'min':>6} {'pic':>7} {'coût $':>9}  modèle")
    for l in lignes:
        cout = f"{l['cout_usd']:9.4f}" if l["cout_usd"] != "" else f"{'indispo.':>9}"
        print(f"{l['session']:8} {l['agent']:8} {l['ventilation']:10} {l['appels']:6d} {l['duree_min']:6.1f} "
              f"{l['pic_ctx'] / 1000:5.0f} k {cout}  {l['modele']}")
    total = sum(l["cout_usd"] for l in lignes if l["cout_usd"] != "")
    print(f"\nTotal : {total:.2f} $ sur {len(lignes)} lignes. Détail : {options.out}/")
    for texte in lignes_impact_opencode(blocs, options.mix, options.methode):
        print(texte.replace("`", ""))
    sans_cout = [b["modele"] for b in blocs if b["cout"] is None]
    if sans_cout:
        print(f"Coût indisponible (prix absent, exclu des totaux) : {', '.join(sans_cout)}.")
    return 0


def chemin_normalise(chemin: str | Path) -> str:
    """Chemin comparable entre Windows et POSIX : barres obliques, sans slash final, casse ignorée."""
    return str(chemin).replace("\\", "/").rstrip("/").casefold()


def lignes_codex(appels: list[dict]) -> tuple[list[dict], int, dict[str, str]]:
    """Une ligne d'``agents.csv`` par session et par modèle Codex ; ``cout_usd`` vide si le coût n'est pas calculable
    (coût de ``mesure_codex.par_modele``, comme ``bilan_tokens --codex``). Renvoie aussi les tokens non ventilés et,
    par modèle sans coût, la raison donnée par ``par_modele`` (modèle absent de la grille, catégories de tokens absentes)."""
    groupes: dict[tuple[str, str], list[dict]] = {}
    raisons: dict[str, set[str]] = {}
    for a in appels:
        groupes.setdefault((a["session"], a["modele"]), []).append(a)
    lignes, non_ventiles = [], 0
    for (session, modele), liste in groupes.items():
        non_ventiles += sum(a["non_ventiles"] for a in liste)
        ventiles = [a for a in liste if not a["non_ventiles"]]
        blocs = mcx.par_modele(ventiles, METHODE_DEFAUT)
        if not blocs:
            continue  # seulement des tokens non ventilés : comptés à part, pas de ligne
        b = blocs[0]
        if b["cout"] is None:
            raisons.setdefault(modele, set()).update(
                r for r in b["statut"]["raisons"] if not r.startswith(("impact", "tokens non ventiles")))
        contextes = [a["contexte"] for a in ventiles]
        debut, fin = instant(ventiles[0]["ts"]), instant(ventiles[-1]["ts"])
        lignes.append({
            "session": session[:8], "jour": ventiles[0]["ts"][:10], "modele": modele,
            "description": f"session {session[:8]} (Codex, {modele})"[:60],
            "appels": b["appels"], "duree_min": round((fin - debut).total_seconds() / 60, 1),
            "premier_ctx": contextes[0], "pic_ctx": max(contextes), "entree": b["entree"], "ecrit_5m": b["ecrit_5m"],
            "lu": b["lu"], "sortie": b["sortie"], "raisonnement": b["raisonnement"],
            "cout_usd": round(sum(b["cout"].values()), 6) if b["cout"] is not None else "",
        })
    lignes.sort(key=lambda l: (l["jour"], l["session"], l["modele"]))
    return lignes, non_ventiles, {m: ", ".join(sorted(r)) for m, r in raisons.items()}


def resume_codex(dossier: Path, projet: Path, lignes: list[dict], infos: dict, non_ventiles: int,
                 raisons: dict[str, str], sans_cwd: int = 0) -> list[tuple[str, str]]:
    """Écrit resume.md ; renvoie les modèles sans coût (exclus des totaux), avec leur raison."""
    sans_cout = [(m, raisons.get(m, "cout non calculable")) for m in sorted({l["modele"] for l in lignes if l["cout_usd"] == ""})]
    total = sum(l["cout_usd"] for l in lignes if l["cout_usd"] != "")
    illisibles = infos["anomalies"].get("ligne_illisible", 0)
    sortie = [f"# Coût des agents Codex : {projet.resolve().name}", "",
              f"Coût {mcx.LIBELLE_COUT}. Impact environnemental : indispo. (paramètres des modèles OpenAI inconnus, aucun repli sur un profil Claude).", "",
              "| Modèle | Lignes | Appels | Entrée | Écriture | Lecture | Sortie (dont raisonnement) | Coût (équivalent API) |",
              "|---|---|---|---|---|---|---|---|"]
    for modele in sorted({l["modele"] for l in lignes}):
        g = [l for l in lignes if l["modele"] == modele]
        cout = "indispo. (sans coût)" if any(l["cout_usd"] == "" for l in g) else f"{sum(l['cout_usd'] for l in g):.4f} $"
        sortie.append(f"| `{modele}` | {len(g)} | {sum(l['appels'] for l in g)} | {sum(l['entree'] for l in g):,} "
                      f"| {sum(l['ecrit_5m'] for l in g):,} | {sum(l['lu'] for l in g):,} | {sum(l['sortie'] for l in g):,} "
                      f"({sum(l['raisonnement'] for l in g):,}) | {cout} |")
    sortie += ["", f"**Total : {total:.4f} $ (équivalent tarifs API publics)** sur {len(lignes)} lignes (hors modèles sans coût).",
               "- Impact environnemental : indispo."]
    if sans_cout:
        sortie.append(f"- Modèles sans coût, exclus des totaux : {', '.join(f'`{m}` ({r})' for m, r in sans_cout)}.")
    if sans_cwd:
        sortie.append(f"- Sessions Codex sans dossier de travail (`cwd`), jamais retenues : {sans_cwd}.")
    if non_ventiles:
        sortie.append(f"- {non_ventiles:,} tokens non ventilés (sans détail par catégorie), exclus du coût.")
    sortie.append(f"- Lignes de journal illisibles ignorées : {illisibles}.")
    autres = {k: v for k, v in infos["anomalies"].items() if k != "ligne_illisible"}
    if autres:
        sortie.append("- Autres anomalies de lecture : " + ", ".join(f"{k} ({v})" for k, v in autres.items()) + ".")
    (dossier / "resume.md").write_text("\n".join(sortie) + "\n", encoding="utf-8")
    return sans_cout


def main_codex(options: argparse.Namespace) -> int:
    """``--codex`` : analyse les sessions Codex dont le dossier de travail est ``--projet``, écrit agents.csv et resume.md."""
    racine = mcx.repertoire_defaut()[0] if options.codex == "" else Path(options.codex)
    if not racine.is_dir():
        print(f"Aucun dossier de sessions Codex sous {racine}", file=sys.stderr)
        return 1
    appels, infos = mcx.collecter(racine, avec_cwd=True)
    voulu = chemin_normalise(options.projet.resolve())
    voulus = {voulu, chemin_normalise(options.projet)}
    sans_cwd = len({a["session"] for a in appels if not a["cwd"]})
    appels = [a for a in appels if a["cwd"] and chemin_normalise(a["cwd"]) in voulus]
    if options.session:
        appels = [a for a in appels if any(a["session"].startswith(p) for p in options.session)]
    lignes, non_ventiles, raisons = lignes_codex(appels)
    motif = re.compile(options.filtre, re.IGNORECASE) if options.filtre else None
    lignes = [l for l in lignes if not motif or motif.search(l["description"])]
    if sans_cwd:
        print(f"Sessions Codex sans dossier de travail (cwd), jamais retenues : {sans_cwd}.", file=sys.stderr)
    if not lignes:
        print("Aucun agent retenu.", file=sys.stderr)
        return 1
    options.out.mkdir(parents=True, exist_ok=True)
    with (options.out / "agents.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(lignes[0]))
        writer.writeheader()
        writer.writerows(lignes)
    sans_cout = resume_codex(options.out, options.projet, lignes, infos, non_ventiles, raisons, sans_cwd)
    print(f"{'session':8} {'jour':10} {'appels':>6} {'min':>6} {'pic':>7} {'coût $':>9}  modèle")
    for l in lignes:
        cout = f"{l['cout_usd']:9.4f}" if l["cout_usd"] != "" else f"{'indispo.':>9}"
        print(f"{l['session']:8} {l['jour']:10} {l['appels']:6d} {l['duree_min']:6.1f} {l['pic_ctx'] / 1000:5.0f} k {cout}  {l['modele']}")
    total = sum(l["cout_usd"] for l in lignes if l["cout_usd"] != "")
    print(f"\nTotal : {total:.2f} $ ({mcx.LIBELLE_COUT}) sur {len(lignes)} lignes. Détail : {options.out}/")
    print("Impact environnemental : indispo.")
    if sans_cout:
        print(f"Sans coût (exclus des totaux) : {', '.join(f'{m} ({r})' for m, r in sans_cout)}.")
    illisibles = infos["anomalies"].get("ligne_illisible", 0)
    if illisibles:
        print(f"Lignes de journal illisibles ignorées : {illisibles}.")
    return 0


# Colonnes d'agents.csv, dans l'ordre d'écriture (en-tête y compris quand aucune ligne n'est retenue).
ENTETES_AGENTS = [
    "session", "agent", "parent", "profondeur", "type", "description", "jour", "modele", "effort",
    "appels", "duree_min", "premier_ctx", "pic_ctx", "ecrit_5m", "ecrit_1h", "lu", "sortie_declaree",
    "sortie_estimee", "cout_usd", "part_ecriture", "part_lecture", "part_sortie", "expirations",
    "cout_reecriture_usd", "cout_autre_ttl_usd", "methode_impact",
] + [f"{g}_{b}" for g in GRANDEURS for b in ("min", "max")]


ENTETES_BRANCHES = ["session", "agent", "branche"]


def branche_agent(chemin: Path) -> str:
    """Branche git de l'agent : ``gitBranch`` de la première entrée de sa transcription qui le porte.

    Vide si le champ est absent, vaut ``HEAD`` (tête détachée) ou si le fichier n'est pas une transcription
    JSONL lisible (sessions Vibe, Antigravity).
    """
    if chemin.suffix != ".jsonl" or not chemin.is_file():
        return ""
    try:
        with chemin.open(encoding="utf-8") as f:
            for ligne in f:  # arrêt à la première entrée qui porte le champ, sans lire tout le fichier
                try:
                    entree = json.loads(ligne)
                except ValueError:
                    continue
                if isinstance(entree, dict) and entree.get("gitBranch"):
                    branche = str(entree["gitBranch"])
                    return "" if branche == "HEAD" else branche
    except (OSError, UnicodeDecodeError):
        return ""
    return ""


LIGNE_COMPARAISON = (
    "Compare le coût, pas la qualité ; les deux périodes n'ont pas forcément des stories de même taille."
)
N_MIN_RAPPORT = 5
JOURS_AVANT = 30
# Fuseau des dates de période : None = celui de la machine (les tests le fixent à UTC).
FUSEAU = None


def date_iso(texte: str) -> date:
    try:
        return date.fromisoformat(texte)
    except ValueError:
        raise argparse.ArgumentTypeError(f"date attendue au format AAAA-MM-JJ : {texte!r}") from None


def periode_iso(texte: str) -> tuple[date, date]:
    """`AAAA-MM-JJ..AAAA-MM-JJ` -> (du, au), bornes incluses."""
    debut, sep, fin = texte.partition("..")
    if not sep:
        raise argparse.ArgumentTypeError(f"période attendue au format AAAA-MM-JJ..AAAA-MM-JJ : {texte!r}")
    du, au = date_iso(debut), date_iso(fin)
    if du > au:
        raise argparse.ArgumentTypeError(f"début après la fin : {texte!r}")
    return du, au


def periodes_avant_apres(depuis: date, aujourdhui: date) -> tuple[tuple[date, date], tuple[date, date]]:
    """A = les 30 jours avant `depuis` ; B = de `depuis` à `aujourdhui`, bornes incluses."""
    return (depuis - timedelta(days=JOURS_AVANT), depuis - timedelta(days=1)), (depuis, aujourdhui)


def date_locale_arbre(premier_ts: str) -> date:
    """Date locale (fuseau de la machine) du premier appel de l'arbre."""
    return instant(premier_ts).astimezone(FUSEAU).date()


def statistiques_periode(arbres: list[dict], du: date, au: date) -> dict:
    """Statistiques d'une période. `arbres` : dicts `date`, `appels`, `cout_usd`, `agents` ([(type, coût)])."""
    retenus = [a for a in arbres if du <= a["date"] <= au and a["appels"] > 1]
    couts_ = [a["cout_usd"] for a in retenus]
    n = len(couts_)
    par_type: dict[str, list[float]] = defaultdict(list)
    for a in retenus:
        for type_agent, cout in a["agents"]:
            par_type[type_agent or "(sans type)"].append(cout)
    stat = {
        "du": du.isoformat(),
        "au": au.isoformat(),
        "n": n,
        "statut": "trop_petit" if n < N_MIN_RAPPORT else "n<10" if n < stats_kit.N_MIN_INTERVALLE else "ok",
        "mediane_usd": None,
        "intervalle_95_usd": None,
        "etendue_usd": None,
        "total_usd": None,
        "mediane_par_type_usd": {},
    }
    if n < N_MIN_RAPPORT:
        return stat
    intervalle = stats_kit.intervalle_mediane(couts_)
    stat.update(
        mediane_usd=round(statistics.median(couts_), 4),
        intervalle_95_usd=[round(v, 4) for v in intervalle] if intervalle else None,
        etendue_usd=[round(min(couts_), 4), round(max(couts_), 4)],
        total_usd=round(sum(couts_), 4),
        mediane_par_type_usd={t: round(statistics.median(v), 4) for t, v in sorted(par_type.items())},
    )
    return stat


def comparer_periodes(arbres: list[dict], a: tuple[date, date], b: tuple[date, date]) -> dict:
    sa, sb = statistiques_periode(arbres, *a), statistiques_periode(arbres, *b)
    ecart = rapport = None
    if sa["mediane_usd"] is not None and sb["mediane_usd"] is not None:
        ecart = round(sb["mediane_usd"] - sa["mediane_usd"], 4)
        if sb["mediane_usd"]:
            rapport = round(sa["mediane_usd"] / sb["mediane_usd"], 2)
    return {"A": sa, "B": sb, "ecart_usd": ecart, "rapport_medianes": rapport, "avertissement": LIGNE_COMPARAISON}


def section_avant_apres(comp: dict) -> list[str]:
    sortie = ["", "## Avant / après", ""]
    for nom in ("A", "B"):
        s = comp[nom]
        entete = f"**{nom}** : {s['du']}..{s['au']}, {s['n']} arbres de plus d'un appel"
        if s["statut"] == "trop_petit":
            sortie.append(f"- {entete} : échantillon trop petit (n = {s['n']}).")
            continue
        bas, haut = s["etendue_usd"]
        if s["intervalle_95_usd"]:
            ic = f"intervalle à 95 % {s['intervalle_95_usd'][0]:.2f}-{s['intervalle_95_usd'][1]:.2f} $"
        else:
            ic = f"étendue {bas:.2f}-{haut:.2f} $, n < 10 (pas d'intervalle)"
        types = ", ".join(f"{t} {m:.2f} $" for t, m in s["mediane_par_type_usd"].items())
        sortie.append(
            f"- {entete} : coût médian {s['mediane_usd']:.2f} $ ({ic}), étendue {bas:.2f}-{haut:.2f} $, "
            f"total {s['total_usd']:.2f} $ ; médiane par type d'agent : {types}."
        )
    if comp["ecart_usd"] is None:
        sortie += ["", "Pas d'écart ni de rapport : une période a un échantillon trop petit (moins de 5 arbres)."]
    else:
        rapport = f"{comp['rapport_medianes']:.2f}" if comp["rapport_medianes"] is not None else "non calculable"
        sortie += [
            "",
            (f"Écart des médianes B - A : {comp['ecart_usd']:+.2f} $. Rapport des médianes A / B : {rapport} "
             "(indication, sans intervalle)."),
        ]
    sortie += ["", LIGNE_COMPARAISON]
    return sortie


# --- Coût par story, tous harnais (--appels) -------------------------------------------------------
# Manifestes ``appel.json`` écrits par scripts/lancer_role.py (format 1, docs/multi-harnais.md).

FORMAT_APPEL = 1
HARNAIS_APPEL = ("claude", "vibe", "antigravity", "copilot")
ENTETES_PAR_STORY = ["story", "harnais", "role", "appels", "cout_usd", "sessions", "incidents", "rattachement"]
LIGNE_QUOTA = "Équivalent API ; la part de quota d'abonnement n'est pas un coût facturé."


def _instant_aware(texte) -> datetime | None:
    """Date ISO 8601 -> datetime avec fuseau (heure sans fuseau lue en UTC) ; ``None`` si absente ou illisible."""
    if not isinstance(texte, str) or not texte:
        return None
    try:
        moment = instant(texte)
    except ValueError:
        return None
    return moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment


def lire_manifestes(dossier: Path) -> tuple[list[dict], list[str]]:
    """Tous les ``appel.json`` sous ``dossier`` (récursif). Un manifeste illisible, d'un autre ``format`` ou
    sans story, harnais ou rôle est signalé et ignoré, sans exception."""
    manifestes: list[dict] = []
    signalements: list[str] = []
    deja_lus: dict[str, str] = {}
    for chemin in sorted(dossier.rglob("appel.json")):
        nom = chemin.relative_to(dossier).as_posix()
        try:
            brut = json.loads(chemin.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as erreur:
            signalements.append(f"Manifeste illisible, ignoré : {nom} ({type(erreur).__name__}).")
            continue
        if not isinstance(brut, dict):
            signalements.append(f"Manifeste illisible, ignoré : {nom} (pas un objet JSON).")
            continue
        if brut.get("format") != FORMAT_APPEL or isinstance(brut.get("format"), bool):
            signalements.append(f"Manifeste ignoré : {nom} (format {brut.get('format')!r}, seul le format {FORMAT_APPEL} est lu).")
            continue
        if not all(isinstance(brut.get(c), str) and brut.get(c) for c in ("story", "harnais", "role")) or brut["harnais"] not in HARNAIS_APPEL:
            signalements.append(f"Manifeste ignoré : {nom} (story, harnais ou role absent ou inconnu).")
            continue
        empreinte = json.dumps(brut, sort_keys=True, ensure_ascii=False)
        if empreinte in deja_lus:  # copie ou archive du même appel : compté une fois
            signalements.append(f"Manifeste en double, ignoré : {nom} (identique à {deja_lus[empreinte]}).")
            continue
        deja_lus[empreinte] = nom
        brutes = brut.get("sessions")
        if brutes is not None and not isinstance(brutes, list):
            signalements.append(f"Manifeste {nom} : sessions n'est pas une liste, ignorées.")
            brutes = None
        sessions = [s["id"] for s in brutes or [] if isinstance(s, dict) and isinstance(s.get("id"), str) and s["id"]]
        code = brut.get("code")
        manifestes.append(
            {
                "story": brut["story"],
                "harnais": brut["harnais"],
                "role": brut["role"],
                "worktree": brut.get("worktree") if isinstance(brut.get("worktree"), str) else None,
                "debut": _instant_aware(brut.get("debut")),
                "fin": _instant_aware(brut.get("fin")),
                "sessions": sessions,
                "incident": brut.get("incident") is not None or (isinstance(code, int) and not isinstance(code, bool) and code != 0),
            }
        )
    return manifestes, signalements


def _sous_chemin(chemin: str | None, worktree: str) -> bool:
    """Vrai si ``chemin`` est le worktree ou un de ses sous-dossiers (casse et séparateurs ignorés)."""
    if not chemin:
        return False
    a, b = chemin_normalise(chemin), chemin_normalise(worktree)
    return a == b or a.startswith(b + "/")


def _racines_antigravity() -> list[Path]:
    """Transcriptions de l'application Antigravity, puis de sa CLI (``AGY_BRAIN``, comme ``lancer_role.py``)."""
    cli = os.environ.get("AGY_BRAIN")
    gemini = Path.home() / ".gemini"
    return [gemini / "antigravity" / "brain", Path(cli) if cli else gemini / "antigravity-cli" / "brain"]


def _racines_harnais(harnais: str, racines: dict[str, Path | list[Path]]) -> list[Path]:
    valeur = racines.get(harnais)
    return [] if valeur is None else [valeur] if isinstance(valeur, Path) else list(valeur)


def _lire_session_appel(harnais: str, ident: str, racines: dict[str, Path | list[Path]], signalements: list[str]) -> list[tuple[tuple, list[dict]]]:
    """Appels d'une session (et de ses sous-agents) par les lecteurs existants : ``[(clé, appels), ...]``.

    Avec plusieurs racines, une session n'est signalée introuvable que si aucune ne l'a."""
    toutes = _racines_harnais(harnais, racines)
    presentes = [r for r in toutes if r.is_dir()]
    if not presentes:
        signalements.append(f"Session {harnais} {ident} : dossier des journaux introuvable ({', '.join(map(str, toutes)) or None}).")
        return []
    resultat: list[tuple[tuple, list[dict]]] = []
    erreurs: list[str] = []
    for racine in presentes:
        resultat += _lire_session_racine(harnais, ident, racine, erreurs)
    signalements += erreurs
    if not resultat and not erreurs:
        signalements.append(f"Session {harnais} {ident} introuvable ou sans appel mesuré.")
    return resultat


def _lire_session_racine(harnais: str, ident: str, racine: Path, signalements: list[str]) -> list[tuple[tuple, list[dict]]]:
    resultat: list[tuple[tuple, list[dict]]] = []
    try:
        if harnais == "claude":
            for fichier in sorted(racine.glob(f"*/{ident}.jsonl")) + sorted(racine.glob(f"*/{ident}/subagents/agent-*.jsonl")):
                liste = appels(fichier)
                if liste:
                    resultat.append((("claude", fichier.relative_to(racine).as_posix()), liste))
        elif harnais == "vibe":
            for session, _, _, meta, liste in agents_vibe(racine, [ident]):
                if session == ident or meta.get("parentAgentId") == ident:
                    resultat.append((("vibe", session), liste))
        elif harnais == "antigravity":
            for root, agent, _, _, liste in agents_antigravity(racine, [ident]):
                if root == ident or agent == ident:
                    # clé par conversation : la même, lue dans deux racines, n'est comptée qu'une fois
                    resultat.append((("antigravity", root if agent == "MAIN" else agent), liste))
    except SystemExit as erreur:  # tarif inconnu d'un modèle Vibe : la session est signalée, la mesure continue
        signalements.append(f"Session {harnais} {ident} non lue : {erreur}")
        return []
    except (OSError, ValueError) as erreur:  # journal illisible (dont non UTF-8) : signalé, la mesure continue
        signalements.append(f"Session {harnais} {ident} non lue : {type(erreur).__name__}.")
        return []
    return resultat


def _candidats_repli(harnais: str, worktree: str, racines: dict[str, Path | list[Path]]) -> list[tuple[str, datetime]]:
    """Sessions du harnais dont le dossier de travail est le worktree : ``[(identifiant, début), ...]``."""
    return [c for r in _racines_harnais(harnais, racines) if r.is_dir() for c in _candidats_racine(harnais, worktree, r)]


def _candidats_racine(harnais: str, worktree: str, racine: Path) -> list[tuple[str, datetime]]:
    trouves: list[tuple[str, datetime]] = []
    if harnais == "claude":
        dossier = dossier_transcriptions(Path(worktree), racine)
        for fichier in sorted(dossier.glob("*.jsonl")) if dossier.is_dir() else []:
            try:
                liste = appels(fichier, details=True)
            except (OSError, ValueError):  # transcription illisible : pas candidate au repli
                continue
            cwd = next((a["cwd"] for a in liste if a.get("cwd")), None)
            debut = _instant_aware(liste[0]["ts"]) if liste else None
            if debut and _sous_chemin(cwd, worktree):
                trouves.append((fichier.stem, debut))
    elif harnais == "vibe":
        for dossier in sorted(p for p in racine.iterdir() if p.is_dir()):
            try:
                meta = json.loads((dossier / "meta.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not isinstance(meta, dict):
                continue
            environnement = meta.get("environment") if isinstance(meta.get("environment"), dict) else {}
            debut = _instant_aware(meta.get("start_time"))
            if debut and _sous_chemin(environnement.get("working_directory"), worktree):
                trouves.append((dossier.name, debut))
    elif harnais == "antigravity":
        resumes = _workspaces_resumes_antigravity(racine)
        for dossier in sorted(p for p in racine.iterdir() if p.is_dir()):
            transcript = dossier / ".system_generated" / "logs" / "transcript.jsonl"
            if not transcript.is_file():
                continue
            espaces = set(resumes.get(dossier.name, set())) | {_norm_chemin(Path(w)) for w in _lire_liens_antigravity(transcript)["workspaces"]}
            liste = appels_antigravity(dossier)
            debut = _instant_aware(liste[0]["ts"]) if liste else None
            if debut and any(_sous_chemin(w, worktree) for w in espaces):
                trouves.append((dossier.name, debut))
    return trouves


def cout_par_story(manifestes: list[dict], racines: dict[str, Path | list[Path]]) -> tuple[list[dict], list[str]]:
    """Lignes de ``par-story.csv`` (une par story, harnais et rôle) et signalements.

    Passe 1 : les sessions nommées par les manifestes (``rattachement = manifeste``). Passe 2 : pour chaque appel,
    les sessions du même harnais non nommées ailleurs, dont le dossier de travail est le worktree de l'appel et qui
    commencent dans [debut, fin] (``rattachement = repli``). Une session n'est comptée qu'une fois.
    """
    signalements: list[str] = []
    vus: set[tuple] = set()
    groupes: dict[tuple[str, str, str], dict] = {}
    nommees = {(m["harnais"], ident) for m in manifestes for ident in m["sessions"]}
    candidats: dict[tuple[str, str], list[tuple[str, datetime]]] = {}  # un balayage des journaux par harnais et worktree

    def groupe(m: dict) -> dict:
        return groupes.setdefault(
            (m["story"], m["harnais"], m["role"]),
            {"appels": 0, "cout": 0.0, "sessions": set(), "incidents": 0, "repli": False},
        )

    def compter(m: dict, ident: str, repli: bool) -> None:
        g = groupe(m)
        for cle, liste in _lire_session_appel(m["harnais"], ident, racines, signalements):
            if cle in vus:
                continue
            vus.add(cle)
            g["cout"] += couts(liste, strict_prix=False)["cout"]
            g["sessions"].add((m["harnais"], ident))
            g["repli"] = g["repli"] or repli

    for m in manifestes:
        g = groupe(m)
        g["appels"] += 1
        g["incidents"] += 1 if m["incident"] else 0
        if m["harnais"] == "copilot":
            signalements.append("Harnais copilot : aucun lecteur de session, coût non mesuré (compté à 0).")
        for ident in m["sessions"]:
            compter(m, ident, repli=False)
    # Appel le plus récent d'abord : une session qui démarre à la fin exacte d'un appel et au début du suivant
    # revient au suivant.
    for m in sorted(manifestes, key=lambda x: x["debut"] or datetime.min.replace(tzinfo=UTC), reverse=True):
        if not (m["worktree"] and m["debut"] and m["fin"]):
            continue
        cle_candidats = (m["harnais"], m["worktree"])
        if cle_candidats not in candidats:
            candidats[cle_candidats] = _candidats_repli(m["harnais"], m["worktree"], racines)
        for ident, debut in candidats[cle_candidats]:
            if (m["harnais"], ident) in nommees or not (m["debut"] <= debut <= m["fin"]):
                continue
            compter(m, ident, repli=True)
    lignes = []
    for (story, harnais, role), g in sorted(groupes.items()):
        lignes.append(
            {
                "story": story,
                "harnais": harnais,
                "role": role,
                "appels": g["appels"],
                "cout_usd": round(g["cout"], 4),
                "sessions": len(g["sessions"]),
                "incidents": g["incidents"],
                "rattachement": "repli" if g["repli"] else "manifeste",
            }
        )
    return lignes, sorted(set(signalements))


def section_par_story(lignes: list[dict]) -> list[str]:
    """Section ``## Par story, tous harnais`` de resume.md : une ligne par rôle, un total par story."""
    sortie = ["## Par story, tous harnais", "", LIGNE_QUOTA, ""]
    sortie += ["| Story | Harnais | Rôle | Appels | Coût (USD) | Sessions | Incidents | Rattachement |", "|---|---|---|---:|---:|---:|---:|---|"]
    for story in sorted({l["story"] for l in lignes}):
        sous = [l for l in lignes if l["story"] == story]
        for l in sous:
            sortie.append(
                f"| {story} | {l['harnais']} | {l['role']} | {l['appels']} | {l['cout_usd']:.4f} | {l['sessions']} | {l['incidents']} | {l['rattachement']} |"
            )
        sortie.append(
            f"| **Total {story}** | | | {sum(l['appels'] for l in sous)} | **{sum(l['cout_usd'] for l in sous):.4f}** | "
            f"{sum(l['sessions'] for l in sous)} | {sum(l['incidents'] for l in sous)} | |"
        )
    return sortie


def main_appels(options: argparse.Namespace) -> int:
    dossier: Path = options.appels
    if not dossier.is_dir():
        print(f"Aucun dossier d'appels sous {dossier}", file=sys.stderr)
        return 1
    manifestes, signalements = lire_manifestes(dossier)
    racines = {
        "claude": options.racine,
        "vibe": options.vibe if options.vibe is not None else _home_vibe() / "logs" / "session" / "unified",
        "antigravity": options.antigravity if options.antigravity is not None else _racines_antigravity(),
    }
    lignes, plus = cout_par_story(manifestes, racines)
    signalements += plus
    options.out.mkdir(parents=True, exist_ok=True)
    with (options.out / "par-story.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=ENTETES_PAR_STORY)
        writer.writeheader()
        writer.writerows(lignes)
    texte = ["# Coût par story, tous harnais", ""]
    texte += section_par_story(lignes) if lignes else ["## Par story, tous harnais", "", LIGNE_QUOTA, "", "Aucun appel lisible."]
    if signalements:
        texte += ["", "## Signalements", ""] + [f"- {s}" for s in signalements]
    (options.out / "resume.md").write_text("\n".join(texte) + "\n", encoding="utf-8")
    print("\n".join(texte))
    return 0 if lignes else 1


def main(argv: list[str] | None = None, aujourdhui: date | None = None) -> int:
    for flux in (sys.stdout, sys.stderr):
        flux.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    analyseur = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    analyseur.add_argument("--projet", type=Path, default=None, help="dossier du dépôt (défaut : dossier courant)")
    analyseur.add_argument("--racine", type=Path, default=Path.home() / ".claude" / "projects")
    analyseur.add_argument("--session", nargs="*", help="préfixes des sessions à retenir (défaut : toutes)")
    analyseur.add_argument("--filtre", help="motif (regex, insensible à la casse) sur la description des agents")
    analyseur.add_argument(
        "--agent",
        help="ne retenir que les agents dont le type (colonne `type` d'agents.csv : `agentType` Claude Code, "
        "`config_name` du spawn Vibe) vaut NOM, insensible à la casse, comparaison exacte ; cumulable avec --filtre",
    )
    analyseur.add_argument("--out", type=Path, default=Path("mesures-couts"))
    analyseur.add_argument("--mix", choices=sorted(MIX), default=MIX_DEFAUT, help="mix électrique pour l'impact (défaut : USA, choix d'EcoLogits pour Anthropic)")
    analyseur.add_argument("--mix-local", choices=sorted(MIX), default=mo.MIX_LOCAL_DEFAUT,
                           help="mix électrique des appels OpenCode vers un modèle Ollama local (défaut : FRA) ; --mix garde son sens pour le reste")
    analyseur.add_argument("--methode", choices=METHODES, default=METHODE_DEFAUT,
                           help="méthode d'impact : impactia (défaut, entrée comptée, expérimental) ou ecologits (sortie seule)")
    analyseur.add_argument("--car-par-token", type=float, default=2.2, help="caractères par token pour la sortie réestimée (2,2 mesuré, voir bancs/)")
    analyseur.add_argument(
        "--vibe",
        type=Path,
        nargs="?",
        const=Path.home() / ".vibe" / "logs" / "session" / "unified",
        default=None,
        help="mesure aussi les sessions Mistral Vibe sous ce dossier (défaut si --vibe sans valeur : ~/.vibe/logs/session/unified)",
    )
    analyseur.add_argument(
        "--antigravity",
        type=Path,
        nargs="?",
        const=Path.home() / ".gemini" / "antigravity" / "brain",
        default=None,
        help="mesure aussi les sessions Antigravity sous ce dossier (défaut si --antigravity sans valeur : ~/.gemini/antigravity/brain)",
    )
    analyseur.add_argument(
        "--opencode",
        type=Path,
        nargs="?",
        const=mo.base_defaut(),
        default=None,
        help="analyse les sessions OpenCode du projet (--projet = dossier de la session), à lancer seul ; défaut si --opencode "
        "sans valeur : $OPENCODE_DB, sinon ~/.local/share/opencode/opencode.db. Coût lu dans la base, impact paramétrique des modèles hébergés et formule locale des modèles Ollama",
    )
    analyseur.add_argument(
        "--codex",
        nargs="?",
        const="",
        default=None,
        help="analyse les sessions Codex du projet (--projet = dossier de travail de la session), à lancer seul ; défaut si --codex "
        "sans valeur : $CODEX_HOME/sessions, sinon ~/.codex/sessions. Coût en équivalent aux tarifs API OpenAI publics (pas la facture "
        "de l'abonnement), impact indisponible",
    )
    analyseur.add_argument(
        "--appels",
        type=Path,
        default=None,
        metavar="DOSSIER",
        help="coût par story, tous harnais : lit les appel.json (lancer_role.py) sous DOSSIER et rattache les sessions Claude (--racine), "
        "Vibe (--vibe) et Antigravity (--antigravity ; par défaut l'application et la CLI agy, $AGY_BRAIN) à leur story et leur rôle ; à lancer seul ; écrit par-story.csv et resume.md dans --out",
    )
    analyseur.add_argument("--du", type=date_iso, metavar="AAAA-MM-JJ",
                           help="ne retenir que les arbres d'agents dont le premier appel (date locale) est à cette date ou après")
    analyseur.add_argument("--au", type=date_iso, metavar="AAAA-MM-JJ",
                           help="ne retenir que les arbres d'agents dont le premier appel (date locale) est à cette date ou avant")
    analyseur.add_argument("--comparer", nargs=2, type=periode_iso, metavar=("A", "B"),
                           help="compare le coût par arbre de deux périodes AAAA-MM-JJ..AAAA-MM-JJ : section « Avant / après » "
                           "de resume.md et comparaison.json")
    analyseur.add_argument("--avant-apres", type=date_iso, metavar="AAAA-MM-JJ",
                           help="raccourci de --comparer : A = les 30 jours avant la date, B = de la date à aujourd'hui")
    options = analyseur.parse_args(argv)
    if options.appels is not None:
        if options.codex is not None or options.opencode is not None or options.agent or options.filtre or options.session \
                or options.du or options.au or options.comparer or options.avant_apres:
            analyseur.error("--appels se lance seul (seuls --racine, --vibe, --antigravity et --out l'accompagnent)")
        return main_appels(options)
    if options.avant_apres and options.comparer:
        analyseur.error("--comparer et --avant-apres s'excluent")
    if (options.comparer or options.avant_apres) and (options.du or options.au):
        analyseur.error("--du et --au ne se combinent pas avec --comparer ni --avant-apres")
    if options.du and options.au and options.du > options.au:
        analyseur.error("--du est après --au")
    if options.avant_apres:
        aujourdhui = aujourdhui or date.today()
        if options.avant_apres > aujourdhui:
            analyseur.error(f"--avant-apres {options.avant_apres} est dans le futur")
        options.comparer = list(periodes_avant_apres(options.avant_apres, aujourdhui))
    if (options.comparer or options.du or options.au) and (options.codex is not None or options.opencode is not None):
        analyseur.error("--du, --au, --comparer et --avant-apres ne s'appliquent pas à --codex ni --opencode")
    projet_explicite = options.projet is not None
    options.projet = options.projet or Path.cwd()
    if options.codex is not None:
        if options.vibe is not None or options.antigravity is not None or options.opencode is not None:
            analyseur.error("--codex se lance seul (pas avec --vibe, --antigravity ni --opencode)")
        if options.agent:
            analyseur.error("--agent ne s'applique pas à --codex : le bilan Codex n'a pas de colonne type")
        return main_codex(options)
    if options.opencode is not None:
        if options.vibe is not None or options.antigravity is not None:
            analyseur.error("--opencode se lance seul (pas avec --vibe, --antigravity ni --codex)")
        if options.agent:
            analyseur.error("--agent ne s'applique pas à --opencode : le bilan OpenCode n'a pas de colonne type")
        return main_opencode(options)
    global CARACTERES_PAR_TOKEN
    CARACTERES_PAR_TOKEN = options.car_par_token
    dossier = dossier_transcriptions(options.projet, options.racine)
    if options.vibe is None and options.antigravity is None and not dossier.is_dir():
        print(f"Aucune transcription sous {dossier}", file=sys.stderr)
        return 1
    if options.vibe is not None and not options.vibe.is_dir():
        print(f"Aucun dossier de sessions Vibe sous {options.vibe}", file=sys.stderr)
        return 1
    if options.antigravity is not None and not options.antigravity.is_dir():
        print(f"Aucun dossier de sessions Antigravity sous {options.antigravity}", file=sys.stderr)
        return 1
    jours_conserves, _ = retention.periode(options.racine.parent)
    avertissements: list[str] = []
    if dossier.is_dir():
        vieille = retention.plus_vieille(dossier)
        if vieille is not None and (time.time() - vieille) / 86400 > jours_conserves - retention.MARGE_JOURS:
            perte = datetime.fromtimestamp(vieille).date() + timedelta(days=jours_conserves)
            print(retention.avertissement_ancienne(jours_conserves, perte), file=sys.stderr)
    limite = retention.horizon(jours_conserves, aujourdhui or date.today())
    debuts = [options.du] if options.du else [p[0] for p in options.comparer or []]
    for debut in sorted(d for d in debuts if d < limite)[:1]:
        message = retention.avertissement_periode(jours_conserves, debut, limite)
        print(message, file=sys.stderr)
        avertissements.append(message)
    motif = re.compile(options.filtre, re.IGNORECASE) if options.filtre else None
    options.out.mkdir(parents=True, exist_ok=True)
    lignes = []
    par_modele: dict = defaultdict(lambda: {g: {"min": 0.0, "max": 0.0} for g in GRANDEURS})
    identifiants: set[str] = set()
    retenus = []
    transcriptions: set[Path] = set()  # fils Claude Code : seuls suivis pour les changements de modèle
    changements: list[dict] = []
    if dossier.is_dir():
        for session, ident, chemin, meta in agents_du_projet(dossier, options.session):
            if motif and not motif.search(str(meta.get("description", ""))):
                continue
            liste = appels(chemin)
            if liste:
                retenus.append((session, ident, chemin, meta, liste))
                transcriptions.add(chemin)
    if options.vibe is not None:
        for session, ident, chemin, meta, liste in agents_vibe(options.vibe, options.session):
            if motif and not motif.search(str(meta.get("description", ""))):
                continue
            if liste:
                retenus.append((session, ident, chemin, meta, liste))
    if options.antigravity is not None:
        for session, ident, chemin, meta, liste in agents_antigravity(
            options.antigravity, options.session, projet=options.projet if projet_explicite else None
        ):
            if motif and not motif.search(str(meta.get("description", ""))):
                continue
            if liste:
                retenus.append((session, ident, chemin, meta, liste))
    retenus, doublons = dedoublonner(retenus)
    appels_comptes: list[dict] = []
    non_chiffres_total = {"appels": 0, "entree": 0, "lu": 0, "sortie": 0, "tokens": 0, "modeles": set()}
    agent_filtre = options.agent.lower() if options.agent else None
    premiers_ts: dict[tuple[str, str], str] = {}
    chemins_agents: dict[tuple[str, str], Path] = {}
    for session, ident, chemin, meta, liste, tous in retenus:
        chemins_agents[(session[:8], ident[-8:])] = chemin
        description = str(meta.get("description", ""))
        c = couts(tous, {a["id"] for a in liste})
        imp = impact_appels(liste, options.mix, options.methode)
        # L'appel « journal-élagué » de Vibe cumule les tours perdus : il ne dit rien du contexte
        # d'une requête (pic de 24 M sur une session réelle à 31 k de contexte). Contexte inconnu : 0.
        ctxs = [
            a["entree"] + a["ecrit_5m"] + a["ecrit_1h"] + a["lu"] for a in liste if not a.get("elague")
        ] or [0]
        familles = sorted({a["fam"] for a in liste})
        premiers_ts[(session[:8], ident[-8:])] = liste[0]["ts"]
        type_agent = str(meta.get("agentType", ""))
        lignes.append(
            {
                "session": session[:8],
                "agent": ident[-8:],
                "parent": str(meta.get("parentAgentId") or "")[-8:],
                "profondeur": meta.get("spawnDepth", ""),
                "type": type_agent,
                "description": description[:60],
                "jour": liste[0]["ts"][:10],
                "modele": "+".join(familles),
                "effort": "+".join(sorted({a["effort"] for a in liste if a.get("effort")})),
                "appels": len(liste),
                "duree_min": round((instant(liste[-1]["ts"]) - instant(liste[0]["ts"])).total_seconds() / 60, 1),
                "premier_ctx": ctxs[0],
                "pic_ctx": max(ctxs),
                "ecrit_5m": sum(a["ecrit_5m"] for a in liste),
                "ecrit_1h": sum(a["ecrit_1h"] for a in liste),
                "lu": sum(a["lu"] for a in liste),
                "sortie_declaree": sum(a["sortie_declaree"] for a in liste),
                "sortie_estimee": sum(a["sortie"] for a in liste),
                "cout_usd": round(c["cout"], 4),
                "part_ecriture": round(c["parts"]["ecriture"] / c["cout"], 3) if c["cout"] else 0,
                "part_lecture": round(c["parts"]["lecture"] / c["cout"], 3) if c["cout"] else 0,
                "part_sortie": round(c["parts"]["sortie"] / c["cout"], 3) if c["cout"] else 0,
                "expirations": c["expirations"],
                "cout_reecriture_usd": round(c["reecriture"], 4),
                "cout_autre_ttl_usd": round(c["contrefactuel"], 4),
                "methode_impact": options.methode,
                **{f"{g}_{b}": float(f"{imp[g][b]:.4g}") for g in GRANDEURS for b in ("min", "max")},
            }
        )
        # --agent : la ligne reste dans `lignes` (structure des arbres), mais seuls les agents retenus
        # alimentent agents.csv, les totaux et resume.md.
        if agent_filtre is not None and type_agent.lower() != agent_filtre:
            continue
        nc = c["non_chiffres"]
        if nc["appels"]:
            for k in ("appels", "entree", "lu", "sortie", "tokens"):
                non_chiffres_total[k] += nc[k]
            non_chiffres_total["modeles"].update(nc["modeles"])
        appels_comptes.extend(liste)
        if chemin in transcriptions:
            changements += [
                {"session": session[:8], "agent": ident[-8:], **{k: v for k, v in x.items() if k != "id"}}
                for x in changements_modele(chemin, tous, principal=ident == "MAIN", comptes={a["id"] for a in liste})
            ]
        identifiants |= {a["modele"] for a in liste}
        est_main = ident == "MAIN"
        for fam in {a["fam"] for a in liste}:
            part = impact_appels([a for a in liste if a["fam"] == fam], options.mix, options.methode)
            for g in GRANDEURS:
                for b in ("min", "max"):
                    par_modele[(est_main, fam)][g][b] += part[g][b]
    lignes_retenues = [l for l in lignes if agent_filtre is None or str(l["type"]).lower() == agent_filtre]
    if not lignes and agent_filtre is None:
        print("Aucun agent retenu.", file=sys.stderr)
        return 1
    if agent_filtre is not None and not lignes_retenues:
        print(f"Aucun agent de type `{options.agent}` retenu.", file=sys.stderr)
    with (options.out / "agents.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=ENTETES_AGENTS)
        writer.writeheader()
        writer.writerows(lignes_retenues)
    with (options.out / "branches.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(ENTETES_BRANCHES)
        for l in lignes_retenues:
            chemin = chemins_agents.get((l["session"], l["agent"]))
            writer.writerow([l["session"], l["agent"], branche_agent(chemin) if chemin else ""])

    index = {(l["session"], l["agent"]): l for l in lignes}
    # Parent dont tous les appels sont rattachés à une autre session (dédoublonnage) : on le cherche là.
    par_agent = {l["agent"]: l for l in lignes if l["type"] != "MAIN"}

    def racine(l):
        vus = 0
        while l["profondeur"] not in (0, 1, "") and l["parent"] and vus < 10:
            parent = index.get((l["session"], l["parent"])) or par_agent.get(l["parent"])
            if parent is None:
                break
            l, vus = parent, vus + 1
        return l

    arbres: dict = defaultdict(list)
    # Membres : les seuls agents retenus (--agent) ; la structure (racine) est cherchée dans toutes les lignes.
    for l in lignes_retenues:
        if l["type"] == "MAIN":
            continue
        r = racine(l)
        arbres[(r["session"], r["agent"])].append(l)
    lignes_arbres = []
    arbres_stats = []
    for (session, agent), membres in arbres.items():
        tete = index[(session, agent)]
        arbres_stats.append(
            {
                "date": date_locale_arbre(premiers_ts[(session, agent)]),
                "appels": sum(m["appels"] for m in membres),
                "cout_usd": sum(m["cout_usd"] for m in membres),
                "agents": [(m["type"], m["cout_usd"]) for m in membres],
            }
        )
        cout = sum(m["cout_usd"] for m in membres)
        # Racine absente des membres (--agent l'a écartée) : sa part du coût des seuls agents retenus
        # ne veut rien dire et dépasserait 100 %.
        part_racine = (
            round(tete["cout_usd"] / cout, 3)
            if cout and len(membres) > 1 and any(m is tete for m in membres)
            else ""
        )
        lignes_arbres.append(
            {
                "session": session,
                "racine": agent,
                "description": tete["description"],
                "jour": tete["jour"],
                "modele": tete["modele"],
                "agents": len(membres),
                "profondeur_max": max(int(m["profondeur"] or 0) for m in membres),
                "appels": sum(m["appels"] for m in membres),
                "pic_ctx": max(m["pic_ctx"] for m in membres),
                "cout_usd": round(cout, 3),
                "part_racine": part_racine,
                "expirations": sum(m["expirations"] for m in membres),
                "cout_reecriture_usd": round(sum(m["cout_reecriture_usd"] for m in membres), 3),
                "cout_autre_ttl_usd": round(sum(m["cout_autre_ttl_usd"] for m in membres), 3),
                **{
                    f"{g}_{b}": float(f"{sum(m[f'{g}_{b}'] for m in membres):.4g}")
                    for g in ("energie_wh", "gwp_gco2e", "eau_l")
                    for b in ("min", "max")
                },
            }
        )
    if options.du or options.au:
        lignes_arbres = [
            l for l, s in zip(lignes_arbres, arbres_stats)
            if (not options.du or s["date"] >= options.du) and (not options.au or s["date"] <= options.au)
        ]
    changements.sort(key=lambda c: instant(c["heure"]))
    anciens = tarifs_anciens(a["modele"] for a in appels_comptes if a.get("source") != "vibe-alias-inconnu")
    for modele, cle in anciens:
        print(avertissement_version(modele, cle), file=sys.stderr)
    comparaison = None
    if options.comparer:
        comparaison = comparer_periodes(arbres_stats, *options.comparer)
        if avertissements:
            comparaison["avertissements"] = avertissements
        if changements:
            comparaison["changements_modele"] = changements
        (options.out / "comparaison.json").write_text(
            json.dumps(comparaison, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    if lignes_arbres:
        with (options.out / "arbres.csv").open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(lignes_arbres[0]))
            writer.writeheader()
            writer.writerows(lignes_arbres)
    non_estimes = impact_non_estime(appels_comptes, options.methode)
    non_chiffres = {**non_chiffres_total, "modeles": sorted(non_chiffres_total["modeles"])}
    tokens_total = sum(a["entree"] + a["ecrit_5m"] + a["ecrit_1h"] + a["lu"] + a["sortie"] for a in appels_comptes)
    resume(options.out, options.projet, lignes_retenues, lignes_arbres, par_modele, options.mix, hors_liste(identifiants), doublons,
           bool(options.session or options.filtre or options.agent), options.methode, non_estimes=non_estimes, non_chiffres=non_chiffres,
           tokens_total=tokens_total, agent=options.agent, comparaison=comparaison, changements=changements, anciens=anciens)
    # Tableau par agent sur la sortie standard.
    print(f"{'session':8} {'agent':8} {'modèle':7} {'appels':>6} {'min':>6} {'1er ctx':>8} {'pic':>7} {'exp':>3} {'coût $':>8} {'gCO2e':>11}  description")
    for l in lignes_retenues:
        print(
            f"{l['session']:8} {l['agent']:8} {l['modele']:7} {l['appels']:6d} {l['duree_min']:6.1f} "
            f"{l['premier_ctx'] / 1000:6.1f} k {l['pic_ctx'] / 1000:5.0f} k {l['expirations']:3d} {l['cout_usd']:8.3f} {fourchette(l['gwp_gco2e_min'], l['gwp_gco2e_max'], 1):>11}  {l['description']}"
        )
    gwp_bas, gwp_haut = (sum(l[f"gwp_gco2e_{b}"] for l in lignes_retenues) for b in ("min", "max"))
    nrj_bas, nrj_haut = (sum(l[f"energie_wh_{b}"] for l in lignes_retenues) for b in ("min", "max"))
    eau_bas, eau_haut = (sum(l[f"eau_l_{b}"] for l in lignes_retenues) for b in ("min", "max"))
    print(
        f"\nTotal : {sum(l['cout_usd'] for l in lignes_retenues):.2f} $ sur {len(lignes_retenues)} agents. "
        f"Impact ({NOM_METHODE[options.methode]}, mix {options.mix}) : {fourchette(gwp_bas, gwp_haut, 0)} gCO2e, "
        f"{fourchette(nrj_bas, nrj_haut, 0)} Wh, {fourchette(eau_bas, eau_haut, 1)} L d'eau. Détail : {options.out}/"
    )
    if non_chiffres["tokens"]:
        part_nc = f" ({non_chiffres['tokens'] / tokens_total:.1%})" if tokens_total else ""
        print(
            f"Coût non chiffré (tarif public absent) : {non_chiffres['tokens']:,} tokens{part_nc} sur "
            f"{non_chiffres['appels']} appels ({', '.join(non_chiffres['modeles'])})."
        )
    if non_estimes["tokens"]:
        part_ne = f" ({non_estimes['tokens'] / tokens_total:.1%})" if tokens_total else ""
        print(
            f"Impact non estimé (absent d'EcoLogits) : {non_estimes['tokens']:,} tokens{part_ne} sur "
            f"{non_estimes['appels']} appels ({', '.join(non_estimes['modeles'])})."
        )
    if comparaison is not None:
        print("\n".join(section_avant_apres(comparaison)))
    return 0


NOM_METHODE = {"impactia": "ImpactIA, expérimental", "ecologits": "EcoLogits, sortie seule"}
MISE_EN_GARDE_ENTREE = {
    "impactia": "- L'entrée compte par la durée de prefill (serveur, réseau, fabrication ; pas l'énergie GPU, que la PR ne "
    "modélise pas). Lecture du cache : 0 en borne basse (le KV cache n'est pas recalculé), prefill complet en borne haute ; "
    "la fourchette porte donc surtout cette incertitude. `--methode ecologits` : sortie seule, comme EcoLogits.",
    "ecologits": "- Seuls les tokens de **sortie** comptent, comme dans EcoLogits : ni l'entrée ni le cache n'ont d'impact "
    "dans ce modèle. Or le cache fait environ 85 % du coût en dollars : l'empreinte n'est pas proportionnelle au coût. "
    "`--methode impactia` (défaut) compte l'entrée.",
}


def resume(
    dossier: Path, projet: Path, lignes: list[dict], arbres: list[dict], par_modele: dict, mix: str, replis: list[str] | None = None, doublons: int = 0,
    partiel: bool = False, methode: str = METHODE_DEFAUT, *, non_estimes: dict | None = None, non_chiffres: dict | None = None,
    tokens_total: int = 0, agent: str | None = None, comparaison: dict | None = None,
    changements: list[dict] | None = None, anciens: list[tuple[str, str]] | None = None,
) -> None:
    sous = [l for l in lignes if l["type"] != "MAIN"]
    main_ = [l for l in lignes if l["type"] == "MAIN"]
    sortie = [f"# Coût des agents : {projet.resolve().name}", ""]
    sortie.append(f"Sortie réestimée à {CARACTERES_PAR_TOKEN} caractères par token (réflexion masquée non comptée).")
    if doublons:
        sortie.append(
            f"{doublons} appels dédoublonnés : sessions reprises ou redémarrées qui recopient les réponses "
            "d'une autre (même message.id), comptées une seule fois, dans leur session d'origine."
        )
    if partiel:
        sortie.append(
            "Sélection partielle (--session, --filtre ou --agent) : le dédoublonnage ne porte que sur les transcriptions "
            "retenues, une réponse recopiée compte dans la session retenue ; les totaux de plusieurs sélections "
            "ne s'additionnent pas."
        )
    if agent and not lignes:
        sortie.append(f"Aucun agent de type `{agent}` dans les transcriptions retenues.")
    sortie.append("")
    sortie.append("| Périmètre | Agents | Coût | Écriture | Lecture | Sortie | Expirations | Coût avec l'autre TTL |")
    sortie.append("|---|---|---|---|---|---|---|---|")
    for nom, groupe in (("Sessions principales", main_), ("Sous-agents", sous)):
        if not groupe:
            continue
        cout = sum(l["cout_usd"] for l in groupe) or 1e-9
        ecr = sum(l["cout_usd"] * l["part_ecriture"] for l in groupe)
        lec = sum(l["cout_usd"] * l["part_lecture"] for l in groupe)
        sor = sum(l["cout_usd"] * l["part_sortie"] for l in groupe)
        sortie.append(
            f"| {nom} | {len(groupe)} | {cout:.2f} $ | {ecr / cout:.0%} | {lec / cout:.0%} | {sor / cout:.0%} "
            f"| {sum(l['expirations'] for l in groupe)} | {sum(l['cout_autre_ttl_usd'] for l in groupe):.2f} $ |"
        )
    gros = [a for a in arbres if a["agents"] > 1]
    if gros:
        couts_ = sorted(a["cout_usd"] for a in gros)
        p90 = couts_[min(len(couts_) - 1, int(0.9 * len(couts_)))]
        sortie += ["", "## Arbres d'agents de plus d'un agent (racine de profondeur 1 et descendants)", ""]
        sortie.append("| Arbres | Coût médian | Coût P90 | Appels médians | Pic médian | Part médiane de la racine | Expirations médianes |")
        sortie.append("|---|---|---|---|---|---|---|")
        sortie.append(
            f"| {len(gros)} | {mediane(couts_):.2f} $ | {p90:.2f} $ | {mediane([a['appels'] for a in gros]):.0f} "
            f"| {mediane([a['pic_ctx'] for a in gros]) / 1000:.0f} k | {mediane([a['part_racine'] for a in gros]):.0%} "
            f"| {mediane([a['expirations'] for a in gros]):.0f} |"
        )
    if agent:
        sortie += ["", f"## Agent `{agent}` par story", ""]
        if arbres:
            couts_agent = sorted(a["cout_usd"] for a in arbres)
            p90_agent = couts_agent[min(len(couts_agent) - 1, int(0.9 * len(couts_agent)))]
            sortie.append("| Arbres | Coût médian | Coût P90 | Appels médians |")
            sortie.append("|---|---|---|---|")
            sortie.append(
                f"| {len(arbres)} | {mediane(couts_agent):.2f} $ | {p90_agent:.2f} $ "
                f"| {mediane([a['appels'] for a in arbres]):.0f} |"
            )
        else:
            sortie.append(f"Aucun arbre ne contient d'agent de type `{agent}`.")
    if sous:
        sortie += ["", "## Contexte du premier appel des sous-agents, par jour (médiane)", ""]
        sortie.append("| Jour | Sous-agents | Premier contexte médian | Pic médian |")
        sortie.append("|---|---|---|---|")
        for jour in sorted({l["jour"] for l in sous}):
            s = [l for l in sous if l["jour"] == jour]
            sortie.append(f"| {jour} | {len(s)} | {mediane([l['premier_ctx'] for l in s]) / 1000:.1f} k | {mediane([l['pic_ctx'] for l in s]) / 1000:.0f} k |")
    sortie += section_derapage(sous)
    sortie += section_changements(changements or [])
    sortie += ["", f"## Impact environnemental ({NOM_METHODE[methode]})", ""]
    if methode == "impactia":
        sortie.append(
            f"Estimation en fourchette min-max, mix électrique {mix}, méthode ImpactIA **expérimentale**, d'après la PR "
            "[EcoLogits #259](https://github.com/mlco2/ecologits/pull/259) non fusionnée (docs/impact-input-impactia.md), "
            "sur les données [EcoLogits](https://ecologits.ai/latest/methodology/llm_inference/) du 2026-10-14."
        )
    else:
        sortie.append(
            f"Estimation en fourchette min-max, mix électrique {mix}, méthodologie "
            "[EcoLogits](https://ecologits.ai/latest/methodology/llm_inference/) (données du 2026-10-14)."
        )
    sortie.append("")
    sortie.append("| Périmètre | Énergie | GWP (usage + fabrication) | Eau |")
    sortie.append("|---|---|---|---|")
    for nom, groupe in (("Sessions principales", main_), ("Sous-agents", sous), ("Total", lignes)):
        if not groupe:
            continue
        v = {g: tuple(sum(l[f"{g}_{b}"] for l in groupe) for b in ("min", "max")) for g in ("energie_wh", "gwp_gco2e", "eau_l")}
        sortie.append(
            f"| {nom} | {fourchette(*v['energie_wh'], 1)} Wh | {fourchette(*v['gwp_gco2e'], 1)} gCO2e "
            f"| {fourchette(*v['eau_l'], 2)} L |"
        )
    gros_impact = [a for a in arbres if a["agents"] > 1]
    if gros_impact:
        sortie += ["", ("Médiane par arbre d'agents de plus d'un agent : "
                   f"{fourchette(mediane([a['energie_wh_min'] for a in gros_impact]), mediane([a['energie_wh_max'] for a in gros_impact]), 1)} Wh, "
                   f"{fourchette(mediane([a['gwp_gco2e_min'] for a in gros_impact]), mediane([a['gwp_gco2e_max'] for a in gros_impact]), 1)} gCO2e, "
                   f"{fourchette(mediane([a['eau_l_min'] for a in gros_impact]), mediane([a['eau_l_max'] for a in gros_impact]), 2)} L.")]
    total_gwp = sum(m["gwp_gco2e"]["max"] + m["gwp_gco2e"]["min"] for m in par_modele.values()) or 1e-9
    familles = sorted({fam for (_, fam) in par_modele})
    sortie += ["", "| Modèle | Part du GWP (moyenne min-max) | GWP |", "|---|---|---|"]
    for fam in sorted(familles, key=lambda f: -sum(par_modele[(m, f)]["gwp_gco2e"]["max"] for m in (True, False) if (m, f) in par_modele)):
        bas = sum(par_modele[(m, fam)]["gwp_gco2e"]["min"] for m in (True, False) if (m, fam) in par_modele)
        haut = sum(par_modele[(m, fam)]["gwp_gco2e"]["max"] for m in (True, False) if (m, fam) in par_modele)
        sortie.append(f"| {fam} | {(bas + haut) / total_gwp:.0%} | {fourchette(bas, haut, 1)} gCO2e |")
    sortie += [
        "",
        "Mises en garde :",
        "",
        MISE_EN_GARDE_ENTREE[methode],
        "- La réflexion masquée n'est pas dans les tokens comptés : l'estimation est une borne basse.",
        ("- Les paramètres des modèles Anthropic ne sont pas publiés ; EcoLogits les estime et le signale "
        "(avertissement « architecture non publiée »), d'où la fourchette. "
        "Latence : formule de repli ML.ENERGY (pas de mesure)."),
        (f"- Mix électrique {mix} (USA : choix d'EcoLogits pour Anthropic) ; changez-le avec `--mix`. "
        "La fabrication du matériel est incluse dans le GWP, pas dans l'eau."),
    ]
    if replis:
        sortie.append(
            "- Modèles absents de la table du script, estimés avec les paramètres de leur famille : "
            + ", ".join(f"`{m}`" for m in replis) + "."
        )
    sortie += [f"- {avertissement_version(f'`{m}`', f'`{cle}`')}" for m, cle in anciens or []]
    if non_chiffres and non_chiffres.get("tokens"):
        part_nc = f" ({non_chiffres['tokens'] / tokens_total:.1%} des tokens)" if tokens_total else ""
        sortie.append(
            f"- Coût non chiffré (tarif public absent) : {non_chiffres['tokens']:,} tokens{part_nc} sur "
            f"{non_chiffres['appels']} appels : " + ", ".join(f"`{m}`" for m in non_chiffres["modeles"]) + "."
        )
    if non_estimes and non_estimes.get("tokens"):
        part_ne = f" ({non_estimes['tokens'] / tokens_total:.1%} des tokens)" if tokens_total else ""
        sortie.append(
            f"- Impact environnemental non estimé (modèles absents d'EcoLogits) : {non_estimes['tokens']:,} tokens{part_ne} sur "
            f"{non_estimes['appels']} appels : " + ", ".join(f"`{m}`" for m in non_estimes["modeles"]) + "."
        )
    if comparaison is not None:
        sortie += section_avant_apres(comparaison)
    (dossier / "resume.md").write_text("\n".join(sortie) + "\n", encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
