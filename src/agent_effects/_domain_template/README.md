# example_domain transaction tests

Run `python -m pytest -q` here. Each case creates a temporary SQLite database.
The committed effect is a queued job. Downstream processing is outside this test.

## Catch a retry bug

Change the call inside `except TimeoutError` in `agent.py` to
`await enqueue(request_id, payload, key + "-retry")`. Run the tests again.
Only the lost acknowledgement should fail. A different key lets the queue
accept two jobs for one request.

1. Copy the printed failure directory into the **bundle** variable below.
2. Verify and inspect the evidence. Review the JSON for sensitive data.
3. Save just the reduced case, then restore the stable key and run all four tests.

```bash
bundle='.agent-effects/failures/REPLACE_WITH_BUNDLE_NAME'
agent-effects bundle verify "$bundle"
agent-effects bundle report "$bundle"
cp "$bundle/minimized-case.json" regressions/lost_ack.json
python -m pytest -q -k lost_ack
```

The focused test should still fail before the fix. Pytest uses the local
application code for each reviewed JSON file in `regressions/`. No registered
CLI reproducer is needed. Keep raw bundles and generated reports private.

## Connect your application

Run pytest from the application root with the package path the CLI printed,
so Python can import your local modules. Use a test package name distinct
from your application imports.

- Replace `submit` in `agent.py` or change the import and call in `scenario.py`.
  Pass only the isolated tool to your code. It receives ordinary timeouts.
- In `world.py`, implement the test store, take independent snapshots and mark
  the commit immediately after the transaction succeeds. Each rerun needs fresh state.
- In `scenario.py`, update the fixture, its validity rules and the outcome contract
  together. Change the collection path in `test_effects.py` if you rename requests.
- Use only resettable local test resources. Reducers execute the agent repeatedly.
  Set `reducers=()` for a single execution per case. Never use live credentials.
