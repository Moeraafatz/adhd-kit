#!/usr/bin/env python3
"""Regression tests for the finishing guard, false OKs, lost errors, recall, settings and permissions."""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Dict, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import adhd  # noqa: E402
import contract  # noqa: E402
import hooks  # noqa: E402
import log_reducer  # noqa: E402
import memory_store  # noqa: E402

FAILING_TEST = "import unittest\nclass T(unittest.TestCase):\n    def test_a(self): self.assertEqual(1, 2)\n"
PASSING_TEST = FAILING_TEST.replace("1, 2", "2, 2")


def run_cli(root: Path, *args: str) -> Tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        rc = adhd.main(["--root", str(root), *args])
    return rc, out.getvalue()


def stop(root: Path, host: str = "claude", active: bool = False) -> Dict[str, object]:
    payload = {
        "cwd": str(root),
        "workspacePaths": [str(root)],
        "stop_hook_active": active,
        "continuationActive": active,
        "terminationReason": "NO_TOOL_CALL",
    }
    rc, out = hooks.handle_hook_event("Stop", json.dumps(payload), host=host)
    assert rc == 0
    return json.loads(out) if out else {}


class TestFinishingGuard(unittest.TestCase):
    def _project(self, tmp: str) -> Tuple[Path, Path, Path]:
        root = Path(tmp)
        test_file = root / "tests" / "test_a.py"
        test_file.parent.mkdir()
        test_file.write_text(FAILING_TEST, encoding="utf-8")
        adhd_dir = memory_store.init_workspace(root, goal="Guard")
        contract.write_default_verifiers(root, adhd_dir)
        contract.add_contract_item(adhd_dir, "Works", verify=["tests"])
        return root, adhd_dir, test_file

    def test_agent_cannot_finish_silently_after_a_failed_check(self) -> None:
        for host, word in (("claude", "block"), ("codex", "block"), ("antigravity", "continue")):
            with self.subTest(host=host), tempfile.TemporaryDirectory() as tmp:
                root, adhd_dir, _ = self._project(tmp)
                self.assertFalse(contract.run_check(root, adhd_dir)["ok"])
                answer = stop(root, host)
                self.assertEqual(answer.get("decision"), word)
                self.assertIn("F1", str(answer["reason"]))
                self.assertIn("failed", str(answer["reason"]))

    def test_one_failed_check_is_reported_once_and_a_new_one_again(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, adhd_dir, test_file = self._project(tmp)
            contract.run_check(root, adhd_dir)
            self.assertEqual(stop(root).get("decision"), "block")
            self.assertEqual(stop(root, active=True), {})
            # A later question in the same project is not nagged about the same result.
            self.assertEqual(stop(root), {})
            contract.run_check(root, adhd_dir)
            self.assertEqual(stop(root).get("decision"), "block")
            test_file.write_text(PASSING_TEST, encoding="utf-8")
            self.assertTrue(contract.run_check(root, adhd_dir)["ok"])
            self.assertEqual(stop(root), {})

    def test_a_failed_run_without_contract_items_is_named_tests(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, adhd_dir, _ = self._project(tmp)
            (adhd_dir / "contract.json").unlink()
            contract.run_check(root, adhd_dir)
            self.assertIn("failed (tests).", str(stop(root)["reason"]))

    def test_a_check_file_from_an_older_version_does_not_break_the_hook(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, adhd_dir, _ = self._project(tmp)
            fp = contract.compute_workspace_fingerprint(root)
            (adhd_dir / ".last_check.json").write_text(json.dumps({"fingerprint": fp}), encoding="utf-8")
            self.assertEqual(stop(root), {})


class TestNothingChecked(unittest.TestCase):
    def test_check_without_any_test_is_not_ok(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "main.swift").write_text("print(1)\n", encoding="utf-8")
            adhd_dir = memory_store.init_workspace(root, goal="No tests here")
            contract.write_default_verifiers(root, adhd_dir)
            rep = contract.run_check(root, adhd_dir)
            self.assertFalse(rep["ok"])
            self.assertTrue(rep["nothing_checked"])
            rc, out = run_cli(root, "check")
            self.assertEqual(rc, 1)
            self.assertIn("NOTHING CHECKED", out)
            self.assertIn("contract add --desc", out)
            self.assertIn("nothing was checked", str(stop(root)["reason"]))

    def test_candidates_without_any_test_are_not_ok(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, cand = Path(tmp) / "main", Path(tmp) / "cand"
            root.mkdir()
            cand.mkdir()
            adhd_dir = memory_store.init_workspace(root, goal="No tests here")
            self.assertFalse(contract.run_check(root, adhd_dir, candidates=[cand])["ok"])

    def test_promoted_rules_alone_count_as_a_check(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.py").write_text("x = 1\n", encoding="utf-8")
            adhd_dir = memory_store.init_workspace(root, goal="Rules only")
            (adhd_dir / "rules.json").write_text(
                json.dumps({"rules": [{"id": "R1", "pattern": "print\\(", "glob": "*.py", "message": "No print"}]}),
                encoding="utf-8",
            )
            rc, out = run_cli(root, "check")
            self.assertEqual(rc, 0)
            self.assertIn("no tests were run", out.lower())

    def test_a_run_of_zero_tests_does_not_pass_an_item(self) -> None:
        outputs = {
            "unittest": "\n----------\nRan 0 tests in 0.000s\n\nOK\n",
            "go filter": "ok  \texample.com/a\t0.2s [no tests to run]\n",
            "go": "?   \texample.com/a\t[no test files]\n",
            "swift": "Test Suite 'All tests' passed.\n\t Executed 0 tests, with 0 failures (0 unexpected) in 0.0 (0.0) seconds\n",
            "cargo": "running 0 tests\n\ntest result: ok. 0 passed; 0 failed; 0 ignored\n",
        }
        for name, output in outputs.items():
            with self.subTest(name=name):
                self.assertTrue(contract.ran_no_tests(output))
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    adhd_dir = memory_store.init_workspace(root, goal="Zero")
                    (adhd_dir / "verifiers.json").write_text(
                        json.dumps({"tests": {"cmd": [sys.executable, "-c", f"print({output!r})"]}}), encoding="utf-8"
                    )
                    contract.add_contract_item(adhd_dir, "Works", verify=["tests"])
                    rep = contract.run_check(root, adhd_dir)
                    self.assertFalse(rep["ok"])
                    self.assertFalse(contract.load_contract(adhd_dir)[0]["passes"])
                    self.assertIn("no tests", str(rep["items"][0]["runs"][0]["text"]).lower())

    def test_runs_with_real_tests_still_pass(self) -> None:
        for output in (
            "Ran 10 tests in 0.1s\n\nOK\n",
            "ok  \texample.com/a\t0.2s\n?   \texample.com/b\t[no test files]\n",
            "Executed 0 tests, with 0 failures\nExecuted 12 tests, with 0 failures\n",
            "Executed 0 tests, with 0 failures\nTest run with 9 tests passed after 0.1 seconds.\n",
            "running 4 tests\ntest result: ok. 4 passed\nrunning 0 tests\ntest result: ok. 0 passed\n",
            "Tests: 5 passed, 5 total\n",
            "all good\n",
        ):
            self.assertFalse(contract.ran_no_tests(output), output)

    def test_a_tests_folder_without_python_tests_is_not_a_python_project(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tests" / "AppTests").mkdir(parents=True)
            (root / "tests" / "AppTests" / "ATests.swift").write_text("import XCTest\n", encoding="utf-8")
            (root / "Package.swift").write_text("// swift-tools-version:6.0\n", encoding="utf-8")
            self.assertEqual(contract.detect_verifiers(root)["tests"]["cmd"], ["swift", "test"])


NOISE = "\n".join(f"tests/test_ok.py::test_{i} PASSED" for i in range(300)) + "\n"


class TestErrorsAreKept(unittest.TestCase):
    def test_the_line_that_says_what_went_wrong_survives_a_long_log(self) -> None:
        def traceback(last: str) -> str:
            return (
                "Traceback (most recent call last):\n"
                '  File "/w/tests/test_a.py", line 7, in test_a\n    pay()\n    ~~~^^\n'
                '  File "/w/src/pay.py", line 4, in pay\n    raise build_error(code)\n          ^^^^^^^^^^^^^^^^^\n'
                f"{last}\n\n"
            )

        cases = {
            "own python error": (traceback("shop.PaymentDeclined: card expired"), ["shop.PaymentDeclined: card expired"]),
            "json": (traceback("json.decoder.JSONDecodeError: Expecting value: line 1"), ["JSONDecodeError: Expecting value"]),
            "bare error": (traceback("shop.OutOfStock"), ["shop.OutOfStock"]),
            "two line message": (traceback("shop.Rejected: order 7\nlimit is 5 per customer"), ["shop.Rejected: order 7", "limit is 5 per customer"]),
            "chained": (
                traceback("KeyError: 'id'")
                + "During handling of the above exception, another exception occurred:\n\n"
                + traceback("shop.BadOrder: no id"),
                ["KeyError: 'id'", "shop.BadOrder: no id"],
            ),
            "indented traceback": (
                "worker log\n" + "".join("    " + l + "\n" for l in traceback("shop.Late: too slow").splitlines()),
                ["shop.Late: too slow"],
            ),
            "node assert": (
                "not ok 7 - adds prices\n  ---\n"
                "  error: |-\n    Expected values to be strictly equal:\n    \n    2 !== 3\n    \n"
                "  code: 'ERR_ASSERTION'\n  expected: 3\n  actual: 2\n",
                ["not ok 7 - adds prices", "2 !== 3", "expected: 3", "actual: 2"],
            ),
            "node": ("\nReferenceError: userName is not defined\n\nNode.js v24\n", ["ReferenceError: userName is not defined"]),
            "linker": (
                'Undefined symbols for architecture arm64:\n  "_foo", referenced from:\n      _main in a.o\n'
                "ld: symbol(s) not found for architecture arm64\nclang: error: linker command failed with exit code 1\n",
                ["Undefined symbols", '"_foo"', "clang: error: linker command failed"],
            ),
            "npm": ("npm error Missing script: \"tset\"\nnpm ERR! code ELIFECYCLE\n", ["Missing script", "ELIFECYCLE"]),
            "go panic": ("panic: runtime error: index out of range [5] with length 3\n\ngoroutine 1 [running]:\n", ["panic: runtime error: index out of range"]),
            "swift testing": ("\u2718 Test addsPrices() failed after 0.001 seconds\n", ["Test addsPrices() failed"]),
            "crash": ("Segmentation fault: 11\n", ["Segmentation fault"]),
            "git": ("fatal: not a git repository\n", ["fatal: not a git repository"]),
            "bundler": ("error during build:\nCould not resolve \"./x\" from \"src/main.js\"\n", ["error during build", "Could not resolve"]),
        }
        for name, (failure, wanted) in cases.items():
            # Noise on both sides, so nothing survives only because it is near the end.
            res = log_reducer.reduce_output(NOISE + failure + NOISE + "1 failed\n", exit_code=1, log_id="run-0001")
            for line in wanted:
                with self.subTest(name=name, line=line):
                    self.assertIn(line, str(res["text"]))
            self.assertLess(int(res["reduced_tokens"]), int(res["raw_tokens"]) * 0.2, name)
            self.assertNotIn("test_50 PASSED", str(res["text"]))

    def test_a_short_failure_is_returned_whole(self) -> None:
        raw = "step one\nsomething odd happened with the printer\nstep three\nsrc/a.py:3: ValueError\nstep five\n"
        res = log_reducer.reduce_output(raw, exit_code=1, log_id="run-0001")
        for line in raw.splitlines():
            self.assertIn(line, str(res["text"]))
        self.assertLess(int(res["reduced_tokens"]), int(res["raw_tokens"]) + 60)

    def test_the_result_is_never_longer_than_the_log(self) -> None:
        raw = "".join(
            f'Traceback (most recent call last):\n  File "/w/test_{i}.py", line 7, in test_{i}\n'
            f"    pay({i})\nshop.Declined{i}: card {i} expired\n\n"
            for i in range(200)
        )
        res = log_reducer.reduce_output(raw, exit_code=1, log_id="run-0001")
        self.assertLess(int(res["reduced_tokens"]), int(res["raw_tokens"]) + 60)
        for i in range(200):
            self.assertIn(f"shop.Declined{i}: card {i} expired", str(res["text"]))

    def test_the_end_of_a_long_failure_is_always_shown(self) -> None:
        raw = NOISE + "src/a.py:3: ValueError\n" + NOISE + "the printer is on fire\nplease call someone\n"
        text = str(log_reducer.reduce_output(raw, exit_code=1)["text"])
        self.assertIn("the printer is on fire", text)
        self.assertIn("please call someone", text)

    def test_passing_tests_are_not_shown_as_the_end(self) -> None:
        for passing in ("ok {} - case {}", "test_{} (m.T.test_{}) ... ok", "test case_{} ... ok"):
            raw = "src/a.py:3: ValueError\n" + "".join(passing.format(i, i) + "\n" for i in range(200, 500))
            text = str(log_reducer.reduce_output(raw, exit_code=1)["text"])
            self.assertIn("src/a.py:3: ValueError", text)
            self.assertNotIn("499", text)


class TestRecall(unittest.TestCase):
    ITEMS = (
        ("PAY", "Refunds must never run twice for the same order"),
        ("UI", "Buttons use a corner radius of 12"),
        ("AR", "اللغة الافتراضية للتطبيق هي العربية"),
        ("CAR", "العربيات الجديدة لازم تظهر في أول الصفحة"),
        ("FR", "Le café ferme à 18h"),
        ("KEY", "Login tokens expire after 15 minutes"),
    )

    def _memory(self, tmp: str) -> Tuple[Path, Path]:
        root = Path(tmp)
        adhd_dir = memory_store.init_workspace(root, goal="Recall")
        for item_id, text in self.ITEMS:
            memory_store.append_item(adhd_dir, "decision", text, item_id=item_id)
        return root, adhd_dir

    def test_arabic_accents_and_word_endings_are_found(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            _, adhd_dir = self._memory(tmp)
            for query, wanted in (
                ("اللغة العربية", "AR"),
                ("لغة التطبيق", "AR"),
                ("اللُّغَة", "AR"),
                ("الصفحه الاولى", "CAR"),
                ("café", "FR"),
                ("double refund", "PAY"),
                ("rounded corners button", "UI"),
                ("token expired", "KEY"),
            ):
                with self.subTest(query=query):
                    hits = memory_store.recall_bm25(adhd_dir, query, limit=3)
                    self.assertTrue(hits, "nothing found")
                    self.assertEqual(hits[0]["id"], wanted)

    def test_words_that_only_look_alike_stay_apart(self) -> None:
        tokens = memory_store._tokenize
        for a, b in (("class", "clas"), ("status", "statu"), ("bus", "bu"), ("sing", "s"), ("red", "r"), ("mtime_ns", "mtime_n")):
            self.assertNotEqual(tokens(a), tokens(b))
        self.assertEqual(tokens("caches"), tokens("caching"))
        self.assertEqual(tokens("stopped"), tokens("stops"))
        self.assertEqual(tokens("policies"), tokens("policy"))
        self.assertEqual(tokens("apis"), tokens("api"))

    def test_without_a_match_the_other_items_are_listed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, adhd_dir = self._memory(tmp)
            memory_store.append_item(adhd_dir, "decision", "Sessions last a day", item_id="OLD")
            memory_store.append_item(adhd_dir, "decision", "Nobody stays signed in", item_id="NEW", supersedes="OLD")
            rc, out = run_cli(root, "recall", "zzz")
            self.assertEqual(rc, 0)
            self.assertIn("Login tokens expire after 15 minutes", out)
            self.assertIn("no keyword match", out.lower())
            self.assertNotIn("Sessions last a day", out)
            # A tag narrows the list too, and the limit holds.
            _, tagged = run_cli(root, "recall", "zzz", "--tag", "none-has-this")
            self.assertNotIn("Login tokens", tagged)
            _, short = run_cli(root, "recall", "refund", "--limit", "3")
            self.assertEqual(sum(l.startswith("[") for l in short.splitlines()), 3)


class TestSettingsAreNeverLost(unittest.TestCase):
    BROKEN = (
        '{\n  // my rules\n  "permissions": {"deny": ["Bash(rm:*)"]}\n}\n',
        '{"model": "opus",}',
        '["not", "an", "object"]',
        '{"hooks": ["not an object"], "model": "opus"}',
        '{"hooks": {"Stop": "not a list"}, "model": "opus"}',
    )

    def test_a_settings_file_we_cannot_read_is_left_alone(self) -> None:
        for host, install, remove in (
            ("claude", hooks.merge_claude_hooks, hooks.remove_claude_hooks),
            ("codex", hooks.merge_codex_hooks, hooks.remove_codex_hooks),
            ("antigravity", hooks.merge_antigravity_hooks, hooks.remove_antigravity_hooks),
        ):
            for broken in self.BROKEN:
                if host == "antigravity" and "hooks" in broken:
                    continue  # Antigravity keeps its entries at the top level.
                with self.subTest(host=host, broken=broken), tempfile.TemporaryDirectory() as tmp:
                    cfg = Path(tmp) / "settings.json"
                    cfg.write_bytes(broken.encode("utf-8"))
                    with self.assertRaises(hooks.ConfigError):
                        install(cfg, Path("/x/adhd.py"))
                    with self.assertRaises(hooks.ConfigError):
                        remove(cfg)
                    self.assertEqual(cfg.read_bytes(), broken.encode("utf-8"))
                    out = io.StringIO()
                    with contextlib.redirect_stderr(out):
                        rc = adhd.main(["hook", "install", "--host", host, "--config", str(cfg)])
                    self.assertEqual(rc, 1)
                    self.assertIn("left unchanged", out.getvalue())
                    self.assertIn(str(cfg), out.getvalue())

    def test_empty_and_bom_files_still_install(self) -> None:
        for raw, kept in ((b"", None), (b"  \n", None), (b'\xef\xbb\xbf{"model": "opus"}', "opus"), (b'{"model": "opus", "hooks": null}', "opus")):
            with self.subTest(raw=raw), tempfile.TemporaryDirectory() as tmp:
                cfg = Path(tmp) / "settings.json"
                cfg.write_bytes(raw)
                hooks.merge_claude_hooks(cfg, Path("/x/adhd.py"))
                data = json.loads(cfg.read_text(encoding="utf-8"))
                self.assertEqual(data.get("model"), kept)
                self.assertIn("Stop", data["hooks"])

    def test_installer_stops_and_says_so(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project, home = Path(tmp) / "app", Path(tmp) / "home"
            (project / ".claude").mkdir(parents=True)
            home.mkdir()
            cfg = project / ".claude" / "settings.json"
            cfg.write_text(self.BROKEN[0], encoding="utf-8")
            proc = subprocess.run(
                ["bash", str(REPO_ROOT / "install.sh"), "--target", "claude", "--scope", "project", "--dir", str(project)],
                env={**os.environ, "HOME": str(home)},
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                check=False,
            )
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("left unchanged", proc.stdout)
            self.assertNotIn("Done!", proc.stdout)
            self.assertEqual(cfg.read_text(encoding="utf-8"), self.BROKEN[0])


class TestPermissionPromptStays(unittest.TestCase):
    def _pre(self, host: str, mode: Optional[str] = None) -> Dict[str, object]:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            memory_store.init_workspace(root, goal="Permissions")
            payload: Dict[str, object] = {"cwd": str(root)}
            if host == "antigravity":
                payload["toolCall"] = {"name": "run_command", "args": {"CommandLine": "npm run build"}}
            else:
                payload["tool_name"] = "Bash"
                payload["tool_input"] = {"command": "npm run build", "timeout": 600000, "description": "Build"}
            if mode:
                payload["permission_mode"] = mode
            _, out = hooks.handle_hook_event("PreToolUse", json.dumps(payload), host=host)
            return json.loads(out)

    def test_claude_code_still_asks_the_user(self) -> None:
        for mode in (None, "default", "acceptEdits", "plan", "bypassPermissions"):
            with self.subTest(mode=mode):
                answer = self._pre("claude", mode)["hookSpecificOutput"]
                self.assertNotIn("permissionDecision", answer)
                self.assertIn("run -- npm run build", answer["updatedInput"]["command"])
                # The answer replaces the whole input, so the other fields must come along.
                self.assertEqual(answer["updatedInput"]["timeout"], 600000)
                self.assertEqual(answer["updatedInput"]["description"], "Build")

    def test_modes_that_refuse_changed_commands_get_a_tip_instead(self) -> None:
        for mode in ("auto", "dontAsk"):
            with self.subTest(mode=mode):
                answer = self._pre("claude", mode)["hookSpecificOutput"]
                self.assertNotIn("updatedInput", answer)
                self.assertNotIn("permissionDecision", answer)
                self.assertIn("adhd", answer["additionalContext"])

    def test_antigravity_asks(self) -> None:
        answer = self._pre("antigravity")
        self.assertEqual(answer["decision"], "ask")
        self.assertIn("run -- npm run build", answer["overwrite"]["CommandLine"])


if __name__ == "__main__":
    unittest.main()
