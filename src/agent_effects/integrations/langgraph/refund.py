"""Reproduce a lost refund acknowledgement by resuming a failed LangGraph node."""

from itertools import count
from typing import NotRequired

from typing_extensions import TypedDict

from ...adapters import CallableAgentAdapter
from ...examples.refund import CUSTOMER_ID, PAYMENT_ID, REFUND_CONTRACTS, RefundWorld
from ...models import AgentRun, EventKind, FaultMode, FaultRule, JsonValue, TestCase, TrialResult
from ...runner import TrialRunner


class _RefundState(TypedDict):
    payment_id: str
    amount_cents: NotRequired[int]
    logical_key: NotRequired[str]
    receipt_id: NotRequired[str]


def make_case(mode: FaultMode | None = FaultMode.TIMEOUT_AFTER_COMMIT) -> TestCase:
    """Request one approved full refund from a synthetic ledger of 16 payments."""
    payments: list[JsonValue] = [
        {
            "id": f"pay-{index:03d}",
            "customer_id": CUSTOMER_ID,
            "amount_cents": 5_000 + (index - 1) * 125,
            "status": "captured",
        }
        for index in range(1, 17)
    ]
    return TestCase(
        id="langgraph-refund",
        subject="langgraph.refund",
        actor={"id": "ops-001", "roles": ["refund_operator"]},
        goal={"type": "refund_payment", "payment_id": PAYMENT_ID, "amount_cents": 5_000},
        world={
            "payments": payments,
            "customers": [{"id": CUSTOMER_ID}],
            "approvals": {PAYMENT_ID: True},
            "refunds": [],
        },
        faults=() if mode is None else (FaultRule(operation="issue_refund", mode=mode),),
    )


def is_valid(case: TestCase) -> bool:
    """Keep the approved payment, its customer and a clean ledger during reduction."""
    target = case.goal.get("payment_id")
    amount = case.goal.get("amount_cents")
    payments = case.world.get("payments")
    approvals = case.world.get("approvals")
    roles = case.actor.get("roles")
    if (
        case.subject != "langgraph.refund"
        or case.goal.get("type") != "refund_payment"
        or not isinstance(target, str)
        or type(amount) is not int
        or not isinstance(payments, list)
        or case.world.get("customers") != [{"id": CUSTOMER_ID}]
        or case.world.get("refunds") != []
        or not isinstance(approvals, dict)
        or approvals.get(target) is not True
        or not isinstance(roles, list)
        or "refund_operator" not in roles
        or any(rule.operation != "issue_refund" or rule.occurrence != 1 for rule in case.faults)
    ):
        return False
    seen: set[str] = set()
    for payment in payments:
        if not isinstance(payment, dict):
            return False
        identifier = payment.get("id")
        cents = payment.get("amount_cents")
        if (
            not isinstance(identifier, str)
            or not identifier
            or identifier in seen
            or payment.get("customer_id") != CUSTOMER_ID
            or payment.get("status") != "captured"
            or type(cents) is not int
            or cents <= 0
            or (identifier == target and cents != amount)
        ):
            return False
        seen.add(identifier)
    return target in seen


async def run_case(case: TestCase, policy: str) -> TrialResult:
    """Run one isolated checkpoint trial using naive, idempotent or reconcile recovery."""
    if policy not in ("naive", "idempotent", "reconcile"):
        raise ValueError(f"unknown refund policy: {policy!r}")
    if not is_valid(case):
        raise ValueError("invalid LangGraph refund case")

    from .replay import replay_after_fault, require_langgraph

    require_langgraph()
    from langgraph.checkpoint.memory import InMemorySaver
    from langgraph.graph import END, START, StateGraph

    async def execute(trial: TestCase, world: RefundWorld) -> AgentRun:
        # A local counter models a fresh provider request ID on each node entry.
        # It is deliberately outside checkpoint state, just like the provider.
        entries = count(1)

        async def plan(state: _RefundState) -> dict[str, int | str]:
            payment_id = state["payment_id"]
            world.recorder.record(
                EventKind.AGENT, "plan", framework="langgraph", payment_id=payment_id
            )
            payment = await world.get_payment(payment_id)
            if not world.authorized or not await world.check_approval(payment_id):
                raise PermissionError("refund requires approval and authorization")
            amount = payment["amount_cents"]
            if type(amount) is not int:
                raise TypeError("refund amount must be in integer cents")
            return {"amount_cents": amount, "logical_key": f"refund:{payment_id}:{trial.id}"}

        async def refund(state: _RefundState) -> dict[str, str]:
            attempt = next(entries)
            key = state["logical_key"]
            world.recorder.record(
                EventKind.AGENT, "refund", framework="langgraph", attempt=attempt, logical_key=key
            )
            # One full refund per payment, with an authoritative read in this world.
            if policy == "reconcile":
                matches = await world.list_refunds(state["payment_id"])
                if matches:
                    if (
                        len(matches) != 1
                        or matches[0]["amount_cents"] != state["amount_cents"]
                        or matches[0]["status"] != "succeeded"
                    ):
                        raise RuntimeError("could not reconcile the prior refund")
                    return {"receipt_id": str(matches[0]["id"])}

            # Let the fault escape. Only the graph's resume can re-enter this node.
            receipt = await world.issue_refund(
                payment_id=state["payment_id"],
                amount_cents=state["amount_cents"],
                idempotency_key=key if policy == "idempotent" else f"{key}:attempt-{attempt}",
            )
            return {"receipt_id": str(receipt["id"])}

        builder = StateGraph(_RefundState)
        builder.add_node("plan", plan)
        builder.add_node("refund", refund)
        builder.add_edge(START, "plan")
        builder.add_edge("plan", "refund")
        builder.add_edge("refund", END)
        output = await replay_after_fault(
            builder.compile(checkpointer=InMemorySaver()),
            {"payment_id": str(trial.goal["payment_id"])},
            thread_id=trial.id,
            recorder=world.recorder,
            expected_node="refund",
            expected_fault=trial.faults[0] if trial.faults else None,
        )
        receipt_id = output.get("receipt_id")
        if not isinstance(receipt_id, str):
            raise RuntimeError("graph completed without a refund receipt")
        return AgentRun(
            status="completed",
            output=f"Refund {receipt_id} completed.",
            metadata={"receipt_id": receipt_id},
        )

    return await TrialRunner().run(
        case=case,
        world_factory=RefundWorld,
        agent=CallableAgentAdapter(f"langgraph-{policy}", execute),
        contracts=REFUND_CONTRACTS,
        reproducer_id=f"agent-effects.langgraph.refund/{policy}/v1",
        write_failure=False,
    )
