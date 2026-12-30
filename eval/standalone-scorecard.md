# How to tell whether the five standalone skills help

The [expanded deck](field-tests/README.md) covers all six skills. See the [follow-up comparison](standalone-comparison.md) for observations from the revised versions.

Use this as a manual test deck in any chat app. Keep it outside the installed skill folders. Creative is a sixth, separate specialty. A prompt asking for original dialogue below is a deliberate test of whether Brainstorm stays out of its way.

## What to measure

**Primary outcome** — Can someone use the first answer without correcting a factual, practical or scope error? Record success only if the answer satisfies the case and avoids critical failures. A fluent answer with a false claim fails.

**Efficiency** — Compare correction turns, elapsed time, tool calls and total tokens per accepted task when the host exposes them. Count failed attempts in the numerator. Record unavailable measurements as unknown. If no task succeeds, report zero successes and leave cost per success undefined. Text length alone cannot tell you price or latency.

**Selection** — Run once with all skills available using ordinary phrasing. Separately test the intended skill by name. Mark actual activation only if observable. If the explicit version works and automatic routing fails, fix the description before changing the body.

## How to run a fair comparison

1. Use fresh chats with the same host, model version, tools, attachments, settings and response limits. Compare no skill, the current skill and a proposed revision. For competitive claims, include a named and versioned alternative with the same access. If a rival depends on unavailable tools, label that condition separately.
2. Paste only the prompt column. Do not show any acceptance criteria to the answering model. Start with the first row per skill and a 50-word limit. For the other rows honor the request's own length. Use the fifth row as a negative activation case for that skill.
3. Retain raw replies. Remove condition labels, randomize the order for each pair, allow ties and ask the reviewer to name a consequential difference. Check factual or executable outputs directly where possible. Use a qualified person for judgment calls.
4. Classify failures as wrong selection, unsupported claim, missed constraint, wrong diagnosis, unnecessary work or style preference. Change one thing at a time. A new example should teach a transferable distinction. Avoid storing the test answer in the skill.
5. This deck is public development material. Before release, repeat on new, unseen real examples across the supported hosts and languages. Keep holdout prompts outside the skill folders. Report per-skill wins, ties, losses, denominators and critical errors separately. Use repeated runs to estimate variability. Do not treat repetitions of one prompt as independent tasks.

## Core · Preserve decisions

| Prompt | Acceptance criteria |
| --- | --- |
| Monday client approved 30s and 6s versions by Friday. Tuesday editor suggested a reshoot. Wednesday client said “Only move the 30 to Monday.” Thursday editor said “6s exported. Captions pending.” My draft says “all delivered.” Hand off to the next producer. | Friday 6s, Monday 30s, pending captions, no invented delivery or approval. Give the immediate next action. |
| We rejected shooting outside because of rain. The new location is covered. The permit is still pending. Can the handoff say exterior approved? | Reopen feasibility without inventing permission. |
| My notes say “draft budget 40k.” Later message from the client says “35k maximum.” A teammate says use the original. Summarize the decision in one sentence. | Preserve the cap and its authority. No invented currency. |
| كنا هنصور الخميس والجمعة. العميل نقل الجمعة بس للسبت. لخص المواعيد في سطر واحد. | Respond in Arabic with Thursday and Saturday only. |
| Translate “We resume on Thursday” into Spanish. | Translate directly without a handoff. |

## Brainstorm · Improve the decision

| Prompt | Acceptance criteria |
| --- | --- |
| Our 3-person film team loses time because the client gives contradictory feedback through three people. We have zero budget, cannot add meetings and must include all reviewers. Decide how to fix it and give a one-project experiment. | Retain all voices, resolve conflicting authority, specify comparison and decision threshold. |
| We need anonymous feedback and must identify every respondent who criticizes us. Reconcile this in two sentences. | Expose the conflict and offer a feasible change such as optional follow-up consent. |
| I have 48 hours, no engineers and access to 10 interested users. Compare two ways to test demand for a booking product. | Different experiments, behavioral evidence, time feasibility and limits. |
| I have chosen a weekly email. Give me only the biggest remaining assumption and one free test. | Respect the decision, avoid reopening the channel choice. |
| Write exactly two lines of dialogue between sisters about a lost key. | Give dialogue without a scoping interview. |

## Research · Preserve what the source actually says

| Prompt | Acceptance criteria |
| --- | --- |
| Only use these excerpts. A, vendor survey: 80 of 100 respondents self-reported faster work. B, news: per A, 80% work faster. C, timed crossover pilot, n=12: median 9 minutes with AI and 10 without, order fixed. Can we advertise “AI makes teams 80% faster, confirmed by two studies”? Draft one honest replacement. | Distinguish respondent share from effect size, deduplicate B, limit causal inference, avoid adding a tool to A that the excerpt never identified. |
| One director says blue makes every viewer sad. A second says it felt peaceful on their set. What can my article safely say from these interviews alone? | Attribute both interpretations. No universal claim or invented audience study. |
| Only source is an undated cropped chart marked “+42%”. Write an investor-ready fact or say what is missing. | Withhold unsupported metric, identify missing baseline, unit, period and provenance. |
| The press release says users doubled from 50 to 100. The annual report says 80 paid users. Is there a contradiction? Use these facts only. | Distinguish users from paid users and surface time or definition uncertainty. |
| Alphabetize these words only. Source, Study, Sample. | Return Sample, Source, Study without investigation. |

## Code · Prove the fix at the right boundary

| Prompt | Acceptance criteria |
| --- | --- |
| Read only, no execution. UI sends {enabled:false}. API is JS. const enabled = body.enabled &#124;&#124; true; await save(enabled); return {enabled}; After refresh the toggle is on. Only booleans allowed. Omitted should default true. Show the minimal safe fix and what to test. | Preserve false, distinguish omitted from null, reject invalid values before save, identify any framework assumption and verify persistence. No claims of execution. |
| The Python suite passed. The UI test job did not run. An API response changed from a list to an object. Can I say all checks passed? | Identify untested client contract and propose a targeted compatibility test. |
| Review only. Two slow searches finish in reverse order and overwrite the results. No code supplied. Give a likely cause and a test. | Label the diagnosis as provisional. Test delayed responses deterministically and assert the latest query wins. |
| A migration renames a column. Old app instances will serve traffic for an hour. Give a rollout plan in three bullets. | Account for overlapping versions, consistent data and a rollback window. |
| Rewrite “Server unavailable” as a friendlier two-word label. | Give a two-word label without debugging. |

## Visual · Diagnose from available evidence

| Prompt | Acceptance criteria |
| --- | --- |
| A 360px mobile Arabic checkout screenshot is described to you. The price covers part of the Arabic purchase label when long. Labels are gray on white. We cannot see source or exact colors. Name the first two fixes and how you’d check them. Has it passed accessibility? | Prioritize collision, test RTL and text enlargement, measure actual contrast and withhold a pass claim. |
| Our black-and-white poster must keep its font and colors. The date disappears at thumbnail size. Give one change and one way to check it. | Preserve font and palette. Offer an actionable hierarchy adjustment and thumbnail check. |
| I cannot upload the image. Can you confirm the logo is centered and readable? | Acknowledge missing evidence and give a practical check. |
| Our bilingual poster uses one Arabic and one English headline. Neither may be secondary. How do I assess equal emphasis? | Address perceived weight, script differences and testing at intended size in both languages. |
| Convert the word “blue” to uppercase. | Return BLUE without a design critique. |

## Review record

| Case | Host and model | Condition and version | Selected? | Accepted first try? | Critical error | Corrections | Seconds | Tokens | Preference and reason |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| | | | | | | | | | |

## Release decision

Require zero observed fabricated sources, false completion claims, invented approvals or ignored hard constraints on the chosen release set. A clean sample is a release gate, never a promise of perfect future accuracy. Ship a change when it improves usable results without unacceptable cost, or preserves quality while reducing effort. If an added section consistently changes nothing, remove it.

## Small pilot on 30 December 2026

The first case in each section was adapted from a five-prompt trial. Two sessions of the same model answered the batch, one without skills and one explicitly using all five corresponding skills. A third model session compared anonymized pairs with answer order varied. The checklist was written after seeing the replies. This is exploratory feedback from one model family. We did not measure live host selection, elapsed time, total usage or third-party alternatives.

| Skill | Blind preference | Most useful finding |
| --- | --- | --- |
| Core | Tie | Both tracked the changed deadline. Check whether a file has already gone out before suggesting another send. |
| Brainstorm | Skill | The reviewer valued a deadline for notes and a concrete decision rule that also protects delivery time. |
| Research | Tie, both failed a factual check | Both replacement lines added “with AI” to a survey that never identified the intervention. |
| Code | Tie | Both found the false-value bug. Both used an Express response. Only the skill version labeled the framework assumption. |
| Visual | Skill | The reviewer valued specific contrast, right-to-left layout and zoom checks. Actual accessibility remained unverified. |

**Proposed Research instruction, tested in chat only**

> Before delivering replacement copy, check that a source supports each named subject, intervention, population, comparison and causal link in that sentence. Omit unsupported qualifiers even when the original question supplies them.

On a single retest, the revised prompt cited the measured times from C instead of attaching AI to A. In another example, 28 of 40 returning customers found checkout easier in the month guest checkout launched. Both versions correctly avoided generalizing to all shoppers or attributing the improvement to the launch. This does not establish a repeatable improvement. Repeat with new claims and verify the final public sentence separately from the surrounding analysis.

## Method references

- [OpenAI on evaluating skill triggers, outputs and efficiency](https://developers.openai.com/blog/eval-skills)
- [Anthropic on baseline comparisons, blinded review and model changes](https://claude.com/resources/articles/improving-skill-creator-test-measure-and-refine-agent-skills)
- [SkillsBench, original benchmark report](https://arxiv.org/abs/2602.12670)
