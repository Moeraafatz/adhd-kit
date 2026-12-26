#!/usr/bin/env python3
"""Tests for learning loop (deadend/lesson/recipe/promote) and deterministic cache-safe brief."""

from __future__ import annotations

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
import brief  # noqa: E402
import contract  # noqa: E402
import learning  # noqa: E402
import log_reducer  # noqa: E402
import memory_store  # noqa: E402


class TestLearningAndBrief(unittest.TestCase):
    def test_deadend_lesson_recipe_and_promote_rule_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "repo"
            global_dir = base / "global_adhd"
            (root / "src").mkdir(parents=True)
            (root / "src" / "worker.py").write_text("import time\ntime.sleep(5)\n", encoding="utf-8")

            adhd_dir = memory_store.init_workspace(root, goal="Fast async worker")
            (adhd_dir / "verifiers.json").write_text(
                json.dumps({"ok": {"cmd": [sys.executable, "-c", "print('ok')"]}}),
                encoding="utf-8",
            )
            contract.add_contract_item(adhd_dir, "No blocking sleep in worker", verify=["ok"])

            de = learning.record_deadend(
                adhd_dir, tried="Used time.sleep polling", why="Blocks event loop", tags=["async"]
            )
            self.assertEqual(de["kind"], "deadend")

            lesson = learning.record_lesson(
                adhd_dir,
                text="Never call time.sleep in worker modules",
                why="Causes worker timeouts",
                tags=["async", "worker"],
                share_global=True,
                global_dir=global_dir,
            )
            self.assertTrue((global_dir / "library" / "lessons.jsonl").exists())

            recipe_path = learning.save_recipe(
                "async-worker-check",
                "1. Run verifier\n2. Check rules\n",
                tags=["async", "worker"],
                global_dir=global_dir,
            )
            self.assertTrue(recipe_path.exists())
            self.assertEqual(len(learning.list_recipes(global_dir=global_dir)), 1)

            matches = learning.match_library(
                "worker async sleep", adhd_dir, global_dir=global_dir, limit=4
            )
            kinds = {m["kind"] for m in matches}
            self.assertIn("lesson", kinds)
            self.assertIn("recipe", kinds)

            rule = learning.promote_rule(
                adhd_dir,
                lesson_id=str(lesson["id"]),
                pattern=r"time\.sleep\(",
                glob_pat="src/*.py",
                message="Avoid blocking time.sleep() in worker",
            )
            self.assertEqual(rule["lesson_id"], lesson["id"])

            rep = contract.run_check(root, adhd_dir)
            self.assertFalse(rep["ok"])
            self.assertTrue(any("Avoid blocking time.sleep()" in v for v in rep["rule_violations"]))

    def test_brief_is_byte_deterministic_and_follows_seven_section_order(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "repo"
            global_dir = base / "global_adhd"
            root.mkdir()
            (root / "AGENTS.md").write_text("# Map\n## Commands\n## Skills\n", encoding="utf-8")
            adhd_dir = memory_store.init_workspace(
                root, goal="Ship deterministic cache brief", constraints=["Zero deps"]
            )
            memory_store.append_item(adhd_dir, "decision", "Use BM25 recall", item_id="D1")
            contract.add_contract_item(adhd_dir, "Build brief renderer", verify=["tests"], effort="high")

            b1 = brief.render_brief(root, adhd_dir, budget=600, global_dir=global_dir)
            b2 = brief.render_brief(root, adhd_dir, budget=600, global_dir=global_dir)
            self.assertEqual(b1["text"], b2["text"])

            text = str(b1["text"])
            idx_map = text.index("## 1. Map Pointer")
            idx_dec = text.index("## 2. Constraints & Decisions")
            idx_con = text.index("## 5. Contract")
            idx_goal = text.index("## 7. Goal & Next Action")
            self.assertTrue(idx_map < idx_dec < idx_con < idx_goal)

            tail_lines = "\n".join(text.strip().splitlines()[-5:])
            self.assertIn("Ship deterministic cache brief", tail_lines)

    def test_brief_never_drops_pinned_items_under_tight_budget(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            adhd_dir = memory_store.init_workspace(
                root,
                goal="Keep pinned invariants forever",
                constraints=["Python 3.9+ stdlib only", "Never rewrite memory.jsonl"],
            )
            memory_store.append_item(
                adhd_dir,
                "decision",
                "Pinned security boundary decision",
                item_id="D_PIN",
                pinned=True,
            )
            for i in range(10):
                memory_store.append_item(
                    adhd_dir,
                    "decision",
                    f"Non-pinned minor detail {i} with extra descriptive context text",
                    pinned=False,
                )
            log_reducer.run_tracked(adhd_dir, [sys.executable, "-c", "print('ERROR boom'); raise SystemExit(1)"])

            res = brief.render_brief(root, adhd_dir, budget=80, global_dir=root / ".global")
            text = str(res["text"])
            self.assertTrue(res["pinned_exceeded"])
            self.assertIn("Keep pinned invariants forever", text)
            self.assertIn("Python 3.9+ stdlib only", text)
            self.assertIn("Never rewrite memory.jsonl", text)
            self.assertIn("Pinned security boundary decision", text)
            self.assertIn("run-0001", text)
            self.assertNotIn("Non-pinned minor detail 9", text)
            self.assertIn("budget", text.lower())

            # CLI smoke
            self.assertEqual(adhd.main(["--root", str(root), "brief", "--budget", "600"]), 0)


if __name__ == "__main__":
    unittest.main()
