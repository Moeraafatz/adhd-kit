#!/usr/bin/env python3
"""Append-only itemized memory store with bi-temporal supersession, anchor staleness, and BM25 recall.

Stores all memory events in `.adhd/memory.jsonl` (strictly append-only; updates and
supersessions append delta records without rewriting history). Stdlib-only (Python 3.9+).
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

VALID_KINDS = (
    "goal",
    "constraint",
    "decision",
    "fact",
    "deadend",
    "lesson",
    "open_question",
)
VALID_STATUSES = ("active", "superseded", "stale")
VALID_CONFIDENCES = ("verified", "inferred", "unknown")

KIND_PREFIX = {
    "goal": "G",
    "constraint": "C",
    "decision": "D",
    "fact": "F",
    "deadend": "X",
    "lesson": "L",
    "open_question": "Q",
}

TOKEN_RE = re.compile(r"\w+")
VOWEL_RE = re.compile(r"[aeiouy]")
# One spelling for letters Arabic writers use interchangeably, and for both sets of its digits.
ARABIC_SPELLING = {
    0x0640: None,  # tatweel, a stretched line inside a word
    0x0671: "\u0627",  # alef wasla -> alef
    0x0649: "\u064a",  # alef maqsura -> yeh
    0x0629: "\u0647",  # teh marbuta -> heh
    **{0x0660 + d: str(d) for d in range(10)},
    **{0x06F0 + d: str(d) for d in range(10)},
}
_AL = "\u0627\u0644"  # the article "al-", alone or after waw, beh, kaf, feh; or as "lil-"
ARABIC_PREFIXES = ("\u0648" + _AL, "\u0628" + _AL, "\u0643" + _AL, "\u0641" + _AL, _AL, "\u0644\u0644")
ARABIC_SUFFIXES = ("\u0627\u062a", "\u064a\u0646", "\u0648\u0646", "\u0647\u0627", "\u0647")  # at, in, un, ha, h
URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
LOCAL_PATH_RE = re.compile(r"(?:^|\s)[A-Za-z0-9_./-]+\.[A-Za-z0-9]{1,8}(?::\d+)?")


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def find_adhd_root(start: Path) -> Optional[Path]:
    """Walk up from `start` looking for a `.adhd` directory; return workspace root or None."""
    cur = start.resolve()
    if cur.is_file():
        cur = cur.parent
    for candidate in (cur, *cur.parents):
        if (candidate / ".adhd").is_dir():
            return candidate
    return None


def _hash_slice(root: Path, rel_path: str, lines_spec: Optional[str] = None) -> Optional[str]:
    target = root / rel_path
    if not target.is_file():
        return None
    raw = target.read_text(encoding="utf-8", errors="replace")
    if lines_spec:
        all_lines = raw.splitlines()
        if "-" in lines_spec:
            start_s, end_s = lines_spec.split("-", 1)
            start_i = max(1, int(start_s))
            end_i = min(len(all_lines), int(end_s))
        else:
            start_i = max(1, int(lines_spec))
            end_i = min(len(all_lines), start_i)
        snippet = "\n".join(all_lines[start_i - 1 : end_i])
    else:
        snippet = raw
    return hashlib.sha256(snippet.encode("utf-8")).hexdigest()[:16]


def make_anchor(root: Path, rel_path: str, lines: Optional[str] = None) -> Dict[str, str]:
    """Build a verifiable file anchor dict with a 16-char SHA-256 digest."""
    norm_rel = rel_path.replace("\\", "/")
    sha = _hash_slice(root, norm_rel, lines)
    if sha is None:
        raise FileNotFoundError(f"Anchor target not found: {root / norm_rel}")
    anchor: Dict[str, str] = {"path": norm_rel, "sha": sha}
    if lines:
        anchor["lines"] = lines
    return anchor


def parse_anchor_spec(root: Path, spec: str) -> Dict[str, str]:
    """Parse `path/to/file.py:10-42` or `path/to/file.py` into a hashed anchor dict."""
    if ":" in spec:
        rel_path, lines = spec.rsplit(":", 1)
        return make_anchor(root, rel_path, lines)
    return make_anchor(root, spec, None)


def _memory_path(adhd_dir: Path) -> Path:
    return adhd_dir / "memory.jsonl"


def _append_raw_record(adhd_dir: Path, record: Dict[str, object]) -> None:
    adhd_dir.mkdir(parents=True, exist_ok=True)
    mem_path = _memory_path(adhd_dir)
    with mem_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


def _read_jsonl_records(jsonl_path: Path) -> Tuple[List[Dict[str, object]], List[str]]:
    records: List[Dict[str, object]] = []
    warnings: List[str] = []
    if not jsonl_path.exists():
        return records, warnings
    raw_lines = jsonl_path.read_text(encoding="utf-8", errors="replace").splitlines()
    for lineno, line in enumerate(raw_lines, 1):
        stripped = line.strip()
        if not stripped:
            continue
        try:
            obj = json.loads(stripped)
        except json.JSONDecodeError as exc:
            warnings.append(f"{jsonl_path.name}:{lineno}: skipped malformed JSONL line ({exc.msg})")
            continue
        if not isinstance(obj, dict):
            warnings.append(f"{jsonl_path.name}:{lineno}: skipped non-object JSONL line")
            continue
        records.append(obj)
    return records, warnings


def _next_id(adhd_dir: Path, kind: str) -> str:
    prefix = KIND_PREFIX.get(kind, "M")
    records, _ = _read_jsonl_records(_memory_path(adhd_dir))
    max_num = 0
    pat = re.compile(rf"^{re.escape(prefix)}(\d+)$")
    for rec in records:
        rid = str(rec.get("id", ""))
        m = pat.match(rid)
        if m:
            max_num = max(max_num, int(m.group(1)))
    return f"{prefix}{max_num + 1}"


def init_workspace(
    root: Path,
    goal: str,
    constraints: Sequence[str] = (),
    non_goals: Sequence[str] = (),
) -> Path:
    """Initialize `.adhd/` workspace with goal, constraints, and non-goals."""
    root = root.resolve()
    adhd_dir = root / ".adhd"
    adhd_dir.mkdir(parents=True, exist_ok=True)
    (adhd_dir / "logs").mkdir(exist_ok=True)
    (adhd_dir / "index").mkdir(exist_ok=True)

    append_item(
        adhd_dir,
        "goal",
        goal.strip(),
        pinned=True,
        confidence="verified",
        source="owner",
        tags=["goal"],
    )
    for c in constraints:
        if c.strip():
            append_item(
                adhd_dir,
                "constraint",
                c.strip(),
                pinned=True,
                confidence="verified",
                source="owner",
                tags=["constraint"],
            )
    for ng in non_goals:
        if ng.strip():
            append_item(
                adhd_dir,
                "constraint",
                f"Non-goal: {ng.strip()}",
                pinned=True,
                confidence="verified",
                source="owner",
                tags=["non-goal"],
            )

    contract_path = adhd_dir / "contract.json"
    if not contract_path.exists():
        contract_path.write_text(json.dumps({"items": []}, indent=2) + "\n", encoding="utf-8")

    rules_path = adhd_dir / "rules.json"
    if not rules_path.exists():
        rules_path.write_text(json.dumps({"rules": []}, indent=2) + "\n", encoding="utf-8")

    # Establish a check baseline at init so the Stop hook does not block a
    # read-only session before any files have been edited.
    try:
        import contract  # local import avoids module-level coupling/cycles

        fp = contract.compute_workspace_fingerprint(root)
        (adhd_dir / ".last_check.json").write_text(
            json.dumps({"timestamp": utc_now(), "fingerprint": fp, "ok": True}, indent=2) + "\n",
            encoding="utf-8",
        )
    except Exception:
        pass

    return adhd_dir


def append_item(
    adhd_dir: Path,
    kind: str,
    text: str,
    *,
    item_id: Optional[str] = None,
    why: str = "",
    anchors: Optional[List[Dict[str, str]]] = None,
    supersedes: Optional[str] = None,
    pinned: bool = False,
    confidence: str = "inferred",
    source: str = "",
    tags: Optional[List[str]] = None,
    t_valid: Optional[str] = None,
) -> Dict[str, object]:
    """Append a new memory item to `.adhd/memory.jsonl` (and delta-supersede if requested)."""
    if kind not in VALID_KINDS:
        raise ValueError(f"Invalid kind {kind!r}; expected one of {VALID_KINDS}")
    if confidence not in VALID_CONFIDENCES:
        raise ValueError(f"Invalid confidence {confidence!r}; expected one of {VALID_CONFIDENCES}")
    if confidence == "verified" and not source.strip():
        raise ValueError("confidence='verified' requires a non-empty source or verifier evidence.")

    now = utc_now()
    rid = item_id.strip() if item_id and item_id.strip() else _next_id(adhd_dir, kind)
    record: Dict[str, object] = {
        "op": "add",
        "id": rid,
        "kind": kind,
        "text": text.strip(),
        "why": why.strip(),
        "anchors": list(anchors) if anchors else [],
        "status": "active",
        "supersedes": supersedes,
        "superseded_by": None,
        "pinned": bool(pinned or kind in {"goal", "constraint"}),
        "confidence": confidence,
        "source": source.strip(),
        "tags": sorted({t.strip() for t in (tags or []) if t.strip()}),
        "t_valid": t_valid or now,
        "t_recorded": now,
    }
    _append_raw_record(adhd_dir, record)

    if supersedes:
        supersede_item(adhd_dir, supersedes, rid)

    return record


def supersede_item(adhd_dir: Path, old_id: str, by_id: str) -> Dict[str, object]:
    """Append a delta record marking `old_id` superseded by `by_id` without rewriting history."""
    delta: Dict[str, object] = {
        "op": "status",
        "id": old_id,
        "status": "superseded",
        "superseded_by": by_id,
        "t_recorded": utc_now(),
    }
    _append_raw_record(adhd_dir, delta)
    return delta


def load_effective_items(
    adhd_dir: Path, include_inactive: bool = False
) -> Tuple[List[Dict[str, object]], List[str]]:
    """Fold append-only JSONL records into current effective items plus any recovery warnings."""
    records, warnings = _read_jsonl_records(_memory_path(adhd_dir))
    by_id: Dict[str, Dict[str, object]] = {}
    order: List[str] = []

    for rec in records:
        rid = str(rec.get("id", "")).strip()
        if not rid:
            continue
        op = str(rec.get("op", "add"))
        if op == "add" or rid not in by_id:
            item = dict(rec)
            item.pop("op", None)
            item.setdefault("status", "active")
            item.setdefault("superseded_by", None)
            item.setdefault("supersedes", None)
            item.setdefault("anchors", [])
            item.setdefault("tags", [])
            item.setdefault("why", "")
            item.setdefault("source", "")
            item.setdefault("pinned", False)
            item.setdefault("confidence", "inferred")
            if rid not in by_id:
                order.append(rid)
            by_id[rid] = item
        else:
            existing = by_id[rid]
            if "status" in rec:
                existing["status"] = rec["status"]
            if "superseded_by" in rec:
                existing["superseded_by"] = rec["superseded_by"]
            if "pinned" in rec:
                existing["pinned"] = bool(rec["pinned"])
            if "t_recorded" in rec:
                existing["t_updated"] = rec["t_recorded"]

    items = [by_id[rid] for rid in order]
    if not include_inactive:
        items = [i for i in items if i.get("status") == "active"]
    return items, warnings


def check_staleness(root: Path, adhd_dir: Path) -> List[str]:
    """Re-hash all active anchored items; append `status='stale'` deltas for changed files."""
    active_items, _ = load_effective_items(adhd_dir, include_inactive=False)
    newly_stale: List[str] = []
    for item in active_items:
        anchors = item.get("anchors") or []
        if not isinstance(anchors, list) or not anchors:
            continue
        is_changed = False
        for anc in anchors:
            if not isinstance(anc, dict):
                continue
            rel_path = str(anc.get("path", ""))
            expected_sha = str(anc.get("sha", ""))
            lines_spec = anc.get("lines")
            current_sha = _hash_slice(
                root, rel_path, str(lines_spec) if lines_spec is not None else None
            )
            if current_sha != expected_sha:
                is_changed = True
                break
        if is_changed:
            rid = str(item["id"])
            _append_raw_record(
                adhd_dir,
                {
                    "op": "status",
                    "id": rid,
                    "status": "stale",
                    "t_recorded": utc_now(),
                },
            )
            newly_stale.append(rid)
    return newly_stale


def _stem_english(word: str) -> str:
    """Drop the common endings, so `refund` finds `Refunds` and `caching` finds `caches`."""
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us")):
        word = word[:-1]
    for ending in ("ing", "ed"):
        base = word[: -len(ending)]
        if word.endswith(ending) and not word.endswith("eed") and len(base) >= 3 and VOWEL_RE.search(base):
            word = base
            if word[-1] == word[-2] and word[-1] not in "lsz":
                word = word[:-1]
            break
    if len(word) > 3 and word.endswith("e"):
        word = word[:-1]
    if len(word) > 3 and word.endswith("y") and word[-2] not in "aeiou":
        word = word[:-1] + "i"
    return word


def _stem_arabic(word: str) -> str:
    for prefix in ARABIC_PREFIXES:
        if word.startswith(prefix) and len(word) - len(prefix) >= 3:
            word = word[len(prefix) :]
            break
    for suffix in ARABIC_SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    return word


def _stem(word: str) -> str:
    if "_" in word or any(ch.isdigit() for ch in word):
        return word  # An identifier such as `mtime_ns` or `D7` only matches itself.
    if word.isascii():
        return _stem_english(word)
    if "\u0600" <= word[0] <= "\u06ff":
        return _stem_arabic(word)
    return word


def _tokenize(text: str) -> List[str]:
    """Split into words of any language, without case, accents, vowel marks or common endings."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    plain = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return [_stem(word) for word in TOKEN_RE.findall(plain.translate(ARABIC_SPELLING))]


def bm25_rank(
    docs: Sequence[Tuple[str, Dict[str, object]]],
    query: str,
    limit: int = 8,
    k1: float = 1.5,
    b: float = 0.75,
) -> List[Dict[str, object]]:
    """Pure-stdlib BM25 ranking over `(searchable_text, item_dict)` pairs."""
    q_terms = _tokenize(query)
    if not q_terms or not docs:
        return []

    tokenized_docs = [_tokenize(text) for text, _ in docs]
    n_docs = len(tokenized_docs)
    avgdl = sum(len(t) for t in tokenized_docs) / max(1, n_docs)

    df: Counter = Counter()
    for tokens in tokenized_docs:
        for term in set(tokens):
            df[term] += 1

    scored: List[Tuple[float, str, Dict[str, object]]] = []
    for (_, item), tokens in zip(docs, tokenized_docs):
        tf = Counter(tokens)
        dl = len(tokens)
        score = 0.0
        for term in q_terms:
            freq = tf.get(term, 0)
            if freq <= 0:
                continue
            n_q = df.get(term, 0)
            idf = math.log(((n_docs - n_q + 0.5) / (n_q + 0.5)) + 1.0)
            denom = freq + k1 * (1.0 - b + b * (dl / max(1e-9, avgdl)))
            score += idf * ((freq * (k1 + 1.0)) / denom)
        if score > 0.0:
            scored.append((score, str(item.get("id", "")), item))

    scored.sort(key=lambda row: (-row[0], row[1]))
    results: List[Dict[str, object]] = []
    for score, _, item in scored[:limit]:
        enriched = dict(item)
        enriched["_score"] = round(score, 4)
        results.append(enriched)
    return results


def _with_tags(items: List[Dict[str, object]], tags: Optional[Sequence[str]]) -> List[Dict[str, object]]:
    if not tags:
        return items
    wanted = {t.lower().strip() for t in tags if t.strip()}
    return [i for i in items if wanted.intersection({str(t).lower() for t in (i.get("tags") or [])})]


def items_without_match(
    adhd_dir: Path,
    hits: Sequence[Dict[str, object]],
    limit: int,
    tags: Optional[Sequence[str]] = None,
) -> List[Dict[str, object]]:
    """Newest active items that share no word with the query.

    Keyword search cannot know that "session timeout" means "login tokens expire". The reader
    can, so the room left under the limit goes to these.
    """
    items, _ = load_effective_items(adhd_dir, include_inactive=False)
    seen = {h.get("id") for h in hits}
    rest = [i for i in _with_tags(items, tags) if i.get("id") not in seen]
    return rest[::-1][: max(0, limit - len(hits))]


def recall_bm25(
    adhd_dir: Path,
    query: str,
    limit: int = 8,
    tags: Optional[Sequence[str]] = None,
    extra_jsonl: Optional[Path] = None,
) -> List[Dict[str, object]]:
    """Rank active memory items (plus optional global JSONL) via BM25."""
    items, _ = load_effective_items(adhd_dir, include_inactive=False)
    if extra_jsonl and extra_jsonl.exists():
        extra_recs, _ = _read_jsonl_records(extra_jsonl)
        for rec in extra_recs:
            if rec.get("status", "active") == "active":
                items.append(rec)

    items = _with_tags(items, tags)

    docs: List[Tuple[str, Dict[str, object]]] = []
    for item in items:
        searchable = " ".join(
            [
                str(item.get("id", "")),
                str(item.get("kind", "")),
                str(item.get("text", "")),
                str(item.get("why", "")),
                " ".join(str(t) for t in (item.get("tags") or [])),
            ]
        )
        docs.append((searchable, item))
    return bm25_rank(docs, query, limit=limit)


def format_recall_output(
    hits: Sequence[Dict[str, object]],
    total_candidates: int,
    fmt: str = "concise",
    limit: int = 8,
    others: Sequence[Dict[str, object]] = (),
) -> str:
    if not hits and not others:
        return "No matching active memory items.\n"
    lines: List[str] = []
    for position, item in enumerate([*hits, *others]):
        if position == len(hits):
            lines.append("No keyword match, but still active (newest first):")
        rid = item.get("id", "?")
        kind = item.get("kind", "fact")
        text = item.get("text", "")
        conf = item.get("confidence", "inferred")
        if fmt == "detailed":
            lines.append(json.dumps(item, ensure_ascii=False, sort_keys=True))
        else:
            why = str(item.get("why", "")).strip()
            suffix = f" ({why})" if why else ""
            lines.append(f"[{rid}] ({kind}, {conf}) {text}{suffix}")
    if total_candidates > limit:
        lines.append(
            f"... narrowed to {len(hits) + len(others)} of {total_candidates} active items; "
            "refine with --tag <tag>, --limit N, or --format detailed."
        )
    return "\n".join(lines) + "\n"


def validate_research_table(path: Path, strict: bool = False) -> Dict[str, object]:
    """Validate a markdown research evidence table enforcing T1/T2/T3 citation rules."""
    if not path.exists():
        return {"ok": False, "errors": [f"File not found: {path}"], "warnings": [], "claims_total": 0, "verified_t1_t2": 0}
    text = path.read_text(encoding="utf-8", errors="replace")
    rows: List[Dict[str, str]] = []
    headers: Optional[List[str]] = None
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not (line.startswith("|") and line.endswith("|")):
            if headers is not None and rows:
                break
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if headers is None:
            lowered = [c.lower() for c in cells]
            if any("claim" in c for c in lowered) and any("tier" in c for c in lowered):
                headers = lowered
            continue
        if all(re.match(r"^:?-{2,}:?$", c) for c in cells if c):
            continue
        if len(cells) < 5:
            continue
        rows.append(
            {
                "claim": cells[0],
                "tier": cells[1].upper(),
                "source": cells[2],
                "date": cells[3],
                "status": cells[4],
            }
        )

    errors: List[str] = []
    warnings: List[str] = []
    verified_t1_t2 = 0
    if not rows:
        errors.append("No research table rows found (expected Claim | Tier | Source | Version/Date | Status).")
    for idx, row in enumerate(rows, 1):
        tier = row["tier"]
        status = row["status"].lower()
        source = row["source"]
        if tier not in {"T1", "T2", "T3"}:
            errors.append(f"Row {idx}: invalid tier {tier!r} (expected T1, T2, or T3).")
        if "verified" in status:
            if tier == "T3":
                errors.append(f"Row {idx}: T3 source cannot be marked Verified ({row['claim']!r}).")
            elif not (URL_RE.search(source) or LOCAL_PATH_RE.search(source)):
                errors.append(f"Row {idx}: Verified claim missing concrete URL or file path.")
            else:
                verified_t1_t2 += 1
        if strict and "unverified" in status:
            errors.append(f"Row {idx}: unverified claim blocked by --strict ({row['claim']!r}).")
        elif "unverified" in status:
            warnings.append(f"Row {idx}: claim still unverified ({row['claim']!r}).")

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "claims_total": len(rows),
        "verified_t1_t2": verified_t1_t2,
    }


def migrate_from_occam(root: Path, *, force: bool = False) -> Dict[str, int]:
    """Migrate legacy `.occam/state.json` into `.adhd/`, preserving existing data and staying idempotent."""
    root = root.resolve()
    occam_state = root / ".occam" / "state.json"
    if not occam_state.exists():
        raise FileNotFoundError(f"Legacy state not found: {occam_state}")

    raw_state = occam_state.read_text(encoding="utf-8")
    state_digest = hashlib.sha256(raw_state.encode("utf-8")).hexdigest()
    data = json.loads(raw_state)
    goal = str(data.get("goal", "")).strip() or "Migrated from occam-kit"
    constraints = [str(c) for c in data.get("constraints", [])]
    non_goals = [str(ng) for ng in data.get("non_goals", [])]

    adhd_dir = root / ".adhd"
    marker = adhd_dir / ".occam_migrated.json"
    if not force and marker.exists():
        try:
            prev = json.loads(marker.read_text(encoding="utf-8"))
            if isinstance(prev, dict) and prev.get("sha256") == state_digest:
                return {"memory_items": 0, "contract_items": 0}
        except json.JSONDecodeError:
            pass

    mem_path = _memory_path(adhd_dir)
    memory_count = 0
    if not mem_path.exists():
        init_workspace(root, goal=goal, constraints=constraints, non_goals=non_goals)
        memory_count += 1 + len([c for c in constraints if c.strip()]) + len(
            [n for n in non_goals if n.strip()]
        )
    else:
        (adhd_dir / "logs").mkdir(exist_ok=True)
        (adhd_dir / "index").mkdir(exist_ok=True)
        existing_items, _ = load_effective_items(adhd_dir, include_inactive=True)
        active_items = [i for i in existing_items if i.get("status") == "active"]
        seen_pairs = {
            (str(i.get("kind", "")), str(i.get("text", ""))) for i in active_items
        }
        has_goal = any(i.get("kind") == "goal" for i in active_items)
        if not has_goal and goal:
            append_item(
                adhd_dir,
                "goal",
                goal,
                pinned=True,
                confidence="verified",
                source="owner",
                tags=["goal"],
            )
            seen_pairs.add(("goal", goal))
            memory_count += 1
        for c in constraints:
            text = c.strip()
            if text and ("constraint", text) not in seen_pairs:
                append_item(
                    adhd_dir,
                    "constraint",
                    text,
                    pinned=True,
                    confidence="verified",
                    source="owner",
                    tags=["constraint"],
                )
                seen_pairs.add(("constraint", text))
                memory_count += 1
        for ng in non_goals:
            text = ng.strip()
            full = f"Non-goal: {text}"
            if text and ("constraint", full) not in seen_pairs:
                append_item(
                    adhd_dir,
                    "constraint",
                    full,
                    pinned=True,
                    confidence="verified",
                    source="owner",
                    tags=["non-goal"],
                )
                seen_pairs.add(("constraint", full))
                memory_count += 1

    existing_items, _ = load_effective_items(adhd_dir, include_inactive=True)
    seen_pairs = {(str(i.get("kind", "")), str(i.get("text", ""))) for i in existing_items}
    seen_ids = {str(i.get("id", "")) for i in existing_items}

    for dec in data.get("decisions", []):
        if not isinstance(dec, dict):
            continue
        text = str(dec.get("decision", ""))
        dec_id = str(dec.get("id", "")).strip()
        if (dec_id and dec_id in seen_ids) or ("decision", text) in seen_pairs:
            continue
        source = str(dec.get("source", "")).strip()
        conf = "verified" if source else "inferred"
        item = append_item(
            adhd_dir,
            "decision",
            text,
            item_id=dec_id or None,
            why=str(dec.get("reason", "")),
            confidence=conf,
            source=source,
            tags=["migrated"],
        )
        seen_pairs.add(("decision", text))
        seen_ids.add(str(item.get("id", "")))
        memory_count += 1

    for de in data.get("dead_ends", []):
        if not isinstance(de, dict):
            continue
        text = str(de.get("tried", ""))
        if ("deadend", text) in seen_pairs:
            continue
        item = append_item(
            adhd_dir,
            "deadend",
            text,
            why=str(de.get("why", "")),
            confidence="inferred",
            tags=["migrated", "deadend"],
        )
        seen_pairs.add(("deadend", text))
        seen_ids.add(str(item.get("id", "")))
        memory_count += 1

    # Preserve existing contract items; append only steps not already described.
    import contract as _contract  # local import avoids module-level coupling/cycles

    existing_contract = _contract.load_contract(adhd_dir)
    existing_descs = {str(i.get("desc", "")) for i in existing_contract}
    contract_count = 0
    for step in data.get("steps", []):
        if not isinstance(step, dict):
            continue
        desc = str(step.get("title", "")).strip()
        if not desc or desc in existing_descs:
            continue
        tier = str(step.get("tier", "T2")).upper()
        effort = "high" if tier == "T3" else "low"
        _contract.add_contract_item(adhd_dir, desc, verify=[], effort=effort)
        existing_descs.add(desc)
        contract_count += 1

    marker.write_text(
        json.dumps({"sha256": state_digest, "migrated_at": utc_now()}, indent=2) + "\n",
        encoding="utf-8",
    )
    return {"memory_items": memory_count, "contract_items": contract_count}
