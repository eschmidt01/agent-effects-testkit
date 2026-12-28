"""One shipping notice per shipment, even when the enqueue acknowledgement is lost.

Run with: uv run --extra dev --extra langgraph pytest -q examples/langgraph/test_outbox.py
This checks a durable enqueue. A separate worker would handle actual delivery.
"""

from contextlib import closing
from itertools import count
from pathlib import Path
from sqlite3 import connect
from typing import NotRequired

import pytest
from typing_extensions import TypedDict

from agent_effects import (
    BaseWorld,
    CallableAgentAdapter,
    FaultMode,
    FaultRule,
    PredicateContract,
    TestCase,
    TrialResult,
    TrialRunner,
)
from agent_effects.integrations.langgraph import replay_after_fault
from agent_effects.models import JsonObject

pytest.importorskip("langgraph")

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph


class Outbox(BaseWorld):
    """The queue deduplicates by request key. Our business rule counts shipments."""

    def __init__(self, case: TestCase, path: Path) -> None:
        super().__init__(case)
        self.path = path
        with closing(connect(path)) as db:
            db.execute("CREATE TABLE notices (key TEXT PRIMARY KEY, shipment TEXT NOT NULL)")

    async def enqueue(self, key: str, shipment: str) -> None:
        """Inject the lost acknowledgement only after SQLite confirms the insert."""
        async with self.faults.operation("enqueue", key=key) as effect:
            with closing(connect(self.path)) as db:
                inserted = db.execute(
                    "INSERT INTO notices VALUES (?, ?) ON CONFLICT(key) DO NOTHING",
                    (key, shipment),
                ).rowcount
                db.commit()
                if inserted:
                    effect.mark_committed(shipment=shipment)

    async def snapshot(self) -> JsonObject:
        """Read committed rows through an independent connection."""
        with closing(connect(self.path)) as db:
            return {
                "queued": [
                    row[0] for row in db.execute("SELECT shipment FROM notices ORDER BY key")
                ]
            }


class Shipment(TypedDict):
    shipment: str
    key: NotRequired[str]
    queued: NotRequired[bool]


def run_trial(path: Path, mode: FaultMode | None, *, stable_key: bool) -> TrialResult:
    """Give each test a fresh checkpoint store and a fresh outbox."""

    async def execute(case: TestCase, outbox: Outbox) -> str:
        attempts = count(1)

        async def plan(state: Shipment) -> dict[str, str]:
            return {"key": f"shipping-notice:{state['shipment']}"}

        async def notify(state: Shipment) -> dict[str, bool]:
            # Generating a new key on each node entry defeats deduplication.
            key = state["key"] if stable_key else f"{state['key']}:{next(attempts)}"
            await outbox.enqueue(key, state["shipment"])
            return {"queued": True}

        graph = StateGraph(Shipment)
        graph.add_node("plan", plan)
        graph.add_node("notify", notify)
        graph.add_edge(START, "plan")
        graph.add_edge("plan", "notify")
        graph.add_edge("notify", END)

        output = await replay_after_fault(
            graph.compile(checkpointer=InMemorySaver()),
            case.goal,
            thread_id=case.id,
            recorder=outbox.recorder,
            expected_node="notify",
            expected_fault=case.faults[0] if case.faults else None,
        )
        return "queued" if output.get("queued") else "pending"

    return TrialRunner().run_sync(
        case=TestCase(
            id="shipping-notice",
            goal={"shipment": "ship-42"},
            faults=(FaultRule(operation="enqueue", mode=mode),) if mode else (),
        ),
        world_factory=lambda case: Outbox(case, path),
        agent=CallableAgentAdapter("shipping", execute),
        contracts=(
            PredicateContract(
                name="one shipping notice",
                code="wrong_outbox",
                message="Expected exactly one notice for the requested shipment.",
                predicate=lambda ctx: ctx.final_state["queued"] == [ctx.case.goal["shipment"]],
            ),
        ),
    )


@pytest.mark.parametrize("mode", [None, FaultMode.TIMEOUT_BEFORE, FaultMode.TIMEOUT_AFTER_COMMIT])
def test_checkpointed_key(tmp_path: Path, mode: FaultMode | None) -> None:
    """A stable key works on both sides of the commit boundary."""
    result = run_trial(tmp_path / "outbox.db", mode, stable_key=True)
    assert result.passed, result.contracts.violations
    assert result.agent_run is not None and result.agent_run.output == "queued"


def test_new_key_on_resume_duplicates_the_notice(tmp_path: Path) -> None:
    """The graph returns success even though the same shipment was queued twice."""
    result = run_trial(tmp_path / "outbox.db", FaultMode.TIMEOUT_AFTER_COMMIT, stable_key=False)
    assert result.agent_run is not None and result.agent_run.output == "queued"
    assert result.signature == ("wrong_outbox",)
    assert result.final_state == {"queued": ["ship-42", "ship-42"]}
