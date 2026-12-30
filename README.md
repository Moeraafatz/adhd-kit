# ADHD-kit

**Six standalone AI skills for developing ideas, checking evidence, building software and making films.**

![ADHD-kit, a metal box of six tabbed cards beside a pencil and a strip of film](docs/images/kit.jpg)

[Download all six skills](https://raw.githubusercontent.com/Moeraafatz/adhd-kit/main/packages/adhd-kit-skills.zip) · [Install](#install-without-a-terminal) · [See a short film example](#two-copies) · [Check the numbers](#what-got-smaller)

Pick a skill and describe the job in your own words. Each one works independently in your AI app. The skills need no terminal, separate API key or background service. Your app supplies the model and controls access to files, browsing and tools.

## Pick a skill

Download a single ZIP from the first column. The last column opens its instructions so you can inspect them before installation.

| Skill | Try this in a new chat | Source |
| --- | --- | --- |
| [Creative](https://raw.githubusercontent.com/Moeraafatz/adhd-kit/main/packages/adhd-creative.zip) | “Write a 30-second breakup scene with one actor, one phone and no dialogue. Give me two camera positions and the sound cues.” | [adhd-creative](skills/adhd-creative/SKILL.md) |
| [Brainstorm](https://raw.githubusercontent.com/Moeraafatz/adhd-kit/main/packages/adhd-brainstorm.zip) | “People leave after lesson one. Give me two explanations and one cheap test before we reshoot.” | [adhd-brainstorm](skills/adhd-brainstorm/SKILL.md) |
| [Research](https://raw.githubusercontent.com/Moeraafatz/adhd-kit/main/packages/adhd-research.zip) | “Check this headline against the attached study. Which words overstate the evidence?” | [adhd-research](skills/adhd-research/SKILL.md) |
| [Code](https://raw.githubusercontent.com/Moeraafatz/adhd-kit/main/packages/adhd-code.zip) | “The API saves zero but the UI shows one after refresh. Trace the first mismatch and add a regression test.” | [adhd-code](skills/adhd-code/SKILL.md) |
| [Visual](https://raw.githubusercontent.com/Moeraafatz/adhd-kit/main/packages/adhd-visual.zip) | “The sponsor name covers the date on mobile. Keep Arabic and English equally prominent. How should I test the fix?” | [adhd-visual](skills/adhd-visual/SKILL.md) |
| [Core](https://raw.githubusercontent.com/Moeraafatz/adhd-kit/main/packages/adhd.zip) | “Turn these production notes into a handoff. Separate approved dates from proposals and name the next decision.” | [adhd](skills/adhd/SKILL.md) |

## Install without a terminal

For Claude, upload an individual ZIP as downloaded. For Gemini Apps, extract it first and select the skill folder. The collection holds six folders for copying into a skills directory. Keep each folder intact, including any references. Avoid installing a second copy with the same name.

| Host | Installation |
| --- | --- |
| [Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude) | Under Plugins, choose Add, then Upload plugin. Select one individual ZIP. In the Customize layout, use Skills → Create skill → Upload a skill. Enable file creation and code execution in Claude settings. An organization administrator may need to enable Skills. |
| [Gemini Apps](https://support.google.com/gemini/answer/18977944?hl=en) | Where Skills is available, choose Create → Upload. Select a single extracted folder with SKILL.md directly inside. Confirm the preview and create the skill. |
| [Codex](https://developers.openai.com/codex/skills/), [Antigravity](https://antigravity.google/docs/skills/), [OpenCode](https://opencode.ai/docs/skills/) and [Gemini CLI](https://geminicli.com/docs/cli/skills/) | Extract the collection. Copy the desired folders into `~/.agents/skills/` for personal use, or `.agents/skills/` within a project. |
| [Claude Code](https://code.claude.com/docs/en/skills) | Copy the desired folders into `~/.claude/skills/` or the project's `.claude/skills/`. |

**Updating an older kit?** Back up any local edits. Replace only the matching folders in your skills directory and add Creative. One shared copy serves the four tools that read `~/.agents/skills/`. Check for older copies in app-specific folders if you still see an old description. Gemini Apps uses a separate upload.

On macOS, use Finder's Go → Go to Folder to open a path. Create missing directories if needed. For example, Codex should see `~/.agents/skills/adhd-creative/SKILL.md`. Start a new conversation and ask for the skill by name if automatic selection is unclear. For chat-only use, paste the skill's instructions and the relevant source material into the conversation.

## Two copies

*One actor. One phone. Two camera positions. Thirty seconds.*

![Two silver keys on a kitchen table, one marked with blue tape. A hand slides the unmarked key under a door.](docs/images/two-keys.jpg)

> Sam moves the blue tape from one key to the other. The taped key goes into a pocket. The bare one slides under the door.
>
> Sam waits, palm flat on the floor. A scrape from the other side.

The last sound suggests another person. Record it separately with the same key. That lets one performer play the whole scene without moving the phone during a take.

[Read the script and timed shot plan](skills/adhd-creative/references/example.md) · [Writing and dialogue](skills/adhd-creative/references/writing.md) · [Direction, camera and lighting](skills/adhd-creative/references/production.md) · [Sound and editing](skills/adhd-creative/references/editing.md) · [Research and craft sources](skills/adhd-creative/references/evidence.md)

The cover and scene illustrations are original AI-generated concept images. The timing is a shooting plan.

## Keep everyday requests small

- **Start with the deliverable.** “Give me the final two lines in Egyptian Arabic. Keep the last word unchanged.”
- **Revise just the change.** “Keep the opening. Replace the last five seconds so I can film it without daylight.”
- **Ask for depth when you need it.** “Plan the whole shoot. Check whether I can perform, operate the phone and record sound alone.”
- **Restart with a short handoff.** Ask Core for confirmed decisions, unresolved questions and the next action. Bring that summary and the necessary source material into a fresh chat.

The skills ask the model to skip optional guides for routine jobs, preserve essential checks and avoid extra agents or paid tools unless requested. Your app determines what actually loads and how it counts usage.

## What got smaller?

**Compared with the previous [GitHub version](https://github.com/Moeraafatz/adhd-kit/tree/2bc43a8abddaa733bd7c4ddea382d68888250e59)**, the estimated size of all names and descriptions fell **36.9%**, from 260 for five skills to 164 for six. These are the short entries an app can use to choose a skill.

The five original instruction bodies together fell **2.1%**. Three grew as their guidance became self-contained. Creative adds 476 estimated tokens when opened. Including it brings the full set to 1,988, up **28.7%** if you read every body at once.

![Main instructions compared with GitHub v1.2.0. Core and Visual shrank. Brainstorm, Research and Code grew. Total 1,545 to 1,512.](docs/images/skills-v1.2.0.svg)

**Compared with the earlier six-skill standalone draft**, the main instructions fell **36.6%** and names plus descriptions fell **40.1%**. This comparison shows the effect of trimming the draft.

![Estimated instruction sizes fell for all six skills compared with the standalone draft, from 3,136 to 1,988 combined.](docs/images/skills-draft.svg)

These estimates count one token per four characters, rounded up per item. They exclude optional guides, history, tools, reasoning and replies. **Actual subscription usage, cost and time savings remain unknown.**

[Reproduce the measurements](eval/instruction-budget.md) · [Inspect both baselines](eval/baselines/) · [See the calculation](tools/measure_skills.py)

### What about quality?

In an [earlier 12-prompt pilot](eval/standalone-comparison.md), one blinded AI reviewer rated 12 of 12 answers usable for each of two earlier drafts and 10 of 12 without skills. The current shorter instructions have yet to undergo that comparison. The [300 field prompts](eval/field-tests/README.md) are available for testing. They are not 300 completed trials.

The [automated tests](tests/test_standalone_skills.py) check packaging, local links and size limits. They cannot tell whether an audience will like a scene or whether a skill will improve every answer.

## For developers

The original Python tools for project memory, logs, hooks and verification remain available separately. The standalone ZIPs contain only Markdown and a license.

[Developer guide](docs/developer-tools.md) · [Offline checks](eval/results.md) · [Contributing](CONTRIBUTING.md) · [MIT license](LICENSE)
