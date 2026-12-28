#!/usr/bin/env bash
set -euo pipefail

# ADHD-kit Universal Installer
# Installs portable SKILL.md packs, IDE rules, zero-dependency Python CLI (.adhd/bin),
# and non-destructive lifecycle hooks for Claude Code, Antigravity, and OpenAI Codex CLI.

REPO_URL="${ADHD_KIT_REPO:-https://github.com/Moeraafatz/adhd-kit.git}"
TARGETS="all"
SCOPE="project"
SCOPE_EXPLICIT=0
PACKS="code"
PROJECT_DIR="$(pwd)"
DRY_RUN=0
UNINSTALL=0
TEMP_CLONE=""
AGENTS_SKILLS_INSTALLED=0

usage() {
  cat <<'EOF'
ADHD-kit Installer — The coping system for forgetful AI agents

Usage:
  ./install.sh [options]

Options:
  --target <list>    Comma-separated: claude,codex,cursor,gemini,antigravity,copilot,all (default: all)
  --scope <mode>     Install scope: project | global (default: project)
  --pack <list>      Domain packs: code, visual, or all (writing lands later; default: code)
  --dir <path>       Target project root when --scope project (default: current directory)
  --dry-run          Print actions without modifying files
  --uninstall        Remove ADHD-kit skills, rules, hooks, and binaries from target scope
  -h, --help         Show this help message
EOF
}

cleanup() {
  if [ -n "$TEMP_CLONE" ] && [ -d "$TEMP_CLONE" ]; then
    rm -rf "$TEMP_CLONE"
  fi
}
trap cleanup EXIT

while [ $# -gt 0 ]; do
  case "$1" in
    --target)
      TARGETS="${2:-}"
      shift 2
      ;;
    --scope)
      SCOPE="${2:-}"
      SCOPE_EXPLICIT=1
      shift 2
      ;;
    --pack)
      PACKS="${2:-}"
      shift 2
      ;;
    --dir)
      PROJECT_DIR="${2:-}"
      shift 2
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    --uninstall)
      UNINSTALL=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Error: unknown option '$1'" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if [ "$SCOPE" != "project" ] && [ "$SCOPE" != "global" ]; then
  echo "Error: --scope must be 'project' or 'global' (got '$SCOPE')" >&2
  exit 2
fi

SCRIPT_SOURCE="${BASH_SOURCE[0]:-}"
if [ -n "$SCRIPT_SOURCE" ] && [ -f "$SCRIPT_SOURCE" ]; then
  SRC_ROOT="$(cd "$(dirname "$SCRIPT_SOURCE")" && pwd)"
else
  SRC_ROOT=""
fi

if [ "$UNINSTALL" -eq 0 ]; then
  if [ -z "$SRC_ROOT" ] || [ ! -d "$SRC_ROOT/skills/adhd" ]; then
    TEMP_CLONE="$(mktemp -d)"
    echo "[adhd-kit] Fetching adhd-kit into temporary staging directory..."
    git clone --depth 1 --quiet "$REPO_URL" "$TEMP_CLONE"
    SRC_ROOT="$TEMP_CLONE"
  fi
fi

if [ "$SCOPE" = "project" ]; then
  BASE_DIR="$(cd "$PROJECT_DIR" && pwd)"
  RESOLVED_HOME="$(cd "$HOME" && pwd)"
  if [ "$SCOPE_EXPLICIT" -eq 0 ] && [ "$BASE_DIR" = "$RESOLVED_HOME" ]; then
    echo "[adhd-kit] Detected home directory ($RESOLVED_HOME) — switching to --scope global to keep ~ clean."
    SCOPE="global"
  fi
else
  BASE_DIR="$(cd "$HOME" && pwd)"
fi

ADHD_BIN_DIR="$BASE_DIR/.adhd/bin"
ADHD_PY="$ADHD_BIN_DIR/adhd.py"

run_cmd() {
  if [ "$DRY_RUN" -eq 1 ]; then
    echo "  [dry-run] $*"
  else
    "$@"
  fi
}

pack_enabled() {
  local wanted="$1"
  if [ "$PACKS" = "all" ]; then
    return 0
  fi
  IFS=',' read -r -a plist <<< "$PACKS"
  for item in "${plist[@]}"; do
    if [ "$item" = "$wanted" ]; then
      return 0
    fi
  done
  return 1
}

selected_skills() {
  local list="adhd adhd-brainstorm adhd-research"
  if pack_enabled code && [ -d "$SRC_ROOT/skills/adhd-code" ]; then
    list="$list adhd-code"
  fi
  if pack_enabled writing && [ -d "$SRC_ROOT/skills/adhd-writing" ]; then
    list="$list adhd-writing"
  fi
  if pack_enabled visual && [ -d "$SRC_ROOT/skills/adhd-visual" ]; then
    list="$list adhd-visual"
  fi
  echo "$list"
}

install_skills_into() {
  local dest="$1"
  echo "[adhd-kit] Installing SKILL.md pack ($PACKS) -> $dest"
  run_cmd mkdir -p "$dest"
  for name in $(selected_skills); do
    if [ -d "$SRC_ROOT/skills/$name" ]; then
      run_cmd rm -rf "$dest/$name"
      run_cmd cp -R "$SRC_ROOT/skills/$name" "$dest/$name"
    fi
  done
}

remove_skills_from() {
  local dest="$1"
  if [ -d "$dest" ]; then
    echo "[adhd-kit] Removing adhd* skills from $dest"
    for name in adhd adhd-brainstorm adhd-research adhd-code adhd-writing adhd-visual; do
      if [ -e "$dest/$name" ]; then
        run_cmd rm -rf "$dest/$name"
      fi
    done
  fi
}

install_bin() {
  echo "[adhd-kit] Installing zero-dep Python CLI -> $ADHD_BIN_DIR"
  run_cmd mkdir -p "$ADHD_BIN_DIR"
  run_cmd cp "$SRC_ROOT"/scripts/*.py "$ADHD_BIN_DIR/"
  if [ "$DRY_RUN" -eq 0 ]; then
    chmod +x "$ADHD_BIN_DIR"/*.py
    cat > "$ADHD_BIN_DIR/adhd" <<'SHIM'
#!/usr/bin/env bash
exec python3 "$(cd "$(dirname "$0")" && pwd)/adhd.py" "$@"
SHIM
    chmod +x "$ADHD_BIN_DIR/adhd"
  fi
}

remove_bin() {
  if [ -d "$ADHD_BIN_DIR" ]; then
    echo "[adhd-kit] Removing CLI binaries -> $ADHD_BIN_DIR"
    run_cmd rm -rf "$ADHD_BIN_DIR"
  fi
}

should_run_target() {
  local wanted="$1"
  if [ "$TARGETS" = "all" ]; then
    return 0
  fi
  IFS=',' read -r -a list <<< "$TARGETS"
  for item in "${list[@]}"; do
    if [ "$item" = "$wanted" ]; then
      return 0
    fi
  done
  return 1
}

hook_tool_py() {
  if [ -f "$ADHD_PY" ]; then
    echo "$ADHD_PY"
  elif [ -n "$SRC_ROOT" ] && [ -f "$SRC_ROOT/scripts/adhd.py" ]; then
    echo "$SRC_ROOT/scripts/adhd.py"
  else
    echo ""
  fi
}

codex_hooks_file() {
  if [ "$SCOPE" = "global" ] && [ -n "${CODEX_HOME:-}" ]; then
    echo "$CODEX_HOME/hooks.json"
  else
    echo "$BASE_DIR/.codex/hooks.json"
  fi
}

echo "[adhd-kit] Mode: $( [ "$UNINSTALL" -eq 1 ] && echo "uninstall" || echo "install" ) | Scope: $SCOPE | Pack: $PACKS | Base: $BASE_DIR | Targets: $TARGETS"

if [ "$UNINSTALL" -eq 1 ]; then
  HOOK_PY="$(hook_tool_py)"
  if should_run_target claude; then
    remove_skills_from "$BASE_DIR/.claude/skills"
    if [ -n "$HOOK_PY" ] && [ -f "$BASE_DIR/.claude/settings.json" ]; then
      run_cmd python3 "$HOOK_PY" hook remove --host claude --config "$BASE_DIR/.claude/settings.json"
    fi
  fi
  should_run_target codex && remove_skills_from "$BASE_DIR/.agents/skills"
  if should_run_target codex; then
    CODEX_HOOKS="$(codex_hooks_file)"
    if [ -n "$HOOK_PY" ] && [ -f "$CODEX_HOOKS" ]; then
      run_cmd python3 "$HOOK_PY" hook remove --host codex --config "$CODEX_HOOKS"
    fi
  fi
  should_run_target gemini && remove_skills_from "$BASE_DIR/.gemini/skills"
  if should_run_target antigravity; then
    remove_skills_from "$BASE_DIR/.gemini/antigravity/skills"
    remove_skills_from "$BASE_DIR/.agents/skills"
    AGY_HOOKS="$BASE_DIR/.agents/hooks.json"
    [ "$SCOPE" = "global" ] && AGY_HOOKS="$BASE_DIR/.gemini/config/hooks.json"
    if [ -n "$HOOK_PY" ] && [ -f "$AGY_HOOKS" ]; then
      run_cmd python3 "$HOOK_PY" hook remove --host antigravity --config "$AGY_HOOKS"
    fi
  fi
  if should_run_target cursor && [ "$SCOPE" = "project" ]; then
    for rule in adhd-core.mdc adhd-brainstorm.mdc adhd-research.mdc adhd-code.mdc adhd-visual.mdc; do
      [ -e "$BASE_DIR/.cursor/rules/$rule" ] && run_cmd rm -f "$BASE_DIR/.cursor/rules/$rule"
    done
  fi
  remove_bin
  echo "[adhd-kit] Uninstall complete."
  exit 0
fi

install_bin

install_shared_agents_skills() {
  if [ "$AGENTS_SKILLS_INSTALLED" -eq 1 ]; then
    return 0
  fi
  install_skills_into "$BASE_DIR/.agents/skills"
  AGENTS_SKILLS_INSTALLED=1
}

if should_run_target claude; then
  install_skills_into "$BASE_DIR/.claude/skills"
  echo "[adhd-kit] Merging Claude Code hooks (dormant until adhd init) -> $BASE_DIR/.claude/settings.json"
  run_cmd python3 "$SRC_ROOT/scripts/adhd.py" hook install --host claude --config "$BASE_DIR/.claude/settings.json" --bin "$ADHD_PY"
fi

if should_run_target codex; then
  install_shared_agents_skills
  CODEX_HOOKS="$(codex_hooks_file)"
  echo "[adhd-kit] Merging Codex CLI hooks (dormant until adhd init) -> $CODEX_HOOKS"
  run_cmd python3 "$SRC_ROOT/scripts/adhd.py" hook install --host codex --config "$CODEX_HOOKS" --bin "$ADHD_PY"
  echo "[adhd-kit] In Codex, open /hooks once to review and trust the new ADHD-kit hooks."
fi

if should_run_target cursor; then
  if [ "$SCOPE" = "project" ]; then
    echo "[adhd-kit] Installing Cursor .mdc rules ($PACKS) -> $BASE_DIR/.cursor/rules"
    run_cmd mkdir -p "$BASE_DIR/.cursor/rules"
    for rule in adhd-core.mdc adhd-brainstorm.mdc adhd-research.mdc; do
      [ -f "$SRC_ROOT/adapters/cursor/rules/$rule" ] && run_cmd cp "$SRC_ROOT/adapters/cursor/rules/$rule" "$BASE_DIR/.cursor/rules/"
    done
    if pack_enabled code && [ -f "$SRC_ROOT/adapters/cursor/rules/adhd-code.mdc" ]; then
      run_cmd cp "$SRC_ROOT/adapters/cursor/rules/adhd-code.mdc" "$BASE_DIR/.cursor/rules/"
    fi
    if pack_enabled visual && [ -f "$SRC_ROOT/adapters/cursor/rules/adhd-visual.mdc" ]; then
      run_cmd cp "$SRC_ROOT/adapters/cursor/rules/adhd-visual.mdc" "$BASE_DIR/.cursor/rules/"
    fi
    install_shared_agents_skills
  else
    install_shared_agents_skills
  fi
fi

if should_run_target gemini; then
  install_skills_into "$BASE_DIR/.gemini/skills"
fi

if should_run_target antigravity; then
  if [ "$SCOPE" = "global" ]; then
    install_skills_into "$BASE_DIR/.gemini/antigravity/skills"
    echo "[adhd-kit] Merging Antigravity hooks (dormant until adhd init) -> $BASE_DIR/.gemini/config/hooks.json"
    run_cmd python3 "$SRC_ROOT/scripts/adhd.py" hook install --host antigravity --config "$BASE_DIR/.gemini/config/hooks.json" --bin "$ADHD_PY"
  else
    install_shared_agents_skills
    echo "[adhd-kit] Merging Antigravity hooks (dormant until adhd init) -> $BASE_DIR/.agents/hooks.json"
    run_cmd python3 "$SRC_ROOT/scripts/adhd.py" hook install --host antigravity --config "$BASE_DIR/.agents/hooks.json" --bin "$ADHD_PY"
  fi
fi

if should_run_target copilot && [ "$SCOPE" = "project" ]; then
  if [ ! -e "$BASE_DIR/.github/copilot-instructions.md" ]; then
    echo "[adhd-kit] Installing GitHub Copilot adapter -> $BASE_DIR/.github/copilot-instructions.md"
    run_cmd mkdir -p "$BASE_DIR/.github"
    run_cmd cp "$SRC_ROOT/adapters/copilot/copilot-instructions.md" "$BASE_DIR/.github/copilot-instructions.md"
  else
    echo "[adhd-kit] Skipping existing $BASE_DIR/.github/copilot-instructions.md (will not overwrite user rules)."
  fi
fi

if [ "$SCOPE" = "project" ]; then
  if [ ! -e "$BASE_DIR/AGENTS.md" ]; then
    echo "[adhd-kit] Installing root AGENTS.md map -> $BASE_DIR/AGENTS.md"
    run_cmd cp "$SRC_ROOT/AGENTS.md" "$BASE_DIR/AGENTS.md"
  else
    echo "[adhd-kit] Existing AGENTS.md preserved (merge adhd-kit pointers manually if desired)."
  fi
fi

echo ""
echo "[adhd-kit] Done! Verify installation with:"
echo "  python3 $ADHD_PY doctor --root $BASE_DIR"
