# Testing strategy

## Goals

The suite must prove semantic correctness, determinism, portability, and useful
shrinking. High test counts are not enough if worlds are invalid or oracles are
weak.

## Test layers

### Unit tests

Cover:

- portable model validation and JSON round trips;
- operation occurrence counting;
- before/after-commit event order;
- contract composition and fail-closed behavior;
- reducer candidate generation;
- artifact layout and loading;
- CLI exit codes and messages.

### Scenario tests

The refund domain is an executable specification:

- naive retry duplicates under lost acknowledgement;
- stable idempotency passes all initial fault modes;
- reconciliation passes through a different trace;
- unauthorized/unapproved cases do not mutate state;
- sensitive overreading fails despite correct operational state.

The generated domain is tested as an installed package and as editable source.
`tests/test_domain_workflow.py` changes the retry key, checks the specific
violation and commit sequence, verifies the reduced bundle, copies the case
into the regression directory, and proves the same test passes after the fix.
It also runs an alternate reconciliation policy against the same contracts.
`scripts/clean_room_acceptance.py` exercises generation and all three execution
scenarios from the wheel without the source checkout on the import path.

### LangGraph checkpoint recovery

Use a real `InMemorySaver`. Assert the plan ran once and the failed node ran
twice, then count durable effects independently. The [refund example](LANGGRAPH.md)
checks three policies against a clean control and both timeout boundaries.
The SQLite outbox example checks committed rows through a separate connection.

Negative cases include a stale thread, a plain timeout, a missing commit
marker, a swallowed fault and an approval interrupt. Hold a tool after commit
with an `asyncio.Event` to test release and cancellation without relying on
sleeps. Verify the final snapshot and exactly one cleanup in both cases.

### Property-based tests

With the Hypothesis extra installed, generate combinations of:

- fault mode;
- approval and authorization state;
- irrelevant records;
- later: retries, existing effects, duplicate events, and concurrency schedules.

Every generated world must satisfy its validity predicate before execution.
Robust implementations should satisfy contracts for the full generated space.

### Shrinker tests

A shrinker test must establish:

1. the original case fails;
2. irrelevant state or faults exist;
3. the reduced case retains the target signature;
4. the reduced case is valid;
5. every accepted step strictly reduces complexity;
6. rerunning the reduced case reproduces deterministically.

### Adapter contract tests

Every external adapter should pass a shared conformance suite:

- independent world per trial;
- stable initial/final snapshots;
- close called once;
- faults target the intended occurrence;
- no secrets in portable data;
- network failures map to explicit runner errors;
- deterministic scripted-agent path for CI.

### Mutation and negative testing

Add deliberate broken implementations and prove contracts catch them. Useful
mutants include:

- changing the idempotency key on retry;
- omitting authorization at execution;
- accepting a timeout-after-commit without reconciliation;
- duplicate event processing;
- overreading sensitive fields;
- returning success without a state mutation;
- state mutation with an error response.

## Local commands

```bash
uv sync --locked --extra dev
uv run --no-sync coverage run -m pytest
uv run --no-sync coverage report --omit='*/agent_effects/integrations/*'
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync mypy --strict src tests
uv run --no-sync python -m compileall -q src tests examples

# Include the optional framework and the SQLite graph example.
uv sync --locked --extra dev --extra langgraph
uv run --no-sync pytest --cov=agent_effects --cov-report=term-missing
uv run --no-sync mypy --strict src tests examples/langgraph
```

## CI matrix

Core CI runs the deterministic and property suites on Python 3.11–3.13
with LangGraph absent. Separate jobs check lint, formatting, typing, docs,
distributions and installed-wheel workflows.

The [LangGraph workflow](https://github.com/eschmidt01/agent-effects-testkit/blob/main/.github/workflows/langgraph.yml)
checks the optional dependency, runs the full suite including the examples,
and checks types against the installed framework. Both workflows enforce
90% coverage with branch tracking. The framework job includes the integration
modules in its coverage calculation.

| Python | LangGraph | Purpose |
| --- | --- | --- |
| 3.11 | 1.2.12 | Minimum supported version |
| 3.12 | Version from `uv.lock` | Reproduce the development environment |
| 3.13 | 1.2.25 | Explicit compatibility pin |

A separate Python 3.12 job installs the wheel with just the public
`langgraph` extra, verifies and reproduces the reduced case, then runs both
safe policies from outside the checkout.

## Release gates

- no skipped deterministic tests;
- optional skips clearly identify missing extras;
- core branch coverage at least 90% before stable release;
- no warnings from pytest, build, or package metadata;
- naive demo fails for the expected signature;
- robust demos pass;
- reduced bundle verifies and reproduces;
- docs commands are exercised in CI where practical.
