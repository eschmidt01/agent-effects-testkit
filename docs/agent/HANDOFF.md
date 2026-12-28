# AE-202 — test an existing callable against a real commit

Implemented and validated locally. No remote PR, deployment or release.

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
