# ADHD-kit (`python3 .adhd/bin/adhd.py` or `scripts/adhd.py`)

## Core Commands
- `adhd brief [--mode auto|minimal|full]` — deterministic state brief (constraints, contract, failures, goal).
- `adhd map --focus <f1,f2> --budget 1800` — PageRank repo map (query before reading).
- `adhd run -- <cmd>` / `adhd log <id> --grep <P>` — save raw log on disk, return error anchors.
- `adhd check [ID]` — run verifiers, test-tamper guard, and rules; only `adhd check` sets `passes: true`.
- `adhd remember` / `adhd recall "<q>"` / `adhd stale` — append-only memory with BM25 and SHA-256 staleness.
- `adhd deadend` / `adhd lesson` / `adhd promote` — log dead ends and promote repeated mistakes into check rules.

## Boundary
Load `skills/adhd*/SKILL.md` only when a phase triggers. ADHD-kit cannot edit past host transcript messages; it controls briefs, reduced logs, ranked maps, hook guards, and `adhd check`.
