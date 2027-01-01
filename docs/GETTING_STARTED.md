# Python quickstart

A worker queues an invoice. The database commits the insert, but the worker
times out before it receives a reply. Can the worker retry without creating
a second job?

This guide uses a local SQLite queue and pytest. For checkpoint recovery,
start with the [LangGraph example](LANGGRAPH.md).

## Install the public alpha

Use Git and Python 3.11–3.13. In a POSIX shell, create a virtual environment
at the root of your application or in an empty directory.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install pytest \
  'agent-effects-testkit @ git+https://github.com/eschmidt01/agent-effects-testkit@main'
agent-effects version
```

The examples run offline after installation. You can use synthetic inputs
throughout, without an API key or a model.

## Run three tests

```bash
agent-effects init-domain invoice_effects --output tests
python -m pytest -q tests/invoice_effects
```

Expect **three passing tests**. Each test checks the committed rows through
a separate database connection. The queue must contain one job for the right
order and payload, and all unrelated records must stay intact.

| Test | What the worker sees | What the database records on the first attempt |
| --- | --- | --- |
| Baseline | Success | One job |
| `timeout_before` | Timeout | No job |
| `timeout_after_commit` | Timeout | One job |

## Make the retry fail

In `tests/invoice_effects/agent.py`, change the key in the **second**
`enqueue` call from `key` to `key + "-retry"`. Run pytest again.

```bash
python -m pytest -q tests/invoice_effects
```

Only `timeout_after_commit` should fail. A new key tells the queue to create
a second job even though the first insert succeeded. Open the failure
directory printed by pytest. Compare `case.json` with `minimized-case.json`
to see which requests the reducer removed.

[Save the reduced case as a fourth test](WRAPPING_CALLABLES.md#keep-the-regression),
then restore the original retry key. All four tests should pass. To use
your own code, [replace the example callable](WRAPPING_CALLABLES.md#connect-a-callable)
and keep the isolated tool.

## Explore the built-in refund example

For a standalone example with a registered CLI reproducer, start from a
directory where `lost-ack-demo` does not yet exist.

```bash
agent-effects init ./lost-ack-demo --template lost-ack
cd lost-ack-demo
python -m pytest -q
```

The first test run intentionally fails. Set `bundle` to the directory printed
by pytest, then inspect the failure.

```bash
agent-effects bundle verify "$bundle"
agent-effects bundle inspect "$bundle"
agent-effects bundle report "$bundle" --open
agent-effects reproduce --dry-run "$bundle"
```

The commands above read the bundle without running a reproducer.
For this trusted example, `agent-effects reproduce "$bundle"` runs the
installed reproducer. Exit code 0 means the failure recurred with the same
[signature](FAILURE_SIGNATURES.md).

Set `STABLE_IDEMPOTENCY` to `True` in `policy.py` and rerun `python -m pytest -q`.
The retry now returns the original receipt and the test passes.

For a passing starter, use `agent-effects init ./my-agent-tests`. Keep
all writes in isolated test resources. The runner may call your code many
times while [reducing a failure](SHRINKING.md).
