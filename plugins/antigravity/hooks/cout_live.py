"""Hook PostInvocation Antigravity : affiche le coût live de la session sans envoyer de tokens au modèle.

Lit ``transcriptPath`` fourni sur stdin, calcule le coût estimé à partir de ``donnees/tarifs.json``
embarqué dans le plugin, et renvoie un bloc ``metadata.user_markdown`` (``systemMessage: ""``).
Échoue toujours ouvert (JSON vide) en cas d'erreur afin de ne jamais bloquer un tour.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

VIDE = "{}"
TARIFS_PATH = Path(__file__).resolve().parent.parent / "donnees" / "tarifs.json"
EFFORT_RE = re.compile(r"-(low|medium|high|xhigh|max)$", re.IGNORECASE)


def _charger_prix() -> tuple[dict, dict]:
    try:
        data = json.loads(TARIFS_PATH.read_text(encoding="utf-8"))
        return data["prix"]["modeles"], data["prix"]["familles"]
    except Exception:
        return {}, {}


def _tarif(modele: str, modeles: dict, familles: dict) -> dict | None:
    candidats = [k for k in modeles if modele.startswith(k) and not modele[len(k) : len(k) + 1].isdigit()]
    if candidats:
        return modeles[max(candidats, key=len)]
    bas = modele.lower()
    for fam, t in familles.items():
        if fam in bas:
            return t
    return None


def _calculer(chemin: Path, modeles: dict, familles: dict) -> dict | None:
    if not chemin.is_file():
        return None
    appels = 0
    pic = 0
    cout = 0.0
    non_chiffre = False
    dernier_modele = ""
    for ligne in chemin.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        if not ligne.strip():
            continue
        try:
            obj = json.loads(ligne)
        except ValueError:
            continue
        if not isinstance(obj, dict) or obj.get("type") not in ("PLANNER_RESPONSE", "CHECKPOINT"):
            continue
        entree = int(obj.get("input_tokens") or 0)
        lu = int(obj.get("cache_read_tokens") or 0)
        sortie = int(obj.get("output_tokens") or 0)
        if entree + lu + sortie <= 0:
            continue
        appels += 1
        pic = max(pic, entree + lu)
        modele = str(obj.get("model") or dernier_modele or "")
        if modele:
            dernier_modele = modele
        t = _tarif(modele, modeles, familles) if modele else None
        if t is None:
            non_chiffre = True
        else:
            cout += (entree * t["entree"] + lu * t["lecture"] + sortie * t["sortie"]) / 1_000_000
    if appels == 0:
        return None
    m_eff = EFFORT_RE.search(dernier_modele)
    effort = m_eff.group(1).lower() if m_eff else None
    return {
        "appels": appels,
        "pic": pic,
        "cout": cout,
        "non_chiffre": non_chiffre,
        "modele": dernier_modele,
        "effort": effort,
    }


def main() -> int:
    try:
        return _main()
    except Exception:
        sys.stdout.write(VIDE)
        return 0


def _main() -> int:
    try:
        brut = sys.stdin.read()
        payload = json.loads(brut) if brut.strip() else {}
    except Exception:
        sys.stdout.write(VIDE)
        return 0

    conv_id = payload.get("conversationId") or ""
    root_id = payload.get("rootConversationId") or ""
    # Afficher uniquement sur la conversation principale (pas sur chaque sous-agent).
    if root_id and conv_id and root_id != conv_id:
        sys.stdout.write(VIDE)
        return 0
    # Sur PreInvocation, uniquement au début du tour (invocationNum == 0).
    if payload.get("hookEventName") == "PreInvocation" and int(payload.get("invocationNum") or 0) != 0:
        sys.stdout.write(VIDE)
        return 0

    transcript = Path(payload.get("transcriptPath") or "")
    if not transcript.is_file() and transcript.name == "transcript_full.jsonl":
        alt = transcript.with_name("transcript.jsonl")
        if alt.is_file():
            transcript = alt

    modeles, familles = _charger_prix()
    stats = _calculer(transcript, modeles, familles)
    if not stats:
        sys.stdout.write(VIDE)
        return 0

    # Anti-doublon par nombre d'appels dans le répertoire scratch de la conversation.
    art_dir = payload.get("artifactDirectoryPath")
    etat_path = Path(art_dir) / "scratch" / ".cost_kit_live.json" if art_dir else None
    if etat_path is not None:
        try:
            precedent = json.loads(etat_path.read_text(encoding="utf-8")) if etat_path.is_file() else {}
            if precedent.get("appels") == stats["appels"]:
                sys.stdout.write(VIDE)
                return 0
            etat_path.parent.mkdir(parents=True, exist_ok=True)
            etat_path.write_text(json.dumps({"appels": stats["appels"]}), encoding="utf-8")
        except Exception:
            pass

    prix_txt = f"{stats['cout']:.2f} $" + ("+" if stats["non_chiffre"] else "")
    modele_txt = stats["modele"] or "?"
    ligne = f"`cost-kit` · {stats['appels']} appels · pic {stats['pic'] / 1000:.0f} k · {prix_txt} · `{modele_txt}`"
    out = {
        "injectSteps": [
            {
                "systemMessage": {
                    "systemMessage": "",
                    "metadata": {"user_markdown": ligne},
                }
            }
        ]
    }
    # ensure_ascii=True : garantit un JSON ASCII/UTF-8 valide quel que soit l'encodage console Windows (cp1252/cp850).
    sys.stdout.write(json.dumps(out, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
