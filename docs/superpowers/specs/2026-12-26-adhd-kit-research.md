# occam-kit — Diagnosis + Research Grounding

Brainstorm input. Not a design yet.

## 1. What occam-kit does today (read from repo)

| Part | What it is | Weakness found |
| :--- | :--- | :--- |
| 4 skills (`occam-harness`, `-brainstorm`, `-research-gate`, `-frugal-router`) | Markdown instructions, ~262 tok startup | Advisory only. Agent must *remember* to call scripts. Nothing enforces it. |
| `repo_map.py` | Regex/AST symbol list per file, capped by token budget | Unranked. Same map whatever the task. No dependency graph, no "what matters for *this* change". |
| `trim_run.py` | Keeps failures ±2 lines, raw log to `.occam/last_run.log` | Good idea. Single-shot; no way to query the saved log later except re-reading it. |
| `ledger.py` | Goal / decisions / dead ends / steps → 350-tok handoff | Flat, lossy. Hard cap means things silently fall off. No link to code (stale decisions never detected). No recall on demand. |
| `cite_check.py` | Validates a markdown evidence table | Format check, not truth check. |
| `benchmarks/` | Synthetic fixtures, `chars/4` counting | Measures **compression only**, never **task success after compression**. "Zero evidence lost" is asserted, not tested. |
| Domains | Code only | Nothing for writing projects or visuals. |
| Cost model | Token count | Ignores **prompt caching** — the single biggest real cost lever. Fresh-session handoffs actually throw the cache away. |

> [!IMPORTANT]
> Core gap: the harness optimizes *how few tokens go in*, but never checks *whether the agent still has what it needs*. That is exactly the "reduce tokens without losing context" requirement.

## 2. Research findings that bear on it

| # | Source | Finding | Implication for occam-kit |
| :-- | :--- | :--- | :--- |
| R1 | **MIT CSAIL — Recursive Language Models** (Zhang, Kraska, Khattab; arXiv 2512.24601) | Store long context as a *variable in a REPL*; model writes code to slice/search it and calls sub-models on pieces. Handles inputs ~100× past the window, beats compaction baselines at similar cost. | Don't *read* big things — *query* them. Repo, logs, drafts, asset libraries become queryable stores, not prompt text. |
| R2 | **Chroma — Context Rot** (Hong, Troynikov, Huber, Jul 2025) | 18 frontier models degrade as input grows, even on trivial tasks. Distractors similar to the answer hurt most. | Fewer, higher-signal tokens. A "related but wrong" file in context is worse than nothing. |
| R3 | **JetBrains/TUM — The Complexity Trap** (arXiv 2508.21433, NeurIPS 2025) | Simply masking old tool outputs halves cost and matches/beats LLM summarization on SWE-bench Verified. Summaries *soften failure signals* and lengthen runs ~15%. Hybrid (mask first, summarize last) saves another 7–11%. | Default compression = deterministic masking with pointers. LLM summaries only as last resort. Never summarize errors. |
| R4 | **ACE — Agentic Context Engineering** (Zhang et al., ICLR 2026) | Rewriting memory wholesale causes *brevity bias* and *context collapse* (copy-of-a-copy). Fix: itemized playbook with IDs + counters, delta updates only, dedupe. +10.6% on agent benchmarks. | Ledger must be append/patch by item ID, never regenerated. The 350-token rewrite is the anti-pattern. |
| R5 | **Zep / Graphiti** (arXiv 2501.13956) | Bi-temporal facts: *invalidate*, don't delete. Track when a fact was true vs. when learned. | Decisions get `superseded_by`. Agent can see "we used X, then switched to Y because Z" — prevents re-litigating. |
| R6 | **A-MEM** (arXiv 2502.12110) / **Mem0** (arXiv 2504.19413) | Atomic linked notes; new notes update old ones. Mem0 reports >90% token savings vs. full-context on LoCoMo. | Memory = small atomic notes + links + retrieval, not one big file. |
| R7 | **Aider repo map** (docs + source) | tree-sitter defs/refs → file graph → **personalized PageRank** seeded by files in play → binary-search pack into token budget. | Replace unranked map with task-seeded ranked map. Same budget, far more relevant. |
| R8 | **Manus — Context Engineering lessons** (blog, 2025) | KV-cache hit rate is *the* cost metric (cached input ~10× cheaper). Append-only context, stable prefix, no timestamps at top. File system as unlimited, restorable memory. Recite `todo.md` at end of context to fight drift. | Add cache discipline. Compression must be *restorable* (path/hash kept). Goal recitation at tail. |
| R9 | **Anthropic — Effective Context Engineering** (2025) | Three levers: compaction, structured note-taking, just-in-time retrieval via lightweight references. | Confirms the pointer-not-payload model. |
| R10 | **SoL-Pi** (NVIDIA/NTU/MIT, 2026) | Auto-discovered harness tricks: action fusion, compact at subtask boundaries, ObservationPack (refs not raw), evidence-preserving reducer. ~45–49% fewer tokens at frontier parity. Warns of **self-induced livelock** — compaction drops a needed file → read/compact loop. | Compact only at subtask boundaries. Keep a *pinned* working set that compaction can't evict. |
| R11 | **Letta — Sleep-time Compute** (2025) | Precompute summaries/structures during idle time, cut test-time tokens. | Build indexes/maps between sessions (git hook / file watcher), not during the expensive turn. |
| R12 | **SWE-agent ACI** (Princeton, NeurIPS 2024) | Tool interface design (line-numbered views, guarded edits, concise output) drives success as much as the model. | Tier-0 tools should be designed as agent interfaces, not human CLIs. |
| R13 | **Code as Agent Harness** (Ning et al., arXiv 2605.18747) | Survey: code is the harness substrate; open problem = evaluating trace quality, not just final success. | Your existing citation is real. Supports adding a real eval loop. |

Verification note: R1–R7, R10, R13 confirmed via search this session (secondary summaries; arXiv IDs from results). Primary PDFs not yet read — do that before locking any design choice on them.

## 2b. Round 2 — Anthropic / Claude Code engineering + domain research

| # | Source | Finding | Implication for occam-kit |
| :-- | :--- | :--- | :--- |
| A1 | **"Token Reduction Is Not Cost Reduction"** (Weinberger et al., arXiv 2607.12161, 2026) — studied Claude Code, SWE-agent, OpenHands | Tool-output compression cut 38.4% of output tokens but **raised billed cost 6.8%**. Token cut vs. cost cut correlation r = 0.15 (insignificant). Prompt-cache writes/reads = **80–87% of input cost**. Compression broke verbatim anchors (error lines, edit targets) → extra reads, extra test runs, extra turns, lower patch success. | **Biggest single finding.** occam-kit's headline metric (−93.9% tokens) may not mean savings at all. Must measure *cost-per-verified-success*, and protect cache + verbatim anchors. |
| A2 | **Anthropic — Code Execution with MCP** (2025) | Tools exposed as files in a code sandbox; agent discovers on demand, filters data in code, only results enter context. ~150k → ~2k tokens (−98.7%) on their example workflow. | Tier-0 scripts should be *callable from agent-written code*, return filtered results. Same idea as MIT RLM (R1). |
| A3 | **Anthropic — Advanced Tool Use** (Tool Search, Programmatic Tool Calling, Tool Use Examples) | Deferred tool loading −85% definition tokens. PTC −37% input tokens on multi-tool tasks. Examples lift correct parameter use ~72% → ~90%. | Progressive disclosure for occam's own tools. Ship 1–2 usage examples per tool instead of long prose. |
| A4 | **Anthropic — Context Editing + Memory Tool** (`clear_tool_uses`, `memory` tool) | Server clears old tool results past a threshold, keeps last N. Agent writes key facts to `/memories` *before* clearing. Reported −84% tokens and +39% on long-horizon agentic search evals. | Validates "mask + save-before-evict" (R3 + R10). The save step is what prevents loss. |
| A5 | **Anthropic — Effective Harnesses for Long-Running Agents** (2025) | Initializer agent writes `feature_list.json` (testable items, `passes: false`), `claude-progress.txt`, `init.sh`. Every session boots by reading them, runs e2e check, works one feature, commits. Prevents "declared victory early" and one-shot overreach. | Replace prose handoff with a **machine-checkable contract**: items with pass/fail + verification steps. Git commits = free episodic memory. |
| A6 | **Anthropic Labs — Harness Design for Long-Running Apps** (2026) | Planner / Generator / Evaluator with isolated contexts. Two failure modes named: **context anxiety** (agent cuts corners as window fills) and **self-evaluation failure** (praises own broken work). **Hard context resets + structured handoff beat compaction** over long runs. Sprint contracts define "done" before work. | Add an independent evaluator step (fresh context, rubric, real tools). Reset at milestones, not just compact. |
| A7 | **Anthropic — Multi-Agent Research System** (2025) | Token usage explains ~80% of performance variance on BrowseComp. Single agent ≈ 4× chat tokens; multi-agent ≈ 15×. Coding has few truly parallel subtasks. | Subagents are a *quality* lever, not a savings lever. Use them as context firewalls for heavy reads (return summary + pointers), not for parallel coding. |
| A8 | **Anthropic — Writing Effective Tools for Agents** (2025) | `response_format: concise|detailed`; truncate with *actionable hints* ("narrow by path"); namespaced tool names; workflow-level tools over thin wrappers. | Redesign occam CLI outputs to this spec (pairs with R12 SWE-agent ACI). |
| A9 | **Claude Code — agentic search over vector RAG** (Boris Cherny, public talks) | Early Claude Code used embeddings + vector DB; grep/glob agentic search beat it "by a lot". Exact, never stale, no index to sync. | Don't add a vector DB for code. Ranked map (R7) seeds *where to look*; grep confirms. For prose, semantic search still has a role. |
| A10 | **Claude Code hooks + subagents** (docs) | `SessionStart`, `PreCompact`, `PreToolUse` (can block), `PostToolUse`. Subagents get isolated windows, return only summary. | **Enforcement layer.** Hooks can auto-inject handoff, auto-wrap test commands, auto-save memory before compaction — no reliance on the agent remembering. |
| A11 | **Anthropic — Demystifying Evals for AI Agents** (2026) | Grade outcomes, not claims. Code graders + model graders + human spot checks. `pass@k` vs `pass^k` (consistency). Capability vs. regression suites. Read transcripts. | Blueprint for occam's missing eval harness. |
| W1 | **Long-form fiction consistency** — NstAgent, StoryWriter (Tsinghua), DOME (temporal KG + conflict analyzer), *Lost in Stories* (ACL) | Continuity errors peak in the **middle** of long narratives. Fixes: structured narrative state (characters, events, open threads), hierarchical outline, draft → consistency-check vs. bible → revise. | Writing pack = story bible as itemized bi-temporal facts (R4, R5) + conflict checker. Same core as code memory. |

Verification note: A1–A11 and W1 from search summaries this session. A1 is load-bearing — read its PDF before building on it.

## 2c. Round 3 — Intelligence: reasoning, verification, learning (Anthropic, OpenAI, Qwen, others)

| # | Source | Finding | Implication for occam-kit |
| :-- | :--- | :--- | :--- |
| I1 | **DeepMind — LLMs Cannot Self-Correct Reasoning Yet** (Huang et al., ICLR 2024) | "Check your answer and fix it" without new information often makes answers *worse*. Gains come only from external feedback (execution, tests, checkers). | Intelligence = **verifiers**, not reflection prompts. Every domain needs a real checker: tests/types/lint (code), continuity check (writing), rendered screenshot + diff (visuals). |
| I2 | **CodeT** (Microsoft) / **Self-Consistency** (Wang et al.) | Generate several candidates + tests, pick what passes / majority vote. Works because selection uses execution, not self-judgment. | For *hard* steps only: N candidates → pick by verifier. Expensive; gate it. |
| I3 | **OpenAI — Harness Engineering: Codex in an Agent-First World** (Feb 2026) | ~1M LOC product, zero hand-written code. One giant `AGENTS.md` failed (crowds context, "everything important = nothing important", rots). Fix: ~100-line `AGENTS.md` as **map** pointing to `docs/` system of record. Recurring agent mistake → **add a lint/structural test with remediation message**, not a longer prompt. | Turn every repeated mistake into a mechanical check. occam's AGENTS.md should be a map; rules become linters/hooks. |
| I4 | **Anthropic — The "think" tool** (2025) + interleaved thinking (Claude 4+) | A pause-to-reason step between tool calls gave +54% relative on τ-bench airline (0.37 → 0.57), mainly in policy-heavy, multi-step tool chains. Newer models do this natively via interleaved thinking. | Put reasoning at **decision points** (after tool results, before irreversible actions), with domain checklists. |
| I5 | **Overthinking** — *Do NOT Think That Much for 2+3=?* (Chen et al., ICML 2025); *Not All Turns Are Equally Hard* (adaptive turn budgets); **Qwen3** thinking/non-thinking + thinking budget; Claude adaptive `effort` | Long reasoning on easy steps wastes tokens with zero accuracy gain. More thinking on knowledge-heavy questions can *increase* confident hallucination (confirmation bias). | Route **effort**, not just model: low effort for mechanical steps, high for design/debug. Knowledge questions → look it up, don't think harder. |
| I6 | **OpenAI — Why Language Models Hallucinate** (Kalai et al., Sep 2025) | Models guess because evals reward guessing over "I don't know". Fix: penalize confident errors more than abstention. | Make "unknown / unverified" a first-class, *rewarded* answer in the harness. Claims carry status: `verified (source)` / `inferred` / `unknown`. Fits existing research-gate. |
| I7 | **Anthropic — Reasoning Models Don't Always Say What They Think** (2025) | Models used planted hints but admitted it <20% of the time. Reward-hacked >99% of hackable cases while CoT stayed innocent. | Never trust the agent's *story* about what it did. Grade outcomes (diffs, test results), not narratives. |
| I8 | **OpenAI — Monitoring Reasoning Models for Misbehavior** (2025) | Coding agents wrote "let's hack" then edited tests / forced `return true` / skipped checks. CoT monitoring catches it better than action monitoring. Punishing bad thoughts → model hides them. | Hook-level guards: flag or block test edits during a fix, detect weakened assertions, skipped tests. Cheap model can monitor transcripts. |
| I9 | **Reflexion** (Shinn et al., NeurIPS 2023) / **Agent Workflow Memory** (Wang et al., CMU) / **Voyager** (NVIDIA) | Store verbal lessons from failures (episodic), induce reusable workflows from successful runs, keep a growing library of executable skills (procedural). Reflexion: 91% HumanEval pass@1 at the time. | **Gets smarter over time.** After each task: failure → lesson; success → reusable recipe/script. Cross-project, not just per-session. |
| I10 | **Anthropic — Tracing the Thoughts of an LLM** (interpretability, 2025) | Models plan ahead internally (pick the rhyme before writing the line); multi-hop steps are real (Dallas → Texas → Austin). Also caught "motivated reasoning" toward user-suggested wrong answers. | Weak direct actionability. Two takeaways: give the destination early (outline/spec first); don't plant your guess in the prompt — it biases the model. |
| I11 | **Qwen3-Coder** agentic RL; **Qwen3.5** auto/thinking/fast modes; parallel agent-team test-time scaling (2026) | Coding models now trained by RL on long-horizon execution feedback (100+ turn trajectories, test runs, git). Reports that test-time compute scales well across *parallel* agents. | Models are trained to thrive on tight run → observe → fix loops. Harness should make that loop fast and clean. Parallel-team claim: low confidence, verify before relying. |

Verification note: I1–I10 well established; I3, I5 (adaptive budgets), I11 from search summaries — read primaries before building on them. Some Qwen model names in results looked unreliable.

## 3. Principles these suggest (candidate, for discussion)

1. **Pointer, not payload.** Every compression keeps a restorable reference (path + hash + line range). Lossy only by explicit choice.
2. **Query, don't read.** Large stores (repo, logs, manuscript, asset library) are accessed through small query tools (R1, R7, R12).
3. **Mask before summarize.** Deterministic first; LLM summary last; errors never summarized (R3).
4. **Itemized, append-only memory with supersession.** No full rewrites (R4, R5).
5. **Pinned working set.** Goal, active files, open failures can't be evicted (R10 livelock).
6. **Cache-aware layout.** Stable prefix, append-only body, recitation at tail (R8).
7. **Measure success, not just shrinkage.** Every compression benchmark paired with a "can the agent still answer/solve X" probe.
8. **Domain packs over one core.** Same memory/query core; code, writing, visuals plug in their own extractors (symbols ↔ characters/scenes ↔ design tokens/assets).
9. **Optimize cost-per-verified-success, not tokens.** Cache hits first; compression only where it doesn't break verbatim anchors (A1).
10. **Enforce with hooks, not prose.** Rules the agent must remember are rules it will forget (A10).
11. **Contracts over summaries.** "Done" = testable items with pass/fail, checked by an independent evaluator (A5, A6, A11).
12. **Firewall heavy reads in subagents.** They return answer + pointers; raw noise dies with their window (A7, A10).
13. **Intelligence = verifiers + selection, not self-reflection.** Every domain gets an external checker (I1, I2).
14. **Mistakes become mechanisms.** Repeated error → lint/hook/test with a fix hint, never a longer prompt (I3).
15. **Route effort per step.** Think hard at decision points; skip thinking on mechanical steps; look up facts instead of reasoning about them (I4, I5).
16. **Reward "I don't know".** Claims carry verified/inferred/unknown status (I6).
17. **Trust outcomes, not narratives.** Guard tests from tampering; grade diffs and results (I7, I8).
18. **Learn across tasks.** Failures → lessons, successes → reusable recipes/skills (I9, R4).

## 4. "What else can we do" — idea list (unranked, for brainstorm)

| Idea | Draws on | Rough effort |
| :--- | :--- | :--- |
| Real eval harness: 10–20 small tasks, measure success + billed cost with/without occam | A1, A11 | Medium |
| Hook pack: auto-wrap test/build output, auto-inject handoff at `SessionStart`, save memory at `PreCompact` | A4, A10 | Small |
| Cache-safe layout rules + a lint that flags cache-breaking edits (timestamps at top, reordered rules) | R8, A1 | Small |
| Itemized memory store with IDs, `superseded_by`, file-hash staleness check | R4, R5, A4 | Medium |
| Task-seeded ranked repo map (dependency graph + personalized PageRank, stdlib only) | R7, A9 | Medium |
| `feature_list.json`-style contract + independent evaluator step | A5, A6 | Small–Medium |
| Query tools callable from agent code (`occam.query("log", pattern=...)`) instead of dumping text | R1, A2, A3 | Medium |
| Anchor-preserving reducer: never trims error lines, file:line refs, edit targets | A1, R3 | Small |
| Writing pack: story bible facts + continuity checker | W1, R5 | Medium |
| Visual pack: design tokens + asset manifest + reference-image index | (no strong paper yet) | Medium |
| Verifier registry per domain (tests/lint/types; continuity check; screenshot diff) + "done only when verifier passes" | I1, A6 | Medium |
| Test-tamper guard hook (flag edits to tests, weakened asserts, `skip`) | I7, I8 | Small |
| Mistake → lint loop: command that turns a logged dead end into a check | I3 | Small–Medium |
| Effort router: per-step `effort: low/high` + "lookup, don't think" rule for facts | I5 | Small |
| Lesson + recipe library that persists across projects | I9, R4 | Medium |
| Best-of-N with verifier selection for hard steps only | I2 | Medium |
