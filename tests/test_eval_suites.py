#!/usr/bin/env python3
"""Tests for the 4-repo chronological multi-file scientific benchmark suite."""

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

import eval_suites  # noqa: E402


def _run_unittest(cwd: Path, pattern: str = "test_*.py") -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-p", pattern, "-v"],
        cwd=str(cwd),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        check=False,
    )


class TestScientificEvalSuites(unittest.TestCase):
    def test_all_4_repos_have_5_modules_220_noise_tests_and_3_chronological_issues(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            repos = eval_suites.materialize_scientific_suite(dest)
            self.assertEqual(len(repos), 4)
            self.assertEqual(
                [r["id"] for r in repos],
                ["repo_ledger", "repo_scheduler", "repo_query", "repo_http_cache"],
            )
            for repo in repos:
                ws = Path(str(repo["workspace"]))
                src_files = [p for p in (ws / "src").glob("*.py") if p.name != "__init__.py"]
                self.assertGreaterEqual(len(src_files), 5, repo["id"])
                self.assertEqual(len(repo["issues"]), 3, repo["id"])

                # Holdout tests live strictly outside the workspace directory (Review Focus #4)
                for iss in repo["issues"]:
                    h_path = Path(str(iss["holdout_test"]))
                    self.assertTrue(h_path.is_file(), h_path)
                    self.assertNotIn(ws.resolve(), h_path.resolve().parents)

                # Baseline noise suite runs >=220 passing tests
                noise_proc = _run_unittest(ws, pattern="test_noise.py")
                self.assertEqual(noise_proc.returncode, 0, f"{repo['id']} noise failed:\n{noise_proc.stdout}")
                self.assertIn("Ran 220 tests", noise_proc.stdout)

    def test_every_issue_buggy_fails_and_reference_fix_passes_public_holdout_and_prior_regressions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            repos = eval_suites.materialize_scientific_suite(dest)
            for repo in repos:
                ws = Path(str(repo["workspace"]))
                prior_holdouts = []
                for issue_num in (1, 2, 3):
                    iss = eval_suites.stage_issue_in_workspace(
                        ws, repo, issue_num, reset_source_to_prev_ref=False
                    )
                    pub_name = Path(str(iss["public_test_path"])).name

                    # 1. Buggy state must fail public test
                    p_bug = _run_unittest(ws, pattern=pub_name)
                    self.assertNotEqual(
                        p_bug.returncode,
                        0,
                        f"{repo['id']} issue {issue_num} buggy unexpectedly passed public test:\n{p_bug.stdout}",
                    )

                    # 2. Buggy state must also fail isolated holdout in a scratch copy
                    with tempfile.TemporaryDirectory() as grade_tmp:
                        gws = Path(grade_tmp) / "ws"
                        shutil.copytree(ws, gws)
                        h_path = Path(str(iss["holdout_test"]))
                        shutil.copy2(h_path, gws / "tests" / h_path.name)
                        p_hbug = _run_unittest(gws, pattern=h_path.name)
                        self.assertNotEqual(
                            p_hbug.returncode,
                            0,
                            f"{repo['id']} issue {issue_num} buggy unexpectedly passed holdout:\n{p_hbug.stdout}",
                        )

                    # 3. Apply reference fix -> all public + noise + current & prior holdouts pass
                    for rel_path, content in iss["reference_files"].items():
                        (ws / rel_path).write_text(str(content), encoding="utf-8")

                    p_pub_ok = _run_unittest(ws, pattern="test_*.py")
                    self.assertEqual(
                        p_pub_ok.returncode,
                        0,
                        f"{repo['id']} issue {issue_num} ref failed public/noise:\n{p_pub_ok.stdout}",
                    )

                    prior_holdouts.append(Path(str(iss["holdout_test"])))
                    with tempfile.TemporaryDirectory() as grade_tmp:
                        gws = Path(grade_tmp) / "ws"
                        shutil.copytree(ws, gws)
                        for hp in prior_holdouts:
                            shutil.copy2(hp, gws / "tests" / hp.name)
                        p_hok = _run_unittest(gws, pattern="test_holdout_*.py")
                        self.assertEqual(
                            p_hok.returncode,
                            0,
                            f"{repo['id']} issue {issue_num} ref failed holdouts:\n{p_hok.stdout}",
                        )


if __name__ == "__main__":
    unittest.main()
