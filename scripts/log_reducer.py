#!/usr/bin/env python3
"""Anchor-preserving command runner (`adhd run`) and saved-log query tool (`adhd log`).

A short failing output is returned whole. A long one is cut down to the error and exception
lines, `file:line` references, assertion diffs, the end of the output and the summary, without
the passing noise and repeated stack frames. Lines are recognised by pattern, so an unusual tool
can still say something this misses: the raw log is always saved untouched under
`.adhd/logs/<id>.log`. Stdlib-only (Python 3.9+).
"""

from __future__ import annotations

import json
import re
import subprocess
import time
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Set, Tuple

import sys

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from token_budget import estimate_tokens  # noqa: E402

ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

ERROR_ANCHOR_PATTERNS = [
    re.compile(r"\b(FAIL|FAILED|ERROR|FATAL|PANIC|EXCEPTION)\b"),
    re.compile(
        r"\b(AssertionError|TypeError|ValueError|KeyError|AttributeError|"
        r"ImportError|ModuleNotFoundError|SyntaxError|RuntimeError|NameError|"
        r"ZeroDivisionError|IndexError|FileNotFoundError|TimeoutError)\b"
    ),
    # Any other `SomethingError: ...` or `SomethingException`, in any language.
    re.compile(r"\b[A-Z][A-Za-z0-9]*(?:Error|Exception)\b\s*(?:[:(\[]|$)"),
    re.compile(r"(?:^|[\s:])(?:fatal error|error|fatal|panic)(?:\[[^\]]+\])?:\s", re.IGNORECASE),
    re.compile(r"^\s*error (?:during|while|in)\b", re.IGNORECASE),
    re.compile(r"^\s*(?:Could not|Cannot|Can't|Failed to|Unable to)\s", re.IGNORECASE),
    re.compile(r"^(?:npm|pnpm|yarn)\s+(?:ERR!|error)\s", re.IGNORECASE),
    re.compile(
        r"^Undefined symbols\b|\bundefined reference to\b|\bsymbol\(s\) not found\b|"
        r"^duplicate symbol\b|^\s*\"[^\"]+\", referenced from:"
    ),
    re.compile(r"\b(?:Segmentation fault|Bus error|Abort trap|Killed: 9|core dumped)\b", re.IGNORECASE),
    re.compile(r"^\s*\S+ !== \S+\s*$"),
    re.compile(r"^Traceback \(most recent call last\):"),
    re.compile(r'^\s*File "[^"]+", line \d+'),
    re.compile(r"[A-Za-z0-9_./-]+\.[A-Za-z0-9]{1,8}:\d+(?::\d+)?"),
    re.compile(r"[A-Za-z0-9_./-]+\.[A-Za-z0-9]{1,8}\(\d+,\d+\):\s*error\b", re.IGNORECASE),
    re.compile(r"^\s*E\s{2,}"),
    re.compile(r"^\s*(?:expected|received|actual|got|want)\s*:", re.IGNORECASE),
    re.compile(r"^--- FAIL:"),
    re.compile(r"^error\[E\d+\]:"),
    re.compile(r"^\s*[✖✗✘×]\s"),
    re.compile(r"^\s*not ok\b"),
]

PASS_NOISE_PATTERNS = [
    re.compile(r"\bPASSED\b\s*(?:\[\s*\d+%\])?$"),
    re.compile(r"^ok\s+\S+\s+\d"),
    re.compile(r"^\s*ok\s+\d+\b"),
    re.compile(r"\.\.\.\s*ok$"),
    re.compile(r"^\s*[✓✔]\s"),
]

SUMMARY_PATTERNS = [
    re.compile(r"\b\d+\s+(?:passed|failed|skipped|errors?|warnings?)\b", re.IGNORECASE),
    re.compile(r"^(?:Ran \d+ tests?|OK|FAILED \(|Test Suites:|Tests:|PASS\b|FAIL\b)"),
    re.compile(r"^test result:"),
    re.compile(r"^Build (?:complete|failed)", re.IGNORECASE),
]

TRACEBACK_RE = re.compile(r"^(\s*)Traceback \(most recent call last\):")
MAX_EXCEPTION_LINES = 12

# A failing output this short is returned whole: cutting it saves nothing and can lose the cause.
SHORT_OUTPUT_TOKENS = 1000
TAIL_LINES = 10

WARNING_PATTERN = re.compile(r"\bwarning(?:\[[^\]]+\])?:", re.IGNORECASE)


def strip_ansi(text: str) -> str:
    return ANSI_RE.sub("", text)


def _is_anchor_line(line: str) -> bool:
    # Error anchors always win over pass-noise patterns (e.g. a diagnostic line
    # that happens to end with "PASSED" must never be dropped).
    return any(pat.search(line) for pat in ERROR_ANCHOR_PATTERNS)


def _exception_lines(lines: Sequence[str]) -> Set[int]:
    """Find the line that ends each Python traceback, with the rest of its message.

    That line names what went wrong, and its type can be anything (`shop.PaymentDeclined`),
    so it is found by its place: the first line after the frames that is not indented deeper.
    """
    found: Set[int] = set()
    for start, line in enumerate(lines):
        match = TRACEBACK_RE.match(line)
        if not match:
            continue
        indent = len(match.group(1))
        for idx in range(start + 1, len(lines)):
            text = lines[idx]
            if not text.strip() or len(text) - len(text.lstrip()) > indent:
                continue
            for message_idx in range(idx, min(len(lines), idx + MAX_EXCEPTION_LINES)):
                if not lines[message_idx].strip():
                    break
                found.add(message_idx)
            break
    return found


def _collapse_repeated(indexed_lines: Sequence[Tuple[int, str]]) -> List[Tuple[int, str, int]]:
    """Collapse consecutive duplicate lines (e.g. recursive stack frames) with repeat counts."""
    collapsed: List[Tuple[int, str, int]] = []
    for idx, text in indexed_lines:
        if collapsed and collapsed[-1][1] == text:
            prev_idx, prev_text, count = collapsed[-1]
            collapsed[-1] = (prev_idx, prev_text, count + 1)
        else:
            collapsed.append((idx, text, 1))
    return collapsed


def reduce_output(
    raw_output: str,
    exit_code: int,
    *,
    fmt: str = "concise",
    max_lines: int = 80,
    log_id: Optional[str] = None,
    duration_sec: Optional[float] = None,
) -> Dict[str, object]:
    """Reduce verbose command output to its error lines, `file:line` anchors, end and summary."""
    cleaned = strip_ansi(raw_output)
    lines = cleaned.splitlines()
    raw_tokens = estimate_tokens(cleaned)

    summary_lines: List[str] = []
    warning_lines: List[str] = []
    anchor_indices: List[int] = []
    context_indices = set()
    ctx_radius = 3 if fmt == "detailed" else 1
    exception_lines = _exception_lines(lines) if exit_code != 0 else set()

    for idx, line in enumerate(lines):
        if any(pat.search(line) for pat in SUMMARY_PATTERNS):
            summary_lines.append(line.rstrip())
        if WARNING_PATTERN.search(line):
            warning_lines.append(line.rstrip())
        if exit_code != 0 and (idx in exception_lines or _is_anchor_line(line)):
            anchor_indices.append(idx)
            for j in range(max(0, idx - ctx_radius), min(len(lines), idx + ctx_radius + 1)):
                if not any(p.search(lines[j]) for p in PASS_NOISE_PATTERNS):
                    context_indices.add(j)

    anchor_set = set(anchor_indices)
    out_lines: List[str] = []
    status = "OK" if exit_code == 0 else "FAIL"
    id_tag = f" id={log_id}" if log_id else ""
    dur_tag = f" | {duration_sec:.2f}s" if duration_sec is not None else ""
    out_lines.append(
        f"[adhd run{id_tag}] {status} (exit={exit_code}{dur_tag} | raw={len(lines)} lines)"
    )

    truncated = False
    whole = exit_code != 0 and len(lines) <= max_lines and raw_tokens <= SHORT_OUTPUT_TOKENS
    if whole:
        out_lines.extend(line.rstrip() for line in lines)
    elif exit_code == 0:
        dedup_summary = list(dict.fromkeys(summary_lines[-8:]))
        if dedup_summary:
            out_lines.append("Summary:")
            out_lines.extend(f"  {s}" for s in dedup_summary)
        else:
            tail = [ln.rstrip() for ln in lines if ln.strip()][-6:]
            if tail:
                out_lines.append("Tail:")
                out_lines.extend(f"  {ln}" for ln in tail)
        if warning_lines:
            uniq_warn = list(dict.fromkeys(warning_lines))
            cap = 15 if fmt == "detailed" else 5
            out_lines.append(f"Warnings ({len(uniq_warn)} unique, showing up to {cap}):")
            out_lines.extend(f"  {w}" for w in uniq_warn[:cap])
            if len(uniq_warn) > cap:
                truncated = True
    else:
        if anchor_indices:
            out_lines.append("Errors & Anchors:")
            # Always keep every anchor line; include context lines only within max_lines budget.
            budget_for_context = max(0, max_lines - len(anchor_set) - 10)
            chosen_indices = set(anchor_set)
            extra_ctx = [i for i in sorted(context_indices - anchor_set) if lines[i].strip()]
            if len(extra_ctx) > budget_for_context:
                truncated = True
                extra_ctx = extra_ctx[:budget_for_context]
            chosen_indices.update(extra_ctx)
            # Tools say the last word at the end, whatever words they use for it.
            last_lines = [i for i, line in enumerate(lines) if line.strip()][-TAIL_LINES:]
            chosen_indices.update(
                i for i in last_lines if not any(p.search(lines[i]) for p in PASS_NOISE_PATTERNS)
            )

            ordered = [(i, lines[i].rstrip()) for i in sorted(chosen_indices) if lines[i].strip()]
            collapsed = _collapse_repeated(ordered)
            prev_idx: Optional[int] = None
            for idx, text, count in collapsed:
                if prev_idx is not None and idx > prev_idx + 1:
                    out_lines.append("  ---")
                rep_suffix = f" (repeated {count}x)" if count > 1 else ""
                out_lines.append(f"  L{idx + 1}: {text}{rep_suffix}")
                prev_idx = idx
        else:
            tail = [ln.rstrip() for ln in lines if ln.strip()]
            cap = max(10, max_lines - 8)
            if len(tail) > cap:
                truncated = True
                tail = tail[-cap:]
            out_lines.append("Last output lines:")
            out_lines.extend(f"  {ln}" for ln in tail)

        if summary_lines:
            out_lines.append("Summary:")
            out_lines.extend(f"  {s}" for s in list(dict.fromkeys(summary_lines[-5:])))

    if truncated or (exit_code != 0 and not whole):
        if log_id:
            out_lines.append(
                f"Hint: inspect full log via `adhd log {log_id} --grep <pattern>` or `--lines A-B`."
            )

    final_text = "\n".join(out_lines) + "\n"
    if exit_code != 0 and not whole and estimate_tokens(final_text) >= raw_tokens:
        # Almost every line matters, so line numbers and separators would only add to it.
        final_text = "\n".join([out_lines[0], *(line.rstrip() for line in lines)]) + "\n"
    anchors_kept = sum(1 for idx in anchor_indices if lines[idx].rstrip() in final_text)
    reduced_tokens = estimate_tokens(final_text)
    return {
        "text": final_text,
        "raw_tokens": raw_tokens,
        "reduced_tokens": reduced_tokens,
        "anchors_found": len(anchor_indices),
        "anchors_kept": anchors_kept,
    }


def _logs_index_path(adhd_dir: Path) -> Path:
    return adhd_dir / "logs" / "index.json"


def _load_logs_index(adhd_dir: Path) -> Dict[str, object]:
    idx_path = _logs_index_path(adhd_dir)
    if not idx_path.exists():
        return {"counter": 0, "runs": []}
    try:
        data = json.loads(idx_path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("counter", 0)
            data.setdefault("runs", [])
            return data
    except json.JSONDecodeError:
        pass
    return {"counter": 0, "runs": []}


def _save_logs_index(adhd_dir: Path, data: Dict[str, object]) -> None:
    idx_path = _logs_index_path(adhd_dir)
    idx_path.parent.mkdir(parents=True, exist_ok=True)
    idx_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def run_tracked(
    adhd_dir: Path,
    cmd: Sequence[str],
    *,
    fmt: str = "concise",
    max_lines: int = 80,
    timeout: int = 300,
    cwd: Optional[Path] = None,
) -> Dict[str, object]:
    """Execute `cmd`, save raw output to `.adhd/logs/<id>.log`, and return reduced summary."""
    logs_dir = adhd_dir / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)

    index = _load_logs_index(adhd_dir)
    next_num = int(index.get("counter", 0)) + 1
    log_id = f"run-{next_num:04d}"
    log_path = logs_dir / f"{log_id}.log"

    start = time.monotonic()
    try:
        proc = subprocess.run(
            list(cmd),
            cwd=str(cwd) if cwd is not None else None,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=timeout,
            check=False,
        )
        raw_output = proc.stdout or ""
        exit_code = int(proc.returncode)
    except subprocess.TimeoutExpired as exc:
        out_part = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        raw_output = out_part + f"\nERROR: Command timed out after {timeout}s.\n"
        exit_code = 124
    except FileNotFoundError:
        raw_output = f"ERROR: Executable not found: {cmd[0]}\n"
        exit_code = 127

    duration = time.monotonic() - start
    log_path.write_text(raw_output, encoding="utf-8")

    reduced = reduce_output(
        raw_output,
        exit_code=exit_code,
        fmt=fmt,
        max_lines=max_lines,
        log_id=log_id,
        duration_sec=duration,
    )

    cmd_str = " ".join(cmd)
    runs = list(index.get("runs", []))
    runs.append(
        {
            "log_id": log_id,
            "cmd": cmd_str,
            "cmd_key": _normalize_command(cmd),
            "exit_code": exit_code,
            "raw_tokens": reduced["raw_tokens"],
            "reduced_tokens": reduced["reduced_tokens"],
        }
    )
    index["counter"] = next_num
    index["runs"] = runs[-200:]
    _save_logs_index(adhd_dir, index)

    return {
        "log_id": log_id,
        "exit_code": exit_code,
        "text": reduced["text"],
        "log_path": str(log_path),
        "raw_tokens": reduced["raw_tokens"],
        "reduced_tokens": reduced["reduced_tokens"],
        "anchors_found": reduced["anchors_found"],
        "anchors_kept": reduced["anchors_kept"],
    }


PYTHON_BIN_RE = re.compile(r"^python(?:\d+(?:\.\d+)?)?(?:\.exe)?$")


def _normalize_command(cmd: Sequence[str]) -> str:
    """Normalize equivalent Python invocations (binary alias, `-B`) into one key."""
    tokens = [str(t) for t in cmd]
    if tokens:
        base = Path(tokens[0]).name.lower()
        if PYTHON_BIN_RE.match(base):
            tokens = ["python"] + [t for t in tokens[1:] if t != "-B"]
    return " ".join(tokens)


def list_open_failures(adhd_dir: Path) -> List[Dict[str, object]]:
    """Return latest failing runs whose command has not subsequently passed."""
    index = _load_logs_index(adhd_dir)
    latest_by_cmd: Dict[str, Dict[str, object]] = {}
    for run in index.get("runs", []):
        if isinstance(run, dict) and run.get("cmd"):
            key = str(run.get("cmd_key") or _normalize_command(str(run["cmd"]).split()))
            latest_by_cmd[key] = run
    failures = [r for r in latest_by_cmd.values() if int(r.get("exit_code", 0)) != 0]
    failures.sort(key=lambda r: str(r.get("log_id", "")))
    return failures


def query_log(
    adhd_dir: Path,
    log_id: str,
    *,
    grep: Optional[str] = None,
    lines: Optional[Tuple[int, int]] = None,
    around: int = 2,
    fmt: str = "concise",
    max_lines: int = 60,
) -> str:
    """Query a saved raw log by regex pattern and/or 1-indexed line range."""
    log_path = adhd_dir / "logs" / f"{log_id}.log"
    if not log_path.exists():
        raise FileNotFoundError(f"Saved log not found: {log_path}")

    raw_lines = strip_ansi(log_path.read_text(encoding="utf-8", errors="replace")).splitlines()
    total = len(raw_lines)
    effective_cap = max_lines * 3 if fmt == "detailed" else max_lines

    if lines is not None:
        start_l = max(1, lines[0])
        end_l = min(total, lines[1])
        candidate_indices = list(range(start_l - 1, end_l))
    else:
        candidate_indices = list(range(total))

    if grep:
        pat = re.compile(grep, re.IGNORECASE)
        matched = set()
        for idx in candidate_indices:
            if pat.search(raw_lines[idx]):
                for j in range(max(0, idx - around), min(total, idx + around + 1)):
                    matched.add(j)
        selected = sorted(matched)
    else:
        selected = candidate_indices

    if not selected:
        return f"[adhd log {log_id}] No matching lines (total={total} lines).\n"

    truncated = len(selected) > effective_cap
    shown = selected[:effective_cap]
    out = [f"[adhd log {log_id}] showing {len(shown)} of {len(selected)} matched lines (total={total}):"]
    prev: Optional[int] = None
    for idx in shown:
        if prev is not None and idx > prev + 1:
            out.append("  ---")
        out.append(f"  L{idx + 1}: {raw_lines[idx].rstrip()}")
        prev = idx
    if truncated:
        last_line = shown[-1] + 1
        out.append(
            f"Hint: truncated to {effective_cap} lines; continue with "
            f"`adhd log {log_id} --lines {last_line + 1}-{min(total, last_line + effective_cap)}` "
            "or narrow with `--grep <pattern>`."
        )
    return "\n".join(out) + "\n"
