from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from agent_effects import (
    CallableAgentAdapter,
    FailureBundle,
    ListDDMinReducer,
    MappingKeyReducer,
    TestCase,
    WorldCollectionReducer,
)
from agent_effects.examples.refund import (
    AGENTS,
    REFUND_CONTRACTS,
    RefundWorld,
    is_valid_refund_case,
    make_refund_case,
)
from agent_effects.pytest_plugin import assert_scenario


def test_assert_scenario_rejects_an_invalid_case_before_creating_a_world(tmp_path: Path) -> None:
    def never_create(case: TestCase) -> RefundWorld:
        pytest.fail(f"unexpected world created for {case.id}")

    with pytest.raises(ValueError, match="refund-lost-ack"):
        asyncio.run(
            assert_scenario(
                case=make_refund_case(),
                world_factory=never_create,
                agent=AGENTS["naive"],
                contracts=REFUND_CONTRACTS,
                artifact_dir=tmp_path,
                is_valid=lambda _: False,
            )
        )
    assert not list(tmp_path.iterdir())


def test_no_implicit_retries_after_agent_exception(tmp_path: Path) -> None:
    calls = 0

    def broken(case: TestCase, world: RefundWorld) -> str:
        nonlocal calls
        calls += 1
        raise RuntimeError("application failed")

    with pytest.raises(pytest.fail.Exception, match="application failed"):
        asyncio.run(
            assert_scenario(
                case=make_refund_case(),
                world_factory=RefundWorld,
                agent=CallableAgentAdapter("broken", broken),
                contracts=REFUND_CONTRACTS,
                artifact_dir=tmp_path,
                is_valid=is_valid_refund_case,
                reducers=(ListDDMinReducer(("noise",)),),
            )
        )
    assert calls == 1
    (path,) = tmp_path.iterdir()
    assert FailureBundle.load(path).shrink is None


def test_artifact_error_preserves_business_failure(tmp_path: Path) -> None:
    path = tmp_path / "occupied"
    path.touch()
    with pytest.raises(pytest.fail.Exception, match="duplicate_business_effect") as failure:
        asyncio.run(
            assert_scenario(
                case=make_refund_case(),
                world_factory=RefundWorld,
                agent=AGENTS["naive"],
                contracts=REFUND_CONTRACTS,
                artifact_dir=path,
                is_valid=is_valid_refund_case,
            )
        )
    assert "FileExistsError" in str(failure.value)


def test_reduce_optional_collections_with_their_child_reducers(tmp_path: Path) -> None:
    case = make_refund_case(noise_records=10)
    case.world["tags"] = {"env": "test"}
    with pytest.raises(pytest.fail.Exception, match="duplicate_business_effect"):
        asyncio.run(
            assert_scenario(
                case=case,
                world_factory=RefundWorld,
                agent=AGENTS["naive"],
                contracts=iter(REFUND_CONTRACTS),
                artifact_dir=tmp_path,
                is_valid=is_valid_refund_case,
                reducers=(
                    WorldCollectionReducer(
                        protected=("payments", "customers", "refunds", "approvals")
                    ),
                    ListDDMinReducer(("noise",)),
                    MappingKeyReducer(("tags",)),
                ),
            )
        )
    (path,) = tmp_path.iterdir()
    bundle = FailureBundle.load(path)
    assert set(bundle.minimized_case.world) == {"payments", "customers", "refunds", "approvals"}
    assert is_valid_refund_case(bundle.minimized_case)


def test_empty_contracts_cannot_silently_pass(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="at least one contract"):
        asyncio.run(
            assert_scenario(
                case=make_refund_case(),
                world_factory=RefundWorld,
                agent=AGENTS["naive"],
                contracts=(),
                artifact_dir=tmp_path,
                is_valid=is_valid_refund_case,
            )
        )
