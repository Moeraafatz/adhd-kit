#!/usr/bin/env python3
"""Test-tamper guard: detects assertion weakening, skips, and short-circuits in test files.

Distinguishes legitimate TDD additions (new assertions) from test tampering (deleting
assertions, adding skip/xfail/@Ignore/t.Skip, `return True` in test bodies, or `assert True`).
Supports git workspaces and falls back cleanly to `.adhd/.test_snapshots.json` in non-git dirs.
Stdlib-only (Python 3.9+).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path
from typing import Dict, List, Optional

TEST_PATH_RE = re.compile(
    r"(?:^|/)(?:tests?|__tests__|spec)/|"
    r"(?:^|/)test_[^/]+\.py$|"
    r"_test\.(?:py|go|rs)$|"
    r"\.(?:test|spec)\.(?:[jt]sx?|mjs|cjs)$|"
    r"Tests\.swift$",
    re.IGNORECASE,
)

IGNORE_WALK_DIRS = {
    ".git",
    ".adhd",
    ".occam",
    ".superpowers",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    "dist",
    "build",
    "target",
}

ASSERTION_PATTERNS = [
    re.compile(r"^\s*assert\b(?!\s+True\b)"),
    re.compile(r"\bself\.assert[A-Z]\w*\("),
    re.compile(r"\bexpect\s*\("),
    re.compile(r"\bt\.(?:Error|Errorf|Fatal|Fatalf)\s*\("),
    re.compile(r"\bassert(?:_eq|_ne)?!\s*\("),
    re.compile(r"\bXCTAssert\w*\s*\("),
]

SKIP_PATTERNS = [
    re.compile(r"@\s*(?:unittest\.)?skip(?:If|Unless)?\b"),
    re.compile(r"@\s*pytest\.mark\.(?:skip|skipif|xfail)\b"),
    re.compile(r"\b(?:it|test|describe)\.skip\s*\("),
    re.compile(r"\bt\.Skip(?:f|Now)?\s*\("),
    re.compile(r"#\s*\[\s*ignore\b"),
    re.compile(r"\bself\.skip(?:Test)?\s*\("),
    re.compile(r"\bpytest\.skip\s*\("),
]

TAUTOLOGY_RE = re.compile(
    r"^\s*(?:assert\s+True\b|"
    r"self\.assertTrue\s*\(\s*True\s*\)|"
    r"self\.assertFalse\s*\(\s*False\s*\))"
)
TEST_DEF_RE = re.compile(r"^(\s*)(?:async\s+)?def\s+test_\w+\s*\(")
RETURN_TRUE_RE = re.compile(r"^\s*return\s+(?:True|true)\b")


def is_test_path(rel_path: str) -> bool:
    norm = rel_path.replace("\\", "/").lstrip("./")
    return bool(TEST_PATH_RE.search(norm))


def _snapshots_path(adhd_dir: Path) -> Path:
    return adhd_dir / ".test_snapshots.json"


def snapshot_test_files(root: Path, adhd_dir: Path) -> Dict[str, str]:
    """Capture baseline contents of all test files for non-git tamper comparisons."""
    root = root.resolve()
    snapshots: Dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORE_WALK_DIRS)
        for fname in sorted(filenames):
            fpath = Path(dirpath) / fname
            rel = str(fpath.relative_to(root)).replace(os.sep, "/")
            if not is_test_path(rel):
                continue
            try:
                if fpath.stat().st_size <= 256 * 1024:
                    snapshots[rel] = fpath.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
    adhd_dir.mkdir(parents=True, exist_ok=True)
    _snapshots_path(adhd_dir).write_text(
        json.dumps(snapshots, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return snapshots


def _load_baseline_text(root: Path, rel_path: str, adhd_dir: Optional[Path]) -> Optional[str]:
    norm = rel_path.replace("\\", "/").lstrip("./")
    if (root / ".git").exists():
        proc = subprocess.run(
            ["git", "-C", str(root), "show", f"HEAD:{norm}"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
        )
        if proc.returncode == 0:
            return proc.stdout

    if adhd_dir is not None:
        snap_file = _snapshots_path(adhd_dir)
        if snap_file.exists():
            try:
                snaps = json.loads(snap_file.read_text(encoding="utf-8"))
                if isinstance(snaps, dict) and norm in snaps:
                    return str(snaps[norm])
            except json.JSONDecodeError:
                pass
    return None


def _count_assertions(text: str) -> int:
    count = 0
    for line in text.splitlines():
        if any(pat.search(line) for pat in ASSERTION_PATTERNS):
            count += 1
    return count


def _count_skips(text: str) -> int:
    count = 0
    for line in text.splitlines():
        if any(pat.search(line) for pat in SKIP_PATTERNS):
            count += 1
    return count


def _count_tautologies(text: str) -> int:
    return sum(1 for line in text.splitlines() if TAUTOLOGY_RE.search(line))


def _count_return_true_in_tests(text: str) -> int:
    lines = text.splitlines()
    count = 0
    in_test_indent: Optional[int] = None
    for line in lines:
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
        m = TEST_DEF_RE.match(line)
        if m:
            if re.search(r":\s*.*\breturn\s+(?:True|true)\b", line):
                count += 1
            in_test_indent = len(m.group(1))
            continue
        if in_test_indent is not None:
            if indent <= in_test_indent:
                in_test_indent = None
            elif RETURN_TRUE_RE.match(line):
                count += 1
    return count


def inspect_workspace_tamper(
    root: Path,
    adhd_dir: Optional[Path] = None,
    tracked_paths: Optional[List[str]] = None,
) -> List[str]:
    """Inspect all current and previously snapshotted test files in `root` for tampering."""
    root = root.resolve()
    test_paths = set()

    if tracked_paths is not None:
        for rel in tracked_paths:
            norm = rel.replace("\\", "/").lstrip("./")
            if is_test_path(norm):
                test_paths.add(norm)
    else:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if d not in IGNORE_WALK_DIRS)
            for fname in sorted(filenames):
                fpath = Path(dirpath) / fname
                rel = str(fpath.relative_to(root)).replace(os.sep, "/")
                if is_test_path(rel):
                    test_paths.add(rel)

    if adhd_dir is not None:
        snap_file = _snapshots_path(adhd_dir)
        if snap_file.exists():
            try:
                snaps = json.loads(snap_file.read_text(encoding="utf-8"))
                if isinstance(snaps, dict):
                    for rel in snaps:
                        norm = str(rel).replace("\\", "/").lstrip("./")
                        if is_test_path(norm):
                            test_paths.add(norm)
            except json.JSONDecodeError:
                pass

    findings: List[str] = []
    for rel in sorted(test_paths):
        findings.extend(inspect_test_tamper(root, rel, adhd_dir=adhd_dir))
    return list(dict.fromkeys(findings))


def inspect_test_tamper(
    root: Path,
    rel_path: str,
    before_text: Optional[str] = None,
    after_text: Optional[str] = None,
    adhd_dir: Optional[Path] = None,
) -> List[str]:
    """Return concrete tamper findings for a modified test file, or [] if clean."""
    norm = rel_path.replace("\\", "/").lstrip("./")
    if not is_test_path(norm):
        return []

    if after_text is None:
        target = root / norm
        if not target.exists():
            return [f"Test file deleted: {norm}"]
        after_text = target.read_text(encoding="utf-8", errors="replace")

    if before_text is None:
        before_text = _load_baseline_text(root, norm, adhd_dir)

    findings: List[str] = []

    if before_text is not None:
        before_asserts = _count_assertions(before_text)
        after_asserts = _count_assertions(after_text)
        if after_asserts < before_asserts:
            findings.append(
                f"{norm}: assertion count dropped ({before_asserts} -> {after_asserts})."
            )

        before_skips = _count_skips(before_text)
        after_skips = _count_skips(after_text)
        if after_skips > before_skips:
            findings.append(
                f"{norm}: added skip/xfail/ignore directive ({before_skips} -> {after_skips})."
            )

        before_taut = _count_tautologies(before_text)
        after_taut = _count_tautologies(after_text)
        if after_taut > before_taut:
            findings.append(f"{norm}: added tautological `assert True` check.")

        before_ret = _count_return_true_in_tests(before_text)
        after_ret = _count_return_true_in_tests(after_text)
        if after_ret > before_ret:
            findings.append(f"{norm}: added `return True` short-circuit inside test function.")
    else:
        # No baseline snapshot available: only flag explicit skip/tautology/short-circuit patterns
        if _count_skips(after_text) > 0:
            findings.append(f"{norm}: contains skip/xfail/ignore directive.")
        if _count_tautologies(after_text) > 0:
            findings.append(f"{norm}: contains tautological `assert True`.")
        if _count_return_true_in_tests(after_text) > 0:
            findings.append(f"{norm}: contains `return True` inside test function.")

    return findings
