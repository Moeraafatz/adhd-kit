#!/usr/bin/env python3
"""Multi-host lifecycle hooks (Claude Code, Antigravity & OpenAI Codex CLI) and non-destructive config mergers.

Dormancy guarantee: every event walks up from `cwd` / `workspacePaths[0]` for `.adhd/`.
If absent, exits 0 immediately (`{}` for Antigravity/Codex, empty stdout for Claude Code)
without creating files or blocking unrelated workspaces.

Stdlib-only (Python 3.9+).
"""

from __future__ import annotations

import json
import re
import shlex
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import brief  # noqa: E402
import contract  # noqa: E402
import log_reducer  # noqa: E402
import memory_store  # noqa: E402
import tamper_guard  # noqa: E402
import trajectory_guard  # noqa: E402

DEFAULT_WORKSPACE_CONFIG: Dict[str, object] = {
    "brief_mode": "auto",
    "session_start_brief": True,
    "pretool_reducer": True,
    "loop_guard": True,
    "tamper_guard": True,
    "precompact_hook": True,
    "stop_gate": True,
}


def load_workspace_config(adhd_dir: Path) -> Dict[str, object]:
    """Load optional `.adhd/config.json` feature toggles; fail safe to defaults on malformed JSON."""
    cfg = dict(DEFAULT_WORKSPACE_CONFIG)
    cfg_path = adhd_dir / "config.json"
    if not cfg_path.exists():
        return cfg
    try:
        loaded = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return cfg
    if not isinstance(loaded, dict):
        return cfg
    if loaded.get("brief_mode") in brief.VALID_BRIEF_MODES:
        cfg["brief_mode"] = str(loaded["brief_mode"])
    for key in (
        "session_start_brief",
        "pretool_reducer",
        "loop_guard",
        "tamper_guard",
        "precompact_hook",
        "stop_gate",
    ):
        if isinstance(loaded.get(key), bool):
            cfg[key] = bool(loaded[key])
    return cfg

COMPOUND_SHELL_RE = re.compile(r"[|;&><`]|&&|\|\||\$\(|[\r\n]")
ALREADY_WRAPPED_RE = re.compile(r"\badhd(?:\.py)?\s+run\b")

TEST_BUILD_PREFIX_RE = re.compile(
    r"^\s*(?:"
    r"pytest\b|"
    r"python3?\s+-m\s+(?:pytest|unittest)\b|"
    r"(?:npm|pnpm|yarn)\s+(?:test|run\s+(?:test|lint|build|typecheck))\b|"
    r"npx\s+(?:tsc|eslint|vitest|jest)\b|"
    r"(?:tsc|eslint|ruff|mypy|vitest|jest)\b|"
    r"go\s+test\b|"
    r"cargo\s+(?:test|check|clippy)\b|"
    r"swift\s+test\b"
    r")"
)

TEST_RUNNER_ANYWHERE_RE = re.compile(
    r"\b(?:pytest|unittest|npm\s+test|pnpm\s+test|cargo\s+test|go\s+test|swift\s+test|vitest|jest|eslint|ruff|mypy|tsc)\b"
)


# Claude Code permission modes that refuse a command a hook has changed, instead of asking.
NO_REWRITE_MODES = {"auto", "dontAsk"}


class ConfigError(ValueError):
    """A host settings file that cannot be read safely; it is never written to."""


def is_rewritable_test_command(cmd: str) -> bool:
    """Return True only for single, unwrapped test/build commands safe to wrap with `adhd run`."""
    stripped = cmd.strip()
    if not stripped:
        return False
    if ALREADY_WRAPPED_RE.search(stripped):
        return False
    if COMPOUND_SHELL_RE.search(stripped):
        return False
    # Skip leading env assignments (e.g. `FOO=1 pytest`) to avoid breaking shell env syntax
    if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", stripped):
        return False
    return bool(TEST_BUILD_PREFIX_RE.match(stripped))


def _detect_host(payload: Dict[str, object], explicit_host: Optional[str]) -> str:
    if explicit_host in {"claude", "antigravity", "codex"}:
        return explicit_host
    if "workspacePaths" in payload or "hookEventName" in payload or "toolCall" in payload:
        return "antigravity"
    return "claude"


def _empty_for(host: str) -> Tuple[int, str]:
    return (0, "{}") if host in {"antigravity", "codex"} else (0, "")


def _resolve_workspace_root(payload: Dict[str, object]) -> Optional[Path]:
    candidates: List[Path] = []
    cwd_val = payload.get("cwd")
    if isinstance(cwd_val, str) and cwd_val.strip():
        candidates.append(Path(cwd_val))
    ws_paths = payload.get("workspacePaths")
    if isinstance(ws_paths, list):
        for p in ws_paths:
            if isinstance(p, str) and p.strip():
                candidates.append(Path(p))
    for start in candidates:
        found = memory_store.find_adhd_root(start)
        if found is not None:
            return found
    return None


def _default_adhd_bin(root: Path, adhd_bin: Optional[Path]) -> Path:
    proj = root / ".adhd" / "bin" / "adhd.py"
    if proj.exists():
        return proj
    if adhd_bin is not None:
        return adhd_bin
    return SCRIPT_DIR / "adhd.py"


def _wrapped_command(bin_path: Path, cmd: str) -> str:
    return f"python3 {shlex.quote(str(bin_path))} run -- {cmd.strip()}"


def _has_open_failure_or_failing_contract(adhd_dir: Path) -> bool:
    items = contract.load_contract(adhd_dir)
    if any(not bool(i.get("passes")) for i in items):
        return True
    return len(log_reducer.list_open_failures(adhd_dir)) > 0


def _pending_notices_path(adhd_dir: Path) -> Path:
    return adhd_dir / ".pending_notices.json"


def _queue_pending_notices(adhd_dir: Path, notices: List[str]) -> None:
    if not notices:
        return
    p = _pending_notices_path(adhd_dir)
    existing: List[str] = []
    if p.exists():
        try:
            loaded = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                existing = [str(x) for x in loaded]
        except json.JSONDecodeError:
            pass
    merged = list(dict.fromkeys([*existing, *notices]))
    p.write_text(json.dumps(merged, indent=2) + "\n", encoding="utf-8")


def _flush_pending_notices(adhd_dir: Path) -> List[str]:
    p = _pending_notices_path(adhd_dir)
    if not p.exists():
        return []
    try:
        loaded = json.loads(p.read_text(encoding="utf-8"))
        notices = [str(x) for x in loaded] if isinstance(loaded, list) else []
    except json.JSONDecodeError:
        notices = []
    try:
        p.unlink()
    except OSError:
        pass
    return notices


CODEX_PATCH_PATH_RE = re.compile(
    r"^\*\*\* (?:Update|Add|Delete) File:\s*(.+?)\s*$|^\*\*\* Move to:\s*(.+?)\s*$",
    re.MULTILINE,
)


def _extract_edited_paths(payload: Dict[str, object], host: str) -> List[str]:
    paths: List[str] = []
    if host == "antigravity":
        tc = payload.get("toolCall")
        args = tc.get("args", {}) if isinstance(tc, dict) else {}
        if isinstance(args, dict):
            for key in ("Path", "path", "TargetFile", "file_path"):
                if isinstance(args.get(key), str) and args[key]:
                    paths.append(str(args[key]))
                    break
    else:
        ti = payload.get("tool_input")
        if isinstance(ti, dict):
            if host == "codex":
                patch_text = ti.get("command")
                if isinstance(patch_text, str):
                    for match in CODEX_PATCH_PATH_RE.finditer(patch_text):
                        path = (match.group(1) or match.group(2) or "").strip()
                        if path and path not in paths:
                            paths.append(path)
            for key in ("file_path", "path", "Path"):
                if isinstance(ti.get(key), str) and ti[key]:
                    if str(ti[key]) not in paths:
                        paths.append(str(ti[key]))
                    break
    return paths


def _extract_edited_path(payload: Dict[str, object], host: str) -> Optional[str]:
    paths = _extract_edited_paths(payload, host)
    return paths[0] if paths else None


def _rel_to_root(root: Path, raw_path: str) -> str:
    p = Path(raw_path)
    if p.is_absolute():
        try:
            return str(p.resolve().relative_to(root.resolve())).replace("\\", "/")
        except ValueError:
            return raw_path.replace("\\", "/")
    return raw_path.replace("\\", "/").lstrip("./")


def _extract_command_info(
    payload: Dict[str, object], host: str, adhd_dir: Path
) -> Tuple[Optional[str], bool, Optional[str]]:
    """Extract (command, ok, log_id) from PostToolUse payload for Bash / run_command events."""
    cmd = ""
    ok = True
    log_id: Optional[str] = None
    if host == "antigravity":
        tc = payload.get("toolCall")
        name = str(tc.get("name", "")) if isinstance(tc, dict) else ""
        args = tc.get("args", {}) if isinstance(tc, dict) else {}
        if name != "run_command" or not isinstance(args, dict):
            return None, True, None
        cmd = str(args.get("CommandLine", "")).strip()
        tr = payload.get("toolResult") or payload.get("tool_response") or {}
    else:
        tool_name = str(payload.get("tool_name", ""))
        ti = payload.get("tool_input")
        if tool_name != "Bash" or not isinstance(ti, dict):
            return None, True, None
        cmd = str(ti.get("command", "")).strip()
        tr = payload.get("tool_response") or {}

    if not cmd:
        return None, True, None

    if isinstance(tr, dict):
        for key in ("exit_code", "exitCode", "returncode", "return_code"):
            if isinstance(tr.get(key), int):
                ok = int(tr[key]) == 0
                break
        else:
            if isinstance(tr.get("ok"), bool):
                ok = bool(tr["ok"])
            elif isinstance(tr.get("is_error"), bool):
                ok = not bool(tr["is_error"])
        text_blob = " ".join(str(tr.get(k, "")) for k in ("stdout", "stderr", "output", "text"))
        m = re.search(r"\[adhd run id=(run-\d+)\]\s+(OK|FAIL)", text_blob)
        if m:
            log_id = m.group(1)
            ok = m.group(2) == "OK"
    elif isinstance(tr, str):
        m = re.search(r"\[adhd run id=(run-\d+)\]\s+(OK|FAIL)", tr)
        if m:
            log_id = m.group(1)
            ok = m.group(2) == "OK"

    # Unwrap `python3 ... adhd.py run -- <cmd>` so loop guard tracks the underlying command
    if ALREADY_WRAPPED_RE.search(cmd) and " -- " in cmd:
        cmd = cmd.split(" -- ", 1)[1].strip()
        if log_id is None:
            idx = log_reducer._load_logs_index(adhd_dir)
            runs = idx.get("runs", [])
            if isinstance(runs, list) and runs:
                last = runs[-1]
                if isinstance(last, dict):
                    log_id = str(last.get("log_id", "")) or None
                    ok = int(last.get("exit_code", 0)) == 0
    return cmd, ok, log_id


def _extract_edit_hint(payload: Dict[str, object], host: str) -> str:
    if host == "antigravity":
        tc = payload.get("toolCall")
        args = tc.get("args", {}) if isinstance(tc, dict) else {}
        if isinstance(args, dict):
            return " ".join(
                str(args.get(k, "")) for k in ("Replacement", "Content") if isinstance(args.get(k), str)
            )[:1200]
        return ""
    ti = payload.get("tool_input")
    if isinstance(ti, dict):
        return " ".join(
            str(ti.get(k, ""))
            for k in ("new_string", "content", "command")
            if isinstance(ti.get(k), str)
        )[:1200]
    return ""


def handle_hook_event(
    event: str,
    payload_raw: str,
    *,
    host: Optional[str] = None,
    adhd_bin: Optional[Path] = None,
) -> Tuple[int, str]:
    """Process one hook event payload; fails open on malformed input and stays dormant without `.adhd/`."""
    fallback_host = host if host in {"claude", "antigravity", "codex"} else "claude"
    if not payload_raw or not payload_raw.strip():
        return _empty_for(fallback_host)
    try:
        payload = json.loads(payload_raw)
    except json.JSONDecodeError:
        return _empty_for(fallback_host)
    if not isinstance(payload, dict):
        return _empty_for(fallback_host)

    resolved_host = _detect_host(payload, host)
    root = _resolve_workspace_root(payload)
    if root is None:
        return _empty_for(resolved_host)

    adhd_dir = root / ".adhd"
    bin_path = _default_adhd_bin(root, adhd_bin)
    cfg = load_workspace_config(adhd_dir)

    if event == "SessionStart":
        if not bool(cfg["session_start_brief"]):
            return _empty_for(resolved_host)
        session_source = payload.get("source")
        brief_res = brief.render_brief(
            root,
            adhd_dir,
            mode=str(cfg["brief_mode"]),
            session_source=str(session_source) if isinstance(session_source, str) else None,
        )
        brief_text = str(brief_res["text"])
        if resolved_host == "antigravity":
            return 0, json.dumps(
                {"injectSteps": [{"systemMessage": {"systemMessage": brief_text}}]}
            )
        return 0, json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "SessionStart",
                    "additionalContext": brief_text,
                }
            }
        )

    if event == "PreToolUse":
        if not bool(cfg["pretool_reducer"]):
            return _empty_for(resolved_host)
        if resolved_host == "antigravity":
            tc = payload.get("toolCall")
            name = str(tc.get("name", "")) if isinstance(tc, dict) else ""
            args = tc.get("args", {}) if isinstance(tc, dict) else {}
            cmd = str(args.get("CommandLine", "")) if isinstance(args, dict) else ""
            if name == "run_command" and is_rewritable_test_command(cmd):
                wrapped = _wrapped_command(bin_path, cmd)
                # "ask" keeps the user's own permission prompt; "allow" would skip it.
                return 0, json.dumps({"decision": "ask", "overwrite": {"CommandLine": wrapped}})
            return 0, "{}"

        # Claude Code and OpenAI Codex CLI PreToolUse share the same Bash schema.
        tool_name = str(payload.get("tool_name", ""))
        ti = payload.get("tool_input")
        cmd = str(ti.get("command", "")) if isinstance(ti, dict) else ""
        if tool_name == "Bash" and cmd:
            may_rewrite = payload.get("permission_mode") not in NO_REWRITE_MODES or resolved_host == "codex"
            if may_rewrite and is_rewritable_test_command(cmd):
                # The answer replaces the whole input, so timeout and the rest come along.
                answer: Dict[str, object] = {
                    "hookEventName": "PreToolUse",
                    "updatedInput": {**ti, "command": _wrapped_command(bin_path, cmd)},
                }
                if resolved_host == "codex":
                    # Codex rejects `updatedInput` without "allow" and handles approval in its
                    # own PermissionRequest step. In Claude Code "allow" would skip the user's
                    # permission prompt, so no decision is given there.
                    answer["permissionDecision"] = "allow"
                return 0, json.dumps({"hookSpecificOutput": answer})
            if is_rewritable_test_command(cmd):
                return 0, json.dumps(
                    {
                        "hookSpecificOutput": {
                            "hookEventName": "PreToolUse",
                            "additionalContext": (
                                f"Tip: `{_wrapped_command(bin_path, cmd)}` (adhd run) does the same, "
                                "keeps the raw log on disk and returns only the useful lines."
                            ),
                        }
                    }
                )
            if not ALREADY_WRAPPED_RE.search(cmd) and TEST_RUNNER_ANYWHERE_RE.search(cmd):
                return 0, json.dumps(
                    {
                        "hookSpecificOutput": {
                            "hookEventName": "PreToolUse",
                            "additionalContext": (
                                "Tip: wrap single test/build runs with `adhd run -- <cmd>` "
                                "to keep raw logs on disk and preserve error anchors."
                            ),
                        }
                    }
                )
        return _empty_for(resolved_host)

    if event == "PostToolUseFailure":
        if bool(cfg["loop_guard"]):
            cmd, _, cmd_log_id = _extract_command_info(payload, resolved_host, adhd_dir)
            if cmd:
                notices = trajectory_guard.record_command(
                    adhd_dir, cmd, ok=False, log_id=cmd_log_id
                )
                notices = list(dict.fromkeys(notices))
                if notices:
                    if resolved_host == "antigravity":
                        _queue_pending_notices(adhd_dir, notices)
                        return 0, "{}"
                    return 0, json.dumps(
                        {
                            "hookSpecificOutput": {
                                "hookEventName": "PostToolUseFailure",
                                "additionalContext": "\n".join(notices),
                            }
                        }
                    )
        return _empty_for(resolved_host)

    if event == "PostToolUse":
        notices: List[str] = []
        edited_paths = _extract_edited_paths(payload, resolved_host)
        if (
            bool(cfg["tamper_guard"])
            and edited_paths
            and _has_open_failure_or_failing_contract(adhd_dir)
        ):
            findings: List[str] = []
            for edited in edited_paths:
                rel = _rel_to_root(root, edited)
                if tamper_guard.is_test_path(rel):
                    findings.extend(
                        tamper_guard.inspect_test_tamper(root, rel, adhd_dir=adhd_dir)
                    )
            findings = list(dict.fromkeys(findings))
            if findings:
                notices.append("[ADHD TAMPER WARNING] " + "; ".join(findings))

        if bool(cfg["loop_guard"]):
            if edited_paths:
                edit_hint = _extract_edit_hint(payload, resolved_host)
                for edited in edited_paths:
                    rel = _rel_to_root(root, edited)
                    notices.extend(
                        trajectory_guard.record_edit(adhd_dir, rel, text_hint=edit_hint)
                    )
            cmd, cmd_ok, cmd_log_id = _extract_command_info(payload, resolved_host, adhd_dir)
            if cmd:
                notices.extend(
                    trajectory_guard.record_command(adhd_dir, cmd, ok=cmd_ok, log_id=cmd_log_id)
                )

        notices = list(dict.fromkeys(notices))
        if notices:
            if resolved_host == "antigravity":
                _queue_pending_notices(adhd_dir, notices)
                return 0, "{}"
            return 0, json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "PostToolUse",
                        "additionalContext": "\n".join(notices),
                    }
                }
            )
        return _empty_for(resolved_host)

    if event == "PreInvocation" and resolved_host == "antigravity":
        notices = _flush_pending_notices(adhd_dir)
        if notices:
            msg = "\n".join(notices)
            return 0, json.dumps({"injectSteps": [{"systemMessage": {"systemMessage": msg}}]})
        return 0, "{}"

    if event == "PreCompact":
        if not bool(cfg["precompact_hook"]):
            return _empty_for(resolved_host)
        active_items, _ = memory_store.load_effective_items(adhd_dir)
        c_items = contract.load_contract(adhd_dir)
        snap = {
            "active_memory_items": len(active_items),
            "contract_passed": sum(1 for i in c_items if i.get("passes")),
            "contract_total": len(c_items),
            "open_failures": len(log_reducer.list_open_failures(adhd_dir)),
        }
        (adhd_dir / ".precompact_snapshot.json").write_text(
            json.dumps(snap, indent=2) + "\n", encoding="utf-8"
        )
        msg = (
            "[ADHD PreCompact] State snapshot saved "
            f"(memory={snap['active_memory_items']}, contract={snap['contract_passed']}/{snap['contract_total']}). "
            "Run `adhd remember` for any unsaved decisions or facts."
        )
        if resolved_host == "antigravity":
            return 0, json.dumps({"injectSteps": [{"systemMessage": {"systemMessage": msg}}]})
        return 0, json.dumps({"systemMessage": msg})

    if event == "Stop":
        if not bool(cfg["stop_gate"]):
            return _empty_for(resolved_host)
        def reason_to_continue() -> Optional[str]:
            changed, _ = contract.has_changes_since_check(root, adhd_dir)
            if changed:
                return "Tracked files changed since last check. Run `adhd check` before finishing."
            return contract.unreported_failure(adhd_dir)

        if resolved_host == "antigravity":
            if bool(payload.get("continuationActive")):
                return 0, "{}"
            term = str(payload.get("terminationReason", "NO_TOOL_CALL"))
            if term != "NO_TOOL_CALL":
                return 0, "{}"
            reason = reason_to_continue()
            if reason:
                return 0, json.dumps({"decision": "continue", "reason": reason})
            return 0, "{}"

        if bool(payload.get("stop_hook_active")):
            return _empty_for(resolved_host)
        reason = reason_to_continue()
        if reason:
            return 0, json.dumps({"decision": "block", "reason": reason})
        return _empty_for(resolved_host)

    return _empty_for(resolved_host)


def _is_adhd_hook_entry(entry: object) -> bool:
    if not isinstance(entry, dict):
        return False
    hook_list = entry.get("hooks")
    if isinstance(hook_list, list):
        for h in hook_list:
            if isinstance(h, dict):
                cmd = str(h.get("command", ""))
                if "adhd.py" in cmd and " hook " in cmd:
                    return True
    return False


def _read_config(path: Path) -> Dict[str, object]:
    """Read a host settings file, or raise ConfigError rather than risk overwriting the user's own."""
    if not path.exists():
        return {}
    try:
        text = path.read_text(encoding="utf-8-sig")
        data = json.loads(text) if text.strip() else {}
    except (OSError, ValueError) as exc:
        raise ConfigError(
            f"{path} could not be read as JSON, so it was left unchanged ({exc}). Fix it, then run this again."
        ) from exc
    if not isinstance(data, dict):
        raise ConfigError(f"{path} does not hold a JSON object, so it was left unchanged.")
    return data


def _hooks_section(data: Dict[str, object], path: Path) -> Dict[str, object]:
    """Return the `hooks` object of a Claude Code or Codex settings file, which must be well formed."""
    section = data.get("hooks")
    if section is None:
        section = {}
    if not isinstance(section, dict) or any(not isinstance(v, list) for v in section.values()):
        raise ConfigError(f'The "hooks" part of {path} has an unknown shape, so the file was left unchanged.')
    return section


def merge_claude_hooks(settings_path: Path, adhd_bin: Path) -> None:
    """Idempotently merge ADHD-kit hooks into Claude Code settings.json, preserving user config."""
    data = _read_config(settings_path)
    hooks_obj = _hooks_section(data, settings_path)
    data["hooks"] = hooks_obj

    bin_str = str(adhd_bin)
    desired = {
        "SessionStart": [
            {"hooks": [{"type": "command", "command": f'python3 "{bin_str}" hook --host claude SessionStart'}]}
        ],
        "PreToolUse": [
            {
                "matcher": "Bash",
                "hooks": [{"type": "command", "command": f'python3 "{bin_str}" hook --host claude PreToolUse'}],
            }
        ],
        "PostToolUse": [
            {
                "matcher": "Edit|Write|Bash",
                "hooks": [{"type": "command", "command": f'python3 "{bin_str}" hook --host claude PostToolUse'}],
            }
        ],
        "PostToolUseFailure": [
            {
                "matcher": "Bash",
                "hooks": [{"type": "command", "command": f'python3 "{bin_str}" hook --host claude PostToolUseFailure'}],
            }
        ],
        "PreCompact": [
            {"hooks": [{"type": "command", "command": f'python3 "{bin_str}" hook --host claude PreCompact'}]}
        ],
        "Stop": [
            {"hooks": [{"type": "command", "command": f'python3 "{bin_str}" hook --host claude Stop'}]}
        ],
    }

    for event, adhd_entries in desired.items():
        existing = hooks_obj.get(event)
        preserved = [e for e in existing if not _is_adhd_hook_entry(e)] if isinstance(existing, list) else []
        hooks_obj[event] = [*preserved, *adhd_entries]

    settings_path.parent.mkdir(parents=True, exist_ok=True)
    settings_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def remove_claude_hooks(settings_path: Path) -> None:
    """Remove only ADHD-kit hook entries from Claude Code settings.json."""
    if not settings_path.exists():
        return
    data = _read_config(settings_path)
    hooks_obj = _hooks_section(data, settings_path)
    if not hooks_obj:
        return
    for event in list(hooks_obj.keys()):
        entries = hooks_obj.get(event)
        if isinstance(entries, list):
            kept = [e for e in entries if not _is_adhd_hook_entry(e)]
            if kept:
                hooks_obj[event] = kept
            else:
                del hooks_obj[event]
    settings_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def merge_antigravity_hooks(hooks_path: Path, adhd_bin: Path) -> None:
    """Idempotently merge top-level `"adhd-kit"` entry into Antigravity hooks.json."""
    data = _read_config(hooks_path)
    bin_str = str(adhd_bin)
    data["adhd-kit"] = {
        "SessionStart": [
            {"type": "command", "command": f'python3 "{bin_str}" hook --host antigravity SessionStart'}
        ],
        "PreToolUse": [
            {
                "matcher": "run_command",
                "hooks": [
                    {"type": "command", "command": f'python3 "{bin_str}" hook --host antigravity PreToolUse'}
                ],
            }
        ],
        "PostToolUse": [
            {
                "matcher": "edit_file|write_file|run_command",
                "hooks": [
                    {"type": "command", "command": f'python3 "{bin_str}" hook --host antigravity PostToolUse'}
                ],
            }
        ],
        "PreInvocation": [
            {"type": "command", "command": f'python3 "{bin_str}" hook --host antigravity PreInvocation'}
        ],
        "Stop": [
            {"type": "command", "command": f'python3 "{bin_str}" hook --host antigravity Stop'}
        ],
    }
    hooks_path.parent.mkdir(parents=True, exist_ok=True)
    hooks_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def remove_antigravity_hooks(hooks_path: Path) -> None:
    """Remove `"adhd-kit"` entry from Antigravity hooks.json while preserving sibling hooks."""
    if not hooks_path.exists():
        return
    data = _read_config(hooks_path)
    if "adhd-kit" in data:
        del data["adhd-kit"]
        hooks_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def merge_codex_hooks(hooks_path: Path, adhd_bin: Path) -> None:
    """Idempotently merge ADHD-kit hooks into Codex CLI hooks.json, preserving user hooks."""
    data = _read_config(hooks_path)
    hooks_obj = _hooks_section(data, hooks_path)
    data["hooks"] = hooks_obj
    bin_str = str(adhd_bin)
    desired = {
        "SessionStart": [
            {
                "hooks": [
                    {
                        "type": "command",
                        "command": f'python3 "{bin_str}" hook --host codex SessionStart',
                    }
                ]
            }
        ],
        "PreToolUse": [
            {
                "matcher": "^Bash$",
                "hooks": [
                    {
                        "type": "command",
                        "command": f'python3 "{bin_str}" hook --host codex PreToolUse',
                    }
                ],
            }
        ],
        "PostToolUse": [
            {
                "matcher": "^(?:apply_patch|Bash)$",
                "hooks": [
                    {
                        "type": "command",
                        "command": f'python3 "{bin_str}" hook --host codex PostToolUse',
                    }
                ],
            }
        ],
        "PreCompact": [
            {
                "hooks": [
                    {
                        "type": "command",
                        "command": f'python3 "{bin_str}" hook --host codex PreCompact',
                    }
                ]
            }
        ],
        "Stop": [
            {
                "hooks": [
                    {
                        "type": "command",
                        "command": f'python3 "{bin_str}" hook --host codex Stop',
                    }
                ]
            }
        ],
    }
    for event, adhd_entries in desired.items():
        existing = hooks_obj.get(event)
        preserved = (
            [e for e in existing if not _is_adhd_hook_entry(e)]
            if isinstance(existing, list)
            else []
        )
        hooks_obj[event] = [*preserved, *adhd_entries]
    hooks_path.parent.mkdir(parents=True, exist_ok=True)
    hooks_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def remove_codex_hooks(hooks_path: Path) -> None:
    """Remove only ADHD-kit hook entries from Codex CLI hooks.json."""
    if not hooks_path.exists():
        return
    data = _read_config(hooks_path)
    hooks_obj = _hooks_section(data, hooks_path)
    if not hooks_obj:
        return
    for event in list(hooks_obj.keys()):
        entries = hooks_obj.get(event)
        if isinstance(entries, list):
            kept = [e for e in entries if not _is_adhd_hook_entry(e)]
            if kept:
                hooks_obj[event] = kept
            else:
                del hooks_obj[event]
    hooks_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
