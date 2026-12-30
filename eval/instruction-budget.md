# Standalone skills · instruction budget

All six skills retain their existing local guides and templates. Routine tasks use the main instructions alone when the host honors selective loading. No setup, external API or paid add-on is needed for the skills themselves.

## Count the text directly

[Raw CSV](skill-characters.csv) · [Measurement code](../tools/proof.py) · [Original GitHub files](https://github.com/Moeraafatz/adhd-kit/tree/2bc43a8abddaa733bd7c4ddea382d68888250e59/skills)

Each label consists of a skill name, a colon, a space and its parsed description. Count Unicode code points in each label and add them. The body is the text returned by the same frontmatter parser, with line endings normalized and leading blank lines removed. The results apply to these strings, independent of any model tokenizer.

![Names and descriptions fell from 1,033 characters to 645](../docs/images/discovery.svg)

The reduction is `(1,033 − 645) / 1,033 = 37.6%` rounded to one decimal place. For a host that loads every label and one selected body, the following sums illustrate what could enter the prompt. They exclude host instructions, additional formatting, optional guides, prior messages, tool output and responses.

| Selected skill | Old body | Current body | Old labels + body | Current labels + body |
| --- | ---: | ---: | ---: | ---: |
| Core | 1,891 | 1,244 | 2,924 | 1,889 |
| Brainstorm | 843 | 1,190 | 1,876 | 1,835 |
| Research | 837 | 1,189 | 1,870 | 1,834 |
| Code | 1,013 | 1,238 | 2,046 | 1,883 |
| Visual | 1,586 | 1,177 | 2,619 | 1,822 |
| Creative | — | 1,903 | — | 2,548 |

A host with just one skill installed can tell a different story. With only Research, the label and body grew from 1,024 to 1,290 characters. The smaller catalog helps most when several skills are available together. No actual session costs were measured.

### Check the published files

Run from the repository root with Python 3.9 or newer. The first command compares generated files with the checked-in copies without rewriting them. The second also checks each ZIP against the corresponding skill sources and license.

```sh
python3 tools/proof.py --check
python3 -m unittest discover -s tests -p test_standalone_skills.py
```

For the baseline, compare the five JSON values in [v1.2.0.json](baselines/v1.2.0.json) with the matching `skills/<name>/SKILL.md` files at commit `2bc43a8`. With just the ZIPs and [SHA256SUMS](../packages/SHA256SUMS) downloaded, run `shasum -a 256 -c SHA256SUMS` from the package directory on macOS or `sha256sum -c SHA256SUMS` on Linux. A match checks file integrity against this manifest.

## Estimated tokens

Run `python3 tools/measure_skills.py` from the repository root. This uses the repository's [estimator](../scripts/token_budget.py), prints the counts and regenerates both estimated-token charts offline. Each [baseline](baselines/) stores the full text of each historical SKILL.md keyed by folder name. These JSON files are excluded from the installable packages.

For each file, parse the header and body, estimate the characters in `name: description` and in the body separately, then round each estimate up after dividing by four. Add the rounded values. Percentage change is 100 × (current − baseline) / baseline. Different tokenizers, languages and host formatting can change actual counts.

### GitHub [v1.2.0](https://github.com/Moeraafatz/adhd-kit/tree/2bc43a8abddaa733bd7c4ddea382d68888250e59/skills) versus the current files

![Estimated tokens for five matching skill bodies](../docs/images/skills-v1.2.0.svg)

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

![Estimated tokens for all six skills against the previous standalone draft](../docs/images/skills-draft.svg)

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
