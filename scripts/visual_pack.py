#!/usr/bin/env python3
"""Visual pack for ADHD-kit: design-token lint and deterministic asset manifest.

Stdlib-only (Python 3.9+).

Commands (also available through `adhd visual ...`):
  visual init [--force]   Create design-tokens.json, record pinned constraint, register visual_tokens.
  visual lint [--json]    Flag hard-coded colors/sizes not in design-tokens.json.
  visual manifest [--json] Write .adhd/asset-manifest.json and register visual_assets.
  visual verify [--json]  Fail on missing, changed, or unlisted assets.
"""

from __future__ import annotations

import argparse
import colorsys
import hashlib
import json
import os
import re
import struct
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import memory_store  # noqa: E402

STARTER_TOKENS: Dict[str, Any] = {
    "colors": {
        "background": "#0B0D10",
        "surface": "#14181D",
        "border": "#27272A",
        "text": "#F4F4F5",
        "text-muted": "#A1A1AA",
        "accent": "#30D158",
        "danger": "#FF453A",
    },
    "type_scale": {
        "xs": "12px",
        "sm": "14px",
        "base": "16px",
        "lg": "20px",
        "xl": "24px",
        "display": "32px",
    },
    "spacing": {
        "1": "4px",
        "2": "8px",
        "3": "12px",
        "4": "16px",
        "5": "24px",
        "6": "32px",
        "7": "48px",
    },
    "radii": {
        "sm": "4px",
        "md": "8px",
        "lg": "16px",
        "full": "999px",
    },
}

TOKEN_CONSTRAINT = (
    "Visual work uses design-tokens.json values (colors, type_scale, spacing, radii); "
    "run `adhd visual lint` before marking visual work done."
)

IGNORE_DIRS = {
    ".git",
    ".adhd",
    ".occam",
    ".superpowers",
    "node_modules",
    "dist",
    "build",
    "coverage",
    ".next",
    ".nuxt",
    ".venv",
    "venv",
    "__pycache__",
    "target",
}

LINT_EXTS = {".css", ".scss", ".tsx", ".jsx", ".svg"}
ASSET_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".ico"}

COLOR_TOKEN_KEYS = ("colors", "color")
SIZE_TOKEN_KEYS = (
    "type_scale",
    "typeScale",
    "typography",
    "font_sizes",
    "fontSizes",
    "font_size",
    "fontSize",
    "spacing",
    "space",
    "radii",
    "radius",
    "border_radius",
    "borderRadius",
)

_HEX_RE = re.compile(r"#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{4}|[0-9a-fA-F]{3})(?![0-9a-fA-F])")
_FUNC_COLOR_RE = re.compile(r"\b(?:rgba?|hsla?)\s*\([^)]*\)", re.IGNORECASE)
_DIM_RE = re.compile(r"(?<![\w-])(?P<num>\d*\.?\d+)(?P<unit>px|rem|em|pt)\b", re.IGNORECASE)

SIZE_PROPERTIES = {
    "font-size",
    "fontSize",
    "line-height",
    "lineHeight",
    "letter-spacing",
    "letterSpacing",
    "gap",
    "row-gap",
    "column-gap",
    "rowGap",
    "columnGap",
    "padding",
    "padding-top",
    "padding-right",
    "padding-bottom",
    "padding-left",
    "padding-inline",
    "padding-block",
    "padding-inline-start",
    "padding-inline-end",
    "padding-block-start",
    "padding-block-end",
    "paddingTop",
    "paddingRight",
    "paddingBottom",
    "paddingLeft",
    "paddingInline",
    "paddingBlock",
    "paddingInlineStart",
    "paddingInlineEnd",
    "paddingBlockStart",
    "paddingBlockEnd",
    "margin",
    "margin-top",
    "margin-right",
    "margin-bottom",
    "margin-left",
    "margin-inline",
    "margin-block",
    "margin-inline-start",
    "margin-inline-end",
    "margin-block-start",
    "margin-block-end",
    "marginTop",
    "marginRight",
    "marginBottom",
    "marginLeft",
    "marginInline",
    "marginBlock",
    "marginInlineStart",
    "marginInlineEnd",
    "marginBlockStart",
    "marginBlockEnd",
    "border-radius",
    "border-top-left-radius",
    "border-top-right-radius",
    "border-bottom-right-radius",
    "border-bottom-left-radius",
    "borderRadius",
    "borderTopLeftRadius",
    "borderTopRightRadius",
    "borderBottomRightRadius",
    "borderBottomLeftRadius",
}

NUMERIC_PX_PROPS = {
    "fontSize",
    "letterSpacing",
    "padding",
    "paddingTop",
    "paddingRight",
    "paddingBottom",
    "paddingLeft",
    "paddingInline",
    "paddingBlock",
    "paddingInlineStart",
    "paddingInlineEnd",
    "paddingBlockStart",
    "paddingBlockEnd",
    "margin",
    "marginTop",
    "marginRight",
    "marginBottom",
    "marginLeft",
    "marginInline",
    "marginBlock",
    "marginInlineStart",
    "marginInlineEnd",
    "marginBlockStart",
    "marginBlockEnd",
    "gap",
    "rowGap",
    "columnGap",
    "borderRadius",
    "borderTopLeftRadius",
    "borderTopRightRadius",
    "borderBottomRightRadius",
    "borderBottomLeftRadius",
}

_SIZE_PROP_ALT = "|".join(
    re.escape(name) for name in sorted(SIZE_PROPERTIES, key=len, reverse=True)
)
_PROP_RE = re.compile(rf"(?<![-\w])(?P<prop>{_SIZE_PROP_ALT})\s*:\s*")
_SVG_ATTR_RE = re.compile(
    r"\b(?P<attr>font-size|rx|ry)\s*=\s*(?P<q>[\"'])(?P<val>.*?)(?P=q)", re.DOTALL
)
_SVG_TAG_RE = re.compile(r"<svg\b[^>]*>", re.IGNORECASE | re.DOTALL)
_XML_ATTR_RE = re.compile(r"([\w:.-]+)\s*=\s*([\"'])(.*?)\2", re.DOTALL)


def _iter_leaf_values(node: Any) -> Iterable[Any]:
    if isinstance(node, dict):
        for value in node.values():
            yield from _iter_leaf_values(value)
    elif isinstance(node, (list, tuple)):
        for value in node:
            yield from _iter_leaf_values(value)
    elif isinstance(node, bool):
        return
    elif isinstance(node, (str, int, float)):
        yield node


def _parse_size_value(value: Any) -> Optional[Tuple[float, str]]:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return (round(float(value), 4), "px")
    if not isinstance(value, str):
        return None
    match = re.fullmatch(r"(\d*\.?\d+)\s*(px|rem|em|pt)?", value.strip().lower())
    if not match:
        return None
    return (round(float(match.group(1)), 4), match.group(2) or "px")


def _parse_channel(token: str) -> int:
    token = token.strip().lower()
    if token.endswith("%"):
        value = float(token[:-1]) * 2.55
    else:
        value = float(token)
    return max(0, min(255, int(round(value))))


def _parse_alpha(token: Optional[str]) -> float:
    if token is None:
        return 1.0
    token = token.strip().lower()
    if token.endswith("%"):
        value = float(token[:-1]) / 100.0
    else:
        value = float(token)
    return max(0.0, min(1.0, value))


def _hex_color(red: int, green: int, blue: int, alpha: float) -> str:
    base = f"#{red:02x}{green:02x}{blue:02x}"
    alpha_byte = int(round(alpha * 255))
    if alpha_byte >= 255:
        return base
    return base + f"{max(0, min(255, alpha_byte)):02x}"


def _canonical_color(raw: str) -> Optional[str]:
    """Canonicalize hex/rgb/rgba/hsl/hsla colors to lowercase #rrggbb[aa]."""
    text = raw.strip().lower()
    if not text:
        return None
    if text.startswith("#"):
        hex_part = text[1:]
        if not re.fullmatch(r"[0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8}", hex_part):
            return None
        if len(hex_part) in (3, 4):
            hex_part = "".join(ch * 2 for ch in hex_part)
        if len(hex_part) == 8 and hex_part.endswith("ff"):
            hex_part = hex_part[:6]
        return "#" + hex_part

    match = re.fullmatch(r"(rgba?|hsla?)\((.*)\)", text, re.DOTALL)
    if not match:
        return None
    kind = match.group(1)
    inner = match.group(2).strip()
    try:
        if "/" in inner:
            left, alpha_raw = inner.split("/", 1)
        else:
            left, alpha_raw = inner, None
        if "," in left:
            parts = [p.strip() for p in left.split(",") if p.strip()]
        else:
            parts = left.split()
        if alpha_raw is None and len(parts) == 4:
            alpha_raw = parts.pop()
        if len(parts) != 3:
            return None
        alpha = _parse_alpha(alpha_raw)
        if kind.startswith("rgb"):
            red = _parse_channel(parts[0])
            green = _parse_channel(parts[1])
            blue = _parse_channel(parts[2])
            return _hex_color(red, green, blue, alpha)
        # hsl / hsla
        hue_token = parts[0].strip().lower()
        if hue_token.endswith("turn"):
            hue = float(hue_token[:-4]) * 360.0
        elif hue_token.endswith("rad"):
            hue = float(hue_token[:-3]) * 180.0 / 3.141592653589793
        else:
            hue = float(hue_token[:-3] if hue_token.endswith("deg") else hue_token)

        def _fraction(tok: str) -> float:
            tok = tok.strip().lower()
            if tok.endswith("%"):
                return max(0.0, min(1.0, float(tok[:-1]) / 100.0))
            value = float(tok)
            return max(0.0, min(1.0, value if value <= 1.0 else value / 100.0))

        sat = _fraction(parts[1])
        light = _fraction(parts[2])
        red_f, green_f, blue_f = colorsys.hls_to_rgb((hue % 360.0) / 360.0, light, sat)
        return _hex_color(
            int(round(red_f * 255)), int(round(green_f * 255)), int(round(blue_f * 255)), alpha
        )
    except (ValueError, TypeError):
        return None


def load_tokens(
    tokens_path: Path,
) -> Tuple[Set[str], Set[Tuple[float, str]], Optional[str]]:
    if not tokens_path.exists():
        return set(), set(), f"design-tokens.json not found at {tokens_path}"
    try:
        data = json.loads(tokens_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return set(), set(), f"Invalid design-tokens.json at {tokens_path}: {exc}"
    if not isinstance(data, dict):
        return (
            set(),
            set(),
            f"Invalid design-tokens.json at {tokens_path}: expected a JSON object",
        )

    colors: Set[str] = set()
    sizes: Set[Tuple[float, str]] = set()
    for key in COLOR_TOKEN_KEYS:
        if key in data:
            for value in _iter_leaf_values(data[key]):
                if isinstance(value, str):
                    canonical = _canonical_color(value)
                    if canonical:
                        colors.add(canonical)
    for key in SIZE_TOKEN_KEYS:
        if key in data:
            for value in _iter_leaf_values(data[key]):
                parsed = _parse_size_value(value)
                if parsed:
                    sizes.add(parsed)
    return colors, sizes, None


def _mask_comments(text: str, kind: str) -> str:
    """Replace comments with spaces while preserving newlines and line numbers."""
    out: List[str] = []
    i = 0
    n = len(text)
    quote: Optional[str] = None
    while i < n:
        ch = text[i]
        if quote is not None:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in ("'", '"', "`"):
            quote = ch
            out.append(ch)
            i += 1
            continue
        if kind == "svg" and text.startswith("<!--", i):
            end = text.find("-->", i + 4)
            end = n if end == -1 else end + 3
            segment = text[i:end]
            out.append("".join("\n" if c == "\n" else " " for c in segment))
            i = end
            continue
        if kind in ("css", "scss", "tsx", "jsx") and text.startswith("/*", i):
            end = text.find("*/", i + 2)
            end = n if end == -1 else end + 2
            segment = text[i:end]
            out.append("".join("\n" if c == "\n" else " " for c in segment))
            i = end
            continue
        if kind in ("scss", "tsx", "jsx") and text.startswith("//", i):
            end = text.find("\n", i)
            end = n if end == -1 else end
            out.append(" " * (end - i))
            i = end
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _iter_files(root: Path, extensions: Set[str]) -> List[Tuple[Path, str]]:
    found: List[Tuple[Path, str]] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            d for d in dirnames if d not in IGNORE_DIRS and not d.startswith(".")
        )
        for name in sorted(filenames):
            if name.startswith("."):
                continue
            path = Path(dirpath) / name
            if path.suffix.lower() not in extensions:
                continue
            rel = path.relative_to(root).as_posix()
            found.append((path, rel))
    found.sort(key=lambda pair: pair[1])
    return found


def _extract_property_segment(line: str, start: int) -> str:
    depth = 0
    quote: Optional[str] = None
    j = start
    while j < len(line):
        ch = line[j]
        if quote is not None:
            if ch == "\\" and j + 1 < len(line):
                j += 2
                continue
            if ch == quote:
                quote = None
            j += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            j += 1
            continue
        if ch in "([":
            depth += 1
            j += 1
            continue
        if ch in ")]":
            if depth > 0:
                depth -= 1
            j += 1
            continue
        if depth == 0 and ch in ";,}":
            break
        j += 1
    return line[start:j]


def _lint_file(
    rel: str,
    text: str,
    ext: str,
    allowed_colors: Set[str],
    allowed_sizes: Set[Tuple[float, str]],
    push_violation,
) -> None:
    kind = ext.lstrip(".")
    masked = _mask_comments(text, kind)
    original_lines = text.splitlines()
    masked_lines = masked.splitlines()
    for lineno, masked_line in enumerate(masked_lines, 1):
        original_line = original_lines[lineno - 1] if lineno - 1 < len(original_lines) else ""
        if "visual-ignore" in original_line:
            continue

        for match in _HEX_RE.finditer(masked_line):
            raw = match.group(0)
            canonical = _canonical_color(raw) or raw.lower()
            if canonical not in allowed_colors:
                push_violation(
                    rel,
                    lineno,
                    match.start() + 1,
                    "color",
                    raw,
                    None,
                    f"{rel}:{lineno}:{match.start() + 1}: hard-coded color {raw} is not in design-tokens.json",
                )
        for match in _FUNC_COLOR_RE.finditer(masked_line):
            raw = match.group(0)
            canonical = _canonical_color(raw) or re.sub(r"\s+", "", raw.lower())
            if canonical not in allowed_colors:
                push_violation(
                    rel,
                    lineno,
                    match.start() + 1,
                    "color",
                    raw,
                    None,
                    f"{rel}:{lineno}:{match.start() + 1}: hard-coded color {raw} is not in design-tokens.json",
                )

        for match in _PROP_RE.finditer(masked_line):
            prop = match.group("prop")
            segment = _extract_property_segment(masked_line, match.end())
            dims = list(_DIM_RE.finditer(segment))
            for dim in dims:
                number = round(float(dim.group("num")), 4)
                unit = dim.group("unit").lower()
                if number == 0 or (number, unit) in allowed_sizes:
                    continue
                raw = dim.group(0)
                col = match.end() + dim.start() + 1
                push_violation(
                    rel,
                    lineno,
                    col,
                    "size",
                    raw,
                    prop,
                    f"{rel}:{lineno}:{col}: hard-coded size {raw} for {prop} is not in design-tokens.json",
                )
            if ext in (".tsx", ".jsx") and not dims and prop in NUMERIC_PX_PROPS:
                stripped = segment.strip().strip("\"'")
                num_match = re.fullmatch(r"(\d*\.?\d+)", stripped)
                if num_match:
                    number = round(float(num_match.group(1)), 4)
                    if number != 0 and (number, "px") not in allowed_sizes:
                        raw = num_match.group(1)
                        col = match.end() + 1 + segment.find(raw)
                        push_violation(
                            rel,
                            lineno,
                            col,
                            "size",
                            raw,
                            prop,
                            f"{rel}:{lineno}:{col}: hard-coded size {raw}px for {prop} is not in design-tokens.json",
                        )

        if ext == ".svg":
            for attr_match in _SVG_ATTR_RE.finditer(masked_line):
                attr = attr_match.group("attr")
                raw_val = attr_match.group("val").strip()
                size_match = re.fullmatch(
                    r"(\d*\.?\d+)\s*(px|rem|em|pt)?", raw_val, re.IGNORECASE
                )
                if not size_match:
                    continue
                number = round(float(size_match.group(1)), 4)
                unit = (size_match.group(2) or "px").lower()
                if number == 0 or (number, unit) in allowed_sizes:
                    continue
                col = attr_match.start("val") + 1
                push_violation(
                    rel,
                    lineno,
                    col,
                    "size",
                    raw_val,
                    attr,
                    f"{rel}:{lineno}:{col}: hard-coded size {raw_val} for {attr} is not in design-tokens.json",
                )


def lint_project(root: Path, tokens_path: Optional[Path] = None) -> Dict[str, Any]:
    root = root.resolve()
    tokens_file = Path(tokens_path) if tokens_path is not None else root / "design-tokens.json"
    if not tokens_file.is_absolute():
        tokens_file = root / tokens_file
    tokens_file = tokens_file.resolve()
    allowed_colors, allowed_sizes, error = load_tokens(tokens_file)
    base_report: Dict[str, Any] = {
        "ok": False,
        "error": error,
        "tokens_path": str(tokens_file),
        "scanned_files": 0,
        "violations": [],
    }
    if error is not None:
        return base_report

    violations: List[Dict[str, Any]] = []
    seen: Set[Tuple[str, int, str, str, Optional[str]]] = set()

    def push_violation(
        rel: str,
        line: int,
        column: int,
        kind: str,
        value: str,
        prop: Optional[str],
        message: str,
    ) -> None:
        key = (rel, line, kind, value, prop)
        if key in seen:
            return
        seen.add(key)
        violations.append(
            {
                "path": rel,
                "line": line,
                "column": column,
                "kind": kind,
                "value": value,
                "property": prop,
                "message": message,
            }
        )

    files = _iter_files(root, LINT_EXTS)
    scanned = 0
    for path, rel in files:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        scanned += 1
        _lint_file(rel, text, path.suffix.lower(), allowed_colors, allowed_sizes, push_violation)

    violations.sort(key=lambda v: (v["path"], v["line"], v["column"], v["kind"], v["value"]))
    return {
        "ok": len(violations) == 0,
        "error": None,
        "tokens_path": str(tokens_file),
        "scanned_files": scanned,
        "violations": violations,
    }


def _metadata_str(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _num(value: float) -> Any:
    value = float(value)
    if value.is_integer():
        return int(value)
    return round(value, 4)


def _png_dims(data: bytes) -> Optional[Tuple[int, int]]:
    if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n":
        width, height = struct.unpack(">II", data[16:24])
        return int(width), int(height)
    return None


def _gif_dims(data: bytes) -> Optional[Tuple[int, int]]:
    if len(data) >= 10 and data[:6] in (b"GIF87a", b"GIF89a"):
        width, height = struct.unpack("<HH", data[6:10])
        return int(width), int(height)
    return None


def _jpeg_dims(data: bytes) -> Optional[Tuple[int, int]]:
    if not data.startswith(b"\xff\xd8"):
        return None
    i = 2
    n = len(data)
    sof_markers = {
        0xC0,
        0xC1,
        0xC2,
        0xC3,
        0xC5,
        0xC6,
        0xC7,
        0xC9,
        0xCA,
        0xCB,
        0xCD,
        0xCE,
        0xCF,
    }
    while i + 1 < n:
        if data[i] != 0xFF:
            i += 1
            continue
        while i < n and data[i] == 0xFF:
            i += 1
        if i >= n:
            break
        marker = data[i]
        i += 1
        if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
            continue
        if marker == 0xDA:
            break
        if i + 2 > n:
            break
        seg_len = int.from_bytes(data[i : i + 2], "big")
        if seg_len < 2:
            break
        if marker in sof_markers and i + 7 <= n:
            height = int.from_bytes(data[i + 3 : i + 5], "big")
            width = int.from_bytes(data[i + 5 : i + 7], "big")
            return width, height
        i += seg_len
    return None


def _webp_dims(data: bytes) -> Optional[Tuple[int, int]]:
    if len(data) < 16 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return None
    chunk = data[12:16]
    if chunk == b"VP8X" and len(data) >= 30:
        width = 1 + int.from_bytes(data[24:27], "little")
        height = 1 + int.from_bytes(data[27:30], "little")
        return width, height
    if chunk == b"VP8 ":
        idx = data.find(b"\x9d\x01\x2a", 0, 64)
        if idx != -1 and idx + 7 <= len(data):
            width = struct.unpack("<H", data[idx + 3 : idx + 5])[0] & 0x3FFF
            height = struct.unpack("<H", data[idx + 5 : idx + 7])[0] & 0x3FFF
            return int(width), int(height)
    if chunk == b"VP8L" and len(data) >= 25 and data[20] == 0x2F:
        bits = int.from_bytes(data[21:25], "little")
        width = (bits & 0x3FFF) + 1
        height = ((bits >> 14) & 0x3FFF) + 1
        return width, height
    return None


def _ico_dims(data: bytes) -> Optional[Tuple[int, int]]:
    if len(data) >= 16 and data[:4] == b"\x00\x00\x01\x00":
        count = int.from_bytes(data[4:6], "little")
        if count > 0:
            width = data[6] or 256
            height = data[7] or 256
            return int(width), int(height)
    return None


def _svg_dims(data: bytes) -> Optional[Tuple[Any, Any]]:
    text = data[:32768].decode("utf-8", errors="ignore")
    match = _SVG_TAG_RE.search(text)
    if not match:
        return None
    attrs = {m.group(1).lower(): m.group(3) for m in _XML_ATTR_RE.finditer(match.group(0))}

    def _length(value: str) -> Optional[float]:
        length_match = re.fullmatch(r"\s*(\d*\.?\d+)\s*(px)?\s*", value, re.IGNORECASE)
        if not length_match:
            return None
        return float(length_match.group(1))

    width = _length(attrs.get("width", ""))
    height = _length(attrs.get("height", ""))
    if width is not None and height is not None:
        return _num(width), _num(height)
    view_box = attrs.get("viewbox", "")
    nums = re.findall(r"-?\d*\.?\d+", view_box)
    if len(nums) == 4:
        return _num(float(nums[2])), _num(float(nums[3]))
    return None


def _detect_format_and_dims(data: bytes, suffix: str) -> Tuple[str, Optional[Tuple[Any, Any]]]:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png", _png_dims(data)
    if data.startswith(b"\xff\xd8"):
        return "jpeg", _jpeg_dims(data)
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif", _gif_dims(data)
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp", _webp_dims(data)
    if data.startswith(b"\x00\x00\x01\x00"):
        return "ico", _ico_dims(data)
    ext = suffix.lower()
    if ext == ".svg" or data.lstrip()[:4].lower() == b"<svg":
        return "svg", _svg_dims(data)
    if ext == ".jpg":
        return "jpeg", None
    return ext.lstrip(".") or "unknown", None


def _inspect_asset(path: Path) -> Dict[str, Any]:
    data = path.read_bytes()
    fmt, dims = _detect_format_and_dims(data, path.suffix)
    width, height = dims if dims else (None, None)
    return {
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
        "format": fmt,
        "width": width,
        "height": height,
    }


def _iter_assets(root: Path) -> List[Tuple[Path, str]]:
    return _iter_files(root, ASSET_EXTS)


def build_manifest(root: Path) -> Dict[str, Any]:
    root = root.resolve()
    manifest_path = root / ".adhd" / "asset-manifest.json"
    previous: Dict[str, Dict[str, Any]] = {}
    if manifest_path.exists():
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("assets"), list):
                for entry in data["assets"]:
                    if isinstance(entry, dict) and isinstance(entry.get("path"), str):
                        previous[entry["path"]] = entry
        except (OSError, json.JSONDecodeError):
            previous = {}

    assets: List[Dict[str, Any]] = []
    for path, rel in _iter_assets(root):
        try:
            meta = _inspect_asset(path)
        except OSError:
            continue
        prev = previous.get(rel, {})
        assets.append(
            {
                "path": rel,
                "sha256": meta["sha256"],
                "bytes": meta["bytes"],
                "format": meta["format"],
                "width": meta["width"],
                "height": meta["height"],
                "purpose": _metadata_str(prev.get("purpose")),
                "source": _metadata_str(prev.get("source")),
                "license": _metadata_str(prev.get("license")),
            }
        )
    return {"version": 1, "generated_by": "adhd visual manifest", "assets": assets}


def register_verifier(adhd_dir: Path, name: str, args: Sequence[str]) -> None:
    vpath = adhd_dir / "verifiers.json"
    data: Dict[str, Any] = {}
    if vpath.exists():
        try:
            existing = json.loads(vpath.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"Cannot update {vpath}: malformed JSON ({exc.msg})") from exc
        if not isinstance(existing, dict):
            raise ValueError(f"Cannot update {vpath}: expected a JSON object")
        data = existing
    data[name] = {"cmd": [sys.executable, "-B", str(Path(__file__).resolve()), *args]}
    adhd_dir.mkdir(parents=True, exist_ok=True)
    vpath.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_manifest(root: Path, register: bool = True) -> Dict[str, Any]:
    root = root.resolve()
    data = build_manifest(root)
    manifest_path = root / ".adhd" / "asset-manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    if register:
        register_verifier(root / ".adhd", "visual_assets", ["verify"])
    return data


def verify_manifest(root: Path) -> Dict[str, Any]:
    root = root.resolve()
    manifest_path = root / ".adhd" / "asset-manifest.json"
    base: Dict[str, Any] = {
        "ok": False,
        "error": None,
        "manifest_path": str(manifest_path),
        "missing": [],
        "changed": [],
        "new": [],
        "checked": 0,
    }
    if not manifest_path.exists():
        base["error"] = f"Asset manifest not found: {manifest_path} (run `adhd visual manifest`)"
        return base
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        base["error"] = f"Invalid asset manifest at {manifest_path}: {exc}"
        return base
    if not isinstance(data, dict) or not isinstance(data.get("assets"), list):
        base["error"] = f"Invalid asset manifest at {manifest_path}: expected an assets list"
        return base

    previous: Dict[str, str] = {}
    for entry in data["assets"]:
        if isinstance(entry, dict) and isinstance(entry.get("path"), str):
            previous[entry["path"]] = str(entry.get("sha256", ""))

    current: Dict[str, str] = {}
    for path, rel in _iter_assets(root):
        try:
            current[rel] = _inspect_asset(path)["sha256"]
        except OSError:
            continue

    missing = sorted(set(previous) - set(current))
    new = sorted(set(current) - set(previous))
    changed = sorted(
        rel for rel in (set(previous) & set(current)) if previous[rel] != current[rel]
    )
    ok = not (missing or changed or new)
    base.update(
        {
            "ok": ok,
            "missing": missing,
            "changed": changed,
            "new": new,
            "checked": len(current),
        }
    )
    return base


def init_visual(root: Path, force: bool = False) -> Dict[str, Any]:
    root = root.resolve()
    tokens_path = root / "design-tokens.json"
    wrote = False
    if force or not tokens_path.exists():
        tokens_path.write_text(
            json.dumps(STARTER_TOKENS, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        wrote = True
    adhd_dir = root / ".adhd"
    register_verifier(adhd_dir, "visual_tokens", ["lint"])

    items, _ = memory_store.load_effective_items(adhd_dir)
    existing = any(
        item.get("kind") == "constraint"
        and "design-tokens" in (item.get("tags") or [])
        for item in items
    )
    constraint_id: Optional[str] = None
    if existing:
        skipped = True
    else:
        skipped = False
        record = memory_store.append_item(
            adhd_dir,
            "constraint",
            TOKEN_CONSTRAINT,
            pinned=True,
            confidence="verified",
            source="design-tokens.json",
            tags=["visual", "design-tokens"],
        )
        constraint_id = str(record.get("id"))
    return {
        "tokens_path": str(tokens_path),
        "created": wrote,
        "constraint_id": constraint_id,
        "constraint_skipped": skipped,
    }


def run_cli(root: Path, argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(prog="adhd visual")
    sub = parser.add_subparsers(dest="action", required=True)

    p_init = sub.add_parser(
        "init",
        help="Create design-tokens.json, record a pinned constraint, and register visual_tokens.",
    )
    p_init.add_argument(
        "--force",
        action="store_true",
        help="Overwrite an existing design-tokens.json with the starter template.",
    )

    p_lint = sub.add_parser(
        "lint", help="Flag hard-coded colors/sizes not present in design-tokens.json."
    )
    p_lint.add_argument(
        "--tokens",
        default=None,
        help="Path to design-tokens.json (default: <root>/design-tokens.json).",
    )
    p_lint.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON report.")

    p_manifest = sub.add_parser("manifest", help="Write .adhd/asset-manifest.json.")
    p_manifest.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON report.")

    p_verify = sub.add_parser("verify", help="Verify assets against .adhd/asset-manifest.json.")
    p_verify.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON report.")

    ns = parser.parse_args(list(argv))
    root = Path(root).resolve()

    if ns.action == "init":
        try:
            res = init_visual(root, force=ns.force)
        except ValueError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
        state = "created" if res["created"] else "preserved existing"
        print(f"[adhd visual init] {state} {res['tokens_path']}")
        print(
            f"[adhd visual init] registered verifier visual_tokens in "
            f"{root / '.adhd' / 'verifiers.json'}"
        )
        if res["constraint_skipped"]:
            print("[adhd visual init] pinned design-token constraint already present")
        else:
            print(
                f"[adhd visual init] pinned design-token constraint recorded "
                f"[{res['constraint_id']}]"
            )
        return 0

    if ns.action == "lint":
        tokens_path = Path(ns.tokens) if ns.tokens else None
        rep = lint_project(root, tokens_path=tokens_path)
        if rep["error"]:
            print(f"ERROR: {rep['error']}", file=sys.stderr)
            return 2
        if ns.as_json:
            print(json.dumps(rep, indent=2, sort_keys=True))
        else:
            for violation in rep["violations"]:
                print(violation["message"])
            status = "PASS" if rep["ok"] else "FAIL"
            print(
                f"[adhd visual lint] {status} ({len(rep['violations'])} violations, "
                f"{rep['scanned_files']} files scanned vs {rep['tokens_path']})"
            )
        return 0 if rep["ok"] else 1

    if ns.action == "manifest":
        try:
            data = write_manifest(root)
        except ValueError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
        if ns.as_json:
            print(json.dumps(data, indent=2, sort_keys=True))
        else:
            dest = root / ".adhd" / "asset-manifest.json"
            print(
                f"[adhd visual manifest] wrote {len(data['assets'])} assets -> {dest} "
                f"(verifier visual_assets registered)"
            )
        return 0

    if ns.action == "verify":
        rep = verify_manifest(root)
        if rep["error"]:
            print(f"ERROR: {rep['error']}", file=sys.stderr)
            return 2
        if ns.as_json:
            print(json.dumps(rep, indent=2, sort_keys=True))
        else:
            for path in rep["missing"]:
                print(f"MISSING {path}")
            for path in rep["changed"]:
                print(f"CHANGED {path}")
            for path in rep["new"]:
                print(f"NEW {path}")
            status = "PASS" if rep["ok"] else "FAIL"
            print(
                f"[adhd visual verify] {status} ({len(rep['missing'])} missing, "
                f"{len(rep['changed'])} changed, {len(rep['new'])} new, "
                f"{rep['checked']} tracked)"
            )
        return 0 if rep["ok"] else 1

    return 2


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    root = Path.cwd()
    if len(args) >= 2 and args[0] == "--root":
        root = Path(args[1])
        args = args[2:]
    return run_cli(root, args)


if __name__ == "__main__":
    raise SystemExit(main())
