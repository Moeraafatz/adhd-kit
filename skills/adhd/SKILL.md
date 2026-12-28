---
name: adhd
description: Core ADHD-kit agent loop combining append-only memory, deterministic briefs, contract verifiers, effort routing, and learning rules. Use when starting or running multi-step work.
license: MIT
metadata:
  author: Moeraafatz
  version: "1.2.0"
---

# ADHD-kit — Core Execution Loop

*The coping system for forgetful AI agents.*

## Loop
1. **Orient (`adhd brief`):** Read the 7-section brief injected at session start or run:
   ```bash
   python3 .adhd/bin/adhd.py brief --budget 600
   python3 .adhd/bin/adhd.py recall "cache invalidation" --limit 5
   ```
2. **Pick one failing contract item:** Run `adhd contract list`. Match **effort**:
   - `effort: low` — direct execution, skip extended thinking and subagents.
   - `effort: high` — pause and reason at decision points; after 2 logged dead ends, test parallel candidates (`adhd check F3 --candidates dir1,dir2`).
   - **Lookup, don't think:** For factual/API questions, search docs or code instead of reasoning longer.
3. **Query before reading:** Use `adhd map --focus <files>` and `adhd run -- <cmd>` / `adhd log <id> --grep <P>`.
4. **Verify (`adhd check`):** Only `adhd check` sets `passes: true`. Never claim done without passing evidence.
   - For rubric items (no deterministic test), dispatch a **fresh-context reviewer** given only the rubric, diff, and verifier output — never your own reasoning trace.
5. **Learn:** Log failed approaches with `adhd deadend`, distill reusable insights with `adhd lesson --global`, save recipes with `adhd recipe save`, and turn repeated mistakes into automated checks with `adhd promote`.

## Examples
```bash
python3 .adhd/bin/adhd.py init --goal "Ship parser fix" --constraint "Python 3.9+ stdlib only"
python3 .adhd/bin/adhd.py remember --kind decision --text "Use stdlib ast" --why "Exact spans" --anchor src/parser.py:1-40 --confidence verified --source "docs.python.org/3/library/ast.html"
python3 .adhd/bin/adhd.py promote L1 --pattern "print\\(" --glob "src/*.py" --message "Use logging instead of print()"
```

## Deep References
Read `references/research-foundations.md` only when asked for the scientific basis behind ADHD-kit.
