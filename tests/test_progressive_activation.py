#!/usr/bin/env python3
"""Tests for v2.0 zero-tax AGENTS.md diet and adaptive minimal/full brief modes."""

from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import adhd  # noqa: E402
import brief  # noqa: E402
import contract  # noqa: E402
import log_reducer  # noqa: E402
import memory_store  # noqa: E402
import token_budget  # noqa: E402


class TestProgressiveActivation(unittest.TestCase):
    def test_agents_md_and_startup_surface_meet_v2_diet(self) -> None:
        rep = token_budget.audit_startup_surface(REPO_ROOT, skills_dir=REPO_ROOT / "skills")
        self.assertTrue(rep["ok"], rep)
        self.assertLessEqual(int(rep["agents_lines"]), 15)
        self.assertLessEqual(int(rep["agents_tokens"]), 250)
        self.assertLessEqual(int(rep["total_startup_tokens"]), 600)

    def test_auto_mode_uses_minimal_on_clean_cold_start_and_escalates_on_complexity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            adhd_dir = memory_store.init_workspace(
                root, goal="Fix query planner", constraints=["Python 3.9+ stdlib only"]
            )
            res = brief.render_brief(
                root, adhd_dir, budget=600, global_dir=root / ".global", mode="auto"
            )
            self.assertEqual(res["mode_used"], "minimal")
            self.assertLessEqual(int(res["tokens"]), 80)
            self.assertIn("Fix query planner", str(res["text"]))
            self.assertIn("Python 3.9+ stdlib only", str(res["text"]))
            self.assertIn("adhd brief --mode full", str(res["text"]))

            # Determinism check
            res2 = brief.render_brief(
                root, adhd_dir, budget=600, global_dir=root / ".global", mode="auto"
            )
            self.assertEqual(res["text"], res2["text"])

            # Post-compaction always escalates to full
            res_compact = brief.render_brief(
                root,
                adhd_dir,
                budget=600,
                global_dir=root / ".global",
                mode="auto",
                session_source="compact",
            )
            self.assertEqual(res_compact["mode_used"], "full")
            self.assertIn("## 7. Goal & Next Action", str(res_compact["text"]))

            # Failing contract item escalates to full
            contract.add_contract_item(adhd_dir, "Fix range scan", verify=["tests"])
            res_fail = brief.render_brief(
                root, adhd_dir, budget=600, global_dir=root / ".global", mode="auto"
            )
            self.assertEqual(res_fail["mode_used"], "full")

        # Open failure escalates to full
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            adhd_dir = memory_store.init_workspace(root, goal="Open fail check")
            log_reducer.run_tracked(adhd_dir, [sys.executable, "-c", "raise SystemExit(1)"])
            res = brief.render_brief(
                root, adhd_dir, budget=600, global_dir=root / ".global", mode="auto"
            )
            self.assertEqual(res["mode_used"], "full")

        # Stale anchor escalates to full
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "a.py"
            src.write_text("x = 1\n", encoding="utf-8")
            adhd_dir = memory_store.init_workspace(root, goal="Stale check")
            anc = memory_store.make_anchor(root, "a.py", "1-1")
            memory_store.append_item(adhd_dir, "fact", "x is 1", anchors=[anc])
            src.write_text("x = 2\n", encoding="utf-8")
            memory_store.check_staleness(root, adhd_dir)
            res = brief.render_brief(
                root, adhd_dir, budget=600, global_dir=root / ".global", mode="auto"
            )
            self.assertEqual(res["mode_used"], "full")

        # 4+ non-goal active memory items escalate to full
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            adhd_dir = memory_store.init_workspace(root, goal="Accumulated memory")
            for idx in range(4):
                memory_store.append_item(adhd_dir, "decision", f"Decision {idx}")
            res = brief.render_brief(
                root, adhd_dir, budget=600, global_dir=root / ".global", mode="auto"
            )
            self.assertEqual(res["mode_used"], "full")

    def test_minimal_brief_keeps_all_pinned_constraints_even_when_over_80_tokens(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            long_constraints = [
                f"Critical invariant number {i}: preserve integer cent storage across every reconciliation and settlement path without float drift"
                for i in range(4)
            ]
            adhd_dir = memory_store.init_workspace(
                root, goal="Preserve invariants", constraints=long_constraints
            )
            res = brief.render_brief(
                root, adhd_dir, budget=600, global_dir=root / ".global", mode="minimal"
            )
            self.assertEqual(res["mode_used"], "minimal")
            self.assertTrue(res["pinned_exceeded"])
            for c in long_constraints:
                self.assertIn(c, str(res["text"]))

    def test_cli_brief_accepts_mode_flag(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            memory_store.init_workspace(root, goal="CLI mode test")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = adhd.main(["--root", str(root), "brief", "--mode", "minimal"])
            self.assertEqual(rc, 0)
            self.assertIn("# ADHD Brief (Minimal)", out.getvalue())


if __name__ == "__main__":
    unittest.main()
