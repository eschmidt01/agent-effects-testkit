"""Keep generated-project subprocesses on the checkout under test."""

from __future__ import annotations

import os
from pathlib import Path

import pytest


@pytest.fixture
def checkout_on_path(monkeypatch: pytest.MonkeyPatch) -> None:
    """Preserve the source import path when pytest runs from a temporary project."""
    source = str(Path(__file__).resolve().parents[1] / "src")
    monkeypatch.setenv("PYTHONPATH", source, prepend=os.pathsep)
