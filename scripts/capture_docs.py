"""Refresh the synthetic README and sharing images from a local MkDocs build."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Literal

from playwright.sync_api import Browser, sync_playwright

ASSETS = Path(__file__).resolve().parents[1] / "docs" / "assets"
# Show the same title, description and example without interactive site controls.
SHARING_LAYOUT = """
.md-header__inner > :not(.md-logo, .md-header__title), .md-header .md-tabs,
.ae-actions, .ae-guide, .md-footer { display: none; }
.md-header { border: none; }
.md-header__inner { justify-content: center; padding-top: 20px; }
.md-header .md-header__title { flex: none; width: 7rem; }
.md-main__inner, .md-content__inner { margin-block: 0; padding: 0; }
.ae-intro { margin-top: 24px; }
.ae-replay { margin-block: 32px 0; }
"""


def _capture_replay(browser: Browser, home: str, mode: Literal["light", "dark"]) -> None:
    page = browser.new_page(color_scheme=mode, device_scale_factor=2, offline=True)
    for width, prefix in ((1280, "replay"), (390, "replay-mobile")):
        page.set_viewport_size({"width": width, "height": 1200})
        page.goto(home)
        page.locator("#replay").screenshot(
            path=ASSETS / f"{prefix}-{mode}.png", animations="disabled"
        )
    page.close()


def main() -> None:
    """Capture only the checked-in demo and report, with network access disabled."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    site = parser.parse_args().site.resolve()
    home = (site / "index.html").as_uri()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        _capture_replay(browser, home, "light")
        _capture_replay(browser, home, "dark")

        page = browser.new_page(
            viewport={"width": 1280, "height": 640}, color_scheme="dark", offline=True
        )
        page.goto(home)
        page.add_style_tag(content=SHARING_LAYOUT)
        page.screenshot(path=ASSETS / "social-preview.png", animations="disabled")
        page.emulate_media(color_scheme="light")
        page.goto((site / "reports" / "refund-lost-ack.html").as_uri())
        page.locator("main > header").screenshot(path=ASSETS / "failure-report.png")
        browser.close()


if __name__ == "__main__":
    main()
