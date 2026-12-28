"""Exercise the failed-node recovery path on a fresh LangGraph thread."""

from __future__ import annotations

from collections.abc import Mapping
from importlib.metadata import PackageNotFoundError, version
from typing import TYPE_CHECKING, Any

from ...faults import SemanticFault
from ...models import EventKind, FaultMode, FaultRule, TraceEvent
from ...trace import EventRecorder

if TYPE_CHECKING:
    from langchain_core.runnables import RunnableConfig
    from langgraph.graph.state import CompiledStateGraph
    from langgraph.types import StateSnapshot


class ReplayError(RuntimeError):
    """The graph cannot demonstrate one unambiguous checkpoint recovery."""


def require_langgraph() -> None:
    """Check optional dependencies only when a graph will actually run."""
    install = "Install agent-effects-testkit[langgraph] or run uv sync --extra langgraph."
    try:
        installed = version("langgraph")
    except PackageNotFoundError as exc:
        raise ReplayError(f"LangGraph is missing. {install}") from exc

    from packaging.specifiers import SpecifierSet

    supported = ">=1.2.12,<1.3"
    if installed not in SpecifierSet(supported):
        raise ReplayError(f"LangGraph {installed} is outside {supported}. {install}")


def _verify_fault(fault: SemanticFault, events: tuple[TraceEvent, ...]) -> None:
    rule = fault.rule
    committed = rule.mode is FaultMode.TIMEOUT_AFTER_COMMIT
    matching = [
        event
        for event in events
        if event.operation == rule.operation
        and event.data.get("occurrence") == rule.occurrence
        and event.kind in (EventKind.TOOL_CALL, EventKind.COMMIT, EventKind.FAULT)
    ]
    expected = [EventKind.TOOL_CALL]
    if committed:
        expected.append(EventKind.COMMIT)
    expected.append(EventKind.FAULT)
    if (
        [event.kind for event in matching] != expected
        or matching[-1].data.get("mode") != rule.mode.value
        or matching[-1].data.get("committed") is not committed
        or fault.committed is not committed
        or sum(event.kind == EventKind.FAULT for event in events) != 1
    ):
        raise ReplayError(
            "The exception does not match a single recorded tool fault and commit boundary."
        )


def _checkpoint_id(state: StateSnapshot) -> str | None:
    value = state.config.get("configurable", {}).get("checkpoint_id")
    return value if isinstance(value, str) and value else None


async def replay_after_fault(
    graph: CompiledStateGraph[Any, Any, Any, Any],
    inputs: Mapping[str, object],
    *,
    thread_id: str,
    recorder: EventRecorder,
    expected_node: str,
    expected_fault: FaultRule | None,
    context: object | None = None,
) -> Mapping[str, object]:
    """Run a local graph and resume once if an injected tool fault escapes.

    Use a dedicated test checkpointer, a synthetic thread ID, and the same
    recorder as the instrumented tools. Pass the rule you require, or None
    for a fault-free control. Both invocations receive the same runtime context.
    Only a single pending node is supported. A second fault, cancellation or
    ordinary application exception propagates to the caller.
    """
    require_langgraph()
    from langsmith import tracing_context

    if not thread_id.strip() or not expected_node.strip():
        raise ReplayError("Provide a non-empty thread_id and expected_node.")
    if not graph.checkpointer:
        raise ReplayError("Compile the test graph with a checkpointer such as InMemorySaver().")

    config: RunnableConfig = {"configurable": {"thread_id": thread_id}}
    with tracing_context(enabled=False):
        initial = await graph.aget_state(config)
        if _checkpoint_id(initial) or initial.created_at or initial.values or initial.next:
            raise ReplayError("This thread already has state. Use a fresh test thread or saver.")

        start = len(recorder.events)
        source = None
        try:
            output = await graph.ainvoke(dict(inputs), config, context=context)
        except SemanticFault as fault:
            if fault.rule != expected_fault:
                raise ReplayError("Received a different fault than the test requested.") from fault
            _verify_fault(fault, recorder.events[start:])
            pending = await graph.aget_state(config)
            source = _checkpoint_id(pending)
            failed = [task.name for task in pending.tasks if task.error is not None]
            if (
                not source
                or pending.next != (expected_node,)
                or pending.interrupts
                or failed != [expected_node]
                or pending.config.get("configurable", {}).get("thread_id") != thread_id
            ):
                raise ReplayError(
                    f"Expected exactly one failed node {expected_node!r} with a saved checkpoint."
                ) from fault

            # Framework IDs are random. Record the logical step and keep the
            # actual ID private for the advancement check below.
            step = (pending.metadata or {}).get("step")
            recorder.record(
                EventKind.AGENT,
                "checkpoint",
                framework="langgraph",
                thread_id=thread_id,
                node=expected_node,
                step=step,
                attempt=1,
            )
            recorder.record(
                EventKind.AGENT,
                "resume",
                framework="langgraph",
                thread_id=thread_id,
                node=expected_node,
                step=step,
                attempt=2,
            )
            # New input starts a turn. Pinning a checkpoint ID creates a fork.
            resume_start = len(recorder.events)
            output = await graph.ainvoke(None, config, context=context)
            if any(event.kind == EventKind.FAULT for event in recorder.events[resume_start:]):
                raise ReplayError("The resumed graph handled another injected fault.") from fault
        else:
            if any(event.kind == EventKind.FAULT for event in recorder.events[start:]):
                raise ReplayError(
                    "A tool fault was handled inside the graph before checkpoint recovery."
                )

            if expected_fault is not None:
                raise ReplayError("The expected fault never reached checkpoint recovery.")

        final = await graph.aget_state(config)
        current = _checkpoint_id(final)
        if not current or current == source or final.next or final.interrupts:
            raise ReplayError(
                "Graph did not reach a new terminal checkpoint. Check for pending interrupts."
            )
        if not isinstance(output, Mapping):
            raise ReplayError("Expected a mapping from the completed graph.")
        recorder.record(
            EventKind.AGENT,
            "completed",
            framework="langgraph",
            thread_id=thread_id,
            step=(final.metadata or {}).get("step"),
            attempt=2 if source else 1,
        )
        return output
