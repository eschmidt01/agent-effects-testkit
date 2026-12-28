"""Small pytest surface; business-specific contracts remain normal Python."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from _pytest.config import Config

    from .models import TestCase, TrialResult
    from .protocols import AgentAdapter, CaseValidator, Contract, Reducer, WorldFactory
    from .runner import TrialRunner
    from .shrink import HierarchicalShrinker


def pytest_configure(config: Config) -> None:
    config.addinivalue_line(
        "markers",
        "agent_effects: deterministic world-state contract test for an agent",
    )


@pytest.fixture
def agent_effects_runner(tmp_path: Path) -> TrialRunner:
    from .runner import TrialRunner

    return TrialRunner(artifact_dir=tmp_path / "agent-effects-failures")


def _failure_message(result: TrialResult) -> str:
    lines = ["Agent Effects contracts failed:"]
    for violation in result.contracts.violations:
        lines.append(f"- [{violation.code}] {violation.message}")
    if result.artifact_path:
        lines.append(f"Failure bundle: {result.artifact_path}")
    return "\n".join(lines)


def assert_contracts(result: TrialResult) -> None:
    """Raise with the failed contract codes and any recorded bundle path."""

    if not result.passed:
        raise AssertionError(_failure_message(result))


async def assert_scenario(
    *,
    case: TestCase,
    world_factory: WorldFactory,
    agent: AgentAdapter,
    contracts: Iterable[Contract],
    is_valid: CaseValidator,
    artifact_dir: Path,
    reducers: Iterable[Reducer] = (),
    shrinker: HierarchicalShrinker | None = None,
    reproducer_id: str | None = None,
) -> None:
    """Check a valid case and save one verified bundle on failure.

    Supplying reducers opts into rerunning the agent in fresh worlds to reduce
    deterministic contract failures. Leave them empty for single execution.
    """

    from .artifacts import FailureStore
    from .models import EventKind
    from .runner import TrialRunner
    from .shrink import HierarchicalShrinker
    from .signatures import extract_failure_signature

    checks = tuple(contracts)
    reductions = tuple(reducers)
    if not checks:
        raise ValueError("assert_scenario requires at least one contract")
    if not is_valid(case):
        raise ValueError(f"Domain validity check rejected case {case.id!r}")

    runner = TrialRunner()

    async def evaluate(candidate: TestCase) -> TrialResult:
        return await runner.run(
            case=candidate,
            world_factory=world_factory,
            agent=agent,
            contracts=checks,
            reproducer_id=reproducer_id,
            write_failure=False,
        )

    result = await evaluate(case)
    if result.passed:
        return

    message = _failure_message(result)
    for event in result.events:
        if event.kind is EventKind.FAULT:
            message += (
                f"\nInjected {event.data.get('mode')} on {event.operation} "
                f"attempt {event.data.get('occurrence')}"
            )
    reduction = None
    if (
        reductions
        and not result.lifecycle_failures
        and not {"agent_error", "contract_error", "fault_target_not_observed"}.intersection(
            result.signature
        )
    ):
        reduction = await (shrinker or HierarchicalShrinker()).shrink(
            case=case,
            target_signature=extract_failure_signature(result),
            evaluate=evaluate,
            reducers=reductions,
            is_valid=is_valid,
        )
        message += f"\nReduction: {reduction.stop_reason.value}"
        for name, before in case.world.items():
            after = reduction.minimized.world.get(name)
            if isinstance(before, list) and isinstance(after, list) and len(after) < len(before):
                message += f"\n  {name}: {len(before)} → {len(after)}"
    try:
        path = FailureStore(artifact_dir).write(result, shrink=reduction)
    except (OSError, ValueError) as exc:
        pytest.fail(
            f"{message}\nCould not save failure bundle ({type(exc).__name__}): {exc}",
            pytrace=False,
        )
    if path.is_relative_to(Path.cwd()):
        path = path.relative_to(Path.cwd())
    pytest.fail(f"{message}\nFailure bundle: {path}", pytrace=False)
