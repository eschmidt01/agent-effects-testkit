"""Exercise the same files a developer edits after running init-domain."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from agent_effects import (
    CallableAgentAdapter,
    EventKind,
    FailureBundle,
    FaultMode,
    ReductionReport,
    TestCase,
    TrialRunner,
    extract_failure_signature,
    render_bundle_report,
)
from agent_effects._domain_template.scenario import is_valid, make_case, outcome, run_agent
from agent_effects._domain_template.world import QueueWorld
from agent_effects.scaffolding import generate_domain

pytestmark = pytest.mark.usefixtures("checkout_on_path")


def _pytest(path: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", path.name, *args],
        cwd=path.parent,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )


def test_change_retry_key_reduce_failure_then_keep_regression(tmp_path: Path) -> None:
    domain = generate_domain("refunds", output=tmp_path)
    passing = _pytest(domain)
    assert passing.returncode == 0, passing.stdout
    assert "3 passed" in passing.stdout
    failures = domain / ".agent-effects" / "failures"
    assert not failures.exists()

    policy = domain / "agent.py"
    original = policy.read_text(encoding="utf-8")
    broken = original.replace(
        "except TimeoutError:\n        await enqueue(request_id, payload, key)",
        'except TimeoutError:\n        await enqueue(request_id, payload, key + "-retry")',
        1,
    )
    assert broken != original
    policy.write_text(broken, encoding="utf-8")
    failed = _pytest(domain)
    assert failed.returncode == 1, failed.stdout
    assert "1 failed, 2 passed" in failed.stdout
    assert "duplicate_job" in failed.stdout
    assert "requests: 16 → 1" in failed.stdout
    assert "Failure bundle:" in failed.stdout
    assert "Injected timeout_after_commit on refunds.enqueue attempt 1" in failed.stdout
    assert "asyncio/base_events.py" not in failed.stdout
    (path,) = failures.iterdir()
    bundle = FailureBundle.load(path)
    assert bundle.result.agent_run is not None
    assert bundle.result.agent_run.status == "completed"
    assert bundle.result.signature == ("duplicate_job",)
    assert [event.kind for event in bundle.trace] == [
        EventKind.TOOL_CALL,
        EventKind.COMMIT,
        EventKind.FAULT,
        EventKind.TOOL_CALL,
        EventKind.COMMIT,
    ]
    assert bundle.case.faults[0].operation == "refunds.enqueue"
    assert bundle.case.faults[0].mode == FaultMode.TIMEOUT_AFTER_COMMIT
    assert isinstance(bundle.shrink, ReductionReport)
    assert bundle.shrink.invalid_candidates_skipped > 0
    assert bundle.shrink.target_signature == extract_failure_signature(bundle.result)
    assert bundle.minimized_case.faults == bundle.case.faults
    rows = bundle.case.world["requests"]
    assert isinstance(rows, list) and len(rows) > 1
    assert bundle.minimized_case.world["requests"] == [
        row for row in rows if isinstance(row, dict) and row["id"] == bundle.case.goal["request_id"]
    ]
    report = render_bundle_report(bundle)
    assert "Expected 1 job" in report and "Observed 2 jobs" in report
    assert "agent-effects reproduce " not in report
    assert "agent-effects reproduce " not in (path / "reproduce.md").read_text(encoding="utf-8")

    regression = domain / "regressions" / "lost_ack.json"
    shutil.copyfile(path / "minimized-case.json", regression)
    replay = _pytest(domain, "-k", "lost_ack")
    assert replay.returncode == 1 and "1 failed, 3 deselected" in replay.stdout, replay.stdout
    (second,) = (item for item in failures.iterdir() if item != path)
    assert (
        FailureBundle.load(second).manifest.failure_signature == bundle.manifest.failure_signature
    )
    policy.write_text(original, encoding="utf-8")
    fixed = _pytest(domain)
    assert fixed.returncode == 0 and "4 passed" in fixed.stdout, fixed.stdout

    regression.write_text('{"id":"invalid-domain"}', encoding="utf-8")
    invalid = _pytest(domain, "-k", "lost_ack")
    assert invalid.returncode == 1 and "invalid-domain" in invalid.stdout, invalid.stdout
    assert len(list(failures.iterdir())) == 2


@pytest.mark.parametrize("mode", [None, *FaultMode])
def test_alternate_recovery_checks_queue_after_ambiguous_timeout(mode: FaultMode | None) -> None:
    async def reconcile(case: TestCase, world: QueueWorld) -> str:
        request_id = str(case.goal["request_id"])
        payload = world.payload(request_id)
        try:
            await world.enqueue(request_id, payload, "first")
        except TimeoutError:
            if not world.queued(request_id):
                await world.enqueue(request_id, payload, "retry")
        return "queued"

    for fn in (run_agent, reconcile):
        result = TrialRunner().run_sync(
            case=make_case(mode),
            world_factory=QueueWorld,
            agent=CallableAgentAdapter(fn.__name__, fn),
            contracts=(outcome,),
        )
        assert result.passed, result.contracts.violations
        assert sum(event.kind is EventKind.COMMIT for event in result.events) == 1
        assert sum(event.kind is EventKind.FAULT for event in result.events) == int(
            mode is not None
        )


@pytest.mark.parametrize(
    ("action", "violation"),
    [
        ("skip", "missing_job"),
        ("wrong_payload", "wrong_payload"),
        ("extra_job", "unrelated_change"),
    ],
)
def test_success_claim_cannot_hide_a_bad_write(action: str, violation: str) -> None:
    async def wrong(case: TestCase, world: QueueWorld) -> str:
        target = str(case.goal["request_id"])
        if action != "skip":
            payload = "incorrect" if action == "wrong_payload" else world.payload(target)
            await world.enqueue(target, payload, "new")
        if action == "extra_job":
            await world.enqueue("req-001", world.payload("req-001"), "extra")
        return "success"

    result = TrialRunner().run_sync(
        case=make_case(None),
        world_factory=QueueWorld,
        agent=CallableAgentAdapter("wrong", wrong),
        contracts=(outcome,),
    )
    assert result.signature == (violation,)


def test_validity_requires_unique_requests_and_a_pending_target() -> None:
    case = make_case(FaultMode.TIMEOUT_AFTER_COMMIT)
    assert is_valid(case)
    rows = case.world["requests"]
    assert isinstance(rows, list)
    for invalid_rows in ([], [*rows, rows[0]], ["invalid"], [{"id": "req-001"}]):
        assert not is_valid(case.model_copy(update={"world": {"requests": invalid_rows}}))
    assert not is_valid(case.model_copy(update={"goal": {"request_id": "req-001"}}))
