#!/usr/bin/env python3
"""Tests for append-only memory store, supersession, staleness, BM25 recall, and occam migration."""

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
import memory_store  # noqa: E402


class TestMemoryStore(unittest.TestCase):
    def test_append_only_supersession_preserves_history(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            adhd_dir = memory_store.init_workspace(
                root,
                goal="Ship reliable parser",
                constraints=["Python 3.9+ stdlib only"],
                non_goals=["Cloud sync"],
            )
            mem_file = adhd_dir / "memory.jsonl"
            d1 = memory_store.append_item(
                adhd_dir,
                "decision",
                "Use regex parser",
                item_id="D1",
                why="Fast prototype",
            )
            lines_before = len(mem_file.read_text(encoding="utf-8").splitlines())

            d2 = memory_store.append_item(
                adhd_dir,
                "decision",
                "Use stdlib ast parser",
                item_id="D2",
                why="Handles nested classes accurately",
                supersedes="D1",
            )
            lines_after = len(mem_file.read_text(encoding="utf-8").splitlines())
            self.assertGreater(lines_after, lines_before)
            self.assertEqual(d1["id"], "D1")
            self.assertEqual(d2["supersedes"], "D1")

            active, warnings = memory_store.load_effective_items(adhd_dir)
            self.assertEqual(warnings, [])
            active_ids = {item["id"] for item in active}
            self.assertNotIn("D1", active_ids)
            self.assertIn("D2", active_ids)

            all_items, _ = memory_store.load_effective_items(adhd_dir, include_inactive=True)
            by_id = {item["id"]: item for item in all_items}
            self.assertEqual(by_id["D1"]["status"], "superseded")
            self.assertEqual(by_id["D1"]["superseded_by"], "D2")

    def test_verified_confidence_requires_source(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            adhd_dir = memory_store.init_workspace(Path(tmp), goal="Test confidence")
            with self.assertRaises(ValueError):
                memory_store.append_item(
                    adhd_dir,
                    "fact",
                    "API supports batching",
                    confidence="verified",
                    source="",
                )
            ok_item = memory_store.append_item(
                adhd_dir,
                "fact",
                "API supports batching",
                confidence="verified",
                source="https://docs.python.org/3/",
            )
            self.assertEqual(ok_item["confidence"], "verified")

    def test_anchor_staleness_detects_file_change(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "src" / "merge.py"
            src.parent.mkdir(parents=True)
            src.write_text("def merge(a, b):\n    return a + b\n# end\n", encoding="utf-8")

            adhd_dir = memory_store.init_workspace(root, goal="Merge PDFs")
            anchor = memory_store.make_anchor(root, "src/merge.py", "1-3")
            item = memory_store.append_item(
                adhd_dir,
                "decision",
                "Keep merge pure",
                anchors=[anchor],
            )
            self.assertEqual(memory_store.check_staleness(root, adhd_dir), [])

            # Modify anchored lines
            src.write_text("def merge(a, b):\n    return b + a\n# end\n", encoding="utf-8")
            stale_ids = memory_store.check_staleness(root, adhd_dir)
            self.assertEqual(stale_ids, [item["id"]])

            # Verify delta line appended and item is now stale
            items, _ = memory_store.load_effective_items(adhd_dir, include_inactive=True)
            by_id = {i["id"]: i for i in items}
            self.assertEqual(by_id[item["id"]]["status"], "stale")

    def test_bm25_recall_ranks_relevant_active_items_and_filters_superseded(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            adhd_dir = memory_store.init_workspace(Path(tmp), goal="Build indexer")
            for idx in range(8):
                memory_store.append_item(
                    adhd_dir,
                    "fact",
                    f"Unrelated module note number {idx} about logging formatting",
                    tags=["misc"],
                )
            memory_store.append_item(
                adhd_dir,
                "decision",
                "Old SQLite cache strategy",
                item_id="D_OLD",
                tags=["cache", "sqlite"],
            )
            memory_store.append_item(
                adhd_dir,
                "decision",
                "Use incremental JSON index keyed by mtime and size for cache invalidation",
                item_id="D_NEW",
                supersedes="D_OLD",
                tags=["cache", "index"],
            )
            hits = memory_store.recall_bm25(adhd_dir, "cache invalidation mtime index", limit=3)
            self.assertGreaterEqual(len(hits), 1)
            self.assertEqual(hits[0]["id"], "D_NEW")
            self.assertNotIn("D_OLD", [h["id"] for h in hits])

    def test_corrupt_trailing_jsonl_line_recovers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            adhd_dir = memory_store.init_workspace(Path(tmp), goal="Crash resilience")
            memory_store.append_item(adhd_dir, "decision", "Keep JSONL append-only", item_id="D1")
            mem_file = adhd_dir / "memory.jsonl"
            with mem_file.open("a", encoding="utf-8") as fh:
                fh.write("{broken json trailing line\n")

            items, warnings = memory_store.load_effective_items(adhd_dir)
            self.assertTrue(any(i["id"] == "D1" for i in items))
            self.assertGreaterEqual(len(warnings), 1)

    def test_migrate_from_occam_imports_state_and_steps(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            occam_dir = root / ".occam"
            occam_dir.mkdir()
            legacy_state = {
                "goal": "Ship offline CLI",
                "constraints": ["Zero dependencies"],
                "non_goals": ["Web UI"],
                "decisions": [
                    {"id": "D1", "decision": "Use stdlib", "reason": "Portable", "source": "docs.python.org"}
                ],
                "dead_ends": [{"tried": "External binary", "why": "Missing on CI"}],
                "steps": [
                    {"title": "Build parser", "tier": "T2", "status": "done"},
                    {"title": "Write CLI", "tier": "T1", "status": "todo"},
                ],
            }
            (occam_dir / "state.json").write_text(json.dumps(legacy_state), encoding="utf-8")

            counts = memory_store.migrate_from_occam(root)
            self.assertGreaterEqual(counts["memory_items"], 4)
            self.assertEqual(counts["contract_items"], 2)

            adhd_dir = root / ".adhd"
            items, _ = memory_store.load_effective_items(adhd_dir)
            self.assertTrue(any(i["kind"] == "goal" and "Ship offline CLI" in str(i["text"]) for i in items))
            self.assertTrue(any(i["kind"] == "deadend" and "External binary" in str(i["text"]) for i in items))

            contract_data = json.loads((adhd_dir / "contract.json").read_text(encoding="utf-8"))
            self.assertEqual(len(contract_data["items"]), 2)
            for citem in contract_data["items"]:
                self.assertEqual(citem["verify"], [])
                self.assertFalse(citem["passes"])

    def test_research_table_validation_and_cli_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            table = root / "research.md"
            table.write_text(
                "| Claim | Tier | Source | Version/Date | Status |\n"
                "| :--- | :--- | :--- | :--- | :--- |\n"
                "| T3 blog cannot be Verified | T3 | https://example.com | 2026-12-26 | Verified |\n",
                encoding="utf-8",
            )
            rep = memory_store.validate_research_table(table)
            self.assertFalse(rep["ok"])
            self.assertEqual(adhd.main(["--root", str(root), "init", "--goal", "CLI init test"]), 0)
            self.assertEqual(
                adhd.main(
                    [
                        "--root",
                        str(root),
                        "remember",
                        "--kind",
                        "decision",
                        "--text",
                        "Use JSONL",
                        "--why",
                        "Append only",
                    ]
                ),
                0,
            )
            self.assertEqual(adhd.main(["--root", str(root), "recall", "JSONL"]), 0)


if __name__ == "__main__":
    unittest.main()
