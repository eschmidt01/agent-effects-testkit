# <img src="docs/assets/mark.svg" width="36" height="32" alt=""> Agent Effects

[![CI](https://github.com/eschmidt01/agent-effects-testkit/actions/workflows/ci.yml/badge.svg)](https://github.com/eschmidt01/agent-effects-testkit/actions/workflows/ci.yml)
[![LangGraph](https://github.com/eschmidt01/agent-effects-testkit/actions/workflows/langgraph.yml/badge.svg)](https://github.com/eschmidt01/agent-effects-testkit/actions/workflows/langgraph.yml)

**Test what your Python agent actually changed.** Agent Effects injects a
timeout before or after a write commits, checks the resulting state in pytest,
and reduces failures to smaller cases you can replay.

[Try the interactive demo](https://eschmidt01.github.io/agent-effects-testkit/#replay)
· [View the failure report](https://eschmidt01.github.io/agent-effects-testkit/reports/langgraph-replay.html)
· [Python quickstart](docs/GETTING_STARTED.md)
· [LangGraph guide](docs/LANGGRAPH.md)

<a href="https://eschmidt01.github.io/agent-effects-testkit/#replay">
  <picture>
    <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="docs/assets/replay-mobile-dark.png">
    <source media="(max-width: 600px)" srcset="docs/assets/replay-mobile-light.png">
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/replay-dark.png">
    <img src="docs/assets/replay-light.png" width="940" alt="The provider commits a 5,000-cent refund. Its reply is lost. A retry with a new key returns a successful receipt but leaves two refunds in the ledger.">
  </picture>
</a>

## Reproduce a duplicate refund

A provider accepts a refund just before the connection times out. LangGraph
resumes the failed node from a checkpoint. Can the application safely try again?
This example models a [reported recovery scenario](https://github.com/langchain-ai/langgraph/issues/9185)
using a real LangGraph checkpointer and a simulated provider.

Use Git and a fresh Python 3.11–3.13 environment. The examples run offline
after installation and need no model or API key. Install from `main` for the
current public alpha. The `0.1.0a1` release predates these examples.

```bash
python -m pip install \
  'agent-effects-testkit[langgraph] @ git+https://github.com/eschmidt01/agent-effects-testkit@main'
agent-effects langgraph --report
```

**Expect exit code 1.** All three policies return a successful receipt.
The first leaves two refunds for one approved payment.

| Recovery policy | Refund node runs | Provider writes | Receipt | Contract |
| --- | ---: | ---: | --- | --- |
| Retry with a new key | 2 | 2 | `re_002` | **Fail** |
| Reuse the planned key | 2 | 1 | `re_001` | Pass |
| Read the ledger before retrying | 2 | 1 | `re_001` | Pass |

Open the printed HTML report to see both commits. The reducer removes 15 of
16 payments while preserving the approval, the fault and the same failure.

### Check the fix on the reduced case

From a repository clone, use the checked-in bundle below. For an installed
copy, set `bundle` to the directory printed by the demo. All four commands
should exit 0. For `reproduce`, success means the original failure recurred.

```bash
bundle=tests/fixtures/failure_bundles/langgraph-replay
agent-effects bundle verify "$bundle"
agent-effects reproduce "$bundle"
agent-effects langgraph --from-bundle "$bundle" --agent idempotent
agent-effects langgraph --from-bundle "$bundle" --agent reconcile
```

To test your own graph, follow the [SQLite outbox example](examples/langgraph/test_outbox.py).
It checks committed rows through a separate connection. The [LangGraph adapter](docs/LANGGRAPH.md)
supports 1.2.12 through 1.2.x and tests one failed node on a fresh thread.
Concurrent delivery and process restarts are outside its scope.

## Test a Python callable

The core package works independently of LangGraph. From your application
root, generate a pytest package with an isolated SQLite queue.

```bash
python -m pip install pytest \
  'agent-effects-testkit @ git+https://github.com/eschmidt01/agent-effects-testkit@main'
agent-effects init-domain invoice_effects --output tests
python -m pytest -q tests/invoice_effects
```

Three tests should pass. Each requires exactly one job for the requested
order, with the correct payload.

| Case | What the first call does |
| --- | --- |
| Baseline | Writes the job and returns |
| `timeout_before` | Raises before writing anything |
| `timeout_after_commit` | Commits the job, then raises before returning |

Change the retry key in `tests/invoice_effects/agent.py` to `key + "-retry"`.
Only the last case should fail. [Connect your callable and keep the reduced input](docs/WRAPPING_CALLABLES.md)
as a fourth test, then restore the stable key.

For a custom provider, [mark the durable write](docs/COMMIT_BOUNDARIES.md)
in your test adapter and [define the expected outcome](docs/CONTRACTS.md).
Your application owns authorization, transaction handling and idempotency.

## Working with failure bundles

Use isolated test resources. Reduction can run your code repeatedly.
Bundles and [HTML reports](docs/REPORTS.md) may contain tool arguments,
identifiers and world state. Redact sensitive values before sharing.

`bundle verify`, `bundle inspect`, `bundle report` and `reproduce --dry-run`
read data without running a reproducer. Verification checks integrity against
an unsigned manifest. It cannot authenticate the author. `reproduce` executes
registered code from your environment. See the [threat model](docs/THREAT_MODEL.md).

## Contributing

A useful example shows two recovery policies under the same fault and
explains which outcome is safe. [Read the contributor guide](CONTRIBUTING.md),
[share alpha feedback](docs/ALPHA_FEEDBACK.md) or [report a security issue privately](SECURITY.md).

Licensed under [Apache 2.0](LICENSE). See [NOTICE](NOTICE) for attribution.
