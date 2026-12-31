"""Compact, reproducible charts. Inputs are checked-in measurements or offline probes."""
import re
from pathlib import Path
from xml.sax.saxutils import escape

INK = "#171717"
GREY = "#606060"
BASELINE = "#949494"
PALE = "#e9e9e9"


class Sheet:
    def __init__(self, title, desc, height):
        self.height = height
        self.parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="{height}" viewBox="0 0 1000 {height}" role="img">',
            f'<title>{escape(title)}</title><desc>{escape(desc)}</desc>',
            f'<rect x="0.5" y="0.5" width="999" height="{height-1}" rx="12" fill="#fff" stroke="#dedede"/>',
            '<g font-family="Arial, Helvetica, sans-serif" font-size="22" fill="#171717">',
        ]
        self.text(32, 43, title, size=26, bold=True)

    def text(self, x, y, value, size=22, bold=False, color=INK, anchor="start"):
        self.parts.append(
            f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
            f'font-weight="{700 if bold else 400}" text-anchor="{anchor}">{escape(str(value))}</text>'
        )

    def bar(self, x, y, width, height=14, color=INK):
        if width > 0:
            self.parts.append(
                f'<rect x="{x}" y="{y}" width="{width:.2f}" height="{height}" rx="3" fill="{color}"/>'
            )

    def rule(self, y):
        self.parts.append(f'<path d="M32 {y}H968" stroke="#dedede"/>')

    def finish(self):
        return "\n".join(self.parts + ["</g></svg>", ""])


def selected_skill_chart(old, new, names):
    """Exact parsed characters in all discovery labels plus one selected body."""
    old_index = sum(v[0] for v in old.values())
    new_index = sum(v[0] for v in new.values())
    rows = [(label, old_index + old[key][1] if key in old else None,
             new_index + new[key][1]) for key, label in names.items()]
    sheet = Sheet("One selected skill + all names and descriptions",
                  "Illustrative host loading model, using exact character counts. "
                  + " | ".join(f"{label}: {a if a is not None else 'unavailable'} to {b}"
                               for label, a, b in rows),
                  142 + len(rows) * 49)
    sheet.text(968, 43, "Characters", size=19, color=GREY, anchor="end")
    sheet.text(968, 76, "Change", size=19, color=GREY, anchor="end")
    sheet.text(655, 76, "v1.2.0", size=19, color=GREY, anchor="end")
    sheet.text(797, 76, "Current", size=19, bold=True, anchor="end")
    max_value = max(b for _, a, c in rows for b in (a or 0, c))
    for i, (label, before, after) in enumerate(rows):
        y = 110 + i * 49
        sheet.text(32, y + 6, label, bold=True)
        if before is not None:
            sheet.bar(195, y - 13, before / max_value * 290, height=10, color=BASELINE)
        sheet.bar(195, y + 1, after / max_value * 290, height=10)
        sheet.text(655, y + 6, f"{before:,}" if before is not None else "—", color=GREY, anchor="end")
        sheet.text(797, y + 6, f"{after:,}", bold=True, anchor="end")
        sheet.text(968, y + 6, f"{(after-before)/before:+.1%}" if before is not None else "New", anchor="end")
        sheet.rule(y + 23)
    sheet.text(32, sheet.height - 16, "Illustrative loading pattern only • excludes history, references, tools and replies", size=18, color=GREY)
    return sheet.finish()


def pilot_rows(source):
    """Read the published summary directly, and check its internal consistency."""
    counts = {}
    for condition, usable, sole, tied, outside in re.findall(
        r"^\| (Revised|Previous|Unaided) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \|$",
        source, re.MULTILINE
    ):
        counts[condition] = (int(usable), int(sole), int(tied), int(outside))
    assert set(counts) == {"Revised", "Previous", "Unaided"}
    n = len(re.findall(r"^### \d+\. ", source, re.MULTILINE))
    assert n > 0 and all(usable <= n and sole + tied + outside == n
                         for usable, sole, tied, outside in counts.values())
    return n, counts


def pilot_chart(source):
    n, counts = pilot_rows(source)
    sheet = Sheet("Earlier blind pilot · usable answers",
                  f"{n} prompts per condition, one AI reviewer. Both skill versions were earlier drafts. "
                  + " | ".join(f"{key}: {value[0]} usable out of {n}" for key, value in counts.items()), 290)
    sheet.text(968, 43, f"{n} prompts per condition", size=19, color=GREY, anchor="end")
    for i, (key, label) in enumerate([("Revised", "Revised draft"), ("Previous", "Previous draft"), ("Unaided", "No skill")]):
        y = 91 + i * 61
        usable = counts[key][0]
        sheet.text(32, y + 4, label)
        for idx in range(n):
            sheet.bar(280 + idx * (530 / n), y - 16, 530 / n - 7, height=22,
                      color=INK if idx < usable else PALE)
        sheet.text(968, y + 4, f"{usable}/{n}", bold=True, anchor="end")
    sheet.rule(244)
    sheet.text(32, 273, "One AI reviewer • earlier drafts • 55-word limit • current edition not evaluated in this pilot", size=17, color=GREY)
    return sheet.finish()


def log_chart(report):
    reducer = report["reducer"]
    raw, reduced = reducer["raw_tokens"], reducer["reduced_tokens"]
    kept, found = reducer["anchors_kept"], reducer["anchors_found"]
    sheet = Sheet("Optional toolkit · log reduction",
                  f"Six synthetic sample logs: {raw} to {reduced} estimated tokens; "
                  f"{kept} out of {found} hand-picked required lines retained.", 232)
    for i, (label, num, color) in enumerate([("Raw logs", raw, BASELINE), ("Reduced logs", reduced, INK)]):
        y = 90 + i * 51
        sheet.text(32, y + 5, label)
        sheet.bar(235, y - 15, num / max(raw, reduced) * 500, 21, color)
        sheet.text(968, y + 5, f"{num:,}", bold=i == 1, anchor="end")
    sheet.text(968, 177, f"{1-reduced/raw:.1%} smaller by estimated tokens", size=22, bold=True, anchor="end")
    sheet.rule(191)
    sheet.text(32, 218, f"{kept}/{found} required lines retained across 6 synthetic logs • offline fixture, not usage data",
               color=GREY, size=19)
    return sheet.finish()


def developer_chart(report):
    mp, surf = report["map"], report["startup_surface"]
    sheet = Sheet("Optional toolkit · ranked map and startup budget",
                  "Map target hit rate in a 220-estimated-token fixture and the static startup estimate.", 296)
    sheet.text(32, 82, "Map target hit rate", bold=True)
    sheet.text(968, 82, "Synthetic repository • 220 estimated tokens", size=18, color=GREY, anchor="end")
    for i, (label, value, color) in enumerate([("Alphabetical", mp["unranked_hit_rate"], BASELINE),
                                              ("Ranked", mp["ranked_hit_rate"], INK)]):
        y = 117 + i * 32
        sheet.text(32, y + 4, label, size=19)
        sheet.bar(235, y - 12, 570, height=15, color=PALE)
        sheet.bar(235, y - 12, value * 570, height=15, color=color)
        sheet.text(968, y + 4, f"{value:.0%}", anchor="end")
    sheet.rule(173)
    agents, labels, cap = surf["agents_tokens"], surf["skills_startup_tokens"], surf["max_total_tokens"]
    total = agents + labels
    sheet.text(32, 207, "Static startup budget", bold=True)
    sheet.text(968, 207, f"{total}/{cap} estimated tokens", bold=True, anchor="end")
    scale = 936 / max(cap, total)
    sheet.bar(32, 223, cap * scale, height=21, color=PALE)
    sheet.bar(32, 223, agents * scale, height=21, color=BASELINE)
    sheet.bar(32 + agents * scale, 223, labels * scale, height=21)
    sheet.text(32, 274, f"AGENTS.md {agents} + discovery {labels}", size=19, color=GREY)
    sheet.text(968, 274, "Offline checks only", size=19, color=GREY, anchor="end")
    return sheet.finish()


def downloads_chart(root: Path, names):
    sizes = [(label, (root / "packages" / (key + ".zip")).stat().st_size) for key, label in names.items()]
    total = (root / "packages/adhd-kit-skills.zip").stat().st_size
    sheet = Sheet("Download size · standalone ZIPs",
                  "Compressed archive file sizes: " + " | ".join(f"{label}: {size} bytes" for label, size in sizes)
                  + f". All six in one archive: {total} bytes.", 348)
    sheet.text(968, 43, f"All six · {total/1024:.1f} KiB", bold=True, anchor="end")
    largest = max(size for _, size in sizes)
    for i, (label, size) in enumerate(sizes):
        y = 92 + i * 40
        sheet.text(32, y + 4, label)
        sheet.bar(195, y - 13, size / largest * 570, height=18)
        sheet.text(968, y + 4, f"{size/1024:.1f} KiB", anchor="end")
    sheet.text(32, 330, "File sizes on disk • no bundled runtime or model • download bytes are not prompt tokens", size=18, color=GREY)
    return sheet.finish()
