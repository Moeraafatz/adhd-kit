#!/usr/bin/env python3
"""Foundation tests for ADHD-kit CLI skeleton and startup surface auditor."""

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
import token_budget  # noqa: E402


class TestFoundation(unittest.TestCase):
    def test_startup_surface_enforces_agents_lines_and_token_caps(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "AGENTS.md").write_text("# Map\n" + ("line\n" * 105), encoding="utf-8")
            sdir = root / "skills" / "adhd"
            sdir.mkdir(parents=True)
            (sdir / "SKILL.md").write_text(
                "---\nname: adhd\ndescription: Core loop.\n---\nBody\n",
                encoding="utf-8",
            )
            rep = token_budget.audit_startup_surface(root, skills_dir=root / "skills")
            self.assertFalse(rep["ok"])
            self.assertTrue(any("100 lines" in e for e in rep["errors"]))

            # Now within limits
            (root / "AGENTS.md").write_text("# ADHD-kit Map\nShort map.\n", encoding="utf-8")
            rep_ok = token_budget.audit_startup_surface(root, skills_dir=root / "skills")
            self.assertTrue(rep_ok["ok"], f"Expected ok surface: {rep_ok}")
            self.assertLessEqual(rep_ok["total_startup_tokens"], 1000)

    def test_adhd_cli_help_version_and_doctor(self) -> None:
        self.assertEqual(adhd.main(["--version"]), 0)
        self.assertEqual(adhd.main(["--help"]), 0)
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(adhd.main(["doctor", "--root", tmp]), 0)


if __name__ == "__main__":
    unittest.main()
