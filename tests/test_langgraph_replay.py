"""Exercise checkpoint recovery using real local graphs and an in-memory saver."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from typing import Protocol

import pytest
from typing_extensions import TypedDict

from agent_effects import (
    BaseWorld,
    CallableAgentAdapter,
    EventKind,
    FailureStage,
    FaultInjector,
    FaultMode,
    FaultRule,
    SemanticFault,
    TestCase,
    TraceEvent,
    TrialRunner,
)
from agent_effects.models import JsonObject
from agent_effects.trace import EventRecorder

pytest.importorskip("langgraph")

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime
from langgraph.types import interrupt

from agent_effects.integrations.langgraph import ReplayError, replay_after_fault


class _State(TypedDict):
    receipt: str


class _Context(TypedDict):
    client: object
    private: str


class _Node(Protocol):
    async def __call__(self, state: _State) -> _State: ...


def _graph(
    notify: _Node, *, charge: _Node | None = None
) -> CompiledStateGraph[_State, None, _State, _State]:
    graph = StateGraph(_State)
    graph.add_node("notify", notify)
    if charge is None:
        graph.add_edge(START, "notify")
    else:
        graph.add_node("charge", charge)
        graph.add_edge(START, "charge")
        graph.add_edge("charge", "notify")
    graph.add_edge("notify", END)
    return graph.compile(checkpointer=InMemorySaver())


def _operations(recorder: EventRecorder) -> list[str]:
    return [event.operation for event in recorder.events if event.kind is EventKind.AGENT]


async def _replay(
    graph: CompiledStateGraph[_State, None, _State, _State],
    recorder: EventRecorder,
    rule: FaultRule | None = None,
    expected: str = "notify",
) -> Mapping[str, object]:
    return await replay_after_fault(
        graph,
        {"receipt": ""},
        thread_id="order-1",
        recorder=recorder,
        expected_node=expected,
        expected_fault=rule,
    )


@pytest.mark.parametrize(
    ("mode", "emails"), [(FaultMode.TIMEOUT_BEFORE, 1), (FaultMode.TIMEOUT_AFTER_COMMIT, 2)]
)
def test_recovery_reuses_the_completed_charge_and_records_a_stable_trace(
    mode: FaultMode, emails: int
) -> None:
    async def run() -> tuple[TraceEvent, ...]:
        recorder = EventRecorder()
        rule = FaultRule(operation="email", mode=mode)
        faults = FaultInjector((rule,), recorder)
        sent: list[str] = []

        async def charge(state: _State) -> _State:
            async with faults.operation("charge") as effect:
                effect.mark_committed()
            return {"receipt": "receipt-1"}

        async def notify(state: _State) -> _State:
            async with faults.operation("email") as effect:
                sent.append(state["receipt"])
                effect.mark_committed()
            return state

        result = await _replay(_graph(notify, charge=charge), recorder, rule)
        assert result["receipt"] == "receipt-1"
        assert faults.attempts("charge") == 1
        assert faults.attempts("email") == 2
        assert sent == ["receipt-1"] * emails
        assert _operations(recorder) == ["checkpoint", "resume", "completed"]
        return recorder.events

    # Checkpoint IDs and task UUIDs differ across runs and must stay out of artifacts.
    assert asyncio.run(run()) == asyncio.run(run())


def test_resume_is_attempted_only_once() -> None:
    recorder = EventRecorder()
    rules = tuple(
        FaultRule(operation="email", mode=FaultMode.TIMEOUT_AFTER_COMMIT, occurrence=n)
        for n in (1, 2)
    )
    faults = FaultInjector(rules, recorder)

    async def notify(state: _State) -> _State:
        async with faults.operation("email") as effect:
            effect.mark_committed()
        return state

    with pytest.raises(SemanticFault) as caught:
        asyncio.run(_replay(_graph(notify), recorder, rules[0]))
    assert caught.value.rule == rules[1]
    assert faults.attempts("email") == 2
    assert _operations(recorder).count("resume") == 1
    assert "completed" not in _operations(recorder)


@pytest.mark.parametrize(
    ("reason", "error"),
    [
        ("timeout", TimeoutError),
        ("missing-evidence", ReplayError),
        ("missing-marker", RuntimeError),
        ("wrong-node", ReplayError),
        ("interrupt", ReplayError),
    ],
)
def test_never_resumes_an_unverified_failure_or_approval_request(
    reason: str, error: type[Exception]
) -> None:
    recorder = EventRecorder()
    rule = FaultRule(operation="email", mode=FaultMode.TIMEOUT_AFTER_COMMIT)
    faults = FaultInjector((rule,), recorder)
    calls = 0

    async def charge(state: _State) -> _State:
        return {"receipt": "receipt-1"}

    async def notify(state: _State) -> _State:
        nonlocal calls
        calls += 1
        if reason == "timeout":
            raise TimeoutError("transport timeout")
        if reason == "missing-evidence":
            raise SemanticFault(rule, committed=True)
        if reason == "interrupt":
            interrupt("awaiting approval")
            return state
        async with faults.operation("email") as effect:
            if reason != "missing-marker":
                effect.mark_committed()
        return state

    expected = "charge" if reason == "wrong-node" else "notify"
    with pytest.raises(error) as caught:
        asyncio.run(_replay(_graph(notify, charge=charge), recorder, rule, expected))
    assert type(caught.value) is error
    assert calls == 1
    assert "resume" not in _operations(recorder)
    assert "completed" not in _operations(recorder)


def test_reused_thread_is_rejected_before_another_write() -> None:
    recorder = EventRecorder()
    faults = FaultInjector((), recorder)

    async def notify(state: _State) -> _State:
        async with faults.operation("email") as effect:
            effect.mark_committed()
        return state

    async def run() -> None:
        graph = _graph(notify)
        await _replay(graph, recorder)
        with pytest.raises(ReplayError):
            await _replay(graph, EventRecorder())

    asyncio.run(run())
    assert faults.attempts("email") == 1


@pytest.mark.parametrize("cancel", [False, True], ids=["release", "cancel"])
def test_tool_held_after_commit_preserves_the_write_and_closes_once(cancel: bool) -> None:
    class Mailbox(BaseWorld):
        sent = 0
        closes = 0

        async def snapshot(self) -> JsonObject:
            return {"sent": self.sent}

        async def close(self) -> None:
            self.closes += 1

    async def run() -> None:
        entered, release = asyncio.Event(), asyncio.Event()
        world = Mailbox(TestCase(id="held"))

        async def notify(state: _State) -> _State:
            async with world.faults.operation("email") as effect:
                world.sent += 1
                effect.mark_committed()
                entered.set()
                await release.wait()
            return state

        async def agent(_case: TestCase, mailbox: Mailbox) -> str:
            result = await _replay(_graph(notify), mailbox.recorder)
            return str(result["receipt"])

        async with asyncio.timeout(10):
            task = asyncio.create_task(
                TrialRunner().run(
                    case=world.case,
                    world_factory=lambda _: world,
                    agent=CallableAgentAdapter("held", agent),
                    contracts=(),
                )
            )
            await entered.wait()
            assert not task.done()
            if cancel:
                task.cancel()
            else:
                release.set()
            result = await task

        assert result.final_state == {"sent": 1}
        assert world.closes == 1
        assert "resume" not in _operations(world.recorder)
        if cancel:
            assert result.primary_failure is not None
            assert result.primary_failure.stage is FailureStage.AGENT_EXECUTION
            assert result.primary_failure.exception_type == "CancelledError"
            assert "completed" not in _operations(world.recorder)
        else:
            assert result.passed, result.contracts.violations

    asyncio.run(run())


@pytest.mark.parametrize("reason", ["missed", "wrong", "caught", "caught-on-resume"])
def test_failed_injection_cannot_pass_as_a_control(reason: str) -> None:
    recorder = EventRecorder()
    wanted = FaultRule(operation="email", mode=FaultMode.TIMEOUT_BEFORE)
    rules: tuple[FaultRule, ...] = (wanted,)
    if reason == "wrong":
        rules = (wanted.model_copy(update={"mode": FaultMode.TIMEOUT_AFTER_COMMIT}),)
    if reason == "caught-on-resume":
        rules += (wanted.model_copy(update={"occurrence": 2}),)
    faults = FaultInjector(rules, recorder)

    async def notify(state: _State) -> _State:
        try:
            async with faults.operation("typo" if reason == "missed" else "email") as effect:
                effect.mark_committed()
        except SemanticFault as fault:
            if reason != "caught" and fault.rule.occurrence == 1:
                raise
        return state

    with pytest.raises(ReplayError):
        asyncio.run(_replay(_graph(notify), recorder, wanted))
    assert _operations(recorder).count("resume") == int(reason == "caught-on-resume")
    assert "completed" not in _operations(recorder)


def test_runtime_context_survives_resume_without_tracing_or_serialization() -> None:
    from langsmith import tracing_context
    from langsmith.utils import tracing_is_enabled

    recorder = EventRecorder()
    rule = FaultRule(operation="email", mode=FaultMode.TIMEOUT_BEFORE)
    faults = FaultInjector((rule,), recorder)
    context: _Context = {"client": object(), "private": "do-not-export"}
    observed: list[object] = []

    async def notify(state: _State, runtime: Runtime[_Context]) -> _State:
        assert not tracing_is_enabled()
        observed.append(runtime.context["client"])
        async with faults.operation("email") as effect:
            effect.mark_committed()
        return state

    builder = StateGraph(_State, context_schema=_Context)
    builder.add_node("notify", notify)
    builder.add_edge(START, "notify")
    builder.add_edge("notify", END)
    with tracing_context(enabled=True):
        asyncio.run(
            replay_after_fault(
                builder.compile(checkpointer=InMemorySaver()),
                {"receipt": ""},
                thread_id="runtime",
                recorder=recorder,
                expected_node="notify",
                expected_fault=rule,
                context=context,
            )
        )
        assert tracing_is_enabled()
    assert observed == [context["client"], context["client"]]
    assert "do-not-export" not in str(recorder.events)


def test_uncheckpointed_graph_is_rejected_before_starting() -> None:
    async def notify(state: _State) -> _State:
        pytest.fail("uncheckpointed graph executed")

    graph = StateGraph(_State)
    graph.add_node("notify", notify)
    graph.add_edge(START, "notify")
    graph.add_edge("notify", END)
    with pytest.raises(ReplayError, match="checkpointer"):
        asyncio.run(_replay(graph.compile(), EventRecorder()))
