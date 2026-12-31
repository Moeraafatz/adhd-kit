"""Rebuild the estimated-token charts offline. Only the main skill files are counted."""
import json
import sys
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from token_budget import estimate_tokens, parse_frontmatter

SKILLS = {"adhd": "Core", "adhd-brainstorm": "Brainstorm", "adhd-research": "Research",
          "adhd-code": "Code", "adhd-visual": "Visual", "adhd-creative": "Creative"}
INK, OLD, NEW = "#171717", "#5b5b5b", "#171717"


def measure(files):
    sizes = {}
    for key, source in files.items():
        meta, body, errors = parse_frontmatter(source)
        if errors or not meta or meta["name"] != key:
            raise ValueError(key)
        sizes[key] = (estimate_tokens(key + ": " + meta["description"]), estimate_tokens(body))
    return sizes


def compare(version):
    old = measure(json.loads((ROOT / "eval/baselines" / (version + ".json")).read_text("utf-8")))
    new = measure({key: (ROOT / "skills" / key / "SKILL.md").read_text("utf-8") for key in SKILLS})
    names = [key for key in SKILLS if key in old]
    return [(SKILLS[k], old[k][1], new[k][1]) for k in names], (
        sum(v[0] for v in old.values()), sum(v[0] for v in new.values()))


def chart(version):
    rows, discovery = compare(version)
    label = "GitHub v1.2.0" if version == "v1.2.0" else "Standalone draft"
    total = [sum(r[i] for r in rows) for i in (1, 2)]
    height = 164 + 60 * len(rows)
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 {height}" width="960" height="{height}" role="img">',
           f'<title>Estimated tokens per instruction body compared with {label}</title>',
           '<desc>' + escape(" | ".join(f"{name} {a} to {b}" for name, a, b in rows)) + '</desc>',
           f'<rect x="0.5" y="0.5" width="959" height="{height-1}" fill="#fff" stroke="#dedede" rx="12"/>',
           '<g font-family="Arial, Helvetica, sans-serif" font-size="20">']

    def text(x, y, content, color=INK, size=20, weight=500, align="start"):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" '
                   f'fill="{color}" text-anchor="{align}">{escape(content)}</text>')

    text(30, 43, "Main instructions", size=29, weight=700)
    text(930, 42, "Estimated tokens per skill", align="end")
    text(30, 85, "Skill", weight=700)
    text(617, 85, label, OLD, weight=700, align="end")
    text(770, 85, "Current", NEW, weight=700, align="end")
    text(930, 85, "Change", weight=700, align="end")
    scale = 274 / max(max(a, b) for _, a, b in rows)
    for i, (name, before, after) in enumerate(rows + [("Total", *total)]):
        y = 130 + 60 * i
        svg.append(f'<path d="M30 {y-31}H930" stroke="#dedede"/>')
        text(30, y+7, name, weight=700)
        if i < len(rows):
            for count, offset, color in [(before, -13, "#949494"), (after, 2, NEW)]:
                svg.append(f'<rect x="175" y="{y+offset}" width="{count*scale:.2f}" height="11" rx="3" fill="{color}"/>')
        text(617, y+7, f"{before:,}", OLD, align="end")
        text(770, y+7, f"{after:,}", NEW, align="end")
        text(930, y+7, f"{(after-before)/before:+.1%}", weight=700, align="end")
    return "\n".join(svg + ["</g>", "</svg>", ""])


if __name__ == "__main__":
    for version in ("v1.2.0", "draft"):
        rows, (a, b) = compare(version)
        print(f"{version} → current | discovery {a} → {b} ({(b-a)/a:+.1%})")
        for name, before, after in rows:
            print(f"{name:12} {before:4} → {after:4}")
        (ROOT / "docs/images" / f"skills-{version}.svg").write_text(chart(version), encoding="utf-8")
