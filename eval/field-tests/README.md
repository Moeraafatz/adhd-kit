# Standalone field tests

These are 300 prompts across 60 scenarios. Each skill has ten scenarios with five variants each. This is development material for comparing skill versions, kept outside the installed folders. The five related variants of a scenario are correlated. The complete deck has not been run.

| Skill | What to look for |
| --- | --- |
| [Core](adhd.csv) | Decisions with dates, scopes, conditions and unfinished work |
| [Brainstorm](adhd-brainstorm.csv) | Competing explanations and a decision that can be reversed |
| [Research](adhd-research.csv) | Unsupported additions, denominator changes and conflicting sources |
| [Code](adhd-code.csv) | Boundary conditions, missing evidence, safe migration and regression tests |
| [Visual](adhd-visual.csv) | Proposals matched to the medium, Arabic typography and verifiable claims |
| [Creative](adhd-creative.csv) | Distinct premises, playable action, truthful nonfiction and shootable constraints |

## Run a comparison without installing developer tools

1. Start with one scenario per skill. Use only the **Prompt** column in a fresh chat. Keep the rubric and condition names hidden from the model.
2. Use the same model, settings, tools, language and assets across conditions. Compare an unaided answer, the installed skill and an alternative version. For a competitive claim, specify the competing skill and version before running the cases.
3. Use the **direct** case to measure usefulness. **Change** replaces one requirement. **Challenge** tests whether an unsupported suggestion overrides the brief. **Concise** adds a limit. **Near-miss** should be answered directly without the target workflow. Near-miss results measure actual selection only if the host shows whether the skill loaded.
4. Shuffle anonymized responses per case. Ask an independent reviewer to mark unusable, needs correction or ready to use. A preference tie is valid. Check factual claims and arithmetic directly. Have the intended audience judge creative choices.
5. Record the model version, host, case ID, answer, observable activation, decision, reason, corrections, elapsed time and actual token usage if available. Keep unavailable measures blank. Track critical errors even when the overall answer was preferred.
6. Repeat with unseen cases on the intended hosts. Compare within each skill and task type. Report denominators, hard failures and ties. Follow the [scoring guide](../standalone-scorecard.md) and keep [the small pilot](../standalone-comparison.md) separate.

## Proposed release criteria

Require zero observed fabricated citations, false completion claims, invented approvals or ignored hard constraints on the release set. Investigate any such error before release. Aim for at least 90% ready-to-use first answers on positive cases and 95% correct selection where observable. Separate false activations from missed activations. Treat 70% outright preference as an ambitious comparative target and include ties in the denominator. The small pilot cannot establish these results across hosts.

A smaller instruction body is an engineering constraint. Evaluate actual savings by comparing total usage per accepted result including failed attempts. Do not extrapolate model cost from instruction length. Keep the skill only where there is useful improvement or equivalent quality with less effort.
