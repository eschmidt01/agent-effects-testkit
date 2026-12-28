"""LangGraph bundles resolve only the built-in, versioned refund policies."""

from __future__ import annotations

import asyncio
import sys
from importlib.metadata import PackageNotFoundError
from pathlib import Path

import pytest

import agent_effects.reproduction as reproduction
from agent_effects.artifacts import FailureBundle, FailureStore
from agent_effects.models import TestCase
from agent_effects.reproduction import ReproductionError

PREFIX = "agent-effects.langgraph.refund/"


@pytest.mark.parametrize("policy", ["naive", "idempotent", "reconcile"])
def test_dry_run_needs_neither_integration_nor_extra(
    policy: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    modules = ("agent_effects.integrations.langgraph", "langgraph")
    for module in modules:
        monkeypatch.delitem(sys.modules, module, raising=False)
    identifier = f"{PREFIX}{policy}/v1"
    description = reproduction.inspect_registered_reproducer(identifier)
    assert "built-in" in description and identifier in description
    assert all(module not in sys.modules for module in modules)


@pytest.mark.parametrize("suffix", ["naive", "naive/v2", "overreading/v1", "../naive/v1"])
def test_unknown_langgraph_ids_never_fall_back_to_plugins(
    suffix: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        reproduction,
        "entry_points",
        lambda **_: pytest.fail("unknown built-in ID consulted installed plugins"),
    )
    identifier = PREFIX + suffix
    with pytest.raises(ReproductionError, match="unknown built-in"):
        reproduction.inspect_registered_reproducer(identifier)
    with pytest.raises(ReproductionError, match="unknown built-in"):
        asyncio.run(reproduction.run_registered_reproducer(identifier, TestCase(id="invalid")))


def test_invalid_refund_domain_is_rejected_before_loading_the_extra() -> None:
    from agent_effects.integrations.langgraph.refund import make_case

    case = make_case().model_copy(update={"actor": {}})
    with pytest.raises(ReproductionError, match="invalid LangGraph refund case"):
        asyncio.run(reproduction.run_registered_reproducer(PREFIX + "naive/v1", case))


@pytest.mark.parametrize("installed", [None, "1.1.0"], ids=["missing", "incompatible"])
def test_dependency_error_preserves_the_install_hint(
    installed: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    from agent_effects.integrations.langgraph import replay
    from agent_effects.integrations.langgraph.refund import make_case

    def version(package: str) -> str:
        assert package == "langgraph"
        if installed is None:
            raise PackageNotFoundError(package)
        return installed

    monkeypatch.setattr(replay, "version", version)
    with pytest.raises(ReproductionError) as caught:
        asyncio.run(reproduction.run_registered_reproducer(PREFIX + "naive/v1", make_case()))
    assert (installed or "missing") in str(caught.value)
    assert "agent-effects-testkit[langgraph]" in str(caught.value)


def test_verified_bundle_replays_the_same_failure_and_supports_repaired_policies(
    tmp_path: Path,
) -> None:
    pytest.importorskip("langgraph")
    from agent_effects.integrations.langgraph.refund import make_case, run_case

    result = asyncio.run(run_case(make_case(), "naive"))
    assert result.signature == ("duplicate_business_effect", "refund_cardinality")
    bundle = FailureBundle.load(FailureStore(tmp_path).write(result))
    outcome = asyncio.run(reproduction.reproduce_bundle(bundle))
    assert outcome.matched
    assert outcome.result.events == result.events
    for policy in ("idempotent", "reconcile"):
        identifier = f"{PREFIX}{policy}/v1"
        repaired = asyncio.run(
            reproduction.run_registered_reproducer(identifier, bundle.minimized_case)
        )
        assert repaired.reproducer_id == identifier
        assert repaired.passed, repaired.contracts.violations


def test_published_bundle_matches_the_live_graph_and_reduces_to_one_payment() -> None:
    pytest.importorskip("langgraph")
    from agent_effects.integrations.langgraph.demo import reduce_failure
    from agent_effects.integrations.langgraph.refund import make_case, run_case

    fixture = Path(__file__).parent / "fixtures" / "failure_bundles" / "langgraph-replay"
    bundle = FailureBundle.load(fixture)
    fresh = asyncio.run(run_case(make_case(), "naive"))
    assert fresh.model_copy(update={"elapsed_ms": bundle.result.elapsed_ms}) == bundle.result
    reduction = asyncio.run(reduce_failure(fresh, "naive"))
    assert reduction.minimized == bundle.minimized_case
    original = fresh.case.world["payments"]
    assert isinstance(original, list) and len(original) == 16
    assert reduction.minimized.world["payments"] == original[:1]
    assert asyncio.run(reproduction.reproduce_bundle(bundle)).matched
