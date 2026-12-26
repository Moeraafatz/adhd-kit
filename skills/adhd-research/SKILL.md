---
name: adhd-research
description: Primary-source verification gate enforcing T1/T2/T3 citation tiers and calibrated verified/inferred/unknown memory facts via adhd cite. Use before locking technical claims.
license: MIT
metadata:
  author: Moeraafatz
  version: "1.0.0"
---

# ADHD Research — Primary-Source Verification Gate

Never guess or mark secondary blog claims `verified`. Every claim carries an explicit status (`verified`, `inferred`, or `unknown`).

## Source Tiers
- **T1 (Primary):** Official docs, source code, RFCs, peer-reviewed papers, local reproducible benchmarks.
- **T2 (Authoritative Secondary):** Maintainer engineering blogs, reputable reference manuals.
- **T3 (Unverified):** Random blogs, forum posts, model memory — **cannot** be marked `Verified`.

## Commands
```bash
python3 .adhd/bin/adhd.py cite .adhd/research.md --strict
python3 .adhd/bin/adhd.py remember --kind fact --text "Antigravity PostToolUse uses overwriteResult" --confidence verified --source "agy-customizations/docs/hooks.md" --tag hooks
```
Use `assets/research-ledger.template.md` for multi-claim research tables.
