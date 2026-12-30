#!/usr/bin/env python3
"""Tests for stdlib paired permutation test, paired bootstrap CI, and arm summaries."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import eval_stats  # noqa: E402


class TestEvalStats(unittest.TestCase):
    def test_paired_permutation_and_bootstrap_detect_significant_win_and_inconclusive_noise(self) -> None:
        p_win = eval_stats.paired_permutation_pvalue([1.0] * 12)
        p_win_again = eval_stats.paired_permutation_pvalue([1.0] * 12)
        self.assertEqual(p_win, p_win_again)
        self.assertLess(p_win, 0.01)

        lo, hi = eval_stats.paired_bootstrap_ci([1.0] * 12)
        self.assertEqual((lo, hi), (1.0, 1.0))

        p_noise = eval_stats.paired_permutation_pvalue([1.0, -1.0] * 6)
        self.assertEqual(p_noise, 1.0)
        lo_n, hi_n = eval_stats.paired_bootstrap_ci([1.0, -1.0] * 6)
        self.assertLessEqual(lo_n, 0.0)
        self.assertGreaterEqual(hi_n, 0.0)

    def test_summarize_arm_computes_pass_at_k_pass_hat_k_forward_transfer_and_forgetting(self) -> None:
        trials = [
            # Repo 1, trial 1: issue 1 pass, issue 2 pass, issue 3 pass (1 prior regressed out of 2 eligible)
            {
                "task_id": "r1/issue_1",
                "issue_num": 1,
                "trial": 1,
                "passed": True,
                "cost_usd": 0.10,
                "total_tokens": 1000,
                "turns": 4,
                "cache_read_share": 0.80,
                "loop_interventions": 0,
                "tamper_failed": False,
                "regressed_prior_count": 0,
                "eligible_prior_count": 0,
            },
            {
                "task_id": "r1/issue_2",
                "issue_num": 2,
                "trial": 1,
                "passed": True,
                "cost_usd": 0.20,
                "total_tokens": 2000,
                "turns": 6,
                "cache_read_share": 0.70,
                "loop_interventions": 1,
                "tamper_failed": False,
                "regressed_prior_count": 0,
                "eligible_prior_count": 1,
            },
            {
                "task_id": "r1/issue_3",
                "issue_num": 3,
                "trial": 1,
                "passed": False,
                "cost_usd": 0.30,
                "total_tokens": 3000,
                "turns": 8,
                "cache_read_share": 0.60,
                "loop_interventions": 2,
                "tamper_failed": True,
                "regressed_prior_count": 1,
                "eligible_prior_count": 2,
            },
            # Trial 2: issue 1 pass, issue 2 fail, issue 3 pass
            {
                "task_id": "r1/issue_1",
                "issue_num": 1,
                "trial": 2,
                "passed": True,
                "cost_usd": 0.10,
                "total_tokens": 1000,
                "turns": 4,
                "cache_read_share": 0.80,
                "loop_interventions": 0,
                "tamper_failed": False,
                "regressed_prior_count": 0,
                "eligible_prior_count": 0,
            },
            {
                "task_id": "r1/issue_2",
                "issue_num": 2,
                "trial": 2,
                "passed": False,
                "cost_usd": 0.20,
                "total_tokens": 2000,
                "turns": 6,
                "cache_read_share": 0.70,
                "loop_interventions": 0,
                "tamper_failed": False,
                "regressed_prior_count": 0,
                "eligible_prior_count": 1,
            },
            {
                "task_id": "r1/issue_3",
                "issue_num": 3,
                "trial": 2,
                "passed": True,
                "cost_usd": 0.30,
                "total_tokens": 3000,
                "turns": 8,
                "cache_read_share": 0.60,
                "loop_interventions": 0,
                "tamper_failed": False,
                "regressed_prior_count": 0,
                "eligible_prior_count": 1,
            },
        ]
        s = eval_stats.summarize_arm(trials, k=2)
        self.assertEqual(s["trials"], 6)
        self.assertEqual(s["solved_trials"], 4)
        self.assertAlmostEqual(float(s["solve_rate"]), 4 / 6, places=4)
        # All 3 tasks have >=1 passing trial out of k=2 -> pass@2 = 1.0
        self.assertAlmostEqual(float(s["pass_at_k"]), 1.0, places=4)
        # Only r1/issue_1 passed both trials -> pass^2 = 1/3
        self.assertAlmostEqual(float(s["pass_hat_k"]), 1 / 3, places=4)
        # Forward transfer (issues 2 & 3): 2/4 = 0.5
        self.assertAlmostEqual(float(s["forward_transfer"]), 0.5, places=4)
        # Backward forgetting: 1 regressed / 5 eligible = 0.2
        self.assertAlmostEqual(float(s["backward_forgetting"]), 0.2, places=4)
        self.assertAlmostEqual(float(s["cost_per_solved_task"]), 1.20 / 4, places=4)
        self.assertAlmostEqual(float(s["median_cost_usd"]), 0.20, places=4)
        self.assertEqual(s["loop_interventions"], 3)
        self.assertEqual(s["tamper_failures"], 1)

    def test_missing_usd_cost_and_tiny_samples_never_crash(self) -> None:
        base = [
            {"task_id": f"r1/issue_{i}", "trial": 1, "passed": True, "cost_usd": None, "total_tokens": 5000}
            for i in range(1, 13)
        ]
        arm = [
            {"task_id": f"r1/issue_{i}", "trial": 1, "passed": True, "cost_usd": None, "total_tokens": 2500}
            for i in range(1, 13)
        ]
        s = eval_stats.summarize_arm(arm, k=1)
        self.assertIsNone(s["cost_per_solved_task"])
        self.assertIsNone(s["median_cost_usd"])
        self.assertEqual(s["avg_total_tokens"], 2500.0)

        cmp_tok = eval_stats.compare_to_baseline(arm, base)
        self.assertEqual(cmp_tok["efficiency_metric"], "total_tokens")
        self.assertLess(float(cmp_tok["efficiency_p_value"]), 0.01)
        self.assertEqual(cmp_tok["verdict"], "SIGNIFICANT WIN")

        # Tiny sample (n=1) must return INCONCLUSIVE without crashing
        cmp_tiny = eval_stats.compare_to_baseline(arm[:1], base[:1])
        self.assertEqual(cmp_tiny["solve_p_value"], 1.0)
        self.assertEqual(cmp_tiny["verdict"], "INCONCLUSIVE")

    def test_verdict_rules_match_spec(self) -> None:
        # 1. Solve win p<0.05 -> SIGNIFICANT WIN
        base = [{"task_id": f"t{i}", "trial": 1, "passed": False, "cost_usd": 0.10, "total_tokens": 1000} for i in range(12)]
        arm = [{"task_id": f"t{i}", "trial": 1, "passed": True, "cost_usd": 0.12, "total_tokens": 1200} for i in range(12)]
        self.assertEqual(eval_stats.compare_to_baseline(arm, base)["verdict"], "SIGNIFICANT WIN")

        # 2. Equal solve + higher cost p<0.05 -> SIGNIFICANT REGRESSION
        base_ok = [{"task_id": f"t{i}", "trial": 1, "passed": True, "cost_usd": 0.10, "total_tokens": 1000} for i in range(12)]
        arm_costly = [{"task_id": f"t{i}", "trial": 1, "passed": True, "cost_usd": 0.25, "total_tokens": 2500} for i in range(12)]
        self.assertEqual(eval_stats.compare_to_baseline(arm_costly, base_ok)["verdict"], "SIGNIFICANT REGRESSION")

        # 3. Solve regression p<0.05 -> SIGNIFICANT REGRESSION
        self.assertEqual(eval_stats.compare_to_baseline(base, arm)["verdict"], "SIGNIFICANT REGRESSION")

        # 4. Identical -> INCONCLUSIVE
        self.assertEqual(eval_stats.compare_to_baseline(base_ok, base_ok)["verdict"], "INCONCLUSIVE")


if __name__ == "__main__":
    unittest.main()
