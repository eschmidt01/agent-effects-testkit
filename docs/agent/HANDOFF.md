# AE-009 — Trial evidence and validation

Complete in source. The five review cases now have regression tests in the
runner, shrinker, refund, contract helper and model suites. The README and
[interactive example](../index.md#replay) use the same synthetic ledger.

## Decisions and compatibility

- Separate copies protect trial evidence from in-place adapter edits.
  Contract authors still need to treat their context as read-only.
- Missing effects use distinct violation codes. Review the
  [migration notes](../FAILURE_SIGNATURES.md#updating-regressions) when an
  older reproduction changes signature. Existing bundle schemas are unchanged.
- The [coverage gate](../TESTING_STRATEGY.md#reading-coverage) applies to
  statements and branch destinations combined. The 1.0 roadmap tracks
  branch-only coverage separately.

## Local verification

- Python 3.11, 3.12 and 3.13 passed `make check` and `make check-langgraph`
  in separate environments with the CI version choices. Each core run had
  224 passes and 21 optional skips. All 264 tests passed with LangGraph.
- The installed wheel passed the clean-room workflow. The naive demo failed
  as expected. The reduced LangGraph bundle verified and reproduced, and
  both safe policies passed on the same input.
- The strict docs build and link checks passed. Browser checks exercised
  keyboard selection, mobile navigation, search and both color schemes.

Publishing and independent onboarding remain separate steps. Recheck the
[reviewed assets](../assets/README.md) when the example changes.

---

# AE-101 — LangGraph checkpoint recovery

Implemented in [PR #24](https://github.com/eschmidt01/agent-effects-testkit/pull/24).
Use the [guide](../LANGGRAPH.md) to reproduce the lost reply, inspect the
provider ledger and verify both repairs on the saved input.

## Acceptance and decisions

- A real local graph resumes the single failed node once. A fresh key causes
  two committed refunds for one request. A stable key and reconciliation
  each leave one. The same outcome contracts evaluate all three.
- The [reviewed report](../reports/langgraph-replay.html) comes from an
  installed-wheel run. The fixture retains one of 16 payments. CI compares
  the full trial except elapsed time and reruns the reduced failure.
- Before-commit and fault-free controls, a held tool, cancellation, stale
  threads, swallowed injections and ordinary timeouts have regression tests.
- The optional module and compatibility matrix leave the core runtime
  dependencies and portable schemas intact. See [ADR 0005](../adr/0005-future-langgraph-integration.md).

## Validation and limits

Core, package and [integration checks](../TESTING_STRATEGY.md#ci-matrix)
exercise Python 3.11–3.13, strict types, the installed wheel and the SQLite
outbox example. Build the site with `uv run --extra docs mkdocs build --strict`
and check the generated links and demo with `python scripts/check_docs_site.py site`.

Use dedicated test resources. The current scope excludes concurrent redelivery,
human approval resumption and process restarts. The next useful evidence is an
outside team retaining a real application regression. No new distribution
release is part of this change.

---

# AE-202 — test an existing callable against a real commit

Included as the callable testing foundation in [PR #24](https://github.com/eschmidt01/agent-effects-testkit/pull/24).

## Pull request summary and acceptance criteria

The original starter could pass if the only record belonged to a different
order. The alternate demo switched between bundled agents. Neither showed
how to keep a reduced failure when changing application code.

- Generate a new test package without overwriting existing code or importing
  the user's application. Include a world, domain validation, outcome contract,
  tests and a guide.
- Exercise a real database transaction in normal operation and on both sides
  of the commit. Accept two safe recovery strategies under one contract.
- Reduce a genuine duplicate to one valid request. Replay reviewed JSON against
  the original and fixed policy in pytest. Include all resources in the wheel.

## Changes and decisions

- `init-domain NAME [--output PARENT]` copies typed source into a new package.
  The example uses a temporary SQLite queue and snapshots committed rows through
  independent connections. It tests enqueueing, not downstream delivery.
- `assert_scenario` validates the baseline and saves one checked bundle per
  failure. Reducers opt into repeated trials. Local regression replay works
  without an entry point or dynamic imports.
- Snapshot validation, contract iteration, key-scoped checks, current policy
  decisions and optional collection reduction now have regression tests.
- No new dependencies, version bump or portable schema changes. The guide and
  threat model cover repeated execution and review of synthetic artifacts.

## Local validation

- The [callable walkthrough](../WRAPPING_CALLABLES.md) exercised a separate
  invoice module. Changing the retry key failed only after commit. Reduction
  retained one of 16 requests and the same fault. The saved case failed on its
  own, then all four tests passed with the stable key.
- Ruff, formatting, strict mypy, compileall, strict docs, deterministic report
  generation, schema checks and all three demo exit codes passed.
- Built and checked both distributions. Installed-wheel acceptance passed
  on Python 3.11.5, 3.12.14 and 3.13.0. The source distribution installed
  successfully and generated a working test package.
- Full suites including Hypothesis ran on 3.11 and 3.13. Local 3.12 lacked
  cached native dependencies for Hypothesis and JSON Schema validation.
  The normal connected CI matrix still covers both on 3.12.
- Validation used isolated Python environments, local dependency caches
  and `python -m build`. The checkout's old interpreter could not load
  libintl and uv was unavailable.

## Risks and next evidence

The generated code runs with pytest's permissions and may call a policy many
times. Only connect a resettable test environment. Keep raw artifacts private.
Independent onboarding and sustained CI use remain open. The next useful
evidence is an outside engineer retaining a case for a real defect and
reporting the effort required to replace the example world.
