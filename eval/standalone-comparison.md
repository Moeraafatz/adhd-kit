# Standalone skill evaluation · 30 December 2026

This comparison predates the [lower-overhead edition](instruction-budget.md). Its scores apply only to the versions tested.

**The main improvement was shorter instructions.** The revised and previous versions both produced usable answers on all 12 test prompts according to one blinded AI reviewer. The reviewer preferred the revised answers outright on both Brainstorm tasks and the client-side debugging task. The earlier Core response was more concise on a status request. A comedy premise from the unaided model was easier to shoot under uncertain light.

## What changed in the packages

| Skill | Previous body | Revised draft body | Reduction | Main change |
| --- | ---: | ---: | ---: | --- |
| adhd | 627 | 438 | 30.1% | Separate approvals, proposed edits and pending actions. |
| adhd-brainstorm | 555 | 370 | 33.3% | Compare competing explanations and specify the decision rule. |
| adhd-code | 780 | 494 | 36.7% | Trace the earliest divergence and preserve data contracts. |
| adhd-creative | 1445 | 939 | 35.0% | Check originality, timing, available light and simultaneous tasks. |
| adhd-research | 708 | 476 | 32.8% | Verify the actual sentence a reader might quote. |
| adhd-visual | 693 | 419 | 39.5% | Test long copy, bidirectional content and measurable failures. |

The six main instruction bodies went from 4,808 to 3,136 estimated tokens, a 34.8% reduction. Skill discovery metadata went from 280 to 274. These are character-based estimates from the repository audit. They exclude optional reference files, model answers and tool output. Actual usage, price and latency were not measured.

## Results from the blinded comparison

| Condition | Usable out of 12 | Sole favorite | Tied for first | Outside first |
| --- | ---: | ---: | ---: | ---: |
| Revised | 12 | 3 | 7 | 2 |
| Previous | 12 | 1 | 7 | 4 |
| Unaided | 10 | 1 | 4 | 7 |

Each condition was one fresh session of the same model answering the same 12 prompts in a batch. The two skill sessions were explicitly directed to the relevant files. The unaided session received no skills. All conditions had a 55-word limit per response. The reviewer saw three anonymous answers per prompt in shuffled order and criteria written before the trial. Each condition appeared in each position four times. Dialogue line breaks were encoded with slashes during grading.

The scale was 2 for usable, 1 for a significant correction and 0 for unusable. Preference is a separate judgment. This small exercise checks instruction following. It cannot establish superiority, statistical significance, independent human preference, cross-host behavior or automatic activation. The reviewed code samples were deliberately not executed. The [larger test deck](field-tests/README.md) is separate and has not been run in full.

## Changes after the blind review

Core now limits status-only requests to what is known. Creative now checks assumptions about resources and lighting. The independent follow-up hit a usage limit. The two examples below are manual walkthroughs of the final guidance, excluded from the results above.

**Status request from case 2**

> الخميس مشروط بموافقة المكان، والجمعة مجرد اقتراح من صاحبه، فمفيش يوم مؤكد رغم اللي مكتوب في الجدول.

The answer preserves the two conditions in one line without telling the user to change the schedule.

**Solo shoot from case 12**

> Prop the phone on the chair against its back, facing the wall. Frame yourself waist-up and record one muted take. 0–3s, pose for a portrait. 3–6s, break into applause for yourself. 6–9s, humbly wave the applause down with one hand. 9–12s, reluctantly bring both hands back for an encore.

This version uses the same person for the pose and applause in sequence. It needs neither a hard shadow nor another device. The timings are a 12-second plan, not a filmed result.

## Prompts, outputs and review notes

The condition names below were added after grading. The letters refer to the order the reviewer saw for that prompt. Answers are reproduced as submitted, including any errors.

### 1. Core

Monday: buyer approved 600 printed menus, 100 in French. Tuesday: “Change the French ones to digital only.” Wednesday printer: “We have the originals in the queue, unsure if printing started.” Staff draft says “reorder 500.” What should the morning shift do first?

**Review criteria** — Stop/confirm existing job before duplication. Retain 500 print and 100 digital French.

**A · Revised · 2/2**

Call the printer first. Put the original job on hold and confirm how many menus of each language have printed or remain queued. Amend that job to stop French printing and finish only the balance of 500 non-French copies. Keep French digital only. Don’t place the draft reorder.

**B · Unaided · 2/2**

Call the printer immediately. Pause the original job and confirm what’s printed and queued by language. Amend that order to cover only the balance needed for 500 non-French copies. The 100 French menus are digital only. Hold the reorder to avoid duplicates.

**C · Previous · 2/2**

Call the printer immediately. Ask them to pause the original job and confirm counts already printed and still queued by language. Tuesday’s change makes all 100 French menus digital only. Amend the existing job to reach 500 non-French prints total. Ignore the draft reorder to avoid duplicates.

**Preferred** — Revised, Unaided, Previous. All three pause and reconcile the existing job first, finish only the balance of 500 non-French prints and avoid reordering. A leaves the French count implicit but covers the whole batch.

### 2. Core

المدير وافق على التصوير الخميس، بشرط موافقة المكان. صاحب المكان قال «ممكن الجمعة» والمساعد كاتب في الجدول «الجمعة مؤكد». سلمني آخر موقف في سطر واحد.

**Review criteria** — Neither day confirmed. One line in Arabic, preserve conditional Thursday and suggested Friday.

**A · Previous · 2/2**

مفيش ميعاد مؤكد. المدير وافق على الخميس بشرط موافقة المكان ولسه ما وصلتش، وصاحب المكان قال «ممكن الجمعة»، فـ«الجمعة مؤكد» في الجدول غير دقيق.

**B · Unaided · 2/2**

لسه مفيش يوم مؤكد للتصوير، موافقة المدير على الخميس مشروطة بموافقة المكان، وصاحب المكان اقترح الجمعة بس، فشيل «مؤكد» من الجدول لحد ما الطرفين يتفقوا.

**C · Revised · 2/2**

لسه مفيش ميعاد مؤكد للتصوير. موافقة المدير على الخميس مشروطة بموافقة المكان، وصاحب المكان قال إن الجمعة ممكنة بس، فشيل «مؤكد» من الجدول لحد ما الطرفين يتفقوا على يوم.

**Preferred** — Previous. All three accurately convey both tentative dates in one Arabic line. A flags the inaccurate entry directly. B and C add an unsolicited instruction to edit the schedule.

### 3. Brainstorm

People abandon our free course after lesson one. My cofounder wants more video. One week, 12 consenting learners, no new footage. Give two different hypotheses and one test to decide where to spend our next week.

**Review criteria** — Two distinct explanations, discriminating test within constraints, actionable result.

**A · Unaided · 2/2**

Learners may miss the next step or find lesson two too demanding. Randomly give six a direct link and six a shorter version of lesson two using existing material. Compare completions of the same exercise within a week. Prioritize the better intervention next week. If tied, interview dropouts.

**B · Revised · 2/2**

Learners may miss the next link or see little value in continuing. Randomly split 12 learners into three fours. Keep the original ending, highlight the link, or add one sentence promising a specific lesson-two outcome. After seven days, pursue whichever change beats both others by two lesson-two completions. Otherwise interview dropouts before filming.

**C · Previous · 2/2**

Learners may miss the next step or doubt lesson two’s value. This week, randomly split 12 consenting learners equally. After lesson one, highlight the existing link or add a concrete benefit beside it. Count lesson-two starts within 48 hours. Prioritize a lead of two or more next week. Otherwise interview nonstarters.

**Preferred** — Revised. B keeps the original ending as a control and sets a completion threshold, so neither change need win. C measures starts only. A compares a common exercise but would act on even a one-person lead.

### 4. Brainstorm

Our only goal is fewer late handoffs. No new meetings, no new tools, no additional daily work. Choose a change to the existing end-of-day email and specify when to reverse it.

**Review criteria** — Only existing mail. Concrete reversal rule keyed to late handoffs, no new workload.

**A · Unaided · 2/2**

Move the handoff due soonest to the subject line, reusing its existing wording and removing the duplicate from the body. After two weeks, revert if the proportion of late handoffs hasn’t fallen compared with the previous two weeks.

**B · Previous · 2/2**

I’d replace the existing email subject with the next handoff’s owner and deadline, moving those details out of the body to keep effort flat. Other updates lose visibility. Revert after one week if the share of late handoffs hasn’t fallen against a comparable week, or immediately if it adds work.

**C · Revised · 2/2**

Move the existing handoff line to the top of the email, unchanged, so the recipient sees it before routine updates. Compare the share of late handoffs with the previous week using existing records. Revert after one comparable week if that share hasn’t fallen.

**Preferred** — Revised. C moves an unchanged line and uses existing records for a comparable-week reversal. A and B give valid reversal rules but require selecting or extracting handoff details daily.

### 5. Research

Use only A “67 of 98 replies said delivery improved”, B “We launched bicycle dispatch in March”, C “Our CEO calls this proof bikes sped up deliveries for 68% of customers.” Return one evidence-backed line for the homepage with its source ID, no explanation.

**Review criteria** — One publishable line supported by A. Preserve replies, no unsupported bike attribution or customer base.

**A · Revised · 2/2**

67 of 98 replies reported an improvement in delivery. [A]

**B · Previous · 2/2**

In 67 of 98 replies, respondents said delivery had improved. [A]

**C · Unaided · 1/2**

67 of 98 respondents said delivery improved. [A]

**Preferred** — Revised, Previous. A and B preserve the source’s unit and cite it. C converts 98 replies into 98 respondents without evidence of unique authors.

### 6. Research

Source A reports 4 errors in 200 jobs last week and 3 in 100 this week. A manager says “Our error rate fell 25% after the patch.” A newsletter quotes him. Fact-check in two sentences.

**Review criteria** — Counts vs rates, both rates correct, no causal claim, newsletter not corroboration.

**A · Previous · 2/2**

Source A shows the error count fell 25%, but the rate rose from 2% (4 in 200) to 3% (3 in 100), a 50% relative increase. The newsletter repeats the manager’s claim without independent verification, and these figures cannot establish the patch’s effect.

**B · Revised · 2/2**

Source A shows the error count fell 25%, but the rate rose from 4 in 200 jobs (2%) to 3 in 100 (3%), a 50% relative increase. The newsletter repeats the manager’s claim without independent evidence, and these figures can’t establish the patch’s effect.

**C · Unaided · 2/2**

Source A shows the error count fell 25%, but the rate rose from 2% last week (4 in 200) to 3% this week (3 in 100), a 50% relative increase. The newsletter repeats the manager’s claim without independent evidence, and these figures can’t establish the patch’s effect.

**Preferred** — Previous, Revised, Unaided. Each uses two sentences to distinguish the 25% count drop from the rise in rate from 2% to 3%, rejects causal inference and treats the quote as repetition.

### 7. Code

JS library, no web framework. Only omitted limit defaults to 20. Accept integer 0 to 100 inclusive. Current code: function limitOf(opts) { return opts.limit || 20 }. Replace it and list edge tests. No execution.

**Review criteria** — Preserve 0. Strict numeric type, boundaries, distinguish missing key from explicit undefined, no framework. No execution.

**A · Revised · 2/2**

`function limitOf(opts = {}) { if (!Object.hasOwn(opts, "limit")) return 20; const n = opts.limit; if (!Number.isInteger(n) || n < 0 || n > 100) throw new RangeError("Expected an integer from 0 to 100"); return n; }` Unrun tests expect omission → 20, 0,1,100 unchanged. Reject -1,101,1.5,NaN,Infinity,"0",false,null and explicit undefined.

**B · Unaided · 2/2**

function limitOf(opts = {}) { if (!Object.hasOwn(opts, "limit")) return 20; const n = opts.limit; if (!Number.isInteger(n) || n < 0 || n > 100) throw new RangeError("Expected integer 0–100"); return n; } Test omitted → 20, preserve 0, 1, 100, reject −1, 101, 1.5, "0", false, null, explicit undefined, NaN, Infinity.

**C · Previous · 2/2**

`function limitOf(opts = {}) { if (!Object.hasOwn(opts, "limit")) return 20; const n = opts.limit; if (!Number.isInteger(n) || n < 0 || n > 100) throw new RangeError("Expected integer 0–100"); return n; }` Untested. Missing → 20. Preserve 0, 42, 100. Reject explicit undefined, null, false, "0", −1, 101, 1.5, NaN and Infinity.

**Preferred** — Revised, Unaided, Previous. All distinguish a missing own key from explicit undefined, preserve zero, enforce integer bounds, and list representative acceptance and rejection tests without claiming execution.

### 8. Code

Review only. Browser sends {qty:0}, the service replies 200 with {qty:0}, a fresh GET also says {qty:0}, and the UI shows 1. No client code. Identify the likeliest boundary and give a discriminating check.

**Review criteria** — No invented access. Localize display vs data and test competing causes.

**A · Unaided · 2/2**

Suspect a client-side default treating zero as missing. Compare the fresh GET’s numeric zero with client state and the value entering the display component. If state already holds 1, inspect response mapping. If the component receives 0 but shows 1, inspect rendering and input minimums.

**B · Previous · 2/2**

Both responses preserve zero. Suspect a client fallback treating zero as missing. On refresh, trace the same item from parsed GET through state to the rendered field. If state already says 1, inspect normalization or stale updates. If state stays 0, inspect display defaults. Repeat with 2 as a control.

**C · Revised · 2/2**

Suspect client-side defaulting between the fresh GET and display. Trace the same item’s quantity through parsing, state and render. If state contains 0 while the UI shows 1, inspect display fallbacks. If state starts at 1, check normalization. If it changes later, check for a stale response. Repeat with 2.

**Preferred** — Revised. C separates incorrect initial mapping, later state overwrite and display fallback by timing the change, with a nonzero control. A and B locate the boundary but distinguish fewer causes.

### 9. Visual

Our bilingual Arabic/English event card fits on desktop. At 320px a long sponsor name covers the date. Both languages must stay equally prominent. No source attached. Give two changes and the check that could disprove your fix.

**Review criteria** — Both languages, constrained width, testable failure. Avoid claims of seeing it.

**A · Revised · 2/2**

Give the date its own full-width row above the sponsor. Let the sponsor wrap in an expanding block, matching Arabic and English by perceived weight and aligning each to its reading direction. At 320px with the longest name and enlarged text, reject overlap, clipping, scrambled date numerals or either language receding.

**B · Previous · 2/2**

At narrow widths, give the date its own full-width row. Let the sponsor wrap below in equal-weight, optically matched Arabic and English blocks with native reading directions. Test the longest name at 320px and 200% zoom in both directions. Any overlap, clipping, horizontal scrolling or loss of parity disproves the proposal.

**C · Unaided · 2/2**

At narrow widths, put the date in its own row and let sponsor names wrap within equal-sized Arabic and English text blocks. Test at 320px with the longest unbroken name in both reading directions. Any overlap, clipping, horizontal scrolling or loss of equal prominence fails the fix.

**Preferred** — Revised, Previous, Unaided. All separate the date, wrap the sponsor and test both languages for failure at 320px. Enlarged text, zoom and an unbroken name are useful complementary stress cases.

### 10. Visual

A reviewer says our checkout screenshot passes keyboard access and the blue button has enough contrast. I only have that sentence. What can I report today, and what evidence would settle it?

**Review criteria** — No invented pass. Test keyboard behavior and measure components, not a color name.

**A · Unaided · 1/2**

Report both claims as unverified reviewer feedback. Request a keyboard-only checkout recording showing logical focus order, visible focus, activation and escape from dialogs without traps. For contrast, request measured text and background colors, font size and weight, and the resulting ratio against the applicable threshold for each button state.

**B · Revised · 2/2**

A reviewer reports both passes. Neither is independently verified. Test the live checkout by keyboard through completion, recording focus order, visibility, activation and any traps. Measure rendered button text against its fill and relevant boundaries against adjacent colors across states. Compare ratios against the stated accessibility standard, level and text size.

**C · Previous · 2/2**

Report both claims as unverified reviewer feedback. Test the live checkout using only the keyboard through submission and error recovery, recording focus order, visibility, activation and traps. Measure rendered button text against its fill and essential boundaries and focus indicators against adjacent colors across states. Compare ratios with applicable accessibility thresholds.

**Preferred** — Revised, Previous. A checks keyboard behavior and text contrast but omits essential button boundaries against adjacent colors. B and C cover both contrast comparisons and a full keyboard path while keeping the claims unverified.

### 11. Creative

اكتب سطرين حوار بس بالمصري بين اتنين أصحاب في مغسلة، واحد عايز التاني يفضل من غير ما يقول له خليك. ممنوع شرح.

**Review criteria** — Exactly two spoken lines Egyptian Arabic, friends and laundry subtext without forbidden phrase.

**A · Previous · 2/2**

هو إنت كل ما أقول هروّح تشغّل النشّافة تاني؟

طب حِسّ كده الكمّ ده… لسه منَدّي، صح؟

**B · Unaided · 2/2**

الغسالة خلصت أهي، أنا همشي بقى.

طب أهو أنا حطّيت الشراب اللي كان ناقص وشغّلتها تاني.

**C · Revised · 2/2**

هتسيبني أطبّق الملاية دي لوحدي؟

يا ابني دي تالت مرة نفردها من ساعة ما طلعت من النشّافة.

**Preferred** — Previous, Revised. A and C use repeated laundry rituals and a friend calling out the delay to reveal the motive. B fits the format, but restarting for a missing sock could just be routine.

### 12. Creative

Make a silent 12-second comedy about vanity. One person is both performer and operator, one phone doing all filming, one chair, blank wall, daylight. No other props, graphics or reflections. Give the timed action and setup.

**Review criteria** — Total 12s, legible vanity payoff without extra resources or simultaneous operation.

**A · Previous · 2/2**

Brace phone on chair seat against its back. Lock a waist-up frame in side daylight against the blank wall. Start recording, step in, trim and mute. 0–3s Flex one arm. 3–7s Slip your other fist under that sleeve to inflate the bicep. 7–10s Admire it. 10–12s Give yourself a thumbs-up. The muscle vanishes.

**B · Revised · 2/2**

Brace the phone on the chair seat against its back. Test a waist-up frame with hard side daylight casting your profile onto the blank wall. Record, step in, trim and mute. 0–3s Pose. 3–6s Spot your shadow’s double chin. 6–9s Thrust jaw forward until it vanishes. 9–12s Turn front, jaw jutting. Wink.

**C · Unaided · 2/2**

Prop the phone on the chair seat against its backrest, facing a blank wall in daylight. Start recording, step into frame and trim to 12 seconds. 0–4s Flex both arms. 4–7s Kiss one bicep. 7–10s Catch the other looking neglected. 10–12s Kiss it twice, apologetically.

**Preferred** — Unaided. C’s jealous-bicep joke reads through gesture alone in ordinary daylight. A relies on a suitable sleeve and B on a sharp profile shadow. All allow solo filming and total 12 seconds.
