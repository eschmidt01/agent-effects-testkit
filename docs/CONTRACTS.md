# Write state and trace contracts

Contracts check the initial state, final state, agent result and trace against
the case. A contract that raises fails the trial. Specify which outcomes are
acceptable so that different safe recovery strategies can pass the same checks.

## Give each failure a stable code

A missing refund and two refunds require different fixes. The
[shrinker](SHRINKING.md) uses violation codes to distinguish them. This
contract assumes the request has already been approved for a full refund.

```python
from agent_effects import ContractViolation, contract


@contract("refund outcome")
def one_refund(context):
    matches = [
        row
        for row in context.final_state["refunds"]
        if row["payment_id"] == context.case.goal["payment_id"]
    ]
    if not matches:
        code, message = "refund_missing", "The payment has no refund."
    elif len(matches) > 1:
        code, message = "refund_cardinality", "The payment has multiple refunds."
    elif matches[0].get("status") != "succeeded":
        code, message = "refund_status", "The provider has not confirmed the refund."
    elif matches[0]["amount_cents"] != context.case.goal["amount_cents"]:
        code, message = "refund_amount", "The amount differs from the approved amount."
    else:
        return []
    return [
        ContractViolation(code=code, message=message, contract="refund outcome", path="$.refunds")
    ]
```

The built-in reconciliation example retries only when the ledger has no
matching refund. It rejects ambiguous, failed, pending and wrong-amount
receipts. The outcome contract independently checks the provider status and
amount, even if the agent reports success.

## Combine reusable checks

Select the helpers that fit your business rules.

```python
from agent_effects import (
    at_most_one_effect,
    events_must_precede,
    exactly_one_effect,
    forbid_field_reads,
    no_effects_after_cancellation,
    records_must_link,
    requires_authorization_for_writes,
    unique_business_key,
)

contracts = (
    exactly_one_effect("refunds", predicate=lambda row: row["payment_id"] == "pay-001"),
    unique_business_key("refunds", ("payment_id", "amount_cents")),
    requires_authorization_for_writes(("issue_refund",)),
    forbid_field_reads(("ssn", "medical_note")),
    records_must_link("refunds", "payment_id", "payments"),
    no_effects_after_cancellation("cancel", effect_operations=("issue_refund",)),
    events_must_precede("check_approval", "issue_refund"),
    at_most_one_effect("notifications"),
)
```

A count across a whole table can pass on an unrelated pre-existing row.
Select the logical business key and separately verify that other rows remain
unchanged. The [generated queue example](WRAPPING_CALLABLES.md) does both.
`requires_authorization_for_writes` checks the latest policy decision for
the operation. A denial or malformed decision clears an earlier grant.
Use a domain contract when the decision must match a particular actor or resource.

`exactly_one_effect` emits `effect_missing` for zero matches and
`effect_cardinality_exactly_one` for multiple matches. `records_must_link`
requires a non-null reference on every source row and a matching non-null key
on a target row. A missing or null reference yields `missing_record_link`.

Supply an explicit `contract_id` when multiple uses of a helper would
otherwise share a [failure identity](FAILURE_SIGNATURES.md).
