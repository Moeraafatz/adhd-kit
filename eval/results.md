# ADHD-kit Offline Unit Integrity Probes

> Deterministic, `$0`, offline regression checks (`python3 scripts/adhd.py eval offline --write`).
> **Not proof of live agent gains.** These probes verify tool invariants only; run `adhd eval live --suite scientific --ablate` for real paired statistical benchmarks (`p`-values, 95% CIs, `pass^k`, and cost per solved task).

| Probe | Metric | Result | Pass Gate | Status |
| :--- | :--- | :--- | :--- | :--- |
| Command Output Reducer | Hand-picked error lines kept, 6 sample logs | **17/17 (100%)** (size ratio 8.6%) | 100% | PASS |
| Append-Only Memory (BM25) | Recall@3 / Supersession leaks / Staleness | **100%** / **0** / **100%** | >=90% / 0 / 100% | PASS |
| Ranked Repo Map (PageRank) | Target dependency hit rate @ 220 tok | **100%** vs 0% unranked | > unranked | PASS |
| Cache-Safe Brief | Byte determinism / Pinned survival @ 75 tok | **100%** / **100%** | 100% / 100% | PASS |
| Startup Context Surface | `AGENTS.md` + `skills/adhd*` frontmatter | **390 tok** (12L + 164 tok skills) | <=600 tok (<=350 skills, <=25L) | PASS |
