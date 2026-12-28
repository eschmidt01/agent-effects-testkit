"""Smoke-test the built MkDocs demo and report links without network access."""

from __future__ import annotations

import argparse
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

HOME = "index.html"
GUIDE = "LANGGRAPH/index.html"
REPORT = "reports/langgraph-replay.html"
BUTTONS = {HOME: {GUIDE, REPORT}, GUIDE: {HOME, REPORT}}
FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/failure_bundles/langgraph-replay"


class _Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: set[str] = set()
        self.buttons: set[str] = set()
        self.ids: set[str] = set()
        self.labels: set[str] = set()
        self.controls: dict[str, str] = {}
        self.checked: list[str] = []
        self.receipts: dict[str, set[str]] = {}
        self._spans: list[tuple[str, bool]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        props = {key: value or "" for key, value in attrs}
        identifier = props.get("id", "")
        classes = props.get("class", "").split()
        if identifier:
            self.ids.add(identifier)
        self.links.update(props[key] for key in ("href", "src") if key in props)
        if tag == "a" and "md-button" in classes:
            self.buttons.add(props.get("href", ""))
        if tag == "label" and "for" in props:
            self.labels.add(props["for"])
        if tag == "input" and props.get("name") == "policy" and props.get("type") == "radio":
            self.controls[identifier] = props.get("aria-controls", "")
            if "checked" in props:
                self.checked.append(identifier)
        if tag == "span":
            self._spans.append((identifier, "ae-ledger" in classes))

    def handle_endtag(self, tag: str) -> None:
        if tag == "span" and self._spans:
            self._spans.pop()

    def handle_data(self, data: str) -> None:
        # Check the displayed ledger alone. Explanatory prose may cite other IDs.
        if len(self._spans) >= 2 and self._spans[-1][1]:
            panel_id = self._spans[-2][0]
            self.receipts.setdefault(panel_id, set()).update(re.findall(r"\bre_\d+\b", data))


def _check_policies(page: _Page) -> None:
    refunds = json.loads((FIXTURE / "final-world.json").read_text(encoding="utf-8"))["refunds"]
    first, second = (row["id"] for row in refunds)
    expected = {"naive": {first, second}, "stable": {first}, "reconcile": {first}}
    if page.checked != ["naive"] or page.controls.keys() != expected.keys():
        raise ValueError("Home must offer three policies with only the naive retry selected")
    for policy, receipts in expected.items():
        target = page.controls[policy]
        if policy not in page.labels or target != f"{policy}-result":
            raise ValueError(f"Missing label or incorrect aria-controls for {policy}")
        if page.receipts.get(target) != receipts:
            raise ValueError(f"{target} must show receipts {sorted(receipts)}")


def main() -> None:
    """Check links in the published demo, including raw HTML that MkDocs skips."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    site = parser.parse_args().site.resolve()
    for name in (HOME, GUIDE, REPORT, "reports/refund-lost-ack.html"):
        source = site / name
        page = _Page()
        page.feed(source.read_text(encoding="utf-8"))
        page.close()
        if name == HOME:
            _check_policies(page)
        if name.startswith("reports/") and not {"timeline", "state-diff", "reduction"} <= page.ids:
            raise ValueError(f"{name} is missing report sections")

        buttons = set()
        for link in sorted(page.links):
            url = urlsplit(link)
            if url.scheme or url.netloc:
                continue
            target = (source.parent / unquote(url.path)).resolve() if url.path else source
            if target.is_dir():
                target /= "index.html"
            if not target.is_relative_to(site) or not target.is_file():
                raise ValueError(f"{name} has a broken local link to {link!r}")
            if target == source and url.fragment and unquote(url.fragment) not in page.ids:
                raise ValueError(f"{name} has a missing anchor for {link!r}")
            if link in page.buttons:
                buttons.add(target.relative_to(site).as_posix())
        missing = BUTTONS.get(name, set()) - buttons
        if missing:
            raise ValueError(f"{name} needs buttons linking to {sorted(missing)}")
    print("Verified local demo links, report pages and all three recovery policies.")


if __name__ == "__main__":
    main()
