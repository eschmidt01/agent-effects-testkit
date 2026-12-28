"""Regenerate the public synthetic reports from their verified bundle fixtures."""

from __future__ import annotations

from pathlib import Path

from agent_effects.artifacts import FailureBundle
from agent_effects.report import write_bundle_report

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "failure_bundles"


def main() -> int:
    """Render only the explicitly reviewed examples, without executing any graph."""
    for name in ("refund-lost-ack", "langgraph-replay"):
        bundle = FailureBundle.load(FIXTURES / name)
        path = write_bundle_report(bundle, ROOT / "docs" / "reports" / f"{name}.html")
        print(path.relative_to(ROOT).as_posix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
