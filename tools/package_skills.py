"""Maintainer-only release packaging. Distributions contain Markdown only."""
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]


def build_packages() -> None:
    skills = ROOT / "skills"
    target = ROOT / "packages"
    target.mkdir(exist_ok=True)
    license_text = (ROOT / "LICENSE").read_bytes()
    with ZipFile(target / "adhd-kit-skills.zip", "w") as collection:
        for main in sorted(skills.glob("adhd*/SKILL.md")):
            folder = main.parent
            pages = {}
            for page in sorted(folder.rglob("*.md")):
                if not any(part.startswith(".") for part in page.relative_to(folder).parts):
                    pages[page.relative_to(skills).as_posix()] = page.read_bytes()
            pages[folder.name + "/LICENSE.md"] = license_text
            with ZipFile(target / (folder.name + ".zip"), "w") as single:
                for name, data in pages.items():
                    for archive in (single, collection):
                        info = ZipInfo(name, date_time=(2026, 12, 30, 0, 0, 0))
                        info.create_system = 3
                        info.external_attr = 0o100644 << 16
                        archive.writestr(info, data, compress_type=ZIP_DEFLATED)


if __name__ == "__main__":
    build_packages()
