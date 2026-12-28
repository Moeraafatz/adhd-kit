#!/usr/bin/env python3
"""Deterministic, cache-safe 7-section `adhd brief` renderer.

Layout (Spec 6.6) — static first, volatile last, goal recited at the end:
  1. Static map pointer (`AGENTS.md` path + section names; never inlined content)
  2. Active constraints & decisions (pinned first, with IDs)
  3. Stale items needing attention
  4. Relevant lessons/recipes (BM25 matched to active/next contract items)
  5. Contract status (passed/failing/next item + effort)
  6. Open failures with log IDs
  7. Goal & Next Action (recited last)

Byte-for-byte deterministic for identical state (zero wall-clock timestamps).
Pinned items (goal, active constraints, open failures, `pinned=True`) are never dropped.
Stdlib-only (Python 3.9+).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Dict, List, Optional

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import contract  # noqa: E402
import learning  # noqa: E402
import log_reducer  # noqa: E402
import memory_store  # noqa: E402
from token_budget import estimate_tokens  # noqa: E402


def _agents_map_pointer(root: Path) -> str:
    agents = root / "AGENTS.md"
    if not agents.exists():
        return "- `AGENTS.md` (not present yet); state in `.adhd/`."
    headings: List[str] = []
    for line in agents.read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"^##\s+(.+)$", line.strip())
        if m:
            headings.append(m.group(1).strip())
    sec_str = ", ".join(headings[:6]) if headings else "root map"
    return f"- `AGENTS.md` (sections: {sec_str}) — read on demand."


VALID_BRIEF_MODES = ("full", "minimal", "auto")
MINIMAL_BUDGET_TOKENS = 80


def render_brief(
    root: Path,
    adhd_dir: Path,
    budget: int = 600,
    global_dir: Optional[Path] = None,
    mode: str = "full",
    session_source: Optional[str] = None,
) -> Dict[str, object]:
    """Render deterministic session brief (`full`, `minimal`, or `auto`) obeying pinned-never-dropped."""
    if mode not in VALID_BRIEF_MODES:
        raise ValueError(f"Invalid brief mode {mode!r}; expected one of {VALID_BRIEF_MODES}")
    root = root.resolve()
    all_items, warnings = memory_store.load_effective_items(adhd_dir, include_inactive=True)
    active = [i for i in all_items if i.get("status") == "active"]
    stale = [i for i in all_items if i.get("status") == "stale"]

    goals = [i for i in active if i.get("kind") == "goal"]
    goal_text = str(goals[-1]["text"]) if goals else "(no goal set — run `adhd init --goal ...`)"

    c_items = contract.load_contract(adhd_dir)
    passed = [c for c in c_items if c.get("passes")]
    failing = [c for c in c_items if not c.get("passes")]
    next_item = failing[0] if failing else None
    open_failures = log_reducer.list_open_failures(adhd_dir)

    non_goal_active = [i for i in active if i.get("kind") != "goal"]
    resolved_mode = mode
    if mode == "auto":
        is_clean_cold_start = (
            session_source != "compact"
            and len(failing) == 0
            and len(open_failures) == 0
            and len(stale) == 0
            and len(non_goal_active) < 4
        )
        resolved_mode = "minimal" if is_clean_cold_start else "full"

    if resolved_mode == "minimal":
        pinned_constraints = sorted(
            [
                i
                for i in active
                if i.get("kind") == "constraint" or (bool(i.get("pinned")) and i.get("kind") != "goal")
            ],
            key=lambda i: str(i.get("id", "")),
        )
        constraint_str = (
            "; ".join(str(i["text"]) for i in pinned_constraints)
            if pinned_constraints
            else "none"
        )
        minimal_lines = [
            "# ADHD Brief (Minimal)",
            f"- **Goal:** {goal_text}",
            f"- **Constraints:** {constraint_str}",
            "- Run `adhd brief --mode full` or `adhd recall \"<q>\"` if you need history.",
        ]
        minimal_text = "\n".join(minimal_lines) + "\n"
        minimal_tokens = estimate_tokens(minimal_text)
        return {
            "text": minimal_text,
            "tokens": minimal_tokens,
            "budget": MINIMAL_BUDGET_TOKENS,
            "pinned_exceeded": minimal_tokens > MINIMAL_BUDGET_TOKENS,
            "mode_used": "minimal",
        }

    pinned_constraints_decisions = [
        i
        for i in active
        if i.get("kind") in {"constraint", "decision", "fact", "open_question"}
        and (bool(i.get("pinned")) or i.get("kind") == "constraint")
    ]
    pinned_lib_items = sorted(
        [
            i
            for i in active
            if bool(i.get("pinned")) and i.get("kind") in {"lesson", "deadend"}
        ],
        key=lambda i: str(i.get("id", "")),
    )
    pinned_stale_items = sorted(
        [i for i in stale if bool(i.get("pinned"))], key=lambda i: str(i.get("id", ""))
    )
    unpinned_stale_items = sorted(
        [i for i in stale if not bool(i.get("pinned"))], key=lambda i: str(i.get("id", ""))
    )
    unpinned_decisions = [
        i
        for i in active
        if i.get("kind") == "decision" and not bool(i.get("pinned"))
    ]
    pinned_constraints_decisions.sort(key=lambda i: str(i.get("id", "")))
    unpinned_decisions.sort(key=lambda i: str(i.get("id", "")))

    query_parts = [str(c.get("desc", "")) for c in failing[:3]] or [goal_text]
    pinned_ids = {str(i.get("id", "")) for i in pinned_lib_items}
    matched_lib = [
        e
        for e in learning.match_library(
            " ".join(query_parts), adhd_dir, global_dir=global_dir, limit=3
        )
        if str(e.get("id", "")) not in pinned_ids
    ]

    # Mandatory (pinned) core skeleton — never dropped even if over budget
    s1 = ["## 1. Map Pointer", _agents_map_pointer(root)]

    s2_pinned: List[str] = ["## 2. Constraints & Decisions"]
    for item in pinned_constraints_decisions:
        s2_pinned.append(f"- [{item['id']}] ({item['kind']}, pinned) {item['text']}")
    if len(s2_pinned) == 1 and not unpinned_decisions:
        s2_pinned.append("- (none)")

    pinned_stale_lines = [
        f"- [{item['id']}] {item['text']} (stale — anchor changed, re-verify)"
        for item in pinned_stale_items
    ]
    optional_stale_lines = [
        f"- [{item['id']}] {item['text']} (stale — anchor changed, re-verify)"
        for item in unpinned_stale_items
    ]
    pinned_lib_lines = [
        f"- [{item['id']}] ({item['kind']}, pinned) {item['text']}"
        for item in pinned_lib_items
    ]

    s5 = ["## 5. Contract"]
    if c_items:
        s5.append(f"- Status: {len(passed)}/{len(c_items)} passed, {len(failing)} remaining.")
        if next_item:
            s5.append(
                f"- Next: [{next_item['id']}] ({next_item.get('effort', 'low')} effort) {next_item['desc']}"
            )
    else:
        s5.append("- No contract items yet (`adhd contract add ...`).")

    s6_pinned: List[str] = []
    if open_failures:
        s6_pinned.append("## 6. Open Failures")
        for f in open_failures:
            s6_pinned.append(f"- `{f['log_id']}` (exit={f['exit_code']}): `{f['cmd']}`")

    next_action = (
        f"Work on [{next_item['id']}] ({next_item.get('effort', 'low')} effort): {next_item['desc']}, then run `adhd check {next_item['id']}`."
        if next_item
        else "Run `adhd check` or add next contract item."
    )
    s7 = [
        "## 7. Goal & Next Action",
        f"- **Goal:** {goal_text}",
        f"- **Next:** {next_action}",
    ]

    if warnings:
        s7.append(f"- **Memory warnings:** {len(warnings)} malformed JSONL line(s) skipped.")

    def _assemble(
        extra_decisions: List[str],
        extra_lib_lines: List[str],
        extra_stale_lines: List[str],
        budget_note: Optional[str] = None,
    ) -> str:
        blocks: List[str] = ["# ADHD Brief"]
        if budget_note:
            blocks.append(budget_note)
        blocks.append("\n".join(s1))
        blocks.append("\n".join([*s2_pinned, *extra_decisions]))
        all_stale = [*pinned_stale_lines, *extra_stale_lines]
        if all_stale:
            blocks.append("\n".join(["## 3. Stale Items", *all_stale]))
        all_lib = [*pinned_lib_lines, *extra_lib_lines]
        if all_lib:
            blocks.append("\n".join(["## 4. Relevant Lessons & Recipes", *all_lib]))
        blocks.append("\n".join(s5))
        if s6_pinned:
            blocks.append("\n".join(s6_pinned))
        blocks.append("\n".join(s7))
        return "\n\n".join(blocks).rstrip() + "\n"

    pinned_only = _assemble([], [], [])
    pinned_tokens = estimate_tokens(pinned_only)
    pinned_exceeded = pinned_tokens > budget

    if pinned_exceeded:
        note = (
            f"> Note: pinned items ({pinned_tokens} tok) exceed --budget {budget} tok; "
            "all pinned items kept, optional items omitted."
        )
        final_text = _assemble([], [], [], budget_note=note)
        return {
            "text": final_text,
            "tokens": estimate_tokens(final_text),
            "budget": budget,
            "pinned_exceeded": True,
            "mode_used": "full",
        }

    # Greedily add optional sections within budget: stale -> lessons/recipes -> unpinned decisions
    chosen_stale: List[str] = []
    for line in optional_stale_lines:
        trial_stale = [*chosen_stale, line]
        if estimate_tokens(_assemble([], [], trial_stale)) <= budget:
            chosen_stale = trial_stale

    chosen_lib: List[str] = []
    for entry in matched_lib:
        line = f"- [{entry['id']}] ({entry['kind']}) {entry['text']}"
        trial_lib = [*chosen_lib, line]
        if estimate_tokens(_assemble([], trial_lib, chosen_stale)) <= budget:
            chosen_lib = trial_lib

    chosen_dec: List[str] = []
    for item in unpinned_decisions:
        line = f"- [{item['id']}] ({item['kind']}) {item['text']}"
        if estimate_tokens(_assemble([*chosen_dec, line], chosen_lib, chosen_stale)) <= budget:
            chosen_dec.append(line)

    final_text = _assemble(chosen_dec, chosen_lib, chosen_stale)
    return {
        "text": final_text,
        "tokens": estimate_tokens(final_text),
        "budget": budget,
        "pinned_exceeded": False,
        "mode_used": "full",
    }
