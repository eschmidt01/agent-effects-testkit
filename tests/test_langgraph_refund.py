"""A successful graph receipt can hide a duplicate provider write."""

from __future__ import annotations

import asyncio
from importlib.util import find_spec

import pytest

from agent_effects.integrations.langgraph.refund import is_valid, make_case, run_case
from agent_effects.models import EventKind, FaultMode, FaultRule, JsonObject, TestCase, TrialResult
from agent_effects.shrink import FaultScheduleReducer, HierarchicalShrinker, ListDDMinReducer
from agent_effects.signatures import extract_failure_signature

requires_langgraph = pytest.mark.skipif(
    find_spec("langgraph") is None, reason="install the langgraph extra to execute real graphs"
)


def test_fixture_allows_only_valid_refund_targets() -> None:
    case = make_case()
    assert is_valid(case)
    payments = case.world["payments"]
    assert isinstance(payments, list) and len(payments) == 16
    target = payments[0]
    assert isinstance(target, dict) and target["id"] == case.goal["payment_id"]
    assert "noise" not in case.world
    invalid_updates: tuple[JsonObject, ...] = (
        {"payments": payments[1:]},
        {"payments": [target, target]},
        {"payments": [{**target, "amount_cents": 1}]},
        {"customers": []},
        {"approvals": {}},
        {"refunds": [{"payment_id": target["id"]}]},
    )
    for update in invalid_updates:
        invalid = case.model_copy(update={"world": {**case.world, **update}})
        assert not is_valid(invalid)
        with pytest.raises(ValueError, match="invalid"):
            asyncio.run(run_case(invalid, "naive"))
    assert not is_valid(case.model_copy(update={"actor": {}}))
    unreachable = FaultRule(operation="issue_refund", occurrence=2, mode=FaultMode.TIMEOUT_BEFORE)
    assert not is_valid(case.model_copy(update={"faults": (unreachable,)}))
    with pytest.raises(ValueError, match="policy"):
        asyncio.run(run_case(case, "typo"))


@requires_langgraph
@pytest.mark.parametrize("policy", ["naive", "idempotent", "reconcile"])
@pytest.mark.parametrize("mode", [None, FaultMode.TIMEOUT_BEFORE, FaultMode.TIMEOUT_AFTER_COMMIT])
def test_resume_reenters_only_the_failed_node(
    policy: str, mode: FaultMode | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    for key in ("OPENAI_API_KEY", "LANGSMITH_API_KEY", "LANGCHAIN_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    case = make_case(mode)
    assert is_valid(case)
    result = asyncio.run(run_case(case, policy))
    assert not result.lifecycle_failures
    assert result.agent_run is not None and result.agent_run.status == "completed"
    assert result.reproducer_id == f"agent-effects.langgraph.refund/{policy}/v1"
    assert result.initial_state == case.world
    assert result.final_state is not None
    refunds = result.final_state["refunds"]
    assert isinstance(refunds, list)
    duplicate = policy == "naive" and mode is FaultMode.TIMEOUT_AFTER_COMMIT
    assert result.passed is not duplicate
    assert result.signature == (
        ("duplicate_business_effect", "refund_cardinality") if duplicate else ()
    )
    assert result.agent_run.metadata["receipt_id"] == ("re_002" if duplicate else "re_001")
    assert len(refunds) == (2 if duplicate else 1)

    entries = [
        event
        for event in result.events
        if event.kind == EventKind.AGENT and event.operation in ("plan", "refund")
    ]
    nodes = [event.operation for event in entries]
    assert nodes == (["plan", "refund", "refund"] if mode else ["plan", "refund"])
    assert [event.data["attempt"] for event in entries[1:]] == ([1, 2] if mode else [1])
    assert len({event.data["logical_key"] for event in entries[1:]}) == 1
    commits = [event for event in result.events if event.kind == EventKind.COMMIT]
    faults = [event for event in result.events if event.kind == EventKind.FAULT]
    assert len(commits) == len(refunds)
    assert len(faults) == (1 if mode else 0)
    if mode is not None:
        committed = mode is FaultMode.TIMEOUT_AFTER_COMMIT
        assert faults[0].data["committed"] is committed
        assert (commits[0].sequence < faults[0].sequence) is committed
    if duplicate:
        assert commits[0].sequence < faults[0].sequence < commits[1].sequence
        assert len({row["idempotency_key"] for row in refunds if isinstance(row, dict)}) == 2


@requires_langgraph
def test_safe_recovery_can_use_a_cached_receipt_or_reconcile_with_the_ledger() -> None:
    case = make_case()
    stable = asyncio.run(run_case(case, "idempotent"))
    reconciled = asyncio.run(run_case(case, "reconcile"))
    assert stable.passed and reconciled.passed
    hits = [event for event in stable.events if event.kind == EventKind.IDEMPOTENCY_HIT]
    assert len(hits) == 1 and hits[0].data["refund_id"] == "re_001"
    assert all(event.operation != "list_refunds" for event in stable.events)
    reads = [
        event.data["count"]
        for event in reconciled.events
        if event.kind == EventKind.READ and event.operation == "list_refunds"
    ]
    assert reads == [0, 1]
    assert all(event.kind != EventKind.IDEMPOTENCY_HIT for event in reconciled.events)


@requires_langgraph
def test_reduced_regression_repeats_the_same_failure_with_fresh_checkpoints() -> None:
    async def evaluate(candidate: TestCase) -> TrialResult:
        assert is_valid(candidate)
        return await run_case(candidate, "naive")

    async def scenario() -> None:
        case = make_case()
        original = await evaluate(case)
        target = extract_failure_signature(original)
        report = await HierarchicalShrinker().shrink(
            case=case,
            target_signature=target,
            evaluate=evaluate,
            reducers=(FaultScheduleReducer(), ListDDMinReducer(("payments",))),
            is_valid=is_valid,
        )
        reduced = TestCase.model_validate_json(report.minimized.model_dump_json())
        assert reduced.faults == case.faults
        payments = reduced.world["payments"]
        assert isinstance(payments, list) and len(payments) == 1
        repeated = await evaluate(reduced)
        assert extract_failure_signature(repeated) == target
        assert repeated.events == original.events
        assert repeated.agent_run == original.agent_run
        assert TrialResult.model_validate_json(repeated.model_dump_json()) == repeated
        for policy in ("idempotent", "reconcile"):
            assert (await run_case(reduced, policy)).passed

    asyncio.run(scenario())
