from __future__ import annotations

import re
import struct
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).parents[1]
MARKDOWN_TARGET = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+[^)]*)?\)")
HTML_TARGET = re.compile(r"\b(?:src|srcset)=\"([^\"]+)\"")


def _documentation_files() -> tuple[Path, ...]:
    return (ROOT / "README.md", *sorted((ROOT / "docs").rglob("*.md")))


def _local_targets(path: Path) -> tuple[str, ...]:
    source = path.read_text(encoding="utf-8")
    targets = [*MARKDOWN_TARGET.findall(source), *HTML_TARGET.findall(source)]
    return tuple(
        target
        for target in targets
        if not target.startswith(("#", "http://", "https://", "mailto:"))
    )


def test_documentation_links_and_images_resolve_inside_repository() -> None:
    broken: list[str] = []
    for document in _documentation_files():
        for raw_target in _local_targets(document):
            target = unquote(raw_target.split("#", maxsplit=1)[0].strip("<>"))
            resolved = (document.parent / target).resolve()
            try:
                resolved.relative_to(ROOT)
            except ValueError:
                broken.append(f"{document.relative_to(ROOT)} -> {raw_target} escapes repository")
                continue
            if not resolved.exists():
                broken.append(f"{document.relative_to(ROOT)} -> {raw_target} does not exist")

    assert not broken, "\n".join(broken)


def test_visual_sources_are_environment_neutral_and_finish_cleanly() -> None:
    assets = ROOT / "docs" / "assets"
    sources = (
        assets / "mark.svg",
        ROOT / "docs" / "index.md",
        ROOT / "scripts" / "capture_docs.py",
        assets / "source" / "agent-effects-demo.tape",
    )
    rendered = "\n".join(path.read_text(encoding="utf-8") for path in sources)
    tape = sources[-1].read_text(encoding="utf-8")

    assert "/Users/" not in rendered
    assert "agent-effects-testkit-starter" not in rendered
    assert 'Type "#' not in tape
    assert 'Type "ls .agent-effects/failures/*-report.html"' in tape


def test_docs_styles_use_only_local_system_fonts() -> None:
    stylesheet = (ROOT / "docs" / "stylesheets" / "extra.css").read_text(encoding="utf-8")

    assert "@import" not in stylesheet
    assert "url(" not in stylesheet
    assert "-apple-system" in stylesheet


def test_readme_has_matching_light_and_dark_demo_captures() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assets = ROOT / "docs" / "assets"

    def dimensions(name: str) -> tuple[int, int]:
        with (assets / name).open("rb") as stream:
            header = stream.read(24)
        assert header[:8] == b"\x89PNG\r\n\x1a\n"
        width, height = struct.unpack(">II", header[16:24])
        return width, height

    for prefix in ("replay", "replay-mobile"):
        light, dark = f"{prefix}-light.png", f"{prefix}-dark.png"
        assert light in readme and dark in readme
        width, height = dimensions(light)
        assert dimensions(dark) == (width, height)
        assert (width < height) == (prefix == "replay-mobile")
    assert dimensions("social-preview.png") == (1280, 640)
