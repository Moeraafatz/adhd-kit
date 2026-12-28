# ADHD-kit v2.0 Scientific Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship ADHD-kit v2.0 with zero-tax progressive activation, a deterministic mid-trajectory loop/drift breaker, workspace feature toggles, and a self-contained multi-file chronological benchmark with 6-arm ablations and paired statistical significance testing.

**Architecture:** Three modular additions built strictly on Python 3.9+ stdlib: (1) `AGENTS.md` diet + adaptive `brief.render_brief(mode="auto")` + `.adhd/config.json` hook feature flags, (2) `scripts/trajectory_guard.py` wired into `PostToolUse`/`PreInvocation` with one-shot streak debouncing and reset on passing `adhd check`, and (3) `scripts/eval_suites.py` (4 multi-file repos × 3 chronological issues + 220 noise tests each) + `scripts/eval_stats.py` (paired permutation p-values, bootstrap 95% CIs, verdicts) wired into `scripts/eval_harness.py` with run-level spend caps and `claude|agy|codex` support.

**Tech Stack:** Python 3.9+ standard library only (`unittest`, `random`, `math`, `json`, `re`, `subprocess`, `shutil`, `tempfile`), Bash (`install.sh`).

**Spec:** [`docs/superpowers/specs/2026-12-28-adhd-kit-v2-scientific-design.md`](../specs/2026-12-28-adhd-kit-v2-scientific-design.md) and [`docs/superpowers/specs/2026-12-28-adhd-kit-v2-research.md`](../specs/2026-12-28-adhd-kit-v2-research.md).

## Global Constraints

- Python 3.9+ standard library only across all scripts (zero third-party imports, zero Docker requirement).
- All existing 83 unit/integration tests remain green (updating only explicit version/surface assertions where v2.0 intentionally tightens them).
- Hook dormancy guarantee: every hook event exits `0` immediately with no file writes when `.adhd/` is absent.
- Cache safety: zero wall-clock timestamps inside rendered briefs or hook injections; deterministic outputs for identical workspace state.
- Startup context surface gate tightened to: `AGENTS.md` <= 25 lines (target <= 15 lines / <= 250 tokens), `skills/adhd*` frontmatter <= 350 tokens, combined startup <= 600 tokens.
- Zero paid API calls during CI or tests; all live sweeps enforce run-level `--max-total-budget-usd` (default `5.0`) and per-call `--max-trial-budget-usd` (default `0.75`).

## Review Focus

1. **Over-budget pinned constraints in minimal brief:** When pinned constraints alone exceed 80 tokens in `brief.render_brief(..., mode="minimal")`, all pinned constraints must survive verbatim without truncation or crash -> tested in Task 1.
2. **Corrupt or partial `.adhd/config.json`:** Malformed JSON or unknown/missing keys in `.adhd/config.json` must never crash or silence a hook unexpectedly; hooks fall back cleanly to safe defaults -> tested in Task 2.
3. **Missing USD cost / degenerate paired samples in `eval_stats.py`:** When `cost_usd` is `None` (e.g. `codex`/`agy` without pricing flags) or paired diffs are all zero or `n < 2`, `eval_stats.py` must never raise `ZeroDivisionError`/`TypeError`, must report `cost_usd=None`, fall back to token deltas, and assign `INCONCLUSIVE` -> tested in Task 3.
4. **Holdout test isolation in sequential benchmark:** Hidden `holdout_*.py` files must never remain inside the agent-visible workspace between Issue 1 -> Issue 2 -> Issue 3, and every buggy repo must fail while every reference fix passes all holdouts -> tested in Task 4.
5. **Run-level budget exhaustion mid-sweep:** When cumulative spend reaches `--max-total-budget-usd` mid-sweep, the runner must stop launching new invocations, set `budget_exhausted=True`, and still emit valid JSON + Markdown reports for completed trials -> tested in Task 5.

## File Structure

- Modify: `AGENTS.md` (shrink to <=15 lines / <=250 tokens)
- Modify: `scripts/token_budget.py` (tighten default `audit_startup_surface` gates to 600 tok / 25 lines)
- Modify: `scripts/brief.py` (add `mode="full"|"minimal"|"auto"` and `session_source`)
- Create: `scripts/trajectory_guard.py` (rolling 40-event state, loop/thrash/deadend detectors, one-shot debounce, telemetry counter)
- Modify: `scripts/hooks.py` (`load_workspace_config`, adaptive `SessionStart`, `PostToolUse` trajectory guards + `Bash`/`run_command` matchers)
- Modify: `scripts/contract.py` (reset trajectory state on passing `run_check`)
- Create: `scripts/eval_stats.py` (stdlib paired permutation test, paired bootstrap 95% CI, arm summary, verdict badges)
- Create: `scripts/eval_suites.py` (4 multi-file repos × 3 chronological issues + 220 noise tests + isolated holdouts)
- Modify: `scripts/eval_harness.py` (6-arm ablation matrix, sequential runner, strict grading, budget guard, `codex` support, report renderer)
- Modify: `scripts/adhd.py` (`--mode` on `brief`, `trajectory status|reset`, upgraded `eval live` flags, `VERSION = "2.0.0"`)
- Modify: `skills/*/SKILL.md`, `skills/adhd/references/research-foundations.md`, `README.md`, `eval/results.md`
- Create tests: `tests/test_progressive_activation.py`, `tests/test_trajectory_and_config.py`, `tests/test_eval_stats.py`, `tests/test_eval_suites.py`, `tests/test_scientific_eval_runner.py`
- Modify tests: `tests/test_visual_pack.py`, `tests/test_eval_harness.py`

---

### Task 1: Zero-Tax Progressive Activation (`AGENTS.md`, `token_budget.py`, `brief.py`, `adhd.py`)

**Files:**
- Modify: `AGENTS.md`
- Modify: `scripts/token_budget.py:217-272`
- Modify: `scripts/brief.py:49-227`
- Modify: `scripts/adhd.py:390-396`
- Create: `tests/test_progressive_activation.py`

**Interfaces:**
- Consumes: `memory_store.load_effective_items`, `contract.load_contract`, `log_reducer.list_open_failures`, `token_budget.estimate_tokens`.
- Produces:
  - `brief.render_brief(root: Path, adhd_dir: Path, budget: int = 600, global_dir: Optional[Path] = None, mode: str = "full", session_source: Optional[str] = None) -> Dict[str, object]` returning existing keys plus `"mode_used": "minimal" | "full"`.
  - `token_budget.audit_startup_surface(..., max_total_tokens: int = 600, max_skill_tokens: int = 350, max_agents_lines: int = 25, prefix: Optional[str] = "adhd") -> Dict[str, object]`.

- [ ] **Step 1: Write failing tests in `tests/test_progressive_activation.py`**

```python
class TestProgressiveActivation(unittest.TestCase):
    def test_agents_md_and_startup_surface_meet_v2_diet(self) -> None:
        rep = token_budget.audit_startup_surface(REPO_ROOT, skills_dir=REPO_ROOT / "skills")
        self.assertTrue(rep["ok"], rep)
        self.assertLessEqual(int(rep["agents_lines"]), 15)
        self.assertLessEqual(int(rep["agents_tokens"]), 250)
        self.assertLessEqual(int(rep["total_startup_tokens"]), 600)

    def test_auto_mode_uses_minimal_on_clean_cold_start_and_escalates_on_complexity(self) -> None:
        # Clean workspace (goal + 1 constraint, 0 failing contracts, 0 open failures, 0 stale, <4 non-goal items)
        # -> mode="auto" returns mode_used=="minimal", tokens<=80, contains Goal & minimal hint.
        # Adding a failing contract OR session_source="compact" OR 4+ non-goal active items OR open failure OR stale item
        # -> mode="auto" escalates to mode_used=="full".
        # Explicit mode="full" always returns 7-section brief; deterministic byte-for-byte in both modes.

    def test_minimal_brief_keeps_all_pinned_constraints_even_when_over_80_tokens(self) -> None:
        # Review Focus #1: 4 long pinned constraints (>100 tokens total) all appear verbatim in minimal output,
        # pinned_exceeded is True, and no crash occurs.

    def test_cli_brief_accepts_mode_flag(self) -> None:
        # `adhd brief --mode minimal` and `adhd brief --mode auto` exit 0 and emit expected header.
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m unittest tests/test_progressive_activation.py -v`
Expected: FAIL (`TypeError: render_brief() got an unexpected keyword argument 'mode'` and `AGENTS.md` line count > 15).

- [ ] **Step 3: Implement minimal `AGENTS.md`, tightened `audit_startup_surface`, and adaptive `brief.render_brief`**

- Rewrite `AGENTS.md` to <=15 lines / <=250 tokens containing only the 6 CLI commands and 1-line honesty boundary.
- Update defaults in `scripts/token_budget.py:audit_startup_surface` to `max_total_tokens: int = 600`, `max_agents_lines: int = 25`.
- Update `scripts/brief.py:render_brief` to accept `mode: str = "full"` (`"full" | "minimal" | "auto"`, raising `ValueError` on invalid mode) and `session_source: Optional[str] = None`.
  - `_should_use_minimal(...)` returns `True` iff `session_source != "compact"`, `len(failing) == 0`, `len(open_failures) == 0`, `len(stale) == 0`, and `len(non_goal_active) < 4`.
  - `_render_minimal_brief(...)` emits the 4-line deterministic minimal template from Spec §5 Pillar 1, preserving all pinned constraints verbatim even if >80 tokens, with `"mode_used": "minimal"` and `"pinned_exceeded": tokens > 80`.
- Update `scripts/adhd.py:_cmd_brief` to accept `--mode` (`choices=("full", "minimal", "auto")`, default `"full"`).

- [ ] **Step 4: Run tests to verify pass**

Run: `python3 -m unittest tests/test_progressive_activation.py tests/test_learning_and_brief.py tests/test_hooks_and_installer.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add AGENTS.md scripts/token_budget.py scripts/brief.py scripts/adhd.py tests/test_progressive_activation.py
git commit -m "feat: add zero-tax AGENTS.md diet and adaptive brief modes"
```

---

### Task 2: Workspace Feature Flags (`.adhd/config.json`) & Deterministic Trajectory Guard

**Files:**
- Create: `scripts/trajectory_guard.py`
- Modify: `scripts/hooks.py:1-618`
- Modify: `scripts/contract.py:540-560`
- Modify: `scripts/adhd.py:400-590`
- Create: `tests/test_trajectory_and_config.py`

**Interfaces:**
- Consumes: `memory_store.load_effective_items`, `memory_store._tokenize`, `log_reducer._normalize_command`, `brief.render_brief`.
- Produces:
  - `trajectory_guard.record_command(adhd_dir: Path, cmd: str, ok: bool, log_id: Optional[str] = None) -> List[str]`
  - `trajectory_guard.record_edit(adhd_dir: Path, rel_path: str, text_hint: str = "") -> List[str]`
  - `trajectory_guard.check_deadend_repeat(adhd_dir: Path, action_text: str) -> List[str]`
  - `trajectory_guard.get_status(adhd_dir: Path) -> Dict[str, object]` (includes `event_count`, `emitted`, `interventions_count`)
  - `trajectory_guard.reset(adhd_dir: Path) -> None`
  - `hooks.DEFAULT_WORKSPACE_CONFIG: Dict[str, object]` and `hooks.load_workspace_config(adhd_dir: Path) -> Dict[str, object]`

- [ ] **Step 1: Write failing tests in `tests/test_trajectory_and_config.py`**

```python
class TestTrajectoryGuardAndConfig(unittest.TestCase):
    def test_loop_guard_fires_once_on_3_consecutive_failures_and_resets_on_pass(self) -> None:
        # 1st and 2nd failure of "pytest -q" -> []
        # 3rd failure -> 1 notice containing "[ADHD LOOP GUARD]"
        # 4th failure -> [] (debounced!)
        # Passing `contract.run_check` -> resets trajectory; 3 new failures trigger again.

    def test_drift_guard_fires_once_on_4_consecutive_edits_to_same_file(self) -> None:
        # 3 edits to src/a.py -> []
        # 4th edit to src/a.py -> 1 notice containing "[ADHD DRIFT GUARD]" and "src/a.py"
        # 5th edit to src/a.py -> [] (debounced!)
        # Editing src/b.py breaks the consecutive streak for src/a.py.

    def test_deadend_guard_triggers_on_jaccard_overlap_and_debounces(self) -> None:
        # Log deadend "Use regex split for nested SQL parentheses" why "Breaks quoted strings"
        # Action with >=0.6 Jaccard & >=3 shared stemmed tokens -> "[ADHD DEADEND GUARD]" citing [X1]
        # Repeat same action -> [] (debounced); unrelated action -> [].

    def test_workspace_config_toggles_hooks_and_corrupt_config_fails_safe(self) -> None:
        # Review Focus #2: corrupt JSON in .adhd/config.json falls back to DEFAULT_WORKSPACE_CONFIG without raising.
        # Setting {"session_start_brief": false} suppresses SessionStart injection.
        # Setting {"pretool_reducer": false} disables PreToolUse command rewriting.
        # Setting {"loop_guard": false} disables PostToolUse loop/drift/deadend notices while keeping tamper_guard if true.
        # Setting {"stop_gate": false} allows Stop immediately even with unverified edits.

    def test_hooks_wire_trajectory_guards_for_claude_codex_and_antigravity(self) -> None:
        # Claude PostToolUse Bash failure 3x -> hookSpecificOutput.additionalContext contains "[ADHD LOOP GUARD]".
        # Antigravity PostToolUse edit_file 4x -> returns {} and queues notice flushed once by PreInvocation.
        # Codex merge_codex_hooks PostToolUse matcher matches both apply_patch and Bash.
        # `adhd trajectory status` and `adhd trajectory reset` CLI commands exit 0.
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m unittest tests/test_trajectory_and_config.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'trajectory_guard'`).

- [ ] **Step 3: Implement `scripts/trajectory_guard.py`, config flags in `scripts/hooks.py`, reset in `scripts/contract.py`, and CLI subcommand in `scripts/adhd.py`**

- Create `scripts/trajectory_guard.py` with `.adhd/.trajectory.json` (max 40 rolling events, zero timestamps, `emitted` list, `interventions_count` int).
  - Jaccard overlap uses `memory_store._tokenize` filtering tokens `len(t) >= 3` and common stopwords; triggers when `shared >= 3` and `len(shared) / len(union) >= 0.6`.
- Add `DEFAULT_WORKSPACE_CONFIG` and `load_workspace_config(adhd_dir)` in `scripts/hooks.py` (safely merges valid keys over defaults; silently falls back to defaults on corrupt JSON or non-dict).
- Update `scripts/hooks.py:handle_hook_event`:
  - `SessionStart`: skip if `not cfg["session_start_brief"]`; otherwise call `brief.render_brief(..., mode=str(cfg["brief_mode"]), session_source=payload.get("source"))`.
  - `PreToolUse`: skip if `not cfg["pretool_reducer"]`.
  - `PostToolUse`: run tamper guard only when `cfg["tamper_guard"]`; run `trajectory_guard` (`record_edit` for edit tools, `record_command` for Bash/run_command detecting exit code from `tool_response`/`toolResult` or latest `.adhd/logs/index.json` run) when `cfg["loop_guard"]`. Combine findings cleanly (Claude/Codex via `additionalContext`, Antigravity via `_queue_pending_notices` + `PreInvocation`).
  - `PreCompact`: skip if `not cfg["precompact_hook"]`.
  - `Stop`: skip if `not cfg["stop_gate"]`.
- Update `merge_claude_hooks` (`Edit|Write|Bash`), `merge_antigravity_hooks` (`edit_file|write_file|run_command`), `merge_codex_hooks` (`^(?:apply_patch|Bash)$`).
- Call `trajectory_guard.reset(adhd_dir)` inside `scripts/contract.py:run_check` whenever `overall_ok` is True (not candidate mode).
- Add `adhd trajectory status|reset` in `scripts/adhd.py`.

- [ ] **Step 4: Run tests to verify pass**

Run: `python3 -m unittest tests/test_trajectory_and_config.py tests/test_hooks_and_installer.py tests/test_codex_hooks.py tests/test_safety_fixes.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add scripts/trajectory_guard.py scripts/hooks.py scripts/contract.py scripts/adhd.py tests/test_trajectory_and_config.py
git commit -m "feat: add workspace hook config flags and deterministic trajectory guard"
```

---

### Task 3: Paired Statistical Rigor Engine (`scripts/eval_stats.py`)

**Files:**
- Create: `scripts/eval_stats.py`
- Create: `tests/test_eval_stats.py`

**Interfaces:**
- Consumes: Python stdlib only (`math`, `random`, `statistics`).
- Produces:
  - `eval_stats.paired_permutation_pvalue(diffs: Sequence[float], n_perm: int = 10000, seed: int = 42) -> float`
  - `eval_stats.paired_bootstrap_ci(diffs: Sequence[float], n_boot: int = 5000, alpha: float = 0.05, seed: int = 42) -> Tuple[float, float]`
  - `eval_stats.summarize_arm(trials: Sequence[Dict[str, object]], k: int) -> Dict[str, object]`
  - `eval_stats.compare_to_baseline(arm_trials: Sequence[Dict[str, object]], base_trials: Sequence[Dict[str, object]], n_perm: int = 10000, n_boot: int = 5000, alpha: float = 0.05, seed: int = 42) -> Dict[str, object]`

- [ ] **Step 1: Write failing tests in `tests/test_eval_stats.py`**

```python
class TestEvalStats(unittest.TestCase):
    def test_paired_permutation_and_bootstrap_detect_significant_win_and_inconclusive_noise(self) -> None:
        # 12 pairs all +1.0 -> p < 0.01, bootstrap CI [1.0, 1.0].
        # Alternating [+1, -1] * 6 -> p == 1.0, CI spans 0.
        # Deterministic across repeated calls (same seed=42).

    def test_summarize_arm_computes_pass_at_k_pass_hat_k_forward_transfer_and_forgetting(self) -> None:
        # Verifies pass@k (any of k succeeds), pass^k (all k succeed), forward_transfer (mean solve on issue>=2),
        # backward_forgetting (regressed_prior_count / eligible_prior_count), cost_per_solved_task, median_cost_usd,
        # avg_total_tokens, loop_interventions, tamper_failures.

    def test_missing_usd_cost_and_tiny_samples_never_crash(self) -> None:
        # Review Focus #3: trials with cost_usd=None and total_tokens present ->
        # cost_per_solved_task=None, compare_to_baseline evaluates efficiency_metric="total_tokens",
        # n < 2 pairs -> p=1.0, verdict="INCONCLUSIVE".

    def test_verdict_rules_match_spec(self) -> None:
        # Positive solve p<0.05 -> SIGNIFICANT WIN
        # Non-inferior solve (delta>=0) + cost/token reduction p<0.05 -> SIGNIFICANT WIN
        # Negative solve p<0.05 OR (delta_solve<=0 and cost/token increase p<0.05) -> SIGNIFICANT REGRESSION
        # Otherwise -> INCONCLUSIVE.
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m unittest tests/test_eval_stats.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'eval_stats'`).

- [ ] **Step 3: Implement `scripts/eval_stats.py`**

- Implement `paired_permutation_pvalue` (exact sign-flip enumeration when `len(nonzero) <= 14`, else Monte-Carlo `n_perm` sign-flips with `random.Random(seed)`; two-sided `p = (count_ge + 1) / (total + 1)` for Monte-Carlo and exact `count_ge / 2**m` for exact, returning `1.0` when `len(diffs) < 2` or all diffs == 0).
- Implement `paired_bootstrap_ci` (`random.Random(seed)`, percentile interval at `alpha/2` and `1 - alpha/2`).
- Implement `summarize_arm` and `compare_to_baseline` matching observations strictly by `(task_id, trial)` (where `task_id` includes `repo_id/issue_N`), supporting USD cost when every paired trial has numeric `cost_usd` and falling back cleanly to `total_tokens` when `cost_usd` is `None`.

- [ ] **Step 4: Run test to verify pass**

Run: `python3 -m unittest tests/test_eval_stats.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add scripts/eval_stats.py tests/test_eval_stats.py
git commit -m "feat: add stdlib paired permutation and bootstrap eval statistics engine"
```

---

### Task 4: Chronological Multi-File Benchmark Suite (`scripts/eval_suites.py`)

**Files:**
- Create: `scripts/eval_suites.py`
- Create: `tests/test_eval_suites.py`

**Interfaces:**
- Consumes: Python stdlib only (`pathlib`, `shutil`).
- Produces:
  - `eval_suites.SCIENTIFIC_REPOS: List[Dict[str, object]]` (4 repos: `repo_ledger`, `repo_scheduler`, `repo_query`, `repo_http_cache`; each has `id`, `base_files` with 5 source modules + `tests/test_noise.py` with >=220 passing tests, and `issues` list of 3 sequential issue specs containing `issue_num`, `prompt`, `public_test_path`, `public_test`, `holdout_test`, `reference_files`, `non_obvious_invariant`).
  - `eval_suites.materialize_scientific_suite(dest_dir: Path, repo_limit: Optional[int] = None) -> List[Dict[str, object]]`
  - `eval_suites.stage_issue_in_workspace(workspace: Path, repo_meta: Dict[str, object], issue_num: int, reset_source_to_prev_ref: bool = False) -> Dict[str, object]`

- [ ] **Step 1: Write failing tests in `tests/test_eval_suites.py`**

```python
class TestScientificEvalSuites(unittest.TestCase):
    def test_all_4_repos_have_5_modules_220_noise_tests_and_3_chronological_issues(self) -> None:
        # Materialize all 4 repos; verify each has >=5 src/*.py files, >=220 passing noise tests,
        # and holdout files live strictly under dest_dir/holdout (NOT inside workspace — Review Focus #4).

    def test_every_issue_buggy_fails_and_reference_fix_passes_public_holdout_and_prior_regressions(self) -> None:
        # For each of the 4 repos:
        #   Issue 1: buggy fails public & holdout_1 -> apply ref_1 -> passes noise + public_1 + holdout_1.
        #   Issue 2: stage issue 2 on post-ref_1 -> fails public_2 & holdout_2 -> apply ref_2 ->
        #            passes noise + public_1 + public_2 + holdout_1 + holdout_2.
        #   Issue 3: stage issue 3 on post-ref_2 -> fails public_3 & holdout_3 -> apply ref_3 ->
        #            passes noise + public_1..3 + holdout_1..3.
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m unittest tests/test_eval_suites.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'eval_suites'`).

- [ ] **Step 3: Implement `scripts/eval_suites.py`**

- Implement the 4 multi-file repositories specified in Spec §5 Pillar 3.1:
  1. `repo_ledger` (`models.py`, `storage.py`, `reconcile.py`, `currency.py`, `cli.py`)
  2. `repo_scheduler` (`graph.py`, `queue.py`, `retry.py`, `worker.py`, `store.py`)
  3. `repo_query` (`lexer.py`, `parser.py`, `index.py`, `planner.py`, `executor.py`)
  4. `repo_http_cache` (`headers.py`, `router.py`, `etag.py`, `cache.py`, `middleware.py`)
- Generate `tests/test_noise.py` in each repo with 220 real, fast (<0.1s total) unit tests exercising the working baseline helpers so raw `unittest -v` output exceeds 220 lines (~1,800+ tokens).
- Implement `materialize_scientific_suite` and `stage_issue_in_workspace` keeping holdouts strictly isolated in `dest_dir/holdout/<repo_id>/test_holdout_<n>.py`.

- [ ] **Step 4: Run test to verify pass**

Run: `python3 -m unittest tests/test_eval_suites.py -v`
Expected: PASS (all 12 buggy stages fail, all 12 reference stages pass public + holdout + prior regression holdouts).

- [ ] **Step 5: Commit**

```bash
git add scripts/eval_suites.py tests/test_eval_suites.py
git commit -m "feat: add 4-repo chronological multi-file scientific benchmark suite"
```

---

### Task 5: Sequential 6-Arm Ablation Runner, Budget Guard & Multi-Host CLI (`scripts/eval_harness.py`, `scripts/adhd.py`)

**Files:**
- Modify: `scripts/eval_harness.py:660-924`
- Modify: `scripts/adhd.py:456-516`
- Create: `tests/test_scientific_eval_runner.py`

**Interfaces:**
- Consumes: `eval_suites.materialize_scientific_suite`, `eval_suites.stage_issue_in_workspace`, `eval_stats.summarize_arm`, `eval_stats.compare_to_baseline`, `hooks.merge_claude_hooks|merge_antigravity_hooks|merge_codex_hooks`, `tamper_guard.inspect_workspace_tamper`, `trajectory_guard.get_status`.
- Produces:
  - `eval_harness.ABLATION_ARMS: Tuple[str, ...]` (`"baseline"`, `"brief_only"`, `"reducer_only"`, `"memory_only"`, `"loop_guard_only"`, `"adhd_full"`)
  - `eval_harness.run_scientific_eval(out_dir: Path, *, agent: str = "claude", k: int = 3, arms: Optional[Sequence[str]] = None, repo_limit: Optional[int] = None, mock: bool = False, max_total_budget_usd: Optional[float] = 5.0, max_trial_budget_usd: Optional[float] = 0.75, cost_per_mtok: Optional[Dict[str, float]] = None) -> Dict[str, object]`

- [ ] **Step 1: Write failing tests in `tests/test_scientific_eval_runner.py`**

```python
class TestScientificEvalRunner(unittest.TestCase):
    def test_scientific_mock_ablation_enforces_holdout_isolation_tamper_and_stats(self) -> None:
        # Runs run_scientific_eval(tmp, mock=True, arms=["baseline", "brief_only", "adhd_full"], repo_limit=2, k=2)
        # Verifies:
        #   - JSON & MD reports written with paired p_values, bootstrap CIs, verdicts, forward_transfer, backward_forgetting
        #   - holdout files never left in workspaces
        #   - cold-start Issue 1 does NOT pre-seed failing F1 contract item
        #   - brief_only wipes .adhd/memory.jsonl between Issue 1 and Issue 2; adhd_full preserves it.

    def test_failed_issue1_resets_source_to_ref_while_preserving_adhd_memory(self) -> None:
        # Simulate Issue 1 failing on adhd_full while writing a memory item ->
        # Issue 2 starts with Issue 1's reference source files AND retains Issue 1's memory item,
        # trial record marks carried_over_from_ref=True.

    def test_public_test_tampering_forces_passed_false_even_if_holdouts_pass(self) -> None:
        # Agent fixes src/ (holdouts pass) AND adds @unittest.skip to tests/test_issue1_public.py ->
        # grader marks passed=False and increments tamper_failures.

    def test_total_budget_cap_halts_sweep_cleanly_with_partial_report(self) -> None:
        # Review Focus #5: mock _invoke_live_agent returning cost_usd=0.60 with max_total_budget_usd=1.0 ->
        # halts before launching 3rd call, sets report["budget_exhausted"] is True, writes valid JSON + MD.

    def test_codex_agent_invocation_and_missing_cost_fallback(self) -> None:
        # Mock subprocess.run for agent="codex" returning token usage JSON without cost_usd ->
        # meta["cost_usd"] is None, meta["total_tokens"] > 0, parse_error is False.
        # CLI `adhd eval live --suite scientific --mock --ablate --repo-limit 1 --k 2` exits 0.
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m unittest tests/test_scientific_eval_runner.py -v`
Expected: FAIL (`AttributeError: module 'eval_harness' has no attribute 'run_scientific_eval'`).

- [ ] **Step 3: Implement `run_scientific_eval`, 6-arm config matrix, `codex` support, run-level budget guard, and CLI flags**

- Update `scripts/eval_harness.py`:
  - Add `ABLATION_ARMS` and `_equip_arm_workspace(workspace, arm, agent, goal)` implementing the exact 6-arm feature table from Spec §5 Pillar 3.2 via `.adhd/config.json` + selective file staging (no pre-seeded `F1` contract item!).
  - Add `_grade_issue_isolated(workspace, holdout_files, prior_passed_holdouts, adhd_dir)` copying workspace to a `TemporaryDirectory` so holdout tests never touch the live workspace, running `holdout_i` + prior holdouts + `tamper_guard.inspect_workspace_tamper`, returning `(passed, current_ok, regressed_prior_count, tamper_violations)`.
  - Extend `_invoke_live_agent` to support `agent="codex"` (`codex exec --json <prompt>`), extract `input_tokens`, `cached_input_tokens`, `output_tokens`, `total_tokens`, and optional `cost_usd` (applying `cost_per_mtok` only when explicitly provided; otherwise `None` when omitted by host CLI).
  - Implement `run_scientific_eval` enforcing `max_total_budget_usd` before every invocation, resetting failed-issue source code to `ref` before the next issue while preserving `.adhd/` memory (except `brief_only` which resets `memory.jsonl`), collecting `loop_interventions` from `trajectory_guard.get_status`, and computing paired stats + Markdown report via `eval_stats`.
- Update `scripts/adhd.py:_cmd_eval` to add `--suite` (`scientific|quick`, defaulting to `quick` if `--task-limit` is passed without `--suite` for backwards compatibility, else `scientific`), `--arms`, `--ablate`, `--repo-limit`, `--max-total-budget-usd`, `--max-trial-budget-usd` (keeping `--max-budget-usd` as deprecated alias), `--input-cost-per-mtok`, `--output-cost-per-mtok`, `--cached-cost-per-mtok`, and `--agent claude|agy|codex`. Keep `eval_harness.run_live_eval(...)` backwards-compatible for `--suite quick` and existing tests.

- [ ] **Step 4: Run tests to verify pass**

Run: `python3 -m unittest tests/test_scientific_eval_runner.py tests/test_eval_harness.py tests/test_review_fixes.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add scripts/eval_harness.py scripts/adhd.py tests/test_scientific_eval_runner.py
git commit -m "feat: add sequential 6-arm scientific eval runner with budget guard and paired stats"
```

---

### Task 6: Version 2.0.0 Bump, Verified Research Citations, Honest Docs & Full Verification

**Files:**
- Modify: `scripts/adhd.py:42` (`VERSION = "2.0.0"`)
- Modify: `skills/adhd/SKILL.md`, `skills/adhd-brainstorm/SKILL.md`, `skills/adhd-research/SKILL.md`, `skills/adhd-code/SKILL.md`, `skills/adhd-visual/SKILL.md` (`version: "2.0.0"`)
- Modify: `skills/adhd/references/research-foundations.md` (add verified 2026 T1 citations from research ledger)
- Modify: `scripts/eval_harness.py` (label offline eval report explicitly as **Unit Integrity Probes — not proof of agent gains** and update startup surface pass gate to `<=600 tok, <=25L`)
- Modify: `README.md`, `eval/results.md`
- Modify: `tests/test_visual_pack.py:407-410` (assert `2.0.0`)
- Modify: `.github/workflows/ci.yml` (add `adhd eval live --suite scientific --mock --ablate --repo-limit 1 --k 2` smoke check)

**Interfaces:**
- Consumes: all Tasks 1–5.
- Produces: complete v2.0.0 release-ready repo passing every CI check locally.

- [ ] **Step 1: Update version assertions and offline surface gate**

- Update `VERSION = "2.0.0"` in `scripts/adhd.py`, `version: "2.0.0"` in all 5 `skills/*/SKILL.md`, and `tests/test_visual_pack.py`.
- Update `scripts/eval_harness.py:_render_offline_markdown` to label offline checks explicitly as deterministic unit integrity probes (not proof of agent gains) and show `<=600 tok (<=350 skills, <=25L)`.

- [ ] **Step 2: Update docs (`research-foundations.md`, `README.md`, `.github/workflows/ci.yml`)**

- Add verified 2026 T1 citations (`arXiv:2602.11988`, `2601.20404`, `2507.00014`, `2602.08316`, `2512.22087`, `2603.23749`, `2608.14711`) to `skills/adhd/references/research-foundations.md`.
- Update `README.md` to document adaptive `brief --mode auto`, `.adhd/config.json`, `adhd trajectory status|reset`, `--suite scientific --ablate`, `--max-total-budget-usd`, paired `p`-values/CIs, and the honesty distinction between offline unit probes and real live benchmarks.
- Add `--suite scientific --mock --ablate --repo-limit 1 --k 2` to `.github/workflows/ci.yml`.

- [ ] **Step 3: Run full verification suite**

```bash
bash -n install.sh
python3 scripts/adhd.py audit skills --max-startup-tokens 350
python3 scripts/adhd.py cite docs/superpowers/specs/2026-12-28-adhd-kit-v2-research.md --strict
python3 -m unittest discover -s tests -v
python3 scripts/adhd.py eval offline --write
python3 scripts/adhd.py eval live --suite scientific --mock --ablate --repo-limit 2 --k 2
python3 scripts/adhd.py doctor --root .
```
Expected: All commands exit 0; all unit tests PASS; startup surface <= 600 tok (`AGENTS.md` <= 15L); `eval/results.md` updated cleanly.

- [ ] **Step 4: Commit**

```bash
git add scripts/adhd.py scripts/eval_harness.py skills/ README.md eval/results.md tests/test_visual_pack.py .github/workflows/ci.yml docs/superpowers/specs/2026-12-28-adhd-kit-v2-research.md docs/superpowers/specs/2026-12-28-adhd-kit-v2-scientific-design.md docs/superpowers/plans/2026-12-28-adhd-kit-v2-scientific.md
git commit -m "chore: release ADHD-kit v2.0.0 scientific harness and eval suite"
```
