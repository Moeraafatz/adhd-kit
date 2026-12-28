# ADHD-kit

> **The coping system for forgetful AI agents.**

`adhd-kit` is a free, MIT-licensed, zero-dependency agent harness for **Claude Code, Antigravity, OpenAI Codex CLI, Cursor, Gemini CLI, and GitHub Copilot**.

AI coding agents exhibit the same executive-function limits that everyday productivity scaffolding solves: narrow working memory, context rot over long runs, forgetting earlier decisions across resets, declaring "done" too early, and rationalizing broken work instead of checking it. The name **ADHD-kit** borrows the proven, practical coping tools people use to work reliably — writing things down externally, verifying against checklists, breaking work into small chunks, repeating goals where you see them, having an independent check, and removing distractions — with deep respect for people who live with ADHD.

---

## What It Builds (v1.1: Core + Code Pack + Visual Pack)

1. **Append-Only Bi-Temporal Memory (`.adhd/memory.jsonl`)** — Itemized records (`goal`, `constraint`, `decision`, `fact`, `deadend`, `lesson`, `open_question`) with `supersedes` deltas (never rewriting history), SHA-256 file-anchor staleness detection (`adhd stale`), calibrated `verified`/`inferred`/`unknown` confidence, and pure-stdlib BM25 recall (`adhd recall`) in any language, with Arabic spelling and common word endings handled. It matches words, not meaning, so it also lists other active items for the agent to scan.
2. **Anchor-Preserving Command Runner (`adhd run` & `adhd log`)** — Saves full raw command output untouched under `.adhd/logs/<id>.log` and returns the error lines, `file:line` references, assertion diffs, the end of the output and the summary. Short failures come back whole. Lines are recognised by pattern, so an unusual tool can still say something the short version misses: query the saved log (`adhd log`) instead of re-running.
3. **Contract Checklists & Verifiers (`adhd contract` & `adhd check`)** — Auto-detects `pytest`/`unittest`, `npm`/`pnpm test`, `tsc`, `eslint`, `ruff`/`mypy`, `go test`, `cargo test`, and `swift test`. **Only `adhd check`** can flip `passes: true` (recording log ID, timestamp, workspace hash, and promoted rule checks). A check that finds nothing to run, or a test command that runs zero tests, is reported as not OK. Supports Best-of-N `--candidates`.
4. **Task-Seeded Ranked Repo Map (`adhd map`)** — Multi-language symbol + reference extractor cached incrementally by `(mtime_ns, size)` under `.adhd/index/repo_index.json`, ranked via Personalized PageRank seeded by `--focus` and dirty files.
5. **Deterministic Cache-Safe Brief (`adhd brief`)** — 7-section layout (static map pointer first, goal recited last, zero wall-clock timestamps) where pinned invariants and open failures are never dropped.
6. **Learning Loop (`adhd deadend`, `adhd lesson`, `adhd recipe`, `adhd promote`)** — Turns dead ends into cross-project lessons (`~/.adhd/library/`), successes into reusable recipes, and repeated mistakes into regex/glob rules enforced by `adhd check`.
7. **Multi-Host Lifecycle Hooks (`adhd hook`)** — Non-destructive hook installation for **Claude Code** (`.claude/settings.json`), **Antigravity** (`.agents/hooks.json` / `~/.gemini/config/hooks.json`), and **OpenAI Codex CLI** (`.codex/hooks.json` / `~/.codex/hooks.json`), including `SessionStart` brief injection, single-command `PreToolUse` wrapping, `PostToolUse` test-tamper guard, and a `Stop` guard that holds the agent back once when files changed since the last check, or when the last check failed. A settings file that is not valid JSON is left untouched. In Claude Code and Antigravity a wrapped command still goes through your permission prompt, so you may be asked again for a command you had already allowed; in Claude Code's `auto` and `dontAsk` modes the hook only gives a tip. **Dormant in any folder without `.adhd/`.** Codex CLI requires a one-time `/hooks` review to trust newly installed hooks.
8. **Visual Pack (`adhd visual`, v1.1)** — `design-tokens.json` (`colors`, `type_scale`, `spacing`, `radii`) as pinned constraints, `adhd visual lint` flagging hard-coded colors/sizes in CSS/SCSS/TSX/JSX/SVG not in tokens, and a deterministic `.adhd/asset-manifest.json` (`adhd visual manifest` / `verify`) recording SHA-256, format, dimensions (PNG/JPEG/GIF/WebP/SVG/ICO parsed with stdlib), and preserved `purpose`/`source`/`license` metadata. Registers `visual_tokens` and `visual_assets` verifiers for `adhd check`.

> **Roadmap:** Writing pack (story bible + temporal continuity verifier) lands next; the Visual pack shipped in v1.1 (item 8). Core schemas already carry entity tags and bi-temporal fields so Writing plugs in without breaking changes.

---

## Honesty Boundary

Host agents own their conversation transcripts. `adhd-kit` **cannot** delete or edit messages already inside the host's context window. It **can** control:
- what enters context (reduced logs, ranked maps, BM25 recall),
- what the agent reads at session start and after compaction (`adhd brief` via hooks),
- what gets rewritten, flagged, or blocked at tool boundaries (`PreToolUse`, test-tamper `PostToolUse`, single-block `Stop`),
- what counts as verified done (`adhd check`).

---

## Verified Offline Integrity Evals (`$0`, Reproducible)

Run `python3 scripts/adhd.py eval offline --write` to reproduce [`eval/results.md`](eval/results.md) locally in `<2` seconds with zero API keys:

| Probe | Metric | Result | Pass Gate | Status |
| :--- | :--- | :--- | :--- | :--- |
| Command Output Reducer | Hand-picked error lines kept, 6 sample logs | **17/17 (100%)** (size ratio 8.6%) | 100% | PASS |
| Append-Only Memory (BM25) | Recall@3 / Supersession leaks / Staleness | **100%** / **0** / **100%** | >=90% / 0 / 100% | PASS |
| Ranked Repo Map (PageRank) | Target dependency hit rate @ 220 tok | **100%** vs 0% unranked | > unranked | PASS |
| Cache-Safe Brief | Byte determinism / Pinned survival @ 75 tok | **100%** / **100%** | 100% / 100% | PASS |
| Startup Context Surface | `AGENTS.md` + `skills/adhd*` frontmatter | **797 tok** (34L + 260 tok skills) | <=1000 tok (<=350 skills, <=100L) | PASS |

### Live Success-Adjusted Benchmarks (Opt-In, Owner-Triggered)

Token shrinkage alone does not guarantee lower API spend (see *Token Reduction Is Not Cost Reduction*, arXiv:2607.12161). `adhd-kit` therefore makes **no** synthetic API cost claims. To measure real `cost_per_solved_task` and `pass^k` (`k=3`) across 10 self-contained seeded-bug repos graded by isolated hidden holdout tests:

```bash
# Free $0 CI smoke test (verifies honest solver vs. test-deleting cheater guard)
python3 scripts/adhd.py eval live --mock --task-limit 3 --k 2

# Opt-in live benchmark (spends real API/subscription quota)
python3 scripts/adhd.py eval live --agent claude --k 3 --max-budget-usd 2.0
python3 scripts/adhd.py eval live --agent agy --k 3
```

---

## Quickstart & Install

Zero dependencies — **Python 3.9+ standard library only**.

```bash
# Project install (skills + .adhd/bin/adhd.py + Claude Code, Antigravity & Codex hooks)
./install.sh --target all --scope project --pack code --dir /path/to/your-repo

# Add the Visual pack (design-token lint + asset manifest)
./install.sh --target all --scope project --pack code,visual --dir /path/to/your-repo

# Global install (hooks remain dormant in any repo until you run `adhd init`)
./install.sh --target all --scope global --pack code

# Clean non-destructive uninstall (preserves your own hooks and settings)
./install.sh --target all --scope project --dir /path/to/your-repo --uninstall
```

> **Codex CLI:** After installing, open `/hooks` inside Codex once to review and trust the ADHD-kit hooks. Codex skips new or changed non-managed hooks until they are trusted; skills under `.agents/skills/` work without approval.

### Core CLI Commands

```bash
# 1. Initialize workspace (creates .adhd/, auto-detects verifiers, snapshots test files)
python3 .adhd/bin/adhd.py init --goal "Ship feature X" --constraint "Python 3.9+ stdlib only"

# 2. Add testable contract items and verify (only `adhd check` sets passes=true)
python3 .adhd/bin/adhd.py contract add --desc "Parser handles edge case" --verify tests --effort high
python3 .adhd/bin/adhd.py check F1

# 3. Map relevant files, run noisy commands, inspect saved logs
python3 .adhd/bin/adhd.py map --focus src/parser.py --budget 1800
python3 .adhd/bin/adhd.py run -- pytest -q
python3 .adhd/bin/adhd.py log run-0001 --grep AssertionError --around 2

# 4. Append-only memory, supersession, staleness, BM25 recall, and deterministic brief
python3 .adhd/bin/adhd.py remember --kind decision --text "Use ast" --why "Exact line spans" --anchor src/parser.py:1-40
python3 .adhd/bin/adhd.py stale
python3 .adhd/bin/adhd.py recall "parser line spans"
python3 .adhd/bin/adhd.py brief --budget 600

# 5. Learning loop & migration from legacy occam-kit
python3 .adhd/bin/adhd.py deadend --tried "Regex parser" --why "Broke on nested defs"
python3 .adhd/bin/adhd.py lesson --text "Use ast for Python syntax" --tag python --global
python3 .adhd/bin/adhd.py promote L1 --pattern "print\\(" --glob "src/*.py" --message "Use logging instead of print()"
python3 .adhd/bin/adhd.py migrate

# 6. Visual pack: tokens, lint, asset manifest, verify
python3 .adhd/bin/adhd.py visual init
python3 .adhd/bin/adhd.py visual lint
python3 .adhd/bin/adhd.py visual manifest
python3 .adhd/bin/adhd.py visual verify
```

---

## Scientific Foundations & Verification

Design and research references live in [`docs/superpowers/specs/2026-12-26-adhd-kit-design.md`](docs/superpowers/specs/2026-12-26-adhd-kit-design.md) and [`skills/adhd/references/research-foundations.md`](skills/adhd/references/research-foundations.md).

```bash
bash -n install.sh
python3 scripts/adhd.py audit skills --max-startup-tokens 350
python3 -m unittest discover -s tests -v
python3 scripts/adhd.py eval offline --write
python3 scripts/adhd.py eval live --mock --task-limit 3 --k 2
```

MIT License — see [`LICENSE`](LICENSE).
