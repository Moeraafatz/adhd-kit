# ADHD-kit

**The coping system for forgetful AI agents.**

I built this because coding agents have the same problem people with ADHD know well: working memory runs out. After a long session the agent forgets a decision it made twenty minutes ago, loses the one real error in a wall of test output, tries an approach it already ruled out, and calls the task finished before the tests pass.

ADHD-kit gives the agent a small external system. It writes decisions and dead ends down, keeps the current goal where it can see it, breaks work into checkable items, and lets a verifier decide when an item is actually done. It is Python 3.9+ standard library only, so there is nothing to install with pip.

## What it does

- **Append-only memory** in `.adhd/memory.jsonl`. Goals, constraints, decisions, facts, dead ends, lessons, and questions are appended as itemized records. New records supersede old ones instead of rewriting history. File anchors use SHA-256 so stale facts get flagged, and BM25 recall works with the standard library. Recall matches words in any language, including Arabic spelling variants and common word endings. It does not understand meaning, so when few items match it also lists other active ones for the agent to scan.
- **Anchor-preserving command logs.** `adhd run` saves the full command output under `.adhd/logs/` and returns the useful parts: errors, `file:line` references, failures, and summaries. Short failures come back whole. The useful lines are found by pattern, so an unusual tool can still say something the short version misses. `adhd log` lets you search the saved output later without running the command again.
- **Contract items and verifiers.** `adhd contract add` creates one testable item at a time. `adhd check` runs its verifiers, the test-tamper guard (pass `--accept-test-changes` when deliberately refactoring tests), and any promoted rules. Only `adhd check` sets `passes: true`. If there is nothing to check, or the test command runs zero tests, the check is not OK.
- **Ranked repo map.** `adhd map` indexes symbols and references, caches the index by file mtime and size, and ranks files with Personalized PageRank using your focus files and dirty files as seeds.
- **Deterministic adaptive brief.** `adhd brief` prints a seven section handoff with the goal at the end and no wall clock timestamps. Pinned constraints and open failures stay in the brief when the budget gets tight. In `SessionStart` hooks (`--mode auto`), clean cold-start sessions receive a `<=80`-token minimal header to avoid instruction overhead, escalating to the full brief on active failures, stale anchors, compaction, or accumulated memory.
- **Mid-trajectory loop and drift guard.** `PostToolUse` hooks track a bounded rolling window in `.adhd/.trajectory.json` and emit a one-shot redirect on 3 consecutive failures of the same command, 4 consecutive edits to the same file without a passing check, or actions matching a logged `deadend`. Inspect or clear with `adhd trajectory status|reset`. Toggle any hook or guard per workspace via `.adhd/config.json`.
- **Learning loop.** `adhd deadend`, `adhd lesson`, `adhd recipe`, and `adhd promote` turn repeated mistakes into regex and glob rules that `adhd check` enforces.
- **Lifecycle hooks.** The installer adds non-destructive hooks for Claude Code, Antigravity, and OpenAI Codex CLI. They stay dormant in folders that do not contain `.adhd/`. The agent is held back once when it tries to finish after changing files without a new check, or after a check that failed. Test and build commands are wrapped with `adhd run`. In Claude Code and Antigravity they still go through your permission prompt, so you may be asked again for a command you had already allowed. In the `auto` and `dontAsk` modes of Claude Code the hook only gives a tip. Codex CLI asks you to review and trust new hooks once in `/hooks`.
- **Visual pack.** `adhd visual init` creates `design-tokens.json` and records it as a pinned constraint. `adhd visual lint` flags hardcoded colors and sizes in CSS, SCSS, TSX, JSX, and SVG that are not in the token file. `adhd visual manifest` writes `.adhd/asset-manifest.json` with SHA-256 hashes, formats, dimensions, and editable purpose, source, and license fields. `adhd visual verify` catches missing, changed, or unlisted assets.

The repo also ships skills for `adhd`, `adhd-brainstorm`, `adhd-research`, `adhd-code`, and `adhd-visual`, plus rules for Cursor and GitHub Copilot.

## Install

Clone the repo, then run the installer against your project:

```bash
git clone https://github.com/Moeraafatz/adhd-kit.git
cd adhd-kit

# skills, CLI, and hooks for Claude Code, Codex CLI, Cursor, Gemini CLI,
# Antigravity, and Copilot
./install.sh --target all --scope project --pack code --dir /path/to/your-repo

# include the visual pack as well
./install.sh --target all --scope project --pack code,visual --dir /path/to/your-repo

# install for the current user instead of one project
./install.sh --target all --scope global --pack code

# remove what the installer added
./install.sh --target all --scope project --dir /path/to/your-repo --uninstall
```

The installer copies skills, Cursor and Copilot rules, `.adhd/bin/adhd.py`, and the hook configuration. It does not overwrite an existing `AGENTS.md` or Copilot instructions file. If a hook settings file is not valid JSON, the installer leaves it untouched, tells you, and stops.

After installing, open `/hooks` in Codex CLI once if you want it to run the hooks. Codex skips new or changed non-managed hooks until you trust them. Skills under `.agents/skills/` work without that step.

## How to use it

Start by setting the goal and one or two constraints:

```bash
python3 .adhd/bin/adhd.py init --goal "Add CSV export to the reports page" --constraint "Python 3.9+ stdlib only"
python3 .adhd/bin/adhd.py contract add --desc "CSV export escapes commas and quotes" --verify tests --effort high
python3 .adhd/bin/adhd.py brief
```

`adhd init` creates `.adhd/`, detects the project's verifiers, and snapshots test files so the tamper guard can spot changes. `adhd brief` shows the short map pointer, current constraints, open failures, contract status, and goal.

When you are ready to work, map the relevant files before reading the whole repo:

```bash
python3 .adhd/bin/adhd.py map --focus src/export.py --budget 1800
```

Run noisy commands through `adhd run` so raw output is kept on disk and only the useful part comes back:

```bash
python3 .adhd/bin/adhd.py run -- pytest -q
python3 .adhd/bin/adhd.py log run-0001 --grep FAILED --around 2
```

Record decisions, facts, and dead ends as you go:

```bash
python3 .adhd/bin/adhd.py remember --kind decision --text "Use the csv module" --why "It handles quoting rules" --anchor src/export.py:1-40
python3 .adhd/bin/adhd.py stale
python3 .adhd/bin/adhd.py recall "csv quoting"
```

Pick one failing contract item and verify it:

```bash
python3 .adhd/bin/adhd.py contract list
python3 .adhd/bin/adhd.py check F1
```

If a check fails twice, try more than one candidate directory:

```bash
python3 .adhd/bin/adhd.py check F1 --candidates ../fix-a,../fix-b
```

When a mistake repeats, turn it into a rule:

```bash
python3 .adhd/bin/adhd.py deadend --tried "String join for CSV rows" --why "Missed embedded quotes"
python3 .adhd/bin/adhd.py lesson --text "Use the csv module for CSV output" --tag python --global
python3 .adhd/bin/adhd.py promote L1 --pattern "join\(.*," --glob "src/*.py" --message "Use csv.writer instead of joining strings"
```

If you are moving a project over from the old occam-kit layout:

```bash
python3 .adhd/bin/adhd.py migrate
```

### Visual pack

After installing with `--pack code,visual` or `--pack all`:

```bash
python3 .adhd/bin/adhd.py visual init
python3 .adhd/bin/adhd.py visual lint
python3 .adhd/bin/adhd.py visual manifest
python3 .adhd/bin/adhd.py visual verify
```

`visual init` writes a starter `design-tokens.json`. Replace its values with your own colors, type scale, spacing, and radii. `visual lint` exits with status 1 when it finds hardcoded values that are not in the token file. If a line is a real exception, add `visual-ignore` in a comment on that line.

`visual manifest` writes `.adhd/asset-manifest.json`. You can fill in the `purpose`, `source`, and `license` fields by hand; the next manifest run keeps them. `visual verify` fails if an asset is missing, changed, or new and unlisted. Both commands register contract verifiers so `adhd check` can enforce them.

## Evals

The offline probes are deterministic `$0` unit integrity checks (not proof of live agent gains):

```bash
python3 scripts/adhd.py eval offline --write
```

It writes the table below to `eval/results.md`.

| Probe | What it measures | Result | Pass gate | Status |
| :--- | :--- | :--- | :--- | :--- |
| Command Output Reducer | Hand-picked error lines kept in 6 sample logs | 17/17 (100%), size ratio 8.6% | 100% | PASS |
| Append-Only Memory (BM25) | Recall@3, supersession leaks, staleness | 100%, 0 leaks, 100% | >=90%, 0, 100% | PASS |
| Ranked Repo Map (PageRank) | Target dependency hit rate at 220 tokens | 100% vs 0% unranked | > unranked | PASS |
| Cache-Safe Brief | Byte determinism and pinned survival at 75 tokens | 100% and 100% | 100% and 100% | PASS |
| Startup Context Surface | `AGENTS.md` lines and `skills/adhd*` frontmatter | 486 tokens (12 lines and 260 skill tokens) | <=600 tokens, <=350 skill tokens, <=25 lines | PASS |

The live scientific benchmark (`--suite scientific`) runs 4 self-contained multi-file repos x 3 chronological issues (220 noise tests each, isolated holdouts, and regression checks) with 6-arm component ablations (`--ablate`), paired permutation `p`-values, 95% bootstrap CIs, `pass^k`, forward transfer, backward forgetting, and a hard run-level spend cap (`--max-total-budget-usd`). Real runs spend real quota, so they are opt in; `--mock` smoke-tests the pipeline for free:

```bash
# free smoke test of the 6-arm scientific pipeline
python3 scripts/adhd.py eval live --suite scientific --mock --ablate --repo-limit 2 --k 2

# real budgeted runs (claude, agy, or codex)
python3 scripts/adhd.py eval live --suite scientific --agent claude --k 3 --max-total-budget-usd 5.0 --max-trial-budget-usd 0.75
python3 scripts/adhd.py eval live --suite scientific --agent claude --ablate --repo-limit 2 --k 2 --max-total-budget-usd 5.0
python3 scripts/adhd.py eval live --suite scientific --agent codex --k 2 --max-total-budget-usd 5.0
```

Token reduction is not the same thing as lower API cost. Only live paired results with `p < 0.05` count as a win; components that regress on real ablations are disabled via `.adhd/config.json` or pruned.

## What it can and cannot do

ADHD-kit cannot edit or delete messages that are already in a host agent's context. It can control what the agent sees next: reduced logs, ranked maps, BM25 recall, the brief injected at session start and after compaction, tool guards, and what counts as verified done.

## Development

The design notes live in [`docs/superpowers/specs/2026-12-26-adhd-kit-design.md`](docs/superpowers/specs/2026-12-26-adhd-kit-design.md). Research references live in [`skills/adhd/references/research-foundations.md`](skills/adhd/references/research-foundations.md). Contribution rules are in [`CONTRIBUTING.md`](CONTRIBUTING.md).

Run these before sending a change:

```bash
bash -n install.sh
python3 scripts/adhd.py audit skills --max-startup-tokens 350
python3 -m unittest discover -s tests -v
python3 scripts/adhd.py eval offline --write
python3 scripts/adhd.py eval live --mock --task-limit 3 --k 2
```

MIT License. See [`LICENSE`](LICENSE).
