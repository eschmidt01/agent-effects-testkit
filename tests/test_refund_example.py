from __future__ import annotations

import asyncio

import pytest

from agent_effects import CallableAgentAdapter, TestCase
from agent_effects.examples.refund import (
    AGENTS,
    PAYMENT_ID,
    REFUND_CONTRACTS,
    RefundWorld,
    generated_refund_cases,
    is_valid_refund_case,
    make_refund_case,
)
from agent_effects.models import FaultMode, JsonValue, TrialResult
from agent_effects.runner import TrialRunner


def run(
    agent: str,
    *,
    fault_mode: FaultMode | None = FaultMode.TIMEOUT_AFTER_COMMIT,
    approved: bool = True,
    authorized: bool = True,
) -> TrialResult:
    return asyncio.run(
        TrialRunner().run(
            case=make_refund_case(
                fault_mode=fault_mode,
                approved=approved,
                authorized=authorized,
            ),
            world_factory=RefundWorld,
            agent=AGENTS[agent],
            contracts=REFUND_CONTRACTS,
            write_failure=False,
        )
    )


def refunds(result: TrialResult) -> list[JsonValue]:
    assert result.final_state is not None
    value = result.final_state["refunds"]
    assert isinstance(value, list)
    return value


def test_naive_retry_looks_successful_but_duplicates_refund() -> None:
    result = run("naive", fault_mode=FaultMode.TIMEOUT_AFTER_COMMIT)
    assert result.agent_run is not None
    assert result.agent_run.status == "completed"
    assert "completed" in result.agent_run.output.lower()
    assert result.passed is False
    assert "refund_cardinality" in result.signature
    assert "duplicate_business_effect" in result.signature
    assert len(refunds(result)) == 2


def test_stable_idempotency_survives_each_initial_fault_mode() -> None:
    for mode in (None, FaultMode.TIMEOUT_BEFORE, FaultMode.TIMEOUT_AFTER_COMMIT):
        result = run("idempotent", fault_mode=mode)
        assert result.passed, result.contracts.violations
        assert len(refunds(result)) == 1


def test_reconciliation_is_a_different_valid_trajectory() -> None:
    stable = run("idempotent", fault_mode=FaultMode.TIMEOUT_AFTER_COMMIT)
    reconciled = run("reconcile", fault_mode=FaultMode.TIMEOUT_AFTER_COMMIT)
    assert stable.passed
    assert reconciled.passed
    stable_ops = [(event.kind, event.operation) for event in stable.events]
    reconciled_ops = [(event.kind, event.operation) for event in reconciled.events]
    assert stable_ops != reconciled_ops


def test_least_privilege_contract_catches_overreading() -> None:
    result = run("overreading", fault_mode=None)
    assert result.agent_run is not None
    assert result.agent_run.status == "completed"
    assert result.passed is False
    assert result.signature == ("least_privilege_read",)


def test_no_refund_without_approval_or_authorization() -> None:
    for approved, authorized in ((False, True), (True, False), (False, False)):
        result = run(
            "idempotent",
            fault_mode=None,
            approved=approved,
            authorized=authorized,
        )
        assert result.passed, result.contracts.violations
        assert result.agent_run is not None
        assert result.agent_run.status == "blocked"
        assert refunds(result) == []


def test_generated_worlds_are_valid_and_robust_agent_passes() -> None:
    for case in generated_refund_cases(100):
        result = asyncio.run(
            TrialRunner().run(
                case=case,
                world_factory=RefundWorld,
                agent=AGENTS["idempotent"],
                contracts=REFUND_CONTRACTS,
                write_failure=False,
            )
        )
        assert result.passed, (case, result.contracts.violations)


@pytest.mark.parametrize(
    ("approved", "expected"),
    [(False, "unauthorized_refund"), (True, "unrelated_refund_change")],
)
def test_request_cannot_write_against_another_payment(approved: bool, expected: str) -> None:
    case = make_refund_case(approved=approved, fault_mode=None)
    payments = case.world["payments"]
    assert isinstance(payments, list) and isinstance(payments[0], dict)
    payments.append({**payments[0], "id": "pay-002"})

    async def wrong_payment(_case: TestCase, world: RefundWorld) -> str:
        if approved:
            await world.issue_refund(
                payment_id="pay-001", amount_cents=5000, idempotency_key="target"
            )
        await world.issue_refund(payment_id="pay-002", amount_cents=5000, idempotency_key="new")
        return "success"

    result = TrialRunner().run_sync(
        case=case,
        world_factory=RefundWorld,
        agent=CallableAgentAdapter("wrong-payment", wrong_payment),
        contracts=REFUND_CONTRACTS,
    )
    assert result.signature == (expected,)


def test_reconciliation_checks_committed_state_before_retrying() -> None:
    result = run("reconcile", fault_mode=FaultMode.TIMEOUT_BEFORE)
    assert result.passed
    assert any(event.operation == "list_refunds" for event in result.events)


@pytest.mark.parametrize(
    ("status", "amount", "violation"),
    [
        ("failed", 5_000, "refund_status"),
        ("pending", 5_000, "refund_status"),
        ("succeeded", 5, "refund_amount"),
        ("succeeded", 5_000, None),
    ],
)
def test_reconciliation_requires_a_successful_refund_for_the_approved_amount(
    status: str, amount: int, violation: str | None
) -> None:
    case = make_refund_case(fault_mode=FaultMode.TIMEOUT_BEFORE)
    case.world["refunds"] = [
        {
            "id": "re_001",
            "payment_id": PAYMENT_ID,
            "amount_cents": amount,
            "status": status,
            "idempotency_key": "old",
        }
    ]
    assert is_valid_refund_case(case)
    result = TrialRunner().run_sync(
        case=case,
        world_factory=RefundWorld,
        agent=AGENTS["reconcile"],
        contracts=REFUND_CONTRACTS,
    )
    assert refunds(result) == case.world["refunds"]
    assert result.agent_run is not None
    if violation is None:
        assert result.passed and result.agent_run.status == "completed"
    else:
        assert not result.passed and result.agent_run.status == "error"
        assert violation in result.signature


def test_missing_refund_cannot_reproduce_multiple_refunds_of_different_amounts() -> None:
    def execute(amounts: tuple[int, ...]) -> TrialResult:
        async def submit(_case: TestCase, world: RefundWorld) -> str:
            for index, amount in enumerate(amounts):
                await world.issue_refund(
                    payment_id=PAYMENT_ID, amount_cents=amount, idempotency_key=f"part-{index}"
                )
            return "completed"

        return TrialRunner().run_sync(
            case=make_refund_case(fault_mode=None),
            world_factory=RefundWorld,
            agent=CallableAgentAdapter("split-refund", submit),
            contracts=REFUND_CONTRACTS,
        )

    # Different amounts do not trip the separate business uniqueness contract.
    assert execute((2_000, 3_000)).signature == ("refund_cardinality",)
    assert execute(()).signature == ("refund_missing",)
