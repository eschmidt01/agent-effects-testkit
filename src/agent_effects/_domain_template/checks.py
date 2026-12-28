"""Run three commit scenarios plus every reviewed JSON regression."""

import asyncio
from pathlib import Path

import pytest

from agent_effects import CallableAgentAdapter, FaultMode, ListDDMinReducer, TestCase
from agent_effects.pytest_plugin import assert_scenario

from .scenario import is_valid, make_case, outcome, run_agent
from .world import DOMAIN, QueueWorld

HERE = Path(__file__).parent
CASES = [make_case(mode) for mode in (None, *FaultMode)]
PARAMS = [pytest.param(case, id=case.id) for case in CASES]
for path in sorted((HERE / "regressions").glob("*.json")):
    regression = TestCase.model_validate_json(path.read_bytes())
    PARAMS.append(pytest.param(regression, id=path.stem))


@pytest.mark.parametrize("case", PARAMS)
def test_effects(case: TestCase) -> None:
    """Recreate the database per run and reduce only domain-valid failures."""
    asyncio.run(
        assert_scenario(
            case=case,
            world_factory=QueueWorld,
            agent=CallableAgentAdapter(DOMAIN, run_agent),
            contracts=(outcome,),
            is_valid=is_valid,
            reducers=(ListDDMinReducer(("requests",)),),
            artifact_dir=HERE / ".agent-effects" / "failures",
        )
    )
