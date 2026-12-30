# ADHD-kit v2.0 — Historical research notes

Recorded 28 December 2026. Tiers and statuses reflect the original review. The standalone skill evaluation did not independently verify these summaries. None of these figures measure ADHD-kit.

| Claim | Tier | Source | Version/Date | Status |
| :--- | :--- | :--- | :--- | :--- |
| Repository context files (`AGENTS.md`/`CLAUDE.md`) increase inference cost >20% on average and LLM-generated ones reduce task success ~3% by inducing broader exploration and extra tool loops | T1 | https://arxiv.org/abs/2602.11988 | Feb 2026 | Verified |
| Repository-level `AGENTS.md` files measurably alter execution time and output token overhead in coding agents, requiring minimal scoped instructions | T1 | https://arxiv.org/abs/2601.20404 | Jan 2026 | Verified |
| Cutting 38.4% of delivered tool-output tokens raised total provider-billed cost by 6.8% (r=0.15) and lowered SWE-bench Go patch success (27/40 to 15/40) because prompt caching accounts for ~87% of input cost and broken anchors cause compensating turns | T1 | https://arxiv.org/abs/2607.12161 | Jul 2026 | Verified |
| Simple deterministic observation masking halves SWE-agent cost while matching or beating LLM-based summarization on SWE-bench Verified | T1 | https://arxiv.org/abs/2508.21433 | NeurIPS 2025 | Verified |
| Storing long context externally in a queryable code environment (Recursive Language Models) avoids context rot and outperforms compaction baselines at similar cost | T1 | https://arxiv.org/abs/2512.24601 | Dec 2025 | Verified |
| Itemized append-only playbooks with delta updates (ACE) prevent brevity bias and context collapse caused by wholesale prompt rewrites | T1 | https://arxiv.org/abs/2510.04618 | ICLR 2026 | Verified |
| Bi-temporal knowledge graphs (Zep/Graphiti) invalidate rather than delete facts, enabling accurate temporal reasoning across sessions | T1 | https://arxiv.org/abs/2501.13956 | Jan 2025 | Verified |
| Elevating context folding to an explicit callable tool (Context as a Tool / SWE-Compressor) with stable task semantics, condensed memory, and recent high-fidelity turns outperforms static compression on SWE-bench Verified | T1 | https://arxiv.org/abs/2512.22087 | Dec 2025 | Verified |
| Chronological issue streams from SWE-bench Verified (SWE-Bench-CL) evaluate continual learning, forward/backward transfer, and resistance to catastrophic forgetting across sequential coding tasks | T1 | https://arxiv.org/abs/2507.00014 | Jul 2025 | Verified |
| Dependency-linked task sequences across repositories (SWE-ContextBench) measure accuracy, runtime, and cost gains from experience and context reuse | T1 | https://arxiv.org/abs/2602.08316 | Feb 2026 | Verified |
| Mid-range difficulty filtering (30-70% baseline pass rate via Item Response Theory) preserves benchmark rank fidelity while cutting evaluation load up to 70% | T1 | https://arxiv.org/abs/2603.23749 | Mar 2026 | Verified |
| Agentic code benchmarks require multi-rollout reliability metrics (`pass^k`) rather than single-submission unit-test pass counts, plus paired statistical significance testing | T1 | https://arxiv.org/abs/2608.14711 | Aug 2026 | Verified |
| Code serves as the primary operational substrate for agent harnesses, making trace-level and harness-aware evaluation essential | T1 | https://arxiv.org/abs/2605.18747 | May 2026 | Verified |
| Long-running agents require persistent external state, explicit verifiable progress checklists, and outcome-based grading (`pass@k` vs `pass^k`) across session boundaries | T1 | https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents | 2025 | Verified |
| Agent evaluation requires code graders, model graders, and human calibration grading actual workspace state rather than agent self-reports | T1 | https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents | 2026 | Verified |
| Mid-trajectory process intervention (SWE-PRM) and lightweight independent verification scale accuracy-per-dollar better than heavy end-of-turn gates | T2 | https://arxiv.org/search/?query=SWE-PRM | 2026 | Verified |

## Design Implications Derived From This Ledger

1. **Zero-tax cold start (from `2602.11988`, `2601.20404`, `2607.12161`):** Never force heavy repo overviews, long `AGENTS.md` files, or multi-section briefs on short clean tasks. Shrink `AGENTS.md` to <=15 lines / <=250 tokens and default `SessionStart` hooks to adaptive minimal mode unless active failures, failing contract items, stale anchors, or compaction exist.
2. **Mid-trajectory loop/drift interception (from `SWE-PRM`, `2508.21433`, `2512.22087`):** Intercept stuck failure loops, file thrashing, and dead-end repeats deterministically inside `PostToolUse` before tokens burn, with strict one-shot debounce per streak.
3. **Sequential multi-file evaluation + ablation + paired statistics (from `2507.00014`, `2602.08316`, `2603.23749`, `2608.14711`):** Replace toy 5-line single-file live benchmark tasks with multi-file repositories having 200+ noisy passing tests and chronological 3-issue sequences across fresh sessions, measuring forward transfer, backward forgetting, `pass^k`, `cost_per_solved_task`, per-component ablations, and paired permutation p-values + bootstrap 95% CIs.
