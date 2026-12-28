# Contributing

ADHD-kit is MIT licensed and open to contributions. Keep changes small, tested, and honest about what they measure.

## Ground rules

- Use only the Python 3.9+ standard library in `scripts/`.
- Stay under the startup budget: `AGENTS.md` must be 100 lines or fewer, skill frontmatter 350 tokens or fewer, and the combined startup surface 1,000 tokens or fewer.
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
