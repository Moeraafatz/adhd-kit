#!/usr/bin/env python3
"""TDD regression tests for all Critical & Important findings from the v2.0 whole-branch review."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import eval_harness  # noqa: E402
import eval_suites  # noqa: E402
import hooks  # noqa: E402
import memory_store  # noqa: E402
import tamper_guard  # noqa: E402


class TestV2ReviewFixes(unittest.TestCase):
    # Critical #1: Claude Code fires PostToolUseFailure on failing Bash commands
    def test_claude_posttoolusefailure_triggers_loop_guard_and_registers_in_settings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            memory_store.init_workspace(root, goal="Claude failure hook")

            # merge_claude_hooks registers PostToolUseFailure for Bash and remove cleans it
            cfg_path = root / ".claude" / "settings.json"
            hooks.merge_claude_hooks(cfg_path, root / ".adhd" / "bin" / "adhd.py")
            merged = json.loads(cfg_path.read_text(encoding="utf-8"))
            self.assertIn("PostToolUseFailure", merged["hooks"])
            self.assertIn("Bash", str(merged["hooks"]["PostToolUseFailure"][0].get("matcher", "")))

            # Realistic Claude Code PostToolUseFailure payload (no exit_code key!)
            fail_payload = json.dumps(
                {
                    "cwd": str(root),
                    "tool_name": "Bash",
                    "tool_input": {"command": "pytest -q"},
                    "error": "Exit code 1",
                }
            )
            self.assertEqual(hooks.handle_hook_event("PostToolUseFailure", fail_payload, host="claude"), (0, ""))
            self.assertEqual(hooks.handle_hook_event("PostToolUseFailure", fail_payload, host="claude"), (0, ""))
            rc, out = hooks.handle_hook_event("PostToolUseFailure", fail_payload, host="claude")
            self.assertEqual(rc, 0)
            parsed = json.loads(out)
            self.assertEqual(parsed["hookSpecificOutput"]["hookEventName"], "PostToolUseFailure")
            self.assertIn("[ADHD LOOP GUARD]", parsed["hookSpecificOutput"]["additionalContext"])

            hooks.remove_claude_hooks(cfg_path)
            after = json.loads(cfg_path.read_text(encoding="utf-8"))
            self.assertNotIn("PostToolUseFailure", after["hooks"])

    # Critical #2: Codex input_tokens includes cached_input_tokens; Claude includes cache_creation_input_tokens
    def test_codex_no_double_count_cached_tokens_and_claude_counts_cache_creation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            # Codex: input_tokens=1000 ALREADY includes cached_input_tokens=800 -> uncached=200, total_in=1000, total=1300
            codex_out = json.dumps(
                {"usage": {"input_tokens": 1000, "cached_input_tokens": 800, "output_tokens": 300}, "num_turns": 2}
            )
            with mock.patch("subprocess.run", return_value=mock.Mock(returncode=0, stdout=codex_out, stderr="")):
                meta_c = eval_harness._invoke_live_agent(
                    "codex",
                    ws,
                    "Fix",
                    None,
                    cost_per_mtok={"input": 10.0, "cached": 1.0, "output": 20.0},
                )
            self.assertEqual(meta_c["total_tokens"], 1300)
            self.assertAlmostEqual(float(meta_c["cache_read_share"]), 0.8, places=4)
            # Cost = (200 * 10 + 800 * 1 + 300 * 20) / 1e6 = 8800 / 1e6 = 0.0088
            self.assertAlmostEqual(float(meta_c["cost_usd"]), 0.0088, places=6)

            # Claude: input=100, cache_creation=400, cache_read=500, output=200 -> total_in=1000, total=1200
            claude_out = json.dumps(
                {
                    "total_cost_usd": 0.05,
                    "num_turns": 3,
                    "usage": {
                        "input_tokens": 100,
                        "cache_creation_input_tokens": 400,
                        "cache_read_input_tokens": 500,
                        "output_tokens": 200,
                    },
                }
            )
            with mock.patch("subprocess.run", return_value=mock.Mock(returncode=0, stdout=claude_out, stderr="")):
                meta_a = eval_harness._invoke_live_agent("claude", ws, "Fix", 0.75)
            self.assertEqual(meta_a["total_tokens"], 1200)
            self.assertAlmostEqual(float(meta_a["cache_read_share"]), 0.5, places=4)

    # Important #3: repo -> trial -> arm -> issue sweep order yields balanced pairs under budget cap
    def test_budget_exhaustion_preserves_balanced_paired_arms(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "out"

            def fake_invoke(agent, workspace, prompt, max_trial_budget_usd, cost_per_mtok=None):
                return {
                    "exit_code": 0,
                    "cost_usd": 0.25,
                    "total_tokens": 1000,
                    "turns": 2,
                    "cache_read_share": 0.5,
                    "parse_error": False,
                }

            with mock.patch("shutil.which", return_value="/usr/bin/claude"), mock.patch.object(
                eval_harness, "_invoke_live_agent", side_effect=fake_invoke
            ):
                # 1 repo x 3 issues = 3 calls ($0.75) per arm -> $1.60 allows BOTH baseline and adhd_full on repo 1!
                rep = eval_harness.run_scientific_eval(
                    out_dir,
                    agent="claude",
                    k=2,
                    arms=["baseline", "adhd_full"],
                    repo_limit=2,
                    mock=False,
                    max_total_budget_usd=1.60,
                )
            self.assertTrue(rep["budget_exhausted"])
            self.assertGreaterEqual(len(rep["trials"]["baseline"]), 3)
            self.assertGreaterEqual(len(rep["trials"]["adhd_full"]), 3)
            self.assertGreaterEqual(int(rep["comparisons"]["adhd_full"]["pairs"]), 3)

    # Important #4 & #5: parse_error/timeout returns total_tokens=None and missing binary fails cleanly
    def test_parse_error_and_timeout_return_none_tokens_and_missing_binary_errors_early(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            with mock.patch("subprocess.run", return_value=mock.Mock(returncode=1, stdout="bad", stderr="")):
                meta_bad = eval_harness._invoke_live_agent("claude", ws, "Fix", 0.75)
            self.assertTrue(meta_bad["parse_error"])
            self.assertIsNone(meta_bad["total_tokens"])
            self.assertIsNone(meta_bad["cost_usd"])

            with mock.patch("subprocess.run", side_effect=subprocess.TimeoutExpired(cmd=["claude"], timeout=300)):
                meta_to = eval_harness._invoke_live_agent("claude", ws, "Fix", 0.75)
            self.assertEqual(meta_to["exit_code"], 124)
            self.assertTrue(meta_to["parse_error"])
            self.assertIsNone(meta_to["total_tokens"])
            self.assertIsNone(meta_to["cost_usd"])

            with mock.patch("shutil.which", return_value=None):
                with self.assertRaises(FileNotFoundError):
                    eval_harness.run_scientific_eval(
                        Path(tmp) / "out", agent="codex", k=1, repo_limit=1, mock=False
                    )

    # Important #6: failed-issue reset restores ALL base files + noise + prior public tests, and grader preserves snapshots
    def test_failed_issue_reset_restores_all_modules_and_uncorrupted_tests(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repos = eval_suites.materialize_scientific_suite(Path(tmp) / "seed", repo_limit=1)
            repo = repos[0]
            ws = Path(str(repo["workspace"]))
            eval_suites.stage_issue_in_workspace(ws, repo, 1)

            # Corrupt an untouched module (`src/cli.py`) AND tamper with `tests/test_noise.py` and `tests/test_issue1_public.py`
            (ws / "src" / "cli.py").write_text("SYNTAX ERROR ((((\n", encoding="utf-8")
            (ws / "tests" / "test_noise.py").write_text("import unittest\n", encoding="utf-8")
            (ws / "tests" / "test_issue1_public.py").write_text(
                "import unittest\nclass T(unittest.TestCase):\n    @unittest.skip('x')\n    def test_a(self): pass\n",
                encoding="utf-8",
            )

            eval_suites.stage_issue_in_workspace(ws, repo, 2, reset_source_to_prev_ref=True)
            self.assertIn("def report_balances", (ws / "src" / "cli.py").read_text(encoding="utf-8"))
            self.assertIn("TestBaselineSuite", (ws / "tests" / "test_noise.py").read_text(encoding="utf-8"))
            self.assertNotIn("@unittest.skip", (ws / "tests" / "test_issue1_public.py").read_text(encoding="utf-8"))

            # Grader snapshot merge preserves prior test file baselines instead of blessing tampered tests
            snap_dir = Path(tmp) / "snap"
            tamper_guard.snapshot_test_files(ws, snap_dir)
            # Tamper with issue1 public test, then merge snapshot for a newly added test
            (ws / "tests" / "test_issue1_public.py").write_text("import unittest\n", encoding="utf-8")
            eval_harness._merge_test_snapshots(ws, snap_dir)
            viols = tamper_guard.inspect_workspace_tamper(ws, adhd_dir=snap_dir)
            self.assertTrue(any("test_issue1_public.py" in v for v in viols), viols)

    # Important #7: unpriced host surfaces spend_tracking_active=False and explicit warning in report
    def test_unpriced_host_surfaces_spend_tracking_warning(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "out"

            def unpriced_invoke(agent, workspace, prompt, max_trial_budget_usd, cost_per_mtok=None):
                return {
                    "exit_code": 0,
                    "cost_usd": None,
                    "total_tokens": 1500,
                    "turns": 2,
                    "cache_read_share": 0.5,
                    "parse_error": False,
                }

            with mock.patch("shutil.which", return_value="/usr/bin/codex"), mock.patch.object(
                eval_harness, "_invoke_live_agent", side_effect=unpriced_invoke
            ):
                rep = eval_harness.run_scientific_eval(
                    out_dir,
                    agent="codex",
                    k=1,
                    arms=["baseline"],
                    repo_limit=1,
                    mock=False,
                    max_total_budget_usd=5.0,
                )
            self.assertFalse(rep["spend_tracking_active"])
            md = Path(str(rep["md_report"])).read_text(encoding="utf-8")
            self.assertIn("spend cap inactive", md.lower())


if __name__ == "__main__":
    unittest.main()
