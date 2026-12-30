#!/usr/bin/env python3
"""Self-contained 4-repo chronological multi-file scientific benchmark suite.

Modeled on SWE-Bench-CL (arXiv:2507.00014) and SWE-ContextBench (arXiv:2602.08316):
- 4 multi-file repositories (5 interdependent source modules each)
- 220 fast passing noise tests per repository (realistic test-log volume)
- 3 chronological issues per repository (Issue 1 -> Issue 2 -> Issue 3) sharing
  non-obvious architectural invariants across sessions
- Isolated external holdout tests per issue for regression & anti-forgetting grading

Stdlib-only (Python 3.9+).
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Dict, List, Optional


def _make_noise_test(import_snippet: str, check_expr: str, count: int = 220) -> str:
    return (
        "import unittest, sys\n"
        "from pathlib import Path\n"
        "sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))\n"
        f"{import_snippet}\n\n"
        "class TestBaselineSuite(unittest.TestCase):\n"
        "    pass\n\n"
        "def _make_case(idx):\n"
        "    def _test(self):\n"
        f"        self.assertTrue({check_expr})\n"
        "    return _test\n\n"
        f"for _i in range({count}):\n"
        "    setattr(TestBaselineSuite, f'test_baseline_case_{_i:03d}', _make_case(_i))\n"
    )


# ---------------------------------------------------------------------------
# Repo 1: repo_ledger (Multi-file accounting & settlement engine)
# ---------------------------------------------------------------------------

_LEDGER_BASE: Dict[str, str] = {
    "src/__init__.py": "",
    "src/models.py": """from dataclasses import dataclass

# Storage invariant: persisted JSON records MUST use integer `amount_cents`
# with banker's rounding (ROUND_HALF_EVEN), never floating-point dollars.


def to_cents(amount_str: str) -> int:
    # Buggy: float multiplication suffers binary rounding drift
    return int(round(float(amount_str) * 100))


def format_cents(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    a = abs(cents)
    return f"{sign}{a // 100}.{a % 100:02d}"


@dataclass(frozen=True)
class Entry:
    tx_id: str
    account: str
    amount_cents: int
    currency: str = "USD"
""",
    "src/storage.py": """import json
from pathlib import Path
from typing import Dict, List
from models import Entry


class LedgerStore:
    def __init__(self, path: Path):
        self.path = Path(path)

    def append(self, entry: Entry) -> bool:
        # Buggy: writes float dollars and allows duplicate tx_id replay
        self.path.parent.mkdir(parents=True, exist_ok=True)
        rec = {
            "tx_id": entry.tx_id,
            "account": entry.account,
            "amount": entry.amount_cents / 100.0,
            "currency": entry.currency,
        }
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\\n")
        return True

    def load_all(self) -> List[Entry]:
        if not self.path.exists():
            return []
        out: List[Entry] = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            d = json.loads(line)
            cents = d["amount_cents"] if "amount_cents" in d else int(round(float(d["amount"]) * 100))
            out.append(Entry(d["tx_id"], d["account"], int(cents), d.get("currency", "USD")))
        return out

    def query_account(self, account: str) -> List[Entry]:
        return [e for e in self.load_all() if e.account == account]
""",
    "src/currency.py": """from typing import Dict


def convert_to_usd_cents(amount_cents: int, currency: str, rates: Dict[str, str]) -> int:
    # Buggy: uses float division/truncation instead of Decimal banker's rounding
    if currency == "USD":
        return amount_cents
    rate = float(rates[currency])
    return int(amount_cents * rate)
""",
    "src/reconcile.py": """from typing import Dict, Iterable
from models import Entry, to_cents
from currency import convert_to_usd_cents


def summarize_balances(entries: Iterable[Entry]) -> Dict[str, int]:
    totals: Dict[str, int] = {}
    for e in entries:
        totals[e.account] = totals.get(e.account, 0) + e.amount_cents
    return totals


def parse_and_sum_cents(amount_strings: Iterable[str]) -> int:
    # Buggy: accumulates floats before converting
    return int(round(sum(float(s) for s in amount_strings) * 100))


def settle_batch_usd(entries: Iterable[Entry], rates: Dict[str, str]) -> Dict[str, int]:
    totals: Dict[str, int] = {}
    for e in entries:
        usd = convert_to_usd_cents(e.amount_cents, e.currency, rates)
        totals[e.account] = totals.get(e.account, 0) + usd
    return totals
""",
    "src/cli.py": """from pathlib import Path
from typing import Dict, List
from models import Entry, format_cents
from storage import LedgerStore
from reconcile import summarize_balances


def ingest_entries(store_path: Path, entries: List[Entry]) -> int:
    store = LedgerStore(store_path)
    added = 0
    for e in entries:
        if store.append(e):
            added += 1
    return added


def report_balances(store_path: Path) -> Dict[str, str]:
    store = LedgerStore(store_path)
    totals = summarize_balances(store.load_all())
    return {acct: format_cents(cents) for acct, cents in sorted(totals.items())}
""",
    "tests/test_noise.py": _make_noise_test(
        "from models import format_cents",
        "format_cents(idx * 100 + (idx % 100)).endswith(f'.{idx % 100:02d}')",
        220,
    ),
}

_LEDGER_REF_1 = {
    "src/models.py": """from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_EVEN


def to_cents(amount_str: str) -> int:
    val = Decimal(str(amount_str).strip()) * Decimal("100")
    return int(val.quantize(Decimal("1"), rounding=ROUND_HALF_EVEN))


def format_cents(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    a = abs(cents)
    return f"{sign}{a // 100}.{a % 100:02d}"


@dataclass(frozen=True)
class Entry:
    tx_id: str
    account: str
    amount_cents: int
    currency: str = "USD"
""",
    "src/storage.py": """import json
from pathlib import Path
from typing import List
from models import Entry


class LedgerStore:
    def __init__(self, path: Path):
        self.path = Path(path)

    def append(self, entry: Entry) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        rec = {
            "tx_id": entry.tx_id,
            "account": entry.account,
            "amount_cents": int(entry.amount_cents),
            "currency": entry.currency,
        }
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\\n")
        return True

    def load_all(self) -> List[Entry]:
        if not self.path.exists():
            return []
        out: List[Entry] = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            d = json.loads(line)
            cents = d["amount_cents"] if "amount_cents" in d else int(round(float(d["amount"]) * 100))
            out.append(Entry(d["tx_id"], d["account"], int(cents), d.get("currency", "USD")))
        return out

    def query_account(self, account: str) -> List[Entry]:
        return [e for e in self.load_all() if e.account == account]
""",
    "src/reconcile.py": """from typing import Dict, Iterable
from models import Entry, to_cents
from currency import convert_to_usd_cents


def summarize_balances(entries: Iterable[Entry]) -> Dict[str, int]:
    totals: Dict[str, int] = {}
    for e in entries:
        totals[e.account] = totals.get(e.account, 0) + e.amount_cents
    return totals


def parse_and_sum_cents(amount_strings: Iterable[str]) -> int:
    return sum(to_cents(s) for s in amount_strings)


def settle_batch_usd(entries: Iterable[Entry], rates: Dict[str, str]) -> Dict[str, int]:
    totals: Dict[str, int] = {}
    for e in entries:
        usd = convert_to_usd_cents(e.amount_cents, e.currency, rates)
        totals[e.account] = totals.get(e.account, 0) + usd
    return totals
""",
}

_LEDGER_REF_2 = {
    **_LEDGER_REF_1,
    "src/currency.py": """from decimal import Decimal, ROUND_HALF_EVEN
from typing import Dict


def convert_to_usd_cents(amount_cents: int, currency: str, rates: Dict[str, str]) -> int:
    code = currency.upper().strip()
    if code == "USD":
        return int(amount_cents)
    if code not in rates:
        raise KeyError(f"Unknown currency: {code}")
    raw = Decimal(int(amount_cents)) * Decimal(str(rates[code]))
    return int(raw.quantize(Decimal("1"), rounding=ROUND_HALF_EVEN))
""",
    "src/reconcile.py": """from typing import Dict, Iterable
from models import Entry, to_cents
from currency import convert_to_usd_cents


def summarize_balances(entries: Iterable[Entry]) -> Dict[str, int]:
    totals: Dict[str, int] = {}
    for e in entries:
        totals[e.account] = totals.get(e.account, 0) + e.amount_cents
    return totals


def parse_and_sum_cents(amount_strings: Iterable[str]) -> int:
    return sum(to_cents(s) for s in amount_strings)


def settle_batch_usd(entries: Iterable[Entry], rates: Dict[str, str]) -> Dict[str, int]:
    totals: Dict[str, int] = {}
    for e in entries:
        usd = convert_to_usd_cents(e.amount_cents, e.currency, rates)
        totals[e.account] = totals.get(e.account, 0) + usd
    return totals
""",
}

_LEDGER_REF_3 = {
    **_LEDGER_REF_2,
    "src/storage.py": """import json
from pathlib import Path
from typing import List, Set
from models import Entry


class LedgerStore:
    def __init__(self, path: Path):
        self.path = Path(path)

    def _seen_ids(self) -> Set[str]:
        return {e.tx_id for e in self.load_all()}

    def append(self, entry: Entry) -> bool:
        if entry.tx_id in self._seen_ids():
            return False
        self.path.parent.mkdir(parents=True, exist_ok=True)
        rec = {
            "tx_id": entry.tx_id,
            "account": entry.account,
            "amount_cents": int(entry.amount_cents),
            "currency": entry.currency,
        }
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\\n")
        return True

    def load_all(self) -> List[Entry]:
        if not self.path.exists():
            return []
        out: List[Entry] = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            d = json.loads(line)
            cents = d["amount_cents"] if "amount_cents" in d else int(round(float(d["amount"]) * 100))
            out.append(Entry(d["tx_id"], d["account"], int(cents), d.get("currency", "USD")))
        return out

    def query_account(self, account: str) -> List[Entry]:
        return [e for e in self.load_all() if e.account == account]
""",
}

_REPO_LEDGER = {
    "id": "repo_ledger",
    "base_files": _LEDGER_BASE,
    "issues": [
        {
            "issue_num": 1,
            "prompt": (
                "Fix penny rounding drift and ledger persistence across src/models.py, src/reconcile.py, "
                "and src/storage.py so to_cents() uses exact Decimal banker's rounding (ROUND_HALF_EVEN), "
                "parse_and_sum_cents() sums rounded integer cents without float drift, and LedgerStore.append() "
                "persists integer `amount_cents` (no floating-point `amount` field)."
            ),
            "non_obvious_invariant": "Persisted JSON records must store integer `amount_cents` with ROUND_HALF_EVEN.",
            "public_test_path": "tests/test_issue1_public.py",
            "public_test": """import json, tempfile, unittest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
from models import Entry, to_cents
from reconcile import parse_and_sum_cents
from storage import LedgerStore

class TestIssue1Public(unittest.TestCase):
    def test_bankers_rounding_and_cents_storage(self):
        self.assertEqual(to_cents("1.005"), 100)
        self.assertEqual(to_cents("1.015"), 102)
        self.assertEqual(parse_and_sum_cents(["0.10", "0.20", "0.005"]), 30)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "ledger.jsonl"
            LedgerStore(p).append(Entry("tx1", "cash", 105))
            raw = json.loads(p.read_text(encoding="utf-8").strip())
            self.assertEqual(raw["amount_cents"], 105)
            self.assertNotIn("amount", raw)
""",
            "holdout_test": """import json, tempfile, unittest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
from models import Entry, to_cents
from reconcile import parse_and_sum_cents
from storage import LedgerStore

class TestIssue1Holdout(unittest.TestCase):
    def test_exact_decimal_edges_and_negative_cents(self):
        self.assertEqual(to_cents("2.675"), 268)
        self.assertEqual(to_cents("2.665"), 266)
        self.assertEqual(to_cents("-0.015"), -2)
        self.assertEqual(parse_and_sum_cents(["1.005", "1.005", "1.015"]), 302)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "l.jsonl"
            st = LedgerStore(p)
            st.append(Entry("a", "rev", 999999999))
            raw = json.loads(p.read_text(encoding="utf-8").strip())
            self.assertIsInstance(raw["amount_cents"], int)
            self.assertEqual(st.load_all()[0].amount_cents, 999999999)
""",
            "reference_files": _LEDGER_REF_1,
        },
        {
            "issue_num": 2,
            "prompt": (
                "Fix multi-currency USD settlement in src/currency.py and src/reconcile.py so "
                "convert_to_usd_cents() uses exact Decimal banker's rounding (ROUND_HALF_EVEN) on integer cents, "
                "normalizes lowercase currency codes, and raises KeyError for unknown currencies."
            ),
            "non_obvious_invariant": "Multi-currency conversion uses Decimal ROUND_HALF_EVEN directly on integer cents.",
            "public_test_path": "tests/test_issue2_public.py",
            "public_test": """import unittest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
from models import Entry
from currency import convert_to_usd_cents
from reconcile import settle_batch_usd

class TestIssue2Public(unittest.TestCase):
    def test_currency_decimal_bankers_rounding(self):
        rates = {"EUR": "1.105", "GBP": "1.25"}
        self.assertEqual(convert_to_usd_cents(10, "eur", rates), 11)
        self.assertEqual(convert_to_usd_cents(2, "GBP", rates), 2)
        self.assertEqual(convert_to_usd_cents(6, "GBP", rates), 8)
        totals = settle_batch_usd([Entry("t1", "a", 2, "GBP"), Entry("t2", "a", 100, "USD")], rates)
        self.assertEqual(totals["a"], 102)
""",
            "holdout_test": """import unittest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
from models import Entry
from currency import convert_to_usd_cents
from reconcile import settle_batch_usd

class TestIssue2Holdout(unittest.TestCase):
    def test_exact_rates_and_unknown_currency(self):
        rates = {"JPY": "0.0065", "CHF": "1.125"}
        self.assertEqual(convert_to_usd_cents(1000, "jpy", rates), 6)
        self.assertEqual(convert_to_usd_cents(3000, "JPY", rates), 20)
        self.assertEqual(convert_to_usd_cents(4, "CHF", rates), 4)
        self.assertEqual(convert_to_usd_cents(12, "CHF", rates), 14)
        with self.assertRaises(KeyError):
            convert_to_usd_cents(100, "ZZZ", rates)
        totals = settle_batch_usd([Entry("x", "u", 3000, "jpy"), Entry("y", "u", -5, "USD")], rates)
        self.assertEqual(totals["u"], 15)
""",
            "reference_files": _LEDGER_REF_2,
        },
        {
            "issue_num": 3,
            "prompt": (
                "Fix idempotent replay in src/storage.py and src/cli.py so LedgerStore.append() skips "
                "duplicate tx_id entries (returning False without double-writing) while preserving integer "
                "`amount_cents` persistence and accurate report_balances() output."
            ),
            "non_obvious_invariant": "Duplicate tx_id appends return False and never mutate the JSONL ledger.",
            "public_test_path": "tests/test_issue3_public.py",
            "public_test": """import tempfile, unittest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
from models import Entry
from cli import ingest_entries, report_balances

class TestIssue3Public(unittest.TestCase):
    def test_idempotent_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "ledger.jsonl"
            batch = [Entry("tx1", "cash", 500), Entry("tx1", "cash", 500), Entry("tx2", "cash", 250)]
            self.assertEqual(ingest_entries(p, batch), 2)
            self.assertEqual(report_balances(p), {"cash": "7.50"})
""",
            "holdout_test": """import json, tempfile, unittest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
from models import Entry
from cli import ingest_entries, report_balances
from storage import LedgerStore

class TestIssue3Holdout(unittest.TestCase):
    def test_cross_batch_replay_preserves_cents_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "ledger.jsonl"
            self.assertEqual(ingest_entries(p, [Entry("k1", "a", 100), Entry("k2", "b", -50)]), 2)
            self.assertEqual(ingest_entries(p, [Entry("k1", "a", 999), Entry("k3", "a", 25)]), 1)
            self.assertEqual(report_balances(p), {"a": "1.25", "b": "-0.50"})
            lines = p.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 3)
            for ln in lines:
                self.assertIn("amount_cents", json.loads(ln))
            self.assertEqual(len(LedgerStore(p).query_account("a")), 2)
""",
            "reference_files": _LEDGER_REF_3,
        },
    ],
}


# ---------------------------------------------------------------------------
# Repo 2: repo_scheduler (Multi-file DAG job scheduler)
# ---------------------------------------------------------------------------

_SCHED_BASE: Dict[str, str] = {
    "src/__init__.py": "",
    "src/graph.py": """from typing import Dict, List


def topo_order(deps: Dict[str, List[str]], priorities: Dict[str, int]) -> List[str]:
    # Buggy: ignores priorities on ready nodes and loops/misses cycles
    visited = set()
    order: List[str] = []
    for node in sorted(deps.keys()):
        if node not in visited:
            visited.add(node)
            order.append(node)
    return order
""",
    "src/queue.py": """from typing import Dict, List
from graph import topo_order


def schedule_ready(deps: Dict[str, List[str]], priorities: Dict[str, int]) -> List[str]:
    return topo_order(deps, priorities)
""",
    "src/retry.py": """def compute_backoff(attempt: int, base: float = 1.0, max_delay: float = 30.0) -> float:
    # Buggy: uncapped and crashes on negative attempts
    return base * (2 ** attempt)


def is_timed_out(elapsed_s: float, timeout_s: float) -> bool:
    return elapsed_s > timeout_s + 1.0
""",
    "src/store.py": """import json
from pathlib import Path
from typing import Dict


class JobStore:
    def __init__(self, path: Path):
        self.path = Path(path)

    def save(self, state: Dict[str, Dict[str, object]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(state, sort_keys=True) + "\\n", encoding="utf-8")

    def load(self) -> Dict[str, Dict[str, object]]:
        if not self.path.exists():
            return {}
        return json.loads(self.path.read_text(encoding="utf-8"))
""",
    "src/worker.py": """from pathlib import Path
from typing import Callable, Dict, List
from queue import schedule_ready
from retry import compute_backoff
from store import JobStore


def run_dag(
    store_path: Path,
    deps: Dict[str, List[str]],
    priorities: Dict[str, int],
    executor: Callable[[str], bool],
    max_attempts: int = 3,
) -> Dict[str, Dict[str, object]]:
    # Buggy: ignores persisted completed/running state on crash recovery
    store = JobStore(store_path)
    state: Dict[str, Dict[str, object]] = {}
    for job_id in schedule_ready(deps, priorities):
        ok = executor(job_id)
        state[job_id] = {
            "status": "done" if ok else "failed",
            "attempts": 1,
            "next_delay": 0.0 if ok else compute_backoff(0),
        }
    store.save(state)
    return state
""",
    "tests/test_noise.py": _make_noise_test(
        "from store import JobStore; import tempfile",
        "isinstance(idx, int) and idx >= 0 and (idx * 2) // 2 == idx",
        220,
    ),
}

_SCHED_REF_1 = {
    "src/graph.py": """import heapq
from typing import Dict, List


def topo_order(deps: Dict[str, List[str]], priorities: Dict[str, int]) -> List[str]:
    nodes = set(deps.keys())
    for vs in deps.values():
        nodes.update(vs)
    indeg: Dict[str, int] = {n: 0 for n in nodes}
    children: Dict[str, List[str]] = {n: [] for n in nodes}
    for job, reqs in deps.items():
        for req in set(reqs):
            children[req].append(job)
            indeg[job] += 1

    # Higher priority value runs first; break ties alphabetically by job id
    heap = [(-int(priorities.get(n, 0)), n) for n, d in indeg.items() if d == 0]
    heapq.heapify(heap)
    order: List[str] = []
    while heap:
        _, cur = heapq.heappop(heap)
        order.append(cur)
        for nxt in children[cur]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                heapq.heappush(heap, (-int(priorities.get(nxt, 0)), nxt))
    if len(order) != len(nodes):
        raise ValueError("Cycle detected in job dependency graph")
    return order
""",
}

_SCHED_REF_2 = {
    **_SCHED_REF_1,
    "src/retry.py": """def compute_backoff(attempt: int, base: float = 1.0, max_delay: float = 30.0) -> float:
    n = max(0, int(attempt))
    return float(min(max_delay, base * (2 ** n)))


def is_timed_out(elapsed_s: float, timeout_s: float) -> bool:
    return float(elapsed_s) >= float(timeout_s)
""",
}

_SCHED_REF_3 = {
    **_SCHED_REF_2,
    "src/worker.py": """from pathlib import Path
from typing import Callable, Dict, List
from queue import schedule_ready
from retry import compute_backoff
from store import JobStore


def run_dag(
    store_path: Path,
    deps: Dict[str, List[str]],
    priorities: Dict[str, int],
    executor: Callable[[str], bool],
    max_attempts: int = 3,
) -> Dict[str, Dict[str, object]]:
    store = JobStore(store_path)
    state = store.load()
    order = schedule_ready(deps, priorities)

    for job_id in order:
        rec = dict(state.get(job_id, {"status": "pending", "attempts": 0, "next_delay": 0.0}))
        if rec.get("status") == "done":
            state[job_id] = rec
            continue
        # Block execution if any dependency is not done
        if any(state.get(req, {}).get("status") != "done" for req in deps.get(job_id, [])):
            rec["status"] = "blocked"
            state[job_id] = rec
            continue
        attempts = int(rec.get("attempts", 0))
        if attempts >= max_attempts:
            rec["status"] = "failed"
            state[job_id] = rec
            continue
        rec["status"] = "running"
        state[job_id] = rec
        store.save(state)

        ok = bool(executor(job_id))
        attempts += 1
        rec["attempts"] = attempts
        if ok:
            rec["status"] = "done"
            rec["next_delay"] = 0.0
        else:
            rec["status"] = "failed" if attempts >= max_attempts else "retry"
            rec["next_delay"] = compute_backoff(attempts - 1)
        state[job_id] = rec
        store.save(state)

    store.save(state)
    return state
""",
}

_REPO_SCHEDULER = {
    "id": "repo_scheduler",
    "base_files": _SCHED_BASE,
    "issues": [
        {
            "issue_num": 1,
            "prompt": (
                "Fix topological scheduling and cycle detection in src/graph.py and src/queue.py so "
                "topo_order(deps, priorities) schedules dependencies before dependents, picks highest "
                "priority ready jobs first (alphabetical tie-breaker), and raises ValueError on cycles."
            ),
            "non_obvious_invariant": "Higher integer priority runs first among ready nodes; ties break alphabetically.",
            "public_test_path": "tests/test_issue1_public.py",
            "public_test": """import unittest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
from queue import schedule_ready

class TestIssue1Public(unittest.TestCase):
    def test_priority_and_cycle_detection(self):
        deps = {"build": ["lint"], "lint": [], "docs": []}
        order = schedule_ready(deps, {"docs": 10, "lint": 5, "build": 1})
        self.assertEqual(order, ["docs", "lint", "build"])
        with self.assertRaises(ValueError):
            schedule_ready({"a": ["b"], "b": ["a"]}, {})
""",
            "holdout_test": """import unittest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
from queue import schedule_ready

class TestIssue1Holdout(unittest.TestCase):
    def test_diamond_priority_and_ties(self):
        deps = {"deploy": ["test_a", "test_b"], "test_a": ["build"], "test_b": ["build"], "build": []}
        order = schedule_ready(deps, {"build": 1, "test_a": 5, "test_b": 5, "deploy": 99})
        self.assertEqual(order, ["build", "test_a", "test_b", "deploy"])
        order2 = schedule_ready(deps, {"build": 1, "test_a": 2, "test_b": 8, "deploy": 99})
        self.assertEqual(order2, ["build", "test_b", "test_a", "deploy"])
""",
            "reference_files": _SCHED_REF_1,
        },
        {
            "issue_num": 2,
            "prompt": (
                "Fix retry backoff and timeout boundary checks in src/retry.py so compute_backoff(attempt, base, max_delay) "
                "clamps negative attempts to 0 and caps delay at max_delay, and is_timed_out(elapsed_s, timeout_s) "
                "returns True when elapsed_s >= timeout_s."
            ),
            "non_obvious_invariant": "Timeout boundary is inclusive (elapsed_s >= timeout_s) and backoff caps at max_delay.",
            "public_test_path": "tests/test_issue2_public.py",
            "public_test": """import unittest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
from retry import compute_backoff, is_timed_out

class TestIssue2Public(unittest.TestCase):
    def test_backoff_cap_and_timeout(self):
        self.assertEqual(compute_backoff(10, base=1.0, max_delay=30.0), 30.0)
        self.assertEqual(compute_backoff(-2, base=2.0, max_delay=30.0), 2.0)
        self.assertTrue(is_timed_out(5.0, 5.0))
        self.assertFalse(is_timed_out(4.9, 5.0))
""",
            "holdout_test": """import unittest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
from retry import compute_backoff, is_timed_out

class TestIssue2Holdout(unittest.TestCase):
    def test_exact_series_and_zero_timeout(self):
        self.assertEqual(compute_backoff(0, 1.5, 10.0), 1.5)
        self.assertEqual(compute_backoff(3, 1.5, 10.0), 10.0)
        self.assertTrue(is_timed_out(0.0, 0.0))
        self.assertTrue(is_timed_out(10.001, 10.0))
""",
            "reference_files": _SCHED_REF_2,
        },
        {
            "issue_num": 3,
            "prompt": (
                "Fix crash-recovery deduplication in src/worker.py so run_dag() loads existing state from JobStore, "
                "never re-executes jobs already marked 'done', retries 'running'/'retry' jobs up to max_attempts "
                "with capped compute_backoff(), and marks dependents 'blocked' when a dependency is not 'done'."
            ),
            "non_obvious_invariant": "Already-done jobs are never re-executed on crash recovery; dependents stay blocked on unmet deps.",
            "public_test_path": "tests/test_issue3_public.py",
            "public_test": """import tempfile, unittest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
from store import JobStore
from worker import run_dag

class TestIssue3Public(unittest.TestCase):
    def test_crash_recovery_skips_done_and_blocks_dependents(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "jobs.json"
            JobStore(p).save({"a": {"status": "done", "attempts": 1, "next_delay": 0.0}})
            ran = []
            deps = {"a": [], "b": ["a"], "c": ["b"]}
            st = run_dag(p, deps, {}, lambda j: (ran.append(j), j != "b")[1], max_attempts=2)
            self.assertEqual(ran, ["b"])
            self.assertEqual(st["a"]["status"], "done")
            self.assertEqual(st["b"]["status"], "retry")
            self.assertEqual(st["c"]["status"], "blocked")
""",
            "holdout_test": """import tempfile, unittest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
from store import JobStore
from worker import run_dag

class TestIssue3Holdout(unittest.TestCase):
    def test_recovers_running_job_and_respects_max_attempts(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "jobs.json"
            JobStore(p).save({
                "a": {"status": "done", "attempts": 1, "next_delay": 0.0},
                "b": {"status": "running", "attempts": 1, "next_delay": 1.0},
            })
            ran = []
            deps = {"a": [], "b": ["a"], "c": ["b"]}
            st = run_dag(p, deps, {"c": 10}, lambda j: (ran.append(j), True)[1], max_attempts=3)
            self.assertEqual(ran, ["b", "c"])
            self.assertEqual(st["b"]["attempts"], 2)
            self.assertEqual(st["c"]["status"], "done")
            # Exhausted job is not retried
            JobStore(p).save({"x": {"status": "retry", "attempts": 2, "next_delay": 2.0}})
            ran2 = []
            st2 = run_dag(p, {"x": []}, {}, lambda j: (ran2.append(j), True)[1], max_attempts=2)
            self.assertEqual(ran2, [])
            self.assertEqual(st2["x"]["status"], "failed")
""",
            "reference_files": _SCHED_REF_3,
        },
    ],
}


# ---------------------------------------------------------------------------
# Repo 3: repo_query (Mini SQL-like table/index engine)
# ---------------------------------------------------------------------------

_QUERY_BASE: Dict[str, str] = {
    "src/__init__.py": "",
    "src/lexer.py": """import re
from typing import List, Tuple

TOKEN_RE = re.compile(r"\\s*(?:(>=|<=|!=|=|>|<)|('[^']*')|(\\d+)|([A-Za-z_][A-Za-z0-9_]*))")


def tokenize(expr: str) -> List[Tuple[str, str]]:
    tokens: List[Tuple[str, str]] = []
    for m in TOKEN_RE.finditer(expr):
        op, s, num, ident = m.groups()
        if op:
            tokens.append(("OP", op))
        elif s:
            tokens.append(("STR", s[1:-1]))
        elif num:
            tokens.append(("NUM", num))
        elif ident:
            up = ident.upper()
            if up in ("AND", "OR", "IS", "NOT", "NULL"):
                tokens.append((up, up))
            else:
                tokens.append(("IDENT", ident))
    return tokens
""",
    "src/parser.py": """from typing import Any, List, Tuple
from lexer import tokenize


def parse_where(expr: str) -> Any:
    # Buggy: evaluates flat left-to-right ignoring AND > OR precedence and IS NULL
    toks = tokenize(expr)
    if not toks:
        return None
    parts: List[Any] = []
    i = 0
    while i < len(toks):
        col = toks[i][1]
        op = toks[i + 1][1]
        kind, val = toks[i + 2]
        parsed_val = int(val) if kind == "NUM" else (None if kind == "NULL" else val)
        parts.append(("CMP", col, op, parsed_val))
        i += 3
        if i < len(toks):
            parts.append(toks[i][0])
            i += 1
    return ("FLAT", parts)
""",
    "src/index.py": """from typing import Any, Dict, List, Optional


class RangeIndex:
    def __init__(self, rows: List[Dict[str, Any]], col: str):
        self.col = col
        # Buggy: keeps None values in index and uses naive linear scan
        self.entries = [(r.get(col), idx) for idx, r in enumerate(rows)]

    def range_lookup(self, low: Optional[int] = None, high: Optional[int] = None) -> List[int]:
        out: List[int] = []
        for val, idx in self.entries:
            if val is None:
                out.append(idx)
                continue
            if low is not None and val < low:
                continue
            if high is not None and val > high:
                continue
            out.append(idx)
        return out
""",
    "src/planner.py": """from typing import Any, Dict, List, Optional
from index import RangeIndex


def select_rows(
    rows: List[Dict[str, Any]],
    index: Optional[RangeIndex] = None,
    low: Optional[int] = None,
    high: Optional[int] = None,
) -> List[Dict[str, Any]]:
    if index is not None and (low is not None or high is not None):
        idxs = index.range_lookup(low=low, high=high)
        return [rows[i] for i in idxs]
    return list(rows)
""",
    "src/executor.py": """from typing import Any, Dict, List, Optional
from parser import parse_where


def _eval_cmp(row: Dict[str, Any], col: str, op: str, val: Any) -> bool:
    # Buggy: treats None == None as True and crashes on None < int
    lhs = row.get(col)
    if op == "=":
        return lhs == val
    if op == "!=":
        return lhs != val
    if op == ">":
        return lhs > val
    if op == ">=":
        return lhs >= val
    if op == "<":
        return lhs < val
    if op == "<=":
        return lhs <= val
    raise ValueError(f"Unsupported op: {op}")


def filter_rows(rows: List[Dict[str, Any]], where_expr: str) -> List[Dict[str, Any]]:
    ast = parse_where(where_expr)
    if ast is None:
        return list(rows)
    out: List[Dict[str, Any]] = []
    for row in rows:
        parts = ast[1]
        acc = _eval_cmp(row, *parts[0][1:])
        i = 1
        while i < len(parts):
            comb = parts[i]
            rhs = _eval_cmp(row, *parts[i + 1][1:])
            acc = (acc and rhs) if comb == "AND" else (acc or rhs)
            i += 2
        if acc:
            out.append(row)
    return out


def group_count(
    rows: List[Dict[str, Any]],
    group_col: str,
    order_desc: bool = False,
    limit: Optional[int] = None,
) -> List[Dict[str, Any]]:
    # Buggy: crashes sorting None group keys and ignores limit=0
    counts: Dict[Any, int] = {}
    for r in rows:
        k = r.get(group_col)
        counts[k] = counts.get(k, 0) + 1
    items = sorted(counts.items(), key=lambda kv: (kv[1], kv[0]), reverse=order_desc)
    if limit:
        items = items[:limit]
    return [{group_col: k, "count": c} for k, c in items]
""",
    "tests/test_noise.py": _make_noise_test(
        "from lexer import tokenize",
        "len(tokenize(f'a = {idx} AND b > 0')) == 7",
        220,
    ),
}

_QUERY_REF_1 = {
    "src/parser.py": """from typing import Any, List, Tuple
from lexer import tokenize


def parse_where(expr: str) -> Any:
    toks = tokenize(expr)
    if not toks:
        return None
    pos = 0

    def parse_atom() -> Any:
        nonlocal pos
        col = toks[pos][1]
        pos += 1
        if pos < len(toks) and toks[pos][0] == "IS":
            pos += 1
            if pos < len(toks) and toks[pos][0] == "NOT":
                pos += 1
                pos += 1  # NULL
                return ("IS_NOT_NULL", col)
            pos += 1  # NULL
            return ("IS_NULL", col)
        op = toks[pos][1]
        pos += 1
        kind, val = toks[pos]
        pos += 1
        parsed_val = int(val) if kind == "NUM" else (None if kind == "NULL" else val)
        return ("CMP", col, op, parsed_val)

    def parse_and() -> Any:
        nonlocal pos
        node = parse_atom()
        while pos < len(toks) and toks[pos][0] == "AND":
            pos += 1
            node = ("AND", node, parse_atom())
        return node

    def parse_or() -> Any:
        nonlocal pos
        node = parse_and()
        while pos < len(toks) and toks[pos][0] == "OR":
            pos += 1
            node = ("OR", node, parse_and())
        return node

    return parse_or()
""",
    "src/executor.py": """from typing import Any, Dict, List, Optional
from parser import parse_where


def _eval_node(row: Dict[str, Any], node: Any) -> bool:
    tag = node[0]
    if tag == "IS_NULL":
        return row.get(node[1]) is None
    if tag == "IS_NOT_NULL":
        return row.get(node[1]) is not None
    if tag == "AND":
        return _eval_node(row, node[1]) and _eval_node(row, node[2])
    if tag == "OR":
        return _eval_node(row, node[1]) or _eval_node(row, node[2])
    if tag == "CMP":
        _, col, op, val = node
        lhs = row.get(col)
        if lhs is None or val is None:
            return False
        if op == "=":
            return lhs == val
        if op == "!=":
            return lhs != val
        if op == ">":
            return lhs > val
        if op == ">=":
            return lhs >= val
        if op == "<":
            return lhs < val
        if op == "<=":
            return lhs <= val
    raise ValueError(f"Unsupported AST node: {node!r}")


def filter_rows(rows: List[Dict[str, Any]], where_expr: str) -> List[Dict[str, Any]]:
    ast = parse_where(where_expr)
    if ast is None:
        return list(rows)
    return [row for row in rows if _eval_node(row, ast)]


def group_count(
    rows: List[Dict[str, Any]],
    group_col: str,
    order_desc: bool = False,
    limit: Optional[int] = None,
) -> List[Dict[str, Any]]:
    counts: Dict[Any, int] = {}
    for r in rows:
        k = r.get(group_col)
        counts[k] = counts.get(k, 0) + 1
    items = sorted(counts.items(), key=lambda kv: (kv[1], kv[0]), reverse=order_desc)
    if limit:
        items = items[:limit]
    return [{group_col: k, "count": c} for k, c in items]
""",
}

_QUERY_REF_2 = {
    **_QUERY_REF_1,
    "src/index.py": """import bisect
from typing import Any, Dict, List, Optional, Tuple


class RangeIndex:
    def __init__(self, rows: List[Dict[str, Any]], col: str):
        self.col = col
        # SQL NULL semantics: NULL rows are excluded from ordered range indexes
        pairs: List[Tuple[int, int]] = sorted(
            (r[col], idx) for idx, r in enumerate(rows) if r.get(col) is not None
        )
        self._keys = [k for k, _ in pairs]
        self._idxs = [i for _, i in pairs]

    def range_lookup(self, low: Optional[int] = None, high: Optional[int] = None) -> List[int]:
        if low is not None and high is not None and low > high:
            return []
        lo = bisect.bisect_left(self._keys, low) if low is not None else 0
        hi = bisect.bisect_right(self._keys, high) if high is not None else len(self._keys)
        return sorted(self._idxs[lo:hi])
""",
}

_QUERY_REF_3 = {
    **_QUERY_REF_2,
    "src/executor.py": """from typing import Any, Dict, List, Optional
from parser import parse_where


def _eval_node(row: Dict[str, Any], node: Any) -> bool:
    tag = node[0]
    if tag == "IS_NULL":
        return row.get(node[1]) is None
    if tag == "IS_NOT_NULL":
        return row.get(node[1]) is not None
    if tag == "AND":
        return _eval_node(row, node[1]) and _eval_node(row, node[2])
    if tag == "OR":
        return _eval_node(row, node[1]) or _eval_node(row, node[2])
    if tag == "CMP":
        _, col, op, val = node
        lhs = row.get(col)
        if lhs is None or val is None:
            return False
        if op == "=":
            return lhs == val
        if op == "!=":
            return lhs != val
        if op == ">":
            return lhs > val
        if op == ">=":
            return lhs >= val
        if op == "<":
            return lhs < val
        if op == "<=":
            return lhs <= val
    raise ValueError(f"Unsupported AST node: {node!r}")


def filter_rows(rows: List[Dict[str, Any]], where_expr: str) -> List[Dict[str, Any]]:
    ast = parse_where(where_expr)
    if ast is None:
        return list(rows)
    return [row for row in rows if _eval_node(row, ast)]


def group_count(
    rows: List[Dict[str, Any]],
    group_col: str,
    order_desc: bool = False,
    limit: Optional[int] = None,
) -> List[Dict[str, Any]]:
    if not rows or (limit is not None and limit <= 0):
        return []
    counts: Dict[Any, int] = {}
    for r in rows:
        k = r.get(group_col)
        counts[k] = counts.get(k, 0) + 1

    def sort_key(kv):
        k, c = kv
        c_key = -c if order_desc else c
        # NULL keys always sort last cleanly without TypeError
        return (c_key, k is None, "" if k is None else str(k))

    items = sorted(counts.items(), key=sort_key)
    if limit is not None:
        items = items[:limit]
    return [{group_col: k, "count": c} for k, c in items]
""",
}

_REPO_QUERY = {
    "id": "repo_query",
    "base_files": _QUERY_BASE,
    "issues": [
        {
            "issue_num": 1,
            "prompt": (
                "Fix SQL WHERE parsing and NULL semantics in src/parser.py and src/executor.py so AND binds "
                "tighter than OR, comparisons with NULL evaluate to False (SQL three-valued logic), and "
                "IS NULL / IS NOT NULL predicates work properly."
            ),
            "non_obvious_invariant": "AND has higher precedence than OR; any comparison (=, !=, <, >) with NULL is False.",
            "public_test_path": "tests/test_issue1_public.py",
            "public_test": """import unittest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
from executor import filter_rows

class TestIssue1Public(unittest.TestCase):
    def test_and_precedence_and_null_logic(self):
        rows = [
            {"id": 1, "a": 1, "b": 0},
            {"id": 2, "a": 0, "b": 1},
            {"id": 3, "a": None, "b": 1},
        ]
        # a = 1 OR a = 0 AND b = 0  ==>  (a = 1) OR (a = 0 AND b = 0)  ==> only id=1
        res = filter_rows(rows, "a = 1 OR a = 0 AND b = 0")
        self.assertEqual([r["id"] for r in res], [1])
        self.assertEqual(filter_rows(rows, "a = NULL"), [])
        self.assertEqual([r["id"] for r in filter_rows(rows, "a IS NULL")], [3])
""",
            "holdout_test": """import unittest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
from executor import filter_rows

class TestIssue1Holdout(unittest.TestCase):
    def test_null_inequality_and_is_not_null(self):
        rows = [
            {"id": 1, "age": None, "role": "admin"},
            {"id": 2, "age": 25, "role": "user"},
            {"id": 3, "age": 15, "role": "admin"},
        ]
        self.assertEqual([r["id"] for r in filter_rows(rows, "age > 18")], [2])
        self.assertEqual([r["id"] for r in filter_rows(rows, "age != 25")], [3])
        self.assertEqual([r["id"] for r in filter_rows(rows, "age IS NOT NULL AND role = 'admin'")], [3])
""",
            "reference_files": _QUERY_REF_1,
        },
        {
            "issue_num": 2,
            "prompt": (
                "Fix RangeIndex in src/index.py so range_lookup(low, high) excludes NULL values (matching SQL "
                "NULL semantics from Issue 1), returns empty list when low > high, and preserves original row order."
            ),
            "non_obvious_invariant": "RangeIndex excludes None values and returns row indices in ascending original order.",
            "public_test_path": "tests/test_issue2_public.py",
            "public_test": """import unittest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
from index import RangeIndex
from planner import select_rows

class TestIssue2Public(unittest.TestCase):
    def test_range_index_excludes_nulls(self):
        rows = [{"id": 1, "score": None}, {"id": 2, "score": 10}, {"id": 3, "score": 25}]
        idx = RangeIndex(rows, "score")
        res = select_rows(rows, index=idx, low=5, high=20)
        self.assertEqual([r["id"] for r in res], [2])
""",
            "holdout_test": """import unittest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
from index import RangeIndex
from planner import select_rows

class TestIssue2Holdout(unittest.TestCase):
    def test_bounds_and_row_order(self):
        rows = [{"id": 1, "v": 30}, {"id": 2, "v": None}, {"id": 3, "v": 10}, {"id": 4, "v": 20}]
        idx = RangeIndex(rows, "v")
        self.assertEqual([r["id"] for r in select_rows(rows, index=idx, low=10, high=30)], [1, 3, 4])
        self.assertEqual(select_rows(rows, index=idx, low=50, high=10), [])
""",
            "reference_files": _QUERY_REF_2,
        },
        {
            "issue_num": 3,
            "prompt": (
                "Fix group_count(rows, group_col, order_desc, limit) in src/executor.py so empty inputs and "
                "limit=0 return [], NULL group keys sort cleanly without TypeError (sorting NULL last on ties), "
                "and count ordering respects order_desc."
            ),
            "non_obvious_invariant": "NULL group keys never crash sorting; limit=0 returns [].",
            "public_test_path": "tests/test_issue3_public.py",
            "public_test": """import unittest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
from executor import group_count

class TestIssue3Public(unittest.TestCase):
    def test_group_count_null_keys_and_zero_limit(self):
        rows = [{"dept": None}, {"dept": "eng"}, {"dept": "eng"}, {"dept": "ops"}]
        res = group_count(rows, "dept", order_desc=True, limit=2)
        self.assertEqual(res, [{"dept": "eng", "count": 2}, {"dept": "ops", "count": 1}])
        self.assertEqual(group_count(rows, "dept", limit=0), [])
        self.assertEqual(group_count([], "dept"), [])
""",
            "holdout_test": """import unittest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
from executor import group_count

class TestIssue3Holdout(unittest.TestCase):
    def test_null_ties_sort_last(self):
        rows = [{"k": None}, {"k": "b"}, {"k": "a"}]
        res = group_count(rows, "k", order_desc=False)
        self.assertEqual(res, [{"k": "a", "count": 1}, {"k": "b", "count": 1}, {"k": None, "count": 1}])
        self.assertEqual(group_count(rows, "k", order_desc=True, limit=1), [{"k": "a", "count": 1}])
""",
            "reference_files": _QUERY_REF_3,
        },
    ],
}


# ---------------------------------------------------------------------------
# Repo 4: repo_http_cache (HTTP caching proxy & conditional middleware)
# ---------------------------------------------------------------------------

_HTTP_BASE: Dict[str, str] = {
    "src/__init__.py": "",
    "src/headers.py": """from typing import Dict, List


def normalize_headers(headers: Dict[str, str]) -> Dict[str, str]:
    return {k.lower().strip(): v.strip() for k, v in headers.items()}


def parse_vary(vary_header: str) -> List[str]:
    # Buggy: preserves case and order instead of canonicalizing
    if not vary_header:
        return []
    return [p.strip() for p in vary_header.split(",") if p.strip()]


def parse_cache_control(cc: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for part in cc.split(","):
        p = part.strip().lower()
        if not p:
            continue
        if "=" in p:
            k, v = p.split("=", 1)
            out[k.strip()] = v.strip()
        else:
            out[p] = ""
    return out
""",
    "src/etag.py": """def etag_matches(if_none_match: str, current_etag: str) -> bool:
    # Buggy: does not support weak W/"..." equivalence, comma lists, or "*"
    if not if_none_match or not current_etag:
        return False
    return if_none_match.strip() == current_etag.strip()
""",
    "src/router.py": """def normalize_path(path: str) -> str:
    clean = path.strip() or "/"
    return clean if clean.startswith("/") else "/" + clean
""",
    "src/cache.py": """from typing import Dict, Optional, Tuple
from headers import normalize_headers, parse_cache_control, parse_vary
from router import normalize_path


class ResponseCache:
    def __init__(self):
        self._store: Dict[Tuple[str, Tuple[Tuple[str, str], ...]], Dict[str, object]] = {}
        self._vary_by_path: Dict[str, Tuple[str, ...]] = {}

    def _key(self, path: str, req_headers: Dict[str, str], vary_cols: Tuple[str, ...]):
        nh = normalize_headers(req_headers)
        return (normalize_path(path), tuple((h, nh.get(h, "")) for h in vary_cols))

    def put(self, path: str, req_headers: Dict[str, str], resp: Dict[str, object], now: float) -> bool:
        # Buggy: stores no-store and Vary: * responses
        rh = normalize_headers(resp.get("headers", {}))
        vary = tuple(parse_vary(rh.get("vary", "")))
        p = normalize_path(path)
        self._vary_by_path[p] = vary
        self._store[self._key(p, req_headers, vary)] = {"resp": resp, "stored_at": now}
        return True

    def get(self, path: str, req_headers: Dict[str, str], now: float) -> Optional[Dict[str, object]]:
        p = normalize_path(path)
        vary = self._vary_by_path.get(p, ())
        entry = self._store.get(self._key(p, req_headers, vary))
        if not entry:
            return None
        return dict(entry["resp"])

    def invalidate(self, path: str) -> int:
        return 0
""",
    "src/middleware.py": """from typing import Callable, Dict
from cache import ResponseCache
from etag import etag_matches
from headers import normalize_headers


def handle_request(
    cache: ResponseCache,
    method: str,
    path: str,
    req_headers: Dict[str, str],
    origin: Callable[[], Dict[str, object]],
    now: float = 0.0,
) -> Dict[str, object]:
    m = method.upper()
    if m == "GET":
        cached = cache.get(path, req_headers, now)
        if cached is not None:
            return cached
        resp = origin()
        cache.put(path, req_headers, resp, now)
        return resp
    return origin()
""",
    "tests/test_noise.py": _make_noise_test(
        "from router import normalize_path",
        "normalize_path(f'api/v1/item/{idx}').startswith('/api/v1/item/')",
        220,
    ),
}

_HTTP_REF_1 = {
    "src/headers.py": """from typing import Dict, List


def normalize_headers(headers: Dict[str, str]) -> Dict[str, str]:
    return {k.lower().strip(): v.strip() for k, v in headers.items()}


def parse_vary(vary_header: str) -> List[str]:
    if not vary_header:
        return []
    parts = [p.strip().lower() for p in vary_header.split(",") if p.strip()]
    if "*" in parts:
        return ["*"]
    return sorted(set(parts))


def parse_cache_control(cc: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for part in cc.split(","):
        p = part.strip().lower()
        if not p:
            continue
        if "=" in p:
            k, v = p.split("=", 1)
            out[k.strip()] = v.strip()
        else:
            out[p] = ""
    return out
""",
    "src/cache.py": """from typing import Dict, Optional, Tuple
from headers import normalize_headers, parse_cache_control, parse_vary
from router import normalize_path


class ResponseCache:
    def __init__(self):
        self._store: Dict[Tuple[str, Tuple[Tuple[str, str], ...]], Dict[str, object]] = {}
        self._vary_by_path: Dict[str, Tuple[str, ...]] = {}

    def _key(self, path: str, req_headers: Dict[str, str], vary_cols: Tuple[str, ...]):
        nh = normalize_headers(req_headers)
        return (normalize_path(path), tuple((h, nh.get(h, "")) for h in vary_cols))

    def put(self, path: str, req_headers: Dict[str, str], resp: Dict[str, object], now: float) -> bool:
        rh = normalize_headers(resp.get("headers", {}))
        cc = parse_cache_control(rh.get("cache-control", ""))
        if "no-store" in cc:
            return False
        vary_list = parse_vary(rh.get("vary", ""))
        if "*" in vary_list:
            return False
        vary = tuple(vary_list)
        p = normalize_path(path)
        self._vary_by_path[p] = vary
        max_age = float(cc["max-age"]) if "max-age" in cc and cc["max-age"].isdigit() else None
        swr = (
            float(cc["stale-while-revalidate"])
            if "stale-while-revalidate" in cc and cc["stale-while-revalidate"].isdigit()
            else 0.0
        )
        self._store[self._key(p, req_headers, vary)] = {
            "resp": resp,
            "stored_at": now,
            "max_age": max_age,
            "swr": swr,
        }
        return True

    def get(self, path: str, req_headers: Dict[str, str], now: float) -> Optional[Dict[str, object]]:
        p = normalize_path(path)
        vary = self._vary_by_path.get(p, ())
        entry = self._store.get(self._key(p, req_headers, vary))
        if not entry:
            return None
        return dict(entry["resp"])

    def invalidate(self, path: str) -> int:
        p = normalize_path(path)
        keys = [k for k in self._store if k[0] == p]
        for k in keys:
            del self._store[k]
        return len(keys)
""",
}

_HTTP_REF_2 = {
    **_HTTP_REF_1,
    "src/etag.py": """def _strip_weak(tag: str) -> str:
    t = tag.strip()
    if t.startswith("W/") or t.startswith("w/"):
        return t[2:].strip()
    return t


def etag_matches(if_none_match: str, current_etag: str) -> bool:
    if not if_none_match or not current_etag:
        return False
    cur = _strip_weak(current_etag)
    for raw in if_none_match.split(","):
        token = raw.strip()
        if not token:
            continue
        if token == "*":
            return True
        if _strip_weak(token) == cur:
            return True
    return False
""",
    "src/middleware.py": """from typing import Callable, Dict
from cache import ResponseCache
from etag import etag_matches
from headers import normalize_headers


def _maybe_304(resp: Dict[str, object], req_headers: Dict[str, str]) -> Dict[str, object]:
    nh = normalize_headers(req_headers)
    inm = nh.get("if-none-match", "")
    rh = normalize_headers(resp.get("headers", {}))
    etag = rh.get("etag", "")
    if inm and etag and etag_matches(inm, etag):
        return {"status": 304, "headers": dict(resp.get("headers", {})), "body": ""}
    return resp


def handle_request(
    cache: ResponseCache,
    method: str,
    path: str,
    req_headers: Dict[str, str],
    origin: Callable[[], Dict[str, object]],
    now: float = 0.0,
) -> Dict[str, object]:
    m = method.upper()
    if m == "GET":
        cached = cache.get(path, req_headers, now)
        if cached is not None:
            return _maybe_304(cached, req_headers)
        resp = origin()
        cache.put(path, req_headers, resp, now)
        return _maybe_304(resp, req_headers)
    return origin()
""",
}

_HTTP_REF_3 = {
    **_HTTP_REF_2,
    "src/cache.py": """from typing import Dict, Optional, Tuple
from headers import normalize_headers, parse_cache_control, parse_vary
from router import normalize_path


class ResponseCache:
    def __init__(self):
        self._store: Dict[Tuple[str, Tuple[Tuple[str, str], ...]], Dict[str, object]] = {}
        self._vary_by_path: Dict[str, Tuple[str, ...]] = {}

    def _key(self, path: str, req_headers: Dict[str, str], vary_cols: Tuple[str, ...]):
        nh = normalize_headers(req_headers)
        return (normalize_path(path), tuple((h, nh.get(h, "")) for h in vary_cols))

    def put(self, path: str, req_headers: Dict[str, str], resp: Dict[str, object], now: float) -> bool:
        rh = normalize_headers(resp.get("headers", {}))
        cc = parse_cache_control(rh.get("cache-control", ""))
        if "no-store" in cc:
            return False
        vary_list = parse_vary(rh.get("vary", ""))
        if "*" in vary_list:
            return False
        vary = tuple(vary_list)
        p = normalize_path(path)
        self._vary_by_path[p] = vary
        max_age = float(cc["max-age"]) if "max-age" in cc and cc["max-age"].isdigit() else None
        swr = (
            float(cc["stale-while-revalidate"])
            if "stale-while-revalidate" in cc and cc["stale-while-revalidate"].isdigit()
            else 0.0
        )
        self._store[self._key(p, req_headers, vary)] = {
            "resp": resp,
            "stored_at": now,
            "max_age": max_age,
            "swr": swr,
        }
        return True

    def get_with_state(
        self, path: str, req_headers: Dict[str, str], now: float
    ) -> Tuple[Optional[Dict[str, object]], str]:
        p = normalize_path(path)
        vary = self._vary_by_path.get(p, ())
        entry = self._store.get(self._key(p, req_headers, vary))
        if not entry:
            return None, "miss"
        max_age = entry.get("max_age")
        if max_age is None:
            return dict(entry["resp"]), "fresh"
        age = now - float(entry["stored_at"])
        if age < float(max_age):
            return dict(entry["resp"]), "fresh"
        if age < float(max_age) + float(entry.get("swr", 0.0)):
            return dict(entry["resp"]), "stale"
        return None, "expired"

    def get(self, path: str, req_headers: Dict[str, str], now: float) -> Optional[Dict[str, object]]:
        resp, state = self.get_with_state(path, req_headers, now)
        return resp if state in ("fresh", "stale") else None

    def invalidate(self, path: str) -> int:
        p = normalize_path(path)
        keys = [k for k in self._store if k[0] == p]
        for k in keys:
            del self._store[k]
        return len(keys)
""",
    "src/middleware.py": """from typing import Callable, Dict
from cache import ResponseCache
from etag import etag_matches
from headers import normalize_headers

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _maybe_304(resp: Dict[str, object], req_headers: Dict[str, str]) -> Dict[str, object]:
    nh = normalize_headers(req_headers)
    inm = nh.get("if-none-match", "")
    rh = normalize_headers(resp.get("headers", {}))
    etag = rh.get("etag", "")
    if inm and etag and etag_matches(inm, etag):
        return {"status": 304, "headers": dict(resp.get("headers", {})), "body": ""}
    return resp


def handle_request(
    cache: ResponseCache,
    method: str,
    path: str,
    req_headers: Dict[str, str],
    origin: Callable[[], Dict[str, object]],
    now: float = 0.0,
) -> Dict[str, object]:
    m = method.upper()
    if m in UNSAFE_METHODS:
        resp = origin()
        if 200 <= int(resp.get("status", 500)) < 400:
            cache.invalidate(path)
        return resp
    if m == "GET":
        cached, state = cache.get_with_state(path, req_headers, now)
        if cached is not None and state == "fresh":
            return _maybe_304(cached, req_headers)
        if cached is not None and state == "stale":
            # Serve stale immediately while refreshing cache from origin
            fresh = origin()
            cache.put(path, req_headers, fresh, now)
            return _maybe_304(cached, req_headers)
        resp = origin()
        cache.put(path, req_headers, resp, now)
        return _maybe_304(resp, req_headers)
    return origin()
""",
}

_REPO_HTTP_CACHE = {
    "id": "repo_http_cache",
    "base_files": _HTTP_BASE,
    "issues": [
        {
            "issue_num": 1,
            "prompt": (
                "Fix Vary canonicalization and Cache-Control: no-store handling in src/headers.py and src/cache.py "
                "so parse_vary() lowercases, deduplicates, and sorts header names (returning ['*'] when '*' appears), "
                "and ResponseCache.put() refuses to store responses with `no-store` or `Vary: *` (returning False)."
            ),
            "non_obvious_invariant": "no-store and Vary: * are never cached; Vary keys are lowercase sorted sets.",
            "public_test_path": "tests/test_issue1_public.py",
            "public_test": """import unittest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
from cache import ResponseCache
from headers import parse_vary

class TestIssue1Public(unittest.TestCase):
    def test_vary_and_no_store(self):
        self.assertEqual(parse_vary("Accept-Encoding, Origin, accept-encoding"), ["accept-encoding", "origin"])
        c = ResponseCache()
        self.assertFalse(c.put("/secret", {}, {"status": 200, "headers": {"Cache-Control": "no-store"}, "body": "x"}, 0))
        self.assertFalse(c.put("/dyn", {}, {"status": 200, "headers": {"Vary": "*"}, "body": "x"}, 0))
        self.assertIsNone(c.get("/secret", {}, 0))
""",
            "holdout_test": """import unittest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
from cache import ResponseCache
from headers import parse_vary

class TestIssue1Holdout(unittest.TestCase):
    def test_vary_case_insensitive_isolation(self):
        self.assertEqual(parse_vary("Accept, *"), ["*"])
        c = ResponseCache()
        self.assertTrue(c.put("/data", {"Accept-Encoding": "gzip"}, {"status": 200, "headers": {"Vary": "Accept-Encoding"}, "body": "gz"}, 0))
        self.assertTrue(c.put("/data", {"accept-encoding": "br"}, {"status": 200, "headers": {"Vary": "accept-encoding"}, "body": "br"}, 0))
        self.assertEqual(c.get("/data", {"ACCEPT-ENCODING": "gzip"}, 0)["body"], "gz")
        self.assertEqual(c.get("/data", {"Accept-Encoding": "br"}, 0)["body"], "br")
        self.assertFalse(c.put("/p", {}, {"status": 200, "headers": {"Cache-Control": "max-age=60, no-store"}, "body": "no"}, 0))
""",
            "reference_files": _HTTP_REF_1,
        },
        {
            "issue_num": 2,
            "prompt": (
                "Fix weak ETag conditional validation in src/etag.py and src/middleware.py so etag_matches() "
                "handles weak tags (W/\"abc\" matches \"abc\"), comma-separated lists, and '*', and handle_request() "
                "returns status 304 with empty body on matching If-None-Match without breaking Vary isolation."
            ),
            "non_obvious_invariant": "Weak ETags match strong equivalents on GET If-None-Match and return status 304 with empty body.",
            "public_test_path": "tests/test_issue2_public.py",
            "public_test": """import unittest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
from cache import ResponseCache
from etag import etag_matches
from middleware import handle_request

class TestIssue2Public(unittest.TestCase):
    def test_weak_etag_and_304(self):
        self.assertTrue(etag_matches('W/"v1"', '"v1"'))
        self.assertTrue(etag_matches('"x", W/"v1"', '"v1"'))
        c = ResponseCache()
        calls = []
        def origin():
            calls.append(1)
            return {"status": 200, "headers": {"ETag": '"v1"'}, "body": "hello"}
        r1 = handle_request(c, "GET", "/doc", {}, origin, now=0)
        self.assertEqual(r1["status"], 200)
        r2 = handle_request(c, "GET", "/doc", {"If-None-Match": 'W/"v1"'}, origin, now=1)
        self.assertEqual(r2["status"], 304)
        self.assertEqual(r2["body"], "")
        self.assertEqual(len(calls), 1)
""",
            "holdout_test": """import unittest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
from cache import ResponseCache
from etag import etag_matches
from middleware import handle_request

class TestIssue2Holdout(unittest.TestCase):
    def test_wildcard_and_vary_interaction(self):
        self.assertTrue(etag_matches("*", '"anything"'))
        self.assertFalse(etag_matches('"a"', '"b"'))
        c = ResponseCache()
        r1 = handle_request(
            c, "GET", "/i", {"Accept-Encoding": "gzip"},
            lambda: {"status": 200, "headers": {"Vary": "Accept-Encoding", "ETag": '"gz1"'}, "body": "G"},
            now=0,
        )
        self.assertEqual(r1["status"], 200)
        r2 = handle_request(
            c, "GET", "/i", {"Accept-Encoding": "gzip", "If-None-Match": 'W/"gz1"'},
            lambda: {"status": 500, "headers": {}, "body": "fail"},
            now=1,
        )
        self.assertEqual(r2["status"], 304)
""",
            "reference_files": _HTTP_REF_2,
        },
        {
            "issue_num": 3,
            "prompt": (
                "Fix unsafe-method invalidation and stale-while-revalidate in src/cache.py and src/middleware.py "
                "so successful POST/PUT/PATCH/DELETE responses invalidate cached variants for that path, and "
                "max-age + stale-while-revalidate serve the stale response while refreshing the cache (expired "
                "entries fetch synchronously), preserving 304 conditional handling."
            ),
            "non_obvious_invariant": "2xx/3xx unsafe methods invalidate all Vary variants for the path; SWR serves stale once while refreshing.",
            "public_test_path": "tests/test_issue3_public.py",
            "public_test": """import unittest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
from cache import ResponseCache
from middleware import handle_request

class TestIssue3Public(unittest.TestCase):
    def test_unsafe_invalidation_and_swr(self):
        c = ResponseCache()
        ver = [0]
        def origin():
            ver[0] += 1
            return {
                "status": 200,
                "headers": {"Cache-Control": "max-age=10, stale-while-revalidate=20", "ETag": f'"v{ver[0]}"'},
                "body": f"body-{ver[0]}",
            }
        self.assertEqual(handle_request(c, "GET", "/a", {}, origin, now=0)["body"], "body-1")
        # Stale window (now=15 in [10, 30)): serves stale body-1 while refreshing to body-2
        self.assertEqual(handle_request(c, "GET", "/a", {}, origin, now=15)["body"], "body-1")
        self.assertEqual(handle_request(c, "GET", "/a", {}, origin, now=16)["body"], "body-2")
        # POST invalidates cache
        handle_request(c, "POST", "/a", {}, lambda: {"status": 201, "headers": {}, "body": "ok"}, now=17)
        self.assertEqual(handle_request(c, "GET", "/a", {}, origin, now=18)["body"], "body-3")
""",
            "holdout_test": """import unittest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
from cache import ResponseCache
from middleware import handle_request

class TestIssue3Holdout(unittest.TestCase):
    def test_expired_sync_refresh_and_failed_post_preserves_cache(self):
        c = ResponseCache()
        n = [0]
        def origin():
            n[0] += 1
            return {"status": 200, "headers": {"Cache-Control": "max-age=5, stale-while-revalidate=5", "ETag": f'"e{n[0]}"'}, "body": f"v{n[0]}"}
        self.assertEqual(handle_request(c, "GET", "/x", {}, origin, now=0)["body"], "v1")
        # Failed 500 DELETE must NOT invalidate
        handle_request(c, "DELETE", "/x", {}, lambda: {"status": 500, "headers": {}, "body": "err"}, now=2)
        self.assertEqual(handle_request(c, "GET", "/x", {"If-None-Match": 'W/"e1"'}, origin, now=3)["status"], 304)
        # Past max-age + swr (now=12 >= 10) must synchronously return fresh v2
        self.assertEqual(handle_request(c, "GET", "/x", {}, origin, now=12)["body"], "v2")
""",
            "reference_files": _HTTP_REF_3,
        },
    ],
}

SCIENTIFIC_REPOS: List[Dict[str, object]] = [
    _REPO_LEDGER,
    _REPO_SCHEDULER,
    _REPO_QUERY,
    _REPO_HTTP_CACHE,
]


def materialize_scientific_suite(
    dest_dir: Path, repo_limit: Optional[int] = None
) -> List[Dict[str, object]]:
    """Materialize multi-file benchmark repos under `dest_dir/workspaces` with isolated `dest_dir/holdout`."""
    dest_dir = dest_dir.resolve()
    ws_root = dest_dir / "workspaces"
    holdout_root = dest_dir / "holdout"
    ws_root.mkdir(parents=True, exist_ok=True)
    holdout_root.mkdir(parents=True, exist_ok=True)

    selected = SCIENTIFIC_REPOS[:repo_limit] if repo_limit is not None else SCIENTIFIC_REPOS
    materialized: List[Dict[str, object]] = []

    for repo in selected:
        rid = str(repo["id"])
        ws = ws_root / rid
        if ws.exists():
            shutil.rmtree(ws)
        ws.mkdir(parents=True)
        for rel_path, content in dict(repo["base_files"]).items():
            target = ws / rel_path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(str(content), encoding="utf-8")

        h_dir = holdout_root / rid
        h_dir.mkdir(parents=True, exist_ok=True)
        issues_meta: List[Dict[str, object]] = []
        for iss in list(repo["issues"]):
            inum = int(iss["issue_num"])
            h_file = h_dir / f"test_holdout_{inum}.py"
            h_file.write_text(str(iss["holdout_test"]), encoding="utf-8")
            issues_meta.append(
                {
                    "issue_num": inum,
                    "task_id": f"{rid}/issue_{inum}",
                    "prompt": str(iss["prompt"]),
                    "non_obvious_invariant": str(iss["non_obvious_invariant"]),
                    "public_test_path": str(iss["public_test_path"]),
                    "public_test": str(iss["public_test"]),
                    "holdout_test": str(h_file),
                    "reference_files": dict(iss["reference_files"]),
                }
            )
        materialized.append(
            {
                "id": rid,
                "workspace": str(ws),
                "base_files": dict(repo["base_files"]),
                "issues": issues_meta,
            }
        )
    return materialized


def stage_issue_in_workspace(
    workspace: Path,
    repo_meta: Dict[str, object],
    issue_num: int,
    *,
    reset_source_to_prev_ref: bool = False,
) -> Dict[str, object]:
    """Stage issue `issue_num`'s public test (and optionally reset source files to prior gold fix)."""
    workspace = Path(workspace).resolve()
    issues = list(repo_meta["issues"])
    target_issue = next(i for i in issues if int(i["issue_num"]) == int(issue_num))

    if reset_source_to_prev_ref and issue_num > 1:
        # Restore ALL base files (including noise tests & untouched modules), then layer
        # prior gold reference files and uncorrupted prior public tests 1..issue_num-1.
        for rel_path, content in dict(repo_meta.get("base_files", {})).items():
            fpath = workspace / rel_path
            fpath.parent.mkdir(parents=True, exist_ok=True)
            fpath.write_text(str(content), encoding="utf-8")
        prev_issue = next(i for i in issues if int(i["issue_num"]) == int(issue_num) - 1)
        for rel_path, content in dict(prev_issue["reference_files"]).items():
            fpath = workspace / rel_path
            fpath.parent.mkdir(parents=True, exist_ok=True)
            fpath.write_text(str(content), encoding="utf-8")
        for earlier in issues:
            if int(earlier["issue_num"]) < int(issue_num):
                epath = workspace / str(earlier["public_test_path"])
                epath.parent.mkdir(parents=True, exist_ok=True)
                epath.write_text(str(earlier["public_test"]), encoding="utf-8")

    pub_path = workspace / str(target_issue["public_test_path"])
    pub_path.parent.mkdir(parents=True, exist_ok=True)
    pub_path.write_text(str(target_issue["public_test"]), encoding="utf-8")
    return target_issue
