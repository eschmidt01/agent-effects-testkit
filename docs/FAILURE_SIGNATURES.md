# Failure signatures

`FailureSignature` is the identity the shrinker and reproducer must preserve.
It deliberately excludes timestamps, paths, messages, random IDs, record values,
and semantically irrelevant ordering.

For ordinary contract failures, the default signature contains:

- primary category `contract`;
- each sorted `(contract_id, violation_code)` pair;
- the count of each pair.

For a primary lifecycle failure, it contains:

- primary stage;
- category;
- exception class or stable error code when supplied.

A cleanup failure cannot replace an earlier agent or contract failure. A
duplicate-effect counterexample therefore cannot be accepted when a candidate
instead crashes during world creation.

Advanced domains may pass a deterministic `signature_extractor` to
`HierarchicalShrinker.shrink`. Custom extractors should use stable domain codes
and must apply the same exclusions.

## Updating regressions

In the next alpha, `exactly_one_effect` emits `effect_missing` for zero
matches. Excess matches retain `effect_cardinality_exactly_one`. The built-in
refund outcome check uses `refund_missing` for zero refunds,
`refund_cardinality` for multiple refunds and `refund_status` for an
unconfirmed receipt. [ADR 0006](adr/0006-contract-diagnostics.md) explains why.

An older bundle still verifies using its recorded violations. When a replay
reports a different signature, inspect the original and reduced states before
updating the expected code. For a previous cardinality failure, check the
number of matching rows in both runs. If the reduced input lost the duplicate,
rerun reduction from the original case. Retain the reviewed new bundle
separately. Leave the old manifest intact.
