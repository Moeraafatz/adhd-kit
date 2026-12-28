---
name: adhd-code
description: Code-pack workflow using task-seeded PageRank repo maps, anchor-preserving test log reducers, auto-detected verifiers, and test-tamper guards. Use for software engineering tasks.
license: MIT
metadata:
  author: Moeraafatz
  version: "1.2.0"
---

# ADHD Code Pack

Disciplined coding workflow optimized for cost-per-verified-success without losing context.

## Commands & Examples
1. **Map only relevant files (Personalized PageRank):**
   ```bash
   python3 .adhd/bin/adhd.py map --focus src/parser.py --budget 1800
   ```
2. **Run noisy tests/builds and read only the errors (the full log stays on disk):**
   ```bash
   python3 .adhd/bin/adhd.py run -- pytest -q
   python3 .adhd/bin/adhd.py log run-0001 --grep AssertionError --around 3
   ```
3. **Verify contract items + promoted lint rules:**
   ```bash
   python3 .adhd/bin/adhd.py check F1
   python3 .adhd/bin/adhd.py check F1 --candidates ../cand1,../cand2
   ```
4. **Never tamper with failing tests:** Do not delete assertions, add `skip`/`xfail`, or insert `return True` to pass a failing check; fix the production code instead.
5. **Hosts without installed hooks (Cursor, Gemini CLI, Copilot, or un-hooked Codex — advisory):** Run `adhd brief` at session start and `adhd check` before finishing.
