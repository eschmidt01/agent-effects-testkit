from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from agent_effects.adapters import CallableAgentAdapter
from agent_effects.artifacts import FailureBundle
from agent_effects.contracts import PredicateContract
from agent_effects.examples.refund import (
    PAYMENT_ID,
    REFUND_CONTRACTS,
    RefundWorld,
    make_refund_case,
)
from agent_effects.models import AgentRun, JsonObject, TestCase
from agent_effects.runner import TrialRunner
from agent_effects.world import BaseWorld


class RecordingWorld(BaseWorld):
    def __init__(self, case: TestCase) -> None:
        super().__init__(case)
        self.state: JsonObject = {"writes": []}
        self.close_count = 0

    async def snapshot(self) -> JsonObject:
        writes = self.state["writes"]
        assert isinstance(writes, list)
        return {"writes": list(writes)}

    async def close(self) -> None:
        self.close_count += 1


def test_agent_exception_preserves_final_state_and_closes_world() -> None:
    worlds: list[RecordingWorld] = []

    def factory(case: TestCase) -> RecordingWorld:
        world = RecordingWorld(case)
        worlds.append(world)
        return world

    async def crash(_case: TestCase, world: RecordingWorld) -> AgentRun:
        writes = world.state["writes"]
        assert isinstance(writes, list)
        writes.append("committed-before-crash")
        raise LookupError("subject failed")

    result = asyncio.run(
        TrialRunner().run(
            case=TestCase(id="crash"),
            world_factory=factory,
            agent=CallableAgentAdapter("crashing-agent", crash),
            contracts=(),
            write_failure=False,
        )
    )

    assert result.agent_run is not None
    assert result.agent_run.status == "error"
    assert result.agent_run.error_type == "LookupError"
    assert result.final_state == {"writes": ["committed-before-crash"]}
    assert result.signature == ("agent_error",)
    assert worlds[0].close_count == 1


def test_runner_writes_failed_contract_bundle(tmp_path: Path) -> None:
    agent: CallableAgentAdapter[RecordingWorld] = CallableAgentAdapter(
        "string-agent", lambda _case, _world: "done"
    )
    failing = PredicateContract(
        name="always fails",
        code="expected_failure",
        message="intentional",
        predicate=lambda _context: False,
    )

    result = asyncio.run(
        TrialRunner(artifact_dir=tmp_path).run(
            case=TestCase(id="auto-artifact"),
            world_factory=RecordingWorld,
            agent=agent,
            contracts=(failing,),
        )
    )

    assert result.artifact_path is not None
    assert Path(result.artifact_path, "manifest.json").is_file()


def test_wrong_amount_cannot_change_its_own_expected_value(tmp_path: Path) -> None:
    case = make_refund_case(fault_mode=None)

    async def wrong_amount(trial: TestCase, world: RefundWorld) -> str:
        trial.goal["amount_cents"] = 5
        await world.issue_refund(payment_id=PAYMENT_ID, amount_cents=5, idempotency_key="test")
        return "completed"

    result = TrialRunner(artifact_dir=tmp_path).run_sync(
        case=case,
        world_factory=RefundWorld,
        agent=CallableAgentAdapter("wrong-amount", wrong_amount),
        contracts=REFUND_CONTRACTS,
    )
    assert not result.passed
    assert result.signature == ("refund_amount",)
    assert result.case.goal["amount_cents"] == case.goal["amount_cents"] == 5000
    assert result.artifact_path is not None
    assert FailureBundle.load(Path(result.artifact_path)).case == case


def test_factory_input_and_result_are_detached_from_nested_case_data() -> None:
    case = TestCase(id="nested", actor={"roles": ["viewer"]})

    def factory(trial: TestCase) -> RecordingWorld:
        roles = trial.actor["roles"]
        assert isinstance(roles, list)
        roles.append("operator")
        return RecordingWorld(trial)

    def read_roles(trial: TestCase, _world: RecordingWorld) -> str:
        return "viewer only" if trial.actor["roles"] == ["viewer"] else "escalated"

    result = TrialRunner().run_sync(
        case=case,
        world_factory=factory,
        agent=CallableAgentAdapter("reader", read_roles),
        contracts=(),
    )
    assert result.agent_run == AgentRun(status="completed", output="viewer only")
    assert case.actor["roles"] == ["viewer"]
    case.actor.clear()
    assert result.case.actor == {"roles": ["viewer"]}


def test_run_sync_outside_and_inside_event_loop() -> None:
    runner = TrialRunner()
    agent: CallableAgentAdapter[RecordingWorld] = CallableAgentAdapter(
        "sync", lambda _case, _world: "ok"
    )
    case = TestCase(id="sync")

    assert runner.run_sync(
        case=case,
        world_factory=RecordingWorld,
        agent=agent,
        contracts=(),
        write_failure=False,
    ).passed

    async def inside_loop() -> None:
        with pytest.raises(RuntimeError, match="active event loop"):
            runner.run_sync(
                case=case,
                world_factory=RecordingWorld,
                agent=agent,
                contracts=(),
                write_failure=False,
            )

    asyncio.run(inside_loop())


def test_contract_generator_is_not_consumed_when_recording_ids() -> None:
    failing = PredicateContract(
        name="target exists",
        code="missing_effect",
        message="Missing target",
        predicate=lambda _: False,
    )
    result = TrialRunner().run_sync(
        case=TestCase(id="generated-contracts"),
        world_factory=RecordingWorld,
        agent=CallableAgentAdapter[RecordingWorld]("no-op", lambda case, world: "done"),
        contracts=iter([failing]),
    )
    assert result.contract_ids == (failing.name,)
    assert result.signature == ("missing_effect",)
