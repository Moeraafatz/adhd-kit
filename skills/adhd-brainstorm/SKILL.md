---
name: adhd-brainstorm
description: Socratic scoping that exposes requirement contradictions and converts vague goals into a 1-page decision spec and testable ADHD-kit contract items. Use before building ambiguous features.
license: MIT
metadata:
  author: Moeraafatz
  version: "1.1.0"
---

# ADHD Brainstorm — Socratic Scoping into Contracts

Convert vague ideas into a compact decision spec and testable `.adhd/contract.json` items before writing code.

## Steps
1. Ask **3–5 surgical questions in one batch** covering only what the repo and prompt leave open (outcome, hard constraints, explicit non-goals, riskiest assumption).
2. Analyze answers for contradictions (e.g., "zero latency" + "multi-step LLM loop") and lock tradeoffs explicitly.
3. Save a `<400`-word `.adhd/decision-spec.md` (template: `assets/decision-spec.template.md`), then initialize memory and contract items:

```bash
python3 .adhd/bin/adhd.py init --goal "Ship offline PDF merger" --constraint "Stdlib only" --non-goal "Cloud sync"
python3 .adhd/bin/adhd.py contract add --desc "Merge two PDFs keeping bookmarks" --verify tests:test_merge --effort high
```
