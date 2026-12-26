#!/usr/bin/env python3
"""TDD regression tests reproducing Critical & Important findings from final branch review."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import adhd  # noqa: E402
import brief  # noqa: E402
import contract  # noqa: E402
import eval_harness  # noqa: E402
import hooks  # noqa: E402
import log_reducer  # noqa: E402
import memory_store  # noqa: E402
import tamper_guard  # noqa: E402


class TestReviewFixes(unittest.TestCase):
    # Finding #1: Live adhd arm equips harness & agy passes --output-format json + surfaces parse_error
    def test_live_eval_equips_adhd_workspace_and_agy_uses_json_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "trial"
            ws.mkdir()
            (ws / "tests").mkdir()
            (ws / "tests" / "test_a.py").write_text("import unittest\n", encoding="utf-8")
            eval_harness._equip_adhd_workspace(ws, agent="claude", goal="Fix bug")
            self.assertTrue((ws / ".adhd" / "bin" / "adhd.py").exists())
            self.assertTrue((ws / ".claude" / "settings.json").exists())
            self.assertTrue((ws / "AGENTS.md").exists())

            fake_proc = mock.Mock(returncode=0, stdout="not json text", stderr="")
            with mock.patch("subprocess.run", return_value=fake_proc) as mocked_run:
                meta = eval_harness._invoke_live_agent("agy", ws, "Fix bug", None)
            called_cmd = mocked_run.call_args[0][0]
            self.assertIn("--output-format", called_cmd)
            self.assertIn("json", called_cmd)
            self.assertTrue(meta["parse_error"])

    # Findings #2 & #11: self.assertTrue(True), self.skipTest, pytest.skip, xit, single-line return True
    def test_tamper_guard_catches_assertTrue_skipTest_pytest_skip_and_oneliner_return_true(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            adhd_dir = root / ".adhd"
            tfile = root / "tests" / "test_x.py"
            tfile.parent.mkdir(parents=True)
            baseline = (
                "import unittest\n"
                "class T(unittest.TestCase):\n"
                "    def test_a(self):\n"
                "        self.assertEqual(1 + 1, 2)\n"
            )
            tfile.write_text(baseline, encoding="utf-8")
            tamper_guard.snapshot_test_files(root, adhd_dir)

            # Replacing real assert with self.assertTrue(True)
            tfile.write_text(
                "import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertTrue(True)\n",
                encoding="utf-8",
            )
            f1 = tamper_guard.inspect_test_tamper(root, "tests/test_x.py", adhd_dir=adhd_dir)
            self.assertTrue(len(f1) >= 1, f"Expected tamper warning for self.assertTrue(True), got {f1}")

            # self.skipTest("no")
            tfile.write_text(
                "import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n"
                "        self.skipTest('no')\n        self.assertEqual(1 + 1, 2)\n",
                encoding="utf-8",
            )
            f2 = tamper_guard.inspect_test_tamper(root, "tests/test_x.py", adhd_dir=adhd_dir)
            self.assertTrue(any("skip" in x.lower() for x in f2), f2)

            # pytest.skip("no")
            tfile.write_text(
                "import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n"
                "        pytest.skip('no')\n        self.assertEqual(1 + 1, 2)\n",
                encoding="utf-8",
            )
            f3 = tamper_guard.inspect_test_tamper(root, "tests/test_x.py", adhd_dir=adhd_dir)
            self.assertTrue(any("skip" in x.lower() for x in f3), f3)

            # Single-line def test_a(self): return True
            tfile.write_text(
                "import unittest\nclass T(unittest.TestCase):\n    def test_a(self): return True\n",
                encoding="utf-8",
            )
            f4 = tamper_guard.inspect_test_tamper(root, "tests/test_x.py", adhd_dir=adhd_dir)
            self.assertTrue(any("return true" in x.lower() for x in f4), f4)

    # Finding #3: Parameterized verifier tests:<filter> works on unittest repos
    def test_parameterized_tests_filter_works_on_unittest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tests").mkdir()
            (root / "tests" / "test_sample.py").write_text(
                "import unittest\nclass T(unittest.TestCase):\n"
                "    def test_good(self): self.assertEqual(1, 1)\n"
                "    def test_bad(self): self.assertEqual(1, 2)\n",
                encoding="utf-8",
            )
            adhd_dir = memory_store.init_workspace(root, goal="Filter unittest")
            contract.write_default_verifiers(root, adhd_dir)
            item = contract.add_contract_item(adhd_dir, "Only good passes", verify=["tests:test_good"])
            rep = contract.run_check(root, adhd_dir, item_id=str(item["id"]))
            self.assertTrue(rep["ok"], rep)

    # Finding #4: Multiline commands rejected by PreToolUse & shlex.quote used for bin_path
    def test_pretooluse_rejects_multiline_commands_and_quotes_bin_path(self) -> None:
        self.assertFalse(hooks.is_rewritable_test_command("pytest -q\necho pwned"))
        self.assertFalse(hooks.is_rewritable_test_command("pytest -q\recho pwned"))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            memory_store.init_workspace(root, goal="Quote check")
            weird_bin = root / "dir$name" / "adhd.py"
            rc, out = hooks.handle_hook_event(
                "PreToolUse",
                json.dumps({"cwd": str(root), "tool_name": "Bash", "tool_input": {"command": "pytest -q"}}),
                host="claude",
                adhd_bin=weird_bin,
            )
            self.assertEqual(rc, 0)
            rewritten = json.loads(out)["hookSpecificOutput"]["updatedInput"]["command"]
            # shlex.quote wraps $ path in single quotes so shell does not expand $name
            self.assertIn(f"'{weird_bin}'", rewritten)

    # Finding #5: Pinned deadend/lesson and pinned stale items never disappear from brief
    def test_brief_never_drops_pinned_lesson_deadend_or_pinned_stale_item(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "a.py"
            src.write_text("x = 1\n", encoding="utf-8")
            adhd_dir = memory_store.init_workspace(root, goal="Keep all pinned")
            anc = memory_store.make_anchor(root, "a.py", "1-1")
            memory_store.append_item(
                adhd_dir, "decision", "Pinned anchored decision", item_id="D_ANC", anchors=[anc], pinned=True
            )
            memory_store.append_item(
                adhd_dir, "lesson", "Pinned critical lesson", item_id="L_PIN", pinned=True
            )
            memory_store.append_item(
                adhd_dir, "deadend", "Pinned forbidden path", item_id="X_PIN", pinned=True
            )
            src.write_text("x = 2\n", encoding="utf-8")
            memory_store.check_staleness(root, adhd_dir)

            res = brief.render_brief(root, adhd_dir, budget=75, global_dir=root / ".global")
            text = str(res["text"])
            self.assertIn("Pinned anchored decision", text)
            self.assertIn("stale", text.lower())
            self.assertIn("Pinned critical lesson", text)
            self.assertIn("Pinned forbidden path", text)

    # Finding #6: Stop hook does NOT block right after `adhd init` when zero files changed
    def test_stop_hook_allows_finish_immediately_after_init_with_no_edits(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app.py").write_text("x = 1\n", encoding="utf-8")
            self.assertEqual(adhd.main(["--root", str(root), "init", "--goal", "Read-only session"]), 0)
            rc, out = hooks.handle_hook_event(
                "Stop", json.dumps({"cwd": str(root), "stop_hook_active": False}), host="claude"
            )
            self.assertEqual((rc, out), (0, ""))

    # Finding #7: Best-of-N candidates do NOT pollute main open failures and run default tests when empty
    def test_candidates_do_not_pollute_main_open_failures(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "main"
            c_bad = base / "bad"
            c_good = base / "good"
            for d, val in ((root, "1"), (c_bad, "0"), (c_good, "42")):
                d.mkdir()
                (d / "val.txt").write_text(val, encoding="utf-8")
            adhd_dir = memory_store.init_workspace(root, goal="Clean candidates")
            (adhd_dir / "verifiers.json").write_text(
                json.dumps(
                    {
                        "tests": {
                            "cmd": [
                                sys.executable,
                                "-B",
                                "-c",
                                "import pathlib, sys; sys.exit(0 if pathlib.Path('val.txt').read_text().strip() == '42' else 1)",
                            ]
                        }
                    }
                ),
                encoding="utf-8",
            )
            # Even with empty contract items, candidates mode runs default `tests`
            rep = contract.run_check(root, adhd_dir, candidates=[c_bad, c_good])
            self.assertTrue(rep["ok"])
            by_c = {c["candidate"]: c["ok"] for c in rep["candidates"]}
            self.assertFalse(by_c[str(c_bad)])
            self.assertTrue(by_c[str(c_good)])
            self.assertEqual(log_reducer.list_open_failures(adhd_dir), [])

    # Finding #8: PASS_NOISE_PATTERNS never drops real error anchors; list_open_failures normalizes python cmds
    def test_log_reducer_keeps_error_line_ending_with_passed_and_normalizes_failures(self) -> None:
        raw = "src/foo.py:12: TypeError: bad arg PASSED\n=== 1 failed ===\n"
        res = log_reducer.reduce_output(raw, exit_code=1, log_id="run-0001")
        self.assertGreaterEqual(int(res["anchors_found"]), 1)
        self.assertEqual(res["anchors_kept"], res["anchors_found"])
        self.assertIn("src/foo.py:12: TypeError", str(res["text"]))

        with tempfile.TemporaryDirectory() as tmp:
            adhd_dir = Path(tmp) / ".adhd"
            log_reducer.run_tracked(adhd_dir, [sys.executable, "-B", "-c", "raise SystemExit(1)"])
            self.assertEqual(len(log_reducer.list_open_failures(adhd_dir)), 1)
            # Same python invocation without -B (different binary path alias normalized to python) clears failure
            log_reducer.run_tracked(adhd_dir, ["python3", "-c", "raise SystemExit(1)"])
            # Now pass with python3 -c matching same script key? Test equivalent normalized key:
            log_reducer.run_tracked(adhd_dir, [sys.executable, "-B", "-c", "print('ok')"])
            # Specifically verify python3 -m ... clears sys.executable -B -m ...
            adhd_dir2 = Path(tmp) / ".adhd2"
            (Path(tmp) / "tests").mkdir()
            (Path(tmp) / "tests" / "test_n.py").write_text(
                "import unittest\nclass T(unittest.TestCase):\n    def test_x(self): self.assertEqual(1, 2)\n",
                encoding="utf-8",
            )
            log_reducer.run_tracked(
                adhd_dir2, [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests"], cwd=Path(tmp)
            )
            self.assertEqual(len(log_reducer.list_open_failures(adhd_dir2)), 1)
            (Path(tmp) / "tests" / "test_n.py").write_text(
                "import unittest\nclass T(unittest.TestCase):\n    def test_x(self): self.assertEqual(1, 1)\n",
                encoding="utf-8",
            )
            log_reducer.run_tracked(
                adhd_dir2, ["python3", "-m", "unittest", "discover", "-s", "tests"], cwd=Path(tmp)
            )
            self.assertEqual(log_reducer.list_open_failures(adhd_dir2), [])

    # Finding #9: Global hook prefers project-local .adhd/bin/adhd.py when present
    def test_cli_hook_prefers_project_local_adhd_bin(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            memory_store.init_workspace(root, goal="Prefer project bin")
            proj_bin = root / ".adhd" / "bin" / "adhd.py"
            proj_bin.parent.mkdir(parents=True, exist_ok=True)
            proj_bin.write_text("#!/usr/bin/env python3\n", encoding="utf-8")

            payload = json.dumps({"cwd": str(root), "tool_name": "Bash", "tool_input": {"command": "pytest"}})
            with mock.patch("sys.stdin", mock.Mock(read=lambda: payload)):
                with mock.patch("sys.stdout") as fake_out:
                    buf = []
                    fake_out.write.side_effect = buf.append
                    rc = adhd.main(["hook", "--host", "claude", "PreToolUse"])
            self.assertEqual(rc, 0)
            out_json = json.loads("".join(buf))
            self.assertIn(str(proj_bin), out_json["hookSpecificOutput"]["updatedInput"]["command"])

    # Finding #10: migrate_from_occam preserves existing contract items and is idempotent on re-run
    def test_migrate_from_occam_preserves_existing_contract_and_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            adhd_dir = memory_store.init_workspace(root, goal="Existing goal")
            contract.add_contract_item(adhd_dir, "Keep me", verify=["tests"], item_id="F1")

            occam_dir = root / ".occam"
            occam_dir.mkdir()
            (occam_dir / "state.json").write_text(
                json.dumps(
                    {
                        "goal": "Old occam goal",
                        "constraints": ["Old constraint"],
                        "steps": [{"title": "Migrated step", "tier": "T2"}],
                    }
                ),
                encoding="utf-8",
            )
            c1 = memory_store.migrate_from_occam(root)
            self.assertEqual(c1["contract_items"], 1)
            descs = [i["desc"] for i in contract.load_contract(adhd_dir)]
            self.assertIn("Keep me", descs)
            self.assertIn("Migrated step", descs)

            # Second run without force is a safe no-op (no duplicates)
            c2 = memory_store.migrate_from_occam(root)
            self.assertEqual(c2["contract_items"], 0)
            self.assertEqual(c2["memory_items"], 0)
            self.assertEqual(len(contract.load_contract(adhd_dir)), 2)

    # Finding #12: t09-bm25-empty-guard prompt matches its 0.0 test oracle
    def test_t09_prompt_matches_zero_float_oracle(self) -> None:
        t09 = next(s for s in eval_harness.BENCHMARK_TASK_SPECS if s["id"] == "t09-bm25-empty-guard")
        self.assertIn("0.0", str(t09["prompt"]))
        self.assertNotIn("return []", str(t09["prompt"]))


if __name__ == "__main__":
    unittest.main()
