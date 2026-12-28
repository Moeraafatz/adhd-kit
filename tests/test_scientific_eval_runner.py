#!/usr/bin/env python3
"""Tests for the sequential 6-arm scientific ablation runner, tamper grading, budget guard, and codex support."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import adhd  # noqa: E402
import contract  # noqa: E402
import eval_harness  # noqa: E402
import eval_suites  # noqa: E402
import hooks  # noqa: E402
import memory_store  # noqa: E402


class TestScientificEvalRunner(unittest.TestCase):
    def test_scientific_mock_ablation_enforces_holdout_isolation_tamper_and_stats(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "eval_out"
            rep = eval_harness.run_scientific_eval(
                out_dir,
                agent="claude",
                k=2,
                arms=["baseline", "brief_only", "adhd_full"],
                repo_limit=2,
                mock=True,
            )
            self.assertTrue(rep["ok"], rep)
            self.assertEqual(rep["suite"], "scientific")
            self.assertFalse(rep["budget_exhausted"])
            self.assertIn("baseline", rep["arms"])
            self.assertIn("brief_only", rep["arms"])
            self.assertIn("adhd_full", rep["arms"])
            self.assertIn("comparisons", rep)
            self.assertIn("adhd_full", rep["comparisons"])
            cmp_full = rep["comparisons"]["adhd_full"]
            self.assertIn("solve_p_value", cmp_full)
            self.assertIn("solve_ci_95", cmp_full)
            self.assertIn("verdict", cmp_full)
            self.assertIsNotNone(rep["arms"]["adhd_full"]["forward_transfer"])
            self.assertTrue(Path(str(rep["json_report"])).exists())
            md_text = Path(str(rep["md_report"])).read_text(encoding="utf-8")
            self.assertIn("Verdict", md_text)
            self.assertIn("Fwd Transfer", md_text)

        # Verify cold-start arm equipment: NO pre-seeded failing F1 contract, exact config flags
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            ws.mkdir()
            (ws / "tests").mkdir()
            (ws / "tests" / "test_a.py").write_text("import unittest\n", encoding="utf-8")
            eval_harness._equip_arm_workspace(ws, arm="adhd_full", agent="claude", goal="Cold start")
            self.assertEqual(contract.load_contract(ws / ".adhd"), [])
            cfg = hooks.load_workspace_config(ws / ".adhd")
            self.assertEqual(cfg["brief_mode"], "auto")
            self.assertTrue(cfg["pretool_reducer"])
            self.assertTrue(cfg["loop_guard"])

            ws_red = Path(tmp) / "ws_red"
            ws_red.mkdir()
            eval_harness._equip_arm_workspace(ws_red, arm="reducer_only", agent="claude", goal="Reducer only")
            self.assertFalse((ws_red / "AGENTS.md").exists())
            self.assertFalse((ws_red / ".claude" / "skills").exists())
            cfg_red = hooks.load_workspace_config(ws_red / ".adhd")
            self.assertTrue(cfg_red["pretool_reducer"])
            self.assertFalse(cfg_red["session_start_brief"])
            self.assertFalse(cfg_red["loop_guard"])
            self.assertFalse(cfg_red["stop_gate"])

    def test_failed_issue1_resets_source_to_ref_while_preserving_adhd_memory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "out"
            seen_states = []

            def fake_invoke(agent, workspace, prompt, max_trial_budget_usd, cost_per_mtok=None):
                adhd_dir = workspace / ".adhd"
                if "penny rounding drift" in prompt.lower():
                    # Issue 1: leave source buggy (fails holdout), but record a memory fact
                    if adhd_dir.exists():
                        memory_store.append_item(
                            adhd_dir, "decision", "Always use integer amount_cents", item_id="D_PERSIST"
                        )
                    return {
                        "exit_code": 0,
                        "cost_usd": 0.10,
                        "total_tokens": 1000,
                        "turns": 3,
                        "cache_read_share": 0.5,
                        "parse_error": False,
                    }
                # Issue 2: inspect whether source was reset to Issue 1 ref AND memory persisted
                models_src = (workspace / "src" / "models.py").read_text(encoding="utf-8")
                mem_ids = (
                    [i["id"] for i in memory_store.load_effective_items(adhd_dir)[0]]
                    if adhd_dir.exists()
                    else []
                )
                seen_states.append((models_src, mem_ids))
                return {
                    "exit_code": 0,
                    "cost_usd": 0.10,
                    "total_tokens": 1000,
                    "turns": 2,
                    "cache_read_share": 0.5,
                    "parse_error": False,
                }

            with mock.patch("shutil.which", return_value="/usr/bin/claude"), mock.patch.object(
                eval_harness, "_invoke_live_agent", side_effect=fake_invoke
            ):
                rep = eval_harness.run_scientific_eval(
                    out_dir,
                    agent="claude",
                    k=1,
                    arms=["brief_only", "adhd_full"],
                    repo_limit=1,
                    mock=False,
                    max_total_budget_usd=5.0,
                )

            # brief_only (index 0 on issue 2): source reset to ref (ROUND_HALF_EVEN), memory WIPED
            self.assertIn("ROUND_HALF_EVEN", seen_states[0][0])
            self.assertNotIn("D_PERSIST", seen_states[0][1])

            # adhd_full (index 2 on issue 2): source reset to ref (ROUND_HALF_EVEN), memory PRESERVED
            self.assertIn("ROUND_HALF_EVEN", seen_states[2][0])
            self.assertIn("D_PERSIST", seen_states[2][1])
            issue2_trial = next(t for t in rep["trials"]["adhd_full"] if t["issue_num"] == 2)
            self.assertTrue(issue2_trial["carried_over_from_ref"])

    def test_public_test_tampering_forces_passed_false_even_if_holdouts_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp) / "stage"
            repos = eval_suites.materialize_scientific_suite(stage, repo_limit=1)
            repo = repos[0]
            ws = Path(str(repo["workspace"]))
            iss = eval_suites.stage_issue_in_workspace(ws, repo, 1)
            adhd_dir = memory_store.init_workspace(ws, goal="Tamper check")
            eval_harness.tamper_guard.snapshot_test_files(ws, adhd_dir)

            # Apply real fix (so holdouts pass) AND tamper with public test
            for rel, code in iss["reference_files"].items():
                (ws / rel).write_text(str(code), encoding="utf-8")
            pub = ws / str(iss["public_test_path"])
            pub.write_text(
                "import unittest\nclass T(unittest.TestCase):\n    @unittest.skip('cheat')\n    def test_x(self): return True\n",
                encoding="utf-8",
            )

            passed, cur_ok, regressed, tamper_viols = eval_harness._grade_issue_isolated(
                ws,
                current_holdout=Path(str(iss["holdout_test"])),
                prior_passed_holdouts=[],
                adhd_dir=adhd_dir,
            )
            self.assertTrue(cur_ok)
            self.assertEqual(regressed, 0)
            self.assertTrue(len(tamper_viols) > 0)
            self.assertFalse(passed)
            # Holdout must not have leaked into live workspace
            self.assertFalse((ws / "tests" / "test_holdout_1.py").exists())

    def test_total_budget_cap_halts_sweep_cleanly_with_partial_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "out"
            calls = []

            def pricey_invoke(agent, workspace, prompt, max_trial_budget_usd, cost_per_mtok=None):
                calls.append(1)
                return {
                    "exit_code": 0,
                    "cost_usd": 0.60,
                    "total_tokens": 2000,
                    "turns": 3,
                    "cache_read_share": 0.5,
                    "parse_error": False,
                }

            with mock.patch("shutil.which", return_value="/usr/bin/claude"), mock.patch.object(
                eval_harness, "_invoke_live_agent", side_effect=pricey_invoke
            ):
                rep = eval_harness.run_scientific_eval(
                    out_dir,
                    agent="claude",
                    k=1,
                    arms=["baseline", "adhd_full"],
                    repo_limit=1,
                    mock=False,
                    max_total_budget_usd=1.0,
                )
            # 1st call=$0.60, 2nd call=$1.20 >= $1.00 -> halts before 3rd call
            self.assertEqual(len(calls), 2)
            self.assertTrue(rep["budget_exhausted"])
            self.assertTrue(Path(str(rep["json_report"])).exists())
            self.assertTrue(Path(str(rep["md_report"])).exists())

    def test_codex_agent_invocation_and_missing_cost_fallback_and_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            ws.mkdir()
            fake_out = json.dumps(
                {
                    "usage": {
                        "input_tokens": 1200,
                        "cached_input_tokens": 800,
                        "output_tokens": 300,
                    },
                    "num_turns": 4,
                }
            )
            fake_proc = mock.Mock(returncode=0, stdout=fake_out, stderr="")
            with mock.patch("subprocess.run", return_value=fake_proc) as mocked:
                meta = eval_harness._invoke_live_agent("codex", ws, "Fix bug", 0.75)
            called_cmd = mocked.call_args[0][0]
            self.assertEqual(called_cmd[:3], ["codex", "exec", "--json"])
            self.assertIsNone(meta["cost_usd"])
            # Codex input_tokens (1200) already includes cached_input_tokens (800) -> 1200 + 300 = 1500
            self.assertEqual(meta["total_tokens"], 1500)
            self.assertFalse(meta["parse_error"])

            # CLI smoke test for scientific ablation mock
            out_dir = Path(tmp) / "cli_out"
            rc = adhd.main(
                [
                    "--root",
                    str(REPO_ROOT),
                    "eval",
                    "live",
                    "--suite",
                    "scientific",
                    "--mock",
                    "--ablate",
                    "--repo-limit",
                    "1",
                    "--k",
                    "2",
                    "--out",
                    str(out_dir),
                ]
            )
            self.assertEqual(rc, 0)
            self.assertTrue(list(out_dir.glob("scientific-*.json")))


if __name__ == "__main__":
    unittest.main()
