# Standalone skills · instruction budget

All six skills retain their existing local guides and templates. Routine tasks use the main instructions alone when the host honors selective loading. No setup, external API or paid add-on is needed for the skills themselves.

## Reproduce the two comparisons

Run `python3 tools/measure_skills.py` from the repository root. This uses the repository's [estimator](../scripts/token_budget.py), prints the counts and regenerates both README charts offline. Each [baseline](baselines/) stores the full text of each historical SKILL.md keyed by folder name. These JSON files are excluded from the installable packages.

For each file, parse the header and body, estimate the characters in `name: description` and in the body separately, then round each estimate up after dividing by four. Add the rounded values. Percentage change is 100 × (current − baseline) / baseline. Different tokenizers, languages and host formatting can change actual counts.

### GitHub [v1.2.0](https://github.com/Moeraafatz/adhd-kit/tree/2bc43a8abddaa733bd7c4ddea382d68888250e59/skills) versus the current files

| Main instructions | GitHub | Current | Change |
| --- | ---: | ---: | ---: |
| Core | 473 | 311 | −34.2% |
| Brainstorm | 211 | 298 | +41.2% |
| Research | 210 | 298 | +41.9% |
| Code | 254 | 310 | +22.0% |
| Visual | 397 | 295 | −25.7% |
| **Same five bodies** | **1,545** | **1,512** | **−2.1%** |
| All bodies, including Creative only in the current set | 1,545 | 1,988 | +28.7% |
| All names and descriptions, five then six | 260 | 164 | −36.9% |

The old five depended on external tools. Their replacements supply instructions for working in a conversation. Creative had no GitHub counterpart. For an illustrative host loading every description and just the Code body, the estimate changes from 260 + 254 = 514 to 164 + 310 = 474. A different loading strategy changes that comparison.

### Prior standalone development draft versus the current files

The draft was an intermediate version of the same six skills. These percentages describe editing progress during development.

| Main instructions | Draft estimate | Current estimate |
| --- | ---: | ---: |
| Core | 438 | 311 |
| Brainstorm | 370 | 298 |
| Research | 476 | 298 |
| Code | 494 | 310 |
| Visual | 419 | 295 |
| Creative | 939 | 476 |
| **All six bodies combined** | **3,136** | **1,988** |
| **All six discovery descriptions with names** | **274** | **164** |

The repository estimates one token per four characters, rounding up per item. Discovery text decreased 40.1% and the sum of the main bodies decreased 36.6%. A host can load just one skill. The combined figure does not represent a typical prompt. Optional references, conversation history, tools, internal processing and replies are outside the estimate.

## Quality checks that must stay in scope

| Narrow request | Minimum useful answer | Avoid |
| --- | --- | --- |
| Hand off two changed deadlines | Preserve who changed which date and what remains conditional | Replaying the full thread |
| Decide between two options | Give the choice, leading reason and reversal condition | Extra alternatives and an unnecessary interview |
| Turn a study into a headline | Verify the population, outcome and magnitude together against the source | Adding a cause implied only by the brief |
| Repair a lost false value | Distinguish missing, invalid and false. Test the boundary and the affected path. | Whole-project logs or claims about unrun tests |
| Evaluate a mobile layout | Identify the blocking issue and a test using real content at the intended width | Claims of measured contrast without evidence |
| Rewrite only two lines | Preserve character voices, language and locked constraints | Adding a shot list or research essay |

For complex requests, the scope expands. A full film treatment can still include the script, direction, lighting, sound and edit. A consequential claim can require competing evidence. A risky software change can require broad verification. Shorten surrounding explanation before removing essential work.

## Validation boundary

The package tests check file size, the presence of the default instructions, local references and archive integrity. They cannot measure user satisfaction or quota. The earlier blinded pilot used the previous versions. No additional live model benchmark was run for this revision.
