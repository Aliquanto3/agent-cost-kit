"""Audit réversible des outils des sous-agents : contexte_fixe.py --proposer, --appliquer, --annuler (story 2.5, 0.36.0)."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "scripts"))
import contexte_fixe as cf
import mesurer_couts as mc

SCRIPT = RACINE / "scripts" / "contexte_fixe.py"
FIN = "2026-12-10T00:00:00Z"
LECTEUR = (
    b"---\n"
    b"name: lecteur\n"
    b"description: lit des fichiers et en fait un resume\n"
    b"tools: Read, Grep, Bash\n"
    b"model: sonnet\n"
    b"---\n"
    b"Tu lis les fichiers demandes et tu les resumes.\n"
    b"tools: cette ligne du corps ne bouge jamais\n"
)
LECTEUR_RESSERRE = LECTEUR.replace(b"tools: Read, Grep, Bash\n", b"tools: Read, Grep\n")


class Banc:
    """Projet, transcriptions et dossier personnel réels sous tmp_path."""

    def __init__(self, tmp_path: Path) -> None:
        self.tmp = tmp_path
        self.projet = tmp_path / "proj"
        self.projet.mkdir()
        self.racine = tmp_path / "racine"
        self.accueil = tmp_path / "accueil"
        self.accueil.mkdir()
        self.out = tmp_path / "out"
        self.dossier = mc.dossier_transcriptions(self.projet, self.racine)
        self.dossier.mkdir(parents=True)
        self.n = 0
        self._ecrire(self.dossier / "aaaa1111.jsonl", [self._appel("main0", [])])

    @staticmethod
    def _appel(mid: str, outils: list[str]) -> dict:
        contenu = [{"type": "tool_use", "id": f"t-{mid}-{k}", "name": o, "input": {}} for k, o in enumerate(outils)]
        return {"type": "assistant", "timestamp": "2026-12-08T10:00:00.000Z",
                "message": {"id": mid, "role": "assistant", "model": "claude-sonnet-5-5",
                            "content": contenu or [{"type": "text", "text": "ok"}],
                            "usage": {"input_tokens": 10, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 5000,
                                      "output_tokens": 20}}}

    @staticmethod
    def _ecrire(chemin: Path, lignes: list[dict]) -> None:
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_text("\n".join(json.dumps(x) for x in lignes) + "\n", encoding="utf-8")

    def executions(self, agent: str | None, nombre: int, outils: list[str]) -> None:
        """``nombre`` exécutions d'un appel chacune ; ``agent`` None : sans .meta.json."""
        sous = self.dossier / "aaaa1111" / "subagents"
        for _ in range(nombre):
            self.n += 1
            ident = f"x{self.n}"
            self._ecrire(sous / f"agent-{ident}.jsonl", [self._appel(f"m{self.n}", outils)])
            if agent is not None:
                (sous / f"agent-{ident}.meta.json").write_text(json.dumps({"agentType": agent}), encoding="utf-8")

    def agent(self, contenu: bytes, nom: str = "lecteur", utilisateur: bool = False) -> Path:
        base = self.accueil if utilisateur else self.projet
        chemin = base / ".claude" / "agents" / f"{nom}.md"
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_bytes(contenu)
        return chemin

    def lancer(self, *extra: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--projet", str(self.projet), "--racine", str(self.racine), "--out", str(self.out),
             "--fin", FIN, "--accueil", str(self.accueil), *extra],
            capture_output=True, text=True, encoding="utf-8", check=False,
        )

    def proposer(self) -> dict:
        r = self.lancer("--proposer")
        assert r.returncode == 0, r.stderr
        return json.loads((self.out / "outils-agents.json").read_text(encoding="utf-8"))

    def sauvegardes(self, utilisateur: bool = False) -> Path:
        return (self.accueil if utilisateur else self.projet) / ".claude" / "cost-kit" / "sauvegardes"


def agent_de(donnees: dict, nom: str) -> dict:
    return next(a for a in donnees["agents"] if a["agent"] == nom)


def fichiers_md(dossier: Path) -> list[Path]:
    return sorted(p for p in dossier.glob("*.md"))


@pytest.fixture
def banc(tmp_path):
    return Banc(tmp_path)


# --- --proposer ------------------------------------------------------------------------------------------------


def test_douze_executions_bash_propose_read_garde(banc):
    banc.agent(LECTEUR)
    banc.executions("lecteur", 12, ["Grep"])
    donnees = banc.proposer()
    p = agent_de(donnees, "lecteur")
    assert p["origine"] == "projet"
    assert p["fichier"] == ".claude/agents/lecteur.md"
    assert (p["executions"], p["appels"]) == (12, 12)
    assert p["proposes_au_retrait"] == ["Bash"]  # Read jamais appelé, mais jamais proposé
    assert p["liste_resserree"] == ["Read", "Grep"]
    assert p["statut"] == "propose"
    # Bash : 1 500 à 4 000 tokens x 12 appels x 0,10 $/Mtok (lecture Sonnet 5.5) x 30/30
    assert p["gain_30j_usd"] == {"min": pytest.approx(0.0018), "max": pytest.approx(0.0048), "estimation": True}
    assert donnees["estimation_gain"]["mesure"] is False
    assert donnees["estimation_gain"]["tailles_schema_tokens"]["Bash"] == [1500, 4000]
    md = (banc.out / "outils-agents.md").read_text(encoding="utf-8")
    assert "| `lecteur` | projet | 12 | `Bash` | 0.0018-0.0048 $ (estimation) |" in md
    assert "aucun usage observé" in md
    assert "inutile" not in md.lower()
    # Sorties dans --out seulement, rien d'écrit dans le projet ni le dossier personnel
    assert sorted(p.name for p in banc.out.iterdir()) == ["outils-agents.json", "outils-agents.md"]
    assert not (banc.projet / ".claude" / "cost-kit").exists()
    assert (banc.projet / ".claude" / "agents" / "lecteur.md").read_bytes() == LECTEUR


def test_huit_executions_rien_propose(banc):
    banc.agent(LECTEUR)
    banc.executions("lecteur", 8, ["Grep"])
    p = agent_de(banc.proposer(), "lecteur")
    assert (p["statut"], p["executions"], p["proposes_au_retrait"], p["gain_30j_usd"]) == ("n_insuffisant", 8, [], None)
    md = (banc.out / "outils-agents.md").read_text(encoding="utf-8")
    assert "Pas assez d'exécutions, n = 8 : rien de proposé." in md


def test_outil_cite_dans_la_consigne_garde(banc):
    banc.agent(LECTEUR.replace(b"Tu lis les fichiers", b"Lance Bash pour git, puis lis les fichiers"))
    banc.executions("lecteur", 12, ["Grep"])
    p = agent_de(banc.proposer(), "lecteur")
    assert (p["proposes_au_retrait"], p["gardes_cites"], p["statut"]) == ([], ["Bash"], "rien_a_retirer")
    r = banc.lancer("--appliquer", "lecteur", "--oui")
    assert r.returncode == 2
    assert "aucun outil sans usage observé" in r.stderr


def test_citation_par_mot_entier():
    assert cf.cite_dans("Utilise Bash.", "Bash") is True
    assert cf.cite_dans("Bashful et sous_Bash", "Bash") is False
    assert cf.cite_dans("outil mcp__srv__lire ici", "mcp__srv__lire") is True


def test_agent_sans_tools_non_modifie(banc):
    contenu = b"---\nname: lecteur\ndescription: tout\n---\nCorps.\n"
    chemin = banc.agent(contenu)
    banc.executions("lecteur", 12, ["Grep"])
    p = agent_de(banc.proposer(), "lecteur")
    assert (p["statut"], p["outils_declares"], p["proposes_au_retrait"]) == ("sans_tools", None, [])
    assert "hérite de tous les outils" in (banc.out / "outils-agents.md").read_text(encoding="utf-8")
    r = banc.lancer("--appliquer", "lecteur", "--oui")
    assert r.returncode == 2
    assert "pas de ligne tools:" in r.stderr
    assert chemin.read_bytes() == contenu


def test_plugin_du_kit_proposition_seule(banc):
    definition = banc.accueil / ".claude/plugins/cache/agent-cost-kit/agent-cost-kit/0.35.0/agents/lookup.md"
    definition.parent.mkdir(parents=True)
    contenu = b"---\nname: lookup\ntools: Read, Grep, Glob, Bash\n---\nCherche.\n"
    definition.write_bytes(contenu)
    banc.executions("agent-cost-kit:lookup", 12, ["Grep"])
    p = agent_de(banc.proposer(), "agent-cost-kit:lookup")
    assert p["origine"] == "plugin"
    assert p["fichier"] == "~/.claude/plugins/cache/agent-cost-kit/agent-cost-kit/0.35.0/agents/lookup.md"
    assert p["proposes_au_retrait"] == ["Glob", "Bash"]
    assert p["liste_resserree"] == ["Read", "Grep"]
    md = (banc.out / "outils-agents.md").read_text(encoding="utf-8")
    assert "ne remplacerait pas `agent-cost-kit:lookup`" in md
    assert cf.URL_ISSUES_KIT in md
    r = banc.lancer("--appliquer", "agent-cost-kit:lookup", "--oui")
    assert r.returncode == 2
    assert "agent de plugin" in r.stderr
    assert definition.read_bytes() == contenu
    assert not (banc.projet / ".claude").exists()
    assert not (banc.accueil / ".claude" / "cost-kit").exists()


def test_plugin_sans_definition_liste_des_outils_appeles(banc):
    banc.executions("autre:fouilleur", 10, ["Grep", "Glob"])
    p = agent_de(banc.proposer(), "autre:fouilleur")
    assert (p["origine"], p["statut"], p["liste_resserree"], p["fichier"]) == (
        "plugin", "plugin_sans_base", ["Glob", "Grep", "Read"], None)
    md = (banc.out / "outils-agents.md").read_text(encoding="utf-8")
    assert "Définition du plugin introuvable" in md
    assert "proposer ce resserrement par une issue" not in md


def test_agent_introuvable_et_sans_meta(banc):
    banc.agent(LECTEUR)
    banc.executions("fantome", 12, ["Grep"])
    banc.executions(None, 12, ["Grep"])
    donnees = banc.proposer()
    assert [(a["agent"], a["origine"], a["statut"]) for a in donnees["agents"]] == [("fantome", "introuvable", "introuvable")]
    assert donnees["sans_meta_json"] == 12
    md = (banc.out / "outils-agents.md").read_text(encoding="utf-8")
    assert "12 exécution(s) sans `.meta.json`" in md
    assert banc.lancer("--appliquer", "fantome", "--oui").returncode == 2
    # Les 12 exécutions sans .meta.json ne comptent pas pour lecteur : n = 0
    r = banc.lancer("--appliquer", "lecteur", "--oui")
    assert r.returncode == 2
    assert "n = 0" in r.stderr


def test_aucune_transcription_code_un(tmp_path):
    projet = tmp_path / "vide"
    projet.mkdir()
    for action in (["--proposer"], ["--appliquer", "lecteur"]):
        r = subprocess.run([sys.executable, str(SCRIPT), "--projet", str(projet), "--racine", str(tmp_path / "rien"),
                            "--out", str(tmp_path / "out"), "--accueil", str(tmp_path), *action],
                           capture_output=True, text=True, encoding="utf-8", check=False)
        assert r.returncode == 1
    assert not (tmp_path / "out").exists()


# --- --appliquer / --annuler -----------------------------------------------------------------------------------


def test_sans_oui_aucun_fichier_ecrit(banc):
    chemin = banc.agent(LECTEUR)
    banc.executions("lecteur", 12, ["Grep"])
    r = banc.lancer("--appliquer", "lecteur")
    assert r.returncode == 0, r.stderr
    assert "- tools: Read, Grep, Bash\n+ tools: Read, Grep\n" in r.stdout
    assert "rien n'est écrit" in r.stdout
    assert chemin.read_bytes() == LECTEUR
    assert not (banc.projet / ".claude" / "cost-kit").exists()
    assert not banc.out.exists()


def test_appliquer_puis_annuler_identique_a_l_octet(banc):
    chemin = banc.agent(LECTEUR)
    banc.executions("lecteur", 12, ["Grep"])
    r = banc.lancer("--appliquer", "lecteur", "--oui")
    assert r.returncode == 0, r.stderr
    assert chemin.read_bytes() == LECTEUR_RESSERRE
    sauvegardes = fichiers_md(banc.sauvegardes())
    assert len(sauvegardes) == 1
    assert sauvegardes[0].read_bytes() == LECTEUR
    journal = json.loads((banc.sauvegardes() / "journal.json").read_text(encoding="utf-8"))
    entree = journal["agents"][".claude/agents/lecteur.md"]
    assert (entree["agent"], entree["sauvegarde"], entree["retires"]) == ("lecteur", sauvegardes[0].name, ["Bash"])
    assert entree["empreinte"] == cf._empreinte(LECTEUR_RESSERRE)
    assert sauvegardes[0].name.startswith("lecteur-") and len(sauvegardes[0].name) == len("lecteur-20261220-101500.md")
    r = banc.lancer("--annuler", "lecteur")
    assert r.returncode == 0, r.stderr
    assert chemin.read_bytes() == LECTEUR
    journal = json.loads((banc.sauvegardes() / "journal.json").read_text(encoding="utf-8"))
    assert journal["agents"] == {}
    assert fichiers_md(banc.sauvegardes()) == sauvegardes
    assert not [p for p in chemin.parent.iterdir() if p.name != "lecteur.md"]  # aucun temporaire laissé


def test_deuxieme_appliquer_refuse(banc):
    chemin = banc.agent(LECTEUR)
    banc.executions("lecteur", 12, ["Grep"])
    assert banc.lancer("--appliquer", "lecteur", "--oui").returncode == 0
    r = banc.lancer("--appliquer", "lecteur", "--oui")
    assert r.returncode == 2
    assert "déjà resserré" in r.stderr and "--annuler lecteur" in r.stderr
    assert chemin.read_bytes() == LECTEUR_RESSERRE
    assert len(fichiers_md(banc.sauvegardes())) == 1


def test_fichier_modifie_annuler_refuse_puis_forcer(banc):
    chemin = banc.agent(LECTEUR)
    banc.executions("lecteur", 12, ["Grep"])
    assert banc.lancer("--appliquer", "lecteur", "--oui").returncode == 0
    modifie = LECTEUR_RESSERRE + b"Ajout a la main.\n"
    chemin.write_bytes(modifie)
    journal_avant = (banc.sauvegardes() / "journal.json").read_bytes()
    r = banc.lancer("--annuler", "lecteur")
    assert r.returncode == 2
    assert "modifié depuis l'application" in r.stderr
    assert chemin.read_bytes() == modifie
    assert (banc.sauvegardes() / "journal.json").read_bytes() == journal_avant
    assert len(fichiers_md(banc.sauvegardes())) == 1
    r = banc.lancer("--annuler", "lecteur", "--forcer")
    assert r.returncode == 0, r.stderr
    assert chemin.read_bytes() == LECTEUR
    assert sorted(p.read_bytes() for p in fichiers_md(banc.sauvegardes())) == sorted([LECTEUR, modifie])
    assert json.loads((banc.sauvegardes() / "journal.json").read_text(encoding="utf-8"))["agents"] == {}


def test_crlf_et_bom_conserves(banc):
    original = b"\xef\xbb\xbf" + LECTEUR.replace(b"tools: Read, Grep, Bash", b"tools: [Read,Grep,Bash]").replace(b"\n", b"\r\n")
    chemin = banc.agent(original)
    banc.executions("lecteur", 12, ["Grep"])
    assert banc.lancer("--appliquer", "lecteur", "--oui").returncode == 0
    assert chemin.read_bytes() == original.replace(b"tools: [Read,Grep,Bash]\r\n", b"tools: [Read,Grep]\r\n")
    assert banc.lancer("--annuler", "lecteur").returncode == 0
    assert chemin.read_bytes() == original


def test_reecrire_garde_les_separateurs():
    contenu = b"---\nname: a\ntools:  Bash ,Read,  Grep  \n---\n"
    d = cf.lire_definition(contenu)
    assert d["outils"] == ["Bash", "Read", "Grep"]
    assert cf.reecrire(contenu, d, {"Bash"}) == b"---\nname: a\ntools:  Read,  Grep  \n---\n"
    assert cf.reecrire(contenu, d, {"Grep"}) == b"---\nname: a\ntools:  Bash ,Read  \n---\n"


def test_journal_absent_rien_a_annuler(banc):
    chemin = banc.agent(LECTEUR)
    r = banc.lancer("--annuler", "lecteur")
    assert r.returncode == 2
    assert "rien à annuler" in r.stderr
    assert chemin.read_bytes() == LECTEUR
    assert not (banc.projet / ".claude" / "cost-kit").exists()


def test_journal_illisible_rien_ecrit(banc):
    chemin = banc.agent(LECTEUR)
    banc.executions("lecteur", 12, ["Grep"])
    banc.sauvegardes().mkdir(parents=True)
    (banc.sauvegardes() / "journal.json").write_text("{pas du json", encoding="utf-8")
    for action in (["--annuler", "lecteur"], ["--appliquer", "lecteur", "--oui"]):
        r = banc.lancer(*action)
        assert r.returncode == 2
        assert "journal illisible" in r.stderr
    assert chemin.read_bytes() == LECTEUR
    assert sorted(p.name for p in banc.sauvegardes().iterdir()) == ["journal.json"]


def test_fichier_disparu_forcer_le_restaure(banc):
    chemin = banc.agent(LECTEUR)
    banc.executions("lecteur", 12, ["Grep"])
    assert banc.lancer("--appliquer", "lecteur", "--oui").returncode == 0
    chemin.unlink()
    r = banc.lancer("--annuler", "lecteur")
    assert r.returncode == 2
    assert "a disparu" in r.stderr
    assert not chemin.exists()
    r = banc.lancer("--annuler", "lecteur", "--forcer")
    assert r.returncode == 0, r.stderr
    assert chemin.read_bytes() == LECTEUR
    assert len(fichiers_md(banc.sauvegardes())) == 1


def test_collision_de_sauvegarde_jamais_ecrasee(tmp_path):
    quand = datetime(2026, 12, 20, 10, 15, 0)
    existante = tmp_path / "lecteur-20261220-101500.md"
    existante.write_bytes(b"ancienne")
    premiere = cf.creer_sauvegarde(tmp_path, "lecteur", b"neuve", quand)
    seconde = cf.creer_sauvegarde(tmp_path, "lecteur", b"encore", quand)
    assert (premiere.name, seconde.name) == ("lecteur-20261220-101500-1.md", "lecteur-20261220-101500-2.md")
    assert (existante.read_bytes(), premiere.read_bytes(), seconde.read_bytes()) == (b"ancienne", b"neuve", b"encore")


def test_projet_prioritaire_sur_utilisateur(banc):
    projet = banc.agent(LECTEUR)
    utilisateur = banc.agent(LECTEUR, utilisateur=True)
    banc.executions("lecteur", 12, ["Grep"])
    p = agent_de(banc.proposer(), "lecteur")
    assert (p["origine"], p["fichier"]) == ("projet", ".claude/agents/lecteur.md")
    assert banc.lancer("--appliquer", "lecteur", "--oui").returncode == 0
    assert (projet.read_bytes(), utilisateur.read_bytes()) == (LECTEUR_RESSERRE, LECTEUR)
    assert len(fichiers_md(banc.sauvegardes())) == 1
    assert not banc.sauvegardes(utilisateur=True).exists()


def test_agent_utilisateur_sauvegarde_dans_l_accueil(banc):
    chemin = banc.agent(LECTEUR, utilisateur=True)
    banc.executions("lecteur", 12, ["Grep"])
    p = agent_de(banc.proposer(), "lecteur")
    assert (p["origine"], p["fichier"]) == ("utilisateur", "~/.claude/agents/lecteur.md")
    assert banc.lancer("--appliquer", "lecteur", "--oui").returncode == 0
    assert chemin.read_bytes() == LECTEUR_RESSERRE
    assert [s.read_bytes() for s in fichiers_md(banc.sauvegardes(utilisateur=True))] == [LECTEUR]
    assert not (banc.projet / ".claude").exists()
    assert banc.lancer("--annuler", "lecteur").returncode == 0
    assert chemin.read_bytes() == LECTEUR


@pytest.mark.parametrize(("ligne", "format_"), [
    (b"tools:\n  - Read\n  - Grep\n  - Bash\n", "liste en bloc"),
    (b"tools: Read, Grep, Bash(git:*)\n", "entrée avec parenthèses"),
])
def test_format_non_pris_en_charge_proposition_seule(banc, ligne, format_):
    contenu = LECTEUR.replace(b"tools: Read, Grep, Bash\n", ligne)
    chemin = banc.agent(contenu)
    banc.executions("lecteur", 12, ["Grep"])
    p = agent_de(banc.proposer(), "lecteur")
    assert (p["format"], p["outils_declares"], p["proposes_au_retrait"]) == (format_, ["Read", "Grep", "Bash"], ["Bash"])
    assert f"Format non pris en charge ({format_})" in (banc.out / "outils-agents.md").read_text(encoding="utf-8")
    r = banc.lancer("--appliquer", "lecteur", "--oui")
    assert r.returncode == 2
    assert format_ in r.stderr
    assert chemin.read_bytes() == contenu
    assert not (banc.projet / ".claude" / "cost-kit").exists()


def test_rapport_existant_inchange_sans_nouvelle_option(banc):
    banc.agent(LECTEUR)
    banc.executions("lecteur", 12, ["Grep"])
    r = banc.lancer()
    assert r.returncode == 0, r.stderr
    assert sorted(p.name for p in banc.out.iterdir()) == ["contexte-fixe.json", "contexte-fixe.md"]


# --- Revue, passe 1 ----------------------------------------------------------------------------------------------


def test_joker_garde_quand_un_outil_couvert_est_cite(banc):
    assert cf.cite_dans("utilise mcp__ctx__query", "mcp__ctx__*") is True
    assert cf.cite_dans("utilise mcp__autre__query", "mcp__ctx__*") is False
    assert cf.cite_dans("autorisé : Bash(git:*) seulement", "Bash(git:*)") is True  # joker cité tel quel
    banc.agent(LECTEUR.replace(b"tools: Read, Grep, Bash", b"tools: Read, Grep, Bash, mcp__ctx__*")
               .replace(b"Tu lis les fichiers", b"Appelle mcp__ctx__query, puis lis les fichiers"))
    banc.executions("lecteur", 12, ["Grep"])
    p = agent_de(banc.proposer(), "lecteur")
    assert (p["proposes_au_retrait"], p["gardes_cites"]) == (["Bash"], ["mcp__ctx__*"])


@pytest.mark.parametrize("champ, valeur", [("cle", "../hors.md"), ("cle", ".claude/agents/../../hors.md"),
                                           ("sauvegarde", ".."), ("sauvegarde", "../lecteur.md")])
def test_entree_de_journal_forgee_refusee(banc, champ, valeur):
    chemin = banc.agent(LECTEUR)
    banc.executions("lecteur", 12, ["Grep"])
    assert banc.lancer("--appliquer", "lecteur", "--oui").returncode == 0
    fichier_journal = banc.sauvegardes() / "journal.json"
    journal = json.loads(fichier_journal.read_text(encoding="utf-8"))
    entree = journal["agents"].pop(".claude/agents/lecteur.md")
    if champ == "cle":
        journal["agents"][valeur] = entree
    else:
        journal["agents"][".claude/agents/lecteur.md"] = {**entree, "sauvegarde": valeur}
    fichier_journal.write_text(json.dumps(journal), encoding="utf-8")
    avant = fichier_journal.read_bytes()
    r = banc.lancer("--annuler", "lecteur", "--forcer")
    assert r.returncode == 2
    assert "journal illisible" in r.stderr
    assert chemin.read_bytes() == LECTEUR_RESSERRE
    assert fichier_journal.read_bytes() == avant
    assert not (banc.projet / "hors.md").exists() and not (banc.projet / ".claude" / "hors.md").exists()


def test_echec_d_ecriture_ni_fichier_ni_journal_modifies(banc):
    chemin = banc.agent(LECTEUR)
    banc.executions("lecteur", 12, ["Grep"])
    verrou = chemin if os.name == "nt" else chemin.parent  # Windows : fichier en lecture seule ; POSIX : dossier
    mode = verrou.stat().st_mode
    verrou.chmod(stat.S_IREAD | (stat.S_IEXEC if verrou.is_dir() else 0))
    try:
        if os.name != "nt" and os.access(chemin.parent, os.W_OK):
            pytest.skip("droits d'écriture non retirables (administrateur)")
        r = banc.lancer("--appliquer", "lecteur", "--oui")
    finally:
        verrou.chmod(mode)
    assert r.returncode == 2
    assert "Erreur d'accès au fichier" in r.stderr and "Traceback" not in r.stderr
    assert chemin.read_bytes() == LECTEUR
    assert json.loads((banc.sauvegardes() / "journal.json").read_text(encoding="utf-8"))["agents"] == {}
    # L'agent n'est pas déclaré resserré : une nouvelle application passe.
    assert banc.lancer("--appliquer", "lecteur", "--oui").returncode == 0
    assert chemin.read_bytes() == LECTEUR_RESSERRE


def test_lien_symbolique_conserve(banc):
    cible = banc.tmp / "dotfiles" / "lecteur.md"
    cible.parent.mkdir()
    cible.write_bytes(LECTEUR)
    lien = banc.projet / ".claude" / "agents" / "lecteur.md"
    lien.parent.mkdir(parents=True)
    try:
        lien.symlink_to(cible)
    except OSError:
        pytest.skip("liens symboliques indisponibles")
    banc.executions("lecteur", 12, ["Grep"])
    assert banc.lancer("--appliquer", "lecteur", "--oui").returncode == 0
    assert lien.is_symlink() and cible.read_bytes() == LECTEUR_RESSERRE
    r = banc.lancer("--annuler", "lecteur")
    assert r.returncode == 0, r.stderr
    assert lien.is_symlink() and cible.read_bytes() == LECTEUR
