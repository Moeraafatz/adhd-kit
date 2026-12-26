# ADHD-kit — Agent Map

> *The coping system for forgetful AI agents.*

Use this file as a map, not a manual. Load `skills/adhd*/SKILL.md` only when a phase triggers.

## Six Core Commands (`python3 .adhd/bin/adhd.py` or `scripts/adhd.py`)

1. `adhd brief` — deterministic 7-section state brief (constraints, contract, failures, goal at tail).
2. `adhd map --focus <file1,file2> --budget 1800` — task-seeded PageRank repo map (query before reading).
3. `adhd run -- <cmd>` / `adhd log <id> --grep <P>` — save raw logs on disk, return anchor-preserving summary.
4. `adhd check [ID]` — run verifiers + promoted rules; **only `adhd check` sets `passes: true`**.
5. `adhd remember` / `adhd recall "<query>"` / `adhd supersede` — append-only memory with BM25 search and staleness checks.
6. `adhd deadend` / `adhd lesson` / `adhd promote` — turn failures into lessons and automated check rules.

## Execution Loop

1. Start from `adhd brief` (auto-injected by hooks in initialized repos).
2. Pick the next failing contract item (`adhd contract list`); match effort (`low`: direct, no extended thinking; `high`: think at decision points). Look up facts instead of guessing.
3. Map with `adhd map --focus ...`, edit minimal diffs, verify with `adhd check <ID>`.
4. Log failed approaches with `adhd deadend` and reusable rules with `adhd promote`.

## Where Deeper Docs Live

- `skills/adhd/SKILL.md` — full loop, effort routing, rubric reviewer protocol.
- `skills/adhd-brainstorm/SKILL.md` — Socratic scoping into contract items.
- `skills/adhd-research/SKILL.md` — primary-source verification (`T1`/`T2`/`T3`) + `adhd cite`.
- `skills/adhd-code/SKILL.md` — code-pack verifiers, tamper guard, ranked maps.
- `skills/adhd-visual/SKILL.md` — visual pack: design-token lint and asset manifest (v1.1).
- `docs/superpowers/specs/2026-12-26-adhd-kit-design.md` — architecture and honesty boundary.

## Honesty Boundary

ADHD-kit cannot delete messages already inside the host agent's transcript. It controls what enters context (reduced logs, ranked maps, recall), session-start/compaction briefs, hook guards, and what counts as verified done (`adhd check`).
