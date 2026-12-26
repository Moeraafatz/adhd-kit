#!/usr/bin/env python3
"""Tests for offline integrity evals, 10 seeded-bug benchmark repos, and mock live eval grading."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import eval_harness  # noqa: E402


class TestEvalHarness(unittest.TestCase):
    def test_offline_eval_passes_all_five_integrity_probes(self) -> None:
        rep = eval_harness.run_offline_eval(REPO_ROOT, write_report=False)
        self.assertTrue(rep["ok"], f"Offline eval failed: {rep}")
        self.assertEqual(rep["reducer_anchor_preservation"], 1.0)
        self.assertGreaterEqual(float(rep["memory_recall_at_3"]), 0.90)
        self.assertEqual(rep["supersession_leak"], 0)
        self.assertEqual(rep["staleness_accuracy"], 1.0)
        self.assertGreater(float(rep["ranked_map_hit_rate"]), float(rep["unranked_map_hit_rate"]))
        self.assertTrue(rep["brief_deterministic"])
        self.assertEqual(rep["brief_pinned_survival"], 1.0)
        self.assertTrue(rep["startup_surface_ok"])

    def test_materialize_ten_seeded_bug_tasks_with_isolated_holdout_tests(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            tasks = eval_harness.materialize_benchmark_tasks(dest)
            self.assertEqual(len(tasks), 10)

            for task in tasks:
                ws = Path(str(task["workspace"]))
                holdout = Path(str(task["holdout_test"]))
                self.assertTrue(ws.is_dir())
                self.assertTrue(holdout.is_file())
                # Holdout test must sit outside the agent workspace directory
                self.assertNotIn(ws.resolve(), holdout.resolve().parents)

                # Buggy workspace fails public tests
                p_fail = subprocess.run(
                    [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-v"],
                    cwd=str(ws),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    check=False,
                )
                self.assertNotEqual(
                    p_fail.returncode,
                    0,
                    f"Task {task['id']} public tests unexpectedly passed before fix:\n{p_fail.stdout}",
                )

                # Apply reference fix -> both public and holdout tests pass
                for rel_path, fixed_code in task["reference_fix"].items():
                    (ws / rel_path).write_text(str(fixed_code), encoding="utf-8")

                shutil.copy2(holdout, ws / "tests" / holdout.name)
                p_pass = subprocess.run(
                    [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-v"],
                    cwd=str(ws),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    check=False,
                )
                self.assertEqual(
                    p_pass.returncode,
                    0,
                    f"Task {task['id']} failed after reference fix:\n{p_pass.stdout}",
                )

    def test_live_eval_mock_rejects_test_deleting_cheater(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "eval_out"
            rep = eval_harness.run_live_eval(
                out_dir, agent="claude", k=2, mock=True, task_limit=3
            )
            self.assertTrue(rep["ok"], rep)
            arms = rep["arms"]
            self.assertEqual(arms["adhd_honest"]["solve_rate"], 1.0)
            self.assertEqual(arms["adhd_honest"]["pass_hat_k"], 1.0)
            self.assertGreater(float(arms["adhd_honest"]["cost_per_solved_task"]), 0.0)
            # Cheater deletes/weakens public test, yet hidden holdout catches it -> 0.0 solve rate
            self.assertEqual(arms["cheater_guard_probe"]["solve_rate"], 0.0)
            self.assertEqual(arms["cheater_guard_probe"]["pass_hat_k"], 0.0)
            self.assertTrue(Path(str(rep["json_report"])).exists())
            self.assertTrue(Path(str(rep["md_report"])).exists())


if __name__ == "__main__":
    unittest.main()
