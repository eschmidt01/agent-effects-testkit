# Roadmap

The roadmap is evidence-gated. Shipping a broad platform before the narrow core
is adopted would erase the project's differentiation.

## Milestone A — credible local alpha (`0.1.0a1`, released)

- portable schema export;
- integrity-checked failure bundles with unsigned hashes;
- delta-debugging shrinker;
- lifecycle hardening;
- at least 90% [combined statement and branch coverage](TESTING_STRATEGY.md#reading-coverage) for core;
- reproducible wheel and source builds; and
- polished refund example.

The [external onboarding check](EXTERNAL_ONBOARDING.md) remains open. The
goal is for an unfamiliar engineer to install the package, understand the
failure and create a domain contract in under two hours.

## Milestone B — see the failure (`0.1.0a2`)

- responsive README previews of the interactive recovery example;
- deterministic, self-contained HTML failure report;
- report-enabled packaged demo;
- visual MkDocs home and public synthetic report; and
- explicit community contribution surface.

**Exit condition:** an unfamiliar developer can see expected versus observed
state, the commit/fault timeline, and the reduced regression case without
reading raw bundle JSON.

## Test an application callable (AE-202, implemented in source)

The [domain scaffold](WRAPPING_CALLABLES.md) gives developers editable tests
for a local SQL transaction, three execution scenarios and automatic replay of
reviewed JSON regressions. The acceptance suite changes a retry key, checks
that 16 requests reduce to one and reruns the saved failure after the fix.

The open adoption question is whether an engineer outside the project can
replace the sample tool with their own, then keep the regression in CI.
Track setup time, the first missed defect and any state-reset friction through
[voluntary feedback](ALPHA_FEEDBACK.md). Internal examples do not satisfy
the external gates.

## Milestone C — LangGraph checkpoint recovery (AE-101, implemented in source)

The [optional integration](LANGGRAPH.md) reproduces a duplicate refund on
a failed-node resume, reduces the input and checks two repairs on the saved
case. The application example tests committed SQLite rows. Core installation
and bundle inspection stay independent of LangGraph.

The next useful evidence is an external graph with a different provider and
a retained regression. Track how much adapter code it takes and which recovery
boundaries it needs. Concurrent redelivery and approval interrupts are separate
scenarios. Further adapters depend on evidence from real applications.

## Milestone D — fault packs

- duplicate events and webhooks;
- stale reads and optimistic concurrency;
- permission revocation;
- long-running task interruption;
- cancellation and compensation; and
- deterministic concurrent schedule prototype.

**Exit condition:** fault packs are derived from retained external regression
cases rather than only synthetic imagination.

## Milestone E — ecosystem and usability

- deeper local failure-report usability;
- additional contract helpers;
- privacy-safe public counterexample corpus; and
- adapters for living environments and common sandbox systems.

**Exit condition:** external contributors maintain at least one adapter or fault
pack.

## 1.0 criteria

- stable portable schemas with migration policy;
- documented compatibility contract;
- no known cross-file bundle integrity gaps;
- deterministic seeded execution and shrinking;
- at least 90% core branch coverage measured separately from today's combined CI score;
- real CI adoption by multiple independent teams;
- security review of artifact handling and external adapters;
- maintainership beyond a single person; and
- a clear answer to what belongs in core versus integrations.

## Explicitly deferred

- hosted control plane;
- multi-tenant dashboard;
- prompt or model scoring platform;
- autonomous generation of business contracts from prose;
- production runtime idempotency store; and
- arbitrary-code sandbox implementation.
