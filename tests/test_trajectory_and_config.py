#!/usr/bin/env python3
"""Tests for workspace hook feature flags (.adhd/config.json) and deterministic trajectory guard."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import adhd  # noqa: E402
import contract  # noqa: E402
import hooks  # noqa: E402
import learning  # noqa: E402
import memory_store  # noqa: E402
import trajectory_guard  # noqa: E402


class TestTrajectoryGuardAndConfig(unittest.TestCase):
    def test_loop_guard_fires_once_on_3_consecutive_failures_and_resets_on_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tests").mkdir()
            (root / "tests" / "test_ok.py").write_text(
                "import unittest\nclass T(unittest.TestCase):\n    def test_a(self): self.assertEqual(1, 1)\n",
                encoding="utf-8",
            )
            adhd_dir = memory_store.init_workspace(root, goal="Loop guard test")
            contract.write_default_verifiers(root, adhd_dir)

            self.assertEqual(trajectory_guard.record_command(adhd_dir, "pytest -q", ok=False, log_id="run-0001"), [])
            self.assertEqual(trajectory_guard.record_command(adhd_dir, "pytest -q", ok=False, log_id="run-0002"), [])
            n3 = trajectory_guard.record_command(adhd_dir, "pytest -q", ok=False, log_id="run-0003")
            self.assertEqual(len(n3), 1)
            self.assertIn("[ADHD LOOP GUARD]", n3[0])
            self.assertIn("run-0003", n3[0])

            # 4th consecutive failure is debounced
            self.assertEqual(trajectory_guard.record_command(adhd_dir, "pytest -q", ok=False, log_id="run-0004"), [])
            self.assertEqual(trajectory_guard.get_status(adhd_dir)["interventions_count"], 1)

            # Passing `contract.run_check` resets trajectory streaks (keeps cumulative interventions_count or resets cleanly)
            rep = contract.run_check(root, adhd_dir)
            self.assertTrue(rep["ok"], rep)
            self.assertEqual(trajectory_guard.get_status(adhd_dir)["event_count"], 0)
            self.assertEqual(trajectory_guard.record_command(adhd_dir, "pytest -q", ok=False), [])
            self.assertEqual(trajectory_guard.record_command(adhd_dir, "pytest -q", ok=False), [])
            n_again = trajectory_guard.record_command(adhd_dir, "pytest -q", ok=False)
            self.assertEqual(len(n_again), 1)
            self.assertIn("[ADHD LOOP GUARD]", n_again[0])

    def test_drift_guard_fires_once_on_4_consecutive_edits_to_same_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            adhd_dir = Path(tmp) / ".adhd"
            adhd_dir.mkdir()
            for _ in range(3):
                self.assertEqual(trajectory_guard.record_edit(adhd_dir, "src/a.py"), [])
            n4 = trajectory_guard.record_edit(adhd_dir, "src/a.py")
            self.assertEqual(len(n4), 1)
            self.assertIn("[ADHD DRIFT GUARD]", n4[0])
            self.assertIn("src/a.py", n4[0])
            # 5th edit is debounced
            self.assertEqual(trajectory_guard.record_edit(adhd_dir, "src/a.py"), [])

            # Switching files breaks the streak
            trajectory_guard.reset(adhd_dir)
            self.assertEqual(trajectory_guard.record_edit(adhd_dir, "src/a.py"), [])
            self.assertEqual(trajectory_guard.record_edit(adhd_dir, "src/a.py"), [])
            self.assertEqual(trajectory_guard.record_edit(adhd_dir, "src/b.py"), [])
            self.assertEqual(trajectory_guard.record_edit(adhd_dir, "src/a.py"), [])
            self.assertEqual(trajectory_guard.record_edit(adhd_dir, "src/a.py"), [])

    def test_deadend_guard_triggers_on_jaccard_overlap_and_debounces(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            adhd_dir = memory_store.init_workspace(root, goal="SQL parser")
            learning.record_deadend(
                adhd_dir,
                tried="Use regex split for nested SQL parentheses",
                why="Breaks quoted strings",
            )
            # High Jaccard overlap (>=0.6, >=3 shared stemmed tokens)
            hits = trajectory_guard.check_deadend_repeat(
                adhd_dir, "regex split nested SQL parentheses"
            )
            self.assertEqual(len(hits), 1)
            self.assertIn("[ADHD DEADEND GUARD]", hits[0])
            self.assertIn("X1", hits[0])
            self.assertIn("Breaks quoted strings", hits[0])
            # Debounced on repeat
            self.assertEqual(
                trajectory_guard.check_deadend_repeat(adhd_dir, "regex split nested SQL parentheses"),
                [],
            )
            # Unrelated action produces nothing
            self.assertEqual(
                trajectory_guard.check_deadend_repeat(adhd_dir, "add integer cent rounding test"),
                [],
            )

    def test_workspace_config_toggles_hooks_and_corrupt_config_fails_safe(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            adhd_dir = memory_store.init_workspace(root, goal="Config toggles")
            (root / "app.py").write_text("x = 1\n", encoding="utf-8")

            # Corrupt config fails safe to defaults without raising
            (adhd_dir / "config.json").write_text("{corrupt json", encoding="utf-8")
            cfg = hooks.load_workspace_config(adhd_dir)
            self.assertEqual(cfg, hooks.DEFAULT_WORKSPACE_CONFIG)

            # Disabling session_start_brief suppresses SessionStart injection
            (adhd_dir / "config.json").write_text(
                json.dumps({"session_start_brief": False, "pretool_reducer": False, "stop_gate": False}),
                encoding="utf-8",
            )
            rc, out = hooks.handle_hook_event(
                "SessionStart", json.dumps({"cwd": str(root)}), host="claude"
            )
            self.assertEqual((rc, out), (0, ""))

            rc, out = hooks.handle_hook_event(
                "PreToolUse",
                json.dumps({"cwd": str(root), "tool_name": "Bash", "tool_input": {"command": "pytest -q"}}),
                host="claude",
            )
            self.assertEqual((rc, out), (0, ""))

            (root / "app.py").write_text("x = 2\n", encoding="utf-8")
            rc, out = hooks.handle_hook_event(
                "Stop", json.dumps({"cwd": str(root), "stop_hook_active": False}), host="claude"
            )
            self.assertEqual((rc, out), (0, ""))

    def test_hooks_wire_trajectory_guards_for_claude_codex_and_antigravity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            adhd_dir = memory_store.init_workspace(root, goal="Hook trajectory wiring")

            # Claude PostToolUse Bash failure 3x -> [ADHD LOOP GUARD]
            bash_fail_payload = json.dumps(
                {
                    "cwd": str(root),
                    "tool_name": "Bash",
                    "tool_input": {"command": "pytest -q"},
                    "tool_response": {"exit_code": 1, "stderr": "1 failed"},
                }
            )
            self.assertEqual(hooks.handle_hook_event("PostToolUse", bash_fail_payload, host="claude"), (0, ""))
            self.assertEqual(hooks.handle_hook_event("PostToolUse", bash_fail_payload, host="claude"), (0, ""))
            rc, out = hooks.handle_hook_event("PostToolUse", bash_fail_payload, host="claude")
            self.assertEqual(rc, 0)
            self.assertIn("[ADHD LOOP GUARD]", json.loads(out)["hookSpecificOutput"]["additionalContext"])

            # Antigravity PostToolUse edit_file 4x -> queued -> PreInvocation flushes once
            trajectory_guard.reset(adhd_dir)
            agy_edit = json.dumps(
                {
                    "cwd": str(root),
                    "workspacePaths": [str(root)],
                    "toolCall": {"name": "edit_file", "args": {"Path": str(root / "src" / "x.py")}},
                }
            )
            for _ in range(4):
                rc, out = hooks.handle_hook_event("PostToolUse", agy_edit, host="antigravity")
                self.assertEqual((rc, out), (0, "{}"))
            rc, inv_out = hooks.handle_hook_event(
                "PreInvocation",
                json.dumps({"cwd": str(root), "workspacePaths": [str(root)]}),
                host="antigravity",
            )
            self.assertEqual(rc, 0)
            self.assertIn("[ADHD DRIFT GUARD]", json.loads(inv_out)["injectSteps"][0]["systemMessage"]["systemMessage"])

            # Codex merge_codex_hooks PostToolUse matcher matches apply_patch and Bash
            cfg_path = root / ".codex" / "hooks.json"
            hooks.merge_codex_hooks(cfg_path, root / ".adhd" / "bin" / "adhd.py")
            matcher = json.loads(cfg_path.read_text(encoding="utf-8"))["hooks"]["PostToolUse"][0]["matcher"]
            self.assertIn("apply_patch", matcher)
            self.assertIn("Bash", matcher)

            # CLI trajectory status & reset
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(adhd.main(["--root", str(root), "trajectory", "status"]), 0)
            self.assertIn("events=", buf.getvalue())
            self.assertEqual(adhd.main(["--root", str(root), "trajectory", "reset"]), 0)
            self.assertEqual(trajectory_guard.get_status(adhd_dir)["event_count"], 0)


if __name__ == "__main__":
    unittest.main()
