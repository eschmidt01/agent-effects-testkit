"""Compare refund policies and retain a reproducible case for each failure."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ...artifacts import FailureBundle, FailureStore
from ...models import EventKind, FaultMode, ReductionReport, TestCase, TrialResult
from ...reproduction import BUILTIN_LANGGRAPH_REFUND_REPRODUCERS
from ...shrink import FaultScheduleReducer, HierarchicalShrinker, ListDDMinReducer
from ...signatures import extract_failure_signature
from .refund import is_valid, make_case, run_case

POLICIES = tuple(BUILTIN_LANGGRAPH_REFUND_REPRODUCERS.values())


def select_case(fault: str | None, bundle_path: Path | None, output: Path) -> TestCase:
    """Load only the saved input of a verified LangGraph refund regression."""
    if bundle_path is not None:
        if fault is not None:
            raise ValueError("--from-bundle keeps the saved fault. Omit --fault.")
        bundle = FailureBundle.load(bundle_path)
        if output.resolve().is_relative_to(bundle.root):
            raise ValueError("Choose an --output directory outside the input bundle.")
        if (
            bundle.manifest.reproducer_id not in BUILTIN_LANGGRAPH_REFUND_REPRODUCERS
            or not is_valid(bundle.minimized_case)
        ):
            raise ValueError("Expected a valid LangGraph refund bundle.")
        return bundle.minimized_case
    if fault is None:
        return make_case()
    try:
        mode = None if fault == "none" else FaultMode(fault)
    except ValueError as exc:
        raise ValueError("--fault must be none, timeout_before, or timeout_after_commit") from exc
    return make_case(mode)


async def reduce_failure(result: TrialResult, policy: str) -> ReductionReport:
    """Reduce an observed refund failure while preserving its exact contract signature."""
    if result.passed or result.lifecycle_failures:
        raise ValueError("reduction requires a completed trial with a contract failure")

    async def evaluate(candidate: TestCase) -> TrialResult:
        return await run_case(candidate, policy)

    return await HierarchicalShrinker().shrink(
        case=result.case,
        target_signature=extract_failure_signature(result),
        evaluate=evaluate,
        reducers=(FaultScheduleReducer(), ListDDMinReducer(("payments",))),
        is_valid=is_valid,
        validity_predicate_id="agent-effects.langgraph.refund/is_valid/v1",
    )


@dataclass(frozen=True, slots=True)
class _Summary:
    agent: str
    passed: bool
    plan_entries: int | None
    refund_entries: int | None
    commits: int | None
    refunds: int | None
    receipt_id: str | None
    signature: tuple[str, ...]
    error: dict[str, str] | None
    payments: int
    reduced_payments: int | None
    bundle: Path | None
    report: Path | None


def _payment_count(case: TestCase) -> int:
    payments = case.world["payments"]
    assert isinstance(payments, list)
    return len(payments)


async def _run_policy(case: TestCase, policy: str, output: Path, report: bool) -> _Summary:
    result = await run_case(case, policy)
    bundle_path = report_path = reduced_payments = None
    if not result.passed:
        reduction = None
        if not result.lifecycle_failures:
            reduction = await reduce_failure(result, policy)
            if reduction.accepted_reductions:
                reduced_payments = _payment_count(reduction.minimized)
        bundle_path = FailureStore(output).write(result, shrink=reduction)
        if report:
            from ...report import write_bundle_report

            report_path = write_bundle_report(
                FailureBundle.load(bundle_path),
                bundle_path.with_name(f"{bundle_path.name}-report.html"),
            )

    def count(kind: EventKind, operation: str) -> int | None:
        if result.lifecycle_failures and not result.events:
            return None
        return sum(event.kind == kind and event.operation == operation for event in result.events)

    failure = result.primary_failure
    if failure is None and result.lifecycle_failures:
        failure = result.lifecycle_failures[0]
    refunds = result.final_state.get("refunds") if result.final_state is not None else None
    receipt = result.agent_run.metadata.get("receipt_id") if result.agent_run else None
    return _Summary(
        agent=policy,
        passed=result.passed,
        plan_entries=count(EventKind.AGENT, "plan"),
        refund_entries=count(EventKind.AGENT, "refund"),
        commits=count(EventKind.COMMIT, "issue_refund"),
        refunds=len(refunds) if isinstance(refunds, list) else None,
        receipt_id=receipt if isinstance(receipt, str) else None,
        signature=result.signature,
        error=(
            {
                "stage": failure.stage.value,
                "type": failure.exception_type,
                "message": failure.message,
            }
            if failure
            else None
        ),
        payments=_payment_count(case),
        reduced_payments=reduced_payments,
        bundle=bundle_path,
        report=report_path,
    )


async def run_demo(
    policies: tuple[str, ...], case: TestCase, output: Path, report: bool
) -> list[_Summary]:
    """Compare selected policies with independent graphs, savers and provider ledgers."""
    return [await _run_policy(case, policy, output, report) for policy in policies]
