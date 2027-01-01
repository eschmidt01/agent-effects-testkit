# Contributing to Agent Effects

A good first contribution is a small example of a retry that appears to
succeed but leaves the wrong state. A failing test, a clearer error message
or a correction to the docs is welcome on its own.

Search [existing issues](https://github.com/eschmidt01/agent-effects-testkit/issues)
before opening a new one. For a substantial change to the API, schemas or
project scope, discuss the design first. See [governance](GOVERNANCE.md)
and the [architecture decisions](docs/adr/). Report vulnerabilities
[privately](SECURITY.md).

## Set up a checkout

Install [uv](https://docs.astral.sh/uv/), Python 3.11–3.13 and Make. From
the repository root, install the locked development dependencies and run
the core checks.

```bash
uv sync --locked --extra dev
uv run --no-sync make check
```

This runs lint, formatting checks, strict typing, tests, coverage and
compilation. For a faster feedback loop, run a single test module with
`uv run --no-sync pytest -q tests/test_refund_example.py`. The core suite
runs offline after installation.

## Reproduce a retry bug

With the development environment above, generate a package in a fresh
temporary directory. These commands use a POSIX shell.

```bash
workdir=$(mktemp -d)
uv run --no-sync agent-effects init-domain my_effects --output "$workdir"
uv run --no-sync python -m pytest -q "$workdir/my_effects"
```

All three tests should pass. In the generated `my_effects/agent.py`, change
the second `enqueue` call to use `key + "-retry"` and run pytest again.
Only the timeout after commit should fail. The worker returned success,
but the database now holds two jobs for one request.

Review `minimized-case.json` in the printed bundle directory. Copy it to
`$workdir/my_effects/regressions/lost_ack.json`, then restore the stable
key and rerun pytest. All four tests should pass. The
[callable guide](docs/WRAPPING_CALLABLES.md#keep-the-regression) explains
how to keep a regression in your own project.

If you are changing the generator, edit the
[template](src/agent_effects/_domain_template) and run
`tests/test_domain_generation.py` and `tests/test_domain_workflow.py`.

## Check the affected areas

Each `uv sync` below selects the extras for that check. Use the same
[Make targets as CI](docs/TESTING_STRATEGY.md#local-commands).

```bash
# LangGraph integration and SQLite outbox
uv sync --locked --extra dev --extra langgraph
uv run --no-sync make check-langgraph

# Strict docs build and link checks
uv sync --locked --extra dev --extra docs
uv run --no-sync make check-docs
```

For [LangGraph changes](docs/LANGGRAPH.md), include a clean control and a
case where the provider commits before the acknowledgement is lost. Check
the stored rows independently of the response, as in the
[SQLite outbox test](examples/langgraph/test_outbox.py). For lockfile
changes, follow the [dependency update guide](SECURITY.md#dependency-updates).

## Open a pull request

- Describe the problem, expected outcome and how to reproduce it. Link a
  relevant issue if one exists. Include the commands you ran and their results.
- Keep the change focused. Include a regression for a bug fix. For shrinker
  changes, show the original and reduced inputs and explain why both are valid
  and fail in the same way.
- Keep contracts deterministic and allow different safe recovery paths. Keep
  framework integrations optional and examples free of model calls.
- Use synthetic data. Leave out secrets, customer identifiers, generated
  projects and raw bundles. Credit public sources for incident examples.
- Update the docs and changelog for public behavior changes. Explain security,
  privacy and compatibility effects. Changes to `v1alpha1` schemas require
  migration notes and round-trip tests.

Use short, imperative commit summaries. See the [roadmap](docs/ROADMAP.md)
for current priorities and the [backlog](TASKS.md) for more ideas.
