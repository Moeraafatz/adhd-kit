# Contributing to ADHD-kit

`adhd-kit` is MIT-licensed and open to everyone. Contributions follow strict engineering discipline: **zero external runtime dependencies, verifiable claims, minimal startup context tax, and TDD tests.**

## Contribution Rules (Checked by CI)
- **Python 3.9+ stdlib only** — Do not add `pip` dependencies to `scripts/`.
- **Startup Surface Cap** — `AGENTS.md <= 100` lines, `skills/adhd*` frontmatter `<= 350` tokens, and combined startup surface `<= 1,000` tokens.
- **TDD Required** — Add unit tests in `tests/test_*.py` for every bug fix or feature.
- **Honest Evals Only** — Never put unverified or synthetic cost-saving percentages in `README.md`. Regenerate `eval/results.md` via `python3 scripts/adhd.py eval offline --write`.

## Local Verification
```bash
bash -n install.sh
python3 scripts/adhd.py audit skills --max-startup-tokens 350
python3 -m unittest discover -s tests -v
python3 scripts/adhd.py eval offline --write
python3 scripts/adhd.py eval live --mock --task-limit 3 --k 2
```
