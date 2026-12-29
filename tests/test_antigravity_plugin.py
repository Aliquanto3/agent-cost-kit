"""Tests de la cible Antigravity générée par scripts/generer_cibles.py : schéma, agents, hook live, autonomie."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
CIBLE = RACINE / "plugins" / "antigravity"
sys.path.insert(0, str(RACINE / "scripts"))
import generer_cibles as gc

CLES_PLUGIN_AUTORISEES = {
    "name",
    "displayName",
    "version",
    "description",
    "author",
    "homepage",
    "repository",
    "logo",
    "suggestedPrompts",
    "disabled",
}
OUTILS_IMBRICATION = {"invoke_subagent", "define_subagent", "run_workflow", "swarm"}


def test_cible_antigravity_synchronisee():
    assert gc.verifier(CIBLE) == []


def test_manifest_plugin_json_strict():
    claude = json.loads((RACINE / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    ag = json.loads((CIBLE / "plugin.json").read_text(encoding="utf-8"))
    assert set(ag) <= CLES_PLUGIN_AUTORISEES
    assert ag["name"] == "agent-cost-kit"
    assert ag["version"] == claude["version"]
    assert 1 <= len(ag["suggestedPrompts"]) <= 3
    assert all(isinstance(p, str) and p.strip() for p in ag["suggestedPrompts"])


@pytest.mark.parametrize("nom,lecture_seule", [
    ("dev-story", False),
    ("reviewer", False),
    ("second-avis", True),
    ("lookup", True),
])
def test_agents_antigravity_frontmatter_et_anti_imbrication(nom, lecture_seule):
    texte = (CIBLE / "agents" / f"{nom}.md").read_text(encoding="utf-8")
    assert texte.startswith("---\n")
    entete, corps = texte[4:].split("\n---\n", 1)
    assert f"name: {nom}" in entete
    assert "subagent: true" in entete
    assert "mainAgent: false" in entete
    assert not re.search(r"^(model|effort):", entete, re.MULTILINE)
    outils = set(re.findall(r"^\s*-\s+([\w-]+)\s*$", entete, re.MULTILINE))
    assert outils, f"tools absent pour {nom}"
    assert outils.isdisjoint(OUTILS_IMBRICATION)
    if lecture_seule:
        assert "edit_file" not in outils and "write_file" not in outils
    else:
        assert {"read_file", "edit_file", "write_file", "run_command"} <= outils
    if nom in ("dev-story", "reviewer", "second-avis"):
        assert "REVIEW.md" in corps


def test_rules_agents_md_plafond_et_voie_legere():
    brut = (CIBLE / "rules" / "AGENTS.md").read_bytes()
    assert len(brut) < 24_000
    texte = brut.decode("utf-8")
    assert not texte.startswith("---\n")
    for attendu in ("REVIEW.md", "@pytest.mark.slow", "Important", "flash_lite", 'Model="inherit"', 'Model="pro"', "run_workflow"):
        assert attendu in texte


def test_skills_antigravity_frontmatter_et_proprete():
    dossiers = sorted(p for p in (CIBLE / "skills").iterdir() if p.is_dir())
    assert {d.name for d in dossiers} == {"orienter", "audit-derive", "mesurer-couts", "avancement-run", "story-workflow", "bilan-tokens", "file-prs", "menage-run"}
    for d in dossiers:
        texte = (d / "SKILL.md").read_text(encoding="utf-8")
        assert texte.startswith("---\n")
        entete, corps = texte[4:].split("\n---\n", 1)
        assert f"name: {d.name}" in entete
        assert "description:" in entete
        assert "${CLAUDE_PLUGIN_ROOT}" not in texte
        assert "$ARGUMENTS" not in texte
        assert corps.strip()


def test_skill_mesurer_couts_injecte_antigravity_et_projet():
    """La commande source cite le script entre guillemets : le générateur doit quand même
    injecter ``--antigravity --projet .`` (promis par rules/AGENTS.md), pas juste vider $ARGUMENTS."""
    texte = (CIBLE / "skills" / "mesurer-couts" / "SKILL.md").read_text(encoding="utf-8")
    assert 'scripts/mesurer_couts.py" --antigravity --projet .' in texte
    assert "$ARGUMENTS" not in texte
    # Le skill orienter ne doit pas contenir de backticks imbriqués (remplacement sans la quote ouvrante).
    orienter = (CIBLE / "skills" / "orienter" / "SKILL.md").read_text(encoding="utf-8")
    assert "propose le skill `audit-derive` avant" in orienter
    assert "`le skill" not in orienter


def test_generer_skill_depuis_commande_echoue_bruyamment_si_motif_absent(tmp_path, monkeypatch):
    """Une dérive de formulation de la commande source ne doit pas produire un remplacement muet
    (que --verifier validerait ensuite tel quel) : la génération doit échouer."""
    (tmp_path / "commands").mkdir()
    (tmp_path / "commands" / "mesurer-couts.md").write_text(
        '---\ndescription: x\n---\n\nuv run python "${CLAUDE_PLUGIN_ROOT}/scripts/mesurer_couts.py"\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(gc, "RACINE", tmp_path)
    with pytest.raises(RuntimeError, match="aucune invocation"):
        gc._generer_skill_depuis_commande("mesurer-couts", "mesurer_couts.py", "--antigravity --projet .")


def test_hooks_desactive_et_execution_cout_live(tmp_path):
    assert not (CIBLE / "hooks.json").exists()

    transcript = tmp_path / "transcript_full.jsonl"
    transcript.write_text(
        json.dumps({
            "step_index": 1,
            "type": "PLANNER_RESPONSE",
            "model": "gemini-3.5-flash-lite",
            "input_tokens": 1_000_000,
            "cache_read_tokens": 2_000_000,
            "output_tokens": 100_000,
        }) + "\n",
        encoding="utf-8",
    )
    art_dir = tmp_path / "artifacts"
    hook = CIBLE / "hooks" / "cout_live.py"
    payload = {
        "hookEventName": "PostInvocation",
        "conversationId": "root-1",
        "rootConversationId": "root-1",
        "transcriptPath": str(transcript),
        "artifactDirectoryPath": str(art_dir),
    }

    # 1er passage : injecte user_markdown (0 token modèle) en JSON ASCII strict, coût exact 0.61 $.
    r1 = subprocess.run([sys.executable, str(hook)], input=json.dumps(payload), capture_output=True, text=True, check=True)
    assert r1.stdout.isascii()
    out1 = json.loads(r1.stdout)
    assert set(out1) == {"injectSteps"}
    assert len(out1["injectSteps"]) == 1
    msg = out1["injectSteps"][0]["systemMessage"]
    assert msg["systemMessage"] == ""
    md = msg["metadata"]["user_markdown"]
    assert "0.61 $" in md and "1 appels" in md and "gemini-3.5-flash-lite" in md

    # 2e passage sans nouvel appel : anti-doublon -> rien injecté.
    r2 = subprocess.run([sys.executable, str(hook)], input=json.dumps(payload), capture_output=True, text=True, check=True)
    assert json.loads(r2.stdout) == {}

    # PreInvocation en milieu de tour (invocationNum > 0) : silence.
    pre_mid = {**payload, "hookEventName": "PreInvocation", "invocationNum": 2}
    r_mid = subprocess.run([sys.executable, str(hook)], input=json.dumps(pre_mid), capture_output=True, text=True, check=True)
    assert json.loads(r_mid.stdout) == {}

    # Sous-agent (rootConversationId != conversationId) : silence.
    sub_payload = {**payload, "conversationId": "child-1"}
    r3 = subprocess.run([sys.executable, str(hook)], input=json.dumps(sub_payload), capture_output=True, text=True, check=True)
    assert json.loads(r3.stdout) == {}

    # Stdin invalide : échoue ouvert sans erreur.
    r4 = subprocess.run([sys.executable, str(hook)], input="{invalide", capture_output=True, text=True, check=True)
    assert json.loads(r4.stdout) == {}


def test_plugin_autonome_installer_local_et_mesurer_couts(tmp_path):
    dest = tmp_path / "agent-cost-kit"
    gc.installer_local(dest, CIBLE, appliquer=True)
    assert (dest / "plugin.json").is_file()
    assert (dest / "donnees" / "tarifs.json").is_file()
    # Grilles embarquées : mesure_codex / mesure_opencode copiés dans le plugin y retombent hors dépôt.
    assert (dest / "donnees" / "tarifs-openai.json").is_file()
    assert (dest / "donnees" / "impact-opencode.json").is_file()
    res_grille = subprocess.run(
        [
            sys.executable,
            "-c",
            ("import sys; sys.path.insert(0, sys.argv[1]);"
             "import mesure_codex as mcx, mesure_opencode as mo;"
             "assert mcx.GRILLE.is_file() and mo.FICHIER_IMPACT.is_file();"
             "mcx.lire_grille(); mo._lire_impact(str(mo.FICHIER_IMPACT)); print('ok')"),
            str(dest / "scripts"),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "ok" in res_grille.stdout

    # Le script embarqué fonctionne hors dépôt en utilisant son propre donnees/tarifs.json.
    brain = tmp_path / "brain"
    logs = brain / "conv-1" / ".system_generated" / "logs"
    logs.mkdir(parents=True)
    (logs / "transcript.jsonl").write_text(
        json.dumps({
            "step_index": 1,
            "type": "PLANNER_RESPONSE",
            "created_at": "2026-12-10T10:00:00Z",
            "model": "gemini-4-neon-medium",
            "input_tokens": 1000,
            "cache_read_tokens": 0,
            "output_tokens": 100,
        }) + "\n",
        encoding="utf-8",
    )
    out = tmp_path / "out"
    res = subprocess.run(
        [
            sys.executable,
            str(dest / "scripts" / "mesurer_couts.py"),
            "--racine",
            str(tmp_path / "claude-absent"),
            "--antigravity",
            str(brain),
            "--out",
            str(out),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "Total :" in res.stdout and (out / "resume.md").is_file()


def _creer_worktree_git(tmp_path: Path, nom: str = "wt-s-1") -> tuple[Path, str, str]:
    """Crée un dépôt Git jetable sur `master` puis une branche `feat/s1` avec un commit dev."""
    depot = tmp_path / nom
    depot.mkdir(parents=True, exist_ok=True)
    git = ["git", "-C", str(depot)]
    subprocess.run([*git, "init", "-q", "-b", "master"], check=True)
    subprocess.run([*git, "config", "user.name", "t"], check=True)
    subprocess.run([*git, "config", "user.email", "t@example.invalid"], check=True)
    (depot / "app.py").write_text("x = 1\n", encoding="utf-8")
    subprocess.run([*git, "add", "app.py"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "init"], check=True)
    base_sha = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    subprocess.run([*git, "checkout", "-q", "-b", "feat/s1"], check=True)
    (depot / "app.py").write_text("x = 2\n", encoding="utf-8")
    subprocess.run([*git, "add", "app.py"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "feat: dev"], check=True)
    sha_dev = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    return depot, base_sha, sha_dev


def _installer_faux_claude(tmp_path: Path, monkeypatch, passes_cfg: list[dict]) -> Path:
    """Installe une fausse CLI `claude` en tête du PATH et redirige CLAUDE_CONFIG_DIR vers tmp_path."""
    import os

    bindir = tmp_path / "faux-bin"
    bindir.mkdir(parents=True, exist_ok=True)
    trace = tmp_path / "claude-trace.jsonl"
    cfg_path = tmp_path / "claude-passes.json"
    cfg_path.write_text(json.dumps(passes_cfg, ensure_ascii=False), encoding="utf-8")
    code = r'''
import json, os, re, subprocess, sys
from pathlib import Path

if "--version" in sys.argv:
    print("2.1.999 (faux)")
    sys.exit(0)
consigne = sys.stdin.buffer.read().decode("utf-8", "replace")
trace = Path(os.environ["FAUX_CLAUDE_TRACE"])
passes = json.loads(Path(os.environ["FAUX_CLAUDE_PASSES"]).read_text(encoding="utf-8"))
n = len(trace.read_text(encoding="utf-8").splitlines()) + 1 if trace.is_file() else 1
with trace.open("a", encoding="utf-8") as f:
    f.write(json.dumps({
        "passe": n,
        "argv": sys.argv[1:],
        "story": os.environ.get("COST_KIT_STORY"),
        "role": os.environ.get("COST_KIT_ROLE"),
        "consigne": consigne,
    }, ensure_ascii=False) + "\n")
reg = passes[min(n - 1, len(passes) - 1)]
if reg.get("commit"):
    Path("app.py").write_text(f"x = {10 + n}\n", encoding="utf-8")
    subprocess.run(["git", "add", "app.py"], check=True)
    subprocess.run(["git", "commit", "-q", "-m", f"fix: passe {n}"], check=True)
m = re.search(r"dans le fichier\s*:\s*(.+)", consigne)
if m:
    rap = Path(m.group(1).strip())
    rap.parent.mkdir(parents=True, exist_ok=True)
    rap.write_text(reg.get("rapport", ""), encoding="utf-8")
sys.exit(int(reg.get("rc", 0)))
'''
    (bindir / "faux_claude.py").write_text(code, encoding="utf-8")
    if os.name == "nt":
        (bindir / "claude.cmd").write_text(f'@"{sys.executable}" "%~dp0faux_claude.py" %*\r\n', encoding="utf-8")
    else:
        exe = bindir / "claude"
        exe.write_text(f"#!{sys.executable}\n" + code, encoding="utf-8")
        exe.chmod(0o755)
    monkeypatch.setenv("PATH", str(bindir) + os.pathsep + os.environ.get("PATH", ""))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude-cfg"))
    monkeypatch.setenv("FAUX_CLAUDE_TRACE", str(trace))
    monkeypatch.setenv("FAUX_CLAUDE_PASSES", str(cfg_path))
    return trace


def _jouer_story_chain(
    reponses: dict[str, list[dict]],
    args_supp: dict | None = None,
    appels: list[dict] | None = None,
    *,
    reviewer_harnais: str | None = "antigravity",
    worktree: Path | str | None = None,
    tmp_path: Path | None = None,
) -> list[str]:
    """Exécute workflows/story_chain.py avec des doublures des primitives run_workflow d'Antigravity."""
    import asyncio
    import tempfile
    import textwrap

    source = (CIBLE / "workflows" / "story_chain.py").read_text(encoding="utf-8")
    journal: list[str] = []

    def _executer(wt_str: str) -> None:
        async def agent_wt(prompt, *, schema, role, type_name, workspace, model):
            if appels is not None:
                appels.append({"type": type_name, "model": model, "prompt": prompt})
            rep = dict(reponses[type_name].pop(0))
            if rep.pop("_commit", False):
                p = Path(wt_str) / "app.py"
                ancien = p.read_text(encoding="utf-8") if p.is_file() else ""
                p.write_text(ancien + f"# fix {role}\n", encoding="utf-8")
                subprocess.run(["git", "-C", wt_str, "add", "app.py"], check=True)
                subprocess.run(["git", "-C", wt_str, "commit", "-q", "-m", f"fix: {role}"], check=True)
                rep["sha_final"] = subprocess.run(
                    ["git", "-C", wt_str, "rev-parse", "HEAD"], capture_output=True, text=True, check=True
                ).stdout.strip()
            return rep

        base_args: dict = {"story": "S", "worktree": wt_str, "max_passes": 3}
        if reviewer_harnais is not None:
            base_args["reviewer_harnais"] = reviewer_harnais
        espace = {
            "__file__": str(CIBLE / "workflows" / "story_chain.py"),
            "args": {**base_args, **(args_supp or {})},
            "agent": agent_wt,
            "phase": lambda *a: None,
            "log": lambda *a: journal.append(" ".join(str(x) for x in a)),
        }
        exec("async def _wf():\n" + textwrap.indent(source, "    "), espace)  # noqa: S102 - script généré du dépôt
        asyncio.run(espace["_wf"]())

    if worktree is not None or (args_supp and "worktree" in args_supp):
        _executer(str(worktree) if worktree is not None else str(args_supp["worktree"]))
    elif tmp_path is not None:
        wt, _, _ = _creer_worktree_git(tmp_path)
        _executer(str(wt))
    else:
        with tempfile.TemporaryDirectory(prefix="cost-kit-test-wt-") as d:
            wt, _, _ = _creer_worktree_git(Path(d))
            _executer(str(wt))
    return journal


def test_story_chain_signale_les_important_restants(tmp_path):
    dev = {"statut": "ok", "sha": "abc", "tests": "ok", "fichiers": []}
    avis = {"constats": ["c1"]}
    # Avec avec_second_avis=False : second-avis n'est pas appelé ; passe 1 commite et laisse 1 restant,
    # passe 2 ne commite pas et garde 1 restant -> arbitrage requis.
    journal_sans_avis = _jouer_story_chain(
        {
            "dev-story": [dev],
            "reviewer": [
                {"_commit": True, "important_corriges": 1, "important_restants": 1, "sha_final": "s1", "resume": "Reste bug X"},
                {"important_corriges": 0, "important_restants": 1, "sha_final": "s2", "resume": "Bug X toujours ouvert"},
            ],
        },
        {"avec_second_avis": False},
        tmp_path=tmp_path / "sans-avis",
    )
    assert not any(j.startswith("second-avis:") for j in journal_sans_avis)
    assert "1 constat(s) Important restant(s)" in journal_sans_avis[-1] and journal_sans_avis[-1].endswith("s2")

    # Par défaut (avec_second_avis=True) : second-avis tourne avant reviewer ; passe 1 commite un correctif,
    # passe 2 revérifie ce correctif sans nouveau commit -> aucun Important restant.
    journal_ok = _jouer_story_chain(
        {
            "dev-story": [dev],
            "second-avis": [avis],
            "reviewer": [
                {"_commit": True, "important_corriges": 1, "important_restants": 0, "sha_final": "s1", "resume": "Corrigé"},
                {"important_corriges": 0, "important_restants": 0, "sha_final": "s1", "resume": "RAS"},
            ],
        },
        tmp_path=tmp_path / "avec-avis",
    )
    assert any(j.startswith("second-avis:") for j in journal_ok)
    assert "aucun Important restant" in journal_ok[-1]


def test_story_chain_valeurs_par_defaut_en_repli_antigravity(tmp_path, monkeypatch):
    """Défauts sans CLI claude : dev-story et second-avis sur Gemini Helium (Medium), reviewer replié sur Antigravity inherit."""
    import shutil

    monkeypatch.setattr(shutil, "which", lambda _cmd: None)
    dev = {"statut": "ok", "sha": "abc", "tests": "ok", "fichiers": []}
    appels: list[dict] = []
    journal = _jouer_story_chain(
        {
            "dev-story": [dev],
            "second-avis": [{"constats": ["c1", "c2"]}],
            "reviewer": [{"important_corriges": 0, "important_restants": 0, "sha_final": "s1", "resume": ""}],
        },
        appels=appels,
        reviewer_harnais=None,  # teste la valeur par défaut réelle ("auto")
        tmp_path=tmp_path,
    )
    assert [(a["type"], a["model"]) for a in appels] == [
        ("dev-story", "Gemini Helium (Medium)"),
        ("second-avis", "Gemini Helium (Medium)"),
        ("reviewer", "inherit"),
    ]
    assert "Constats du second avis :\n- c1\n- c2" in appels[2]["prompt"]
    assert any("repli R-AGY" in ligne for ligne in journal)


def test_story_chain_sans_second_avis_transmet_mention_explicite(tmp_path):
    dev = {"statut": "ok", "sha": "abc", "tests": "ok", "fichiers": []}
    appels: list[dict] = []
    _jouer_story_chain(
        {
            "dev-story": [dev],
            "reviewer": [{"important_corriges": 0, "important_restants": 0, "sha_final": "s1", "resume": ""}],
        },
        {"avec_second_avis": False},
        appels,
        tmp_path=tmp_path,
    )
    assert [(a["type"], a["model"]) for a in appels] == [
        ("dev-story", "Gemini Helium (Medium)"),
        ("reviewer", "inherit"),
    ]
    assert "Constats du second avis :\n(non exécuté : avec_second_avis=false)" in appels[1]["prompt"]


def test_story_chain_valide_worktree_base_et_story_id_avant_dev_story(tmp_path):
    """Un worktree inexistant, une base_branch absente ou un story_id absent du nom du worktree échoue AVANT dev-story."""
    wt, _, _ = _creer_worktree_git(tmp_path, "wt-story-42")
    appels: list[dict] = []
    with pytest.raises(ValueError, match="worktree introuvable"):
        _jouer_story_chain({}, {"worktree": str(tmp_path / "absent")}, appels)
    with pytest.raises(ValueError, match="base_branch invalide"):
        _jouer_story_chain({}, {"worktree": str(wt), "base_branch": "branche-inexistante"}, appels)
    with pytest.raises(ValueError, match="story_id invalide"):
        _jouer_story_chain({}, {"worktree": str(wt), "story_id": "autre-id"}, appels)
    assert appels == []


def test_story_chain_vrai_lancer_role_story_id_absent_et_lignes_en_gras(tmp_path, monkeypatch):
    """Vrai plugins/antigravity/scripts/lancer_role.py + fausse CLI claude :
    - story_id omis : déduit du nom du worktree (lancer_role.py accepte, pas de code 64)
    - --max-price 3.0 transmis
    - lignes IMPORTANT_CORRIGES / IMPORTANT_RESTANTS en gras reconnues
    - passe 2 limitée au diff du correctif précédent (git diff <sha_dev>..HEAD)."""
    depot, base_sha, sha_dev = _creer_worktree_git(tmp_path, "wt-frugal-9-3")
    trace = _installer_faux_claude(
        tmp_path,
        monkeypatch,
        [
            {
                "commit": True,
                "rapport": "Passe 1 : 1 Important corrigé.\n**IMPORTANT_CORRIGES :** 1\n**IMPORTANT_RESTANTS :** 0\n",
            },
            {
                "commit": False,
                "rapport": "Passe 2 : RAS.\n- **IMPORTANT_CORRIGES** = 0\n- **IMPORTANT_RESTANTS** = 0\n",
            },
        ],
    )
    dev = {"statut": "ok", "sha": sha_dev, "tests": "ok", "fichiers": ["app.py"]}
    appels: list[dict] = []
    journal = _jouer_story_chain(
        {"dev-story": [dev], "second-avis": [{"constats": ["f04 présent"]}]},
        {"worktree": str(depot), "base_branch": "master"},  # story_id omis volontairement, max_passes défaut 3
        appels=appels,
        reviewer_harnais=None,  # teste "auto" -> claude
    )
    assert [(a["type"], a["model"]) for a in appels] == [
        ("dev-story", "Gemini Helium (Medium)"),
        ("second-avis", "Gemini Helium (Medium)"),
    ]
    traces = [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines()]
    assert len(traces) == 2
    assert traces[0]["story"] == "wt-frugal-9-3"
    assert "--max-budget-usd" in traces[0]["argv"] and "3.0" in traces[0]["argv"]
    assert f"git diff {base_sha}..HEAD" in traces[0]["consigne"]
    assert "- f04 présent" in traces[0]["consigne"]
    # Passe 2 limitée au diff du correctif de la passe 1 (sha_dev..HEAD, pas base_sha..HEAD)
    assert f"git diff {sha_dev}..HEAD" in traces[1]["consigne"]
    assert "ne rouvre pas toute la story" in traces[1]["consigne"]
    sha_final = subprocess.run(["git", "-C", str(depot), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    assert sha_final != sha_dev
    assert "aucun Important restant" in journal[-1] and journal[-1].endswith(sha_final)


def test_story_chain_vrai_lancer_role_rapport_sans_compte_non_concluant(tmp_path, monkeypatch):
    """Si IMPORTANT_CORRIGES ou IMPORTANT_RESTANTS est absent/illisible, ne jamais annoncer « aucun Important restant »."""
    depot, _, sha_dev = _creer_worktree_git(tmp_path, "wt-sans-compte")
    _installer_faux_claude(
        tmp_path,
        monkeypatch,
        [{"commit": False, "rapport": "Revue effectuée : tout semble propre mais sans compteurs.\n"}],
    )
    dev = {"statut": "ok", "sha": sha_dev, "tests": "ok", "fichiers": ["app.py"]}
    journal = _jouer_story_chain(
        {"dev-story": [dev], "second-avis": [{"constats": []}]},
        {"worktree": str(depot), "base_branch": "master"},
        reviewer_harnais=None,
    )
    assert not any("aucun Important restant" in ligne for ligne in journal)
    assert "Revue non concluante, arbitrage requis" in journal[-1]


def test_story_chain_vrai_lancer_role_correctif_a_la_derniere_passe(tmp_path, monkeypatch):
    """Si la dernière passe (passe == max_passes) commite encore du code, signaler que ce correctif n'a pas été revérifié."""
    depot, _, sha_dev = _creer_worktree_git(tmp_path, "wt-derniere-passe")
    trace = _installer_faux_claude(
        tmp_path,
        monkeypatch,
        [
            {"commit": True, "rapport": "Passe 1\nIMPORTANT_CORRIGES: 1\nIMPORTANT_RESTANTS: 0\n"},
            {"commit": True, "rapport": "Passe 2\nIMPORTANT_CORRIGES: 1\nIMPORTANT_RESTANTS: 0\n"},
        ],
    )
    dev = {"statut": "ok", "sha": sha_dev, "tests": "ok", "fichiers": ["app.py"]}
    journal = _jouer_story_chain(
        {"dev-story": [dev], "second-avis": [{"constats": []}]},
        {"worktree": str(depot), "base_branch": "master", "max_passes": 2},
        reviewer_harnais=None,
    )
    traces = [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines()]
    assert len(traces) == 2
    assert not any("aucun Important restant" in ligne for ligne in journal)
    assert "n'a pas été revérifié" in journal[-1]


def test_story_chain_refuse_claude_absent_et_options_invalides(tmp_path, monkeypatch):
    import shutil

    wt, _, _ = _creer_worktree_git(tmp_path)
    monkeypatch.setattr(shutil, "which", lambda _cmd: None)
    with pytest.raises(RuntimeError, match="CLI 'claude' est introuvable"):
        _jouer_story_chain({}, reviewer_harnais="claude", worktree=wt)
    with pytest.raises(ValueError, match="reviewer_harnais invalide"):
        _jouer_story_chain({}, reviewer_harnais="vibe", worktree=wt)
    with pytest.raises(ValueError, match="reviewer_model='pro' est interdit"):
        _jouer_story_chain({}, {"reviewer_model": "pro"}, worktree=wt)


@pytest.mark.parametrize("valeur", ["false", "true", "", 1, None])
def test_story_chain_refuse_un_second_avis_non_booleen(valeur, tmp_path):
    """Une chaîne comme \"false\" (vraie en Python) ne doit jamais activer la passe : refus explicite."""
    appels: list[dict] = []
    with pytest.raises(ValueError, match="avec_second_avis doit être un booléen JSON"):
        _jouer_story_chain({}, {"avec_second_avis": valeur}, appels, tmp_path=tmp_path)
    assert appels == []


def test_story_chain_vrai_lancer_role_restants_passe_precedente_non_perdus(tmp_path, monkeypatch):
    """Bloquant : passe 1 CORRIGES: 1, RESTANTS: 2 + commit, puis passe 2 0 / 0 sans levée explicite
    -> le rapport passe 1 est transmis et la chaîne exige un arbitrage (jamais « aucun Important restant ») ;
    si passe 2 statue RESTANTS_PRECEDENTS_LEVES: oui, alors seulement « aucun Important restant »."""
    # Cas A : passe 2 répond 0 / 0 sans lever explicitement les 2 restants de passe 1 -> arbitrage requis.
    depot_a, _, sha_dev_a = _creer_worktree_git(tmp_path / "cas-a", "wt-restants-a")
    trace_a = _installer_faux_claude(
        tmp_path / "cas-a",
        monkeypatch,
        [
            {"commit": True, "rapport": "Passe 1 : bug A corrigé, restent bug B et bug C.\nIMPORTANT_CORRIGES: 1\nIMPORTANT_RESTANTS: 2\n"},
            {"commit": False, "rapport": "Passe 2 : correctif propre.\nIMPORTANT_CORRIGES: 0\nIMPORTANT_RESTANTS: 0\n"},
        ],
    )
    journal_a = _jouer_story_chain(
        {"dev-story": [{"statut": "ok", "sha": sha_dev_a, "tests": "ok", "fichiers": ["app.py"]}], "second-avis": [{"constats": []}]},
        {"worktree": str(depot_a), "base_branch": "master"},
        reviewer_harnais=None,
    )
    traces_a = [json.loads(line) for line in trace_a.read_text(encoding="utf-8").splitlines()]
    assert len(traces_a) == 2
    assert "restent bug B et bug C" in traces_a[1]["consigne"]
    assert "RESTANTS_PRECEDENTS_LEVES" in traces_a[1]["consigne"]
    assert not any("aucun Important restant" in ligne for ligne in journal_a)
    assert "2 constat(s) Important restant(s) non levé(s)" in journal_a[-1] and "arbitrage requis" in journal_a[-1]

    # Cas B : passe 2 lève explicitement les restants précédents (en gras) -> aucun Important restant.
    depot_b, _, sha_dev_b = _creer_worktree_git(tmp_path / "cas-b", "wt-restants-b")
    _installer_faux_claude(
        tmp_path / "cas-b",
        monkeypatch,
        [
            {"commit": True, "rapport": "Passe 1 : restent bug B et bug C.\nIMPORTANT_CORRIGES: 1\nIMPORTANT_RESTANTS: 2\n"},
            {
                "commit": False,
                "rapport": "Passe 2 : bug B et bug C vérifiés résolus.\nIMPORTANT_CORRIGES: 0\nIMPORTANT_RESTANTS: 0\n**RESTANTS_PRECEDENTS_LEVES :** oui\n",
            },
        ],
    )
    journal_b = _jouer_story_chain(
        {"dev-story": [{"statut": "ok", "sha": sha_dev_b, "tests": "ok", "fichiers": ["app.py"]}], "second-avis": [{"constats": []}]},
        {"worktree": str(depot_b), "base_branch": "master"},
        reviewer_harnais=None,
    )
    assert "aucun Important restant" in journal_b[-1]


def test_story_chain_repli_antigravity_relance_passe_sur_correctif_et_signale_derniere_passe(tmp_path):
    """En repli Antigravity, un correctif commité en passe 1 avec important_restants == 0 relance bien
    une passe 2 sur ce correctif (comme Claude), ou signale qu'il n'a pas été revérifié si max_passes=1."""
    depot, _, sha_dev = _creer_worktree_git(tmp_path / "multi", "wt-ag-multi")
    appels: list[dict] = []
    journal = _jouer_story_chain(
        {
            "dev-story": [{"statut": "ok", "sha": sha_dev, "tests": "ok", "fichiers": ["app.py"]}],
            "second-avis": [{"constats": []}],
            "reviewer": [
                {"_commit": True, "important_corriges": 1, "important_restants": 0, "sha_final": "s1", "resume": "Corrigé f04"},
                {"important_corriges": 0, "important_restants": 0, "sha_final": "s2", "resume": "Correctif f04 vérifié"},
            ],
        },
        {"worktree": str(depot), "base_branch": "master", "max_passes": 3},
        appels=appels,
        reviewer_harnais="antigravity",
    )
    rev_appels = [a for a in appels if a["type"] == "reviewer"]
    assert len(rev_appels) == 2
    assert f"git diff {sha_dev}..HEAD" in rev_appels[1]["prompt"]
    assert "Corrigé f04" in rev_appels[1]["prompt"]
    assert "aucun Important restant" in journal[-1]

    # Avec max_passes=1 et un correctif commité en passe 1 -> signalé non revérifié.
    depot_1, _, sha_dev_1 = _creer_worktree_git(tmp_path / "une-passe", "wt-ag-one")
    journal_1 = _jouer_story_chain(
        {
            "dev-story": [{"statut": "ok", "sha": sha_dev_1, "tests": "ok", "fichiers": ["app.py"]}],
            "second-avis": [{"constats": []}],
            "reviewer": [
                {"_commit": True, "important_corriges": 1, "important_restants": 0, "sha_final": "s1", "resume": "Corrigé f04"},
            ],
        },
        {"worktree": str(depot_1), "base_branch": "master", "max_passes": 1},
        reviewer_harnais="antigravity",
    )
    assert not any("aucun Important restant" in ligne for ligne in journal_1)
    assert "n'a pas été revérifié" in journal_1[-1]


def test_story_chain_vrai_lancer_role_corriges_sans_commit_non_concluant(tmp_path, monkeypatch):
    """Avec Claude, si IMPORTANT_CORRIGES > 0 sans nouveau commit, signaler « revue non concluante »
    au lieu de « aucun Important restant »."""
    depot, _, sha_dev = _creer_worktree_git(tmp_path, "wt-sans-commit")
    _installer_faux_claude(
        tmp_path,
        monkeypatch,
        [{"commit": False, "rapport": "Passe 1 : 1 Important corrigé (oubli de commit).\nIMPORTANT_CORRIGES: 1\nIMPORTANT_RESTANTS: 0\n"}],
    )
    journal = _jouer_story_chain(
        {"dev-story": [{"statut": "ok", "sha": sha_dev, "tests": "ok", "fichiers": ["app.py"]}], "second-avis": [{"constats": []}]},
        {"worktree": str(depot), "base_branch": "master"},
        reviewer_harnais=None,
    )
    assert not any("aucun Important restant" in ligne for ligne in journal)
    assert "Revue non concluante, arbitrage requis" in journal[-1]
    assert "IMPORTANT_CORRIGES > 0 sans nouveau commit" in journal[-1]


def test_story_chain_max_passes_zero_lance_quand_meme_une_passe(tmp_path):
    """max_passes=0 est borné à 1 : la revue a lieu, et le SHA final est celui du reviewer, pas celui de dev."""
    dev = {"statut": "ok", "sha": "abc", "tests": "ok", "fichiers": []}
    journal = _jouer_story_chain(
        {
            "dev-story": [dev],
            "second-avis": [{"constats": []}],
            "reviewer": [{"important_corriges": 0, "important_restants": 0, "sha_final": "s1", "resume": ""}],
        },
        {"max_passes": 0},
        tmp_path=tmp_path,
    )
    assert any(j.startswith("reviewer passe 1:") for j in journal)
    assert "aucun Important restant" in journal[-1] and journal[-1].endswith("s1")


def test_cout_live_echoue_ouvert_sur_compteur_non_entier(tmp_path):
    transcript = tmp_path / "transcript.jsonl"
    transcript.write_text(
        json.dumps({"type": "PLANNER_RESPONSE", "model": "gemini-4-neon-medium", "input_tokens": "1 200"}) + "\n",
        encoding="utf-8",
    )
    payload = {"hookEventName": "PostInvocation", "transcriptPath": str(transcript)}
    r = subprocess.run(
        [sys.executable, str(CIBLE / "hooks" / "cout_live.py")],
        input=json.dumps(payload), capture_output=True, text=True, check=True,
    )
    assert json.loads(r.stdout) == {}


def test_chaine_a1_et_second_avis_reactives_partout_sous_antigravity():
    """Toute description de la chaîne sous Antigravity reflète Helium Medium, second-avis réactivé et le mode A1."""
    for rel in (
        "skills/orienter/SKILL.md",
        "skills/story-workflow/SKILL.md",
        "rules/AGENTS.md",
        "agents/dev-story.md",
        "agents/second-avis.md",
        "workflows/story_chain.py",
    ):
        texte = (CIBLE / rel).read_text(encoding="utf-8")
        assert "désactivé par défaut" not in texte, f"ancienne exception encore présente dans {rel}"
        assert "Helium" in texte, f"Helium Medium absent de {rel}"
    assert (CIBLE / "scripts" / "lancer_role.py").is_file()
    regles = (CIBLE / "rules" / "AGENTS.md").read_text(encoding="utf-8")
    assert "A1" in regles and "R-AGY" in regles and "lancer_role.py --harnais claude" in regles
