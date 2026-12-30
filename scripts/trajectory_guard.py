#!/usr/bin/env python3
"""Deterministic mid-trajectory loop, edit-thrash, and dead-end repeat guard.

Tracks a bounded rolling window (max 40 events) in `.adhd/.trajectory.json` with
zero wall-clock timestamps and strict one-shot debouncing per stuck streak.
Stdlib-only (Python 3.9+).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import log_reducer  # noqa: E402
import memory_store  # noqa: E402

MAX_EVENTS = 40
LOOP_THRESHOLD = 3
THRASH_THRESHOLD = 4
DEADEND_JACCARD_MIN = 0.6
DEADEND_MIN_SHARED = 3

STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "into", "not", "use",
    "using", "run", "test", "tests", "file", "files", "code", "fix", "add",
    "edit", "check", "update", "change", "return", "true", "false", "none",
}


def _state_path(adhd_dir: Path) -> Path:
    return adhd_dir / ".trajectory.json"


def _load_state(adhd_dir: Path) -> Dict[str, object]:
    p = _state_path(adhd_dir)
    if not p.exists():
        return {"events": [], "emitted": [], "interventions_count": 0}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"events": [], "emitted": [], "interventions_count": 0}
    if not isinstance(data, dict):
        return {"events": [], "emitted": [], "interventions_count": 0}
    events = data.get("events") if isinstance(data.get("events"), list) else []
    emitted = data.get("emitted") if isinstance(data.get("emitted"), list) else []
    count = int(data.get("interventions_count", 0) or 0)
    return {
        "events": [e for e in events if isinstance(e, dict)][-MAX_EVENTS:],
        "emitted": [str(x) for x in emitted],
        "interventions_count": count,
    }


def _save_state(adhd_dir: Path, state: Dict[str, object]) -> None:
    adhd_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "events": list(state.get("events", []))[-MAX_EVENTS:],
        "emitted": list(dict.fromkeys(str(x) for x in state.get("emitted", []))),
        "interventions_count": int(state.get("interventions_count", 0) or 0),
    }
    _state_path(adhd_dir).write_text(
        json.dumps(payload, indent=2) + "\n", encoding="utf-8"
    )


def _clean_tokens(text: str) -> Set[str]:
    return {
        tok
        for tok in memory_store._tokenize(text)
        if len(tok) >= 3 and tok not in STOPWORDS
    }


def _emit_once(state: Dict[str, object], key: str, message: str) -> Optional[str]:
    emitted = list(state.get("emitted", []))
    if key in emitted:
        return None
    emitted.append(key)
    state["emitted"] = emitted
    state["interventions_count"] = int(state.get("interventions_count", 0) or 0) + 1
    return message


def _check_deadend_with_state(
    adhd_dir: Path, state: Dict[str, object], action_text: str
) -> List[str]:
    if not action_text or not action_text.strip():
        return []
    action_tokens = _clean_tokens(action_text)
    if len(action_tokens) < DEADEND_MIN_SHARED:
        return []
    active_items, _ = memory_store.load_effective_items(adhd_dir, include_inactive=False)
    deadends = [i for i in active_items if i.get("kind") == "deadend"]
    if not deadends:
        return []

    notices: List[str] = []
    for item in deadends:
        de_tokens = _clean_tokens(str(item.get("text", "")))
        if len(de_tokens) < DEADEND_MIN_SHARED:
            continue
        shared = action_tokens & de_tokens
        if len(shared) < DEADEND_MIN_SHARED:
            continue
        union = action_tokens | de_tokens
        jaccard = len(shared) / max(1, len(union))
        if jaccard >= DEADEND_JACCARD_MIN:
            rid = str(item.get("id", "X?"))
            why = str(item.get("why", "")).strip()
            why_part = f" (why: {why})" if why else ""
            msg = (
                f"[ADHD DEADEND GUARD] Current action resembles logged dead end [{rid}]: "
                f"{item.get('text', '')}{why_part}. Confirm you are not retrying a ruled-out approach."
            )
            emitted = _emit_once(state, f"deadend:{rid}:1", msg)
            if emitted:
                notices.append(emitted)
    return notices


def check_deadend_repeat(adhd_dir: Path, action_text: str) -> List[str]:
    """Check if `action_text` strongly overlaps an active deadend item; debounced once per ID."""
    state = _load_state(adhd_dir)
    notices = _check_deadend_with_state(adhd_dir, state, action_text)
    if notices:
        _save_state(adhd_dir, state)
    return notices


def record_command(
    adhd_dir: Path,
    cmd: str,
    ok: bool,
    log_id: Optional[str] = None,
) -> List[str]:
    """Record a command execution event and return any debounced loop/deadend notices."""
    norm = log_reducer._normalize_command(cmd.strip().split()) if cmd.strip() else ""
    if not norm:
        return []
    state = _load_state(adhd_dir)
    events = list(state.get("events", []))
    events.append({"kind": "cmd", "target": norm, "ok": bool(ok), "sig": log_id or ""})
    state["events"] = events[-MAX_EVENTS:]

    notices: List[str] = []
    if ok:
        # Clear emitted loop guard for this command once it succeeds
        state["emitted"] = [
            k for k in state.get("emitted", []) if k != f"loop:{norm}:{LOOP_THRESHOLD}"
        ]
    else:
        streak = 0
        for ev in reversed(state["events"]):
            if ev.get("kind") != "cmd":
                continue
            if ev.get("target") == norm and not bool(ev.get("ok")):
                streak += 1
            else:
                break
        if streak >= LOOP_THRESHOLD:
            log_hint = f" (`adhd log {log_id}`)" if log_id else ""
            msg = (
                f"[ADHD LOOP GUARD] Command `{norm}` failed {LOOP_THRESHOLD}x consecutively"
                f"{log_hint}. Stop repeating the same fix: log why with `adhd deadend`, "
                "inspect raw output, or try a different hypothesis."
            )
            emitted = _emit_once(state, f"loop:{norm}:{LOOP_THRESHOLD}", msg)
            if emitted:
                notices.append(emitted)

    notices.extend(_check_deadend_with_state(adhd_dir, state, cmd))
    _save_state(adhd_dir, state)
    return notices


def record_edit(adhd_dir: Path, rel_path: str, text_hint: str = "") -> List[str]:
    """Record a file edit event and return any debounced thrash/deadend notices."""
    norm = rel_path.replace("\\", "/").lstrip("./")
    if not norm:
        return []
    state = _load_state(adhd_dir)
    events = list(state.get("events", []))
    events.append({"kind": "edit", "target": norm, "ok": True, "sig": ""})
    state["events"] = events[-MAX_EVENTS:]

    streak = 0
    for ev in reversed(state["events"]):
        if ev.get("kind") != "edit":
            continue
        if ev.get("target") == norm:
            streak += 1
        else:
            break

    notices: List[str] = []
    if streak >= THRASH_THRESHOLD:
        msg = (
            f"[ADHD DRIFT GUARD] `{norm}` edited {THRASH_THRESHOLD}x without a passing check. "
            f"Pause, re-read the failing error anchor, and check callers/callees via `adhd map --focus {norm}`."
        )
        emitted = _emit_once(state, f"thrash:{norm}:{THRASH_THRESHOLD}", msg)
        if emitted:
            notices.append(emitted)

    if text_hint:
        notices.extend(_check_deadend_with_state(adhd_dir, state, text_hint))

    _save_state(adhd_dir, state)
    return notices


def get_status(adhd_dir: Path) -> Dict[str, object]:
    """Return current trajectory guard state summary."""
    state = _load_state(adhd_dir)
    events = list(state.get("events", []))
    return {
        "event_count": len(events),
        "emitted": list(state.get("emitted", [])),
        "interventions_count": int(state.get("interventions_count", 0) or 0),
    }


def reset(adhd_dir: Path, *, keep_telemetry: bool = False) -> None:
    """Clear trajectory event streaks and emitted guards (optionally preserving intervention count)."""
    if keep_telemetry:
        prev = _load_state(adhd_dir)
        _save_state(
            adhd_dir,
            {
                "events": [],
                "emitted": [],
                "interventions_count": int(prev.get("interventions_count", 0) or 0),
            },
        )
        return
    p = _state_path(adhd_dir)
    if p.exists():
        try:
            p.unlink()
        except OSError:
            pass
