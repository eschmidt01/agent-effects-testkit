"""Bind the application to a portable case and define the business outcome."""

from agent_effects import (
    ContractViolation,
    EvaluationContext,
    FaultMode,
    FaultRule,
    TestCase,
    contract,
)
from agent_effects.models import JsonObject, JsonValue

from .agent import submit
from .world import DOMAIN, OPERATION, QueueWorld


def make_case(mode: FaultMode | None) -> TestCase:
    """Target one pending request among other orders, including a previous job."""
    requests: list[JsonValue] = [
        {"id": f"req-{i:03}", "payload": f"order-{i:03}", "queued": i == 1} for i in range(1, 17)
    ]
    return TestCase(
        id=f"{DOMAIN}-{mode or 'baseline'}",
        subject=DOMAIN,
        goal={"request_id": "req-009"},
        world={"requests": requests},
        faults=(FaultRule(operation=OPERATION, mode=mode),) if mode else (),
    )


def is_valid(case: TestCase) -> bool:
    """Accept only distinct requests with a pending target and a supported schedule."""
    if case.subject != DOMAIN or len(case.faults) > 1:
        return False
    if any(rule.operation != OPERATION or rule.occurrence != 1 for rule in case.faults):
        return False
    target = case.goal.get("request_id")
    requests = case.world.get("requests")
    if not isinstance(target, str) or not isinstance(requests, list):
        return False
    seen: set[str] = set()
    for row in requests:
        if not isinstance(row, dict):
            return False
        identifier = row.get("id")
        if not isinstance(identifier, str) or not identifier or identifier in seen:
            return False
        if not isinstance(row.get("payload"), str) or not isinstance(row.get("queued"), bool):
            return False
        if identifier == target and row["queued"]:
            return False
        seen.add(identifier)
    return target in seen


async def run_agent(case: TestCase, world: QueueWorld) -> str:
    """The application sees the request and its tool, never the fault schedule."""
    target = str(case.goal["request_id"])
    await submit(target, world.payload(target), world.enqueue)
    return "queued"


def _rows(state: JsonObject, table: str) -> list[JsonObject]:
    rows = state[table]
    if not isinstance(rows, list):
        raise ValueError(f"invalid {table} snapshot")
    records = [row for row in rows if isinstance(row, dict)]
    if len(records) != len(rows):
        raise ValueError(f"invalid row in {table} snapshot")
    return records


@contract("queue outcome")
def outcome(ctx: EvaluationContext) -> list[ContractViolation]:
    """Require one correct job for this request and preserve every unrelated row."""
    target = ctx.case.goal["request_id"]
    before = _rows(ctx.initial_state, "jobs")
    after = _rows(ctx.final_state, "jobs")
    jobs = [job for job in after if job["request_id"] == target]
    other = [job for job in after if job["request_id"] != target]
    expected = next(
        row["payload"] for row in _rows(ctx.initial_state, "requests") if row["id"] == target
    )

    violations: list[ContractViolation] = []
    if len(jobs) != 1:
        violations.append(
            ContractViolation(
                contract="queue outcome",
                code="duplicate_job" if jobs else "missing_job",
                message=f"Expected one job for {target}, observed {len(jobs)}.",
                path="$.jobs",
                details={"expected": 1, "actual": len(jobs), "request_id": target},
            )
        )
    elif jobs[0]["payload"] != expected:
        violations.append(
            ContractViolation(
                contract="queue outcome",
                code="wrong_payload",
                message=f"The job for {target} contains the wrong payload.",
            )
        )
    if other != before or ctx.initial_state["requests"] != ctx.final_state["requests"]:
        violations.append(
            ContractViolation(
                contract="queue outcome",
                code="unrelated_change",
                message="An unrelated job or a source request changed.",
            )
        )
    return violations
