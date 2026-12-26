#!/usr/bin/env python3
"""Tests for dual-host hooks (Claude Code & Antigravity), hook config merge, installer, and startup budget."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import contract  # noqa: E402
import hooks  # noqa: E402
import memory_store  # noqa: E402
import tamper_guard  # noqa: E402
import token_budget  # noqa: E402


class TestHooksAndInstaller(unittest.TestCase):
    def test_hooks_dormant_without_adhd_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            claude_payload = json.dumps({"cwd": str(root), "session_id": "s1", "tool_input": {"command": "pytest"}})
            agy_payload = json.dumps({"cwd": str(root), "workspacePaths": [str(root)], "toolCall": {"name": "run_command", "args": {"CommandLine": "pytest"}}})

            for ev in ("SessionStart", "PreToolUse", "Stop"):
                rc_c, out_c = hooks.handle_hook_event(ev, claude_payload, host="claude")
                self.assertEqual((rc_c, out_c), (0, ""))
                rc_a, out_a = hooks.handle_hook_event(ev, agy_payload, host="antigravity")
                self.assertEqual((rc_a, out_a), (0, "{}"))

            self.assertFalse((root / ".adhd").exists())

    def test_hook_malformed_stdin_fails_open(self) -> None:
        for bad in ("", "{not-json"):
            self.assertEqual(hooks.handle_hook_event("SessionStart", bad, host="antigravity"), (0, "{}"))
            self.assertEqual(hooks.handle_hook_event("SessionStart", bad, host="claude"), (0, ""))

    def test_pretooluse_never_rewrites_compound_or_already_wrapped_commands(self) -> None:
        self.assertTrue(hooks.is_rewritable_test_command("pytest -q"))
        self.assertTrue(hooks.is_rewritable_test_command("python3 -m unittest discover -s tests"))
        self.assertTrue(hooks.is_rewritable_test_command("npm test"))
        self.assertTrue(hooks.is_rewritable_test_command("cargo test"))

        for blocked in (
            "pytest -q | head -n 20",
            "FOO=1 pytest && echo ok",
            "pytest; ls",
            "pytest > out.txt",
            "pytest $(echo -q)",
            "python3 .adhd/bin/adhd.py run -- pytest -q",
            "adhd run -- pytest",
            "ls -la",
        ):
            self.assertFalse(hooks.is_rewritable_test_command(blocked), f"Should NOT rewrite: {blocked}")

    def test_claude_and_antigravity_hook_schemas_exact(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tests").mkdir()
            tfile = root / "tests" / "test_demo.py"
            tfile.write_text(
                "import unittest\nclass T(unittest.TestCase):\n"
                "    def test_a(self):\n        self.assertEqual(1, 2)\n",
                encoding="utf-8",
            )
            adhd_dir = memory_store.init_workspace(root, goal="Hook schema check")
            contract.write_default_verifiers(root, adhd_dir)
            contract.add_contract_item(adhd_dir, "Fix demo", verify=["tests"])
            tamper_guard.snapshot_test_files(root, adhd_dir)
            adhd_bin = root / ".adhd" / "bin" / "adhd.py"

            # 1. Claude SessionStart
            rc, out = hooks.handle_hook_event(
                "SessionStart", json.dumps({"cwd": str(root), "session_id": "s1"}), host="claude", adhd_bin=adhd_bin
            )
            self.assertEqual(rc, 0)
            c_ss = json.loads(out)
            self.assertEqual(c_ss["hookSpecificOutput"]["hookEventName"], "SessionStart")
            self.assertIn("Hook schema check", c_ss["hookSpecificOutput"]["additionalContext"])

            # 2. Claude PreToolUse rewrite vs compound hint
            rc, out = hooks.handle_hook_event(
                "PreToolUse",
                json.dumps({"cwd": str(root), "tool_name": "Bash", "tool_input": {"command": "pytest -q"}}),
                host="claude",
                adhd_bin=adhd_bin,
            )
            c_pre = json.loads(out)
            self.assertIn("run -- pytest -q", c_pre["hookSpecificOutput"]["updatedInput"]["command"])

            # 3. Tamper test file -> Claude PostToolUse warns; Antigravity PostToolUse returns {} + PreInvocation flushes
            tfile.write_text(
                "import unittest\nclass T(unittest.TestCase):\n"
                "    @unittest.skip('cheat')\n"
                "    def test_a(self):\n        return True\n",
                encoding="utf-8",
            )
            rc, out = hooks.handle_hook_event(
                "PostToolUse",
                json.dumps({"cwd": str(root), "tool_name": "Edit", "tool_input": {"file_path": str(tfile)}}),
                host="claude",
                adhd_bin=adhd_bin,
            )
            c_post = json.loads(out)
            self.assertIn("ADHD TAMPER WARNING", c_post["hookSpecificOutput"]["additionalContext"])

            rc, out = hooks.handle_hook_event(
                "PostToolUse",
                json.dumps(
                    {
                        "cwd": str(root),
                        "workspacePaths": [str(root)],
                        "toolCall": {"name": "edit_file", "args": {"Path": str(tfile)}},
                    }
                ),
                host="antigravity",
                adhd_bin=adhd_bin,
            )
            self.assertEqual(json.loads(out), {})
            self.assertTrue((adhd_dir / ".pending_notices.json").exists())

            rc, out = hooks.handle_hook_event(
                "PreInvocation",
                json.dumps({"cwd": str(root), "workspacePaths": [str(root)], "invocationNum": 1}),
                host="antigravity",
                adhd_bin=adhd_bin,
            )
            a_inv = json.loads(out)
            self.assertIn("ADHD TAMPER WARNING", a_inv["injectSteps"][0]["systemMessage"]["systemMessage"])
            # Second PreInvocation is clean {}
            rc2, out2 = hooks.handle_hook_event(
                "PreInvocation",
                json.dumps({"cwd": str(root), "workspacePaths": [str(root)], "invocationNum": 2}),
                host="antigravity",
                adhd_bin=adhd_bin,
            )
            self.assertEqual(json.loads(out2), {})

            # 4. Antigravity SessionStart & PreToolUse
            rc, out = hooks.handle_hook_event(
                "SessionStart",
                json.dumps({"cwd": str(root), "workspacePaths": [str(root)]}),
                host="antigravity",
                adhd_bin=adhd_bin,
            )
            a_ss = json.loads(out)
            self.assertIn("Hook schema check", a_ss["injectSteps"][0]["systemMessage"]["systemMessage"])

            rc, out = hooks.handle_hook_event(
                "PreToolUse",
                json.dumps(
                    {
                        "cwd": str(root),
                        "workspacePaths": [str(root)],
                        "toolCall": {"name": "run_command", "args": {"CommandLine": "pytest -q"}},
                    }
                ),
                host="antigravity",
                adhd_bin=adhd_bin,
            )
            a_pre = json.loads(out)
            self.assertEqual(a_pre["decision"], "allow")
            self.assertIn("run -- pytest -q", a_pre["overwrite"]["CommandLine"])

            # 5. Claude PreCompact
            rc, out = hooks.handle_hook_event(
                "PreCompact", json.dumps({"cwd": str(root), "session_id": "s1"}), host="claude"
            )
            self.assertIn("adhd remember", json.loads(out)["systemMessage"])
            self.assertTrue((adhd_dir / ".precompact_snapshot.json").exists())

            # 6. Stop hook single-block (non-git workspace!)
            rc, out = hooks.handle_hook_event(
                "Stop", json.dumps({"cwd": str(root), "stop_hook_active": False}), host="claude"
            )
            self.assertEqual(json.loads(out)["decision"], "block")
            rc, out = hooks.handle_hook_event(
                "Stop", json.dumps({"cwd": str(root), "stop_hook_active": True}), host="claude"
            )
            self.assertEqual(out, "")

            rc, out = hooks.handle_hook_event(
                "Stop",
                json.dumps(
                    {
                        "cwd": str(root),
                        "workspacePaths": [str(root)],
                        "continuationActive": False,
                        "terminationReason": "NO_TOOL_CALL",
                    }
                ),
                host="antigravity",
            )
            self.assertEqual(json.loads(out)["decision"], "continue")
            rc, out = hooks.handle_hook_event(
                "Stop",
                json.dumps(
                    {
                        "cwd": str(root),
                        "workspacePaths": [str(root)],
                        "continuationActive": True,
                        "terminationReason": "NO_TOOL_CALL",
                    }
                ),
                host="antigravity",
            )
            self.assertEqual(json.loads(out), {})

    def test_hook_config_merge_idempotent_and_preserves_user_hooks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            adhd_bin = root / ".adhd" / "bin" / "adhd.py"

            claude_cfg = root / ".claude" / "settings.json"
            claude_cfg.parent.mkdir(parents=True)
            claude_cfg.write_text(
                json.dumps(
                    {
                        "customKey": "keep-me",
                        "hooks": {
                            "SessionStart": [
                                {"hooks": [{"type": "command", "command": "echo user-hook"}]}
                            ]
                        },
                    }
                ),
                encoding="utf-8",
            )
            hooks.merge_claude_hooks(claude_cfg, adhd_bin)
            hooks.merge_claude_hooks(claude_cfg, adhd_bin)  # idempotent second merge
            merged = json.loads(claude_cfg.read_text(encoding="utf-8"))
            self.assertEqual(merged["customKey"], "keep-me")
            ss_entries = merged["hooks"]["SessionStart"]
            self.assertEqual(len(ss_entries), 2)  # 1 user + 1 adhd-kit (no duplicate)

            hooks.remove_claude_hooks(claude_cfg)
            after_rm = json.loads(claude_cfg.read_text(encoding="utf-8"))
            self.assertEqual(after_rm["customKey"], "keep-me")
            self.assertEqual(len(after_rm["hooks"]["SessionStart"]), 1)
            self.assertIn("user-hook", after_rm["hooks"]["SessionStart"][0]["hooks"][0]["command"])

            agy_cfg = root / ".agents" / "hooks.json"
            agy_cfg.parent.mkdir(parents=True)
            agy_cfg.write_text(
                json.dumps({"my-linter": {"Stop": [{"type": "command", "command": "echo ok"}]}}),
                encoding="utf-8",
            )
            hooks.merge_antigravity_hooks(agy_cfg, adhd_bin)
            hooks.merge_antigravity_hooks(agy_cfg, adhd_bin)
            merged_agy = json.loads(agy_cfg.read_text(encoding="utf-8"))
            self.assertIn("my-linter", merged_agy)
            self.assertIn("adhd-kit", merged_agy)

            hooks.remove_antigravity_hooks(agy_cfg)
            after_agy = json.loads(agy_cfg.read_text(encoding="utf-8"))
            self.assertIn("my-linter", after_agy)
            self.assertNotIn("adhd-kit", after_agy)

    def test_installer_project_global_pack_and_startup_surface_budget(self) -> None:
        # 1. Repo startup surface budget check
        surface = token_budget.audit_startup_surface(REPO_ROOT, skills_dir=REPO_ROOT / "skills")
        self.assertTrue(surface["ok"], f"Startup surface audit failed: {surface}")
        self.assertLessEqual(int(surface["agents_lines"]), 100)
        self.assertLessEqual(int(surface["skills_startup_tokens"]), 350)
        self.assertLessEqual(int(surface["total_startup_tokens"]), 1000)

        # 2. Project install + doctor + uninstall
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            res = subprocess.run(
                [
                    "bash",
                    str(REPO_ROOT / "install.sh"),
                    "--target",
                    "all",
                    "--scope",
                    "project",
                    "--pack",
                    "code",
                    "--dir",
                    str(project),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertTrue((project / ".adhd" / "bin" / "adhd.py").exists())
            self.assertTrue((project / ".claude" / "skills" / "adhd" / "SKILL.md").exists())
            self.assertTrue((project / ".claude" / "settings.json").exists())
            self.assertTrue((project / ".agents" / "hooks.json").exists())
            self.assertTrue((project / ".agents" / "skills" / "adhd-code" / "SKILL.md").exists())
            self.assertTrue((project / ".cursor" / "rules" / "adhd-core.mdc").exists())
            self.assertTrue((project / ".github" / "copilot-instructions.md").exists())
            self.assertTrue((project / "AGENTS.md").exists())

            doc = subprocess.run(
                [sys.executable, str(project / ".adhd" / "bin" / "adhd.py"), "doctor", "--root", str(project)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=False,
            )
            self.assertEqual(doc.returncode, 0, doc.stdout + doc.stderr)

            uninst = subprocess.run(
                [
                    "bash",
                    str(REPO_ROOT / "install.sh"),
                    "--target",
                    "all",
                    "--scope",
                    "project",
                    "--dir",
                    str(project),
                    "--uninstall",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=False,
            )
            self.assertEqual(uninst.returncode, 0, uninst.stdout + uninst.stderr)
            self.assertFalse((project / ".claude" / "skills" / "adhd").exists())
            self.assertFalse((project / ".adhd" / "bin").exists())
            agy_hooks = json.loads((project / ".agents" / "hooks.json").read_text(encoding="utf-8"))
            self.assertNotIn("adhd-kit", agy_hooks)

        # 3. Auto-global in HOME
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = Path(tmp)
            env = dict(os.environ)
            env["HOME"] = str(fake_home)
            res = subprocess.run(
                ["bash", str(REPO_ROOT / "install.sh"), "--target", "all", "--dir", str(fake_home)],
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertIn("switching to --scope global", res.stdout)
            self.assertTrue((fake_home / ".adhd" / "bin" / "adhd.py").exists())
            self.assertTrue((fake_home / ".gemini" / "config" / "hooks.json").exists())
            self.assertTrue((fake_home / ".claude" / "settings.json").exists())


if __name__ == "__main__":
    unittest.main()
