#!/usr/bin/env python3
"""Learning loop: dead ends, cross-project lessons, reusable recipes, and promoted check rules.

Persists project lessons/deadends in `.adhd/memory.jsonl`, promoted lint guards in
`.adhd/rules.json`, and shared library artifacts under `~/.adhd/library/`.
Stdlib-only (Python 3.9+).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import memory_store  # noqa: E402

SAFE_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")


def default_global_dir() -> Path:
    return Path.home() / ".adhd"


def _library_dir(global_dir: Optional[Path] = None) -> Path:
    base = global_dir if global_dir is not None else default_global_dir()
    return base / "library"


def record_deadend(
    adhd_dir: Path,
    tried: str,
    why: str,
    tags: Optional[List[str]] = None,
) -> Dict[str, object]:
    """Record a failed attempt as a `deadend` memory item so it is never retried."""
    merged_tags = list(tags or [])
    if "deadend" not in merged_tags:
        merged_tags.append("deadend")
    return memory_store.append_item(
        adhd_dir,
        "deadend",
        tried,
        why=why,
        confidence="inferred",
        tags=merged_tags,
    )


def record_lesson(
    adhd_dir: Path,
    text: str,
    why: str = "",
    tags: Optional[List[str]] = None,
    share_global: bool = False,
    global_dir: Optional[Path] = None,
) -> Dict[str, object]:
    """Record a distilled lesson in project memory and optionally `~/.adhd/library/lessons.jsonl`."""
    merged_tags = list(tags or [])
    if "lesson" not in merged_tags:
        merged_tags.append("lesson")
    item = memory_store.append_item(
        adhd_dir,
        "lesson",
        text,
        why=why,
        confidence="inferred",
        tags=merged_tags,
    )
    if share_global:
        lib = _library_dir(global_dir)
        lib.mkdir(parents=True, exist_ok=True)
        lessons_file = lib / "lessons.jsonl"
        with lessons_file.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(item, ensure_ascii=False, sort_keys=True) + "\n")
    return item


def save_recipe(
    name: str,
    steps_markdown: str,
    tags: Optional[List[str]] = None,
    global_dir: Optional[Path] = None,
) -> Path:
    """Save a reusable workflow recipe under `~/.adhd/library/recipes/<name>.md`."""
    slug = re.sub(r"[^a-z0-9_-]+", "-", name.strip().lower()).strip("-")
    if not slug or not SAFE_NAME_RE.match(slug):
        raise ValueError(f"Invalid recipe name: {name!r}")
    recipes_dir = _library_dir(global_dir) / "recipes"
    recipes_dir.mkdir(parents=True, exist_ok=True)
    tag_line = ", ".join(sorted({t.strip() for t in (tags or []) if t.strip()}))
    content = f"---\nname: {slug}\ntags: [{tag_line}]\n---\n\n{steps_markdown.strip()}\n"
    dest = recipes_dir / f"{slug}.md"
    dest.write_text(content, encoding="utf-8")
    return dest


def list_recipes(global_dir: Optional[Path] = None) -> List[Dict[str, object]]:
    """Return metadata for all saved recipes in `~/.adhd/library/recipes/`."""
    recipes_dir = _library_dir(global_dir) / "recipes"
    if not recipes_dir.exists():
        return []
    out: List[Dict[str, object]] = []
    for fpath in sorted(recipes_dir.glob("*.md")):
        raw = fpath.read_text(encoding="utf-8", errors="replace")
        tags: List[str] = []
        m = re.search(r"^tags:\s*\[([^\]]*)\]", raw, re.MULTILINE)
        if m:
            tags = [t.strip().strip('"').strip("'") for t in m.group(1).split(",") if t.strip()]
        body = re.sub(r"^---.*?---\s*", "", raw, count=1, flags=re.DOTALL).strip()
        first_line = body.splitlines()[0] if body else fpath.stem
        out.append(
            {
                "name": fpath.stem,
                "path": str(fpath),
                "tags": tags,
                "summary": first_line[:120],
                "body": body,
            }
        )
    return out


def match_library(
    query: str,
    adhd_dir: Path,
    global_dir: Optional[Path] = None,
    limit: int = 3,
) -> List[Dict[str, str]]:
    """Return top-k relevant lessons and recipes (BM25 over text + tags)."""
    if not query.strip():
        return []
    docs: List[Tuple[str, Dict[str, object]]] = []

    active_items, _ = memory_store.load_effective_items(adhd_dir, include_inactive=False)
    seen_texts = set()
    for item in active_items:
        if item.get("kind") in {"lesson", "deadend"}:
            txt = str(item.get("text", ""))
            seen_texts.add(txt)
            searchable = f"{item.get('id', '')} {txt} {item.get('why', '')} {' '.join(item.get('tags') or [])}"
            docs.append(
                (
                    searchable,
                    {
                        "id": str(item.get("id", "L?")),
                        "kind": str(item.get("kind", "lesson")),
                        "text": txt,
                    },
                )
            )

    global_lessons = _library_dir(global_dir) / "lessons.jsonl"
    if global_lessons.exists():
        for line in global_lessons.read_text(encoding="utf-8", errors="replace").splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            try:
                rec = json.loads(stripped)
            except json.JSONDecodeError:
                continue
            if not isinstance(rec, dict):
                continue
            txt = str(rec.get("text", ""))
            if txt in seen_texts:
                continue
            seen_texts.add(txt)
            searchable = f"{rec.get('id', '')} {txt} {rec.get('why', '')} {' '.join(rec.get('tags') or [])}"
            docs.append(
                (
                    searchable,
                    {
                        "id": f"global:{rec.get('id', 'L?')}",
                        "kind": "lesson",
                        "text": txt,
                    },
                )
            )

    for rec in list_recipes(global_dir=global_dir):
        searchable = f"{rec['name']} {' '.join(rec.get('tags') or [])} {rec.get('body', '')}"
        docs.append(
            (
                searchable,
                {
                    "id": f"recipe:{rec['name']}",
                    "kind": "recipe",
                    "text": f"{rec['name']} — {rec['summary']}",
                },
            )
        )

    ranked = memory_store.bm25_rank(docs, query, limit=limit)
    return [
        {
            "id": str(r.get("id", "")),
            "kind": str(r.get("kind", "")),
            "text": str(r.get("text", "")),
        }
        for r in ranked
    ]


def promote_rule(
    adhd_dir: Path,
    lesson_id: str,
    pattern: str,
    glob_pat: str,
    message: str,
) -> Dict[str, object]:
    """Promote a lesson into a deterministic regex/glob rule enforced by `adhd check`."""
    re.compile(pattern)  # validate regex upfront
    rules_path = adhd_dir / "rules.json"
    if rules_path.exists():
        try:
            data = json.loads(rules_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            data = {"rules": []}
    else:
        data = {"rules": []}
    rules = list(data.get("rules", [])) if isinstance(data, dict) else []
    rule_id = f"R{len(rules) + 1}"
    rule: Dict[str, object] = {
        "id": rule_id,
        "lesson_id": lesson_id.strip(),
        "pattern": pattern,
        "glob": glob_pat,
        "message": message.strip(),
    }
    rules.append(rule)
    adhd_dir.mkdir(parents=True, exist_ok=True)
    rules_path.write_text(json.dumps({"rules": rules}, indent=2) + "\n", encoding="utf-8")
    return rule
