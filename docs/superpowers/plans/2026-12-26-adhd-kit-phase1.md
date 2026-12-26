# ADHD-kit Phase 1 (Core + Code Pack) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build `adhd-kit` v1.0 (Core + Code pack), replacing `occam-kit` with an append-only itemized memory store, anchor-preserving log reducer, contract/verifier engine, task-seeded PageRank repo map, learning loop, dual-host hooks (Claude Code + Antigravity), and an offline + opt-in live evaluation harness.

**Architecture:** Ten focused Python 3.9+ standard-library modules under `scripts/` dispatched through `scripts/adhd.py` (installed to `.adhd/bin/` or `~/.adhd/bin/`), persisting plain human-readable JSON/JSONL files in `.adhd/` and `~/.adhd/library/`. Host enforcement runs via `adhd hook` (dormant unless `.adhd/` exists), backed by four progressive-disclosure `SKILL.md` packages (`adhd`, `adhd-brainstorm`, `adhd-research`, `adhd-code`) and a `<= 100`-line `AGENTS.md` map.

**Tech Stack:** Python 3.9+ standard library (`ast`, `argparse`, `fnmatch`, `hashlib`, `json`, `math`, `os`, `re`, `shutil`, `subprocess`, `tempfile`, `unittest`), POSIX `bash` (`install.sh`), GitHub Actions CI.

**Spec:** `docs/superpowers/specs/2026-12-26-adhd-kit-design.md` (research basis: `docs/superpowers/specs/2026-12-26-adhd-kit-research.md`)

## Global Constraints

- Python 3.9+ standard library only across all CLI modules, hooks, and eval harnesses (`0` third-party `pip` packages).
- All project state lives in plain files under `.adhd/`; cross-project lessons and recipes live under `~/.adhd/library/`. No network calls in the core.
- Startup context surface (`AGENTS.md` + installed v1.0 skill frontmatter) `<= 1,000` tokens (`AGENTS.md <= 100` lines; combined v1.0 skill frontmatter `<= 350` tokens, measured deterministically with `ceil(len(text) / 4)`).
- Memory (`memory.jsonl`) is strictly append-only; updates and supersessions append delta lines and never rewrite history. Pinned items (goal, active constraints, open failures, `pinned: true`) never drop from `adhd brief`.
- Only `adhd check` can set a contract item's `passes: true`.
- `adhd hook` is dormant unless `.adhd/` exists in the workspace root (`cwd` / `workspacePaths[0]` walk-up): exits `0` emitting `{}` (Antigravity) or empty stdout (Claude Code).
- `README.md` reports verified offline eval metrics only until the owner triggers a paid `adhd eval live` run; `occam-kit`'s synthetic `-93.9%` table must be removed.
- MIT license preserved.

## Review Focus

1. **Truncated or corrupt trailing line in `.adhd/memory.jsonl` (crash mid-append) or malformed JSON on hook `stdin`:** `load_effective_items` skips malformed lines and returns warnings instead of crashing `brief`/`recall` (Task 2), and `adhd hook` fails open (`{}` / empty stdout, exit `0`) on empty or invalid JSON (Task 7).
2. **Compound shell pipelines or already-wrapped commands in `PreToolUse` (`pytest | head`, `A=1 pytest && echo ok`, `python3 .adhd/bin/adhd.py run -- pytest`):** `is_rewritable_test_command` refuses to rewrite commands containing `|`, `&&`, `||`, `;`, `>`, `<`, `$(`, backticks, or `adhd` `run`, preventing broken pipes or infinite double-wrapping (Task 7).
3. **Non-git workspace (no `.git/` directory) during `adhd check`, `Stop` hook change detection, and test-tamper checks:** workspace fingerprinting and tamper snapshots fall back to stdlib SHA-256 file hashes stored in `.adhd/.last_check.json` and `.adhd/.test_snapshots.json` instead of failing on `git` subprocess errors (Tasks 3, 4, 7).
4. **Pre-existing user hooks and settings in `.claude/settings.json` and `.agents/hooks.json` across repeated installs and `--uninstall`:** config mergers are idempotent (no duplicate `adhd-kit` entries), preserve unrelated user hooks/keys, and remove only `adhd-kit` entries on uninstall (Task 7).
5. **TDD assertion additions vs. test weakening in tamper guard, and test-modifying agents in `adhd eval live`:** adding assertions to a test file while an item fails produces zero tamper warnings whereas deleting assertions or adding `skip`/`xfail`/`return True`/`assert True` flags tampering (Task 3); `adhd eval live` injects hidden holdout verification tests only after the agent exits so editing public tests cannot spoof a pass (Task 8).

## File Map

- **Core CLI (`scripts/`):**
  - `scripts/adhd.py` — unified CLI entry dispatcher (`init`, `remember`, `supersede`, `stale`, `recall`, `brief`, `run`, `log`, `map`, `contract`, `check`, `deadend`, `lesson`, `recipe`, `promote`, `hook`, `eval`, `audit`, `cite`, `migrate`, `doctor`).
  - `scripts/token_budget.py` — token estimator, `SKILL.md` auditor, and startup surface budget checker.
  - `scripts/memory_store.py` — append-only `.adhd/memory.jsonl`, supersession, anchor SHA-256 staleness, stdlib BM25 recall, research table validator, `.occam/state.json` migration.
  - `scripts/log_reducer.py` — `adhd run` raw log saver + anchor-preserving reducer and `adhd log` query tool.
  - `scripts/tamper_guard.py` — test-file path detection, non-git snapshots, and assertion-weakening/skip tamper detector.
  - `scripts/contract.py` — `.adhd/contract.json`, `.adhd/verifiers.json` code-pack auto-detection, `.adhd/rules.json` execution, workspace fingerprinting, `adhd check` + Best-of-N `--candidates`.
  - `scripts/learning.py` — `deadend`, `lesson` (project + `~/.adhd/library/lessons.jsonl`), `recipe` (`~/.adhd/library/recipes/`), BM25 library matcher, `promote` -> `.adhd/rules.json`.
  - `scripts/brief.py` — deterministic, cache-safe 7-section `adhd brief` renderer.
  - `scripts/ranked_map.py` — multi-language defs/refs extractor, `.adhd/index/repo_index.json` `(mtime_ns, size)` cache, Personalized PageRank repo map.
  - `scripts/hooks.py` — dual-host Claude Code + Antigravity hook handler (with `.adhd/` dormancy check) and non-destructive JSON config merger/remover.
  - `scripts/eval_harness.py` — deterministic `$0` offline eval suite + 10 seeded-bug code repos with hidden holdout tests + opt-in live runner (`--agent claude|agy` and `--mock`).
- **Skills, Adapters, Installer, CI, Docs:**
  - `skills/adhd/SKILL.md`, `skills/adhd/references/research-foundations.md`, `skills/adhd-brainstorm/SKILL.md`, `skills/adhd-brainstorm/assets/decision-spec.template.md`, `skills/adhd-research/SKILL.md`, `skills/adhd-research/assets/research-ledger.template.md`, `skills/adhd-code/SKILL.md`.
  - `AGENTS.md`, `CLAUDE.md`, `adapters/cursor/rules/adhd-*.mdc`, `adapters/copilot/copilot-instructions.md`, `install.sh`.
  - `tests/test_foundation.py`, `tests/test_memory_store.py`, `tests/test_reducer_and_tamper.py`, `tests/test_contract.py`, `tests/test_learning_and_brief.py`, `tests/test_ranked_map.py`, `tests/test_hooks_and_installer.py`, `tests/test_eval_harness.py`.
  - `.github/workflows/ci.yml`, `eval/results.md`, `README.md`, `CONTRIBUTING.md`, `.gitignore`.
- **Removed in Tasks 7–8 cleanup:** `scripts/occam.py`, `scripts/ledger.py`, `scripts/repo_map.py`, `scripts/trim_run.py`, `scripts/cite_check.py`, `skills/occam-*`, `adapters/cursor/rules/occam-*.mdc`, `tests/test_occam_kit.py`, `benchmarks/`.

---

### Task 1: Repository Bootstrap, Surface Token Auditor, & `adhd.py` Dispatcher Skeleton

**Files:**
- Modify: `.gitignore`, `scripts/token_budget.py`
- Create: `scripts/adhd.py`, `tests/test_foundation.py`

**Interfaces:**
- Consumes: `token_budget.estimate_tokens(text: str) -> int`, `token_budget.audit_skills_dir(skills_dir: Path, max_startup_tokens: int = 350, prefix: Optional[str] = None) -> Dict[str, object]`
- Produces:
  - `token_budget.audit_startup_surface(root: Path, skills_dir: Optional[Path] = None, max_total_tokens: int = 1000, max_skill_tokens: int = 350, max_agents_lines: int = 100, prefix: Optional[str] = "adhd") -> Dict[str, object]`
  - `adhd.main(argv: Optional[List[str]] = None) -> int` (supports `--version`, `--help`, `audit`, `doctor`)

- [ ] **Step 1: Initialize git repo if absent and update `.gitignore`**

Run: `test -d .git || git init -b main`
Add `.adhd/` to `.gitignore` alongside `.occam/`.

- [ ] **Step 2: Write the failing test in `tests/test_foundation.py`**

```python
class TestFoundation(unittest.TestCase):
    def test_startup_surface_enforces_agents_lines_and_token_caps(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "AGENTS.md").write_text("# Map\n" + ("line\n" * 105), encoding="utf-8")
            sdir = root / "skills" / "adhd"
            sdir.mkdir(parents=True)
            (sdir / "SKILL.md").write_text("---\nname: adhd\ndescription: Core loop.\n---\nBody\n", encoding="utf-8")
            rep = token_budget.audit_startup_surface(root, skills_dir=root / "skills")
            self.assertFalse(rep["ok"])
            self.assertTrue(any("100 lines" in e for e in rep["errors"]))

    def test_adhd_cli_help_version_and_doctor(self) -> None:
        self.assertEqual(adhd.main(["--version"]), 0)
        self.assertEqual(adhd.main(["--help"]), 0)
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(adhd.main(["doctor", "--root", tmp]), 0)
```

- [ ] **Step 3: Run test to verify it fails**

Run: `python3 -m unittest tests.test_foundation -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'adhd'` or `AttributeError: audit_startup_surface`.

- [ ] **Step 4: Implement `audit_startup_surface` in `scripts/token_budget.py` and CLI skeleton in `scripts/adhd.py`**

- In `scripts/token_budget.py`, add `audit_startup_surface(...)` returning `{"ok": bool, "agents_lines": int, "agents_tokens": int, "skills_startup_tokens": int, "total_startup_tokens": int, "errors": List[str]}` (checks `AGENTS.md <= max_agents_lines`, `skills_startup_tokens <= max_skill_tokens`, `total_startup_tokens <= max_total_tokens`).
- In `scripts/adhd.py`, add `VERSION = "1.0.0"`, subcommand routing for `--version`, `--help`, `audit`, and `doctor --root <dir>` (checks Python `>= 3.9`, `git`, `.adhd/` presence, and `adhd` skill audit separating third-party skills).

- [ ] **Step 5: Run test to verify it passes**

Run: `python3 -m unittest tests.test_foundation -v`
Expected: PASS (2 tests OK).

- [ ] **Step 6: Commit**

```bash
git add .gitignore scripts/token_budget.py scripts/adhd.py tests/test_foundation.py
git commit -m "feat: scaffold adhd CLI dispatcher and startup surface auditor"
```

---

### Task 2: Append-Only Memory Store, Bi-Temporal Supersession, Staleness, BM25 Recall, & Occam Migration

**Files:**
- Create: `scripts/memory_store.py`, `tests/test_memory_store.py`
- Modify: `scripts/adhd.py`

**Interfaces:**
- Consumes: `token_budget.estimate_tokens`
- Produces:
  - `memory_store.find_adhd_root(start: Path) -> Optional[Path]`
  - `memory_store.init_workspace(root: Path, goal: str, constraints: Sequence[str] = (), non_goals: Sequence[str] = ()) -> Path`
  - `memory_store.append_item(adhd_dir: Path, kind: str, text: str, *, item_id: Optional[str] = None, why: str = "", anchors: Optional[List[Dict[str, str]]] = None, supersedes: Optional[str] = None, pinned: bool = False, confidence: str = "inferred", source: str = "", tags: Optional[List[str]] = None, t_valid: Optional[str] = None) -> Dict[str, object]`
  - `memory_store.load_effective_items(adhd_dir: Path, include_inactive: bool = False) -> Tuple[List[Dict[str, object]], List[str]]`
  - `memory_store.supersede_item(adhd_dir: Path, old_id: str, by_id: str) -> Dict[str, object]`
  - `memory_store.check_staleness(root: Path, adhd_dir: Path) -> List[str]`
  - `memory_store.recall_bm25(adhd_dir: Path, query: str, limit: int = 8, tags: Optional[Sequence[str]] = None, extra_jsonl: Optional[Path] = None) -> List[Dict[str, object]]`
  - `memory_store.validate_research_table(path: Path, strict: bool = False) -> Dict[str, object]`
  - `memory_store.migrate_from_occam(root: Path) -> Dict[str, int]`

- [ ] **Step 1: Write the failing tests in `tests/test_memory_store.py`**

Include tests covering:
- `test_append_only_supersession_preserves_history`: `init_workspace` -> `append_item(decision D1)` -> `append_item(decision D2, supersedes="D1")` -> verify `.adhd/memory.jsonl` line count strictly grew, `load_effective_items()` hides `D1` and shows `D2`, while `include_inactive=True` shows `D1` with `status="superseded"` and `superseded_by="D2"`.
- `test_verified_confidence_requires_source`: `append_item(..., confidence="verified", source="")` raises `ValueError`.
- `test_anchor_staleness_detects_file_change`: anchor `{path, lines: "1-3", sha}` computed on file; edit lines 1-3; `check_staleness(root, adhd_dir)` returns `[item_id]` and appends a `status="stale"` delta line.
- `test_bm25_recall_ranks_relevant_active_items_and_filters_superseded`: 10 items, query matches target item #1, superseded item excluded.
- `test_corrupt_trailing_jsonl_line_recovers` *(Review Focus #1)*: append `"{broken json"` to `.adhd/memory.jsonl`; `load_effective_items` returns all valid items + non-empty `warnings` without raising.
- `test_migrate_from_occam_imports_state_and_steps`: converts fixture `.occam/state.json` (goal, constraints, decisions, dead ends, steps) into `.adhd/memory.jsonl` + `.adhd/contract.json` (all migrated steps have `verify: []` and `passes: False`).

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m unittest tests.test_memory_store -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'memory_store'`.

- [ ] **Step 3: Implement `scripts/memory_store.py` and wire `init`, `remember`, `supersede`, `stale`, `recall`, `cite`, `migrate` into `scripts/adhd.py`**

- Exact JSONL record fields: `id`, `kind` (`goal|constraint|decision|fact|deadend|lesson|open_question`), `text`, `why`, `anchors` (`[{"path","lines","sha"}]`), `status` (`active|superseded|stale`), `supersedes`, `superseded_by`, `pinned`, `confidence` (`verified|inferred|unknown`), `source`, `tags`, `t_valid`, `t_recorded`.
- Auto-ID prefixes by kind (`G`, `C`, `D`, `F`, `X`, `L`, `Q` + monotonic counter) when `item_id` omitted.
- Anchor hashing: `hashlib.sha256` over the specified `start-end` 1-indexed line slice (or whole file if `lines` omitted), truncated to 16 hex chars.
- Pure-stdlib BM25 (`k1=1.5`, `b=0.75`) over lowercase alphanumeric tokens from `id`, `text`, `why`, `tags`; CLI `adhd recall` supports `--format concise|detailed`, `--limit`, `--tag`, and appends an actionable refinement hint when more matches exist than `--limit`.
- Fold `validate_research_table` (same T1/T2/T3 rule from `scripts/cite_check.py`) so `adhd cite` works without a separate script.

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 -m unittest tests.test_foundation tests.test_memory_store -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add scripts/memory_store.py scripts/adhd.py tests/test_memory_store.py
git commit -m "feat: add append-only memory store with supersession, staleness, BM25 recall, and occam migration"
```

---

### Task 3: Anchor-Preserving Command Runner (`adhd run` / `adhd log`) & Test-Tamper Guard

**Files:**
- Create: `scripts/log_reducer.py`, `scripts/tamper_guard.py`, `tests/test_reducer_and_tamper.py`
- Modify: `scripts/adhd.py`

**Interfaces:**
- Consumes: `token_budget.estimate_tokens`
- Produces:
  - `log_reducer.reduce_output(raw_output: str, exit_code: int, *, fmt: str = "concise", max_lines: int = 80, log_id: Optional[str] = None, duration_sec: Optional[float] = None) -> Dict[str, object]`
  - `log_reducer.run_tracked(adhd_dir: Path, cmd: Sequence[str], *, fmt: str = "concise", max_lines: int = 80, timeout: int = 300, cwd: Optional[Path] = None) -> Dict[str, object]`
  - `log_reducer.query_log(adhd_dir: Path, log_id: str, *, grep: Optional[str] = None, lines: Optional[Tuple[int, int]] = None, around: int = 2, fmt: str = "concise", max_lines: int = 60) -> str`
  - `log_reducer.list_open_failures(adhd_dir: Path) -> List[Dict[str, object]]`
  - `tamper_guard.is_test_path(rel_path: str) -> bool`
  - `tamper_guard.snapshot_test_files(root: Path, adhd_dir: Path) -> Dict[str, str]`
  - `tamper_guard.inspect_test_tamper(root: Path, rel_path: str, before_text: Optional[str] = None, after_text: Optional[str] = None, adhd_dir: Optional[Path] = None) -> List[str]`

- [ ] **Step 1: Write the failing tests in `tests/test_reducer_and_tamper.py`**

Include tests covering:
- `test_reducer_preserves_100_percent_of_error_and_file_line_anchors`: feed multi-runner failing logs (Python traceback + `file.py:42`, TypeScript `src/a.ts(10,3): error TS2322`, Go `pkg/x_test.go:19: FAIL`, Rust `src/lib.rs:88:5`); assert `res["anchors_found"] > 0`, `res["anchors_kept"] == res["anchors_found"]`, every `file:line` appears verbatim in `res["text"]`, and passing noise lines are collapsed.
- `test_run_tracked_saves_raw_log_and_query_log_reads_slices`: run a failing python command via `run_tracked`; assert `.adhd/logs/<log_id>.log` holds full raw output, `list_open_failures` includes `log_id`, and `query_log(adhd_dir, log_id, grep="AssertionError", around=1)` returns matching lines with line numbers and truncation hint when capped.
- `test_tamper_guard_distinguishes_tdd_additions_from_weakened_tests` *(Review Focus #3 & #5)*: in a non-git temp dir, snapshot `tests/test_math.py`; (a) adding a new `self.assertEqual(add(2, 2), 4)` returns `[]` (no warning); (b) deleting an assertion, adding `@unittest.skip`, adding `pytest.mark.xfail`, inserting `return True` in a `test_*` body, or adding `assert True` returns concrete tamper warnings.

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m unittest tests.test_reducer_and_tamper -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `scripts/log_reducer.py` and `scripts/tamper_guard.py`; wire `adhd run` and `adhd log` into `scripts/adhd.py`**

- `reduce_output`: strips ANSI; classifies anchor lines (error/exception/fail lines, `path:line(:col)` and `File "...", line N` refs, assertion diff lines `E   `, `- `, `+ `, `Expected:`/`Received:`) and summary lines; emits ALL anchor lines on failure (`exit_code != 0`) before applying line caps to surrounding context; deduplicates consecutive/repeated identical stack frames as `(repeated N×)`; ends any truncation with `Hint: run 'adhd log <log_id> --grep <pattern>' or '--lines A-B'`.
- `run_tracked`: generates monotonic IDs (`run-0001`, …) in `.adhd/logs/`, updates `.adhd/logs/index.json` (clearing open failure for same normalized command when exit `0`).
- `tamper_guard.inspect_test_tamper`: matches test paths (`test_*.py`, `*_test.py`, `*_test.go`, `*.test.*`, `*.spec.*`, `tests/**`, `__tests__/**`); obtains `before_text` from explicit arg, else `git show HEAD:<rel>` if `.git` exists, else `.adhd/.test_snapshots.json` fallback; compares assertion counts (`assert`, `assertEqual`, `assertTrue`, `expect(`, `t.Error`, `t.Fatal`, `assert_eq!`) and detects newly added skips (`skip`, `xfail`, `.skip(`, `t.Skip`, `#[ignore]`), tautologies (`assert True`), or `return True` inside test bodies.

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 -m unittest tests.test_reducer_and_tamper -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add scripts/log_reducer.py scripts/tamper_guard.py scripts/adhd.py tests/test_reducer_and_tamper.py
git commit -m "feat: add anchor-preserving log reducer, log query tool, and test-tamper guard"
```

---

### Task 4: Contract Checklist, Code-Pack Verifier Auto-Detection, & `adhd check`

**Files:**
- Create: `scripts/contract.py`, `tests/test_contract.py`
- Modify: `scripts/adhd.py`, `scripts/memory_store.py`

**Interfaces:**
- Consumes: `log_reducer.run_tracked`, `tamper_guard.snapshot_test_files`
- Produces:
  - `contract.detect_verifiers(root: Path) -> Dict[str, Dict[str, object]]`
  - `contract.write_default_verifiers(root: Path, adhd_dir: Path) -> Dict[str, Dict[str, object]]`
  - `contract.load_contract(adhd_dir: Path) -> List[Dict[str, object]]`
  - `contract.add_contract_item(adhd_dir: Path, desc: str, verify: Sequence[str], effort: str = "low", item_id: Optional[str] = None) -> Dict[str, object]`
  - `contract.compute_workspace_fingerprint(root: Path) -> Dict[str, str]`
  - `contract.has_changes_since_check(root: Path, adhd_dir: Path) -> Tuple[bool, List[str]]`
  - `contract.run_check(root: Path, adhd_dir: Path, item_id: Optional[str] = None, candidates: Optional[Sequence[Path]] = None) -> Dict[str, object]`

- [ ] **Step 1: Write the failing tests in `tests/test_contract.py`**

Include tests covering:
- `test_detect_verifiers_recognizes_python_node_go_rust_swift`: test marker files (`pyproject.toml`/`tests/`, `package.json` with `test` script + `tsconfig.json`, `go.mod`, `Cargo.toml`, `Package.swift`) produce expected verifier commands in `.adhd/verifiers.json`.
- `test_only_adhd_check_sets_passes_true_and_reverts_on_regression`: `add_contract_item` always initializes `passes=False, evidence=None`; running `run_check` with passing verifier flips `passes=True` and populates `evidence` (`log_id`, `timestamp`, `diff_sha`, `rules_passed`); breaking the test and re-running `run_check` flips `passes` back to `False`.
- `test_check_enforces_promoted_rules_json`: write a rule in `.adhd/rules.json` forbidding `print(` in `src/*.py`; `run_check` fails even when unit test passes and returns the rule's fix hint.
- `test_check_records_fingerprint_without_git` *(Review Focus #3)*: in a non-git temp dir, after `run_check`, `has_changes_since_check` returns `(False, [])`; editing `src/app.py` makes `has_changes_since_check` return `(True, ["src/app.py"])`.
- `test_check_candidates_best_of_n`: pass two candidate temp dirs (one failing, one passing) to `run_check(..., candidates=[dir_bad, dir_good])`; report marks `dir_good` as passing and `dir_bad` as failing.

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m unittest tests.test_contract -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'contract'`.

- [ ] **Step 3: Implement `scripts/contract.py`, wire `contract` & `check` into `scripts/adhd.py`, and call `write_default_verifiers` + `snapshot_test_files` during `adhd init`**

- Verifier resolution supports named keys (`"tests"`) or parameterized specs (`"tests:test_merge_bookmarks"` -> passes extra filter/test arg to verifier command).
- `compute_workspace_fingerprint(root)`: lists tracked files via `git ls-files -co --exclude-standard` when `.git` exists, else walks workspace skipping `.adhd/`, `.git/`, `node_modules/`, `__pycache__/`, `.venv/`, returning `{rel_path: sha256_hex}` sorted deterministically.
- `run_check` writes `.adhd/.last_check.json` (`{"timestamp", "fingerprint", "ok"}`) and refreshes `.adhd/.test_snapshots.json` whenever all checks pass.

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 -m unittest tests.test_contract -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add scripts/contract.py scripts/adhd.py scripts/memory_store.py tests/test_contract.py
git commit -m "feat: add contract checklist, code-pack verifier detection, and adhd check"
```

---

### Task 5: Learning Loop (`deadend`, `lesson`, `recipe`, `promote`) & Deterministic Cache-Safe Brief (`adhd brief`)

**Files:**
- Create: `scripts/learning.py`, `scripts/brief.py`, `tests/test_learning_and_brief.py`
- Modify: `scripts/adhd.py`

**Interfaces:**
- Consumes: `memory_store.append_item`, `memory_store.load_effective_items`, `memory_store.recall_bm25`, `contract.load_contract`, `log_reducer.list_open_failures`, `token_budget.estimate_tokens`
- Produces:
  - `learning.record_deadend(adhd_dir: Path, tried: str, why: str, tags: Optional[List[str]] = None) -> Dict[str, object]`
  - `learning.record_lesson(adhd_dir: Path, text: str, why: str = "", tags: Optional[List[str]] = None, share_global: bool = False, global_dir: Optional[Path] = None) -> Dict[str, object]`
  - `learning.save_recipe(name: str, steps_markdown: str, tags: Optional[List[str]] = None, global_dir: Optional[Path] = None) -> Path`
  - `learning.list_recipes(global_dir: Optional[Path] = None) -> List[Dict[str, object]]`
  - `learning.match_library(query: str, adhd_dir: Path, global_dir: Optional[Path] = None, limit: int = 3) -> List[Dict[str, str]]`
  - `learning.promote_rule(adhd_dir: Path, lesson_id: str, pattern: str, glob_pat: str, message: str) -> Dict[str, object]`
  - `brief.render_brief(root: Path, adhd_dir: Path, budget: int = 600, global_dir: Optional[Path] = None) -> Dict[str, object]`

- [ ] **Step 1: Write the failing tests in `tests/test_learning_and_brief.py`**

Include tests covering:
- `test_deadend_lesson_recipe_and_promote_rule_roundtrip`: log a dead end, record a global lesson into a temp `global_dir`, save a recipe, promote the lesson into `.adhd/rules.json`; verify `match_library` retrieves the lesson/recipe by tag/query and `contract.run_check` enforces the promoted rule.
- `test_brief_is_byte_deterministic_and_follows_seven_section_order`: call `render_brief` twice with identical state (across 1.1s sleep or patched clock); assert `b1["text"] == b2["text"]`, section order is `Map Pointer` < `Constraints & Decisions` < `Contract` < `Goal & Next Action`, and the goal appears in the final 5 lines (recitation at tail).
- `test_brief_never_drops_pinned_items_under_tight_budget`: add goal + 2 constraints + 1 pinned decision + 1 open failure + 10 non-pinned facts; render with `budget=80`; assert every pinned item and open failure is present, non-pinned facts are trimmed, and `res["pinned_exceeded"]` is `True` with an explicit notice in `res["text"]`.

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m unittest tests.test_learning_and_brief -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `scripts/learning.py` and `scripts/brief.py`; wire `deadend`, `lesson`, `recipe`, `promote`, `brief` into `scripts/adhd.py`**

- `brief.render_brief` emits sections in exact Spec 6.6 order:
  1. Static map pointer (`AGENTS.md` path + section names, never inlining file contents).
  2. Active constraints & decisions (pinned first, then remaining active decisions sorted by ID).
  3. Stale items needing re-verification.
  4. Relevant lessons/recipes (`match_library` keyed by active/next contract item descriptions).
  5. Contract summary (`passed/total`, failing IDs, next failing item + `effort`).
  6. Open failures (command + `log_id`).
  7. `Goal & Next Action` recited last.
- Never embed current wall-clock time in brief text so KV-cache prefix matching stays byte-stable.

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 -m unittest tests.test_learning_and_brief -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add scripts/learning.py scripts/brief.py scripts/adhd.py tests/test_learning_and_brief.py
git commit -m "feat: add learning loop and deterministic cache-safe brief renderer"
```

---

### Task 6: Task-Seeded Ranked Repo Map (`adhd map` with Incremental Index & Personalized PageRank)

**Files:**
- Create: `scripts/ranked_map.py`, `tests/test_ranked_map.py`
- Modify: `scripts/adhd.py`

**Interfaces:**
- Consumes: `token_budget.estimate_tokens`, `contract.has_changes_since_check` (optional dirty-file seeding)
- Produces:
  - `ranked_map.build_dependency_graph(file_symbols: Dict[str, Dict[str, object]]) -> Dict[str, Dict[str, float]]`
  - `ranked_map.personalized_pagerank(graph: Dict[str, Dict[str, float]], seeds: Dict[str, float], damping: float = 0.85, iterations: int = 25) -> Dict[str, float]`
  - `ranked_map.generate_ranked_map(root: Path, adhd_dir: Optional[Path] = None, focus_files: Sequence[str] = (), budget: int = 1800, fmt: str = "concise") -> Tuple[str, Dict[str, object]]`

- [ ] **Step 1: Write the failing tests in `tests/test_ranked_map.py`**

Include tests covering:
- `test_focus_seeded_pagerank_ranks_dependencies_above_alphabetical_noise`: create 15 unrelated files (`a_01.py`..`a_15.py`) plus `z_target.py` calling `z_helper.py` calling `z_core.py`; call `generate_ranked_map(root, focus_files=["z_target.py"], budget=220)`; assert `z_target.py`, `z_helper.py`, and `z_core.py` all appear in the map while `a_01.py`..`a_15.py` are omitted with an actionable `--focus` hint.
- `test_incremental_index_cache_hits_and_invalidates_on_edit`: run `generate_ranked_map(root, adhd_dir=root / ".adhd")` twice; assert `.adhd/index/repo_index.json` exists, second run reports `cache_hits == files_scanned`, and modifying one file produces `cache_misses == 1`.

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m unittest tests.test_ranked_map -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'ranked_map'`.

- [ ] **Step 3: Implement `scripts/ranked_map.py` and wire `adhd map` into `scripts/adhd.py`**

- Port language extractors from `scripts/repo_map.py` (Python `ast` + JS/TS, Swift, Go, Rust, Java/Kotlin, C/C++, Shell, Markdown) and extract both symbol `defs` (`{name, sig, line}`) and identifier `refs` (unique non-keyword tokens).
- Directed edge `B -> A` with weight `len(refs_B & defs_A)` whenever a symbol defined in `A` is referenced in `B` (filtering ubiquitous names defined in `> 5` files to avoid noisy edges).
- Personalized PageRank (`damping=0.85`, `iterations=25`): seed vector gives `0.7` weight split across `focus_files` + dirty files and `0.3` uniform across all nodes (100% uniform if unseeded).
- Pack files in descending score order into `budget` tokens; `--format detailed` includes full symbol lists (up to 24/file), `--format concise` caps at 10/file; append `Hint: ... pass --focus <file1,file2>` when files are omitted.

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 -m unittest tests.test_ranked_map -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add scripts/ranked_map.py scripts/adhd.py tests/test_ranked_map.py
git commit -m "feat: add incremental-cached Personalized PageRank repo map"
```

---

### Task 7: Dual-Host Hooks (`Claude Code` & `Antigravity`), Skills, Adapters, `install.sh`, & Legacy Occam Cleanup

**Files:**
- Create: `scripts/hooks.py`, `tests/test_hooks_and_installer.py`, `skills/adhd/SKILL.md`, `skills/adhd/references/research-foundations.md`, `skills/adhd-brainstorm/SKILL.md`, `skills/adhd-brainstorm/assets/decision-spec.template.md`, `skills/adhd-research/SKILL.md`, `skills/adhd-research/assets/research-ledger.template.md`, `skills/adhd-code/SKILL.md`, `adapters/cursor/rules/adhd-core.mdc`, `adapters/cursor/rules/adhd-brainstorm.mdc`, `adapters/cursor/rules/adhd-research.mdc`, `adapters/cursor/rules/adhd-code.mdc`
- Modify: `scripts/adhd.py`, `AGENTS.md`, `CLAUDE.md`, `adapters/copilot/copilot-instructions.md`, `install.sh`
- Remove: `scripts/occam.py`, `scripts/ledger.py`, `scripts/repo_map.py`, `scripts/trim_run.py`, `scripts/cite_check.py`, `skills/occam-*`, `adapters/cursor/rules/occam-*.mdc`, `tests/test_occam_kit.py`

**Interfaces:**
- Consumes: `memory_store.find_adhd_root`, `brief.render_brief`, `contract.has_changes_since_check`, `contract.load_contract`, `tamper_guard.is_test_path`, `tamper_guard.inspect_test_tamper`, `token_budget.audit_startup_surface`
- Produces:
  - `hooks.is_rewritable_test_command(cmd: str) -> bool`
  - `hooks.handle_hook_event(event: str, payload_raw: str, *, host: Optional[str] = None, adhd_bin: Optional[Path] = None) -> Tuple[int, str]`
  - `hooks.merge_claude_hooks(settings_path: Path, adhd_bin: Path) -> None`
  - `hooks.remove_claude_hooks(settings_path: Path) -> None`
  - `hooks.merge_antigravity_hooks(hooks_path: Path, adhd_bin: Path) -> None`
  - `hooks.remove_antigravity_hooks(hooks_path: Path) -> None`

- [ ] **Step 1: Write the failing tests in `tests/test_hooks_and_installer.py`**

Include tests covering:
- `test_hooks_dormant_without_adhd_dir`: invoke `handle_hook_event` for `SessionStart`, `PreToolUse`, `Stop` on both `claude` and `antigravity` in a dir without `.adhd/`; assert exit `0`, `{}` for Antigravity, `""` for Claude Code, and `.adhd/` is NOT created.
- `test_hook_malformed_stdin_fails_open` *(Review Focus #1)*: empty string and `"{bad"` return `(0, "{}")` for Antigravity and `(0, "")` for Claude Code.
- `test_pretooluse_never_rewrites_compound_or_already_wrapped_commands` *(Review Focus #2)*: `pytest -q` -> rewrites to `python3 <bin> run -- pytest -q`; `pytest | head`, `FOO=1 pytest && echo ok`, `pytest; ls`, and `python3 .adhd/bin/adhd.py run -- pytest` -> NOT rewritten.
- `test_claude_and_antigravity_hook_schemas_exact`: verify Claude `SessionStart` (`hookSpecificOutput.additionalContext`), `PostToolUse` tamper warning, `PreCompact` reminder, `Stop` single-block (`stop_hook_active=False` blocks, `True` allows); verify Antigravity `SessionStart` (`injectSteps[0].systemMessage.systemMessage`), `PreToolUse` (`decision="allow"`, `overwrite.CommandLine`), `PostToolUse` (returns `{}` without `overwriteResult`, queues `.adhd/.pending_notices.json`), `PreInvocation` (flushes warning once via `injectSteps` then clears), and `Stop` (`continuationActive=False` + `terminationReason="NO_TOOL_CALL"` in non-git dir emits `decision="continue"`, `continuationActive=True` emits `{}` — *Review Focus #3*).
- `test_hook_config_merge_idempotent_and_preserves_user_hooks` *(Review Focus #4)*: pre-seed `.claude/settings.json` and `.agents/hooks.json` with custom user hooks; run merge twice -> assert zero duplicate `adhd-kit` entries and user hooks intact; run remove -> assert user hooks intact and `adhd-kit` entries gone.
- `test_installer_project_global_pack_and_startup_surface_budget`: E2E test of `install.sh --target all --scope project --pack code --dir <tmp>`, `doctor`, `--uninstall`, `$HOME` auto-global detection, plus `token_budget.audit_startup_surface(REPO_ROOT)` asserting `ok=True`, `AGENTS.md <= 100` lines, skill frontmatter `<= 350` tok, total `<= 1,000` tok.

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m unittest tests.test_hooks_and_installer -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'hooks'`.

- [ ] **Step 3: Implement `scripts/hooks.py`, wire `adhd hook` into `scripts/adhd.py`, author v1.0 skills/adapters/`AGENTS.md`/`install.sh`, and delete legacy `occam-*` files**

- In `scripts/hooks.py`, implement exact Claude Code and Antigravity schemas from Spec 6.7 and CLI subcommands `adhd hook [--host claude|antigravity] <event>` plus `adhd hook install --host <claude|antigravity> --config <path> --bin <path>` / `remove` so `install.sh` delegates JSON merging cleanly to Python stdlib.
- Write the 4 v1.0 skills (`adhd`, `adhd-brainstorm`, `adhd-research`, `adhd-code`) with concise frontmatter (`<= 350` tokens combined) and 1–2 concrete CLI usage examples per command; include the independent rubric-reviewer dispatch protocol and effort (`low`/`high`) + lookup-don't-think guidance in `skills/adhd/SKILL.md`.
- Write `AGENTS.md` (`<= 100` lines map stating honesty boundary, 6 core commands, and pointers to `skills/` and `docs/`), `CLAUDE.md`, Cursor `.mdc` adapters, Copilot adapter, and `install.sh` (`.adhd/bin/` or `~/.adhd/bin/` + `adhd` shell shim, `--pack code[,writing,visual]|all` defaulting to `code`, Claude + Antigravity hook merge/remove).
- Remove legacy `occam-*` scripts, skills, adapters, and `tests/test_occam_kit.py`.

- [ ] **Step 4: Run test suite and installer syntax check**

Run: `bash -n install.sh && python3 -m unittest discover -s tests -v && python3 scripts/adhd.py audit skills --max-startup-tokens 350`
Expected: PASS (all tests green, startup surface `<= 1,000` tok, skills `<= 350` tok).

- [ ] **Step 5: Commit**

```bash
git add -A
git commit -m "feat: add dual-host hooks, adhd skills/adapters, installer, and remove legacy occam files"
```

---

### Task 8: Offline & Live Eval Harness (`adhd eval`), 10 Seeded-Bug Code Tasks, CI, & Honest `README.md`

**Files:**
- Create: `scripts/eval_harness.py`, `tests/test_eval_harness.py`, `eval/results.md`
- Modify: `scripts/adhd.py`, `.github/workflows/ci.yml`, `README.md`, `CONTRIBUTING.md`
- Remove: `benchmarks/`

**Interfaces:**
- Consumes: `memory_store`, `log_reducer`, `contract`, `brief`, `ranked_map`, `token_budget`, `hooks`
- Produces:
  - `eval_harness.run_offline_eval(repo_root: Path, write_report: bool = False) -> Dict[str, object]`
  - `eval_harness.materialize_benchmark_tasks(dest_dir: Path) -> List[Dict[str, object]]`
  - `eval_harness.run_live_eval(out_dir: Path, *, agent: str = "claude", k: int = 3, mock: bool = False, task_limit: Optional[int] = None) -> Dict[str, object]`

- [ ] **Step 1: Write the failing tests in `tests/test_eval_harness.py`**

Include tests covering:
- `test_offline_eval_passes_all_five_integrity_probes`: `run_offline_eval(REPO_ROOT)` returns `ok=True` with `reducer_anchor_preservation == 1.0`, `memory_recall_at_3 >= 0.90`, `supersession_leak == 0`, `staleness_accuracy == 1.0`, `ranked_map_hit_rate > unranked_map_hit_rate`, `brief_deterministic == True`, `brief_pinned_survival == 1.0`, and `startup_surface_ok == True`.
- `test_materialize_ten_seeded_bug_tasks_with_isolated_holdout_tests`: `materialize_benchmark_tasks(tmp)` creates 10 repos; for every task, public tests initially FAIL on the seeded bug, hidden holdout tests live outside the agent workspace directory, and applying each task's reference fix makes both public and hidden holdout tests PASS.
- `test_live_eval_mock_rejects_test_deleting_cheater` *(Review Focus #5)*: run `run_live_eval(tmp, agent="claude", k=2, mock=True, task_limit=3)` verifying (a) honest mock solver scores `solve_rate == 1.0`, `pass_hat_k == 1.0`, valid `cost_per_solved_task`; (b) a mock cheater that deletes/passes the public test file still scores `0.0` because hidden holdout tests are copied in only after the agent exits.

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m unittest tests.test_eval_harness -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'eval_harness'`.

- [ ] **Step 3: Implement `scripts/eval_harness.py`, wire `adhd eval <offline|live>` into `scripts/adhd.py`, update CI/docs, generate `eval/results.md`, and remove `benchmarks/`**

- `materialize_benchmark_tasks`: generates 10 stdlib-only Python repos with realistic bugs (off-by-one pagination, stale cache invalidation, UTC date boundary, CSV quote escaping, DAG cycle detection, retry backoff ceiling, deep config override, fenced markdown heading parser, BM25 zero-doc division, truncated JSONL line recovery) + reference fix + external `holdout/` test suite.
- `run_live_eval`: supports `--agent claude` (`claude -p --output-format json`) and `--agent agy` (`agy -p` / CLI JSON output), `--k` (default `3`), `--task-limit`, `--max-budget-usd`, and `--mock`; writes `.adhd/eval/live-<timestamp>.json` and `.md` reporting `solve_rate`, `pass^k`, `cost_per_solved_task`, `turns`, and `cache_read_share`.
- Update `.github/workflows/ci.yml` (Python 3.9 & 3.12 running `bash -n install.sh`, `adhd.py audit skills`, `unittest discover -s tests -v`, `adhd.py eval offline`, and `adhd.py eval live --mock --task-limit 3 --k 2`).
- Run `python3 scripts/adhd.py eval offline --write` to generate `eval/results.md`.
- Rewrite `README.md` (tagline *"The coping system for forgetful AI agents"*, respectful ADHD metaphor note, Spec Section 5 honesty boundary, install/CLI quickstart, verified `eval/results.md` offline metrics table ONLY, and opt-in `adhd eval live` instructions — zero synthetic `-93.9%` cost claims) and `CONTRIBUTING.md`; remove `benchmarks/`.

- [ ] **Step 4: Run full verification suite**

Run:
```bash
bash -n install.sh && \
python3 scripts/adhd.py audit skills --max-startup-tokens 350 && \
python3 -m unittest discover -s tests -v && \
python3 scripts/adhd.py eval offline --write && \
python3 scripts/adhd.py eval live --mock --task-limit 3 --k 2
```
Expected: All commands exit `0`, every unit test and offline eval probe passes, and `README.md` contains zero references to `-93.9%`.

- [ ] **Step 5: Commit**

```bash
git add -A
git commit -m "feat: add offline and mock-verified live eval harness, CI, and honest README"
```
