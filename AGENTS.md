# Coding agent guide

Start from the requested change or issue. See [CONTRIBUTING.md](CONTRIBUTING.md)
for setup and review. Use [TASKS.md](TASKS.md) when working on a backlog
item. Keep changes focused on the request.

## Where to start

Read the [README](README.md), the relevant [architecture](docs/ARCHITECTURE.md)
section and any applicable [decisions](docs/adr/). The Python package lives
under `src/agent_effects/`. The [refund example](src/agent_effects/examples/refund.py)
is an executable specification.

- `models.py` and `artifacts.py` define portable data and local failure bundles.
  Preserve versioned, finite JSON and deterministic output apart from timestamps.
- `faults.py` schedules a unique rule per operation and occurrence. Fire
  `timeout_before` before the write and `timeout_after_commit` only after
  exactly one `mark_committed()`. A transport timeout alone proves neither.
- `runner.py` isolates case evidence, snapshots the world before and after the
  trial, and closes it. Preserve final state and a failed `TrialResult` on
  agent exceptions. Never catch `BaseException`.
- `contracts.py` checks outcomes deterministically and fails closed on oracle
  errors. Allow different safe recovery paths. Keep distinct failures
  distinguishable during reduction.
- `shrink.py` must check domain validity, strictly reduce complexity and
  preserve the failure signature.

## Changes and checks

Use explicit types and docstrings for public interfaces. Keep optional
frameworks out of core imports and tests independent of network services,
models and credentials. Use synthetic data. Never add hidden telemetry.

Add a minimal regression for each bug. Follow the [testing strategy](docs/TESTING_STRATEGY.md)
for the CI matrix. Run the relevant commands from the repository root.

```bash
uv sync --locked --extra dev
uv run --no-sync make check
uv sync --locked --extra dev --extra langgraph --extra docs
uv run --no-sync make check-langgraph check-docs
uv build
```

The naive refund demo should exit 1. Idempotent and reconciliation demos
should exit 0. Report the checks run and any remaining limitations in the PR.

Document behavior changes. For schema changes, include a version, round-trip
tests and migration notes. Follow [governance](GOVERNANCE.md) for changes to
compatibility, scope or security boundaries. Require a reviewed
[threat model](docs/THREAT_MODEL.md) update before introducing arbitrary
subprocesses, containers or execution of untrusted code.
Keep runtime enforcement, hosted services and model grading outside the
[product scope](docs/PRODUCT_SPEC.md).
