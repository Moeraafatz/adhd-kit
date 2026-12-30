# Contributing

ADHD-kit is MIT licensed and open to contributions. Keep changes small, tested, and honest about what they measure.

## Ground rules

- Use only the Python 3.9+ standard library in `scripts/`.
- Stay under the startup budget: `AGENTS.md` must be 25 lines or fewer, skill frontmatter 350 tokens or fewer, and the combined startup surface 600 tokens or fewer.
- Add a test in `tests/test_*.py` for every bug fix or new feature.
- Do not put made up cost savings in `README.md`. Regenerate `eval/results.md` with the offline eval when metrics change.

## Before opening a PR

```bash
bash -n install.sh
python3 scripts/adhd.py audit skills --max-startup-tokens 350
python3 -m unittest discover -s tests -v
python3 scripts/adhd.py eval offline --write
python3 scripts/adhd.py eval live --mock --task-limit 3 --k 2
```

## Standalone skill releases

Keep each folder under `skills/` usable by itself with only the current conversation. Use relative links for bundled Markdown. Put optional research and long examples in the same skill's references folder. Preserve a useful fallback when the host cannot load references.

After changing a skill, run `python3 tools/package_skills.py` to refresh the individual ZIPs and the six-folder collection. This is a maintainer step. Only Markdown and the license are shipped. The distribution tests compare every archived entry to its source. Run `python3 tools/measure_skills.py` and `python3 tools/proof.py` after packaging. Review the counts and refresh the README and [measurements](eval/instruction-budget.md) before committing. Keep the historical baselines unchanged.
