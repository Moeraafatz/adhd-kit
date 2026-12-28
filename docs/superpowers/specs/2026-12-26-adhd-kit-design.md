# ADHD-kit — Design

> *The coping system for forgetful AI agents.*

Status: final draft for owner approval (post-builder-check) · Date: 2026-12-26 · Replaces: occam-kit v1.1.0
Research basis: `2026-12-26-adhd-kit-research.md` (same folder) (IDs like R3, A1, I7 below refer to it).

---

## 1. Intent

AI agents behave like a mind with ADHD: tiny working memory, attention that decays as context grows (R2), forgetting decisions across sessions, declaring "done" early (A5, A6), and trusting their own reasoning when they should check (I1).

ADHD-kit gives the agent the same coping system that works for people: write things down, use checklists, break work into small pieces, put reminders where you'll see them, have someone check your work, and remove distractions.

The owner wants one harness for **code, writing, and visuals**. For code specifically: **spend fewer tokens without ever losing context that matters**, and make the agent **smarter**, not just cheaper.

## 2. Goals, non-goals, anti-goals

**Goals**
1. Nothing important is ever lost: every compression keeps a restorable pointer (path + line range + hash).
2. Lower **cost per verified success**, not raw token count (A1).
3. "Done" means an external checker passed, not that the agent said so (I1, I7).
4. Rules are enforced by hooks and checks, not by hoping the agent remembers prose (A10, I3).
5. The harness gets smarter with use: failures become lessons, successes become recipes, repeated mistakes become automatic checks (I9, I3).
6. One core, three domain packs: code (first), writing, visuals.
7. Every claim of improvement is backed by a reproducible eval.

**Non-goals**
- Not a new agent runtime. It runs inside Claude Code, Antigravity, Codex, Cursor, Gemini CLI.
- No vector database or embeddings for code (A9). Lexical search + ranked maps.
- No direct model-API calls from the core.

**Anti-goals** (failure even if it "works")
- Headline token savings that raise real cost or lower solve rate (A1).
- Memory that gets regenerated and slowly loses detail (R4).
- Summaries that soften error messages (R3).
- Startup context bigger than ~1k tokens, or rules the agent must memorize.
- Unverifiable or inflated claims in the README.

## 3. Constraints

- Python 3.9+ **standard library only** for the core and all packs. Optional extras (e.g. a browser for screenshots) are detected, never required.
- All state is plain files under `.adhd/` (project) and `~/.adhd/` (global library). Human-readable, diffable, git-friendly.
- Primary targets: **Claude Code**, **Antigravity**, and **OpenAI Codex CLI** (native hooks). Cursor, Gemini CLI, and Copilot get the skills + rules fallback.
- Offline. No network calls in the core.
- MIT license carries over.

## 4. Approaches considered

| | Approach | Trade-off | Verdict |
| :-- | :--- | :--- | :--- |
| A | Upgrade occam-kit in place | Least work; core flaws (rewritten memory, advisory-only rules, no success measurement) stay patched, not fixed | Rejected |
| **B** | **New small core + domain packs, enforced by hooks** | Medium build; keeps zero-dep, cross-agent, plain-file strengths; fixes core flaws | **Chosen** (owner accepted recommendation) |
| C | Own agent runtime calling model APIs | Full control of caching/routing; becomes another agent CLI with API keys; loses "works inside your tools" | Rejected |

## 5. What the harness can and cannot control (honesty boundary)

The host agent owns its own conversation history. ADHD-kit **cannot** delete or mask messages already in the host's context. It **can** control:
- what enters context (tool outputs routed through `adhd run`, `adhd log`, `adhd map`, `adhd recall`),
- what the agent sees at session start and after compaction (`adhd brief` via hooks),
- when the agent is pushed to start fresh (milestone resets, A6),
- what gets blocked or flagged (hooks),
- what counts as done (`adhd check`).

All docs must state this boundary plainly.

## 6. Architecture

```mermaid
flowchart TD
  H["Host agent (Claude Code / Antigravity / ...)"] -->|hooks| K["adhd CLI (stdlib Python)"]
  H -->|skills + AGENTS.md map| K
  K --> M["Memory store"]
  K --> Q["Query tools: map / run / log / recall"]
  K --> C["Contract + verifiers"]
  K --> L["Learning loop"]
  K --> E["Eval harness"]
  P1["Code pack"] --> Q
  P1 --> C
  P2["Writing pack"] --> C
  P2 --> M
  P3["Visual pack"] --> C
  P3 --> M
```

### 6.1 State layout

```text
.adhd/
  memory.jsonl        # append-only itemized memory (see 6.2)
  contract.json       # checklist with verifiers (see 6.4)
  verifiers.json      # named checks: command + parser
  rules.json          # promoted mistake-guards (see 6.5)
  logs/<id>.log       # raw outputs from `adhd run`, never trimmed
  index/              # cached maps keyed by file mtime+size
  eval/               # eval results
~/.adhd/library/
  lessons.jsonl       # cross-project lessons
  recipes/<name>.md   # reusable workflows (+ optional script)
```

### 6.2 Memory store (R4, R5, A4, I6)

One JSON object per line, **append-only**. Updates are new lines; nothing is rewritten.

```json
{"id":"D7","kind":"decision","text":"Use PDFKit for merging","why":"native, offline",
 "anchors":[{"path":"src/merge.swift","lines":"10-42","sha":"ab12…"}],
 "status":"active","supersedes":"D3","pinned":false,
 "confidence":"verified","source":"docs.apple.com/pdfkit","tags":["pdf"],
 "t_valid":"2026-12-26T09:00Z","t_recorded":"2026-12-26T09:00Z"}
```

- `kind`: `goal | constraint | decision | fact | deadend | lesson | open_question`.
- `status`: `active | superseded | stale`. `adhd supersede D3 --by D7` marks the old one; history stays.
- `confidence`: `verified | inferred | unknown` (I6). `verified` requires a `source` or a passing verifier.
- **Staleness:** `adhd stale` re-hashes anchors; changed files flip linked items to `stale` and list them in the next brief.
- **Pinned set:** goal, active constraints, open failures, and items marked `pinned` always appear in the brief and can never be dropped by any budget (R10 livelock).
- **Recall:** `adhd recall "<query>"` → BM25 over active items (stdlib implementation), returns ID + one line each; `--detailed` returns full items.

### 6.3 Query tools (R1, R3, R7, A1, A2, A8)

All tools follow one output spec: `--format concise|detailed` (default concise), hard cap per call, and when truncated, end with an **actionable hint** ("narrowed to 40 of 312 matches — refine with `--path src/`").

- **`adhd run -- <cmd>`** — run a command, save full output to `.adhd/logs/<id>.log`, return the reduced view plus the log id. **Anchor-preserving reducer:** never drops error/exception lines, `file:line` references, assertion diffs, or the final summary; collapses passing noise and repeated frames with counts. Replaces `trim_run.py`.
- **`adhd log <id> [--grep P] [--lines A-B] [--around N]`** — query a saved log instead of re-running or reading it whole.
- **`adhd map [--focus f1,f2] [--budget N]`** — ranked repo map. Build a file graph from symbol definitions and references (Python `ast` for Python; regex extractors for JS/TS/Go/Rust/Java/Swift/C/C++/Shell), run personalized PageRank seeded by focus files + files touched this session, pack top-ranked signatures into the budget. Replaces `repo_map.py`.
- **`adhd recall`** — see 6.2.

### 6.4 Contract + verifiers (A5, A6, A11, I1)

`contract.json` = the checklist. Each item is small and testable:

```json
{"id":"F3","desc":"Merge two PDFs preserving bookmarks",
 "verify":["tests:test_merge_bookmarks"],"effort":"high",
 "passes":false,"evidence":null}
```

- `adhd check [F3]` runs the item's verifiers (from `verifiers.json`), stores evidence (log id, timestamp, git diff hash) and flips `passes`. **Only `adhd check` can set `passes: true`.**
- `effort: low | high` is the per-step effort hint (I5). The skill tells the agent: low = no extended thinking, no subagents; high = think at decision points, consider best-of-N.
- **Best-of-N (I2):** `adhd check --candidates dir1,dir2,…` runs verifiers across candidate worktrees and reports which pass. Only suggested for `effort: high` items that failed twice.
- **Independent review (A6):** for items whose verifier is a rubric rather than a command, the skill dispatches a fresh-context reviewer subagent given only the rubric, the diff, and verifier output — never the generator's reasoning.

### 6.5 Learning loop (I3, I9, R4)

- **Dead end → lesson:** `adhd deadend "tried X" --why "Y"` writes a `deadend` item; `adhd lesson` distills it into a reusable one-liner, optionally copied to `~/.adhd/library/lessons.jsonl` with tags.
- **Success → recipe:** after a contract item passes, `adhd recipe save <name>` stores the steps (and optional script) under `~/.adhd/library/recipes/`.
- **Mistake → mechanism:** `adhd promote <lesson-id> --pattern '<regex>' --glob '<files>' --message '<fix hint>'` adds a rule to `rules.json`. `adhd check` runs all rules; violations fail with the fix hint.
- The brief pulls the top-k lessons/recipes matching current contract items (BM25 over tags + text).

### 6.6 The brief (A5, R8, A6)

`adhd brief` is what the agent reads at session start and after compaction. Deterministic, cache-friendly order — static first, volatile last, goal recited at the end (R8):

1. Static map pointer (path to `AGENTS.md` sections; never inlined content).
2. Active constraints and decisions (pinned + top-ranked), with IDs.
3. Stale items needing attention.
4. Relevant lessons/recipes (top-k).
5. Contract status: passed / failing / next item + its effort.
6. Open failures with log ids.
7. **Goal + next action** (recited last).

Default budget ~600 tokens; pinned items exceed the budget rather than being dropped, and the brief says so.

### 6.7 Hooks (A10, I3, I8)

Shipped as config snippets + one command `adhd hook [--host claude|antigravity|codex] <event>` (auto-detecting host from stdin JSON keys if `--host` is omitted).

- **Dormancy rule (Owner Decision):** On every event, `adhd hook` walks up from `cwd` / `workspacePaths[0]` looking for `.adhd/`. If `.adhd/` is absent, it exits `0` immediately (emitting `{}` for Antigravity/Codex, empty stdout for Claude Code). Global hook installs never create files or block `Stop` in uninitialized folders.
- **Non-destructive config merge:** `install.sh` merges an `"adhd-kit"` hook group into `.agents/hooks.json` or `~/.gemini/config/hooks.json` (Antigravity), tagged command entries into `.claude/settings.json` or `~/.claude/settings.json` (Claude Code), and tagged command entries into `.codex/hooks.json` or `$CODEX_HOME/hooks.json` / `~/.codex/hooks.json` (Codex CLI), removing only its own entries on `--uninstall`. Codex requires one-time review/trust via `/hooks` before non-managed hooks run.

**Claude Code mappings:**

| Event | Action |
| :--- | :--- |
| `SessionStart` (incl. after compact) | Returns `hookSpecificOutput.additionalContext` with `adhd brief`. |
| `PreToolUse` (`Bash`) | Rewrites single unwrapped test/build runner commands via `hookSpecificOutput.updatedInput.command` to `python3 <adhd_bin> run -- <cmd>`, without a `permissionDecision` so the user's own permission prompt still applies (leaves compound shell pipelines untouched and returns `additionalContext` hint instead; the same in `auto` and `dontAsk` modes, which refuse a command changed by a hook). |
| `PostToolUse` (`Edit\|Write`) | **Test-tamper guard:** if a test file changed while a contract item is failing, flags removed assertions, added `skip`/`xfail`, unconditional `return True`, or weakened comparisons via `additionalContext`. |
| `PreCompact` | Snapshots contract/memory status and reminds agent to `adhd remember` unsaved findings. |
| `Stop` | If `stop_hook_active` is false and tracked files changed since last `adhd check`, or that check was not OK and this was not yet said, returns `{"decision":"block","reason":"Run \`adhd check\` before finishing."}`. |

**Antigravity mappings** (strict protojson camelCase per `agy-customizations/docs/hooks.md`):

| Event | Matcher | Action |
| :--- | :--- | :--- |
| `SessionStart` | N/A | Emits `{"injectSteps":[{"systemMessage":{"systemMessage":"<adhd brief>"}}]}`. |
| `PreToolUse` | `"run_command"` | For single unwrapped test/build commands, emits `{"decision":"ask","overwrite":{"CommandLine":"python3 <adhd_bin> run -- <cmd>"}}`; otherwise `{}`. |
| `PostToolUse` | `"edit_file\|write_file"` | Runs test-tamper guard on disk without setting `overwriteResult` (preserving normal tool output); queues any warning in `.adhd/.pending_notices.json` and returns `{}`. |
| `PreInvocation` | N/A | Flushes `.adhd/.pending_notices.json` once via `injectSteps` (`systemMessage`) and clears the file; otherwise `{}` (fast path, debounced). Note: Antigravity has no `PreCompact` event. |
| `Stop` | N/A | When `continuationActive` is false, `terminationReason == "NO_TOOL_CALL"`, and tracked files changed since last `adhd check`, or that check was not OK and this was not yet said, emits `{"decision":"continue","reason":"Run \`adhd check\` before finishing."}`; otherwise `{}`. |

**OpenAI Codex CLI mappings** (canonical hook payloads, `hooks.json` at `.codex/hooks.json` or `$CODEX_HOME/hooks.json`):

| Event | Matcher | Action |
| :--- | :--- | :--- |
| `SessionStart` | omitted (all sources) | Returns `hookSpecificOutput.additionalContext` with `adhd brief`. |
| `PreToolUse` | `^Bash$` | Rewrites single unwrapped test/build commands via `hookSpecificOutput.permissionDecision="allow"` + `updatedInput.command`; otherwise returns `hookSpecificOutput.additionalContext` hint (never `updatedInput` without `allow`; Codex asks for approval separately, in `PermissionRequest`). |
| `PostToolUse` | `^apply_patch$` | Extracts patched paths from `tool_input.command` (`*** Update/Add/Delete File:`, `*** Move to:`) and runs test-tamper guard on test paths; warns via `hookSpecificOutput.additionalContext`. |
| `PreCompact` | omitted (manual/auto) | Snapshots contract/memory status and returns `systemMessage` reminder. |
| `Stop` | omitted | If `stop_hook_active` is false and tracked files changed since last `adhd check`, or that check was not OK and this was not yet said, returns `{"decision":"block","reason":"Run \`adhd check\` before finishing."}`; otherwise `{}`. |

Hosts without hooks (Cursor, Gemini CLI, Copilot): the same rules appear in the skill, clearly marked as advisory.

### 6.8 Skills and instruction surface (I3, A3)

- `AGENTS.md` ≤ 100 lines: a **map** — what ADHD-kit is, the 6 commands most used, where deeper docs live. No rule lists.
- Skills (short frontmatter, bodies loaded on demand):
  - **Phase 1 (v1.0 — this build):** Core + Code pack:
    - `adhd` — the core loop: brief → pick contract item → work → `adhd check` → remember/lesson → next. Includes effort guidance and "look facts up, don't reason about them" (I5).
    - `adhd-brainstorm` — kept from occam-kit (Socratic scoping → decision spec → contract items).
    - `adhd-research` — kept research gate; writes `fact` items with `confidence` + `source`.
    - `adhd-code` — Code pack guidance.
  - **Phase 2:** `adhd-visual` shipped in v1.1 (see §7.3); `adhd-writing` remains next.
- Each tool doc includes 1–2 usage examples instead of long prose (A3).
- `occam-frugal-router` is folded into `adhd` (effort hints); the T0–T3 ladder becomes guidance, not a separate skill.

## 7. Domain packs

Scope boundary (Owner Decision): **Phase 1 (v1.0)** builds Core + Code pack only and proves it end-to-end. Writing and Visual packs are **Phase 2 (v1.1+)**, documented now so `memory.jsonl` tags/bi-temporal fields and `verifiers.json` stay pack-ready with zero breaking schema changes later.

### 7.1 Code pack (Phase 1 — v1.0)
- Verifier auto-detection: pytest/unittest, npm/pnpm test, tsc, eslint, ruff/mypy, go test, cargo test, swift test. Writes `verifiers.json` on `adhd init`.
- Map extractors (6.3), reducer patterns for common runners, test-tamper guard patterns per language.

### 7.2 Writing pack (Phase 2 — designed now so Core schemas stay pack-ready)
- **Story/project bible** = memory items with `kind: fact` and entity tags (`char:Mira`, `place:Harbor`, `timeline:ch3`). Bi-temporal fields carry story time where it matters ("Mira is 17 in ch1–5, 18 from ch6").
- `adhd map` for prose = outline map (headings, scene markers, entity mentions per chapter).
- **Continuity verifier:** deterministic pass flags entity facts contradicted by simple patterns (names, ages, numbers, places); a rubric-based fresh reviewer checks the chapter against relevant bible facts (W1). Focus checks on middle chapters, where errors peak.
- Style guide as pinned constraints.

### 7.3 Visual pack (shipped in v1.1)
- `design-tokens.json` (`colors`, `type_scale`, `spacing`, `radii`) as pinned constraints. `adhd visual init` writes a starter token file, records a pinned constraint, and registers the `visual_tokens` verifier.
- **Token lint** verifier (`adhd visual lint`): flags hard-coded colors (hex/rgb/hsl) and token-property sizes in CSS/SCSS/TSX/JSX/SVG not in tokens (stdlib regex, zero deps), with `--json` reports and a line-level `visual-ignore` escape hatch.
- **Asset manifest** (`adhd visual manifest` / `adhd visual verify`): `.adhd/asset-manifest.json` records path, SHA-256, bytes, format, dimensions (PNG/JPEG/GIF/WebP/SVG/ICO parsed with stdlib), and preserves editable `purpose`/`source`/`license` fields across regeneration; `verify` fails on missing, changed, or new unlisted assets and registers `visual_assets`.
- Optional screenshot verifier remains optional/host-dependent; otherwise use a rubric reviewer on provided images.

## 8. Eval harness (A1, A11)

Two layers.

**Offline, deterministic (CI, $0):**
- Reducer: share of hand-picked error lines kept on sample logs (must be 100%), size ratio.
- Memory: recall@k on scripted fact sets; supersession correctness; staleness detection.
- Map: does the ranked map include the files a fixture change touches?
- Brief: stable byte-for-byte output for same state (cache safety).

**Live, success-adjusted (Owner Decision: runner built now, paid runs owner-triggered):**
- Phase 1 builds `adhd eval live --agent claude|agy [--mock]` plus 10 self-contained seeded-bug code task repos (each with hidden verification tests) and deterministic `--mock` smoke tests in CI. (Writing-continuity live tasks move to Phase 2 alongside the Writing pack.)
- Full paid live runs (`k=3`, baseline vs. ADHD-kit) are **opt-in and triggered by the owner** when quota/budget allows; the build never spends API dollars or CLI quota unprompted.
- Records solve rate, total billed cost, turns, cache read share. Reports **cost per solved task** and `pass^k` for `k=3`.
- **README honesty rule:** Until the owner runs `adhd eval live`, `README.md` ships **verified offline eval metrics only** (anchor preservation %, recall@k, supersession/staleness accuracy, ranked-map hit rate, brief cache stability, startup token audit) and drops `occam-kit`'s synthetic `-93.9%` table. Live `cost-per-solved-task` and `pass^k` tables populate strictly from real `adhd eval live` JSON reports.

## 9. Migration from occam-kit

- Rename repo/package to `adhd-kit`; dual binary resolution: `.adhd/bin/adhd.py` for project installs and `~/.adhd/bin/adhd.py` for global installs (hooks invoke whichever is installed), plus optional shell shim.
- `adhd migrate` imports `.occam/state.json` → memory items (goal, constraints, decisions, dead ends) and steps → contract items (with `verify: []` and `passes: false`).
- `cite_check.py` folds into `adhd-research`; `token_budget.py` stays as the skill-audit tool (`adhd audit`).
- Existing tests are ported; `install.sh` keeps `--target`, `--scope`, `--dry-run`, `--uninstall`, adds non-destructive hook installation for Claude Code, Antigravity, and OpenAI Codex CLI, and adds `--pack code[,writing,visual]|all` (defaults to `code` in v1.0) so code-only projects never pay startup token tax for unused domain skills.

## 10. Build order

**Phase 1 (v1.0 — current build):**
1. Rename + skeleton CLI + offline eval scaffolding.
2. Memory store + brief + `SessionStart`/`PreCompact` hooks.
3. `adhd run` / `adhd log` reducer + test-tamper guard + `Stop` hook.
4. Contract + verifiers + code-pack auto-detection.
5. Ranked map.
6. Learning loop (lessons, recipes, promote).
7. Live eval runner (`claude` + `agy`), 10 code task repos, and `--mock` CI smoke test (paid run owner-triggered).

**Phase 2 (v1.1+ — after Code is proven):**
8. Writing pack + writing-continuity live eval tasks.
9. Visual pack (shipped in v1.1).

Each step ships with its offline eval passing.

## 11. Success criteria

- All offline evals, unit/integration tests, and `adhd eval live --mock` green in CI on Python 3.9 and 3.12.
- Startup context (`AGENTS.md` + installed v1.0 skill frontmatter) ≤ 1,000 tokens (skill frontmatter target ≤ 350 tokens).
- Zero third-party dependencies in core and packs.
- Live eval gate: `README.md` ships offline eval numbers only until the owner runs `adhd eval live`; once run, `README.md` records actual live solve rate and `cost-per-solved-task` honestly (including regressions if any).

## 12. Decisions and calls

**Locked by owner:**
- Approach B (new small core + domain packs, enforced by hooks).
- Name `adhd-kit`, state dir `.adhd/`.
- Phase 1 = Core + Code pack first; Writing and Visual packs follow in Phase 2 after Code is proven.
- Live eval runner (`claude` + `agy`) + 10 code repos + `--mock` smoke tests built now; paid live runs are owner-triggered.
- Global hooks are dormant until `adhd init` creates `.adhd/` in a workspace.

**Calls made by designer (for owner to check while reading):**
- Tagline: *"The coping system for forgetful AI agents."*
- BM25 lexical recall in stdlib; no embeddings anywhere in v1.0.
- Brief budget ~600 tokens; pinned items exceed the budget rather than dropping.
- `Stop` hook blocks once per turn, not repeatedly.
- Non-destructive JSON hook merging in `.claude/settings.json`, `.agents/hooks.json` / `~/.gemini/config/hooks.json`, and `.codex/hooks.json` / `~/.codex/hooks.json`.
- `PreToolUse` command rewriting applies only to single unwrapped test/build commands; compound shell pipelines stay untouched (hint only).
- `install.sh --pack` flag (default `code` in v1.0) to avoid unused skill startup tax.
- `README.md` reports verified offline metrics only until the owner runs `adhd eval live`.

## 13. Left to the builder

- Internal module layout, BM25 parameters, PageRank iteration details.
- Exact reducer heuristics per test runner, as long as anchor preservation holds.
- Exact regex sets for tamper guard and token lint.
- Wording of skill bodies within the token limits.
