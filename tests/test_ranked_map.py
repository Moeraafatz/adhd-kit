#!/usr/bin/env python3
"""Tests for task-seeded Personalized PageRank repo map and incremental index cache."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import adhd  # noqa: E402
import ranked_map  # noqa: E402


class TestRankedMap(unittest.TestCase):
    def test_focus_seeded_pagerank_ranks_dependencies_above_alphabetical_noise(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for i in range(1, 16):
                (root / f"a_{i:02d}.py").write_text(
                    f"class UnrelatedNoise{i}:\n    def step_{i}(self, x):\n        return x + {i}\n"
                    f"def noise_fn_{i}(v):\n    return UnrelatedNoise{i}().step_{i}(v)\n",
                    encoding="utf-8",
                )
            (root / "z_core.py").write_text(
                "def compute_checksum_core(data):\n    return len(data)\n",
                encoding="utf-8",
            )
            (root / "z_helper.py").write_text(
                "from z_core import compute_checksum_core\n"
                "def build_digest_helper(items):\n"
                "    return compute_checksum_core(items)\n",
                encoding="utf-8",
            )
            (root / "z_target.py").write_text(
                "from z_helper import build_digest_helper\n"
                "def run_target_pipeline(items):\n"
                "    return build_digest_helper(items)\n",
                encoding="utf-8",
            )

            out, stats = ranked_map.generate_ranked_map(
                root, focus_files=["z_target.py"], budget=220
            )
            self.assertIn("z_target.py", out)
            self.assertIn("z_helper.py", out)
            self.assertIn("z_core.py", out)
            self.assertGreater(int(stats["files_omitted"]), 0)
            self.assertIn("--focus", out)
            self.assertNotIn("a_15.py", out)

    def test_incremental_index_cache_hits_and_invalidates_on_edit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            adhd_dir = root / ".adhd"
            adhd_dir.mkdir()
            (root / "mod_a.py").write_text("def alpha():\n    return 1\n", encoding="utf-8")
            (root / "mod_b.py").write_text("def beta():\n    return alpha()\n", encoding="utf-8")

            _, stats1 = ranked_map.generate_ranked_map(root, adhd_dir=adhd_dir)
            self.assertTrue((adhd_dir / "index" / "repo_index.json").exists())
            self.assertEqual(stats1["cache_hits"], 0)
            self.assertEqual(stats1["cache_misses"], 2)

            _, stats2 = ranked_map.generate_ranked_map(root, adhd_dir=adhd_dir)
            self.assertEqual(stats2["cache_hits"], stats2["files_scanned"])
            self.assertEqual(stats2["cache_misses"], 0)

            # Edit one file (change size so mtime+size key changes immediately)
            (root / "mod_a.py").write_text(
                "def alpha(x=1):\n    return x + 100\n", encoding="utf-8"
            )
            _, stats3 = ranked_map.generate_ranked_map(root, adhd_dir=adhd_dir)
            self.assertEqual(stats3["cache_misses"], 1)
            self.assertEqual(stats3["cache_hits"], 1)

            # CLI smoke
            self.assertEqual(
                adhd.main(["--root", str(root), "map", "--focus", "mod_b.py", "--budget", "400"]),
                0,
            )


if __name__ == "__main__":
    unittest.main()
