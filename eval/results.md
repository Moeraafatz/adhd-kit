# ADHD-kit Offline Integrity Evaluation

> Deterministic, `$0`, offline verification (`python3 scripts/adhd.py eval offline --write`).
> Measures integrity and retrieval quality — **not** API dollar savings. Run `adhd eval live` for billed cost-per-solved-task numbers.

| Probe | Metric | Result | Pass Gate | Status |
| :--- | :--- | :--- | :--- | :--- |
| Command Output Reducer | Hand-picked error lines kept, 6 sample logs | **17/17 (100%)** (size ratio 8.6%) | 100% | PASS |
| Append-Only Memory (BM25) | Recall@3 / Supersession leaks / Staleness | **100%** / **0** / **100%** | >=90% / 0 / 100% | PASS |
| Ranked Repo Map (PageRank) | Target dependency hit rate @ 220 tok | **100%** vs 0% unranked | > unranked | PASS |
| Cache-Safe Brief | Byte determinism / Pinned survival @ 75 tok | **100%** / **100%** | 100% / 100% | PASS |
| Startup Context Surface | `AGENTS.md` + `skills/adhd*` frontmatter | **797 tok** (34L + 260 tok skills) | <=1000 tok (<=350 skills, <=100L) | PASS |
