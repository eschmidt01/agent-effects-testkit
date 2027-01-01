---
hide:
  - navigation
  - toc
description: Reproduce a duplicate refund after LangGraph checkpoint recovery. Compare three retry policies, inspect the provider ledger, and keep a reduced regression case.
---

<div class="ae-intro" markdown>

# One request. Two refunds.

Agent Effects tests how your Python agent recovers when a write succeeds
but the reply never arrives.

<div class="ae-actions">
  <a class="md-button md-button--primary" href="LANGGRAPH/">Run the LangGraph example</a>
  <a class="md-button" href="reports/langgraph-replay.html">View failure report</a>
</div>

</div>

<section class="ae-replay" aria-label="Compare recovery policies" id="replay">
  <fieldset class="ae-policies">
    <legend>Recovery policy</legend>
    <input type="radio" name="policy" id="naive" aria-controls="naive-result" checked>
    <label for="naive">Naive retry</label>
    <input type="radio" name="policy" id="stable" aria-controls="stable-result">
    <label for="stable">Stable key</label>
    <input type="radio" name="policy" id="reconcile" aria-controls="reconcile-result">
    <label for="reconcile">Reconcile</label>
    <div class="ae-execution">
      <div class="ae-trace">
        <div class="ae-parties"><strong>Refund node</strong><strong>Provider</strong></div>
        <ol aria-label="Sequence of tool calls">
          <li>Issue refund</li>
          <li class="ae-lost">Reply lost <code>re_001</code></li>
          <li><span class="ae-naive">Retry with new key</span><span class="ae-stable">Retry with same key</span><span class="ae-reconcile">Look up refund</span></li>
          <li class="ae-return">Return <code class="ae-naive">re_002</code><code class="ae-safe">re_001</code></li>
        </ol>
      </div>
      <div class="ae-results">
        <div class="ae-title"><strong>Provider ledger</strong><code>pay-001</code></div>
        <div class="ae-outcomes" aria-live="polite" aria-atomic="true">
          <span id="naive-result">
            <span class="ae-ledger">
              <span><code>re_001</code> 5,000 cents <span>Succeeded</span></span>
              <span><code>re_002</code> 5,000 cents <span>Succeeded</span></span>
            </span>
            <strong>Failed · 2 refunds</strong>
            <span>LangGraph resumes the failed node. A new key makes the retry a second refund.</span>
          </span>
          <span id="stable-result">
            <span class="ae-ledger">
              <span><code>re_001</code> 5,000 cents <span>Succeeded</span></span>
            </span>
            <strong>Passed · 1 refund</strong>
            <span>LangGraph resumes the failed node. The same key returns the original receipt.</span>
          </span>
          <span id="reconcile-result">
            <span class="ae-ledger">
              <span><code>re_001</code> 5,000 cents <span>Succeeded</span></span>
            </span>
            <strong>Passed · 1 refund</strong>
            <span>LangGraph resumes the failed node. The agent finds the original receipt and skips the write.</span>
          </span>
        </div>
      </div>
    </div>
  </fieldset>
</section>

<div class="ae-guide" markdown>

## Run the comparison locally

Use Python 3.11–3.13 and Git in a fresh virtual environment. The example runs
offline after installation with synthetic payments and an in-memory
LangGraph checkpointer. It needs no model or API key.

```bash
python -m pip install \
  'agent-effects-testkit[langgraph] @ git+https://github.com/eschmidt01/agent-effects-testkit@main'
agent-effects langgraph --report
```

**Exit code 1 is expected.** All three policies return a receipt. The naive
retry breaks the one-refund contract. Open the printed HTML report to see
both commits and the [reduced case](SHRINKING.md) with one of the original
16 payments.

## Test your own application

[Start with a Python callable](GETTING_STARTED.md) or
[connect an existing graph](LANGGRAPH.md#test-your-graph-in-pytest).
Use an isolated test environment for every run.

1. [Mark the commit](COMMIT_BOUNDARIES.md) immediately after the write becomes durable.
2. [Define the contract](CONTRACTS.md) for what the provider should record.
3. [Save a regression](WRAPPING_CALLABLES.md#keep-the-regression) from the smallest case that still fails the same way.

Agent Effects is in public alpha. [Share feedback](ALPHA_FEEDBACK.md) or
[contribute a synthetic example](COMMUNITY_ISSUES.md).
[Review reports for sensitive data](THREAT_MODEL.md) before sharing them.

</div>
