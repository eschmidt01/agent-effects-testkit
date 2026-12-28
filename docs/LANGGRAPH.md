# Test a LangGraph checkpoint resume

**Can one planned refund turn into two committed refunds?** A checkpoint saves
the graph's progress. A provider can accept a write just before the node loses
its reply. On recovery the plan is still there, but the node runs again.

[Open the failure report](reports/langgraph-replay.html){ .md-button .md-button--primary }
[Compare retry policies](index.md){ .md-button }

## Run it locally

Use a fresh Python 3.11–3.13 environment with Git. The integration is available
from source on `main`. After installation the demo runs offline with synthetic
payments, a real LangGraph `StateGraph` and an `InMemorySaver`. No API key is needed.

```bash
python -m pip install 'agent-effects-testkit[langgraph] @ git+https://github.com/eschmidt01/agent-effects-testkit@main'
agent-effects langgraph --report
```

**Expect exit code 1.** The command runs three separate trials. All three
graphs return a successful receipt. The first leaves two refunds in the ledger.

| Recovery policy | Plan runs | Refund node runs | Provider writes | Receipt | Contract |
| --- | ---: | ---: | ---: | --- | --- |
| New key on every attempt | 1 | 2 | 2 | `re_002` | Fail |
| Reuse the planned key | 1 | 2 | 1 | `re_001` | Pass |
| Read the ledger first | 1 | 2 | 1 | `re_001` | Pass |

Open the printed HTML file. In **Event timeline**, find the first
`commit` for `issue_refund`, then `fault`, `checkpoint` and `resume`. A second
`commit` with a different key explains why the contract failed. In **Structured
state diff**, both records refer to `pay-001`. Counting node entries alone
would incorrectly flag both safe policies.

### Move the fault across the commit

```bash
agent-effects langgraph --fault none
agent-effects langgraph --fault timeout_before
agent-effects langgraph --agent idempotent
agent-effects langgraph --agent reconcile --json
```

Each command above exits 0. With no fault the write node runs once. A timeout
before commit gives every policy another chance to write, with no first refund
to duplicate. The default `timeout_after_commit` requires the tool to mark a
real write before the testkit loses its acknowledgement.

A stable key works when the provider enforces uniqueness for that logical
operation. Generate it in the plan or derive it from a durable request ID.
The reconciliation example assumes one approved full refund per payment
and an authoritative read. A stale read, concurrent writer or legitimate
second partial refund changes the problem. Model those rules in your own test.

## Test your graph in pytest

Start with the [runnable SQLite outbox test](https://github.com/eschmidt01/agent-effects-testkit/blob/main/examples/langgraph/test_outbox.py).
It queues a shipment notification and checks committed rows through a separate
connection. From a clone, run all four tests.

```bash
uv run --extra dev --extra langgraph pytest -q examples/langgraph/test_outbox.py
```

Three cases check one enqueue with a stable key. The fourth catches a broken
policy that queues two notices while reporting success. Copy the file to your
tests and replace the example nodes and tool with your application code.
Give every trial an isolated database and a fresh saver.

### 1. Mark the write inside your tool

The [commit boundary](COMMIT_BOUNDARIES.md) belongs immediately after the
database commits. Count a new insert once. A duplicate-key hit that returns
an existing record creates no new effect. For an async outbox client the
instrumented part of your tool could look like this.

```python
async with world.faults.operation("enqueue", key=key) as effect:
    inserted = await outbox.insert_and_commit(key, shipment)
    if inserted:
        effect.mark_committed(shipment=shipment)
```

Let the injected exception escape the node during this test.

### 2. Run the compiled graph

Inside the async test adapter, use the recorder shared by your tools. Supply the
single fault you intend to exercise. Pass `None` explicitly for a clean control.

```python
from agent_effects.integrations.langgraph import replay_after_fault
from langgraph.checkpoint.memory import InMemorySaver

output = await replay_after_fault(
    builder.compile(checkpointer=InMemorySaver()),
    case.goal,
    thread_id=case.id,
    recorder=world.recorder,
    expected_node="notify",
    expected_fault=case.faults[0] if case.faults else None,
)
```

If your nodes use LangGraph's `Runtime`, supply `context=your_test_context`.
Both invocations receive it. Use a synthetic thread ID, since the ID is
recorded in the trace. Keep provider clients and credentials out of graph
state and recorded tool data.

The helper accepts a compiled graph with mapping inputs and output. It
rejects an existing thread before executing a node. On the first matching
`SemanticFault` it checks the tool events, failed task, thread and pending
node. It invokes `graph.ainvoke(None, config)` once on the same thread, then
checks for a new terminal checkpoint. A missing fault, swallowed injected
fault or pending approval cannot silently pass. An ordinary timeout,
cancellation or second escaping fault propagates to the caller. Inside
`TrialRunner`, inspect `result.lifecycle_failures` and the final snapshot.

### 3. Assert the business outcome

The outbox contract reads `ctx.final_state["queued"]` and expects exactly
`[ctx.case.goal["shipment"]]`. This catches the wrong shipment as well as a
duplicate. Use the same [contract](CONTRACTS.md) for all recovery policies.
This example tests enqueueing. Delivery needs a separate test.

## Keep a reduced failure

For each failing demo policy, the command prints a bundle path. The default
example removes 15 unrelated payments. It checks each candidate against the
domain rules and reruns the same graph with a fresh saver to preserve the
typed failure signature. The remaining payment, approval, customer and fault
are enough to reproduce the bug.

In a clone, the public report's checked-in example is ready to replay. You
can also set `bundle` to the directory printed by your own run.

```bash
bundle=tests/fixtures/failure_bundles/langgraph-replay
agent-effects bundle verify "$bundle"
agent-effects reproduce --dry-run "$bundle"
agent-effects reproduce "$bundle"
```

**A successful reproduction exits 0** because the reduced case produced the
expected failure. Only the last command runs installed reproducer code.
Verification checks integrity relative to the manifest. Review provenance
separately. For application tests without a registered reproducer, keep
the reviewed `minimized-case.json` in your own test suite and rerun it with
your own adapter. See [failure bundles](FAILURE_BUNDLE_SPEC.md).

### Verify a repair on the same payment

Use the saved case to test each fix on just the one remaining payment. These
commands run the selected built-in policies, ignoring the original choice of
policy. Both should exit 0. The input directory stays intact.

```bash
agent-effects langgraph --from-bundle "$bundle" --agent idempotent
agent-effects langgraph --from-bundle "$bundle" --agent reconcile
```

`--from-bundle` verifies the files and accepts only LangGraph refund examples.
It uses the saved fault, so combining it with `--fault` is an error.

### Read results in automation

Use `agent-effects langgraph --json --report --output ./failures`. Standard
output is a single object with `fault`, `passed` and `results`. Each row includes
`agent`, `passed`, `plan_entries`, `refund_entries`, `commits`, `refunds`,
`receipt_id`, `signature`, `error`, `payments`, `reduced_payments`, `bundle` and
`report`. Check `error` first. Missing evidence is represented by `null`.
Exit 0 means every selected trial passed, 1 means at least one failed, and
2 indicates a usage or setup error. Use your own pytest contracts for
application CI. The CLI comparison exercises the bundled refund graph.

## Compatibility and scope

The optional extra requires `langgraph>=1.2.12,<1.3`. The
[compatibility workflow](https://github.com/eschmidt01/agent-effects-testkit/actions/workflows/langgraph.yml)
runs these combinations separately from the core suite.

| Python | LangGraph | Purpose |
| --- | --- | --- |
| 3.11 | 1.2.12 | Lower bound and upstream reproducer version |
| 3.12 | Locked dependency | Reproducible project install |
| 3.13 | 1.2.25 | Check a second patch release |

This adapter targets **one failed node on the latest checkpoint**. It does
not resume human approvals, fork historical checkpoints, schedule concurrent
failures, replay nested subgraphs or simulate a process restart. The demo
uses local memory for checkpoint storage. Use a separate test for persistence
across restarts. Automatic LangSmith tracing is disabled during the helper.
Your own nodes, callbacks and stores still run with your process's permissions.
Review [privacy and isolation](THREAT_MODEL.md) before sharing any bundle.

## Why this case exists

A developer [reproduced a duplicate payment in LangGraph issue #9185](https://github.com/langchain-ai/langgraph/issues/9185).
This is expected recovery behavior. LangGraph documents
[how to continue a failed thread](https://docs.langchain.com/oss/python/langgraph/checkpointers#choose-how-to-continue-a-thread)
and [why external writes need idempotency](https://docs.langchain.com/oss/python/langgraph/fault-tolerance#retry-boundaries-and-idempotency).
This example makes the application's recovery behavior testable before deployment.
