"""Release checks for the independently installable, text-only skills."""
import re
import unittest
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[1] / "skills"
NAMES = {"adhd", "adhd-brainstorm", "adhd-research", "adhd-code", "adhd-visual", "adhd-creative"}


class StandaloneSkills(unittest.TestCase):
    def test_each_folder_is_self_contained(self):
        for name in sorted(NAMES):
            with self.subTest(name=name):
                folder = SKILLS / name
                main = folder / "SKILL.md"
                self.assertTrue(main.is_file())
                content = main.read_text(encoding="utf-8")
                self.assertTrue(content.startswith(f"---\nname: {name}\ndescription: "))
                for page in folder.rglob("*.md"):
                    body = page.read_text(encoding="utf-8")
                    self.assertNotRegex(body, r"\.adhd/|\badhd\.py\b|install\.sh|\badhd (?:run|brief|check|cite|contract|map|init|visual|remember)\b")
                    if page != main:
                        self.assertIn(f"({page.relative_to(folder).as_posix()})", content)
                    for href in re.findall(r"\]\(([^)]+)\)", body):
                        if href.startswith(("https://", "#")):
                            continue
                        target = (page.parent / href.split("#")[0]).resolve()
                        self.assertIn(folder.resolve(), target.parents)
                        self.assertTrue(target.is_file(), href)

    def test_distributions_match_the_standalone_sources(self):
        from zipfile import ZipFile

        root = SKILLS.parent
        packages = root / "packages"
        expected = {}
        for name in sorted(NAMES):
            folder = SKILLS / name
            docs = {p.relative_to(SKILLS).as_posix(): p.read_bytes() for p in folder.rglob("*.md")}
            docs[name + "/LICENSE.md"] = (root / "LICENSE").read_bytes()
            with ZipFile(packages / (name + ".zip")) as archive:
                self.assertCountEqual(archive.namelist(), docs.keys())
                for path, data in docs.items():
                    self.assertEqual(archive.read(path), data, path)
            expected.update(docs)
        with ZipFile(packages / "adhd-kit-skills.zip") as archive:
            self.assertCountEqual(archive.namelist(), expected.keys())
            for path, data in expected.items():
                self.assertEqual(archive.read(path), data, path)

    def test_instruction_budget_and_discovery(self):
        """Limit first-load cost using the same estimate as the repository audit."""
        import sys
        sys.path.insert(0, str(SKILLS.parent / "scripts"))
        try:
            from token_budget import audit_skills_dir
        finally:
            sys.path.pop(0)
        report = audit_skills_dir(SKILLS, max_startup_tokens=280)
        self.assertTrue(report["ok"], report)
        # Compare only first-load instructions, not optional references or answer size.
        previous = {"adhd": 627, "adhd-brainstorm": 555, "adhd-code": 780,
                    "adhd-research": 708, "adhd-visual": 693, "adhd-creative": 1445}
        self.assertEqual({item["name"] for item in report["skills"]}, NAMES)
        for item in report["skills"]:
            name = item["name"]
            with self.subTest(skill=name):
                self.assertLessEqual(item["body_tokens"], previous[name] * 0.75)
                self.assertLessEqual(item["startup_tokens"], 50)

    def test_field_cases_are_distinct_and_separate_from_packages(self):
        import csv
        from collections import Counter

        cases = SKILLS.parent / "eval" / "field-tests"
        self.assertEqual({p.stem for p in cases.glob("*.csv")}, NAMES)
        categories = ("direct", "change", "challenge", "concise", "near-miss")
        ids = set()
        prompts = set()
        for name in sorted(NAMES):
            with (cases / (name + ".csv")).open(encoding="utf-8-sig", newline="") as source:
                rows = list(csv.DictReader(source))
            self.assertEqual(Counter(r["Case"] for r in rows), {k: 10 for k in categories})
            for row in rows:
                self.assertTrue(row["ID"].startswith(name + "-"))
                self.assertNotIn(row["ID"], ids)
                self.assertNotIn(row["Prompt"], prompts)
                self.assertTrue(row["Prompt"].strip() and row["Reviewer only"].strip())
                ids.add(row["ID"])
                prompts.add(row["Prompt"])
            self.assertFalse(list((SKILLS / name).rglob("*.csv")))

    def test_economical_defaults(self):
        """Cap actual entry files, including YAML, without relying on an external tokenizer."""
        from math import ceil

        names_and_descriptions = 0
        for name in sorted(NAMES):
            text = (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")
            header, body = text.split("\n---\n", 1)
            description = header.split("description: ", 1)[1]
            names_and_descriptions += ceil(len(name + ": " + description) / 4)
            with self.subTest(skill=name):
                self.assertLessEqual(ceil(len(text) / 4), 560 if name == "adhd-creative" else 360)
                self.assertIn("No extra agents or paid tools unless explicitly requested.", body)
                self.assertIn("Skip guides for routine work.", body)
                self.assertIn("Keep the full deliverable and necessary checks.", body)
        self.assertLessEqual(names_and_descriptions, 180)

    def test_published_measurements_match_files(self):
        import xml.etree.ElementTree as ET
        from tools.measure_skills import chart, compare

        for version, totals in [("v1.2.0", (1545, 1512, 260, 164)), ("draft", (3136, 1988, 274, 164))]:
            rows, discovery = compare(version)
            self.assertEqual((sum(a for _, a, _ in rows), sum(b for _, _, b in rows), *discovery), totals)
            asset = SKILLS.parent / "docs/images" / f"skills-{version}.svg"
            self.assertEqual(asset.read_text(encoding="utf-8"), chart(version))
            ET.parse(asset)

    def test_readme_links_and_downloads(self):
        root = SKILLS.parent
        raw = "https://raw.githubusercontent.com/Moeraafatz/adhd-kit/main/"
        for page in ("README.md", "docs/arabic.md", "docs/examples.md", "docs/developer-tools.md", "eval/instruction-budget.md", "eval/visual-evidence.md"):
            source = root / page
            for href in re.findall(r"\]\(([^)]+)\)", source.read_text(encoding="utf-8")):
                target = href.removeprefix(raw)
                if not target.startswith(("https://", "#")):
                    base = root if href.startswith(raw) else source.parent
                    self.assertTrue((base / target.split("#")[0]).exists(), href)

    def test_proof_files_and_current_readme(self):
        import xml.etree.ElementTree as ET
        from tools.proof import artifacts, inputs, index_size

        old, new = inputs()
        self.assertEqual(set(old), NAMES - {"adhd-creative"})
        self.assertEqual(set(new), NAMES)
        self.assertEqual((index_size(old), index_size(new)), (1033, 645))
        old_size = sum(t[1] for t in old.values())
        same_size = sum(new[k][1] for k in old)
        full_size = sum(t[1] for t in new.values())
        self.assertEqual((old_size, same_size, full_size), (6170, 6038, 7941))
        root = SKILLS.parent
        readme = (root / "README.md").read_text(encoding="utf-8")
        for before, after in [(index_size(old), index_size(new)),
                              (old_size, same_size), (old_size, full_size)]:
            self.assertIn(f"{abs(after-before)/before:.1%}", readme)
            for n in (before, after):
                self.assertIn(f"{n:,}", readme)
        for filename, generated in artifacts():
            with self.subTest(path=filename):
                self.assertEqual((root / filename).read_text(encoding="utf-8"), generated)
                if filename.endswith(".svg"):
                    ET.fromstring(generated)
                    self.assertIn(filename, readme)

    def test_lens_chart_matches_worked_example(self):
        import math
        from tools.proof import lens_chart

        doc = (SKILLS.parent / "docs/examples.md").read_text(encoding="utf-8")
        for focal in (24, 35, 50, 85):
            angle = 2 * math.atan(36 / (2 * focal))
            width = 4 * math.tan(angle / 2)
            for value in (f"{focal} mm", f"{width:.2f} m", f"{math.degrees(angle):.1f}°"):
                self.assertIn(value, lens_chart())
                self.assertIn(value, doc)

    def test_logo_matches_cover(self):
        import xml.etree.ElementTree as ET

        images = SKILLS.parent / "docs/images"
        paths = "{http://www.w3.org/2000/svg}path"
        mark = ET.parse(images / "logo.svg").getroot()
        cover = ET.parse(images / "cover.svg").getroot()
        shapes = [p.attrib for p in mark.iter(paths)]
        self.assertGreater(len(shapes), 0)
        for shape in shapes:
            self.assertIn(shape, [p.attrib for p in cover.iter(paths)])
        self.assertEqual({shape["stroke"] for shape in shapes}, {"#171717", "#c51e2b"})
