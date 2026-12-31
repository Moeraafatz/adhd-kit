# Visual evidence and reproduction

The README charts are deliberately separated into exact repository counts, estimates, physical geometry, a historical model pilot and deterministic software tests. None measures subscription savings or establishes superiority over other skills.

| Figure | Data source | Calculation and scope |
| --- | --- | --- |
| [Skill discovery](../docs/images/discovery.svg) | [Character CSV](skill-characters.csv), [v1.2.0 source snapshot](baselines/v1.2.0.json), current skill headers | Sum Unicode characters in `name: description`; compare five original labels with six current labels. |
| [One selected skill](../docs/images/selected-skill.svg) | [Character CSV](skill-characters.csv), [loading assumptions](instruction-budget.md) | Add the selected main instruction body's characters to the catalog's label count for each version. Creative has no original counterpart. This is an illustrative loading strategy, not a trace of any specific host. |
| [GitHub release comparison](../docs/images/skills-v1.2.0.svg) | [Original source snapshot](baselines/v1.2.0.json), current five matching skills | Estimate one token per four characters, rounded up per main instruction body. The original five required the separate Python toolkit. |
| [Development draft comparison](../docs/images/skills-draft.svg) | [Intermediate draft snapshot](baselines/draft.json), all six current skills | The same estimate, but comparing six with six to show editing progress. |
| [Download size](../docs/images/downloads.svg) | [ZIPs](../packages/), [checksums](../packages/SHA256SUMS) | Exact compressed file bytes divided by 1,024, rounded to one decimal place in KiB. This is not a token count. |
| [Lens width](../docs/images/lens-width.svg) | [Creative exercise](../docs/examples.md#creative) | Horizontal scene width ≈ distance × sensor width ÷ focal length. Field of view = 2 × arctan(sensor width ÷ (2 × focal length)). Ideal rectilinear geometry, no crop. Not a camera test. |
| [Historical pilot](../docs/images/pilot.svg) | [Full answers and scores](standalone-comparison.md) | Usable counts from the published table. A single AI judge reviewed three sets of 12 answers; each set used the same prompts. Current edition was not tested in this pilot. |
| [Log reduction](../docs/images/log-reduction.svg) | [Offline JSON](offline-chart-data.json), [probe source](../scripts/eval_harness.py) | Compare raw and reduced estimated tokens across six synthetic logs. Count whether the 17 deliberately selected lines survive. Applies only to the optional developer toolkit. |
| [Ranked map and startup budget](../docs/images/developer-probes.svg) | [Offline JSON](offline-chart-data.json), [probe source](../scripts/eval_harness.py) | Compare selected dependency hits in a synthetic repository at the same 220-estimated-token limit; sum estimated AGENTS.md and discovery tokens against the configured static cap. Applies only to the optional developer toolkit. |

## Rebuild locally (no model calls)

From the repository root with Python 3.9 or newer:

```sh
python3 tools/measure_skills.py
python3 tools/proof.py
python3 tools/proof.py --check
python3 -m unittest discover -s tests -p test_standalone_skills.py
```

The first command regenerates the two estimated instruction-body charts. The second reads the snapshots, published pilot, ZIPs and current files, reruns the offline toolkit probes, and regenerates the other quantitative charts, CSV, JSON and checksums. The third compares that output with the checked-in files without rewriting them. The tests also check that packaged content matches its source and that images are valid XML.

For an independent view of all toolkit probe results, run `python3 scripts/adhd.py eval offline --json`. The [existing summary](results.md) covers memory and brief stability in addition to the charted probes. For current model quality, see the [unrun field-test deck](field-tests/README.md). A meaningful cost or quality comparison still needs paired model runs with actual input/output token counts, matched settings, predeclared criteria, and independent review.
