#!/usr/bin/env python3
"""Task-seeded ranked repository map with incremental cache and Personalized PageRank.

Extracts symbol definitions and identifier references across Python (AST), JS/TS,
Swift, Go, Rust, Java/Kotlin, C/C++, Shell, and Markdown; caches parsed entries by
`(mtime_ns, size)` under `.adhd/index/repo_index.json`; builds a weighted file
dependency graph; runs pure-stdlib Personalized PageRank seeded by `--focus` and
dirty workspace files; and packs highest-ranked file skeletons into `--budget`.

Stdlib-only (Python 3.9+).
"""

from __future__ import annotations

import ast
import fnmatch
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Set, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import contract  # noqa: E402
from token_budget import estimate_tokens  # noqa: E402

IGNORE_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".adhd",
    ".occam",
    ".superpowers",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    "node_modules",
    "dist",
    "build",
    ".build",
    ".next",
    ".nuxt",
    ".cache",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "target",
    "DerivedData",
    "Pods",
    "coverage",
    ".idea",
    ".vscode",
    "vendor",
}

IGNORE_FILE_GLOBS = {
    "*.lock",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "Cargo.lock",
    "poetry.lock",
    "*.min.js",
    "*.min.css",
    "*.map",
    "*.pyc",
    "*.pyo",
    "*.png",
    "*.jpg",
    "*.jpeg",
    "*.gif",
    "*.webp",
    "*.ico",
    "*.pdf",
    "*.zip",
    "*.tar",
    "*.gz",
    "*.dmg",
    "*.wasm",
    "*.sqlite",
    "*.db",
}

SUPPORTED_EXTS = {
    ".py",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".mjs",
    ".cjs",
    ".swift",
    ".go",
    ".rs",
    ".java",
    ".kt",
    ".kts",
    ".c",
    ".h",
    ".cpp",
    ".hpp",
    ".cc",
    ".sh",
    ".bash",
    ".zsh",
    ".md",
}

MAX_FILE_BYTES = 512 * 1024

IDENT_RE = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]{2,}\b")

COMMON_STOPWORDS = {
    "def", "class", "return", "import", "from", "for", "while", "with", "try", "except",
    "finally", "raise", "pass", "break", "continue", "None", "True", "False", "self",
    "cls", "str", "int", "float", "bool", "list", "dict", "set", "tuple", "object",
    "async", "await", "yield", "lambda", "elif", "else", "and", "not", "const", "let",
    "var", "function", "export", "default", "interface", "type", "public", "private",
    "protected", "static", "void", "string", "number", "boolean", "null", "undefined",
    "struct", "enum", "impl", "trait", "func", "package", "main", "init", "test",
    "print", "len", "range", "super", "this", "new", "case", "switch", "match",
}

RE_JS_TS = [
    re.compile(r"^\s*(?:export\s+(?:default\s+)?)?(?:abstract\s+)?class\s+([A-Za-z_]\w*)"),
    re.compile(r"^\s*(?:export\s+)?interface\s+([A-Za-z_]\w*)"),
    re.compile(r"^\s*(?:export\s+)?type\s+([A-Za-z_]\w*)\s*="),
    re.compile(r"^\s*(?:export\s+(?:default\s+)?)?(?:async\s+)?function\s+([A-Za-z_]\w*)\s*\([^)]*\)"),
    re.compile(r"^\s*export\s+(?:const|let)\s+([A-Za-z_]\w*)\s*=\s*(?:async\s*)?\([^)]*\)\s*(?::[^=]+)?=>"),
]

RE_SWIFT = [
    re.compile(r"^\s*(?:(?:public|internal|private|fileprivate|open|final|indirect)\s+)*(?:class|struct|enum|protocol|actor)\s+([A-Za-z_]\w*)"),
    re.compile(r"^\s*extension\s+([A-Za-z_]\w*)"),
    re.compile(r"^\s*(?:(?:public|internal|private|fileprivate|open|static|class|mutating|override|nonisolated)\s+)*func\s+([A-Za-z_]\w*)\s*\([^)]*\)"),
]

RE_GO = [
    re.compile(r"^type\s+([A-Za-z_]\w*)\s+(?:struct|interface)"),
    re.compile(r"^func\s+(?:\([^)]+\)\s*)?([A-Za-z_]\w*)\s*\([^)]*\)"),
]

RE_RUST = [
    re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:struct|enum|trait)\s+([A-Za-z_]\w*)"),
    re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?fn\s+([A-Za-z_]\w*)\s*\([^)]*\)"),
]

RE_JAVA_KT = [
    re.compile(r"^\s*(?:(?:public|private|protected|internal|abstract|final|sealed|data|open)\s+)*(?:class|interface|enum|object|record)\s+([A-Za-z_]\w*)"),
    re.compile(r"^\s*(?:(?:public|private|protected|internal|override|suspend|inline)\s+)*fun\s+([A-Za-z_]\w*)\s*\([^)]*\)"),
]

RE_C_CPP = [
    re.compile(r"^\s*(?:typedef\s+)?(?:struct|class|enum)\s+([A-Za-z_]\w*)"),
    re.compile(r"^(?:[A-Za-z_][\w:*&<>\s]+?)\s+([A-Za-z_]\w*)\s*\([^;)]*\)\s*(?:const\s*)?\{"),
]

RE_SHELL = [re.compile(r"^\s*(?:function\s+)?([A-Za-z_]\w*)\s*\(\)\s*\{")]
RE_MD = re.compile(r"^(#{1,2}\s+.+)$")


def _load_gitignore_patterns(root: Path) -> List[str]:
    gitignore = root / ".gitignore"
    if not gitignore.exists():
        return []
    pats: List[str] = []
    for raw in gitignore.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("!"):
            continue
        pats.append(line.rstrip("/"))
    return pats


def _is_ignored(rel_path: str, name: str, gitignore_patterns: Sequence[str]) -> bool:
    for glob_pat in IGNORE_FILE_GLOBS:
        if fnmatch.fnmatch(name, glob_pat):
            return True
    for pat in gitignore_patterns:
        if fnmatch.fnmatch(rel_path, pat) or fnmatch.fnmatch(name, pat):
            return True
        if "/" not in pat and any(fnmatch.fnmatch(part, pat) for part in rel_path.split("/")):
            return True
    return False


def _extract_python_defs(text: str) -> List[Dict[str, object]]:
    defs: List[Dict[str, object]] = []
    try:
        tree = ast.parse(text)
    except SyntaxError:
        for idx, line in enumerate(text.splitlines(), 1):
            m = re.match(r"^\s*(?:async\s+)?(?:def|class)\s+([A-Za-z_]\w*)", line)
            if m:
                defs.append({"name": m.group(1), "sig": line.strip().rstrip(":"), "line": idx})
        return defs

    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            methods = [
                c.name
                for c in node.body
                if isinstance(c, (ast.FunctionDef, ast.AsyncFunctionDef))
                and (not c.name.startswith("__") or c.name == "__init__")
            ]
            meth_s = f" [{', '.join(methods[:6])}{'...' if len(methods) > 6 else ''}]" if methods else ""
            defs.append({"name": node.name, "sig": f"class {node.name}{meth_s}", "line": node.lineno})
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            arg_names = [a.arg for a in node.args.args]
            prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
            defs.append(
                {
                    "name": node.name,
                    "sig": f"{prefix} {node.name}({', '.join(arg_names[:5])})",
                    "line": node.lineno,
                }
            )
    return defs


def _extract_regex_defs(text: str, patterns: Sequence[re.Pattern]) -> List[Dict[str, object]]:
    defs: List[Dict[str, object]] = []
    for idx, line in enumerate(text.splitlines(), 1):
        for pat in patterns:
            m = pat.search(line)
            if m:
                sig = " ".join(line.strip().split())
                if len(sig) > 84:
                    sig = sig[:81] + "..."
                defs.append({"name": m.group(1), "sig": sig, "line": idx})
                break
    return defs


def _extract_md_defs(text: str) -> List[Dict[str, object]]:
    defs: List[Dict[str, object]] = []
    in_fence = False
    for idx, line in enumerate(text.splitlines(), 1):
        stripped = line.lstrip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = RE_MD.match(line)
        if m:
            sig = " ".join(m.group(1).strip().split())[:84]
            defs.append({"name": sig, "sig": sig, "line": idx})
    return defs


def _extract_file_entry(path: Path, text: str) -> Dict[str, object]:
    ext = path.suffix.lower()
    if ext == ".py":
        defs = _extract_python_defs(text)
    elif ext in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}:
        defs = _extract_regex_defs(text, RE_JS_TS)
    elif ext == ".swift":
        defs = _extract_regex_defs(text, RE_SWIFT)
    elif ext == ".go":
        defs = _extract_regex_defs(text, RE_GO)
    elif ext == ".rs":
        defs = _extract_regex_defs(text, RE_RUST)
    elif ext in {".java", ".kt", ".kts"}:
        defs = _extract_regex_defs(text, RE_JAVA_KT)
    elif ext in {".c", ".h", ".cpp", ".hpp", ".cc"}:
        defs = _extract_regex_defs(text, RE_C_CPP)
    elif ext in {".sh", ".bash", ".zsh"}:
        defs = _extract_regex_defs(text, RE_SHELL)
    elif ext == ".md":
        defs = _extract_md_defs(text)
    else:
        defs = []

    refs: List[str] = []
    if ext != ".md":
        seen_refs: Set[str] = set()
        for tok in IDENT_RE.findall(text):
            if tok not in COMMON_STOPWORDS and tok not in seen_refs:
                seen_refs.add(tok)
                refs.append(tok)

    return {
        "lines": len(text.splitlines()),
        "raw_tokens": estimate_tokens(text),
        "defs": defs,
        "refs": refs,
    }


def build_dependency_graph(
    file_symbols: Dict[str, Dict[str, object]]
) -> Dict[str, Dict[str, float]]:
    """Build weighted directed graph linking referencing files <-> defining files."""
    def_owners: Dict[str, List[str]] = defaultdict(list)
    for rel, info in file_symbols.items():
        if rel.endswith(".md"):
            continue
        stem = Path(rel).stem
        if len(stem) >= 3 and stem not in COMMON_STOPWORDS:
            def_owners[stem].append(rel)
        for d in info.get("defs", []):
            if isinstance(d, dict):
                name = str(d.get("name", ""))
                if len(name) >= 3 and name not in COMMON_STOPWORDS:
                    def_owners[name].append(rel)

    # Filter ubiquitous symbol names defined in > 5 files
    filtered_owners = {
        sym: sorted(set(owners))
        for sym, owners in def_owners.items()
        if 1 <= len(set(owners)) <= 5
    }

    graph: Dict[str, Dict[str, float]] = {rel: {} for rel in file_symbols}
    for rel, info in file_symbols.items():
        refs = info.get("refs", [])
        if not isinstance(refs, list):
            continue
        for tok in refs:
            owners = filtered_owners.get(str(tok))
            if not owners:
                continue
            for owner in owners:
                if owner == rel:
                    continue
                # Callee direction (1.0) so focus -> callee dependencies flow strongly
                graph[rel][owner] = graph[rel].get(owner, 0.0) + 1.0
                # Caller direction (0.5) so callers of a focused file also get boosted
                graph[owner][rel] = graph[owner].get(rel, 0.0) + 0.5
    return graph


def personalized_pagerank(
    graph: Dict[str, Dict[str, float]],
    seeds: Dict[str, float],
    damping: float = 0.85,
    iterations: int = 25,
) -> Dict[str, float]:
    """Pure-stdlib Personalized PageRank over a weighted directed graph."""
    nodes = sorted(graph.keys())
    n = len(nodes)
    if n == 0:
        return {}

    seed_total = sum(v for k, v in seeds.items() if k in graph and v > 0)
    if seed_total > 0:
        teleport = {
            node: 0.7 * (seeds.get(node, 0.0) / seed_total) + 0.3 * (1.0 / n)
            for node in nodes
        }
    else:
        teleport = {node: 1.0 / n for node in nodes}

    out_totals = {node: sum(graph[node].values()) for node in nodes}
    scores = dict(teleport)

    for _ in range(iterations):
        next_scores = {node: (1.0 - damping) * teleport[node] for node in nodes}
        dangling_mass = 0.0
        for u in nodes:
            total_w = out_totals[u]
            if total_w <= 0.0:
                dangling_mass += scores[u]
                continue
            share = damping * scores[u] / total_w
            for v, w in graph[u].items():
                if v in next_scores:
                    next_scores[v] += share * w
        if dangling_mass > 0.0:
            for node in nodes:
                next_scores[node] += damping * dangling_mass * teleport[node]
        scores = next_scores

    return scores


def _load_index_cache(adhd_dir: Optional[Path]) -> Dict[str, Dict[str, object]]:
    if adhd_dir is None:
        return {}
    idx_path = adhd_dir / "index" / "repo_index.json"
    if not idx_path.exists():
        return {}
    try:
        data = json.loads(idx_path.read_text(encoding="utf-8"))
        entries = data.get("files", {}) if isinstance(data, dict) else {}
        return entries if isinstance(entries, dict) else {}
    except json.JSONDecodeError:
        return {}


def _save_index_cache(adhd_dir: Optional[Path], entries: Dict[str, Dict[str, object]]) -> None:
    if adhd_dir is None:
        return
    idx_path = adhd_dir / "index" / "repo_index.json"
    idx_path.parent.mkdir(parents=True, exist_ok=True)
    idx_path.write_text(
        json.dumps({"version": 1, "files": entries}, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def generate_ranked_map(
    root: Path,
    adhd_dir: Optional[Path] = None,
    focus_files: Sequence[str] = (),
    budget: int = 1800,
    fmt: str = "concise",
) -> Tuple[str, Dict[str, object]]:
    """Build task-seeded PageRank repo map within token budget using incremental index cache."""
    root = root.resolve()
    gitignore_patterns = _load_gitignore_patterns(root)
    cache = _load_index_cache(adhd_dir)
    new_cache: Dict[str, Dict[str, object]] = {}
    file_symbols: Dict[str, Dict[str, object]] = {}
    cache_hits = 0
    cache_misses = 0
    raw_total_tokens = 0

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            d
            for d in dirnames
            if d not in IGNORE_DIRS
            and not _is_ignored(
                str(Path(dirpath, d).relative_to(root)).replace(os.sep, "/"),
                d,
                gitignore_patterns,
            )
        )
        for fname in sorted(filenames):
            fpath = Path(dirpath) / fname
            rel = str(fpath.relative_to(root)).replace(os.sep, "/")
            if _is_ignored(rel, fname, gitignore_patterns):
                continue
            if fpath.suffix.lower() not in SUPPORTED_EXTS:
                continue
            try:
                st = fpath.stat()
                if st.st_size > MAX_FILE_BYTES:
                    continue
            except OSError:
                continue

            cached = cache.get(rel)
            if (
                isinstance(cached, dict)
                and cached.get("mtime_ns") == st.st_mtime_ns
                and cached.get("size") == st.st_size
            ):
                entry = cached
                cache_hits += 1
            else:
                try:
                    text = fpath.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                parsed = _extract_file_entry(fpath, text)
                entry = {
                    "mtime_ns": st.st_mtime_ns,
                    "size": st.st_size,
                    **parsed,
                }
                cache_misses += 1

            new_cache[rel] = entry
            file_symbols[rel] = entry
            raw_total_tokens += int(entry.get("raw_tokens", 0))

    if adhd_dir is not None:
        _save_index_cache(adhd_dir, new_cache)

    # Normalize focus seeds (files or directory prefixes) + dirty workspace files
    seeds: Dict[str, float] = {}
    explicit_focus: Set[str] = set()
    for raw_f in focus_files:
        norm = raw_f.strip().replace("\\", "/").lstrip("./").rstrip("/")
        if not norm:
            continue
        if norm in file_symbols:
            seeds[norm] = seeds.get(norm, 0.0) + 1.0
            explicit_focus.add(norm)
        else:
            for rel in file_symbols:
                if rel.startswith(norm + "/"):
                    seeds[rel] = seeds.get(rel, 0.0) + 1.0
                    explicit_focus.add(rel)

    if adhd_dir is not None and (adhd_dir / ".last_check.json").exists():
        changed, changed_files = contract.has_changes_since_check(root, adhd_dir)
        if changed:
            for rel in changed_files:
                if rel in file_symbols:
                    seeds[rel] = seeds.get(rel, 0.0) + 0.5

    graph = build_dependency_graph(file_symbols)
    scores = personalized_pagerank(graph, seeds, damping=0.85, iterations=25)

    # Sort: explicit focus first, then PageRank score desc, code before markdown, path asc
    ranked_files = sorted(
        file_symbols.keys(),
        key=lambda rel: (
            0 if rel in explicit_focus else 1,
            1 if rel.endswith(".md") and rel not in explicit_focus else 0,
            -scores.get(rel, 0.0),
            rel,
        ),
    )

    max_syms = 24 if fmt == "detailed" else 10
    focus_label = f" (focus: {', '.join(focus_files)})" if focus_files else ""
    lines: List[str] = [f"# Ranked Repo Map: {root.name}{focus_label}", ""]
    used_tokens = estimate_tokens("\n".join(lines))
    included_files: List[str] = []
    omitted_count = 0

    for rel in ranked_files:
        entry = file_symbols[rel]
        defs = entry.get("defs", [])
        block_lines = [f"- `{rel}` ({entry.get('lines', 0)}L, rank={scores.get(rel, 0.0):.3f})"]
        if isinstance(defs, list):
            for d in defs[:max_syms]:
                if isinstance(d, dict):
                    block_lines.append(f"  - L{d.get('line', 1)}: {d.get('sig', '')}")
        block_tok = estimate_tokens("\n".join(block_lines) + "\n")
        if used_tokens + block_tok > budget and included_files:
            omitted_count += 1
            continue
        lines.extend(block_lines)
        used_tokens += block_tok
        included_files.append(rel)

    if omitted_count > 0:
        lines.append("")
        lines.append(
            f"Hint: {omitted_count} lower-ranked file(s) omitted to stay within --budget {budget}; "
            "pass --focus <file1,file2> or --budget <N> to expand."
        )

    output = "\n".join(lines).rstrip() + "\n"
    map_tokens = estimate_tokens(output)
    stats: Dict[str, object] = {
        "files_scanned": len(file_symbols),
        "files_included": len(included_files),
        "included_paths": included_files,
        "files_omitted": omitted_count,
        "cache_hits": cache_hits,
        "cache_misses": cache_misses,
        "raw_tokens": raw_total_tokens,
        "map_tokens": map_tokens,
    }
    return output, stats
