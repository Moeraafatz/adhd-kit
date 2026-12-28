#!/usr/bin/env python3
"""Pure-stdlib paired statistical analysis for ADHD-kit scientific evaluations.

Implements exact/Monte-Carlo paired sign-flip permutation tests, paired bootstrap
confidence intervals, continual-learning summaries (`pass@k`, `pass^k`, forward
transfer, backward forgetting), and significance verdict assignment.
Stdlib-only (Python 3.9+).
"""

from __future__ import annotations

import math
import random
import statistics
from typing import Dict, List, Optional, Sequence, Tuple


def paired_permutation_pvalue(
    diffs: Sequence[float],
    n_perm: int = 10000,
    seed: int = 42,
) -> float:
    """Two-sided paired sign-flip permutation p-value over `diffs`."""
    vals = [float(x) for x in diffs]
    if len(vals) < 2:
        return 1.0
    nonzero = [x for x in vals if abs(x) > 1e-12]
    if not nonzero:
        return 1.0

    obs = abs(sum(nonzero))
    m = len(nonzero)
    if m <= 14:
        total = 1 << m
        ge = 0
        for mask in range(total):
            s = 0.0
            for idx, v in enumerate(nonzero):
                s += v if (mask & (1 << idx)) else -v
            if abs(s) >= obs - 1e-12:
                ge += 1
        return round(ge / total, 6)

    rng = random.Random(seed)
    ge = 0
    for _ in range(n_perm):
        s = sum(v if rng.getrandbits(1) else -v for v in nonzero)
        if abs(s) >= obs - 1e-12:
            ge += 1
    return round((ge + 1) / (n_perm + 1), 6)


def paired_bootstrap_ci(
    diffs: Sequence[float],
    n_boot: int = 5000,
    alpha: float = 0.05,
    seed: int = 42,
) -> Tuple[float, float]:
    """Paired percentile bootstrap CI `(low, high)` for the mean of `diffs`."""
    vals = [float(x) for x in diffs]
    n = len(vals)
    if n == 0:
        return (0.0, 0.0)
    if n == 1:
        v = round(vals[0], 6)
        return (v, v)

    rng = random.Random(seed)
    means: List[float] = []
    for _ in range(n_boot):
        total = 0.0
        for _ in range(n):
            total += vals[rng.randrange(n)]
        means.append(total / n)
    means.sort()
    lo_idx = max(0, min(n_boot - 1, int(math.floor((alpha / 2.0) * n_boot))))
    hi_idx = max(0, min(n_boot - 1, int(math.ceil((1.0 - alpha / 2.0) * n_boot)) - 1))
    return (round(means[lo_idx], 6), round(means[hi_idx], 6))


def summarize_arm(trials: Sequence[Dict[str, object]], k: int) -> Dict[str, object]:
    """Compute solve rate, pass@k, pass^k, forward transfer, forgetting, and cost/token metrics."""
    by_task: Dict[str, List[bool]] = {}
    usd_costs: List[float] = []
    total_tokens_list: List[float] = []
    total_turns = 0.0
    cache_shares: List[float] = []
    loop_interventions = 0
    tamper_failures = 0
    parse_errors = 0
    fwd_total = 0
    fwd_solved = 0
    regressed_prior = 0
    eligible_prior = 0

    for t in trials:
        passed = bool(t.get("passed"))
        by_task.setdefault(str(t.get("task_id", "")), []).append(passed)
        c = t.get("cost_usd")
        if isinstance(c, (int, float)) and not isinstance(c, bool):
            usd_costs.append(float(c))
        tok = t.get("total_tokens")
        if isinstance(tok, (int, float)) and not isinstance(tok, bool):
            total_tokens_list.append(float(tok))
        total_turns += float(t.get("turns", 0) or 0)
        cache_shares.append(float(t.get("cache_read_share", 0.0) or 0.0))
        loop_interventions += int(t.get("loop_interventions", 0) or 0)
        if bool(t.get("tamper_failed")):
            tamper_failures += 1
        if bool(t.get("parse_error")):
            parse_errors += 1

        issue_num = int(t.get("issue_num", 1) or 1)
        if issue_num >= 2:
            fwd_total += 1
            if passed:
                fwd_solved += 1
        regressed_prior += int(t.get("regressed_prior_count", 0) or 0)
        eligible_prior += int(t.get("eligible_prior_count", 0) or 0)

    n = len(trials)
    solved_trials = sum(1 for t in trials if bool(t.get("passed")))
    solve_rate = (solved_trials / n) if n > 0 else 0.0
    n_tasks = len(by_task)
    pass_at_k = (
        sum(1 for outs in by_task.values() if any(outs[:k])) / n_tasks if n_tasks else 0.0
    )
    pass_hat_k = (
        sum(1 for outs in by_task.values() if len(outs) >= k and all(outs[:k])) / n_tasks
        if n_tasks
        else 0.0
    )
    forward_transfer = (fwd_solved / fwd_total) if fwd_total > 0 else None
    backward_forgetting = (regressed_prior / eligible_prior) if eligible_prior > 0 else 0.0

    all_have_usd = n > 0 and len(usd_costs) == n
    total_cost_usd = sum(usd_costs) if all_have_usd else None
    cost_per_solved = (
        (total_cost_usd / solved_trials)
        if (total_cost_usd is not None and solved_trials > 0)
        else None
    )
    median_cost_usd = statistics.median(usd_costs) if all_have_usd else None
    avg_total_tokens = (
        sum(total_tokens_list) / len(total_tokens_list) if total_tokens_list else None
    )

    return {
        "trials": n,
        "solved_trials": solved_trials,
        "solve_rate": round(solve_rate, 4),
        "pass_at_k": round(pass_at_k, 4),
        "pass_hat_k": round(pass_hat_k, 4),
        "forward_transfer": round(forward_transfer, 4) if forward_transfer is not None else None,
        "backward_forgetting": round(backward_forgetting, 4),
        "total_cost_usd": round(total_cost_usd, 6) if total_cost_usd is not None else None,
        "cost_per_solved_task": round(cost_per_solved, 6) if cost_per_solved is not None else None,
        "median_cost_usd": round(median_cost_usd, 6) if median_cost_usd is not None else None,
        "avg_total_tokens": round(avg_total_tokens, 2) if avg_total_tokens is not None else None,
        "avg_turns": round(total_turns / max(1, n), 2),
        "avg_cache_read_share": round(sum(cache_shares) / max(1, n), 4),
        "loop_interventions": loop_interventions,
        "tamper_failures": tamper_failures,
        "parse_errors": parse_errors,
    }


def _pair_key(trial: Dict[str, object]) -> Tuple[str, int]:
    return (str(trial.get("task_id", "")), int(trial.get("trial", 0) or 0))


def compare_to_baseline(
    arm_trials: Sequence[Dict[str, object]],
    base_trials: Sequence[Dict[str, object]],
    *,
    n_perm: int = 10000,
    n_boot: int = 5000,
    alpha: float = 0.05,
    seed: int = 42,
) -> Dict[str, object]:
    """Compute paired deltas, permutation p-values, 95% bootstrap CIs, and verdict vs baseline."""
    base_map = {_pair_key(t): t for t in base_trials}
    arm_map = {_pair_key(t): t for t in arm_trials}
    shared_keys = sorted(set(base_map.keys()) & set(arm_map.keys()))

    if not shared_keys:
        return {
            "pairs": 0,
            "delta_solve_rate": 0.0,
            "solve_p_value": 1.0,
            "solve_ci_95": [0.0, 0.0],
            "efficiency_metric": "none",
            "delta_efficiency": None,
            "efficiency_p_value": 1.0,
            "efficiency_ci_95": None,
            "verdict": "INCONCLUSIVE",
        }

    solve_diffs = [
        (1.0 if bool(arm_map[k].get("passed")) else 0.0)
        - (1.0 if bool(base_map[k].get("passed")) else 0.0)
        for k in shared_keys
    ]
    delta_solve = sum(solve_diffs) / len(solve_diffs)
    solve_p = paired_permutation_pvalue(solve_diffs, n_perm=n_perm, seed=seed)
    solve_ci = paired_bootstrap_ci(solve_diffs, n_boot=n_boot, alpha=alpha, seed=seed)

    # Prefer USD cost if every paired trial provides numeric cost_usd; otherwise fall back to total_tokens
    usd_pairs = [
        (arm_map[k].get("cost_usd"), base_map[k].get("cost_usd"))
        for k in shared_keys
        if isinstance(arm_map[k].get("cost_usd"), (int, float))
        and not isinstance(arm_map[k].get("cost_usd"), bool)
        and isinstance(base_map[k].get("cost_usd"), (int, float))
        and not isinstance(base_map[k].get("cost_usd"), bool)
    ]
    tok_pairs = [
        (arm_map[k].get("total_tokens"), base_map[k].get("total_tokens"))
        for k in shared_keys
        if isinstance(arm_map[k].get("total_tokens"), (int, float))
        and not isinstance(arm_map[k].get("total_tokens"), bool)
        and isinstance(base_map[k].get("total_tokens"), (int, float))
        and not isinstance(base_map[k].get("total_tokens"), bool)
    ]

    if len(usd_pairs) == len(shared_keys):
        eff_metric = "cost_usd"
        eff_diffs = [float(a) - float(b) for a, b in usd_pairs]
    elif len(tok_pairs) == len(shared_keys):
        eff_metric = "total_tokens"
        eff_diffs = [float(a) - float(b) for a, b in tok_pairs]
    else:
        eff_metric = "none"
        eff_diffs = []

    if eff_diffs:
        delta_eff: Optional[float] = sum(eff_diffs) / len(eff_diffs)
        eff_p = paired_permutation_pvalue(eff_diffs, n_perm=n_perm, seed=seed)
        eff_ci: Optional[List[float]] = list(
            paired_bootstrap_ci(eff_diffs, n_boot=n_boot, alpha=alpha, seed=seed)
        )
    else:
        delta_eff = None
        eff_p = 1.0
        eff_ci = None

    verdict = "INCONCLUSIVE"
    if len(shared_keys) >= 2:
        if solve_p < alpha and delta_solve > 0:
            verdict = "SIGNIFICANT WIN"
        elif solve_p < alpha and delta_solve < 0:
            verdict = "SIGNIFICANT REGRESSION"
        elif delta_eff is not None and eff_p < alpha:
            if delta_eff < 0 and delta_solve >= 0:
                verdict = "SIGNIFICANT WIN"
            elif delta_eff > 0 and delta_solve <= 0:
                verdict = "SIGNIFICANT REGRESSION"

    return {
        "pairs": len(shared_keys),
        "delta_solve_rate": round(delta_solve, 4),
        "solve_p_value": solve_p,
        "solve_ci_95": list(solve_ci),
        "efficiency_metric": eff_metric,
        "delta_efficiency": round(delta_eff, 6) if delta_eff is not None else None,
        "efficiency_p_value": eff_p,
        "efficiency_ci_95": eff_ci,
        "verdict": verdict,
    }
