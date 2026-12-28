# Agent Effects

[![CI](https://github.com/eschmidt01/agent-effects-testkit/actions/workflows/ci.yml/badge.svg)](https://github.com/eschmidt01/agent-effects-testkit/actions/workflows/ci.yml)
[![LangGraph](https://github.com/eschmidt01/agent-effects-testkit/actions/workflows/langgraph.yml/badge.svg)](https://github.com/eschmidt01/agent-effects-testkit/actions/workflows/langgraph.yml)
[![Python 3.11–3.13](https://img.shields.io/badge/python-3.11%E2%80%933.13-3776AB.svg)](https://www.python.org/downloads/)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

**Your agent said “refund complete.” The provider recorded two refunds.**

Agent Effects is a Python testkit for side effects that can happen twice.
Inject a timeout before or after a test write, check the final state,
and keep a smaller case that still fails the same way.

[**Try the interactive demo**](https://eschmidt01.github.io/agent-effects-testkit/)
· [Inspect a real test report](https://eschmidt01.github.io/agent-effects-testkit/reports/langgraph-replay.html)
· [Test your graph](docs/LANGGRAPH.md)
· [Test a Python callable](docs/WRAPPING_CALLABLES.md)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-lost-ack-dark.svg">
  <img src="docs/assets/hero-lost-ack-light.svg" alt="A provider commits a refund and loses the reply. A retry creates a second refund. The reduced example retains the request and one fault.">
</picture>

## Reproduce a duplicate after LangGraph recovery

A [developer reproduced this failure](https://github.com/langchain-ai/langgraph/issues/9185)
with a simulated payment provider. LangGraph saved the plan. The provider
committed the payment. When the tool timed out, the failed node had to run
again. Whether that creates another payment depends on the application.

Run the refund version in a fresh Python 3.11–3.13 environment with Git.
After installation it runs locally with no model, API key or service.

```bash
python -m pip install 'agent-effects-testkit[langgraph] @ git+https://github.com/eschmidt01/agent-effects-testkit@main'
agent-effects langgraph --report
```

| Recovery policy | Plan runs | Refund node runs | Ledger writes | Receipt | Verdict |
| --- | ---: | ---: | ---: | --- | --- |
| New key on retry | 1 | 2 | 2 | `re_002` | **FAIL** |
| Stable key | 1 | 2 | 1 | `re_001` | PASS |
| Reconcile with the ledger | 1 | 2 | 1 | `re_001` | PASS |

**Exit 1 is expected.** All three graphs report success. The first breaks
the one-refund contract. Open the printed HTML report to see the commits on
either side of the timeout. The reduced case keeps **one of 16 payments**,
its approval and the fault that caused the duplicate.

### Prove the fix on that exact case

Use the bundle directory printed above or, from a clone, the checked-in
fixture below. All four commands should exit 0. The first reproduces the
known failure. The next two check that each fix passes on the same input.
The last moves the timeout to before the write, where even a naive retry is safe.

```bash
bundle=tests/fixtures/failure_bundles/langgraph-replay
agent-effects reproduce "$bundle"
agent-effects langgraph --from-bundle "$bundle" --agent idempotent
agent-effects langgraph --from-bundle "$bundle" --agent reconcile
agent-effects langgraph --fault timeout_before --json
```

For your own application, start with the [runnable SQLite outbox test](examples/langgraph/test_outbox.py).
It catches duplicate shipping notices through an independent database read.
The [LangGraph guide](docs/LANGGRAPH.md) explains how to pass your compiled
graph and runtime context to `replay_after_fault`, mark the commit in your
tool, and test a failed node on the latest checkpoint. The optional extra
supports LangGraph 1.2.12 through 1.2.x.

## Test a Python callable

The core package runs independently of LangGraph. Install it with pytest
in your application's test environment, then generate an editable test package.

```bash
python -m pip install pytest 'agent-effects-testkit @ git+https://github.com/eschmidt01/agent-effects-testkit@main'
agent-effects init-domain invoice_effects --output tests
python -m pytest -q tests/invoice_effects
```

The generated package tests a SQLite job queue. Replace the sample callable in
`agent.py` or import your own in `scenario.py`. The callable receives a request,
a payload and an isolated tool. It needs no Agent Effects imports.

| Try this | What pytest should show |
| --- | --- |
| Run the generated tests | Three passes covering normal execution, timeout before commit and lost acknowledgement |
| Change only the retry to use `key + "-retry"` | One failure. The database contains two jobs for one request. |
| Copy the reviewed `minimized-case.json` into `regressions/lost_ack.json` | A fourth test reproduces the failure with one request, down from 16 |
| Restore the stable key | All four tests pass |

[Connect an existing callable and keep a regression](docs/WRAPPING_CALLABLES.md).
Use a package name distinct from
your application modules. Generated tests can execute the callable repeatedly,
so use isolated test resources and synthetic data.

## What the report shows

The standalone HTML report turns a bundle into a reviewable CI artifact:

```bash
agent-effects bundle report <bundle> --output report.html
agent-effects bundle report <bundle> --open
```

It includes the expected and observed state, injected fault, ordered events,
durable commit markers, contract violations, structured state diff, reduction
guarantee, reproduction commands, and collapsible verified JSON. Report
generation verifies the bundle and executes no reproducer code.

[View the synthetic lost-ack report](https://eschmidt01.github.io/agent-effects-testkit/reports/refund-lost-ack.html)
or read the [report guide](docs/REPORTS.md).

<details>
<summary>Watch the framework-free refund demo</summary>

![Terminal demonstration of a naive retry committing twice after a lost acknowledgement and generating a local report.](docs/assets/agent-effects-demo.gif)

Run `agent-effects demo --agent naive --report`, then compare with
`agent-effects demo --agent idempotent` and `agent-effects demo --agent reconcile`.

</details>

## Test an existing world

```python
from agent_effects.examples.refund import (
    AGENTS,
    REFUND_CONTRACTS,
    RefundWorld,
    make_refund_case,
)
from agent_effects.models import FaultMode
from agent_effects.pytest_plugin import assert_contracts


def test_refund_agent_survives_lost_ack(agent_effects_runner) -> None:
    result = agent_effects_runner.run_sync(
        case=make_refund_case(fault_mode=FaultMode.TIMEOUT_AFTER_COMMIT),
        world_factory=RefundWorld,
        agent=AGENTS["idempotent"],
        contracts=REFUND_CONTRACTS,
    )
    assert_contracts(result)
```

The world adapter marks the exact durable business commit:

```python
async with self.faults.operation("issue_refund", payment_id=payment_id) as effect:
    refund = await persist_refund(...)
    effect.mark_committed(refund_id=refund.id)
    return refund
```

That distinction matters:

- `timeout_before`: the operation did not commit; retry may be necessary.
- `timeout_after_commit`: the effect exists, but the agent did not receive its
  acknowledgement; a blind retry may duplicate it.

## Install and start a project

For a standalone refund exercise, install the core package and pytest as above.

```bash
agent-effects init ./my-agent-tests
cd my-agent-tests
pytest -q
```

The normal starter passes. The explicit lost-ack template intentionally fails,
writes a reduced bundle, and documents the stable-idempotency fix:

```bash
agent-effects init ./lost-ack-demo --template lost-ack
cd lost-ack-demo
pytest -q
```

Continue with the [five-minute overview and quickstart](docs/GETTING_STARTED.md),
[wrap an existing callable](docs/WRAPPING_CALLABLES.md),
[model a commit boundary](docs/COMMIT_BOUNDARIES.md), and
[write deterministic contracts](docs/CONTRACTS.md).

## Portable failure workflow

```bash
agent-effects bundle verify .agent-effects/failures/<bundle>
agent-effects bundle inspect .agent-effects/failures/<bundle>
agent-effects bundle report .agent-effects/failures/<bundle> --open
agent-effects reproduce --dry-run .agent-effects/failures/<bundle>
agent-effects reproduce .agent-effects/failures/<bundle>
agent-effects schema export --output ./schemas
```

`verify`, `inspect`, `report`, and `reproduce --dry-run` execute no reproducer
code. `reproduce` crosses that boundary and executes installed registered code.
Unsigned bundle hashes verify file integrity relative to the manifest and
internal consistency; they do not authenticate the author or provenance.

## Scope and status

Agent Effects Testkit is an experimental alpha for pre-production testing.
Examples on this branch use the source install above. The original
`0.1.0a1` prerelease predates the LangGraph integration, reports and domain scaffold.

The testkit checks provider state and recorded commit boundaries. A response
score or transport timeout alone cannot tell you whether money moved. Your
application owns authorization, idempotency, transaction handling and sandboxing.
The local LangGraph adapter covers one failed node on a fresh test thread.
It makes no guarantee about concurrent delivery or production restarts.

Independent external onboarding remains an open adoption question. See
the [roadmap](docs/ROADMAP.md) and [research limitations](docs/RESEARCH_VALIDATION.md).

## Contribute a failure you can reproduce

A useful first contribution is a small synthetic case where a plausible
recovery policy passes ordinary tests and leaves the wrong state under a
fault. Show the failing policy and a safe one under the same contract.
[Start with the contributor walkthrough](CONTRIBUTING.md) or
[pick a bounded issue](docs/COMMUNITY_ISSUES.md). Coding agents should read
[`AGENTS.md`](AGENTS.md) and [`TASKS.md`](TASKS.md).

## Security and privacy

Bundles and reports can contain world state, tool arguments, and identifiers.
Core performs no automatic redaction in this alpha; adapters own redaction and
users must review artifacts before sharing them. Read the
[security boundaries](docs/THREAT_MODEL.md) and report vulnerabilities through
the [private security-advisory flow](SECURITY.md).

Use the [issue tracker](https://github.com/eschmidt01/agent-effects-testkit/issues)
for bugs and focused proposals. Early users can submit a voluntary
[alpha adoption report](https://github.com/eschmidt01/agent-effects-testkit/issues/new?template=alpha_adoption_report.yml).
The toolkit contains no hidden telemetry.

Apache-2.0 licensed. See [`LICENSE`](LICENSE) and [`NOTICE`](NOTICE).
