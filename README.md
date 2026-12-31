# ![ADHD-kit — Six independent AI skills for creative and technical work.](docs/images/cover.svg)

Works with **Codex, Claude, Gemini, Antigravity and OpenCode**. Turn a rough idea into a shootable scene, check a claim, trace a bug or resume a project without replaying the whole conversation.

**[Download all six](https://raw.githubusercontent.com/Moeraafatz/adhd-kit/main/packages/adhd-kit-skills.zip)** · [العربية](docs/arabic.md) · [Choose one](#choose-one-skill) · [Install](#install) · [Examples](docs/examples.md) · [CI results](https://github.com/Moeraafatz/adhd-kit/actions/workflows/ci.yml) · [MIT](LICENSE)

![Combined skill names and descriptions dropped from 1,033 characters for five skills to 645 for six, a 37.6% decrease.](docs/images/discovery.svg)

**37.6% less text to describe the kit.** This counts characters in the names and descriptions an app can use to choose a skill. It excludes the instructions and replies. Actual token use and subscription savings are unknown. [Inspect the raw counts](eval/skill-characters.csv) or [reproduce the comparison](eval/instruction-budget.md).

![If a host loads all labels and one selected skill body, the five matching skills require 1.9% to 35.4% fewer characters than in v1.2.0. Creative is new.](docs/images/selected-skill.svg)

This second chart models an app that loads every skill label and only the selected skill's main instructions. It does not include the rest of the conversation, optional references, tool output or generated answers. If just one skill is installed, the comparison can differ. [Exact counts and loading assumptions](eval/instruction-budget.md#count-the-text-directly).

## Try it in a minute

Open [Research](skills/adhd-research/SKILL.md), copy the instructions below its header into a chat and add this prompt. You can also use an installed skill by name.

> We had 4 errors in 200 orders last week and 3 in 100 this week. Can we publish “Our error rate dropped 25%”? Give me one accurate sentence.

**Check the answer** against the arithmetic. The number of errors fell from four to three, but the error rate rose from 2% to 3%.

[See the original blind comparison, including the unaided answer](eval/standalone-comparison.md#6-research). All three answers caught this mistake.

## Choose one skill

Each ZIP contains plain Markdown and a license. The skills use your existing app and model. No extra API key, terminal or background service is required.

| Download | What to ask for | Inspect |
| --- | --- | --- |
| [Creative](https://raw.githubusercontent.com/Moeraafatz/adhd-kit/main/packages/adhd-creative.zip) | Original ideas, script pages, dialogue, performance, lenses, lighting, sound and edits | [adhd-creative](skills/adhd-creative/SKILL.md) |
| [Brainstorm](https://raw.githubusercontent.com/Moeraafatz/adhd-kit/main/packages/adhd-brainstorm.zip) | Competing explanations, a decision and a cheap way to test it | [adhd-brainstorm](skills/adhd-brainstorm/SKILL.md) |
| [Research](https://raw.githubusercontent.com/Moeraafatz/adhd-kit/main/packages/adhd-research.zip) | Claim checks, source comparisons and wording the evidence supports | [adhd-research](skills/adhd-research/SKILL.md) |
| [Code](https://raw.githubusercontent.com/Moeraafatz/adhd-kit/main/packages/adhd-code.zip) | Frontend and backend debugging, minimal fixes and regression tests | [adhd-code](skills/adhd-code/SKILL.md) |
| [Visual](https://raw.githubusercontent.com/Moeraafatz/adhd-kit/main/packages/adhd-visual.zip) | Layout, hierarchy, typography, accessibility and Arabic/English design review | [adhd-visual](skills/adhd-visual/SKILL.md) |
| [Core](https://raw.githubusercontent.com/Moeraafatz/adhd-kit/main/packages/adhd.zip) | A short handoff with confirmed decisions, open questions and the next action | [adhd](skills/adhd/SKILL.md) |

[Six worked examples](docs/examples.md) · [Browse the source](skills/) · [Verify ZIP checksums](packages/SHA256SUMS)

![Compressed download sizes for each of the six standalone skills, with the combined ZIP approximately 31.1 KiB.](docs/images/downloads.svg)

Creative includes the longer optional production guides. You download these with the skill, but routine requests need not read them. Archive size is not a measure of AI token use.

## Install

Use **one individual ZIP** for Claude. For Gemini Apps, extract an individual ZIP first. For folder-based tools, extract the collection and copy the folders you want, including their references.

| Host | Installation |
| --- | --- |
| [Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude) | Under Plugins, choose Add, then Upload plugin. Select one individual ZIP. In the Customize layout, use Skills → Create skill → Upload a skill. Enable file creation and code execution in Claude settings. An organization administrator may need to enable Skills. |
| [Gemini Apps](https://support.google.com/gemini/answer/18977944?hl=en) | Where Skills is available, choose Create → Upload. Select a single extracted folder with SKILL.md directly inside. Confirm the preview and create the skill. |
| [Codex](https://developers.openai.com/codex/skills/), [Antigravity](https://antigravity.google/docs/skills/), [OpenCode](https://opencode.ai/docs/skills/) and [Gemini CLI](https://geminicli.com/docs/cli/skills/) | Extract the collection. Copy the desired folders into `~/.agents/skills/` for personal use, or `.agents/skills/` within a project. |
| [Claude Code](https://code.claude.com/docs/en/skills) | Copy the desired folders into `~/.claude/skills/` or the project's `.claude/skills/`. |

Start a fresh chat. Ask for the skill by name if your app doesn't select it. For example, “Use adhd-creative. Rewrite only the last two lines in Egyptian Arabic. Keep the last word unchanged.”

<details>
<summary>Updating an older copy or keeping a long session small</summary>

Back up local edits and replace only the matching folder. Avoid keeping two copies of the same skill. On macOS, Finder → Go → Go to Folder accepts paths like `~/.agents/skills/`. A complete install includes `~/.agents/skills/adhd-creative/SKILL.md` and its adjacent `references/` folder.

For a revision, name the lines that may change. For a fresh chat, ask Core to record decisions and unresolved questions. Carry over that note and the source material you still need. Routine requests skip optional guides by default. Full drafts and essential checks remain in scope. Your app controls tool access and what enters the conversation.

</details>

## From script to lens choice

> One performer, one phone, no dialogue. Show a separation in 30 seconds.

In [Two copies](skills/adhd-creative/references/example.md), a hand moves blue tape from one key to another. The bare key slides under a door. A second scrape comes from the far side. Record that scrape separately and one performer can suggest two people.

**Which lens fits the space?** For a wider shot that needs 1.8 m across at a distance of 2 m, a 35 mm lens on a full-frame camera fits with a little margin. A 50 mm lens crops the action at that same position.

![At two metres, a 36 mm wide sensor covers approximately 3.00 m with 24 mm, 2.06 m with 35 mm, 1.44 m with 50 mm and 0.85 m with 85 mm.](docs/images/lens-width.svg)

Those are geometric estimates. For a phone, check the actual video crop and focus distance with the props in place. [Lens math and phone test](docs/examples.md#creative) · [Directing and light](skills/adhd-creative/references/production.md) · [Writing](skills/adhd-creative/references/writing.md) · [Editing](skills/adhd-creative/references/editing.md) · [Sources](skills/adhd-creative/references/evidence.md)

## What the evidence shows

![Estimated instruction sizes by skill, compared with the original GitHub release.](docs/images/skills-v1.2.0.svg)

| Comparison | Result | Evidence |
| --- | --- | --- |
| Same five instruction bodies since v1.2.0 | 6,170 → 6,038 characters, down 2.1%. Brainstorm, Code and Research grew. | [Per-skill data](eval/skill-characters.csv) |
| All instruction bodies, including the new Creative skill | 6,170 → 7,941 characters, up 28.7% if every body loads. | [Method and graphs](eval/instruction-budget.md) |
| Earlier 12-prompt pilot | One blinded AI reviewer rated 12/12 answers usable for each of two earlier drafts and 10/12 unaided. The current edition has yet to undergo that comparison. | [Prompts, answers and review](eval/standalone-comparison.md) |
| Packaging and integrity | Automated checks compare every ZIP entry to its source and regenerate the published numbers. | [Tests](tests/test_standalone_skills.py) · [Latest runs](https://github.com/Moeraafatz/adhd-kit/actions) |

### Instruction compression during development

![Compared with the earlier development draft of the same six standalone skills, the total estimated main-instruction tokens fell from 3,136 to 1,988, down 36.6%.](docs/images/skills-draft.svg)

The draft comparison is separate from the v1.2.0 release comparison. It uses a character-based token estimator, not a model tokenizer. Optional guides remain available for complex tasks.

### Answer quality: the earlier blind pilot

![In the earlier blind pilot, both drafts produced 12 of 12 usable answers, compared with 10 of 12 unaided.](docs/images/pilot.svg)

The same model answered the same 12 prompts in all three conditions. One AI reviewer graded the anonymous answers, with a 55-word limit per answer. This is a small historical pilot, not a current benchmark or proof of superior quality. See the [actual answers, scoring and limitations](eval/standalone-comparison.md).

### Optional developer toolkit: offline regression probes

The following measurements cover the separate Python toolkit, not the installed conversational skills. They use deterministic synthetic fixtures; the standalone skills do not require these commands.

![Six synthetic logs shrank from 7,596 to 651 estimated tokens, with all 17 selected lines retained.](docs/images/log-reduction.svg)

![In a 220-estimated-token synthetic repository map fixture, selected dependency hit rate was 100% ranked and 0% alphabetical. The measured static startup estimate was 390 of a 600-token cap.](docs/images/developer-probes.svg)

These tests verify narrow invariants, not real-world task success. [Raw offline chart data](eval/offline-chart-data.json) · [All offline results](eval/results.md) · [Probe implementation](scripts/eval_harness.py)

### Reproduce the figures

Each quantitative chart is regenerated from checked-in inputs or offline tests. [Chart-by-chart evidence and methods](eval/visual-evidence.md) explains the baseline, calculation and limitations of each figure.

```sh
python3 tools/measure_skills.py
python3 tools/proof.py --check
python3 -m unittest discover -s tests -p test_standalone_skills.py
```

No paid model or API key is needed. These checks validate published artifacts and archive integrity, not live model quality, latency, or actual usage costs.

## Help improve the kit

If a skill helped you finish a real task, **star this repo** to find it again. If an answer needed a correction, [share a small, anonymized example](https://github.com/Moeraafatz/adhd-kit/issues/new?template=skill-feedback.md). A prompt and the first thing that went wrong are enough.

[300 prompts available for testing](eval/field-tests/README.md) · [Contribute](CONTRIBUTING.md) · [Optional Python toolkit for project memory, logs and checks](docs/developer-tools.md)
