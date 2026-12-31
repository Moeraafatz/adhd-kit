"""Build the public charts and package checksums from local files. No network."""
import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path

if __package__:
    from .measure_skills import ROOT, SKILLS, parse_frontmatter
    from . import evidence_charts
else:
    from measure_skills import ROOT, SKILLS, parse_frontmatter
    import evidence_charts


def counts(sources):
    result = {}
    for name, source in sources.items():
        meta, body, errors = parse_frontmatter(source)
        if errors or meta["name"] != name:
            raise ValueError(name)
        result[name] = (len(name + ": " + meta["description"]), len(body))
    return result


def inputs():
    base = json.loads((ROOT / "eval/baselines/v1.2.0.json").read_text("utf-8"))
    current = {p.parent.name: p.read_text("utf-8") for p in (ROOT / "skills").glob("adhd*/SKILL.md")}
    return counts(base), counts(current)


def index_size(items):
    return sum(n for n, _ in items.values())


def table(old, new):
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["version", "skill", "name_description_chars", "body_chars",
                     "all_names_and_descriptions_chars", "all_names_plus_one_body_chars"])
    for version, data in [("v1.2.0", old), ("current", new)]:
        total = index_size(data)
        for key in SKILLS:
            if key in data:
                label, body = data[key]
                writer.writerow([version, key, label, body, total, total + body])
    return out.getvalue()


def cover(old, new):
    a, b = index_size(old), index_size(new)
    change = (b-a)/a
    width = 500 * b / max(a, b)
    previous = 500 * a / max(a, b)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="196" viewBox="0 0 1000 196" role="img">
<title>Characters in all skill names and descriptions</title>
<desc>v1.2.0, {len(old)} skills, {a} characters. Current, {len(new)} skills, {b} characters.</desc>
<rect x="0.5" y="0.5" width="999" height="195" rx="12" fill="#fff" stroke="#dedede"/>
<g font-family="Arial, Helvetica, sans-serif" fill="#171717">
<text x="32" y="44" font-size="25" font-weight="bold">Skill names and descriptions</text>
<text x="965" y="44" text-anchor="end" font-size="21" fill="#5b5b5b">Characters</text>
<g font-size="22">
<text x="32" y="101" fill="#606060">v1.2.0  ·  {len(old)} skills</text>
<text x="32" y="155">Current  ·  {len(new)} skills</text>
<rect x="245" y="82" width="{previous:.2f}" height="22" rx="3" fill="#949494"/>
<rect x="245" y="136" width="{width:.2f}" height="22" rx="3" fill="#171717"/>
<g text-anchor="end" font-weight="bold">
<text x="965" y="101" fill="#606060">{a:,}</text>
<text x="965" y="155">{b:,}</text>
<text x="823" y="155" fill="#171717">{change:+.1%}</text>
</g></g></g></svg>
"""


def lens_chart():
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="354" viewBox="0 0 1000 354" role="img">',
             '<title>Horizontal coverage at two metres on a 36 mm wide sensor</title>',
             '<desc>Longer focal lengths cover less width at the same camera position.</desc>',
             '<rect x="0.5" y="0.5" width="999" height="353" fill="#fff" stroke="#dedede" rx="12"/>',
             '<g font-family="Arial, Helvetica, sans-serif" font-size="22" fill="#171717">',
             '<text x="32" y="45" font-size="26" font-weight="bold">Frame width at 2 m</text>',
             '<text x="968" y="45" text-anchor="end" fill="#5b5b5b">36 mm sensor width  ·  landscape</text>']
    for i, f in enumerate((24, 35, 50, 85)):
        y = 105 + 52*i
        angle = math.degrees(2 * math.atan(18 / f))
        span = 2 * 36 / f
        parts.extend([f'<text x="32" y="{y}">{f} mm</text>',
                      f'<rect x="163" y="{y-19}" width="{span * 180:.2f}" height="20" rx="3" fill="#171717"/>',
                      f'<text x="836" y="{y}" text-anchor="end">{span:.2f} m</text>',
                      f'<text x="968" y="{y}" fill="#5b5b5b" text-anchor="end">{angle:.1f}°</text>'])
    parts.append('<text x="32" y="319" font-size="20" fill="#5b5b5b">Horizontal angle of view   /   Ideal rectilinear projection, no crop</text></g></svg>')
    return "\n".join(parts) + "\n"


def artifacts():
    old, new = inputs()
    yield "docs/images/discovery.svg", cover(old, new)
    yield "docs/images/lens-width.svg", lens_chart()
    yield "docs/images/selected-skill.svg", evidence_charts.selected_skill_chart(old, new, SKILLS)
    yield "docs/images/pilot.svg", evidence_charts.pilot_chart(
        (ROOT / "eval/standalone-comparison.md").read_text("utf-8"))
    yield "docs/images/downloads.svg", evidence_charts.downloads_chart(ROOT, SKILLS)

    # The source directory is added by measure_skills. No live model or network call.
    from eval_harness import run_offline_eval
    report = run_offline_eval(ROOT)
    yield "docs/images/log-reduction.svg", evidence_charts.log_chart(report)
    yield "docs/images/developer-probes.svg", evidence_charts.developer_chart(report)
    yield "eval/offline-chart-data.json", json.dumps(report, indent=2, sort_keys=True) + "\n"
    yield "eval/skill-characters.csv", table(old, new)
    hashes = [hashlib.sha256(p.read_bytes()).hexdigest() + "  " + p.name
              for p in sorted((ROOT / "packages").glob("*.zip"))]
    yield "packages/SHA256SUMS", "\n".join(hashes) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check without rewriting files")
    args = parser.parse_args()
    for name, content in artifacts():
        path = ROOT / name
        if args.check:
            if not path.is_file() or path.read_text("utf-8") != content:
                raise SystemExit(f"Stale artifact: {name}")
        else:
            path.write_bytes(content.encode("utf-8"))
        print(name)
