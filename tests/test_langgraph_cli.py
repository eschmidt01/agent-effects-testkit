"""Check the LangGraph comparison as a terminal command and a CI interface."""

from __future__ import annotations

import json
from importlib.util import find_spec
from pathlib import Path

import pytest
from rich.text import Text
from typer.testing import CliRunner

from agent_effects.artifacts import FailureBundle
from agent_effects.cli import app
from agent_effects.integrations import langgraph
from agent_effects.models import (
    ContractReport,
    FailureCategory,
    FailureStage,
    LifecycleFailure,
    TestCase,
    TrialResult,
)

runner = CliRunner()
requires_langgraph = pytest.mark.skipif(
    find_spec("langgraph") is None, reason="install the langgraph extra to execute real graphs"
)


@pytest.mark.parametrize(("flag", "value"), [("--agent", "bogus"), ("--fault", "timeout")])
def test_invalid_options_are_rejected_before_loading_the_extra(flag: str, value: str) -> None:
    result = runner.invoke(app, ["langgraph", flag, value])
    assert result.exit_code == 2
    assert flag in Text.from_ansi(result.stderr).plain


def test_help_and_missing_extra(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def missing() -> None:
        raise langgraph.ReplayError("Install agent-effects-testkit[langgraph]")

    monkeypatch.setattr(langgraph, "require_langgraph", missing)
    help_text = runner.invoke(app, ["langgraph", "--help"])
    assert help_text.exit_code == 0
    assert "checkpoint" in help_text.stdout.lower()
    result = runner.invoke(app, ["langgraph", "--json", "--output", str(tmp_path)])
    assert result.exit_code == 2
    assert result.stdout == ""
    assert "agent-effects-testkit[langgraph]" in result.stderr
    assert not list(tmp_path.iterdir())


def test_infrastructure_failure_does_not_invent_a_receipt_or_count(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from agent_effects.integrations.langgraph import demo

    async def broken(case: TestCase, policy: str) -> TrialResult:
        return TrialResult(
            case=case,
            agent_name=f"langgraph-{policy}",
            agent_run=None,
            initial_state=None,
            final_state=None,
            events=(),
            contracts=ContractReport(passed=False),
            lifecycle_failures=(
                LifecycleFailure(
                    stage=FailureStage.WORLD_CREATION,
                    category=FailureCategory.INFRASTRUCTURE,
                    exception_type="RuntimeError",
                    message="fixture unavailable",
                    primary=True,
                ),
            ),
            elapsed_ms=0,
        )

    monkeypatch.setattr(langgraph, "require_langgraph", lambda: None)
    monkeypatch.setattr(demo, "run_case", broken)
    args = ["langgraph", "--agent", "naive", "--output", str(tmp_path)]
    result = runner.invoke(app, [*args, "--json"])
    assert result.exit_code == 1
    row = json.loads(result.stdout)["results"][0]
    assert row["passed"] is False
    for key in (
        "plan_entries",
        "refund_entries",
        "commits",
        "refunds",
        "receipt_id",
        "reduced_payments",
    ):
        assert row[key] is None
    assert row["error"]["stage"] == "world_creation"
    assert FailureBundle.load(Path(row["bundle"])).shrink is None
    human = runner.invoke(app, args)
    assert human.exit_code == 1
    assert "fixture unavailable" in human.stdout
    assert "observed" not in human.stdout.lower()


@requires_langgraph
def test_default_comparison_produces_a_replayable_failure_and_report(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["langgraph", "--json", "--report"], color=True)
    assert result.exit_code == 1, result.output
    assert "\x1b" not in result.stdout
    payload = json.loads(result.stdout)
    assert payload["fault"] == "timeout_after_commit"
    assert payload["passed"] is False
    rows = payload["results"]
    assert [row["agent"] for row in rows] == ["naive", "idempotent", "reconcile"]
    assert [row["passed"] for row in rows] == [False, True, True]
    assert [row["commits"] for row in rows] == [2, 1, 1]
    assert [row["refunds"] for row in rows] == [2, 1, 1]
    assert [row["receipt_id"] for row in rows] == ["re_002", "re_001", "re_001"]
    assert all(row["plan_entries"] == 1 and row["refund_entries"] == 2 for row in rows)
    assert all(row["error"] is None for row in rows)
    assert all(row["bundle"] is None and row["report"] is None for row in rows[1:])
    failed = rows[0]
    assert failed["payments"] == 16 and failed["reduced_payments"] == 1
    assert failed["signature"] == ["duplicate_business_effect", "refund_cardinality"]
    bundle = FailureBundle.load(Path(failed["bundle"]))
    assert bundle.minimized_case.world["payments"] != bundle.case.world["payments"]
    assert "Observed 2 refunds" in Path(failed["report"]).read_text(encoding="utf-8")
    assert runner.invoke(app, ["reproduce", failed["bundle"]]).exit_code == 0


@requires_langgraph
@pytest.mark.parametrize("fault", ["none", "timeout_before"])
def test_control_runs_leave_no_artifacts(tmp_path: Path, fault: str) -> None:
    result = runner.invoke(
        app, ["langgraph", "--fault", fault, "--report", "--output", str(tmp_path), "--json"]
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["passed"] is True
    assert len(payload["results"]) == 3
    for row in payload["results"]:
        assert row["refund_entries"] == (1 if fault == "none" else 2)
        assert row["commits"] == row["refunds"] == 1
    assert not list(tmp_path.iterdir())


@requires_langgraph
def test_readable_comparison_and_safe_single_agent(tmp_path: Path) -> None:
    args = ["langgraph", "--output", str(tmp_path)]
    result = runner.invoke(app, [*args, "--report"])
    assert result.exit_code == 1, result.output
    for label in (
        "naive",
        "idempotent",
        "reconcile",
        "re_002",
        "FAIL",
        "PASS",
        "16 payments",
        "report:",
    ):
        assert label in result.stdout
    safe = runner.invoke(app, [*args, "--agent", "reconcile"])
    assert safe.exit_code == 0, safe.output
    assert "PASS" in safe.stdout and "naive" not in safe.stdout


FIXTURES = Path(__file__).parent / "fixtures" / "failure_bundles"


@pytest.mark.parametrize(
    ("name", "extra", "message"),
    [
        ("refund-lost-ack", [], "LangGraph refund"),
        ("langgraph-replay", ["--fault", "none"], "saved fault"),
        ("langgraph-replay", ["--output", str(FIXTURES / "langgraph-replay")], "outside"),
    ],
)
def test_bundle_selection_fails_closed_before_execution(
    name: str, extra: list[str], message: str
) -> None:
    result = runner.invoke(app, ["langgraph", "--from-bundle", str(FIXTURES / name), *extra])
    assert result.exit_code == 2
    assert message in Text.from_ansi(result.stderr).plain


def test_tampered_regression_is_never_run(tmp_path: Path) -> None:
    import shutil

    bundle = shutil.copytree(FIXTURES / "langgraph-replay", tmp_path / "input")
    (bundle / "minimized-case.json").write_text("{}", encoding="utf-8")
    result = runner.invoke(app, ["langgraph", "--from-bundle", str(bundle)])
    assert result.exit_code == 2
    assert "minimized-case.json" in Text.from_ansi(result.stderr).plain


@requires_langgraph
@pytest.mark.parametrize("policy", ["idempotent", "reconcile"])
def test_verify_repair_against_saved_one_payment_case(policy: str, tmp_path: Path) -> None:
    bundle = FIXTURES / "langgraph-replay"
    args = ["langgraph", "--from-bundle", str(bundle), "--agent", policy, "--json"]
    result = runner.invoke(app, [*args, "--output", str(tmp_path)])
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert data["fault"] == "timeout_after_commit"
    (row,) = data["results"]
    assert row["agent"] == policy
    assert row["payments"] == row["commits"] == row["refunds"] == 1
    assert row["refund_entries"] == 2
    assert row["passed"] and not list(tmp_path.iterdir())
    human = runner.invoke(app, args[:-1])
    assert human.exit_code == 0
    assert "Saved case: langgraph-refund (1 payment)" in human.stdout
