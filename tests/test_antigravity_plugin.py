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


def _jouer_story_chain(
    reponses: dict[str, list[dict]],
    args_supp: dict | None = None,
    appels: list[dict] | None = None,
    *,
    reviewer_harnais: str = "antigravity",
) -> list[str]:
    """Exécute workflows/story_chain.py avec des doublures des primitives run_workflow d'Antigravity."""
    import asyncio
    import textwrap

    source = (CIBLE / "workflows" / "story_chain.py").read_text(encoding="utf-8")
    journal: list[str] = []

    async def agent(prompt, *, schema, role, type_name, workspace, model):
        if appels is not None:
            appels.append({"type": type_name, "model": model, "prompt": prompt})
        return reponses[type_name].pop(0)

    base_args = {"story": "S", "worktree": "W", "max_passes": 3}
    if reviewer_harnais is not None:
        base_args["reviewer_harnais"] = reviewer_harnais
    espace = {
        "args": {**base_args, **(args_supp or {})},
        "agent": agent,
        "phase": lambda *a: None,
        "log": lambda *a: journal.append(" ".join(str(x) for x in a)),
    }
    exec("async def _wf():\n" + textwrap.indent(source, "    "), espace)  # noqa: S102 - script généré du dépôt
    asyncio.run(espace["_wf"]())
    return journal


def test_story_chain_signale_les_important_restants():
    dev = {"statut": "ok", "sha": "abc", "tests": "ok", "fichiers": []}
    avis = {"constats": ["c1"]}
    # Avec avec_second_avis=False : second-avis n'est pas appelé.
    journal_sans_avis = _jouer_story_chain(
        {
            "dev-story": [dev],
            "reviewer": [
                {"important_corriges": 1, "important_restants": 1, "sha_final": "s1", "resume": ""},
                {"important_corriges": 0, "important_restants": 1, "sha_final": "s2", "resume": ""},
            ],
        },
        {"avec_second_avis": False},
    )
    assert not any(j.startswith("second-avis:") for j in journal_sans_avis)
    assert "1 constat(s) Important restant(s)" in journal_sans_avis[-1] and journal_sans_avis[-1].endswith("s2")

    # Par défaut (avec_second_avis=True) : second-avis tourne bien avant reviewer.
    journal_ok = _jouer_story_chain(
        {
            "dev-story": [dev],
            "second-avis": [avis],
            "reviewer": [{"important_corriges": 1, "important_restants": 0, "sha_final": "s1", "resume": ""}],
        },
    )
    assert any(j.startswith("second-avis:") for j in journal_ok)
    assert "aucun Important restant" in journal_ok[-1]


def test_story_chain_valeurs_par_defaut_en_repli_antigravity(monkeypatch):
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
    )
    assert [(a["type"], a["model"]) for a in appels] == [
        ("dev-story", "Gemini Helium (Medium)"),
        ("second-avis", "Gemini Helium (Medium)"),
        ("reviewer", "inherit"),
    ]
    assert "Constats du second avis :\n- c1\n- c2" in appels[2]["prompt"]
    assert any("repli R-AGY" in ligne for ligne in journal)


def test_story_chain_sans_second_avis_transmet_mention_explicite():
    dev = {"statut": "ok", "sha": "abc", "tests": "ok", "fichiers": []}
    appels: list[dict] = []
    _jouer_story_chain(
        {
            "dev-story": [dev],
            "reviewer": [{"important_corriges": 0, "important_restants": 0, "sha_final": "s1", "resume": ""}],
        },
        {"avec_second_avis": False},
        appels,
    )
    assert [(a["type"], a["model"]) for a in appels] == [
        ("dev-story", "Gemini Helium (Medium)"),
        ("reviewer", "inherit"),
    ]
    assert "Constats du second avis :\n(non exécuté : avec_second_avis=false)" in appels[1]["prompt"]


def test_story_chain_mode_a1_claude_passe_et_verification(tmp_path, monkeypatch):
    """Mode A1 (reviewer_harnais='auto' avec claude sur PATH) : lance lancer_role.py sur un vrai dépôt Git,
    enchaîne passe 2 après un correctif commité, puis s'arrête proprement quand passe 2 ne commite rien."""
    import shutil

    depot = tmp_path / "wt"
    depot.mkdir()
    git = ["git", "-C", str(depot)]
    subprocess.run([*git, "init", "-q", "-b", "master"], check=True)
    subprocess.run([*git, "config", "user.name", "t"], check=True)
    subprocess.run([*git, "config", "user.email", "t@example.invalid"], check=True)
    (depot / "app.py").write_text("x = 1\n", encoding="utf-8")
    subprocess.run([*git, "add", "app.py"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "init"], check=True)
    subprocess.run([*git, "checkout", "-q", "-b", "feat/s1"], check=True)
    (depot / "app.py").write_text("x = 2\n", encoding="utf-8")
    subprocess.run([*git, "add", "app.py"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "feat: dev"], check=True)
    sha_dev = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()

    trace = tmp_path / "trace.jsonl"
    faux_lr = tmp_path / "faux_lancer_role.py"
    faux_lr.write_text(
        "import json, subprocess, sys\n"
        "from pathlib import Path\n"
        "args = sys.argv[1:]\n"
        "wt = args[args.index('--worktree') + 1]\n"
        "rap = Path(args[args.index('--rapport') + 1])\n"
        "cons = Path(args[args.index('--consigne') + 1]).read_text(encoding='utf-8')\n"
        f"trace = Path({str(trace)!r})\n"
        "n = len(trace.read_text(encoding='utf-8').splitlines()) + 1 if trace.is_file() else 1\n"
        "with trace.open('a', encoding='utf-8') as f:\n"
        "    f.write(json.dumps({'passe': n, 'argv': args, 'consigne': cons}) + '\\n')\n"
        "if n == 1:\n"
        "    (Path(wt) / 'app.py').write_text('x = 3\\n', encoding='utf-8')\n"
        "    subprocess.run(['git', '-C', wt, 'add', 'app.py'], check=True)\n"
        "    subprocess.run(['git', '-C', wt, 'commit', '-q', '-m', 'fix: passe 1'], check=True)\n"
        "    rap.write_text('Passe 1 : 1 Important corrigé\\nIMPORTANT_CORRIGES: 1\\nIMPORTANT_RESTANTS: 0\\n', encoding='utf-8')\n"
        "else:\n"
        "    rap.write_text('Passe 2 : RAS\\nIMPORTANT_CORRIGES: 0\\nIMPORTANT_RESTANTS: 0\\n', encoding='utf-8')\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(shutil, "which", lambda cmd: "/fake/claude" if cmd == "claude" else None)
    dev = {"statut": "ok", "sha": sha_dev, "tests": "ok", "fichiers": ["app.py"]}
    appels: list[dict] = []
    journal = _jouer_story_chain(
        {"dev-story": [dev], "second-avis": [{"constats": ["f04 présent"]}]},
        {
            "worktree": str(depot),
            "base_branch": "master",
            "story_id": "s-1",
            "max_passes": 3,
            "lancer_role_script": str(faux_lr),
        },
        appels=appels,
        reviewer_harnais=None,  # teste le défaut "auto" -> claude
    )
    assert [(a["type"], a["model"]) for a in appels] == [
        ("dev-story", "Gemini Helium (Medium)"),
        ("second-avis", "Gemini Helium (Medium)"),
    ]
    traces = [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines()]
    assert len(traces) == 2
    assert "--harnais" in traces[0]["argv"] and "claude" in traces[0]["argv"]
    assert "opus" in traces[0]["argv"] and "medium" in traces[0]["argv"]
    assert "- f04 présent" in traces[0]["consigne"]
    sha_final = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    assert sha_final != sha_dev
    assert "aucun Important restant" in journal[-1] and journal[-1].endswith(sha_final)


def test_story_chain_refuse_claude_absent_et_options_invalides(monkeypatch):
    import shutil

    monkeypatch.setattr(shutil, "which", lambda _cmd: None)
    with pytest.raises(RuntimeError, match="CLI 'claude' est introuvable"):
        _jouer_story_chain({}, reviewer_harnais="claude")
    with pytest.raises(ValueError, match="reviewer_harnais invalide"):
        _jouer_story_chain({}, reviewer_harnais="vibe")
    with pytest.raises(ValueError, match="reviewer_model='pro' est interdit"):
        _jouer_story_chain({}, {"reviewer_model": "pro"})


@pytest.mark.parametrize("valeur", ["false", "true", "", 1, None])
def test_story_chain_refuse_un_second_avis_non_booleen(valeur):
    """Une chaîne comme \"false\" (vraie en Python) ne doit jamais activer la passe : refus explicite."""
    appels: list[dict] = []
    with pytest.raises(ValueError, match="avec_second_avis doit être un booléen JSON"):
        _jouer_story_chain({}, {"avec_second_avis": valeur}, appels)
    assert appels == []


def test_story_chain_max_passes_zero_lance_quand_meme_une_passe():
    """max_passes=0 est borné à 1 : la revue a lieu, et le SHA final est celui du reviewer, pas celui de dev."""
    dev = {"statut": "ok", "sha": "abc", "tests": "ok", "fichiers": []}
    journal = _jouer_story_chain(
        {
            "dev-story": [dev],
            "second-avis": [{"constats": []}],
            "reviewer": [{"important_corriges": 1, "important_restants": 0, "sha_final": "s1", "resume": ""}],
        },
        {"max_passes": 0},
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
