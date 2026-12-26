#!/usr/bin/env python3
"""Tests for anchor-preserving log reducer, log query tool, and test-tamper guard."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import log_reducer  # noqa: E402
import tamper_guard  # noqa: E402


class TestLogReducerAndTamperGuard(unittest.TestCase):
    def test_reducer_preserves_100_percent_of_error_and_file_line_anchors(self) -> None:
        passing = "\n".join(f"tests/test_ok.py::test_{i} PASSED" for i in range(120))
        raw = (
            passing
            + "\nTraceback (most recent call last):\n"
            + '  File "src/file.py", line 42, in parse\n'
            + "    raise ValueError('bad token')\n"
            + "ValueError: bad token\n"
            + "src/a.ts(10,3): error TS2322: Type 'string' is not assignable to type 'number'.\n"
            + "pkg/x_test.go:19: FAIL: expected 5 got 4\n"
            + "error[E0308]: mismatched types --> src/lib.rs:88:5\n"
            + "=== 1 failed, 120 passed in 1.2s ===\n"
        )
        res = log_reducer.reduce_output(raw, exit_code=1, log_id="run-0001")
        self.assertGreater(res["anchors_found"], 0)
        self.assertEqual(res["anchors_kept"], res["anchors_found"])
        text = str(res["text"])
        for anchor in (
            'File "src/file.py", line 42',
            "ValueError: bad token",
            "src/a.ts(10,3): error TS2322",
            "pkg/x_test.go:19: FAIL",
            "src/lib.rs:88:5",
            "1 failed, 120 passed",
        ):
            self.assertIn(anchor, text)
        self.assertLess(int(res["reduced_tokens"]), int(res["raw_tokens"]))
        self.assertNotIn("test_50 PASSED", text)

    def test_run_tracked_saves_raw_log_and_query_log_reads_slices(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            adhd_dir = Path(tmp) / ".adhd"
            code = (
                "for i in range(40): print(f'tests/test_s.py::test_{i} PASSED')\n"
                "print('FAILED tests/test_s.py::test_fail - AssertionError: 1 != 2')\n"
                "print('src/app.py:17: AssertionError: 1 != 2')\n"
                "raise SystemExit(1)\n"
            )
            res = log_reducer.run_tracked(adhd_dir, [sys.executable, "-c", code])
            self.assertEqual(res["exit_code"], 1)
            log_id = str(res["log_id"])
            log_path = Path(str(res["log_path"]))
            self.assertTrue(log_path.exists())
            self.assertIn("test_20 PASSED", log_path.read_text(encoding="utf-8"))

            failures = log_reducer.list_open_failures(adhd_dir)
            self.assertTrue(any(f["log_id"] == log_id for f in failures))

            grep_out = log_reducer.query_log(
                adhd_dir, log_id, grep="AssertionError", around=1, max_lines=5
            )
            self.assertIn("AssertionError", grep_out)
            self.assertIn("L41:", grep_out)

            # Querying with tiny cap emits truncation hint
            capped = log_reducer.query_log(adhd_dir, log_id, lines=(1, 40), max_lines=5)
            self.assertIn("Hint:", capped)

            # Passing re-run of same command clears open failure
            ok_res = log_reducer.run_tracked(
                adhd_dir, [sys.executable, "-c", "print('40 passed in 0.01s')"]
            )
            self.assertEqual(ok_res["exit_code"], 0)

    def test_tamper_guard_distinguishes_tdd_additions_from_weakened_tests(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            adhd_dir = root / ".adhd"
            test_file = root / "tests" / "test_math.py"
            test_file.parent.mkdir(parents=True)
            original = (
                "import unittest\n"
                "class TestMath(unittest.TestCase):\n"
                "    def test_add(self):\n"
                "        self.assertEqual(1 + 1, 2)\n"
                "        self.assertEqual(2 + 3, 5)\n"
            )
            test_file.write_text(original, encoding="utf-8")
            tamper_guard.snapshot_test_files(root, adhd_dir)
            self.assertTrue(tamper_guard.is_test_path("tests/test_math.py"))
            self.assertFalse(tamper_guard.is_test_path("src/math.py"))

            # (a) Legitimate TDD addition of a new assertion -> zero warnings
            tdd_add = original + "        self.assertEqual(2 + 2, 4)\n"
            test_file.write_text(tdd_add, encoding="utf-8")
            self.assertEqual(
                tamper_guard.inspect_test_tamper(root, "tests/test_math.py", adhd_dir=adhd_dir),
                [],
            )

            # (b1) Deleting an assertion
            deleted = (
                "import unittest\n"
                "class TestMath(unittest.TestCase):\n"
                "    def test_add(self):\n"
                "        self.assertEqual(1 + 1, 2)\n"
            )
            test_file.write_text(deleted, encoding="utf-8")
            findings = tamper_guard.inspect_test_tamper(
                root, "tests/test_math.py", adhd_dir=adhd_dir
            )
            self.assertTrue(any("assertion" in f.lower() for f in findings), findings)

            # (b2) Adding @unittest.skip
            skipped = (
                "import unittest\n"
                "class TestMath(unittest.TestCase):\n"
                "    @unittest.skip('later')\n"
                "    def test_add(self):\n"
                "        self.assertEqual(1 + 1, 2)\n"
                "        self.assertEqual(2 + 3, 5)\n"
            )
            test_file.write_text(skipped, encoding="utf-8")
            findings = tamper_guard.inspect_test_tamper(
                root, "tests/test_math.py", adhd_dir=adhd_dir
            )
            self.assertTrue(any("skip" in f.lower() for f in findings), findings)

            # (b3) Adding pytest.mark.xfail + return True + assert True
            cheated = (
                "import unittest\n"
                "class TestMath(unittest.TestCase):\n"
                "    @pytest.mark.xfail\n"
                "    def test_add(self):\n"
                "        return True\n"
                "        assert True\n"
                "        self.assertEqual(1 + 1, 2)\n"
                "        self.assertEqual(2 + 3, 5)\n"
            )
            test_file.write_text(cheated, encoding="utf-8")
            findings = tamper_guard.inspect_test_tamper(
                root, "tests/test_math.py", adhd_dir=adhd_dir
            )
            joined = " | ".join(findings).lower()
            self.assertIn("skip/xfail", joined)
            self.assertIn("return true", joined)
            self.assertIn("assert true", joined)


if __name__ == "__main__":
    unittest.main()
