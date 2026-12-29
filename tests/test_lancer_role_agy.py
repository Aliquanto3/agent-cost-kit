"""Tests de `lancer_role.py --harnais antigravity` avec un faux `agy` en tête du PATH (aucun vrai appel).

Le faux `agy` relit ses réglages et son entrée standard, puis rend un flux JSONL à la forme relevée sur agy 1.6.
Fixtures partagées avec tests/test_lancer_role.py.
"""

import json
import os
import re
import sys
import tempfile
from pathlib import Path

import pytest
from test_lancer_role import env, lancer, lr  # noqa: F401 - fixtures partagées

FAUX_AGY = r'''
import json, os, subprocess, sys, time
from pathlib import Path

if "--version" in sys.argv:
    print("1.6.4")
    sys.exit(0)
r = json.loads(os.environ["FAUX_AGY"])
Path(os.environ["FAUX_TRACE"]).write_text(json.dumps({
    "argv": sys.argv[1:], "stdin": sys.stdin.buffer.read().decode("utf-8"),
    "reglages": json.loads(Path(sys.argv[sys.argv.index("--settings") + 1]).read_text(encoding="utf-8")),
    "role": os.environ.get("COST_KIT_ROLE")}), encoding="utf-8")
def emet(ev):
    sys.stdout.buffer.write((json.dumps(ev, ensure_ascii=False) + "\n").encode("utf-8"))
    sys.stdout.flush()
modele = r.get("modele") or sys.argv[sys.argv.index("--model") + 1]
conv = r.get("conv", "conv-1")
print("ligne qui n'est pas du JSON")
emet({"event": "init", "conversation_id": conv, "init": {"model": modele}})
if r.get("commit"):
    Path("code.py").write_text("x = 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "code.py"], check=True)
    subprocess.run(["git", "commit", "-q", "-m", "feat: faux"], check=True)
if r.get("intrus"):
    Path("intrus.txt").write_text("x", encoding="utf-8")
if r.get("rapport_role"):
    Path(os.environ["FAUX_RAPPORT"]).write_text(r["rapport_role"], encoding="utf-8")
if r.get("dort"):
    time.sleep(60)
if not r.get("sans_result"):
    emet({"event": "result", "result": {"conversation_id": conv, "status": r.get("status", "SUCCESS"),
                                        "response": r.get("response", "constat → « été »")}})
sys.stderr.write(r.get("stderr", ""))
sys.exit(r.get("rc", 0))
'''


@pytest.fixture
def agy(env, monkeypatch):  # noqa: F811
    bindir = env["bindir"]
    if os.name == "nt":
        (bindir / "faux_agy.py").write_text(FAUX_AGY, encoding="utf-8")
        (bindir / "agy.cmd").write_text(f'@"{sys.executable}" "%~dp0faux_agy.py" %*\r\n', encoding="utf-8")
    else:
        (bindir / "agy").write_text(f"#!{sys.executable}\n" + FAUX_AGY, encoding="utf-8")
        (bindir / "agy").chmod(0o755)
    brain = env["tmp"] / "brain"
    monkeypatch.setenv("AGY_BRAIN", str(brain))

    def jouer(role="second-avis", extra=(), rapport=None, options=None, **reglage):
        monkeypatch.setenv("FAUX_AGY", json.dumps(reglage))
        return lancer(env, harnais="antigravity", role=role, extra=extra, rapport=rapport, **(options or {}))

    def trace():
        return json.loads((env["tmp"] / "trace.json").read_text(encoding="utf-8"))

    return {**env, "jouer": jouer, "trace": trace, "brain": brain, "rapport": env["sortie"] / "rapport.md"}


def contenu(agy):
    lignes = agy["trace"]()["stdin"].splitlines()
    assert len(lignes) == 1
    message = json.loads(lignes[0])
    assert message["event"] == "user"
    return message["message"]["content"]


def refuse(commande: str) -> bool:
    regles = [re.fullmatch(r"command\(regex:(.*)\)", r, re.DOTALL).group(1) for r in lr.REFUS_AGY_PUBLICATION]
    return any(re.fullmatch(r, commande) for r in regles)


# ---------------------------------------------------------------- appel et rapport

def test_second_avis_rapport_repris_de_la_reponse(agy):
    (agy["brain"] / "conv-1").mkdir(parents=True)
    code, appel = agy["jouer"]()
    assert (code, appel["incident"], appel["code_harnais"]) == (0, None, 0)
    assert agy["rapport"].read_text(encoding="utf-8") == "constat → « été »"
    assert appel["sessions"] == [{"id": "conv-1", "chemin": str(agy["brain"] / "conv-1")}]
    assert (appel["harnais"], appel["modele"], appel["effort"]) == ("antigravity", "gemini-4-neon-medium", "medium")
    assert appel["version_cli"] == "1.6.4" and agy["trace"]()["role"] == "second-avis"


@pytest.mark.parametrize("role", ["dev-story", "reviewer"])
def test_role_qui_commite_rapport_repris_de_la_reponse(agy, role):
    code, appel = agy["jouer"](role, commit=True, response="livré")
    assert (code, appel["incidents"]) == (0, [])
    assert agy["rapport"].read_text(encoding="utf-8") == "livré"


def test_dev_story_sans_commit_code_2(agy):
    code, appel = agy["jouer"]("dev-story")
    assert (code, appel["incidents"]) == (2, ["commits_absents"])


def test_rapport_ecrit_par_le_role_garde(agy):
    code, _ = agy["jouer"]("dev-story", commit=True, rapport_role="# Rapport du rôle\n", response="résumé")
    assert code == 0 and agy["rapport"].read_text(encoding="utf-8") == "# Rapport du rôle\n"


@pytest.mark.parametrize("reponse", ["", "  \n", None])
def test_reponse_vide_code_1(agy, reponse):
    code, appel = agy["jouer"](response=reponse)
    assert (code, appel["incidents"]) == (1, ["rapport_vide"])
    assert not agy["rapport"].exists()


@pytest.mark.parametrize("reglage, message", [
    ({"status": "ERROR"}, "agy : status ERROR"),
    ({"sans_result": True}, "agy : aucun événement result"),
    ({"modele": "gemini-helium-medium"}, "agy : modèle gemini-helium-medium annoncé au lieu de gemini-4-neon-medium")])
def test_echec_annonce_par_le_flux_code_5_sans_reprise(agy, capsys, reglage, message):
    code, appel = agy["jouer"](**reglage)
    assert (code, appel["incidents"], appel["code_harnais"]) == (5, ["rc_harnais", "rapport_vide"], 0)
    assert message in capsys.readouterr().err
    assert not agy["rapport"].exists() and appel["sessions"] == [{"id": "conv-1", "chemin": None}]


def test_sortie_non_nulle_code_5_sans_reprise(agy):
    code, appel = agy["jouer"](rc=7)
    assert (code, appel["incident"], appel["code_harnais"]) == (5, "rc_harnais", 7)
    assert not agy["rapport"].exists()


def test_outil_sans_regle_dit_sur_stderr(agy, capsys):
    avis = 'no output produced - a tool required the "write_file" permission'
    code, appel = agy["jouer"]("dev-story", commit=True, response="", stderr=avis)
    assert (code, appel["incidents"]) == (1, ["rapport_vide"])
    assert "l'outil write_file n'est pas couvert par les réglages (écriture hors du worktree ?)" in capsys.readouterr().err
    code, _ = agy["jouer"]("dev-story", response="livré", stderr=avis)
    assert code == 0 and "n'est pas couvert" not in capsys.readouterr().err


@pytest.mark.parametrize("conv", ["..", "../ailleurs"])
def test_identifiant_qui_sort_de_la_racine_sans_chemin(agy, conv):
    agy["brain"].mkdir()
    (agy["tmp"] / "ailleurs").mkdir()
    _, appel = agy["jouer"](conv=conv)
    assert appel["sessions"] == [{"id": conv, "chemin": None}]


def test_delai_code_124_garde_la_conversation(agy):
    code, appel = agy["jouer"](dort=True, options={"--time-limit": "3"})
    assert (code, appel["incidents"]) == (124, ["delai", "rapport_vide"])
    assert appel["sessions"] == [{"id": "conv-1", "chemin": None}]


def test_flux_sans_identifiant_sessions_vide(agy):
    code, appel = agy["jouer"](conv="")
    assert (code, appel["sessions"]) == (0, [])


def test_fichiers_du_script_sous_le_worktree_code_0_mais_intrus_code_4(agy):
    rapport = agy["wt"] / "sortie" / "avis.md"
    code, appel = agy["jouer"](rapport=rapport)
    assert (code, appel["incidents"]) == (0, [])
    assert (rapport.parent / "avis.md.agy-settings.json").is_file() and (rapport.parent / "avis.md.stdin.jsonl").is_file()
    code, appel = agy["jouer"](rapport=rapport, intrus=True)
    assert (code, appel["incident"]) == (4, "ecriture_inattendue")


# ---------------------------------------------------------------- commande, consigne

def test_commande_et_modes(agy):
    _, appel = agy["jouer"]()
    reglages = str(agy["sortie"].resolve() / "rapport.md.agy-settings.json")
    attendu = ["--input-format", "stream-json", "--output-format", "stream-json", "--model", "gemini-4-neon-medium",
               "--settings", reglages, "--print-timeout", "120s"]
    assert agy["trace"]()["argv"] == attendu
    assert appel["commande"] == ["agy", *lr.masquer(attendu)]
    for role, ecrit in (("lookup", False), ("dev-story", True), ("reviewer", True), ("orchestrateur", True)):
        agy["jouer"](role)
        assert agy["trace"]()["argv"] == attendu + (["--mode", "accept-edits"] if ecrit else []), role


@pytest.mark.parametrize("modele, effort, slug, effectif", [
    (None, "high", "gemini-4-neon-high", "high"), ("gemini-4-carbon-xhigh", "low", "gemini-4-carbon-low", "low"),
    ("gemini-4-neon", "xhigh", "gemini-4-neon-xhigh", "xhigh"), ("gemini-4-neon-high", None, "gemini-4-neon-high", "high"),
    ("gemini-4-neon", None, "gemini-4-neon", None)])
def test_modele_et_effort(agy, modele, effort, slug, effectif):
    extra = (["--modele", modele] if modele else []) + (["--effort", effort] if effort else [])
    code, appel = agy["jouer"](extra=extra)
    argv = agy["trace"]()["argv"]
    assert (code, argv[argv.index("--model") + 1], appel["modele"], appel["effort"]) == (0, slug, slug, effectif)


@pytest.mark.parametrize("extra", [["--modele", "claude-opus-5-6"], ["--effort", "max"], ["--modele", "gemini-4 neon"]])
def test_modele_ou_effort_refuse_code_64_rien_lance(agy, extra):
    code, appel = agy["jouer"](extra=extra)
    assert (code, appel["incident"], appel["commande"]) == (64, "usage", None)
    assert not (agy["tmp"] / "trace.json").exists()


def test_consigne_100_ko_relue_a_l_identique_hors_de_la_commande(agy):
    texte = "CONSIGNE-UNIQUE « été »\n\tligne 2\r\n" + "é" * 50_000 + "\n"
    agy["consigne"].write_bytes(texte.encode("utf-8"))
    code, appel = agy["jouer"]("orchestrateur")
    assert code == 0
    assert contenu(agy) == f"{texte}\n\n{lr.ECRITURE_AGY}\n\n{lr.FIN_CONSIGNE_AGY}"  # l'orchestrateur n'a pas de corps d'agent
    assert "CONSIGNE-UNIQUE" not in json.dumps(appel) and "CONSIGNE-UNIQUE" not in " ".join(agy["trace"]()["argv"])


@pytest.mark.parametrize("role, debut", [
    ("dev-story", None), ("reviewer", None), ("second-avis", "Tu relis un diff de story en lecture seule"),
    ("lookup", "Tu réponds en 10 lignes au plus")])
def test_consigne_precedee_du_corps_de_l_agent_sans_en_tete(agy, role, debut):
    agy["consigne"].write_bytes(b"CONSIGNE-UNIQUE fais la story\n")
    agy["jouer"](role)
    texte = contenu(agy)
    source = (lr.KIT / "plugins" / "antigravity" / "agents" / f"{role}.md").read_text(encoding="utf-8")
    _, entete, corps = source.split("---\n", 2)
    assert "description:" in entete
    ecriture = lr.ECRITURE_AGY + "\n\n" if role in ("dev-story", "reviewer") else ""
    assert texte == corps.strip() + "\n\nCONSIGNE-UNIQUE fais la story\n\n\n" + ecriture + lr.FIN_CONSIGNE_AGY
    for ligne in entete.strip().splitlines():
        assert ligne.startswith("  - ") or ligne not in texte
    assert debut is None or texte.startswith(debut)


def test_consigne_non_utf8_code_64(agy):
    agy["consigne"].write_bytes(b"\xff\xfe pas de l'utf-8")
    code, _ = agy["jouer"]()
    assert code == 64 and not (agy["tmp"] / "trace.json").exists()


def test_max_price_ignore_avec_avis(agy, capsys):
    code, appel = agy["jouer"](extra=["--max-price", "2"])
    assert code == 0 and "--max-price est ignoré sous antigravity" in capsys.readouterr().err
    assert not any(x.startswith("--max") for x in appel["commande"])


# ---------------------------------------------------------------- réglages

def sans_lecteur(p: Path) -> str:
    return p.as_posix()[len(p.drive):]


def test_reglages_par_role(agy):
    lecture_seule = ["write_file(*)",
                     ("command(regex:git( .*)? (commit|push|checkout|switch|restore|stash|reset|clean|add|rm|mv|merge|"
                      "rebase|cherry-pick|revert|apply|am|fetch|pull|update-ref|gc)( .*)?)")]
    for role in lr.ROLES:
        agy["jouer"](role)
        r = agy["trace"]()["reglages"]
        assert r["useG1Credits"] is False
        assert r["permissions"]["allow"] == ["command(*)", "read_file(*)"], role
        refus = r["permissions"]["deny"]
        attendu = (lecture_seule if role in ("second-avis", "lookup") else []) + lr.REFUS_AGY_PUBLICATION
        assert refus[:len(attendu)] == attendu and all(x.startswith(("read_file(/", "write_file(/")) for x in refus[len(attendu):])
        for p in (agy["wt"].resolve() / ".env", Path.home() / ".ssh", Path.home() / ".aws",
                  Path.home() / ".claude" / ".credentials.json", Path.home() / ".codex" / "auth.json"):
            assert f"read_file({sans_lecteur(p)})" in refus, role


def test_ecriture_refusee_dans_le_dossier_temporaire_sauf_s_il_touche_le_worktree(tmp_path, monkeypatch):
    def refus(role, worktree, temp):
        monkeypatch.setattr(tempfile, "tempdir", str(temp))
        return lr.reglages_agy(role, worktree, [])["permissions"]["deny"]

    temp, wt = tmp_path / "temp", tmp_path / "wt"
    for d in (temp / "wt", wt / "tmp"):
        d.mkdir(parents=True)
    regle = f"write_file({sans_lecteur(temp.resolve())})"
    assert regle in refus("dev-story", wt, temp) and regle in refus("orchestrateur", wt, temp)
    assert regle not in refus("second-avis", wt, temp)  # write_file(*) y est déjà refusé
    assert regle not in refus("dev-story", temp / "wt", temp)
    assert f"write_file({sans_lecteur((wt / 'tmp').resolve())})" not in refus("dev-story", wt, wt / "tmp")


def test_interdire_lecture_repetable(agy, capsys):
    d1, d2 = agy["tmp"] / "voisin 1", agy["tmp"] / "absent"
    d1.mkdir()
    code, _ = agy["jouer"](extra=["--interdire-lecture", str(d1), "--interdire-lecture", str(d2)])
    refus = agy["trace"]()["reglages"]["permissions"]["deny"]
    assert code == 0
    for d in (d1, d2):
        assert f"read_file({sans_lecteur(d.resolve())})" in refus
    err = capsys.readouterr().err
    assert f"--interdire-lecture {d2} n'existe pas" in err and f"{d1} n'existe pas" not in err


def test_interdire_lecture_par_un_lien_refuse_aussi_la_cible(agy):
    cible, lien = agy["tmp"] / "cible", agy["tmp"] / "lien"
    cible.mkdir()
    try:
        lien.symlink_to(cible, target_is_directory=True)
    except OSError:
        pytest.skip("liens symboliques non permis")
    agy["jouer"](extra=["--interdire-lecture", str(lien)])
    refus = agy["trace"]()["reglages"]["permissions"]["deny"]
    assert f"read_file({sans_lecteur(lien)})" in refus and f"read_file({sans_lecteur(cible.resolve())})" in refus


@pytest.mark.parametrize("harnais", ["claude", "vibe", "copilot"])
def test_interdire_lecture_sous_un_autre_harnais_code_64(env, capsys, harnais):  # noqa: F811
    code, appel = lancer(env, harnais=harnais, extra=["--interdire-lecture", str(env["tmp"]), "--max-price", "1"])
    assert (code, appel["incident"]) == (64, "usage")
    assert f"--interdire-lecture n'est pas appliqué sous {harnais}" in capsys.readouterr().err
    assert not (env["tmp"] / "trace.json").exists()


@pytest.mark.parametrize("commande", [
    "git push", "git push origin main", 'git -C "a b" push', "git -C 'a b' push", "git -C . push", "git -c k=v merge x",
    "git.exe push", "git --no-pager push", "git add . && git push", "git add .; git merge x", "git status\ngit push",
    "(git push)", "git push; echo ok", "git push && echo ok", "gh pr merge 3 --squash", "gh -R o/r pr merge 3",
    "gh pr -R o/r merge", "cd x && gh.exe pr merge",
    "/usr/bin/git push", '"C:\\Program Files\\Git\\cmd\\git.exe" push', '& "C:\\Program Files\\Git\\cmd\\git.exe" -C x push',
    "C:/Git/cmd/git.exe merge x", "env X=1 git push", "X=1 Y='a b' git push", "git\tpush", "git add . &&\tgit push",
    "/usr/bin/gh pr merge 3", "GH_REPO=o/r gh pr merge 3"])
def test_refus_de_publication_couvre(commande):
    assert refuse(commande)


@pytest.mark.parametrize("commande", [
    'git commit -m "Fix: merge des listes"', 'git commit -m "push et merge"', "git merge-base a b", "git log --merges",
    "git stash push", "git log --oneline", "gh pr view 3", 'gh pr create --title "merge"', "git config push.default x",
    "ls /usr/bin/git push", 'git commit -m "docs: /usr/bin/git push"', 'git commit -m "env X=1 git push"', "cat outils/git.md",
    "python push/git.py merge", "X=1 git commit -m push", 'git commit -m "a/git" -m "push"'])
def test_refus_de_publication_laisse_passer(commande):
    assert not refuse(commande)


def test_reglages_du_juge_de_p2_inchanges():
    import test_contre_revue_agy as t

    assert t.cr.REFUS is lr.REFUS_AGY_LECTURE


# ---------------------------------------------------------------- exécutable

def test_agy_hors_du_path_repli_localappdata_puis_code_3(agy, monkeypatch):
    import shutil

    vide = agy["tmp"] / "vide"
    vide.mkdir()
    monkeypatch.setenv("PATH", os.pathsep.join([str(vide), str(Path(shutil.which("git")).parent)]))
    if shutil.which("agy"):
        pytest.skip("agy installé à côté de git")
    local = agy["tmp"] / "local"
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    code, appel = agy["jouer"]()
    assert (code, appel["incident"], appel["commande"]) == (3, "harnais_absent", None)
    (local / "agy" / "bin").mkdir(parents=True)
    (local / "agy" / "bin" / "agy.exe").write_bytes(b"")
    assert lr.exe_agy() == str(local / "agy" / "bin" / "agy.exe")
    monkeypatch.delenv("LOCALAPPDATA")
    assert lr.exe_agy() is None


def test_corps_agent_agy_fonctionne_depuis_plugin_installe(tmp_path, monkeypatch):
    """Quand lancer_role.py est embarqué dans plugins/antigravity/scripts/, KIT pointe sur le plugin
    (agents/<role>.md sans préfixe plugins/antigravity/) : corps_agent_agy doit le trouver."""
    agents = tmp_path / "agents"
    agents.mkdir()
    (agents / "reviewer.md").write_text("---\nname: reviewer\n---\n\nConsigne test.\n", encoding="utf-8")
    monkeypatch.setattr(lr, "KIT", tmp_path)
    assert lr.corps_agent_agy("reviewer") == "Consigne test."
