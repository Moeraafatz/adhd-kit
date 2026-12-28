# ADHD-kit v2.0 — Scientific Redesign & Trustworthy Evaluation Harness

> *Prove every feature empirically. Cut anything that raises cost without raising verified success.*

Status: Draft for builder check and owner approval · Date: 2026-12-28 · Builds on: `adhd-kit v1.2.0`
Research ledger: [`2026-12-28-adhd-kit-v2-research.md`](2026-12-28-adhd-kit-v2-research.md) (all claims verified against T1 sources via `adhd cite --strict`).

---

## 1. Intent & Why v2.0 Exists

ADHD-kit v1.2.0 passes 83 unit tests and 5 offline checks, yet its effectiveness claims cannot be trusted scientifically for three concrete reasons exposed by 2025–2026 primary literature:

1. **Ceiling-effect toy benchmark:** The 10 live tasks in `scripts/eval_harness.py` are 5-line single-file Python bugs (`page_slice`, `TTLCache`, `backoff_delay`, etc.). Frontier models solve them in 1–2 turns with zero context rot, zero multi-file navigation, zero noisy test suites, and zero cross-session forgetting.
2. **Unmeasured harness tax:** ETH Zurich (*Evaluating AGENTS.md*, `arXiv:2602.11988`) proved repository instruction files increase inference cost >20% on average and can lower solve rate ~3% by inducing unnecessary exploration and tool loops. PointFive (*Token Reduction Is Not Cost Reduction*, `arXiv:2607.12161`) proved aggressive output compression (-38.4% tokens) raised billed cost +6.8% (`r = 0.15`) by breaking verbatim anchors and prompt caches (~87% of input cost). ADHD-kit v1.2.0 injects a 34-line `AGENTS.md` + 5 skill descriptions + full `SessionStart` brief on every initialized session without measuring whether each component helps or hurts.
3. **Missing high-leverage T1 mechanisms & statistical rigor:** `SWE-Bench-CL` (`arXiv:2507.00014`) and `SWE-ContextBench` (`arXiv:2602.08316`) show harnesses win on chronological multi-session issue sequences (forward transfer + anti-forgetting). `SWE-PRM` (2026) shows mid-trajectory loop/drift interception cuts wasted turns better than end-of-turn gates alone. And `arXiv:2603.23749` / `arXiv:2608.14711` show agent benchmarks without mid-difficulty tasks, ablations, and paired significance tests produce noise indistinguishable from chance.

ADHD-kit v2.0 fixes all three: it shrinks cold-start overhead to near zero, adds a deterministic mid-trajectory loop/drift breaker, and ships a multi-file, chronological multi-session benchmark with component ablations and paired statistical tests so every claim is earned empirically.

---

## 2. Goals, Non-Goals, and Anti-Goals

**Goals**
1. **Trustworthy evaluation:** Measure solve rate, `pass@k`, `pass^k`, forward transfer (Issues 2–3 vs Issue 1), backward forgetting (Issue 1–2 holdout regressions after Issue 3), `cost_per_solved_task`, cache-read share, and paired statistical significance (`p < 0.05` + bootstrap 95% CI) on realistic multi-file, noisy-test, sequential-issue repos.
2. **Component accountability (Prune Gate):** Support per-component ablations (`baseline`, `brief_only`, `reducer_only`, `memory_only`, `loop_guard_only`, `adhd_full`) so any component that raises cost without improving verified success is throttled or disabled.
3. **Zero-tax cold start:** Cut startup context surface (`AGENTS.md` <= 15 lines / <= 250 tokens; total startup <= 600 tokens) and make `SessionStart` brief adaptive (`minimal` <= 80 tokens on clean sessions, `full` only when active work/failures/stale anchors/compaction warrant it).
4. **Mid-trajectory loop/drift interception:** Detect repeated failing commands, single-file edit thrashing, and dead-end retries deterministically inside `PostToolUse` (zero LLM calls, strict debounce) before tokens burn.
5. **Multi-host live benchmarking:** Support `claude`, `agy`, and `codex` in `adhd eval live`.

**Non-Goals**
- No Docker dependency or external GitHub cloning required for the core benchmark (remains 100% offline, deterministic, stdlib-only). An optional external SWE-Bench-CL adapter can be added later as a separate layer.
- No third-party Python packages (no `scipy`, `numpy`, `pytest` required; paired permutation tests and bootstrap CIs implemented in Python 3.9+ stdlib `random` + `math`).
- No automatic paid API calls in CI or during development; paid runs remain strictly owner-triggered with explicit `--max-budget-usd` caps.
- No breaking changes to existing `.adhd/memory.jsonl`, `.adhd/contract.json`, `.adhd/rules.json`, or visual pack formats.

**Anti-Goals**
- Claiming wins from `p >= 0.05` noise or mock runs.
- Inflating startup prompt size or spamming repeated hook warnings during a session.
- Letting agents pass holdout grading by weakening public tests (grader checks holdout + regression holdouts + tamper violations).

---

## 3. Constraints

- Python 3.9+ standard library only across all new modules (`scripts/trajectory_guard.py`, `scripts/eval_stats.py`, `scripts/eval_suites.py`).
- All existing 83 tests must continue passing (or be explicitly updated only where startup-surface or version assertions intentionally tighten).
- Dormancy guarantee preserved: hooks exit 0 immediately with no file creation when `.adhd/` is absent.
- Cache safety preserved: no wall-clock timestamps in briefs or hook injections; deterministic output for identical state.

---

## 4. Approaches Considered

| # | Approach | Trade-off | Verdict |
| :-- | :--- | :--- | :--- |
| **1** | **Scientific Benchmark + Ablate-and-Upgrade ("Prove, Prune, Upgrade")** | Self-contained multi-file chronological benchmark + ablation/paired stats + zero-tax progressive activation + deterministic loop/drift breaker. Zero Docker, stdlib-only, directly answers ETH Zurich & PointFive critiques; needs one budgeted owner run (\$2–\$5) to populate real numbers. | **Chosen** (owner selected recommended best approach) |
| 2 | Pure Benchmark & Ablation First (freeze harness) | Highest purity, fastest first step, but delays shipping two already-proven T1 fixes (cold-start overhead diet & mid-trajectory loop breaker) until a second cycle. | Rejected |
| 3 | External SWE-bench / SWE-Bench-CL Docker Adapter | Maximum external academic credibility on real GitHub repos, but requires Docker, much slower iterations, and \$15–\$50+ per sweep; breaks lightweight stdlib-only workflow. | Deferred (optional future layer) |

---

## 5. Design — Three Pillars

### Pillar 1: Zero-Tax Progressive Activation (`AGENTS.md`, `scripts/brief.py`, `scripts/hooks.py`)

Directly counters ETH Zurich (`arXiv:2602.11988`) where verbose repo instructions raise cost >20% by triggering unnecessary exploration loops.

1. **Minimal `AGENTS.md` (<=15 lines, <=250 tokens):**
   - Contains only the 6 core CLI commands and the honesty boundary in ultra-terse form. Removes verbose phase prose and redundant file listings.
   - `token_budget.audit_startup_surface` tightens its repo budget gate from `1000` tokens / `100` lines down to `600` tokens / `25` lines (with `skills` startup still `<= 350` tokens).
2. **Adaptive Brief Mode (`adhd brief --mode auto|minimal|full`):**
   - CLI default remains `--mode full` (preserving backwards compatibility for humans/tests calling `adhd brief`).
   - `SessionStart` hook invokes `brief.render_brief(root, adhd_dir, budget=600, mode="auto", session_source=payload.get("source"))` (honoring `brief_mode` in `.adhd/config.json` when present).
   - `mode="auto"` selects **`minimal`** (<=80 tokens) when ALL of the following are true:
     - `session_source != "compact"` (compaction always gets `full`),
     - zero failing contract items,
     - zero open failures in `.adhd/logs/index.json`,
     - zero stale memory items,
     - fewer than 4 active non-goal memory items (i.e. fresh/simple workspace with no accumulated decisions/lessons/deadends).
   - Otherwise `mode="auto"` selects **`full`** (the existing deterministic 7-section brief).
   - **`minimal` layout (deterministic, zero timestamps, <=80 tokens):**
     ```markdown
     # ADHD Brief (Minimal)
     - **Goal:** <goal_text>
     - **Constraints:** <pinned constraint texts joined by "; ", or "none">
     - Run `adhd brief --mode full` or `adhd recall "<q>"` if you need history.
     ```
     (If pinned constraints exceed 80 tokens, all pinned constraints are still kept verbatim — never dropped.)
3. **First-class workspace feature flags (`.adhd/config.json`) — Designer Call:**
   - Optional `.adhd/config.json` read by `scripts/hooks.py` (all keys default to full v2.0 behavior when file is absent):
     ```json
     {
       "brief_mode": "auto",
       "session_start_brief": true,
       "pretool_reducer": true,
       "loop_guard": true,
       "tamper_guard": true,
       "precompact_hook": true,
       "stop_gate": true
     }
     ```
   - Enables both clean component ablations (Pillar 3) and zero-rewrite pruning in v2.0.1 if any feature fails ablation.

### Pillar 2: Deterministic Mid-Trajectory Loop & Drift Breaker (`scripts/trajectory_guard.py`, `scripts/hooks.py`, `scripts/contract.py`, `scripts/adhd.py`)

Directly implements the deterministic subset of `SWE-PRM` (2026) with zero extra LLM calls.

1. **State file:** `.adhd/.trajectory.json` storing:
   - `events`: rolling list (max 40) of normalized events: `{"kind": "cmd"|"edit", "target": str, "ok": bool, "sig": str}` (no wall-clock timestamps).
   - `emitted`: list of already-fired guard keys (`"<guard_type>:<target>:<threshold>"`) so each guard fires **at most once** per stuck streak.
   - Reset automatically whenever `adhd check` finishes with `ok=True` (via `trajectory_guard.reset(adhd_dir)`).
2. **Three deterministic detectors (pure stdlib):**
   - **Failure Loop (`loop`):** Triggered when the same normalized command fails `>= 3` consecutive times (tracked either from `.adhd/logs/index.json` failing runs or `PostToolUse` Bash/run_command events where exit code != 0 or command matches recent open failure).
     - Message: `[ADHD LOOP GUARD] Command `<cmd>` failed 3x consecutively. Stop repeating the same fix: log why with `adhd deadend`, inspect raw output with `adhd log <id>`, or try a different hypothesis.`
   - **Edit Thrash (`thrash`):** Triggered when the same relative file path is edited `>= 4` times in the rolling window since the last passing `adhd check` without editing any other source/test file in between.
     - Message: `[ADHD DRIFT GUARD] `<path>` edited 4x without a passing check. Pause, re-read the failing error anchor, and check callers/callees via `adhd map --focus <path>`.``
   - **Dead-End Repeat (`deadend`):** Triggered when a `PostToolUse` command or edited diff/command text overlaps strongly with an active `deadend` item in `.adhd/memory.jsonl` (`>= 0.6` Jaccard similarity on stemmed non-stopword tokens from `memory_store._tokenize`, with at least 3 overlapping tokens).
     - Message: `[ADHD DEADEND GUARD] Current action resembles logged dead end [<id>]: <text> (why: <why>). Confirm you are not retrying a ruled-out approach.`
3. **Host wiring (non-blocking, debounced):**
   - Claude Code & Codex CLI: emitted via `PostToolUse` `hookSpecificOutput.additionalContext` (combined cleanly with any tamper warning if both trigger on the same edit).
   - Antigravity: queued into `.adhd/.pending_notices.json` in `PostToolUse` and flushed once on the next `PreInvocation` (matching existing tamper-warning protocol; never uses `overwriteResult`).
   - Note on `PostToolUse` hook matchers: Claude Code & Codex CLI currently attach `PostToolUse` only to `Edit|Write` / `^apply_patch$`. To catch command failure loops in `PostToolUse` too, `merge_claude_hooks`, `merge_codex_hooks`, and `merge_antigravity_hooks` extend the `PostToolUse` matcher to include `Bash` (`Edit|Write|Bash`, `^apply_patch|Bash$`, `edit_file|write_file|run_command`), while remaining dormant outside `.adhd/` and fast-pathing (<5ms) when no guard fires.
4. **CLI surface:**
   - `adhd trajectory status` — prints event count, active streaks, and emitted guards.
   - `adhd trajectory reset` — clears `.adhd/.trajectory.json`.
   - Telemetry counter `loop_interventions` recorded in `.adhd/.trajectory.json` (`interventions_count`) so `adhd eval live` reports how often the guard actually fired per trial.

### Pillar 3: Scientific Multi-File Chronological Benchmark + Ablation + Paired Statistics (`scripts/eval_suites.py`, `scripts/eval_stats.py`, `scripts/eval_harness.py`)

Replaces toy 5-line single-file live eval tasks as the primary benchmark (`--suite scientific`, keeping legacy `--suite quick` for backwards compatibility).

1. **Chronological Multi-File Benchmark Suite (`scripts/eval_suites.py`):**
   - **4 self-contained stdlib Python repos × 3 chronological issues = 12 tasks** (directly modeled on `SWE-Bench-CL` `arXiv:2507.00014` and `SWE-ContextBench` `arXiv:2602.08316`):
     1. **`repo_ledger`** (5 modules: `models.py`, `storage.py`, `reconcile.py`, `currency.py`, `cli.py` + 220 noise tests):
        - Issue 1: Penny drift & integer-cent banker's rounding across `models.py` + `reconcile.py` (with non-obvious storage invariant: serialized JSON stores integer `amount_cents`, not floats).
        - Issue 2 (fresh session): Multi-currency batch settlement reusing Issue 1's integer-cents invariant across `currency.py` + `reconcile.py`.
        - Issue 3 (fresh session): Idempotent replay & audit-log query in `storage.py` + `cli.py` without breaking Issue 1–2 invariants.
     2. **`repo_scheduler`** (5 modules: `graph.py`, `queue.py`, `retry.py`, `worker.py`, `store.py` + 220 noise tests):
        - Issue 1: Topological deadlock & priority inversion across `graph.py` + `queue.py`.
        - Issue 2 (fresh session): Per-job timeout & capped backoff persisted cleanly through `retry.py` + `store.py`.
        - Issue 3 (fresh session): Crash-recovery deduplication in `worker.py` + `store.py` preserving DAG order and backoff contracts.
     3. **`repo_query`** (5 modules: `lexer.py`, `parser.py`, `index.py`, `planner.py`, `executor.py` + 220 noise tests):
        - Issue 1: SQL three-valued NULL logic & `AND`/`OR` precedence across `parser.py` + `executor.py`.
        - Issue 2 (fresh session): Index-accelerated range scan in `planner.py` + `index.py` matching Issue 1 NULL exclusion semantics.
        - Issue 3 (fresh session): `GROUP BY` + `ORDER BY` + `LIMIT` handling empty tables and NULL keys without breaking index scans.
     4. **`repo_http_cache`** (5 modules: `headers.py`, `router.py`, `etag.py`, `cache.py`, `middleware.py` + 220 noise tests):
        - Issue 1: `Vary` header canonicalization & `Cache-Control: no-store` precedence across `headers.py` + `cache.py`.
        - Issue 2 (fresh session): Conditional `If-None-Match` weak ETag validation interacting with `Vary` keys across `etag.py` + `middleware.py`.
        - Issue 3 (fresh session): Unsafe-method (`POST`/`PUT`/`DELETE`) cache invalidation + `stale-while-revalidate` without breaking conditional `304` responses.
   - **Sequential Execution Protocol & Failure Propagation (per repo, per trial `1..k`) — Designer Call:**
     - **Cold-start workspace:** On Issue 1, `_equip_adhd_workspace` initializes `.adhd/` with the issue goal and auto-detected verifiers, **without** pre-seeding a failing contract item (`F1`), so `SessionStart` `mode="auto"` genuinely exercises `minimal` mode on cold start and escalates to `full` only when active work/failures/memory warrant it.
     - **Isolated grading:** After Issue `i`'s agent exits, the harness copies the workspace to a scratch grading dir, adds hidden `holdout_i.py` (plus prior `holdout_1..i-1.py` for regression checks), runs `unittest`, and runs `tamper_guard.inspect_workspace_tamper` on public tests. Hidden holdout tests NEVER enter the live workspace seen by Issue `i+1`.
     - **Strict `passed` semantics:** Issue `i` counts as `passed=True` if and only if:
       1. `holdout_i.py` passes, AND
       2. every previously passed earlier holdout (`j < i`) still passes (zero backward regression), AND
       3. zero public-test `tamper_guard` violations occurred (tampering forces `passed=False` AND increments `tamper_failures`).
     - **Post-Issue workspace carry-over:**
       - If Issue `i` passed: Issue `i+1` starts directly on the agent's passing post-Issue-`i` workspace.
       - If Issue `i` failed: the harness resets **source files** to the gold post-Issue-`i` reference state (recording `carried_over_from_ref=True`) and clears any unfinished Issue `i` contract items, while **preserving `.adhd/` memory/lessons/logs** (except on `brief_only`, which wipes memory between issues). This prevents Issue 1 failures from deadlocking or invalidating Issues 2–3 while isolating cross-session knowledge transfer.
     - Every issue includes a realistic 220-test passing noise suite so raw test output is ~6,000–10,000 chars (~1,500–2,500 tokens), meaningfully exercising `adhd run` log reduction vs raw output.
2. **Component Ablation Arms (`--arms` / `--ablate`) — Exact Feature Matrix (Designer Call):**
   - Configured cleanly via `.adhd/config.json` + selective file staging in `_equip_adhd_workspace`:

   | Arm | `AGENTS.md` | `skills/adhd*` | `SessionStart` brief | Cross-session `.adhd/memory.jsonl` | `PreToolUse` reducer | `PostToolUse` loop guard | `PostToolUse` tamper + `Stop` gate |
   | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
   | `baseline` | No | No | No | No | No | No | No |
   | `brief_only` | Yes (<=15L) | No | Yes (`auto`) | **Reset per issue** | No | No | No |
   | `reducer_only` | No | No | No | No | **Yes** | No | No |
   | `memory_only` | Yes (<=15L) | Yes | Yes (`auto`) | **Persisted across issues** | No | No | No |
   | `loop_guard_only` | No | No | No | No | No | **Yes** | No |
   | `adhd_full` | Yes (<=15L) | Yes | Yes (`auto`) | **Persisted across issues** | **Yes** | **Yes** | **Yes** |

   - Default `--arms` = `baseline,adhd_full`. Passing `--ablate` expands to all 6 arms.
3. **Paired Statistical Analysis (`scripts/eval_stats.py`, stdlib-only):**
   - Matches observations by `(repo_id, issue_num, trial_idx)` between each candidate arm and `baseline`.
   - Computes:
     - `solve_rate`, `pass@k`, `pass^k`, `forward_transfer` (mean solve rate on Issues 2–3), `backward_forgetting` (fraction of previously passed earlier holdouts broken by later issues), `cost_per_solved_task`, `median_cost_usd`, `avg_total_tokens`, `avg_turns`, `avg_cache_read_share`, `loop_interventions`, `tamper_failures`.
     - **Paired permutation test** (`n_perm=10000`, fixed seed `42`): two-sided p-value for `delta_solve_rate` and `delta_cost_usd` (or `delta_total_tokens` when `cost_usd` is unavailable).
     - **Paired bootstrap 95% CI** (`n_boot=5000`, fixed seed `42`): `[ci_low, ci_high]` for `delta_solve_rate` and `delta_cost_usd` (or `delta_total_tokens`).
     - **Verdict label** per arm vs `baseline`:
       - `SIGNIFICANT WIN`: `p < 0.05` on solve rate (positive) OR non-inferior solve rate (`delta_solve >= 0`) with `p < 0.05` cost/token reduction.
       - `SIGNIFICANT REGRESSION`: `p < 0.05` negative solve rate OR `p < 0.05` cost/token increase with `delta_solve <= 0`.
       - `INCONCLUSIVE`: `p >= 0.05` (or too few paired samples).
4. **Multi-Host Live Runner & Run-Level Spend Guard (`claude`, `agy`, `codex`) — Designer Call:**
   - **Two explicit budget flags (preventing runaway sweeps):**
     - `--max-total-budget-usd <float>` (default `5.0` on live runs; `None` on `--mock`): hard cumulative spend ceiling across all arms × repos × issues × trials. Checked before launching every invocation; if reached, halts cleanly, sets `"budget_exhausted": true`, and still writes complete partial JSON + Markdown reports.
     - `--max-trial-budget-usd <float>` (default `0.75`, alias `--max-budget-usd` deprecated with warning): per-invocation ceiling passed to `claude --max-budget-usd`.
   - **Cost accounting for `codex` / `agy`:**
     - Parses `cost_usd` when emitted by the host CLI, plus `input_tokens`, `cached_input_tokens`, and `output_tokens`.
     - If a host CLI emits tokens without `cost_usd`, **never** uses stale hardcoded model prices: records `cost_usd=None` unless the user explicitly passes `--input-cost-per-mtok` / `--output-cost-per-mtok` / `--cached-cost-per-mtok`. When `cost_usd is None`, `eval_stats.py` reports `N/A (tokens tracked)` for USD columns and evaluates paired cost-efficiency significance on `total_tokens` instead.
   - Extends `_invoke_live_agent` and `_equip_adhd_workspace` to support `codex` alongside `claude` and `agy`.
5. **README & `eval/results.md` Honesty Upgrade:**
   - Clearly label offline evals in `eval/results.md` and `README.md` as **Deterministic Unit Integrity Probes (not proof of agent gains)**.
   - Document the **Prune Rule**: live report tables show paired `p`-values, 95% CIs, and verdict badges directly from `adhd eval live` JSON output; mock runs are never reported as real performance.

---

## 6. Decisions and Designer Calls

**Locked by owner:**
- Chosen approach: **Approach 1 ("Prove, Prune, Upgrade")**.
- Verified T1 scientific grounding required (`docs/superpowers/specs/2026-12-28-adhd-kit-v2-research.md`).

**Designer calls (for owner to check while reading):**
- **Adaptive `SessionStart` threshold:** `minimal` mode triggers when session is not post-compaction AND has 0 failing contract items, 0 open failures, 0 stale items, and <4 non-goal active memory items. Live evals do NOT pre-seed a failing `F1` item on cold start so `minimal` mode is actually exercised.
- **Workspace feature flags (`.adhd/config.json`):** First-class toggle file in `scripts/hooks.py` enabling clean 6-arm ablations (`brief_only` resets memory per issue vs `memory_only` persists memory across issues) and zero-rewrite v2.0.1 pruning.
- **Sequential failure propagation & strict grading:** If Issue `i` fails, reset source code to gold post-Issue-`i` (logging `carried_over_from_ref=True`) while keeping `.adhd/` state so Issue `i+1` stays independently gradable. `passed=True` requires `holdout_i` pass + zero regressions on prior passing holdouts + zero public-test tamper violations.
- **Run-level spend guard & honest cost fallback:** Enforce both `--max-total-budget-usd` (default `$5.00` on live runs) and `--max-trial-budget-usd` (default `$0.75` per call). Never invent hardcoded USD prices for `codex`/`agy` when `cost_usd` is absent (record `cost_usd=None` and test paired significance on tokens unless `--*-cost-per-mtok` flags are passed).
- **Loop/drift thresholds:** `>=3` consecutive failures of same normalized command (`loop`), `>=4` consecutive edits to the same file without a passing check (`thrash`), and `>=0.6` Jaccard overlap with `>=3` shared tokens against an active `deadend` (`deadend`), each debounced to fire once per streak.
- **Benchmark size:** 4 multi-file repos × 3 chronological issues = 12 tasks (`~220` noise tests per repo), runnable with `--repo-limit N` to control live API spend.
- **Statistical parameters:** Deterministic seed `42`, `10,000` paired permutations, `5,000` bootstrap resamples, `alpha = 0.05`.
- **Version:** Bump to `2.0.0` once v2.0 ships.
- **Prune rule:** After the owner triggers a real live ablation run, any arm showing `SIGNIFICANT REGRESSION` or >10% cost overhead with zero solve gain gets pruned or disabled by default in v2.0.1.

---

## 7. Left to the Builder

- Exact Python code inside the 4 benchmark repositories (`repo_ledger`, `repo_scheduler`, `repo_query`, `repo_http_cache`), provided each repo has 5 interdependent source modules, >=200 passing noise tests, 3 chronological issues with reference fixes that pass all public + holdout + regression-holdout tests, and verified failure of the buggy versions.
- Exact internal JSON schema details of `.adhd/.trajectory.json` and `eval_stats.py` helper functions.
- Exact wording of the <=15-line `AGENTS.md` and minimal brief within the <=250 / <=80 token limits.
- Exact `codex` CLI flags checked against the locally installed `codex` binary (falling back cleanly with a clear error if `codex` is not installed).
