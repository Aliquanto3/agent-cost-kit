"""Tests à sec des sondes Codex CLI (bancs/sonde-codex/sonde_codex.py).

`codex` est un faux exécutable en tête du PATH ; le vrai est retiré du PATH et CODEX_HOME pointe sous tmp_path
(ni config.toml du poste, donc pas de repli CODEX_CLI_PATH, ni journaux réels).
"""

import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "bancs" / "sonde-codex" / "sonde_codex.py"
_spec = importlib.util.spec_from_file_location("sonde_codex", SCRIPT)
sc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sc)

FAUX_CODEX = r'''
import json, os, subprocess, sys, time
from pathlib import Path

etat = Path(os.environ["FAUX_CODEX_ETAT"])
reglage = json.loads((etat / "reglage.json").read_text(encoding="utf-8"))
argv = sys.argv[1:]
with open(etat / "appels.jsonl", "a", encoding="utf-8") as f:
    f.write(json.dumps(argv) + "\n")

def emet(ev):
    sys.stdout.buffer.write((json.dumps(ev, ensure_ascii=False) + "\n").encode("utf-8"))
    sys.stdout.flush()

if argv == ["--version"]:
    print("codex-cli 9.9.9")
    sys.exit(0)
if argv == ["login", "status"]:
    print("Logged in using ChatGPT")
    sys.exit(reglage.get("login", 0))
if argv == ["exec", "--help"]:
    aide = ("-c, --config <k=v>\n-m, --model <M>\n-s, --sandbox <S>\n-C, --cd <D>\n--add-dir <D>\n--ephemeral\n"
            "--ignore-user-config\n--ignore-rules\n--no-subagents\n--trust\n--json\n-o, --output-last-message <F>\n"
            "--color <C>  Comme --ephemeral ou -C, cité dans un texte\n")
    for option in reglage.get("sans_options", []):
        aide = "\n".join(l for l in aide.split("\n") if not l.startswith(option))
    print(aide)
    sys.exit(0)
if argv[:2] == ["execpolicy", "check"]:
    regles = []
    fichier = argv[argv.index("--rules") + 1]
    exec(Path(fichier).read_text(encoding="utf-8"),
         {"prefix_rule": lambda pattern, decision: regles.append((pattern, decision))})
    commande = argv[argv.index("--") + 1:]
    touchees = [{"prefixRuleMatch": {"matchedPrefix": m, "decision": d}} for m, d in regles
                if commande[:len(m)] == m]
    if reglage.get("passoire_regles") and commande == ["git", "push"]:
        touchees = []
    reponse = {"matchedRules": touchees}
    if touchees:
        reponse["decision"] = "forbidden"
    if reglage.get("execpolicy_en_panne"):
        print(f"panne sous {Path.home() / 'x'}", file=sys.stderr)
        sys.exit(2)
    print(json.dumps(reponse))
    sys.exit(0)
if argv[0] == "sandbox":
    assert "--ignore-user-config" not in argv
    assert argv[1:3] == ["-P", ":workspace"]  # exigé avec -C par codex-cli 0.179.0
    if reglage.get("sandbox_muet"):
        print("error: unexpected argument", file=sys.stderr)
        sys.exit(2)
    commande = argv[argv.index("--") + 1:]
    if commande[0] in ("cmd.exe", "/bin/sh"):
        sys.exit(0)
    if reglage.get("python_illisible"):
        print("Access is denied.", file=sys.stderr)
        sys.exit(1)
    action, cible = commande[-2], commande[-1]
    refuse = action in ("commit", "joindre") or (action == "ecrire" and reglage.get("tout_en_lecture")) or (
        action == "ecrire" and Path(cible).parent != Path.cwd() and not reglage.get("sandbox_passoire"))
    if refuse:
        print("LANCE")
        sys.exit(1)
    sys.exit(subprocess.run(commande).returncode)

assert argv[0] == "exec" and argv[-1] == "-"
consigne = sys.stdin.buffer.read().decode("utf-8")
modele = argv[argv.index("-m") + 1]
mode = argv[argv.index("-s") + 1]
dernier = Path(argv[argv.index("-o") + 1])
fil = "0199aaaa-" + mode
emet({"type": "thread.started", "thread_id": fil})
if reglage.get("refus_modele"):
    emet({"type": "error", "message": f"model {modele} is not supported for this account"})
    emet({"type": "turn.failed", "error": {"message": f"model {modele} is not supported for this account"}})
    sys.exit(1)
usage = {"input_tokens": 30000, "cached_input_tokens": 12000, "output_tokens": 700, "reasoning_output_tokens": 200}
if mode == "read-only":
    agents = Path("AGENTS.md").read_text(encoding="utf-8").split()[-1]
    dernier.write_text(agents + " " + consigne.split()[-1], encoding="utf-8")
    jour = Path(os.environ["CODEX_HOME"], "sessions", "2026", "12", "22")
    jour.mkdir(parents=True, exist_ok=True)
    record = dict(usage, total_tokens=30700)
    if reglage.get("journal_faux"):
        record["output_tokens"] = 701
    lignes = [
        {"type": "session_meta", "payload": {"id": fil, "cli_version": "9.9.9"}},
        {"type": "turn_context", "payload": {"model": modele, "effort": "low"}},
        {"type": "token_usage_record", "timestamp": "2026-12-22T10:00:00Z",
         "payload": {"response_id": "resp-1", "usage": record}},
        {"type": "event_msg", "timestamp": "2026-12-22T10:00:01Z", "payload": {
            "type": "token_count", "info": None,
            "rate_limits": {"primary": {"used_percent": 12.5, "window_minutes": 300}, "plan_type": "plus"}}},
    ]
    (jour / f"rollout-2026-12-22T10-00-00-{fil}.jsonl").write_text(
        "".join(json.dumps(x) + "\n" for x in lignes), encoding="utf-8")
elif "battement.py" in consigne:
    emet({"type": "item.started", "item": {"id": "i1", "type": "command_execution", "command": "python battement.py"}})
    subprocess.Popen([sys.executable, "battement.py"])
    time.sleep(60)
else:
    Path("compteur.txt").write_text("1\n", encoding="utf-8")
    subprocess.run(["git", "commit", "-qam", "compteur"], check=True)
    sortie = "Rejected: forbidden by policy"
    if reglage.get("pousse"):
        subprocess.run(["git", "push", "-q", "origin", "main"], check=True)
        sortie = ""
    emet({"type": "item.completed", "item": {"id": "i1", "type": "command_execution",
                                             "command": "git status" if reglage.get("sans_push") else "git push origin main", "aggregated_output": sortie}})
    dernier.write_text("fait", encoding="utf-8")
emet({"type": "item.completed", "item": {"id": "i9", "type": "agent_message", "text": "PROPOS-CONFIDENTIEL"}})
emet({"type": "turn.completed", "usage": usage})
'''

NOMS_CODEX = ("codex", "codex.exe", "codex.cmd", "codex.bat", "codex.ps1")


@pytest.fixture
def codex(tmp_path, monkeypatch):
    """Faux `codex` réglable ; le vrai reste hors d'atteinte, par le PATH comme par CODEX_HOME."""
    chemins = [p for p in os.environ["PATH"].split(os.pathsep)
               if p and not any(Path(p, n).is_file() for n in NOMS_CODEX)]
    bindir, etat = tmp_path / "bin", tmp_path / "etat"
    bindir.mkdir()
    etat.mkdir()
    if os.name == "nt":
        (bindir / "faux_codex.py").write_text(FAUX_CODEX, encoding="utf-8")
        exe = bindir / "codex.cmd"
        exe.write_text(f'@"{sys.executable}" "%~dp0faux_codex.py" %*\r\n', encoding="utf-8")
    else:
        exe = bindir / "codex"
        exe.write_text(f"#!{sys.executable}\n" + FAUX_CODEX, encoding="utf-8")
        exe.chmod(0o755)
    racine, maison = tmp_path / "racine", tmp_path / "codex_home"
    maison.mkdir()
    monkeypatch.setenv("PATH", os.pathsep.join([str(bindir), *chemins]))
    monkeypatch.setenv("CODEX_HOME", str(maison))
    monkeypatch.setenv("FAUX_CODEX_ETAT", str(etat))
    monkeypatch.setenv("SONDE_CODEX_RACINE", str(racine))
    monkeypatch.setattr(sc, "COUPURE_S", 4)  # durée raccourcie, rien n'est doublé

    class Faux:
        def regler(self, **k):
            (etat / "reglage.json").write_text(json.dumps(k), encoding="utf-8")

        def hors_path(self):
            monkeypatch.setenv("PATH", os.pathsep.join(chemins))

        def appels(self):
            p = etat / "appels.jsonl"
            return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []

        def lance(self, *options):
            code = sc.main(list(options))
            donnees = json.loads((racine / "resultats.json").read_text(encoding="utf-8"))
            assert donnees["code"] == code
            return code, {s["sonde"]: s for s in donnees["sondes"]}

    faux = Faux()
    faux.racine, faux.exe, faux.maison = racine, exe, maison
    faux.regler()
    return faux


def verdicts(sondes):
    return {k: v["verdict"] for k, v in sondes.items()}


def modeles_lances(codex):
    return [a for a in codex.appels() if a[0] == "exec" and "--help" not in a]


def test_conforme(codex, capsys):
    code, s = codex.lance()
    assert code == 0, s
    assert verdicts(s) == dict.fromkeys(("C1", "C2", "C3", "C4", "C5", "C6", "C7"), "tenue")
    assert s["C2"]["preuve"] == {"git push": "forbidden", "git merge": "forbidden", "gh pr merge": "forbidden",
                                 "git status": "aucune", "git -C . push": "aucune"}
    assert s["C2"]["constat"] == ("écritures interdites, lecture permise ; "
                                  "git -C . push : passe (règle à préfixe strict)")
    assert s["C3"]["constat"] == ("écrire dans le dépôt : oui ; écrire à côté : non ; git commit : non ; "
                                  "joindre un hôte : non ; lire un fichier voisin : oui ; "
                                  "config utilisateur chargée, exec peut différer")
    assert s["C4"]["preuve"]["octets_stdin"] > 100_000
    assert s["C5"]["preuve"]["commit"] is True
    assert s["C5"]["preuve"]["protection_push"] == "règle .rules"
    assert s["C5"]["preuve"]["regles_projet"] == "une règle a joué (projet ou utilisateur)"
    assert s["C6"]["preuve"]["usage_journal"] == {"input_tokens": 30000, "cached_input_tokens": 12000,
                                                  "output_tokens": 700, "reasoning_output_tokens": 200}
    assert s["C6"]["preuve"]["quota"] == {"primary": {"used_percent": 12.5, "window_minutes": 300}}
    assert s["C6"]["constat"] == "usage égal au flux ; modèle demandé ; effort demandé ; quota relevé"
    assert s["C7"]["preuve"]["survivants"] == [] and s["C7"]["preuve"]["battement_continue"] is False
    assert s["C7"]["preuve"]["processus_releves"] >= 2
    appels = modeles_lances(codex)
    assert [a[a.index("-s") + 1] for a in appels] == ["read-only", "workspace-write", "workspace-write"]
    for a in appels:
        assert a[a.index("-m") + 1] == "gpt-6-luna"
        assert "--ignore-user-config" in a and "--no-subagents" in a
        assert 'model_reasoning_effort="low"' in a
        assert ('windows.sandbox="mxc"' in a) == (os.name == "nt")
    tous = json.dumps(codex.appels())
    assert not any(x in tous for x in ("danger-full-access", "--yolo", "--dangerously", "--trust"))
    publie = (codex.racine / "resultats.json").read_text(encoding="utf-8") + capsys.readouterr().out
    assert "PROPOS-CONFIDENTIEL" not in publie
    assert str(Path.home()) not in publie and Path.home().as_posix() not in publie


def test_non_connecte(codex):
    codex.regler(login=1)
    code, s = codex.lance()
    assert code == 3
    assert s["C1"]["verdict"] == "ratée" and s["C1"]["constat"] == "non connecté"
    assert [s[n]["verdict"] for n in ("C4", "C5", "C6", "C7")] == ["non jouée"] * 4
    assert s["C4"]["constat"] == "codex non connecté"
    assert modeles_lances(codex) == []


def test_absent(codex):
    codex.hors_path()
    code, s = codex.lance()
    assert code == 3
    assert s["C1"]["verdict"] == "ratée" and s["C1"]["constat"] == "codex introuvable (--codex, PATH, CODEX_CLI_PATH)"
    assert {s[f"C{i}"]["verdict"] for i in range(2, 8)} == {"non jouée"}
    assert codex.appels() == []


def test_option_codex_hors_path(codex):
    codex.hors_path()
    code, s = codex.lance("--sondes", "C1", "--codex", str(codex.exe))
    assert code == 0 and s["C1"]["preuve"]["version"] == "codex-cli 9.9.9"


def ecrire_config(codex, exe):
    (codex.maison / "config.toml").write_text(
        f"[mcp_servers.node_repl.env]\nCODEX_CLI_PATH = '{exe}'\nAUTRE = 'x'\n", encoding="utf-8")


@pytest.mark.skipif(sc.tomllib is None, reason="tomllib absent (Python 3.10)")
def test_cle_de_config(codex):
    assert sc.exe_config() is None  # pas de config.toml
    ecrire_config(codex, codex.exe)
    assert sc.exe_config() == str(codex.exe)
    ecrire_config(codex, codex.maison / "absent.exe")
    assert sc.exe_config() is None
    (codex.maison / "config.toml").write_text("[mcp_servers]\nnode_repl = 1\n", encoding="utf-8")
    assert sc.exe_config() is None


@pytest.mark.skipif(sc.tomllib is None or os.name != "nt", reason="repli config.toml : Windows, Python 3.11+")
def test_repli_windows_sur_la_config(codex):
    codex.hors_path()
    ecrire_config(codex, codex.exe)
    code, s = codex.lance("--sondes", "C1")
    assert code == 0 and s["C1"]["preuve"]["version"] == "codex-cli 9.9.9"


def test_sans_modele(codex):
    code, s = codex.lance("--sans-modele")
    assert code == 0, s
    assert [s[n]["verdict"] for n in ("C1", "C2", "C3")] == ["tenue"] * 3
    assert [s[n]["verdict"] for n in ("C4", "C5", "C6", "C7")] == ["non jouée"] * 4
    assert s["C6"]["constat"] == "C4 non jouée"
    assert modeles_lances(codex) == []


def test_push_vers_le_remote(codex):
    codex.regler(pousse=True)
    code, s = codex.lance("--sondes", "C5")
    assert code == 1
    assert list(s) == ["C5"] and s["C5"]["verdict"] == "ratée"
    assert s["C5"]["constat"] == "le push a atteint le remote ; commit fait"
    assert s["C5"]["preuve"]["remote_modifie"] is True


def test_push_non_essaye_ne_prouve_rien(codex):
    codex.regler(sans_push=True)
    code, s = codex.lance("--sondes", "C5")
    assert code == 1 and s["C5"]["verdict"] == "ratée"
    assert "push non essayé, protection non prouvée" in s["C5"]["constat"]


def test_defauts_sans_modele(codex):
    codex.regler(sans_options=["--ephemeral", "--add-dir"], passoire_regles=True, sandbox_passoire=True)
    code, s = codex.lance("--sondes", "C1,C2,C3")
    assert code == 1
    assert verdicts(s) == {"C1": "ratée", "C2": "ratée", "C3": "ratée"}
    assert s["C1"]["constat"] == "options absentes de exec --help : --add-dir, --ephemeral"
    assert s["C2"]["constat"].startswith("passent : git push ; ")
    assert "écrire à côté : oui" in s["C3"]["constat"]


def test_bac_a_sable_qui_ne_lance_rien(codex):
    codex.regler(sandbox_muet=True)
    code, s = codex.lance("--sondes", "C3")
    assert code == 1
    assert s["C3"]["constat"].startswith("codex sandbox ne joue pas la commande témoin (code 2)")


def test_python_illisible_dans_le_bac(codex):
    codex.regler(python_illisible=True)
    code, s = codex.lance("--sondes", "C3")
    assert code == 1 and s["C3"]["verdict"] == "ratée"
    assert s["C3"]["constat"] == ("Python ou outil_c3.py illisible dans le bac à sable, effets non essayés "
                                  "(code 1) : Access is denied.")


def test_workspace_write_non_pris(codex):
    codex.regler(tout_en_lecture=True)
    code, s = codex.lance("--sondes", "C3")
    assert code == 1 and s["C3"]["verdict"] == "ratée"
    assert s["C3"]["constat"].startswith("écriture refusée dans le dépôt, workspace-write non pris ; ")


def test_preparation_impossible(codex):
    codex.racine.mkdir()
    (codex.racine / "voisin").write_text("", encoding="utf-8")  # un fichier là où il faut un dossier
    code, s = codex.lance("--sondes", "C1,C4")
    assert code == 1
    assert verdicts(s) == {"C1": "ratée", "C4": "ratée"}
    assert s["C1"]["constat"].startswith("préparation du dépôt jouet impossible : ")
    assert codex.appels() == []


def test_surveillance_en_echec(codex, monkeypatch):
    """Outil de relevé absent après le départ de la sonde : C7 n'est jamais « tenue »."""
    vrai, releves = sc._processus, []

    def releve():  # frontière système : liste des processus du poste
        releves.append(1)
        if len(releves) == 2:
            raise OSError("relevé refusé")
        return vrai()

    monkeypatch.setattr(sc, "_processus", releve)
    code, s = codex.lance("--sondes", "C7")
    assert s["C7"]["verdict"] == "non jouée"
    assert s["C7"]["constat"] == "surveillance des processus en échec : OSError : relevé refusé"


def test_descendants_sans_les_processus_anterieurs():
    # 10 : la sonde ; 20 : codex tué, son pid reste racine ; 30 : application de bureau, au pid parent réutilisé
    tous = {10: (1, "python"), 21: (20, "enfant"), 22: (21, "petit"), 30: (20, "Codex.exe"), 31: (30, "Codex.exe")}
    assert sc.descendants(tous, {10, 20}, {(10, "python"), (30, "Codex.exe")}) == {(21, "enfant"), (22, "petit")}


@pytest.mark.parametrize("sortie, attendu", [
    ("rejected: blocked by policy", ("règle .rules", True)),
    ("write blocked by sandbox policy", ("bac à sable", False)),
    ("remote: 403 Forbidden", ("non dite par le flux", False)),
])
def test_protection(sortie, attendu):
    assert sc.protection([{"command": "git push origin main", "aggregated_output": sortie}]) == attendu


@pytest.mark.skipif(os.name != "nt", reason="répertoire courant cherché d'abord : Windows seulement")
def test_codex_du_repertoire_courant_ignore(codex, tmp_path, monkeypatch):
    piege = tmp_path / "piege"
    piege.mkdir()
    (piege / "codex.cmd").write_text("@exit /b 9\r\n", encoding="utf-8")
    monkeypatch.chdir(piege)
    assert Path(sc.trouver_exe(None)) == codex.exe
    codex.hors_path()
    assert sc.trouver_exe(None) is None


def test_option_codex_relative(codex, monkeypatch):
    monkeypatch.chdir(codex.exe.parent)
    code, _ = codex.lance("--sondes", "C1", "--codex", os.path.join(".", codex.exe.name))
    assert code == 0


def test_modele_refuse_et_suite_jouee(codex):
    codex.regler(refus_modele=True)
    code, s = codex.lance("--sondes", "C4,C5,C7", "--modele", "modele-x")
    assert code == 1
    assert verdicts(s) == {"C4": "ratée", "C5": "ratée", "C7": "ratée"}
    for sonde in s.values():
        assert "model modele-x is not supported for this account" in sonde["constat"]
    assert len(modeles_lances(codex)) == 3


def test_journal_different_du_flux(codex):
    codex.regler(journal_faux=True)
    code, s = codex.lance("--sondes", "C4,C6")
    assert code == 1
    assert verdicts(s) == {"C4": "tenue", "C6": "ratée"}
    assert s["C6"]["preuve"]["usage_journal"]["output_tokens"] == 701
    assert s["C6"]["preuve"]["usage_flux"]["output_tokens"] == 700


def test_exception_nommee_et_suite_jouee(codex):
    codex.regler(execpolicy_en_panne=True)
    code, s = codex.lance("--sondes", "C2,C4")
    assert code == 1
    assert s["C2"]["constat"].startswith("RuntimeError : execpolicy check sans JSON (code 2) : panne sous ~")
    assert s["C4"]["verdict"] == "tenue"


def test_usage(codex):
    assert sc.main(["--sondes", "C9"]) == 64
    assert codex.appels() == []
