from __future__ import annotations

import shlex
from pathlib import Path

import pytest
from typer.testing import CliRunner

from agent_effects.cli import app

runner = CliRunner()


def test_init_domain_writes_only_the_new_package(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["init-domain", "refunds"])
    assert result.exit_code == 0, result.output
    package = Path("refunds")
    assert list(tmp_path.iterdir()) == [tmp_path / package]
    assert {p.relative_to(package).as_posix() for p in package.rglob("*") if p.is_file()} == {
        ".gitignore",
        "README.md",
        "__init__.py",
        "agent.py",
        "world.py",
        "scenario.py",
        "test_effects.py",
        "regressions/.gitkeep",
    }
    ignored = (package / ".gitignore").read_text().splitlines()
    assert {".agent-effects/", "__pycache__/", ".pytest_cache/"} <= set(ignored)
    assert "refunds" in (package / "README.md").read_text()
    assert all("example_domain" not in p.read_text() for p in package.iterdir() if p.is_file())
    assert "python -m pytest -q refunds" in result.output


def test_init_domain_quotes_the_literal_pytest_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    parent = Path("project's [red]tests; $HOME") / "tests"
    name = "mail_2" + "x" * 42
    result = runner.invoke(app, ["init-domain", name, "--output", str(parent)])
    assert result.exit_code == 0, result.output
    assert (parent / name / "test_effects.py").is_file()
    assert f"python -m pytest -q {shlex.quote(str(parent / name))}" in result.output


@pytest.mark.parametrize("parent", ["--help", "@conf"])
def test_init_domain_does_not_emit_pytest_flags_or_argument_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, parent: str
) -> None:
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["init-domain", "orders", f"--output={parent}"])
    assert result.exit_code == 0, result.output
    assert f"python -m pytest -q ./{parent}/orders" in result.output


@pytest.mark.parametrize(
    "name",
    [
        "../outside",
        "bad/name",
        r"bad\name",
        "refunds.py",
        "_private",
        "1st",
        "Bad",
        "école",
        "a" * 49,
        "class",
        "asyncio",
        "pytest",
        "agent_effects",
        "annotated_doc",
        "pydantic",
        "typer",
    ],
)
def test_invalid_domain_name_fails_before_creating_the_parent(tmp_path: Path, name: str) -> None:
    result = runner.invoke(app, ["init-domain", name, "--output", str(tmp_path / "new")])
    assert result.exit_code == 2, result.output
    assert "domain name" in result.output.lower()
    assert not list(tmp_path.iterdir())


def test_existing_domain_is_never_merged_or_replaced(tmp_path: Path) -> None:
    package = tmp_path / "orders"
    package.mkdir()
    args = ["init-domain", "orders", "--output", str(tmp_path)]
    result = runner.invoke(app, args)
    assert result.exit_code == 2
    assert "already exists" in result.output
    assert not list(package.iterdir())
    existing = package / "agent.py"
    existing.write_text("unchanged")
    assert runner.invoke(app, [*args, "--force"]).exit_code == 2
    assert runner.invoke(app, args).exit_code == 2
    assert list(package.iterdir()) == [existing]
    assert existing.read_text() == "unchanged"


def test_domain_cannot_shadow_an_application_module(tmp_path: Path) -> None:
    module = tmp_path / "orders.py"
    module.write_text("raise RuntimeError('must never import the application')")
    result = runner.invoke(app, ["init-domain", "orders", "--output", str(tmp_path)])
    assert result.exit_code == 2, result.output
    assert "shadow" in result.output
    assert list(tmp_path.iterdir()) == [module]


def test_domain_generation_rejects_symlinked_paths(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    link = tmp_path / "linked"
    link.symlink_to(outside, target_is_directory=True)
    result = runner.invoke(app, ["init-domain", "orders", "--output", str(link)])
    assert result.exit_code == 2
    assert "symbolic link" in result.output
    assert not list(outside.iterdir())
    target = tmp_path / "orders"
    target.symlink_to(outside / "missing", target_is_directory=True)
    result = runner.invoke(app, ["init-domain", "orders", "--output", str(tmp_path)])
    assert result.exit_code == 2
    assert target.is_symlink()
    assert not list(outside.iterdir())


def test_unwritable_parent_is_a_cli_error(tmp_path: Path) -> None:
    parent = tmp_path / "file"
    parent.write_text("unchanged")
    result = runner.invoke(app, ["init-domain", "orders", "--output", str(parent)])
    assert result.exit_code == 2, result.output
    assert parent.read_text() == "unchanged"
