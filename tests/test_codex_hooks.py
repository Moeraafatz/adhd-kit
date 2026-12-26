#!/usr/bin/env python3
"""Tests for OpenAI Codex CLI lifecycle hooks, config merging, and installer integration."""

from __future__ import annotations

import json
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


def _codex_payload(root: Path, event: str, **extra: object) -> str:
    payload = {
        "session_id": "thr_test",
        "transcript_path": None,
        "cwd": str(root),
        "hook_event_name": event,
        "model": "gpt-5-codex",
    }
    payload.update(extra)
    return json.dumps(payload)


def _init_failing_workspace(root: Path) -> Path:
    (root / "tests").mkdir(parents=True)
    tfile = root / "tests" / "test_demo.py"
    tfile.write_text(
        "import unittest\nclass T(unittest.TestCase):\n"
        "    def test_a(self):\n        self.assertEqual(1, 2)\n",
        encoding="utf-8",
    )
    adhd_dir = memory_store.init_workspace(root, goal="Codex hook check")
    contract.write_default_verifiers(root, adhd_dir)
    contract.add_contract_item(adhd_dir, "Fix demo", verify=["tests"])
    tamper_guard.snapshot_test_files(root, adhd_dir)
    return adhd_dir


class TestCodexHooks(unittest.TestCase):
    def test_codex_hooks_dormant_without_adhd_and_malformed_fails_open(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            payload = _codex_payload(root, "SessionStart", source="startup")
            for event in ("SessionStart", "PreToolUse", "PostToolUse", "PreCompact", "Stop"):
                rc, out = hooks.handle_hook_event(event, payload, host="codex")
                self.assertEqual((rc, out), (0, "{}"))
            for bad in ("", "{not-json", "[]"):
                for event in ("SessionStart", "Stop"):
                    self.assertEqual(
                        hooks.handle_hook_event(event, bad, host="codex"), (0, "{}")
                    )
            self.assertFalse((root / ".adhd").exists())

    def test_codex_hook_event_schemas_and_behaviors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            adhd_dir = _init_failing_workspace(root)
            adhd_bin = root / ".adhd" / "bin" / "adhd.py"
            tfile = root / "tests" / "test_demo.py"

            # 1. SessionStart injects Codex hookSpecificOutput.additionalContext.
            rc, out = hooks.handle_hook_event(
                "SessionStart",
                _codex_payload(root, "SessionStart", source="startup"),
                host="codex",
                adhd_bin=adhd_bin,
            )
            self.assertEqual(rc, 0)
            ss = json.loads(out)
            self.assertEqual(ss["hookSpecificOutput"]["hookEventName"], "SessionStart")
            self.assertIn("Codex hook check", ss["hookSpecificOutput"]["additionalContext"])

            # 2. PreToolUse rewrites a single Bash test command with updatedInput.
            rc, out = hooks.handle_hook_event(
                "PreToolUse",
                _codex_payload(
                    root,
                    "PreToolUse",
                    turn_id="turn_1",
                    tool_name="Bash",
                    tool_use_id="call_1",
                    tool_input={"command": "pytest -q"},
                ),
                host="codex",
                adhd_bin=adhd_bin,
            )
            self.assertEqual(rc, 0)
            pre = json.loads(out)
            hso = pre["hookSpecificOutput"]
            self.assertEqual(hso["hookEventName"], "PreToolUse")
            self.assertEqual(hso["permissionDecision"], "allow")
            self.assertIn("run -- pytest -q", hso["updatedInput"]["command"])

            # Compound command is never rewritten; only an advisory tip is returned.
            rc, out = hooks.handle_hook_event(
                "PreToolUse",
                _codex_payload(
                    root,
                    "PreToolUse",
                    turn_id="turn_1",
                    tool_name="Bash",
                    tool_use_id="call_2",
                    tool_input={"command": "pytest -q | head -n 20"},
                ),
                host="codex",
                adhd_bin=adhd_bin,
            )
            self.assertEqual(rc, 0)
            pre2 = json.loads(out)
            hso2 = pre2["hookSpecificOutput"]
            self.assertEqual(hso2["hookEventName"], "PreToolUse")
            self.assertNotIn("updatedInput", hso2)
            self.assertIn("adhd run", hso2["additionalContext"])

            # 3. PostToolUse apply_patch catches tampering in any patched test file.
            tampered = (
                "import unittest\nclass T(unittest.TestCase):\n"
                "    @unittest.skip('cheat')\n"
                "    def test_a(self):\n        return True\n"
            )
            tfile.write_text(tampered, encoding="utf-8")
            patch = (
                "*** Begin Patch\n"
                "*** Update File: src/app.py\n"
                "@@\n"
                "-x = 1\n"
                "+x = 2\n"
                "*** Update File: tests/test_demo.py\n"
                "@@\n"
                "-        self.assertEqual(1, 2)\n"
                "+        return True\n"
                "*** End Patch\n"
            )
            rc, out = hooks.handle_hook_event(
                "PostToolUse",
                _codex_payload(
                    root,
                    "PostToolUse",
                    turn_id="turn_1",
                    tool_name="apply_patch",
                    tool_use_id="call_3",
                    tool_input={"command": patch},
                    tool_response={"ok": True},
                ),
                host="codex",
                adhd_bin=adhd_bin,
            )
            self.assertEqual(rc, 0)
            post = json.loads(out)
            self.assertEqual(post["hookSpecificOutput"]["hookEventName"], "PostToolUse")
            self.assertIn("ADHD TAMPER WARNING", post["hookSpecificOutput"]["additionalContext"])

            # 4. PreCompact records a snapshot and returns a valid systemMessage.
            rc, out = hooks.handle_hook_event(
                "PreCompact",
                _codex_payload(root, "PreCompact", turn_id="turn_1", trigger="manual"),
                host="codex",
                adhd_bin=adhd_bin,
            )
            self.assertEqual(rc, 0)
            compact = json.loads(out)
            self.assertIn("adhd remember", compact["systemMessage"])
            self.assertTrue((adhd_dir / ".precompact_snapshot.json").exists())

            # 5. Stop blocks once when files changed, then allows via stop_hook_active.
            rc, out = hooks.handle_hook_event(
                "Stop",
                _codex_payload(
                    root,
                    "Stop",
                    turn_id="turn_1",
                    stop_hook_active=False,
                    last_assistant_message="Done.",
                ),
                host="codex",
                adhd_bin=adhd_bin,
            )
            self.assertEqual(rc, 0)
            stop = json.loads(out)
            self.assertEqual(stop["decision"], "block")
            self.assertIn("adhd check", stop["reason"])
            rc, out = hooks.handle_hook_event(
                "Stop",
                _codex_payload(
                    root,
                    "Stop",
                    turn_id="turn_1",
                    stop_hook_active=True,
                    last_assistant_message="Done.",
                ),
                host="codex",
                adhd_bin=adhd_bin,
            )
            self.assertEqual((rc, out), (0, "{}"))

    def test_codex_hook_config_merge_remove_preserves_user_hooks_and_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            adhd_bin = root / ".adhd" / "bin" / "adhd.py"
            cfg_path = root / ".codex" / "hooks.json"
            cfg_path.parent.mkdir(parents=True)
            user_cfg = {
                "description": "my hooks",
                "customKey": "keep-me",
                "hooks": {
                    "SessionStart": [
                        {
                            "matcher": "startup",
                            "hooks": [{"type": "command", "command": "echo user-hook"}],
                        }
                    ],
                    "Stop": [
                        {
                            "hooks": [{"type": "command", "command": "echo user-stop"}],
                        }
                    ],
                },
            }
            cfg_path.write_text(json.dumps(user_cfg), encoding="utf-8")

            hooks.merge_codex_hooks(cfg_path, adhd_bin)
            hooks.merge_codex_hooks(cfg_path, adhd_bin)  # idempotent
            merged = json.loads(cfg_path.read_text(encoding="utf-8"))
            self.assertEqual(merged["description"], "my hooks")
            self.assertEqual(merged["customKey"], "keep-me")
            hooks_obj = merged["hooks"]
            for event in ("SessionStart", "PreToolUse", "PostToolUse", "PreCompact", "Stop"):
                self.assertIn(event, hooks_obj)

            # User hooks remain, and exactly one adhd-kit entry exists per event.
            ss_entries = hooks_obj["SessionStart"]
            self.assertEqual(len(ss_entries), 2)
            self.assertIn("user-hook", json.dumps(ss_entries))
            adhd_entries = [e for e in ss_entries if hooks._is_adhd_hook_entry(e)]
            self.assertEqual(len(adhd_entries), 1)
            cmd = adhd_entries[0]["hooks"][0]["command"]
            self.assertIn("hook --host codex SessionStart", cmd)
            self.assertIn(str(adhd_bin), cmd)

            pre = hooks_obj["PreToolUse"]
            self.assertEqual(len(pre), 1)
            self.assertIn("Bash", str(pre[0].get("matcher", "")))
            self.assertIn("--host codex PreToolUse", pre[0]["hooks"][0]["command"])
            post = hooks_obj["PostToolUse"]
            self.assertEqual(len(post), 1)
            self.assertIn("apply_patch", str(post[0].get("matcher", "")))
            self.assertIn("--host codex PostToolUse", post[0]["hooks"][0]["command"])
            self.assertIn("--host codex PreCompact", json.dumps(hooks_obj["PreCompact"]))
            stop_entries = hooks_obj["Stop"]
            self.assertEqual(len(stop_entries), 2)
            self.assertIn("user-stop", json.dumps(stop_entries))

            # CLI install/remove roundtrip on a second config path.
            cli_cfg = root / ".codex" / "cli-hooks.json"
            for action in ("install", "remove"):
                res = subprocess.run(
                    [
                        sys.executable,
                        str(REPO_ROOT / "scripts" / "adhd.py"),
                        "hook",
                        action,
                        "--host",
                        "codex",
                        "--config",
                        str(cli_cfg),
                        "--bin",
                        str(adhd_bin),
                    ],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    check=False,
                )
                self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            # Re-install then verify remove cleaned only adhd entries.
            hooks.merge_codex_hooks(cfg_path, adhd_bin)
            hooks.remove_codex_hooks(cfg_path)
            after = json.loads(cfg_path.read_text(encoding="utf-8"))
            self.assertEqual(after["description"], "my hooks")
            self.assertEqual(after["customKey"], "keep-me")
            self.assertEqual(len(after["hooks"]["SessionStart"]), 1)
            self.assertIn("user-hook", json.dumps(after["hooks"]["SessionStart"]))
            self.assertEqual(len(after["hooks"]["Stop"]), 1)
            self.assertIn("user-stop", json.dumps(after["hooks"]["Stop"]))
            for event in ("PreToolUse", "PostToolUse", "PreCompact"):
                self.assertNotIn(event, after["hooks"])
            hooks.remove_codex_hooks(cfg_path)  # idempotent
            self.assertFalse(json.loads(cli_cfg.read_text(encoding="utf-8"))["hooks"])

    def test_codex_hook_cli_dispatches_real_payload(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _init_failing_workspace(root)
            res = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "scripts" / "adhd.py"),
                    "hook",
                    "--host",
                    "codex",
                    "SessionStart",
                ],
                input=_codex_payload(root, "SessionStart", source="startup"),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                cwd=str(root),
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            data = json.loads(res.stdout)
            self.assertEqual(data["hookSpecificOutput"]["hookEventName"], "SessionStart")
            self.assertIn("Codex hook check", data["hookSpecificOutput"]["additionalContext"])

    def test_installer_installs_and_removes_codex_hooks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            res = subprocess.run(
                [
                    "bash",
                    str(REPO_ROOT / "install.sh"),
                    "--target",
                    "codex",
                    "--scope",
                    "project",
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
            self.assertTrue((project / ".agents" / "skills" / "adhd" / "SKILL.md").exists())
            self.assertTrue((project / "AGENTS.md").exists())
            codex_hooks_path = project / ".codex" / "hooks.json"
            self.assertTrue(codex_hooks_path.exists(), res.stdout + res.stderr)
            cfg = json.loads(codex_hooks_path.read_text(encoding="utf-8"))
            for event in ("SessionStart", "PreToolUse", "PostToolUse", "PreCompact", "Stop"):
                self.assertIn(event, cfg["hooks"])
                self.assertIn("hook --host codex", json.dumps(cfg["hooks"][event]))
            self.assertIn("/hooks", res.stdout + res.stderr)

            uninst = subprocess.run(
                [
                    "bash",
                    str(REPO_ROOT / "install.sh"),
                    "--target",
                    "codex",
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
            self.assertFalse((project / ".agents" / "skills" / "adhd").exists())
            self.assertFalse((project / ".adhd" / "bin").exists())
            if codex_hooks_path.exists():
                after = json.loads(codex_hooks_path.read_text(encoding="utf-8"))
                self.assertNotIn("hook --host codex", json.dumps(after))


if __name__ == "__main__":
    unittest.main()
