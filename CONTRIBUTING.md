# Contributing

Thank you for helping make side-effecting agents safer to test.

## Before opening code

- Read `AGENTS.md`, `docs/PRODUCT_SPEC.md`, and the relevant ADR.
- Search [existing issues](https://github.com/eschmidt01/agent-effects-testkit/issues)
  and `TASKS.md`.
- For substantial behavior or schema changes, open a design issue first.
- Keep contributions within the narrow testing boundary.

## Setup

```bash
uv sync --locked --extra dev
uv run --no-sync make check
```

This runs the core tests and the same lint, formatting, type, compilation
and [coverage checks](docs/TESTING_STRATEGY.md#reading-coverage) as CI.
For a quick test run, use `uv run --no-sync pytest`.

A minimal offline test is:

```bash
PYTHONPATH=src pytest -q
python -m compileall -q src tests examples scripts
```

## Working on LangGraph recovery

Start with the [checkpoint guide](docs/LANGGRAPH.md) and
[SQLite outbox test](examples/langgraph/test_outbox.py). Run the optional
suite from the repository root.

```bash
uv sync --locked --extra dev --extra langgraph
uv run --no-sync make check-langgraph
```

Include a clean control and a case that fails only after a committed write
loses its acknowledgement. Check the stored rows even when the graph returns
success. Run the [local checks](docs/TESTING_STRATEGY.md#local-commands)
before opening a PR. Keep examples synthetic and free of model calls.

## Pull requests

[Open a pull request](https://github.com/eschmidt01/agent-effects-testkit/compare)
only after the local checks pass. A pull request should:

- solve one coherent problem;
- include deterministic regression tests;
- add property tests when input-space exploration matters;
- preserve framework neutrality in core;
- update docs and changelog for public behavior;
- explain privacy, security, and compatibility consequences;
- include before/after failure bundle examples for shrinker changes.

## Design expectations

- Contracts specify valid outcomes, not one exact trace.
- Faults describe semantic timing at the business operation boundary.
- Shrinkers only accept strictly smaller, domain-valid cases.
- Portable artifacts contain JSON-compatible data and no secrets.
- Optional framework integrations live behind extras and isolated modules.
- Production incident-derived fixtures must be synthetic and source-attributed.

## Commit messages

Use an imperative summary under 72 characters where practical. Prefixes such as
`feat:`, `fix:`, `docs:`, `test:`, and `refactor:` are welcome but not required.

## Compatibility

Changes to `v1alpha1` schemas require a migration note. Breaking public API
changes during alpha are allowed only with tests and changelog documentation.

## First contribution from a retry bug

Reproduce the example from the checkout before changing the toolkit.

```bash
uv run pytest -q tests/test_domain_workflow.py
uv run agent-effects init-domain my_effects --output /tmp/agent-effects-trial
uv run python -m pytest -q /tmp/agent-effects-trial/my_effects
```

In the generated package, introduce a plausible mistake in the retry policy.
Try returning success after a timeout without checking whether the job exists.
Which of the three tests should fail? Then implement a read after the timeout
and rerun the same tests. See [the callable guide](docs/WRAPPING_CALLABLES.md)
for how to save a reduced regression.

For a pull request, move the smallest useful synthetic example into the
relevant test module. Include the operation and commit point, the expected
business state, the observed violation code, and a safe implementation that
satisfies the same contract. Explain why an existing test misses it. Leave out
generated projects, raw bundles, real identifiers and customer data.

The source for `init-domain` lives in [the template package](src/agent_effects/_domain_template).
Edit the normal typed modules there. The generator copies `checks.py` as
`test_effects.py` and substitutes the validated domain name. Run
`tests/test_domain_generation.py` for path handling and
`tests/test_domain_workflow.py` for the full failure, reduction and replay loop.
