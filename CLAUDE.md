# Claude Code Instructions — ADHD-kit

Each folder under `skills/` works independently in conversation. Use the installed skill matching the request.

- `adhd` resumes interrupted work and prepares handoffs.
- `adhd-brainstorm` compares decisions and tests assumptions.
- `adhd-research` checks evidence and cites sources.
- `adhd-code` traces implementation and verification across layers.
- `adhd-visual` creates or critiques visual work in context.
- `adhd-creative` develops concepts, scripts and production plans.

For development in this repository, follow `AGENTS.md`. The optional project tooling is separate from the standalone skills.

Lifecycle hooks (`SessionStart`, `PreToolUse`, `PostToolUse`, `PreCompact`, `Stop`) stay dormant in any folder without `.adhd/`.
