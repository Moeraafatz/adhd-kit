#!/usr/bin/env python3
"""Tests for contract checklist, code-pack verifier detection, rules check, and adhd check."""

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
import contract  # noqa: E402
import memory_store  # noqa: E402


class TestContractAndVerifiers(unittest.TestCase):
    def test_detect_verifiers_recognizes_python_node_go_rust_swift(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tests").mkdir()
            (root / "tests" / "test_a.py").write_text("import unittest\n", encoding="utf-8")
            (root / "pyproject.toml").write_text("[tool.pytest.ini_options]\n[tool.ruff]\n", encoding="utf-8")
            (root / "package.json").write_text(
                json.dumps({"scripts": {"test": "vitest run", "lint": "eslint ."}}),
                encoding="utf-8",
            )
            (root / "tsconfig.json").write_text("{}", encoding="utf-8")
            (root / "go.mod").write_text("module example.com/m\n", encoding="utf-8")
            (root / "Cargo.toml").write_text("[package]\nname='x'\n", encoding="utf-8")
            (root / "Package.swift").write_text("// swift-tools-version:5.9\n", encoding="utf-8")

            detected = contract.detect_verifiers(root)
            for key in ("tests", "ruff", "node_test", "tsc", "eslint", "go_test", "cargo_test", "swift_test"):
                self.assertIn(key, detected, f"Missing verifier {key!r} in {detected}")

    def test_only_adhd_check_sets_passes_true_and_reverts_on_regression(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            (root / "tests").mkdir()
            (root / "src" / "calc.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
            (root / "tests" / "test_calc.py").write_text(
                "import unittest, sys\nfrom pathlib import Path\n"
                "sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))\n"
                "import calc\n"
                "class T(unittest.TestCase):\n"
                "    def test_add(self): self.assertEqual(calc.add(2, 3), 5)\n",
                encoding="utf-8",
            )
            adhd_dir = memory_store.init_workspace(root, goal="Calc")
            contract.write_default_verifiers(root, adhd_dir)
            item = contract.add_contract_item(adhd_dir, "Add works", verify=["tests"], effort="low")
            self.assertFalse(item["passes"])
            self.assertIsNone(item["evidence"])

            rep = contract.run_check(root, adhd_dir, item_id=str(item["id"]))
            self.assertTrue(rep["ok"], rep)
            loaded = contract.load_contract(adhd_dir)
            self.assertTrue(loaded[0]["passes"])
            ev = loaded[0]["evidence"]
            self.assertIsNotNone(ev)
            self.assertIn("log_id", ev)
            self.assertIn("diff_sha", ev)
            self.assertTrue(ev["rules_passed"])

            # Introduce regression -> run_check reverts passes back to False
            (root / "src" / "calc.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
            rep2 = contract.run_check(root, adhd_dir, item_id=str(item["id"]))
            self.assertFalse(rep2["ok"])
            self.assertFalse(contract.load_contract(adhd_dir)[0]["passes"])

    def test_check_enforces_promoted_rules_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            (root / "src" / "app.py").write_text("def run():\n    print('debug leak')\n", encoding="utf-8")
            adhd_dir = memory_store.init_workspace(root, goal="No prints")
            (adhd_dir / "verifiers.json").write_text(
                json.dumps({"ok": {"cmd": [sys.executable, "-c", "print('ok')"]}}),
                encoding="utf-8",
            )
            (adhd_dir / "rules.json").write_text(
                json.dumps(
                    {
                        "rules": [
                            {
                                "id": "R1",
                                "lesson_id": "L1",
                                "pattern": r"\bprint\(",
                                "glob": "src/*.py",
                                "message": "Use logging instead of print()",
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            item = contract.add_contract_item(adhd_dir, "Clean logging", verify=["ok"])
            rep = contract.run_check(root, adhd_dir, item_id=str(item["id"]))
            self.assertFalse(rep["ok"])
            self.assertTrue(any("Use logging" in v for v in rep["rule_violations"]))
            self.assertFalse(contract.load_contract(adhd_dir)[0]["passes"])

    def test_check_records_fingerprint_without_git(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            app = root / "src" / "app.py"
            app.write_text("x = 1\n", encoding="utf-8")
            adhd_dir = memory_store.init_workspace(root, goal="Non-git check")
            (adhd_dir / "verifiers.json").write_text(
                json.dumps({"ok": {"cmd": [sys.executable, "-c", "print('ok')"]}}),
                encoding="utf-8",
            )
            contract.add_contract_item(adhd_dir, "Baseline", verify=["ok"])
            rep = contract.run_check(root, adhd_dir)
            self.assertTrue(rep["ok"])
            changed, files = contract.has_changes_since_check(root, adhd_dir)
            self.assertFalse(changed)
            self.assertEqual(files, [])

            app.write_text("x = 2\n", encoding="utf-8")
            changed2, files2 = contract.has_changes_since_check(root, adhd_dir)
            self.assertTrue(changed2)
            self.assertIn("src/app.py", files2)

    def test_check_candidates_best_of_n(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "main"
            dir_bad = base / "cand_bad"
            dir_good = base / "cand_good"
            for d, val in ((root, "1"), (dir_bad, "0"), (dir_good, "42")):
                d.mkdir()
                (d / "val.txt").write_text(val, encoding="utf-8")

            adhd_dir = memory_store.init_workspace(root, goal="Pick best")
            (adhd_dir / "verifiers.json").write_text(
                json.dumps(
                    {
                        "check_val": {
                            "cmd": [
                                sys.executable,
                                "-c",
                                "import pathlib, sys; sys.exit(0 if pathlib.Path('val.txt').read_text().strip() == '42' else 1)",
                            ]
                        }
                    }
                ),
                encoding="utf-8",
            )
            item = contract.add_contract_item(adhd_dir, "Return 42", verify=["check_val"], effort="high")
            rep = contract.run_check(
                root, adhd_dir, item_id=str(item["id"]), candidates=[dir_bad, dir_good]
            )
            self.assertTrue(rep["ok"])
            by_dir = {c["candidate"]: c["ok"] for c in rep["candidates"]}
            self.assertFalse(by_dir[str(dir_bad)])
            self.assertTrue(by_dir[str(dir_good)])

    def test_cli_init_contract_and_check(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tests").mkdir()
            (root / "tests" / "test_ok.py").write_text(
                "import unittest\nclass T(unittest.TestCase):\n    def test_one(self): self.assertEqual(1, 1)\n",
                encoding="utf-8",
            )
            self.assertEqual(adhd.main(["--root", str(root), "init", "--goal", "CLI check"]), 0)
            self.assertTrue((root / ".adhd" / "verifiers.json").exists())
            self.assertEqual(
                adhd.main(
                    ["--root", str(root), "contract", "add", "--desc", "Unit test", "--verify", "tests"]
                ),
                0,
            )
            self.assertEqual(adhd.main(["--root", str(root), "check"]), 0)


if __name__ == "__main__":
    unittest.main()
