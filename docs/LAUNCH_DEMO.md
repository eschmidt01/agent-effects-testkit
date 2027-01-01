# Show a duplicate refund in 90 seconds

Use the [interactive comparison](index.md) in a browser, or follow the
[installation guide](LANGGRAPH.md) first for a local walkthrough. Everything
in this demo uses synthetic data.

## Start with the receipt

The graph planned one refund. The provider committed it. Then the connection
timed out before the graph received a receipt. How many refunds will the
provider have after the graph resumes?

```bash
agent-effects langgraph --report
```

Exit 1 is expected. Point out that every policy ran the refund node twice and
returned a successful receipt. Only the first left two records. In the
[report timeline](reports/langgraph-replay.html#timeline), follow the two
commit markers on either side of the fault and the checkpoint resume.

## Keep the failure

The reducer removes 15 unrelated payments. The same failure remains with one
approved payment and one lost acknowledgement. In a clone you can use the
public report's fixture, or substitute the bundle directory from your own run.

```bash
bundle=tests/fixtures/failure_bundles/langgraph-replay
agent-effects reproduce "$bundle"
agent-effects langgraph --from-bundle "$bundle" --agent idempotent
agent-effects langgraph --from-bundle "$bundle" --agent reconcile
```

Reproduction succeeds when the original defect recurs. The two repair checks
succeed when the final state is correct. The stable key lets the provider
recognize a retry. Reconciliation reads the existing receipt and skips the
second write. Both leave one refund.

## Move the fault

```bash
agent-effects langgraph --fault timeout_before
```

This time every policy passes. The timeout prevented the first write.
Finish with the [SQLite outbox example](https://github.com/eschmidt01/agent-effects-testkit/blob/main/examples/langgraph/test_outbox.py)
to show where a team can put its own tool and database assertion.

## Run the same failure without LangGraph

[Watch the terminal recording](assets/agent-effects-demo.gif) or try the
core example locally. The first command exits 1 and writes a report.
Both alternative policies should exit 0.

```bash
agent-effects demo --agent naive --report
agent-effects demo --agent idempotent
agent-effects demo --agent reconcile
```
