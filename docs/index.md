---
hide:
  - navigation
  - toc
description: Reproduce a duplicate refund after LangGraph checkpoint recovery. Compare three retry policies, inspect the provider ledger, and keep a reduced regression case.
---

<div class="ae-hero" markdown>

<div markdown>

<p class="ae-kicker">Agent Effects Testkit · Public alpha</p>

# Test the world your AI agent leaves behind.

<p class="ae-lede">Your agent said “refund complete.” Agent Effects found two refunds.</p>

Inject a timeout just after a write commits. Check the final state in pytest
and save a smaller case that reproduces the failure.

<div class="ae-actions">
  <a class="md-button md-button--primary" href="LANGGRAPH/">LangGraph replay guide</a>
  <a class="md-button" href="reports/langgraph-replay.html">Open failure report</a>
</div>

[Start with a Python callable →](GETTING_STARTED.md)

</div>

<section class="ae-replay" aria-labelledby="replay-title">
  <div class="ae-replay-header">
    <strong id="replay-title">LangGraph checkpoint replay</strong>
    <code>pay-001</code>
  </div>
  <ol class="ae-trace" role="list">
    <li>LangGraph checkpoints a plan for <strong>one refund</strong>.</li>
    <li>The provider commits <code>re_001</code>.</li>
    <li class="ae-fault"><strong>Acknowledgement lost.</strong> The refund node times out.</li>
    <li>Resuming the same thread reruns the failed node.</li>
  </ol>
  <fieldset class="ae-policies">
    <legend>Choose a recovery policy</legend>
    <input type="radio" name="policy" id="naive" aria-controls="naive-result" checked>
    <label for="naive">Naive retry <span class="ae-fail">Fail</span></label>
    <input type="radio" name="policy" id="stable" aria-controls="stable-result">
    <label for="stable">Stable key <span>Pass</span></label>
    <input type="radio" name="policy" id="reconcile" aria-controls="reconcile-result">
    <label for="reconcile">Reconcile <span>Pass</span></label>
    <span class="ae-outcomes" aria-live="polite" aria-atomic="true">
      <span id="naive-result">
        <span class="ae-ledger">
          <strong class="ae-fail">2 refunds</strong>
          <code>re_001</code> <code class="ae-fail">re_002</code>
        </span>
        The node retries with a new key and returns <code>re_002</code>. The provider has now issued two refunds.
      </span>
      <span id="stable-result">
        <span class="ae-ledger">
          <strong>1 refund</strong>
          <code>re_001</code>
        </span>
        The provider recognizes the original idempotency key and returns the first receipt.
      </span>
      <span id="reconcile-result">
        <span class="ae-ledger">
          <strong>1 refund</strong>
          <code>re_001</code>
        </span>
        The node finds the existing refund in the ledger and skips the write.
      </span>
    </span>
  </fieldset>
</section>

</div>

## Run the comparison locally

Install the optional LangGraph integration with Python 3.11–3.13 and Git.
The demo uses an in-memory checkpointer and synthetic payments. It runs offline
without an API key or model.

```bash
python -m pip install 'agent-effects-testkit[langgraph] @ git+https://github.com/eschmidt01/agent-effects-testkit@main'
agent-effects langgraph --report
```

**Exit status `1` is expected.** The naive retry fails the same check that
stable-key retry and reconciliation both pass. Open the HTML report at the
printed path to inspect both commits. Agent Effects [reduces the case](SHRINKING.md)
from **16 payments to 1** and verifies that the duplicate still occurs.

## Turn your own failure into a regression test

<div class="ae-step-grid">
  <a href="WRAPPING_CALLABLES/">
    <strong>1. Wrap your callable</strong>
    <span>Run your agent against a fresh test database.</span>
  </a>
  <a href="COMMIT_BOUNDARIES/">
    <strong>2. Mark the commit</strong>
    <span>Inject timeouts before and after the write becomes durable.</span>
  </a>
  <a href="CONTRACTS/">
    <strong>3. Check the outcome</strong>
    <span>Assert which effects are allowed and how often.</span>
  </a>
  <a href="REPORTS/">
    <strong>4. Keep the case</strong>
    <span>Inspect the reduced failure and add it to your test suite.</span>
  </a>
</div>

Have a retry bug other teams could learn from? [Contribute a synthetic example](COMMUNITY_ISSUES.md)
or [share feedback](ALPHA_FEEDBACK.md). Reports can contain tool inputs and
identifiers. [Review them before sharing](THREAT_MODEL.md).
