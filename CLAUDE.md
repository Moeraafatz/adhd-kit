# Claude Code Instructions — ADHD-kit

Follow the map in `AGENTS.md` and activate `adhd*` skills under `.claude/skills/` on demand:
- `adhd`: Core brief -> contract -> verify -> learn loop.
- `adhd-brainstorm`: Socratic scoping and contradiction check before coding.
- `adhd-research`: Primary-source verification ledger (`adhd cite`).
- `adhd-code`: Code-pack verifiers, ranked map, and test-tamper discipline.
- `adhd-visual`: Design tokens, token lint, and asset manifest (visual pack).

Lifecycle hooks (`SessionStart`, `PreToolUse`, `PostToolUse`, `PreCompact`, `Stop`) stay dormant in any folder without `.adhd/`.
