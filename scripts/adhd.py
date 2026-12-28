#!/usr/bin/env python3
"""ADHD-kit unified stdlib CLI dispatcher.

The coping system for forgetful AI agents (Python 3.9+ stdlib only).

Usage:
  adhd [--root DIR] init --goal "..." [--constraint "..."] [--non-goal "..."]
  adhd [--root DIR] remember --kind <kind> --text "..." [--why "..."] [--anchor path:a-b] [--supersedes ID] [--pinned] [--confidence verified|inferred|unknown] [--source "..."] [--tag "..."]
  adhd [--root DIR] supersede <OLD_ID> --by <NEW_ID>
  adhd [--root DIR] stale
  adhd [--root DIR] recall "<query>" [--limit 8] [--tag "..."] [--format concise|detailed]
  adhd [--root DIR] run [--format concise|detailed] [--max-lines 80] -- <cmd...>
  adhd [--root DIR] log <id> [--grep P] [--lines A-B] [--around 2] [--format concise|detailed]
  adhd [--root DIR] map [--focus f1,f2] [--budget 1800] [--format concise|detailed]
  adhd [--root DIR] contract <add|list> ...
  adhd [--root DIR] check [ID] [--candidates dir1,dir2,...] [--accept-test-changes]
  adhd [--root DIR] deadend --tried "..." --why "..." [--tag "..."]
  adhd [--root DIR] lesson --text "..." [--why "..."] [--tag "..."] [--global]
  adhd [--root DIR] recipe <save|list> ...
  adhd [--root DIR] promote <LESSON_ID> --pattern '<re>' --glob '<glob>' --message '<hint>'
  adhd [--root DIR] brief [--budget 600] [--mode full|minimal|auto]
  adhd [--root DIR] trajectory <status|reset>
  adhd hook [--host claude|antigravity|codex] <Event | install | remove>
  adhd [--root DIR] eval <offline [--write] | live --agent claude|agy|codex [--suite scientific|quick] [--ablate] [--k 3] [--repo-limit N] [--max-total-budget-usd 5.0] [--mock]>
  adhd [--root DIR] cite <file> [--strict]
  adhd [--root DIR] visual <init|lint|manifest|verify> [options]
  adhd [--root DIR] migrate
  adhd audit [skills_dir] [--max-startup-tokens 350] [--prefix adhd]
  adhd doctor [--root .]
  adhd --version | --help
"""

from __future__ import annotations

import argparse
import json
import platform
import shutil
import sys
from pathlib import Path
from typing import List, Optional

VERSION = "1.2.0"

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import brief  # noqa: E402
import contract  # noqa: E402
import eval_harness  # noqa: E402
import hooks  # noqa: E402
import learning  # noqa: E402
import log_reducer  # noqa: E402
import memory_store  # noqa: E402
import ranked_map  # noqa: E402
import tamper_guard  # noqa: E402
import token_budget  # noqa: E402
import trajectory_guard  # noqa: E402
import visual_pack  # noqa: E402


def _resolve_root(raw_root: Optional[str]) -> Path:
    if raw_root:
        return Path(raw_root).resolve()
    found = memory_store.find_adhd_root(Path.cwd())
    return found if found is not None else Path.cwd().resolve()


def run_doctor(root: Path) -> int:
    print(f"ADHD-kit Doctor (v{VERSION})")
    print("-" * 52)
    print(f"Python:   {platform.python_version()} (requires >= 3.9)")
    git_bin = shutil.which("git")
    print(f"Git:      {git_bin or 'not found'}")

    candidates = [
        root / "skills",
        root / ".agents" / "skills",
        root / ".claude" / "skills",
        root / ".gemini" / "skills",
        root / ".gemini" / "antigravity" / "skills",
    ]
    found_skills = [p for p in candidates if p.exists() and any(p.iterdir())]
    overall_ok = True

    if found_skills:
        for sdir in found_skills:
            adhd_rep = token_budget.audit_skills_dir(
                sdir, max_startup_tokens=350, prefix="adhd"
            )
            full_rep = token_budget.audit_skills_dir(sdir, max_startup_tokens=350)
            has_adhd = len(adhd_rep.get("skills", [])) > 0
            total_count = len(full_rep.get("skills", []))
            total_tok = int(full_rep.get("total_startup_tokens", 0))

            if has_adhd:
                adhd_ok = bool(adhd_rep["ok"])
                adhd_tok = int(adhd_rep["total_startup_tokens"])
                badge = "PASS" if adhd_ok else "FAIL"
                if not adhd_ok:
                    overall_ok = False
                if total_count > len(adhd_rep["skills"]):
                    tax_note = (
                        f" | folder total: {total_count} skills = {total_tok} tok "
                        f"({'WARN: high context tax' if total_tok > 350 else 'OK'})"
                    )
                else:
                    tax_note = ""
                print(f"Skills:   [{badge}] {sdir} (adhd={adhd_tok} tok{tax_note})")
            else:
                badge = "PASS" if full_rep["ok"] else "WARN"
                print(
                    f"Skills:   [{badge}] {sdir} "
                    f"({total_count} skills, startup={total_tok} tok)"
                )
    else:
        print("Skills:   [INFO] No local skills directory found under workspace root.")

    adhd_dir = root / ".adhd"
    mem_path = adhd_dir / "memory.jsonl"
    contract_path = adhd_dir / "contract.json"
    print(f"State:    {'initialized' if adhd_dir.exists() else 'not initialized'} ({adhd_dir})")
    if mem_path.exists():
        items, warnings = memory_store.load_effective_items(adhd_dir)
        warn_s = f", warnings={len(warnings)}" if warnings else ""
        print(f"Memory:   present ({len(items)} active items{warn_s})")
    else:
        print(f"Memory:   not initialized ({mem_path})")
    print(f"Contract: {'present' if contract_path.exists() else 'not initialized'} ({contract_path})")
    print("-" * 52)
    return 0 if overall_ok else 1


def _cmd_init(root: Path, rest: List[str]) -> int:
    p = argparse.ArgumentParser(prog="adhd init")
    p.add_argument("--goal", required=True, help="Primary project/session goal.")
    p.add_argument("--constraint", action="append", default=[], help="Pinned constraint.")
    p.add_argument("--non-goal", action="append", default=[], help="Explicit non-goal.")
    ns = p.parse_args(rest)
    adhd_dir = memory_store.init_workspace(
        root, goal=ns.goal, constraints=ns.constraint, non_goals=ns.non_goal
    )
    verifiers = contract.write_default_verifiers(root, adhd_dir)
    tamper_guard.snapshot_test_files(root, adhd_dir)
    print(f"Initialized ADHD-kit workspace at {adhd_dir} (verifiers: {', '.join(sorted(verifiers)) or 'none'})")
    return 0


def _cmd_remember(root: Path, rest: List[str]) -> int:
    p = argparse.ArgumentParser(prog="adhd remember")
    p.add_argument("--kind", required=True, choices=memory_store.VALID_KINDS)
    p.add_argument("--text", required=True)
    p.add_argument("--id", dest="item_id", default=None)
    p.add_argument("--why", default="")
    p.add_argument("--anchor", action="append", default=[], help="path or path:start-end")
    p.add_argument("--supersedes", default=None)
    p.add_argument("--pinned", action="store_true")
    p.add_argument("--confidence", default="inferred", choices=memory_store.VALID_CONFIDENCES)
    p.add_argument("--source", default="")
    p.add_argument("--tag", action="append", default=[])
    p.add_argument("--t-valid", default=None)
    ns = p.parse_args(rest)

    adhd_dir = root / ".adhd"
    anchors = [memory_store.parse_anchor_spec(root, spec) for spec in ns.anchor]
    item = memory_store.append_item(
        adhd_dir,
        ns.kind,
        ns.text,
        item_id=ns.item_id,
        why=ns.why,
        anchors=anchors,
        supersedes=ns.supersedes,
        pinned=ns.pinned,
        confidence=ns.confidence,
        source=ns.source,
        tags=ns.tag,
        t_valid=ns.t_valid,
    )
    print(f"Remembered [{item['id']}] ({item['kind']}): {item['text']}")
    return 0


def _cmd_supersede(root: Path, rest: List[str]) -> int:
    p = argparse.ArgumentParser(prog="adhd supersede")
    p.add_argument("old_id")
    p.add_argument("--by", required=True)
    ns = p.parse_args(rest)
    memory_store.supersede_item(root / ".adhd", ns.old_id, ns.by)
    print(f"Superseded {ns.old_id} -> {ns.by}")
    return 0


def _cmd_stale(root: Path, rest: List[str]) -> int:
    p = argparse.ArgumentParser(prog="adhd stale")
    p.parse_args(rest)
    stale_ids = memory_store.check_staleness(root, root / ".adhd")
    if stale_ids:
        print(f"Marked stale: {', '.join(stale_ids)}")
    else:
        print("All anchored items up to date.")
    return 0


def _cmd_recall(root: Path, rest: List[str]) -> int:
    p = argparse.ArgumentParser(prog="adhd recall")
    p.add_argument("query")
    p.add_argument("--limit", type=int, default=8)
    p.add_argument("--tag", action="append", default=[])
    p.add_argument("--format", dest="fmt", choices=("concise", "detailed"), default="concise")
    ns = p.parse_args(rest)
    adhd_dir = root / ".adhd"
    all_active, _ = memory_store.load_effective_items(adhd_dir, include_inactive=False)
    hits = memory_store.recall_bm25(adhd_dir, ns.query, limit=ns.limit, tags=ns.tag)
    sys.stdout.write(
        memory_store.format_recall_output(
            hits,
            total_candidates=len(all_active),
            fmt=ns.fmt,
            limit=ns.limit,
            others=memory_store.items_without_match(adhd_dir, hits, ns.limit, tags=ns.tag),
        )
    )
    return 0


def _cmd_run(root: Path, rest: List[str]) -> int:
    p = argparse.ArgumentParser(prog="adhd run")
    p.add_argument("--format", dest="fmt", choices=("concise", "detailed"), default="concise")
    p.add_argument("--max-lines", type=int, default=80)
    p.add_argument("--timeout", type=int, default=300)
    p.add_argument("cmd", nargs=argparse.REMAINDER)
    ns = p.parse_args(rest)
    cmd = list(ns.cmd)
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        p.error("Provide a command to run (e.g., adhd run -- pytest).")
    res = log_reducer.run_tracked(
        root / ".adhd",
        cmd,
        fmt=ns.fmt,
        max_lines=ns.max_lines,
        timeout=ns.timeout,
        cwd=root,
    )
    sys.stdout.write(str(res["text"]))
    return int(res["exit_code"])


def _cmd_log(root: Path, rest: List[str]) -> int:
    p = argparse.ArgumentParser(prog="adhd log")
    p.add_argument("log_id")
    p.add_argument("--grep", default=None)
    p.add_argument("--lines", default=None, help="1-indexed A-B line range.")
    p.add_argument("--around", type=int, default=2)
    p.add_argument("--max-lines", type=int, default=60)
    p.add_argument("--format", dest="fmt", choices=("concise", "detailed"), default="concise")
    ns = p.parse_args(rest)
    line_range = None
    if ns.lines:
        if "-" in ns.lines:
            a_s, b_s = ns.lines.split("-", 1)
            line_range = (int(a_s), int(b_s))
        else:
            v = int(ns.lines)
            line_range = (v, v)
    out = log_reducer.query_log(
        root / ".adhd",
        ns.log_id,
        grep=ns.grep,
        lines=line_range,
        around=ns.around,
        fmt=ns.fmt,
        max_lines=ns.max_lines,
    )
    sys.stdout.write(out)
    return 0


def _cmd_map(root: Path, rest: List[str]) -> int:
    p = argparse.ArgumentParser(prog="adhd map")
    p.add_argument("--focus", default="", help="Comma-separated focus files or directories.")
    p.add_argument("--budget", type=int, default=1800)
    p.add_argument("--format", dest="fmt", choices=("concise", "detailed"), default="concise")
    ns = p.parse_args(rest)
    focus = [f.strip() for f in ns.focus.split(",") if f.strip()]
    adhd_dir = root / ".adhd" if (root / ".adhd").is_dir() else None
    output, _ = ranked_map.generate_ranked_map(
        root, adhd_dir=adhd_dir, focus_files=focus, budget=ns.budget, fmt=ns.fmt
    )
    sys.stdout.write(output)
    return 0


def _cmd_contract(root: Path, rest: List[str]) -> int:
    p = argparse.ArgumentParser(prog="adhd contract")
    sub = p.add_subparsers(dest="action", required=True)
    p_add = sub.add_parser("add", help="Add a testable contract item.")
    p_add.add_argument("--desc", required=True)
    p_add.add_argument("--verify", action="append", default=[], help="Verifier spec (repeatable).")
    p_add.add_argument("--effort", choices=contract.VALID_EFFORTS, default="low")
    p_add.add_argument("--id", dest="item_id", default=None)
    sub.add_parser("list", help="List contract items.")
    ns = p.parse_args(rest)
    adhd_dir = root / ".adhd"
    if ns.action == "add":
        item = contract.add_contract_item(
            adhd_dir, desc=ns.desc, verify=ns.verify, effort=ns.effort, item_id=ns.item_id
        )
        print(f"Added contract [{item['id']}] (effort={item['effort']}): {item['desc']}")
        return 0
    items = contract.load_contract(adhd_dir)
    if not items:
        print("No contract items yet.")
        return 0
    for item in items:
        mark = "PASS" if item.get("passes") else "FAIL"
        print(f"[{mark}] {item['id']} ({item.get('effort', 'low')}): {item['desc']}")
    return 0


def _cmd_check(root: Path, rest: List[str]) -> int:
    p = argparse.ArgumentParser(prog="adhd check")
    p.add_argument("item_id", nargs="?", default=None)
    p.add_argument("--candidates", default=None, help="Comma-separated candidate directories.")
    p.add_argument(
        "--accept-test-changes",
        action="store_true",
        help="Acknowledge deliberate test removals/skips and refresh test snapshots on pass.",
    )
    ns = p.parse_args(rest)
    cands = [Path(c.strip()) for c in ns.candidates.split(",") if c.strip()] if ns.candidates else None
    rep = contract.run_check(
        root,
        root / ".adhd",
        item_id=ns.item_id,
        candidates=cands,
        accept_test_changes=ns.accept_test_changes,
    )
    if "error" in rep:
        print(f"ERROR: {rep['error']}", file=sys.stderr)
        return 1
    if cands:
        for cand in rep.get("candidates", []):
            badge = "PASS" if cand["ok"] else "FAIL"
            print(f"[{badge}] candidate={cand['candidate']}")
            for viol in cand.get("tamper_violations", []):
                print(f"TAMPER VIOLATION ({cand['candidate']}): {viol}", file=sys.stderr)
        return 0 if rep["ok"] else 1
    for item_rep in rep.get("items", []):
        badge = "PASS" if item_rep["ok"] else "FAIL"
        print(f"[{badge}] {item_rep['id']}")
        for r in item_rep.get("runs", []):
            if r.get("exit_code", 0) != 0 and r.get("text"):
                sys.stdout.write(str(r["text"]))
    for viol in rep.get("rule_violations", []):
        print(f"RULE VIOLATION: {viol}", file=sys.stderr)
    for viol in rep.get("tamper_violations", []):
        print(f"TAMPER VIOLATION: {viol}", file=sys.stderr)
    if rep.get("nothing_checked"):
        print(
            "NOTHING CHECKED: there are no contract items and no tests were found. Add an item with "
            "`adhd contract add --desc <what> --verify <name>`, or a verifier in .adhd/verifiers.json."
        )
    elif not rep.get("items") and rep["ok"]:
        print("Rules passed, but no tests were run.")
    return 0 if rep["ok"] else 1


def _cmd_deadend(root: Path, rest: List[str]) -> int:
    p = argparse.ArgumentParser(prog="adhd deadend")
    p.add_argument("--tried", required=True)
    p.add_argument("--why", required=True)
    p.add_argument("--tag", action="append", default=[])
    ns = p.parse_args(rest)
    item = learning.record_deadend(root / ".adhd", tried=ns.tried, why=ns.why, tags=ns.tag)
    print(f"Logged dead end [{item['id']}]: {item['text']}")
    return 0


def _cmd_lesson(root: Path, rest: List[str]) -> int:
    p = argparse.ArgumentParser(prog="adhd lesson")
    p.add_argument("--text", required=True)
    p.add_argument("--why", default="")
    p.add_argument("--tag", action="append", default=[])
    p.add_argument("--global", dest="share_global", action="store_true")
    ns = p.parse_args(rest)
    item = learning.record_lesson(
        root / ".adhd",
        text=ns.text,
        why=ns.why,
        tags=ns.tag,
        share_global=ns.share_global,
    )
    print(f"Recorded lesson [{item['id']}]: {item['text']}")
    return 0


def _cmd_recipe(rest: List[str]) -> int:
    p = argparse.ArgumentParser(prog="adhd recipe")
    sub = p.add_subparsers(dest="action", required=True)
    p_save = sub.add_parser("save", help="Save a reusable workflow recipe.")
    p_save.add_argument("name")
    p_save.add_argument("--steps", required=True)
    p_save.add_argument("--tag", action="append", default=[])
    sub.add_parser("list", help="List saved recipes.")
    ns = p.parse_args(rest)
    if ns.action == "save":
        dest = learning.save_recipe(ns.name, ns.steps, tags=ns.tag)
        print(f"Saved recipe: {dest}")
        return 0
    recipes = learning.list_recipes()
    if not recipes:
        print("No recipes saved yet.")
        return 0
    for rec in recipes:
        print(f"- {rec['name']}: {rec['summary']}")
    return 0


def _cmd_promote(root: Path, rest: List[str]) -> int:
    p = argparse.ArgumentParser(prog="adhd promote")
    p.add_argument("lesson_id")
    p.add_argument("--pattern", required=True)
    p.add_argument("--glob", dest="glob_pat", default="*")
    p.add_argument("--message", required=True)
    ns = p.parse_args(rest)
    rule = learning.promote_rule(
        root / ".adhd",
        lesson_id=ns.lesson_id,
        pattern=ns.pattern,
        glob_pat=ns.glob_pat,
        message=ns.message,
    )
    print(f"Promoted rule [{rule['id']}] from {ns.lesson_id}: {rule['message']}")
    return 0


def _cmd_trajectory(root: Path, rest: List[str]) -> int:
    p = argparse.ArgumentParser(prog="adhd trajectory")
    sub = p.add_subparsers(dest="action", required=True)
    sub.add_parser("status", help="Show mid-trajectory guard counters and emitted notices.")
    sub.add_parser("reset", help="Clear rolling trajectory events and emitted notices.")
    ns = p.parse_args(rest)
    adhd_dir = root / ".adhd"
    if ns.action == "reset":
        trajectory_guard.reset(adhd_dir, keep_telemetry=False)
        print("Trajectory guard state reset.")
        return 0
    st = trajectory_guard.get_status(adhd_dir)
    print(
        f"events={st['event_count']} interventions={st['interventions_count']} "
        f"emitted={len(st['emitted'])}"
    )
    return 0


def _cmd_brief(root: Path, rest: List[str]) -> int:
    p = argparse.ArgumentParser(prog="adhd brief")
    p.add_argument("--budget", type=int, default=600)
    p.add_argument("--mode", choices=brief.VALID_BRIEF_MODES, default="full")
    ns = p.parse_args(rest)
    res = brief.render_brief(root, root / ".adhd", budget=ns.budget, mode=ns.mode)
    sys.stdout.write(str(res["text"]))
    return 0


def _cmd_hook(rest: List[str]) -> int:
    if rest and rest[0] in {"install", "remove"}:
        action = rest[0]
        p = argparse.ArgumentParser(prog=f"adhd hook {action}")
        p.add_argument("--host", required=True, choices=("claude", "antigravity", "codex"))
        p.add_argument("--config", required=True)
        p.add_argument("--bin", dest="adhd_bin", default=str(SCRIPT_DIR / "adhd.py"))
        ns = p.parse_args(rest[1:])
        cfg = Path(ns.config)
        try:
            if action == "install":
                if ns.host == "claude":
                    hooks.merge_claude_hooks(cfg, Path(ns.adhd_bin))
                elif ns.host == "antigravity":
                    hooks.merge_antigravity_hooks(cfg, Path(ns.adhd_bin))
                else:
                    hooks.merge_codex_hooks(cfg, Path(ns.adhd_bin))
            else:
                if ns.host == "claude":
                    hooks.remove_claude_hooks(cfg)
                elif ns.host == "antigravity":
                    hooks.remove_antigravity_hooks(cfg)
                else:
                    hooks.remove_codex_hooks(cfg)
        except hooks.ConfigError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
        return 0

    p = argparse.ArgumentParser(prog="adhd hook")
    p.add_argument("--host", choices=("claude", "antigravity", "codex"), default=None)
    p.add_argument("event")
    ns = p.parse_args(rest)
    payload_raw = sys.stdin.read()
    rc, out = hooks.handle_hook_event(
        ns.event, payload_raw, host=ns.host, adhd_bin=SCRIPT_DIR / "adhd.py"
    )
    if out:
        sys.stdout.write(out + "\n")
    return rc


def _cmd_eval(root: Path, rest: List[str]) -> int:
    p = argparse.ArgumentParser(prog="adhd eval")
    sub = p.add_subparsers(dest="mode", required=True)

    p_off = sub.add_parser("offline", help="Run deterministic $0 offline integrity evals.")
    p_off.add_argument("--write", action="store_true", help="Write eval/results.md.")
    p_off.add_argument("--json", action="store_true")

    p_live = sub.add_parser("live", help="Run opt-in live (or --mock) benchmark eval.")
    p_live.add_argument("--agent", choices=("claude", "agy", "codex"), default="claude")
    p_live.add_argument("--suite", choices=("scientific", "quick"), default=None)
    p_live.add_argument("--k", type=int, default=3)
    p_live.add_argument("--arms", default=None, help="Comma-separated ablation arms.")
    p_live.add_argument("--ablate", action="store_true", help="Run all 6 ablation arms.")
    p_live.add_argument("--repo-limit", type=int, default=None)
    p_live.add_argument("--task-limit", type=int, default=None)
    p_live.add_argument("--max-total-budget-usd", type=float, default=5.0)
    p_live.add_argument("--max-trial-budget-usd", type=float, default=0.75)
    p_live.add_argument("--max-budget-usd", type=float, default=None, help="Deprecated alias for --max-trial-budget-usd.")
    p_live.add_argument("--input-cost-per-mtok", type=float, default=None)
    p_live.add_argument("--output-cost-per-mtok", type=float, default=None)
    p_live.add_argument("--cached-cost-per-mtok", type=float, default=None)
    p_live.add_argument("--mock", action="store_true")
    p_live.add_argument("--out", default=None)

    ns = p.parse_args(rest)
    if ns.mode == "offline":
        rep = eval_harness.run_offline_eval(root, write_report=ns.write)
        if ns.json:
            print(json.dumps(rep, indent=2))
        else:
            print(
                f"[adhd eval offline] {'PASS' if rep['ok'] else 'FAIL'} | "
                f"anchors={rep['reducer_anchor_preservation']*100:.0f}% | "
                f"recall@3={rep['memory_recall_at_3']*100:.0f}% | "
                f"map={rep['ranked_map_hit_rate']*100:.0f}% vs {rep['unranked_map_hit_rate']*100:.0f}% | "
                f"brief_det={rep['brief_deterministic']} | "
                f"surface={rep['startup_surface']['total_startup_tokens']} tok"
            )
        return 0 if rep["ok"] else 1

    out_dir = Path(ns.out) if ns.out else (root / ".adhd" / "eval")
    suite = ns.suite or ("quick" if ns.task_limit is not None else "scientific")
    trial_cap = ns.max_budget_usd if ns.max_budget_usd is not None else ns.max_trial_budget_usd
    if suite == "quick":
        rep = eval_harness.run_live_eval(
            out_dir,
            agent=ns.agent,
            k=ns.k,
            mock=ns.mock,
            task_limit=ns.task_limit,
            max_budget_usd=trial_cap,
        )
    else:
        if ns.ablate:
            chosen_arms = list(eval_harness.ABLATION_ARMS)
        elif ns.arms:
            chosen_arms = [a.strip() for a in ns.arms.split(",") if a.strip()]
        else:
            chosen_arms = ["baseline", "adhd_full"]
        pricing = None
        if ns.input_cost_per_mtok is not None or ns.output_cost_per_mtok is not None:
            pricing = {
                "input": ns.input_cost_per_mtok or 0.0,
                "output": ns.output_cost_per_mtok or 0.0,
                "cached": ns.cached_cost_per_mtok if ns.cached_cost_per_mtok is not None else (ns.input_cost_per_mtok or 0.0),
            }
        rep = eval_harness.run_scientific_eval(
            out_dir,
            agent=ns.agent,
            k=ns.k,
            arms=chosen_arms,
            repo_limit=ns.repo_limit,
            mock=ns.mock,
            max_total_budget_usd=ns.max_total_budget_usd,
            max_trial_budget_usd=trial_cap,
            cost_per_mtok=pricing,
        )
    print(f"[adhd eval {rep['mode']}] report -> {rep['md_report']}")
    for arm, stats in rep["arms"].items():
        verdict = ""
        if "comparisons" in rep and arm in rep["comparisons"]:
            verdict = f", verdict={rep['comparisons'][arm]['verdict']}"
        print(
            f"  - {arm}: solve_rate={stats['solve_rate']*100:.1f}%, "
            f"pass^{ns.k}={stats['pass_hat_k']*100:.1f}%, "
            f"cost/solved={stats['cost_per_solved_task']}{verdict}"
        )
    return 0 if rep["ok"] else 1


def _cmd_cite(rest: List[str]) -> int:
    p = argparse.ArgumentParser(prog="adhd cite")
    p.add_argument("file", nargs="?", default=".adhd/research.md")
    p.add_argument("--strict", action="store_true")
    ns = p.parse_args(rest)
    rep = memory_store.validate_research_table(Path(ns.file), strict=ns.strict)
    if rep["ok"]:
        print(f"PASS: {rep['verified_t1_t2']}/{rep['claims_total']} claims verified (T1/T2).")
        return 0
    for err in rep["errors"]:
        print(f"ERROR: {err}", file=sys.stderr)
    return 1


def _cmd_visual(root: Path, rest: List[str]) -> int:
    return visual_pack.run_cli(root, rest)


def _cmd_migrate(root: Path, rest: List[str]) -> int:
    p = argparse.ArgumentParser(prog="adhd migrate")
    p.parse_args(rest)
    counts = memory_store.migrate_from_occam(root)
    print(
        f"Migrated .occam/state.json -> .adhd/ "
        f"({counts['memory_items']} memory items, {counts['contract_items']} contract items)."
    )
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    raw_root: Optional[str] = None
    if len(args) >= 2 and args[0] == "--root":
        raw_root = args[1]
        args = args[2:]

    if not args or args[0] in {"-h", "--help"}:
        print((__doc__ or "").strip())
        return 0
    if args[0] in {"-V", "--version"}:
        print(f"adhd-kit {VERSION}")
        return 0

    cmd, rest = args[0], args[1:]
    root = _resolve_root(raw_root)

    if cmd == "init":
        return _cmd_init(root, rest)
    if cmd == "remember":
        return _cmd_remember(root, rest)
    if cmd == "supersede":
        return _cmd_supersede(root, rest)
    if cmd == "stale":
        return _cmd_stale(root, rest)
    if cmd == "recall":
        return _cmd_recall(root, rest)
    if cmd == "run":
        return _cmd_run(root, rest)
    if cmd == "log":
        return _cmd_log(root, rest)
    if cmd == "map":
        return _cmd_map(root, rest)
    if cmd == "contract":
        return _cmd_contract(root, rest)
    if cmd == "check":
        return _cmd_check(root, rest)
    if cmd == "deadend":
        return _cmd_deadend(root, rest)
    if cmd == "lesson":
        return _cmd_lesson(root, rest)
    if cmd == "recipe":
        return _cmd_recipe(rest)
    if cmd == "promote":
        return _cmd_promote(root, rest)
    if cmd == "brief":
        return _cmd_brief(root, rest)
    if cmd == "trajectory":
        return _cmd_trajectory(root, rest)
    if cmd == "hook":
        return _cmd_hook(rest)
    if cmd == "eval":
        return _cmd_eval(root, rest)
    if cmd == "cite":
        return _cmd_cite(rest)
    if cmd == "visual":
        return _cmd_visual(root, rest)
    if cmd == "migrate":
        return _cmd_migrate(root, rest)
    if cmd == "audit":
        if "--max-startup-tokens" not in rest:
            rest = [*rest, "--max-startup-tokens", "350"]
        return token_budget.main(["audit-skills", *rest])
    if cmd == "budget":
        return token_budget.main(rest)
    if cmd == "doctor":
        p = argparse.ArgumentParser(prog="adhd doctor")
        p.add_argument("--root", default=str(root), help="Workspace root directory.")
        ns = p.parse_args(rest)
        return run_doctor(Path(ns.root).resolve())

    print(f"Unknown adhd subcommand: {cmd!r}\n", file=sys.stderr)
    print((__doc__ or "").strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
