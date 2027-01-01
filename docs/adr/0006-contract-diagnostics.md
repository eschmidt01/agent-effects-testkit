# ADR 0006 — Distinguish missing effects from duplicates

Accepted during the 0.1.0a2 development cycle.

## Context

A faulty join can enqueue one job per existing row. With two existing rows,
the new request gets two jobs. Removing both rows during reduction leaves
the request valid but produces zero jobs. Previously, `exactly_one_effect`
reported the same violation for both outcomes. The shrinker correctly
matched that code and retained a misleading reproduction.

## Decision

Use `effect_missing` for zero matches and keep
`effect_cardinality_exactly_one` for excess matches. The refund example uses
`refund_missing` for zero and keeps `refund_cardinality` for excess refunds.
Two different amounts on the same payment can violate cardinality without
triggering the separate business uniqueness contract. Each outcome contract
therefore distinguishes missing effects from excess effects.

The shrinker still compares contract IDs, violation codes and multiplicities.
Including every observed count in the signature would prevent
a useful reduction from ten duplicate writes to two.

A row with an absent or null key cannot establish a relationship. A failed
or pending receipt cannot establish a successful refund. Check those facts
directly in the respective contracts.

## Compatibility

This changes which violations the Python checks emit. It preserves the
`v1alpha1` signature algorithm, field types and meaning of recorded data.
An existing bundle keeps its original identity. Verification never guesses
whether an old cardinality error meant zero or many. Replaying a missing
effect against the corrected helper should report a different signature.
See the [migration steps](../FAILURE_SIGNATURES.md#updating-regressions).
