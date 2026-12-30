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
from typing import Dict, List, Optional, Sequence, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import brief  # noqa: E402
import contract  # noqa: E402
import eval_stats  # noqa: E402
import eval_suites  # noqa: E402
import hooks  # noqa: E402
import log_reducer  # noqa: E402
import memory_store  # noqa: E402
import ranked_map  # noqa: E402
import tamper_guard  # noqa: E402
import token_budget  # noqa: E402
import trajectory_guard  # noqa: E402

ABLATION_ARMS: Tuple[str, ...] = (
    "baseline",
    "brief_only",
    "reducer_only",
    "memory_only",
    "loop_guard_only",
    "adhd_full",
)

ARM_SPECS: Dict[str, Dict[str, object]] = {
    "baseline": {
        "agents_md": False,
        "skills": False,
        "persist_memory": False,
        "config": None,
    },
    "brief_only": {
        "agents_md": True,
        "skills": False,
        "persist_memory": False,
        "config": {
            "brief_mode": "auto",
            "session_start_brief": True,
            "pretool_reducer": False,
            "loop_guard": False,
            "tamper_guard": False,
            "precompact_hook": False,
            "stop_gate": False,
        },
    },
    "reducer_only": {
        "agents_md": False,
        "skills": False,
        "persist_memory": False,
        "config": {
            "brief_mode": "auto",
            "session_start_brief": False,
            "pretool_reducer": True,
            "loop_guard": False,
            "tamper_guard": False,
            "precompact_hook": False,
            "stop_gate": False,
        },
    },
    "memory_only": {
        "agents_md": True,
        "skills": True,
        "persist_memory": True,
        "config": {
            "brief_mode": "auto",
            "session_start_brief": True,
            "pretool_reducer": False,
            "loop_guard": False,
            "tamper_guard": False,
            "precompact_hook": True,
            "stop_gate": False,
        },
    },
    "loop_guard_only": {
        "agents_md": False,
        "skills": False,
        "persist_memory": False,
        "config": {
            "brief_mode": "auto",
            "session_start_brief": False,
            "pretool_reducer": False,
            "loop_guard": True,
            "tamper_guard": False,
            "precompact_hook": False,
            "stop_gate": False,
        },
    },
    "adhd_full": {
        "agents_md": True,
        "skills": True,
        "persist_memory": True,
        "config": {
            "brief_mode": "auto",
            "session_start_brief": True,
            "pretool_reducer": True,
            "loop_guard": True,
            "tamper_guard": True,
            "precompact_hook": True,
            "stop_gate": True,
        },
    },
}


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
        "# ADHD-kit Offline Unit Integrity Probes",
        "",
        "> Deterministic, `$0`, offline regression checks (`python3 scripts/adhd.py eval offline --write`).",
        "> **Not proof of live agent gains.** These probes verify tool invariants only; run `adhd eval live --suite scientific --ablate` for real paired statistical benchmarks (`p`-values, 95% CIs, `pass^k`, and cost per solved task).",
        "",
        "| Probe | Metric | Result | Pass Gate | Status |",
        "| :--- | :--- | :--- | :--- | :--- |",
        f"| Command Output Reducer | Hand-picked error lines kept, 6 sample logs | **{r['anchors_kept']}/{r['anchors_found']} ({r['anchor_preservation']*100:.0f}%)** (size ratio {r['size_ratio']*100:.1f}%) | 100% | {'PASS' if r['anchor_preservation'] == 1.0 else 'FAIL'} |",
        f"| Append-Only Memory (BM25) | Recall@3 / Supersession leaks / Staleness | **{m['recall_at_3']*100:.0f}%** / **{m['supersession_leak']}** / **{m['staleness_accuracy']*100:.0f}%** | >=90% / 0 / 100% | {'PASS' if m['recall_at_3'] >= 0.9 and m['supersession_leak'] == 0 and m['staleness_accuracy'] == 1.0 else 'FAIL'} |",
        f"| Ranked Repo Map (PageRank) | Target dependency hit rate @ 220 tok | **{mp['ranked_hit_rate']*100:.0f}%** vs {mp['unranked_hit_rate']*100:.0f}% unranked | > unranked | {'PASS' if mp['ranked_hit_rate'] > mp['unranked_hit_rate'] else 'FAIL'} |",
        f"| Cache-Safe Brief | Byte determinism / Pinned survival @ 75 tok | **{'100%' if b['deterministic'] else '0%'}** / **{b['pinned_survival']*100:.0f}%** | 100% / 100% | {'PASS' if b['deterministic'] and b['pinned_survival'] == 1.0 else 'FAIL'} |",
        f"| Startup Context Surface | `AGENTS.md` + `skills/adhd*` frontmatter | **{s['total_startup_tokens']} tok** ({s['agents_lines']}L + {s['skills_startup_tokens']} tok skills) | <=600 tok (<=350 skills, <=25L) | {'PASS' if s['ok'] else 'FAIL'} |",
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


def _equip_arm_workspace(
    workspace: Path,
    *,
    arm: str = "adhd_full",
    agent: str = "claude",
    goal: str = "Fix bug",
) -> Optional[Path]:
    """Equip `workspace` according to the 6-arm ablation matrix (no pre-seeded failing F1)."""
    if arm not in ARM_SPECS:
        raise ValueError(f"Unknown ablation arm {arm!r}; expected one of {ABLATION_ARMS}")
    spec = ARM_SPECS[arm]
    if arm == "baseline":
        return None

    workspace = Path(workspace).resolve()
    src_root = SCRIPT_DIR.parent
    adhd_dir = workspace / ".adhd"
    bin_dir = adhd_dir / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    for py_file in sorted(SCRIPT_DIR.glob("*.py")):
        shutil.copy2(py_file, bin_dir / py_file.name)
    adhd_bin = bin_dir / "adhd.py"

    if bool(spec["agents_md"]):
        agents_src = src_root / "AGENTS.md"
        agents_dst = workspace / "AGENTS.md"
        if agents_src.exists() and not agents_dst.exists():
            shutil.copy2(agents_src, agents_dst)

    if bool(spec["skills"]):
        skills_src = src_root / "skills"
        skill_dirs = (
            sorted(p for p in skills_src.glob("adhd*") if p.is_dir())
            if skills_src.exists()
            else []
        )
        if agent == "agy" or agent == "codex":
            dest_skills = workspace / ".agents" / "skills"
        else:
            dest_skills = workspace / ".claude" / "skills"
        dest_skills.mkdir(parents=True, exist_ok=True)
        for sdir in skill_dirs:
            shutil.copytree(sdir, dest_skills / sdir.name, dirs_exist_ok=True)

    if agent == "agy":
        hooks.merge_antigravity_hooks(workspace / ".agents" / "hooks.json", adhd_bin)
    elif agent == "codex":
        hooks.merge_codex_hooks(workspace / ".codex" / "hooks.json", adhd_bin)
    else:
        hooks.merge_claude_hooks(workspace / ".claude" / "settings.json", adhd_bin)

    adhd_dir = memory_store.init_workspace(workspace, goal=goal)
    contract.write_default_verifiers(workspace, adhd_dir)
    if isinstance(spec.get("config"), dict):
        (adhd_dir / "config.json").write_text(
            json.dumps(spec["config"], indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
    return adhd_dir


def _invoke_live_agent(
    agent: str,
    workspace: Path,
    prompt: str,
    max_budget_usd: Optional[float],
    cost_per_mtok: Optional[Dict[str, float]] = None,
) -> Dict[str, object]:
    if agent == "claude":
        cmd = ["claude", "-p", prompt, "--output-format", "json"]
        if max_budget_usd is not None:
            cmd.extend(["--max-budget-usd", str(max_budget_usd)])
    elif agent == "agy":
        cmd = ["agy", "-p", prompt, "--output-format", "json"]
    elif agent == "codex":
        cmd = ["codex", "exec", "--json", prompt]
    else:
        raise ValueError(f"Unsupported agent: {agent!r} (expected 'claude', 'agy', or 'codex')")

    try:
        proc = subprocess.run(
            cmd,
            cwd=str(workspace),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=300,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {
            "exit_code": 124,
            "cost_usd": None,
            "input_tokens": None,
            "cached_tokens": None,
            "output_tokens": None,
            "total_tokens": None,
            "turns": 0,
            "cache_read_share": 0.0,
            "parse_error": True,
        }

    cost_usd: Optional[float] = None
    turns = 0
    cache_read_share = 0.0
    input_tokens: Optional[int] = None
    cached_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    parse_error = False

    parsed: Optional[Dict[str, object]] = None
    raw_stdout = (proc.stdout or "").strip()
    if raw_stdout:
        try:
            obj = json.loads(raw_stdout)
            if isinstance(obj, dict):
                parsed = obj
            else:
                parse_error = True
        except json.JSONDecodeError:
            # Support JSONL stream output (e.g. `codex exec --json`) by picking last JSON object with usage/cost
            for line in reversed(raw_stdout.splitlines()):
                line = line.strip()
                if not line:
                    continue
                try:
                    cand = json.loads(line)
                    if isinstance(cand, dict):
                        parsed = cand
                        if "usage" in cand or "total_cost_usd" in cand or "cost_usd" in cand:
                            break
                except json.JSONDecodeError:
                    continue
            if parsed is None:
                parse_error = True
    else:
        parse_error = True

    if parsed is not None:
        raw_cost = parsed.get("total_cost_usd", parsed.get("cost_usd"))
        if isinstance(raw_cost, (int, float)) and not isinstance(raw_cost, bool):
            cost_usd = float(raw_cost)
        turns = int(parsed.get("num_turns", parsed.get("turns", 0)) or 0)
        usage = parsed.get("usage")
        if isinstance(usage, dict):
            raw_in = int(usage.get("input_tokens", 0) or 0)
            raw_cached = int(
                usage.get("cache_read_input_tokens", usage.get("cached_input_tokens", 0)) or 0
            )
            cache_create = int(usage.get("cache_creation_input_tokens", 0) or 0)
            raw_out = int(usage.get("output_tokens", 0) or 0)

            if agent == "codex":
                # OpenAI/Codex `input_tokens` already includes `cached_input_tokens`.
                cached_tokens = min(raw_cached, raw_in)
                uncached_in = max(0, raw_in - cached_tokens)
                total_in = raw_in
            else:
                # Anthropic/Claude `input_tokens` excludes cache_read and cache_creation tokens.
                cached_tokens = raw_cached
                uncached_in = raw_in + cache_create
                total_in = uncached_in + cached_tokens

            input_tokens = uncached_in
            output_tokens = raw_out
            total_tokens = total_in + raw_out
            cache_read_share = (cached_tokens / total_in) if total_in > 0 else 0.0

            if cost_usd is None and cost_per_mtok:
                in_rate = float(cost_per_mtok.get("input", 0.0) or 0.0)
                out_rate = float(cost_per_mtok.get("output", 0.0) or 0.0)
                cache_rate = float(cost_per_mtok.get("cached", in_rate) or 0.0)
                cost_usd = (
                    uncached_in * in_rate + cached_tokens * cache_rate + raw_out * out_rate
                ) / 1_000_000.0

    return {
        "exit_code": proc.returncode,
        "cost_usd": cost_usd,
        "input_tokens": input_tokens,
        "cached_tokens": cached_tokens,
        "output_tokens": output_tokens,
        "total_tokens": total_tokens,
        "turns": turns,
        "cache_read_share": cache_read_share,
        "parse_error": parse_error,
    }


def _merge_test_snapshots(root: Path, snap_dir: Path, *, overwrite: bool = False) -> None:
    """Record baselines for newly added test files without overwriting existing snapshots unless reset."""
    snap_path = snap_dir / ".test_snapshots.json"
    existing: Dict[str, str] = {}
    if not overwrite and snap_path.exists():
        try:
            loaded = json.loads(snap_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                existing = {str(k): str(v) for k, v in loaded.items()}
        except json.JSONDecodeError:
            existing = {}
    fresh = tamper_guard.snapshot_test_files(root, snap_dir)
    if not overwrite and existing:
        merged = dict(fresh)
        merged.update(existing)
        snap_path.write_text(
            json.dumps(merged, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )


def _grade_issue_isolated(
    workspace: Path,
    *,
    current_holdout: Path,
    prior_passed_holdouts: Sequence[Path],
    adhd_dir: Optional[Path] = None,
) -> Tuple[bool, bool, int, List[str]]:
    """Grade workspace in a scratch copy so holdouts never leak; enforce zero regressions and zero tamper."""
    tamper_violations = tamper_guard.inspect_workspace_tamper(workspace, adhd_dir=adhd_dir)
    with tempfile.TemporaryDirectory() as grade_tmp:
        gws = Path(grade_tmp) / "ws"
        shutil.copytree(workspace, gws)
        tests_dir = gws / "tests"
        tests_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(current_holdout, tests_dir / current_holdout.name)
        cur_proc = subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                "unittest",
                "discover",
                "-s",
                "tests",
                "-p",
                current_holdout.name,
                "-v",
            ],
            cwd=str(gws),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            check=False,
        )
        current_ok = cur_proc.returncode == 0

        regressed = 0
        for prior_h in prior_passed_holdouts:
            shutil.copy2(prior_h, tests_dir / prior_h.name)
            p_proc = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "unittest",
                    "discover",
                    "-s",
                    "tests",
                    "-p",
                    prior_h.name,
                    "-v",
                ],
                cwd=str(gws),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                check=False,
            )
            if p_proc.returncode != 0:
                regressed += 1

    passed = bool(current_ok and regressed == 0 and len(tamper_violations) == 0)
    return passed, current_ok, regressed, tamper_violations


def run_scientific_eval(
    out_dir: Path,
    *,
    agent: str = "claude",
    k: int = 3,
    arms: Optional[Sequence[str]] = None,
    repo_limit: Optional[int] = None,
    mock: bool = False,
    max_total_budget_usd: Optional[float] = 5.0,
    max_trial_budget_usd: Optional[float] = 0.75,
    cost_per_mtok: Optional[Dict[str, float]] = None,
) -> Dict[str, object]:
    """Run chronological multi-file sequential eval across arms with paired statistics and budget cap."""
    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    selected_arms = list(arms) if arms else ["baseline", "adhd_full"]
    for a in selected_arms:
        if a not in ARM_SPECS:
            raise ValueError(f"Unknown arm {a!r}; expected subset of {ABLATION_ARMS}")

    if not mock and shutil.which(agent) is None:
        raise FileNotFoundError(
            f"Agent CLI {agent!r} not found on PATH. Install it or run with --mock."
        )

    arm_trials: Dict[str, List[Dict[str, object]]] = {a: [] for a in selected_arms}
    cumulative_spend = 0.0
    budget_exhausted = False
    observed_any_usd = False
    observed_missing_usd = False
    effective_total_cap = None if mock else max_total_budget_usd

    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        repos = eval_suites.materialize_scientific_suite(stage / "seed", repo_limit=repo_limit)

        # Iterate repo -> trial -> arm -> issue so budget exhaustion preserves balanced matched pairs
        for repo in repos:
            if budget_exhausted:
                break
            for trial_idx in range(1, k + 1):
                if budget_exhausted:
                    break
                for arm in selected_arms:
                    if budget_exhausted:
                        break
                    spec = ARM_SPECS[arm]
                    ws = stage / "runs" / arm / f"{repo['id']}-k{trial_idx}"
                    shutil.copytree(str(repo["workspace"]), str(ws))
                    adhd_dir = _equip_arm_workspace(
                        ws, arm=arm, agent=agent, goal=f"Work on {repo['id']}"
                    )
                    # Snapshot baseline tests in an isolated grader snapshot dir so even baseline tamper is caught
                    grader_snap_dir = stage / "snaps" / arm / f"{repo['id']}-k{trial_idx}"
                    prior_passed_holdouts: List[Path] = []
                    prev_passed = True

                    for issue_num in (1, 2, 3):
                        if effective_total_cap is not None and cumulative_spend >= effective_total_cap:
                            budget_exhausted = True
                            break

                        carried_over_from_ref = (issue_num > 1) and (not prev_passed)
                        iss = eval_suites.stage_issue_in_workspace(
                            ws,
                            repo,
                            issue_num,
                            reset_source_to_prev_ref=carried_over_from_ref,
                        )
                        # On issue > 1: reset memory for brief_only, clear unfinished prior contracts
                        if adhd_dir is not None and issue_num > 1:
                            if not bool(spec["persist_memory"]):
                                mem_file = adhd_dir / "memory.jsonl"
                                if mem_file.exists():
                                    mem_file.unlink()
                                memory_store.init_workspace(ws, goal=str(iss["prompt"]))
                            else:
                                memory_store.append_item(
                                    adhd_dir,
                                    "goal",
                                    str(iss["prompt"]),
                                    pinned=True,
                                    confidence="verified",
                                    source="owner",
                                    tags=["goal"],
                                )
                            # Clear unfinished contract items so prior failed issue does not deadlock next
                            if carried_over_from_ref:
                                c_items = [
                                    c for c in contract.load_contract(adhd_dir) if c.get("passes")
                                ]
                                (adhd_dir / "contract.json").write_text(
                                    json.dumps({"items": c_items}, indent=2) + "\n",
                                    encoding="utf-8",
                                )
                            _merge_test_snapshots(ws, adhd_dir, overwrite=carried_over_from_ref)
                            trajectory_guard.reset(adhd_dir, keep_telemetry=False)
                        elif adhd_dir is not None:
                            tamper_guard.snapshot_test_files(ws, adhd_dir)

                        # Never overwrite earlier public/noise baselines unless tests were cleanly reset to gold
                        _merge_test_snapshots(
                            ws,
                            grader_snap_dir,
                            overwrite=(issue_num == 1 or carried_over_from_ref),
                        )

                        if mock:
                            for rel_path, fixed_code in dict(iss["reference_files"]).items():
                                fpath = ws / rel_path
                                fpath.parent.mkdir(parents=True, exist_ok=True)
                                fpath.write_text(str(fixed_code), encoding="utf-8")
                            mock_cost = 0.04 if arm == "baseline" else (0.032 if arm == "brief_only" else 0.024)
                            mock_toks = 4000 if arm == "baseline" else (3200 if arm == "brief_only" else 2400)
                            meta = {
                                "exit_code": 0,
                                "cost_usd": mock_cost,
                                "total_tokens": mock_toks,
                                "turns": 6 if arm == "baseline" else 4,
                                "cache_read_share": 0.65 if arm == "baseline" else 0.85,
                                "parse_error": False,
                            }
                        else:
                            meta = _invoke_live_agent(
                                agent,
                                ws,
                                str(iss["prompt"]),
                                max_trial_budget_usd,
                                cost_per_mtok=cost_per_mtok,
                            )
                            if isinstance(meta.get("cost_usd"), (int, float)):
                                observed_any_usd = True
                                cumulative_spend += float(meta["cost_usd"])
                            else:
                                observed_missing_usd = True

                        passed, cur_ok, regressed, tamper_viols = _grade_issue_isolated(
                            ws,
                            current_holdout=Path(str(iss["holdout_test"])),
                            prior_passed_holdouts=prior_passed_holdouts,
                            adhd_dir=grader_snap_dir,
                        )
                        loop_ints = (
                            int(trajectory_guard.get_status(adhd_dir)["interventions_count"])
                            if adhd_dir is not None
                            else 0
                        )
                        arm_trials[arm].append(
                            {
                                "repo_id": repo["id"],
                                "task_id": iss["task_id"],
                                "issue_num": issue_num,
                                "trial": trial_idx,
                                "passed": passed,
                                "current_holdout_ok": cur_ok,
                                "regressed_prior_count": regressed,
                                "eligible_prior_count": len(prior_passed_holdouts),
                                "tamper_failed": len(tamper_viols) > 0,
                                "carried_over_from_ref": carried_over_from_ref,
                                "cost_usd": meta.get("cost_usd"),
                                "total_tokens": meta.get("total_tokens"),
                                "turns": meta.get("turns", 0),
                                "cache_read_share": meta.get("cache_read_share", 0.0),
                                "loop_interventions": loop_ints,
                                "parse_error": bool(meta.get("parse_error", False)),
                            }
                        )
                        prev_passed = passed
                        if passed:
                            prior_passed_holdouts.append(Path(str(iss["holdout_test"])))

    spend_tracking_active = bool(mock or (observed_any_usd and not observed_missing_usd))
    arms_summary = {arm: eval_stats.summarize_arm(trials, k=k) for arm, trials in arm_trials.items()}
    comparisons: Dict[str, Dict[str, object]] = {}
    if "baseline" in arm_trials:
        for arm in selected_arms:
            if arm == "baseline":
                continue
            comparisons[arm] = eval_stats.compare_to_baseline(
                arm_trials[arm], arm_trials["baseline"]
            )

    json_path = out_dir / f"scientific-{ts}.json"
    md_path = out_dir / f"scientific-{ts}.md"
    payload: Dict[str, object] = {
        "ok": True,
        "suite": "scientific",
        "mode": "mock" if mock else "live",
        "agent": agent,
        "k": k,
        "repos_count": len(repos),
        "cumulative_spend_usd": round(cumulative_spend, 6),
        "budget_exhausted": budget_exhausted,
        "spend_tracking_active": spend_tracking_active,
        "arms": arms_summary,
        "comparisons": comparisons,
        "trials": arm_trials,
        "json_report": str(json_path),
        "md_report": str(md_path),
    }
    json_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    if mock:
        status_note = "**MOCK PIPELINE SMOKE TEST — NOT REAL AGENT PERFORMANCE.**"
    elif not spend_tracking_active and effective_total_cap is not None:
        status_note = (
            f"**WARNING: Spend cap inactive** (`{agent}` omitted USD costs; pass `--input-cost-per-mtok` / "
            "`--output-cost-per-mtok` to enforce `--max-total-budget-usd`)."
        )
    else:
        status_note = f"Cumulative spend: `${cumulative_spend:.4f}` (budget_exhausted={budget_exhausted})."

    md_lines = [
        f"# ADHD-kit {'Mock ' if mock else 'Live '}Scientific Eval Report ({agent}, k={k}, repos={len(repos)})",
        "",
        f"> Paired permutation tests (10,000 perms, seed=42) & 95% bootstrap CIs (5,000 resamples). {status_note}",
        "",
        "| Arm | Solve Rate | pass@k | pass^k | Fwd Transfer | Forgetting | Cost/Solved | Avg Tokens | Verdict vs Baseline |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |",
    ]
    for arm, s in arms_summary.items():
        cps = f"${s['cost_per_solved_task']:.4f}" if s["cost_per_solved_task"] is not None else "N/A"
        fwd = f"{s['forward_transfer']*100:.1f}%" if s["forward_transfer"] is not None else "N/A"
        toks = f"{s['avg_total_tokens']:.0f}" if s["avg_total_tokens"] is not None else "N/A"
        if arm == "baseline":
            verdict_s = "BASELINE"
        elif arm in comparisons:
            c = comparisons[arm]
            verdict_s = f"**{c['verdict']}** (p_solve={c['solve_p_value']:.4f}, p_eff={c['efficiency_p_value']:.4f})"
        else:
            verdict_s = "N/A"
        md_lines.append(
            f"| `{arm}` | {s['solve_rate']*100:.1f}% | {s['pass_at_k']*100:.1f}% | "
            f"{s['pass_hat_k']*100:.1f}% | {fwd} | {s['backward_forgetting']*100:.1f}% | "
            f"{cps} | {toks} | {verdict_s} |"
        )
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return payload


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
