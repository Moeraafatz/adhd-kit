#!/usr/bin/env python3
"""Contract checklist, code-pack verifier auto-detection, rules enforcement, and `adhd check`.

Only `run_check` can mark a contract item `passes: true`, storing verifiable evidence
(log id, timestamp, workspace fingerprint hash, rules_passed). Stdlib-only (Python 3.9+).
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import log_reducer  # noqa: E402
import tamper_guard  # noqa: E402
import trajectory_guard  # noqa: E402

VALID_EFFORTS = ("low", "high")

IGNORE_DIRS = {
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
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
}


# Reported for a verifier that ran but found no tests (pytest's own exit code for this).
NO_TESTS_EXIT_CODE = 5

ZERO_TESTS_RE = re.compile(
    r"^Ran 0 tests\b|"  # unittest before Python 3.12 exits 0 here
    r"\[no tests to run\]|\[no test files\]|"  # go
    r"\bExecuted 0 tests\b|\bTest run with 0 tests\b|"  # swift
    r"^running 0 tests\s*$|"  # cargo
    r"^No test(?:s| files) found\b",  # jest, vitest
    re.MULTILINE,
)
SOME_TESTS_RE = re.compile(
    r"^Ran [1-9]\d* tests?\b|"
    r"^ok\s+\S+\s+(?!.*\[no tests to run\])|"
    r"\bExecuted [1-9]\d* tests?\b|\bTest run with [1-9]\d* tests?\b|"
    r"^running [1-9]\d* tests?\s*$|"
    r"\b[1-9]\d* passed\b",
    re.MULTILINE,
)


def ran_no_tests(output: str) -> bool:
    """True when a test runner reports success without having run a single test."""
    return bool(ZERO_TESTS_RE.search(output)) and not SOME_TESTS_RE.search(output)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def detect_verifiers(root: Path) -> Dict[str, Dict[str, object]]:
    """Auto-detect common code-pack test, lint, and typecheck commands."""
    root = root.resolve()
    verifiers: Dict[str, Dict[str, object]] = {}

    # A `tests` folder alone proves nothing: Swift, Go and Rust projects have one too.
    has_py_tests = any(root.glob("test_*.py")) or any((root / "tests").rglob("test*.py"))
    pyproject = root / "pyproject.toml"
    pyproject_text = pyproject.read_text(encoding="utf-8", errors="replace") if pyproject.exists() else ""

    if has_py_tests or (root / "pytest.ini").exists() or "pytest" in pyproject_text:
        if "pytest" in pyproject_text or (root / "pytest.ini").exists():
            verifiers["tests"] = {"cmd": [sys.executable, "-B", "-m", "pytest"], "filter_flag": "-k"}
        else:
            verifiers["tests"] = {
                "cmd": [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-v"],
                "filter_flag": "-k",
            }

    if (root / "ruff.toml").exists() or "[tool.ruff" in pyproject_text:
        verifiers["ruff"] = {"cmd": ["ruff", "check", "."]}
    if (root / "mypy.ini").exists() or "[tool.mypy" in pyproject_text:
        verifiers["mypy"] = {"cmd": ["mypy", "."]}

    pkg_json = root / "package.json"
    if pkg_json.exists():
        try:
            pkg = json.loads(pkg_json.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pkg = {}
        scripts = pkg.get("scripts", {}) if isinstance(pkg, dict) else {}
        runner = "pnpm" if (root / "pnpm-lock.yaml").exists() else "npm"
        if isinstance(scripts, dict) and "test" in scripts:
            verifiers["node_test"] = {"cmd": [runner, "test"]}
            verifiers.setdefault("tests", {"cmd": [runner, "test"]})
        if isinstance(scripts, dict) and "lint" in scripts:
            verifiers["eslint"] = {"cmd": [runner, "run", "lint"]}
        elif any((root / cfg).exists() for cfg in (".eslintrc", ".eslintrc.json", "eslint.config.js", "eslint.config.mjs")):
            verifiers["eslint"] = {"cmd": ["npx", "eslint", "."]}

    if (root / "tsconfig.json").exists():
        verifiers["tsc"] = {"cmd": ["npx", "tsc", "--noEmit"]}

    if (root / "go.mod").exists():
        verifiers["go_test"] = {"cmd": ["go", "test", "./..."], "filter_flag": "-run"}
        verifiers.setdefault("tests", {"cmd": ["go", "test", "./..."], "filter_flag": "-run"})

    if (root / "Cargo.toml").exists():
        verifiers["cargo_test"] = {"cmd": ["cargo", "test"]}
        verifiers.setdefault("tests", {"cmd": ["cargo", "test"]})

    if (root / "Package.swift").exists():
        verifiers["swift_test"] = {"cmd": ["swift", "test"], "filter_flag": "--filter"}
        verifiers.setdefault("tests", {"cmd": ["swift", "test"], "filter_flag": "--filter"})

    if (root / "design-tokens.json").exists():
        verifiers["visual_tokens"] = {
            "cmd": [sys.executable, "-B", str(SCRIPT_DIR / "visual_pack.py"), "lint"]
        }
    if (root / ".adhd" / "asset-manifest.json").exists():
        verifiers["visual_assets"] = {
            "cmd": [sys.executable, "-B", str(SCRIPT_DIR / "visual_pack.py"), "verify"]
        }

    return verifiers


def write_default_verifiers(root: Path, adhd_dir: Path) -> Dict[str, Dict[str, object]]:
    """Detect verifiers and write `.adhd/verifiers.json` if not already customized."""
    adhd_dir.mkdir(parents=True, exist_ok=True)
    vpath = adhd_dir / "verifiers.json"
    detected = detect_verifiers(root)
    if not vpath.exists():
        vpath.write_text(json.dumps(detected, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return detected
    try:
        existing = json.loads(vpath.read_text(encoding="utf-8"))
        if isinstance(existing, dict):
            return existing
    except json.JSONDecodeError:
        pass
    vpath.write_text(json.dumps(detected, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return detected


def _load_verifiers(adhd_dir: Path) -> Dict[str, Dict[str, object]]:
    vpath = adhd_dir / "verifiers.json"
    if not vpath.exists():
        return {}
    try:
        data = json.loads(vpath.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def _contract_path(adhd_dir: Path) -> Path:
    return adhd_dir / "contract.json"


def load_contract(adhd_dir: Path) -> List[Dict[str, object]]:
    cpath = _contract_path(adhd_dir)
    if not cpath.exists():
        return []
    try:
        data = json.loads(cpath.read_text(encoding="utf-8"))
        items = data.get("items", []) if isinstance(data, dict) else []
        return [i for i in items if isinstance(i, dict)]
    except json.JSONDecodeError:
        return []


def _save_contract(adhd_dir: Path, items: List[Dict[str, object]]) -> None:
    adhd_dir.mkdir(parents=True, exist_ok=True)
    _contract_path(adhd_dir).write_text(
        json.dumps({"items": items}, indent=2) + "\n", encoding="utf-8"
    )


def add_contract_item(
    adhd_dir: Path,
    desc: str,
    verify: Sequence[str],
    effort: str = "low",
    item_id: Optional[str] = None,
) -> Dict[str, object]:
    """Append a testable contract item; always starts with passes=False and evidence=None."""
    if effort not in VALID_EFFORTS:
        raise ValueError(f"Invalid effort {effort!r}; expected one of {VALID_EFFORTS}")
    items = load_contract(adhd_dir)
    if item_id:
        cid = item_id.strip()
    else:
        max_n = 0
        for existing in items:
            m = re.match(r"^F(\d+)$", str(existing.get("id", "")))
            if m:
                max_n = max(max_n, int(m.group(1)))
        cid = f"F{max_n + 1}"

    item: Dict[str, object] = {
        "id": cid,
        "desc": desc.strip(),
        "verify": [v.strip() for v in verify if v.strip()],
        "effort": effort,
        "passes": False,
        "evidence": None,
    }
    items.append(item)
    _save_contract(adhd_dir, items)
    return item


def compute_workspace_fingerprint(root: Path) -> Dict[str, str]:
    """Return sorted `{rel_path: sha256}` across tracked workspace files (git-optional)."""
    root = root.resolve()
    rel_paths: List[str] = []

    if (root / ".git").exists():
        proc = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-co", "--exclude-standard"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
        )
        if proc.returncode == 0:
            rel_paths = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]

    if not rel_paths:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if d not in IGNORE_DIRS)
            for fname in sorted(filenames):
                fpath = Path(dirpath) / fname
                rel = str(fpath.relative_to(root)).replace(os.sep, "/")
                rel_paths.append(rel)

    fingerprint: Dict[str, str] = {}
    for rel in sorted(set(rel_paths)):
        norm = rel.replace("\\", "/")
        parts = norm.split("/")
        if any(p in IGNORE_DIRS for p in parts):
            continue
        fpath = root / norm
        if not fpath.is_file():
            continue
        try:
            if fpath.stat().st_size > 2 * 1024 * 1024:
                continue
            digest = hashlib.sha256(fpath.read_bytes()).hexdigest()[:16]
            fingerprint[norm] = digest
        except OSError:
            continue
    return fingerprint


def _fingerprint_digest(fp: Dict[str, str]) -> str:
    encoded = json.dumps(fp, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:16]


def _last_check_path(adhd_dir: Path) -> Path:
    return adhd_dir / ".last_check.json"


def has_changes_since_check(root: Path, adhd_dir: Path) -> Tuple[bool, List[str]]:
    """Compare current workspace fingerprint against `.adhd/.last_check.json`."""
    current = compute_workspace_fingerprint(root)
    lc_path = _last_check_path(adhd_dir)
    if not lc_path.exists():
        return (len(current) > 0, sorted(current.keys()))
    try:
        prev_data = json.loads(lc_path.read_text(encoding="utf-8"))
        prev_fp = prev_data.get("fingerprint", {}) if isinstance(prev_data, dict) else {}
    except json.JSONDecodeError:
        return (len(current) > 0, sorted(current.keys()))

    changed: List[str] = []
    for path in sorted(set(current.keys()) | set(prev_fp.keys())):
        if current.get(path) != prev_fp.get(path):
            changed.append(path)
    return (len(changed) > 0, changed)


def unreported_failure(adhd_dir: Path) -> Optional[str]:
    """Say why the last check was not OK, once per check; None when it was OK or already said."""
    lc_path = _last_check_path(adhd_dir)
    try:
        last = json.loads(lc_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(last, dict) or last.get("ok") is not False or last.get("reported"):
        return None
    last["reported"] = True
    try:
        lc_path.write_text(json.dumps(last, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass
    if last.get("nothing_checked"):
        return (
            "The last `adhd check` found no tests, so nothing was checked. "
            "Add a verifier, or tell the user plainly that nothing was tested."
        )
    failed = ", ".join(str(f) for f in (last.get("failed") or []))
    return (
        f"The last `adhd check` failed{f' ({failed})' if failed else ''}. "
        "Fix it and check again, or tell the user plainly that it still fails."
    )


def _load_rules(adhd_dir: Path) -> List[Dict[str, object]]:
    rules_path = adhd_dir / "rules.json"
    if not rules_path.exists():
        return []
    try:
        data = json.loads(rules_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    rules = data.get("rules", []) if isinstance(data, dict) else []
    return [r for r in rules if isinstance(r, dict) and r.get("pattern")]


def _run_promoted_rules(root: Path, adhd_dir: Path) -> List[str]:
    rules = _load_rules(adhd_dir)
    if not rules:
        return []

    violations: List[str] = []
    fp = compute_workspace_fingerprint(root)
    for rule in rules:
        pattern = str(rule.get("pattern", ""))
        glob_pat = str(rule.get("glob", "*"))
        message = str(rule.get("message", "Rule violation"))
        rule_id = str(rule.get("id", "R?"))
        try:
            rx = re.compile(pattern)
        except re.error:
            continue
        for rel in fp:
            if not (fnmatch.fnmatch(rel, glob_pat) or fnmatch.fnmatch(Path(rel).name, glob_pat)):
                continue
            fpath = root / rel
            try:
                text = fpath.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for lineno, line in enumerate(text.splitlines(), 1):
                if rx.search(line):
                    violations.append(f"[{rule_id}] {rel}:{lineno}: {message}")
                    break
    return violations


def _resolve_verifier_cmd(
    spec: str, verifiers: Dict[str, Dict[str, object]]
) -> Optional[List[str]]:
    if ":" in spec:
        name, arg = spec.split(":", 1)
    else:
        name, arg = spec, None
    entry = verifiers.get(name)
    if not isinstance(entry, dict):
        return None
    base_cmd = [str(x) for x in entry.get("cmd", [])]
    if not base_cmd:
        return None
    if arg:
        flag = entry.get("filter_flag")
        if not flag and "unittest" in base_cmd:
            # unittest discover filters test names with `-k` (not a start dir).
            flag = "-k"
        if flag:
            return [*base_cmd, str(flag), arg]
        return [*base_cmd, arg]
    return base_cmd


def _run_verifier(work_root: Path, adhd_dir: Path, spec: str, cmd: Sequence[str]) -> Dict[str, object]:
    """Run one verifier; a success that ran no tests at all counts as a failure."""
    res = log_reducer.run_tracked(adhd_dir, cmd, cwd=work_root)
    exit_code, text = int(res["exit_code"]), str(res["text"])
    if exit_code == 0:
        raw = Path(str(res["log_path"])).read_text(encoding="utf-8", errors="replace")
        if ran_no_tests(log_reducer.strip_ansi(raw)):
            exit_code = NO_TESTS_EXIT_CODE
            text += f"Verifier {spec!r} finished, but no tests were run. Check its name or filter.\n"
    return {"spec": spec, "exit_code": exit_code, "log_id": res["log_id"], "text": text}


def _run_item_verifiers(
    work_root: Path,
    adhd_dir: Path,
    item: Dict[str, object],
    verifiers: Dict[str, Dict[str, object]],
) -> Tuple[bool, List[Dict[str, object]]]:
    specs = [str(v) for v in (item.get("verify") or [])]
    if not specs:
        return False, [{"spec": "(none)", "exit_code": 1, "text": "No verifiers configured."}]
    runs: List[Dict[str, object]] = []
    all_ok = True
    for spec in specs:
        cmd = _resolve_verifier_cmd(spec, verifiers)
        if cmd is None:
            all_ok = False
            runs.append(
                {
                    "spec": spec,
                    "exit_code": 2,
                    "log_id": None,
                    "text": f"Unknown verifier {spec!r} (not in .adhd/verifiers.json).",
                }
            )
            continue
        run = _run_verifier(work_root, adhd_dir, spec, cmd)
        runs.append(run)
        if run["exit_code"] != 0:
            all_ok = False
    return all_ok, runs


def run_check(
    root: Path,
    adhd_dir: Path,
    item_id: Optional[str] = None,
    candidates: Optional[Sequence[Path]] = None,
    accept_test_changes: bool = False,
) -> Dict[str, object]:
    """Run verifiers, test-tamper guard, and promoted rules, updating `passes` + `evidence`."""
    root = root.resolve()
    items = load_contract(adhd_dir)
    verifiers = _load_verifiers(adhd_dir)
    if not verifiers:
        verifiers = detect_verifiers(root)

    targets = [i for i in items if item_id is None or i.get("id") == item_id]
    if item_id is not None and not targets:
        return {
            "ok": False,
            "error": f"Contract item not found: {item_id}",
            "items": [],
            "rule_violations": [],
            "tamper_violations": [],
        }

    # Best-of-N candidate evaluation mode
    if candidates:
        cand_results: List[Dict[str, object]] = []
        any_passed = False
        # Candidate runs use isolated log directories so failures never pollute
        # the main workspace's open-failure list.
        with tempfile.TemporaryDirectory() as cand_tmp:
            for idx, cpath in enumerate(candidates):
                croot = Path(cpath).resolve()
                c_adhd_dir = Path(cand_tmp) / f"cand-{idx}"
                c_violations = _run_promoted_rules(croot, adhd_dir)
                c_tamper = (
                    []
                    if accept_test_changes
                    else tamper_guard.inspect_workspace_tamper(croot, adhd_dir=adhd_dir)
                )
                c_ok = len(c_violations) == 0 and len(c_tamper) == 0
                c_runs: List[Dict[str, object]] = []
                if targets:
                    for item in targets:
                        ok_i, runs_i = _run_item_verifiers(croot, c_adhd_dir, item, verifiers)
                        c_runs.extend(runs_i)
                        if not ok_i:
                            c_ok = False
                elif "tests" in verifiers:
                    run = _run_verifier(
                        croot, c_adhd_dir, "tests", [str(x) for x in verifiers["tests"]["cmd"]]
                    )
                    c_runs.append(run)
                    if run["exit_code"] != 0:
                        c_ok = False
                elif not _load_rules(adhd_dir):
                    c_ok = False  # Nothing was checked, so nothing passed.
                if c_ok:
                    any_passed = True
                cand_results.append(
                    {
                        "candidate": str(cpath),
                        "ok": c_ok,
                        "rule_violations": c_violations,
                        "tamper_violations": c_tamper,
                        "runs": c_runs,
                    }
                )
        return {"ok": any_passed, "candidates": cand_results, "rule_violations": [], "tamper_violations": []}

    rule_violations = _run_promoted_rules(root, adhd_dir)
    rules_passed = len(rule_violations) == 0
    fp = compute_workspace_fingerprint(root)
    tamper_violations = (
        []
        if accept_test_changes
        else tamper_guard.inspect_workspace_tamper(
            root, adhd_dir=adhd_dir, tracked_paths=list(fp.keys())
        )
    )
    tamper_passed = len(tamper_violations) == 0
    diff_sha = _fingerprint_digest(fp)
    now = _utc_now()

    item_reports: List[Dict[str, object]] = []
    overall_ok = rules_passed and tamper_passed

    if not targets:
        # No contract items yet: run default `tests` verifier if present
        if "tests" in verifiers:
            run = _run_verifier(root, adhd_dir, "tests", [str(x) for x in verifiers["tests"]["cmd"]])
            if run["exit_code"] != 0:
                overall_ok = False
            item_reports.append({"id": "(default)", "ok": run["exit_code"] == 0, "runs": [run]})
    else:
        for item in targets:
            v_ok, runs = _run_item_verifiers(root, adhd_dir, item, verifiers)
            passed = bool(v_ok and rules_passed and tamper_passed)
            last_log_id = runs[-1].get("log_id") if runs else None
            item["passes"] = passed
            item["evidence"] = {
                "log_id": last_log_id,
                "timestamp": now,
                "diff_sha": diff_sha,
                "rules_passed": rules_passed,
                "tamper_passed": tamper_passed,
            }
            if not passed:
                overall_ok = False
            item_reports.append({"id": item["id"], "ok": passed, "runs": runs})
        _save_contract(adhd_dir, items)

    nothing_checked = not item_reports and not _load_rules(adhd_dir)
    if nothing_checked:
        overall_ok = False

    failed = ["tests" if r["id"] == "(default)" else str(r["id"]) for r in item_reports if not r["ok"]]
    if not rules_passed:
        failed.append("promoted rules")
    if not tamper_passed:
        failed.append("test-tamper guard")
    _last_check_path(adhd_dir).write_text(
        json.dumps(
            {
                "timestamp": now,
                "fingerprint": fp,
                "ok": overall_ok,
                "failed": failed,
                "nothing_checked": nothing_checked,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    if overall_ok:
        tamper_guard.snapshot_test_files(root, adhd_dir)
        trajectory_guard.reset(adhd_dir, keep_telemetry=True)

    return {
        "ok": overall_ok,
        "items": item_reports,
        "rule_violations": rule_violations,
        "tamper_violations": tamper_violations,
        "nothing_checked": nothing_checked,
        "diff_sha": diff_sha,
    }
