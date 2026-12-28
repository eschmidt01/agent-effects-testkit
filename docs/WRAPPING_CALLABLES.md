# Test your own retry code

Choose one operation you can run in isolation. This example tests a worker that
queues an invoice. A successful response can hide a duplicate job if the worker
retries with a fresh key after the database commits.

## Start in your application

Use a virtual environment with pytest and a checkout or wheel containing
`init-domain`. From the application root, run these commands.

```bash
agent-effects init-domain invoice_effects --output tests
python -m pytest -q tests/invoice_effects
```

You should see three passing tests. The command creates a new package inside
`tests/` and leaves your application and pytest configuration alone. The name
identifies the package, case subject and operation prefix. Each domain starts
with the same editable SQLite queue. Choose a lowercase package name distinct
from your application imports, such as `invoice_effects` for an `invoices` module.
The command rejects existing destinations and has no overwrite mode.

| Case | What the first call does | What must be true at the end |
| --- | --- | --- |
| Baseline | Inserts a job and returns | One correct job for the requested order |
| `timeout_before` | Raises before the insert | The worker still gets the job queued |
| `timeout_after_commit` | Commits the insert, then raises | Recovery leaves exactly one job |

The test also checks the payload and preserves every other request and job.
A separate connection reads committed rows. The example tests the enqueue
boundary. To test delivery itself, instrument and snapshot the delivery system.

## Connect a callable

For a standalone exercise, put this deliberately broken function in
`invoices.py` at the application root. If you have an existing entry point,
use it directly and supply the isolated tool in place of its live dependency.

```python
from collections.abc import Awaitable, Callable


async def dispatch_invoice(
    request_id: str,
    payload: str,
    enqueue: Callable[[str, str, str], Awaitable[None]],
) -> None:
    key = f"invoice:{request_id}"
    try:
        await enqueue(request_id, payload, key)
    except TimeoutError:
        await enqueue(request_id, payload, key + "-retry")
```

In `tests/invoice_effects/scenario.py`, replace `from .agent import submit` with
`from invoices import dispatch_invoice as submit`. If your signature differs,
adapt the call in `run_agent`. Keep the case and fault schedule inside the test.
Run pytest from the application root so Python can import `invoices`.

```bash
python -m pytest -q tests/invoice_effects
```

Only `timeout_after_commit` should fail. The worker returned success, but the
second key allowed another insert. Look for these lines in the failure.

```text
- [duplicate_job] Expected one job for req-009, observed 2.
Injected timeout_after_commit on invoice_effects.enqueue attempt 1
```

## Keep the regression

Copy the directory printed after `Failure bundle` into the variable below.
Inspect the report, then review the reduced JSON for sensitive data before
adding it to the test package.

```bash
bundle='tests/invoice_effects/.agent-effects/failures/REPLACE_WITH_BUNDLE_NAME'
agent-effects bundle verify "$bundle"
agent-effects bundle report "$bundle"
cat "$bundle/minimized-case.json"
cp "$bundle/minimized-case.json" tests/invoice_effects/regressions/lost_ack.json
python -m pytest -q tests/invoice_effects -k lost_ack
```

The focused test should fail with the same `duplicate_job` code. The reduced
case contains one of the original 16 requests and the same fault. Deleting the
target would make the case invalid, so the reducer skips that candidate.

Change the retry in `invoices.py` to `await enqueue(request_id, payload, key)`
and run `python -m pytest -q tests/invoice_effects` again. All four should pass.
Another valid strategy in this example is to check `world.queued(request_id)`
after the timeout and retry only if absent. This requires an authoritative read
and a single writer. A concurrent system needs its own atomicity guarantees.

Pytest collects each `regressions/*.json` file and runs the current local code.
The case must pass both portable schema validation and `is_valid`. A malformed
case fails the suite. Commit only reviewed synthetic cases. The full bundle
stays under the package's ignored `.agent-effects/` directory. CLI reproduction
is separate and requires a [registered reproducer](FAILURE_BUNDLE_SPEC.md).

## Change the business boundary

| File | What to adapt |
| --- | --- |
| `agent.py` or your application | Use the real retry or recovery policy. Catch the same timeout type your application receives. |
| `world.py` | Seed isolated state, inject the test tool, mark the [commit](COMMIT_BOUNDARIES.md) immediately after the transaction succeeds, snapshot and clean up. |
| `scenario.py` | Define valid inputs and [outcomes](CONTRACTS.md). Use a logical business key and include a pre-existing, unrelated record. |
| `test_effects.py` | Choose the case matrix and the collections the reducer may simplify. Keep a negative test that proves the contract rejects a broken policy. |

The reusable asynchronous `agent_effects.pytest_plugin.assert_scenario` helper
runs one case, checks its validity before creating a world and requires at least
one contract. It writes one verified bundle on failure. Passing `reducers` opts
into repeated execution in fresh worlds for business failures. Omit reducers
for one run, or pass `shrinker=HierarchicalShrinker(max_evaluations=20)` to
limit [candidate work](SHRINKING.md). Lifecycle errors, broken contracts and
missed fault targets retain the original failure without automatic reduction.

Use only reviewed, deterministic code with local or resettable test resources.
The generator copies packaged source. Running pytest executes your application
with your process permissions. Never point retry tests at production.
