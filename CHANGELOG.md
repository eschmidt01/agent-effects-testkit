# Changelog

All notable changes will be documented here. The project follows Semantic
Versioning once it reaches a stable public API; alpha releases may make breaking
changes with explicit migration notes.

## [Unreleased]

### Added

- Optional LangGraph 1.2.12–1.2.x checkpoint recovery tests. Run a compiled
  graph on a fresh thread with `replay_after_fault`, an explicit expected
  fault or control, and optional runtime context.
- `agent-effects langgraph` compares three recovery policies, produces JSON
  or HTML, reduces the duplicate refund and tests repairs with `--from-bundle`.
  Verified bundles use versioned built-in reproducers. Existing schemas and
  core runtime dependencies are unchanged.
- Interactive documentation, a verified synthetic replay report, a SQLite
  outbox pytest example and a separate LangGraph compatibility matrix.
- `agent-effects init-domain NAME [--output PARENT]` generates a new typed
  pytest package with a file-backed SQLite queue, editable callable, domain
  validity rules, outcome checks and replay of reviewed JSON cases.
- `agent_effects.pytest_plugin.assert_scenario` validates the input, runs a
  case and saves one checked failure bundle with optional same-signature
  reduction. Passing reducers opts into rerunning the callable.

- Deterministic `agent-effects bundle report` HTML generation with `--output`
  and local `--open` support
- Self-contained failure view covering expected/observed state, fault schedule,
  commit-aware timeline, violations, structured diff, reduction guarantee,
  reproduction boundary, and collapsible raw JSON
- HTML injection, tampering, local-file opening, and no-reproducer-resolution
  security tests
- `agent-effects demo --agent naive --report` visual failure workflow
- Light/dark lost-ack diagrams, reproducible terminal GIF, report screenshot,
  social preview, visual documentation home, and GitHub Pages workflow

### Changed

- The README and documentation share a logo and a recovery example that
  pairs each retry with the provider ledger. The site check validates
  internal links, anchors and the displayed ledger against the fixture.
- Local and CI validation share Make targets for core, LangGraph and docs.
  Coverage reports enforce a 90% combined statement and branch threshold
  for each test suite, with the branch-only rate available in the XML.
- The terminal demonstration now ends on a verified bundle and report path,
  and working-directory artifacts display without machine-specific prefixes
- MkDocs navigation is grouped into Get started, Guides, Reference, and Project
  sections instead of promoting every document to a top-level tab
- GitHub Pages publishes reviewed examples from the default branch.

### Fixed

- A factory or agent changing nested input can no longer rewrite the case
  used for outcome checks or the saved failure.
- Portable models reject nonfinite numbers in nested Python and JSON input.
- Refund reconciliation and the outcome check require a successful receipt
  for the approved amount.
- Missing and null keys no longer count as links. Missing effects and refunds
  have separate codes from duplicates, preserving the failure during
  reduction. See the [replay notes](docs/FAILURE_SIGNATURES.md#updating-regressions).

- Long event metadata wraps in standalone reports on narrow screens.
- The runner evaluates generator-supplied contracts after recording their IDs.
  Explicitly parameterized callable adapters work on Python 3.11.
- Snapshots now capture independent nested state. Invalid, missing or
  non-finite snapshots fail at the appropriate lifecycle stage.
- The passing starter counts the requested business key. Refund checks reject
  writes to unrelated payments, authorization tracks the latest decision, and
  refund reconciliation reads committed state after either timeout.
- Child list and mapping reducers tolerate a parent removed earlier.
- Reports and bundle instructions show local replay guidance when no
  registered CLI reproducer is declared. The report command preserves long
  paths and literal brackets when printing the destination.

- Removed an unfinished shell comment and an absolute local path from the
  reproducible terminal demonstration

### Security

- Updated the locked versions of `filelock`, `virtualenv`, `docutils` and
  `urllib3` used by the development, documentation and LangGraph extras.
  The core dependency set is unchanged. See [dependency updates](SECURITY.md#dependency-updates)
  for installations that use a separate lockfile.

- Report generation accepts only a fully verified bundle, escapes untrusted
  strings, uses no remote assets or scripts, and emits a restrictive CSP
- Reports warn that bundle content may be sensitive and redaction remains
  adapter-owned

### Planned

- Independent clean-room onboarding and adoption feedback

## [0.1.0a1] - 2026-08-19

### Added

- Typed lifecycle failures for world creation, snapshots, agent execution,
  contract orchestration, cleanup, and artifact generation
- Explicit partial trial results and injectable monotonic timing
- Synchronous and asynchronous world/agent lifecycle support
- Deterministic `v1alpha1` JSON Schema export and checked compatibility fixtures
- Content-addressed, loadable failure bundles with strict cross-file verification
- `bundle verify`, `bundle inspect`, and registered one-command reproduction
- Typed `FailureSignature` values for exact contract and lifecycle identity
- Sequential hierarchical/ddmin reduction with canonical caching, validity
  checks, confirmation runs, budgets, extension reducers, and reduction reports
- `agent-effects init` passing starter and explicit API-key-free `lost-ack` demo
- Deterministic contract helpers for cardinality, uniqueness, authorization,
  forbidden reads, record linkage, cancellation, and event ordering
- Automated installed-wheel clean-room workflow and complete onboarding guides
- Voluntary alpha-adoption issue form, external onboarding protocol,
  least-privilege GitHub Actions candidate workflow, and unexecuted remote
  release procedure
- Proposed, implementation-gated ADR for an optional LangGraph integration
- Public repository metadata and an observed Python 3.11–3.13 GitHub Actions
  release matrix with package and installed-wheel clean-room validation

### Changed

- `TrialResult.initial_state`, `final_state`, and `agent_run` are nullable so a
  failed stage is represented explicitly rather than as invented empty data
- Failure bundles now contain independent snapshots, faults, trace, violations,
  reproduction instructions, and SHA-256 metadata; early hashless bundles must
  be regenerated for strict verification
- Core combined coverage floor raised from 85% to 90%
- New manifests carry an authoritative full SHA-256 content digest and typed
  signature while retaining old `v1alpha1` bundle loading compatibility
- Bundle verification language now states the unsigned-hash boundary precisely;
  `reproduce --dry-run` identifies code without executing it
- The shortened failure ID remains display-only; full-digest collision handling
  chooses a safe non-overwriting directory
- Hierarchical reduction now reports `locally_minimal`, the participating
  reducers, named validity predicate, explicit budget-exhaustion flags, and a
  typed guarantee; it does not claim global minimality
- `ReductionGuarantee` is public, and `HierarchicalShrinker.shrink` accepts an
  optional stable `validity_predicate_id` for portable reports

### Fixed

- Keep `agent-effects init` conflict recovery guidance visible when long paths
  are rendered in narrow non-interactive terminals such as GitHub Actions

### Compatibility

- Existing `agent-effects.case/v1alpha1` cases and legacy `0.1.0a0` bundle
  manifests continue to load.
- The legacy `GreedyShrinker`, `CaseReducer`, `ShrinkReport`, and tuple
  `TrialResult.signature` remain available.
- `HierarchicalShrinker` is a new API and requires an explicit typed target
  signature and domain validity predicate; no existing public call changed.
- Writers replaced the pre-release-only `ReductionStopReason.MINIMAL` spelling
  with `LOCALLY_MINIMAL`; readers retain `LEGACY_MINIMAL` solely to load earlier
  local `v1alpha1` reports without assigning a minimality guarantee. New report
  guarantee/validity fields have compatibility defaults.

[Unreleased]: https://github.com/eschmidt01/agent-effects-testkit/compare/v0.1.0a1...HEAD
[0.1.0a1]: https://github.com/eschmidt01/agent-effects-testkit/releases/tag/v0.1.0a1

## [0.1.0a0] - 2026-08-19

### Added

- JSON-only portable case, trace, result, contract, and shrink models
- Commit-aware `timeout_before` and `timeout_after_commit` fault injection
- Deterministic state and trace contracts
- Async trial runner with final-state preservation on agent errors
- Validity-preserving greedy shrinker
- Portable local failure bundles
- Pytest fixture and assertion helper
- CLI doctor, demo, case validation, and bundle inspection commands
- Complete refund/lost-acknowledgement reference domain
- Professional OSS, research, architecture, security, and coding-agent docs
