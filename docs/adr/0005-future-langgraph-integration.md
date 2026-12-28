# ADR 0005 — Test recovery of a failed LangGraph node

Accepted on 2026-12-28. This decision replaces the August proposal.
The original CI gate passed for the commit tagged `v0.1.0a1`.

## Context

In [LangGraph issue #9185](https://github.com/langchain-ai/langgraph/issues/9185),
a developer reproduced two payments for one request using a fake provider.
The provider committed a payment before its reply timed out. The graph saved
the plan, but the failed tool node had no successful result to reuse. Resuming
that thread ran the tool again. A successful response hid a duplicate payment.

[LangGraph's recovery protocol](https://docs.langchain.com/oss/python/langgraph/checkpointers#choose-how-to-continue-a-thread)
explains why this happens. We need to exercise that protocol and inspect the
provider independently.

## Decision

Keep `agent_effects.integrations.langgraph` behind the `langgraph` extra.
The [replay helper](../LANGGRAPH.md) accepts an application’s compiled graph,
synthetic thread ID, tool recorder, expected node and fault rule. The optional
runtime context lets both invocations reach the same isolated provider.

1. Start on a fresh thread. Pass `expected_fault=None` for the fault-free
   control. A requested fault that never fires or is handled inside the graph
   fails the recovery test.
2. Resume only if the escaping `SemanticFault` matches the rule and recorded
   tool evidence, including the commit marker for a lost acknowledgement.
   Require a checkpoint on that thread with the expected node as the single
   failed and pending node.
3. Call `ainvoke(None, config, context=context)` once on the same thread.
   Leave out `checkpoint_id` so LangGraph continues from the latest state.
   Require a new terminal checkpoint. A second fault, cancellation or ordinary
   exception ends the trial without another resume.

Keep the existing JSON schemas. The helper records `checkpoint`, `resume` and
`completed` as `AGENT` events with the framework, synthetic thread, step and
attempt. Checkpoint IDs stay internal. Only the instrumented tool marks a
durable commit. The provider ledger determines whether a duplicate exists.

## Consequences

The application owns isolation, authorization, business keys, commit markers,
outcome contracts and redaction. The example uses a fresh in-memory saver and
ledger per trial, including every reduction candidate. Stable idempotency and
reconciliation satisfy the same contracts even though their traces differ.

Historical forks, approval interrupts, nested checkpoint routing and
concurrent delivery need separate tests. This integration provides no
production retry or transaction guarantees. The supported range is
`langgraph>=1.2.12,<1.3`. Run the [compatibility matrix](../TESTING_STRATEGY.md#ci-matrix)
before widening it. Keep core installation, bundle inspection and dry runs
independent of LangGraph.
