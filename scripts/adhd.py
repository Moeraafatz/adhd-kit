#!/usr/bin/env python3
"""ADHD-kit unified stdlib CLI dispatcher.

The coping system for forgetful AI agents (Python 3.9+ stdlib only).

Usage:
  adhd --version
  adhd --help
  adhd audit [skills_dir] [--max-startup-tokens 350] [--prefix adhd]
  adhd doctor [--root .]
"""

from __future__ import annotations

import argparse
import platform
import shutil
import sys
from pathlib import Path
from typing import List, Optional

VERSION = "1.0.0"

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import token_budget  # noqa: E402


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
    print(f"Memory:   {'present' if mem_path.exists() else 'not initialized'} ({mem_path})")
    print(f"Contract: {'present' if contract_path.exists() else 'not initialized'} ({contract_path})")
    print("-" * 52)
    return 0 if overall_ok else 1


def main(argv: Optional[List[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in {"-h", "--help"}:
        print((__doc__ or "").strip())
        return 0
    if args[0] in {"-V", "--version"}:
        print(f"adhd-kit {VERSION}")
        return 0

    cmd, rest = args[0], args[1:]
    if cmd == "audit":
        if "--max-startup-tokens" not in rest:
            rest = [*rest, "--max-startup-tokens", "350"]
        return token_budget.main(["audit-skills", *rest])
    if cmd == "budget":
        return token_budget.main(rest)
    if cmd == "doctor":
        p = argparse.ArgumentParser(prog="adhd doctor")
        p.add_argument("--root", default=".", help="Workspace root directory.")
        ns = p.parse_args(rest)
        return run_doctor(Path(ns.root).resolve())

    print(f"Unknown adhd subcommand: {cmd!r}\n", file=sys.stderr)
    print((__doc__ or "").strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
