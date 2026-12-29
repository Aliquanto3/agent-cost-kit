[Version française](README.fr.md)

# agent-cost-kit

A Claude Code plugin for agent-based development at a fraction of the cost, without losing review quality. Each headline number below links to the line of the (French) measurement notes that holds it.

- **4 to 5 times cheaper**: [4 times](docs/mesures.md?plain=1#L26) on a night run of 5 stories of a single project, orchestration included ([n = 5 stories](docs/mesures.md?plain=1#L96)), where the median story went from **[$16.57 to about $4 ($2.36 without orchestration)](docs/genese.md?plain=1#L23)** ($16.57 is the median story of the same project with the old setup, count not published; $2.36 is the median of the 5 stories, range $1.21 to $3.37, [n = 5 stories](docs/mesures.md?plain=1#L89)); [5 times](docs/mesures.md?plain=1#L54) on the same story run three times with the kit 0.1 against the old Opus setup without the kit, at comparable quality ([n = 3 runs per setup](docs/mesures.md?plain=1#L97), bounds only).
- **[An agent that spawns agents takes 36 to 47 % of a story](docs/mesures.md?plain=1#L12)** ([n = 3 projects](docs/mesures.md?plain=1#L85)): the kit forbids nesting.
- **[A one-hour subagent cache costs 28 to 30 % more](docs/mesures.md?plain=1#L14)** for subagents that never expire it ([n = 3 projects](docs/mesures.md?plain=1#L86)), which is [most of them](docs/mesures.md?plain=1#L15) (78 to 86 %, [n = 3 projects](docs/mesures.md?plain=1#L87)).

These choices come from measurements on 109 stories and about $1,850 of API-equivalent spend ([details](docs/mesures.md)), then were tested against a review of 47 repositories and 20 practical tests ([where the kit comes from](docs/genese.md)).

![The couts-session band above the prompt: cost, tokens read and written, context, carbon, then a table by model and subagent](docs/demo.svg)

**Documentation language.** The detailed documentation under `docs/` is in French, and so are the changelog and the benchmark protocols. Start with [`docs/installation.md`](docs/installation.md), [`docs/mesures.md`](docs/mesures.md), [`docs/mesurer-couts.md`](docs/mesurer-couts.md) and [`docs/genese.md`](docs/genese.md). A French README is in [`README.fr.md`](README.fr.md). A one-page summary is at <https://aliquanto3.github.io/agent-cost-kit/> once the site is enabled.

## Start in 3 commands

> **Try it in 30 seconds** (no plugin install, needs [`uv`](https://docs.astral.sh/uv/)):
>
> ```
> uvx --from git+https://github.com/Aliquanto3/agent-cost-kit@v0.42.0 agent-cost-kit-mesurer --projet .
> ```
>
> It reads your local Claude Code transcripts (`~/.claude/projects/`) and writes its report under `mesures-couts/`. Nothing is sent anywhere.

```
/plugin marketplace add Aliquanto3/agent-cost-kit
/plugin install agent-cost-kit@agent-cost-kit
/cost-kit-install
```

`/cost-kit-install` applies, after a preview and with your consent, the settings that save money (no agent nesting, claude.ai skills off, Haiku 5.5 model), then prepares the current project. Restart Claude Code afterwards. Details: [installation and contents](docs/installation.md).

To see what the session costs live, above the prompt, the mod alone is enough:

```
/plugin install couts-session@agent-cost-kit
```

The mod needs Claude Code's early-access code mods: add `"CLAUDE_CODE_ENABLE_FUNCTION_HOOKS": "1"` to the `env` block of `~/.claude/settings.json`, then restart Claude Code. Without it the band does not appear, with no error message. Tested with Claude Code 2.1.280 and 2.1.306.

To follow an autonomous run without re-running `/agent-cost-kit:avancement-run`, install the `suivi-run` mod (same variable, kit installed, `uv` on the `PATH`):

```
/plugin install suivi-run@agent-cost-kit
```

## What you get

| What | What it is for |
|---|---|
| 4 agents: `dev-story` (Sonnet), `second-avis` (Haiku), `reviewer` (Opus), `lookup` (Haiku) | Code with Sonnet, review with Haiku then Opus, search with Haiku. No single reviewer finds everything. |
| `couts-session` mod | Cost, tokens, context and estimated carbon of the session, by model and by subagent ([doc](docs/couts-session.md)). For the main session alone, Claude Code's own `/usage` is enough ([official docs](https://code.claude.com/docs/en/costs), checked 2026-12-20; it covers the main conversation, not subagents). The kit adds subagent cache and expirations, cost per story and per role, the cost with the other cache duration (5 min or 1 h), carbon footprint, before / after comparison (`--comparer`, `--avant-apres`) and several harnesses ([table](docs/mesurer-couts.md#ce-que-usage-fait-déjà-ce-que-le-kit-ajoute), in French). |
| `/agent-cost-kit:mesurer-couts` | The real cost of each agent and each story, read from your local transcripts (Claude Code) or session logs (Mistral Vibe, Google Antigravity, OpenAI Codex, OpenCode), with no API call ([doc](docs/mesurer-couts.md)). |
| `scripts/contexte_fixe.py` | The fixed context each agent type reads on its first call (skills, tool schemas, instructions), over a period: where to trim ([doc](docs/mesurer-couts.md)). |
| `scripts/comparer_sessions.py` | Two to four sessions side by side: where the cost gap comes from, by token type, subagents included ([doc](docs/mesurer-couts.md), [example below](#example-comparing-two-sessions)). |
| `/agent-cost-kit:avancement-run` | The progress summary of a BMAD autonomous run ([doc](docs/avancement-run.md)). |
| `suivi-run` mod | The autonomous run's progress above the prompt (rate, weather, estimated end, actions waiting for you, running subagents), at zero tokens ([doc](docs/suivi-run.md)). |
| `scripts/menage_run.py` | End-of-run cleanup: worktrees, locks and branches of merged stories, dry run by default ([doc](docs/menage-run.md)). |
| `scripts/relancer_run.py` | Experimental: drives an autonomous run as successive `claude -p` sessions, a new session only past a context threshold, with a `## Brief` for resumption ([doc](docs/relancer-run.md)). |
| `/bilan-tokens` | The monthly token report by model (API-equivalent cost, ImpactIA or EcoLogits impact), as an HTML page in French, English and German, with several-PC consolidation and, with `--detail`, a breakdown by project, step and role. Options `--vibe`, `--antigravity`, `--opencode`, `--codex`, `--copilot` (GitHub Copilot CLI) and `--kilo` (Kilo Code extension) add those sessions ([doc](docs/bilan-tokens.md)). |
| Light path: `modeles/REVIEW.md`, `/agent-cost-kit:orienter`, `/agent-cost-kit:audit-derive` | Route a need to the leanest path and check the docs against the code ([doc](docs/spec-0.24.0.md)). |
| `bancs/` | Protocols to redo the measurements when new models ship ([bancs/README.md](bancs/README.md)). |
| 5 Mistral Vibe agents and 9 Vibe skills | The same chain as Claude Code under Vibe, routed by `cost-kit-*` aliases ([installation](docs/installation.md#mistral-vibe)). |
| Native Google Antigravity plugin (`plugins/antigravity/`) | 4 subagents without nesting (`dev-story` and `second-avis` on Gemini Helium Medium, `lookup` on `flash_lite`, `reviewer`), light-path rules, 8 skills, embedded `lancer_role.py` and Python `story_chain.py` workflow (defaults to hybrid **A1** with `reviewer_harnais: "auto"`, calling Claude Opus when `claude` CLI is on `PATH` — **this uses your Claude quota**, with an explicit 100 % Antigravity **R-AGY** fallback if `claude` is absent; set `reviewer_harnais: "antigravity"` to avoid using Claude quota), generated from the canonical source ([installation](docs/installation.md)). |

Mistral Vibe, Google Antigravity, OpenAI Codex and OpenCode sessions are measured too (`mesurer_couts.py --vibe`, `--antigravity`, `--opencode`; `bilan_tokens.py --codex`), with built-in tariffs. The mods stay specific to Claude Code.

## Example: comparing two sessions

Two real recent sessions of the same repository, compared with `scripts/comparer_sessions.py` (identifiers replaced by `A` and `B`, nothing else kept from the transcripts):

```
| | A | B |
|---|---|---|
| Models | claude-haiku-5-5, claude-opus-5-5 | claude-opus-5-5 |
| Calls | 46 | 47 |
| Peak context | 171 514 tokens | 168 661 tokens |
| Peak x calls | 7.890 M | 7.927 M |
| Write 5 min | 190 661 · 0.0238 $ | 0 · 0.0000 $ |
| Write 1 h | 113 621 · 0.9090 $ | 384 983 · 3.0799 $ |
| Read | 4 457 109 · 0.7626 $ | 5 260 580 · 1.0521 $ |
| Output | 90 149 · 0.8898 $ | 42 233 · 0.8447 $ |
| **Total cost** | **2.5854 $** | **4.9772 $** |
| Subagents | 3 · 0.0540 $ | 0 · 0.0000 $ |

Gap of B with the cheaper one: 2.3917 $, by token type:
- Write 1 h: 2.1709 $ (86 %)
- Read: 0.2895 $ (11 %)
```

The tool compares effort, not quality: for quality, see the benchmarks (`bancs/README.md`).

## The per-story chain

```
orchestrator (Opus, medium) -> dev-story (Sonnet) -> second-avis (Haiku) -> reviewer (Opus) -> merge
```

The orchestrator waits for each agent's report before the next step, review is one pass by default (rerun only after fixing a real medium or high finding, three passes at most), and a subagent never spawns another subagent. Optional and experimental steps: [guided mutation](docs/mutation-guidee.md), [in-browser check](docs/verif-front.md), [routing without scoping](docs/aiguillage-stories.md).

Experimental fix and doc levels: a change of at most ~30 lines and 3 files, with no new module, no shared contract changed and its decision already recorded, goes through dev-story then second-avis only, with a reviewer on a medium or high finding; a documentation-only change needs no review; the full suite is not rerun after each fix ([routing](docs/aiguillage-stories.md)).

## The five rules that matter

1. **No agent that spawns agents.** The middle agent takes 36 to 47 % of a story ([n = 3 projects](docs/mesures.md?plain=1#L85)).
2. **Keep the subagent cache at five minutes.** A one-hour cache costs 28 to 30 % more ([n = 3 projects](docs/mesures.md?plain=1#L86)), and 78 to 86 % of subagents never expire it ([n = 3 projects](docs/mesures.md?plain=1#L87)).
3. **Count calls and context read.** The cache is about 80 % of the cost (79 to 80 % in each of [3 projects](docs/mesures.md?plain=1#L88)); in the historical corpus (Opus), a story cost about 0.31 to 0.36 $ per million of "peak context x calls" summed over its agents ([n = 3 projects](docs/mesures.md?plain=1#L98), range only). The ratio depends on models and cache settings: a single session can land elsewhere, as in the example above.
4. **Cut the fixed context.** Switching off the claude.ai skills removes 8.4 k tokens from every agent.
5. **Sonnet to code, Opus to review, Haiku for the second opinion.** On a night of 5 stories, orchestration included: about $4 per story at the median, against $16.57 with the old setup ($2.36 without orchestration, [n = 5 stories](docs/mesures.md?plain=1#L89); the $16.57 median is the median story of the same project with the old setup, count not published).

Measure your starting point before changing anything: `/agent-cost-kit:mesurer-couts`. The same five rules, with how to check each one with the kit, are on the [project page](https://aliquanto3.github.io/agent-cost-kit/).

## Generated targets

Three folders are copies generated by `scripts/generer_cibles.py`: edit the source, never the copy. CI refuses a hand-edited copy (`--verifier`).

| Target | Source |
|---|---|
| `plugins/antigravity/` | `agents/`, `commands/`, `skills/`, `modeles/REVIEW.md` |
| `vibe/skills/` | `skills/` adapted, plus templates in `sources/vibe/skills/` |
| `vibe-agents/` | `agents/*.md` |

Regenerate with `uv run --no-project python scripts/generer_cibles.py`; check without writing with `--verifier`.

## Further reading (in French)

- [Where the kit comes from](docs/genese.md), [the measurements](docs/mesures.md), [measuring costs and footprint](docs/mesurer-couts.md), [monthly token report](docs/bilan-tokens.md), [autonomous-run pitfalls](docs/pieges-runs.md).
- [Experimental catalogue](docs/experimental.md), [light path](docs/spec-0.24.0.md), [Mistral Vibe support](docs/installation.md#mistral-vibe), [Vibe calibration bench](docs/banc-vibe.md), [re-testing at a model release](bancs/README.md).
- [Changelog](CHANGELOG.md) (version 0.42.0).

**Contributing**: CI runs the tests on Linux and Windows and validates the plugin (`claude plugin validate . --strict`) on every PR; `master` is protected and a PR merges only when CI is green.

## English summary of the method

Measured on 3 projects, 109 stories and about $1,850 of API-equivalent spend: cache reads and writes make up about 80 % of the cost, an agent that spawns agents takes 36 to 47 % of a story, and a one-hour subagent cache costs 28 to 30 % more for most subagents (each range spans 3 projects, n = 3; the benchmarks are indications, see [`docs/mesures.md`](docs/mesures.md)). Its rules were then checked against a review of 47 public repositories and 20 practical tests: none of the tools reviewed did strictly better than the simplest option of the setup studied, native Claude Code or BMAD with the kit ([`docs/genese.md`](docs/genese.md)).

## License

MIT.
