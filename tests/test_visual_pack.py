#!/usr/bin/env python3
"""Tests for the Visual pack: design-token lint, asset manifest, CLI, and installer."""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import adhd  # noqa: E402
import contract  # noqa: E402
import memory_store  # noqa: E402
import token_budget  # noqa: E402
import visual_pack  # noqa: E402


def _png(width: int, height: int) -> bytes:
    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">I", 13) + b"IHDR" + struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return sig + ihdr + b"\x00\x00\x00\x00"


def _jpeg(width: int, height: int) -> bytes:
    return (
        b"\xff\xd8"
        + b"\xff\xc0"
        + struct.pack(">H", 17)
        + b"\x08"
        + struct.pack(">HH", height, width)
        + b"\x03"
        + b"\x01\x11\x00\x02\x11\x01\x03\x11\x01"
        + b"\xff\xd9"
    )


def _gif(width: int, height: int) -> bytes:
    return b"GIF89a" + struct.pack("<HH", width, height) + b"\x00\x00\x00"


def _webp_vp8(width: int, height: int) -> bytes:
    payload = (
        b"\x00\x00\x00"
        + b"\x9d\x01\x2a"
        + struct.pack("<HH", width, height)
        + (b"\x00" * 8)
    )
    return b"RIFF" + struct.pack("<I", 4 + 8 + len(payload)) + b"WEBP" + b"VP8 " + struct.pack("<I", len(payload)) + payload


def _webp_vp8l(width: int, height: int) -> bytes:
    bits = (width - 1) | ((height - 1) << 14)
    payload = b"\x2f" + struct.pack("<I", bits) + (b"\x00" * 4)
    return b"RIFF" + struct.pack("<I", 4 + 8 + len(payload)) + b"WEBP" + b"VP8L" + struct.pack("<I", len(payload)) + payload


def _svg(width: int, height: int) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}"></svg>\n'
    )


def _run_cli(argv: list) -> tuple:
    out = io.StringIO()
    err = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = adhd.main(argv)
    return rc, out.getvalue(), err.getvalue()


class TestVisualTokens(unittest.TestCase):
    def test_lint_flags_hardcoded_colors_and_sizes_and_accepts_tokens(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "design-tokens.json").write_text(
                json.dumps(
                    {
                        "colors": {"bg": "#0B0D10", "text": "#F4F4F5"},
                        "type_scale": {"sm": "14px"},
                        "spacing": {"2": "8px"},
                        "radii": {"md": "8px"},
                    }
                ),
                encoding="utf-8",
            )
            (root / "src").mkdir()
            (root / "src" / "good.css").write_text(
                ".a { color: #0B0D10; font-size: 14px; padding: 8px; border-radius: 8px; }\n",
                encoding="utf-8",
            )
            (root / "src" / "bad.css").write_text(
                ".b {\n  color: #ff0000;\n  font-size: 15px;\n  padding: 10px;\n}\n",
                encoding="utf-8",
            )
            (root / "src" / "App.tsx").write_text(
                'export const A = () => <div style={{ color: "#0B0D10", fontSize: 16, padding: "8px" }} />;\n',
                encoding="utf-8",
            )
            (root / "src" / "Icon.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg">'
                '<text fill="#fff" font-size="12">x</text><rect rx="10" /></svg>\n',
                encoding="utf-8",
            )
            (root / "src" / "comments.scss").write_text(
                "// color #123456\n"
                "/* padding: 99px; */\n"
                ".a { color: rgb(11, 13, 16); // padding 100px\n"
                "  margin: 0px 8px; }\n",
                encoding="utf-8",
            )
            (root / "src" / "ignore.css").write_text(
                ".x { color: #ff0000; /* visual-ignore */ }\n",
                encoding="utf-8",
            )

            report = visual_pack.lint_project(root)
            self.assertFalse(report["ok"])
            self.assertGreaterEqual(report["scanned_files"], 5)
            got = {
                (v["path"], v["line"], v["kind"], v["value"])
                for v in report["violations"]
            }
            self.assertIn(("src/bad.css", 2, "color", "#ff0000"), got)
            self.assertIn(("src/bad.css", 3, "size", "15px"), got)
            self.assertIn(("src/bad.css", 4, "size", "10px"), got)
            self.assertIn(("src/App.tsx", 1, "size", "16"), got)
            self.assertIn(("src/Icon.svg", 1, "color", "#fff"), got)
            self.assertIn(("src/Icon.svg", 1, "size", "12"), got)
            self.assertIn(("src/Icon.svg", 1, "size", "10"), got)
            self.assertEqual({p for p, _, _, _ in got if p == "src/good.css"}, set())
            self.assertEqual({p for p, _, _, _ in got if p == "src/comments.scss"}, set())
            self.assertEqual({p for p, _, _, _ in got if p == "src/ignore.css"}, set())
            self.assertEqual(len(got), 7, got)

    def test_lint_accepts_equivalent_color_formats_and_mixed_units(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "design-tokens.json").write_text(
                json.dumps(
                    {
                        "colors": {"ink": "#123456", "danger": "rgba(255, 0, 0, 0.5)"},
                        "type_scale": {"body": "1rem"},
                        "spacing": {"2": "8px"},
                        "radii": {"full": "999px"},
                    }
                ),
                encoding="utf-8",
            )
            (root / "ui.css").write_text(
                ".a { color: #123456; background: rgb(18, 52, 86);"
                " border-color: rgba(255, 0, 0, 0.5); font-size: 1rem;"
                " padding: 8px; border-radius: 999px; }\n",
                encoding="utf-8",
            )
            report = visual_pack.lint_project(root)
            self.assertTrue(report["ok"], report)
            self.assertEqual(report["violations"], [])

    def test_lint_missing_or_malformed_tokens_returns_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            report = visual_pack.lint_project(root)
            self.assertFalse(report["ok"])
            self.assertIn("design-tokens.json", report["error"])
            (root / "design-tokens.json").write_text("{not json", encoding="utf-8")
            report2 = visual_pack.lint_project(root)
            self.assertFalse(report2["ok"])
            self.assertIn("design-tokens.json", report2["error"])

            rc, out, err = _run_cli(["--root", str(root), "visual", "lint"])
            self.assertEqual(rc, 2)
            self.assertIn("design-tokens.json", err)

    def test_visual_init_tokens_verifier_and_pinned_constraint_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rc, out, err = _run_cli(["--root", str(root), "visual", "init"])
            self.assertEqual(rc, 0, out + err)
            tokens_path = root / "design-tokens.json"
            self.assertTrue(tokens_path.exists())
            tokens = json.loads(tokens_path.read_text(encoding="utf-8"))
            for key in ("colors", "type_scale", "spacing", "radii"):
                self.assertIn(key, tokens)
                self.assertTrue(tokens[key])

            verifiers = json.loads((root / ".adhd" / "verifiers.json").read_text(encoding="utf-8"))
            self.assertIn("visual_tokens", verifiers)
            cmd = verifiers["visual_tokens"]["cmd"]
            self.assertTrue(any(str(part).endswith("visual_pack.py") for part in cmd))
            self.assertIn("lint", cmd)

            items, warnings = memory_store.load_effective_items(root / ".adhd")
            self.assertEqual(warnings, [])
            constraints = [
                i
                for i in items
                if i.get("kind") == "constraint" and "design-tokens" in i.get("tags", [])
            ]
            self.assertEqual(len(constraints), 1)
            self.assertTrue(constraints[0].get("pinned"))

            # Existing tokens are preserved on re-init; constraint is not duplicated.
            custom = dict(tokens)
            custom["colors"] = {"brand": "#ABCDEF"}
            tokens_path.write_text(json.dumps(custom), encoding="utf-8")
            rc2, _, _ = _run_cli(["--root", str(root), "visual", "init"])
            self.assertEqual(rc2, 0)
            self.assertEqual(
                json.loads(tokens_path.read_text(encoding="utf-8"))["colors"],
                {"brand": "#ABCDEF"},
            )
            items2, _ = memory_store.load_effective_items(root / ".adhd")
            constraints2 = [
                i
                for i in items2
                if i.get("kind") == "constraint" and "design-tokens" in i.get("tags", [])
            ]
            self.assertEqual(len(constraints2), 1)

            # --force restores the starter tokens.
            rc3, _, _ = _run_cli(["--root", str(root), "visual", "init", "--force"])
            self.assertEqual(rc3, 0)
            self.assertNotEqual(
                json.loads(tokens_path.read_text(encoding="utf-8"))["colors"],
                {"brand": "#ABCDEF"},
            )

    def test_contract_check_enforces_visual_tokens_verifier(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            css = root / "src" / "app.css"
            css.write_text(".ok { color: #0B0D10; font-size: 14px; }\n", encoding="utf-8")
            self.assertEqual(_run_cli(["--root", str(root), "visual", "init"])[0], 0)
            self.assertIn("visual_tokens", contract.detect_verifiers(root))
            adhd_dir = root / ".adhd"
            item = contract.add_contract_item(
                adhd_dir, "UI uses design tokens", verify=["visual_tokens"], effort="low"
            )
            res = contract.run_check(root, adhd_dir, item_id=item["id"])
            self.assertTrue(res["ok"], res)
            saved = contract.load_contract(adhd_dir)[0]
            self.assertTrue(saved["passes"])

            css.write_text(".ok { color: #ff0000; font-size: 14px; }\n", encoding="utf-8")
            bad = contract.run_check(root, adhd_dir, item_id=item["id"])
            self.assertFalse(bad["ok"])
            self.assertFalse(contract.load_contract(adhd_dir)[0]["passes"])
            self.assertTrue(
                any("ff0000" in str(r.get("text", "")) for r in bad["items"][0]["runs"])
            )


class TestVisualManifest(unittest.TestCase):
    def test_manifest_records_dimensions_hashes_and_preserves_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            assets = root / "assets"
            assets.mkdir()
            png_bytes = _png(640, 480)
            jpg_bytes = _jpeg(64, 48)
            gif_bytes = _gif(32, 16)
            (assets / "logo.png").write_bytes(png_bytes)
            (assets / "photo.jpg").write_bytes(jpg_bytes)
            (assets / "pixel.gif").write_bytes(gif_bytes)
            (assets / "art.webp").write_bytes(_webp_vp8(320, 240))
            (assets / "alpha.webp").write_bytes(_webp_vp8l(64, 32))
            (assets / "mark.svg").write_text(_svg(120, 80), encoding="utf-8")
            (assets / "viewbox.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 180"></svg>',
                encoding="utf-8",
            )
            (assets / "notes.txt").write_text("not an asset\n", encoding="utf-8")
            hidden = root / ".hidden"
            hidden.mkdir()
            (hidden / "secret.png").write_bytes(png_bytes)

            rc, out, err = _run_cli(["--root", str(root), "visual", "manifest"])
            self.assertEqual(rc, 0, out + err)
            manifest_path = root / ".adhd" / "asset-manifest.json"
            self.assertTrue(manifest_path.exists())
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            entries = {e["path"]: e for e in manifest["assets"]}
            self.assertEqual(
                sorted(entries),
                [
                    "assets/alpha.webp",
                    "assets/art.webp",
                    "assets/logo.png",
                    "assets/mark.svg",
                    "assets/photo.jpg",
                    "assets/pixel.gif",
                    "assets/viewbox.svg",
                ],
            )

            logo = entries["assets/logo.png"]
            self.assertEqual(logo["sha256"], hashlib.sha256(png_bytes).hexdigest())
            self.assertEqual(logo["bytes"], len(png_bytes))
            self.assertEqual((logo["format"], logo["width"], logo["height"]), ("png", 640, 480))
            self.assertEqual(logo["purpose"], "")
            self.assertEqual(logo["source"], "")
            self.assertEqual(logo["license"], "")

            photo = entries["assets/photo.jpg"]
            self.assertEqual((photo["format"], photo["width"], photo["height"]), ("jpeg", 64, 48))
            pixel = entries["assets/pixel.gif"]
            self.assertEqual((pixel["format"], pixel["width"], pixel["height"]), ("gif", 32, 16))
            art = entries["assets/art.webp"]
            self.assertEqual((art["format"], art["width"], art["height"]), ("webp", 320, 240))
            alpha = entries["assets/alpha.webp"]
            self.assertEqual((alpha["format"], alpha["width"], alpha["height"]), ("webp", 64, 32))
            mark = entries["assets/mark.svg"]
            self.assertEqual((mark["format"], mark["width"], mark["height"]), ("svg", 120, 80))
            vb = entries["assets/viewbox.svg"]
            self.assertEqual((vb["format"], vb["width"], vb["height"]), ("svg", 320, 180))

            verifiers = json.loads((root / ".adhd" / "verifiers.json").read_text(encoding="utf-8"))
            self.assertIn("visual_assets", verifiers)
            self.assertIn("verify", verifiers["visual_assets"]["cmd"])

            # Preserve editable metadata and deterministic output across regenerations.
            logo["purpose"] = "Primary logo"
            logo["source"] = "in-house"
            logo["license"] = "MIT"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            first_after_meta = None
            for _ in range(2):
                rc2, _, _ = _run_cli(["--root", str(root), "visual", "manifest"])
                self.assertEqual(rc2, 0)
                raw = manifest_path.read_text(encoding="utf-8")
                if first_after_meta is None:
                    first_after_meta = raw
                else:
                    self.assertEqual(raw, first_after_meta)
            refreshed = json.loads(manifest_path.read_text(encoding="utf-8"))
            logo2 = {e["path"]: e for e in refreshed["assets"]}["assets/logo.png"]
            self.assertEqual(logo2["purpose"], "Primary logo")
            self.assertEqual(logo2["source"], "in-house")
            self.assertEqual(logo2["license"], "MIT")

    def test_verify_detects_missing_changed_and_new_assets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "assets").mkdir()
            a = root / "assets" / "a.png"
            a.write_bytes(_png(10, 10))
            self.assertEqual(_run_cli(["--root", str(root), "visual", "manifest"])[0], 0)

            rc, out, err = _run_cli(["--root", str(root), "visual", "verify"])
            self.assertEqual(rc, 0, out + err)
            self.assertIn("PASS", out)

            new_asset = root / "assets" / "new.png"
            new_asset.write_bytes(_png(20, 20))
            rep = visual_pack.verify_manifest(root)
            self.assertFalse(rep["ok"])
            self.assertEqual(rep["new"], ["assets/new.png"])
            self.assertEqual(_run_cli(["--root", str(root), "visual", "verify"])[0], 1)
            new_asset.unlink()

            a.write_bytes(_png(11, 11))
            rep2 = visual_pack.verify_manifest(root)
            self.assertFalse(rep2["ok"])
            self.assertEqual(rep2["changed"], ["assets/a.png"])
            self.assertEqual(_run_cli(["--root", str(root), "visual", "verify"])[0], 1)

            a.unlink()
            rep3 = visual_pack.verify_manifest(root)
            self.assertFalse(rep3["ok"])
            self.assertEqual(rep3["missing"], ["assets/a.png"])
            self.assertEqual(_run_cli(["--root", str(root), "visual", "verify"])[0], 1)

    def test_contract_check_enforces_visual_assets_verifier(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "assets").mkdir()
            img = root / "assets" / "hero.png"
            img.write_bytes(_png(4, 4))
            self.assertEqual(_run_cli(["--root", str(root), "visual", "manifest"])[0], 0)
            adhd_dir = root / ".adhd"
            item = contract.add_contract_item(
                adhd_dir, "Assets match manifest", verify=["visual_assets"], effort="low"
            )
            self.assertTrue(contract.run_check(root, adhd_dir, item_id=item["id"])["ok"])
            img.write_bytes(_png(5, 5))
            res = contract.run_check(root, adhd_dir, item_id=item["id"])
            self.assertFalse(res["ok"])
            self.assertTrue(any("CHANGED" in str(r.get("text", "")) for r in res["items"][0]["runs"]))


class TestVisualPackaging(unittest.TestCase):
    def test_version_skill_surface_and_installer_packs(self) -> None:
        self.assertEqual(adhd.VERSION, "2.0.0")
        rc, out, _ = _run_cli(["--version"])
        self.assertEqual(rc, 0)
        self.assertIn("2.0.0", out)

        surface = token_budget.audit_startup_surface(REPO_ROOT, skills_dir=REPO_ROOT / "skills")
        self.assertTrue(surface["ok"], surface)
        self.assertLessEqual(int(surface["skills_startup_tokens"]), 350)
        self.assertLessEqual(int(surface["total_startup_tokens"]), 1000)
        skill_dirs = sorted(p.name for p in (REPO_ROOT / "skills").iterdir() if p.is_dir())
        self.assertIn("adhd-visual", skill_dirs)
        for folder in (REPO_ROOT / "skills").iterdir():
            if folder.is_dir():
                audit = token_budget.audit_skills_dir(REPO_ROOT / "skills", prefix=folder.name)
                self.assertTrue(audit["ok"], audit)

        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            res = subprocess.run(
                [
                    "bash",
                    str(REPO_ROOT / "install.sh"),
                    "--target",
                    "all",
                    "--scope",
                    "project",
                    "--pack",
                    "visual",
                    "--dir",
                    str(project),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertTrue((project / ".claude" / "skills" / "adhd-visual" / "SKILL.md").exists())
            self.assertTrue((project / ".agents" / "skills" / "adhd-visual" / "SKILL.md").exists())
            self.assertFalse((project / ".claude" / "skills" / "adhd-code").exists())
            self.assertTrue((project / ".cursor" / "rules" / "adhd-visual.mdc").exists())
            self.assertFalse((project / ".cursor" / "rules" / "adhd-code.mdc").exists())
            self.assertTrue((project / ".adhd" / "bin" / "visual_pack.py").exists())

        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            res = subprocess.run(
                [
                    "bash",
                    str(REPO_ROOT / "install.sh"),
                    "--target",
                    "all",
                    "--scope",
                    "project",
                    "--pack",
                    "all",
                    "--dir",
                    str(project),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertTrue((project / ".claude" / "skills" / "adhd-code" / "SKILL.md").exists())
            self.assertTrue((project / ".claude" / "skills" / "adhd-visual" / "SKILL.md").exists())
            self.assertTrue((project / ".cursor" / "rules" / "adhd-code.mdc").exists())
            self.assertTrue((project / ".cursor" / "rules" / "adhd-visual.mdc").exists())

            uninst = subprocess.run(
                [
                    "bash",
                    str(REPO_ROOT / "install.sh"),
                    "--target",
                    "cursor",
                    "--scope",
                    "project",
                    "--dir",
                    str(project),
                    "--uninstall",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=False,
            )
            self.assertEqual(uninst.returncode, 0, uninst.stdout + uninst.stderr)
            self.assertFalse((project / ".cursor" / "rules" / "adhd-visual.mdc").exists())
            self.assertFalse((project / ".cursor" / "rules" / "adhd-code.mdc").exists())


if __name__ == "__main__":
    unittest.main()
