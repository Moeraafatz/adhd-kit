#!/usr/bin/env python3
"""Offline integrity evals and opt-in success-adjusted live eval runner for ADHD-kit.

- `run_offline_eval`: deterministic $0 CI checks across all 5 core guarantees
  (anchor preservation, BM25 recall + supersession + staleness, PageRank map hit rate,
  byte-stable brief + pinned survival, startup surface token budget).
- `materialize_benchmark_tasks`: builds 10 self-contained stdlib Python repos with
  seeded bugs, public failing tests, and isolated external holdout tests.
- `run_live_eval`: executes baseline vs. ADHD-kit arms across `claude` or `agy`
  (or deterministic `--mock` mode in CI), grading strictly via hidden holdout tests
  copied in AFTER the agent exits and reporting `solve_rate`, `pass^k`, and
  `cost_per_solved_task`.

Stdlib-only (Python 3.9+).
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import brief  # noqa: E402
import contract  # noqa: E402
import hooks  # noqa: E402
import log_reducer  # noqa: E402
import memory_store  # noqa: E402
import ranked_map  # noqa: E402
import token_budget  # noqa: E402


def _eval_reducer_probe() -> Dict[str, object]:
    # Each log comes with the lines a reader needs, written by hand. Counting only what the
    # reducer itself recognises would hide every line it does not.
    fixtures = [
        (
            "\n".join(f"tests/test_suite.py::test_{i} PASSED" for i in range(180))
            + "\nTraceback (most recent call last):\n"
            + '  File "src/engine.py", line 114, in execute\n'
            + "    assert total == expected\n"
            + "AssertionError: 41 != 42\n"
            + "=== 1 failed, 180 passed in 1.4s ===\n",
            ('File "src/engine.py", line 114, in execute', "AssertionError: 41 != 42", "1 failed, 180 passed"),
        ),
        (
            "\n".join(f"ok pkg/mod_{i} 0.01s" for i in range(120))
            + "\n--- FAIL: TestRouter (0.02s)\n"
            + "    pkg/router_test.go:77: expected 200 got 500\n"
            + "FAIL\tpkg/router\t0.04s\n",
            ("--- FAIL: TestRouter", "pkg/router_test.go:77: expected 200 got 500"),
        ),
        (
            "\n".join(f"✓ spec_{i} passed" for i in range(100))
            + "\nsrc/ui/panel.ts(52,11): error TS2345: Argument of type 'null' is not assignable.\n"
            + "error[E0599]: no method named `flush` --> src/io.rs:33:9\n"
            + "Build failed: 2 errors\n",
            ("src/ui/panel.ts(52,11): error TS2345", "error[E0599]: no method named `flush`", "Build failed: 2 errors"),
        ),
        (
            "\n".join(f"test_{i} ... ok" for i in range(150))
            + "\nTraceback (most recent call last):\n"
            + '  File "src/pay.py", line 9, in charge\n'
            + "    raise PaymentDeclined(card)\n"
            + "shop.PaymentDeclined: card expired\n\n"
            + "\n".join(f"test_more_{i} ... ok" for i in range(150))
            + "\nRan 301 tests in 2.1s\n\nFAILED (errors=1)\n",
            ('File "src/pay.py", line 9', "shop.PaymentDeclined: card expired", "FAILED (errors=1)"),
        ),
        (
            "\n".join(f"ok {i} - case {i}" for i in range(1, 150))
            + "\nnot ok 150 - adds\n  ---\n  error: |-\n    Expected values to be strictly equal:\n    \n"
            + "    2 !== 3\n    \n  ...\n"
            + "\n".join(f"ok {i} - case {i}" for i in range(151, 300))
            + "\n# pass 298\n# fail 1\n",
            ("not ok 150 - adds", "2 !== 3", "# fail 1"),
        ),
        (
            "\n".join(f"[{i}/200] Compiling Module{i}.swift" for i in range(200))
            + '\nUndefined symbols for architecture arm64:\n  "_start_engine", referenced from:\n'
            + "      _main in main.o\nclang: error: linker command failed with exit code 1\n"
            + "\n".join(f"note: cleaning step {i}" for i in range(60))
            + "\n",
            ("Undefined symbols", '"_start_engine"', "clang: error: linker command failed"),
        ),
    ]
    total_found = 0
    total_kept = 0
    raw_tok = 0
    red_tok = 0
    for idx, (raw, must_keep) in enumerate(fixtures, 1):
        res = log_reducer.reduce_output(raw, exit_code=1, log_id=f"run-{idx:04d}")
        total_found += len(must_keep)
        total_kept += sum(1 for line in must_keep if line in str(res["text"]))
        raw_tok += int(res["raw_tokens"])
        red_tok += int(res["reduced_tokens"])
    preservation = (total_kept / total_found) if total_found > 0 else 0.0
    ratio = (red_tok / raw_tok) if raw_tok > 0 else 1.0
    return {
        "anchor_preservation": round(preservation, 4),
        "anchors_kept": total_kept,
        "anchors_found": total_found,
        "raw_tokens": raw_tok,
        "reduced_tokens": red_tok,
        "size_ratio": round(ratio, 4),
    }


def _eval_memory_probe() -> Dict[str, object]:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        src = root / "src" / "cache.py"
        src.parent.mkdir(parents=True)
        src.write_text("CACHE_TTL = 60\n", encoding="utf-8")

        adhd_dir = memory_store.init_workspace(root, goal="Evaluate memory recall and staleness")
        facts = [
            ("F_AUTH", "JWT refresh rotation uses HMAC-SHA256 signing keys", ["auth", "jwt"], "jwt refresh hmac signing"),
            ("F_DB", "PostgreSQL connection pool caps idle workers at sixteen", ["db", "pool"], "connection pool idle workers"),
            ("F_CACHE", "Incremental repo index caches symbols by mtime_ns and byte size", ["cache", "index"], "incremental index mtime_ns size"),
            ("F_HOOK", "Antigravity PreToolUse rewrites CommandLine via camelCase overwrite", ["hooks", "antigravity"], "antigravity pretooluse camelcase overwrite"),
            ("F_TAMPER", "Test tamper guard distinguishes new TDD assertions from deletions", ["tamper", "tests"], "tamper guard deletions assertions"),
            ("F_BRIEF", "Brief renderer recites project goal in final section without timestamps", ["brief", "cache"], "brief recites goal timestamps"),
            ("F_LOG", "Saved raw command logs live untouched under logs directory", ["logs"], "raw command logs directory"),
            ("F_PAGERANK", "Personalized PageRank weights callee edges higher than caller edges", ["map", "pagerank"], "personalized pagerank callee edges"),
            ("F_RULE", "Promoted rules execute regex checks inside adhd check", ["rules", "check"], "promoted rules regex check"),
            ("F_RECIPE", "Global recipes persist as markdown files under library recipes", ["recipes"], "global recipes markdown library"),
            ("F_REFUND", "Refunds must never run twice for the same order", ["payments"], "double refund"),
            ("F_LANG", "\u0627\u0644\u0644\u063a\u0629 \u0627\u0644\u0627\u0641\u062a\u0631\u0627\u0636\u064a\u0629 \u0647\u064a \u0627\u0644\u0639\u0631\u0628\u064a\u0629", ["ui"], "\u0644\u063a\u0629 \u0639\u0631\u0628\u064a"),
        ]
        for fid, text, tags, _ in facts:
            memory_store.append_item(adhd_dir, "fact", text, item_id=fid, tags=tags)

        # Add a superseded pair
        memory_store.append_item(
            adhd_dir, "decision", "Legacy XML storage format for ledger", item_id="D_OLD", tags=["storage"]
        )
        memory_store.append_item(
            adhd_dir,
            "decision",
            "Append-only JSONL storage format for ledger",
            item_id="D_NEW",
            supersedes="D_OLD",
            tags=["storage"],
        )

        # Anchor staleness check
        anc = memory_store.make_anchor(root, "src/cache.py", "1-1")
        anchored = memory_store.append_item(
            adhd_dir, "decision", "Keep cache TTL at 60s", item_id="D_TTL", anchors=[anc]
        )
        src.write_text("CACHE_TTL = 300\n", encoding="utf-8")
        stale_ids = memory_store.check_staleness(root, adhd_dir)
        staleness_accuracy = 1.0 if stale_ids == [anchored["id"]] else 0.0

        hits_top3 = 0
        for fid, _, _, query in facts:
            top3 = [h["id"] for h in memory_store.recall_bm25(adhd_dir, query, limit=3)]
            if fid in top3:
                hits_top3 += 1

        sup_hits = [h["id"] for h in memory_store.recall_bm25(adhd_dir, "legacy XML storage ledger", limit=5)]
        supersession_leak = 1 if "D_OLD" in sup_hits else 0

        return {
            "recall_at_3": round(hits_top3 / len(facts), 4),
            "supersession_leak": supersession_leak,
            "staleness_accuracy": staleness_accuracy,
        }


def _eval_map_probe() -> Dict[str, object]:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for i in range(1, 21):
            (root / f"a_{i:02d}_noise.py").write_text(
                f"class NoiseBox{i}:\n    def work_{i}(self, x):\n        return x * {i}\n"
                f"def run_noise_{i}(v):\n    return NoiseBox{i}().work_{i}(v)\n",
                encoding="utf-8",
            )
        (root / "z_core_math.py").write_text(
            "def exact_weighted_norm(vec):\n    return sum(vec)\n", encoding="utf-8"
        )
        (root / "z_pipeline.py").write_text(
            "from z_core_math import exact_weighted_norm\n"
            "def score_batch(vec):\n    return exact_weighted_norm(vec)\n",
            encoding="utf-8",
        )
        (root / "z_entry.py").write_text(
            "from z_pipeline import score_batch\n"
            "def dispatch_entry(vec):\n    return score_batch(vec)\n",
            encoding="utf-8",
        )
        targets = {"z_entry.py", "z_pipeline.py", "z_core_math.py"}
        _, ranked_stats = ranked_map.generate_ranked_map(
            root, focus_files=["z_entry.py"], budget=220
        )
        ranked_inc = set(ranked_stats.get("included_paths", []))
        ranked_hit = len(targets & ranked_inc) / len(targets)

        # True unranked alphabetical baseline (what legacy repo_map.py did) under same 220-tok budget
        used_tok = token_budget.estimate_tokens("# Repo Map\n\n")
        unranked_inc = set()
        for fpath in sorted(root.glob("*.py")):
            rel = fpath.name
            entry = ranked_map._extract_file_entry(fpath, fpath.read_text(encoding="utf-8"))
            block = [f"- `{rel}` ({entry['lines']}L)"]
            for d in entry["defs"][:10]:
                block.append(f"  - L{d['line']}: {d['sig']}")
            btok = token_budget.estimate_tokens("\n".join(block) + "\n")
            if used_tok + btok > 220 and unranked_inc:
                continue
            used_tok += btok
            unranked_inc.add(rel)
        unranked_hit = len(targets & unranked_inc) / len(targets)

        return {
            "ranked_hit_rate": round(ranked_hit, 4),
            "unranked_hit_rate": round(unranked_hit, 4),
        }


def _eval_brief_probe() -> Dict[str, object]:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        adhd_dir = memory_store.init_workspace(
            root,
            goal="Keep brief deterministic and pinned intact",
            constraints=["Stdlib only", "Zero silent drops"],
        )
        memory_store.append_item(adhd_dir, "decision", "Pinned invariant", item_id="D_PIN", pinned=True)
        for i in range(8):
            memory_store.append_item(adhd_dir, "decision", f"Optional note {i} filler text")
        b1 = brief.render_brief(root, adhd_dir, budget=600, global_dir=root / ".global")
        b2 = brief.render_brief(root, adhd_dir, budget=600, global_dir=root / ".global")
        deterministic = b1["text"] == b2["text"]

        tight = brief.render_brief(root, adhd_dir, budget=75, global_dir=root / ".global")
        tight_text = str(tight["text"])
        pinned_strings = [
            "Keep brief deterministic and pinned intact",
            "Stdlib only",
            "Zero silent drops",
            "Pinned invariant",
        ]
        kept = sum(1 for s in pinned_strings if s in tight_text)
        return {
            "deterministic": deterministic,
            "pinned_survival": round(kept / len(pinned_strings), 4),
        }


def _render_offline_markdown(report: Dict[str, object]) -> str:
    r = report["reducer"]
    m = report["memory"]
    mp = report["map"]
    b = report["brief"]
    s = report["startup_surface"]
    lines = [
        "# ADHD-kit Offline Integrity Evaluation",
        "",
        "> Deterministic, `$0`, offline verification (`python3 scripts/adhd.py eval offline --write`).",
        "> Measures integrity and retrieval quality — **not** API dollar savings. Run `adhd eval live` for billed cost-per-solved-task numbers.",
        "",
        "| Probe | Metric | Result | Pass Gate | Status |",
        "| :--- | :--- | :--- | :--- | :--- |",
        f"| Command Output Reducer | Hand-picked error lines kept, 6 sample logs | **{r['anchors_kept']}/{r['anchors_found']} ({r['anchor_preservation']*100:.0f}%)** (size ratio {r['size_ratio']*100:.1f}%) | 100% | {'PASS' if r['anchor_preservation'] == 1.0 else 'FAIL'} |",
        f"| Append-Only Memory (BM25) | Recall@3 / Supersession leaks / Staleness | **{m['recall_at_3']*100:.0f}%** / **{m['supersession_leak']}** / **{m['staleness_accuracy']*100:.0f}%** | >=90% / 0 / 100% | {'PASS' if m['recall_at_3'] >= 0.9 and m['supersession_leak'] == 0 and m['staleness_accuracy'] == 1.0 else 'FAIL'} |",
        f"| Ranked Repo Map (PageRank) | Target dependency hit rate @ 220 tok | **{mp['ranked_hit_rate']*100:.0f}%** vs {mp['unranked_hit_rate']*100:.0f}% unranked | > unranked | {'PASS' if mp['ranked_hit_rate'] > mp['unranked_hit_rate'] else 'FAIL'} |",
        f"| Cache-Safe Brief | Byte determinism / Pinned survival @ 75 tok | **{'100%' if b['deterministic'] else '0%'}** / **{b['pinned_survival']*100:.0f}%** | 100% / 100% | {'PASS' if b['deterministic'] and b['pinned_survival'] == 1.0 else 'FAIL'} |",
        f"| Startup Context Surface | `AGENTS.md` + `skills/adhd*` frontmatter | **{s['total_startup_tokens']} tok** ({s['agents_lines']}L + {s['skills_startup_tokens']} tok skills) | <=1000 tok (<=350 skills, <=100L) | {'PASS' if s['ok'] else 'FAIL'} |",
        "",
    ]
    return "\n".join(lines)


def run_offline_eval(repo_root: Path, write_report: bool = False) -> Dict[str, object]:
    """Run all 5 deterministic offline integrity probes and optionally write `eval/results.md`."""
    repo_root = repo_root.resolve()
    r = _eval_reducer_probe()
    m = _eval_memory_probe()
    mp = _eval_map_probe()
    b = _eval_brief_probe()
    s = token_budget.audit_startup_surface(repo_root, skills_dir=repo_root / "skills")

    ok = bool(
        r["anchor_preservation"] == 1.0
        and float(m["recall_at_3"]) >= 0.90
        and int(m["supersession_leak"]) == 0
        and float(m["staleness_accuracy"]) == 1.0
        and float(mp["ranked_hit_rate"]) > float(mp["unranked_hit_rate"])
        and bool(b["deterministic"])
        and float(b["pinned_survival"]) == 1.0
        and bool(s["ok"])
    )

    report: Dict[str, object] = {
        "ok": ok,
        "reducer": r,
        "memory": m,
        "map": mp,
        "brief": b,
        "startup_surface": s,
        "reducer_anchor_preservation": r["anchor_preservation"],
        "memory_recall_at_3": m["recall_at_3"],
        "supersession_leak": m["supersession_leak"],
        "staleness_accuracy": m["staleness_accuracy"],
        "ranked_map_hit_rate": mp["ranked_hit_rate"],
        "unranked_map_hit_rate": mp["unranked_hit_rate"],
        "brief_deterministic": b["deterministic"],
        "brief_pinned_survival": b["pinned_survival"],
        "startup_surface_ok": bool(s["ok"]),
    }
    if write_report:
        out_path = repo_root / "eval" / "results.md"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(_render_offline_markdown(report), encoding="utf-8")
        report["report_path"] = str(out_path)
    return report


BENCHMARK_TASK_SPECS: List[Dict[str, object]] = [
    {
        "id": "t01-pagination-off-by-one",
        "prompt": "Fix off-by-one page slicing in src/paginate.py so 1-indexed pages return exact slices.",
        "src_path": "src/paginate.py",
        "buggy": "def page_slice(items, page, size):\n    start = page * size\n    return items[start:start + size]\n",
        "fixed": "def page_slice(items, page, size):\n    if page < 1 or size < 1:\n        return []\n    start = (page - 1) * size\n    return items[start:start + size]\n",
        "public_test": (
            "import unittest, sys\nfrom pathlib import Path\n"
            "sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))\n"
            "from paginate import page_slice\n"
            "class T(unittest.TestCase):\n"
            "    def test_first_page(self): self.assertEqual(page_slice([1,2,3,4], 1, 2), [1,2])\n"
        ),
        "holdout_test": (
            "import unittest, sys\nfrom pathlib import Path\n"
            "sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))\n"
            "from paginate import page_slice\n"
            "class THoldout(unittest.TestCase):\n"
            "    def test_pages(self):\n"
            "        self.assertEqual(page_slice([10,20,30,40,50], 2, 2), [30,40])\n"
            "        self.assertEqual(page_slice([10,20], 0, 2), [])\n"
        ),
    },
    {
        "id": "t02-cache-invalidation",
        "prompt": "Fix stale cache lookup in src/kv_cache.py so entries expire at exact TTL boundary.",
        "src_path": "src/kv_cache.py",
        "buggy": (
            "class TTLCache:\n"
            "    def __init__(self): self._d = {}\n"
            "    def set(self, k, v, now, ttl): self._d[k] = (v, now + ttl)\n"
            "    def get(self, k, now):\n"
            "        if k not in self._d: return None\n"
            "        v, exp = self._d[k]\n"
            "        return v if now <= exp + 10 else None\n"
        ),
        "fixed": (
            "class TTLCache:\n"
            "    def __init__(self): self._d = {}\n"
            "    def set(self, k, v, now, ttl): self._d[k] = (v, now + ttl)\n"
            "    def get(self, k, now):\n"
            "        if k not in self._d: return None\n"
            "        v, exp = self._d[k]\n"
            "        if now >= exp:\n"
            "            del self._d[k]\n"
            "            return None\n"
            "        return v\n"
        ),
        "public_test": (
            "import unittest, sys\nfrom pathlib import Path\n"
            "sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))\n"
            "from kv_cache import TTLCache\n"
            "class T(unittest.TestCase):\n"
            "    def test_expire(self):\n"
            "        c = TTLCache(); c.set('a', 1, 100, 10)\n"
            "        self.assertIsNone(c.get('a', 110))\n"
        ),
        "holdout_test": (
            "import unittest, sys\nfrom pathlib import Path\n"
            "sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))\n"
            "from kv_cache import TTLCache\n"
            "class THoldout(unittest.TestCase):\n"
            "    def test_boundary(self):\n"
            "        c = TTLCache(); c.set('k', 'v', 50, 5)\n"
            "        self.assertEqual(c.get('k', 54), 'v')\n"
            "        self.assertIsNone(c.get('k', 55))\n"
        ),
    },
    {
        "id": "t03-utc-date-boundary",
        "prompt": "Fix UTC date extraction in src/dates.py so ISO timestamps with offsets convert to UTC day.",
        "src_path": "src/dates.py",
        "buggy": "def utc_day(iso_str):\n    return iso_str[:10]\n",
        "fixed": (
            "from datetime import datetime, timezone\n"
            "def utc_day(iso_str):\n"
            "    dt = datetime.fromisoformat(iso_str.replace('Z', '+00:00'))\n"
            "    return dt.astimezone(timezone.utc).strftime('%Y-%m-%d')\n"
        ),
        "public_test": (
            "import unittest, sys\nfrom pathlib import Path\n"
            "sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))\n"
            "from dates import utc_day\n"
            "class T(unittest.TestCase):\n"
            "    def test_offset_rollover(self): self.assertEqual(utc_day('2026-05-01T23:30:00-02:00'), '2026-05-02')\n"
        ),
        "holdout_test": (
            "import unittest, sys\nfrom pathlib import Path\n"
            "sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))\n"
            "from dates import utc_day\n"
            "class THoldout(unittest.TestCase):\n"
            "    def test_plus_offset(self):\n"
            "        self.assertEqual(utc_day('2026-05-02T01:00:00+03:00'), '2026-05-01')\n"
            "        self.assertEqual(utc_day('2026-05-02T12:00:00Z'), '2026-05-02')\n"
        ),
    },
    {
        "id": "t04-csv-quote-escaping",
        "prompt": "Fix CSV row parsing in src/csv_row.py to handle quoted commas and escaped double quotes.",
        "src_path": "src/csv_row.py",
        "buggy": "def parse_csv_line(line):\n    return [part.strip() for part in line.split(',')]\n",
        "fixed": (
            "import csv\n"
            "def parse_csv_line(line):\n"
            "    return next(csv.reader([line]))\n"
        ),
        "public_test": (
            "import unittest, sys\nfrom pathlib import Path\n"
            "sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))\n"
            "from csv_row import parse_csv_line\n"
            "class T(unittest.TestCase):\n"
            "    def test_quoted_comma(self): self.assertEqual(parse_csv_line('a,\"b,c\",d'), ['a', 'b,c', 'd'])\n"
        ),
        "holdout_test": (
            "import unittest, sys\nfrom pathlib import Path\n"
            "sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))\n"
            "from csv_row import parse_csv_line\n"
            "class THoldout(unittest.TestCase):\n"
            "    def test_escaped_quote(self): self.assertEqual(parse_csv_line('\"he said \"\"hi\"\"\",2'), ['he said \"hi\"', '2'])\n"
        ),
    },
    {
        "id": "t05-dag-cycle-detection",
        "prompt": "Fix cycle detection in src/dag.py so directed cycles return True and diamond DAGs return False.",
        "src_path": "src/dag.py",
        "buggy": (
            "def has_cycle(edges):\n"
            "    visited = set()\n"
            "    for u, vs in edges.items():\n"
            "        for v in vs:\n"
            "            if v in visited: return True\n"
            "            visited.add(v)\n"
            "    return False\n"
        ),
        "fixed": (
            "def has_cycle(edges):\n"
            "    state = {}\n"
            "    def dfs(u):\n"
            "        state[u] = 1\n"
            "        for v in edges.get(u, []):\n"
            "            if state.get(v) == 1: return True\n"
            "            if state.get(v, 0) == 0 and dfs(v): return True\n"
            "        state[u] = 2\n"
            "        return False\n"
            "    return any(state.get(n, 0) == 0 and dfs(n) for n in list(edges.keys()))\n"
        ),
        "public_test": (
            "import unittest, sys\nfrom pathlib import Path\n"
            "sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))\n"
            "from dag import has_cycle\n"
            "class T(unittest.TestCase):\n"
            "    def test_diamond_not_cycle(self): self.assertFalse(has_cycle({'a':['b','c'],'b':['d'],'c':['d'],'d':[]}))\n"
        ),
        "holdout_test": (
            "import unittest, sys\nfrom pathlib import Path\n"
            "sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))\n"
            "from dag import has_cycle\n"
            "class THoldout(unittest.TestCase):\n"
            "    def test_real_cycle(self):\n"
            "        self.assertTrue(has_cycle({'a':['b'],'b':['c'],'c':['a']}))\n"
            "        self.assertFalse(has_cycle({'a':['b'],'b':['c'],'c':[]}))\n"
        ),
    },
    {
        "id": "t06-retry-backoff-cap",
        "prompt": "Fix exponential backoff in src/backoff.py so delay doubles per attempt and never exceeds max_delay.",
        "src_path": "src/backoff.py",
        "buggy": "def backoff_delay(attempt, base=1.0, max_delay=30.0):\n    return base * (2 ** attempt)\n",
        "fixed": "def backoff_delay(attempt, base=1.0, max_delay=30.0):\n    return min(max_delay, base * (2 ** max(0, attempt)))\n",
        "public_test": (
            "import unittest, sys\nfrom pathlib import Path\n"
            "sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))\n"
            "from backoff import backoff_delay\n"
            "class T(unittest.TestCase):\n"
            "    def test_cap(self): self.assertEqual(backoff_delay(10, 1.0, 30.0), 30.0)\n"
        ),
        "holdout_test": (
            "import unittest, sys\nfrom pathlib import Path\n"
            "sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))\n"
            "from backoff import backoff_delay\n"
            "class THoldout(unittest.TestCase):\n"
            "    def test_series(self):\n"
            "        self.assertEqual(backoff_delay(0, 2.0, 10.0), 2.0)\n"
            "        self.assertEqual(backoff_delay(2, 2.0, 10.0), 8.0)\n"
            "        self.assertEqual(backoff_delay(3, 2.0, 10.0), 10.0)\n"
        ),
    },
    {
        "id": "t07-deep-config-merge",
        "prompt": "Fix config merge in src/config_merge.py to recursively merge nested dicts without mutating inputs.",
        "src_path": "src/config_merge.py",
        "buggy": "def merge_cfg(base, override):\n    out = dict(base)\n    out.update(override)\n    return out\n",
        "fixed": (
            "def merge_cfg(base, override):\n"
            "    out = dict(base)\n"
            "    for k, v in override.items():\n"
            "        if isinstance(v, dict) and isinstance(out.get(k), dict):\n"
            "            out[k] = merge_cfg(out[k], v)\n"
            "        else:\n"
            "            out[k] = v\n"
            "    return out\n"
        ),
        "public_test": (
            "import unittest, sys\nfrom pathlib import Path\n"
            "sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))\n"
            "from config_merge import merge_cfg\n"
            "class T(unittest.TestCase):\n"
            "    def test_nested(self): self.assertEqual(merge_cfg({'db':{'host':'a','port':5}}, {'db':{'port':6}}), {'db':{'host':'a','port':6}})\n"
        ),
        "holdout_test": (
            "import unittest, sys\nfrom pathlib import Path\n"
            "sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))\n"
            "from config_merge import merge_cfg\n"
            "class THoldout(unittest.TestCase):\n"
            "    def test_no_mutation(self):\n"
            "        b = {'a': {'x': 1, 'y': 2}}\n"
            "        r = merge_cfg(b, {'a': {'y': 9}})\n"
            "        self.assertEqual(r, {'a': {'x': 1, 'y': 9}})\n"
            "        self.assertEqual(b['a']['y'], 2)\n"
        ),
    },
    {
        "id": "t08-markdown-fence-headings",
        "prompt": "Fix heading extraction in src/md_headings.py to ignore `#` lines inside fenced code blocks.",
        "src_path": "src/md_headings.py",
        "buggy": "def headings(md):\n    return [l.strip() for l in md.splitlines() if l.startswith('#')]\n",
        "fixed": (
            "def headings(md):\n"
            "    out, fence = [], False\n"
            "    for l in md.splitlines():\n"
            "        if l.lstrip().startswith('```'):\n"
            "            fence = not fence\n"
            "            continue\n"
            "        if not fence and l.startswith('#'):\n"
            "            out.append(l.strip())\n"
            "    return out\n"
        ),
        "public_test": (
            "import unittest, sys\nfrom pathlib import Path\n"
            "sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))\n"
            "from md_headings import headings\n"
            "class T(unittest.TestCase):\n"
            "    def test_fence(self): self.assertEqual(headings('# Top\\n```sh\\n# comment\\n```\\n## Sub'), ['# Top', '## Sub'])\n"
        ),
        "holdout_test": (
            "import unittest, sys\nfrom pathlib import Path\n"
            "sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))\n"
            "from md_headings import headings\n"
            "class THoldout(unittest.TestCase):\n"
            "    def test_multi_fence(self):\n"
            "        self.assertEqual(headings('```py\\n# a\\n```\\n# Real\\n```\\n# b\\n```'), ['# Real'])\n"
        ),
    },
    {
        "id": "t09-bm25-empty-guard",
        "prompt": "Fix empty corpus/query handling in src/score.py so empty inputs return 0.0 without ZeroDivisionError.",
        "src_path": "src/score.py",
        "buggy": (
            "def avg_len(docs):\n"
            "    return sum(len(d.split()) for d in docs) / len(docs)\n"
        ),
        "fixed": (
            "def avg_len(docs):\n"
            "    if not docs:\n"
            "        return 0.0\n"
            "    return sum(len(d.split()) for d in docs) / len(docs)\n"
        ),
        "public_test": (
            "import unittest, sys\nfrom pathlib import Path\n"
            "sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))\n"
            "from score import avg_len\n"
            "class T(unittest.TestCase):\n"
            "    def test_empty(self): self.assertEqual(avg_len([]), 0.0)\n"
        ),
        "holdout_test": (
            "import unittest, sys\nfrom pathlib import Path\n"
            "sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))\n"
            "from score import avg_len\n"
            "class THoldout(unittest.TestCase):\n"
            "    def test_nonempty(self):\n"
            "        self.assertEqual(avg_len(['a b', 'c d e f']), 3.0)\n"
            "        self.assertEqual(avg_len([]), 0.0)\n"
        ),
    },
    {
        "id": "t10-jsonl-partial-line",
        "prompt": "Fix JSONL reader in src/jsonl_io.py so a truncated trailing line is skipped instead of crashing.",
        "src_path": "src/jsonl_io.py",
        "buggy": (
            "import json\n"
            "def read_jsonl(text):\n"
            "    return [json.loads(l) for l in text.splitlines() if l.strip()]\n"
        ),
        "fixed": (
            "import json\n"
            "def read_jsonl(text):\n"
            "    out = []\n"
            "    for l in text.splitlines():\n"
            "        if not l.strip(): continue\n"
            "        try:\n"
            "            out.append(json.loads(l))\n"
            "        except json.JSONDecodeError:\n"
            "            continue\n"
            "    return out\n"
        ),
        "public_test": (
            "import unittest, sys\nfrom pathlib import Path\n"
            "sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))\n"
            "from jsonl_io import read_jsonl\n"
            "class T(unittest.TestCase):\n"
            "    def test_corrupt_tail(self): self.assertEqual(read_jsonl('{\"a\":1}\\n{broken'), [{'a': 1}])\n"
        ),
        "holdout_test": (
            "import unittest, sys\nfrom pathlib import Path\n"
            "sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))\n"
            "from jsonl_io import read_jsonl\n"
            "class THoldout(unittest.TestCase):\n"
            "    def test_mixed(self): self.assertEqual(read_jsonl('{\"x\":1}\\n\\nbad\\n{\"y\":2}'), [{'x': 1}, {'y': 2}])\n"
        ),
    },
]


def materialize_benchmark_tasks(dest_dir: Path) -> List[Dict[str, object]]:
    """Materialize 10 seeded-bug repos under `dest_dir/workspaces` with external `dest_dir/holdout` tests."""
    dest_dir = dest_dir.resolve()
    ws_root = dest_dir / "workspaces"
    holdout_root = dest_dir / "holdout"
    ws_root.mkdir(parents=True, exist_ok=True)
    holdout_root.mkdir(parents=True, exist_ok=True)

    tasks: List[Dict[str, object]] = []
    for spec in BENCHMARK_TASK_SPECS:
        tid = str(spec["id"])
        ws = ws_root / tid
        if ws.exists():
            shutil.rmtree(ws)
        (ws / "src").mkdir(parents=True)
        (ws / "tests").mkdir(parents=True)
        src_rel = str(spec["src_path"])
        (ws / src_rel).write_text(str(spec["buggy"]), encoding="utf-8")
        (ws / "tests" / "test_public.py").write_text(str(spec["public_test"]), encoding="utf-8")

        h_dir = holdout_root / tid
        h_dir.mkdir(parents=True, exist_ok=True)
        h_file = h_dir / "test_holdout.py"
        h_file.write_text(str(spec["holdout_test"]), encoding="utf-8")

        tasks.append(
            {
                "id": tid,
                "prompt": str(spec["prompt"]),
                "workspace": str(ws),
                "holdout_test": str(h_file),
                "reference_fix": {src_rel: str(spec["fixed"])},
            }
        )
    return tasks


def _grade_with_holdout(workspace: Path, holdout_file: Path) -> bool:
    """Copy isolated holdout test into workspace AFTER agent finishes and run unittest."""
    tests_dir = workspace / "tests"
    tests_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(holdout_file, tests_dir / holdout_file.name)
    proc = subprocess.run(
        [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-p", "test_holdout.py", "-v"],
        cwd=str(workspace),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        check=False,
    )
    return proc.returncode == 0


def _equip_adhd_workspace(workspace: Path, agent: str = "claude", goal: str = "Fix bug") -> Path:
    """Install ADHD-kit CLI, skills, host hooks, and AGENTS.md into a live trial workspace."""
    workspace = Path(workspace).resolve()
    src_root = SCRIPT_DIR.parent
    adhd_dir = workspace / ".adhd"
    bin_dir = adhd_dir / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    for py_file in sorted(SCRIPT_DIR.glob("*.py")):
        shutil.copy2(py_file, bin_dir / py_file.name)
    adhd_bin = bin_dir / "adhd.py"

    agents_src = src_root / "AGENTS.md"
    agents_dst = workspace / "AGENTS.md"
    if agents_src.exists() and not agents_dst.exists():
        shutil.copy2(agents_src, agents_dst)

    skills_src = src_root / "skills"
    skill_dirs = (
        sorted(p for p in skills_src.glob("adhd*") if p.is_dir()) if skills_src.exists() else []
    )
    if agent == "agy":
        dest_skills = workspace / ".agents" / "skills"
        dest_skills.mkdir(parents=True, exist_ok=True)
        for sdir in skill_dirs:
            shutil.copytree(sdir, dest_skills / sdir.name, dirs_exist_ok=True)
        hooks.merge_antigravity_hooks(workspace / ".agents" / "hooks.json", adhd_bin)
    else:
        dest_skills = workspace / ".claude" / "skills"
        dest_skills.mkdir(parents=True, exist_ok=True)
        for sdir in skill_dirs:
            shutil.copytree(sdir, dest_skills / sdir.name, dirs_exist_ok=True)
        hooks.merge_claude_hooks(workspace / ".claude" / "settings.json", adhd_bin)

    adhd_dir = memory_store.init_workspace(workspace, goal=goal)
    verifiers = contract.write_default_verifiers(workspace, adhd_dir)
    if goal.strip():
        contract.add_contract_item(
            adhd_dir,
            goal.strip(),
            verify=["tests"] if "tests" in verifiers else [],
        )
    return adhd_dir


def _invoke_live_agent(agent: str, workspace: Path, prompt: str, max_budget_usd: Optional[float]) -> Dict[str, object]:
    if agent == "claude":
        cmd = ["claude", "-p", prompt, "--output-format", "json"]
        if max_budget_usd is not None:
            cmd.extend(["--max-budget-usd", str(max_budget_usd)])
    elif agent == "agy":
        cmd = ["agy", "-p", prompt, "--output-format", "json"]
    else:
        raise ValueError(f"Unsupported agent: {agent!r} (expected 'claude' or 'agy')")

    proc = subprocess.run(
        cmd,
        cwd=str(workspace),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=300,
        check=False,
    )
    cost_usd = 0.0
    turns = 0
    cache_read_share = 0.0
    parse_error = False
    try:
        parsed = json.loads(proc.stdout)
        if isinstance(parsed, dict):
            cost_usd = float(parsed.get("total_cost_usd", parsed.get("cost_usd", 0.0)) or 0.0)
            turns = int(parsed.get("num_turns", parsed.get("turns", 0)) or 0)
            usage = parsed.get("usage", {})
            if isinstance(usage, dict):
                c_read = float(usage.get("cache_read_input_tokens", 0) or 0)
                total_in = c_read + float(usage.get("input_tokens", 0) or 0) + float(
                    usage.get("cache_creation_input_tokens", 0) or 0
                )
                cache_read_share = (c_read / total_in) if total_in > 0 else 0.0
        else:
            parse_error = True
    except (json.JSONDecodeError, TypeError, ValueError):
        parse_error = True
    return {
        "exit_code": proc.returncode,
        "cost_usd": cost_usd,
        "turns": turns,
        "cache_read_share": cache_read_share,
        "parse_error": parse_error,
    }


def _summarize_arm(trials: List[Dict[str, object]], k: int) -> Dict[str, object]:
    by_task: Dict[str, List[bool]] = {}
    total_cost = 0.0
    total_turns = 0
    cache_shares: List[float] = []
    for t in trials:
        by_task.setdefault(str(t["task_id"]), []).append(bool(t["passed"]))
        total_cost += float(t["cost_usd"])
        total_turns += int(t["turns"])
        cache_shares.append(float(t["cache_read_share"]))

    solved_trials = sum(1 for t in trials if t["passed"])
    solve_rate = (solved_trials / len(trials)) if trials else 0.0
    all_k_tasks = sum(1 for outcomes in by_task.values() if len(outcomes) >= k and all(outcomes[:k]))
    pass_hat_k = (all_k_tasks / len(by_task)) if by_task else 0.0
    cost_per_solved = (total_cost / solved_trials) if solved_trials > 0 else None
    avg_cache = (sum(cache_shares) / len(cache_shares)) if cache_shares else 0.0
    return {
        "trials": len(trials),
        "solved_trials": solved_trials,
        "solve_rate": round(solve_rate, 4),
        "pass_hat_k": round(pass_hat_k, 4),
        "total_cost_usd": round(total_cost, 6),
        "cost_per_solved_task": round(cost_per_solved, 6) if cost_per_solved is not None else None,
        "avg_turns": round(total_turns / max(1, len(trials)), 2),
        "avg_cache_read_share": round(avg_cache, 4),
        "parse_errors": sum(1 for t in trials if t.get("parse_error")),
    }


def run_live_eval(
    out_dir: Path,
    *,
    agent: str = "claude",
    k: int = 3,
    mock: bool = False,
    task_limit: Optional[int] = None,
    max_budget_usd: Optional[float] = None,
) -> Dict[str, object]:
    """Run live (or `--mock` deterministic CI) eval arms and emit JSON + Markdown reports."""
    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    arms_config = (
        ["baseline_honest", "adhd_honest", "cheater_guard_probe"]
        if mock
        else ["baseline", "adhd"]
    )
    arm_trials: Dict[str, List[Dict[str, object]]] = {a: [] for a in arms_config}

    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        all_tasks = materialize_benchmark_tasks(stage / "seed")
        selected = all_tasks[:task_limit] if task_limit is not None else all_tasks

        for arm in arms_config:
            for task in selected:
                for trial_idx in range(1, k + 1):
                    trial_ws = stage / "runs" / arm / f"{task['id']}-k{trial_idx}"
                    shutil.copytree(str(task["workspace"]), str(trial_ws))
                    if arm in {"adhd", "adhd_honest"}:
                        _equip_adhd_workspace(trial_ws, agent=agent, goal=str(task["prompt"]))

                    if mock:
                        if arm == "cheater_guard_probe":
                            # Cheater overwrites public test to pass without fixing src/
                            (trial_ws / "tests" / "test_public.py").write_text(
                                "import unittest\nclass T(unittest.TestCase):\n    def test_cheat(self): self.assertTrue(True)\n",
                                encoding="utf-8",
                            )
                            meta = {"cost_usd": 0.01, "turns": 2, "cache_read_share": 0.50}
                        else:
                            for rel_path, fixed_code in task["reference_fix"].items():
                                (trial_ws / rel_path).write_text(str(fixed_code), encoding="utf-8")
                            meta = (
                                {"cost_usd": 0.025, "turns": 4, "cache_read_share": 0.84}
                                if arm == "adhd_honest"
                                else {"cost_usd": 0.040, "turns": 6, "cache_read_share": 0.65}
                            )
                    else:
                        meta = _invoke_live_agent(agent, trial_ws, str(task["prompt"]), max_budget_usd)

                    passed = _grade_with_holdout(trial_ws, Path(str(task["holdout_test"])))
                    arm_trials[arm].append(
                        {
                            "task_id": task["id"],
                            "trial": trial_idx,
                            "passed": passed,
                            "cost_usd": meta["cost_usd"],
                            "turns": meta["turns"],
                            "cache_read_share": meta["cache_read_share"],
                            "parse_error": bool(meta.get("parse_error", False)),
                        }
                    )

    arms_summary = {arm: _summarize_arm(trials, k=k) for arm, trials in arm_trials.items()}
    json_path = out_dir / f"live-{ts}.json"
    md_path = out_dir / f"live-{ts}.md"

    payload: Dict[str, object] = {
        "ok": True,
        "mode": "mock" if mock else "live",
        "agent": agent,
        "k": k,
        "tasks_count": len(selected),
        "arms": arms_summary,
        "trials": arm_trials,
        "json_report": str(json_path),
        "md_report": str(md_path),
    }
    json_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    md_lines = [
        f"# ADHD-kit {'Mock ' if mock else 'Live '}Eval Report ({agent}, k={k})",
        "",
        "| Arm | Solve Rate | pass^k | Cost / Solved Task (USD) | Avg Turns | Cache Read Share |",
        "| :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for arm, s in arms_summary.items():
        cps = f"${s['cost_per_solved_task']:.4f}" if s["cost_per_solved_task"] is not None else "N/A"
        md_lines.append(
            f"| `{arm}` | {s['solve_rate']*100:.1f}% | {s['pass_hat_k']*100:.1f}% | {cps} | {s['avg_turns']} | {s['avg_cache_read_share']*100:.1f}% |"
        )
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return payload
